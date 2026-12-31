"""App factory Flask ringan (ARCH-01 Blueprints + ARCH-03 Worker Lifecycle).

Seluruh route domain dipisahkan ke paket ``app/routes/``.
"""

from __future__ import annotations

import atexit
import os
import secrets
import threading
from typing import Any

from flask import Flask, abort, jsonify, request, session

from . import auth, camera_manager, config, db, detect_yolo, logging_config, ocr
from .routes import register_blueprints
from .routes.admin import TRAIN_PLOTS, TRAIN_RUN_DIR, training_status
from .routes.auth import (
    LOGIN_MAX_FAILURES,
    LOGIN_WINDOW_SECONDS,
    _clear_login_failures,
    _login_rate_limited,
    _record_login_failure,
)
from .routes.common import csrf_token as _csrf_token
from .routes.vehicles import OWNER_TYPES, VEHICLE_TYPES, _validate_vehicle

_SHUTDOWN_HOOK_REGISTERED = False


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


def _start_background_workers() -> None:
    """Nyalakan worker RTSP 4CH + warmup model di background & daftarkan shutdown hook."""
    global _SHUTDOWN_HOOK_REGISTERED
    camera_manager.manager.reload()
    if not _SHUTDOWN_HOOK_REGISTERED:
        atexit.register(camera_manager.manager.stop_all)
        _SHUTDOWN_HOOK_REGISTERED = True

    def _warmup_models() -> None:
        detect_yolo.available()
        ocr.active_backend()

    threading.Thread(target=_warmup_models, name="sgs-model-warmup", daemon=True).start()


def create_app(*, start_workers: bool = False) -> Flask:
    """Factory aplikasi Flask.

    Parameter ``start_workers`` default ``False`` agar unit test/CLI tidak
    menyalakan thread RTSP/warmup secara diam-diam. ``run.py`` memanggil
    ``create_app(start_workers=True)``.
    """
    config.ensure_dirs()
    logging_config.setup_logging()
    db.init_db()

    saved_variant = db.raw_setting("yolo_variant")
    if saved_variant:
        try:
            detect_yolo.set_variant(saved_variant)
        except ValueError:
            pass

    if start_workers:
        _start_background_workers()

    app = Flask(__name__, template_folder="templates", static_folder="static")
    app.config["MAX_CONTENT_LENGTH"] = config.MAX_UPLOAD_MB * 1024 * 1024
    app.config["SECRET_KEY"] = _secret_key()
    app.config["SESSION_COOKIE_HTTPONLY"] = True
    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
    app.config["SESSION_COOKIE_SECURE"] = os.getenv("SGS_COOKIE_SECURE", "0").strip().lower() in {"1", "true", "yes"}

    @app.after_request
    def security_headers(resp: Any) -> Any:
        """Header keamanan (M3) — CSP menahan XSS & melarang inline script/style."""
        resp.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data:; style-src 'self'"
        )
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["X-Frame-Options"] = "DENY"
        resp.headers["Referrer-Policy"] = "same-origin"
        return resp

    @app.before_request
    def csrf_protect() -> Any:
        """Tolak POST/PUT/PATCH/DELETE tanpa token sesi (H5)."""
        if request.method not in ("POST", "PUT", "PATCH", "DELETE") or auth.current_user() is None:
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

    @app.errorhandler(413)
    def too_large(_: Any) -> Any:
        return jsonify({"error": f"Ukuran unggahan melebihi {config.MAX_UPLOAD_MB} MB"}), 413

    register_blueprints(app)
    return app


__all__ = [
    "LOGIN_MAX_FAILURES",
    "LOGIN_WINDOW_SECONDS",
    "OWNER_TYPES",
    "TRAIN_PLOTS",
    "TRAIN_RUN_DIR",
    "VEHICLE_TYPES",
    "_clear_login_failures",
    "_login_rate_limited",
    "_record_login_failure",
    "_validate_vehicle",
    "create_app",
    "training_status",
]
