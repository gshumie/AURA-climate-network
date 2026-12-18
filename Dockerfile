FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=8000

WORKDIR /app

COPY pyproject.toml requirements.txt README.md ./
COPY aura ./aura
COPY config ./config

RUN pip install --upgrade pip && \
    pip install -r requirements.txt && \
    pip install --no-deps -e .

EXPOSE 8000

CMD ["sh", "-c", "uvicorn aura.api.app:app --host 0.0.0.0 --port ${PORT:-8000}"]
