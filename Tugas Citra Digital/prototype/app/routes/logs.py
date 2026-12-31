"""Blueprint log kendaraan, detail log, API log, ekspor CSV, dan aksi satpam."""

from __future__ import annotations

import csv
import io
from datetime import datetime
from typing import Any

from flask import Blueprint, Response, abort, jsonify, render_template, request

from .. import auth, config, db, fusion, ocr, service
from .common import record_audit

bp = Blueprint("logs", __name__)


def _csv_safe(value: Any) -> str:
    """Cegah CSV formula injection saat berkas dibuka di Microsoft Excel."""
    text = "" if value is None else str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


def _extract_log_filters(args: Any, role: str | None) -> dict[str, str]:
    """Ambil & normalisasi parameter filter log dari query string."""
    visit_category = (args.get("visit_category") or "").strip().upper()
    if role == "beacukai" and not visit_category and "visit_category" not in args:
        visit_category = "CARGO_LOGISTIC"
    return {
        "q": (args.get("q") or "").strip(),
        "direction": (args.get("direction") or "").strip().upper(),
        "visit_category": visit_category,
        "status": (args.get("status") or args.get("decision") or "").strip().upper(),
        "bc_doc_type": (args.get("bc_doc_type") or "").strip().upper(),
        "date_from": (args.get("date_from") or "").strip(),
        "date_to": (args.get("date_to") or "").strip(),
    }


def _query_logs_from_filters(filters: dict[str, str], limit: int = 200, offset: int = 0) -> list[Any]:
    return db.list_gate_logs(
        limit=limit,
        offset=offset,
        q=filters["q"] or None,
        direction=filters["direction"] or None,
        visit_category=filters["visit_category"] or None,
        status=filters["status"] or None,
        bc_doc_type=filters["bc_doc_type"] or None,
        date_from=filters["date_from"] or None,
        date_to=filters["date_to"] or None,
    )


def _count_logs_from_filters(filters: dict[str, str]) -> int:
    return db.count_gate_logs(
        q=filters["q"] or None,
        direction=filters["direction"] or None,
        visit_category=filters["visit_category"] or None,
        status=filters["status"] or None,
        bc_doc_type=filters["bc_doc_type"] or None,
        date_from=filters["date_from"] or None,
        date_to=filters["date_to"] or None,
    )


def _summarize_logs_from_filters(filters: dict[str, str]) -> dict[str, Any]:
    return db.summarize_gate_logs(
        q=filters["q"] or None,
        direction=filters["direction"] or None,
        visit_category=filters["visit_category"] or None,
        status=filters["status"] or None,
        bc_doc_type=filters["bc_doc_type"] or None,
        date_from=filters["date_from"] or None,
        date_to=filters["date_to"] or None,
    )


_PIPELINE_STAGE_META: tuple[tuple[str, str, str, str], ...] = (
    ("01_yolo_detect", "Tahap 1", "Pelacakan & Deteksi YOLO", "Deteksi kotak kendaraan & papan plat (YOLOv11n ONNX)"),
    ("02_frame_rgb", "Tahap 2", "Citra Frame RGB", "Citra warna asli (BGR/RGB) dari kamera atau unggahan"),
    ("03_frame_gray", "Tahap 3", "Citra Frame Grayscale", "Konversi skala abu-abu untuk analisis kontras & ketajaman"),
    ("04_plate_rgb", "Tahap 4", "Crop Plat YOLO (RGB)", "Potongan papan plat nomor RGB hasil deteksi YOLO"),
    ("05_plate_gray", "Tahap 5", "Crop Plat Grayscale", "Skala abu-abu area karakter plat nomor"),
    ("06_plate_enhanced", "Tahap 6", "Crop Plat Enhanced", "Upscale + CLAHE + penajaman kontras karakter"),
    ("07_plate_ocr_input", "Tahap 7", "Siap Baca OCR", "Pra-proses akhir (Deglare + Lanczos4) & hasil baca PaddleOCR"),
)


def _stage_files(session_id: str) -> list[dict[str, str]]:
    """Daftar gambar tahap pipeline berurutan untuk halaman detail log."""
    folder = config.SNAPSHOT_DIR / session_id / "stages"
    if not folder.is_dir():
        return []
    files = sorted(folder.glob("*.png"))
    if not files:
        return []

    numbered: list[dict[str, str]] = []
    used_names: set[str] = set()
    for suffix, step, title, desc in _PIPELINE_STAGE_META:
        match = next((p for p in files if p.stem.endswith(suffix)), None)
        if match is not None:
            numbered.append(
                {
                    "step": step,
                    "title": title,
                    "desc": desc,
                    "name": match.stem,
                    "url": f"snapshots/{session_id}/stages/{match.name}",
                }
            )
            used_names.add(match.name)

    if numbered:
        return numbered

    order = ["original", "clahe", "denoise", "gray", "plate_raw", "plate_crop", "plate_enhanced", "sticker_crop"]
    files.sort(key=lambda p: (order.index(p.stem.split("_")[-1]) if p.stem.split("_")[-1] in order else 99, p.name))
    return [
        {
            "step": f"Tahap {idx}",
            "title": p.stem.replace("_", " ").title(),
            "desc": "Citra tahap pengolahan",
            "name": p.stem,
            "url": f"snapshots/{session_id}/stages/{p.name}",
        }
        for idx, p in enumerate(files, start=1)
    ]


def _split_dmy_hhmm(ts: str | None) -> tuple[str, str]:
    """Konversi 'YYYY-MM-DD HH:MM:SS' -> ('DD-MM-YYYY', 'HH:MM')."""
    raw = (ts or "").strip()
    if len(raw) < 10:
        return "—", "—"
    ymd = raw[:10]
    parts = ymd.split("-")
    dmy = f"{parts[2]}-{parts[1]}-{parts[0]}" if len(parts) == 3 else ymd
    hhmm = raw[11:16] if len(raw) >= 16 else "—"
    return dmy, hhmm


def _group_log_entries(rows: list[Any], *, single_direction_filter: bool = False) -> list[dict[str, Any]]:
    """Kelompokkan pasangan log IN ↔ OUT menjadi satu entri 2-sub-baris (rowspan=2) bergaya logbook gerbang."""
    row_by_id = {int(r["id"]): dict(r) for r in rows}
    seen_ids: set[int] = set()
    entries: list[dict[str, Any]] = []

    for raw in rows:
        r = dict(raw)
        rid = int(r["id"])
        if rid in seen_ids:
            continue

        pid = int(r["paired_log_id"]) if r.get("paired_log_id") is not None else None
        is_paired = bool(pid and not single_direction_filter)
        if is_paired:
            seen_ids.add(rid)
            if pid in row_by_id:
                seen_ids.add(pid)

        is_in = r.get("direction") == "IN"
        own_date, own_time = _split_dmy_hhmm(r.get("created_at"))
        pair_date, pair_time = _split_dmy_hhmm(r.get("paired_created_at")) if pid else ("—", "—")

        in_date = own_date if is_in else pair_date
        in_time = own_time if is_in else pair_time
        out_date = pair_date if is_in else own_date
        out_time = pair_time if is_in else own_time

        # Kumpulkan foto bukti (utamakan foto masuk & keluar bila keduanya ada dan berbeda)
        photos: list[dict[str, str]] = []
        in_snap = r.get("snapshot_url") if is_in else r.get("paired_snapshot_url")
        out_snap = r.get("paired_snapshot_url") if is_in else r.get("snapshot_url")
        if in_snap:
            photos.append({"url": str(in_snap), "tag": "IN", "time": f"{in_date} {in_time}"})
        if out_snap and out_snap != in_snap:
            photos.append({"url": str(out_snap), "tag": "OUT", "time": f"{out_date} {out_time}"})

        bc_type = r.get("bc_doc_type") or "NONE"
        if bc_type == "NONE" and r.get("paired_bc_doc_type") and r.get("paired_bc_doc_type") != "NONE":
            bc_type = r.get("paired_bc_doc_type")
        bc_num = (r.get("bc_doc_number") or "").strip() or (r.get("paired_bc_doc_number") or "").strip()
        seal_num = (r.get("seal_number") or "").strip() or (r.get("paired_seal_number") or "").strip()

        plate_crop = service.find_plate_crop_url(r.get("session_id"))
        if not plate_crop and pid and pid in row_by_id:
            plate_crop = service.find_plate_crop_url(row_by_id[pid].get("session_id"))

        entries.append(
            {
                "id": rid,
                "paired_id": pid,
                "is_paired": is_paired,
                "direction": r.get("direction") or "IN",
                "in_date": in_date,
                "in_time": in_time,
                "out_date": out_date,
                "out_time": out_time,
                "plate_text": r.get("plate_text") or "",
                "decision": r.get("decision") or "NO_MATCH",
                "driver": (r.get("driver_or_guest_name") or "").strip() or (r.get("paired_driver") or "").strip(),
                "vendor": (r.get("company_or_vendor") or "").strip() or (r.get("paired_vendor") or "").strip(),
                "purpose": (r.get("visit_purpose_or_host") or "").strip() or (r.get("paired_purpose") or "").strip(),
                "visit_category": r.get("visit_category") or "GUEST",
                "dwell_minutes": r.get("dwell_minutes"),
                "photos": photos,
                "plate_crop_url": plate_crop,
                "bc_doc_type": bc_type,
                "bc_doc_number": bc_num,
                "seal_number": seal_num,
                "fused_score": float(r.get("fused_score") or 0.0),
                "reason": (r.get("reason") or "").strip(),
                "created_at": r.get("created_at") or "",
            }
        )
    return entries


@bp.get("/logs")
@auth.login_required
def logs_page() -> str:
    role = auth.current_role()
    filters = _extract_log_filters(request.args, role)
    per_page_choices = (25, 50, 100)
    per_page = request.args.get("per_page", default=50, type=int) or 50
    if per_page not in per_page_choices:
        per_page = 50
    page = max(1, request.args.get("page", default=1, type=int) or 1)
    total_count = _count_logs_from_filters(filters)
    total_pages = max(1, (total_count + per_page - 1) // per_page)
    page = min(page, total_pages)
    offset = (page - 1) * per_page

    rows = _query_logs_from_filters(filters, limit=per_page, offset=offset)
    log_entries = _group_log_entries(rows, single_direction_filter=bool(filters["direction"]))
    summary = _summarize_logs_from_filters(filters)
    inside_vehicles = db.list_inside_vehicles(
        visit_category="CARGO_LOGISTIC" if role == "beacukai" else None,
        limit=100,
    )
    pagination = {
        "page": page,
        "per_page": per_page,
        "total_count": total_count,
        "total_pages": total_pages,
        "start": offset + 1 if total_count > 0 else 0,
        "end": min(offset + len(rows), total_count),
        "has_prev": page > 1,
        "has_next": page < total_pages,
    }
    return render_template(
        "logs.html",
        logs=rows,
        log_entries=log_entries,
        inside_vehicles=inside_vehicles,
        summary=summary,
        pagination=pagination,
        per_page_choices=per_page_choices,
        labels=fusion.DECISION_LABEL,
        alerts=fusion.DECISION_ALERT,
        filters=filters,
        visit_categories=db.VISIT_CATEGORIES,
        bc_doc_types=db.BC_DOC_TYPES,
        backend=ocr.active_backend(),
    )


@bp.get("/logs/<int:log_id>")
@auth.login_required
def log_detail(log_id: int) -> str:
    row = db.get_gate_log(log_id)
    if row is None:
        abort(404)
    log_dict = dict(row)
    service.ensure_log_pipeline_stages(log_dict)
    paired_row = db.get_gate_log(log_dict["paired_log_id"]) if log_dict.get("paired_log_id") else None
    primary_device = (
        db.serialize_device(dev_row, mask_credentials=True)
        if log_dict.get("primary_device_id") and (dev_row := db.get_device(int(log_dict["primary_device_id"])))
        else None
    )
    role = auth.current_role()
    return render_template(
        "log_detail.html",
        log=log_dict,
        paired_log=dict(paired_row) if paired_row is not None else None,
        primary_device=primary_device,
        dwell_label=db.format_dwell(log_dict.get("dwell_minutes")),
        events=[dict(e) for e in db.list_detection_events(row["session_id"])],
        labels=fusion.DECISION_LABEL,
        alerts=fusion.DECISION_ALERT,
        pending=row["decision"] in fusion.PENDING_DECISIONS,
        can_act=role in ("admin", "satpam"),
        visit_categories=db.VISIT_CATEGORIES,
        bc_doc_types=db.BC_DOC_TYPES,
        plate_crop_url=service.find_plate_crop_url(log_dict.get("session_id")),
        stages=_stage_files(row["session_id"]),
        backend=ocr.active_backend(),
    )


@bp.get("/api/logs")
@auth.login_required
def api_list_logs() -> Any:
    role = auth.current_role()
    filters = _extract_log_filters(request.args, role)
    page_arg = request.args.get("page", type=int)
    per_page_arg = request.args.get("per_page", type=int)
    if page_arg is not None or per_page_arg is not None:
        per_page = min(max(per_page_arg or 50, 1), 200)
        total_count = _count_logs_from_filters(filters)
        total_pages = max(1, (total_count + per_page - 1) // per_page)
        page = min(max(1, page_arg or 1), total_pages)
        offset = (page - 1) * per_page
        rows = _query_logs_from_filters(filters, limit=per_page, offset=offset)
        pagination = {
            "page": page,
            "per_page": per_page,
            "total_count": total_count,
            "total_pages": total_pages,
            "start": offset + 1 if total_count > 0 else 0,
            "end": min(offset + len(rows), total_count),
            "has_prev": page > 1,
            "has_next": page < total_pages,
        }
    else:
        limit = min(max(request.args.get("limit", default=100, type=int) or 100, 1), 500)
        rows = _query_logs_from_filters(filters, limit=limit)
        total_count = _count_logs_from_filters(filters)
        pagination = {
            "page": 1,
            "per_page": limit,
            "total_count": total_count,
            "total_pages": max(1, (total_count + limit - 1) // limit),
            "start": 1 if rows else 0,
            "end": len(rows),
            "has_prev": False,
            "has_next": total_count > len(rows),
        }

    entries = _group_log_entries(rows, single_direction_filter=bool(filters["direction"]))
    for entry in entries:
        if entry.get("plate_crop_url"):
            entry["plate_crop_url"] = f"/{entry['plate_crop_url']}"
        entry["photos"] = [
            {**p, "url": f"/{p['url']}" if p.get("url") and not str(p["url"]).startswith("/") else p.get("url")}
            for p in entry.get("photos", [])
        ]
    summary = _summarize_logs_from_filters(filters)
    inside_vehicles = db.list_inside_vehicles(
        visit_category="CARGO_LOGISTIC" if role == "beacukai" else None,
        limit=100,
    )
    return jsonify(
        {
            "filters": filters,
            "count": len(rows),
            "logs": [dict(r) for r in rows],
            "entries": entries,
            "summary": summary,
            "pagination": pagination,
            "inside_vehicles": inside_vehicles,
            "decision_labels": fusion.DECISION_LABEL,
            "decision_alerts": fusion.DECISION_ALERT,
            "visit_categories": list(db.VISIT_CATEGORIES),
            "visit_category_labels": db.VISIT_CATEGORY_LABELS,
            "bc_doc_types": list(db.BC_DOC_TYPES),
        }
    )


@bp.get("/api/logs/<int:log_id>")
@auth.login_required
def api_get_log_detail(log_id: int) -> Any:
    """Detail lengkap 1 log: pasangan IN/OUT, dwell time, detection events, dan 7 tahap pipeline."""
    row = db.get_gate_log(log_id)
    if row is None:
        return jsonify({"error": "Log tidak ditemukan."}), 404
    log_dict = dict(row)
    service.ensure_log_pipeline_stages(log_dict)
    paired_row = db.get_gate_log(log_dict["paired_log_id"]) if log_dict.get("paired_log_id") else None
    primary_device = (
        db.serialize_device(dev_row, mask_credentials=True)
        if log_dict.get("primary_device_id") and (dev_row := db.get_device(int(log_dict["primary_device_id"])))
        else None
    )
    role = auth.current_role()
    crop = service.find_plate_crop_url(log_dict.get("session_id"))
    snap = log_dict.get("snapshot_url")
    stages = [
        {**st, "url": f"/{st['url']}" if not str(st["url"]).startswith("/") else st["url"]}
        for st in _stage_files(row["session_id"])
    ]
    log_dict["decision_label"] = fusion.DECISION_LABEL.get(log_dict.get("decision") or "", log_dict.get("decision") or "")
    log_dict["decision_alert"] = fusion.DECISION_ALERT.get(log_dict.get("decision") or "", "AMBER")
    log_dict["snapshot_image_url"] = f"/{snap}" if snap else None
    return jsonify(
        {
            "log": log_dict,
            "paired_log": dict(paired_row) if paired_row is not None else None,
            "primary_device": primary_device,
            "dwell_minutes": log_dict.get("dwell_minutes"),
            "dwell_label": db.format_dwell(log_dict.get("dwell_minutes")),
            "events": [dict(e) for e in db.list_detection_events(row["session_id"])],
            "stages": stages,
            "plate_crop_url": f"/{crop}" if crop else None,
            "pending": row["decision"] in fusion.PENDING_DECISIONS,
            "can_act": role in ("admin", "satpam"),
            "decision_labels": fusion.DECISION_LABEL,
            "decision_alerts": fusion.DECISION_ALERT,
            "visit_categories": list(db.VISIT_CATEGORIES),
            "visit_category_labels": db.VISIT_CATEGORY_LABELS,
            "bc_doc_types": list(db.BC_DOC_TYPES),
        }
    )


@bp.get("/api/logs/export.csv")
@auth.login_required
def api_export_logs_csv() -> Any:
    """Ekspor laporan audit CSV UTF-8 dengan BOM (siap dibuka langsung di Excel)."""
    role = auth.current_role()
    filters = _extract_log_filters(request.args, role)
    export_limit = 5000
    rows = _query_logs_from_filters(filters, limit=export_limit + 1)
    truncated = len(rows) > export_limit
    if truncated:
        rows = rows[:export_limit]

    buf = io.StringIO()
    buf.write("\ufeff")
    writer = csv.writer(buf)
    writer.writerow(
        [
            "ID",
            "Waktu",
            "Arah",
            "Kategori",
            "Plat Nomor",
            "Stiker",
            "Keputusan",
            "Skor Fusi",
            "Pasangan Log ID",
            "Durasi (Menit)",
            "Nama Pengemudi / Tamu",
            "Perusahaan / Ekspedisi",
            "Tujuan / PIC",
            "Jenis Dokumen BC",
            "No. Dokumen BC / Surat Jalan",
            "No. Segel",
            "Petugas Override",
            "Catatan Audit",
            "Waktu Override",
            "Jalur (Lane)",
            "Alasan / Sumber Keputusan",
            "Cross-Lane Assist",
        ]
    )
    for row in rows:
        direction_label = "Masuk (IN)" if row["direction"] == "IN" else "Keluar (OUT)"
        lane_val = row["lane_id"] or ("LANE_OUT" if row["direction"] == "OUT" else "LANE_IN")
        category_label = db.VISIT_CATEGORY_LABELS.get(row["visit_category"], row["visit_category"])
        decision_label = fusion.DECISION_LABEL.get(row["decision"], row["decision"])
        assist_label = "Ya" if row["assist_used"] else "Tidak"
        writer.writerow(
            [
                _csv_safe(row["id"]),
                _csv_safe(row["created_at"]),
                _csv_safe(direction_label),
                _csv_safe(category_label),
                _csv_safe(row["plate_text"] or ""),
                _csv_safe(row["sticker_code"] or ""),
                _csv_safe(decision_label),
                f"{float(row['fused_score'] or 0.0):.2f}",
                _csv_safe(row["paired_log_id"] if row["paired_log_id"] is not None else ""),
                _csv_safe(row["dwell_minutes"] if row["dwell_minutes"] is not None else ""),
                _csv_safe(row["driver_or_guest_name"]),
                _csv_safe(row["company_or_vendor"]),
                _csv_safe(row["visit_purpose_or_host"]),
                _csv_safe(row["bc_doc_type"]),
                _csv_safe(row["bc_doc_number"]),
                _csv_safe(row["seal_number"]),
                _csv_safe(row["override_by"] or ""),
                _csv_safe(row["override_note"] or ""),
                _csv_safe(row["override_at"] or ""),
                _csv_safe(lane_val),
                _csv_safe(row["reason"] or ""),
                _csv_safe(assist_label),
            ]
        )
    if truncated:
        writer.writerow(
            [
                "PERINGATAN",
                f"Data melebihi batas {export_limit} baris — persempit filter tanggal untuk ekspor penuh.",
            ]
        )

    stamp = db.now_wib().strftime("%Y%m%d_%H%M")
    return Response(
        buf.getvalue(),
        mimetype="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="smartgate_logs_{stamp}.csv"',
            "Cache-Control": "no-store",
            "X-Export-Truncated": "true" if truncated else "false",
        },
    )


@bp.post("/api/logs/<int:log_id>/action")
@auth.login_required
@auth.roles_required("admin", "satpam")
def api_guard_action(log_id: int) -> Any:
    payload = request.get_json(silent=True) or {}
    meta_keys = (
        "direction",
        "visit_category",
        "driver_or_guest_name",
        "company_or_vendor",
        "visit_purpose_or_host",
        "bc_doc_type",
        "bc_doc_number",
        "seal_number",
    )
    metadata = {k: payload[k] for k in meta_keys if k in payload}
    ok, message = service.guard_action(
        log_id,
        str(payload.get("action", "")),
        auth.current_user() or "",
        str(payload.get("note") or ""),
        metadata=metadata or None,
    )
    if ok:
        act_map = {"bypass": "MANUAL_OVERRIDE", "reject": "REJECTED", "update": "LOG_METADATA_UPDATE"}
        record_audit(
            act_map.get(str(payload.get("action", "")), "GUARD_ACTION"),
            "gate_log",
            log_id,
            {"note": str(payload.get("note") or ""), "metadata": metadata},
        )
    return jsonify({"ok": ok, "message": message}), (200 if ok else 400)


@bp.post("/api/gate/confirm")
@auth.login_required
@auth.roles_required("admin", "satpam")
def api_gate_confirm() -> Any:
    """Simpan keputusan otorisasi dari modal /camera (terdaftar / bypass / reject)."""
    payload = request.get_json(silent=True) or {}
    meta_keys = (
        "visit_category",
        "driver_or_guest_name",
        "company_or_vendor",
        "visit_purpose_or_host",
        "bc_doc_type",
        "bc_doc_number",
        "seal_number",
    )
    metadata = {k: payload[k] for k in meta_keys if k in payload and payload[k] is not None}
    raw_log_id = payload.get("log_id")
    log_id: int | None = None
    if raw_log_id not in (None, ""):
        try:
            log_id = int(raw_log_id)
        except (TypeError, ValueError):
            return jsonify({"ok": False, "error": "log_id tidak valid."}), 400
    raw_dev_id = payload.get("device_id")
    device_id: int | None = None
    if raw_dev_id not in (None, ""):
        try:
            device_id = int(raw_dev_id)
        except (TypeError, ValueError):
            return jsonify({"ok": False, "error": "device_id tidak valid."}), 400

    ok, message, info = service.confirm_gate_modal(
        action=str(payload.get("action") or ""),
        username=auth.current_user() or "",
        log_id=log_id,
        session_id=str(payload.get("session_id") or "") or None,
        plate_text=str(payload.get("plate_text") or "") or None,
        plate_confidence=float(payload.get("plate_confidence") or 0.0),
        fused_score=float(payload.get("fused_score") or 0.0),
        direction=str(payload.get("direction") or "IN"),
        device_id=device_id,
        note=str(payload.get("note") or ""),
        metadata=metadata or None,
    )
    if not ok:
        return jsonify({"ok": False, "error": message}), 400

    record_audit(
        str(info.get("audit_action") or "GATE_CONFIRM"),
        "gate_log",
        info.get("log_id") or "",
        {
            "action": payload.get("action"),
            "plate_text": info.get("plate_text"),
            "decision": info.get("decision"),
            "direction": payload.get("direction", "IN"),
            "note": str(payload.get("note") or ""),
            "metadata": metadata,
        },
    )
    return jsonify(
        {
            "ok": True,
            "message": message,
            "log_id": info.get("log_id"),
            "decision": info.get("decision"),
            "decision_label": info.get("decision_label"),
            "plate_text": info.get("plate_text"),
            "snapshot_url": info.get("snapshot_url"),
        }
    )


@bp.post("/api/logs/<int:log_id>/photo")
@auth.login_required
@auth.roles_required("admin", "satpam")
def api_upload_log_photo(log_id: int) -> Any:
    """Unggah atau perbarui foto bukti untuk baris gate_logs tertentu."""
    row = db.get_gate_log(log_id)
    if row is None:
        return jsonify({"ok": False, "error": "Log tidak ditemukan."}), 404
    storage = request.files.get("photo")
    if not storage or not storage.filename:
        return jsonify({"ok": False, "error": "Pilih berkas foto terlebih dahulu."}), 400
    image = service.decode_image(storage.read())
    if image is None:
        return jsonify({"ok": False, "error": "Berkas yang diunggah bukan citra yang valid."}), 400
    stamp = db.now_wib().strftime("%Y%m%d_%H%M%S")
    rel = service._save(image, f"{row['session_id']}/photo_{stamp}.jpg")
    db.update_gate_log_snapshot(log_id, rel)
    record_audit("LOG_PHOTO_UPDATE", "gate_log", log_id, {"snapshot_url": rel})
    return jsonify({"ok": True, "message": "Foto bukti berhasil disimpan.", "snapshot_url": rel})
