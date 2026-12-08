"""Koneksi SQLite, konstanta domain, dan helper transaksi bersama."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime
from typing import Any, Iterator

from .. import config

ROLE_CHOICES = ("admin", "satpam", "hrga", "beacukai")
DIRECTIONS = ("IN", "OUT")
VISIT_CATEGORIES = ("COMPANY_CAR", "EMPLOYEE", "CARGO_LOGISTIC", "GUEST")
BC_DOC_TYPES = ("NONE", "BC 2.3", "BC 2.5", "BC 2.7", "BC 4.0", "BC 4.1", "SURAT_JALAN")
BOOKING_STATUSES = ("ACTIVE", "USED", "EXPIRED", "CANCELLED")
CAMERA_SOURCE_TYPES = ("rtsp", "webcam", "manual")
CAMERA_ROLES = ("approach", "gate")
CAMERA_LANES = ("LANE_IN", "LANE_OUT")
CAMERA_STATUSES = ("ONLINE", "OFFLINE", "DEGRADED", "DISABLED")
RTSP_PASSWORD_MASK = "********"

VISIT_CATEGORY_LABELS = {
    "COMPANY_CAR": "Mobil Perusahaan",
    "EMPLOYEE": "Karyawan",
    "CARGO_LOGISTIC": "Kargo / Logistik",
    "GUEST": "Tamu / Vendor",
}

_ALLOWED_LOG_METADATA: tuple[str, ...] = (
    "direction",
    "visit_category",
    "driver_or_guest_name",
    "company_or_vendor",
    "visit_purpose_or_host",
    "bc_doc_type",
    "bc_doc_number",
    "seal_number",
)


def connect() -> sqlite3.Connection:
    config.ensure_dirs()
    conn = sqlite3.connect(config.DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode = WAL")
    conn.execute("PRAGMA busy_timeout = 5000")
    conn.execute("PRAGMA synchronous = NORMAL")
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def session() -> Iterator[sqlite3.Connection]:
    conn = connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _insert_row(conn: sqlite3.Connection, table: str, fields: dict[str, Any]) -> int:
    cols = ", ".join(fields)
    marks = ", ".join("?" * len(fields))
    cur = conn.execute(f"INSERT INTO {table} ({cols}) VALUES ({marks})", list(fields.values()))
    return int(cur.lastrowid or 0)


def _parse_ts(value: str | None) -> datetime | None:
    if not value:
        return None
    raw = value.strip().replace("T", " ")
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d %H:%M"):
        try:
            return datetime.strptime(raw, fmt)
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None
