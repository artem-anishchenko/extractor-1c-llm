import streamlit as st
import requests
import pandas as pd
import json
import time
import os

# Первичная конфигурация страницы веб-интерфейса Streamlit (заголовок вкладки, иконка, широкий режим)
st.set_page_config(
    page_title="1С Financial Extractor",
    page_icon="📊",
    layout="wide"
)

# Автоматическое определение адреса API бэкенда в зависимости от среды запуска (внутри Docker или локально)
if os.path.exists("/.dockerenv"):
    API_URL = "http://backend:8000"  # Имя сервиса бэкенда внутри изолированной сети docker-compose
else:
    API_URL = "http://127.0.0.1:8000"  # Локальный адрес обратной петли для отладки напрямую на хосте

st.title("📊 Извлечение показателей из отчётов 1С в структурированный формат")
st.caption("Курсовая работа — Инженер полного цикла разработки")

# Проверка статуса подключения к бэкенду и Ollama при каждой перезагрузке интерфейса
try:
    health_resp = requests.get(f"{API_URL}/health", timeout=2).json()
    backend_online = health_resp.get("status") in ["healthy", "degraded"]
    ollama_status = "Онлайн" if health_resp.get("ollama_connected") else "Ошибка подключения"
    model_name = health_resp.get("model", "Не определена")
except Exception:
    backend_online = False
    ollama_status = "Оффлайн"
    model_name = "Нет связи с API"

# Боковая box-панель (Sidebar) с диагностической информацией о системе
with st.sidebar:
    st.header("⚙️ Статус системы")
    if backend_online:
        st.success("API Бэкенд: Подключен")
        st.info(f"Локальная LLM: {ollama_status}")
        st.text(f"Модель: {model_name}")
    else:
        st.error("API Бэкенд: Недоступен")
        st.warning("Убедитесь, что бэкенд запущен и доступен по адресу: " + API_URL)

st.write("---")

# Основной интерактивный элемент: Загрузчик текстового файла отчета 1С
uploaded_file = st.file_uploader("Выберите текстовый файл отчета 1С (.txt)", type=["txt"])

if uploaded_file is not None:
    # Разделяем рабочую область на две симметричные колонки (Исходный текст vs Управление)
    col1, col2 = st.columns([1, 1])
    
    with col1:
        st.subheader("📄 Исходный текст отчета")
        file_bytes = uploaded_file.read()
        text_content = file_bytes.decode("utf-8")
        # Отображаем текстовое поле с исходной выгрузкой в режиме «только для чтения» (disabled)
        st.text_area("Текст из 1С", text_content, height=400, disabled=True)
        uploaded_file.seek(0) # Сбрасываем указатель файла в начало для последующего чтения

    with col2:
        st.subheader("🛠️ Управление извлечением")
        # Переключатель подходов (ИИ против регулярных выражений)
        approach = st.radio(
            "Выберите метод извлечения данных:",
            ("Локальная LLM Qwen 2.5 (Основная модель)", "Детерминированный скрипт-парсер (Baseline)")
        )
        
        # Кнопка отправки запроса. Блокируется автоматически (disabled), если бэкенд недоступен
        extract_button = st.button("🚀 Запустить процесс обработки", disabled=not backend_online)
        
        if extract_button:
            # Динамически выстраиваем целевой эндпоинт в зависимости от выбранного метода
            endpoint = "/api/v1/extract/llm" if "LLM" in approach else "/api/v1/extract/baseline"
            
            with st.spinner("Выполняется анализ структуры и извлечение показателей..."):
                try:
                    start_timer = time.time()
                    # Формируем multipart/form-data структуру для передачи файла по HTTP протоколу
                    files = {"file": (uploaded_file.name, uploaded_file.getvalue(), "text/plain")}
                    response = requests.post(f"{API_URL}{endpoint}", files=files)
                    elapsed_time = time.time() - start_timer
                    
                    if response.status_code == 200:
                        result_data = response.json()
                        st.success(f"🎉 Обработка успешно завершена за {elapsed_time:.2f} сек.")
                        # Сохраняем результаты разбора в кэш-сессию Streamlit для удержания состояния между рендерами
                        st.session_state['result'] = result_data
                        st.session_state['method_used'] = approach
                    else:
                        st.error(f"Ошибка бэкенда: {response.json().get('detail')}")
                except Exception as e:
                    st.error(f"Не удалось связаться с сервером обработки: {e}")

# Блок отображения результатов, если они присутствуют в оперативной сессии пользователя
if 'result' in st.session_state:
    st.write("---")
    st.subheader(f"📈 Результаты разбора метода: {st.session_state['method_used']}")
    
    res = st.session_state['result']
    metadata = res.get("metadata", {})
    metrics_list = res.get("metrics", [])
    
    # Визуализируем извлеченные LLM метаданные («шапку» отчета) в виде виджетов KPI
    meta_col1, meta_col2, meta_col3 = st.columns(3)
    meta_col1.metric("Организация", metadata.get("company_name", "Не определена"))
    meta_col2.metric("Тип отчета", metadata.get("report_type", "Не определен"))
    meta_col3.metric("Период", metadata.get("period", "Не определен"))
    
    # Создаем три тематические вкладки (вкладки-табы) для репрезентации структуры данных
    tab1, tab2, tab3 = st.tabs([
        "🌳 Иерархическое дерево отчета", 
        "📊 Таблица показателей (Данные для BI)", 
        "⚙️ Иерархический JSON вывод"
    ])
    
    if metrics_list:
        # --- ФОРМИРОВАНИЕ ПЛОСКОГО DATAFRAME ДЛЯ ВКЛАДКИ 2 ---
        flat_data = []
        for m in metrics_list:
            raw_code = m.get("code")
            item_name = m.get("item_name", "").strip() if m.get("item_name") else ""
            
            # Полностью убираем пустые технические строки-призраки и остатки псевдографики
            if not item_name or item_name in ["-", "--", "---"]:
                continue
                
            vals = m.get("values", {}) if m.get("values") else {}
            level = m.get("hierarchy_level", 0)
            
            # Строгая проверка наличия реального кода бухгалтерского счета
            if raw_code is None or str(raw_code).strip() in ["", "None", "null"]:
                code_str = ""
                # Если кода нет, но уровень был выставлен некорректно, принудительно опускаем до конечной аналитики (2)
                if level > 2 or level < 0:
                    level = 2
            else:
                code_str = str(raw_code).strip()
                # Страховочный эвристический пересчет уровней при повреждении или сбоях иерархии
                if level > 2 or level < 0:
                    if len(code_str) == 2 or code_str.endswith("00") or code_str == "ИТОГО":
                        level = 0  # Верхнеуровневый балансовый счет / заголовок
                    else:
                        level = 1  # Субсчет
            
            # Выставляем правильные визуальные псевдографические маркеры отступов для табличного представления
            indent = ""
            if level == 1:
                indent = "├── 📁 "
            elif level == 2:
                indent = "    └── 📄 "
            else:
                indent = "💼 "
                
            display_name = f"{indent}{code_str} {item_name}".strip() if code_str else f"{indent}{item_name}".strip()
            
            # Наполняем плоскую структуру словаря для трансформации в Pandas DataFrame
            flat_data.append({
                "Код счета": code_str if code_str else None,
                "Наименование статьи": display_name,
                "Уровень вложенности": level,
                "Нач. Сальдо (Дт)": vals.get("b_debit"),
                "Нач. Сальдо (Кт)": vals.get("b_credit"),
                "Обороты (Дт)": vals.get("o_debit"),
                "Обороты (Кт)": vals.get("o_credit"),
                "Кон. Сальдо (Дт)": vals.get("e_debit"),
                "Кон. Сальдо (Кт)": vals.get("e_credit"),
            })
        df = pd.DataFrame(flat_data)

        # --- ВКЛАДКА 1: ИНТЕРАКТИВНОЕ ДЕРЕВО (EXPANDERS) ---
        with tab1:
            st.info("Разверните счета верхнего уровня для просмотра субсчетов и конечной аналитики контрагентов.")
            
            # Инициализируем переменные-указатели текущего логического контейнера для построения иерархического дерева
            current_level_0 = None
            current_level_1 = None
            
            for m in metrics_list:
                raw_code = m.get("code")
                name = m.get("item_name", "").strip() if m.get("item_name") else ""
                
                # Повторный запуск антимусорной фильтрации внутри вкладки дерева
                if not name or name in ["-", "--", "---"]:
                    continue
                    
                level = m.get("hierarchy_level", 0)
                vals = m.get("values", {}) or {}
                
                # Нормализация кодов для корректной отрисовки иерархического дерева expander'ов
                if raw_code is None or str(raw_code).strip() in ["", "None", "null"]:
                    code_str = ""
                    if level > 2 or level < 0:
                        level = 2
                else:
                    code_str = str(raw_code).strip()
                    if level > 2 or level < 0:
                        if len(code_str) == 2 or code_str.endswith("00") or code_str == "ИТОГО":
                            level = 0
                        else:
                            level = 1
                
                # Конструируем информативную строку с финансовыми итогами по текущему узлу дерева
                sums_str = f"| Нач: Дт {vals.get('b_debit') or 0} / Кт {vals.get('b_credit') or 0} | Об: Дт {vals.get('o_debit') or 0} / Кт {vals.get('o_credit') or 0} | Кон: Дт {vals.get('e_debit') or 0} / Кт {vals.get('e_credit') or 0}"
                # Конструируем информативную строку с финансовыми итогами по текущему узлу дерева
                sums_str = f"| Нач: Дт {vals.get('b_debit') or 0} / Кт {vals.get('b_credit') or 0} | Об: Дт {vals.get('o_debit') or 0} / Кт {vals.get('o_credit') or 0} | Кон: Дт {vals.get('e_debit') or 0} / Кт {vals.get('e_credit') or 0}"
                
                # Если строка уровня 0 (Счет верхнего уровня/Раздел)
                if level == 0:
                    # Создаем интерактивный выпадающий спойлер (контейнер) верхнего уровня
                    current_level_0 = st.expander(f"💼 **Раздел/Счет {code_str} {name}** {sums_str}")
                    current_level_1 = None  # Сбрасываем указатель субсчета, так как начался новый раздел
                # Если строка уровня 1 (Субсчет)
                elif level == 1:
                    # Если есть активный контейнер верхнего уровня, рендерим субсчет внутри него
                    if current_level_0 is not None:
                        with current_level_0:
                            st.markdown(f"    📁 **Статья/Субсчет {code_str} {name}**")
                            st.caption(f"        {sums_str}")
                        # Устанавливаем текущий субсчет в качестве контекста для вложенной аналитики
                        current_level_1 = current_level_0
                    else:
                        # Корневой рендеринг субсчета на случай нарушения структуры
                        st.markdown(f"📁 **Статья/Субсчет {code_str} {name}**")
                        st.caption(f"    {sums_str}")
                        current_level_1 = None
                # Если строка уровня 2 (Конечная аналитика/Субконто/Контрагент)
                elif level == 2:
                    # Рендерим аналитику внутри спойлера субсчета с соответствующим отступом
                    if current_level_1 is not None:
                        with current_level_1:
                            st.markdown(f"        📄 *{name}* — `{sums_str}`")
                    # Если субсчета не было, но есть раздел уровня 0, помещаем напрямую в него
                    elif current_level_0 is not None:
                        with current_level_0:
                            st.markdown(f"        📄 *{name}* — `{sums_str}`")
                    else:
                        # Автономный вывод строки аналитики без контекста
                        st.markdown(f"📄 *{name}* — `{sums_str}`")

        # --- ВКЛАДКА 2: ТАБЛИЦА ПОКАЗАТЕЛЕЙ ДЛЯ BI ---
        with tab2:
            # Отрисовываем плоскую таблицу на всю доступную ширину контейнера, скрывая технический индекс Pandas
            st.dataframe(df, use_container_width=True, hide_index=True)
            
            # Скачивание иерархического CSV с BOM кодировкой (utf-8-sig) под корректное отображение кириллицы в MS Excel
            csv_data = df.to_csv(index=False).encode('utf-8-sig')
            # Кнопка для выгрузки сформированного датафрейма в файл аналитики
            st.download_button(
                label="📥 Скачать структурированное дерево в CSV для аналитики",
                data=csv_data,
                file_name="extracted_1c_tree.csv",
                mime="text/csv"
            )
    else:
        # Обработка исключений и вывод предупреждений на случай пустых или некорректных данных от бэкенда
        with tab1:
            st.warning("Показатели не обнаружены или структура отчета нарушена.")
        with tab2:
            st.warning("Показатели не обнаружены.")
            
    # --- ВКЛАДКА 3: СЫРОЙ JSON ---
    with tab3:
        # Интерактивный виджет для просмотра и ручного анализа сырого древовидного ответа JSON от API-сервера
        st.json(res)
