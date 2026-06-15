import numpy as np
from rank_bm25 import BM25Okapi
import nltk
from nltk.tokenize import word_tokenize
from typing import List, Dict, Optional
import warnings
from qdrant_client.models import Filter, FieldCondition, MatchValue
import config

warnings.filterwarnings('ignore', category=UserWarning, module='nltk')

def check_nltk_resources():
    resources = ['punkt', 'punkt_tab']
    for res in resources:
        try:
            nltk.data.find(f'tokenizers/{res}')
        except LookupError:
            print(f"Скачивание ресурса NLTK: {res}...")
            nltk.download(res, quiet=True)

check_nltk_resources()

class HybridRetriever:
    def __init__(self, qdrant_client, collection_name: str, embedding_model, docs_df):
        self.client = qdrant_client
        self.collection_name = collection_name
        self.embedding_model = embedding_model
        self.docs_df = docs_df
        self.normalize_embeddings = getattr(config, 'NORMALIZE_EMBEDDINGS', True)
        
        print("Построение индекса BM25...")
        self._init_bm25()
        print("✅ Ретривер инициализирован (Лёгкая версия, без реранкера)")

    def _init_bm25(self):
        try:
            tokenized_corpus = []
            empty_docs = 0
            for text in self.docs_df['text']:
                tokens = self._tokenize(text)
                if not tokens:
                    empty_docs += 1
                tokenized_corpus.append(tokens)
                
            if empty_docs > 0:
                print(f"{empty_docs} документов не содержат текста для токенизации")
                
            if not tokenized_corpus or all(len(tokens) == 0 for tokens in tokenized_corpus):
                self.bm25 = None
                self.doc_ids = []
                self.doc_dict = {}
            else:
                self.bm25 = BM25Okapi(tokenized_corpus)
                self.doc_ids = self.docs_df['id'].tolist()
                self.doc_dict = {
                    row['id']: {'page_id': row['page_id'], 'text': row['text'], 'title': row.get('title', ''),
                        'category': row.get('category', ''), 'subcategory': row.get('subcategory', '')}
                    for _, row in self.docs_df.iterrows()
                }
        except Exception as e:
            print(f"Ошибка при построении BM25: {e}")
            self.bm25 = None
            self.doc_ids = []
            self.doc_dict = {}

    def _tokenize(self, text):
        try:
            if not text or not isinstance(text, str):
                return []
            return word_tokenize(text.lower())
        except Exception:
            return text.lower().split()

    def _create_qdrant_filter(self, category, subcategory):
        conditions = []
        if category:
            conditions.append(FieldCondition(key="category", match=MatchValue(value=category)))
        if subcategory:
            conditions.append(FieldCondition(key="subcategory", match=MatchValue(value=subcategory)))
        if conditions:
            return Filter(must=conditions)
        return None

    def _get_document_by_id(self, doc_id):
        return self.doc_dict.get(doc_id, {'page_id': 'unknown', 'text': '', 'title': '', 'category': '', 'subcategory': ''})

    def _normalize_scores(self, scores):
        if len(scores) == 0:
            return scores
        min_score = np.min(scores)
        max_score = np.max(scores)
        if max_score - min_score == 0:
            return np.zeros_like(scores)
        return (scores - min_score) / (max_score - min_score)

    def _vector_search_qdrant(self, query_vector, qdrant_filter=None, limit=config.DEFAULT_TOP_K):
        try:
            response = self.client.query_points(
                collection_name=self.collection_name, query=query_vector,
                query_filter=qdrant_filter, limit=limit, with_payload=True
            )
            return response.points if hasattr(response, 'points') else []
        except Exception as e:
            print(f"Ошибка при запросе к Qdrant: {e}")
            return []

    def search(self, query, k=config.DEFAULT_TOP_K, alpha=0.5, category=None, subcategory=None):
        try:
            query_vector = self.embedding_model.encode(query, normalize_embeddings=self.normalize_embeddings).tolist()
            qdrant_filter = self._create_qdrant_filter(category, subcategory)
            vector_results = self._vector_search_qdrant(query_vector=query_vector, qdrant_filter=qdrant_filter, limit=k)
            
            vec_scores = {}
            vec_docs_info = {}
            for point in vector_results:
                doc_id = point.payload['chunk_id']
                vec_scores[doc_id] = point.score
                vec_docs_info[doc_id] = {
                    'text': point.payload['text'], 'page_id': point.payload['page_id'],
                    'title': point.payload.get('title', ''), 'category': point.payload.get('category', ''),
                    'subcategory': point.payload.get('subcategory', '')
                }
                
            kw_scores = {}
            if self.bm25 and self.doc_ids:
                tokenized_query = self._tokenize(query)
                if tokenized_query:
                    bm25_raw_scores = self.bm25.get_scores(tokenized_query)
                    bm25_norm = self._normalize_scores(bm25_raw_scores)
                    top_bm25_indices = np.argsort(bm25_norm)[::-1][:k]
                    for idx in top_bm25_indices:
                        doc_id = self.doc_ids[idx]
                        kw_scores[doc_id] = float(bm25_norm[idx])
                        
            all_candidates = set(vec_scores.keys()) | set(kw_scores.keys())
            final_scored_docs = []
            
            for doc_id in all_candidates:
                v_score = vec_scores.get(doc_id, 0.0)
                k_score = kw_scores.get(doc_id, 0.0)
                final_score = (alpha * v_score) + ((1 - alpha) * k_score)
                doc_info = vec_docs_info.get(doc_id, self._get_document_by_id(doc_id))
                
                final_scored_docs.append({
                    "id": doc_id, "text": doc_info['text'], "page_id": doc_info['page_id'],
                    "title": doc_info['title'], "category": doc_info['category'], "subcategory": doc_info['subcategory'],
                    "score": final_score, "vector_score": v_score, "bm25_score": k_score
                })
                
            final_scored_docs.sort(key=lambda x: x['score'], reverse=True)
            return final_scored_docs[:k]
            
        except Exception as e:
            print(f"Ошибка в поиске: {e}")
            return []

    def search_with_filters(self, query, k=config.DEFAULT_TOP_K, alpha=0.5, category=None, subcategory=None):
        return self.search(query=query, k=k, alpha=alpha, category=category, subcategory=subcategory)