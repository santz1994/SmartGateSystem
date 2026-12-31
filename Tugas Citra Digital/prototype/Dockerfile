# --- Stage 1: Build React + Vite + TypeScript SPA (Node.js build-time only) ---
FROM node:22-alpine AS frontend-builder

WORKDIR /build/frontend

COPY ["Tugas Citra Digital/prototype/frontend/package.json", "Tugas Citra Digital/prototype/frontend/package-lock.json", "./"]
RUN npm ci

COPY ["Tugas Citra Digital/prototype/frontend/", "./"]
RUN npm run build

# --- Stage 2: Python Slim Runtime (Zero Node.js in production image) ---
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    SGS_HOST=0.0.0.0 \
    SGS_PORT=5000 \
    SGS_USE_ONNX=1 \
    SGS_ENABLE_SECONDARY_OCR=0 \
    SGS_UI_MODE=spa

WORKDIR /app

# Dependensi sistem minimum untuk OpenCV headless & PaddleOCR
RUN apt-get update \
    && apt-get install -y --no-install-recommends libglib2.0-0 libgl1 libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --system --uid 10001 --create-home app \
    && mkdir -p /app/data/logs /app/data/snapshots /app/runs \
    && chown -R app:app /app/data /home/app

# Opsional untuk build ringan CI tanpa engine OCR:
#   docker build --build-arg INSTALL_OCR=0 -t smartgate:ci .
ARG INSTALL_OCR=1

COPY ["Tugas Citra Digital/prototype/requirements.txt", "Tugas Citra Digital/prototype/requirements-ocr.txt", "./"]
RUN pip install --no-cache-dir -r requirements.txt \
    && pip install --no-cache-dir onnxruntime \
    && if [ "$INSTALL_OCR" = "1" ]; then pip install --no-cache-dir -r requirements-ocr.txt; fi

COPY ["Tugas Citra Digital/prototype/run.py", "./run.py"]
COPY ["Tugas Citra Digital/prototype/app", "./app"]
COPY --from=frontend-builder /build/app/static/spa ./app/static/spa
COPY ["smartgate-artifacts-Y11N/best.onnx", "./runs/detect/smartgate-colab-v8-yolo11n/weights/best.onnx"]
COPY ["smartgate-artifacts-Y11N/evaluation_summary.json", "smartgate-artifacts-Y11N/results.csv", "./runs/detect/smartgate-colab-v8-yolo11n/"]
COPY ["smartgate-artifacts-Y8N/best.onnx", "./runs/detect/smartgate-colab-v8-yolov8n/weights/best.onnx"]
COPY ["smartgate-artifacts-Y8N/evaluation_summary.json", "smartgate-artifacts-Y8N/results.csv", "./runs/detect/smartgate-colab-v8-yolov8n/"]

RUN python -c "from pathlib import Path; files=(Path('runs/detect/smartgate-colab-v8-yolo11n/weights/best.onnx'), Path('runs/detect/smartgate-colab-v8-yolov8n/weights/best.onnx')); invalid=[str(p) for p in files if not p.is_file() or p.stat().st_size < 1048576]; raise SystemExit('Missing model weights or Git LFS pointer: ' + ', '.join(invalid) if invalid else 0)"

EXPOSE 5000

HEALTHCHECK --interval=30s --timeout=5s --start-period=120s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:5000/login', timeout=4)"]

USER app

CMD ["python", "run.py", "--prod", "--host", "0.0.0.0", "--port", "5000"]
