"""Konfigurasi prototipe Smart Gate.

Semua path & ambang keputusan terpusat di sini. Ambang dapat dioverride runtime
lewat tabel ``system_settings`` (lihat :mod:`app.db`).
"""

from __future__ import annotations

import os
from pathlib import Path

# --- Batas thread CPU (dipasang SEBELUM paddle/torch/cv2 termuat) -------------
# PaddlePaddle, PyTorch, dan OpenCV masing-masing membuka pool thread sendiri
# (bawaan ~10 thread pada CPU 4-core) sehingga saling berebut CPU: pemindaian
# justru lambat dan mesin terus di 90-100%. Setengah core logis≈ core fisik —
# cukup untuk model kecil. OMP_WAIT_POLICY=PASSIVE agar thread tidur saat idle,
# bukan memutar CPU. Override: env SGS_CPU_THREADS.
CPU_THREADS = int(os.getenv("SGS_CPU_THREADS", str(max(1, (os.cpu_count() or 4) // 2))))
os.environ.setdefault("OMP_NUM_THREADS", str(CPU_THREADS))
os.environ.setdefault("MKL_NUM_THREADS", str(CPU_THREADS))
os.environ.setdefault("OPENBLAS_NUM_THREADS", str(CPU_THREADS))
os.environ.setdefault("OMP_WAIT_POLICY", "PASSIVE")

BASE_DIR = Path(__file__).resolve().parent.parent
# Versi statis untuk cache-busting app.js/style.css (L5).
APP_VERSION = "2026.12.31a"
# Mode antarmuka default: 'legacy' (Jinja2) atau 'spa' (React + Vite di /app/).
UI_MODE = os.getenv("SGS_UI_MODE", "legacy").strip().lower()
DATA_DIR = Path(os.getenv("SGS_DATA_DIR", BASE_DIR / "data"))
LOG_DIR = Path(os.getenv("SGS_LOG_DIR", DATA_DIR / "logs"))
SNAPSHOT_DIR = DATA_DIR / "snapshots"
DIAGNOSTIC_DIR = DATA_DIR / "diag" / "ocr_failed"
DB_PATH = Path(os.getenv("SGS_DB", DATA_DIR / "smartgate.db"))
MAX_PAIR_DWELL_HOURS = max(1, int(os.getenv("SGS_MAX_PAIR_DWELL_HOURS", "168")))
DIAGNOSTIC_COOLDOWN_SECONDS = 30.0
MAX_DIAGNOSTIC_BUNDLES = 10

# Password akun seed default (override via env sebelum deployment jaringan).
ADMIN_PASSWORD = os.getenv("SGS_ADMIN_PASSWORD", "admin123")
SATPAM_PASSWORD = os.getenv("SGS_SATPAM_PASSWORD", "satpam123")
HRGA_PASSWORD = os.getenv("SGS_HRGA_PASSWORD", "hrga123")
BEACUKAI_PASSWORD = os.getenv("SGS_BEACUKAI_PASSWORD", "beacukai123")

# Ambang default. Nilai ini yang dipakai bila baris system_settings tidak ada.
CAMERA_MODE = os.getenv("SGS_CAMERA_MODE", "hybrid").strip().lower()
MOTION_GATE_ENABLED = os.getenv("SGS_MOTION_GATE_ENABLED", "1").strip().lower() not in {"0", "false", "no"}
ENABLE_CROSS_LANE_ASSIST = os.getenv("SGS_ENABLE_CROSS_LANE_ASSIST", "0").strip().lower() in {"1", "true", "yes"}
CROSS_DIR_COOLDOWN_SECONDS = float(os.getenv("SGS_CROSS_DIR_COOLDOWN_SECONDS", "15"))
INFER_FRAME_TTL_SECONDS = float(os.getenv("SGS_INFER_FRAME_TTL_SECONDS", "1.5"))
CAMERA_RING_BUFFER_SIZE = max(2, int(os.getenv("SGS_CAMERA_RING_BUFFER_SIZE", "6")))

DEFAULT_CAMERA_RTSP: dict[str, str] = {
    "cam_in_approach": os.getenv("SGS_CAM_IN_APPROACH_RTSP", ""),
    "cam_in_gate": os.getenv("SGS_CAM_IN_GATE_RTSP", ""),
    "cam_out_approach": os.getenv("SGS_CAM_OUT_APPROACH_RTSP", ""),
    "cam_out_gate": os.getenv("SGS_CAM_OUT_GATE_RTSP", ""),
}

DEFAULTS: dict[str, float] = {
    "plat_confidence_threshold": 0.85,
    "sticker_confidence_threshold": 0.80,
    "fused_confidence_threshold": 0.90,
    "low_confidence_floor": 0.60,
    "session_window_seconds": 3.0,
    "multi_camera_bonus": 0.05,
    "clahe_clip_limit": 2.0,
    "frame_vote_minimum": 2.0,
    "motion_gate_enabled": 1.0 if MOTION_GATE_ENABLED else 0.0,
    "cross_lane_assist_enabled": 1.0 if ENABLE_CROSS_LANE_ASSIST else 0.0,
    "cross_dir_cooldown_seconds": CROSS_DIR_COOLDOWN_SECONDS,
    "yolo_conf_threshold": float(os.getenv("SGS_YOLO_CONF", "0.35")),
    "yolo_iou_threshold": float(os.getenv("SGS_YOLO_IOU", "0.45")),
    "registered_only_auto_open": 1.0,
    "modal_confidence_threshold": 0.77,
    "approach_cache_ttl_seconds": 25.0,
    "approach_corroboration_bonus": 0.06,
}

# Bobot fusi: stiker adalah *penguat*, bukan syarat.
FUSION_WEIGHTS = {"plate": 1.0, "sticker": 0.95}

# Feature flag UI Stiker QR (default 0 agar antarmuka fokus ke pembacaan TNKB).
SHOW_STICKER_UI: bool = os.getenv("SGS_SHOW_STICKER_UI", "0").strip().lower() in ("1", "true", "yes")

# Skor minimum (0.0–1.0) agar hasil deteksi dicatat ke gate_logs (default 0.60 = 60%).
MIN_LOG_SCORE: float = float(os.getenv("SGS_MIN_LOG_SCORE", "0.60"))

# PaddleOCR adalah backend produksi (terbukti jauh lebih akurat pada font plat
# Indonesia); EasyOCR jatuh jadi fallback otomatis bila PaddleOCR tidak terpasang
# atau gagal inisialisasi. Override runtime lewat SGS_OCR_BACKEND.
OCR_BACKEND = os.getenv("SGS_OCR_BACKEND", "paddleocr").lower()
# Matikan fallback lintas-framework (PaddleOCR -> EasyOCR/PyTorch) secara default
# (PERF-1) agar satu bacaan gagal tidak memuat PyTorch ±1,5 GB ke RAM secara permanen.
ENABLE_SECONDARY_OCR = os.getenv("SGS_ENABLE_SECONDARY_OCR", "0").strip().lower() in {"1", "true", "yes"}
# Simpan file PNG penuh untuk seluruh tahap pipeline hanya bila diaktifkan (PERF-4);
# saat default (False), hanya best frame yang disimpan sebagai .jpg cepat.
SAVE_PIPELINE_STAGES = os.getenv("SGS_SAVE_PIPELINE_STAGES", "0").strip().lower() in {"1", "true", "yes"}
CLAHE_CLIP_LIMIT = float(os.getenv("SGS_CLAHE_CLIP_LIMIT", str(DEFAULTS["clahe_clip_limit"])))
DETECTION_GAMMA = float(os.getenv("SGS_DETECTION_GAMMA", "1.15"))
DETECTION_ROI = tuple(
    float(part) for part in os.getenv("SGS_DETECTION_ROI", "0.05,0.35,0.95,1.0").split(",")
)

# Batas ukuran upload (MB) untuk foto manual.
MAX_UPLOAD_MB = 16

REPO_ROOT = BASE_DIR.parent.parent

# Ambang deteksi YOLO produksi CPU-only (menekan FP background tanpa mengorbankan
# recall plat asli; tetap bisa dioverride via env SGS_YOLO_CONF / SGS_YOLO_IOU).
YOLO_CONF_THRESHOLD = float(os.getenv("SGS_YOLO_CONF", "0.35"))
YOLO_IOU_THRESHOLD = float(os.getenv("SGS_YOLO_IOU", "0.45"))

# --- Skema kelas model deteksi (v8 Multi-Class vs v7 Legacy) -----------------
# v8 Multi-Class (6 kelas, urutan WAJIB persis seperti data_v8_multiclass.yaml):
#   0: number-plate, 1: car, 2: motorcycle, 3: bus, 4: truck, 5: person
# v7 Legacy hanya punya 1 kelas (number-plate) — tetap didukung penuh.
PLATE_CLASS_ID = 0
VEHICLE_CLASS_IDS: frozenset[int] = frozenset({1, 2, 3, 4})
PERSON_CLASS_ID = 5
MULTI_CLASS_NAMES: tuple[str, ...] = (
    "number-plate",
    "car",
    "motorcycle",
    "bus",
    "truck",
    "person",
)
MULTI_CLASS_NC = len(MULTI_CLASS_NAMES)
# nc >= ambang ini -> model v8 Multi-Class -> Vehicle-First Containment Gate aktif.
MULTI_CLASS_MIN_NC = 6

# --- Vehicle-First Containment Gate -----------------------------------------
# Kandidat number-plate hanya diteruskan ke OCR bila berada DI DALAM kotak
# kendaraan (car/motorcycle/bus/truck).
CONTAINMENT_OVERLAP_MIN = float(os.getenv("SGS_CONTAINMENT_OVERLAP", "0.65"))
CONTAINMENT_CENTER_MARGIN = float(os.getenv("SGS_CONTAINMENT_MARGIN", "0.05"))
GATE_SKIP_REASON = (
    "Tidak ada kendaraan terdeteksi — objek non-kendaraan/manusia membawa plat diabaikan"
)

# Prioritaskan artefak best.onnx (ONNX Runtime) bila paket onnxruntime terpasang
# agar inferensi CPU lebih hemat RAM & cepat. Set SGS_USE_ONNX=0 untuk paksa .pt.
USE_ONNX = os.getenv("SGS_USE_ONNX", "1").strip().lower() not in {"0", "false", "no"}

# Urutan pencarian default bobot detektor YOLO (Single-Pass ONNX, CPU-only):
#   1. Dataset v8 multi-kelas (6 kelas, Vehicle-First, 70 epoch):
#      YOLO11n adalah model default dan pemenang benchmark (Test mAP@50 77,53%
#      [number-plate 93,54%], ONNX CPU 1-thread Avg 99,74 ms / P95 114,19 ms,
#      ukuran 10,67 MB, paritas ONNX 5/5); YOLOv8n adalah model pembanding.
#   2. Artefak lokal repo (`smartgate-artifacts-Y11N` / `Y8N`) untuk dataset v8.
#   3. v7 Legacy (1 kelas number-plate) sebagai fallback kompatibilitas mundur.
YOLO_ONNX_CANDIDATES: tuple[Path, ...] = (
    BASE_DIR / "runs" / "detect" / "smartgate-colab-v8-yolo11n" / "weights" / "best.onnx",
    BASE_DIR / "runs" / "detect" / "smartgate-colab-v8-yolov8n" / "weights" / "best.onnx",
    REPO_ROOT / "smartgate-artifacts-Y11N" / "best.onnx",
    REPO_ROOT / "smartgate-artifacts-Y8N" / "best.onnx",
    BASE_DIR / "runs" / "detect" / "smartgate-colab-v7-yolo11n" / "weights" / "best.onnx",
    BASE_DIR / "runs" / "detect" / "smartgate-colab-v7-yolov8n" / "weights" / "best.onnx",
)
YOLO_MODEL_CANDIDATES: tuple[Path, ...] = (
    BASE_DIR / "runs" / "detect" / "smartgate-colab-v8-yolo11n" / "weights" / "best.pt",
    BASE_DIR / "runs" / "detect" / "smartgate-colab-v8-yolov8n" / "weights" / "best.pt",
    REPO_ROOT / "smartgate-artifacts-Y11N" / "best.pt",
    REPO_ROOT / "smartgate-artifacts-Y8N" / "best.pt",
    BASE_DIR / "runs" / "detect" / "smartgate-colab-v7-yolo11n" / "weights" / "best.pt",
    BASE_DIR / "runs" / "detect" / "smartgate-colab-v7-yolov8n" / "weights" / "best.pt",
)


def onnxruntime_available() -> bool:
    """True bila paket ``onnxruntime`` terpasang dan siap menjalankan model ``.onnx``."""
    import importlib.util

    return importlib.util.find_spec("onnxruntime") is not None


def onnx_backend_available() -> bool:
    """True bila runtime ONNX tersedia (``onnxruntime`` atau ``cv2.dnn`` bawaan OpenCV)."""
    import importlib.util

    return (
        importlib.util.find_spec("onnxruntime") is not None
        or importlib.util.find_spec("cv2") is not None
    )


def resolve_yolo_model_path() -> Path:
    """Kembalikan path bobot YOLO default dari env atau kandidat pertama yang tersedia."""
    env_path = os.getenv("SGS_YOLO_WEIGHTS", "").strip()
    if env_path:
        return Path(env_path)
    use_onnx = os.getenv("SGS_USE_ONNX", "1").strip().lower() not in {"0", "false", "no"}
    if use_onnx and onnx_backend_available():
        for candidate in YOLO_ONNX_CANDIDATES:
            if candidate.is_file():
                return candidate
    for candidate in YOLO_MODEL_CANDIDATES:
        if candidate.is_file():
            return candidate
    return YOLO_MODEL_CANDIDATES[0]


YOLO_MODEL_PATH: Path = resolve_yolo_model_path()


def ensure_dirs() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
    DIAGNOSTIC_DIR.mkdir(parents=True, exist_ok=True)
