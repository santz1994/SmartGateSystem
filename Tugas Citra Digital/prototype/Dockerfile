FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    SGS_HOST=0.0.0.0 \
    SGS_PORT=5000 \
    SGS_USE_ONNX=1 \
    SGS_ENABLE_SECONDARY_OCR=0

WORKDIR /app

# Dependensi sistem minimum untuk OpenCV headless & PaddleOCR
RUN apt-get update \
    && apt-get install -y --no-install-recommends libglib2.0-0 libgl1 libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# Opsional untuk build ringan CI tanpa engine OCR:
#   docker build --build-arg INSTALL_OCR=0 -t smartgate:ci .
ARG INSTALL_OCR=1

COPY requirements.txt requirements-ocr.txt ./
RUN pip install --no-cache-dir -r requirements.txt \
    && pip install --no-cache-dir onnxruntime \
    && if [ "$INSTALL_OCR" = "1" ]; then pip install --no-cache-dir -r requirements-ocr.txt; fi

COPY . .

RUN mkdir -p /app/data/logs /app/data/snapshots /app/runs

EXPOSE 5000

CMD ["python", "run.py", "--prod", "--host", "0.0.0.0", "--port", "5000"]
