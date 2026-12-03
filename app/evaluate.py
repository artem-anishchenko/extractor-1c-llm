import os
import json
from app.baseline import run_baseline_extractor

def run_baseline_evaluation():
    print("=========================================================")
    print("📉 СТАРТ ТЕСТИРОВАНИЯ BASELINE-ПАРСЕРА")
    print("=========================================================")
    
    test_indices = range(31, 51)  # 20 отчетов тестовой выборки по ТЗ
    total_metrics_count = 0
    matched_metrics_count = 0
    errors_log = {
        "сдвиг_колонок": 0,
        "потеря_иерархии": 0,
        "ошибки_типов_данных": 0
    }

    for idx in test_indices:
        txt_path = f"data/input/report_{idx:02d}.txt"
        ref_path = f"data/reference/report_{idx:02d}.json"
        
        if not os.path.exists(txt_path) or not os.path.exists(ref_path):
            continue
            
        with open(ref_path, "r", encoding="utf-8") as f:
            target_data = json.load(f)
            
        try:
            pred_report = run_baseline_extractor(txt_path)
            pred_metrics = {m["item_name"]: m for m in pred_report.model_dump().get("metrics", [])}
            
            for t_metric in target_data.get("metrics", []):
                total_metrics_count += 1
                name = t_metric["item_name"]
                
                if name in pred_metrics:
                    p_metric = pred_metrics[name]
                    # Проверяем совпадение 6 колонок финансового баланса
                    if p_metric["values"] == t_metric["values"]:
                        matched_metrics_count += 1
                    else:
                        errors_log["сдвиг_колонок"] += 1
                        
                    # Проверяем точность определения иерархии
                    if p_metric["hierarchy_level"] != t_metric["hierarchy_level"]:
                        errors_log["потеря_иерархии"] += 1
                else:
                    errors_log["ошибки_типов_данных"] += 1
                    
        except Exception as e:
            errors_log["ошибки_типов_данных"] += 1

    accuracy = (matched_metrics_count / total_metrics_count * 100) if total_metrics_count > 0 else 0

    print(f"Обработано файлов отложенного теста: {len(test_indices)}")
    print(f"Итоговая точность Baseline (JSON-Match Accuracy): {accuracy:.1f}%")
    print("\n⚠️ АНАЛИЗ ХАРАКТЕРНЫХ ОШИБОК ДЕТЕРМИНИРОВАННОГО РЕШЕНИЯ:")
    print("---------------------------------------------------------")
    print(f"1. Сдвиг финансовых колонок (ошибки регулярных выражений): {errors_log['сдвиг_колонок']} шт.")
    print(f"2. Потеря уровня иерархии (сбои подсчета ведущих пробелов): {errors_log['потеря_иерархии']} шт.")
    print(f"3. Ошибки типов или пропуск строк аналитики (субконто):    {errors_log['ошибки_типов_данных']} шт.")
    print("=========================================================")

if __name__ == "__main__":
    run_baseline_evaluation()
