import json
import logging
import os
import ollama 
import hashlib
from typing import Optional, List
# Импортируем Pydantic-схемы для строгой валидации структуры данных на выходе
from app.schemas import ExtractedReport, ReportMetadata, FinancialIndicator, AccountBalances

# Инициализируем систему логирования для мониторинга процесса инференса в контейнере Docker
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Задаем техническое имя локальной LLM в Ollama и размер пакета для пакетной обработки строк
MODEL_NAME = "qwen2.5-1.5b-instruct-q4_k_m"
BATCH_SIZE = 25

def find_table_start_index(lines: List[str]) -> int:
    """ Динамический поиск индекса строки, с которой начинается табличная часть отчета """
    keywords = ["счет", "сальдо", "оборот", "наименование"]
    for idx, line in enumerate(lines):
        line_lower = line.lower()
        # Если строка содержит пайп-символ '|' и ключевые слова заголовка, значит, это шапка таблицы
        if any(kw in line_lower for kw in keywords) and "|" in line:
            return idx
    return 7 # Дефолтный откат к 7-й строке, если маркеры не обнаружены

def extract_metadata_chunk(text_content: str, table_start_idx: int) -> ReportMetadata:
    """ Семантическое извлечение данных шапки (метаданных) с помощью локальной LLM """
    lines = text_content.splitlines()
    # Отрезаем кусок текста от начала файла до стартового индекса таблицы
    header_chunk = "\n".join(lines[:table_start_idx])
    
    # Делаем структурированный запрос к Ollama с жестким ограничением формата по JSON-схеме Pydantic
    response = ollama.chat(
        model=MODEL_NAME,
        messages=[
            {"role": "system", "content": "Ты — ИИ-модуль извлечения заголовков. Найди название организации (company_name), тип отчета (report_type) и период (period) в тексте. Возвращай строго JSON по схеме."},
            {"role": "user", "content": header_chunk}
        ],
        format=ReportMetadata.model_json_schema(), # Передаем Pydantic-схему для JSON-форматирования модели
        options={'temperature': 0.0, 'num_ctx': 512} # Минимальная температура для детерминированного ответа
    )
    # Валидируем и преобразуем полученную JSON-строку в объект ReportMetadata
    return ReportMetadata.model_validate_json(response['message']['content'])

def clean_and_buffer_lines(lines: List[str], table_start_idx: int) -> List[str]:
    """ Предварительная очистка от мусора и склейка разорванных строк-сирот аналитики """
    processed_lines = []
    for line in lines[table_start_idx:]:
        stripped = line.strip()
        # Полностью отсекаем пустые строки, разделители и технические вставки принтера/страниц
        if not stripped or stripped.startswith("---") or "Перенос страницы" in line or "Выгружено автоматически" in line or "ЭЦП" in line:
            continue
            
        if "|" in line:
            parts = line.split("|")
            # Проверяем, есть ли цифры в финансовой зоне строки (начиная со 2-й колонки)
            has_digits = any(char.isdigit() for char in "".join(parts[2:]))
            
            # [Эвристика]: Если в строке нет чисел, но есть текст — это разорванное наименование субконто из предыдущей строки
            if not has_digits and len(processed_lines) > 0:
                prev_line = processed_lines.pop() # Извлекаем прошлую полноценную финансовую строку
                prev_parts = prev_line.split("|")
                if len(prev_parts) >= 2:
                    # Конкатенируем (склеиваем) текст текущей строки-сироты к наименованию предыдущей статьи
                    prev_parts[1] = prev_parts[1].strip() + " " + parts[1].strip()
                    processed_lines.append("|".join(prev_parts)) # Возвращаем собранную строку обратно в буфер
                continue
        processed_lines.append(line)
    return processed_lines

def process_batch_with_llm(batch_items: List[dict]) -> List[dict]:
    """ Пакетная отправка группы строк в LLM для семантического анализа и определения иерархии """
    system_prompt = (
        "Ты — модуль разбора списка бухгалтерских строк 1С. Твоя задача — проанализировать массив объектов, "
        "для каждого объекта извлечь код счета, очищенное название и определить уровень иерархии.\n"
        "КРИТИЧЕСКОЕ ПРАВИЛО: Ты обязан вернуть тот же 'row_id', который пришел во входных данных для этой строки!\n\n"
        "ПРАВИЛА ОПРЕДЕЛЕНИЯ ИЕРАРХИИ (hierarchy_level):\n"
        "- 0: Разделы баланса или счета верхнего уровня ('10', '60', 'ИТОГО').\n"
        "- 1: Субсчета (содержат точку, например '10.01', '60.02').\n"
        "- 2: Конечная аналитика, контрагенты, склады, субконто (кода счета нет).\n\n"
        "ПРАВИЛО ОЧИСТКИ ТЕКСТА:\n"
        "Удаляй мусорные символы '|'. Сохраняй оригинальные слова, кавычки, скобки.\n"
        "Если строка является техническим заголовком таблицы, верни 'is_technical': true.\n\n"
        "Возвращай строго JSON со списком объектов по указанной схеме."
    )

    # Жесткая JSON-схема ответа для батча, гарантирующая неизменность сквозных row_id
    batch_schema = {
        "type": "object",
        "properties": {
            "items": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "row_id": {"type": "string"},
                        "code": {"type": ["string", "null"]},
                        "item_name": {"type": "string"},
                        "hierarchy_level": {"type": "integer", "enum": [0, 1, 2]},
                        "is_technical": {"type": "boolean"}
                    },
                    "required": ["row_id", "code", "item_name", "hierarchy_level", "is_technical"]
                }
            }
        },
        "required": ["items"]
    }

    # Сериализуем пачку строк в JSON для отправки в LLM
    user_content = json.dumps({"lines_to_parse": batch_items}, ensure_ascii=False)

    try:
        response = ollama.chat(
            model=MODEL_NAME,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_content}
            ],
            format=batch_schema, # Передаем схему батча для валидации структуры формата на уровне Ollama
            options={'temperature': 0.0, 'num_ctx': 2048} # Расширяем контекстное окно под батч
        )
        return json.loads(response['message']['content']).get("items", [])
    except Exception as e:
        logger.error(f"Ошибка при вызове Ollama для батча: {e}", exc_info=True)
        return []

def safe_capitalize(text: str) -> str:
    """ Капитализирует первую букву, даже если строка начинается с кавычек """
    if not text:
        return ""
    
    # Ищем индекс первой реальной буквы в строке, пропуская кавычки и спецсимволы
    for idx, char in enumerate(text):
        if char.isalpha():
            # Переводим первую найденную букву в верхний регистр и собираем строку заново
            return text[:idx] + char.upper() + text[idx+1:]
            
    return text  # Если букв вообще нет (например, только цифры/знаки), возвращаем строку as is

def fallback_python_parse(text_part: str) -> dict:
    """ Резервный детерминированный парсер на случай сбоя или галлюцинаций LLM """
    cleaned = text_part.replace("|", "").strip()
    words = cleaned.split()
    first_word = words[0] if words else ""
    
    # Проверяем, является ли первое слово кодом счета (содержит цифры)
    has_code = any(char.isdigit() for char in first_word) if first_word else False
    
    if has_code:
        code_val = first_word
        item_name = " ".join(words[1:])
        # Консистентная логика иерархии: наличие разделительной точки — субсчет (1), отсутствие — счет верхнего уровня (0)
        hierarchy_level = 1 if "." in code_val else 0
    elif "итого" in cleaned.lower():
        code_val = "ИТОГО"
        item_name = ""
        hierarchy_level = 0
    else:
        code_val = None
        item_name = cleaned
        hierarchy_level = 2 # Чистый текст без кодов классифицируется как конечная аналитика субконто
        
    return {
        "code": code_val, 
        "item_name": item_name, 
        "hierarchy_level": hierarchy_level, 
        "is_technical": False
    }

def pre_parse_numbers(line: str, line_idx: int) -> tuple[str, list[Optional[float]], str]:
    """
    Парсер чисел с локализацией разделителей (запятая/точка) 
    и точечной валидацией 6 правых колонок 1С.
    """
    cleaned_line = line.strip()
    
    # Разбиваем строку по разделителям таблиц 1С
    raw_parts = [p.strip() for p in cleaned_line.split("|")]
    
    # Симметрично отсекаем пустые элементы по краям строки (артефакты от крайних пайпов)
    if raw_parts and raw_parts[-1] == "":
        raw_parts = raw_parts[:-1]
    if raw_parts and raw_parts[0] == "":
        raw_parts = raw_parts[1:]
        
    def parse_val(val_str: str) -> Optional[float]:
        # Полностью очищаем обычные и неразрывные пробелы (\\xa0) 
        # и меняем локализированную русскую запятую на стандартную точку float
        clean = val_str.replace(" ", "").replace("\xa0", "").replace(",", ".").strip()
        if not clean or clean in ["-", "0", "0.00", ""]:
            return None
        try:
            return float(clean)
        except ValueError:
            return None

    total_parts = len(raw_parts)
    balances = [None] * 6
    is_financial_row = False

    if total_parts >= 6:
        # Инспектируем строго 6 последних колонок таблицы, закрепленных под финансовые итоги
        potential_numeric_parts = raw_parts[-6:]
        
        # Проверяем наличие реальных цифр в выделенной финансовой зоне
        has_digits_in_zone = any(char.isdigit() for char in "".join(potential_numeric_parts))
        
        # Проверяем, не является ли эта бухгалтерская зона пустой (заполненной нулями или дефисами)
        is_empty_accounting_zone = all(
            p.replace(",", ".").strip() in ["-", "0", "0.00", ""] 
            for p in potential_numeric_parts
        )
        left_text = "".join(raw_parts[:-6]).lower()
        is_summary_keyword = "итого" in left_text or "всего" in left_text
        # Строка признается финансовой, если там есть цифры ИЛИ это строка итогов с прочерками
        if has_digits_in_zone or (is_empty_accounting_zone and is_summary_keyword):
            is_financial_row = True

    # Распределяем данные на основе финального флага
    if is_financial_row:
        # Извлекаем последние 6 элементов в качестве числовых показателей
        numeric_parts = raw_parts[-6:]
        for idx in range(6):
            balances[idx] = parse_val(numeric_parts[idx])
        # Текст — это строго всё, что шло ДО шести финансовых колонок (восстанавливаем структуру пайпами)
        text_part_raw = "|".join(raw_parts[:-6])
    else:
        # Если это текстовый перенос или заголовок — вся строка целиком признается текстовой зоной
        text_part_raw = "|".join(raw_parts)

    text_part_clean = text_part_raw.strip()
    
    # Создаем уникальный ID строки на основе её индекса и контента для жесткого соблюдения хронологии отчета
    unique_string = f"{line_idx}_{line}"
    row_id = hashlib.md5(unique_string.encode('utf-8')).hexdigest()[:8]
    
    # Возвращаем очищенный текст, массив из 6 балансов и сгенерированный row_id
    return text_part_clean, balances, row_id


def extract_with_llm(file_path: str) -> ExtractedReport:
    """Гибридная функция повышенной надежности с защитой от галлюцинаций ИИ и фильтрацией шапок"""
    # Проверяем физическое наличие файла на диске перед запуском конвейера
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"Файл не найден: {file_path}")

    # Считываем строки отчета в память
    with open(file_path, "r", encoding="utf-8") as f:
        lines = f.readlines()

    full_text = "".join(lines)
    
    # Находим стартовую позицию таблицы и отправляем шапку в Ollama для извлечения метаданных
    table_start_idx = find_table_start_index(lines)
    metadata = extract_metadata_chunk(full_text, table_start_idx)
    # Производим первичную чистку и склейку текстовых строк-сирот
    clean_lines = clean_and_buffer_lines(lines, table_start_idx)
    
    ordered_row_ids = []       # Список для сохранения исходного хронологического порядка строк 1С
    final_metrics_map = {}     # Результирующий хэш-мап валидированных Pydantic-объектов строк
    id_to_balances_map = {}    # Гарантирование попадание всех строки (защита от KeyError)
    llm_input_batch = []       # Буфер батча (пачки) строк, которые будут отправлены на анализ в ИИ
    
    for idx, line in enumerate(clean_lines):
        # Парсим числа и получаем row_id строки на этапе предобработки (силами Python)
        text_part, balances, row_id = pre_parse_numbers(line, idx)
        
        # Удаление 'субконто' из фильтра, чтобы не вырезать полезную аналитику складов и счетов
        text_lower = text_part.lower().replace(" ", "")
        header_keywords = ["сальдо", "оборот", "наименование", "дебет", "кредит"]
        
        # Эвристическая фильтрация повторений шапок таблиц на стыке страниц выгрузки
        if any(kw in text_lower for kw in header_keywords):
            first_word = text_part.split()[0] if text_part.split() else ""
            has_account_code = any(char.isdigit() for char in first_word) if first_word else False
            # Если это строка заголовков колонок (нет кода счета и слов итогов), полностью отбрасываем её
            if not has_account_code and "итого" not in text_lower and "всего" not in text_lower:
                continue # Теперь удаляется только реальный мусор шапки колонок
            
        ordered_row_ids.append(row_id) 
        
        # Защита от KeyError: сохраняем извлеченные числа СРАЗУ для каждой строки документа на стороне Python
        id_to_balances_map[row_id] = balances
        
        first_word = text_part.split()[0] if text_part.split() else ""
        has_account_code = any(char.isdigit() for char in first_word) if first_word else False
        
        # [Эвристика]: Аналитика (Уровень иерархии 2) обрабатывается мимо LLM для экономии ресурсов и скорости
        if not has_account_code and "итого" not in text_part.lower() and "всего" not in text_part.lower():
            # Форматируем текст, приводя первую букву к верхнему регистру
            normalized_name = safe_capitalize(text_part.replace("|", "").strip())
            if normalized_name:
                # Напрямую конструируем объект без траты токенов контекста ИИ
                final_metrics_map[row_id] = FinancialIndicator(
                    code=None, item_name=normalized_name, hierarchy_level=2,
                    values=AccountBalances(
                        b_debit=balances[0], b_credit=balances[1],
                        o_debit=balances[2], o_credit=balances[3],
                        e_debit=balances[4], e_credit=balances[5]
                    )
                )
            continue
            
        # Строки со счетами и итогами (где нужен глубокий семантический анализ) отправляем на обработку в ИИ
        llm_input_batch.append({"row_id": row_id, "text": text_part})

    # Шаг LLM-инференса с пакетной обработкой (батчингом)
    for i in range(0, len(llm_input_batch), BATCH_SIZE):
        # Нарезаем пачку строк размером BATCH_SIZE
        batch = llm_input_batch[i:i + BATCH_SIZE]
        llm_results = process_batch_with_llm(batch)
        
        # Строим хэш-таблицу ответов нейросети по row_id для мгновенного сопоставления
        ai_response_map = {item.get("row_id"): item for item in llm_results if item.get("row_id")}
        
        for local_item in batch:
            row_id = local_item["row_id"]
            text_part = local_item["text"]
            balances = id_to_balances_map[row_id]  # Безопасное извлечение чисел (работает на 100% стабильно)
            
            # Проверяем, вернула ли LLM ответ для данного row_id
            if row_id in ai_response_map:
                ai_data = ai_response_map[row_id]
            else:
                # Каскадная защита: если локальная модель потеряла строку или упала, вызываем резервный детерминированный парсер
                logger.warning(f"Локальная LLM потеряла строку {row_id}. Включен резервный парсер.")
                ai_data = fallback_python_parse(text_part)
                
            # Если ИИ объявил строку технической,
            # но в ней есть реальные цифры баланса — отменяем решение ИИ и парсим силами Python
            has_money = any(v is not None for v in balances)
            if ai_data.get("is_technical", False):
                if has_money:
                    logger.warning(f"ИИ ошибочно скрыл финансовую строку {row_id}. Переключено на Python.")
                    ai_data = fallback_python_parse(text_part)
                else:
                    continue  # Если денег нет и строка действительно техническая — отбрасываем её

            code_val = ai_data.get("code")
            item_name_raw = ai_data.get("item_name", "").strip()
            
            # Переопределяем параметры для сохранения семантического контекста итогов
            if code_val == "ИТОГО" or "итого" in item_name_raw.lower() or "всего" in item_name_raw.lower():
                code_val = "ИТОГО"
                # Если ИИ очистил имя до пустоты, восстанавливаем исходный текст («Итого по счету...»)
                normalized_name = safe_capitalize(item_name_raw if item_name_raw else text_part.replace("|", "").strip())
                hierarchy_level = 0
            else:
                normalized_name = safe_capitalize(item_name_raw)
                hierarchy_level = ai_data.get("hierarchy_level", 1)

            # Валидируем собранные данные через Pydantic-модель и сохраняем в итоговый мап
            final_metrics_map[row_id] = FinancialIndicator(
                code=code_val,
                item_name=normalized_name,
                hierarchy_level=hierarchy_level,
                values=AccountBalances(
                    b_debit=balances[0], b_credit=balances[1],
                    o_debit=balances[2], o_credit=balances[3],
                    e_debit=balances[4], e_credit=balances[5]
                )
            )
            
    # Финальная сборка плоского списка с жесткой гарантией сохранения исходной хронологии 1С-отчета
    metrics = []
    for r_id in ordered_row_ids:
        if r_id in final_metrics_map:
            metrics.append(final_metrics_map[r_id])
            
    # Возвращаем полностью структурированный, валидный объект отчета
    return ExtractedReport(metadata=metadata, metrics=metrics)
