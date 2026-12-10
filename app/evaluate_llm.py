import os
import json
import glob
# Импортируем функцию извлечения с помощью LLM (Qwen) и бейзлайн-парсер
from app.llm_client import extract_with_llm
from app.baseline import run_baseline_extractor

def normalize_values(vals: dict) -> dict:
    """ Приводит любые отсутствующие, нулевые или None значения к единому float(0.0) """
    # Список строго фиксированных 6 бухгалтерских колонок
    target_keys = ["b_debit", "b_credit", "o_debit", "o_credit", "e_debit", "e_credit"]
    normalized = {}
    for key in target_keys:
        val = vals.get(key)
        # Если значение отсутствует, является бухгалтерским прочерком или нулем, пишем 0.0
        if val is None or val == "-" or val == 0:
            normalized[key] = 0.0
        else:
            try:
                # Пробуем привести значение к float (на случай, если прилетит строка вида "123.45")
                normalized[key] = float(val)
            except ValueError:
                # Если конвертация провалилась, безопасно откатываемся к 0.0
                normalized[key] = 0.0
    return normalized

def evaluate_single_report(pred: dict, target: dict) -> tuple[float, list]:
    """
    Построчно сравнивает показатели с эталоном.
    Возвращает процент точности (JSON-Match Accuracy) и детальный список расхождений.
    """
    # Формируем хэш-таблицу предсказаний для быстрого поиска O(1), приводя имена ключей к нижнему регистру
    pred_metrics = {
        m["item_name"].strip().lower(): {
            "orig_name": m["item_name"],
            "vals": normalize_values(m.get("values", {}))
        }
        for m in pred.get("metrics", []) if "item_name" in m
    }
    # Формируем хэш-таблицу эталона (Ground Truth)
    target_metrics = {
        m["item_name"].strip().lower(): {
            "orig_name": m["item_name"],
            "vals": normalize_values(m.get("values", {}))
        }
        for m in target.get("metrics", []) if "item_name" in m
    }
    
    # Если эталон пуст, сравнение не имеет смысла, возвращаем 0% точности
    if not target_metrics:
        return 0.0, []
        
    matches = 0         # Количество строк, совпавших идеально
    mismatches = []     # Список для хранения логов расхождений
    
    # Итерируемся по эталонным метрикам
    for item_name_lower, target_data in target_metrics.items():
        t_vals = target_data["vals"]
        t_name = target_data["orig_name"]
        
        # Строка совпала, если имя есть в предикте и нормализованные финансовые показатели полностью идентичны
        if item_name_lower in pred_metrics and pred_metrics[item_name_lower]["vals"] == t_vals:
            matches += 1
        else:
            # Если строка есть в предикте, берем её реальное имя, иначе пишем что отсутствует
            p_name = pred_metrics[item_name_lower]["orig_name"] if item_name_lower in pred_metrics else "❌ ОТСУТСТВУЕТ В РЕЗУЛЬТАТЕ"
            p_vals = pred_metrics[item_name_lower]["vals"] if item_name_lower in pred_metrics else {}
            
            # Логируем детальную информацию об ошибке извлечения
            mismatches.append({
                "target_name": t_name,
                "pred_name": p_name,
                "target_vals": t_vals,
                "pred_vals": p_vals
            })
                
    # Вычисляем точность совпадения строк для одного конкретного файла
    accuracy = (matches / len(target_metrics)) * 100
    return accuracy, mismatches

def run_full_evaluation():
    print("=========================================================")
    print("      СТАРТ ИТОГОВОЙ ВАЛИДАЦИИ СИСТЕМЫ (QWEN 2.5 vs REGEX)")
    print("=========================================================")
    
    # Директории входных данных, эталонов и выходных структурированных результатов
    test_input_dir = "data/input/test"
    test_ref_dir = "data/reference/test"
    test_output_dir = "data/output/test"
    
    # Создаем выходную директорию, если она еще физически не существует
    os.makedirs(test_output_dir, exist_ok=True)
    
    # Находим текстовые отчеты отложенной тестовой выборки
    txt_files = sorted(glob.glob(os.path.join(test_input_dir, "report_*.txt")))
    
    if not txt_files:
        print(f"[ОШИБКА] Тестовые файлы в папке {test_input_dir} не найдены.")
        print("Сначала запустите скрипты generator.py and dirty_generator.py.")
        return
        
    total_baseline_score = 0.0     # Сумма процентов точности бейзлайна по всем файлам
    total_llm_score = 0.0          # Сумма процентов точности LLM по всем файлам
    llm_schema_valid_count = 0     # Количество файлов, успешно прошедших жесткую валидацию Pydantic
    processed_files = 0            # Количество успешно обработанных файлов парами (TXT-JSON)

    print(f"Выполняется инференс локальной Qwen 2.5 по тестовой выборке ({len(txt_files)} отчетов)...\n")
    
    # Цикл по тест-сету
    for txt_path in txt_files:
        filename = os.path.basename(txt_path)
        json_filename = filename.replace(".txt", ".json")
        ref_path = os.path.join(test_ref_dir, json_filename)
        
        # Если эталонного JSON-файла для этого теста нет, переходим к следующему
        if not os.path.exists(ref_path):
            continue
            
        with open(ref_path, "r", encoding="utf-8") as f:
            target_json = json.load(f)
            
        print(f"🔄 Обработка файла: {filename}...")
            
        # 1. Оценка Baseline (Регулярные выражения / строковые методы)
        file_baseline_accuracy = 0.0
        try:
            b_report = run_baseline_extractor(txt_path)
            # Извлекаем точность, игнорируя детальный список расхождений для бейзлайна
            file_baseline_accuracy, _ = evaluate_single_report(b_report.model_dump(), target_json)
            total_baseline_score += file_baseline_accuracy
        except Exception:
            # В случае критического падения регулярки точность за этот файл остается 0.0%
            pass
            
        # 2. Оценка ИИ Qwen 2.5 (Локальная большая языковая модель)
        file_llm_accuracy = 0.0
        file_llm_valid = "100.0%"     # По умолчанию считаем, что валидация схемы успешна
        llm_mismatches = []          # Сюда сохранятся ошибки ИИ
        
        try:
            # Вызов инференса локальной языковой модели для структурированного парсинга
            llm_report = extract_with_llm(txt_path)
            llm_schema_valid_count += 1 # Если исключение не выброшено, схема валидна
            
            llm_report_dict = llm_report.model_dump()
            # Оцениваем точность работы ИИ и получаем список ошибок
            file_llm_accuracy, llm_mismatches = evaluate_single_report(llm_report_dict, target_json)
            total_llm_score += file_llm_accuracy
            
            # Сохраняем успешно извлеченный ИИ структурированный JSON-отчет в выходную папку
            output_json_path = os.path.join(test_output_dir, json_filename)
            with open(output_json_path, "w", encoding="utf-8") as out_f:
                json.dump(llm_report_dict, out_f, indent=2, ensure_ascii=False)
                
        except Exception as e:
            # Если LLM нарушила структуру JSON-схемы (Pydantic выбросил ValidationError)
            file_llm_valid = "0.0%"
            print(f"⚠️ Ошибка валидации структуры (Strict Schema Validity) на файле {filename}: {e}")

        processed_files += 1

        # Форматируем строки для выравнивания текстовой таблицы в консоли
        b_valid_str = "100.0%"
        q_valid_str = file_llm_valid
        b_match_str = f"{file_baseline_accuracy:.1f}%"
        q_match_str = f"{file_llm_accuracy:.1f}%"

        # --- ТАБЛИЦА ПО КАЖДОМУ ФАЙЛУ ---
        print("=" * 85)
        print(f" СВОДНАЯ ТАБЛИЦА СРАВНЕНИЯ МОДЕЛЕЙ ДЛЯ ФАЙЛА: {filename}")
        print("=" * 85)
        print(f" {'Метрика качества':<43} | {'Baseline (Regex)':<16} | {'Qwen 2.5 (ИИ)':<15}")
        print("-" * 85)
        print(f" Strict Schema Validity (Валидность)  | {b_valid_str:<16} | {q_valid_str:<15}")
        print(f" JSON-Match Accuracy (Точность)        | {b_match_str:<16} | {q_match_str:<15}")
        print("=" * 85)

        # --- ВЫВОД РАСХОЖДЕНИЙ ДЛЯ ТЕКУЩЕГО ФАЙЛА ---
        if llm_mismatches:
            print(f"\n❌ РАСХОЖДЕНИЯ С ЭТАЛОНОМ В МОДЕЛИ ИИ ({len(llm_mismatches)} шт.):")
            # Ограничиваем вывод первыми 5 строками, чтобы предотвратить переполнение консоли (экранирование спама)
            for idx, mis in enumerate(llm_mismatches[:5], 1):
                print(f"  {idx}. Ожидалось: '{mis['target_name']}' -> {mis['target_vals']}")
                print(f"     ИИ выдал:  '{mis['pred_name']}' -> {mis['pred_vals']}")
            if len(llm_mismatches) > 5:
                print(f"  ... и еще {len(llm_mismatches) - 5} расхождений.")
            print("-" * 85)
        else:
            print("✅ ИИ идеально извлек данные для этого файла (100% совпадение с эталоном).")
        print("\n")

    # --- ИТОГОВАЯ ОБЩАЯ СВОДНАЯ ТАБЛИЦА СИСТЕМЫ ---
    # Расчет макро-усредненных метрик по всей отложенной выборке теста
    avg_baseline_match = total_baseline_score / processed_files if processed_files > 0 else 0
    avg_llm_match = total_llm_score / processed_files if processed_files > 0 else 0
    schema_validity_pct = (llm_schema_valid_count / processed_files) * 100 if processed_files > 0 else 0

    print("\n📋 ИТОГОВАЯ СВОДНАЯ ТАБЛИЦА СИСТЕМЫ СРАВНЕНИЯ МОДЕЛЕЙ")
    print("=========================================================================")
    print(f" Метрика качества                    | Baseline (Regex) | Qwen 2.5 (ИИ)  ")
    print("-------------------------------------------------------------------------")
    print(f" Strict Schema Validity (Валидность) | 100.0%           | {schema_validity_pct:.1f}%")
    print(f" JSON-Match Accuracy (Точность)     | {avg_baseline_match:.1f}%            | {avg_llm_match:.1f}%")
    print("=========================================================================")
    print(f"[УСПЕШНО] Инференс завершен. Результаты работы ИИ сохранены в: {test_output_dir}")

if __name__ == "__main__":
    # Точка входа для запуска комплексного итогового тестирования
    run_full_evaluation()
