"""Blueprint administrasi sistem: /training, /audit-logs, /api/audit-logs, /api/settings."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

from flask import Blueprint, abort, jsonify, render_template, request, send_file

from .. import auth, camera_manager, config, db, detect_yolo, ocr
from .common import record_audit

bp = Blueprint("admin", __name__)


ARTIFACT_DIR_BY_VARIANT: dict[str, str] = {
    "yolo11n": "smartgate-artifacts-Y11N",
    "yolov8n": "smartgate-artifacts-Y8N",
}


def _active_train_run_dir() -> Path:
    """Pilih direktori run aktif milik varian YOLO terpilih secara dinamis."""
    variant = detect_yolo.current_variant()
    v8_run = config.BASE_DIR / "runs" / "detect" / f"smartgate-colab-v8-{variant}"
    if (v8_run / "results.csv").is_file() or (v8_run / "evaluation_summary.json").is_file():
        return v8_run

    art_name = ARTIFACT_DIR_BY_VARIANT.get(variant)
    if art_name:
        art_dir = config.REPO_ROOT / art_name
        if (art_dir / "results.csv").is_file() or (art_dir / "evaluation_summary.json").is_file():
            return art_dir

    candidates = [
        d.parent for d in config.BASE_DIR.glob("runs/detect/*/results.csv") if d.parent.is_dir()
    ]
    if candidates:
        return max(candidates, key=lambda d: (d / "results.csv").stat().st_mtime)
    return config.BASE_DIR / "runs" / "detect" / "smartgate-colab-v8-yolo11n"


# Dipertahankan untuk kompatibilitas impor lama (app/web.py); endpoint selalu
# memanggil _active_train_run_dir() secara dinamis per request.
TRAIN_RUN_DIR = _active_train_run_dir()
TRAIN_PLOTS = (
    "results.png",
    "labels.jpg",
    "train_batch0.jpg",
    "confusion_matrix_normalized.png",
    "confusion_matrix.png",
)


def training_status() -> dict[str, Any]:
    """Status training YOLO dari results.csv run varian aktif — untuk halaman /training."""
    run_dir = _active_train_run_dir()
    epochs: list[dict[str, str]] = []
    csv_path = run_dir / "results.csv"
    if csv_path.is_file():
        with csv_path.open(newline="", encoding="utf-8") as fh:
            epochs = [{k.strip(): v.strip() for k, v in row.items()} for row in csv.DictReader(fh)]

    weights = next(
        (p for p in (run_dir / "weights" / "best.pt", run_dir / "best.pt") if p.is_file()),
        run_dir / "weights" / "best.pt",
    )
    onnx_weights = next(
        (p for p in (run_dir / "weights" / "best.onnx", run_dir / "best.onnx") if p.is_file()),
        run_dir / "weights" / "best.onnx",
    )
    summary: dict[str, Any] = {}
    summary_path = run_dir / "evaluation_summary.json"
    if summary_path.is_file():
        summary = json.loads(summary_path.read_text(encoding="utf-8"))
    return {
        "run_name": run_dir.name,
        "summary": summary,
        "epochs": epochs,
        "latest": epochs[-1] if epochs else None,
        "plots": [name for name in TRAIN_PLOTS if (run_dir / name).is_file()],
        "weights_ready": weights.is_file(),
        "weights_size_mb": round(weights.stat().st_size / 1e6, 2) if weights.is_file() else 0.0,
        "onnx_ready": onnx_weights.is_file(),
        "onnx_size_mb": round(onnx_weights.stat().st_size / 1e6, 2) if onnx_weights.is_file() else 0.0,
        "variants": detect_yolo.available_variants(),
        "active_variant": detect_yolo.current_variant(),
        "plate_backend": detect_yolo.status(),
        "model_info": detect_yolo.model_info(),
    }


@bp.get("/audit-logs")
@auth.login_required
@auth.admin_required
def audit_logs_page() -> str:
    return render_template("audit_logs.html", backend=ocr.active_backend())


@bp.get("/api/audit-logs")
@auth.login_required
@auth.admin_required
def api_audit_logs() -> Any:
    limit = min(max(request.args.get("limit", default=100, type=int) or 100, 1), 500)
    action = (request.args.get("action") or "").strip().upper() or None
    actor = (request.args.get("actor") or "").strip() or None
    rows = db.list_audit_logs(limit=limit, action=action, actor=actor)
    return jsonify({"count": len(rows), "audit_logs": [dict(r) for r in rows]})


@bp.get("/training")
@auth.login_required
@auth.admin_required
def training_page() -> str:
    return render_template("training.html", status=training_status(), backend=ocr.active_backend())


@bp.get("/api/training/summary")
@auth.login_required
@auth.admin_required
def api_training_summary() -> Any:
    status = training_status()
    plot_urls = [{"name": name, "url": f"/training/plot/{name}"} for name in status["plots"]]
    return jsonify(
        {
            **status,
            "plot_urls": plot_urls,
            "ocr_backend": ocr.active_backend(),
        }
    )


@bp.get("/training/plot/<name>")
@auth.login_required
@auth.admin_required
def training_plot(name: str) -> Any:
    if name not in TRAIN_PLOTS:
        abort(404)
    path = _active_train_run_dir() / name
    if not path.is_file():
        abort(404)
    return send_file(path)


@bp.get("/api/settings")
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


@bp.post("/api/settings")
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
        record_audit("SETTINGS_UPDATE", "system_settings", "global", updated)
    return jsonify({"updated": updated, "settings": db.settings()})
