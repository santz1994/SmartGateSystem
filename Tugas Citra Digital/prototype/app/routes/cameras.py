"""Blueprint multi-kamera 4CH, pengaturan kamera, test stream, snapshot & MJPEG."""

from __future__ import annotations

import json
from typing import Any

from flask import Blueprint, Response, jsonify, render_template, request

from .. import auth, camera_manager, config, db, ocr, service
from .common import record_audit

bp = Blueprint("cameras", __name__)


@bp.get("/camera")
@auth.login_required
@auth.roles_required("admin", "satpam")
def camera_page() -> str:
    all_cams = camera_manager.manager.statuses()
    active_cams = [c for c in all_cams if c.get("is_active")]
    return render_template(
        "camera.html",
        cameras=active_cams,
        total_cameras=len(all_cams),
        settings=db.settings(),
        visit_categories=db.VISIT_CATEGORIES,
        bc_doc_types=db.BC_DOC_TYPES,
        backend=ocr.active_backend(),
    )


@bp.get("/cameras/settings")
@bp.get("/camera-settings")
@auth.login_required
@auth.admin_required
def camera_settings_page() -> str:
    return render_template(
        "camera_settings.html",
        cameras=camera_manager.manager.statuses(),
        settings=db.settings(),
        backend=ocr.active_backend(),
    )


@bp.get("/api/cameras")
@auth.login_required
def api_list_cameras() -> Any:
    cfg = db.settings()
    return jsonify(
        {
            "cameras": camera_manager.manager.statuses(),
            "global": {
                "motion_gate_enabled": bool(cfg.get("motion_gate_enabled", 1.0) >= 0.5),
                "cross_lane_assist_enabled": bool(cfg.get("cross_lane_assist_enabled", 0.0) >= 0.5),
                "cross_dir_cooldown_seconds": float(
                    cfg.get("cross_dir_cooldown_seconds", config.CROSS_DIR_COOLDOWN_SECONDS)
                ),
            },
        }
    )


@bp.post("/api/cameras/global")
@auth.login_required
@auth.admin_required
def api_update_cameras_global() -> Any:
    payload = request.get_json(silent=True) or {}
    if "motion_gate_enabled" in payload:
        motion_enabled = bool(payload["motion_gate_enabled"])
        db.set_setting("motion_gate_enabled", 1.0 if motion_enabled else 0.0)
        camera_manager.manager.set_motion_gate_enabled(motion_enabled)
    if "cross_lane_assist_enabled" in payload:
        db.set_setting("cross_lane_assist_enabled", 1.0 if bool(payload["cross_lane_assist_enabled"]) else 0.0)
    if "cross_dir_cooldown_seconds" in payload:
        try:
            cd = max(0.0, min(300.0, float(payload["cross_dir_cooldown_seconds"])))
        except (TypeError, ValueError):
            return jsonify({"error": "Cooldown lintas-arah tidak valid."}), 400
        db.set_setting("cross_dir_cooldown_seconds", cd)
    camera_manager.manager.reload()
    cfg = db.settings()
    record_audit(
        "CAMERA_GLOBAL_UPDATE",
        "camera_global",
        "global",
        {
            "motion_gate_enabled": bool(cfg.get("motion_gate_enabled", 1.0) >= 0.5),
            "cross_lane_assist_enabled": bool(cfg.get("cross_lane_assist_enabled", 0.0) >= 0.5),
            "cross_dir_cooldown_seconds": float(
                cfg.get("cross_dir_cooldown_seconds", config.CROSS_DIR_COOLDOWN_SECONDS)
            ),
        },
    )
    return jsonify(
        {
            "ok": True,
            "global": {
                "motion_gate_enabled": bool(cfg.get("motion_gate_enabled", 1.0) >= 0.5),
                "cross_lane_assist_enabled": bool(cfg.get("cross_lane_assist_enabled", 0.0) >= 0.5),
                "cross_dir_cooldown_seconds": float(
                    cfg.get("cross_dir_cooldown_seconds", config.CROSS_DIR_COOLDOWN_SECONDS)
                ),
            },
        }
    )


@bp.post("/api/cameras/<int:device_id>/config")
@bp.route("/api/cameras/<int:device_id>", methods=["PUT", "POST"])
@auth.login_required
@auth.admin_required
def api_update_camera_config(device_id: int) -> Any:
    existing_row = db.get_device(device_id)
    if existing_row is None:
        return jsonify({"error": "Perangkat kamera tidak ditemukan."}), 404
    existing = db.serialize_device(existing_row, mask_credentials=False)
    payload = request.get_json(silent=True) or {}

    name = str(payload.get("name", existing["name"])).strip()
    if not name or len(name) > 120:
        return jsonify({"error": "Nama kamera wajib diisi (maks 120 karakter)."}), 400

    direction = str(payload.get("direction", existing["direction"])).strip().upper()
    if direction not in db.DIRECTIONS:
        return jsonify({"error": f"Arah tidak valid: {direction}"}), 400

    lane_id = str(payload.get("lane_id") or ("LANE_OUT" if direction == "OUT" else "LANE_IN")).strip().upper()
    if lane_id not in db.CAMERA_LANES:
        return jsonify({"error": f"Jalur (lane_id) tidak valid: {lane_id}"}), 400

    cctv_role = str(payload.get("cctv_role", existing["cctv_role"])).strip().lower()
    if cctv_role not in db.CAMERA_ROLES:
        return jsonify({"error": f"Peran kamera tidak valid: {cctv_role}"}), 400

    source_type = str(payload.get("source_type", existing["source_type"])).strip().lower()
    if source_type not in db.CAMERA_SOURCE_TYPES:
        return jsonify({"error": f"Sumber kamera tidak valid: {source_type}"}), 400

    is_active = 1 if bool(payload.get("is_active", existing["is_active"])) else 0
    if "object_detection_enabled" in payload:
        object_detection_enabled = 1 if bool(payload["object_detection_enabled"]) else 0
    else:
        object_detection_enabled = 1 if bool(existing.get("object_detection_enabled", cctv_role not in ("gate", "gate_plate"))) else 0
    try:
        priority = max(1, min(3, int(payload.get("priority", existing["priority"]))))
    except (TypeError, ValueError):
        return jsonify({"error": "Prioritas antrean harus angka 1–3."}), 400

    rtsp_url = db.preserve_masked_rtsp(payload.get("rtsp_url", existing.get("rtsp_url")), existing.get("rtsp_url"))
    sub_rtsp_url = db.preserve_masked_rtsp(
        payload.get("sub_rtsp_url", existing.get("sub_rtsp_url")), existing.get("sub_rtsp_url")
    )
    if source_type == "rtsp" and is_active:
        ok_url, err_url = camera_manager.validate_stream_url(rtsp_url)
        if not ok_url:
            return jsonify({"error": err_url}), 400
        if sub_rtsp_url:
            ok_sub, err_sub = camera_manager.validate_stream_url(sub_rtsp_url)
            if not ok_sub:
                return jsonify({"error": f"Sub-stream: {err_sub}"}), 400

    webcam_device_id = str(payload.get("webcam_device_id", existing.get("webcam_device_id") or "")).strip()[:256]
    assist_code = str(payload.get("assist_source_code") or "").strip() or None
    if assist_code == existing.get("code"):
        return jsonify({"error": "Kamera pendukung assist tidak boleh menunjuk dirinya sendiri."}), 400
    if assist_code and db.get_device_by_code(assist_code) is None:
        return jsonify({"error": f"Kode kamera assist tidak dikenal: {assist_code}"}), 400

    roi_tuple = db.parse_roi(payload.get("roi", payload.get("roi_json", existing.get("roi_json"))))
    db.update_device(
        device_id,
        name=name,
        direction=direction.lower(),
        lane_id=lane_id,
        cctv_role=cctv_role,
        source_type=source_type,
        rtsp_url=rtsp_url,
        sub_rtsp_url=sub_rtsp_url,
        webcam_device_id=webcam_device_id,
        roi_json=json.dumps(list(roi_tuple)),
        priority=priority,
        assist_source_code=assist_code,
        object_detection_enabled=object_detection_enabled,
        is_active=is_active,
        status="DISABLED" if not is_active else existing.get("status", "OFFLINE"),
    )
    camera_manager.manager.reload()
    updated_row = db.get_device(device_id)
    record_audit(
        "CAMERA_CONFIG_UPDATE",
        "gate_device",
        device_id,
        {
            "code": existing.get("code"),
            "source_type": source_type,
            "direction": direction,
            "object_detection_enabled": bool(object_detection_enabled),
            "is_active": bool(is_active),
            "rtsp_url": rtsp_url,
        },
    )
    return jsonify(
        {
            "ok": True,
            "camera": db.serialize_device(updated_row, mask_credentials=True) if updated_row else None,
        }
    )


@bp.post("/api/cameras/<int:device_id>/test")
@auth.login_required
@auth.admin_required
def api_test_camera_stream(device_id: int) -> Any:
    existing_row = db.get_device(device_id)
    if existing_row is None:
        return jsonify({"error": "Perangkat kamera tidak ditemukan."}), 404
    existing = db.serialize_device(existing_row, mask_credentials=False)
    payload = request.get_json(silent=True) or {}
    raw_url = payload.get("rtsp_url")
    target_url = (
        db.preserve_masked_rtsp(raw_url, existing.get("rtsp_url"))
        if raw_url is not None
        else (existing.get("sub_rtsp_url") or existing.get("rtsp_url") or "")
    )
    ok, message, data_url = camera_manager.manager.test_stream(target_url)
    return jsonify({"ok": ok, "message": message, "image_data_url": data_url}), (200 if ok else 400)


@bp.get("/api/cameras/<camera_ref>/snapshot")
@auth.login_required
@auth.roles_required("admin", "satpam")
def api_camera_snapshot(camera_ref: str) -> Any:
    latest = camera_manager.manager.get_latest_frame(camera_ref)
    if latest is None:
        return jsonify({"error": "Belum ada frame tersedia untuk kamera ini."}), 404
    _, frame = latest
    data = service.encode_image(frame, ".jpg")
    return Response(data, mimetype="image/jpeg", headers={"Cache-Control": "no-store"})


@bp.get("/api/cameras/<camera_ref>/stream")
@auth.login_required
@auth.roles_required("admin", "satpam")
def api_camera_stream(camera_ref: str) -> Any:
    return Response(
        camera_manager.manager.mjpeg_generator(camera_ref),
        mimetype="multipart/x-mixed-replace; boundary=frame",
        headers={"Cache-Control": "no-store"},
    )
