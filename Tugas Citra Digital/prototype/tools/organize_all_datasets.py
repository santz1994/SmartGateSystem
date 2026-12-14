#!/usr/bin/env python3
"""Organisasi rekursif + pembersihan seluruh foto dataset prototipe Smart Gate.

Alat ini memindai **secara rekursif** seluruh foto/gambar dataset, menganalisisnya
(kualitas OpenCV, hash SHA-256, label ``.txt`` existing, deteksi COCO nyata, dan
opsional bobot plat v7), lalu **memindahkan** (mode ``move`` — tidak menduplikasi
ruang disk) ke struktur folder kategori yang siap diaudit penguji.

Sumber yang dipindai
--------------------
* ``plat-nomor/`` — ``train``, ``valid``, ``distractors`` dan subfolder lain
* ``datasets/`` (bila ada)
* ``dataset_extra/`` — **KECUALI** ``ocr_reference/`` (ground-truth OCR khusus,
  cukup diaudit/dilaporkan, ``label.csv`` tidak boleh disentuh) dan ``SOURCES.md``
* ``dataset_merged/`` — foto berguna diserap, lalu folder usangnya dikirim ke
  Recycle Bin

**Dikecualikan penuh:** ``data/`` (runtime: ``smartgate.db``, ``logs/``,
``snapshots/``, ``diag/``, ``samples/``), ``runs/``, ``.venv/``,
``__pycache__/``.

**Holdout test dijaga terpisah.** Foto di ``plat-nomor/test/`` hanya diaudit dan
dikategorikan secara terpisah di tempatnya, **TIDAK PERNAH** dicampur ke pool
training 5-Fold agar tidak terjadi *data leakage* dan benchmark v7 vs v8 tetap
*apple-to-apple*.

Struktur tujuan
---------------
::

    plat-nomor/categorized/
      kendaraan/mobil/{images,labels}       (car)
      kendaraan/motor/{images,labels}       (motorcycle)
      kendaraan/truk/{images,labels}        (truck)
      kendaraan/bus/{images,labels}         (bus)
      plat_nomor/{images,labels}            (close-up plat tanpa bodi kendaraan)
      non_kendaraan/manusia/{images,labels} (manusia -> label hanya 5 person)
      non_kendaraan/pohon_dinding/{images,labels} (background -> label kosong)
      train.txt  val.txt  test.txt           (manifest untuk data_v8_multiclass.yaml)
      organize_report.json                  (laporan audit lengkap)

Pemakaian::

    python tools/organize_all_datasets.py --dry-run     # statistik saja
    python tools/organize_all_datasets.py --apply       # eksekusi nyata
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import time
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Sequence

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

IMG_EXTS = (".jpg", ".jpeg", ".png", ".bmp", ".webp")

# Skema 6 kelas v8 — harus sama dengan plat-nomor/data_v8_multiclass.yaml
PLATE_CLASS_ID = 0
VEHICLE_CLASS_IDS = (1, 2, 3, 4)
PERSON_CLASS_ID = 5
SGS_CLASS_NAMES = ("number-plate", "car", "motorcycle", "bus", "truck", "person")
COCO_TO_SGS = {2: 1, 3: 2, 5: 3, 7: 4, 0: 5}

# Ambang containment — SAMBUNGKAN dengan app/pipeline.py & app/config.py
CONTAINMENT_OVERLAP_MIN = 0.65
CONTAINMENT_CENTER_MARGIN = 0.05

# --- Kriteria gambar TIDAK SESUAI (otomatis dihapus) ------------------------
MIN_WIDTH = 80
MIN_HEIGHT = 40
MIN_SHARPNESS = 10.0        # Laplacian variance
MIN_BRIGHTNESS = 12.0       # ekstrem gelap
MAX_BRIGHTNESS = 245.0      # ekstrem terang/polos
MAX_DIAGRAM_COLORS = 20     # kuantisasi warna -> indikasi diagram/non-foto
MAX_FLAT_FRACTION = 0.70    # fraksi warna dominan -> indikasi diagram

# Folder tujuan per kelas kendaraan v8
VEHICLE_DIR: dict[int, str] = {
    1: "kendaraan/mobil",     # car
    2: "kendaraan/motor",     # motorcycle
    3: "kendaraan/bus",       # bus
    4: "kendaraan/truk",      # truck
}
VEHICLE_LABEL_ID: dict[str, int] = {
    "kendaraan/mobil": 1,
    "kendaraan/motor": 2,
    "kendaraan/bus": 3,
    "kendaraan/truk": 4,
}
DEST_CAMPURAN = "kendaraan/campuran"
DEST_PLATE = "plat_nomor"
DEST_PERSON = "non_kendaraan/manusia"
DEST_BACKGROUND = "non_kendaraan/pohon_dinding"

CATEGORY_DIRS: tuple[str, ...] = (
    "kendaraan/mobil",
    "kendaraan/motor",
    "kendaraan/truk",
    "kendaraan/bus",
    DEST_CAMPURAN,
    DEST_PLATE,
    DEST_PERSON,
    DEST_BACKGROUND,
)

# Kategori audit (dipakai laporan & unit test)
CATEGORY_PLATE_IN_VEHICLE = "plate_inside_vehicle"
CATEGORY_VEHICLE_ONLY = "vehicle_only"
CATEGORY_PLATE_CLOSEUP = "plate_closeup"
CATEGORY_PLATE_OUTSIDE = "plate_outside"
CATEGORY_PERSON = "person"
CATEGORY_BACKGROUND = "background"

EXCLUDE_DIRS: frozenset[str] = frozenset(
    {"data", "runs", ".venv", "venv", "__pycache__", ".git", ".mypy_cache", ".pytest_cache"}
)


# --- Utilitas berkas --------------------------------------------------------

def is_image(path: Path) -> bool:
    return path.is_file() and path.suffix.lower() in IMG_EXTS


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def label_path_for(image_path: Path) -> Path:
    """Path label YOLO standar untuk sebuah gambar (``../labels/<stem>.txt``)."""
    parent = image_path.parent
    if parent.name == "images":
        return parent.parent / "labels" / f"{image_path.stem}.txt"
    return parent / "labels" / f"{image_path.stem}.txt"


def parse_label_file(label_path: Path) -> tuple[list[tuple[float, float, float, float]], set[int]]:
    """Baca label YOLO -> (kotak plat xyxy ternormalisasi, himpunan kelas)."""
    plates: list[tuple[float, float, float, float]] = []
    classes: set[int] = set()
    if not label_path.is_file():
        return plates, classes
    for raw in label_path.read_text(encoding="utf-8", errors="replace").splitlines():
        parts = raw.strip().split()
        if len(parts) != 5:
            continue
        try:
            class_id = int(float(parts[0]))
            cx, cy, bw, bh = (float(v) for v in parts[1:])
        except ValueError:
            continue
        if bw <= 0 or bh <= 0:
            continue
        classes.add(class_id)
        if class_id == PLATE_CLASS_ID:
            plates.append((cx - bw / 2, cy - bh / 2, cx + bw / 2, cy + bh / 2))
    return plates, classes


# --- Kualitas citra (OpenCV) ------------------------------------------------

def assess_quality(image_bgr: Any) -> dict[str, Any]:
    """Ukur dimensi, ketajaman, kecerahan, dan jumlah warna sebuah citra.

    Penghitungan warna memakai **citra sampel maksimum 256×256** dan pengemasan
    RGB ke satu bilangan bulat (``np.unique`` 1-D). Memakai ``np.unique(axis=0)``
    pada seluruh piksel foto beresolusi penuh membuat pemindaian menjadi
    ~1,6 detik/gambar; pendekatan ini memangkasnya menjadi hitungan milidetik.
    """
    import cv2
    import numpy as np

    if image_bgr is None or getattr(image_bgr, "size", 0) == 0:
        return {"readable": False, "width": 0, "height": 0, "sharpness": 0.0,
                "mean_brightness": 0.0, "unique_colors": 0, "dominant_fraction": 0.0,
                "flat_fraction": 0.0}
    height, width = image_bgr.shape[:2]
    gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)
    sharpness = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    mean_brightness = float(np.mean(gray))

    sample = cv2.resize(
        image_bgr,
        (min(256, width), min(256, height)),
        interpolation=cv2.INTER_AREA if (width > 256 or height > 256) else cv2.INTER_NEAREST,
    )
    # Kuantisasi 8 level per kanal (3 bit) lalu kemas ke satu integer 1-D.
    quantized = (sample.astype(np.int32) >> 5)
    packed = (quantized[:, :, 0] << 6) | (quantized[:, :, 1] << 3) | quantized[:, :, 2]
    colors, counts = np.unique(packed, return_counts=True)

    # Frasi piksel "datar" (Laplacian ~0) — pembeda andal antara FOTO nyata
    # (tekstur/noise di mana-mana) dan DIAGRAM/render (bidang warna polos besar).
    # Menghitung warna saja TIDAK cukup: foto grayscale nyata hanya menghasilkan
    # sedikit warna packed tetapi tetap bertekstur.
    small_gray = cv2.resize(
        gray, (min(192, width), min(192, height)),
        interpolation=cv2.INTER_AREA if (width > 192 or height > 192) else cv2.INTER_NEAREST,
    ).astype(np.float32)
    lap = cv2.Laplacian(small_gray, cv2.CV_32F)
    flat_fraction = float(np.mean(np.abs(lap) < 0.75))

    return {
        "readable": True,
        "width": int(width),
        "height": int(height),
        "sharpness": sharpness,
        "mean_brightness": mean_brightness,
        "unique_colors": int(len(colors)),
        "dominant_fraction": float(counts.max() / max(counts.sum(), 1)),
        "flat_fraction": flat_fraction,
    }


def is_unsuitable(diag: dict[str, Any]) -> str | None:
    """Kembalikan alasan menghapus gambar, atau ``None`` bila layak pakai.

    Kriteria (Tahap 2): korup/0 byte, resolusi terlalu kecil, buram/gelap/polos
    ekstrem, atau diagram/non-foto.
    """
    if not diag.get("readable", False):
        return "korup / tidak bisa dibaca OpenCV"
    if diag["width"] <= 0 or diag["height"] <= 0:
        return "dimensi tidak valid"
    if diag["width"] < MIN_WIDTH or diag["height"] < MIN_HEIGHT:
        return f"resolusi terlalu kecil ({diag['width']}x{diag['height']} < {MIN_WIDTH}x{MIN_HEIGHT})"
    if diag["sharpness"] < MIN_SHARPNESS:
        return f"buram/polos (Laplacian {diag['sharpness']:.2f} < {MIN_SHARPNESS})"
    if diag["mean_brightness"] < MIN_BRIGHTNESS:
        return f"ekstrem gelap (kecerahan {diag['mean_brightness']:.1f})"
    if diag["mean_brightness"] > MAX_BRIGHTNESS:
        return f"ekstrem terang/polos (kecerahan {diag['mean_brightness']:.1f})"
    if diag["unique_colors"] <= 2:
        return f"hanya {diag['unique_colors']} warna (citra polos/sintetis)"
    if is_diagram_metrics(diag):
        return (
            f"diagram/non-foto (datar {diag['flat_fraction']:.0%}, "
            f"{diag['unique_colors']} warna)"
        )
    return None


def is_diagram_metrics(diag: dict[str, Any]) -> bool:
    """Deteksi diagram/vektor/render (bukan foto) dari metrik **flatness**.

    Foto nyata bertekstur (noise sensor, gradasi, tepi halus) sehingga fraksi
    piksel datarnya rendah (biasanya < 20%). Diagram/render memiliki bidang
    warna polos besar sehingga fraksinya tinggi (> 50%). Mengandalkan jumlah
    warna saja keliru — foto grayscale nyata juga hanya punya sedikit warna.
    """
    return float(diag.get("flat_fraction", 0.0)) > 0.50 and diag["unique_colors"] <= 64


def is_likely_diagram(image_bgr: Any) -> bool:
    """Uji cepat: citra sangat rata/bersih -> kemungkinan diagram, bukan foto."""
    diag = assess_quality(image_bgr)
    return diag.get("readable", False) and is_diagram_metrics(diag)


# --- Geometri containment (sama dengan runtime) -----------------------------

def _area(box: Iterable[float]) -> float:
    x1, y1, x2, y2 = box
    return max(x2 - x1, 0.0) * max(y2 - y1, 0.0)


def containment_ratio(plate_box: tuple[float, ...], vehicle_box: tuple[float, ...]) -> float:
    """``intersection_area / plate_area`` — identik dengan ``app/pipeline.py``."""
    px1, py1, px2, py2 = plate_box
    vx1, vy1, vx2, vy2 = vehicle_box
    ix = max(min(px2, vx2) - max(px1, vx1), 0.0)
    iy = max(min(py2, vy2) - max(py1, vy1), 0.0)
    plate_area = _area(plate_box)
    return (ix * iy) / plate_area if plate_area > 0 else 0.0


def center_inside(plate_box: tuple[float, ...], vehicle_box: tuple[float, ...],
                  margin: float = CONTAINMENT_CENTER_MARGIN) -> bool:
    """Pusat plat di dalam bbox kendaraan + toleransi margin 5%."""
    px1, py1, px2, py2 = plate_box
    cx, cy = (px1 + px2) / 2.0, (py1 + py2) / 2.0
    vx1, vy1, vx2, vy2 = vehicle_box
    mx, my = (vx2 - vx1) * margin, (vy2 - vy1) * margin
    return (vx1 - mx) <= cx <= (vx2 + mx) and (vy1 - my) <= cy <= (vy2 + my)


def plate_inside_vehicle(plate_box: tuple[float, ...], vehicle_boxes: Iterable[tuple[float, ...]]) -> bool:
    for vehicle_box in vehicle_boxes:
        if containment_ratio(plate_box, vehicle_box) >= CONTAINMENT_OVERLAP_MIN:
            return True
        if center_inside(plate_box, vehicle_box):
            return True
    return False


def dominant_vehicle_class(
    plate_boxes: Sequence[tuple[float, ...]],
    vehicles: Sequence[dict[str, Any]],
    size: tuple[int, int],
) -> int | None:
    """Kelas kendaraan dominan = yang paling membungkus kotak plat.

    Bila tidak ada plat, jatuh ke kendaraan berbbox terbesar. Mengembalikan
    ``class_id`` v8 (1 car, 2 motorcycle, 3 bus, 4 truck) atau ``None``.
    """
    if not vehicles:
        return None
    width, height = size
    if width <= 0 or height <= 0 or not plate_boxes:
        biggest = max(vehicles, key=lambda v: _area(v["bbox"]))
        return int(biggest["class_id"])

    best_id: int | None = None
    best_key: tuple[float, float] | None = None
    for vehicle in vehicles:
        vx1, vy1, vx2, vy2 = vehicle["bbox"]
        vehicle_px = (vx1, vy1, vx2, vy2)
        total = 0.0
        for px1, py1, px2, py2 in plate_boxes:
            plate_px = (px1 * width, py1 * height, px2 * width, py2 * height)
            total += containment_ratio(plate_px, vehicle_px)
        # Skor: irisan terbesar dulu; bila seri, kendaraan TERKECIL menang —
        # itulah yang benar-benar membawa plat (paling spesifik), bukan bus
        # besar yang kebetulan berada di belakangnya.
        key = (total, -_area(vehicle_px))
        if best_key is None or key > best_key:
            best_key = key
            best_id = int(vehicle["class_id"])
    return best_id


# --- Klasifikasi kategori ---------------------------------------------------

def classify_photo(
    plate_boxes: Sequence[tuple[float, float, float, float]],
    label_classes: set[int],
    detected: dict[str, Any],
    *,
    has_label_file: bool,
) -> tuple[str, str]:
    """Tentukan kategori audit + folder tujuan fisik.

    Mengembalikan ``(category, destination_subpath)``.
    """
    plates = list(plate_boxes)
    vehicles = list(detected.get("vehicles", []))
    persons = list(detected.get("persons", []))
    width, height = detected.get("size", (0, 0))

    if not has_label_file:
        plates = []
        label_classes = set()

    if plates:
        vehicle_boxes = [tuple(v["bbox"]) for v in vehicles]
        if vehicles and width > 0 and height > 0:
            inside = False
            for px1, py1, px2, py2 in plates:
                plate_px = (px1 * width, py1 * height, px2 * width, py2 * height)
                if plate_inside_vehicle(plate_px, vehicle_boxes):
                    inside = True
                    break
            if inside:
                dom = dominant_vehicle_class(plates, vehicles, (width, height))
                return CATEGORY_PLATE_IN_VEHICLE, VEHICLE_DIR.get(dom, "kendaraan/mobil")
            return CATEGORY_PLATE_OUTSIDE, DEST_PLATE
        if persons and not vehicles:
            return CATEGORY_PERSON, DEST_PERSON
        return CATEGORY_PLATE_CLOSEUP, DEST_PLATE

    if vehicles:
        dom = dominant_vehicle_class([], vehicles, (width, height))
        return CATEGORY_VEHICLE_ONLY, VEHICLE_DIR.get(dom, "kendaraan/mobil")
    if persons:
        return CATEGORY_PERSON, DEST_PERSON
    return CATEGORY_BACKGROUND, DEST_BACKGROUND


def person_only_labels(detected: dict[str, Any]) -> list[str]:
    """Label hard-negative ``non_kendaraan/manusia``: hanya kelas ``5 person``.

    Tanpa label plat dan tanpa kelas kendaraan — persis semantik
    ``person_with_plate`` pada ``tools/autolabel_multiclass.py``.
    """
    width, height = detected.get("size", (0, 0))
    if not width or not height:
        return []
    lines: list[str] = []
    for person in detected.get("persons", []):
        x1, y1, x2, y2 = person["bbox"]
        cx, cy = (x1 + x2) / 2 / width, (y1 + y2) / 2 / height
        bw, bh = (x2 - x1) / width, (y2 - y1) / height
        if bw <= 0 or bh <= 0:
            continue
        lines.append(f"{PERSON_CLASS_ID} {cx:.6f} {cy:.6f} {bw:.6f} {bh:.6f}")
    return lines


# --- Pemindai rekursif ------------------------------------------------------

@dataclass
class ImageRecord:
    path: Path
    source_root: str
    rel_key: str
    label_path: Path | None
    has_label_file: bool
    plate_boxes: list[tuple[float, float, float, float]] = field(default_factory=list)
    label_classes: set[int] = field(default_factory=set)
    detected: dict[str, Any] = field(default_factory=dict)
    diag: dict[str, Any] = field(default_factory=dict)
    sha256: str = ""
    size_bytes: int = 0
    category: str = ""
    destination: str = ""
    decision: str = "keep"      # keep | delete | holdout
    reason: str = ""
    is_test: bool = False


def _is_excluded(path: Path, base: Path) -> bool:
    try:
        rel = path.relative_to(base)
    except ValueError:
        return True
    return any(part in EXCLUDE_DIRS for part in rel.parts)


def iter_dataset_images(
    data_root: Path,
    extra_roots: Sequence[Path],
    *,
    skip_ocr_reference: bool = True,
) -> list[tuple[Path, str]]:
    """Kumpulkan seluruh gambar secara rekursif, beserta label root asalnya."""
    found: list[tuple[Path, str]] = []
    seen: set[Path] = set()

    for root in (data_root, *extra_roots):
        if not root.exists():
            continue
        base = root.parent if root.name == "plat-nomor" else root
        for path in sorted(root.rglob("*")):
            if not is_image(path):
                continue
            if _is_excluded(path, base):
                continue
            rel_parts = path.relative_to(root).as_posix()
            if skip_ocr_reference and "ocr_reference" in rel_parts:
                continue
            if path.name == "SOURCES.md":
                continue
            resolved = path.resolve()
            if resolved in seen:
                continue
            seen.add(resolved)
            found.append((path, root.name))
    return found


def load_coco_model(model_path: str | Path):
    try:
        from ultralytics import YOLO
    except (ImportError, OSError):
        return None
    try:
        return YOLO(str(model_path))
    except Exception:  # noqa: BLE001
        return None


def resolve_coco_model(model_path: str | None) -> tuple[Any, str]:
    candidates = [model_path] if model_path else [
        str(ROOT / "yolov8n.pt"), str(ROOT / "yolo11n.pt"), "yolov8n.pt", "yolo11n.pt",
    ]
    for candidate in candidates:
        if not candidate:
            continue
        model = load_coco_model(candidate)
        if model is not None:
            return model, candidate
    return None, "none"


def _parse_coco_result(result: Any) -> dict[str, Any]:
    """Ubah satu ``ultralytics.Results`` menjadi kendaraan + person kelas v8."""
    out: dict[str, Any] = {"vehicles": [], "persons": [], "size": (0, 0)}
    shape = getattr(result, "orig_shape", None) or (0, 0)
    out["size"] = (int(shape[1]), int(shape[0]))
    boxes = getattr(result, "boxes", None)
    if boxes is None:
        return out
    for box in boxes:
        coco_id = int(box.cls[0]) if getattr(box, "cls", None) is not None else -1
        sgs_id = COCO_TO_SGS.get(coco_id)
        if sgs_id is None:
            continue
        x1, y1, x2, y2 = (float(v) for v in box.xyxy[0].tolist())
        entry = {"class_id": sgs_id, "class_name": SGS_CLASS_NAMES[sgs_id], "bbox": (x1, y1, x2, y2)}
        if sgs_id in VEHICLE_CLASS_IDS:
            out["vehicles"].append(entry)
        elif sgs_id == PERSON_CLASS_ID:
            out["persons"].append(entry)
    return out


def detect_objects(model: Any, image_path: Path, conf: float, imgsz: int) -> dict[str, Any]:
    """Deteksi COCO untuk satu gambar -> kendaraan & person kelas v8."""
    import cv2

    image = cv2.imread(str(image_path))
    if image is None:
        return {"vehicles": [], "persons": [], "size": (0, 0)}
    height, width = image.shape[:2]
    if model is None or not height or not width:
        return {"vehicles": [], "persons": [], "size": (width, height)}
    result = model.predict(image, conf=conf, imgsz=imgsz, verbose=False)[0]
    parsed = _parse_coco_result(result)
    parsed["size"] = (width, height)
    return parsed


def detect_objects_batch(
    model: Any,
    image_paths: Sequence[Path],
    conf: float = 0.25,
    imgsz: int = 640,
    batch_size: int = 16,
) -> dict[str, dict[str, Any]]:
    """Deteksi COCO untuk banyak gambar sekaligus (batching -> jauh lebih cepat).

    ``ultralytics`` memproses daftar sumber dalam satu pipeline, sehingga
    biaya per gambar turun dibanding memanggil ``predict()`` satu per satu.
    Hasil dipetakan kembali ke path asalnya sehingga pemanggil tidak perlu
    peduli urutan batching.
    """
    results_map: dict[str, dict[str, Any]] = {
        str(p): {"vehicles": [], "persons": [], "size": (0, 0)} for p in image_paths
    }
    if model is None or not image_paths:
        return results_map

    for start in range(0, len(image_paths), batch_size):
        chunk = [p for p in image_paths[start : start + batch_size]]
        chunk_strs = [str(p) for p in chunk]
        try:
            results = model.predict(chunk_strs, conf=conf, imgsz=imgsz, verbose=False)
        except Exception:  # noqa: BLE001 - satu batch gagal tidak boleh mematikan pemindaian
            continue
        for path_str, result in zip(chunk_strs, results):
            results_map[path_str] = _parse_coco_result(result)
    return results_map


def resolve_plate_detector(mode: str | None):
    """Bobot plat v7 untuk gambar tanpa label. ``none`` -> dinonaktifkan."""
    if (mode or "auto").strip().lower() in {"none", "off", "0", "no"}:
        return None
    try:
        from app import config as _config
        from app import detect_yolo
    except Exception:  # noqa: BLE001
        return None
    for candidate in _config.YOLO_MODEL_CANDIDATES:
        if candidate.is_file():
            break
    else:
        candidate = detect_yolo.weights_path()
    if candidate is None or not Path(candidate).is_file():
        return None

    def _detect(image_path: Path):
        import cv2

        image = cv2.imread(str(image_path))
        if image is None:
            return None
        return detect_yolo.detect_objects(image)

    return _detect


# --- Pelaksanaan -------------------------------------------------------------

def trash_path(path: Path) -> str:
    """Kirim ke Recycle Bin (``send2trash`` / Windows Shell API), fallback: hapus + log."""
    try:
        from send2trash import send2trash  # type: ignore

        send2trash(str(path))
        return "send2trash"
    except ImportError:
        pass
    except Exception:  # noqa: BLE001
        pass

    if sys.platform == "win32":
        try:
            import ctypes
            from ctypes import wintypes

            class SHFILEOPSTRUCTW(ctypes.Structure):
                _fields_ = [
                    ("hwnd", wintypes.HWND), ("wFunc", ctypes.c_uint),
                    ("pFrom", wintypes.LPCWSTR), ("pTo", wintypes.LPCWSTR),
                    ("fFlags", ctypes.c_ushort), ("fAnyOperationsAborted", wintypes.BOOL),
                    ("hNameMappings", ctypes.c_void_p), ("lpszProgressTitle", wintypes.LPCWSTR),
                ]

            op = SHFILEOPSTRUCTW()
            op.hwnd = 0
            op.wFunc = 3  # FO_DELETE
            op.pFrom = str(path) + "\0\0"
            op.fFlags = 0x40 | 0x10 | 0x4  # ALLOWUNDO | NOCONFIRMATION | SILENT
            ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
            return "recycle-bin"
        except Exception:  # noqa: BLE001
            pass

    if path.is_dir():
        shutil.rmtree(path, ignore_errors=True)
    else:
        path.unlink(missing_ok=True)
    return "deleted"


def _unique_dest(dest_dir: Path, name: str) -> str:
    """Hindari tabrakan nama antar sumber dengan sufiks numerik."""
    if not (dest_dir / name).exists():
        return name
    stem, suffix = Path(name).stem, Path(name).suffix
    for index in range(2, 10000):
        candidate = f"{stem}__{index}{suffix}"
        if not (dest_dir / candidate).exists():
            return candidate
    return f"{stem}__{int(time.time())}{suffix}"


def move_pair(
    record: ImageRecord,
    dest_subpath: str,
    categorized_root: Path,
    *,
    force_label_lines: Sequence[str] | None = None,
) -> str:
    """Pindahkan gambar + labelnya ke ``categorized/<dest_subpath>/``."""
    dest_dir = categorized_root / dest_subpath
    (dest_dir / "images").mkdir(parents=True, exist_ok=True)
    (dest_dir / "labels").mkdir(parents=True, exist_ok=True)

    new_name = _unique_dest(dest_dir / "images", record.path.name)
    shutil.move(str(record.path), str(dest_dir / "images" / new_name))
    # Perbarui referensi ke lokasi BARU — manifest train/val/test ditulis dari
    # record.path, jadi tanpa ini manifest akan berisi path yang sudah tidak ada.
    record.path = dest_dir / "images" / new_name
    record.destination = dest_subpath

    label_src = record.label_path
    label_dst = dest_dir / "labels" / f"{Path(new_name).stem}.txt"
    if force_label_lines is not None:
        label_dst.write_text(
            ("\n".join(force_label_lines) + "\n") if force_label_lines else "",
            encoding="utf-8",
        )
    elif label_src is not None and label_src.is_file():
        shutil.move(str(label_src), str(label_dst))
    else:
        label_dst.write_text("", encoding="utf-8")
    record.label_path = label_dst
    return new_name


def detect_plates_from_weights(
    detector: Any, image_path: Path, size: tuple[int, int]
) -> list[tuple[float, float, float, float]]:
    """Kotak plat ternormalisasi dari bobot plat v7 (``best.onnx`` / ``best.pt``).

    Hanya dipakai untuk gambar **tanpa** label ``.txt`` — anotasi manual tetap
    menjadi sumber kebenaran utama.
    """
    width, height = size
    if detector is None or not width or not height:
        return []
    try:
        scene = detector(image_path)
    except Exception:  # noqa: BLE001
        return []
    boxes: list[tuple[float, float, float, float]] = []
    for plate in getattr(scene, "plates", []) or []:
        x1, y1, x2, y2 = plate.bbox
        boxes.append((x1 / width, y1 / height, x2 / width, y2 / height))
    return boxes


def scan_all(
    data_root: Path,
    extra_roots: Sequence[Path],
    *,
    model: Any,
    conf: float = 0.25,
    imgsz: int = 640,
    plate_detector: Any = None,
    limit: int | None = None,
) -> list[ImageRecord]:
    """Pindai, analisis, dan tentukan keputusan untuk setiap gambar.

    Sumber kebenaran kotak plat = label ``.txt`` existing (anotasi manual).
    Bila sebuah gambar tidak berlabel, kotak plat diisi dari bobot plat v7
    (``best.onnx``/``best.pt``) bila ``plate_detector`` diberikan.
    """
    import cv2

    entries = iter_dataset_images(data_root, extra_roots)
    if limit is not None:
        entries = entries[:limit]

    # 1) Deteksi COCO seluruh gambar dalam BATCH (jauh lebih cepat daripada
    #    memanggil predict() per gambar pada CPU 4-core).
    print(f"  [1/2] deteksi COCO batch untuk {len(entries)} gambar ...", flush=True)
    detections = detect_objects_batch(
        model, [p for p, _ in entries], conf=conf, imgsz=imgsz
    )

    records: list[ImageRecord] = []
    hash_index: dict[str, ImageRecord] = {}
    print(f"  [2/2] analisis kualitas, hash, label & kategori ...", flush=True)

    for index, (path, source_root) in enumerate(entries, start=1):
        if index % 500 == 0:
            print(f"        ... {index}/{len(entries)}", flush=True)
        test_split = source_root == "plat-nomor" and path.relative_to(data_root).as_posix().startswith("test/")
        label_path = label_path_for(path)
        has_label = label_path.is_file()
        plates, classes = parse_label_file(label_path)

        image = cv2.imread(str(path))
        diag = assess_quality(image)
        digest = sha256_of(path) if path.is_file() else ""

        detected = detections.get(str(path), {"vehicles": [], "persons": [], "size": (0, 0)})
        if detected["size"] == (0, 0) and diag["readable"]:
            detected = {**detected, "size": (diag["width"], diag["height"])}

        # Label manual adalah sumber kebenaran kotak plat. Bobot plat v7 hanya
        # mengisi kekurangan pada gambar yang belum berlabel sama sekali.
        if not has_label and plate_detector is not None and diag["readable"]:
            plates = detect_plates_from_weights(plate_detector, path, detected["size"])
            if plates:
                classes = {PLATE_CLASS_ID}

        category, destination = classify_photo(
            plates, classes, detected, has_label_file=has_label
        )

        record = ImageRecord(
            path=path,
            source_root=source_root,
            rel_key=path.relative_to(data_root).as_posix() if path.is_relative_to(data_root) else path.name,
            label_path=label_path if has_label else None,
            has_label_file=has_label,
            plate_boxes=plates,
            label_classes=classes,
            detected=detected,
            diag=diag,
            sha256=digest,
            size_bytes=path.stat().st_size if path.is_file() else 0,
            category=category,
            destination=destination,
            is_test=test_split,
        )

        # --- Kriteria TIDAK SESUAI ---
        reason = None
        if path.stat().st_size == 0:
            reason = "file 0 byte"
        else:
            reason = is_unsuitable(diag)
        if reason is None and category == CATEGORY_PLATE_OUTSIDE:
            reason = "plate_outside: plat di luar kotak kendaraan (noise/salah anotasi)"

        if reason is not None:
            record.decision = "delete"
            record.reason = reason
        elif test_split:
            record.decision = "holdout"
        else:
            record.decision = "keep"

        # --- Duplikat identik (SHA-256) ---
        if record.decision in ("keep", "holdout") and digest:
            previous = hash_index.get(digest)
            if previous is not None:
                # simpan 1 salinan terbaik yang punya label lengkap
                prev_score = (1 if previous.has_label_file else 0, len(previous.plate_boxes))
                curr_score = (1 if record.has_label_file else 0, len(record.plate_boxes))
                if curr_score <= prev_score:
                    record.decision = "delete"
                    record.reason = f"duplikat identik SHA-256 dengan {previous.rel_key}"
                else:
                    previous.decision = "delete"
                    previous.reason = f"duplikat identik SHA-256 dengan {record.rel_key} (salinan lebih lengkap)"
                    hash_index[digest] = record
            else:
                hash_index[digest] = record

        records.append(record)

    return records


def find_orphan_labels(data_root: Path, extra_roots: Sequence[Path]) -> list[Path]:
    """Label ``.txt`` yang tidak punya pasangan gambar (yatim) -> dihapus."""
    orphans: list[Path] = []
    for root in (data_root, *extra_roots):
        if not root.exists():
            continue
        for label in sorted(root.rglob("*.txt")):
            rel = label.relative_to(root).as_posix()
            if "ocr_reference" in rel:
                continue
            parent = label.parent
            image_dir = parent.parent / "images" if parent.name == "labels" else parent / "images"
            candidates = [image_dir / f"{label.stem}{ext}" for ext in IMG_EXTS]
            if not any(c.is_file() for c in candidates):
                orphans.append(label)
    return orphans


def write_manifests(categorized_root: Path, records: Sequence[ImageRecord],
                    data_root: Path, *, val_ratio: float = 0.10) -> dict[str, Any]:
    """Tulis ``train.txt`` / ``val.txt`` / ``test.txt`` untuk ``data_v8_multiclass.yaml``.

    Pool train/val = seluruh foto ``categorized/`` (group-aware split).
    ``test.txt`` = holdout ``plat-nomor/test/`` — **tidak pernah** masuk pool.
    """
    train_pool = [r for r in records if r.decision == "keep"]
    test_pool = [r for r in records if r.decision == "holdout"]

    # Split deterministik berbasis hash agar stabil antar-run & tidak bocor
    # antar gambar identik (satu group SHA-256 selalu di sisi yang sama).
    ordered = sorted(train_pool, key=lambda r: (r.sha256, r.rel_key))
    val_count = max(1, int(len(ordered) * val_ratio)) if ordered else 0
    val_set = {r.sha256 for r in ordered[:val_count]}

    def rel(p: Path) -> str:
        return str(p.resolve().as_posix())

    train_lines = [rel(r.path) for r in ordered if r.sha256 not in val_set]
    val_lines = [rel(r.path) for r in ordered if r.sha256 in val_set]
    test_lines = [rel(r.path) for r in sorted(test_pool, key=lambda r: r.rel_key)]

    (categorized_root / "train.txt").write_text("\n".join(train_lines) + "\n", encoding="utf-8")
    (categorized_root / "val.txt").write_text("\n".join(val_lines) + "\n", encoding="utf-8")
    (categorized_root / "test.txt").write_text("\n".join(test_lines) + "\n", encoding="utf-8")
    return {"train": len(train_lines), "val": len(val_lines), "test": len(test_lines)}


def reason_bucket(reason: str) -> bool | str:
    """Kelompokkan alasan penghapusan menjadi kategori ringkas untuk laporan."""
    lowered = reason.lower()
    if "duplikat" in lowered:
        return "duplikat_identik"
    if "plate_outside" in lowered:
        return "plate_outside"
    if "diagram" in lowered or "non-foto" in lowered:
        return "diagram_non_foto"
    if "kecil" in lowered:
        return "resolusi_terlalu_kecil"
    if "buram" in lowered or "polos" in lowered or "warna" in lowered:
        return "buram_polos"
    if "gelap" in lowered or "terang" in lowered:
        return "pencahayaan_ekstrem"
    if "0 byte" in lowered or "korup" in lowered or "bisa dibaca" in lowered:
        return "korup_atau_0_byte"
    return "lainnya"


def summarize(records: Sequence[ImageRecord]) -> dict[str, Any]:
    by_dest: Counter = Counter()
    by_category: Counter = Counter()
    by_source: Counter = Counter()
    deletions: Counter = Counter()
    deletion_buckets: Counter = Counter()
    for record in records:
        by_source[record.source_root] += 1
        if record.decision == "delete":
            deletions[record.reason] += 1
            deletion_buckets[str(reason_bucket(record.reason))] += 1
        else:
            by_dest[record.destination] += 1
            by_category[record.category] += 1
    return {
        "sources": dict(by_source),
        "destinations": dict(by_dest),
        "categories": dict(by_category),
        "deletions": dict(deletions),
        "deletion_buckets": dict(deletion_buckets),
        "total": len(records),
        "keep": sum(1 for r in records if r.decision == "keep"),
        "holdout": sum(1 for r in records if r.decision == "holdout"),
        "delete": sum(1 for r in records if r.decision == "delete"),
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", type=Path, default=ROOT / "plat-nomor")
    parser.add_argument("--extra-root", action="append", type=Path, default=None,
                        help="Bisa diulang. Default: datasets/, dataset_extra/, dataset_merged/")
    parser.add_argument("--model", default=None, help="Bobot COCO (default: yolov8n.pt lokal)")
    parser.add_argument("--plate-weights", default="auto",
                        help="Bobot plat v7 untuk gambar tanpa label (auto|none). Default: auto")
    parser.add_argument("--conf", type=float, default=0.25)
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--limit", type=int, default=None, help="Batas gambar dipindai (uji cepat)")
    parser.add_argument("--dry-run", action="store_true",
                        help="Hitung statistik saja, jangan ubah berkas (mode default)")
    parser.add_argument("--apply", action="store_true", help="Eksekusi nyata (default: dry-run)")
    parser.add_argument("--report", type=Path, default=None)
    args = parser.parse_args(argv)

    data_root = args.data_root.resolve()
    extra_roots = [p.resolve() for p in (args.extra_root or [
        ROOT / "datasets", ROOT / "dataset_extra", ROOT / "dataset_merged",
    ])]
    categorized_root = data_root / "categorized"

    model, model_name = resolve_coco_model(args.model)
    mode_label = "APPLY (eksekusi nyata)" if args.apply else "DRY-RUN (statistik saja)"
    print("=== Smart Gate — Organizer Dataset Rekursif ===")
    print(f"Root data     : {data_root}")
    print(f"Root tambahan : {[str(p.name) for p in extra_roots if p.exists()]}")
    print(f"Model COCO    : {model_name}")
    print(f"Mode          : {mode_label}")
    print("Holdout test  : plat-nomor/test/ -> TIDAK dicampur ke pool training\n")

    started = time.time()
    plate_detector = resolve_plate_detector(args.plate_weights)
    print(f"Bobot plat v7 : {'aktif (untuk gambar tanpa label)' if plate_detector else 'nonaktif'}\n")
    records = scan_all(
        data_root, extra_roots, model=model,
        conf=args.conf, imgsz=args.imgsz, limit=args.limit,
        plate_detector=plate_detector,
    )
    orphans = find_orphan_labels(data_root, extra_roots)
    summary = summarize(records)
    summary["orphan_labels"] = len(orphans)

    print("--- Sumber ---")
    for name, count in sorted(summary["sources"].items()):
        print(f"    {count:>5}  {name}")
    print("\n--- Tujuan (kategori fisik) ---")
    for dest in CATEGORY_DIRS:
        if summary["destinations"].get(dest):
            print(f"    {summary['destinations'][dest]:>5}  categorized/{dest}")
    print(f"\n--- Keputusan ---")
    print(f"    {summary['keep']:>5}  keep (masuk pool training 5-Fold)")
    print(f"    {summary['holdout']:>5}  holdout (plat-nomor/test, terpisah)")
    print(f"    {summary['delete']:>5}  delete (tidak sesuai)")
    print(f"    {summary['orphan_labels']:>5}  label yatim")
    print("\n--- Alasan penghapusan (teragregasi) ---")
    for bucket, count in sorted(summary["deletion_buckets"].items(), key=lambda kv: -kv[1]):
        print(f"    {count:>5}  {bucket}")
    print("\n--- Alasan penghapusan (rinci) ---")
    for reason, count in sorted(summary["deletions"].items(), key=lambda kv: -kv[1]):
        print(f"    {count:>5}  {reason}")

    if not args.apply:
        print("\n[DRY-RUN] Tidak ada berkas yang diubah. Jalankan dengan --apply untuk mengeksekusi.")
    else:
        moved = 0
        for record in records:
            if record.decision == "keep":
                force: list[str] | None = None
                if record.destination == DEST_PERSON:
                    # hard-negative: hanya kelas 5 person, tanpa plat & tanpa kendaraan
                    force = person_only_labels(record.detected)
                elif record.destination == DEST_BACKGROUND:
                    force = []  # background negatif murni -> label kosong
                move_pair(record, record.destination, categorized_root, force_label_lines=force)
                moved += 1
            elif record.decision == "delete":
                trash_path(record.path)
                if record.label_path is not None and record.label_path.is_file():
                    trash_path(record.label_path)
        for orphan in orphans:
            trash_path(orphan)
        print(f"\n[APPLY] {moved} foto dipindah ke categorized/, "
              f"{summary['delete']} foto tidak sesuai + {len(orphans)} label yatim dikirim ke Recycle Bin.")

        manifests = write_manifests(categorized_root, records, data_root)
        print(f"[APPLY] Manifest: train={manifests['train']} val={manifests['val']} test={manifests['test']}")

        # Serap dataset_merged yang sudah usang ke Recycle Bin
        merged = ROOT / "dataset_merged"
        if merged.exists():
            how = trash_path(merged)
            print(f"[APPLY] dataset_merged/ dibersihkan ({how})")

        # Bersihkan folder sumber yang kini kosong
        for empty_root in (data_root / "train", data_root / "valid", data_root / "distractors"):
            if empty_root.is_dir() and not any(empty_root.rglob("*")):
                empty_root.rmdir()

    summary["manifests"] = (
        {"train": 0, "val": 0, "test": 0} if not args.apply
        else manifests
    )
    summary["elapsed_seconds"] = round(time.time() - started, 1)
    report_path = args.report or (categorized_root / "organize_report.json")
    if args.apply:
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"[APPLY] Laporan audit: {report_path}")

    print(f"\nSelesai dalam {summary['elapsed_seconds']} detik.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
