FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt

COPY config/ ./config/
COPY main.py ./collect/main.py
COPY schemas/ ./collect/schemas/

ENTRYPOINT ["python", "collect/main.py"]