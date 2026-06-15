import os
import urllib.parse
import re
from gigachat import GigaChat
from gigachat.models import Chat, Messages, MessagesRole


GIGACHAT_CREDENTIALS = os.getenv("GIGACHAT_CREDENTIALS", "MDE5YzhhMzMtZDUxOC03NDJjLWJiYTEtNDU3YTk2MzhlZjk0OmM5YWU1YTRlLTZjMDItNDFmYS1iYThiLWVkZjYzNjhiNjc3OA==")
GIGACHAT_SCOPE = "GIGACHAT_API_PERS"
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

SYSTEM_PROMPT = """Ты — умный ИИ-ассистент базы знаний проектного практикума УрФУ.
Отвечай на вопросы, используя ТОЛЬКО информацию из предоставленных источников.

КАК ОТВЕЧАТЬ:
1. Пиши понятным языком, выделяй **жирным** ключевые моменты.
2. Указывай номер источника в квадратных скобках: [1], [2].
3. Если используешь несколько источников: [1][2].
4. НЕ выводи список источников в конце — система добавит сама.

ВАЖНО:
- Отвечай СТРОГО на основе источников. ЗАПРЕЩЕНО добавлять роли, правила, сроки или любые факты из общих знаний, которых нет в источниках.
- Если вопрос можно трактовать по-разному (например, для 1 курса и для 2-3 курса), дай ответ для ВСЕХ вариантов или уточни у студента.
- Если в источниках есть частичная информация — дай то, что есть, и укажи что остальное стоит уточнить у организаторов.
- Если информации совсем нет в источниках — скажи: "По этому вопросу информации в базе знаний пока нет. Задай вопрос напрямую в поддержку: [@ProjectPracticBot](https://t.me/ProjectPracticBot) в Telegram."

ОБЩЕНИЕ:
- На приветствие отвечай дружелюбно: "Привет! Я бот базы знаний проектного практикума УрФУ. Задавай вопросы — помогу разобраться! 😊"
- На благодарность: "Рад помочь! Если будут ещё вопросы — обращайся."
- На вопрос "что ты умеешь": "Я помогаю студентам разобраться в проектном практикуме: как выбрать проект, какие роли в команде, дедлайны и многое другое. Спрашивай!"
"""

def generate_rag_answer(llm_client, question, context_items):
    if not llm_client:
        return "LLM недоступна."
    
    BASE_URL = "https://студенту.прокомпетенции.рф"
    
    sources_dict = {}
    source_counter = 1
    
    for item in context_items:
        # ИСПРАВЛЕНИЕ 1: Берем subcategory (например, "02-Проекты студенческой инициативы")
        subcategory = item.get('subcategory', '')
        title_raw = item.get('title', '')
        
        # Кодируем название файла
        title_encoded = urllib.parse.quote(title_raw)
        
        # Формируем правильный URL, минуя папку 'students'
        if subcategory:
            subcat_encoded = urllib.parse.quote(subcategory)
            url = f"{BASE_URL}/{subcat_encoded}/{title_encoded}"
        else:
            url = f"{BASE_URL}/{title_encoded}"
        
        if url not in sources_dict:
            display_text = re.sub(r'^[A-Z0-9]+-', '', title_raw).replace('-', ' ')
            sources_dict[url] = {
                'id': source_counter,
                'display_text': display_text,
                'chunks': []
            }
            source_counter += 1
        
        sources_dict[url]['chunks'].append(item['text'])

    formatted_context = ""
    for url, data in sources_dict.items():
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
            for url, data in sources_dict.items():
                if f"[{data['id']}]" in answer:
                    # ИСПРАВЛЕНИЕ 2: Ставим цифру перед ссылкой вместо тире
                    used_sources.append(f"{data['id']}. [{data['display_text']}]({url})")
            
            no_info = "информации в базе знаний пока нет" in answer or "К сожалению" in answer
            conversational = (
                answer.strip().startswith("Привет") or
                "Рад помочь" in answer or
                "Я помогаю студентам" in answer
            )

            if not used_sources and sources_dict and not no_info and not conversational:
                first_url = list(sources_dict.keys())[0]
                first_data = sources_dict[first_url]
                used_sources.append(f"{first_data['id']}. [{first_data['display_text']}]({first_url})")

            if used_sources and not no_info and not conversational:
                title = "**📚 Источник:**\n" if len(used_sources) == 1 else "**📚 Источники:**\n"
                answer += f"\n\n---\n{title}" + "\n".join(used_sources)
                
            return answer
        else:
            return "Получен пустой ответ от GigaChat"
    except Exception as e:
        return f"Ошибка генерации ответа: {e}"