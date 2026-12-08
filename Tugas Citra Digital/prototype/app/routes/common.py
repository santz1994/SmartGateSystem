"""Helper bersama untuk seluruh Flask Blueprint di ``app/routes/``."""

from __future__ import annotations

import re
import secrets
import sqlite3
from typing import Any

from flask import request, session

from .. import auth, db

_PLATE_INPUT_RE = re.compile(r"^[A-Z0-9 ]+$")


def csrf_token() -> str:
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(16)
    return session["csrf"]


def record_audit(
    action: str,
    target_type: str = "",
    target_id: str | int = "",
    details: dict[str, Any] | None = None,
    *,
    actor: str | None = None,
    role: str | None = None,
) -> None:
    try:
        db.insert_audit_log(
            actor=actor if actor is not None else (auth.current_user() or "anonymous"),
            role=role if role is not None else (auth.current_role() or ""),
            action=action,
            target_type=target_type,
            target_id=target_id,
            details=details,
            ip_address=request.remote_addr or "",
        )
    except sqlite3.Error:
        pass


def validate_plate_input(plate: str) -> str | None:
    if not plate:
        return "Plat nomor wajib diisi."
    if len(plate) > 16 or not _PLATE_INPUT_RE.fullmatch(plate):
        return "Plat nomor maksimal 16 karakter dan hanya boleh berisi huruf, angka, atau spasi."
    return None
