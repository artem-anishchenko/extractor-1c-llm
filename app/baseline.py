import os
from typing import Optional, List
from app.schemas import ExtractedReport, ReportMetadata, FinancialIndicator, AccountBalances

def parse_multi_column_line(line: str) -> Optional[dict]:
    """Разбор одной строки многоколоночной Markdown-таблицы ОСВ 1С"""
    if "|" not in line or line.strip().startswith("---"):
        return None
        
    parts = line.split("|")
    if len(parts) < 9:
        return None
        
    code_raw = parts[0].strip()
    name_raw = parts[1]
    
    # Фильтруем технический заголовок шапки таблицы
    if code_raw.lower() in ["счет", ""] and "наименование" in name_raw.lower():
        return None
        
    code = code_raw if code_raw else None
    item_name = name_raw.strip()
    
    # Считаем уровень иерархии по ведущим пробелам наименования
    leading_spaces = len(name_raw) - len(name_raw.lstrip(' '))
    hierarchy_level = leading_spaces // 2
    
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

def run_baseline_extractor(file_path: str) -> ExtractedReport:
    """Читает текстовый файл отчета 1С и преобразует его в модель ExtractedReport"""
    with open(file_path, "r", encoding="utf-8") as f:
        lines = f.readlines()

    company_name = "Не определена"
    period = "Не определен"
    metrics: List[FinancialIndicator] = []

    # Извлечение метаданных шапки отчета
    if len(lines) >= 2:
        company_name = lines[0].strip()
        if "ведомость за" in lines[1].lower():
            period = lines[1].split("ведомость")[-1].strip()

    for line in lines:
        parsed = parse_multi_column_line(line)
        if parsed:
            metrics.append(FinancialIndicator(**parsed))

    return ExtractedReport(
        metadata=ReportMetadata(company_name=company_name, period=period),
        metrics=metrics
    )

if __name__ == "__main__":
    test_file = "data/input/report_01.txt"
    if os.path.exists(test_file):
        result = run_baseline_extractor(test_file)
        print(result.model_dump_json(indent=2, ensure_ascii=False))
