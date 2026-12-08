"""Repository master kendaraan (master_vehicles) & jadwal/izin (vehicle_bookings, car_bookings)."""

from __future__ import annotations

import sqlite3
from typing import Any

from .connection import BOOKING_STATUSES, _insert_row, session


def find_vehicle(plate_text: str | None, sticker_code: str | None) -> sqlite3.Row | None:
    """Cocokkan plat ATAU stiker ke master_vehicles yang aktif & belum kedaluwarsa."""
    clauses, params = [], []
    if plate_text:
        clauses.append("REPLACE(UPPER(plate_number), ' ', '') = ?")
        params.append(plate_text.replace(" ", "").upper())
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
    plate_key = plate_number.replace(" ", "").upper()
    with session() as conn:
        return conn.execute(
            "SELECT * FROM car_bookings WHERE REPLACE(UPPER(plate_number), ' ', '') = ? AND status = 'active' "
            "AND valid_from <= datetime('now', 'localtime') AND valid_to >= datetime('now', 'localtime') "
            "ORDER BY valid_to DESC LIMIT 1",
            (plate_key,),
        ).fetchone()


def active_vehicle_booking(plate_number: str) -> sqlite3.Row | None:
    """Cari jadwal aktif di ``vehicle_bookings`` untuk nomor plat tertentu."""
    plate_key = plate_number.replace(" ", "").upper()
    with session() as conn:
        return conn.execute(
            "SELECT * FROM vehicle_bookings "
            "WHERE REPLACE(UPPER(plate_number), ' ', '') = ? AND status = 'ACTIVE' "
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
        compact = f"%{q.strip().replace(' ', '')}%"
        clauses.append(
            "(plate_number LIKE ? OR REPLACE(plate_number, ' ', '') LIKE ? "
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
        compact = f"%{q.strip().replace(' ', '')}%"
        clauses.append(
            "(plate_number LIKE ? OR REPLACE(plate_number, ' ', '') LIKE ? "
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
