"""Orkestrasi: dari citra mentah sampai keputusan + log audit.

Alur satu sesi:
    citra -> pre-processing -> deteksi plat/stiker -> OCR/dekode
          -> best frame -> fusi skor -> pencocokan DB -> keputusan -> log
"""

from __future__ import annotations

import sqlite3
import hashlib
import logging
import os
import shutil
import threading
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

from . import config, db, fusion, ocr, pipeline, sticker, vehicles
from .fusion import DECISION_ALERT, DECISION_LABEL, PENDING_DECISIONS

_LOG = logging.getLogger("smartgate.service")
_DIAGNOSTIC_LAST_SAVED: tuple[float, str] | None = None


@dataclass
class FrameResult:
    label: str
    cctv_role: str | None
    device_id: int | None = None
    camera_code: str | None = None
    is_assist: bool = False
    image_path: str | None = None
    plate_text: str | None = None
    plate_confidence: float = 0.0
    plate_raw_text: str = ""
    sticker_code: str | None = None
    sticker_confidence: float = 0.0
    sharpness: float = 0.0
    frame_score: float = 0.0
    is_best_frame: bool = False
    ocr_backend: str = ""
    vehicle_class: str | None = None
    # --- Vehicle-First Multi-Class (v8) ---
    vehicle_classes: list[str] = field(default_factory=list)
    vehicle_detected: bool = False
    gate_active: bool = False
    gate_passed: bool = True
    gate_fast_exit: bool = False
    gate_reason: str = ""
    model_nc: int = 0
    detector_backend: str = ""
    frame_width: int = 0
    frame_height: int = 0
    object_detect: bool = True
    ocr_calls: int = 0
    diagnostic_paths: list[str] = field(default_factory=list)
    detections: list[pipeline.Detection] = field(default_factory=list)
    stages: dict[str, Any] = field(default_factory=dict)

    @property
    def ocr_skipped(self) -> bool:
        """True bila Vehicle-First Containment Gate membatalkan seluruh panggilan OCR."""
        return self.gate_fast_exit


@dataclass
class EvaluationResult:
    session_id: str
    decision: str
    reason: str
    alert: str
    label: str
    plate_text: str | None
    plate_confidence: float
    sticker_code: str | None
    sticker_confidence: float
    fused_score: float
    plate_score: float
    sticker_score: float
    sources: int
    matched_vehicle: dict[str, Any] | None
    matched_booking: dict[str, Any] | None
    matched_vehicle_booking: dict[str, Any] | None
    snapshot_url: str | None
    log_id: int | None
    frames: list[FrameResult]
    thresholds: dict[str, float]
    ocr_backend: str
    vehicle_class: str | None = None
    vehicle_classes: list[str] = field(default_factory=list)
    vehicle_detected: bool = False
    gate: dict[str, Any] = field(default_factory=dict)
    db_available: bool = True
    plate_enabled: bool = True
    sticker_enabled: bool = True
    log_deduped: bool = False
    log_skipped_low_score: bool = False
    lane_id: str | None = None
    primary_device_id: int | None = None
    assist_used: bool = False
    is_registered: bool = False
    has_active_booking: bool = False
    is_authorized: bool = False
    modal_confidence_threshold: float = 0.77
    plate_crop_url: str | None = None
    object_detect: bool = True
    approach_cached: bool = False
    approach_corroborated: bool = False
    approach_boost: float = 0.0

    def as_dict(self) -> dict[str, Any]:
        return {
            "session_id": self.session_id,
            "decision": self.decision,
            "decision_label": self.label,
            "alert": self.alert,
            "reason": self.reason,
            "plate_text": self.plate_text,
            "plate_confidence": self.plate_confidence,
            "plate_raw_text": next(
                (f.plate_raw_text for f in self.frames if f.plate_raw_text), ""
            ),
            "sticker_code": self.sticker_code,
            "sticker_confidence": self.sticker_confidence,
            "fused_score": self.fused_score,
            "plate_score": self.plate_score,
            "sticker_score": self.sticker_score,
            "sources": self.sources,
            "matched_vehicle": self.matched_vehicle,
            "matched_booking": self.matched_booking,
            "matched_vehicle_booking": self.matched_vehicle_booking,
            "is_registered": self.is_registered,
            "has_active_booking": self.has_active_booking,
            "is_authorized": self.is_authorized,
            "modal_confidence_threshold": self.modal_confidence_threshold,
            "plate_crop_url": self.plate_crop_url,
            "object_detect": self.object_detect,
            "approach_cached": self.approach_cached,
            "approach_corroborated": self.approach_corroborated,
            "approach_boost": self.approach_boost,
            "snapshot_url": self.snapshot_url,
            "log_id": self.log_id,
            "log_deduped": self.log_deduped,
            "log_skipped_low_score": self.log_skipped_low_score,
            "ocr_backend": self.ocr_backend,
            "vehicle_class": self.vehicle_class,
            "vehicle_class_label": vehicles.label(self.vehicle_class),
            "vehicle_classes": list(self.vehicle_classes),
            "vehicle_types_label": vehicles.labels_summary(self.vehicle_classes),
            "vehicle_detected": self.vehicle_detected,
            "gate": self.gate,
            "db_available": self.db_available,
            "plate_enabled": self.plate_enabled,
            "sticker_enabled": self.sticker_enabled,
            "lane_id": self.lane_id,
            "primary_device_id": self.primary_device_id,
            "assist_used": self.assist_used,
            "thresholds": self.thresholds,
            "frames": [
                {
                    "label": f.label,
                    "cctv_role": f.cctv_role,
                    "device_id": f.device_id,
                    "camera_code": f.camera_code,
                    "is_assist": f.is_assist,
                    "image_path": f.image_path,
                    "frame_width": f.frame_width,
                    "frame_height": f.frame_height,
                    "object_detect": f.object_detect,
                    "ocr_calls": f.ocr_calls,
                    "plate_text": f.plate_text,
                    "plate_raw_text": f.plate_raw_text,
                    "plate_confidence": f.plate_confidence,
                    "sticker_code": f.sticker_code,
                    "sticker_confidence": f.sticker_confidence,
                    "sharpness": round(f.sharpness, 2),
                    "frame_score": round(f.frame_score, 2),
                    "is_best_frame": f.is_best_frame,
                    "vehicle_class": f.vehicle_class,
                    "vehicle_classes": list(f.vehicle_classes),
                    "vehicle_detected": f.vehicle_detected,
                    "gate_active": f.gate_active,
                    "gate_passed": f.gate_passed,
                    "gate_fast_exit": f.gate_fast_exit,
                    "gate_reason": f.gate_reason,
                    "ocr_skipped": f.ocr_skipped,
                    "model_nc": f.model_nc,
                    "detector_backend": f.detector_backend,
                    "diagnostic_paths": f.diagnostic_paths,
                    "vehicle_class_label": vehicles.label(f.vehicle_class),
                    "detections": [
                        {
                            "kind": d.kind,
                            "class_name": d.meta.get("class_name"),
                            "confidence": d.confidence,
                            "payload": d.payload,
                            "bbox": d.bbox,
                            "primary": bool(d.meta.get("primary")),
                            "rejected": bool(d.meta.get("rejected")),
                        }
                        for d in f.detections
                    ],
                }
                for f in self.frames
            ],
        }

    to_dict = as_dict


# --- Utilitas citra -----------------------------------------------------------

def decode_image(data: bytes) -> Any:
    """Bytes upload -> np.ndarray BGR. None bila bukan citra valid."""
    cv2, np = pipeline._cv2(), pipeline._np()
    buffer = np.frombuffer(data, dtype=np.uint8)
    return cv2.imdecode(buffer, cv2.IMREAD_COLOR)


def encode_image(image: Any, ext: str = ".jpg") -> bytes:
    cv2 = pipeline._cv2()
    ok, buffer = cv2.imencode(ext, image)
    return buffer.tobytes() if ok else b""


def _save(image: Any, relative: str) -> str:
    path = config.SNAPSHOT_DIR / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    ext = path.suffix.lower() if path.suffix.lower() in (".jpg", ".jpeg", ".png") else ".jpg"
    path.write_bytes(encode_image(image, ext))
    return f"snapshots/{relative}"

# Siklus hidup snapshot (M1): batasi jumlah folder sesi, buang yang tertua.
MAX_SNAPSHOT_SESSIONS = 200

# Batas inferensi konkuren (M2): beberapa request YOLO+OCR paralel cukup untuk
# membuat CPU jenuh. Slot global, lintas request.
# Satu inferensi pada satu waktu: pada CPU 4-core dua scan paralel saling
# memperlambat (thread pool penuh) — antre lebih cepat daripada berbagi CPU.
_INFERENCE_SLOTS = threading.Semaphore(int(os.getenv("SGS_MAX_CONCURRENT_INFER", "1")))

# Prioritas antrean 4CH: PLAT GERBANG (1) > KENDARAAN & PENGUAT (2) > ASSIST (3).
ROLE_PRIORITIES: dict[str, int] = {
    "gate": 1,
    "gate_plate": 1,
    "gate_vehicle": 2,
    "approach": 2,
    "assist": 3,
}

# Cache snapshot preview di RAM (non-persisten) agar tombol Konfirmasi/Bypass/Reject
# pada modal /camera otomatis menyimpan foto bukti beranotasi ke data/snapshots/.
_PREVIEW_SNAPSHOT_LOCK = threading.Lock()
_PREVIEW_SNAPSHOT_CACHE: dict[str, tuple[float, Any, list[Any], str]] = {}
_PREVIEW_SNAPSHOT_TTL_SECONDS = 600.0
_PREVIEW_SNAPSHOT_MAX = 24


def _cache_preview_frame(
    session_id: str,
    image: Any,
    detections: list[Any],
    label: str,
    *,
    device_id: int | None = None,
) -> None:
    if image is None or getattr(image, "size", 0) == 0:
        return
    now = time.monotonic()
    entry = (now, image.copy(), list(detections), label)
    with _PREVIEW_SNAPSHOT_LOCK:
        stale = [k for k, v in _PREVIEW_SNAPSHOT_CACHE.items() if now - v[0] > _PREVIEW_SNAPSHOT_TTL_SECONDS]
        for k in stale:
            _PREVIEW_SNAPSHOT_CACHE.pop(k, None)
        _PREVIEW_SNAPSHOT_CACHE[session_id] = entry
        if device_id is not None:
            _PREVIEW_SNAPSHOT_CACHE[f"dev:{int(device_id)}"] = entry
        if len(_PREVIEW_SNAPSHOT_CACHE) > _PREVIEW_SNAPSHOT_MAX:
            oldest = sorted(_PREVIEW_SNAPSHOT_CACHE.items(), key=lambda kv: kv[1][0])
            for k, _ in oldest[: len(_PREVIEW_SNAPSHOT_CACHE) - _PREVIEW_SNAPSHOT_MAX]:
                _PREVIEW_SNAPSHOT_CACHE.pop(k, None)


def find_plate_crop_url(session_id: str | None) -> str | None:
    """Cari berkas crop plat nomor untuk satu sesi."""
    sid = (session_id or "").strip()
    if not sid:
        return None
    stages_dir = config.SNAPSHOT_DIR / sid / "stages"
    if not stages_dir.is_dir():
        return None
    for pattern in ("*_04_plate_rgb.png", "*_plate_crop.png", "*_plate_raw.png"):
        matches = sorted(stages_dir.glob(pattern))
        if matches:
            return f"snapshots/{sid}/stages/{matches[0].name}"
    return None


def _resize_stage_preview(image: Any, max_width: int = 720) -> Any:
    """Kecilkan pratinjau frame penuh agar ukuran berkas stage tetap ringan."""
    if image is None or getattr(image, "size", 0) == 0:
        return image
    h, w = image.shape[:2]
    if w <= max_width or w <= 0 or h <= 0:
        return image
    cv2 = pipeline._cv2()
    scale = max_width / float(w)
    return cv2.resize(image, (max_width, max(1, int(round(h * scale)))), interpolation=cv2.INTER_AREA)


def _build_ocr_ready_preview(
    plate_img: Any,
    *,
    plate_text: str | None = None,
    plate_confidence: float = 0.0,
) -> Any:
    """Bangun citra crop plat siap baca OCR (deglare + Lanczos4 >= 64px) + label hasil baca."""
    if plate_img is None or getattr(plate_img, "size", 0) == 0:
        return None
    cv2, np = pipeline._cv2(), pipeline._np()
    proc = pipeline.deglare(plate_img)
    h, w = proc.shape[:2]
    target_h = max(h, 64)
    if h > 0 and w > 0 and h < target_h:
        scale = target_h / float(h)
        proc = cv2.resize(
            proc,
            (max(1, int(round(w * scale))), target_h),
            interpolation=cv2.INTER_LANCZOS4,
        )
    if len(proc.shape) == 2:
        proc = cv2.cvtColor(proc, cv2.COLOR_GRAY2BGR)
    ph, pw = proc.shape[:2]
    bar_w = max(pw, 220)
    if bar_w > pw:
        pad_left = (bar_w - pw) // 2
        pad_right = bar_w - pw - pad_left
        proc = cv2.copyMakeBorder(proc, 0, 0, pad_left, pad_right, cv2.BORDER_CONSTANT, value=(15, 23, 42))
        ph, pw = proc.shape[:2]
    bar_h = 26
    canvas = np.full((ph + bar_h, pw, 3), (15, 23, 42), dtype=np.uint8)
    canvas[:ph, :pw] = proc
    label = f"OCR: {plate_text} ({int(round(plate_confidence * 100))}%)" if plate_text else "OCR Input (PaddleOCR)"
    cv2.putText(canvas, label, (8, ph + 18), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (52, 211, 153), 1, cv2.LINE_AA)
    return canvas


def save_plate_pipeline_stages(
    session_id: str,
    *,
    prefix: str,
    original_img: Any = None,
    annotated_img: Any = None,
    plate_raw: Any = None,
    plate_crop: Any = None,
    plate_enhanced: Any = None,
    plate_text: str | None = None,
    plate_confidence: float = 0.0,
) -> dict[str, str]:
    """Simpan 7 tahap pipeline pelacakan & pembacaan plat nomor (YOLO -> RGB -> Gray -> Enhanced -> OCR)."""
    cv2 = pipeline._cv2()
    saved: dict[str, str] = {}
    safe_prefix = "".join(ch for ch in (prefix or "frame") if ch.isalnum() or ch in ("-", "_")) or "frame"

    def _put(key: str, img: Any) -> None:
        if img is None or getattr(img, "size", 0) == 0:
            return
        saved[key] = _save(img, f"{session_id}/stages/{safe_prefix}_{key}.png")

    # 1) Pelacakan & deteksi YOLO (bounding box kendaraan + plat)
    if annotated_img is not None and getattr(annotated_img, "size", 0) > 0:
        _put("01_yolo_detect", _resize_stage_preview(annotated_img))

    # 2) Frame RGB asli & 3) Frame Grayscale
    base_frame = original_img if (original_img is not None and getattr(original_img, "size", 0) > 0) else annotated_img
    if base_frame is not None and getattr(base_frame, "size", 0) > 0:
        preview_rgb = _resize_stage_preview(base_frame)
        _put("02_frame_rgb", preview_rgb)
        frame_gray = cv2.cvtColor(preview_rgb, cv2.COLOR_BGR2GRAY) if len(preview_rgb.shape) == 3 else preview_rgb
        _put("03_frame_gray", frame_gray)

    # 4) Crop plat hasil YOLO (RGB) -> 5) Grayscale -> 6) Enhanced -> 7) Citra siap baca OCR
    crop_src = plate_crop if (plate_crop is not None and getattr(plate_crop, "size", 0) > 0) else plate_raw
    rgb_src = plate_raw if (plate_raw is not None and getattr(plate_raw, "size", 0) > 0) else crop_src
    if rgb_src is not None and getattr(rgb_src, "size", 0) > 0:
        _put("04_plate_rgb", rgb_src)
    if crop_src is not None and getattr(crop_src, "size", 0) > 0:
        plate_gray = cv2.cvtColor(crop_src, cv2.COLOR_BGR2GRAY) if len(crop_src.shape) == 3 else crop_src
        _put("05_plate_gray", plate_gray)
        enh = plate_enhanced if (plate_enhanced is not None and getattr(plate_enhanced, "size", 0) > 0) else pipeline.enhance_plate(crop_src)
        _put("06_plate_enhanced", enh)
        ocr_ready = _build_ocr_ready_preview(crop_src, plate_text=plate_text, plate_confidence=plate_confidence)
        _put("07_plate_ocr_input", ocr_ready)
    return saved


def ensure_log_pipeline_stages(log_dict: dict[str, Any]) -> None:
    """Bangun tahap pipeline lengkap secara on-demand untuk log lama (mis. /logs/10) bila belum tersimpan."""
    sid = (log_dict.get("session_id") or "").strip()
    if not sid:
        return
    stages_dir = config.SNAPSHOT_DIR / sid / "stages"
    has_yolo = stages_dir.is_dir() and bool(list(stages_dir.glob("*_01_yolo_detect.png")))
    has_ocr = stages_dir.is_dir() and bool(list(stages_dir.glob("*_07_plate_ocr_input.png")))
    if has_yolo and has_ocr:
        return

    snap_rel = (log_dict.get("snapshot_url") or "").strip()
    if not snap_rel:
        return
    snap_path = config.SNAPSHOT_DIR / snap_rel.replace("snapshots/", "", 1)
    if not snap_path.is_file():
        return

    cv2 = pipeline._cv2()
    snap_img = cv2.imread(str(snap_path))
    if snap_img is None or getattr(snap_img, "size", 0) == 0:
        return

    plate_img = None
    existing_crop_rel = find_plate_crop_url(sid)
    if existing_crop_rel:
        crop_path = config.SNAPSHOT_DIR / existing_crop_rel.replace("snapshots/", "", 1)
        if crop_path.is_file():
            plate_img = cv2.imread(str(crop_path))

    annotated_img = snap_img
    if plate_img is None:
        try:
            from . import detect_yolo

            scene = detect_yolo.detect_scene(snap_img)
            if scene.plates:
                best = max(scene.plates, key=lambda d: float(getattr(d, "confidence", 0.0)))
                plate_img = getattr(best, "crop", None)
                if plate_img is None or getattr(plate_img, "size", 0) == 0:
                    x1, y1, x2, y2 = best.bbox
                    h, w = snap_img.shape[:2]
                    x1, y1 = max(0, x1), max(0, y1)
                    x2, y2 = min(w, x2), min(h, y2)
                    if x2 > x1 and y2 > y1:
                        plate_img = snap_img[y1:y2, x1:x2].copy()
                if scene.all_detections:
                    annotated_img = pipeline.annotate(snap_img, scene.all_detections, "YOLO [TRACK]")
        except Exception:  # noqa: BLE001 - fallback tetap aman tanpa memutus render detail log
            LOGGER.debug("On-demand YOLO stage extraction dilewati untuk sesi %s", sid)

    # Jika sudah ada frame stage lengkap tapi tanpa plate_img, tetap simpan 01..03 agar tidak berulang
    if has_yolo and plate_img is None:
        return

    save_plate_pipeline_stages(
        sid,
        prefix="log",
        original_img=snap_img,
        annotated_img=annotated_img,
        plate_crop=plate_img,
        plate_text=log_dict.get("plate_text"),
        plate_confidence=float(log_dict.get("fused_score") or 0.0),
    )


def _save_preview_snapshot(
    session_id: str,
    device_id: int | None = None,
    *,
    plate_text: str | None = None,
    plate_confidence: float = 0.0,
) -> str | None:
    """Simpan frame preview terbaru (kendaraan beranotasi + 7 tahap pipeline plat) ke disk."""
    now = time.monotonic()
    cached: tuple[float, Any, list[Any], str] | None = None
    with _PREVIEW_SNAPSHOT_LOCK:
        for key in (session_id, f"dev:{int(device_id)}" if device_id is not None else ""):
            if not key:
                continue
            item = _PREVIEW_SNAPSHOT_CACHE.get(key)
            if item is not None and (now - item[0]) <= _PREVIEW_SNAPSHOT_TTL_SECONDS:
                cached = item
                break
    if cached is not None:
        _, orig_img, dets, lbl = cached
        annotated = pipeline.annotate(orig_img, dets, f"{lbl} [CONFIRM]")
        rel = _save(annotated, f"{session_id}/confirm.jpg")
        plate_dets = [d for d in dets if getattr(d, "kind", "") == "plate"]
        best_crop = None
        best_raw = None
        if plate_dets:
            best_det = max(plate_dets, key=lambda d: float(getattr(d, "confidence", 0.0)))
            best_crop = getattr(best_det, "crop", None)
            meta = getattr(best_det, "meta", None) or {}
            best_raw = meta.get("raw_crop")
            if best_crop is None or getattr(best_crop, "size", 0) == 0:
                best_crop = best_raw
            if best_crop is not None and getattr(best_crop, "size", 0) > 0:
                _save(best_crop, f"{session_id}/stages/confirm_plate_crop.png")
        save_plate_pipeline_stages(
            session_id,
            prefix="confirm",
            original_img=orig_img,
            annotated_img=annotated,
            plate_raw=best_raw,
            plate_crop=best_crop,
            plate_text=plate_text,
            plate_confidence=plate_confidence,
        )
        _prune_snapshots()
        return rel
    if device_id is not None:
        from . import camera_manager

        latest = camera_manager.manager.get_latest_frame(int(device_id))
        if latest is not None and latest[1] is not None:
            rel = _save(latest[1], f"{session_id}/confirm.jpg")
            _prune_snapshots()
            return rel
    return None


@dataclass
class QueuedFrameJob:
    camera_code: str
    role: str
    priority: int
    created_at: float
    payload: Any


class LatestFramePriorityQueue:
    """Antrean inferensi 4CH berbatas 1 slot per kamera (latest-frame-only) + TTL.

    Frame baru dari kamera yang sama menimpa frame tertunda sebelumnya agar tidak
    pernah terjadi *queue buildup*. Saat diambil, prioritas tertinggi
    (GATE > APPROACH > ASSIST) didahulukan dan frame usang (> ttl_seconds) dibuang.
    """

    def __init__(self, ttl_seconds: float | None = None) -> None:
        self._ttl = config.INFER_FRAME_TTL_SECONDS if ttl_seconds is None else float(ttl_seconds)
        self._lock = threading.Lock()
        self._slots: dict[str, QueuedFrameJob] = {}

    def put(
        self,
        camera_code: str,
        payload: Any,
        *,
        role: str = "approach",
        priority: int | None = None,
        now: float | None = None,
    ) -> None:
        prio = int(priority) if priority is not None else ROLE_PRIORITIES.get(role, 2)
        ts = time.monotonic() if now is None else float(now)
        with self._lock:
            self._slots[camera_code] = QueuedFrameJob(
                camera_code=camera_code,
                role=role,
                priority=prio,
                created_at=ts,
                payload=payload,
            )

    def pop_next(self, now: float | None = None) -> QueuedFrameJob | None:
        ts = time.monotonic() if now is None else float(now)
        with self._lock:
            stale_keys = [
                code
                for code, job in self._slots.items()
                if ts - job.created_at > self._ttl
            ]
            for code in stale_keys:
                del self._slots[code]
            if not self._slots:
                return None
            best_code = min(
                self._slots,
                key=lambda c: (self._slots[c].priority, -self._slots[c].created_at),
            )
            return self._slots.pop(best_code)

    def size(self) -> int:
        with self._lock:
            return len(self._slots)


INFERENCE_QUEUE = LatestFramePriorityQueue()


@dataclass
class ApproachEvidence:
    """Hasil baca sementara kamera approach (in-memory only, auto-expire sesuai TTL)."""

    plate_text: str
    confidence: float
    camera_code: str
    vehicle_classes: tuple[str, ...]
    created_at: float


class ApproachEvidenceCache:
    """Buffer sementara RAM hasil Kamera 2 Depan Gerbang (Jenis Kendaraan & Penguat Plat).

    Tidak pernah menulis log permanen ke DB. Menyimpan dua hal sementara per jalur
    (TTL default 25 detik):
    1) Hasil pembacaan plat valid sebagai penguat akurasi Kamera 1 (Plat Nomor).
    2) Jenis kendaraan terdeteksi (``car``/``motorcycle``/``bus``/``truck``) untuk
       membantu pengenalan kendaraan pada Kamera 1 yang berjalan cepat (Plat-Only).
    Bila pembacaan plat berbeda, Kamera 1 (Plat Nomor) tetap menang mutlak.
    """

    def __init__(self, max_per_lane: int = 12) -> None:
        self._lock = threading.Lock()
        self._max_per_lane = max(2, int(max_per_lane))
        self._lanes: dict[str, list[ApproachEvidence]] = {}
        self._lane_vehicles: dict[str, tuple[tuple[str, ...], str, float]] = {}

    def _prune_locked(self, lane_id: str, ttl_seconds: float, now: float) -> list[ApproachEvidence]:
        items = self._lanes.get(lane_id, [])
        fresh = [it for it in items if (now - it.created_at) <= ttl_seconds]
        if fresh:
            self._lanes[lane_id] = fresh[-self._max_per_lane :]
        else:
            self._lanes.pop(lane_id, None)
        veh = self._lane_vehicles.get(lane_id)
        if veh is not None and (now - veh[2]) > ttl_seconds:
            self._lane_vehicles.pop(lane_id, None)
        return self._lanes.get(lane_id, [])

    def put_vehicle(
        self,
        lane_id: str,
        vehicle_classes: Iterable[str],
        *,
        camera_code: str = "",
        ttl_seconds: float = 25.0,
        now: float | None = None,
    ) -> None:
        classes = tuple(sorted({str(c).strip().lower() for c in vehicle_classes if str(c).strip()}))
        if not classes:
            return
        ts = time.monotonic() if now is None else float(now)
        lane = str(lane_id or "LANE_IN").upper()
        with self._lock:
            self._prune_locked(lane, max(1.0, float(ttl_seconds)), ts)
            self._lane_vehicles[lane] = (classes, str(camera_code or ""), ts)

    def latest_vehicles(
        self,
        lane_id: str,
        *,
        ttl_seconds: float = 25.0,
        now: float | None = None,
    ) -> tuple[str, ...]:
        ts = time.monotonic() if now is None else float(now)
        lane = str(lane_id or "LANE_IN").upper()
        with self._lock:
            self._prune_locked(lane, max(1.0, float(ttl_seconds)), ts)
            veh = self._lane_vehicles.get(lane)
            return veh[0] if veh is not None else ()

    def put(
        self,
        lane_id: str,
        plate_text: str,
        confidence: float,
        *,
        camera_code: str = "",
        vehicle_classes: Iterable[str] = (),
        ttl_seconds: float = 25.0,
        now: float | None = None,
    ) -> None:
        key = db.normalize_plate_key(plate_text)
        classes = tuple(sorted({str(c).strip().lower() for c in vehicle_classes if str(c).strip()}))
        ts = time.monotonic() if now is None else float(now)
        lane = str(lane_id or "LANE_IN").upper()
        with self._lock:
            fresh = self._prune_locked(lane, max(1.0, float(ttl_seconds)), ts)
            if classes:
                self._lane_vehicles[lane] = (classes, str(camera_code or ""), ts)
            if not key:
                return
            fresh = [it for it in fresh if db.normalize_plate_key(it.plate_text) != key]
            fresh.append(
                ApproachEvidence(
                    plate_text=key,
                    confidence=round(float(confidence), 4),
                    camera_code=str(camera_code or ""),
                    vehicle_classes=classes,
                    created_at=ts,
                )
            )
            self._lanes[lane] = fresh[-self._max_per_lane :]

    def match(
        self,
        lane_id: str,
        plate_text: str | None,
        *,
        ttl_seconds: float = 25.0,
        consume: bool = False,
        now: float | None = None,
    ) -> ApproachEvidence | None:
        key = db.normalize_plate_key(plate_text)
        if not key:
            return None
        ts = time.monotonic() if now is None else float(now)
        lane = str(lane_id or "LANE_IN").upper()
        with self._lock:
            fresh = self._prune_locked(lane, max(1.0, float(ttl_seconds)), ts)
            found = next((it for it in reversed(fresh) if db.normalize_plate_key(it.plate_text) == key), None)
            if found is not None and consume:
                remaining = [it for it in fresh if db.normalize_plate_key(it.plate_text) != key]
                if remaining:
                    self._lanes[lane] = remaining
                else:
                    self._lanes.pop(lane, None)
            return found

    def clear(self) -> None:
        with self._lock:
            self._lanes.clear()
            self._lane_vehicles.clear()


APPROACH_CACHE = ApproachEvidenceCache()
GATE_VEHICLE_CACHE = APPROACH_CACHE

# Debounce log: plat sama dalam jendela ini tidak dicatat ganda — satu
# kendaraan = satu kejadian (sliding window: selama plat terus muncul, duplikat
# terus ditahan). Override: env SGS_LOG_COOLDOWN_SECONDS.
LOG_COOLDOWN_SECONDS = float(os.getenv("SGS_LOG_COOLDOWN_SECONDS", "60"))
_recent_log_plates: dict[str, float] = {}
_RECENT_LOG_LOCK = threading.Lock()


def _plate_log_duplicate(
    plate_text: str | None,
    direction: str = "IN",
    cross_dir_cooldown: float | None = None,
) -> bool:
    """Catat kemunculan plat per arah + cek cross-direction cooldown (thread-safe).

    Mengembalikan True bila:
    1) plat + arah sama sudah dicatat dalam LOG_COOLDOWN_SECONDS, ATAU
    2) plat sama baru saja tercatat pada arah berlawanan dalam cross_dir_cooldown
       (mencegah ekor kendaraan yang baru IN memicu log OUT palsu).
    """
    key = (plate_text or "").strip().upper()
    if not key:
        return False
    norm_dir = "OUT" if direction.upper() == "OUT" else "IN"
    other_dir = "IN" if norm_dir == "OUT" else "OUT"
    scoped_key = f"{norm_dir}:{key}"
    opposite_key = f"{other_dir}:{key}"
    cross_cd = (
        config.CROSS_DIR_COOLDOWN_SECONDS
        if cross_dir_cooldown is None
        else max(0.0, float(cross_dir_cooldown))
    )
    now = time.monotonic()
    with _RECENT_LOG_LOCK:
        for text, seen in list(_recent_log_plates.items()):
            if now - seen > max(LOG_COOLDOWN_SECONDS, cross_cd):
                del _recent_log_plates[text]
        last_opposite = _recent_log_plates.get(opposite_key)
        if cross_cd > 0 and last_opposite is not None and now - last_opposite <= cross_cd:
            return True
        last = _recent_log_plates.get(scoped_key)
        _recent_log_plates[scoped_key] = now
        return last is not None and now - last <= LOG_COOLDOWN_SECONDS


def validate_log_metadata(raw: dict[str, Any] | None) -> tuple[dict[str, Any], str | None]:
    """Validasi & bersihkan metadata kunjungan/dokumen BC sebelum disimpan ke ``gate_logs``."""
    if not raw:
        return {}, None
    clean: dict[str, Any] = {}
    if "direction" in raw and raw["direction"] is not None:
        direction = str(raw["direction"]).strip().upper()
        if direction not in db.DIRECTIONS:
            return {}, f"Arah gerbang tidak valid: {direction}"
        clean["direction"] = direction
    if "visit_category" in raw and raw["visit_category"] is not None:
        cat = str(raw["visit_category"]).strip().upper()
        if cat not in db.VISIT_CATEGORIES:
            return {}, f"Kategori kunjungan tidak valid: {cat}"
        clean["visit_category"] = cat
    if "bc_doc_type" in raw and raw["bc_doc_type"] is not None:
        doc_type = str(raw["bc_doc_type"]).strip().upper()
        if doc_type not in db.BC_DOC_TYPES:
            return {}, f"Jenis dokumen pabean tidak valid: {doc_type}"
        clean["bc_doc_type"] = doc_type

    text_limits = (
        ("driver_or_guest_name", 120, "Nama pengemudi/tamu"),
        ("company_or_vendor", 120, "Nama perusahaan/ekspedisi"),
        ("visit_purpose_or_host", 200, "Tujuan/PIC"),
        ("bc_doc_number", 64, "Nomor dokumen BC/Surat Jalan"),
        ("seal_number", 64, "Nomor segel"),
    )
    for field, limit, label in text_limits:
        if field in raw and raw[field] is not None:
            val = str(raw[field]).strip()
            if len(val) > limit:
                return {}, f"{label} maksimal {limit} karakter."
            clean[field] = val

    if clean.get("visit_category") == "CARGO_LOGISTIC":
        doc_type = clean.get("bc_doc_type", "NONE")
        doc_num = clean.get("bc_doc_number", "")
        if doc_type != "NONE" and not doc_num:
            return {}, "Nomor dokumen BC / Surat Jalan wajib diisi bila jenis dokumen dipilih."
    return clean, None


def _infer_visit_metadata(
    match: Any,
    vbooking: Any,
    explicit: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Gabungkan metadata dari input eksplisit -> vehicle_bookings -> master_vehicles -> default."""
    meta: dict[str, Any] = {
        "visit_category": "GUEST",
        "driver_or_guest_name": "",
        "company_or_vendor": "",
        "visit_purpose_or_host": "",
        "bc_doc_type": "NONE",
        "bc_doc_number": "",
        "seal_number": "",
    }
    if match is not None:
        owner_type = match["owner_type"]
        vtype = match["vehicle_type"]
        if vtype == "truck":
            meta["visit_category"] = "CARGO_LOGISTIC"
            meta["company_or_vendor"] = match["owner_name"] or ""
        elif owner_type == "karyawan":
            meta["visit_category"] = "EMPLOYEE"
            meta["driver_or_guest_name"] = match["owner_name"] or ""
        elif owner_type == "warga":
            meta["visit_category"] = "COMPANY_CAR"
            meta["driver_or_guest_name"] = match["owner_name"] or ""
        else:
            meta["visit_category"] = "GUEST"
            meta["company_or_vendor"] = match["owner_name"] or ""

    if vbooking is not None:
        meta["visit_category"] = vbooking["visit_category"] or meta["visit_category"]
        if vbooking["driver_or_guest_name"]:
            meta["driver_or_guest_name"] = vbooking["driver_or_guest_name"]
        if vbooking["company_or_vendor"]:
            meta["company_or_vendor"] = vbooking["company_or_vendor"]
        if vbooking["visit_purpose_or_host"]:
            meta["visit_purpose_or_host"] = vbooking["visit_purpose_or_host"]
        if vbooking["bc_doc_type"]:
            meta["bc_doc_type"] = vbooking["bc_doc_type"]
        if vbooking["bc_doc_number"]:
            meta["bc_doc_number"] = vbooking["bc_doc_number"]

    if explicit:
        for k, v in explicit.items():
            if k in meta and v not in (None, ""):
                meta[k] = v
    return meta

def _prune_snapshots() -> None:
    if not config.SNAPSHOT_DIR.is_dir():
        return
    sessions = [p for p in config.SNAPSHOT_DIR.iterdir() if p.is_dir()]
    if len(sessions) <= MAX_SNAPSHOT_SESSIONS:
        return
    sessions.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    for stale in sessions[MAX_SNAPSHOT_SESSIONS:]:
        shutil.rmtree(stale, ignore_errors=True)


# --- Pemrosesan satu frame ----------------------------------------------------

MAX_OCR_CALLS_FAST = 1
MAX_OCR_CALLS_FULL = 2


def _process_frame(
    label: str,
    image: Any,
    cctv_role: str | None,
    session_id: str,
    *,
    plate_enabled: bool = True,
    sticker_enabled: bool = True,
    fast: bool = False,
    roi: tuple[float, float, float, float] | None = None,
    device_id: int | None = None,
    camera_code: str | None = None,
    is_assist: bool = False,
    object_detect: bool = True,
) -> FrameResult:
    from . import detect_yolo

    frame_h, frame_w = int(image.shape[0]), int(image.shape[1])
    # PERF-3: Lewati bilateralFilter + CLAHE frame penuh pada jalur normal;
    # tahap penuh hanya dihitung bila SGS_SAVE_PIPELINE_STAGES=1 diaktifkan.
    stages = pipeline.preprocess(
        image, full=bool(not fast and config.SAVE_PIPELINE_STAGES)
    )
    gray = stages["gray"]
    sharpness = pipeline.laplacian_variance(gray)

    # --- Vehicle-First Multi-Class (v8) vs Mode Plat-Only (Kamera Gerbang) ---
    # Single-Pass: detektor mengembalikan kendaraan + plat + person sekaligus.
    # Saat object_detect=False, hanya kelas 0 (number-plate) yang diproses dan
    # Vehicle-First Containment Gate dilewati agar plat close-up langsung ke OCR.
    scene = pipeline.detect_scene(
        image, roi=roi, fast=fast, object_detect=object_detect
    )

    # Multi-kendaraan: buang plat di luar zona gerbang / terlalu kecil, lalu buang
    # blob yang menelan kandidat lain — semua secara geometris, SEBELUM OCR.
    plates: list[pipeline.Detection] = []
    if plate_enabled:
        plates = pipeline.filter_gate_zone(scene.plates, image.shape)
        plates = pipeline.drop_swallowed(plates)
        plates = sorted(
            plates, key=lambda d: pipeline.candidate_score(d, image.shape), reverse=True
        )[: (1 if fast else 2)]
        # Saat YOLO aktif di mode cepat, jangan jatuh ke fallback kontur/teks
        # frame penuh yang lambat dan sering membuat kotak lebih besar dari objek.
        if not plates and not (fast and detect_yolo.available()):
            rescue = pipeline.frame_text_candidate(image, roi=roi)
            if rescue is not None:
                plates.append(rescue)

    # Vehicle-First Containment Gate: aktif hanya bila object_detect=True dan nc>=6.
    if not plate_enabled:
        gate = pipeline.GateResult(
            passed=True,
            fast_exit=False,
            reason="Pembacaan plat nonaktif — Vehicle-First Containment Gate tidak dijalankan",
            plates=[],
            vehicles=scene.vehicles,
            persons=scene.persons,
            vehicle_classes=scene.vehicle_classes(),
            multi_class=scene.multi_class,
            model_nc=scene.model_nc,
        )
    elif not object_detect:
        gate = pipeline.GateResult(
            passed=True,
            fast_exit=False,
            reason="Mode Plat-Only aktif — deteksi objek nonaktif, fokus Plat + OCR",
            plates=plates,
            vehicles=[],
            persons=[],
            vehicle_classes=[],
            multi_class=False,
            model_nc=scene.model_nc,
        )
    else:
        gate = pipeline.apply_containment_gate(
            pipeline.SceneDetections(
                plates=plates,
                vehicles=scene.vehicles,
                persons=scene.persons,
                model_nc=scene.model_nc,
                backend=scene.backend,
            )
        )

    stickers = pipeline.detect_stickers(image) if sticker_enabled and not fast else []
    stickers = [s for s in stickers if sticker.decode_sticker(s)[0]]

    result = FrameResult(
        label=label,
        cctv_role=cctv_role,
        device_id=device_id,
        camera_code=camera_code,
        is_assist=is_assist,
        sharpness=sharpness,
        stages=stages,
        vehicle_classes=list(gate.vehicle_classes),
        vehicle_detected=bool(gate.vehicles),
        gate_active=gate.multi_class,
        gate_passed=gate.passed,
        gate_fast_exit=gate.fast_exit,
        gate_reason=gate.reason,
        model_nc=gate.model_nc,
        detector_backend=scene.backend,
        frame_width=frame_w,
        frame_height=frame_h,
        object_detect=object_detect,
    )

    # FAST-EXIT: berhenti SEBELUM PaddleOCR. 0 panggilan OCR dijamin karena
    # blok evaluasi kandidat di bawah tidak pernah dieksekusi.
    if plate_enabled and gate.fast_exit:
        for det in plates:
            det.meta["rejected"] = True
        result.detections = [*gate.vehicles, *plates, *gate.persons, *stickers]
        result.frame_score = pipeline.frame_score(
            image, max((d.confidence for d in plates + stickers), default=0.0), sharpness=sharpness
        )
        return result

    if plate_enabled and gate.plates:
        plates = gate.plates

    if plate_enabled and plates:
        # Anggaran keras OCR per frame: maks 1 panggilan di mode cepat (crop ketat
        # YOLO), dan maks 2 panggilan di mode penuh pada kandidat terbaik saja.
        readings: list[tuple[pipeline.Detection, str, float, str]] = []
        stop = False
        ocr_calls = 0
        max_ocr_calls = MAX_OCR_CALLS_FAST if fast else MAX_OCR_CALLS_FULL

        def strong(res: tuple[str, float, str]) -> bool:
            text, confidence, _ = res
            return ocr._looks_like_plate(text) and confidence >= 0.80 and len(text) >= 6

        def eval_candidate(index: int, det: pipeline.Detection) -> None:
            nonlocal stop, ocr_calls
            # Utamakan kotak ketat YOLO asli (detector_crop / det.crop) tanpa
            # padding bumper berlebih yang sering menghapus huruf tepi kiri ('L'/'N').
            tight = det.meta.get("detector_crop")
            raw = det.meta.get("raw_crop")
            if getattr(tight, "size", 0) and tight.shape[0] >= 56:
                primary = tight
            elif getattr(det.crop, "size", 0):
                primary = det.crop
            elif getattr(raw, "size", 0):
                primary = raw
            else:
                primary = tight
            vehicle_class = det.meta.get("vehicle_class")
            # Mode cepat (fast=True): HANYA pakai crop ketat dari kotak YOLO
            # — tidak memanggil grow_to_text_line maupun wide crop agar OCR
            # tidak melenceng membaca teks bumper/bodi.
            views: list[tuple[Any, bool]] = [(primary, True)]
            if not fast:
                for alt in (raw, det.meta.get("full_crop")):
                    if getattr(alt, "size", 0) and alt is not primary:
                        views.append((alt, False))
                        break
                else:
                    if det.meta.get("backend") != "yolo":
                        views.append((pipeline.grow_to_text_line(image, det.bbox), False))
            for view_idx, (view, use_robust) in enumerate(views):
                if stop or ocr_calls >= max_ocr_calls:
                    break
                ocr_calls += 1
                reading = (
                    ocr.read_plate_robust(view, vehicle_class, fast=fast)
                    if use_robust
                    else ocr.read_plate(view, fast=fast)
                )
                readings.append((det, *reading))
                if strong(reading):
                    stop = True
                    break
                if view_idx == 0 and not reading[0] and reading[1] < 0.20 and len(plates) > 1:
                    break

        for index, det in enumerate(plates):
            if stop or ocr_calls >= max_ocr_calls:
                break
            eval_candidate(index, det)

        # Lazy rescue candidate hanya untuk mode penuh (fast=False) saat slot OCR tersisa.
        if (
            not fast
            and ocr_calls < max_ocr_calls
            and not any(ocr._looks_like_plate(r[1]) for r in readings)
            and not any(d.meta.get("rescue") for d in plates)
        ):
            rescue = pipeline.frame_text_candidate(image, roi=roi)
            if rescue is not None and (
                not gate.multi_class
                or pipeline.plate_inside_vehicle(
                    rescue.bbox, [det.bbox for det in gate.vehicles]
                )
            ):
                plates.append(rescue)
                eval_candidate(len(plates) - 1, rescue)

        result.ocr_calls = ocr_calls

        # Kandidat penyelamat tidak membawa golongan dari deteksi — turunkan
        # dari nomor hasil baca, agar tiebreak pool tidak kalah dari kandidat
        # sampah yang kebetulan membawa meta golongan.
        for det, text, *_ in readings:
            if det.meta.get("rescue") and ocr._looks_like_plate(text):
                number = ocr.number_group(text)
                det.meta["vehicle_class"] = next(
                    (
                        key
                        for low, high, key in ocr.NUMBER_GROUPS
                        if number is not None and low <= number <= high
                    ),
                    None,
                )
        valid_readings = [r for r in readings if ocr._looks_like_plate(r[1])]
        confident_readings = [r for r in valid_readings if r[2] >= 0.5]
        pool = confident_readings or valid_readings or [r for r in readings if r[1] and r[2] >= 0.5] or readings
        best_plate, text, confidence, backend = max(
            pool,
            key=lambda r: (
                1 if ocr._looks_like_plate(r[1]) else 0,
                1 if ocr.number_fits_class(r[1], r[0].meta.get("vehicle_class")) else 0,
                r[2],
                pipeline.closeness(r[0], image.shape),
            ),
        )
        best_plate.meta["primary"] = True
        result.plate_raw_text = text or ""
        # Gerbang keras aturan NRKB (bagian depan huruf, nomor tidak diawali 0,
        # urutan blok huruf-angka-huruf): hasil yang melanggar dianggap tidak
        # terbaca (fail-safe), bukan ditampilkan apa adanya.
        if ocr._looks_like_plate(text):
            result.plate_text = text
            result.plate_confidence = confidence
        result.ocr_backend = backend
        result.stages["plate_crop"] = best_plate.crop
        result.stages["plate_raw"] = best_plate.meta.get("raw_crop")
        result.stages["plate_enhanced"] = pipeline.enhance_plate(best_plate.crop)
        result.vehicle_class = best_plate.meta.get("vehicle_class")

    if stickers:
        best_sticker = max(stickers, key=lambda d: d.confidence)
        best_sticker.meta["primary"] = True
        code, confidence, _ = sticker.decode_sticker(best_sticker)
        result.sticker_code = code
        result.sticker_confidence = confidence
        result.stages["sticker_crop"] = best_sticker.crop

    # Overlay: kotak kendaraan (cyan) + plat di dalamnya (hijau) + person (diagnostik).
    for det in [*gate.vehicles, *gate.persons]:
        det.meta.setdefault("class_name", det.meta.get("class_name") or det.kind)
    result.detections = [*gate.vehicles, *plates, *gate.persons, *stickers]
    # Skor frame tetap dihitung dari plat+stiker agar pemilihan best frame tidak
    # bergeser oleh confidence bodi kendaraan yang selalu tinggi.
    detection_conf = max((d.confidence for d in plates + stickers), default=0.0)
    result.frame_score = pipeline.frame_score(image, detection_conf, sharpness=sharpness)
    if plate_enabled and not fast and not gate.fast_exit and (
        not result.plate_text
        or result.plate_confidence < config.DEFAULTS["plat_confidence_threshold"]
    ):
        _save_failed_diagnostics(result, session_id)
    return result


def _mark_best_frames(frames: list[FrameResult]) -> None:
    """Satu best frame per sumber (per CCTV / per foto manual)."""
    groups: dict[str, list[FrameResult]] = {}
    for frame in frames:
        groups.setdefault(frame.cctv_role or frame.label, []).append(frame)
    for group in groups.values():
        max(group, key=lambda f: f.frame_score).is_best_frame = True


# --- Evaluasi sesi ------------------------------------------------------------

def evaluate(
    images: Iterable[tuple[str, Any, str | None]],
    source: str = "manual",
    session_id: str | None = None,
    persist: bool = True,
    plate_enabled: bool = True,
    sticker_enabled: bool = True,
    fast: bool = False,
    direction: str = "IN",
    metadata: dict[str, Any] | None = None,
    device_id: int | None = None,
    camera_code: str | None = None,
    lane_id: str | None = None,
    roi: tuple[float, float, float, float] | None = None,
    assist_frames: Iterable[tuple[str, Any, str | None]] | None = None,
    persist_only_if_plate: bool = False,
    object_detect: bool | None = None,
) -> EvaluationResult:
    """Proses semua citra satu sesi dan hasilkan keputusan.

    ``images`` berisi tuple ``(label, np.ndarray BGR, cctv_role)``.
    Mendukung isolasi jalur (``lane_id``), ROI spesifik per kamera,
    mode Plat-Only (``object_detect=False``), serta *Controlled Cross-Lane
    Assist* pasif saat sesi primer gagal/ragu.
    """
    session_id = session_id or uuid.uuid4().hex[:12]
    norm_direction = "OUT" if str(direction or "IN").strip().upper() == "OUT" else "IN"
    norm_lane = lane_id or ("LANE_OUT" if norm_direction == "OUT" else "LANE_IN")
    db_available = True
    try:
        thresholds = db.settings()
    except sqlite3.Error:
        db_available = False
        thresholds = dict(config.DEFAULTS)

    resolved_device: dict[str, Any] | None = None
    if db_available and (device_id is not None or camera_code):
        try:
            dev_row = db.get_device(device_id) if device_id is not None else db.get_device_by_code(camera_code or "")
            if dev_row is not None:
                resolved_device = db.serialize_device(dev_row, mask_credentials=True)
                device_id = int(resolved_device["id"])
                camera_code = resolved_device.get("code")
                norm_lane = lane_id or resolved_device.get("lane_id") or norm_lane
                if roi is None:
                    roi = tuple(resolved_device["roi"])  # type: ignore[assignment]
        except sqlite3.Error:
            resolved_device = None

    if object_detect is not None:
        effective_object_detect = bool(object_detect)
    elif resolved_device is not None:
        effective_object_detect = bool(resolved_device.get("object_detection_enabled", True))
    else:
        effective_object_detect = True

    with _INFERENCE_SLOTS:
        frames = [
            _process_frame(
                label,
                image,
                role,
                session_id,
                plate_enabled=plate_enabled,
                sticker_enabled=sticker_enabled,
                fast=fast,
                roi=roi,
                device_id=device_id,
                camera_code=camera_code,
                is_assist=False,
                object_detect=effective_object_detect,
            )
            for label, image, role in images
        ]
    if not frames:
        raise ValueError("Tidak ada citra untuk diproses")
    _mark_best_frames(frames)

    registered_only = bool(thresholds.get("registered_only_auto_open", 1.0) >= 0.5)
    modal_conf_thresh = float(thresholds.get("modal_confidence_threshold", 0.77))

    def _score_and_match(
        frame_list: list[FrameResult],
    ) -> tuple[fusion.FusionResult, str | None, float, str | None, float, Any, Any, Any, str, str]:
        nonlocal db_available
        plate_confs = [f.plate_confidence for f in frame_list if f.plate_confidence > 0]
        sticker_confs = [f.sticker_confidence for f in frame_list if f.sticker_confidence > 0]
        primary_sources = len({f.cctv_role or f.label for f in frame_list if not f.is_assist}) or 1
        sc = fusion.fuse_scores(
            plate_confs, sticker_confs, primary_sources, thresholds.get("multi_camera_bonus", 0.05)
        )
        p_text, p_conf = fusion.vote_plate(
            [(f.plate_text, f.plate_confidence, "assist" if f.is_assist else f.cctv_role) for f in frame_list]
        )
        s_code, s_conf = fusion.vote_sticker(
            [(f.sticker_code, f.sticker_confidence) for f in frame_list]
        )
        m = bk = vbk = None
        if db_available:
            try:
                m = db.find_vehicle(p_text, s_code)
                if m is not None and not fusion.evidence_matches_vehicle(m, p_text, s_code):
                    m = None
                    bk = None
                if p_text:
                    vbk = db.active_vehicle_booking(p_text)
                if m is not None and m["requires_booking"] and p_text:
                    bk = db.active_booking(p_text)
            except sqlite3.Error:
                db_available = False
                m = bk = vbk = None
        dec, rsn = fusion.decide(
            plate_text=p_text,
            plate_confidence=p_conf,
            sticker_code=s_code,
            sticker_confidence=s_conf,
            fused_score=sc.fused_score,
            match=m,
            vehicle_booking=vbk,
            thresholds=thresholds,
            registered_only=registered_only,
        )
        return sc, p_text, p_conf, s_code, s_conf, m, bk, vbk, dec, rsn

    (
        scores,
        plate_text,
        plate_confidence,
        sticker_code,
        sticker_confidence,
        match,
        booking,
        vbooking,
        decision,
        reason,
    ) = _score_and_match(frames)

    # --- Controlled Cross-Lane Assist (opsional, pasif, fallback-only) ---
    assist_used = False
    primary_had_valid_plate = bool(plate_text)
    assist_enabled = bool(thresholds.get("cross_lane_assist_enabled", 0.0) >= 0.5)
    if decision in (fusion.OCR_FAILED, fusion.LOW_CONFIDENCE) and (
        assist_frames is not None or (assist_enabled and resolved_device and resolved_device.get("assist_source_code"))
    ):
        cand_assist: list[tuple[str, Any, str | None, int | None, str | None]] = []
        if assist_frames is not None:
            for lbl, img, _role in assist_frames:
                cand_assist.append((lbl, img, "assist", None, "cross_lane_assist"))
        elif resolved_device and resolved_device.get("assist_source_code"):
            from . import camera_manager

            src_code = str(resolved_device["assist_source_code"])
            src_dev = db.get_device_by_code(src_code) if db_available else None
            src_id = int(src_dev["id"]) if src_dev is not None else None
            for idx, (_ts, frm) in enumerate(
                camera_manager.manager.get_recent_frames(src_code, max_age_seconds=5.0, limit=2), start=1
            ):
                cand_assist.append((f"{src_code}_assist{idx}", frm, "assist", src_id, src_code))

        if cand_assist:
            with _INFERENCE_SLOTS:
                extra_frames = [
                    _process_frame(
                        lbl,
                        img,
                        "assist",
                        session_id,
                        plate_enabled=plate_enabled,
                        sticker_enabled=False,
                        fast=fast,
                        roi=None,
                        device_id=a_dev_id,
                        camera_code=a_code,
                        is_assist=True,
                    )
                    for lbl, img, _r, a_dev_id, a_code in cand_assist
                ]
            if extra_frames:
                assist_used = True
                frames.extend(extra_frames)
                _mark_best_frames(frames)
                (
                    scores,
                    plate_text,
                    plate_confidence,
                    sticker_code,
                    sticker_confidence,
                    match,
                    booking,
                    vbooking,
                    decision,
                    reason,
                ) = _score_and_match(frames)
                if not primary_had_valid_plate and decision == fusion.AUTO_OPEN:
                    decision = fusion.LOW_CONFIDENCE
                    reason = (
                        f"Plat {plate_text} terbaca lewat bantuan lintas-kamera (assist) — "
                        "perlu konfirmasi satpam (fail-safe)"
                    )

    sources = len({f.cctv_role or f.label for f in frames if not f.is_assist}) or 1

    # --- Kerja Sama 2 Kamera Depan Gerbang (Jenis Kendaraan & Penguat Plat -> Plat Nomor) ---
    # Kamera 2 (gate_vehicle / alias lama approach) mengenali jenis kendaraan (Mobil/Motor/Bus/Truk)
    # serta menyimpan sementara hasil bacaan plat (RAM TTL singkat, tidak permanen).
    # Kamera 1 (gate / gate_plate) fokus membaca plat nomor; bila plat cocok dengan Kamera 2,
    # akurasinya diperkuat +6%, dan jenis kendaraan dari Kamera 2 ikut disematkan ke hasil.
    # Bila pembacaan plat berbeda, Kamera 1 (Plat Nomor) tetap menang mutlak.
    approach_ttl = float(thresholds.get("approach_cache_ttl_seconds", 25.0))
    approach_bonus_cfg = float(thresholds.get("approach_corroboration_bonus", 0.06))
    approach_min_conf = float(thresholds.get("approach_min_confidence", 0.75))
    primary_roles = {str(f.cctv_role).lower() for f in frames if not f.is_assist and f.cctv_role}
    is_vehicle_booster_role = bool(primary_roles) and primary_roles.issubset({"approach", "gate_vehicle"})
    is_gate_plate_role = bool(primary_roles & {"gate", "gate_plate"})
    approach_cached = False
    approach_corroborated = False
    approach_boost = 0.0
    booster_vehicles: list[str] = []

    detected_frame_vehicles = sorted({c for f in frames for c in f.vehicle_classes})

    if is_vehicle_booster_role:
        if detected_frame_vehicles:
            APPROACH_CACHE.put_vehicle(
                norm_lane,
                detected_frame_vehicles,
                camera_code=camera_code or "",
                ttl_seconds=approach_ttl,
            )
        # Hanya simpan penguat plat bila keyakinan >= 75% agar bacaan buram/rendah
        # tidak mencemari buffer sementara RAM.
        if plate_text and plate_confidence >= approach_min_conf:
            APPROACH_CACHE.put(
                norm_lane,
                plate_text,
                plate_confidence,
                camera_code=camera_code or "",
                vehicle_classes=detected_frame_vehicles,
                ttl_seconds=approach_ttl,
            )
            approach_cached = True
    elif is_gate_plate_role:
        if plate_text:
            corroboration = APPROACH_CACHE.match(
                norm_lane,
                plate_text,
                ttl_seconds=approach_ttl,
                consume=bool(persist),
            )
            if corroboration is not None:
                approach_corroborated = True
                approach_boost = round(max(0.0, min(0.15, approach_bonus_cfg)), 4)
                plate_confidence = round(min(0.99, plate_confidence + approach_boost), 4)
                sources = max(sources, 2)
                if corroboration.vehicle_classes:
                    booster_vehicles = list(corroboration.vehicle_classes)
                scores = fusion.fuse_scores(
                    [plate_confidence],
                    [f.sticker_confidence for f in frames if f.sticker_confidence > 0],
                    sources,
                    thresholds.get("multi_camera_bonus", 0.05),
                )
                decision, reason = fusion.decide(
                    plate_text=plate_text,
                    plate_confidence=plate_confidence,
                    sticker_code=sticker_code,
                    sticker_confidence=sticker_confidence,
                    fused_score=scores.fused_score,
                    match=match,
                    vehicle_booking=vbooking,
                    thresholds=thresholds,
                    registered_only=registered_only,
                )
                reason = f"{reason} (diperkuat kamera Jenis Kendaraan & Penguat Plat +{int(round(approach_boost * 100))}%)"
        if not detected_frame_vehicles and not booster_vehicles:
            cached_vehs = APPROACH_CACHE.latest_vehicles(norm_lane, ttl_seconds=approach_ttl)
            if cached_vehs:
                booster_vehicles = list(cached_vehs)

    if (
        decision == fusion.AUTO_OPEN
        and match is not None
        and match["requires_booking"]
        and booking is None
        and vbooking is None
    ):
        decision, reason = fusion.NO_MATCH, "Kendaraan terdaftar tapi booking tidak aktif"
    if decision == fusion.OCR_FAILED and plate_text is None and any(f.plate_raw_text for f in frames):
        reason = (
            "Hasil OCR tidak sesuai format NRKB (bagian depan huruf, "
            "nomor tidak diawali 0) — dianggap tidak terbaca"
        )
    if not db_available:
        reason = "Database tidak tersedia — dialihkan ke satpam (fail-safe)"
    # Vehicle-First Containment Gate: bila seluruh frame di-fast-exit sebelum OCR,
    # tampilkan alasan gate yang spesifik (bukan "gagal baca" generik).
    gate_exit = next((f for f in frames if f.gate_fast_exit), None)
    if gate_exit is not None and plate_text is None:
        reason = gate_exit.gate_reason

    visit_meta = _infer_visit_metadata(match, vbooking, explicit=metadata)

    # --- Simpan snapshot + log ---
    snapshot_url = None
    plate_crop_url = None
    log_id = None
    log_deduped = False
    min_log_score = float(thresholds.get("min_log_score", config.MIN_LOG_SCORE))
    log_skipped_low_score = persist and (scores.fused_score < min_log_score)
    should_persist = persist and (not log_skipped_low_score) and (not persist_only_if_plate or bool(plate_text))
    if should_persist:
        for frame in frames:
            annotated = pipeline.annotate(
                frame.stages["original"], frame.detections, f"{frame.label}{' [BEST]' if frame.is_best_frame else ''}"
            )
            frame.image_path = _save(annotated, f"{session_id}/{frame.label}.jpg")
            if frame.is_best_frame and snapshot_url is None and not frame.is_assist:
                snapshot_url = frame.image_path
            saved_stages = _save_stages(frame, session_id, annotated_img=annotated)
            if frame.is_best_frame and plate_crop_url is None:
                plate_crop_url = saved_stages.get("04_plate_rgb") or saved_stages.get("plate_crop")
            db.insert_detection_event(
                session_id=session_id,
                source=source,
                device_id=frame.device_id,
                camera_code=frame.camera_code,
                direction=norm_direction,
                cctv_role=frame.cctv_role,
                is_assist=int(frame.is_assist),
                image_path=frame.image_path,
                plate_text=frame.plate_text,
                plate_confidence=frame.plate_confidence,
                sticker_code=frame.sticker_code,
                sticker_confidence=frame.sticker_confidence,
                fused_score=scores.fused_score,
                sharpness=frame.sharpness,
                is_best_frame=int(frame.is_best_frame),
                ocr_backend=frame.ocr_backend,
                vehicle_class=frame.vehicle_class,
            )
        if snapshot_url is None and frames:
            snapshot_url = frames[0].image_path
        cross_cd = thresholds.get("cross_dir_cooldown_seconds", config.CROSS_DIR_COOLDOWN_SECONDS)
        if _plate_log_duplicate(plate_text, direction=norm_direction, cross_dir_cooldown=cross_cd):
            log_deduped = True
        else:
            log_id = db.insert_gate_log(
                session_id=session_id,
                decision=decision,
                plate_text=plate_text,
                sticker_code=sticker_code,
                fused_score=scores.fused_score,
                matched_vehicle_id=match["id"] if match is not None else None,
                matched_booking_id=booking["id"] if booking is not None else None,
                snapshot_url=snapshot_url,
                reason=reason,
                direction=norm_direction,
                primary_device_id=device_id,
                lane_id=norm_lane,
                assist_used=int(assist_used),
                **visit_meta,
            )
        _prune_snapshots()
    elif frames:
        best_preview = next((f for f in frames if f.is_best_frame and not f.is_assist), frames[0])
        _cache_preview_frame(
            session_id,
            best_preview.stages.get("original"),
            best_preview.detections,
            best_preview.label,
            device_id=device_id,
        )

    merged_vehicle_classes = sorted({*detected_frame_vehicles, *booster_vehicles})
    merged_vehicle_class = next((f.vehicle_class for f in frames if f.vehicle_class), None)
    if merged_vehicle_class is None and merged_vehicle_classes:
        merged_vehicle_class = merged_vehicle_classes[0]
    merged_vehicle_detected = any(f.vehicle_detected for f in frames) or bool(merged_vehicle_classes)

    _LOG.info(
        "session=%s dir=%s lane=%s cam=%s plate=%s conf=%.2f decision=%s log_id=%s deduped=%s assist=%s",
        session_id,
        norm_direction,
        norm_lane,
        camera_code or source,
        plate_text or "-",
        plate_confidence,
        decision,
        log_id,
        log_deduped,
        assist_used,
    )

    return EvaluationResult(
        session_id=session_id,
        decision=decision,
        reason=reason,
        alert=DECISION_ALERT[decision],
        label=DECISION_LABEL[decision],
        plate_text=plate_text,
        plate_confidence=plate_confidence,
        sticker_code=sticker_code,
        sticker_confidence=sticker_confidence,
        fused_score=scores.fused_score,
        plate_score=scores.plate_score,
        sticker_score=scores.sticker_score,
        sources=sources,
        matched_vehicle=dict(match) if match is not None else None,
        matched_booking=dict(booking) if booking is not None else None,
        matched_vehicle_booking=dict(vbooking) if vbooking is not None else None,
        snapshot_url=snapshot_url,
        log_id=log_id,
        log_deduped=log_deduped,
        log_skipped_low_score=log_skipped_low_score,
        frames=frames,
        thresholds=thresholds,
        ocr_backend=next((f.ocr_backend for f in frames if f.ocr_backend), ocr.active_backend()),
        vehicle_class=merged_vehicle_class,
        vehicle_classes=merged_vehicle_classes,
        vehicle_detected=merged_vehicle_detected,
        gate={
            "active": any(f.gate_active for f in frames),
            "passed": all(f.gate_passed for f in frames),
            "fast_exit": any(f.gate_fast_exit for f in frames),
            "reason": next((f.gate_reason for f in frames if f.gate_reason), ""),
            "vehicle_classes": merged_vehicle_classes,
            "vehicle_detected": merged_vehicle_detected,
            "model_nc": max((f.model_nc for f in frames), default=0),
        },
        db_available=db_available,
        plate_enabled=plate_enabled,
        sticker_enabled=sticker_enabled,
        lane_id=norm_lane,
        primary_device_id=device_id,
        assist_used=assist_used,
        is_registered=match is not None,
        has_active_booking=vbooking is not None,
        is_authorized=(match is not None) or (vbooking is not None),
        modal_confidence_threshold=modal_conf_thresh,
        plate_crop_url=plate_crop_url,
        object_detect=effective_object_detect,
        approach_cached=approach_cached,
        approach_corroborated=approach_corroborated,
        approach_boost=approach_boost,
    )


def _save_stages(frame: FrameResult, session_id: str, *, annotated_img: Any = None) -> dict[str, str]:
    """Simpan tahap pipeline pelacakan & pembacaan plat untuk best frame (atau seluruh frame bila SAVE_PIPELINE_STAGES=1)."""
    saved: dict[str, str] = {}
    if not config.SAVE_PIPELINE_STAGES and not frame.is_best_frame:
        return saved
    if frame.is_best_frame:
        saved.update(
            save_plate_pipeline_stages(
                session_id,
                prefix=frame.label,
                original_img=frame.stages.get("original"),
                annotated_img=annotated_img,
                plate_raw=frame.stages.get("plate_raw"),
                plate_crop=frame.stages.get("plate_crop"),
                plate_enhanced=frame.stages.get("plate_enhanced"),
                plate_text=frame.plate_text,
                plate_confidence=frame.plate_confidence,
            )
        )
    extra_names = (
        ("original", "clahe", "denoise", "gray", "plate_raw", "plate_crop", "plate_enhanced", "sticker_crop")
        if config.SAVE_PIPELINE_STAGES
        else ("plate_crop", "sticker_crop")
    )
    for name in extra_names:
        image = frame.stages.get(name)
        if image is None or getattr(image, "size", 0) == 0:
            continue
        saved[name] = _save(image, f"{session_id}/stages/{frame.label}_{name}.png")
    return saved


def _save_failed_diagnostics(frame: FrameResult, session_id: str) -> None:
    """Simpan bukti gagal dengan deduplikasi, cooldown, dan ring buffer."""
    global _DIAGNOSTIC_LAST_SAVED
    images = {
        "frame": frame.stages.get("original"),
        "plate_raw": frame.stages.get("plate_raw"),
        "plate_crop": frame.stages.get("plate_crop"),
        "plate_enhanced": frame.stages.get("plate_enhanced"),
    }
    source = images["frame"]
    if source is None or getattr(source, "size", 0) == 0:
        return
    np = pipeline._np()
    fingerprint = hashlib.sha1(np.ascontiguousarray(source)).hexdigest()
    now = time.monotonic()
    if _DIAGNOSTIC_LAST_SAVED is not None:
        saved_at, saved_fingerprint = _DIAGNOSTIC_LAST_SAVED
        if fingerprint == saved_fingerprint or now - saved_at < config.DIAGNOSTIC_COOLDOWN_SECONDS:
            return

    for name, image in images.items():
        if image is None or getattr(image, "size", 0) == 0:
            continue
        relative = f"{session_id}_{frame.label}_{name}.jpg"
        path = config.DIAGNOSTIC_DIR / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(encode_image(image))
        frame.diagnostic_paths.append(f"diag/ocr_failed/{relative}")
    _DIAGNOSTIC_LAST_SAVED = (now, fingerprint)

    bundles: dict[str, list[Path]] = {}
    for path in config.DIAGNOSTIC_DIR.glob("*"):
        if path.is_file():
            bundles.setdefault(path.name.split("_", 1)[0], []).append(path)
    ordered = sorted(
        bundles.items(),
        key=lambda item: max(path.stat().st_mtime for path in item[1]),
        reverse=True,
    )
    for _, paths in ordered[config.MAX_DIAGNOSTIC_BUNDLES:]:
        for path in paths:
            path.unlink(missing_ok=True)


# --- Tindakan satpam ----------------------------------------------------------

def guard_action(
    log_id: int,
    action: str,
    username: str,
    note: str,
    metadata: dict[str, Any] | None = None,
) -> tuple[bool, str]:
    """Bypass (MANUAL_OVERRIDE), tolak (REJECTED), atau lengkapi metadata kunjungan oleh satpam."""
    if action not in ("bypass", "reject", "update"):
        return False, "Aksi tidak dikenal"
    if action == "reject":
        final_note = note.strip() or "Akses ditolak oleh satpam"
        ok = db.resolve_override(log_id, fusion.REJECTED, username, final_note, metadata=None)
        if not ok:
            return False, "Log tidak ditemukan atau sudah final"
        return True, DECISION_LABEL[fusion.REJECTED]
    clean_meta, err = validate_log_metadata(metadata)
    if err:
        return False, err
    if action == "update":
        if not clean_meta:
            return False, "Tidak ada data kunjungan yang diperbarui"
        ok = db.update_gate_log_metadata(log_id, clean_meta)
        return (True, "Metadata log berhasil disimpan") if ok else (False, "Log tidak ditemukan")
    if not note.strip():
        return False, "Catatan wajib diisi untuk mencatat Bypass Manual"
    ok = db.resolve_override(log_id, fusion.MANUAL_OVERRIDE, username, note.strip(), metadata=clean_meta)
    if not ok:
        return False, "Log tidak ditemukan atau sudah final"
    return True, DECISION_LABEL[fusion.MANUAL_OVERRIDE]


def confirm_gate_modal(
    *,
    action: str,
    username: str,
    log_id: int | None = None,
    session_id: str | None = None,
    plate_text: str | None = None,
    plate_confidence: float = 0.0,
    fused_score: float = 0.0,
    direction: str = "IN",
    device_id: int | None = None,
    note: str = "",
    metadata: dict[str, Any] | None = None,
) -> tuple[bool, str, dict[str, Any]]:
    """Proses keputusan modal konfirmasi satpam di ``/camera`` secara atomik.

    Mendukung 3 aksi:
    - ``confirm_registered``: wajib verifikasi ulang plat aktif di ``master_vehicles``
      (fail-safe) -> ``AUTO_OPEN``.
    - ``bypass``: catat persetujuan manual -> ``MANUAL_OVERRIDE`` (wajib catatan).
    - ``reject``: tolak akses -> ``REJECTED``.
    """
    act = str(action or "").strip().lower()
    if act not in ("confirm_registered", "bypass", "reject"):
        return False, "Aksi konfirmasi tidak dikenal.", {}

    clean_meta, meta_err = validate_log_metadata(metadata)
    if meta_err:
        return False, meta_err, {}

    norm_dir = "OUT" if str(direction or "IN").strip().upper() == "OUT" else "IN"
    norm_lane = "LANE_OUT" if norm_dir == "OUT" else "LANE_IN"
    if device_id is not None:
        dev_row = db.get_device(device_id)
        if dev_row is not None:
            dev_dict = db.serialize_device(dev_row, mask_credentials=True)
            norm_lane = str(dev_dict.get("lane_id") or norm_lane)

    norm_plate = ocr.normalize_plate(plate_text or "") if plate_text else None
    match = db.find_vehicle(norm_plate, None) if norm_plate else None
    vbooking = db.active_vehicle_booking(norm_plate) if norm_plate else None
    score = max(float(fused_score or 0.0), float(plate_confidence or 0.0))
    sid = (session_id or "").strip() or uuid.uuid4().hex[:12]

    # Simpan foto bukti + 7 tahap pipeline dari frame preview RAM (atau ring buffer kamera) bila belum tersimpan.
    saved_snapshot_url = _save_preview_snapshot(
        sid,
        device_id,
        plate_text=norm_plate or None,
        plate_confidence=float(score or 0.0),
    )

    # Jika kendaraan tidak ada di master/booking dan kategori belum dipilih manual,
    # gunakan deteksi jenis kendaraan (mis. truk -> kargo/logistik) untuk membantu klasifikasi.
    if match is None and vbooking is None and "visit_category" not in clean_meta:
        recent_vehs = APPROACH_CACHE.latest_vehicles(norm_lane)
        if "truck" in recent_vehs:
            clean_meta["visit_category"] = "CARGO_LOGISTIC"

    if act == "confirm_registered":
        if match is None and vbooking is None:
            return (
                False,
                "Kendaraan tidak terdaftar di master kendaraan maupun Jadwal/Izin aktif — konfirmasi ditolak (fail-safe).",
                {},
            )
        if match is not None:
            confirm_reason = f"Otorisasi aplikasi untuk kendaraan terdaftar ({match['owner_name']}) dikonfirmasi oleh {username}"
            confirm_note = note.strip() or "Konfirmasi kendaraan terdaftar via modal kamera"
            confirm_msg = "Keputusan otorisasi dicatat — kendaraan terdaftar."
        else:
            guest = vbooking["driver_or_guest_name"] or vbooking["company_or_vendor"] or "Tamu/Vendor"
            confirm_reason = f"Otorisasi aplikasi dari Jadwal / Izin lokal #{vbooking['id']} ({guest}) dikonfirmasi oleh {username}"
            confirm_note = note.strip() or f"Konfirmasi Jadwal / Izin lokal #{vbooking['id']} via modal kamera"
            confirm_msg = "Keputusan otorisasi dicatat — Jadwal / Izin lokal terverifikasi."

        if log_id is not None:
            existing = db.get_gate_log(int(log_id))
            if existing is not None:
                final_snap = existing["snapshot_url"] or saved_snapshot_url
                with db.session() as conn:
                    conn.execute(
                        "UPDATE gate_logs SET decision = ?, matched_vehicle_id = ?, "
                        "snapshot_url = COALESCE(snapshot_url, ?), "
                        "reason = ?, override_by = ?, override_note = ?, "
                        f"override_at = {db.SQL_NOW_WIB} WHERE id = ?",
                        (
                            fusion.AUTO_OPEN,
                            int(match["id"]) if match is not None else None,
                            final_snap,
                            confirm_reason,
                            username,
                            confirm_note,
                            int(log_id),
                        ),
                    )
                if clean_meta:
                    db.update_gate_log_metadata(int(log_id), clean_meta)
                return (
                    True,
                    confirm_msg,
                    {
                        "log_id": int(log_id),
                        "decision": fusion.AUTO_OPEN,
                        "decision_label": DECISION_LABEL[fusion.AUTO_OPEN],
                        "plate_text": norm_plate or existing["plate_text"],
                        "snapshot_url": final_snap,
                        "audit_action": "GATE_CONFIRM_REGISTERED",
                    },
                )
        visit_meta = _infer_visit_metadata(match, vbooking, explicit=clean_meta)
        new_id = db.insert_gate_log(
            session_id=sid,
            decision=fusion.AUTO_OPEN,
            plate_text=norm_plate,
            sticker_code=None,
            fused_score=round(min(1.0, max(0.0, score)), 4),
            matched_vehicle_id=int(match["id"]) if match is not None else None,
            matched_booking_id=None,
            snapshot_url=saved_snapshot_url,
            reason=confirm_reason,
            override_by=username,
            override_note=confirm_note,
            override_at=db.now_wib_str(),
            direction=norm_dir,
            primary_device_id=device_id,
            lane_id=norm_lane,
            assist_used=0,
            **visit_meta,
        )
        return (
            True,
            confirm_msg,
            {
                "log_id": new_id,
                "decision": fusion.AUTO_OPEN,
                "decision_label": DECISION_LABEL[fusion.AUTO_OPEN],
                "plate_text": norm_plate,
                "snapshot_url": saved_snapshot_url,
                "audit_action": "GATE_CONFIRM_REGISTERED",
            },
        )

    # bypass / reject
    final_note = note.strip() or (
        "Bypass manual via modal kamera" if act == "bypass" else "Akses ditolak via modal kamera"
    )
    if log_id is not None:
        existing = db.get_gate_log(int(log_id))
        ok, msg = guard_action(
            int(log_id),
            act,
            username,
            final_note,
            metadata=clean_meta or None,
        )
        if not ok:
            return False, msg, {}
        if existing is not None and not existing["snapshot_url"] and saved_snapshot_url:
            db.update_gate_log_snapshot(int(log_id), saved_snapshot_url)
        dec = fusion.MANUAL_OVERRIDE if act == "bypass" else fusion.REJECTED
        return (
            True,
            msg,
            {
                "log_id": int(log_id),
                "decision": dec,
                "decision_label": DECISION_LABEL[dec],
                "plate_text": norm_plate,
                "snapshot_url": (existing["snapshot_url"] if existing else None) or saved_snapshot_url,
                "audit_action": "MANUAL_OVERRIDE" if act == "bypass" else "REJECTED",
            },
        )

    dec = fusion.MANUAL_OVERRIDE if act == "bypass" else fusion.REJECTED
    visit_meta = _infer_visit_metadata(match, vbooking, explicit=clean_meta)
    new_id = db.insert_gate_log(
        session_id=sid,
        decision=dec,
        plate_text=norm_plate,
        sticker_code=None,
        fused_score=round(min(1.0, max(0.0, score)), 4),
        matched_vehicle_id=int(match["id"]) if match is not None else None,
        matched_booking_id=None,
        snapshot_url=saved_snapshot_url,
        reason=(
            f"Bypass manual oleh {username}: {final_note}"
            if act == "bypass"
            else f"Ditolak oleh {username}: {final_note}"
        ),
        override_by=username,
        override_note=final_note,
        override_at=db.now_wib_str(),
        direction=norm_dir,
        primary_device_id=device_id,
        lane_id=norm_lane,
        assist_used=0,
        **visit_meta,
    )
    return (
        True,
        DECISION_LABEL[dec],
        {
            "log_id": new_id,
            "decision": dec,
            "decision_label": DECISION_LABEL[dec],
            "plate_text": norm_plate,
            "snapshot_url": saved_snapshot_url,
            "audit_action": "MANUAL_OVERRIDE" if act == "bypass" else "REJECTED",
        },
    )


def pending_logs(limit: int = 20) -> list[dict[str, Any]]:
    return [dict(row) for row in db.list_pending_gate_logs(PENDING_DECISIONS, limit=limit)]


def snapshot_path(relative: str) -> Path | None:
    """Resolve path snapshot dengan proteksi path traversal."""
    candidate = (config.SNAPSHOT_DIR / relative).resolve()
    root = config.SNAPSHOT_DIR.resolve()
    if root not in candidate.parents and candidate != root:
        return None
    return candidate if candidate.is_file() else None


def diagnostic_path(relative: str) -> Path | None:
    """Resolve diagnostic image dengan proteksi path traversal."""
    candidate = (config.DIAGNOSTIC_DIR / relative).resolve()
    root = config.DIAGNOSTIC_DIR.resolve()
    try:
        candidate.relative_to(root)
    except ValueError:
        return None
    return candidate if candidate.is_file() else None
