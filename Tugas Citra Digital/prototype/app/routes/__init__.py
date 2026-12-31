"""Registrasi seluruh Flask Blueprints domain (ARCH-01)."""

from __future__ import annotations

from flask import Flask

from . import admin, auth, cameras, dashboard, logs, spa, vehicles

ALL_BLUEPRINTS = (
    auth.bp,
    dashboard.bp,
    logs.bp,
    cameras.bp,
    vehicles.bp,
    admin.bp,
    spa.bp,
)


def register_blueprints(app: Flask) -> None:
    """Daftarkan seluruh blueprint domain ke instance Flask."""
    for bp in ALL_BLUEPRINTS:
        app.register_blueprint(bp)
