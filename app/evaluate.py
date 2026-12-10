import os
import json
import glob
# Импортируем функцию извлечения данных из бейзлайн-модуля для её тестирования
from app.baseline import run_baseline_extractor

def run_baseline_evaluation():
    # Начало вывода логов тестирования
    print("=========================================================")
    print("📉 СТАРТ ТЕСТИРОВАНИЯ BASELINE-ПАРСЕРА НА ТЕСТОВОЙ ВЫБОРКЕ")
    print("=========================================================")
    
    # Физические пути к тестовой выборке
    test_input_dir = "data/input/test"       # Входные "грязные" или исходные текстовые файлы отчетов
    test_ref_dir = "data/reference/test"     # Эталонные структурированные JSON-файлы для сверки
    
    # Автоматически находим все файлы тестового подмножества и сортируем их для стабильности прохождения тестов
    txt_files = sorted(glob.glob(os.path.join(test_input_dir, "report_*.txt")))
    
    # Защитный триггер: если папка пуста, выводим подсказку о порядке запуска скриптов
    if not txt_files:
        print(f"[ОШИБКА] Тестовые файлы в папке {test_input_dir} не найдены.")
        print("Сначала запустите скрипты generator.py и dirty_generator.py.")
        return
        
    total_metrics_count = 0    # Счетчик общего количества проверенных финансовых показателей (строк отчетов)
    matched_metrics_count = 0  # Счетчик абсолютно совпавших по значениям показателей
    
    # Реестр для классификации и учета типов возникающих ошибок парсинга
    errors_log = {
        "сдвиг_колонок": 0,        # Ошибки из-за неверной детекции числовой зоны
        "потеря_иерархии": 0,      # Ошибки при определении уровней 0, 1 или 2
        "ошибки_типов_данных": 0   # Пропущенные строки или падения парсера в блоке try-except
    }
    
    # Счетчики обработанных типов документов
    processed_osv = 0
    processed_bal = 0

    # Итерируемся по каждому найденному текстовому файлу в тестовом наборе
    for txt_path in txt_files:
        # Динамически сопоставляем имя JSON-файла эталона (Ground Truth) на основе имени TXT-файла
        filename = os.path.basename(txt_path)
        json_filename = filename.replace(".txt", ".json")
        ref_path = os.path.join(test_ref_dir, json_filename)
        
        # Если для текстового файла не найден парный эталонный JSON, пропускаем этот шаг
        if not os.path.exists(ref_path):
            continue
            
        # Загружаем эталонный структурированный JSON в память
        with open(ref_path, "r", encoding="utf-8") as f:
            target_data = json.load(f)
            
        # Считаем распределение классов внутри теста для детального финального отчета
        if "баланс" in target_data.get("report_type", "").lower():
            processed_bal += 1
        else:
            processed_osv += 1
            
        try:
            # Запускаем наш тестируемый бейзлайн-парсер на текстовом файле
            pred_report = run_baseline_extractor(txt_path)
            # Превращаем Pydantic-модель в словарь и строим хэш-таблицу (dict) по имени статьи для быстрого поиска O(1)
            pred_metrics = {m["item_name"]: m for m in pred_report.model_dump().get("metrics", [])}
            
            # Сверяем каждую строку из эталонного JSON с результатами работы парсера
            for t_metric in target_data.get("metrics", []):
                total_metrics_count += 1
                name = t_metric["item_name"]
                
                # Если парсер смог найти строку с таким наименованием статьи
                if name in pred_metrics:
                    p_metric = pred_metrics[name]
                    
                    # 1. Проверяем точное совпадение всех 6 колонок финансового баланса
                    if p_metric["values"] == t_metric["values"]:
                        matched_metrics_count += 1
                    else:
                        errors_log["сдвиг_колонок"] += 1
                        
                    # 2. Проверяем точность определения уровня вложенности (иерархии)
                    if p_metric["hierarchy_level"] != t_metric["hierarchy_level"]:
                        errors_log["потеря_иерархии"] += 1
                else:
                    # Если статья вообще не была извлечена парсером
                    errors_log["ошибки_типов_данных"] += 1
                    
        except Exception as e:
            # Перехватываем критические падения алгоритма, фиксируя их как общую ошибку обработки
            errors_log["ошибки_типов_данных"] += 1

    # Расчет финальной метрики точности на уровне отдельных финансовых показателей
    accuracy = (matched_metrics_count / total_metrics_count * 100) if total_metrics_count > 0 else 0

    # Вывод результатов тестирования на экран
    print(f"Обработано файлов отложенного теста: {len(txt_files)} ({processed_osv} ОСВ / {processed_bal} Балансов)")
    print(f"Итоговая точность Baseline (JSON-Match Accuracy): {accuracy:.1f}%")
    print("\n⚠️ АНАЛИЗ ХАРАКТЕРНЫХ ОШИБОК ДЕТЕРМИНИРОВАННОГО РЕШЕНИЯ:")
    print("---------------------------------------------------------")
    print(f"1. Сдвиг финансовых колонок (ошибки регулярных выражений): {errors_log['сдвиг_колонок']} шт.")
    print(f"2. Потеря уровня иерархии (сбои подсчета ведущих пробелов): {errors_log['потеря_иерархии']} шт.")
    print(f"3. Ошибки типов или пропуск строк аналитики (субконто):    {errors_log['ошибки_типов_данных']} шт.")
    print("=========================================================")

if __name__ == "__main__":
    # Точка входа для запуска процесса оценки метрик бейзлайна
    run_baseline_evaluation()
