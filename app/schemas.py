from pydantic import BaseModel, Field
from typing import List, Optional

class ReportMetadata(BaseModel):
    """Метаданные («шапка») отчета 1С"""
    company_name: str = Field(..., description="Наименование организации, например, СНТ 'ПОБЕДА'")
    report_type: str = Field("Оборотно-сальдовая ведомость", description="Тип финансового отчета")
    period: str = Field(..., description="Отчетный период, например, 'за 2026 г.'")

class AccountBalances(BaseModel):
    """6 финансовых колонок показателей бухгалтерского учета строки ОСВ"""
    b_debit: Optional[float] = Field(None, description="Сальдо на начало периода: Дебет")
    b_credit: Optional[float] = Field(None, description="Сальдо на начало периода: Кредит")
    o_debit: Optional[float] = Field(None, description="Обороты за период: Дебет")
    o_credit: Optional[float] = Field(None, description="Обороты за период: Кредит")
    e_debit: Optional[float] = Field(None, description="Сальдо на конец периода: Дебет")
    e_credit: Optional[float] = Field(None, description="Сальдо на конец периода: Кредит")

class FinancialIndicator(BaseModel):
    """Строка финансового показателя (счета, субсчета или субконто) с учетом иерархии"""
    code: Optional[str] = Field(None, description="Номер счета/субсчета. Может быть null для строк аналитики субконто.")
    item_name: str = Field(..., description="Наименование статьи учета или объекта аналитики (контрагента)")
    hierarchy_level: int = Field(..., description="Уровень вложенности (0 - синтетический счет, 1 - субсчет, 2 - субконто)")
    values: AccountBalances = Field(..., description="Набор из 6 числовых бухгалтерских показателей")

class ExtractedReport(BaseModel):
    """Итоговая структура структурированного финансового отчета"""
    metadata: ReportMetadata = Field(..., description="Данные заголовка отчета")
    metrics: List[FinancialIndicator] = Field(..., description="Последовательный список извлеченных показателей")

class ExtractionLog(BaseModel):
    """Служебная модель для фиксации нефункциональных требований производительности"""
    execution_time_sec: float = Field(..., description="Время обработки отчета локальной системой")
    model_name: str = Field(..., description="Имя использованной модели или парсера")
    schema_valid: bool = Field(..., description="Флаг успешности жесткой валидации схемы")
