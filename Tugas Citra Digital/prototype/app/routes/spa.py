"""Blueprint penyajian SPA React + Vite terkompilasi di bawah /app/*."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from flask import Blueprint, abort, jsonify, redirect, send_from_directory

from .. import config

bp = Blueprint("spa", __name__)


def _spa_dir() -> Path:
    return config.BASE_DIR / "app" / "static" / "spa"


@bp.get("/app")
def spa_root_redirect() -> Any:
    return redirect("/app/", code=301)


@bp.get("/app/assets/<path:filename>")
def spa_assets(filename: str) -> Any:
    assets_dir = _spa_dir() / "assets"
    if not assets_dir.is_dir():
        abort(404)
    resp = send_from_directory(assets_dir, filename)
    resp.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    return resp


@bp.get("/app/")
@bp.get("/app/<path:subpath>")
def spa_index(subpath: str = "") -> Any:
    spa_dir = _spa_dir()
    if subpath:
        candidate = (spa_dir / subpath).resolve()
        try:
            candidate.relative_to(spa_dir.resolve())
        except ValueError:
            abort(404)
        if candidate.is_file():
            resp = send_from_directory(spa_dir, subpath)
            resp.headers["Cache-Control"] = "no-cache"
            return resp

    index_file = spa_dir / "index.html"
    if not index_file.is_file():
        return (
            jsonify(
                {
                    "error": "Frontend SPA belum dibangun. Jalankan 'npm run build' di folder frontend/."
                }
            ),
            503,
        )
    resp = send_from_directory(spa_dir, "index.html")
    resp.headers["Cache-Control"] = "no-cache"
    return resp
