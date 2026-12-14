"""Repository jejak audit operator (audit_logs)."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from .cameras_repo import mask_rtsp_url
from .connection import RTSP_PASSWORD_MASK, now_wib_str, session


def insert_audit_log(
    *,
    actor: str,
    action: str,
    role: str = "",
    target_type: str = "",
    target_id: str | int = "",
    details: dict[str, Any] | None = None,
    ip_address: str = "",
) -> int:
    """Catat aksi operator/admin (login, override, ubah kendaraan/booking/kamera/setting)."""
    safe_details: dict[str, Any] = {}
    for k, v in (details or {}).items():
        if "rtsp" in k.lower() and isinstance(v, str):
            safe_details[k] = mask_rtsp_url(v)
        elif "password" in k.lower():
            safe_details[k] = RTSP_PASSWORD_MASK
        else:
            safe_details[k] = v
    payload = json.dumps(safe_details, ensure_ascii=False, default=str)
    with session() as conn:
        cur = conn.execute(
            "INSERT INTO audit_logs (actor, role, action, target_type, target_id, details_json, ip_address, created_at) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (
                str(actor or "anonymous"),
                str(role or ""),
                str(action),
                str(target_type or ""),
                str(target_id if target_id is not None else ""),
                payload,
                str(ip_address or ""),
                now_wib_str(),
            ),
        )
        return int(cur.lastrowid or 0)


record_audit_log = insert_audit_log


def list_audit_logs(
    *,
    limit: int = 100,
    action: str | None = None,
    actor: str | None = None,
) -> list[sqlite3.Row]:
    sql = "SELECT * FROM audit_logs"
    clauses: list[str] = []
    params: list[Any] = []
    if action:
        clauses.append("action = ?")
        params.append(action.strip().upper())
    if actor:
        clauses.append("actor = ?")
        params.append(actor.strip())
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY id DESC LIMIT ?"
    params.append(max(1, min(int(limit), 500)))
    with session() as conn:
        return conn.execute(sql, params).fetchall()
