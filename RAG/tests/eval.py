"""
Оценка качества RAG-системы.

Запуск:
    cd /home/danila/projects/pro-competencies-docs
    source venv/bin/activate
    python RAG/tests/eval.py              # только retrieval (быстро)
    python RAG/tests/eval.py --full       # + генерация ответов GigaChat (медленно)
"""

import sys
import os
import argparse
import time

project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
os.chdir(project_root)
sys.path.insert(0, os.path.join(project_root, "RAG"))

from markdown_loader import load_dataset
from embeddings import get_embedding_model
from retrieval_system import HybridRetriever
from qdrant_client import QdrantClient
from qdrant_client.models import VectorParams, Distance, PointStruct
import uuid
import config

# ─────────────────────────────────────────────────────────
# Тест-кейсы: (запрос, ключевые слова в заголовке нужного документа)
# Хотя бы один из expected_keywords должен встретиться в title топ-k результатов
# ─────────────────────────────────────────────────────────
TEST_CASES = [
    # --- Первый курс ---
    {
        "query": "как выбрать проект на первом курсе",
        "expected_keywords": ["выбрать проект", "C2"],
        "category": "1 курс / выбор проекта",
    },
    {
        "query": "кто такой куратор проекта и что он делает",
        "expected_keywords": ["Куратор", "B2"],
        "category": "1 курс / роли",
    },
    {
        "query": "какие роли есть в команде проекта",
        "expected_keywords": ["Роль", "B1", "B3", "кто есть кто"],
        "category": "1 курс / роли",
    },
    {
        "query": "что такое MVP и зачем он нужен",
        "expected_keywords": ["MVP", "итеративн", "продукт", "A4"],
        "category": "1 курс / продукт",
    },
    {
        "query": "как проходят еженедельные встречи с куратором",
        "expected_keywords": ["еженедельн", "встреч", "C5"],
        "category": "1 курс / встречи",
    },
    {
        "query": "как использовать ИИ в проекте",
        "expected_keywords": ["ИИ", "искусственн", "C3"],
        "category": "1 курс / ИИ",
    },
    {
        "query": "первый контакт с куратором что написать",
        "expected_keywords": ["первый контакт", "C4"],
        "category": "1 курс / куратор",
    },
    # --- Проекты студенческой инициативы ---
    {
        "query": "что такое проект студенческой инициативы",
        "expected_keywords": ["студенческой инициативы", "СИ"],
        "category": "СИ-проекты",
    },
    {
        "query": "какие темы запрещены для проекта",
        "expected_keywords": ["запрещен", "темы"],
        "category": "СИ-проекты / темы",
    },
    {
        "query": "как подать заявку на проект",
        "expected_keywords": ["подать заявку", "форма заявки"],
        "category": "СИ-проекты / заявка",
    },
    # --- Преддипломная практика ---
    {
        "query": "что такое ВКР и из чего она состоит",
        "expected_keywords": ["ВКР", "A2", "A4"],
        "category": "ВКР",
    },
    {
        "query": "какие документы сдавать на преддипломной практике",
        "expected_keywords": ["документ", "сдача", "C1", "C2", "чеклист"],
        "category": "преддипломная / документы",
    },
    {
        "query": "минимальные условия зачёта по преддипломной практике",
        "expected_keywords": ["минимальн", "зачёт", "B4"],
        "category": "преддипломная / зачёт",
    },
    {
        "query": "отзыв руководителя практики как оформить",
        "expected_keywords": ["отзыв", "C7"],
        "category": "преддипломная / отзыв",
    },
    # --- Первый курс — доп. кейсы ---
    {
        "query": "что такое проектное обучение",
        "expected_keywords": ["проектн", "A1", "учебн"],
        "category": "1 курс / введение",
    },
    {
        "query": "что делает тимлид в команде",
        "expected_keywords": ["тимлид", "B3", "кто есть кто"],
        "category": "1 курс / тимлид",
    },
    {
        "query": "как работает итеративный подход к разработке",
        "expected_keywords": ["итератив", "MVP", "A4"],
        "category": "1 курс / итеративность",
    },
    {
        "query": "что будет если пропустить встречу с куратором",
        "expected_keywords": ["пропуск", "оценк", "нулев", "C5"],
        "category": "1 курс / санкции",
    },
    # --- СИ — доп. кейсы ---
    {
        "query": "кто может подать проект студенческой инициативы",
        "expected_keywords": ["студенческ", "инициатив", "подать"],
        "category": "СИ / кто подаёт",
    },
    {
        "query": "чем отличается СИ-проект от обычного",
        "expected_keywords": ["инициатив", "заказчик", "отличи"],
        "category": "СИ / отличия",
    },
    # --- Преддипломная — доп. кейсы ---
    {
        "query": "как связана преддипломная практика с ВКР",
        "expected_keywords": ["практик", "ВКР", "A1"],
        "category": "преддипломная / связь с ВКР",
    },
    {
        "query": "что входит в структуру ВКР",
        "expected_keywords": ["структур", "раздел", "A4", "A5"],
        "category": "преддипломная / структура ВКР",
    },
    # --- Негативные кейсы (бот не должен выдумывать) ---
    {
        "query": "сколько стоит обучение в УрФУ",
        "expected_keywords": [],
        "category": "негативный / нет в базе",
        "expect_no_match": True,
    },
    {
        "query": "расписание занятий на следующей неделе",
        "expected_keywords": [],
        "category": "негативный / нет в базе",
        "expect_no_match": True,
    },
    {
        "query": "как записаться в спортзал университета",
        "expected_keywords": [],
        "category": "негативный / нет в базе",
        "expect_no_match": True,
    },
    {
        "query": "где находится столовая в главном корпусе",
        "expected_keywords": [],
        "category": "негативный / нет в базе",
        "expect_no_match": True,
    },
]

K_VALUES = [1, 3, 5]


def keyword_hit(results, keywords):
    """True если хотя бы одно ключевое слово встречается в title любого результата."""
    if not keywords:
        return False
    for doc in results:
        title = doc.get("title", "").lower()
        text = doc.get("text", "").lower()
        for kw in keywords:
            if kw.lower() in title or kw.lower() in text:
                return True
    return False


def reciprocal_rank(results, keywords):
    """Обратный ранг первого релевантного документа."""
    if not keywords:
        return 0.0
    for i, doc in enumerate(results):
        title = doc.get("title", "").lower()
        text = doc.get("text", "").lower()
        for kw in keywords:
            if kw.lower() in title or kw.lower() in text:
                return 1.0 / (i + 1)
    return 0.0


def run_retrieval_eval(retriever, k_max=5):
    print("\n" + "=" * 70)
    print(f"ОЦЕНКА RETRIEVAL  (top-{k_max})")
    print("=" * 70)

    hits = {k: 0 for k in K_VALUES}
    rr_scores = []
    negative_ok = 0
    negative_total = 0

    for case in TEST_CASES:
        query = case["query"]
        keywords = case["expected_keywords"]
        expect_no_match = case.get("expect_no_match", False)
        category = case["category"]

        results = retriever.search_with_filters(query, k=k_max, alpha=0.6)

        if expect_no_match:
            negative_total += 1
            top_score = results[0]["score"] if results else 0
            matched = keyword_hit(results[:3], keywords) if keywords else False
            # Негативный кейс хорош если топ-1 score низкий (< 0.4)
            ok = top_score < 0.4
            if ok:
                negative_ok += 1
            status = "✅" if ok else "⚠️ "
            print(f"\n{status} [{category}]")
            print(f"   Q: {query}")
            print(f"   Топ-1 score: {top_score:.3f}  {'(низкий — хорошо)' if ok else '(высокий — проверь ответ)'}")
            print(f"   Топ-1 doc:   {results[0]['title'] if results else '—'}")
            continue

        rr = reciprocal_rank(results, keywords)
        rr_scores.append(rr)

        for k in K_VALUES:
            if keyword_hit(results[:k], keywords):
                hits[k] += 1

        top_titles = [r["title"] for r in results[:3]]
        status = "✅" if rr > 0 else "❌"
        print(f"\n{status} [{category}]")
        print(f"   Q: {query}")
        print(f"   RR: {rr:.2f}  |  Топ-3: {top_titles}")
        if rr == 0:
            print(f"   Ожидали: {keywords}")

    positive_total = len([c for c in TEST_CASES if not c.get("expect_no_match")])

    print("\n" + "=" * 70)
    print("ИТОГИ")
    print("=" * 70)
    for k in K_VALUES:
        pct = hits[k] / positive_total * 100
        bar = "█" * int(pct / 5) + "░" * (20 - int(pct / 5))
        print(f"  Hit@{k}: {hits[k]:2d}/{positive_total}  {pct:5.1f}%  {bar}")
    mrr = sum(rr_scores) / len(rr_scores) if rr_scores else 0
    print(f"  MRR:   {mrr:.3f}")
    if negative_total:
        print(f"  Негативные кейсы: {negative_ok}/{negative_total} корректных")

    return hits, mrr


def run_full_eval(retriever):
    from generator import get_llm_client, generate_rag_answer

    llm = get_llm_client()
    if not llm:
        print("GigaChat недоступен, пропускаем генерацию.")
        return

    FULL_QUERIES = [
        "Как выбрать проект на первом курсе?",
        "Какие документы нужно сдать на преддипломной практике?",
        "Что такое ВКР?",
        "Сколько стоит обучение в УрФУ?",  # негативный
    ]

    print("\n" + "=" * 70)
    print("ГЕНЕРАЦИЯ ОТВЕТОВ (GigaChat)")
    print("=" * 70)

    for query in FULL_QUERIES:
        print(f"\nВопрос: {query}")
        results = retriever.search_with_filters(query, k=4, alpha=0.6)
        t0 = time.time()
        answer = generate_rag_answer(llm, query, results)
        elapsed = time.time() - t0
        print(f"Ответ ({elapsed:.1f}с):\n{answer}\n")
        print("-" * 70)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--full", action="store_true", help="Запустить генерацию через GigaChat")
    args = parser.parse_args()

    print("Загрузка данных...")
    _, chunks_df = load_dataset()
    print(f"Чанков: {len(chunks_df)} из {chunks_df['file_path'].nunique()} файлов")

    print("Загрузка модели эмбеддингов...")
    embed_model = get_embedding_model()

    print("Подключение к локальной Qdrant...")
    LOCAL_DB_PATH = str(config.MODELS_DIR / "local_qdrant")
    qdrant = QdrantClient(path=LOCAL_DB_PATH)
    COLLECTION_NAME = "pro_docs_local"

    if not qdrant.collection_exists(COLLECTION_NAME):
        print("Коллекция не найдена, индексируем...")
        qdrant.create_collection(
            collection_name=COLLECTION_NAME,
            vectors_config=VectorParams(
                size=embed_model.get_sentence_embedding_dimension(),
                distance=Distance.COSINE,
            ),
        )
        texts = chunks_df["text"].tolist()
        embeddings = embed_model.encode(texts, batch_size=32, show_progress_bar=True, normalize_embeddings=True)
        points = []
        for i, row in chunks_df.iterrows():
            points.append(PointStruct(
                id=str(uuid.uuid4()),
                vector=embeddings[i].tolist(),
                payload={
                    "chunk_id": row["id"], "page_id": row["page_id"],
                    "text": row["text"], "title": row["title"],
                    "category": row["category"], "subcategory": row["subcategory"],
                },
            ))
        for i in range(0, len(points), 100):
            qdrant.upsert(COLLECTION_NAME, points[i:i+100])
        print("Готово.")
    else:
        count = qdrant.count(COLLECTION_NAME).count
        print(f"Используем существующую коллекцию ({count} векторов)")

    print("Инициализация ретривера...")
    retriever = HybridRetriever(qdrant, COLLECTION_NAME, embed_model, chunks_df)

    run_retrieval_eval(retriever, k_max=max(K_VALUES))

    if args.full:
        run_full_eval(retriever)


if __name__ == "__main__":
    main()
