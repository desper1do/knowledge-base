"""
Тестирование метрик качества RAG (MRR@10).
Прогоняет тестовые вопросы и проверяет находит ли система правильные документы.
"""

import pandas as pd
from qdrant_client import QdrantClient
import config
from embeddings import get_embedding_model

# Тестовые вопросы (добавь больше по каждому файлу)
TEST_QUESTIONS = [
    {
        "question": "Как выбрать проект на первом курсе?",
        "expected_file": "C2-Как выбрать проект — 1 курс, весна 2026"
    },
    {
        "question": "Что такое проект студенческой инициативы?",
        "expected_file": "1-Что такое проект студенческой инициативы"
    },
    {
        "question": "Какие темы запрещены для проектов?",
        "expected_file": "6-Какие темы запрещены"
    },
    {
        "question": "Кто такой куратор проекта?",
        "expected_file": "B2-Роль Куратор проекта"
    },
    {
        "question": "Сколько человек должно быть в команде?",
        "expected_file": "C1-Как будет проходить работа над проектом — весна 2026, 1 курс"
    },
    {
        "question": "Что такое MVP?",
        "expected_file": "A4 - Как делать продукт в проектном практикуме MVP и итеративность"
    },
    {
        "question": "Какие роли есть в проектном обучении?",
        "expected_file": "B3-Кто есть кто в проектном обучении"
    },
    {
        "question": "Как подать заявку на проект студенческой инициативы?",
        "expected_file": "2-Форма заявки на проект СИ"
    },
]


def search(query, client, embed_model):
    """Поиск по Qdrant (актуальный API)"""
    from qdrant_client.models import models

    query_embedding = embed_model.encode(
        query,
        normalize_embeddings=config.NORMALIZE_EMBEDDINGS
    ).tolist()

    # Новый API — query_points
    results = client.query_points(
        collection_name=config.COLLECTION_NAME,
        query=query_embedding,
        limit=10
    )

    docs = []
    for hit in results.points:
        docs.append({
            "text": hit.payload["text"],
            "title": hit.payload.get("title", ""),
            "score": hit.score
        })

    return docs


def calculate_mrr(test_questions, client, embed_model):
    """Вычисляет Mean Reciprocal Rank"""
    reciprocal_ranks = []
    results = []
    
    for item in test_questions:
        question = item["question"]
        expected = item["expected_file"]
        
        # Поиск
        docs = search(question, client, embed_model)
        
        # Ищем позицию правильного документа
        rank = None
        for i, doc in enumerate(docs, 1):
            if expected in doc['title']:
                rank = i
                break
        
        rr = 1 / rank if rank else 0
        reciprocal_ranks.append(rr)
        
        results.append({
            "question": question,
            "expected": expected,
            "found_at": rank if rank else "Not found",
            "reciprocal_rank": rr
        })
    
    mrr = sum(reciprocal_ranks) / len(reciprocal_ranks)
    
    return mrr, pd.DataFrame(results)


def main():
    print("=== Тестирование метрик RAG ===\n")
    
    # 1. Подключение
    print("Загрузка модели эмбеддингов...")
    embed_model = get_embedding_model()
    
    print("Подключение к Qdrant...")
    qdrant = QdrantClient(
        url=config.QDRANT_HOST,
        port=config.QDRANT_PORT,
        api_key=config.QDRANT_API_KEY,
        timeout=60.0
    )
    
    doc_count = qdrant.count(config.COLLECTION_NAME).count
    print(f"Документов в базе: {doc_count}\n")
    
    if doc_count == 0:
        print("База пуста! Сначала запусти main.py для индексации.")
        return
    
    # 2. Расчёт метрики
    print(f"Прогон {len(TEST_QUESTIONS)} тестовых вопросов...\n")
    mrr, results_df = calculate_mrr(TEST_QUESTIONS, qdrant, embed_model)
    
    # 3. Результаты
    print("="*70)
    print(f"📊 MRR@10: {mrr:.3f}")
    print("="*70)
    print()
    
    # Детальная таблица
    print(results_df.to_string(index=False))
    print()
    
    # 5. Анализ
    not_found = len(results_df[results_df['found_at'] == 'Not found'])
    top3 = len(results_df[results_df['found_at'].apply(lambda x: isinstance(x, int) and x <= 3)])
    
    print(f"\n📈 Статистика:")
    print(f"  • Найдено в топ-3: {top3}/{len(TEST_QUESTIONS)}")
    print(f"  • Не найдено: {not_found}/{len(TEST_QUESTIONS)}")
    
    if mrr >= 0.8:
        print(f"  • ✅ Отличное качество!")
    elif mrr >= 0.6:
        print(f"  • 🟢 Хорошее качество")
    elif mrr >= 0.4:
        print(f"  • 🟡 Среднее качество")
    else:
        print(f"  • 🔴 Требуется улучшение")


if __name__ == "__main__":
    main()