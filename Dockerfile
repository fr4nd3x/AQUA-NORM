FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# OCR para informes escaneados: el binario y los idiomas no vienen con pip.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        tesseract-ocr tesseract-ocr-spa tesseract-ocr-eng \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt backend/requirements-ai.txt backend/
RUN pip install --upgrade pip \
    && pip install -r backend/requirements.txt -r backend/requirements-ai.txt

COPY backend backend
COPY frontend frontend

RUN mkdir -p /app/storage/uploads /app/storage/exports /app/storage/tessdata \
    && useradd --create-home --uid 10001 aquanorm \
    && chown -R aquanorm:aquanorm /app

USER aquanorm
WORKDIR /app/backend

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health')"]

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
