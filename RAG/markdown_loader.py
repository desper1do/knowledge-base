import re
import pandas as pd
from pathlib import Path
from typing import List, Dict
import frontmatter
from langchain_text_splitters import RecursiveCharacterTextSplitter
from config import STUDENTS_DIR

def extract_metadata_from_path(file_path, base_dir):
    relative_path = file_path.relative_to(base_dir.parent)
    parts = relative_path.parts
    return {
        "category": parts[0], 
        "subcategory": parts[1] if len(parts) > 2 else "", 
        "filename": file_path.stem,
        "full_path": str(relative_path), 
        "file_type": "markdown"
    }

def clean_markdown_text(text):
    # Убираем картинки, ссылки и лишние символы
    text = re.sub(r'\[([^\]]+)\]\([^\)]+\)', r'\1', text)
    text = re.sub(r'!\[[^\]]*\]\([^\)]+\)', '', text)
    text = re.sub(r'^#+\s+', '', text, flags=re.MULTILINE)
    text = re.sub(r'\*\*([^*]+)\*\*', r'\1', text)
    text = re.sub(r'`[^`]+`', '', text)
    text = re.sub(r'```.*?```', '', text, flags=re.DOTALL)
    text = '\n'.join(line.strip() for line in text.split('\n'))
    return text.strip()

def find_md_files(directory):
    md_files = []
    for file_path in directory.rglob("*.md"):
        # 1. Сразу отсекаем файлы с подчеркиванием (черновики)
        if file_path.name.startswith('_'):
            continue
            
        parts = file_path.parts
        # 2. Отсекаем мусорные папки
        if any(p in parts for p in {'.vitepress', 'public', '.obsidian', '.github', 'drafts', 'Заметки на проработку'}):
            continue
            
        # 3. СТРОГИЙ ФИЛЬТР: Берем только из "О базе знаний" или папок с номерами "01-", "02-" и т.д.
        try:
            rel_path = file_path.relative_to(directory)
            if len(rel_path.parts) > 0:
                top_folder = rel_path.parts[0]
                if re.match(r'^\d+-', top_folder) or top_folder == "О базе знаний":
                    md_files.append(file_path)
        except Exception:
            pass
            
    return md_files

def load_markdown_files():
    all_docs = []
    doc_id = 0
    print("Поиск официальных .md файлов...")
    
    # Ищем ТОЛЬКО в папке students (игнорируем partners и organizators для чистоты студенческого бота)
    md_files = find_md_files(STUDENTS_DIR)
    print(f"Найдено {len(md_files)} чистовиков.")
    
    for file_path in md_files:
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                post = frontmatter.load(f)
                content = post.content
                metadata = post.metadata
                
            if not content:
                with open(file_path, 'r', encoding='utf-8') as f:
                    content = f.read()
                metadata = {}
                
            cleaned_text = clean_markdown_text(content)
            path_metadata = extract_metadata_from_path(file_path, STUDENTS_DIR)
            full_metadata = {**path_metadata, **metadata}
            
            all_docs.append({
                "doc_id": doc_id, 
                "page_id": f"students_{doc_id}",
                "title": file_path.stem,
                "category": path_metadata["category"],
                "subcategory": path_metadata["subcategory"], 
                "file_path": str(file_path), 
                "text": cleaned_text, # Добавил поле text для совместимости
                "metadata": str(full_metadata)
            })
            doc_id += 1
        except Exception as e:
            print(f"Ошибка при чтении {file_path}: {e}")
            
    docs_df = pd.DataFrame(all_docs)
    return docs_df

def chunk_documents(docs_df: pd.DataFrame) -> pd.DataFrame:
    # ИДЕАЛЬНЫЙ РАЗМЕР ДЛЯ RAG: 1000 символов, перекрытие 200
    text_splitter = RecursiveCharacterTextSplitter(
        separators=["\n## ", "\n### ", "\n\n", "\n", ". ", " "], 
        chunk_size=1000, 
        chunk_overlap=200,
        length_function=len
    )
    chunk_records = []
    for _, row in docs_df.iterrows():
        cleaned_text = row["text"]
        if not cleaned_text or len(cleaned_text.strip()) < 50:
            continue
            
        chunks = text_splitter.split_text(cleaned_text)
        for i, chunk_text in enumerate(chunks):
            chunk_records.append({
                "id": f"{row['page_id']}_{i}", 
                "page_id": row['page_id'], 
                "text": chunk_text,
                "title": row["title"], 
                "category": row["category"], 
                "subcategory": row["subcategory"],
                "file_path": row["file_path"]
            })
    return pd.DataFrame(chunk_records)

def load_dataset():
    docs_df = load_markdown_files()
    chunks_df = chunk_documents(docs_df)
    print(f"Готово: {len(chunks_df)} чанков из {len(docs_df)} документов.")
    return pd.DataFrame(), chunks_df