FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=8000

RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY ml/pyproject.toml /app/ml/pyproject.toml
COPY ml/src /app/ml/src
COPY ml/artifacts /app/ml/artifacts
COPY apps/backend /app/apps/backend

RUN pip install --upgrade pip setuptools wheel \
    && pip install /app/ml /app/apps/backend

WORKDIR /app/apps/backend
EXPOSE 8000

CMD ["sh", "-c", "python scripts/seed_db.py && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
