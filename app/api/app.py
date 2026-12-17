import os
import time
import logging
import ollama
from fastapi import FastAPI, UploadFile, File, HTTPException, status

# Используем переменную окружения из docker-compose, либо дефолтное имя сервиса в сети Docker
if not os.environ.get("OLLAMA_HOST"):
     #os.environ["OLLAMA_HOST"] = "http://127.0.0.1:11434"
    os.environ["OLLAMA_HOST"] = "http://ollama:11434"



# Импортируем актуальные классы и модули из структуры app/ для валидации и процессинга
from app.schemas import ExtractedReport, ExtractionLog
from app.llm_client import extract_with_llm
from app.baseline import run_baseline_extractor

# Настройка логирования в файл и создание системных папок на диске
os.makedirs("logs", exist_ok=True)
os.makedirs("data", exist_ok=True)

# Конфигурируем базовое логирование: вывод направляется параллельно в файл и в консоль контейнера
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler("logs/api.log", encoding="utf-8"),
        logging.StreamHandler()
    ]
)

# Инициализируем веб-приложение FastAPI
app = FastAPI(
    title="1С Financial Extractor API",
    description="REST API для извлечения финансовых показателей из отчетов 1С с помощью динамически определяемой локальной LLM",
    version="1.0.0"
)

# Инициализируем базовое значение (обновится автоматически при первом запросе)
MODEL_NAME = "Не определена"

def get_local_model_name() -> str:
    """
    Динамически запрашивает у Ollama список зарегистрированных моделей
    и автоматически возвращает имя первой доступной модели.
    """
    try:
        models_data = ollama.list()
        # Обрабатываем возможные различия в структуре ответа библиотеки ollama разных версий
        models_list = models_data.get("models", []) if isinstance(models_data, dict) else getattr(models_data, "models", [])
        
        if models_list:
            first_model = models_list[0]
            name = first_model.get("model") if isinstance(first_model, dict) else getattr(first_model, "model", None)
            return name if name else "Не определена"
    except Exception as e:
        logging.warning(f"Не удалось динамически получить имя модели от Ollama: {e}")
    return "Не определена"


@app.get("/health", summary="Проверка состояния сервиса")
async def health_check():
    """
    Проверяет доступность API и локального сервера Ollama, динамически обновляя имя модели.
    """
    global MODEL_NAME
    try:
        # Проверяем живой коннект к API Ollama
        ollama.list()
        
        # Динамически запрашиваем имя модели из реестра Ollama
        MODEL_NAME = get_local_model_name()
        
        if MODEL_NAME != "Не определена":
            return {"status": "healthy", "ollama_connected": True, "model": MODEL_NAME}
        else:
            return {"status": "degraded", "ollama_connected": True, "model": "Модели создаются или не найдены в Ollama"}
            
    except Exception as e:
        logging.error(f"Ollama connection failed: {e}")
        return {"status": "degraded", "ollama_connected": False, "error": str(e), "model": "Нет связи с Ollama"}


@app.post("/api/v1/extract/llm", response_model=ExtractedReport, summary="Извлечение показателей через LLM")
async def extract_metrics_llm(file: UploadFile = File(...)):
    """
    Принимает текстовый файл отчета 1С, отправляет его в локальный гибридный модуль инференса.
    """
    global MODEL_NAME
    
    # Синхронизируем имя модели перед инференсом
    MODEL_NAME = get_local_model_name()
    if MODEL_NAME == "Не определена":
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Локальная модель не зарегистрирована в Ollama или сервер недоступен."
        )

    # Валидация расширения файла на уровне API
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

    logging.info(f"Начало обработки файла {file.filename} через динамическую модель {MODEL_NAME}")

    # Создаем временный файл на диске
    temp_path = f"data/temp_llm_{file.filename}"
    try:
        with open(temp_path, "wb") as f:
            f.write(content_bytes)
        
        # Вызов гибридного ИИ-клиента
        validated_report = extract_with_llm(temp_path)
        
        execution_time = time.time() - start_time
        logging.info(f"Файл {file.filename} успешно обработан за {execution_time:.2f} сек. Валидация успешна.")
        
        # Логируем метрики производительности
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
    finally:
        if os.path.exists(temp_path):
            os.remove(temp_path)


@app.post("/api/v1/extract/baseline", response_model=ExtractedReport, summary="Извлечение показателей через Baseline (Regex)")
async def extract_metrics_baseline(file: UploadFile = File(...)):
    """
    Эндпоинт для запуска детерминированного baseline-парсера.
    """
    if not file.filename.endswith('.txt'):
        raise HTTPException(status_code=400, detail="Допускаются только текстовые файлы (.txt)")
        
    temp_path = f"data/temp_{file.filename}"
    try:
        content = await file.read()
        with open(temp_path, "wb") as f:
            f.write(content)
            
        result = run_baseline_extractor(temp_path)
        return result
    finally:
        if os.path.exists(temp_path):
            os.remove(temp_path)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.api.app:app", host="0.0.0.0", port=8000, reload=True)
