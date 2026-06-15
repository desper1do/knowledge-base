import uuid
import hashlib
import json
from pathlib import Path
from qdrant_client import QdrantClient
from qdrant_client.models import PointStruct, VectorParams, Distance, PayloadSchemaType

import config
from markdown_loader import load_dataset
from embeddings import get_embedding_model
from generator import get_llm_client, generate_rag_answer


def get_files_hash(chunks_df):
    """Создаёт хэш на основе списка файлов для проверки обновлений"""
    files_info = sorted(chunks_df['file_path'].tolist())
    hash_str = json.dumps(files_info)
    return hashlib.md5(hash_str.encode()).hexdigest()


def save_hash(current_hash):
    """Сохраняет текущий хэш"""
    hash_file = Path("./files_hash.txt")
    with open(hash_file, 'w') as f:
        f.write(current_hash)


def check_for_updates(current_hash):
    """Проверяет, изменились ли исходные файлы"""
    hash_file = Path("./files_hash.txt")
    if not hash_file.exists():
        return True
    with open(hash_file, 'r') as f:
        old_hash = f.read().strip()
    return old_hash != current_hash


def init_qdrant(embedding_dim):
    """Инициализирует Qdrant и создает индексы для быстрой фильтрации"""
    print("[INFO] Подключение к Qdrant...")
    client = QdrantClient(
        url=config.QDRANT_HOST, 
        port=config.QDRANT_PORT, 
        api_key=config.QDRANT_API_KEY, 
        timeout=60.0
    )
    
    if not client.collection_exists(config.COLLECTION_NAME):
        client.create_collection(
            collection_name=config.COLLECTION_NAME,
            vectors_config=VectorParams(size=embedding_dim, distance=Distance.COSINE)
        )
        
        # Индексы: чтобы поиск по категориям работал мгновенно
        client.create_payload_index(
            collection_name=config.COLLECTION_NAME, 
            field_name="category",
            field_schema=PayloadSchemaType.KEYWORD
        )
        client.create_payload_index(
            collection_name=config.COLLECTION_NAME, 
            field_name="subcategory",
            field_schema=PayloadSchemaType.KEYWORD
        )
        print(f"[INFO] Создана новая коллекция: {config.COLLECTION_NAME}")
    else:
        print(f"[INFO] Коллекция '{config.COLLECTION_NAME}' существует")
    
    return client


def fill_collection(client, chunks_df, model):
    """Создает эмбеддинги и заливает их в базу со всеми метаданными"""
    print("[INFO] Индексация документов...")
    
    texts = chunks_df['text'].tolist()
    embeddings = model.encode(
        texts, 
        batch_size=64, 
        show_progress_bar=True, 
        normalize_embeddings=config.NORMALIZE_EMBEDDINGS
    )
    
    points = []
    for i, row in chunks_df.iterrows():
        points.append(
            PointStruct(
                id=str(uuid.uuid4()),
                vector=embeddings[i].tolist(),
                payload={
                    "chunk_id": row.get('id', ''),
                    "page_id": row.get('page_id', ''),
                    "text": row['text'], 
                    "title": row['title'],
                    "category": row['category'], 
                    "subcategory": row['subcategory'], 
                    "file_path": row['file_path']
                }
            )
        )
    
    # Заливаем пачками по 100 штук
    for i in range(0, len(points), 100):
        client.upsert(config.COLLECTION_NAME, points[i: i + 100])
        print(f"[INFO] Загружено {min(i + 100, len(points))}/{len(points)} чанков")
    
    print("[OK] Индексация завершена!")


def search(query, client, embed_model):
    """Чистый и быстрый векторный поиск по базе"""
    query_embedding = embed_model.encode(
        query,
        normalize_embeddings=config.NORMALIZE_EMBEDDINGS
    ).tolist()

    # Используем актуальный API Qdrant
    results = client.query_points(
        collection_name=config.COLLECTION_NAME,
        query=query_embedding,
        limit=config.DEFAULT_TOP_K
    )

    docs = []
    for hit in results.points:
        docs.append({
            "text": hit.payload["text"],
            "title": hit.payload.get("title", ""),
            "category": hit.payload.get("category", "Без категории"),
            "score": hit.score
        })

    return docs


def main():
    print("=== RAG для студентов УрФУ ===\n")
    
    # 1. Загрузка данных
    print("[INFO] Загрузка markdown файлов...")
    _, chunks_df = load_dataset()
    
    # 2. Проверка изменений (автообновление)
    current_hash = get_files_hash(chunks_df)
    needs_reindex = check_for_updates(current_hash)
    
    # 3. Модель эмбеддингов
    embed_model = get_embedding_model()
    
    # 4. Qdrant
    qdrant = init_qdrant(embed_model.get_sentence_embedding_dimension())
    
    # Считаем документы (совместимо с новыми версиями qdrant-client)
    try:
        doc_count = qdrant.count(config.COLLECTION_NAME).count
    except AttributeError:
        doc_count = qdrant.get_collection(config.COLLECTION_NAME).points_count
        
    print(f"[INFO] Количество документов в базе: {doc_count}")
    
    # 5. Автоматическая переиндексация
    if needs_reindex and doc_count > 0:
        print("[WARNING] Обнаружены изменения в файлах!")
        rebuild = input("Переиндексировать базу? [y/n]: ").strip().lower()
        if rebuild == 'y':
            qdrant.delete_collection(config.COLLECTION_NAME)
            qdrant = init_qdrant(embed_model.get_sentence_embedding_dimension())
            fill_collection(qdrant, chunks_df, embed_model)
            save_hash(current_hash)
    elif doc_count == 0:
        print("[INFO] База пуста. Начинаем индексацию...")
        fill_collection(qdrant, chunks_df, embed_model)
        save_hash(current_hash)
    else:
        print("[OK] База в актуальном состоянии.")
    
    # 6. LLM
    llm = get_llm_client()
    
    # 7. Интерактивный поиск
    print("\n[OK] Система готова! Введи вопрос (или 'exit' для выхода)\n")
    
    while True:
        query = input("Вопрос: ").strip()
        
        if query.lower() == 'exit':
            break
        
        if not query:
            continue
        
        docs = search(query, qdrant, embed_model)
        
        # Берем топ-5 документов для контекста
        top_docs = docs[:5]
        print(f"\nНайдено документов: {len(top_docs)}")
        
        if not top_docs:
            print("К сожалению, ничего не найдено.\n")
            continue
        
        print("Источники:")
        for i, doc in enumerate(top_docs, 1):
            print(f"  {i}. [{doc['category']}] {doc['title']}")
        
        if llm:
            print("\nГенерирую ответ...")
            answer = generate_rag_answer(llm, query, top_docs)
            print(f"\nОтвет:\n{answer}\n")
        
        print("-" * 60)


if __name__ == "__main__":
    main()