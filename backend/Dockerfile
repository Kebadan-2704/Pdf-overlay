FROM python:3.11-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

# Install LibreOffice headless Writer and standard office fonts for Engine B Smart Reflow
RUN apt-get update && apt-get install -y --no-install-recommends \
    libreoffice-writer \
    libreoffice-common \
    fonts-liberation \
    fonts-dejavu-core \
    fonts-noto-core \
    libpq5 \
    curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install --upgrade pip && pip install -r requirements.txt

COPY . .

# Create non-root execution user and isolated storage root
RUN useradd --create-home --shell /bin/bash appuser \
    && mkdir -p /data/storage/templates /data/storage/uploads /data/storage/previews /data/storage/outputs /data/storage/temporary \
    && chown -R appuser:appuser /app /data/storage

USER appuser

EXPOSE 8000

CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
