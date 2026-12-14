"""Backend deteksi plat berbasis YOLO (opsional).

Pipeline OpenCV klasik di :mod:`app.pipeline` tetap dipakai sebagai *fallback*
CPU. Modul ini menyalakan jalur akurasi tinggi hanya bila pengguna memasang
``ultralytics`` **dan** menunjuk file bobot hasil training:

.. code-block:: powershell

    $env:SGS_YOLO_WEIGHTS = "$PWD\\runs\\detect\\train\\weights\\best.pt"
    python run.py

Kontrak keluaran disamakan dengan :func:`app.pipeline.detect_plates` supaya
seluruh lapisan di atasnya (OCR, fusi, log) tidak perlu tahu backend mana yang
aktif. Bobot belum ada -> :func:`available` mengembalikan ``False`` dan pipeline
klasik yang jalan; jadi tidak ada dependensi baru yang wajib dipasang.
"""

from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path
from typing import Any, Iterable

from . import config
from .pipeline import (
    Detection,
    four_point_transform,
    normalize_plate_size,
    order_points,
    plate_plausibility,
    plate_texture_ok,
    snap_to_text_band,
    plate_border_score,
    pad_crop,
)

ENV_VAR = "SGS_YOLO_WEIGHTS"
CONF_ENV = "SGS_YOLO_CONF"
IOU_ENV = "SGS_YOLO_IOU"
# Ambang default produksi CPU-only (v7): menekan false positive background
# dan menjaga latensi P95 < 150 ms tanpa mengorbankan recall plat asli.
# Tetap dapat dioverride via env SGS_YOLO_CONF / SGS_YOLO_IOU.
DEFAULT_CONF = config.YOLO_CONF_THRESHOLD
DEFAULT_IOU = config.YOLO_IOU_THRESHOLD
MIN_PLAUSIBILITY = 0.10
OCR_PADDING_X = 0.08
OCR_PADDING_Y = 0.10
MAX_BOX_AREA_RATIO = 0.15
ASPECT_RANGES = {
    # Box YOLO bersifat axis-aligned; perspektif dapat menurunkan rasio
    # plat motor yang sebenarnya sekitar 2.4 menjadi sekitar 1.2.
    "motorcycle": (1.20, 3.80),
    "car": (1.80, 5.00),
    "truck": (1.30, 5.00),
    "custom": (1.20, 5.00),
}


VARIANT_ENV = "SGS_YOLO_VARIANT"
ONNX_ENV = "SGS_USE_ONNX"
# Prioritas generasi bobot: v8 Multi-Class (6 kelas, Vehicle-First) dulu,
# lalu fallback otomatis ke v7 Legacy (1 kelas number-plate).
GENERATIONS: tuple[str, ...] = ("v8", "v7")
VARIANT_RUN_DIRS: dict[str, dict[str, str]] = {
    "yolo11n": {
        "v8": "runs/detect/smartgate-colab-v8-yolo11n",
        "v7": "runs/detect/smartgate-colab-v7-yolo11n",
    },
    "yolov8n": {
        "v8": "runs/detect/smartgate-colab-v8-yolov8n",
        "v7": "runs/detect/smartgate-colab-v7-yolov8n",
    },
}
# Target utama generasi v8 Multi-Class (fallback v7 tetap ditangani via VARIANT_RUN_DIRS).
VARIANTS: dict[str, str] = {
    "yolo11n": "runs/detect/smartgate-colab-v8-yolo11n/weights/best.pt",
    "yolov8n": "runs/detect/smartgate-colab-v8-yolov8n/weights/best.pt",
}
ONNX_VARIANTS: dict[str, str] = {
    "yolo11n": "runs/detect/smartgate-colab-v8-yolo11n/weights/best.onnx",
    "yolov8n": "runs/detect/smartgate-colab-v8-yolov8n/weights/best.onnx",
}
ARTIFACT_FALLBACKS: dict[str, Path] = {
    "yolo11n": config.REPO_ROOT / "smartgate-artifacts-Y11N" / "best.pt",
    "yolov8n": config.REPO_ROOT / "smartgate-artifacts-Y8N" / "best.pt",
}
ARTIFACT_ONNX_FALLBACKS: dict[str, Path] = {
    "yolo11n": config.REPO_ROOT / "smartgate-artifacts-Y11N" / "best.onnx",
    "yolov8n": config.REPO_ROOT / "smartgate-artifacts-Y8N" / "best.onnx",
}
_raw_variant = os.getenv(VARIANT_ENV, "yolo11n").strip()
_variant: str = _raw_variant if _raw_variant in VARIANTS else "yolo11n"


def _use_onnx() -> bool:
    """Aktif bila SGS_USE_ONNX!=0 dan backend ONNX (onnxruntime / cv2.dnn) tersedia."""
    enabled = os.getenv(ONNX_ENV, "1").strip().lower() not in {"0", "false", "no"}
    return enabled and config.onnx_backend_available()


def _onnx_runtime_name() -> str:
    return "onnxruntime" if config.onnxruntime_available() else "opencv-dnn-onnx"


def _num_classes_from_names(raw: Any) -> int:
    """Hitung ``nc`` dari payload ``names`` (JSON / literal Python dict|list)."""
    if not raw:
        return 0
    import ast

    if isinstance(raw, (list, tuple)):
        return len(raw)
    if isinstance(raw, dict):
        return len(raw)
    text = str(raw).strip()
    if not text:
        return 0
    for parser in (json.loads, ast.literal_eval):
        try:
            parsed = parser(text)
        except (ValueError, SyntaxError, TypeError):
            continue
        if isinstance(parsed, (list, tuple, dict)) and parsed:
            return len(parsed)
    return 0


def _num_classes_from_shape(shape: Any) -> int:
    """Output YOLOv8/v11 = ``(1, 4 + nc, anchors)`` -> ``nc = channels - 4``."""
    try:
        dims = list(shape)
    except TypeError:
        return 0
    if len(dims) != 3:
        return 0
    a, b = dims[1], dims[2]
    for channels, anchors in ((a, b), (b, a)):
        if isinstance(channels, int) and isinstance(anchors, int) and 5 <= channels < anchors:
            return channels - 4
    return 0


def _num_classes_from_ort_session(session: Any) -> int:
    try:
        meta = session.get_modelmeta()
        custom = getattr(meta, "custom_metadata_map", None) or {}
        count = _num_classes_from_names(custom.get("names"))
        if count:
            return count
    except Exception:  # noqa: BLE001
        pass
    try:
        for output in session.get_outputs():
            count = _num_classes_from_shape(getattr(output, "shape", None))
            if count:
                return count
    except Exception:  # noqa: BLE001
        pass
    return 0


def _num_classes_from_onnx_file(weight_file: Path) -> int:
    """Tebak ``nc`` dari berkas ``.onnx`` tanpa runtime (fallback cv2.dnn)."""
    try:
        import onnx

        model = onnx.load(str(weight_file), load_external_data=False)
        for prop in getattr(model, "metadata_props", []) or []:
            if getattr(prop, "key", "") == "names":
                count = _num_classes_from_names(getattr(prop, "value", ""))
                if count:
                    return count
        for output in model.graph.output:
            count = _num_classes_from_shape(
                [d.dim_value or d.dim_param for d in output.type.tensor_type.shape.dim]
            )
            if count:
                return count
    except Exception:  # noqa: BLE001
        pass
    # Pemindaian byte terakhir: metadata Ultralytics menyimpan `names` sebagai string.
    try:
        blob = weight_file.read_bytes()
    except OSError:
        return 0
    marker = b"names"
    pos = blob.find(marker)
    while pos != -1:
        window = blob[pos : pos + 4096].decode("utf-8", errors="ignore")
        start = window.find("{")
        if start == -1:
            start = window.find("[")
        if start != -1:
            for end_char in ("}", "]"):
                end = window.find(end_char, start)
                if end != -1:
                    count = _num_classes_from_names(window[start : end + 1])
                    if count:
                        return count
        pos = blob.find(marker, pos + len(marker))
    return 0


class _OnnxYoloRunner:
    """Runner YOLOv8/YOLOv11 ``.onnx`` murni (tanpa ``torch`` / ``ultralytics``).

    Menghindari konflik DLL Windows antara PaddlePaddle dan ``torch\\lib\\shm.dll``
    sekaligus memangkas pemakaian RAM produksi CPU. Menggunakan ``onnxruntime``
    bila terpasang, atau ``cv2.dnn.readNetFromONNX`` bawaan OpenCV.
    """

    def __init__(self, weight_file: Path, imgsz: int = 640) -> None:
        self.path = weight_file
        self.imgsz = imgsz
        self.backend = "opencv-dnn-onnx"
        self.num_classes = 0
        self._ort_session: Any = None
        self._ort_input_name: str = ""
        self._cv_net: Any = None

        if config.onnxruntime_available():
            import onnxruntime as ort

            opts = ort.SessionOptions()
            opts.intra_op_num_threads = config.CPU_THREADS
            opts.inter_op_num_threads = 1
            opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
            self._ort_session = ort.InferenceSession(
                str(weight_file), sess_options=opts, providers=["CPUExecutionProvider"]
            )
            self._ort_input_name = self._ort_session.get_inputs()[0].name
            self.backend = "onnxruntime"
            self.num_classes = _num_classes_from_ort_session(self._ort_session)
        else:
            import cv2

            self._cv_net = cv2.dnn.readNetFromONNX(str(weight_file))
            self.backend = "opencv-dnn-onnx"
            self.num_classes = _num_classes_from_onnx_file(weight_file)

    def predict_boxes(
        self, image: Any, conf: float = DEFAULT_CONF, iou: float = DEFAULT_IOU
    ) -> list[tuple[float, float, float, float, float, int]]:
        import cv2
        import numpy as np

        h, w = image.shape[:2]
        if h == 0 or w == 0:
            return []
        size = self.imgsz
        scale = min(size / float(w), size / float(h))
        new_w = max(1, int(round(w * scale)))
        new_h = max(1, int(round(h * scale)))
        resized = cv2.resize(image, (new_w, new_h), interpolation=cv2.INTER_LINEAR)
        pad_x = (size - new_w) // 2
        pad_y = (size - new_h) // 2
        canvas = np.full((size, size, 3), 114, dtype=np.uint8)
        canvas[pad_y : pad_y + new_h, pad_x : pad_x + new_w] = resized

        blob = cv2.dnn.blobFromImage(
            canvas, 1.0 / 255.0, (size, size), swapRB=True, crop=False
        )
        if self._ort_session is not None:
            raw = self._ort_session.run(None, {self._ort_input_name: blob})[0]
        else:
            self._cv_net.setInput(blob)
            raw = self._cv_net.forward()

        preds = np.squeeze(raw, axis=0)
        if preds.ndim == 2 and preds.shape[0] < preds.shape[1]:
            preds = preds.T  # (8400, 4 + nc)
        if preds.ndim != 2 or preds.shape[1] < 5:
            return []

        cls_scores = preds[:, 4:]
        if cls_scores.shape[1] == 1:
            scores = cls_scores[:, 0]
            class_ids = np.zeros(len(scores), dtype=np.int32)
        else:
            class_ids = np.argmax(cls_scores, axis=1)
            scores = cls_scores[np.arange(len(preds)), class_ids]

        keep = scores >= conf
        if not np.any(keep):
            return []

        boxes_xywh = preds[keep, :4]
        scores_kept = scores[keep]
        classes_kept = class_ids[keep]

        cx, cy, bw, bh = (
            boxes_xywh[:, 0],
            boxes_xywh[:, 1],
            boxes_xywh[:, 2],
            boxes_xywh[:, 3],
        )
        x1 = np.clip((cx - bw * 0.5 - pad_x) / scale, 0.0, float(w))
        y1 = np.clip((cy - bh * 0.5 - pad_y) / scale, 0.0, float(h))
        x2 = np.clip((cx + bw * 0.5 - pad_x) / scale, 0.0, float(w))
        y2 = np.clip((cy + bh * 0.5 - pad_y) / scale, 0.0, float(h))

        # Class-aware NMS (standar Ultralytics): geser x/y per class_id agar kotak
        # lintas kelas yang tumpang tindih (mis. person + motorcycle) tidak saling menghapus.
        max_wh = 7680.0
        nms_boxes = [
            [
                float(a) + float(cls_id) * max_wh,
                float(b) + float(cls_id) * max_wh,
                float(c - a),
                float(d - b),
            ]
            for a, b, c, d, cls_id in zip(x1, y1, x2, y2, classes_kept)
        ]
        indices = cv2.dnn.NMSBoxes(
            nms_boxes, scores_kept.astype(float).tolist(), float(conf), float(iou)
        )
        if len(indices) == 0:
            return []

        out: list[tuple[float, float, float, float, float, int]] = []
        for idx in np.asarray(indices).flatten():
            i = int(idx)
            out.append(
                (
                    float(x1[i]),
                    float(y1[i]),
                    float(x2[i]),
                    float(y2[i]),
                    float(scores_kept[i]),
                    int(classes_kept[i]),
                )
            )
        return out


def current_variant() -> str:
    return _variant


def set_variant(name: str) -> None:
    """Ganti model deteksi aktif (yolov8n vs yolo11n) dan muat ulang bobot."""
    global _variant
    if name not in VARIANTS:
        raise ValueError(f"Varian model tidak dikenal: {name}")
    _variant = name
    _model.cache_clear()


def _variant_candidates(name: str, prefer_onnx: bool) -> list[Path]:
    """Urutan kandidat bobot satu varian.

    Prioritas: **v8 Multi-Class** (`runs/detect/smartgate-colab-v8-*`),
    artefak repo (`smartgate-artifacts-Y*`), lalu **v7 Legacy**
    (`runs/detect/smartgate-colab-v7-*`); untuk tiap lokasi ``.onnx``
    didahulukan bila ``prefer_onnx`` aktif.
    """
    base = Path(__file__).resolve().parent.parent
    suffixes = (".onnx", ".pt") if prefer_onnx else (".pt",)
    out: list[Path] = []
    # 1. Generasi v8 lokal
    v8_dir = VARIANT_RUN_DIRS[name]["v8"]
    for suffix in suffixes:
        out.append(base / v8_dir / "weights" / f"best{suffix}")
    # 2. Artefak lokal repo (smartgate-artifacts-Y11N / Y8N)
    for suffix in suffixes:
        artifact = (
            ARTIFACT_ONNX_FALLBACKS[name] if suffix == ".onnx" else ARTIFACT_FALLBACKS[name]
        )
        if artifact not in out:
            out.append(artifact)
    # 3. Fallback generasi v7 legacy (1 kelas)
    v7_dir = VARIANT_RUN_DIRS[name]["v7"]
    for suffix in suffixes:
        out.append(base / v7_dir / "weights" / f"best{suffix}")
    return out


def _generation_from_summary(summary_path: Path) -> tuple[str | None, int]:
    """Baca generasi (``'v8'``/``'v7'``) dan ``nc`` dari ``evaluation_summary.json``."""
    if not summary_path.is_file():
        return None, 0
    try:
        summary = json.loads(summary_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None, 0
    cpu = summary.get("onnx_cpu_benchmark") or {}
    nc = int(cpu.get("num_classes") or 0)
    if not nc and isinstance(summary.get("test_per_class"), dict):
        nc = len(summary["test_per_class"])
    if nc >= config.MULTI_CLASS_MIN_NC:
        return "v8", nc
    model_fields = f"{summary.get('model', '')} {summary.get('onnx_model', '')}".lower()
    if "colab-v8" in model_fields or "-v8-" in model_fields:
        return "v8", nc or config.MULTI_CLASS_NC
    if "colab-v7" in model_fields or "colab-v6" in model_fields:
        return "v7", nc or 1
    return None, nc


def generation_of(path: Path | None, nc: int | None = None) -> str | None:
    """Nilai ``'v8'`` / ``'v7'`` dari jumlah kelas aktual / path / metadata artefak."""
    if nc is not None and nc >= config.MULTI_CLASS_MIN_NC:
        return "v8"
    if path is None:
        return "v7" if nc == 1 else None
    text = str(path).lower()
    if "colab-v8" in text or "-v8-" in text:
        return "v8"
    if "colab-v7" in text or "colab-v6" in text:
        return "v7"
    if "artifacts-y" in text:
        gen_sum, nc_sum = _generation_from_summary(path.parent / "evaluation_summary.json")
        if gen_sum is not None:
            return gen_sum
        if nc_sum >= config.MULTI_CLASS_MIN_NC:
            return "v8"
        onnx_probe = path if path.suffix.lower() == ".onnx" else path.parent / "best.onnx"
        if onnx_probe.is_file():
            nc_onnx = _num_classes_from_onnx_file(onnx_probe)
            if nc_onnx >= config.MULTI_CLASS_MIN_NC:
                return "v8"
        return "v7"
    if nc == 1:
        return "v7"
    return None


def available_variants() -> dict[str, dict[str, Any]]:
    """Daftar varian + status bobot + metrik evaluasi (v8 & v7), untuk halaman /training."""
    base = Path(__file__).resolve().parent.parent
    prefer_onnx = _use_onnx()
    out: dict[str, dict[str, Any]] = {}
    for name, relative in VARIANTS.items():
        candidate = base / relative
        artifact_candidate = ARTIFACT_FALLBACKS[name]
        candidates = _variant_candidates(name, prefer_onnx=prefer_onnx)
        active_file = next((p for p in candidates if p.is_file()), candidate)
        ready = active_file.is_file()

        run_dir = (
            active_file.parent.parent
            if active_file.parent.name == "weights"
            else active_file.parent
        )
        summary_candidates = [
            run_dir / "evaluation_summary.json",
            candidate.parent.parent / "evaluation_summary.json",
            artifact_candidate.parent / "evaluation_summary.json",
        ]
        summary_path = next((p for p in summary_candidates if p.is_file()), None)

        onnx_file = (
            active_file
            if active_file.suffix.lower() == ".onnx"
            else active_file.parent / "best.onnx"
        )
        pt_file = (
            active_file
            if active_file.suffix.lower() == ".pt"
            else active_file.parent / "best.pt"
        )
        nc = 0
        if summary_path is not None:
            _, nc = _generation_from_summary(summary_path)
        if not nc and onnx_file.is_file():
            nc = _num_classes_from_onnx_file(onnx_file)
        gen = generation_of(active_file, nc=nc or None)
        if not nc and gen == "v8":
            nc = config.MULTI_CLASS_NC
        elif not nc and gen == "v7":
            nc = 1

        info: dict[str, Any] = {
            "weights": str(active_file),
            "runtime": _onnx_runtime_name() if active_file.suffix.lower() == ".onnx" else "pytorch",
            "ready": ready,
            "generation": gen,
            "num_classes": nc,
            "multi_class": nc >= config.MULTI_CLASS_MIN_NC,
            "size_mb": round(active_file.stat().st_size / 1e6, 2) if ready else 0.0,
            "onnx_ready": onnx_file.is_file(),
            "onnx_size_mb": round(onnx_file.stat().st_size / 1e6, 2) if onnx_file.is_file() else 0.0,
            "pt_ready": pt_file.is_file(),
            "pt_size_mb": round(pt_file.stat().st_size / 1e6, 2) if pt_file.is_file() else 0.0,
        }
        if summary_path is not None:
            try:
                summary = json.loads(summary_path.read_text(encoding="utf-8"))
                bench = summary.get("ocr_and_gate_benchmark", {}) or {}
                cpu = summary.get("onnx_cpu_benchmark", {}) or {}
                gate_bench = summary.get("vehicle_first_gate_benchmark", {}) or {}
                test_per_cls = summary.get("test_per_class", {}) or {}
                plate_cls = test_per_cls.get("number-plate", {}) or {}
                info["metrics"] = {
                    "val_map50": summary.get("validation", {}).get("mAP50"),
                    "test_map50": summary.get("test", {}).get("mAP50"),
                    "test_map50_95": summary.get("test", {}).get("mAP50_95"),
                    "plate_test_map50": plate_cls.get("mAP50"),
                    "onnx_cpu_avg_ms": cpu.get("avg_ms") or cpu.get("avg_latency_ms"),
                    "onnx_cpu_p95_ms": cpu.get("p95_ms") or cpu.get("p95_latency_ms"),
                    "valid_format_rate": bench.get("valid_format_rate"),
                    "latency_avg_ms": bench.get("avg_end_to_end_latency_ms"),
                    "latency_p95_ms": bench.get("p95_end_to_end_latency_ms"),
                    "fast_exit_skipped": gate_bench.get("test_fast_exit_skipped"),
                    "hard_negative_ocr_calls": gate_bench.get("hard_negative_ocr_calls"),
                }
            except (OSError, ValueError):
                pass
        out[name] = info
    return out


def _default_weights(*, prefer_onnx: bool | None = None) -> Path | None:
    """Pilih bobot training v7: prioritaskan .onnx bila onnxruntime aktif, fallback .pt."""
    use_onnx = _use_onnx() if prefer_onnx is None else prefer_onnx
    candidates: list[Path] = _variant_candidates(_variant, prefer_onnx=use_onnx)
    for name in VARIANTS:
        if name != _variant:
            candidates.extend(_variant_candidates(name, prefer_onnx=use_onnx))
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def weights_path() -> Path | None:
    """File bobot dari variabel lingkungan, bila ada dan benar-benar ada."""
    raw = os.getenv(ENV_VAR, "").strip()
    if raw:
        path = Path(raw)
        return path if path.is_file() else None
    return _default_weights()


@lru_cache(maxsize=1)
def _model() -> Any | None:
    """Muat model sekali saja (lru_cache) & panaskan inferensi. ``None`` bila belum bisa dipakai.

    Untuk file ``.onnx``, pemuatan dilakukan murni lewat :class:`_OnnxYoloRunner`
    (``onnxruntime`` atau ``cv2.dnn``) **tanpa mengimpor ``torch``/``ultralytics``**
    sehingga bebas konflik DLL Windows dengan PaddlePaddle dan jauh lebih hemat RAM.
    """
    path = weights_path()
    if path is None:
        return None

    import numpy as np

    if path.suffix.lower() == ".onnx":
        try:
            runner = _OnnxYoloRunner(path)
            runner.predict_boxes(np.zeros((160, 160, 3), dtype=np.uint8), conf=DEFAULT_CONF)
            return runner
        except Exception:  # noqa: BLE001
            fallback_pt = _default_weights(prefer_onnx=False)
            if fallback_pt is None or fallback_pt == path:
                return None
            path = fallback_pt

    try:
        from ultralytics import YOLO
        import torch

        torch.set_num_threads(config.CPU_THREADS)
    except (ImportError, OSError):
        return None

    try:
        yolo = YOLO(str(path), task="detect")
        # Panggilan predict pertama melakukan Conv+BN fusion (~1,5-2 dtk di CPU);
        # lakukan saat warmup agar scan pertama pengguna langsung cepat.
        dummy = np.zeros((160, 160, 3), dtype=np.uint8)
        yolo.predict(dummy, conf=DEFAULT_CONF, imgsz=160, verbose=False)
        return yolo
    except Exception:  # noqa: BLE001
        return None


def available() -> bool:
    return _model() is not None


def model_num_classes(model: Any | None = None) -> int:
    """Jumlah kelas (``nc``) model aktif. ``0`` bila model belum terdeteksi.

    ``nc >= 6`` -> model v8 Multi-Class (Vehicle-First Containment Gate aktif);
    ``nc == 1`` -> model v7 Legacy (hanya ``number-plate``).
    """
    model = _model() if model is None else model
    if model is None:
        return 0
    count = getattr(model, "num_classes", 0)
    if isinstance(count, int) and count > 0:
        return count
    names = getattr(model, "names", None)
    if isinstance(names, dict) and names:
        return len(names)
    if isinstance(names, (list, tuple)) and names:
        return len(names)
    inner = getattr(model, "model", None)
    names = getattr(inner, "names", None)
    if isinstance(names, dict) and names:
        return len(names)
    yaml_cfg = getattr(inner, "yaml", None)
    if isinstance(yaml_cfg, dict):
        nc = yaml_cfg.get("nc")
        if isinstance(nc, int) and nc > 0:
            return nc
    return 0


def model_info() -> dict[str, Any]:
    """Ringkasan model aktif: path, runtime, generasi, jumlah kelas, mode gate."""
    path = weights_path()
    model = _model()
    nc = model_num_classes(model)
    return {
        "weights": str(path) if path is not None else None,
        "runtime": getattr(model, "backend", "pytorch") if model is not None else None,
        "generation": generation_of(path, nc=nc or None),
        "num_classes": nc,
        "multi_class": nc >= config.MULTI_CLASS_MIN_NC,
        "plate_class_id": config.PLATE_CLASS_ID,
        "vehicle_class_ids": sorted(config.VEHICLE_CLASS_IDS),
        "person_class_id": config.PERSON_CLASS_ID,
        "ready": model is not None,
    }


def status() -> dict[str, Any]:
    """Info ringkas untuk halaman dashboard / API ``/api/health``."""
    path = weights_path()
    if path is None:
        return {"backend": "opencv", "yolo": False, "reason": f"{ENV_VAR} belum diisi"}
    model = _model()
    if model is None:
        return {"backend": "opencv", "yolo": False, "reason": "backend YOLO tidak tersedia"}
    runtime = getattr(model, "backend", "pytorch")
    nc = model_num_classes(model)
    return {
        "backend": "yolo",
        "yolo": True,
        "runtime": runtime,
        "weights": str(path),
        "generation": generation_of(path, nc=nc or None),
        "num_classes": nc,
        "multi_class": nc >= config.MULTI_CLASS_MIN_NC,
    }


def _padded_quad(quad: Any, image_shape: Any) -> Any:
    """Tambah margin hanya pada crop OCR; bbox overlay tetap dari YOLO asli."""
    np = __import__("numpy")
    h, w = image_shape[:2]
    x1, y1 = np.asarray(quad).min(axis=0)
    x2, y2 = np.asarray(quad).max(axis=0)
    pad_x = max((x2 - x1) * OCR_PADDING_X, 4.0)
    pad_y = max((y2 - y1) * OCR_PADDING_Y, 3.0)
    return order_points([
        [max(0.0, x1 - pad_x), max(0.0, y1 - pad_y)],
        [min(float(w - 1), x2 + pad_x), max(0.0, y1 - pad_y)],
        [min(float(w - 1), x2 + pad_x), min(float(h - 1), y2 + pad_y)],
        [max(0.0, x1 - pad_x), min(float(h - 1), y2 + pad_y)],
    ])


def _box_geometry_ok(
    x1: float, y1: float, x2: float, y2: float, image_shape: Any
) -> bool:
    """Tolak box bodi kendaraan sebelum crop/OCR."""
    h, w = image_shape[:2]
    width, height = max(x2 - x1, 0.0), max(y2 - y1, 0.0)
    if width <= 0 or height <= 0:
        return False
    aspect = width / height
    area_ratio = (width * height) / max(float(w * h), 1.0)
    # Box detector yang menelan bumper/aspal tidak boleh lolos hanya karena
    # confidence YOLO tinggi. Rentang ini mencakup plat motor dan mobil,
    # tetapi menolak kandidat yang hampir persegi atau terlalu memanjang.
    return 1.20 <= aspect <= 5.00 and area_ratio <= MAX_BOX_AREA_RATIO


def _effective_conf(conf: float | None = None) -> float:
    if conf is not None:
        return float(conf)
    raw = os.getenv(CONF_ENV, "").strip()
    if raw:
        try:
            return float(raw)
        except ValueError:
            pass
    return float(DEFAULT_CONF)


def _effective_iou(iou: float | None = None) -> float:
    if iou is not None:
        return float(iou)
    raw = os.getenv(IOU_ENV, "").strip()
    if raw:
        try:
            return float(raw)
        except ValueError:
            pass
    return float(DEFAULT_IOU)


def _predict_boxes(
    model: Any,
    image: Any,
    conf: float = DEFAULT_CONF,
    iou: float = DEFAULT_IOU,
) -> list[tuple[float, float, float, float, float, int]]:
    """Seragamkan keluaran kotak dari :class:`_OnnxYoloRunner` maupun Ultralytics YOLO."""
    if isinstance(model, _OnnxYoloRunner):
        return model.predict_boxes(image, conf=conf, iou=iou)
    result = model.predict(image, conf=conf, iou=iou, verbose=False)[0]
    if result.boxes is None:
        return []
    out: list[tuple[float, float, float, float, float, int]] = []
    for box in result.boxes:
        class_id = int(box.cls[0]) if getattr(box, "cls", None) is not None else 0
        x1, y1, x2, y2 = (float(v) for v in box.xyxy[0].tolist())
        out.append((x1, y1, x2, y2, float(box.conf[0]), class_id))
    return out


CLASS_NAMES: dict[int, str] = {
    config.PLATE_CLASS_ID: config.MULTI_CLASS_NAMES[0],
    1: "car",
    2: "motorcycle",
    3: "bus",
    4: "truck",
    config.PERSON_CLASS_ID: "person",
}


def _class_detections(
    raw_boxes: list[tuple[float, float, float, float, float, int]],
    class_ids: Iterable[int],
    kind: str,
) -> list[Detection]:
    """Konversi kotak YOLO non-plat (kendaraan / person) menjadi :class:`Detection`."""
    wanted = set(class_ids)
    out: list[Detection] = []
    for x1, y1, x2, y2, det_conf, class_id in raw_boxes:
        if class_id not in wanted:
            continue
        quad = order_points([[x1, y1], [x2, y1], [x2, y2], [x1, y2]])
        out.append(
            Detection(
                kind=kind,
                quad=[[float(x), float(y)] for x, y in quad],
                confidence=round(float(det_conf), 4),
                crop=None,
                meta={
                    "class_id": int(class_id),
                    "class_name": CLASS_NAMES.get(int(class_id), kind),
                    "detector_conf": round(float(det_conf), 4),
                    "backend": "yolo",
                },
            )
        )
    out.sort(key=lambda det: det.confidence, reverse=True)
    return out


def _plate_detections(
    image: Any,
    raw_boxes: list[tuple[float, float, float, float, float, int]],
    max_candidates: int,
) -> list[Detection]:
    """Bangun kandidat plat dari kotak kelas ``number-plate`` (``class_id`` 0).

    Gate tekstur/kelayakan tetap dijalankan agar skor kandidat sebanding dengan
    jalur klasik (dipakai oleh ambang keputusan di :mod:`app.fusion`).
    """
    candidates: list[tuple[float, Detection]] = []
    for x1, y1, x2, y2, det_conf, class_id in raw_boxes:
        # Hanya kelas 0 (number-plate) yang menjadi kandidat plat; kelas lain
        # (car/motorcycle/bus/truck/person) diperlakukan sebagai objek scene.
        if class_id != config.PLATE_CLASS_ID:
            continue
        if not _box_geometry_ok(x1, y1, x2, y2, image.shape):
            continue
        quad = order_points([[x1, y1], [x2, y1], [x2, y2], [x1, y2]])
        crop = four_point_transform(image, quad)
        if crop.size == 0:
            continue
        border = plate_border_score(crop)  # bingkai plat pada box penuh, sebelum snap
        texture_ok = plate_texture_ok(crop)
        # Persempit vertikal ke pita teks terlebih dahulu (keep_horizontal=True)
        # agar bingkai hitam holder plat di atas/bawah tidak merusak hitungan glyph.
        text_band, _ = snap_to_text_band(crop, keep_horizontal=True)
        vehicle_class, orientation, glyphs, plausibility = plate_plausibility(crop)
        if getattr(text_band, "size", 0):
            vc2, ori2, gl2, pl2 = plate_plausibility(text_band)
            if pl2 > plausibility:
                vehicle_class, orientation, glyphs, plausibility = vc2, ori2, gl2, pl2
            crop = text_band
        min_aspect, max_aspect = ASPECT_RANGES.get(
            vehicle_class, ASPECT_RANGES["custom"]
        )
        box_aspect = (x2 - x1) / max(y2 - y1, 1.0)
        if not min_aspect <= box_aspect <= max_aspect:
            continue
        # Bila YOLO sangat yakin (det_conf >= 0.45) dan tekstur plat valid,
        # jangan pernah membuang box YOLO hanya karena proyeksi Otsu gagal menghitung glyph.
        if plausibility < MIN_PLAUSIBILITY:
            if det_conf >= 0.45 and texture_ok:
                plausibility = round(det_conf * 0.85, 4)
            else:
                continue
        if not texture_ok and plausibility < 0.35 and det_conf < 0.50:
            continue
        # Quad overlay sengaja TIDAK dirapatkan ke pita teks: kotak yang berubah
        # tiap frame (loncat-loncat) membingungkan petugas dan tampak memotong
        # papan plat. Konteks bodi tetap dibuang oleh snap pada ocr_crop di bawah.
        ocr_crop = four_point_transform(image, _padded_quad(quad, image.shape))
        full_crop = ocr_crop  # crop bermargin: tampilan cadangan bila snap terlalu rapat
        # Buang margin vertikal berlebih (mis. stiker tanggal/bumper), tetap
        # pertahankan lebar horizontal box YOLO agar karakter tepi utuh.
        text_crop, _ = snap_to_text_band(ocr_crop, keep_horizontal=True)
        if getattr(text_crop, "size", 0):
            ocr_crop = pad_crop(text_crop)  # snap rapat -> margin wajib dikembalikan
        detection = Detection(
                kind="plate",
                quad=[[float(x), float(y)] for x, y in quad],
                confidence=round(max(plausibility, det_conf), 4),
                crop=normalize_plate_size(ocr_crop),
                meta={
                    "raw_crop": ocr_crop,
                    "full_crop": full_crop,
                    "detector_crop": crop,
                    "border": round(border, 4),
                    "class_id": class_id,
                    "class_name": config.MULTI_CLASS_NAMES[0],
                    "vehicle_class": vehicle_class,
                    "orientation": orientation,
                    "glyph_count": glyphs,
                    "detector_conf": round(det_conf, 4),
                    "box_aspect": round(box_aspect, 4),
                    "backend": "yolo",
                },
            )
        candidates.append((det_conf, detection))
    candidates.sort(key=lambda item: item[0], reverse=True)
    return [detection for _, detection in candidates[:max_candidates]]


def detect_objects(
    image: Any,
    max_candidates: int = 4,
    conf: float | None = None,
    iou: float | None = None,
    *,
    object_detect: bool = True,
) -> Any:
    """Deteksi satu scene: kendaraan, plat, dan person sekaligus (Single-Pass).

    Mengembalikan :class:`app.pipeline.SceneDetections` berisi ``vehicles``,
    ``plates``, ``persons`` lengkap dengan ``bbox``, ``class_name``, dan
    ``confidence``. Model v7 Legacy (``nc == 1``) hanya menghasilkan ``plates``.
    Bila ``object_detect=False`` (mode Plat-Only kamera depan gerbang), hanya
    kelas ``0: number-plate`` yang diproses dan ``vehicles``/``persons`` dikosongkan.
    """
    from .pipeline import SceneDetections

    model = _model()
    if model is None:
        return SceneDetections(plates=[], vehicles=[], persons=[], model_nc=0, backend="none")

    raw_boxes = _predict_boxes(
        model, image, conf=_effective_conf(conf), iou=_effective_iou(iou)
    )
    if not raw_boxes:
        return SceneDetections(
            plates=[],
            vehicles=[],
            persons=[],
            model_nc=model_num_classes(model),
            backend=getattr(model, "backend", "pytorch"),
        )

    return SceneDetections(
        plates=_plate_detections(image, raw_boxes, max_candidates),
        vehicles=(
            _class_detections(raw_boxes, config.VEHICLE_CLASS_IDS, "vehicle")
            if object_detect
            else []
        ),
        persons=(
            _class_detections(raw_boxes, (config.PERSON_CLASS_ID,), "person")
            if object_detect
            else []
        ),
        model_nc=model_num_classes(model),
        backend=getattr(model, "backend", "pytorch"),
    )


def detect(
    image: Any,
    max_candidates: int = 4,
    conf: float | None = None,
    iou: float | None = None,
) -> list[Detection]:
    """Deteksi plat dengan YOLO; kontrak sama dengan pipeline klasik.

    Kompatibilitas mundur: hanya kandidat ``number-plate`` yang dikembalikan.
    Gunakan :func:`detect_objects` untuk memperoleh kendaraan + person juga.
    """
    return detect_objects(
        image, max_candidates=max_candidates, conf=conf, iou=iou
    ).plates
