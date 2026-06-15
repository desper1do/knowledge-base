import pandas as pd
from tqdm import tqdm


def calculate_mrr(results, true_page_id, k=10):
    for rank, item in enumerate(results[:k], start=1):
        if int(item['page_id']) == int(true_page_id):
            return 1.0 / rank
    return 0.0


def run_optimization_loop(retriever, questions_df, k=10):
    """Прогон  alpha с выводом таблицы"""
    print("\nЗапуск оптимизации весов (Alpha Tuning)")

    alphas = [0.0, 0.2, 0.4, 0.5, 0.6, 0.8, 1.0]
    results_log = []

    best_details_df = None
    best_mrr_so_far = -1.0

    for alpha in alphas:
        total_mrr = 0
        current_run_details = []  # Информация по каждому вопросу

        for _, row in tqdm(questions_df.iterrows(), total=len(questions_df), desc=f"Alpha {alpha}"):
            q_text = row['question']
            true_id = int(row['page_id'])

            # Поиск без реранкера
            results = retriever.search(q_text, k=k, alpha=alpha, use_reranker=False)

            rank = 0
            reciprocal_rank = 0.0

            for i, item in enumerate(results[:k], start=1):
                if int(item['page_id']) == true_id:
                    rank = i
                    reciprocal_rank = 1.0 / i
                    break

            total_mrr += reciprocal_rank

            current_run_details.append({
                "Question": q_text,
                "True Page ID": true_id,
                "Found Rank": rank if rank > 0 else "Not Found",
                "Reciprocal Rank": round(reciprocal_rank, 2),
                "Top Candidate ID": results[0]['page_id'] if results else "None"
            })

        avg_mrr = total_mrr / len(questions_df)
        results_log.append({"alpha": alpha, "mrr": avg_mrr})

        print(f"Alpha: {alpha} -> MRR@{k}: {avg_mrr:.4f}")

        # сохраняем таблицу
        if avg_mrr > best_mrr_so_far:
            best_mrr_so_far = avg_mrr
            best_details_df = pd.DataFrame(current_run_details)

    best_config = max(results_log, key=lambda x: x['mrr'])

    print("Лучшая конфигурация")
    print(f"Alpha: {best_config['alpha']} (MRR: {best_config['mrr']:.4f})")

    if best_details_df is not None:
        print("\nДетализация по лучшему прогону")

        # Настройка pandas
        pd.set_option('display.max_rows', None)
        pd.set_option('display.max_columns', None)
        pd.set_option('display.width', 1000)
        pd.set_option('display.max_colwidth', 50)
        print(best_details_df)

    return best_config['alpha']