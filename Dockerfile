# Используем стабильный и легковесный базовый образ Python
FROM python:3.11-slim

# Настраиваем рабочую директорию внутри контейнера
WORKDIR /app

# Устанавливаем минимально необходимые системные зависимости
RUN apt-get update && apt-get install -y \
    build-essential \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Копируем списки зависимостей и устанавливаем их без сохранения кэша
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Копируем код приложения и датасеты в контейнер
COPY app/ ./app/
COPY data/ ./data/

# Открываем порты для FastAPI бэкенда (8000) и Streamlit фронтенда (8501)
EXPOSE 8000
EXPOSE 8501
