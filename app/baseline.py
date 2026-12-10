import os
import hashlib
from typing import Optional, List
# Использование абсолютных импортов для стабильной работы в Docker (избегаем ошибок относительных путей)
from app.schemas import ExtractedReport, ReportMetadata, FinancialIndicator

def parse_multi_column_line(line: str, line_idx: int) -> Optional[dict]:
    """
    Детерминированный разбор одной строки ОСВ / Баланса 1С.
    Симметричная очистка пайпов, точная детекция чисел и уничтожение скрытого мусора шапки.
    """
    # Удаляем пробельные символы и переносы строк по краям
    cleaned_line = line.strip()
    
    # Если в строке нет символа таблицы '|' или это технический разделитель (---), пропускаем её
    if "|" not in cleaned_line or cleaned_line.startswith("---"):
        return None
        
    # Разбиваем строку по разделителям таблиц 1С и очищаем каждый элемент от пробелов
    raw_parts = [p.strip() for p in cleaned_line.split("|")]
    
    # Симметрично отсекаем пустые технические элементы по краям строки (появляются из-за крайних пайпов |)
    if raw_parts and raw_parts[-1] == "":
        raw_parts = raw_parts[:-1]
    if raw_parts and raw_parts[0] == "":
        raw_parts = raw_parts[1:]
        
    # В строке обязательно должен быть как минимум текст/код и хотя бы одно финансовое значение
    if len(raw_parts) < 2:
        return None
        
    # Инспектируем, сколько колонок реально занято числами или бухгалтерскими прочерками с конца
    numeric_cols_count = 0
    for part in reversed(raw_parts):
        # Если в ячейке есть буквы, и это не слова-итоги, значит числовая зона закончилась (натолкнулись на текст)
        if any(c.isalpha() for c in part) and "итого" not in part.lower() and "всего" not in part.lower():
            break
        numeric_cols_count += 1
    
    # Бухгалтерская таблица содержит максимум 6 финансовых колонок. Ограничиваем срез, оставляя минимум 1 ячейку под текст
    numeric_cols_count = min(6, numeric_cols_count, len(raw_parts) - 1)
    
    # Разделяем массив на текстовую (название/код) и числовую (финансовые показатели) части
    if numeric_cols_count > 0:
        text_parts = raw_parts[:-numeric_cols_count]
        numeric_parts = raw_parts[-numeric_cols_count:]
    else:
        text_parts = raw_parts
        numeric_parts = []
        
    # Если после разделения текстовая часть оказалась пустой, строка невалидна
    if not text_parts:
        return None
        
    # Вытаскиваем код счета: если в первом текстовом блоке есть цифры, считаем его кодом (например, "60.01")
    code_val = text_parts[0].strip() if any(c.isdigit() for c in text_parts[0]) else ""
    # Если код найден, склеиваем оставшиеся текстовые блоки в название. Если кода нет — склеиваем всё
    item_name = " ".join(text_parts[1:]).strip() if code_val else " ".join(text_parts).strip()
    
    # Жесткий фильтр технического мусора и нижних строк шапки таблицы ("дебет", "кредит", "сальдо")
    item_name_lower = item_name.lower()
    header_trash_keywords = ["сальдо", "оборот", "наименование", "дебет", "кредит", "субконто", "счет", "период"]
    if any(kw in item_name_lower for kw in header_trash_keywords):
        # Если это строка заголовков (нет кода счета и слов Итого/Всего), полностью игнорируем её
        if not code_val and "итого" not in item_name_lower and "всего" not in item_name_lower:
            return None
            
    # Отсекаем пустые имена или строки, состоящие только из дефисов
    if not item_name or item_name in ["-", "--", "---"]:
        return None

    # Консистентное определение уровней иерархии (0, 1, 2) на основе структуры кодов и ключевых слов 1С
    if code_val:
        code_str = str(code_val).strip()
        # Длина 2 (счет, например '10') или окончание на '00', или слово ИТОГО — это верхний уровень
        if len(code_str) == 2 or code_str.endswith("00") or code_str.upper() == "ИТОГО":
            hierarchy_level = 0  # Крупный счет верхнего уровня / Раздел баланса
        else:
            hierarchy_level = 1  # Подстатья / субсчет (например, '10.01')
    else:
        # Если кода нет, но есть ключевые слова итогов — это верхний уровень (сводная строка)
        if "итого" in item_name_lower or "всего" in item_name_lower:
            hierarchy_level = 0
            code_val = "ИТОГО"
            item_name = ""
        else:
            hierarchy_level = 2  # Конечная аналитика контрагентов/субконто (чистый текст без кода)
            code_val = None

    def parse_val(val_str: str) -> Optional[float]:
        """Внутренняя функция для безопасной конвертации бухгалтерской строки в float"""
        # Удаляем обычные пробелы, неразрывные пробелы (\xa0) и меняем запятую на точку
        clean = val_str.replace(" ", "").replace("\xa0", "").replace(",", ".").strip()
        # Бухгалтерские прочерки или нули приравниваем к None для чистоты данных
        if not clean or clean in ["-", "0", "0.00", ""]:
            return None
        try:
            return float(clean)
        except ValueError:
            return None

    # Безопасно наполняем ровно 6 колонок баланса строго справа направо с конца массива
    balances = [None] * 6
    # Итерируемся по фактически извлеченным числовым колонкам (от 1 до макс 6)
    for idx in range(1, min(7, len(numeric_parts) + 1)):
        # Заполняем массив balances с конца, чтобы выровнять данные по правой стороне
        balances[-idx] = parse_val(numeric_parts[-idx])

    # Возвращаем готовый словарь структуры, полностью готовый для распаковки в Pydantic-модель
    return {
        "code": code_val,
        "item_name": item_name,
        "hierarchy_level": hierarchy_level,
        "values": {
            "b_debit": balances[0], "b_credit": balances[1],
            "o_debit": balances[2], "o_credit": balances[3],
            "e_debit": balances[4], "e_credit": balances[5]
        }
    }

def run_baseline_extractor(file_path: str) -> ExtractedReport:
    """Читает текстовый файл отчета 1С и преобразует его в модель ExtractedReport"""
    # Проверяем физическое существование файла перед открытием
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"Файл не найден: {file_path}")

    # Читаем все строки файла в память (в кодировке utf-8)
    with open(file_path, "r", encoding="utf-8") as f:
        lines = f.readlines()

    # Дефолтные значения на случай, если шапка файла повреждена или пуста
    company_name = "Не определена"
    period = "Не определен"
    report_type = "Оборотно-сальдовая ведомость"
    metrics: List[FinancialIndicator] = []

    # Универсальное извлечение метаданных шапки отчета (ОСВ и Баланс) по первым двум строкам
    if len(lines) >= 2:
        # Первая строка традиционно содержит название организации
        company_name = lines[0].strip()
        second_line = lines[1].lower()
        
        # Определяем тип отчета и вырезаем период
        if "ведомость" in second_line:
            # Забираем всё, что идет после слова "ведомость" в качестве периода
            period = lines[1].lower().split("ведомость")[-1].strip()
            report_type = "Оборотно-сальдовая ведомость"
        elif "баланс" in second_line:
            # Находим период после предлога "за", если он есть
            period = second_line.split("за")[-1].strip() if "за" in second_line else second_line.strip()
            report_type = "Бухгалтерский баланс (Форма №1)"

    # Построчный разбор текстового массива с передачей текущего индекса строки
    for idx, line in enumerate(lines):
        parsed = parse_multi_column_line(line, line_idx=idx)
        # Если строка успешно распознана как финансовый показатель, валидируем её через Pydantic и добавляем в список
        if parsed:
            metrics.append(FinancialIndicator(**parsed))

    # Сборка итогового валидированного отчета
    return ExtractedReport(
        metadata=ReportMetadata(
            company_name=company_name, 
            period=period, 
            report_type=report_type
        ),
        metrics=metrics
    )

if __name__ == "__main__":
    # Логика локального тестирования и запуска бейзлайна
    test_dir = "data/input/test"
    # Проверяем наличие тестовой папки и файлов в ней
    if os.path.exists(test_dir) and os.listdir(test_dir):
        # Берем самый первый файл, отсортированный по имени
        first_test_file = os.path.join(test_dir, sorted(os.listdir(test_dir))[0])
        print(f"[ТЕСТ БЕЙЗЛАЙНА] Обработка файла: {first_test_file}")
        result = run_baseline_extractor(first_test_file)
        # Выводим красивый JSON-дамп результата
        print(result.model_dump_json(indent=2, ensure_ascii=False))
    else:
        # Резервный путь, если папки test не существует
        fallback_file = "data/input/report_01.txt"
        if os.path.exists(fallback_file):
            print(f"[ТЕСТ БЕЙЗЛАЙНА] Обработка резервного файла: {fallback_file}")
            result = run_baseline_extractor(fallback_file)
            print(result.model_dump_json(indent=2, ensure_ascii=False))
        else:
            print("[ОШИБКА] Тестовые файлы не найдены.")
