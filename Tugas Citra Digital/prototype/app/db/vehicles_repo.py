"""Repository master kendaraan (master_vehicles) & jadwal/izin (vehicle_bookings, car_bookings)."""

from __future__ import annotations

import re
import sqlite3
from typing import Any

from .connection import BOOKING_STATUSES, _insert_row, session

# Kunci pencocokan nomor plat: kebal huruf besar-kecil dan SEMUA jenis spasi
# (spasi, tab, baris baru) sehingga "B 1234 XYZ" == "B1234XYZ".
_PLATE_KEY_EXPR = (
    "REPLACE(REPLACE(REPLACE(REPLACE(UPPER({col}), ' ', ''), "
    "char(9), ''), char(10), ''), char(13), '')"
)


def normalize_plate_key(plate_number: str | None) -> str:
    """Kunci pencocokan plat: buang semua whitespace lalu hurufkan kapital."""
    return re.sub(r"\s+", "", plate_number or "").upper()


def _plate_key_sql(column: str = "plate_number") -> str:
    return _PLATE_KEY_EXPR.format(col=column)


def find_vehicle(plate_text: str | None, sticker_code: str | None) -> sqlite3.Row | None:
    """Cocokkan plat ATAU stiker ke master_vehicles yang aktif & belum kedaluwarsa."""
    clauses, params = [], []
    if plate_text:
        clauses.append(f"{_plate_key_sql()} = ?")
        params.append(normalize_plate_key(plate_text))
    if sticker_code:
        clauses.append("sticker_code = ?")
        params.append(sticker_code)
    if not clauses:
        return None
    sql = (
        "SELECT * FROM master_vehicles WHERE is_active = 1 "
        "AND (valid_until IS NULL OR valid_until >= datetime('now', 'localtime')) "
        f"AND ({' OR '.join(clauses)}) LIMIT 1"
    )
    with session() as conn:
        return conn.execute(sql, params).fetchone()


def active_booking(plate_number: str) -> sqlite3.Row | None:
    plate_key = normalize_plate_key(plate_number)
    with session() as conn:
        return conn.execute(
            f"SELECT * FROM car_bookings WHERE {_plate_key_sql()} = ? AND status = 'active' "
            "AND valid_from <= datetime('now', 'localtime') AND valid_to >= datetime('now', 'localtime') "
            "ORDER BY valid_to DESC LIMIT 1",
            (plate_key,),
        ).fetchone()


def active_vehicle_booking(plate_number: str) -> sqlite3.Row | None:
    """Cari jadwal aktif di ``vehicle_bookings`` untuk nomor plat tertentu.

    Pencocokan kebal spasi / huruf besar-kecil: input ``POST /bookings/save``
    (``B 1234 XYZ``) dan hasil OCR (``B1234XYZ``) dianggap sama.
    """
    plate_key = normalize_plate_key(plate_number)
    with session() as conn:
        return conn.execute(
            "SELECT * FROM vehicle_bookings "
            f"WHERE {_plate_key_sql()} = ? AND status = 'ACTIVE' "
            "AND valid_from <= datetime('now', 'localtime') AND valid_until >= datetime('now', 'localtime') "
            "ORDER BY valid_until DESC, id DESC LIMIT 1",
            (plate_key,),
        ).fetchone()


def list_vehicle_bookings(
    status: str | None = None,
    *,
    q: str | None = None,
    limit: int = 100,
) -> list[sqlite3.Row]:
    effective_status = (
        "CASE WHEN status = 'ACTIVE' AND valid_until < datetime('now', 'localtime') "
        "THEN 'EXPIRED' ELSE status END"
    )
    sql = (
        "SELECT id, plate_number, visit_category, driver_or_guest_name, company_or_vendor, "
        "visit_purpose_or_host, bc_doc_type, bc_doc_number, valid_from, valid_until, "
        f"{effective_status} AS status, created_by, created_at "
        "FROM vehicle_bookings"
    )
    clauses: list[str] = []
    params: list[Any] = []
    if status and status in BOOKING_STATUSES:
        if status == "ACTIVE":
            clauses.append("status = 'ACTIVE' AND valid_until >= datetime('now', 'localtime')")
        elif status == "EXPIRED":
            clauses.append("(status = 'EXPIRED' OR (status = 'ACTIVE' AND valid_until < datetime('now', 'localtime')))")
        else:
            clauses.append("status = ?")
            params.append(status)
    if q and q.strip():
        needle = f"%{q.strip()}%"
        compact = f"%{normalize_plate_key(q)}%"
        clauses.append(
            f"(plate_number LIKE ? OR {_plate_key_sql()} LIKE ? "
            "OR driver_or_guest_name LIKE ? OR company_or_vendor LIKE ? "
            "OR visit_purpose_or_host LIKE ? OR bc_doc_number LIKE ?)"
        )
        params.extend([needle, compact, needle, needle, needle, needle])
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY id DESC LIMIT ?"
    params.append(limit)
    with session() as conn:
        return conn.execute(sql, params).fetchall()


def get_vehicle_booking(booking_id: int) -> sqlite3.Row | None:
    with session() as conn:
        return conn.execute("SELECT * FROM vehicle_bookings WHERE id = ?", (booking_id,)).fetchone()


def insert_vehicle_booking(**fields: Any) -> int:
    with session() as conn:
        return _insert_row(conn, "vehicle_bookings", fields)


def update_vehicle_booking(booking_id: int, **fields: Any) -> bool:
    allowed = {
        "plate_number",
        "visit_category",
        "driver_or_guest_name",
        "company_or_vendor",
        "visit_purpose_or_host",
        "bc_doc_type",
        "bc_doc_number",
        "valid_from",
        "valid_until",
        "status",
    }
    clean = {k: v for k, v in fields.items() if k in allowed}
    if not clean:
        return False
    assigns = ", ".join(f"{col} = ?" for col in clean)
    with session() as conn:
        cur = conn.execute(f"UPDATE vehicle_bookings SET {assigns} WHERE id = ?", [*clean.values(), booking_id])
        return cur.rowcount > 0


def update_vehicle_booking_status(booking_id: int, status: str) -> bool:
    if status not in BOOKING_STATUSES:
        return False
    with session() as conn:
        cur = conn.execute("UPDATE vehicle_bookings SET status = ? WHERE id = ?", (status, booking_id))
        return cur.rowcount > 0


def list_vehicles(*, q: str | None = None, status: str | None = None) -> list[sqlite3.Row]:
    sql = "SELECT * FROM master_vehicles"
    clauses: list[str] = []
    params: list[Any] = []
    if status == "active":
        clauses.append("is_active = 1")
    elif status == "inactive":
        clauses.append("is_active = 0")
    if q and q.strip():
        needle = f"%{q.strip()}%"
        compact = f"%{normalize_plate_key(q)}%"
        clauses.append(
            f"(plate_number LIKE ? OR {_plate_key_sql()} LIKE ? "
            "OR owner_name LIKE ? OR COALESCE(sticker_code, '') LIKE ?)"
        )
        params.extend([needle, compact, needle, needle])
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY is_active DESC, id"
    with session() as conn:
        return conn.execute(sql, params).fetchall()


def get_vehicle(vehicle_id: int) -> sqlite3.Row | None:
    with session() as conn:
        return conn.execute("SELECT * FROM master_vehicles WHERE id = ?", (vehicle_id,)).fetchone()


def insert_vehicle(**fields: Any) -> int:
    with session() as conn:
        return _insert_row(conn, "master_vehicles", fields)


def update_vehicle(vehicle_id: int, **fields: Any) -> bool:
    assigns = ", ".join(f"{col} = ?" for col in fields)
    with session() as conn:
        cur = conn.execute(
            f"UPDATE master_vehicles SET {assigns} WHERE id = ?", [*fields.values(), vehicle_id]
        )
        return cur.rowcount > 0


def delete_vehicle(vehicle_id: int) -> bool:
    """Hard delete. SQLite menolak bila kendaraan sudah tercatat di gate_logs (FK)."""
    with session() as conn:
        cur = conn.execute("DELETE FROM master_vehicles WHERE id = ?", (vehicle_id,))
        return cur.rowcount > 0
