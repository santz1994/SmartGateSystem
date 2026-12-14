"""Repository perangkat kamera 4CH (gate_devices) & pengaturan sistem (system_settings)."""

from __future__ import annotations

import json
import sqlite3
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from .. import config
from .connection import CAMERA_ROLE_BADGES, CAMERA_ROLE_LABELS, CAMERA_STATUSES, RTSP_PASSWORD_MASK, SQL_NOW_WIB, session

_settings_cache: dict[str, dict[str, float]] = {}


def settings() -> dict[str, float]:
    """Ambil ambang keputusan. Cache di memori, invalidasi lewat :func:`set_setting`."""
    cached = _settings_cache.get("value")
    if cached is not None:
        return cached
    with session() as conn:
        rows = conn.execute("SELECT key, value FROM system_settings").fetchall()
    merged = dict(config.DEFAULTS)
    for row in rows:
        try:
            merged[row["key"]] = float(row["value"])
        except (TypeError, ValueError):
            continue
    _settings_cache["value"] = merged
    return merged


def set_setting(key: str, value: float | str) -> None:
    with session() as conn:
        conn.execute(
            "INSERT INTO system_settings (key, value) VALUES (?,?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, str(value)),
        )
    _settings_cache.clear()


def raw_setting(key: str, default: str = "") -> str:
    """Ambil nilai setting non-numerik (mis. varian model) apa adanya."""
    with session() as conn:
        row = conn.execute("SELECT value FROM system_settings WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else default


def mask_rtsp_url(url: str | None) -> str:
    """Samarkan password pada URL ``rtsp://user:pass@host/...`` sebelum dikirim ke UI/API."""
    raw = (url or "").strip()
    if not raw:
        return ""
    try:
        parts = urlsplit(raw)
    except ValueError:
        return raw
    if not parts.password:
        return raw
    host = parts.hostname or ""
    if ":" in host and not host.startswith("["):
        host = f"[{host}]"
    port = f":{parts.port}" if parts.port else ""
    user = parts.username or ""
    netloc = f"{user}:{RTSP_PASSWORD_MASK}@{host}{port}"
    return urlunsplit((parts.scheme, netloc, parts.path, parts.query, parts.fragment))


def preserve_masked_rtsp(new_url: str | None, existing_url: str | None) -> str:
    """Pertahankan password RTSP asli bila UI mengirim ulang placeholder masker."""
    cleaned = (new_url or "").strip()
    if not cleaned:
        return ""
    if RTSP_PASSWORD_MASK not in cleaned or not existing_url:
        return cleaned
    try:
        new_parts = urlsplit(cleaned)
        old_parts = urlsplit(existing_url.strip())
    except ValueError:
        return cleaned
    if new_parts.password != RTSP_PASSWORD_MASK or not old_parts.password:
        return cleaned
    host = new_parts.hostname or ""
    if ":" in host and not host.startswith("["):
        host = f"[{host}]"
    port = f":{new_parts.port}" if new_parts.port else ""
    user = new_parts.username or old_parts.username or ""
    netloc = f"{user}:{old_parts.password}@{host}{port}"
    return urlunsplit((new_parts.scheme, netloc, new_parts.path, new_parts.query, new_parts.fragment))


def parse_roi(raw: str | list[float] | tuple[float, ...] | None) -> tuple[float, float, float, float]:
    """Parse ROI [x1, y1, x2, y2] (0..1) dari JSON/list dengan fallback aman."""
    default = tuple(float(v) for v in config.DETECTION_ROI)
    if raw is None or raw == "":
        return default  # type: ignore[return-value]
    try:
        vals = json.loads(raw) if isinstance(raw, str) else list(raw)
        if not isinstance(vals, (list, tuple)) or len(vals) != 4:
            return default  # type: ignore[return-value]
        x1, y1, x2, y2 = (max(0.0, min(1.0, float(v))) for v in vals)
        if x2 - x1 < 0.05 or y2 - y1 < 0.05:
            return default  # type: ignore[return-value]
        return (round(x1, 4), round(y1, 4), round(x2, 4), round(y2, 4))
    except (ValueError, TypeError):
        return default  # type: ignore[return-value]


def serialize_device(row: sqlite3.Row | dict[str, Any], *, mask_credentials: bool = True) -> dict[str, Any]:
    """Konversi baris ``gate_devices`` menjadi dict aman untuk API/template."""
    d = dict(row)
    d["direction"] = str(d.get("direction") or "in").upper()
    d["lane_id"] = d.get("lane_id") or ("LANE_OUT" if d["direction"] == "OUT" else "LANE_IN")
    d["source_type"] = d.get("source_type") or "webcam"
    d["is_active"] = bool(d.get("is_active", 1))
    role = str(d.get("cctv_role") or "gate_vehicle").lower()
    is_plate_cam = role in ("gate", "gate_plate")
    d["cctv_role"] = role
    d["role_label"] = CAMERA_ROLE_LABELS.get(role, "Depan Gerbang — Jenis Kendaraan & Penguat Plat")
    d["role_badge"] = CAMERA_ROLE_BADGES.get(role, "KENDARAAN & PENGUAT")
    d["is_plate_camera"] = is_plate_cam
    d["is_vehicle_booster"] = not is_plate_cam
    raw_obj_det = d.get("object_detection_enabled")
    d["object_detection_enabled"] = (
        bool(raw_obj_det) if raw_obj_det is not None else (not is_plate_cam)
    )
    d["priority"] = int(d.get("priority") or (1 if is_plate_cam else 2))
    d["roi"] = list(parse_roi(d.get("roi_json")))
    d["roi_json"] = json.dumps(d["roi"])
    d["status"] = "DISABLED" if not d["is_active"] else (d.get("status") or "OFFLINE")
    if mask_credentials:
        d["rtsp_url"] = mask_rtsp_url(d.get("rtsp_url"))
        d["sub_rtsp_url"] = mask_rtsp_url(d.get("sub_rtsp_url"))
    return d


def list_devices(active_only: bool = False) -> list[sqlite3.Row]:
    sql = "SELECT * FROM gate_devices"
    if active_only:
        sql += " WHERE is_active = 1"
    sql += (
        " ORDER BY CASE WHEN UPPER(direction) = 'IN' THEN 0 ELSE 1 END, "
        "CASE WHEN cctv_role IN ('gate', 'gate_plate') THEN 0 ELSE 1 END, id"
    )
    with session() as conn:
        return conn.execute(sql).fetchall()


def get_device(device_id: int) -> sqlite3.Row | None:
    with session() as conn:
        return conn.execute("SELECT * FROM gate_devices WHERE id = ?", (device_id,)).fetchone()


def get_device_by_code(code: str) -> sqlite3.Row | None:
    key = (code or "").strip()
    if not key:
        return None
    with session() as conn:
        return conn.execute("SELECT * FROM gate_devices WHERE code = ?", (key,)).fetchone()


def update_device(device_id: int, **fields: Any) -> bool:
    allowed = {
        "name",
        "lane_id",
        "direction",
        "cctv_role",
        "source_type",
        "rtsp_url",
        "sub_rtsp_url",
        "webcam_device_id",
        "roi_json",
        "priority",
        "assist_source_code",
        "status",
        "last_seen_at",
        "object_detection_enabled",
        "is_active",
    }
    clean = {k: v for k, v in fields.items() if k in allowed}
    if not clean:
        return False
    assigns = ", ".join(f"{col} = ?" for col in clean)
    with session() as conn:
        cur = conn.execute(
            f"UPDATE gate_devices SET {assigns} WHERE id = ?",
            [*clean.values(), device_id],
        )
        return cur.rowcount > 0


def touch_device_status(code_or_id: int | str, status: str) -> bool:
    norm_status = str(status or "OFFLINE").upper()
    if norm_status not in CAMERA_STATUSES:
        norm_status = "OFFLINE"
    with session() as conn:
        if isinstance(code_or_id, int):
            cur = conn.execute(
                f"UPDATE gate_devices SET status = ?, last_seen_at = {SQL_NOW_WIB} WHERE id = ?",
                (norm_status, code_or_id),
            )
        else:
            cur = conn.execute(
                f"UPDATE gate_devices SET status = ?, last_seen_at = {SQL_NOW_WIB} WHERE code = ?",
                (norm_status, str(code_or_id)),
            )
        return cur.rowcount > 0
