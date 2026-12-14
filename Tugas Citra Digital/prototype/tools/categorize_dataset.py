#!/usr/bin/env python3
"""Pindai & kategorisasi seluruh foto sumber di ``plat-nomor/`` (skema v8 Vehicle-First).

Setiap **foto nyata** dikelompokkan ke satu kategori berdasarkan:

1. Label ``0 number-plate`` yang sudah ada (anotasi manual — **tidak diubah**), dan
2. Deteksi objek dari model COCO nyata (``yolov8n.pt`` / ``yolo11n.pt``) untuk
   kelas ``1 car``, ``2 motorcycle``, ``3 bus``, ``4 truck``, ``5 person``.

Pengecekan "plat di dalam kendaraan" memakai fungsi yang **sama persis** dengan
runtime (``app.pipeline.plate_inside_vehicle``), sehingga hasil kategorisasi ini
identik dengan yang akan diberlakukan oleh *Vehicle-First Containment Gate*.

Kategori
--------
===================  ==========================================================
``plate_in_vehicle`` Plat berada di dalam kotak kendaraan -> positif Vehicle-First
``person_with_plate``Plat + ``person`` TANPA kendaraan -> **HARD-NEGATIVE**
``plate_no_vehicle`` Plat tanpa kendaraan (tembok/meja/papan) -> **HARD-NEGATIVE**
``plate_outside``    Ada kendaraan, tetapi plat DI LUAR kotaknya -> **HARD-NEGATIVE**
``vehicle_no_plate`` Kendaraan terdeteksi tetapi tidak ada label plat
``person_only``      Hanya ``person``
``background``       Tidak ada objek -> negatif murni (pohon/dinding)
``empty_label``      Label kosong / tidak ada label -> background negatif
===================  ==========================================================

Pemakaian::

    python tools/categorize_dataset.py --data-root plat-nomor
    python tools/categorize_dataset.py --data-root plat-nomor --manifest out.json
    python tools/categorize_dataset.py --data-root plat-nomor --split valid --dry-run
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Iterable, Sequence

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

IMG_EXTS = (".jpg", ".jpeg", ".png", ".bmp", ".webp")

# Pemetaan COCO -> kelas v8 (sama dengan tools/autolabel_multiclass.py).
COCO_TO_SGS = {2: 1, 3: 2, 5: 3, 7: 4, 0: 5}
VEHICLE_CLASS_IDS = (1, 2, 3, 4)
PERSON_CLASS_ID = 5
PLATE_CLASS_ID = 0

SGS_CLASS_NAMES = ("number-plate", "car", "motorcycle", "bus", "truck", "person")

CATEGORIES: tuple[str, ...] = (
    "plate_in_vehicle",
    "person_with_plate",
    "plate_outside",
    "plate_no_vehicle",
    "vehicle_no_plate",
    "person_only",
    "background",
    "empty_label",
)
HARD_NEGATIVES: frozenset[str] = frozenset(
    {"person_with_plate", "plate_outside", "plate_no_vehicle", "background", "empty_label"}
)

CATEGORY_LABEL: dict[str, str] = {
    "plate_in_vehicle": "Plat di dalam kendaraan (positif Vehicle-First)",
    "person_with_plate": "HARD-NEGATIVE: person bawa plat, tanpa kendaraan",
    "plate_outside": "HARD-NEGATIVE: plat di luar kotak kendaraan",
    "plate_no_vehicle": "HARD-NEGATIVE: plat tanpa kendaraan (tembok/meja)",
    "vehicle_no_plate": "Kendaraan tanpa label plat",
    "person_only": "Hanya person",
    "background": "Background negatif (pohon/dinding, tanpa objek)",
    "empty_label": "Label kosong = background negatif",
}


def parse_label_file(label_path: Path) -> tuple[list[tuple[float, float, float, float]], set[int]]:
    """Baca label YOLO -> (kotak plat xyxy ternormalisasi, himpunan kelas)."""
    plate_boxes: list[tuple[float, float, float, float]] = []
    classes: set[int] = set()
    if not label_path.is_file():
        return plate_boxes, classes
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
            plate_boxes.append(
                (cx - bw / 2, cy - bh / 2, cx + bw / 2, cy + bh / 2)
            )
    return plate_boxes, classes


def load_coco_model(model_path: str | Path):
    try:
        from ultralytics import YOLO
    except (ImportError, OSError):
        return None
    try:
        return YOLO(str(model_path))
    except Exception:  # noqa: BLE001
        return None


def detect_objects(model: Any, image_path: Path, conf: float, imgsz: int) -> dict[str, Any]:
    """Deteksi COCO pada satu foto nyata -> kendaraan, person, kotak xyxy piksel."""
    import cv2

    out: dict[str, Any] = {"vehicles": [], "persons": [], "size": (0, 0)}
    image = cv2.imread(str(image_path))
    if image is None:
        return out
    height, width = image.shape[:2]
    out["size"] = (width, height)
    if not height or not width or model is None:
        return out

    result = model.predict(image, conf=conf, imgsz=imgsz, verbose=False)[0]
    if result.boxes is None:
        return out
    for box in result.boxes:
        coco_id = int(box.cls[0]) if getattr(box, "cls", None) is not None else -1
        sgs_id = COCO_TO_SGS.get(coco_id)
        if sgs_id is None:
            continue
        x1, y1, x2, y2 = (float(v) for v in box.xyxy[0].tolist())
        bbox = (x1, y1, x2, y2)
        if sgs_id in VEHICLE_CLASS_IDS:
            out["vehicles"].append({"class_id": sgs_id, "class_name": SGS_CLASS_NAMES[sgs_id], "bbox": bbox})
        elif sgs_id == PERSON_CLASS_ID:
            out["persons"].append({"class_id": sgs_id, "class_name": "person", "bbox": bbox})
    return out


def classify_photo(
    plate_boxes_norm: Iterable[tuple[float, float, float, float]],
    label_classes: set[int],
    detected: dict[str, Any],
    *,
    has_label_file: bool,
) -> str:
    """Tentukan kategori satu foto. Mengikuti semantik containment gate runtime."""
    from app import pipeline

    plates = list(plate_boxes_norm)
    vehicles = detected.get("vehicles", [])
    persons = detected.get("persons", [])
    width, height = detected.get("size", (0, 0))

    if not has_label_file:
        return "empty_label"
    if not plates and not label_classes:
        return "empty_label"

    if plates:
        if width > 0 and height > 0:
            vehicle_bboxes = [
                (
                    int(v["bbox"][0]),
                    int(v["bbox"][1]),
                    int(v["bbox"][2]),
                    int(v["bbox"][3]),
                )
                for v in vehicles
            ]
            inside = False
            outside = False
            for px1, py1, px2, py2 in plates:
                plate_bbox = (
                    int(px1 * width),
                    int(py1 * height),
                    int(px2 * width),
                    int(py2 * height),
                )
                if vehicle_bboxes and pipeline.plate_inside_vehicle(plate_bbox, vehicle_bboxes):
                    inside = True
                else:
                    outside = True
            if inside:
                return "plate_in_vehicle"
            if vehicles and outside:
                return "plate_outside"
        if persons and not vehicles:
            return "person_with_plate"
        return "plate_no_vehicle"

    if vehicles:
        return "vehicle_no_plate"
    if persons:
        return "person_only"
    return "background"


def scan_split(
    data_root: Path,
    split: str,
    model: Any,
    *,
    conf: float,
    imgsz: int,
    limit: int | None = None,
) -> tuple[Counter, list[dict[str, Any]]]:
    img_dir = data_root / split / "images"
    lbl_dir = data_root / split / "labels"
    stats: Counter = Counter()
    rows: list[dict[str, Any]] = []
    if not img_dir.is_dir():
        return stats, rows

    images = sorted(p for p in img_dir.iterdir() if p.suffix.lower() in IMG_EXTS)
    if limit is not None:
        images = images[:limit]

    for image_path in images:
        label_path = lbl_dir / f"{image_path.stem}.txt"
        plates, classes = parse_label_file(label_path)
        detected = detect_objects(model, image_path, conf=conf, imgsz=imgsz)
        category = classify_photo(
            plates,
            classes,
            detected,
            has_label_file=label_path.is_file(),
        )
        stats[category] += 1
        rows.append(
            {
                "split": split,
                "image": image_path.relative_to(data_root).as_posix(),
                "category": category,
                "hard_negative": category in HARD_NEGATIVES,
                "plate_boxes": len(plates),
                "vehicles": [v["class_name"] for v in detected.get("vehicles", [])],
                "persons": len(detected.get("persons", [])),
                "width": detected.get("size", (0, 0))[0],
                "height": detected.get("size", (0, 0))[1],
            }
        )
    return stats, rows


def resolve_model(model_path: str | None) -> tuple[Any, str]:
    """Muat model COCO nyata: path eksplisit -> ``yolov8n.pt`` -> ``yolo11n.pt``."""
    candidates = [model_path] if model_path else [
        str(ROOT / "yolov8n.pt"),
        str(ROOT / "yolo11n.pt"),
        "yolov8n.pt",
        "yolo11n.pt",
    ]
    for candidate in candidates:
        if not candidate:
            continue
        model = load_coco_model(candidate)
        if model is not None:
            return model, candidate
    return None, "none"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", type=Path, default=ROOT / "plat-nomor")
    parser.add_argument("--split", action="append", default=None,
                        help="Bisa diulang; default: train, valid, test")
    parser.add_argument("--model", default=None, help="Bobot COCO (default: yolov8n.pt lokal)")
    parser.add_argument("--conf", type=float, default=0.25)
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--limit", type=int, default=None, help="Batas foto per split (uji cepat)")
    parser.add_argument("--manifest", type=Path, default=None, help="Tulis JSON kategori per foto")
    parser.add_argument("--dry-run", action="store_true", help="Tidak menulis berkas apa pun")
    args = parser.parse_args(argv)

    data_root = args.data_root.resolve()
    splits = tuple(args.split) if args.split else ("train", "valid", "test")
    model, model_name = resolve_model(args.model)
    print(f"Foto sumber : {data_root}")
    print(f"Model COCO  : {model_name}{'  [TIDAK TERSEDIA - tanpa deteksi objek]' if model is None else ''}")
    print(f"Split       : {', '.join(splits)}\n")

    total: Counter = Counter()
    all_rows: list[dict[str, Any]] = []
    per_split: dict[str, dict[str, int]] = {}

    for split in splits:
        stats, rows = scan_split(
            data_root, split, model, conf=args.conf, imgsz=args.imgsz, limit=args.limit
        )
        per_split[split] = dict(stats)
        total.update(stats)
        all_rows.extend(rows)
        print(f"--- {split} ({sum(stats.values())} foto) ---")
        for category in CATEGORIES:
            if stats.get(category):
                tag = " [HARD-NEG]" if category in HARD_NEGATIVES else ""
                print(f"    {stats[category]:>5}  {category:<18}{tag}  {CATEGORY_LABEL[category]}")
        print()

    grand = sum(total.values())
    print(f"=== TOTAL {grand} foto nyata dipindai ===")
    for category in CATEGORIES:
        if total.get(category):
            pct = 100.0 * total[category] / max(grand, 1)
            tag = " [HARD-NEG]" if category in HARD_NEGATIVES else ""
            print(f"    {total[category]:>5} ({pct:5.1f}%)  {category:<18}{tag}")
    positive = total.get("plate_in_vehicle", 0)
    hard = sum(total.get(c, 0) for c in HARD_NEGATIVES)
    print(f"\nPositif Vehicle-First : {positive}")
    print(f"Hard-negative total   : {hard}")

    if args.manifest is not None and not args.dry_run:
        payload = {
            "data_root": str(data_root),
            "model": model_name,
            "splits": per_split,
            "totals": dict(total),
            "categories": list(CATEGORIES),
            "hard_negatives": sorted(HARD_NEGATIVES),
            "images": all_rows,
        }
        args.manifest.parent.mkdir(parents=True, exist_ok=True)
        args.manifest.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        print(f"\nManifest kategori: {args.manifest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
