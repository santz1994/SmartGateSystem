"""Blueprint autentikasi: /login, /logout, dan rate-limiting login per IP."""

from __future__ import annotations

import time
from typing import Any

from flask import Blueprint, redirect, render_template, request, url_for

from .. import auth
from .common import record_audit

bp = Blueprint("auth", __name__)

LOGIN_MAX_FAILURES = 5
LOGIN_WINDOW_SECONDS = 60.0
_LOGIN_FAILURES: dict[str, list[float]] = {}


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


@bp.get("/login")
def login_page() -> str:
    return render_template("login.html", error=None)


@bp.post("/login")
def login_submit() -> Any:
    client_ip = request.remote_addr or "local"
    username = (request.form.get("username") or "").strip()
    if _login_rate_limited(client_ip):
        record_audit("LOGIN_RATE_LIMITED", "auth", username, {"ip": client_ip}, actor=username or "anonymous", role="")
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
        record_audit("LOGIN_FAILED", "auth", username, {"reason": str(exc)}, actor=username or "anonymous", role="")
        return render_template("login.html", error=str(exc)), 401
    _clear_login_failures(client_ip)
    record_audit("LOGIN_SUCCESS", "auth", username)
    target = request.args.get("next") or ""
    if target.startswith("/") and not target.startswith("//"):
        return redirect(target)
    if auth.current_role() == "beacukai":
        return redirect(url_for("logs.logs_page"))
    return redirect(url_for("dashboard.dashboard"))


@bp.post("/logout")
def logout() -> Any:
    record_audit("LOGOUT", "auth", auth.current_user() or "")
    auth.logout()
    return redirect(url_for("auth.login_page"))
