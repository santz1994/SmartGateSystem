"""Repository log gerbang (gate_logs), detection_events, pairing IN/OUT & ringkasan laporan."""

from __future__ import annotations

import sqlite3
from datetime import datetime
from typing import Any

from .. import config
from .connection import (
    _ALLOWED_LOG_METADATA,
    BC_DOC_TYPES,
    DIRECTIONS,
    SQL_NOW_WIB,
    SQL_TODAY_WIB,
    VISIT_CATEGORIES,
    _insert_row,
    _parse_ts,
    now_wib,
    now_wib_str,
    session,
)


def insert_detection_event(**fields: Any) -> int:
    fields.setdefault("created_at", now_wib_str())
    with session() as conn:
        return _insert_row(conn, "detection_events", fields)


def list_detection_events(session_id: str) -> list[sqlite3.Row]:
    with session() as conn:
        return conn.execute(
            "SELECT * FROM detection_events WHERE session_id = ? ORDER BY id", (session_id,)
        ).fetchall()


def format_dwell(minutes: int | None) -> str:
    """Format durasi kunjungan dalam menit menjadi teks terbaca (mis. '2 jam 15 menit')."""
    if minutes is None:
        return "—"
    mins = max(0, int(minutes))
    hours, rem = divmod(mins, 60)
    if hours and rem:
        return f"{hours} jam {rem} menit"
    if hours:
        return f"{hours} jam"
    return f"{rem} menit"


def _pair_exit_in_tx(
    conn: sqlite3.Connection,
    out_log_id: int,
    plate_text: str | None,
    out_created_at: str | None = None,
) -> tuple[int | None, int | None]:
    """Hubungkan log ``OUT`` dengan log ``IN`` terbaru yang belum berpasangan."""
    if not plate_text:
        return None, None
    plate_key = plate_text.replace(" ", "").upper()
    if not plate_key:
        return None, None
    in_row = conn.execute(
        "SELECT id, created_at FROM gate_logs "
        "WHERE direction = 'IN' AND paired_log_id IS NULL AND id <> ? "
        "AND REPLACE(UPPER(COALESCE(plate_text, '')), ' ', '') = ? "
        "ORDER BY created_at DESC, id DESC LIMIT 1",
        (out_log_id, plate_key),
    ).fetchone()
    if in_row is None:
        return None, None

    if out_created_at is None:
        out_row = conn.execute("SELECT created_at FROM gate_logs WHERE id = ?", (out_log_id,)).fetchone()
        out_created_at = out_row["created_at"] if out_row else None

    dt_in = _parse_ts(in_row["created_at"])
    dt_out = _parse_ts(out_created_at)
    dwell: int | None = None
    if dt_in is not None and dt_out is not None:
        delta_seconds = (dt_out - dt_in).total_seconds()
        if delta_seconds < 0 or delta_seconds > config.MAX_PAIR_DWELL_HOURS * 3600:
            return None, None
        dwell = max(0, int(round(delta_seconds / 60.0)))

    conn.execute(
        "UPDATE gate_logs SET paired_log_id = ?, dwell_minutes = ? WHERE id = ?",
        (int(in_row["id"]), dwell, out_log_id),
    )
    conn.execute(
        "UPDATE gate_logs SET paired_log_id = ?, dwell_minutes = ? WHERE id = ?",
        (out_log_id, dwell, int(in_row["id"])),
    )
    return int(in_row["id"]), dwell


def pair_exit_log(out_log_id: int) -> tuple[int | None, int | None]:
    """Wrapper publik untuk memasangkan log ``OUT`` dengan log ``IN`` terbuka."""
    with session() as conn:
        row = conn.execute(
            "SELECT id, direction, plate_text, paired_log_id, created_at FROM gate_logs WHERE id = ?",
            (out_log_id,),
        ).fetchone()
        if row is None or row["direction"] != "OUT" or row["paired_log_id"] is not None:
            return None, None
        return _pair_exit_in_tx(conn, int(row["id"]), row["plate_text"], row["created_at"])


def _maybe_pair_after_update(conn: sqlite3.Connection, log_id: int) -> None:
    row = conn.execute(
        "SELECT direction, plate_text, paired_log_id, created_at FROM gate_logs WHERE id = ?",
        (log_id,),
    ).fetchone()
    if row and row["direction"] == "OUT" and row["plate_text"] and row["paired_log_id"] is None:
        _pair_exit_in_tx(conn, log_id, row["plate_text"], row["created_at"])


def insert_gate_log(**fields: Any) -> int:
    fields.setdefault("created_at", now_wib_str())
    with session() as conn:
        log_id = _insert_row(conn, "gate_logs", fields)
        if fields.get("direction") == "OUT" and fields.get("plate_text") and not fields.get("paired_log_id"):
            _pair_exit_in_tx(conn, log_id, str(fields["plate_text"]), fields.get("created_at"))
        return log_id


def get_gate_log(log_id: int) -> sqlite3.Row | None:
    with session() as conn:
        return conn.execute("SELECT * FROM gate_logs WHERE id = ?", (log_id,)).fetchone()


def list_inside_vehicles(
    *,
    visit_category: str | None = None,
    limit: int = 100,
) -> list[dict[str, Any]]:
    """Daftar kendaraan yang sedang berada di dalam area (IN belum berpasangan OUT, bukan REJECTED)."""
    sql = "SELECT * FROM gate_logs WHERE direction = 'IN' AND paired_log_id IS NULL AND decision <> 'REJECTED'"
    params: list[Any] = []
    if visit_category and visit_category in VISIT_CATEGORIES:
        sql += " AND visit_category = ?"
        params.append(visit_category)
    sql += " ORDER BY created_at DESC, id DESC LIMIT ?"
    params.append(limit)
    with session() as conn:
        rows = conn.execute(sql, params).fetchall()
    now_local = now_wib().replace(tzinfo=None)
    out: list[dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        elapsed: int | None = None
        try:
            entered = datetime.strptime(str(item["created_at"])[:19], "%Y-%m-%d %H:%M:%S")
            elapsed = max(0, int((now_local - entered).total_seconds() // 60))
        except ValueError:
            elapsed = None
        item["elapsed_minutes"] = elapsed
        out.append(item)
    return out


def _build_gate_log_where(
    decision: str | None = None,
    *,
    q: str | None = None,
    direction: str | None = None,
    visit_category: str | None = None,
    status: str | None = None,
    bc_doc_type: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    alias: str = "",
) -> tuple[str, list[Any]]:
    p = f"{alias}." if alias else ""
    clauses: list[str] = []
    params: list[Any] = []

    if status == "UNCLOSED_IN":
        clauses.append(f"{p}direction = 'IN' AND {p}paired_log_id IS NULL AND {p}decision <> 'REJECTED'")
    elif status and not decision:
        decision = status

    if decision:
        clauses.append(f"{p}decision = ?")
        params.append(decision)
    if direction and direction.upper() in DIRECTIONS:
        clauses.append(f"{p}direction = ?")
        params.append(direction.upper())
    if visit_category and visit_category in VISIT_CATEGORIES:
        clauses.append(f"{p}visit_category = ?")
        params.append(visit_category)
    if bc_doc_type and bc_doc_type in BC_DOC_TYPES:
        clauses.append(f"{p}bc_doc_type = ?")
        params.append(bc_doc_type)
    if date_from:
        clauses.append(f"date({p}created_at) >= date(?)")
        params.append(date_from)
    if date_to:
        clauses.append(f"date({p}created_at) <= date(?)")
        params.append(date_to)
    if q and q.strip():
        needle = f"%{q.strip()}%"
        clauses.append(
            f"(COALESCE({p}plate_text, '') LIKE ? OR REPLACE(COALESCE({p}plate_text, ''), ' ', '') LIKE ? "
            f"OR COALESCE({p}driver_or_guest_name, '') LIKE ? OR COALESCE({p}company_or_vendor, '') LIKE ? "
            f"OR COALESCE({p}visit_purpose_or_host, '') LIKE ? OR COALESCE({p}bc_doc_number, '') LIKE ? "
            f"OR COALESCE({p}seal_number, '') LIKE ?)"
        )
        compact = f"%{q.strip().replace(' ', '')}%"
        params.extend([needle, compact, needle, needle, needle, needle, needle])

    where_sql = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    return where_sql, params


def list_gate_logs(
    limit: int = 50,
    decision: str | None = None,
    *,
    offset: int = 0,
    q: str | None = None,
    direction: str | None = None,
    visit_category: str | None = None,
    status: str | None = None,
    bc_doc_type: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
) -> list[sqlite3.Row]:
    where_sql, params = _build_gate_log_where(
        decision=decision,
        q=q,
        direction=direction,
        visit_category=visit_category,
        status=status,
        bc_doc_type=bc_doc_type,
        date_from=date_from,
        date_to=date_to,
        alias="g",
    )
    sql = (
        "SELECT g.*, "
        "p.created_at AS paired_created_at, "
        "p.direction AS paired_direction, "
        "p.snapshot_url AS paired_snapshot_url, "
        "p.driver_or_guest_name AS paired_driver, "
        "p.company_or_vendor AS paired_vendor, "
        "p.visit_purpose_or_host AS paired_purpose, "
        "p.bc_doc_type AS paired_bc_doc_type, "
        "p.bc_doc_number AS paired_bc_doc_number, "
        "p.seal_number AS paired_seal_number "
        "FROM gate_logs g "
        "LEFT JOIN gate_logs p ON p.id = g.paired_log_id"
        f"{where_sql} ORDER BY g.id DESC LIMIT ? OFFSET ?"
    )
    params.extend([max(1, int(limit)), max(0, int(offset))])
    with session() as conn:
        return conn.execute(sql, params).fetchall()


def count_gate_logs(
    decision: str | None = None,
    *,
    q: str | None = None,
    direction: str | None = None,
    visit_category: str | None = None,
    status: str | None = None,
    bc_doc_type: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
) -> int:
    where_sql, params = _build_gate_log_where(
        decision=decision,
        q=q,
        direction=direction,
        visit_category=visit_category,
        status=status,
        bc_doc_type=bc_doc_type,
        date_from=date_from,
        date_to=date_to,
    )
    with session() as conn:
        row = conn.execute(f"SELECT COUNT(*) FROM gate_logs{where_sql}", params).fetchone()
    return int(row[0]) if row else 0


def summarize_gate_logs(
    decision: str | None = None,
    *,
    q: str | None = None,
    direction: str | None = None,
    visit_category: str | None = None,
    status: str | None = None,
    bc_doc_type: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
) -> dict[str, Any]:
    """Agregasi satu-pass ringkasan laporan /logs mengikuti filter aktif."""
    where_sql, params = _build_gate_log_where(
        decision=decision,
        q=q,
        direction=direction,
        visit_category=visit_category,
        status=status,
        bc_doc_type=bc_doc_type,
        date_from=date_from,
        date_to=date_to,
    )
    sql = (
        "SELECT COUNT(*) AS total, "
        "COALESCE(SUM(CASE WHEN direction = 'IN' THEN 1 ELSE 0 END), 0) AS total_in, "
        "COALESCE(SUM(CASE WHEN direction = 'OUT' THEN 1 ELSE 0 END), 0) AS total_out, "
        "COALESCE(SUM(CASE WHEN direction = 'IN' AND paired_log_id IS NULL AND decision <> 'REJECTED' THEN 1 ELSE 0 END), 0) AS unclosed_in, "
        "COALESCE(SUM(CASE WHEN visit_category = 'CARGO_LOGISTIC' OR (bc_doc_type IS NOT NULL AND bc_doc_type <> 'NONE') OR TRIM(COALESCE(bc_doc_number, '')) <> '' THEN 1 ELSE 0 END), 0) AS cargo_bc, "
        "AVG(CASE WHEN dwell_minutes IS NOT NULL THEN dwell_minutes END) AS avg_dwell "
        f"FROM gate_logs{where_sql}"
    )
    with session() as conn:
        row = conn.execute(sql, params).fetchone()
    avg_raw = row["avg_dwell"] if row is not None else None
    return {
        "total": int(row["total"]) if row is not None else 0,
        "total_in": int(row["total_in"]) if row is not None else 0,
        "total_out": int(row["total_out"]) if row is not None else 0,
        "unclosed_in": int(row["unclosed_in"]) if row is not None else 0,
        "cargo_bc": int(row["cargo_bc"]) if row is not None else 0,
        "avg_dwell_minutes": int(round(float(avg_raw))) if avg_raw is not None else None,
    }


def list_pending_gate_logs(decisions: tuple[str, ...], limit: int = 20) -> list[sqlite3.Row]:
    """Ambil log pending dalam 1 query SQLite (menggantikan multi-query per decision)."""
    if not decisions:
        return []
    marks = ", ".join("?" * len(decisions))
    with session() as conn:
        return conn.execute(
            f"SELECT * FROM gate_logs WHERE decision IN ({marks}) ORDER BY id DESC LIMIT ?",
            [*decisions, max(1, int(limit))],
        ).fetchall()


def stats() -> dict[str, int]:
    with session() as conn:
        rows = conn.execute("SELECT decision, COUNT(*) AS n FROM gate_logs GROUP BY decision").fetchall()
        agg = conn.execute(
            "SELECT COUNT(*) AS total, "
            "COALESCE(SUM(CASE WHEN direction = 'IN' AND paired_log_id IS NULL AND decision <> 'REJECTED' THEN 1 ELSE 0 END), 0) AS unclosed_in, "
            "COALESCE(SUM(CASE WHEN direction = 'IN' AND paired_log_id IS NULL AND decision <> 'REJECTED' AND visit_category = 'CARGO_LOGISTIC' THEN 1 ELSE 0 END), 0) AS unclosed_cargo_in, "
            f"COALESCE(SUM(CASE WHEN visit_category = 'CARGO_LOGISTIC' AND date(created_at) = {SQL_TODAY_WIB} THEN 1 ELSE 0 END), 0) AS cargo_today, "
            "COALESCE(SUM(CASE WHEN visit_category IN ('GUEST', 'COMPANY_CAR') AND direction = 'IN' AND paired_log_id IS NULL AND decision <> 'REJECTED' THEN 1 ELSE 0 END), 0) AS active_guest_company "
            "FROM gate_logs"
        ).fetchone()
        vehicles = conn.execute("SELECT COUNT(*) FROM master_vehicles WHERE is_active = 1").fetchone()[0]
        active_bookings = conn.execute(
            "SELECT COUNT(*) FROM vehicle_bookings WHERE status = 'ACTIVE' "
            f"AND valid_from <= {SQL_NOW_WIB} AND valid_until >= {SQL_NOW_WIB}"
        ).fetchone()[0]
    out = {row["decision"]: row["n"] for row in rows}
    out["TOTAL"] = int(agg["total"])
    out["VEHICLES"] = int(vehicles)
    out["UNCLOSED_IN"] = int(agg["unclosed_in"])
    out["UNCLOSED_CARGO_IN"] = int(agg["unclosed_cargo_in"])
    out["CARGO_TODAY"] = int(agg["cargo_today"])
    out["ACTIVE_GUEST_COMPANY"] = int(agg["active_guest_company"])
    out["ACTIVE_BOOKINGS"] = int(active_bookings)
    return out


def resolve_override(
    log_id: int,
    decision: str,
    username: str,
    note: str,
    metadata: dict[str, Any] | None = None,
) -> bool:
    """Catat tindakan satpam (bypass / tolak) beserta metadata operasional opsional."""
    meta = metadata or {}
    extra_cols = [f"{k} = ?" for k in _ALLOWED_LOG_METADATA if k in meta and meta[k] is not None]
    extra_vals = [meta[k] for k in _ALLOWED_LOG_METADATA if k in meta and meta[k] is not None]

    set_clause = (
        f"decision = ?, override_by = ?, override_note = ?, override_at = {SQL_NOW_WIB}"
        + ((", " + ", ".join(extra_cols)) if extra_cols else "")
    )
    with session() as conn:
        cur = conn.execute(
            f"UPDATE gate_logs SET {set_clause} WHERE id = ? AND decision IN "
            "('NO_MATCH','OCR_FAILED','LOW_CONFIDENCE')",
            [decision, username, note, *extra_vals, log_id],
        )
        if cur.rowcount <= 0:
            return False
        _maybe_pair_after_update(conn, log_id)
        return True


def update_gate_log_snapshot(log_id: int, snapshot_url: str) -> bool:
    """Perbarui path foto bukti (snapshot_url) pada baris gate_logs."""
    with session() as conn:
        cur = conn.execute(
            "UPDATE gate_logs SET snapshot_url = ? WHERE id = ?",
            (snapshot_url, log_id),
        )
        return cur.rowcount > 0


def update_gate_log_metadata(log_id: int, metadata: dict[str, Any]) -> bool:
    """Perbarui metadata kunjungan/dokumen BC pada log existing (Satpam/Admin)."""
    cols = [f"{k} = ?" for k in _ALLOWED_LOG_METADATA if k in metadata and metadata[k] is not None]
    if not cols:
        return False
    vals = [metadata[k] for k in _ALLOWED_LOG_METADATA if k in metadata and metadata[k] is not None]
    with session() as conn:
        prev = conn.execute(
            "SELECT direction, paired_log_id FROM gate_logs WHERE id = ?",
            (log_id,),
        ).fetchone()
        if prev is None:
            return False
        cur = conn.execute(f"UPDATE gate_logs SET {', '.join(cols)} WHERE id = ?", [*vals, log_id])
        if cur.rowcount <= 0:
            return False
        if prev["direction"] == "OUT" and metadata.get("direction") == "IN" and prev["paired_log_id"] is not None:
            conn.execute(
                "UPDATE gate_logs SET paired_log_id = NULL, dwell_minutes = NULL WHERE id IN (?, ?)",
                (log_id, prev["paired_log_id"]),
            )
        _maybe_pair_after_update(conn, log_id)
        return True


def update_gate_log_snapshot(log_id: int, snapshot_url: str) -> bool:
    """Perbarui path foto bukti (snapshot_url) pada baris gate_logs."""
    with session() as conn:
        cur = conn.execute(
            "UPDATE gate_logs SET snapshot_url = ? WHERE id = ?",
            (snapshot_url, log_id),
        )
        return cur.rowcount > 0
