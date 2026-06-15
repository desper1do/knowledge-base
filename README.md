# Knowledge Base

Шаблон базы знаний для образовательных организаций и проектных практикумов. Включает VitePress-портал для студентов и RAG-систему для ответов на вопросы по содержимому базы.

## Архитектура

```
knowledge-base/
  students/          # VitePress портал для студентов
  RAG/               # FastAPI сервер с RAG-пайплайном
  content/           # Пример структуры контента (Markdown)
  styles/            # Общие стили
```

**Контент пишется в Markdown** — удобно редактировать через Obsidian.  
**RAG-система** автоматически индексирует все `.md` файлы и позволяет задавать вопросы через API.  
**Автоперeиндексация** — при обновлении контента через git pull сервер перестраивает индекс через webhook.

## Стек

| Компонент | Технология |
|-----------|------------|
| Фронтенд | VitePress + Vue 3 |
| RAG API | FastAPI + Python |
| Векторная БД | Qdrant (локальный или облачный) |
| Эмбеддинги | `ai-forever/ru-en-RoSBERTa` |
| LLM | GigaChat (Sber) |
| Контент | Obsidian Markdown |

## Быстрый старт

### 1. Фронтенд

```bash
npm install
npm run dev:students   # http://localhost:5173
```

### 2. RAG сервер

```bash
cd RAG
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements.txt

cp ../.env.example ../.env
# Заполни .env своими ключами

python api.py  # http://localhost:8000
```

### 3. API эндпоинты

| Метод | Путь | Описание |
|-------|------|----------|
| POST | `/api/chat` | Вопрос к базе знаний |
| POST | `/reload` | Принудительная переиндексация |
| GET | `/health` | Статус сервера |

```bash
curl -X POST http://localhost:8000/api/chat \
  -H "Content-Type: application/json" \
  -d '{"query": "Что такое проектный практикум?"}'
```

## Добавление контента

Добавляй `.md` файлы в папку `students/`. RAG автоматически подхватит их при перезапуске или вызове `/reload`.

Файлы начинающиеся с `_` и папки `drafts/` игнорируются VitePress (можно хранить черновики).

## Деплой

В репо есть `RAG/webhook.py` — сервер, который принимает GitHub webhook и запускает `git pull` + `/reload` автоматически.

## Автор

Насибулин Данила — [desper1do](https://github.com/desper1do)
