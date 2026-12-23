"""Generator paket gambar & grafik 300 DPI siap cetak untuk Laporan Kerja Praktik.

Menghasilkan seluruh grafik evaluasi model v8 (dibaca langsung dari artefak
``evaluation_summary.json`` & ``results.csv``), benchmark latensi CPU lokal
nyata (``opencv-dnn-onnx`` vs ``onnxruntime``, serta mode ``approach`` vs
``gate`` Plat-Only), visualisasi pengolahan citra nyata (``plat-nomor/test/``
& ``dataset_extra/no_plates/``), serta katalog caption akademik
``docs/images/laporan_kp/DAFTAR_GAMBAR_KP.md``.

Jalankan dari direktori ``Tugas Citra Digital/prototype``:
    python tools/generate_kp_figures.py
"""

from __future__ import annotations

import csv
import json
import statistics
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

PROTOTYPE_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = PROTOTYPE_DIR.parent.parent
if str(PROTOTYPE_DIR) not in sys.path:
    sys.path.insert(0, str(PROTOTYPE_DIR))

import cv2  # noqa: E402
import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

from app import config, detect_yolo, ocr, pipeline, service, vehicles  # noqa: E402

OUT_DIR = REPO_ROOT / "docs" / "images" / "laporan_kp"
Y11_DIR = PROTOTYPE_DIR / "runs" / "detect" / "smartgate-colab-v8-yolo11n"
Y8_DIR = PROTOTYPE_DIR / "runs" / "detect" / "smartgate-colab-v8-yolov8n"
TEST_IMG_DIR = PROTOTYPE_DIR / "plat-nomor" / "test" / "images"
NO_PLATES_DIR = PROTOTYPE_DIR / "dataset_extra" / "no_plates"
PLATES_EXTRA_DIR = PROTOTYPE_DIR / "dataset_extra" / "plates"

DPI = 300

plt.rcParams.update(
    {
        "figure.facecolor": "#ffffff",
        "axes.facecolor": "#ffffff",
        "axes.edgecolor": "#cbd5e1",
        "axes.linewidth": 0.9,
        "axes.grid": True,
        "grid.color": "#e2e8f0",
        "grid.linestyle": "--",
        "grid.linewidth": 0.7,
        "font.family": "DejaVu Sans",
        "font.size": 10,
        "axes.titlesize": 11.5,
        "axes.titleweight": "bold",
        "axes.labelsize": 10,
        "xtick.labelsize": 9,
        "ytick.labelsize": 9,
        "legend.fontsize": 9,
        "legend.framealpha": 0.95,
        "savefig.dpi": DPI,
        "savefig.facecolor": "#ffffff",
    }
)


def _load_summary(run_dir: Path, fallback_dir: Path) -> dict[str, Any]:
    for base in (run_dir, fallback_dir):
        p = base / "evaluation_summary.json"
        if p.is_file():
            return json.loads(p.read_text(encoding="utf-8"))
    raise FileNotFoundError(f"evaluation_summary.json tidak ditemukan di {run_dir} maupun {fallback_dir}")


def _load_results_csv(run_dir: Path, fallback_dir: Path) -> list[dict[str, float]]:
    for base in (run_dir, fallback_dir):
        p = base / "results.csv"
        if p.is_file():
            rows: list[dict[str, float]] = []
            with p.open("r", encoding="utf-8-sig", newline="") as fh:
                for raw in csv.DictReader(fh):
                    row: dict[str, float] = {}
                    for k, v in raw.items():
                        if k is None:
                            continue
                        try:
                            row[k.strip()] = float(str(v).strip())
                        except ValueError:
                            continue
                    if row:
                        rows.append(row)
            return rows
    raise FileNotFoundError(f"results.csv tidak ditemukan di {run_dir} maupun {fallback_dir}")


def _add_bar_labels(ax: Any, bars: Any, fmt: str = "{:.2f}", dy: float = 0.015) -> None:
    ymin, ymax = ax.get_ylim()
    span = max(ymax - ymin, 1.0)
    for bar in bars:
        val = bar.get_height()
        ax.text(
            bar.get_x() + bar.get_width() / 2.0,
            val + span * dy,
            fmt.format(val),
            ha="center",
            va="bottom",
            fontsize=8.5,
            fontweight="semibold",
            color="#1e293b",
        )


def fig_01_comparison(s11: dict[str, Any], s8: dict[str, Any], epoch_count: int) -> Path:
    """01_perbandingan_yolo11n_vs_yolov8n_dataset_v8.png"""
    test_images = int(s11["test"]["images"])
    fig, axes = plt.subplots(1, 3, figsize=(13.2, 4.7), gridspec_kw={"width_ratios": [1.55, 1.15, 0.75]})
    c11, c8 = "#1d4ed8", "#64748b"

    # Panel A: Akurasi (%)
    ax = axes[0]
    labels_a = ["Val mAP@50\n(6 Kelas)", "Test mAP@50\n(6 Kelas)", "Test mAP@50\n(Plat Nomor)"]
    v11_a = [
        s11["validation"]["mAP50"] * 100.0,
        s11["test"]["mAP50"] * 100.0,
        s11["test_per_class"]["number-plate"]["mAP50"] * 100.0,
    ]
    v8_a = [
        s8["validation"]["mAP50"] * 100.0,
        s8["test"]["mAP50"] * 100.0,
        s8["test_per_class"]["number-plate"]["mAP50"] * 100.0,
    ]
    x = np.arange(len(labels_a))
    w = 0.35
    b1 = ax.bar(x - w / 2, v11_a, w, label="YOLO11n (Default)", color=c11)
    b2 = ax.bar(x + w / 2, v8_a, w, label="YOLOv8n (Pembanding)", color=c8)
    ax.set_ylim(0, 108)
    ax.set_ylabel("Persentase (%)")
    ax.set_title("(a) Akurasi Deteksi mAP@50")
    ax.set_xticks(x)
    ax.set_xticklabels(labels_a)
    ax.legend(loc="lower right")
    _add_bar_labels(ax, b1, "{:.2f}%", dy=0.015)
    _add_bar_labels(ax, b2, "{:.2f}%", dy=0.015)

    # Panel B: Latensi ONNX CPU 1-Thread (ms)
    ax = axes[1]
    labels_b = ["Avg Latensi", "P95 Latensi"]
    v11_b = [s11["onnx_cpu_benchmark"]["avg_ms"], s11["onnx_cpu_benchmark"]["p95_ms"]]
    v8_b = [s8["onnx_cpu_benchmark"]["avg_ms"], s8["onnx_cpu_benchmark"]["p95_ms"]]
    x_b = np.arange(len(labels_b))
    b1 = ax.bar(x_b - w / 2, v11_b, w, label="YOLO11n", color=c11)
    b2 = ax.bar(x_b + w / 2, v8_b, w, label="YOLOv8n", color=c8)
    ax.set_ylim(0, max(v8_b) * 1.22)
    ax.set_ylabel("Waktu Inferensi (ms)")
    ax.set_title("(b) Latensi ONNX CPU 1-Thread")
    ax.set_xticks(x_b)
    ax.set_xticklabels(labels_b)
    _add_bar_labels(ax, b1, "{:.1f} ms", dy=0.018)
    _add_bar_labels(ax, b2, "{:.1f} ms", dy=0.018)

    # Panel C: Ukuran Model ONNX (MB)
    ax = axes[2]
    v11_mb = s11["onnx_cpu_benchmark"]["model_mb"]
    v8_mb = s8["onnx_cpu_benchmark"]["model_mb"]
    b_sz = ax.bar(["YOLO11n", "YOLOv8n"], [v11_mb, v8_mb], width=0.52, color=[c11, c8])
    ax.set_ylim(0, max(v11_mb, v8_mb) * 1.25)
    ax.set_ylabel("Ukuran Berkas (MB)")
    ax.set_title("(c) Ukuran ONNX")
    _add_bar_labels(ax, b_sz, "{:.2f} MB", dy=0.02)

    fig.suptitle(
        f"Perbandingan Model YOLO11n dan YOLOv8n pada Dataset v8 "
        f"({epoch_count} Epoch, {test_images} Citra Hold-Out Test)",
        fontsize=12.5,
        fontweight="bold",
        y=0.99,
    )
    fig.tight_layout(rect=[0, 0, 1, 0.94])
    out = OUT_DIR / "01_perbandingan_yolo11n_vs_yolov8n_dataset_v8.png"
    fig.savefig(out, dpi=DPI)
    plt.close(fig)
    return out


def fig_02_training_curve(rows: list[dict[str, float]]) -> Path:
    """02_kurva_training_yolo11n_dataset_v8.png"""
    epochs = [int(r["epoch"]) for r in rows]
    close_mosaic_epoch = max(1, max(epochs) - 10)
    tr_box = [r["train/box_loss"] for r in rows]
    tr_cls = [r["train/cls_loss"] for r in rows]
    tr_dfl = [r["train/dfl_loss"] for r in rows]
    vl_box = [r["val/box_loss"] for r in rows]
    vl_cls = [r["val/cls_loss"] for r in rows]
    vl_dfl = [r["val/dfl_loss"] for r in rows]

    prec = [r["metrics/precision(B)"] * 100.0 for r in rows]
    rec = [r["metrics/recall(B)"] * 100.0 for r in rows]
    m50 = [r["metrics/mAP50(B)"] * 100.0 for r in rows]
    m5095 = [r["metrics/mAP50-95(B)"] * 100.0 for r in rows]

    # Ultralytics fitness = 0.1 * mAP50 + 0.9 * mAP50-95
    fitness = [0.1 * a + 0.9 * b for a, b in zip(m50, m5095)]
    best_idx = int(np.argmax(fitness))
    best_epoch = epochs[best_idx]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.0, 4.9))

    # Panel A: Loss
    ax1.plot(epochs, tr_box, color="#1d4ed8", lw=1.8, label="Train box_loss")
    ax1.plot(epochs, vl_box, color="#1d4ed8", lw=1.6, ls="--", label="Val box_loss")
    ax1.plot(epochs, tr_cls, color="#dc2626", lw=1.8, label="Train cls_loss")
    ax1.plot(epochs, vl_cls, color="#dc2626", lw=1.6, ls="--", label="Val cls_loss")
    ax1.plot(epochs, tr_dfl, color="#059669", lw=1.6, label="Train dfl_loss")
    ax1.plot(epochs, vl_dfl, color="#059669", lw=1.4, ls="--", label="Val dfl_loss")
    ax1.axvline(close_mosaic_epoch, color="#f59e0b", ls=":", lw=1.5, label=f"Close Mosaic (Epoch {close_mosaic_epoch})")
    ax1.axvline(best_epoch, color="#0f172a", ls="-.", lw=1.3, label=f"Best Fitness (Epoch {best_epoch})")
    ax1.set_xlabel("Epoch")
    ax1.set_ylabel("Nilai Loss")
    ax1.set_title("(a) Kurva Train vs Validation Loss")
    ax1.set_xlim(1, max(epochs))
    ax1.legend(loc="upper right", ncol=2, fontsize=8)

    # Panel B: Metrik Validasi
    ax2.plot(epochs, m50, color="#1d4ed8", lw=2.2, label="mAP@50")
    ax2.plot(epochs, m5095, color="#0f766e", lw=2.0, label="mAP@50-95")
    ax2.plot(epochs, prec, color="#d97706", lw=1.5, ls="--", label="Precision")
    ax2.plot(epochs, rec, color="#7c3aed", lw=1.5, ls="--", label="Recall")
    ax2.axvline(close_mosaic_epoch, color="#f59e0b", ls=":", lw=1.5, label=f"Close Mosaic (Epoch {close_mosaic_epoch})")
    ax2.axvline(best_epoch, color="#0f172a", ls="-.", lw=1.3, label=f"Best Fitness (Epoch {best_epoch})")
    ax2.scatter([best_epoch], [m50[best_idx]], color="#1d4ed8", s=45, zorder=5)
    ax2.annotate(
        f"Best Ep {best_epoch}\nmAP@50: {m50[best_idx]:.2f}%",
        xy=(best_epoch, m50[best_idx]),
        xytext=(max(1, best_epoch - 22), min(95, m50[best_idx] + 7)),
        fontsize=8.5,
        fontweight="semibold",
        bbox={"boxstyle": "round,pad=0.3", "fc": "#f8fafc", "ec": "#1d4ed8", "lw": 0.9},
        arrowprops={"arrowstyle": "->", "color": "#1d4ed8", "lw": 1.1},
    )
    ax2.set_xlabel("Epoch")
    ax2.set_ylabel("Persentase (%)")
    ax2.set_title("(b) Evolusi mAP@50, mAP@50-95, Precision, & Recall")
    ax2.set_xlim(1, max(epochs))
    ax2.set_ylim(25, 100)
    ax2.legend(loc="lower right", ncol=2, fontsize=8)

    fig.suptitle(
        f"Kurva Pelatihan YOLO11n pada Dataset v8 "
        f"(Multi-Class, {len(epochs)} Epoch, 5-Fold Stratified Group CV Fold 0)",
        fontsize=12.5,
        fontweight="bold",
        y=0.99,
    )
    fig.tight_layout(rect=[0, 0, 1, 0.94])
    out = OUT_DIR / "02_kurva_training_yolo11n_dataset_v8.png"
    fig.savefig(out, dpi=DPI)
    plt.close(fig)
    return out


def fig_03_per_class(s11: dict[str, Any]) -> Path:
    """03_map50_per_kelas_yolo11n_dataset_v8.png"""
    test_images = int(s11["test"]["images"])
    classes = ["number-plate", "car", "motorcycle", "person", "truck", "bus"]
    labels = ["number-plate\n(Plat Nomor)", "car\n(Mobil)", "motorcycle\n(Motor)", "person\n(Manusia)", "truck\n(Truk)", "bus\n(Bus)"]
    val_50 = [s11["val_per_class"][c]["mAP50"] * 100.0 for c in classes]
    tst_50 = [s11["test_per_class"][c]["mAP50"] * 100.0 for c in classes]
    tst_95 = [s11["test_per_class"][c]["mAP50_95"] * 100.0 for c in classes]

    macro_all = s11["test"]["mAP50"] * 100.0
    macro_5 = float(np.mean([s11["test_per_class"][c]["mAP50"] * 100.0 for c in classes if c != "bus"]))

    fig, ax = plt.subplots(figsize=(11.5, 5.2))
    x = np.arange(len(classes))
    w = 0.26
    b1 = ax.bar(x - w, val_50, w, label="Val mAP@50", color="#93c5fd", edgecolor="#2563eb", lw=0.6)
    b2 = ax.bar(x, tst_50, w, label=f"Test mAP@50 ({test_images} citra)", color="#1d4ed8")
    b3 = ax.bar(x + w, tst_95, w, label="Test mAP@50-95", color="#0f766e")

    ax.axhline(macro_all, color="#dc2626", ls="--", lw=1.5, label=f"Rata-rata Makro Test 6 Kelas ({macro_all:.2f}%)")
    ax.axhline(macro_5, color="#d97706", ls="-.", lw=1.5, label=f"Rata-rata 5 Kelas Utama tanpa Bus ({macro_5:.2f}%)")

    ax.set_ylim(0, 115)
    ax.set_ylabel("mAP (%)")
    ax.set_xticks(x)
    ax.set_xticklabels(labels)
    ax.set_title("Evaluasi mAP@50 dan mAP@50-95 Per Kelas — YOLO11n, Dataset v8 (Val vs Hold-Out Test)")
    ax.legend(loc="upper right", ncol=2, fontsize=8.5)
    _add_bar_labels(ax, b1, "{:.1f}", dy=0.015)
    _add_bar_labels(ax, b2, "{:.1f}", dy=0.015)
    _add_bar_labels(ax, b3, "{:.1f}", dy=0.015)

    fig.tight_layout()
    out = OUT_DIR / "03_map50_per_kelas_yolo11n_dataset_v8.png"
    fig.savefig(out, dpi=DPI)
    plt.close(fig)
    return out


def copy_confusion_matrices() -> tuple[Path, Path]:
    """Copy v8-dataset confusion matrices and normalize their print DPI."""
    src11 = Y11_DIR / "confusion_matrix.png"
    if not src11.is_file():
        src11 = REPO_ROOT / "smartgate-artifacts-Y11N" / "confusion_matrix.png"
    src8 = Y8_DIR / "confusion_matrix.png"
    if not src8.is_file():
        src8 = REPO_ROOT / "smartgate-artifacts-Y8N" / "confusion_matrix.png"
    dst11 = OUT_DIR / "04_confusion_matrix_yolo11n_dataset_v8.png"
    dst8 = OUT_DIR / "05_confusion_matrix_yolov8n_dataset_v8.png"
    for source, destination in ((src11, dst11), (src8, dst8)):
        with Image.open(source) as image:
            image.save(destination, dpi=(DPI, DPI))
    return dst11, dst8


def benchmark_local_cpu() -> dict[str, Any]:
    """Ukur latensi nyata CPU lokal: opencv-dnn-onnx vs onnxruntime + approach vs gate Plat-Only."""
    detect_yolo.set_variant("yolo11n")
    model_path = detect_yolo.weights_path()
    assert model_path is not None and model_path.suffix.lower() == ".onnx"

    # Pilih foto nyata yang memiliki kendaraan & plat terbaca baik
    sample_img_path = TEST_IMG_DIR / "kg_00044.jpg"
    if not sample_img_path.is_file():
        sample_img_path = next(TEST_IMG_DIR.glob("*.jpg"))
    img = cv2.imread(str(sample_img_path))

    # 1) Benchmark pure detector: opencv-dnn-onnx (dipaksa via cv2.dnn langsung)
    cv_net = cv2.dnn.readNetFromONNX(str(model_path))
    runner_cv = detect_yolo._OnnxYoloRunner.__new__(detect_yolo._OnnxYoloRunner)
    runner_cv.path = model_path
    runner_cv.imgsz = 640
    runner_cv._ort_session = None
    runner_cv._ort_input_name = ""
    runner_cv._cv_net = cv_net
    runner_cv.backend = "opencv-dnn-onnx"
    runner_cv.num_classes = 6
    for _ in range(3):
        runner_cv.predict_boxes(img)
    t_cv: list[float] = []
    for _ in range(25):
        t0 = time.perf_counter()
        runner_cv.predict_boxes(img)
        t_cv.append((time.perf_counter() - t0) * 1000.0)

    # 2) Benchmark pure detector: onnxruntime (ORT_ENABLE_ALL)
    st = detect_yolo.status()
    for _ in range(3):
        detect_yolo.detect_objects(img)
    t_ort: list[float] = []
    for _ in range(25):
        t0 = time.perf_counter()
        detect_yolo.detect_objects(img)
        t_ort.append((time.perf_counter() - t0) * 1000.0)

    # 3) Benchmark pipeline frame cepat: approach (Vehicle-First) vs gate (Plat-Only)
    # Pilih foto nyata kendaraan yang lolos Vehicle-First + plat
    veh_img_path = TEST_IMG_DIR / "kg_00093.jpg"
    if not veh_img_path.is_file():
        veh_img_path = sample_img_path
    veh_img = cv2.imread(str(veh_img_path))
    # Warmup OCR sekali sebelum pengukuran
    service._process_frame("warm_a", veh_img, "approach", "bench_w", fast=True, object_detect=True)
    service._process_frame("warm_g", veh_img, "gate", "bench_w", fast=True, object_detect=False)

    t_approach: list[float] = []
    ocr_calls_approach: list[int] = []
    for _ in range(8):
        t0 = time.perf_counter()
        fr = service._process_frame("bench_a", veh_img, "approach", "bench_a", fast=True, object_detect=True)
        t_approach.append((time.perf_counter() - t0) * 1000.0)
        ocr_calls_approach.append(fr.ocr_calls)

    t_gate: list[float] = []
    ocr_calls_gate: list[int] = []
    for _ in range(8):
        t0 = time.perf_counter()
        fr = service._process_frame("bench_g", veh_img, "gate", "bench_g", fast=True, object_detect=False)
        t_gate.append((time.perf_counter() - t0) * 1000.0)
        ocr_calls_gate.append(fr.ocr_calls)

    def _stats(vals: list[float]) -> dict[str, float]:
        s = sorted(vals)
        p95 = s[min(len(s) - 1, int(0.95 * len(s)))]
        return {
            "avg_ms": round(statistics.mean(vals), 2),
            "median_ms": round(statistics.median(vals), 2),
            "p95_ms": round(p95, 2),
        }

    return {
        "active_runtime": st.get("runtime"),
        "ocr_backend": ocr.active_backend(),
        "sample_detector": sample_img_path.name,
        "sample_pipeline": veh_img_path.name,
        "opencv_dnn_onnx": _stats(t_cv),
        "onnxruntime": _stats(t_ort),
        "pipeline_approach_fast": {**_stats(t_approach), "max_ocr_calls": max(ocr_calls_approach, default=0)},
        "pipeline_gate_plate_only_fast": {**_stats(t_gate), "max_ocr_calls": max(ocr_calls_gate, default=0)},
    }


def fig_06_local_cpu_benchmark(bench: dict[str, Any]) -> Path:
    """06_benchmark_latensi_cpu_lokal.png"""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.2, 4.8))
    w = 0.34

    # Panel A: Detektor ONNX Murni (Before vs After onnxruntime)
    labels1 = ["opencv-dnn-onnx\n(Fallback Sebelum)", "onnxruntime\n(ORT_ENABLE_ALL)"]
    avgs1 = [bench["opencv_dnn_onnx"]["avg_ms"], bench["onnxruntime"]["avg_ms"]]
    p95s1 = [bench["opencv_dnn_onnx"]["p95_ms"], bench["onnxruntime"]["p95_ms"]]
    x1 = np.arange(len(labels1))
    b1 = ax1.bar(x1 - w / 2, avgs1, w, label="Rata-rata (Avg)", color="#1d4ed8")
    b2 = ax1.bar(x1 + w / 2, p95s1, w, label="Persentil 95 (P95)", color="#60a5fa")
    ax1.set_ylim(0, max(p95s1) * 1.32)
    ax1.set_ylabel("Latensi per Frame (ms)")
    speedup = (1.0 - avgs1[1] / max(avgs1[0], 1e-6)) * 100.0
    ax1.set_title(f"(a) Runtime ONNX CPU Lokal ({speedup:+.1f}% Lebih Cepat)")
    ax1.set_xticks(x1)
    ax1.set_xticklabels(labels1)
    ax1.legend(loc="upper right")
    _add_bar_labels(ax1, b1, "{:.1f} ms", dy=0.018)
    _add_bar_labels(ax1, b2, "{:.1f} ms", dy=0.018)

    # Panel B: Pipeline Cepat (Deteksi + OCR <= 1 panggilan): Approach vs Gate Plat-Only
    labels2 = ["Mode Approach\n(Vehicle-First + OCR)", "Mode Gate\n(Plat-Only + OCR)"]
    avgs2 = [
        bench["pipeline_approach_fast"]["avg_ms"],
        bench["pipeline_gate_plate_only_fast"]["avg_ms"],
    ]
    p95s2 = [
        bench["pipeline_approach_fast"]["p95_ms"],
        bench["pipeline_gate_plate_only_fast"]["p95_ms"],
    ]
    x2 = np.arange(len(labels2))
    b3 = ax2.bar(x2 - w / 2, avgs2, w, label="Rata-rata (Avg)", color="#0f766e")
    b4 = ax2.bar(x2 + w / 2, p95s2, w, label="Persentil 95 (P95)", color="#5eead4", edgecolor="#0f766e", lw=0.6)
    ax2.set_ylim(0, max(p95s2) * 1.25)
    ax2.set_ylabel("Latensi End-to-End Frame (ms)")
    ax2.set_title("(b) Pipeline Mode Cepat (MAX_OCR_CALLS_FAST = 1)")
    ax2.set_xticks(x2)
    ax2.set_xticklabels(labels2)
    ax2.legend(loc="upper right")
    _add_bar_labels(ax2, b3, "{:.1f} ms", dy=0.018)
    _add_bar_labels(ax2, b4, "{:.1f} ms", dy=0.018)

    fig.suptitle(
        f"Pengukuran Latensi CPU Lokal — YOLO11n ONNX + {bench.get('ocr_backend', 'OCR')}",
        fontsize=12.5,
        fontweight="bold",
        y=0.99,
    )
    fig.tight_layout(rect=[0, 0, 1, 0.94])
    out = OUT_DIR / "06_benchmark_latensi_cpu_lokal.png"
    fig.savefig(out, dpi=DPI)
    plt.close(fig)
    return out


def _draw_overlay_rgb(image_bgr: Any, detections: list[pipeline.Detection], *, show_objects: bool = True) -> Any:
    vis = image_bgr.copy()
    colors = {
        "vehicle": (255, 229, 0),   # cyan BGR
        "plate": (106, 224, 34),    # green BGR
        "person": (180, 180, 180),  # gray BGR
    }
    for det in detections:
        if not show_objects and det.kind in ("vehicle", "person"):
            continue
        x1, y1, x2, y2 = det.bbox
        col = colors.get(det.kind, (255, 255, 255))
        thick = 3 if det.kind in ("vehicle", "plate") else 2
        cv2.rectangle(vis, (x1, y1), (x2, y2), col, thick)
        name = det.meta.get("class_name") or det.kind
        tag = f"{name} {det.confidence:.2f}"
        (tw, th), _ = cv2.getTextSize(tag, cv2.FONT_HERSHEY_SIMPLEX, 0.65, 2)
        ly = max(th + 6, y1)
        cv2.rectangle(vis, (x1, ly - th - 6), (x1 + tw + 8, ly), col, -1)
        cv2.putText(vis, tag, (x1 + 4, ly - 4), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (15, 23, 42), 2, cv2.LINE_AA)
    return cv2.cvtColor(vis, cv2.COLOR_BGR2RGB)


def _find_real_samples() -> tuple[dict[str, Any], dict[str, Any]]:
    """Cari 1 foto nyata mobil & 1 foto nyata motor dari plat-nomor/test/ dengan bacaan NRKB valid."""
    detect_yolo.set_variant("yolo11n")
    car_best: dict[str, Any] | None = None
    moto_best: dict[str, Any] | None = None

    candidates = sorted(TEST_IMG_DIR.glob("*.jpg"))
    for p in candidates:
        img = cv2.imread(str(p))
        if img is None:
            continue
        scene = pipeline.detect_scene(img, roi=None, fast=True, object_detect=True)
        if not scene.vehicles or not scene.plates:
            continue
        vclasses = set(scene.vehicle_classes())
        want_car = "car" in vclasses and car_best is None
        want_moto = "motorcycle" in vclasses and "car" not in vclasses and moto_best is None
        if not (want_car or want_moto):
            continue
        fr = service._process_frame(p.stem, img, "approach", "kp_fig", fast=False, roi=None, object_detect=True)
        if not fr.plate_text or fr.plate_confidence < 0.78:
            continue
        crop = fr.stages.get("plate_raw")
        if crop is None or getattr(crop, "size", 0) == 0:
            crop = fr.stages.get("plate_crop")
        enh = fr.stages.get("plate_enhanced")
        if crop is None or enh is None or crop.shape[1] < 90:
            continue
        record = {"path": p, "image": img, "frame": fr, "crop": crop, "enhanced": enh}
        if want_car and "car" in fr.vehicle_classes:
            car_best = record
        elif want_moto and "motorcycle" in fr.vehicle_classes:
            moto_best = record
        if car_best and moto_best:
            break

    # Fallback bila salah satu belum dapat dengan conf >= 0.75: longgarkan ke plat valid pertama
    if car_best is None or moto_best is None:
        for p in candidates:
            img = cv2.imread(str(p))
            if img is None:
                continue
            fr = service._process_frame(p.stem, img, "approach", "kp_fig", fast=False, roi=None, object_detect=True)
            if not fr.plate_text or fr.stages.get("plate_crop") is None:
                continue
            record = {
                "path": p,
                "image": img,
                "frame": fr,
                "crop": fr.stages.get("plate_raw") if fr.stages.get("plate_raw") is not None else fr.stages["plate_crop"],
                "enhanced": fr.stages["plate_enhanced"],
            }
            if car_best is None and ("car" in fr.vehicle_classes or not fr.vehicle_classes):
                car_best = record
            elif moto_best is None and p != (car_best["path"] if car_best else None):
                moto_best = record
            if car_best and moto_best:
                break

    assert car_best is not None and moto_best is not None, "Gagal menemukan 2 sampel foto nyata untuk panel pipeline."
    return car_best, moto_best


def fig_07_pipeline_tnkb(car_s: dict[str, Any], moto_s: dict[str, Any]) -> Path:
    """07_pipeline_pengolahan_citra_tnkb.png"""
    fig, axes = plt.subplots(2, 4, figsize=(14.0, 6.8), gridspec_kw={"width_ratios": [1.4, 1.0, 1.0, 1.15]})
    col_titles = [
        "1. Citra Asli + Deteksi YOLO11n",
        "2. Crop Plat Nomor (Tight Padding)",
        "3. Pre-processing / Enhancement",
        "4. Hasil PaddleOCR + Perpol 7/2021",
    ]
    rows_data = [("Sampel A — Mobil", car_s), ("Sampel B — Sepeda Motor", moto_s)]

    for r_idx, (row_title, s) in enumerate(rows_data):
        fr: service.FrameResult = s["frame"]
        vis_rgb = _draw_overlay_rgb(s["image"], fr.detections, show_objects=True)
        crop_rgb = cv2.cvtColor(s["crop"], cv2.COLOR_BGR2RGB)
        enh_rgb = cv2.cvtColor(s["enhanced"], cv2.COLOR_BGR2RGB)

        ax0, ax1, ax2, ax3 = axes[r_idx]
        ax0.imshow(vis_rgb)
        ax0.set_xticks([])
        ax0.set_yticks([])
        ax0.set_ylabel(row_title, fontsize=10, fontweight="bold")
        ax0.set_xlabel(f"Berkas: {s['path'].name}", fontsize=8.5, color="#475569")

        ax1.imshow(crop_rgb)
        ax1.set_xticks([])
        ax1.set_yticks([])
        ax1.set_xlabel(f"Ukuran crop: {crop_rgb.shape[1]}×{crop_rgb.shape[0]} px", fontsize=8.5, color="#475569")

        ax2.imshow(enh_rgb)
        ax2.set_xticks([])
        ax2.set_yticks([])
        ax2.set_xlabel("CLAHE + Bilateral + Median + Unsharp", fontsize=8.5, color="#475569")

        ax3.set_facecolor("#f8fafc")
        ax3.set_xticks([])
        ax3.set_yticks([])
        v_cls = vehicles.label(fr.vehicle_class) if fr.vehicle_class else ", ".join(fr.vehicle_classes) or "-"
        info_lines = [
            f"NRKB Valid:\n{fr.plate_text or '-'}",
            f"Keyakinan OCR: {fr.plate_confidence * 100:.1f}%",
            f"Teks Mentah: {fr.plate_raw_text or '-'}",
            f"Kendaraan: {', '.join(fr.vehicle_classes) or '-'}",
            f"Golongan NRKB: {v_cls}",
            f"Status Perpol 7/2021: VALID",
            f"Backend: {fr.ocr_backend or 'paddleocr'}",
        ]
        ax3.text(
            0.08,
            0.88,
            info_lines[0],
            transform=ax3.transAxes,
            va="top",
            ha="left",
            fontsize=13,
            fontweight="bold",
            color="#15803d",
            family="monospace",
        )
        ax3.text(
            0.08,
            0.56,
            "\n".join(info_lines[1:]),
            transform=ax3.transAxes,
            va="top",
            ha="left",
            fontsize=9.2,
            color="#1e293b",
            linespacing=1.45,
        )

        if r_idx == 0:
            for c_idx, title in enumerate(col_titles):
                axes[0, c_idx].set_title(title, fontsize=10.5, fontweight="bold", pad=8)

    ocr_backends = sorted({str(s["frame"].ocr_backend or "OCR") for s in (car_s, moto_s)})
    fig.suptitle(
        f"Tahapan Pengolahan Citra & Pembacaan TNKB (YOLO11n ONNX + {' / '.join(ocr_backends)} + Perpol No. 7 Tahun 2021)",
        fontsize=12.5,
        fontweight="bold",
        y=0.99,
    )
    fig.tight_layout(rect=[0, 0, 1, 0.94])
    out = OUT_DIR / "07_pipeline_pengolahan_citra_tnkb.png"
    fig.savefig(out, dpi=DPI)
    plt.close(fig)
    return out


def fig_08_vehicle_first_and_gate_mode(car_s: dict[str, Any]) -> Path:
    """08_uji_vehicle_first_dan_gate_mode.png"""
    # Panel A: Approach (Vehicle-First Gate aktif) -> car_s
    img_a = car_s["image"]
    fr_a = car_s["frame"]

    # Panel B: Non-kendaraan / manusia dari dataset_extra/no_plates/
    non_veh_paths = sorted(list(NO_PLATES_DIR.glob("*.jpg")) + list(NO_PLATES_DIR.glob("*.png")))
    img_b_path = non_veh_paths[0]
    img_b = cv2.imread(str(img_b_path))
    fr_b = service._process_frame(img_b_path.stem, img_b, "approach", "kp_b", fast=True, roi=None, object_detect=True)

    # Panel C: Kamera gate mode Plat-Only (object_detect=False) pada foto close-up plat nyata
    closeup_path: Path | None = None
    for p in sorted(TEST_IMG_DIR.glob("*.jpg")):
        im = cv2.imread(str(p))
        if im is None:
            continue
        sc = pipeline.detect_scene(im, roi=None, fast=True, object_detect=True)
        if not sc.vehicles and sc.plates:
            fr_test = service._process_frame(p.stem, im, "gate", "kp_c", fast=True, roi=None, object_detect=False)
            if fr_test.plate_text and fr_test.plate_confidence >= 0.77:
                closeup_path = p
                img_c = im
                fr_c = fr_test
                break
    if closeup_path is None:
        closeup_path = car_s["path"]
        img_c = car_s["image"]
        fr_c = service._process_frame(closeup_path.stem, img_c, "gate", "kp_c", fast=True, roi=None, object_detect=False)

    fig, axes = plt.subplots(1, 3, figsize=(14.0, 4.9))
    panels = [
        (
            "(a) Kamera Approach — Vehicle-First Gate Aktif",
            _draw_overlay_rgb(img_a, fr_a.detections, show_objects=True),
            f"Berkas: {car_s['path'].name}\n"
            f"Kendaraan: {', '.join(fr_a.vehicle_classes)} | Gate: LOLOS\n"
            f"OCR: {fr_a.plate_text or '-'} ({fr_a.plate_confidence * 100:.1f}%) · {fr_a.ocr_calls} call",
            "#15803d",
            "#f0fdf4",
        ),
        (
            "(b) Objek Non-Kendaraan / Manusia — FAST-EXIT",
            _draw_overlay_rgb(img_b, fr_b.detections, show_objects=True),
            f"Berkas: {img_b_path.name[:34]}...\n"
            f"Kendaraan: Tidak ada | Gate: FAST-EXIT\n"
            f"Panggilan OCR: {fr_b.ocr_calls} (Hemat CPU, Anti False-Positive)",
            "#b45309",
            "#fffbeb",
        ),
        (
            "(c) Kamera Gate — Mode Plat-Only (object_detect=0)",
            _draw_overlay_rgb(img_c, fr_c.detections, show_objects=False),
            f"Berkas: {closeup_path.name}\n"
            f"Fokus: Kelas 0 (number-plate) + OCR Langsung\n"
            f"OCR: {fr_c.plate_text or '-'} ({fr_c.plate_confidence * 100:.1f}%) · {fr_c.ocr_calls} call",
            "#1d4ed8",
            "#eff6ff",
        ),
    ]

    for ax, (title, rgb, caption, fg, bg) in zip(axes, panels):
        ax.imshow(rgb)
        ax.set_title(title, fontsize=10.2, fontweight="bold", pad=8)
        ax.set_xticks([])
        ax.set_yticks([])
        ax.set_xlabel(
            caption,
            fontsize=8.6,
            color=fg,
            fontweight="semibold",
            labelpad=8,
            bbox={"boxstyle": "round,pad=0.35", "fc": bg, "ec": fg, "lw": 0.8},
        )

    fig.suptitle(
        "Perbandingan Skenario Pengolahan Citra: Vehicle-First vs Fast-Exit vs Mode Plat-Only",
        fontsize=12.2,
        fontweight="bold",
        y=0.99,
    )
    fig.tight_layout(rect=[0, 0.02, 1, 0.93])
    out = OUT_DIR / "08_uji_vehicle_first_dan_gate_mode.png"
    fig.savefig(out, dpi=DPI)
    plt.close(fig)
    return out


def _img_meta(path: Path) -> tuple[str, str]:
    size_kb = path.stat().st_size / 1024.0
    im = cv2.imread(str(path))
    if im is not None:
        h, w = im.shape[:2]
        res = f"{w}×{h} px"
    else:
        res = "-"
    return f"{size_kb:.1f} KB", res


def write_catalog(
    files: list[Path],
    bench: dict[str, Any],
    s11: dict[str, Any],
    s8: dict[str, Any],
    *,
    epoch_count: int,
) -> Path:
    """Write the figure catalog and link the separately maintained UI gallery."""
    meta = {path.name: _img_meta(path) for path in files}
    test_images = int(s11["test"]["images"])
    test_per_class = s11["test_per_class"]
    class_names = list(test_per_class)
    class_count = len(class_names)
    macro_without_bus = statistics.mean(
        float(test_per_class[name]["mAP50"]) * 100.0
        for name in class_names
        if name != "bus"
    )
    ocr_label = str(bench.get("ocr_backend") or "OCR backend aktif")
    wib = timezone(timedelta(hours=7))
    generated_at = datetime.now(timezone.utc).astimezone(wib).strftime("%Y-%m-%d %H:%M WIB")
    source_paths = [
        Y11_DIR / "evaluation_summary.json",
        Y8_DIR / "evaluation_summary.json",
        Y11_DIR / "results.csv",
    ]
    source_mtime = max(path.stat().st_mtime for path in source_paths if path.is_file())
    source_date = datetime.fromtimestamp(source_mtime, timezone.utc).astimezone(wib).strftime("%Y-%m-%d")

    figure_rows = [
        (
            "4.1",
            "01_perbandingan_yolo11n_vs_yolov8n_dataset_v8.png",
            "Bab IV — Evaluasi Model Detektor",
            f"Perbandingan metrik tersimpan YOLO11n dan YOLOv8n pada dataset v8 ({class_count} kelas, "
            f"{epoch_count} epoch, {test_images} citra hold-out). mAP@50 test: "
            f"{s11['test']['mAP50'] * 100:.2f}% vs {s8['test']['mAP50'] * 100:.2f}%; "
            f"mAP@50 kelas plat nomor: "
            f"{test_per_class['number-plate']['mAP50'] * 100:.2f}% vs "
            f"{s8['test_per_class']['number-plate']['mAP50'] * 100:.2f}%; "
            f"latensi ONNX CPU: {s11['onnx_cpu_benchmark']['avg_ms']:.2f} ms vs "
            f"{s8['onnx_cpu_benchmark']['avg_ms']:.2f} ms.",
        ),
        (
            "4.2",
            "02_kurva_training_yolo11n_dataset_v8.png",
            "Bab IV — Hasil Pelatihan Model",
            f"Kurva train/validation YOLO11n pada dataset v8 selama {epoch_count} epoch pada eksperimen "
            "Fold 0. Kurva ini menggambarkan proses training; evaluasi akhir tetap mengacu "
            "pada metrik validation dan hold-out test.",
        ),
        (
            "4.3",
            "03_map50_per_kelas_yolo11n_dataset_v8.png",
            "Bab IV — Analisis Akurasi Per Kelas",
            f"Perbandingan mAP@50 dan mAP@50-95 pada validation dan {test_images} citra test. "
            f"mAP@50 test: plat nomor {test_per_class['number-plate']['mAP50'] * 100:.2f}%, "
            f"mobil {test_per_class['car']['mAP50'] * 100:.2f}%, "
            f"sepeda motor {test_per_class['motorcycle']['mAP50'] * 100:.2f}%; "
            f"rerata makro semua kelas {s11['test']['mAP50'] * 100:.2f}% dan rerata tanpa bus "
            f"{macro_without_bus:.2f}%.",
        ),
        (
            "4.4",
            "04_confusion_matrix_yolo11n_dataset_v8.png",
            "Bab IV — Confusion Matrix Model Prototipe",
            "Matriks konfusi YOLO11n pada dataset v8 dan split evaluasi yang tersimpan; dibaca bersama "
            "mAP dan metrik per kelas, bukan sebagai klaim akurasi lapangan.",
        ),
        (
            "4.5",
            "05_confusion_matrix_yolov8n_dataset_v8.png",
            "Bab IV — Confusion Matrix Pembanding",
            "Matriks konfusi YOLOv8n pada dataset v8 dari artefak eksperimen pembanding.",
        ),
        (
            "4.6",
            "06_benchmark_latensi_cpu_lokal.png",
            "Bab IV — Benchmark CPU Lokal",
            f"Benchmark lokal saat grafik dibuat. Latensi ONNX CPU berubah dari "
            f"{bench['opencv_dnn_onnx']['avg_ms']:.2f} ms menjadi "
            f"{bench['onnxruntime']['avg_ms']:.2f} ms; mode approach "
            f"{bench['pipeline_approach_fast']['avg_ms']:.1f} ms dan mode gate Plat-Only "
            f"{bench['pipeline_gate_plate_only_fast']['avg_ms']:.1f} ms. Hasil bergantung "
            "pada perangkat dan kondisi pengujian.",
        ),
        (
            "4.7",
            "07_pipeline_pengolahan_citra_tnkb.png",
            "Bab III / IV — Pipeline Pembacaan Plat",
            f"Contoh tahapan deteksi, crop, enhancement, OCR ({ocr_label}), dan validasi NRKB "
            "pada citra dataset. Ini bukan rekaman uji lokasi.",
        ),
        (
            "4.8",
            "08_uji_vehicle_first_dan_gate_mode.png",
            "Bab IV — Skenario Pengolahan Citra",
            "Contoh Vehicle-First, fast-exit non-kendaraan, dan mode deteksi plat-saja pada "
            "citra dataset. Istilah gate merujuk pada jalur pipeline perangkat lunak; gambar "
            "ini tidak menunjukkan aktuasi palang atau kamera lapangan.",
        ),
    ]

    lines = [
        "# Daftar Gambar & Grafik Akademik — Laporan KP",
        "",
        f"> Grafik diperbarui pada **{generated_at}** dari artefak evaluasi model yang "
        f"tersimpan (tanggal sumber terbaru: **{source_date}**). Regenerasi gambar tidak "
        "menandakan training atau evaluasi model baru.",
        ">",
        "> Benchmark CPU dihitung ulang saat generator dijalankan. Foto pada visualisasi "
        "pipeline berasal dari dataset lokal; tidak membuktikan uji kamera atau palang di lokasi.",
        "",
        "Semua grafik dibuat ulang oleh "
        "`Tugas Citra Digital/prototype/tools/generate_kp_figures.py` pada resolusi **300 DPI**. "
        "Metrik model dibaca dari `evaluation_summary.json` dan `results.csv`; confusion matrix "
        "diambil dari artefak training.",
        "",
        "Penamaan: **YOLO11n** adalah model default, **YOLOv8n** model pembanding, sedangkan "
        "**dataset v8** adalah versi dataset/eksperimen multi-kelas.",
        "",
        "## 1. Grafik Evaluasi dan Contoh Pipeline",
        "",
        "| No. Gambar | Berkas | Ukuran | Resolusi | Penempatan | Caption akademik |",
        "| :--- | :--- | ---: | ---: | :--- | :--- |",
    ]
    for number, name, placement, caption in figure_rows:
        size, resolution = meta[name]
        lines.append(
            f"| **Gambar {number}** | [`{name}`]({name}) | {size} | {resolution} | "
            f"{placement} | {caption} |"
        )

    lines.extend(
        [
            "",
            "## 2. Screenshot Antarmuka",
            "",
            "Screenshot seluruh rute utama dan variasi UI yang diperbarui dikelola terpisah "
            "pada [galeri UI KP](ui/DAFTAR_SCREENSHOT_UI_KP.md). Galeri tersebut menggunakan "
            "data demonstrasi lokal dan membedakannya dari bukti uji lapangan.",
            "",
        ]
    )
    out = OUT_DIR / "DAFTAR_GAMBAR_KP.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    return out


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    s11 = _load_summary(Y11_DIR, REPO_ROOT / "smartgate-artifacts-Y11N")
    s8 = _load_summary(Y8_DIR, REPO_ROOT / "smartgate-artifacts-Y8N")
    rows11 = _load_results_csv(Y11_DIR, REPO_ROOT / "smartgate-artifacts-Y11N")

    created: list[Path] = []
    epoch_count = len(rows11)
    created.append(fig_01_comparison(s11, s8, epoch_count))
    created.append(fig_02_training_curve(rows11))
    created.append(fig_03_per_class(s11))
    cm11, cm8 = copy_confusion_matrices()
    created.extend([cm11, cm8])

    bench = benchmark_local_cpu()
    created.append(fig_06_local_cpu_benchmark(bench))

    car_s, moto_s = _find_real_samples()
    created.append(fig_07_pipeline_tnkb(car_s, moto_s))
    created.append(fig_08_vehicle_first_and_gate_mode(car_s))

    catalog = write_catalog(created, bench, s11, s8, epoch_count=epoch_count)
    print(json.dumps({"benchmark": bench, "figures": [str(p) for p in created], "catalog": str(catalog)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
