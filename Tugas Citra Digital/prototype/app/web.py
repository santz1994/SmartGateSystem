"""Aplikasi web Flask: dashboard satpam, HRGA, Bea Cukai, upload foto manual, simulasi CCTV, log.

Sengaja tanpa WebSocket: dashboard melakukan polling ringan ke ``/api/alerts``
tiap 3 detik. Untuk prototipe ini cukup, dan menghilangkan satu dependensi.
"""

from __future__ import annotations

import csv
import io
import os
import re
import secrets
import sqlite3
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from flask import (
    Flask,
    Response,
    abort,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
    session,
    url_for,
)

from . import (
    auth,
    camera_manager,
    config,
    db,
    detect_yolo,
    fusion,
    logging_config,
    ocr,
    service,
    simulate,
    sticker,
    vehicles,
)

VEHICLE_TYPES = ("car", "motorcycle", "truck", "custom")
OWNER_TYPES = ("warga", "karyawan", "tamu")

# Rate-limiting login berbasis memori per IP (SEC-1): maks 5 gagal per 60 detik.
LOGIN_MAX_FAILURES = 5
LOGIN_WINDOW_SECONDS = 60.0
_LOGIN_FAILURES: dict[str, list[float]] = {}
_PLATE_INPUT_RE = re.compile(r"^[A-Z0-9 ]+$")


def _login_rate_limited(remote_addr: str) -> bool:
    """True bila IP telah mencapai batas gagal login dalam jendela aktif."""
    now = time.monotonic()
    key = remote_addr or "local"
    recent = [ts for ts in _LOGIN_FAILURES.get(key, []) if now - ts < LOGIN_WINDOW_SECONDS]
    if recent:
        _LOGIN_FAILURES[key] = recent
    else:
        _LOGIN_FAILURES.pop(key, None)
    return len(recent) >= LOGIN_MAX_FAILURES


def _record_login_failure(remote_addr: str) -> None:
    now = time.monotonic()
    key = remote_addr or "local"
    recent = [ts for ts in _LOGIN_FAILURES.get(key, []) if now - ts < LOGIN_WINDOW_SECONDS]
    recent.append(now)
    _LOGIN_FAILURES[key] = recent


def _clear_login_failures(remote_addr: str) -> None:
    _LOGIN_FAILURES.pop(remote_addr or "local", None)


# Run training YOLO — dipantau halaman /training. Pilih run terbaru otomatis.
def _latest_train_run() -> Path:
    candidates = [
        d.parent for d in config.BASE_DIR.glob("runs/detect/*/results.csv") if d.parent.is_dir()
    ]
    if not candidates:
        return config.BASE_DIR / "runs" / "detect" / "smartgate-colab-v7-yolo11n"
    return max(candidates, key=lambda d: (d / "results.csv").stat().st_mtime)


TRAIN_RUN_DIR = _latest_train_run()
TRAIN_PLOTS = (
    "results.png",
    "labels.jpg",
    "train_batch0.jpg",
    "confusion_matrix_normalized.png",
    "confusion_matrix.png",
)


def _csrf_token() -> str:
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(16)
    return session["csrf"]


def _secret_key() -> str:
    """Kunci sesi: ``SGS_SECRET_KEY`` (produksi) atau file acak persisten (demo)."""
    from_env = os.getenv("SGS_SECRET_KEY", "").strip()
    if from_env:
        return from_env
    path = config.DATA_DIR / "secret_key"
    if path.is_file():
        return path.read_text(encoding="utf-8").strip()
    config.ensure_dirs()
    value = secrets.token_hex(32)
    path.write_text(value, encoding="utf-8")
    return value


def _csv_safe(value: Any) -> str:
    """Cegah CSV formula injection saat berkas dibuka di Microsoft Excel."""
    text = "" if value is None else str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


def _extract_log_filters(args: Any, role: str | None) -> dict[str, str]:
    """Ambil & normalisasi parameter filter log dari query string."""
    visit_category = (args.get("visit_category") or "").strip().upper()
    # Role Bea Cukai default otomatis terfilter ke CARGO_LOGISTIC bila tidak memilih kategori lain.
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


def _query_logs_from_filters(filters: dict[str, str], limit: int = 200) -> list[Any]:
    return db.list_gate_logs(
        limit=limit,
        q=filters["q"] or None,
        direction=filters["direction"] or None,
        visit_category=filters["visit_category"] or None,
        status=filters["status"] or None,
        bc_doc_type=filters["bc_doc_type"] or None,
        date_from=filters["date_from"] or None,
        date_to=filters["date_to"] or None,
    )


def create_app() -> Flask:
    config.ensure_dirs()
    logging_config.setup_logging()
    db.init_db()
    camera_manager.manager.reload()

    try:
        default_variant = os.getenv("SGS_YOLO_VARIANT", "yolo11n").strip() or "yolo11n"
        detect_yolo.set_variant(db.raw_setting("yolo_variant", default_variant))
    except ValueError:
        pass  # nilai tersimpan tidak valid -> pakai default

    import threading

    def _warmup_models() -> None:
        ocr.warmup()
        detect_yolo.available()  # YOLO hangat di awal — scan pertama tidak lambat

    threading.Thread(target=_warmup_models, daemon=True).start()  # model siap sebelum scan pertama

    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = config.MAX_UPLOAD_MB * 1024 * 1024
    app.config["JSON_SORT_KEYS"] = False
    app.secret_key = _secret_key()
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

    # --- Login ----------------------------------------------------------------

    @app.get("/login")
    def login_page() -> str:
        return render_template("login.html", error=None)

    def _audit(action: str, target_type: str = "", target_id: str | int = "", details: dict[str, Any] | None = None, *, actor: str | None = None, role: str | None = None) -> None:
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

    @app.post("/login")
    def login_submit() -> Any:
        client_ip = request.remote_addr or "local"
        username = (request.form.get("username") or "").strip()
        if _login_rate_limited(client_ip):
            _audit("LOGIN_RATE_LIMITED", "auth", username, {"ip": client_ip}, actor=username or "anonymous", role="")
            return (
                render_template(
                    "login.html",
                    error="Terlalu banyak percobaan login gagal. Silakan tunggu 60 detik sebelum mencoba lagi.",
                ),
                429,
            )
        try:
            auth.login(username, request.form.get("password") or "")
        except ValueError as exc:
            _record_login_failure(client_ip)
            _audit("LOGIN_FAILED", "auth", username, {"reason": str(exc)}, actor=username or "anonymous", role="")
            return render_template("login.html", error=str(exc)), 401
        _clear_login_failures(client_ip)
        _audit("LOGIN_SUCCESS", "auth", username)
        target = request.args.get("next") or ""
        if target.startswith("/") and not target.startswith("//"):
            return redirect(target)
        if auth.current_role() == "beacukai":
            return redirect(url_for("logs_page"))
        return redirect(url_for("dashboard"))

    @app.post("/logout")
    def logout() -> Any:
        _audit("LOGOUT", "auth", auth.current_user() or "")
        auth.logout()
        return redirect(url_for("login_page"))

    @app.after_request
    def security_headers(resp: Any) -> Any:
        """Header keamanan (M3) — CSP juga menahan XSS yang lolos escape."""
        resp.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data:; style-src 'self'"
        )
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Referrer-Policy"] = "same-origin"
        return resp

    @app.before_request
    def csrf_protect() -> Any:
        """Tolak POST/PUT/DELETE tanpa token sesi (H5). Anonymous tetap ditolak
        401 oleh login_required — jangan tukar pesan errornya."""
        if request.method not in ("POST", "PUT", "DELETE") or auth.current_user() is None:
            return None
        token = request.form.get("csrf") or request.headers.get("X-CSRF-Token") or ""
        if not secrets.compare_digest(token, session.get("csrf", "")):
            abort(403, "CSRF token invalid")
        return None

    @app.context_processor
    def _inject_auth() -> dict[str, Any]:
        return {
            "auth": auth,
            "csrf_token": _csrf_token(),
            "app_version": config.APP_VERSION,
            "role_labels": auth.ROLE_LABELS,
            "visit_category_labels": db.VISIT_CATEGORY_LABELS,
            "format_dwell": db.format_dwell,
            "show_sticker_ui": config.SHOW_STICKER_UI,
        }

    # --- Halaman --------------------------------------------------------------

    @app.get("/")
    @auth.login_required
    def dashboard() -> Any:
        role = auth.current_role()
        recent_logs = (
            db.list_gate_logs(limit=12, visit_category="CARGO_LOGISTIC")
            if role == "beacukai"
            else db.list_gate_logs(limit=12)
        )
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
            vehicles=_vehicles(),
            is_admin=role == "admin",
            can_operate=role in ("admin", "satpam"),
            can_manage_bookings=role in ("admin", "hrga"),
        )

    @app.get("/upload")
    @auth.login_required
    @auth.roles_required("admin", "satpam")
    def upload_page() -> str:
        return render_template("upload.html", backend=ocr.active_backend())

    @app.get("/logs")
    @auth.login_required
    def logs_page() -> str:
        role = auth.current_role()
        filters = _extract_log_filters(request.args, role)
        rows = _query_logs_from_filters(filters, limit=200)
        inside_vehicles = db.list_inside_vehicles(
            visit_category="CARGO_LOGISTIC" if role == "beacukai" else None,
            limit=100,
        )
        return render_template(
            "logs.html",
            logs=rows,
            inside_vehicles=inside_vehicles,
            labels=fusion.DECISION_LABEL,
            alerts=fusion.DECISION_ALERT,
            filters=filters,
            visit_categories=db.VISIT_CATEGORIES,
            bc_doc_types=db.BC_DOC_TYPES,
            backend=ocr.active_backend(),
        )

    @app.get("/logs/<int:log_id>")
    @auth.login_required
    def log_detail(log_id: int) -> str:
        row = db.get_gate_log(log_id)
        if row is None:
            abort(404)
        log_dict = dict(row)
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
            stages=_stage_files(row["session_id"]),
            backend=ocr.active_backend(),
        )

    @app.get("/camera")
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
            backend=ocr.active_backend(),
        )

    @app.get("/cameras/settings")
    @auth.login_required
    @auth.admin_required
    def camera_settings_page() -> str:
        return render_template(
            "camera_settings.html",
            cameras=camera_manager.manager.statuses(),
            settings=db.settings(),
            backend=ocr.active_backend(),
        )

    @app.get("/audit-logs")
    @auth.login_required
    @auth.admin_required
    def audit_logs_page() -> str:
        return render_template("audit_logs.html", backend=ocr.active_backend())

    @app.get("/training")
    @auth.login_required
    @auth.admin_required
    def training_page() -> str:
        return render_template("training.html", status=training_status(), backend=ocr.active_backend())

    @app.get("/training/plot/<name>")
    @auth.login_required
    @auth.admin_required
    def training_plot(name: str) -> Any:
        if name not in TRAIN_PLOTS:
            abort(404)
        path = TRAIN_RUN_DIR / name
        if not path.is_file():
            abort(404)
        return send_file(path)

    # --- Jadwal / Izin Kendaraan (HRGA & Admin) -------------------------------

    @app.get("/bookings")
    @auth.login_required
    @auth.roles_required("admin", "hrga")
    def bookings_page() -> str:
        status_filter = (request.args.get("status") or "").strip().upper() or None
        return _bookings_page(status_filter=status_filter)

    @app.post("/bookings/save")
    @auth.login_required
    @auth.roles_required("admin", "hrga")
    def bookings_save() -> Any:
        raw_plate = (request.form.get("plate_number") or "").strip().upper()
        fields = {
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
            return _bookings_page(form_data=fields, error=error), 400
        booking_id = db.insert_vehicle_booking(**fields)
        _audit("BOOKING_CREATE", "vehicle_booking", booking_id, {"plate_number": raw_plate, "visit_category": fields["visit_category"]})
        return redirect(url_for("bookings_page"))

    @app.post("/bookings/<int:booking_id>/status")
    @auth.login_required
    @auth.roles_required("admin", "hrga")
    def bookings_status(booking_id: int) -> Any:
        new_status = (request.form.get("status") or "").strip().upper()
        if new_status not in db.BOOKING_STATUSES:
            abort(400)
        db.update_vehicle_booking_status(booking_id, new_status)
        _audit("BOOKING_STATUS", "vehicle_booking", booking_id, {"status": new_status})
        return redirect(url_for("bookings_page"))

    # --- Manajemen kendaraan ---------------------------------------------------

    @app.get("/vehicles")
    @auth.login_required
    @auth.roles_required("admin", "satpam", "hrga")
    def vehicles_page() -> str:
        edit_id = request.args.get("edit", type=int)
        row = db.get_vehicle(edit_id) if (edit_id and auth.current_role() == "admin") else None
        return _vehicles_page(edit=dict(row) if row else None)

    @app.post("/vehicles/save")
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
                    _audit("VEHICLE_UPDATE", "master_vehicle", vehicle_id, {"plate_number": fields["plate_number"], "is_active": fields["is_active"]})
                else:
                    new_vid = db.insert_vehicle(**fields)
                    _audit("VEHICLE_CREATE", "master_vehicle", new_vid, {"plate_number": fields["plate_number"]})
            except sqlite3.IntegrityError:
                error = "Plat nomor atau kode stiker sudah terdaftar."
        if error:
            return _vehicles_page(edit={**fields, "id": vehicle_id}, error=error), 400
        return redirect(url_for("vehicles_page"))

    @app.post("/vehicles/<int:vehicle_id>/delete")
    @auth.login_required
    @auth.admin_required
    def vehicles_delete(vehicle_id: int) -> Any:
        """Hapus kendaraan; bila sudah tercatat di log audit, cukup nonaktifkan
        agar jejak foto & keputusan tidak putus (FK menolak hard delete)."""
        mode = "hard_delete"
        try:
            db.delete_vehicle(vehicle_id)
        except sqlite3.IntegrityError:
            db.update_vehicle(vehicle_id, is_active=0)
            mode = "soft_deactivate"
        _audit("VEHICLE_DELETE", "master_vehicle", vehicle_id, {"mode": mode})
        return redirect(url_for("vehicles_page"))

    # --- API ------------------------------------------------------------------

    @app.post("/api/evaluate")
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
        if cctv_role not in (None, "approach", "gate", "assist"):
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

        # Fast hanya untuk auto scan; unggahan manual & scan simpan-log selalu penuh.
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
        )
        return jsonify({**result.as_dict(), "direction": direction})

    @app.post("/api/simulate")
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

    # --- API Pengaturan & Stream Multi-Kamera 4CH -----------------------------

    @app.get("/api/cameras")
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

    @app.post("/api/cameras/global")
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
        _audit("CAMERA_GLOBAL_UPDATE", "camera_global", "global", {
            "motion_gate_enabled": bool(cfg.get("motion_gate_enabled", 1.0) >= 0.5),
            "cross_lane_assist_enabled": bool(cfg.get("cross_lane_assist_enabled", 0.0) >= 0.5),
            "cross_dir_cooldown_seconds": float(cfg.get("cross_dir_cooldown_seconds", config.CROSS_DIR_COOLDOWN_SECONDS)),
        })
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

    @app.post("/api/cameras/<int:device_id>/config")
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
        import json as _json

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
            roi_json=_json.dumps(list(roi_tuple)),
            priority=priority,
            assist_source_code=assist_code,
            is_active=is_active,
            status="DISABLED" if not is_active else existing.get("status", "OFFLINE"),
        )
        camera_manager.manager.reload()
        updated_row = db.get_device(device_id)
        _audit(
            "CAMERA_CONFIG_UPDATE",
            "gate_device",
            device_id,
            {
                "code": existing.get("code"),
                "source_type": source_type,
                "direction": direction,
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

    @app.post("/api/cameras/<int:device_id>/test")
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

    @app.get("/api/cameras/<camera_ref>/snapshot")
    @auth.login_required
    @auth.roles_required("admin", "satpam")
    def api_camera_snapshot(camera_ref: str) -> Any:
        latest = camera_manager.manager.get_latest_frame(camera_ref)
        if latest is None:
            return jsonify({"error": "Belum ada frame tersedia untuk kamera ini."}), 404
        _, frame = latest
        data = service.encode_image(frame, ".jpg")
        return Response(data, mimetype="image/jpeg", headers={"Cache-Control": "no-store"})

    @app.get("/api/cameras/<camera_ref>/stream")
    @auth.login_required
    @auth.roles_required("admin", "satpam")
    def api_camera_stream(camera_ref: str) -> Any:
        return Response(
            camera_manager.manager.mjpeg_generator(camera_ref),
            mimetype="multipart/x-mixed-replace; boundary=frame",
            headers={"Cache-Control": "no-store"},
        )

    @app.get("/api/logs")
    @auth.login_required
    def api_list_logs() -> Any:
        role = auth.current_role()
        filters = _extract_log_filters(request.args, role)
        limit = min(max(request.args.get("limit", default=100, type=int) or 100, 1), 500)
        rows = _query_logs_from_filters(filters, limit=limit)
        return jsonify({"filters": filters, "count": len(rows), "logs": [dict(r) for r in rows]})

    @app.get("/api/logs/export.csv")
    @auth.login_required
    def api_export_logs_csv() -> Any:
        """Ekspor laporan audit CSV UTF-8 dengan BOM (siap dibuka langsung di Excel)."""
        role = auth.current_role()
        filters = _extract_log_filters(request.args, role)
        rows = _query_logs_from_filters(filters, limit=5000)

        buf = io.StringIO()
        buf.write("\ufeff")  # UTF-8 BOM untuk Microsoft Excel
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
            ]
        )
        for row in rows:
            writer.writerow(
                [
                    _csv_safe(row["id"]),
                    _csv_safe(row["created_at"]),
                    _csv_safe(row["direction"]),
                    _csv_safe(row["visit_category"]),
                    _csv_safe(row["plate_text"] or ""),
                    _csv_safe(row["sticker_code"] or ""),
                    _csv_safe(row["decision"]),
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
                ]
            )

        stamp = datetime.now().strftime("%Y%m%d_%H%M")
        return Response(
            buf.getvalue(),
            mimetype="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="smartgate_logs_{stamp}.csv"',
                "Cache-Control": "no-store",
            },
        )

    @app.post("/api/logs/<int:log_id>/action")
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
            auth.current_user() or "",  # identitas dari sesi server, bukan body (C2)
            str(payload.get("note") or ""),
            metadata=metadata or None,
        )
        if ok:
            act_map = {"bypass": "MANUAL_OVERRIDE", "reject": "REJECTED", "update": "LOG_METADATA_UPDATE"}
            _audit(
                act_map.get(str(payload.get("action", "")), "GUARD_ACTION"),
                "gate_log",
                log_id,
                {"note": str(payload.get("note") or ""), "metadata": metadata},
            )
        return jsonify({"ok": ok, "message": message}), (200 if ok else 400)

    @app.get("/api/audit-logs")
    @auth.login_required
    @auth.admin_required
    def api_audit_logs() -> Any:
        limit = min(max(request.args.get("limit", default=100, type=int) or 100, 1), 500)
        action = (request.args.get("action") or "").strip().upper() or None
        actor = (request.args.get("actor") or "").strip() or None
        rows = db.list_audit_logs(limit=limit, action=action, actor=actor)
        return jsonify({"count": len(rows), "audit_logs": [dict(r) for r in rows]})

    @app.get("/api/alerts")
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

    @app.get("/api/settings")
    @auth.login_required
    @auth.admin_required
    def api_get_settings() -> Any:
        return jsonify(
            {
                **db.settings(),
                "yolo_variant": detect_yolo.current_variant(),
                "yolo_variants": detect_yolo.available_variants(),
            }
        )

    @app.post("/api/settings")
    @auth.login_required
    @auth.admin_required
    def api_set_settings() -> Any:
        payload = request.get_json(silent=True) or {}
        updated: dict[str, Any] = {}
        if "yolo_variant" in payload:
            variant = str(payload.pop("yolo_variant"))
            try:
                detect_yolo.set_variant(variant)
            except ValueError:
                return jsonify({"error": f"Varian model tidak dikenal: {variant}"}), 400
            db.set_setting("yolo_variant", variant)
            updated["yolo_variant"] = variant
        for key, value in payload.items():
            if key not in config.DEFAULTS:
                continue
            try:
                db.set_setting(key, float(value))
                updated[key] = float(value)
            except (TypeError, ValueError):
                return jsonify({"error": f"Nilai tidak valid untuk {key}"}), 400
        if "motion_gate_enabled" in updated:
            camera_manager.manager.set_motion_gate_enabled(updated["motion_gate_enabled"] >= 0.5)
        if updated:
            _audit("SETTINGS_UPDATE", "system_settings", "global", updated)
        return jsonify({"updated": updated, "settings": db.settings()})

    @app.get("/api/health")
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

    @app.get("/snapshots/<path:relative>")
    @auth.login_required
    def snapshot(relative: str) -> Any:
        path = service.snapshot_path(relative)
        if path is None:
            abort(404)
        # Deteksi magic bytes aktual agar header MIME selalu cocok dengan isi berkas
        # (wajib saat X-Content-Type-Options: nosniff aktif, termasuk file stage lama).
        with path.open("rb") as fh:
            head = fh.read(8)
        if head.startswith(b"\x89PNG\r\n\x1a\n"):
            mime = "image/png"
        elif head.startswith(b"\xff\xd8\xff"):
            mime = "image/jpeg"
        else:
            mime = "image/jpeg" if path.suffix.lower() in (".jpg", ".jpeg") else "image/png"
        return send_file(path, mimetype=mime)

    @app.get("/diagnostics/<path:relative>")
    @auth.login_required
    def diagnostic(relative: str) -> Any:
        path = service.diagnostic_path(relative)
        if path is None:
            abort(404)
        return send_file(path, mimetype="image/jpeg")

    @app.errorhandler(413)
    def too_large(_: Any) -> Any:
        return jsonify({"error": f"Ukuran unggahan melebihi {config.MAX_UPLOAD_MB} MB"}), 413

    return app


def _normalize_dt_input(raw: str) -> str:
    """Ubah input HTML datetime-local ('YYYY-MM-DDTHH:MM') menjadi 'YYYY-MM-DD HH:MM:00'."""
    val = raw.strip().replace("T", " ")
    if len(val) == 10:
        return f"{val} 00:00:00"
    if len(val) == 16:
        return f"{val}:00"
    return val


def _validate_plate_input(plate: str) -> str | None:
    if not plate:
        return "Plat nomor wajib diisi."
    if len(plate) > 16 or not _PLATE_INPUT_RE.fullmatch(plate):
        return "Plat nomor maksimal 16 karakter dan hanya boleh berisi huruf, angka, atau spasi."
    return None


def _validate_booking(fields: dict[str, Any]) -> str | None:
    plate_err = _validate_plate_input(fields.get("plate_number") or "")
    if plate_err:
        return plate_err
    _, err = service.validate_log_metadata(fields)
    if err:
        return err
    if not fields.get("valid_from") or not fields.get("valid_until"):
        return "Waktu mulai dan berakhir wajib diisi."
    if fields["valid_from"] > fields["valid_until"]:
        return "Waktu berakhir harus lebih besar dari waktu mulai."
    return None


def _bookings_page(
    form_data: dict[str, Any] | None = None,
    error: str | None = None,
    status_filter: str | None = None,
) -> str:
    return render_template(
        "bookings.html",
        rows=db.list_vehicle_bookings(status=status_filter, limit=200),
        form_data=form_data or {},
        error=error,
        status_filter=status_filter or "",
        visit_categories=db.VISIT_CATEGORIES,
        bc_doc_types=db.BC_DOC_TYPES,
        booking_statuses=db.BOOKING_STATUSES,
        backend=ocr.active_backend(),
    )


def _vehicles() -> list[dict[str, Any]]:
    with db.session() as conn:
        rows = conn.execute(
            "SELECT plate_number, sticker_code, owner_name, owner_type, requires_booking "
            "FROM master_vehicles WHERE is_active = 1 ORDER BY id"
        ).fetchall()
    return [dict(row) for row in rows]


def training_status() -> dict[str, Any]:
    """Status training YOLO dari results.csv run — untuk halaman /training."""
    epochs: list[dict[str, str]] = []
    csv_path = TRAIN_RUN_DIR / "results.csv"
    if csv_path.is_file():
        with csv_path.open(newline="", encoding="utf-8") as fh:
            epochs = [{k.strip(): v.strip() for k, v in row.items()} for row in csv.DictReader(fh)]
    weights = TRAIN_RUN_DIR / "weights" / "best.pt"
    summary: dict[str, Any] = {}
    summary_path = TRAIN_RUN_DIR / "evaluation_summary.json"
    if summary_path.is_file():
        import json

        summary = json.loads(summary_path.read_text(encoding="utf-8"))
    return {
        "run_name": TRAIN_RUN_DIR.name,
        "summary": summary,
        "epochs": epochs,
        "latest": epochs[-1] if epochs else None,
        "plots": [name for name in TRAIN_PLOTS if (TRAIN_RUN_DIR / name).is_file()],
        "weights_ready": weights.is_file(),
        "weights_size_mb": round(weights.stat().st_size / 1e6, 1) if weights.is_file() else 0,
        "variants": detect_yolo.available_variants(),
        "active_variant": detect_yolo.current_variant(),
        "plate_backend": detect_yolo.status(),
    }


def _validate_vehicle(fields: dict[str, Any]) -> str | None:
    plate_err = _validate_plate_input(fields.get("plate_number") or "")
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


def _vehicles_page(edit: dict[str, Any] | None = None, error: str | None = None) -> str:
    return render_template(
        "vehicles.html",
        rows=db.list_vehicles(),
        edit=edit,
        error=error,
        vehicle_types=[(key, vehicles.label(key)) for key in VEHICLE_TYPES],
        vehicle_type_labels={key: vehicles.label(key) for key in VEHICLE_TYPES},
        owner_types=OWNER_TYPES,
        can_edit=auth.current_role() == "admin",
        backend=ocr.active_backend(),
    )


def _stage_files(session_id: str) -> list[dict[str, str]]:
    """Daftar gambar tahap pipeline untuk halaman detail log."""
    folder = config.SNAPSHOT_DIR / session_id / "stages"
    if not folder.is_dir():
        return []
    order = ["original", "clahe", "denoise", "gray", "plate_raw", "plate_crop", "plate_enhanced", "sticker_crop"]
    files = sorted(folder.glob("*.png"))
    files.sort(key=lambda p: (order.index(p.stem.split("_")[-1]) if p.stem.split("_")[-1] in order else 99, p.name))
    return [{"name": p.stem, "url": f"snapshots/{session_id}/stages/{p.name}"} for p in files]
