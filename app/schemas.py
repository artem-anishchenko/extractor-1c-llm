from pydantic import BaseModel, Field
from typing import List, Optional

class AccountBalances(BaseModel):
    """
    Бухгалтерские показатели для одной строки ОСВ.
    Используем Optional, так как ячейки в матрице 1С могут быть пустыми.
    """
    b_debit: Optional[float] = Field(None, description="Сальдо на начало периода: Дебет")
    b_credit: Optional[float] = Field(None, description="Сальдо на начало периода: Кредит")
    o_debit: Optional[float] = Field(None, description="Обороты за период: Дебет")
    o_credit: Optional[float] = Field(None, description="Обороты за период: Кредит")
    e_debit: Optional[float] = Field(None, description="Сальдо на конец периода: Дебет")
    e_credit: Optional[float] = Field(None, description="Сальдо на конец периода: Кредит")

class FinancialMetric(BaseModel):
    """
    Модель строки счета, субсчета или аналитического разреза (субконто) в ОСВ.
    """
    code: Optional[str] = Field(
        None, 
        description="Номер счета или субсчета (например, '10', '10.01'). Может быть null для строк аналитики (субконто/контрагенты)."
    )
    item_name: str = Field(
        ..., 
        description="Наименование счета бухгалтерского учета или объекта аналитики (контрагент, договор, субконто)."
    )
    hierarchy_level: int = Field(
        ..., 
        description="Уровень вложенности (0 - синтетический счет, 1 - субсчет, 2 - детальное субконто/контрагент)"
    )
    values: AccountBalances = Field(
        ..., 
        description="6 колонок дебетовых и кредитовых показателей для данной строки"
    )

class CorporateReport(BaseModel):
    """
    Итоговая структура извлеченной Оборотно-сальдовой ведомости.
    """
    report_type: str = Field("Оборотно-сальдовая ведомость", description="Тип финансового отчета")
    period: str = Field(..., description="Отчетный период, извлеченный из шапки отчета")
    metrics: List[FinancialMetric] = Field(..., description="Последовательный список строк ведомости с их показателями")

class ExtractionLog(BaseModel):
    """
    Модель логирования нефункциональных метрик производительности системы.
    """
    execution_time_sec: float = Field(..., description="Время обработки отчета локальной системой в секундах")
    model_name: str = Field(..., description="Имя использованной локальной модели или парсера")
    schema_valid: bool = Field(..., description="Флаг успешности жесткой валидации схемы (Strict Schema Validity)")
