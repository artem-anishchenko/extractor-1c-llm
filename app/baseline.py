import os
from typing import Optional, List
from app.schemas import CorporateReport, FinancialMetric, AccountBalances

def parse_multi_column_line(line: str) -> Optional[dict]:
    if "|" not in line or line.startswith("---"):
        return None
        
    parts = line.split("|")
    if len(parts) < 9: # Код + Наименование + 6 колонок
        return None
        
    code = parts[0].strip()
    name_raw = parts[1]
    
    # Фильтруем технические заголовки шапки
    if code.lower() in ["счет", ""] and "наименование" in name_raw.lower():
        return None
        
    # Считаем уровень иерархии по отступам наименования
    leading_spaces = len(name_raw) - len(name_raw.lstrip(' '))
    hierarchy_level = leading_spaces // 2
    item_name = name_raw.strip()
    
    # Функция безопасного парсинга чисел из ячеек 1С
    def parse_val(val_str: str) -> Optional[float]:
        clean = val_str.replace(" ", "").strip()
        if not clean:
            return None
        try:
            return float(clean)
        except ValueError:
            return None

    return {
        "code": code,
        "item_name": item_name,
        "hierarchy_level": hierarchy_level,
        "values": {
            "b_debit": parse_val(parts[2]),
            "b_credit": parse_val(parts[3]),
            "o_debit": parse_val(parts[4]),
            "o_credit": parse_val(parts[5]),
            "e_debit": parse_val(parts[6]),
            "e_credit": parse_val(parts[7])
        }
    }

def run_baseline_extractor(file_path: str) -> CorporateReport:
    with open(file_path, "r", encoding="utf-8") as f:
        lines = f.readlines()

    period = "Не определен"
    metrics: List[FinancialMetric] = []

    for line in lines:
        if "ведомость за" in line.lower():
            period = line.split("ведомость")[-1].strip()
            continue
            
        parsed = parse_multi_column_line(line)
        if parsed:
            metrics.append(FinancialMetric(**parsed))

    return CorporateReport(period=period, metrics=metrics)

if __name__ == "__main__":
    test_file = "data/input/report_01.txt"
    if os.path.exists(test_file):
        result = run_baseline_extractor(test_file)
        print(result.model_dump_json(indent=2, ensure_ascii=False))
