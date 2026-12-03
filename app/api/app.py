from app.schemas import CorporateReport, ExtractionLog
from app.baseline import run_baseline_extractor


# Настройка логирования в файл
os.makedirs("logs", exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler("logs/api.log", encoding="utf-8"),
        logging.StreamHandler()
    ]
)

app = FastAPI(
    title="1С Financial Extractor API",
    description="REST API для извлечения финансовых показателей из отчетов 1С с помощью локальной LLM Qwen 2.5",
    version="1.0.0"
)

MODEL_NAME = "qwen2.5-1.5b-instruct-q4_k_m"

@app.get("/health", summary="Проверка состояния сервиса")
async def health_check():
    """
    Проверяет доступность API и локального сервера Ollama.
    """
    try:
        # Проверяем связь с локальной Ollama
        ollama.list()
        return {"status": "healthy", "ollama_connected": True, "model": MODEL_NAME}
    except Exception as e:
        logging.error(f"Ollama connection failed: {e}")
        return {"status": "degraded", "ollama_connected": False, "error": str(e)}

@app.post("/api/v1/extract/llm", response_model=CorporateReport, summary="Извлечение показателей через Qwen 2.5")
async def extract_metrics_llm(file: UploadFile = File(...)):
    """
    Принимает текстовый файл отчета 1С, отправляет его в локальную LLM Qwen 2.5
    с гарантированным структурированным JSON-выводом и валидирует через Pydantic.
    """
    if not file.filename.endswith('.txt'):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, 
            detail="Допускаются только текстовые файлы (.txt)"
        )
        
    start_time = time.time()
    try:
        content_bytes = await file.read()
        text_content = content_bytes.decode("utf-8")
    except UnicodeDecodeError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, 
            detail="Ошибка кодировки файла. Ожидается UTF-8."
        )

    logging.info(f"Начало обработки файла {file.filename} через модель {MODEL_NAME}")

    try:
        # Запрос к локальной Ollama с передачей схемы данных
        response = ollama.chat(
            model=MODEL_NAME,
            messages=[
                {
                    'role': 'system',
                    'content': (
                        "Ты — эксперт по автоматизации финансового учета и 1С. "
                        "Твоя задача — извлечь иерархическую структуру и финансовые показатели из текста печатной формы. "
                        "Определяй уровень вложенности 'hierarchy_level' по отступам (пробелам) в начале наименования статей: "
                        "0 для корневых, 1 для подстатей, 2 для субсчетов. Возвращай строго JSON по заданной схеме."
                    )
                },
                {
                    'role': 'user',
                    'content': f"Проанализируй текст отчета 1С и извлеки данные:\n\n{text_content}"
                }
            ],
            format=CorporateReport.model_json_schema(), # Передача контракта схемы в Ollama
            options={'temperature': 0.0} # Нулевая температура для максимальной детерминированности
        )
        
        json_string = response['message']['content']
        
        # Строгая валидация полученного JSON через Pydantic-модель
        validated_report = CorporateReport.model_validate_json(json_string)
        
        execution_time = time.time() - start_time
        logging.info(f"Файл {file.filename} успешно обработан за {execution_time:.2f} сек. Валидация успешна.")
        
        # Логируем нефункциональные метрики
        log_meta = ExtractionLog(
            execution_time_sec=execution_time,
            model_name=MODEL_NAME,
            schema_valid=True
        )
        logging.info(f"Метрики инференса: {log_meta.model_dump_json()}")

        return validated_report

    except Exception as e:
        execution_time = time.time() - start_time
        logging.error(f"Ошибка при обработке {file.filename}: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Ошибка обработки модели или валидации схемы: {str(e)}"
        )

@app.post("/api/v1/extract/baseline", response_model=CorporateReport, summary="Извлечение показателей через Baseline (Regex)")
async def extract_metrics_baseline(file: UploadFile = File(...)):
    """
    Эндпоинт для запуска детерминированного baseline-парсера (для последующего сравнения результатов).
    """
    if not file.filename.endswith('.txt'):
        raise HTTPException(status_code=400, detail="Допускаются только текстовые файлы (.txt)")
        
    # Временное сохранение для передачи в baseline функцию
    temp_path = f"data/temp_{file.filename}"
    try:
        content = await file.read()
        with open(temp_path, "wb") as f:
            f.write(content)
            
        # Запуск регулярного парсера
        result = run_baseline_extractor(temp_path)
        return result
    finally:
        if os.path.exists(temp_path):
            os.remove(temp_path)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("api.app.py:app", host="0.0.0.0", port=8000, reload=True)
