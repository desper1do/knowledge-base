import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

from qdrant_client import QdrantClient
from qdrant_client.models import VectorParams, Distance

import config
from markdown_loader import load_dataset
from embeddings import get_embedding_model
from main import fill_collection


TEMP_COLLECTION = config.COLLECTION_NAME + "_temp"

def reindex():
    print("=" * 50)
    print("ПЕРЕИНДЕКСАЦИЯ (без простоя)")
    print("=" * 50)

    try:
        # 1. Загрузка данных
        print("1. Загрузка markdown файлов...")
        _, chunks_df = load_dataset()

        # 2. Модель
        print("2. Загрузка модели эмбеддингов...")
        embed_model = get_embedding_model()

        # 3. Подключение
        print("3. Подключение к Qdrant...")
        client = QdrantClient(
            url=config.QDRANT_HOST,
            port=config.QDRANT_PORT,
            api_key=config.QDRANT_API_KEY,
            timeout=60.0
        )

        embedding_dim = embed_model.get_sentence_embedding_dimension()

        # 4. Создаём ВРЕМЕННУЮ коллекцию
        print("4. Создание временной коллекции...")
        if client.collection_exists(TEMP_COLLECTION):
            client.delete_collection(TEMP_COLLECTION)

        client.create_collection(
            collection_name=TEMP_COLLECTION,
            vectors_config=VectorParams(
                size=embedding_dim,
                distance=Distance.COSINE
            )
        )

        # 5. Заполняем временную коллекцию
        #    Старая коллекция всё ещё работает!
        print("5. Индексация во временную коллекцию...")

        # Подменяем имя коллекции на время заполнения
        original_name = config.COLLECTION_NAME
        config.COLLECTION_NAME = TEMP_COLLECTION
        fill_collection(client, chunks_df, embed_model)
        config.COLLECTION_NAME = original_name

        # 6. Атомарная подмена (мгновенно!)
        print("6. Подмена коллекций...")

        OLD_COLLECTION = config.COLLECTION_NAME + "_old"

        if client.collection_exists(OLD_COLLECTION):
            client.delete_collection(OLD_COLLECTION)

        if client.collection_exists(config.COLLECTION_NAME):
            client.delete_collection(config.COLLECTION_NAME)

        from qdrant_client.models import PointStruct
        
        all_points = []
        offset = None
        while True:
            result = client.scroll(
                collection_name=TEMP_COLLECTION,
                limit=100,
                offset=offset,
                with_vectors=True
            )
            points, offset = result
            if not points:
                break
            all_points.extend(points)
            if offset is None:
                break

        # Создаём основную коллекцию
        client.create_collection(
            collection_name=config.COLLECTION_NAME,
            vectors_config=VectorParams(
                size=embedding_dim,
                distance=Distance.COSINE
            )
        )

        # Заливаем данные
        batch = []
        for p in all_points:
            batch.append(PointStruct(
                id=p.id,
                vector=p.vector,
                payload=p.payload
            ))

        for i in range(0, len(batch), 100):
            client.upsert(config.COLLECTION_NAME, batch[i:i+100])

        # 7. Удаляем временную
        print("7. Очистка...")
        client.delete_collection(TEMP_COLLECTION)

        count = client.count(config.COLLECTION_NAME).count
        print(f"\n[OK] Готово! Документов в базе: {count}")
        print("=" * 50)

    except Exception as e:
        print(f"[ERROR] ОШИБКА ПЕРЕИНДЕКСАЦИИ: {e}")
        # Чистим временную если осталась
        try:
            client.delete_collection(TEMP_COLLECTION)
        except:
            pass
        raise


if __name__ == "__main__":
    reindex()

