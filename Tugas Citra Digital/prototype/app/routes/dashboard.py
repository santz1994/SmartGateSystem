"""Blueprint dashboard, foto manual, evaluasi/simulasi API, health, dan file bukti."""

from __future__ import annotations

from typing import Any

from flask import Blueprint, abort, jsonify, redirect, render_template, request, send_file, url_for

from .. import auth, camera_manager, config, db, detect_yolo, fusion, ocr, service, simulate, sticker

bp = Blueprint("dashboard", __name__)


def _active_vehicles() -> list[dict[str, Any]]:
    with db.session() as conn:
        rows = conn.execute(
            "SELECT plate_number, sticker_code, owner_name, owner_type, requires_booking "
            "FROM master_vehicles WHERE is_active = 1 ORDER BY id"
        ).fetchall()
    return [dict(row) for row in rows]


@bp.get("/")
def dashboard() -> Any:
    if config.UI_MODE == "spa":
        return redirect("/app/")
    if auth.current_user() is None:
        return redirect(url_for("auth.login_page", next=request.path))
    role = auth.current_role()
    raw_logs = (
        db.list_gate_logs(limit=12, visit_category="CARGO_LOGISTIC")
        if role == "beacukai"
        else db.list_gate_logs(limit=12)
    )
    recent_logs: list[dict[str, Any]] = []
    for row in raw_logs:
        item = dict(row)
        item["plate_crop_url"] = service.find_plate_crop_url(item.get("session_id"))
        recent_logs.append(item)
    return render_template(
        "dashboard.html",
        stats=db.stats(),
        cameras=camera_manager.manager.statuses(),
        pending=service.pending_logs(limit=8) if role in ("admin", "satpam") else [],
        logs=recent_logs,
        labels=fusion.DECISION_LABEL,
        alerts=fusion.DECISION_ALERT,
        backend=ocr.active_backend(),
        decoders=sticker.available_decoders(),
        vehicles=_active_vehicles(),
        is_admin=role == "admin",
        can_operate=role in ("admin", "satpam"),
        can_manage_bookings=role in ("admin", "hrga"),
    )


@bp.get("/upload")
@auth.login_required
@auth.roles_required("admin", "satpam")
def upload_page() -> str:
    return render_template("upload.html", backend=ocr.active_backend())


@bp.post("/api/evaluate")
@auth.login_required
@auth.roles_required("admin", "satpam")
def api_evaluate() -> Any:
    """Foto manual / kamera: 1..N berkas diunggah, diproses sebagai satu sesi."""
    files = [f for f in request.files.getlist("images") if f and f.filename]
    if not files:
        return jsonify({"error": "Tidak ada berkas yang diunggah"}), 400
    if len(files) > 6:
        return jsonify({"error": "Maksimal 6 berkas per permintaan"}), 400

    camera_code = (request.args.get("camera_code") or request.form.get("camera_code") or "").strip() or None
    device_id = request.args.get("device_id", type=int) or request.form.get("device_id", type=int)
    cctv_role = (request.args.get("cctv_role") or request.form.get("cctv_role") or "").strip().lower() or None
    if cctv_role not in (None, "gate", "gate_plate", "gate_vehicle", "approach", "assist"):
        cctv_role = None

    resolved_dev: dict[str, Any] | None = None
    if device_id is not None:
        row = db.get_device(device_id)
        if row is not None:
            resolved_dev = db.serialize_device(row, mask_credentials=True)
    elif camera_code:
        row = db.get_device_by_code(camera_code)
        if row is not None:
            resolved_dev = db.serialize_device(row, mask_credentials=True)

    if resolved_dev is not None:
        device_id = int(resolved_dev["id"])
        camera_code = str(resolved_dev.get("code") or camera_code or "")
        if cctv_role is None:
            cctv_role = resolved_dev.get("cctv_role")

    images: list[tuple[str, Any, str | None]] = []
    for index, storage in enumerate(files, start=1):
        image = service.decode_image(storage.read())
        if image is None:
            return jsonify({"error": f"Berkas '{storage.filename}' bukan citra yang valid"}), 400
        label = f"{camera_code}_{index}" if camera_code else f"manual{index}"
        images.append((label, image, cctv_role))
        if camera_code:
            camera_manager.manager.inject_frame(camera_code, image)

    def enabled(name: str, default: str = "1") -> bool:
        return request.args.get(name, default).strip().lower() not in {"0", "false", "off"}

    default_dir = resolved_dev["direction"] if resolved_dev is not None else "IN"
    direction = (request.args.get("direction") or request.form.get("direction") or default_dir).strip().upper()
    if direction not in db.DIRECTIONS:
        direction = "IN"

    raw_obj_det = request.args.get("object_detect")
    if raw_obj_det is None:
        raw_obj_det = request.form.get("object_detect")
    if raw_obj_det is not None and str(raw_obj_det).strip() != "":
        object_detect = str(raw_obj_det).strip().lower() not in {"0", "false", "off"}
    elif resolved_dev is not None:
        object_detect = bool(resolved_dev.get("object_detection_enabled", cctv_role not in ("gate", "gate_plate")))
    else:
        object_detect = cctv_role not in ("gate", "gate_plate")

    fast = enabled("fast", "0")
    result = service.evaluate(
        images,
        source="cctv" if camera_code else "manual",
        persist=request.args.get("persist", "1") != "0",
        persist_only_if_plate=enabled("persist_only_if_plate", "0"),
        plate_enabled=enabled("plate"),
        sticker_enabled=enabled("sticker"),
        fast=fast,
        direction=direction,
        device_id=device_id,
        camera_code=camera_code,
        lane_id=resolved_dev.get("lane_id") if resolved_dev is not None else None,
        object_detect=object_detect,
    )
    return jsonify({**result.as_dict(), "direction": direction})


@bp.post("/api/simulate")
@auth.login_required
@auth.admin_required
def api_simulate() -> Any:
    """Simulasi multi-kamera 2CH / 4CH (IN atau OUT) serta opsi uji Cross-Lane Assist."""
    payload = request.get_json(silent=True) or {}
    plate = (payload.get("plate") or "B 1234 XYZ").strip()
    sticker_code = (payload.get("sticker") or "").strip() or None
    hard = bool(payload.get("hard"))
    mode = str(payload.get("mode") or "4ch").strip().lower()
    direction = str(payload.get("direction") or "IN").strip().upper()
    if direction not in db.DIRECTIONS:
        direction = "IN"
    vehicle = (payload.get("vehicle") or "car").strip().lower()
    if vehicle not in simulate.VEHICLES:
        return jsonify({"error": f"Kelas kendaraan tidak dikenal: {vehicle}"}), 400
    seed = int(payload.get("seed") or 0)
    if mode == "2ch":
        frames = simulate.cctv_pair(plate, sticker_code, seed=seed, hard=hard, vehicle=vehicle)
    else:
        frames = simulate.cctv_quad(
            plate, sticker_code, direction=direction, seed=seed, hard=hard, vehicle=vehicle
        )
    gate_code = "cam_out_gate" if direction == "OUT" else "cam_in_gate"
    dev_row = db.get_device_by_code(gate_code)
    assist = (
        [simulate.assist_frame(plate, sticker_code, seed=seed + 7, vehicle=vehicle)]
        if mode == "assist"
        else None
    )
    result = service.evaluate(
        frames,
        source="cctv",
        direction=direction,
        device_id=int(dev_row["id"]) if dev_row is not None else None,
        camera_code=gate_code,
        lane_id="LANE_OUT" if direction == "OUT" else "LANE_IN",
        assist_frames=assist,
    )
    return jsonify({**result.as_dict(), "direction": direction})


@bp.get("/api/dashboard/summary")
@auth.login_required
def api_dashboard_summary() -> Any:
    """Ringkasan KPI, kesehatan kamera 4CH, antrean satpam, statistik keputusan, dan log terbaru."""
    role = auth.current_role()
    raw_logs = (
        db.list_gate_logs(limit=12, visit_category="CARGO_LOGISTIC")
        if role == "beacukai"
        else db.list_gate_logs(limit=12)
    )
    recent_logs: list[dict[str, Any]] = []
    for row in raw_logs:
        item = dict(row)
        crop = service.find_plate_crop_url(item.get("session_id"))
        snap = item.get("snapshot_url")
        item["plate_crop_url"] = f"/{crop}" if crop else None
        item["snapshot_image_url"] = f"/{snap}" if snap else None
        item["decision_label"] = fusion.DECISION_LABEL.get(item.get("decision") or "", item.get("decision") or "")
        item["decision_alert"] = fusion.DECISION_ALERT.get(item.get("decision") or "", "AMBER")
        recent_logs.append(item)

    pending_rows = service.pending_logs(limit=8) if role in ("admin", "satpam") else []
    stats = db.stats()
    decision_stats = {
        key: int(stats.get(key, 0))
        for key in fusion.DECISION_LABEL
    }
    return jsonify(
        {
            "stats": stats,
            "decision_stats": decision_stats,
            "cameras": camera_manager.manager.statuses(),
            "pending": pending_rows,
            "pending_count": len(pending_rows),
            "recent_logs": recent_logs,
            "decision_labels": fusion.DECISION_LABEL,
            "decision_alerts": fusion.DECISION_ALERT,
            "visit_category_labels": db.VISIT_CATEGORY_LABELS,
            "ocr_backend": ocr.active_backend(),
            "plate_backend": detect_yolo.status(),
            "vehicles": _active_vehicles() if role == "admin" else [],
            "permissions": {
                "is_admin": role == "admin",
                "can_operate": role in ("admin", "satpam"),
                "can_manage_bookings": role in ("admin", "hrga"),
            },
        }
    )


@bp.get("/api/alerts")
@auth.login_required
def api_alerts() -> Any:
    """Polling dashboard: log terbaru + daftar yang menunggu tindakan."""
    role = auth.current_role()
    latest_rows = db.list_gate_logs(limit=1)
    latest_id = int(latest_rows[0]["id"]) if latest_rows else 0
    pending = service.pending_logs(limit=10) if role in ("admin", "satpam") else []
    cameras = camera_manager.manager.statuses()
    camera_signature = "|".join(
        f"{c.get('code', c.get('id'))}:{c.get('live_status', 'OFFLINE')}:{int(bool(c.get('is_active')))}"
        for c in cameras
    )
    return jsonify(
        {
            "pending": pending,
            "pending_count": len(pending),
            "stats": db.stats(),
            "cameras": cameras,
            "camera_signature": camera_signature,
            "latest_id": latest_id,
        }
    )


@bp.get("/api/health")
@auth.login_required
def api_health() -> Any:
    return jsonify(
        {
            "status": "ok",
            "plate_backend": detect_yolo.status(),
            "ocr_backend": ocr.active_backend(),
            "detection_roi": config.DETECTION_ROI,
            "detection_gamma": config.DETECTION_GAMMA,
            "sticker_decoders": sticker.available_decoders(),
            "db": str(config.DB_PATH),
        }
    )


@bp.get("/snapshots/<path:relative>")
@auth.login_required
def snapshot(relative: str) -> Any:
    path = service.snapshot_path(relative)
    if path is None:
        abort(404)
    with path.open("rb") as fh:
        head = fh.read(8)
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        mime = "image/png"
    elif head.startswith(b"\xff\xd8\xff"):
        mime = "image/jpeg"
    else:
        mime = "image/jpeg" if path.suffix.lower() in (".jpg", ".jpeg") else "image/png"
    return send_file(path, mimetype=mime)


@bp.get("/diagnostics/<path:relative>")
@auth.login_required
def diagnostic(relative: str) -> Any:
    path = service.diagnostic_path(relative)
    if path is None:
        abort(404)
    return send_file(path, mimetype="image/jpeg")
