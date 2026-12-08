"""Manajer Multi-Kamera 4 Channel (Hybrid: IP Camera RTSP + USB Webcam WebRTC).

Tanggung jawab modul ini:
- Mengelola hingga 4 worker RTSP ringan dalam 1 proses bersama (tanpa duplikasi model AI).
- Menyimpan ring buffer frame terbaru per kamera (default 6 frame) untuk preview & Cross-Lane Assist.
- Menjalankan *motion gate* ringan pada ROI sub-stream sebelum memicu inferensi berat.
- Menyediakan *hot-reload* saat konfigurasi kamera diubah lewat `/cameras/settings`.
- Menyediakan *Test Stream* aman (validasi skema URL + timeout) sebelum konfigurasi disimpan.
"""

from __future__ import annotations

import base64
import collections
import logging
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Iterator
from urllib.parse import urlsplit

from . import config, db, pipeline

_LOG = logging.getLogger("smartgate.camera")
ALLOWED_STREAM_SCHEMES = {"rtsp", "rtsps", "http", "https"}


def validate_stream_url(url: str) -> tuple[bool, str]:
    """Validasi URL stream untuk mencegah skema lokal/berbahaya (file://, dll.)."""
    raw = (url or "").strip()
    if not raw:
        return False, "URL RTSP tidak boleh kosong."
    try:
        parts = urlsplit(raw)
    except ValueError:
        return False, "Format URL stream tidak valid."
    if parts.scheme.lower() not in ALLOWED_STREAM_SCHEMES:
        return False, "Skema URL wajib rtsp://, rtsps://, http://, atau https://."
    if not parts.hostname:
        return False, "Hostname / IP kamera wajib diisi pada URL stream."
    return True, ""


def detect_motion(
    prev_gray: Any | None,
    frame_bgr: Any,
    roi: tuple[float, float, float, float],
    threshold: float = 12.0,
    min_changed_ratio: float = 0.012,
) -> tuple[bool, Any]:
    """Deteksi gerak ringan pada ROI ter-downscale (320x180) — beban < 2% CPU per kamera."""
    cv2, np = pipeline._cv2(), pipeline._np()
    roi_img, _ = pipeline.detection_roi(frame_bgr, roi)
    small = cv2.resize(roi_img, (320, 180), interpolation=cv2.INTER_AREA)
    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    gray = cv2.GaussianBlur(gray, (5, 5), 0)
    if prev_gray is None or prev_gray.shape != gray.shape:
        return True, gray
    diff = cv2.absdiff(prev_gray, gray)
    changed = float(np.count_nonzero(diff >= threshold)) / float(gray.size)
    return changed >= min_changed_ratio, gray


@dataclass
class _CameraSlotState:
    code: str
    device_id: int
    source_type: str = "webcam"
    rtsp_url: str = ""
    sub_rtsp_url: str = ""
    roi: tuple[float, float, float, float] = field(
        default_factory=lambda: tuple(float(v) for v in config.DETECTION_ROI)  # type: ignore[return-value]
    )
    is_active: bool = True
    status: str = "OFFLINE"
    fps: float = 0.0
    motion_detected: bool = False
    last_frame_ts: float = 0.0
    last_error: str = ""
    frames: collections.deque[tuple[float, Any]] = field(
        default_factory=lambda: collections.deque(maxlen=config.CAMERA_RING_BUFFER_SIZE)
    )
    stop_event: threading.Event = field(default_factory=threading.Event)
    thread: threading.Thread | None = None
    lock: threading.Lock = field(default_factory=threading.Lock)


class CameraManager:
    """Orkestrator 4 slot kamera (Hybrid RTSP server-side + Webcam client-side)."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._slots: dict[str, _CameraSlotState] = {}
        self._motion_gate_enabled: bool = True

    def set_motion_gate_enabled(self, enabled: bool) -> None:
        """Perbarui cache motion gate agar loop RTSP tidak perlu polling DB per frame."""
        with self._lock:
            self._motion_gate_enabled = bool(enabled)

    def _active_stream_url(self, dev: dict[str, Any]) -> str:
        return (dev.get("sub_rtsp_url") or dev.get("rtsp_url") or "").strip()

    def reload(self) -> None:
        """Hot-reload seluruh worker RTSP mengikuti konfigurasi terbaru di ``gate_devices``."""
        rows = db.list_devices()
        motion_gate = bool(db.settings().get("motion_gate_enabled", 1.0) >= 0.5)
        desired: dict[str, dict[str, Any]] = {}
        for row in rows:
            dev = db.serialize_device(row, mask_credentials=False)
            code = str(dev.get("code") or f"cam_{dev['id']}")
            desired[code] = dev

        with self._lock:
            self._motion_gate_enabled = motion_gate
            # Hentikan slot yang hilang dari DB.
            for code in list(self._slots):
                if code not in desired:
                    self._stop_slot_locked(self._slots.pop(code))

            for code, dev in desired.items():
                existing = self._slots.get(code)
                roi = tuple(dev["roi"])
                source_type = dev["source_type"]
                is_active = bool(dev["is_active"])
                rtsp_url = (dev.get("rtsp_url") or "").strip()
                sub_url = (dev.get("sub_rtsp_url") or "").strip()

                needs_restart = (
                    existing is None
                    or existing.source_type != source_type
                    or existing.rtsp_url != rtsp_url
                    or existing.sub_rtsp_url != sub_url
                    or existing.is_active != is_active
                )
                if existing is None:
                    slot = _CameraSlotState(
                        code=code,
                        device_id=int(dev["id"]),
                        source_type=source_type,
                        rtsp_url=rtsp_url,
                        sub_rtsp_url=sub_url,
                        roi=roi,  # type: ignore[arg-type]
                        is_active=is_active,
                        status="DISABLED" if not is_active else ("IDLE" if source_type == "webcam" else "OFFLINE"),
                    )
                    self._slots[code] = slot
                else:
                    slot = existing
                    slot.roi = roi  # type: ignore[assignment]
                    slot.device_id = int(dev["id"])
                    if needs_restart:
                        self._stop_slot_locked(slot)
                        slot.source_type = source_type
                        slot.rtsp_url = rtsp_url
                        slot.sub_rtsp_url = sub_url
                        slot.is_active = is_active
                        slot.last_error = ""
                        slot.status = (
                            "DISABLED"
                            if not is_active
                            else ("IDLE" if source_type == "webcam" else "OFFLINE")
                        )

                if (
                    is_active
                    and source_type == "rtsp"
                    and self._active_stream_url(dev)
                    and (slot.thread is None or not slot.thread.is_alive())
                ):
                    slot.stop_event = threading.Event()
                    slot.thread = threading.Thread(
                        target=self._rtsp_loop,
                        args=(slot,),
                        name=f"rtsp-{code}",
                        daemon=True,
                    )
                    slot.thread.start()

    def _stop_slot_locked(self, slot: _CameraSlotState) -> None:
        slot.stop_event.set()
        if slot.thread and slot.thread.is_alive() and slot.thread is not threading.current_thread():
            slot.thread.join(timeout=1.5)
        slot.thread = None

    def stop_all(self) -> None:
        with self._lock:
            for slot in self._slots.values():
                self._stop_slot_locked(slot)

    def _rtsp_loop(self, slot: _CameraSlotState) -> None:
        """Loop baca RTSP ringan dengan exponential backoff & motion gate."""
        url = slot.sub_rtsp_url or slot.rtsp_url
        ok_url, err_url = validate_stream_url(url)
        if not ok_url:
            with slot.lock:
                slot.status = "OFFLINE"
                slot.last_error = err_url
            _LOG.warning("camera=%s invalid stream url=%s err=%s", slot.code, db.mask_rtsp_url(url), err_url)
            db.touch_device_status(slot.device_id, "OFFLINE")
            return

        cv2 = pipeline._cv2()
        backoff = 1.0
        last_db_touch = 0.0
        last_err_log = 0.0
        prev_gray: Any = None
        frame_count = 0
        fps_window_start = time.monotonic()

        while not slot.stop_event.is_set():
            cap = cv2.VideoCapture(url)
            try:
                cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            except Exception:
                pass

            if not cap.isOpened():
                cap.release()
                with slot.lock:
                    slot.status = "OFFLINE"
                    slot.fps = 0.0
                    slot.last_error = "Gagal terhubung ke stream RTSP."
                now = time.monotonic()
                if now - last_err_log >= 30.0:
                    _LOG.warning("camera=%s offline url=%s backoff=%.1fs", slot.code, db.mask_rtsp_url(url), backoff)
                    last_err_log = now
                if now - last_db_touch >= 10.0:
                    db.touch_device_status(slot.device_id, "OFFLINE")
                    last_db_touch = now
                slot.stop_event.wait(backoff)
                backoff = min(backoff * 2.0, 10.0)
                continue

            backoff = 1.0
            _LOG.info("camera=%s online url=%s", slot.code, db.mask_rtsp_url(url))
            with slot.lock:
                slot.status = "ONLINE"
                slot.last_error = ""
            db.touch_device_status(slot.device_id, "ONLINE")
            last_db_touch = time.monotonic()

            try:
                while not slot.stop_event.is_set():
                    ok, frame = cap.read()
                    if not ok or frame is None:
                        with slot.lock:
                            slot.status = "DEGRADED"
                            slot.last_error = "Stream RTSP terputus, menyambung ulang..."
                        break
                    now = time.monotonic()
                    motion_enabled = self._motion_gate_enabled
                    if motion_enabled:
                        motion, prev_gray = detect_motion(prev_gray, frame, slot.roi)
                    else:
                        motion = True

                    frame_count += 1
                    elapsed = now - fps_window_start
                    fps = slot.fps
                    if elapsed >= 2.0:
                        fps = round(frame_count / elapsed, 1)
                        frame_count = 0
                        fps_window_start = now

                    with slot.lock:
                        slot.frames.append((now, frame))
                        slot.last_frame_ts = now
                        slot.motion_detected = motion
                        slot.fps = fps
                        slot.status = "ONLINE"
                        slot.last_error = ""

                    if now - last_db_touch >= 15.0:
                        db.touch_device_status(slot.device_id, "ONLINE")
                        last_db_touch = now

                    # Adaptive sleep: idle ~2 FPS, motion ~5 FPS agar hemat CPU.
                    slot.stop_event.wait(0.20 if motion else 0.50)
            finally:
                cap.release()

    def inject_frame(self, code: str, frame: Any, ts: float | None = None) -> None:
        """Simpan frame dari webcam/upload ke ring buffer kamera (dipakai untuk Cross-Lane Assist)."""
        if not code or frame is None:
            return
        now = ts if ts is not None else time.monotonic()
        with self._lock:
            slot = self._slots.get(code)
            if slot is None:
                dev = db.get_device_by_code(code)
                if dev is None:
                    return
                sdev = db.serialize_device(dev, mask_credentials=False)
                slot = _CameraSlotState(
                    code=code,
                    device_id=int(sdev["id"]),
                    source_type=sdev["source_type"],
                    roi=tuple(sdev["roi"]),  # type: ignore[arg-type]
                    is_active=bool(sdev["is_active"]),
                )
                self._slots[code] = slot
        with slot.lock:
            slot.frames.append((now, frame))
            slot.last_frame_ts = now
            slot.status = "ONLINE"
            slot.motion_detected = True

    def get_latest_frame(self, code_or_id: str | int) -> tuple[float, Any] | None:
        slot = self._resolve_slot(code_or_id)
        if slot is None:
            return None
        with slot.lock:
            if not slot.frames:
                return None
            return slot.frames[-1]

    def get_recent_frames(
        self, code: str, *, max_age_seconds: float = 5.0, limit: int = 2
    ) -> list[tuple[float, Any]]:
        """Ambil 1..limit frame terbaru dalam jendela waktu untuk Controlled Cross-Lane Assist."""
        slot = self._resolve_slot(code)
        if slot is None:
            return []
        cutoff = time.monotonic() - max_age_seconds
        with slot.lock:
            recent = [(ts, frm) for ts, frm in slot.frames if ts >= cutoff]
        return recent[-limit:]

    def _resolve_slot(self, code_or_id: str | int) -> _CameraSlotState | None:
        key = str(code_or_id).strip()
        with self._lock:
            if key in self._slots:
                return self._slots[key]
            if key.isdigit():
                target_id = int(key)
                for slot in self._slots.values():
                    if slot.device_id == target_id:
                        return slot
        return None

    def statuses(self) -> list[dict[str, Any]]:
        """Daftar 4 kamera terurut beserta live state & URL RTSP tersamar."""
        rows = db.list_devices()
        out: list[dict[str, Any]] = []
        now = time.monotonic()
        with self._lock:
            for row in rows:
                item = db.serialize_device(row, mask_credentials=True)
                code = str(item.get("code") or f"cam_{item['id']}")
                slot = self._slots.get(code)
                if not item["is_active"]:
                    item["live_status"] = "DISABLED"
                    item["fps"] = 0.0
                    item["has_frame"] = False
                    item["motion_detected"] = False
                    item["last_error"] = ""
                elif slot is not None:
                    with slot.lock:
                        has_frame = bool(slot.frames)
                        stale = has_frame and (now - slot.last_frame_ts > 15.0)
                        live_status = slot.status
                        if item["source_type"] == "webcam" and has_frame and not stale:
                            live_status = "ONLINE"
                        elif item["source_type"] == "webcam" and not has_frame:
                            live_status = "READY"
                        item["live_status"] = live_status
                        item["fps"] = slot.fps
                        item["has_frame"] = has_frame
                        item["motion_detected"] = slot.motion_detected
                        item["last_error"] = slot.last_error
                else:
                    item["live_status"] = "READY" if item["source_type"] == "webcam" else "OFFLINE"
                    item["fps"] = 0.0
                    item["has_frame"] = False
                    item["motion_detected"] = False
                    item["last_error"] = ""
                out.append(item)
        return out

    def test_stream(self, rtsp_url: str, timeout_seconds: float = 4.0) -> tuple[bool, str, str | None]:
        """Uji koneksi stream RTSP one-shot dan kembalikan 1 frame uji sebagai data URL JPEG."""
        ok_url, err_url = validate_stream_url(rtsp_url)
        if not ok_url:
            return False, err_url, None

        result: dict[str, Any] = {"ok": False, "message": "Timeout saat membuka stream RTSP.", "data_url": None}
        done = threading.Event()

        def _probe() -> None:
            cv2 = pipeline._cv2()
            cap = cv2.VideoCapture(rtsp_url)
            try:
                if not cap.isOpened():
                    result["message"] = "Tidak dapat terhubung ke stream kamera (cek IP, port, atau kredensial)."
                    return
                ok, frame = cap.read()
                if not ok or frame is None:
                    result["message"] = "Koneksi terbuka tetapi kamera tidak mengirim frame."
                    return
                h, w = frame.shape[:2]
                if w > 640:
                    scale = 640.0 / float(w)
                    frame = cv2.resize(frame, (640, max(1, int(h * scale))), interpolation=cv2.INTER_AREA)
                enc_ok, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
                if not enc_ok:
                    result["message"] = "Gagal mengodekan frame uji JPEG."
                    return
                b64 = base64.b64encode(buf.tobytes()).decode("ascii")
                result["ok"] = True
                result["message"] = f"Koneksi berhasil ({w}×{h})."
                result["data_url"] = f"data:image/jpeg;base64,{b64}"
            except Exception as exc:
                result["message"] = f"Gagal menguji stream: {exc}"
            finally:
                cap.release()
                done.set()

        t = threading.Thread(target=_probe, daemon=True)
        t.start()
        done.wait(timeout=timeout_seconds)
        return bool(result["ok"]), str(result["message"]), result["data_url"]

    def mjpeg_generator(self, code_or_id: str | int, interval: float = 0.25) -> Iterator[bytes]:
        """Generator MJPEG ringan (~4 FPS) dari ring buffer untuk live preview RTSP di UI."""
        cv2 = pipeline._cv2()
        while True:
            slot = self._resolve_slot(code_or_id)
            if (
                slot is None
                or not slot.is_active
                or slot.source_type != "rtsp"
                or slot.stop_event.is_set()
            ):
                break
            latest = self.get_latest_frame(code_or_id)
            if latest is None:
                if slot.stop_event.wait(0.4):
                    break
                continue
            _, frame = latest
            h, w = frame.shape[:2]
            if w > 640:
                scale = 640.0 / float(w)
                frame = cv2.resize(frame, (640, max(1, int(h * scale))), interpolation=cv2.INTER_AREA)
            ok, buf = cv2.imencode(".jpg", frame, [int(cv2.IMWRITE_JPEG_QUALITY), 75])
            if ok:
                payload = buf.tobytes()
                yield (
                    b"--frame\r\n"
                    b"Content-Type: image/jpeg\r\n\r\n" + payload + b"\r\n"
                )
            if slot.stop_event.wait(interval):
                break


manager = CameraManager()
