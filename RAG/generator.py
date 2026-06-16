import os
import re
from gigachat import GigaChat
from gigachat.models import Chat, Messages, MessagesRole

GIGACHAT_CREDENTIALS = os.getenv("GIGACHAT_CREDENTIALS")
GIGACHAT_SCOPE = os.getenv("GIGACHAT_SCOPE", "GIGACHAT_API_PERS")
GIGACHAT_MODEL = "GigaChat"
GIGACHAT_VERIFY_SSL = False

def get_llm_client():
    try:
        client = GigaChat(
            credentials=GIGACHAT_CREDENTIALS,
            scope=GIGACHAT_SCOPE,
            model=GIGACHAT_MODEL,
            verify_ssl_certs=GIGACHAT_VERIFY_SSL,
            timeout=60.0,
            max_retries=3
        )
        return client
    except Exception as e:
        print(f"Ошибка инициализации GigaChat: {e}")
        return None

SYSTEM_PROMPT = """Ты — умный ИИ-ассистент базы знаний.
Отвечай на вопросы, используя ТОЛЬКО информацию из предоставленных источников.

КАК ОТВЕЧАТЬ:
1. Пиши понятным языком, выделяй **жирным** ключевые моменты.
2. Указывай номер источника в квадратных скобках: [1], [2].
3. Если используешь несколько источников: [1][2].
4. НЕ выводи список источников в конце — система добавит сама.

ВАЖНО:
- Отвечай СТРОГО на основе источников. ЗАПРЕЩЕНО добавлять факты из общих знаний, которых нет в источниках.
- Если информации совсем нет в источниках — честно скажи об этом.
- Если в источниках есть частичная информация — дай то, что есть.

ОБЩЕНИЕ:
- На приветствие отвечай дружелюбно.
- На благодарность: "Рад помочь! Если будут ещё вопросы — обращайся."
- На вопрос "что ты умеешь": "Я помогаю находить информацию в базе знаний. Просто задай вопрос!"
"""

def generate_rag_answer(llm_client, question, context_items):
    if not llm_client:
        return "LLM недоступна."

    sources_dict = {}
    source_counter = 1

    for item in context_items:
        title_raw = item.get('title', '')
        subcategory = item.get('subcategory', '')
        key = f"{subcategory}/{title_raw}" if subcategory else title_raw

        if key not in sources_dict:
            display_text = re.sub(r'^[A-Z0-9]+-', '', title_raw).replace('-', ' ')
            sources_dict[key] = {
                'id': source_counter,
                'display_text': display_text,
                'chunks': []
            }
            source_counter += 1

        sources_dict[key]['chunks'].append(item['text'])

    formatted_context = ""
    for key, data in sources_dict.items():
        formatted_context += f"ИСТОЧНИК [{data['id']}]:\n"
        formatted_context += "\n...\n".join(data['chunks'])
        formatted_context += "\n\n"

    messages = [
        Messages(role=MessagesRole.SYSTEM, content=SYSTEM_PROMPT),
        Messages(role=MessagesRole.USER, content=f"ИСТОЧНИКИ:\n{formatted_context}\nВОПРОС: {question}")
    ]

    try:
        chat = Chat(messages=messages)
        response = llm_client.chat(chat)
        if response and response.choices:
            answer = response.choices[0].message.content

            used_sources = []
            for key, data in sources_dict.items():
                if f"[{data['id']}]" in answer:
                    used_sources.append(f"{data['id']}. {data['display_text']}")

            no_info = "информации" in answer and "нет" in answer
            conversational = answer.strip().startswith("Привет") or "Рад помочь" in answer

            if used_sources and not no_info and not conversational:
                title = "**📚 Источник:**\n" if len(used_sources) == 1 else "**📚 Источники:**\n"
                answer += f"\n\n---\n{title}" + "\n".join(used_sources)

            return answer
        else:
            return "Получен пустой ответ от GigaChat"
    except Exception as e:
        return f"Ошибка генерации ответа: {e}"
