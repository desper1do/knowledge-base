import mlflow
import time
import os
import math
import pandas as pd
import numpy as np
from typing import List, Dict, Tuple
from enum import Enum
from tqdm import tqdm
import config


class SearchMethod(str, Enum):
    BM25 = "bm25"
    VECTOR = "vector"
    WEIGHTED_SUM = "weighted_sum"
    RRF = "rrf"
    VECTOR_MMR = "vector_mmr"

class RerankerMethod(str, Enum):
    NONE = "none"
    BGE_RERANKER = "bge_reranker"

EXPERIMENT_CONFIGS = [
    {"method": SearchMethod.BM25, "alpha": 0.0, "reranker": RerankerMethod.NONE},
    {"method": SearchMethod.VECTOR, "alpha": 1.0, "reranker": RerankerMethod.NONE},
    {"method": SearchMethod.WEIGHTED_SUM, "alpha": 0.6, "reranker": RerankerMethod.NONE},
    {"method": SearchMethod.WEIGHTED_SUM, "alpha": 0.6, "reranker": RerankerMethod.BGE_RERANKER},
    {"method": SearchMethod.RRF, "alpha": None, "reranker": RerankerMethod.NONE},
    {"method": SearchMethod.VECTOR_MMR, "alpha": None, "reranker": RerankerMethod.NONE},
]

class RAGMetrics:
    @staticmethod
    def calculate_metrics(results, true_page_id, k = 10):
        metrics = {f"mrr_{k}": 0.0, f"ndcg_{k}": 0.0, f"hit_rate_{k}": 0.0}
        true_page_id = int(true_page_id)
        top_k = results[:k]
        top_ids = [int(item['page_id']) for item in top_k]
        if true_page_id in top_ids:
            metrics[f"hit_rate_{k}"] = 1.0
            rank = top_ids.index(true_page_id) + 1
            metrics[f"mrr_{k}"] = 1.0 / rank
            metrics[f"ndcg_{k}"] = 1.0 / math.log2(rank + 1)
        return metrics

    @staticmethod
    def get_chunk_stats(docs_df):
        if 'text' not in docs_df.columns:
            return {}
        lengths = docs_df['text'].apply(len)
        return {"total_chunks": len(docs_df), "avg_len": lengths.mean()}

class RAGExperimentRunner:
    def __init__(self):
        try:
            os.environ['MLFLOW_TRACKING_USERNAME'] = config.MLFLOW_USER
            os.environ['MLFLOW_TRACKING_PASSWORD'] = config.MLFLOW_PASSWORD
            mlflow.set_tracking_uri(config.MLFLOW_TRACKING_URI)
            mlflow.set_experiment(config.EXPERIMENT_NAME)
            self.mlflow_client = mlflow.tracking.MlflowClient()
            print(f"MLflow connected to {config.EXPERIMENT_NAME}")
        except Exception as e:
            print(f"MLflow init failed: {e}")
            self.mlflow_client = None

    def run_dataset_experiment(self, dataset_name, questions_df, retriever, docs_df: pd.DataFrame):
        if self.mlflow_client is None: return
        print(f"Вопросов: {len(questions_df)}")
        chunk_stats = RAGMetrics.get_chunk_stats(docs_df)
        for cfg in EXPERIMENT_CONFIGS:
            method_name = cfg['method'].value
            if cfg['reranker'] != RerankerMethod.NONE:
                method_name += "+rerank"
            run_name = f"{method_name}_a{cfg['alpha']}"
            print(f"\n>> Start: {run_name} ...")
            with mlflow.start_run(run_name=run_name):
                mlflow.log_params({"method": cfg['method'].value, "alpha": cfg['alpha'], "reranker": cfg['reranker'].value,
                    "dataset_size": len(questions_df)
                })
                mlflow.log_metrics(chunk_stats)
                metrics, latency_ms = self._evaluate_loop(retriever, questions_df, cfg, k=10)
                final_metrics = {"mrr_10": metrics["mrr_10"], "hit_rate_10": metrics["hit_rate_10"],
                    "ndcg_10": metrics["ndcg_10"], "latency_ms_p95": latency_ms, "latency_sec_p95": latency_ms / 1000.0
                }
                mlflow.log_metrics(final_metrics)
                print(
                    f"[DONE] MRR: {final_metrics['mrr_10']:.3f} HitRate: {final_metrics['hit_rate_10']:.3f} Time: {final_metrics['latency_sec_p95']:.2f}s")

    def _evaluate_loop(self, retriever, q_df, cfg, k=10):
        total_metrics = {"mrr_10": 0.0, "ndcg_10": 0.0, "hit_rate_10": 0.0}
        latencies = []
        for _, row in tqdm(q_df.iterrows(), total=len(q_df), leave=False):
            question = row['question']
            true_id = row['page_id']
            start = time.time()
            results = retriever.search_with_method(question, cfg['method'].value, k=k, alpha=cfg['alpha'],
                use_reranker=(cfg['reranker'] == RerankerMethod.BGE_RERANKER)
            )
            latencies.append((time.time() - start) * 1000)
            single_metrics = RAGMetrics.calculate_metrics(results, true_id, k)
            for key in total_metrics:
                total_metrics[key] += single_metrics[key]
        count = len(q_df)
        avg_metrics = {k: v / count for k, v in total_metrics.items()}
        latency_p95 = np.percentile(latencies, 95) if latencies else 0.0
        return avg_metrics, latency_p95