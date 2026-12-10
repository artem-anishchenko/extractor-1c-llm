import os
import time
import logging
from fastapi import FastAPI, UploadFile, File, HTTPException, status

# Задаем переменную окружения ДО импорта библиотеки ollama.
# Это сообщает клиенту точный адрес контейнера-сервера Ollama в сети Docker.
os.environ["OLLAMA_HOST"] = "http://host.docker.internal:11434"
import ollama

# Импортируем актуальные классы и модули из структуры app/ для валидации и процессинга
from app.schemas import ExtractedReport, ExtractionLog
from app.llm_client import extract_with_llm
from app.baseline import run_baseline_extractor

# Настройка логирования в файл и создание системных папок на диске
os.makedirs("logs", exist_ok=True)
os.makedirs("data", exist_ok=True)  # Гарантируем создание папки под temp-файлы во избежание FileNotFoundError

# Конфигурируем базовое логирование: вывод направляется параллельно в файл и в консоль контейнера (StreamHandler)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler("logs/api.log", encoding="utf-8"),
        logging.StreamHandler()
    ]
)

# Инициализируем веб-приложение FastAPI с метаданными для интерактивной документации Swagger (/docs)
app = FastAPI(
    title="1С Financial Extractor API",
    description="REST API для извлечения финансовых показателей из отчетов 1С с помощью локальной LLM Qwen 2.5",
    version="1.0.0"
)

# Точное имя модели, как оно регистрируется в docker-compose и манифесте Ollama
MODEL_NAME = "qwen2.5-1.5b-instruct-q4_k_m"

@app.get("/health", summary="Проверка состояния сервиса")
async def health_check():
    """
    Проверяет доступность API и локального сервера Ollama по сетевому мосту.
    """
    try:
        # Пробуем запросить список моделей у Ollama — это лучший способ проверить живой коннект
        ollama.list()
        return {"status": "healthy", "ollama_connected": True, "model": MODEL_NAME}
    except Exception as e:
        # Если мост host.docker.internal недоступен, переводим статус сервиса в degraded
        logging.error(f"Ollama connection failed on host.docker.internal: {e}")
        return {"status": "degraded", "ollama_connected": False, "error": str(e)}

@app.post("/api/v1/extract/llm", response_model=ExtractedReport, summary="Извлечение показателей через Qwen 2.5")
async def extract_metrics_llm(file: UploadFile = File(...)):
    """
    Принимает текстовый файл отчета 1С, отправляет его в локальный гибридный модуль 
    инференса (LLM для шапки + детерминированный разбор строк).
    """
    # Валидация расширения файла на уровне API
    if not file.filename.endswith('.txt'):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, 
            detail="Допускаются только текстовые файлы (.txt)"
        )
        
    start_time = time.time()
    try:
        # Читаем бинарный контент и пробуем декодировать в UTF-8
        content_bytes = await file.read()
        text_content = content_bytes.decode("utf-8")
    except UnicodeDecodeError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, 
            detail="Ошибка кодировки файла. Ожидается UTF-8."
        )

    logging.info(f"Начало обработки файла {file.filename} через модель {MODEL_NAME}")

    # Создаем временный файл на диске, так как ядро парсера (extract_with_llm) работает со строковыми путями
    temp_path = f"data/temp_llm_{file.filename}"
    try:
        with open(temp_path, "wb") as f:
            f.write(content_bytes)
        
        # Вызов нашего высокопроизводительного гибридного ИИ-клиента
        validated_report = extract_with_llm(temp_path)
        
        execution_time = time.time() - start_time
        logging.info(f"Файл {file.filename} успешно обработан за {execution_time:.2f} сек. Валидация успешна.")
        
        # Логируем нефункциональные метрики производительности согласно ПЗ
        log_meta = ExtractionLog(
            execution_time_sec=execution_time,
            model_name=MODEL_NAME,
            schema_valid=True
        )
        logging.info(f"Метрики инференса: {log_meta.model_dump_json()}")

        # Возвращаем строго валидированную Pydantic-модель отчета (FastAPI автоматически превратит её в структурированный JSON)
        return validated_report

    except Exception as e:
        execution_time = time.time() - start_time
        logging.error(f"Ошибка при обработке {file.filename}: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Ошибка обработки модели или валидации схемы: {str(e)}"
        )
    finally:
        # Блок гарантирует удаление временного файла из контейнера при любом исходе обработки
        if os.path.exists(temp_path):
            os.remove(temp_path)

@app.post("/api/v1/extract/baseline", response_model=ExtractedReport, summary="Извлечение показателей через Baseline (Regex)")
async def extract_metrics_baseline(file: UploadFile = File(...)):
    """
    Эндпоинт для запуска детерминированного baseline-парсера (для последующего сравнения результатов).
    """
    if not file.filename.endswith('.txt'):
        raise HTTPException(status_code=400, detail="Допускаются только текстовые файлы (.txt)")
        
    temp_path = f"data/temp_{file.filename}"
    try:
        content = await file.read()
        with open(temp_path, "wb") as f:
            f.write(content)
            
        # Извлекаем данные силами регулярных выражений бейзлайна
        result = run_baseline_extractor(temp_path)
        return result
    finally:
        # Очистка дискового пространства контейнера от временного файла бейзлайна
        if os.path.exists(temp_path):
            os.remove(temp_path)

if __name__ == "__main__":
    import uvicorn
    # Запуск веб-сервера ASGI uvicorn на порту 8000 с поддержкой автоматической перезагрузки кода (reload=True)
    uvicorn.run("app.api.app:app", host="0.0.0.0", port=8000, reload=True)
