import streamlit as st
import requests
import pandas as pd
import json
import time

# Конфигурация страницы Streamlit
st.set_page_config(
    page_title="1С Financial Extractor",
    page_icon="📊",
    layout="wide"
)

# URL нашего FastAPI бэкенда
API_URL = "http://127.0.0.1:8000"

st.title("📊 Извлечение показателей из отчётов 1С в структурированный формат")
st.caption("Курсовая работа — Инженер полного цикла разработки")

# Проверка статуса подключения к бэкенду при загрузке интерфейса
try:
    health_resp = requests.get(f"{API_URL}/health", timeout=2).json()
    backend_online = health_resp.get("status") in ["healthy", "degraded"]
    ollama_status = "Онлайн" if health_resp.get("ollama_connected") else "Ошибка подключения"
    model_name = health_resp.get("model", "Не определена")
except Exception:
    backend_online = False
    ollama_status = "Оффлайн"
    model_name = "Нет связи с API"

# Боковая панель с информацией о системе
with st.sidebar:
    st.header("⚙️ Статус системы")
    if backend_online:
        st.success("API Бэкенд: Подключен")
        st.info(f"Локальная LLM: {ollama_status}")
        st.text(f"Модель: {model_name}")
    else:
        st.error("API Бэкенд: Недоступен")
        st.warning("Убедитесь, что сервер uvicorn запущен на порту 8000")

st.write("---")

# Основной интерфейс: Загрузка файла
uploaded_file = st.file_uploader("Выберите текстовый файл отчета 1С (.txt)", type=["txt"])

if uploaded_file is not None:
    # Отображаем содержимое исходного файла во вкладке для наглядности
    col1, col2 = st.columns([1, 1])
    
    with col1:
        st.subheader("📄 Исходный текст отчета")
        file_bytes = uploaded_file.read()
        text_content = file_bytes.decode("utf-8")
        st.text_area("Текст из 1С", text_content, height=400, disabled=True)
        # Сбрасываем указатель файла, чтобы отправить его повторно через requests
        uploaded_file.seek(0)

    with col2:
        st.subheader("🛠️ Управление извлечением")
        
        # Выбор подхода: Обязательное условие сравнения с baseline
        approach = st.radio(
            "Выберите метод извлечения данных:",
            ("Локальная LLM Qwen 2.5 (Основная модель)", "Детерминированный скрипт-парсер (Baseline)")
        )
        
        extract_button = st.button("🚀 Запустить процесс обработки", disabled=not backend_online)
        
        if extract_button:
            endpoint = "/api/v1/extract/llm" if "LLM" in approach else "/api/v1/extract/baseline"
            
            with st.spinner("Выполняется анализ структуры и извлечение показателей..."):
                try:
                    start_timer = time.time()
                    # Отправляем файл на бэкенд
                    files = {"file": (uploaded_file.name, uploaded_file.getvalue(), "text/plain")}
                    response = requests.post(f"{API_URL}{endpoint}", files=files)
                    elapsed_time = time.time() - start_timer
                    
                    if response.status_code == 200:
                        result_data = response.json()
                        st.success(f"🎉 Обработка успешно завершена за {elapsed_time:.2f} сек.")
                        
                        # Сохраняем результат в состоянии сессии для отображения ниже
                        st.session_state['result'] = result_data
                        st.session_state['method_used'] = approach
                    else:
                        st.error(f"Ошибка бэкенда: {response.json().get('detail')}")
                except Exception as e:
                    st.error(f"Не удалось связаться с сервером обработки: {e}")

# Отображение результатов, если они есть в сессии
if 'result' in st.session_state:
    st.write("---")
    st.subheader(f"📈 Результаты разбора метода: {st.session_state['method_used']}")
    
    res = st.session_state['result']
    
    # Вывод метаданных отчета
    meta_col1, meta_col2 = st.columns(2)
    meta_col1.metric("Тип отчета", res.get("report_type"))
    meta_col2.metric("Период", res.get("period"))
    
    tab1, tab2 = st.tabs(["📊 Таблица показателей (Данные для BI)", "🌳 Иерархический JSON структурированный вывод"])
    
    with tab1:
        # Преобразуем список метрик в DataFrame для отображения таблицы
        metrics_list = res.get("metrics", [])
        if metrics_list:
            df = pd.DataFrame(metrics_list)
            # Переименовываем столбцы для красивого вывода в UI
            df.columns = ["Наименование статьи", "Код статьи / Счет", "Сумма (руб.)", "Уровень вложенности"]
            st.dataframe(df, use_container_width=True)
            
            # Возможность выгрузки в CSV для аналитики
            csv_data = df.to_csv(index=False).encode('utf-8')
            st.download_button(
                label="📥 Скачать плоскую таблицу в CSV для аналитики",
                data=csv_data,
                file_name="extracted_1c_metrics.csv",
                mime="text/csv"
            )
        else:
            st.warning("Показатели не обнаружены или структура отчета нарушена.")
            
    with tab2:
        st.json(res)
