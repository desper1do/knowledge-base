from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import uvicorn
import uuid
import hashlib
import json
import os
import threading
from qdrant_client import QdrantClient
from qdrant_client.models import VectorParams, Distance, PointStruct

import config
from markdown_loader import load_dataset
from embeddings import get_embedding_model
from retrieval_system import HybridRetriever
from generator import get_llm_client, generate_rag_answer

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

LOCAL_DB_PATH = str(config.MODELS_DIR / "local_qdrant")
COLLECTION_NAME = "pro_docs_local"
HASH_FILE = config.MODELS_DIR / "content_hash.txt"

embed_model = get_embedding_model()
qdrant = QdrantClient(path=LOCAL_DB_PATH)
llm = get_llm_client()

retriever = None
_reload_lock = threading.Lock()


def _compute_hash(chunks_df) -> str:
    files_info = []
    for path in sorted(chunks_df["file_path"].tolist()):
        try:
            mtime = os.path.getmtime(path)
            files_info.append(f"{path}:{mtime:.3f}")
        except OSError:
            files_info.append(path)
    return hashlib.md5(json.dumps(files_info).encode()).hexdigest()


def _load_saved_hash() -> str:
    if HASH_FILE.exists():
        return HASH_FILE.read_text().strip()
    return ""


def _save_hash(h: str):
    HASH_FILE.write_text(h)


def build_index(force: bool = False):
    """
    Loads docs, re-embeds, rebuilds local Qdrant + BM25.
    Skips if content unchanged and collection exists (unless force=True).
    """
    global retriever

    with _reload_lock:
        print("🔄 Загрузка markdown файлов...")
        _, chunks_df = load_dataset()

        current_hash = _compute_hash(chunks_df)
        saved_hash = _load_saved_hash()

        collection_exists = qdrant.collection_exists(COLLECTION_NAME)
        if not force and collection_exists and current_hash == saved_hash:
            print("✅ Контент не изменился, используем существующий индекс.")
            count = qdrant.count(COLLECTION_NAME).count
            print(f"   Документов в базе: {count}")
            retriever = HybridRetriever(qdrant, COLLECTION_NAME, embed_model, chunks_df)
            return

        print("🔄 Пересоздание локальной векторной базы...")
        if collection_exists:
            qdrant.delete_collection(COLLECTION_NAME)

        qdrant.create_collection(
            collection_name=COLLECTION_NAME,
            vectors_config=VectorParams(
                size=embed_model.get_sentence_embedding_dimension(),
                distance=Distance.COSINE,
            ),
        )

        texts = chunks_df["text"].tolist()
        print(f"   Векторизуем {len(texts)} чанков из {chunks_df['file_path'].nunique()} файлов...")
        embeddings = embed_model.encode(
            texts, batch_size=32, show_progress_bar=True, normalize_embeddings=True
        )

        points = []
        for i, row in chunks_df.iterrows():
            points.append(
                PointStruct(
                    id=str(uuid.uuid4()),
                    vector=embeddings[i].tolist(),
                    payload={
                        "chunk_id": row["id"],
                        "page_id": row["page_id"],
                        "text": row["text"],
                        "title": row["title"],
                        "category": row["category"],
                        "subcategory": row["subcategory"],
                    },
                )
            )

        for i in range(0, len(points), 100):
            qdrant.upsert(COLLECTION_NAME, points[i : i + 100])

        _save_hash(current_hash)
        retriever = HybridRetriever(qdrant, COLLECTION_NAME, embed_model, chunks_df)
        print(f"✅ Переиндексация завершена! Документов в базе: {len(points)}")


print("🚀 Инициализация RAG системы...")
build_index(force=False)
print("✅ Сервер готов отвечать на вопросы!")


class ChatRequest(BaseModel):
    query: str


@app.post("/api/chat")
async def chat_endpoint(request: ChatRequest):
    if retriever is None:
        return {"answer": "Система инициализируется, попробуйте через минуту."}
    try:
        context_docs = retriever.search_with_filters(request.query, k=6, alpha=0.6)
        answer = generate_rag_answer(llm, request.query, context_docs)
        return {"answer": answer}
    except Exception as e:
        return {"answer": f"Произошла ошибка при обработке: {str(e)}"}


@app.post("/reload")
async def reload_endpoint():
    """Triggers forced re-indexing in background. Called by webhook server after git pull."""
    thread = threading.Thread(target=build_index, args=(True,), daemon=True)
    thread.start()
    return {"status": "ok", "message": "Переиндексация запущена в фоне"}


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "indexed": retriever is not None,
        "reloading": _reload_lock.locked(),
    }


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8000)
