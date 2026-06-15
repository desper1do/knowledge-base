import os
from pathlib import Path

BASE_DIR = Path(__file__).parent.parent
DATA_DIR = BASE_DIR
MODELS_DIR = BASE_DIR / "RAG" / "models"

# Эмбеддинги — локальная модель
EMBEDDING_MODEL_NAME = "ai-forever/ru-en-RoSBERTa"  # 1.6 ГБ
NORMALIZE_EMBEDDINGS = True

# Поиск
DEFAULT_TOP_K = 5

# Директории с контентом
ORGANIZATORS_DIR = DATA_DIR / "organizators"
PARTNERS_DIR = DATA_DIR / "partners"
STUDENTS_DIR = DATA_DIR / "students"

# GigaChat
GIGACHAT_CREDENTIALS = os.getenv("GIGACHAT_CREDENTIALS")
GIGACHAT_SCOPE = os.getenv("GIGACHAT_SCOPE", "GIGACHAT_API_PERS")
GIGACHAT_VERIFY_SSL = False

# Qdrant (опционально — для облачного режима)
QDRANT_HOST = os.getenv("QDRANT_HOST")
QDRANT_PORT = 6333
QDRANT_API_KEY = os.getenv("QDRANT_API_KEY")
COLLECTION_NAME = os.getenv("QDRANT_COLLECTION", "knowledge-base")
