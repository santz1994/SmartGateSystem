"""Blueprint master kendaraan (/vehicles) & jadwal/izin kendaraan (/bookings)."""

from __future__ import annotations

import sqlite3
from typing import Any

from flask import Blueprint, abort, jsonify, redirect, render_template, request, url_for

from .. import auth, db, ocr, service, vehicles
from .common import record_audit, validate_plate_input

bp = Blueprint("vehicles", __name__)

VEHICLE_TYPES = ("car", "motorcycle", "truck", "custom")
OWNER_TYPES = ("warga", "karyawan", "tamu")


def _normalize_dt_input(raw: str) -> str:
    """Ubah input HTML datetime-local ('YYYY-MM-DDTHH:MM') menjadi 'YYYY-MM-DD HH:MM:00'."""
    val = raw.strip().replace("T", " ")
    if len(val) == 10:
        return f"{val} 00:00:00"
    if len(val) == 16:
        return f"{val}:00"
    return val


def _to_dt_local_value(raw: str) -> str:
    """Konversi 'YYYY-MM-DD HH:MM:SS' ke format input HTML datetime-local ('YYYY-MM-DDTHH:MM')."""
    val = (raw or "").strip().replace(" ", "T")
    return val[:16] if len(val) >= 16 else val


def _validate_booking(fields: dict[str, Any]) -> str | None:
    plate_err = validate_plate_input(fields.get("plate_number") or "")
    if plate_err:
        return plate_err
    _, err = service.validate_log_metadata(fields)
    if err:
        return err
    if not fields.get("valid_from") or not fields.get("valid_until"):
        return "Waktu mulai dan berakhir wajib diisi."
    if fields["valid_from"] >= fields["valid_until"]:
        return "Waktu berakhir harus lebih besar dari waktu mulai."
    return None


def _validate_vehicle(fields: dict[str, Any]) -> str | None:
    plate_err = validate_plate_input(fields.get("plate_number") or "")
    if plate_err:
        return plate_err
    sticker_code = fields.get("sticker_code")
    if sticker_code and len(str(sticker_code)) > 64:
        return "Kode stiker maksimal 64 karakter."
    if not fields["owner_name"]:
        return "Nama pemilik wajib diisi."
    if fields["owner_type"] not in OWNER_TYPES:
        return "Jenis pemilik tidak valid."
    if fields["vehicle_type"] not in VEHICLE_TYPES:
        return "Jenis kendaraan tidak valid."
    if fields["valid_until"] and len(fields["valid_until"]) != 10:
        return "Format 'berlaku s.d.' harus YYYY-MM-DD."
    return None


def _bookings_page(
    form_data: dict[str, Any] | None = None,
    error: str | None = None,
    status_filter: str | None = None,
    q: str = "",
) -> str:
    return render_template(
        "bookings.html",
        rows=db.list_vehicle_bookings(status=status_filter, q=q or None, limit=200),
        form_data=form_data or {},
        error=error,
        status_filter=status_filter or "",
        q=q,
        visit_categories=db.VISIT_CATEGORIES,
        bc_doc_types=db.BC_DOC_TYPES,
        booking_statuses=db.BOOKING_STATUSES,
        can_edit=auth.current_role() in ("admin", "hrga"),
        backend=ocr.active_backend(),
    )


def _vehicles_page(
    edit: dict[str, Any] | None = None,
    error: str | None = None,
    q: str = "",
    status_filter: str = "all",
) -> str:
    return render_template(
        "vehicles.html",
        rows=db.list_vehicles(q=q or None, status=None if status_filter == "all" else status_filter),
        edit=edit,
        error=error,
        q=q,
        status_filter=status_filter,
        vehicle_types=[(key, vehicles.label(key)) for key in VEHICLE_TYPES],
        vehicle_type_labels={key: vehicles.label(key) for key in VEHICLE_TYPES},
        owner_types=OWNER_TYPES,
        can_edit=auth.current_role() == "admin",
        backend=ocr.active_backend(),
    )


@bp.get("/bookings")
@auth.login_required
@auth.roles_required("admin", "hrga", "satpam")
def bookings_page() -> str:
    status_filter = (request.args.get("status") or "").strip().upper() or None
    q = (request.args.get("q") or "").strip()
    can_edit = auth.current_role() in ("admin", "hrga")
    edit_id = request.args.get("edit", type=int) if can_edit else None
    form_data: dict[str, Any] = {}
    if edit_id:
        row = db.get_vehicle_booking(edit_id)
        if row is not None:
            form_data = dict(row)
            form_data["valid_from"] = _to_dt_local_value(form_data.get("valid_from") or "")
            form_data["valid_until"] = _to_dt_local_value(form_data.get("valid_until") or "")
    return _bookings_page(form_data=form_data, status_filter=status_filter, q=q)


@bp.post("/bookings/save")
@auth.login_required
@auth.roles_required("admin", "hrga")
def bookings_save() -> Any:
    booking_id = request.form.get("id", type=int)
    raw_plate = (request.form.get("plate_number") or "").strip().upper()
    fields: dict[str, Any] = {
        "plate_number": raw_plate,
        "visit_category": (request.form.get("visit_category") or "GUEST").strip().upper(),
        "driver_or_guest_name": (request.form.get("driver_or_guest_name") or "").strip(),
        "company_or_vendor": (request.form.get("company_or_vendor") or "").strip(),
        "visit_purpose_or_host": (request.form.get("visit_purpose_or_host") or "").strip(),
        "bc_doc_type": (request.form.get("bc_doc_type") or "NONE").strip().upper(),
        "bc_doc_number": (request.form.get("bc_doc_number") or "").strip(),
        "valid_from": _normalize_dt_input(request.form.get("valid_from") or ""),
        "valid_until": _normalize_dt_input(request.form.get("valid_until") or ""),
        "status": "ACTIVE",
        "created_by": auth.current_user() or "",
    }
    error = _validate_booking(fields)
    if error:
        err_form = {
            **fields,
            "valid_from": request.form.get("valid_from") or "",
            "valid_until": request.form.get("valid_until") or "",
        }
        if booking_id:
            err_form["id"] = booking_id
        return _bookings_page(form_data=err_form, error=error), 400
    if booking_id:
        update_fields = {k: v for k, v in fields.items() if k not in ("status", "created_by")}
        db.update_vehicle_booking(booking_id, **update_fields)
        record_audit(
            "BOOKING_UPDATE",
            "vehicle_booking",
            booking_id,
            {"plate_number": raw_plate, "visit_category": fields["visit_category"]},
        )
    else:
        new_id = db.insert_vehicle_booking(**fields)
        record_audit(
            "BOOKING_CREATE",
            "vehicle_booking",
            new_id,
            {"plate_number": raw_plate, "visit_category": fields["visit_category"]},
        )
    return redirect(url_for("vehicles.bookings_page"))


@bp.post("/bookings/<int:booking_id>/status")
@auth.login_required
@auth.roles_required("admin", "hrga")
def bookings_status(booking_id: int) -> Any:
    new_status = (request.form.get("status") or "").strip().upper()
    if new_status not in db.BOOKING_STATUSES:
        abort(400)
    db.update_vehicle_booking_status(booking_id, new_status)
    record_audit("BOOKING_STATUS", "vehicle_booking", booking_id, {"status": new_status})
    return redirect(url_for("vehicles.bookings_page"))


@bp.get("/vehicles")
@auth.login_required
@auth.roles_required("admin", "satpam", "hrga")
def vehicles_page() -> str:
    edit_id = request.args.get("edit", type=int)
    row = db.get_vehicle(edit_id) if (edit_id and auth.current_role() == "admin") else None
    q = (request.args.get("q") or "").strip()
    status_filter = (request.args.get("status") or "all").strip().lower()
    if status_filter not in ("all", "active", "inactive"):
        status_filter = "all"
    return _vehicles_page(edit=dict(row) if row else None, q=q, status_filter=status_filter)


@bp.post("/vehicles/save")
@auth.login_required
@auth.admin_required
def vehicles_save() -> Any:
    vehicle_id = request.form.get("id", type=int)
    fields = {
        "plate_number": (request.form.get("plate_number") or "").strip().upper(),
        "sticker_code": (request.form.get("sticker_code") or "").strip().upper() or None,
        "owner_name": (request.form.get("owner_name") or "").strip(),
        "owner_type": (request.form.get("owner_type") or "").strip(),
        "vehicle_type": (request.form.get("vehicle_type") or "").strip(),
        "requires_booking": 1 if request.form.get("requires_booking") else 0,
        "valid_until": (request.form.get("valid_until") or "").strip() or None,
        "is_active": 1 if request.form.get("is_active") else 0,
    }
    error = _validate_vehicle(fields)
    if not error:
        try:
            if vehicle_id:
                db.update_vehicle(vehicle_id, **fields)
                record_audit(
                    "VEHICLE_UPDATE",
                    "master_vehicle",
                    vehicle_id,
                    {"plate_number": fields["plate_number"], "is_active": fields["is_active"]},
                )
            else:
                new_vid = db.insert_vehicle(**fields)
                record_audit("VEHICLE_CREATE", "master_vehicle", new_vid, {"plate_number": fields["plate_number"]})
        except sqlite3.IntegrityError:
            error = "Plat nomor atau kode stiker sudah terdaftar."
    if error:
        return _vehicles_page(edit={**fields, "id": vehicle_id}, error=error), 400
    return redirect(url_for("vehicles.vehicles_page"))


@bp.post("/vehicles/<int:vehicle_id>/delete")
@auth.login_required
@auth.admin_required
def vehicles_delete(vehicle_id: int) -> Any:
    """Hapus kendaraan; bila sudah tercatat di log audit, cukup nonaktifkan."""
    mode = "hard_delete"
    try:
        db.delete_vehicle(vehicle_id)
    except sqlite3.IntegrityError:
        db.update_vehicle(vehicle_id, is_active=0)
        mode = "soft_deactivate"
    record_audit("VEHICLE_DELETE", "master_vehicle", vehicle_id, {"mode": mode})
    return redirect(url_for("vehicles.vehicles_page"))


def _parse_bool(value: Any, *, default: bool = False) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    text = str(value).strip().lower()
    if text in ("1", "true", "yes", "on"):
        return True
    if text in ("0", "false", "no", "off", ""):
        return False
    return default


def _extract_vehicle_json(payload: dict[str, Any], existing: dict[str, Any] | None = None) -> dict[str, Any]:
    base = existing or {}
    raw_sticker = payload["sticker_code"] if "sticker_code" in payload else base.get("sticker_code")
    raw_valid_until = payload["valid_until"] if "valid_until" in payload else base.get("valid_until")
    return {
        "plate_number": str(
            payload["plate_number"] if "plate_number" in payload else base.get("plate_number") or ""
        )
        .strip()
        .upper(),
        "sticker_code": str(raw_sticker or "").strip().upper() or None,
        "owner_name": str(
            payload["owner_name"] if "owner_name" in payload else base.get("owner_name") or ""
        ).strip(),
        "owner_type": str(
            payload["owner_type"] if "owner_type" in payload else base.get("owner_type") or ""
        ).strip(),
        "vehicle_type": str(
            payload["vehicle_type"] if "vehicle_type" in payload else base.get("vehicle_type") or ""
        ).strip(),
        "requires_booking": 1
        if _parse_bool(
            payload.get("requires_booking") if "requires_booking" in payload else base.get("requires_booking"),
            default=False,
        )
        else 0,
        "valid_until": str(raw_valid_until or "").strip() or None,
        "is_active": 1
        if _parse_bool(
            payload.get("is_active") if "is_active" in payload else base.get("is_active"),
            default=True,
        )
        else 0,
    }


def _extract_booking_json(payload: dict[str, Any], existing: dict[str, Any] | None = None) -> dict[str, Any]:
    base = existing or {}
    raw_from = payload["valid_from"] if "valid_from" in payload else base.get("valid_from") or ""
    raw_until = payload["valid_until"] if "valid_until" in payload else base.get("valid_until") or ""
    return {
        "plate_number": str(
            payload["plate_number"] if "plate_number" in payload else base.get("plate_number") or ""
        )
        .strip()
        .upper(),
        "visit_category": str(
            payload["visit_category"] if "visit_category" in payload else base.get("visit_category") or "GUEST"
        )
        .strip()
        .upper(),
        "driver_or_guest_name": str(
            payload["driver_or_guest_name"]
            if "driver_or_guest_name" in payload
            else base.get("driver_or_guest_name") or ""
        ).strip(),
        "company_or_vendor": str(
            payload["company_or_vendor"]
            if "company_or_vendor" in payload
            else base.get("company_or_vendor") or ""
        ).strip(),
        "visit_purpose_or_host": str(
            payload["visit_purpose_or_host"]
            if "visit_purpose_or_host" in payload
            else base.get("visit_purpose_or_host") or ""
        ).strip(),
        "bc_doc_type": str(
            payload["bc_doc_type"] if "bc_doc_type" in payload else base.get("bc_doc_type") or "NONE"
        )
        .strip()
        .upper(),
        "bc_doc_number": str(
            payload["bc_doc_number"] if "bc_doc_number" in payload else base.get("bc_doc_number") or ""
        ).strip(),
        "valid_from": _normalize_dt_input(str(raw_from)),
        "valid_until": _normalize_dt_input(str(raw_until)),
    }


@bp.get("/api/vehicles")
@auth.login_required
@auth.roles_required("admin", "satpam", "hrga")
def api_list_vehicles() -> Any:
    q = (request.args.get("q") or "").strip()
    status_filter = (request.args.get("status") or "all").strip().lower()
    if status_filter not in ("all", "active", "inactive"):
        status_filter = "all"
    rows = db.list_vehicles(q=q or None, status=None if status_filter == "all" else status_filter)
    return jsonify(
        {
            "count": len(rows),
            "vehicles": [dict(r) for r in rows],
            "can_edit": auth.current_role() == "admin",
            "vehicle_types": [{"value": key, "label": vehicles.label(key)} for key in VEHICLE_TYPES],
            "vehicle_type_labels": {key: vehicles.label(key) for key in VEHICLE_TYPES},
            "owner_types": list(OWNER_TYPES),
            "filters": {"q": q, "status": status_filter},
        }
    )


@bp.post("/api/vehicles")
@auth.login_required
@auth.admin_required
def api_create_vehicle() -> Any:
    payload = request.get_json(silent=True) or {}
    fields = _extract_vehicle_json(payload)
    error = _validate_vehicle(fields)
    if error:
        return jsonify({"ok": False, "error": error}), 400
    try:
        new_vid = db.insert_vehicle(**fields)
    except sqlite3.IntegrityError:
        return jsonify({"ok": False, "error": "Plat nomor atau kode stiker sudah terdaftar."}), 409
    record_audit("VEHICLE_CREATE", "master_vehicle", new_vid, {"plate_number": fields["plate_number"]})
    row = db.get_vehicle(new_vid)
    return jsonify({"ok": True, "id": new_vid, "vehicle": dict(row) if row else {**fields, "id": new_vid}}), 201


@bp.put("/api/vehicles/<int:vehicle_id>")
@auth.login_required
@auth.admin_required
def api_update_vehicle(vehicle_id: int) -> Any:
    existing = db.get_vehicle(vehicle_id)
    if existing is None:
        return jsonify({"ok": False, "error": "Kendaraan tidak ditemukan."}), 404
    payload = request.get_json(silent=True) or {}
    fields = _extract_vehicle_json(payload, dict(existing))
    error = _validate_vehicle(fields)
    if error:
        return jsonify({"ok": False, "error": error}), 400
    try:
        db.update_vehicle(vehicle_id, **fields)
    except sqlite3.IntegrityError:
        return jsonify({"ok": False, "error": "Plat nomor atau kode stiker sudah terdaftar."}), 409
    record_audit(
        "VEHICLE_UPDATE",
        "master_vehicle",
        vehicle_id,
        {"plate_number": fields["plate_number"], "is_active": fields["is_active"]},
    )
    row = db.get_vehicle(vehicle_id)
    return jsonify({"ok": True, "id": vehicle_id, "vehicle": dict(row) if row else {**fields, "id": vehicle_id}})


@bp.delete("/api/vehicles/<int:vehicle_id>")
@auth.login_required
@auth.admin_required
def api_delete_vehicle(vehicle_id: int) -> Any:
    existing = db.get_vehicle(vehicle_id)
    if existing is None:
        return jsonify({"ok": False, "error": "Kendaraan tidak ditemukan."}), 404
    mode = "hard_delete"
    try:
        db.delete_vehicle(vehicle_id)
    except sqlite3.IntegrityError:
        db.update_vehicle(vehicle_id, is_active=0)
        mode = "soft_deactivate"
    record_audit("VEHICLE_DELETE", "master_vehicle", vehicle_id, {"mode": mode})
    return jsonify({"ok": True, "id": vehicle_id, "mode": mode})


@bp.get("/api/bookings")
@auth.login_required
@auth.roles_required("admin", "hrga", "satpam")
def api_list_bookings() -> Any:
    status_filter = (request.args.get("status") or "").strip().upper() or None
    q = (request.args.get("q") or "").strip()
    limit = min(max(request.args.get("limit", default=200, type=int) or 200, 1), 500)
    rows = db.list_vehicle_bookings(status=status_filter, q=q or None, limit=limit)
    return jsonify(
        {
            "count": len(rows),
            "bookings": [dict(r) for r in rows],
            "can_edit": auth.current_role() in ("admin", "hrga"),
            "visit_categories": list(db.VISIT_CATEGORIES),
            "visit_category_labels": db.VISIT_CATEGORY_LABELS,
            "bc_doc_types": list(db.BC_DOC_TYPES),
            "booking_statuses": list(db.BOOKING_STATUSES),
            "filters": {"q": q, "status": status_filter or ""},
        }
    )


@bp.post("/api/bookings")
@auth.login_required
@auth.roles_required("admin", "hrga")
def api_create_booking() -> Any:
    payload = request.get_json(silent=True) or {}
    fields = _extract_booking_json(payload)
    fields["status"] = "ACTIVE"
    fields["created_by"] = auth.current_user() or ""
    error = _validate_booking(fields)
    if error:
        return jsonify({"ok": False, "error": error}), 400
    new_id = db.insert_vehicle_booking(**fields)
    record_audit(
        "BOOKING_CREATE",
        "vehicle_booking",
        new_id,
        {"plate_number": fields["plate_number"], "visit_category": fields["visit_category"]},
    )
    row = db.get_vehicle_booking(new_id)
    return jsonify({"ok": True, "id": new_id, "booking": dict(row) if row else {**fields, "id": new_id}}), 201


@bp.put("/api/bookings/<int:booking_id>")
@auth.login_required
@auth.roles_required("admin", "hrga")
def api_update_booking(booking_id: int) -> Any:
    existing = db.get_vehicle_booking(booking_id)
    if existing is None:
        return jsonify({"ok": False, "error": "Jadwal kendaraan tidak ditemukan."}), 404
    payload = request.get_json(silent=True) or {}
    fields = _extract_booking_json(payload, dict(existing))
    error = _validate_booking(fields)
    if error:
        return jsonify({"ok": False, "error": error}), 400
    db.update_vehicle_booking(booking_id, **fields)
    record_audit(
        "BOOKING_UPDATE",
        "vehicle_booking",
        booking_id,
        {"plate_number": fields["plate_number"], "visit_category": fields["visit_category"]},
    )
    row = db.get_vehicle_booking(booking_id)
    return jsonify({"ok": True, "id": booking_id, "booking": dict(row) if row else {**fields, "id": booking_id}})


@bp.patch("/api/bookings/<int:booking_id>/status")
@auth.login_required
@auth.roles_required("admin", "hrga")
def api_update_booking_status(booking_id: int) -> Any:
    existing = db.get_vehicle_booking(booking_id)
    if existing is None:
        return jsonify({"ok": False, "error": "Jadwal kendaraan tidak ditemukan."}), 404
    payload = request.get_json(silent=True) or {}
    new_status = str(payload.get("status") or "").strip().upper()
    if new_status not in db.BOOKING_STATUSES:
        return jsonify({"ok": False, "error": "Status jadwal tidak valid."}), 400
    db.update_vehicle_booking_status(booking_id, new_status)
    record_audit("BOOKING_STATUS", "vehicle_booking", booking_id, {"status": new_status})
    row = db.get_vehicle_booking(booking_id)
    return jsonify(
        {
            "ok": True,
            "id": booking_id,
            "status": new_status,
            "booking": dict(row) if row else None,
        }
    )
