import os
from sentence_transformers import SentenceTransformer
from config import EMBEDDING_MODEL_NAME, MODELS_DIR

_model = None

def get_embedding_model():
    """Загружает модель эмбеддингов (RoSBERTa)"""
    global _model
    if _model is None:
        model_path = MODELS_DIR / "embedding_model"
        
        if model_path.exists():
            print(f"Загрузка модели из кэша: {model_path}")
            _model = SentenceTransformer(str(model_path))
        else:
            print(f"Загрузка модели {EMBEDDING_MODEL_NAME} из HuggingFace...")
            print("(первый раз скачается ~1.6 ГБ, потом из кэша)")
            _model = SentenceTransformer(EMBEDDING_MODEL_NAME, token=os.getenv("HF_TOKEN"))
            
            # Сохраняем в локальный кэш
            os.makedirs(model_path, exist_ok=True)
            _model.save(str(model_path))
            print(f"Модель сохранена в {model_path}")
    
    return _model