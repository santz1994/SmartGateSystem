"""Semi-auto-labeling dataset Smart Gate ke skema 6 kelas v8 (Multi-Class).

Skema target (urutan WAJIB persis ``plat-nomor/data_v8_multiclass.yaml``)::

    0: number-plate
    1: car
    2: motorcycle
    3: bus
    4: truck
    5: person

Prinsip kerja
-------------
1. **Label plat asli dipertahankan.** Semua baris ``0 number-plate`` yang sudah
   ada di file ``.txt`` YOLO tidak pernah diubah, dihapus, atau digeser.
2. **Kelas kendaraan & person dilabeli otomatis** memakai model pretrained COCO
   (``yolo11n.pt`` / ``yolov8n.pt``) dengan pemetaan kelas COCO -> v8::

       COCO 2 (car)         -> 1 (car)
       COCO 3 (motorcycle)  -> 2 (motorcycle)
       COCO 5 (bus)         -> 3 (bus)
       COCO 7 (truck)       -> 4 (truck)
       COCO 0 (person)      -> 5 (person)

3. **Folder distraktor / hard-negative** diproses dengan profil khusus:

   * ``person_with_plate`` — hanya ``5: person`` (manusia memegang plat **tanpa**
     kendaraan). Label ``0: number-plate`` sengaja **tidak** dipertahankan karena
     justru menjadi contoh negatif untuk Vehicle-First Containment Gate.
   * ``trees_walls`` — ``.txt`` **kosong** sebagai *background negative* (pohon,
     dinding, tembok: tidak ada objek yang boleh dilabeli).

Contoh pemakaian
-----------------

.. code-block:: powershell

    # Label normal (train/valid/test): pertahankan plat + tambah kelas 1..5
    .venv\\Scripts\\python.exe "Tugas Citra Digital\\prototype\\tools\\autolabel_multiclass.py" `
        --images "Tugas Citra Digital\\prototype\\plat-nomor\\train\\images" `
        --labels "Tugas Citra Digital\\prototype\\plat-nomor\\train\\labels"

    # Hard-negative: manusia bawa plat (hanya kelas 5)
    .venv\\Scripts\\python.exe "...\\autolabel_multiclass.py" --images "...\distractors\person_with_plate" `
        --labels "...\distractors\person_with_plate\labels" --hard-negative person_with_plate

    # Hard-negative: pohon/dinding (label kosong = background negatif)
    .venv\\Scripts\\python.exe "...\\autolabel_multiclass.py" --images "...\distractors\trees_walls" `
        --labels "...\distractors\trees_walls\labels" --hard-negative trees_walls

    # Simulasi dulu tanpa menulis file
    .venv\\Scripts\\python.exe "...\\autolabel_multiclass.py" --images ... --labels ... --dry-run

Opsi ``--dry-run`` mencetak ringkasan statistik jumlah label per kelas tanpa
menyentuh file di disk.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Sequence

# --- Skema 6 kelas v8 --------------------------------------------------------
SGS_CLASS_NAMES: tuple[str, ...] = (
    "number-plate",
    "car",
    "motorcycle",
    "bus",
    "truck",
    "person",
)
SGS_NC = len(SGS_CLASS_NAMES)
PLATE_CLASS_ID = 0
VEHICLE_CLASS_IDS: frozenset[int] = frozenset({1, 2, 3, 4})
PERSON_CLASS_ID = 5

# Pemetaan kelas COCO (indeks model pretrained ``yolo11n.pt`` / ``yolov8n.pt``)
# ke kelas skema v8. COCO 2=car, 3=motorcycle, 5=bus, 7=truck, 0=person.
COCO_TO_SGS: dict[int, int] = {
    2: 1,  # car         -> car
    3: 2,  # motorcycle  -> motorcycle
    5: 3,  # bus         -> bus
    7: 4,  # truck       -> truck
    0: 5,  # person      -> person
}
# Sisanya (pohon, dinding, laptop, dst.) sengaja TIDAK dipetakan -> background.

IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".bmp", ".webp")
HARD_NEGATIVE_PROFILES = ("person_with_plate", "trees_walls")


def map_coco_to_sgs(coco_class_id: int) -> int | None:
    """Kembalikan id kelas v8 untuk id kelas COCO, atau ``None`` bila background.

    >>> map_coco_to_sgs(2), map_coco_to_sgs(7), map_coco_to_sgs(56)
    (1, 4, None)
    """
    return COCO_TO_SGS.get(int(coco_class_id))


def sgs_class_name(class_id: int) -> str:
    idx = int(class_id)
    return SGS_CLASS_NAMES[idx] if 0 <= idx < SGS_NC else f"unknown({idx})"


def parse_yolo_line(raw: str) -> tuple[int, float, float, float, float] | None:
    """Parse satu baris label YOLO ``class_id cx cy w b`` (ternormalisasi)."""
    parts = raw.strip().split()
    if len(parts) != 5:
        return None
    try:
        class_id = int(float(parts[0]))
        cx, cy, bw, bh = (float(v) for v in parts[1:])
    except ValueError:
        return None
    if bw <= 0 or bh <= 0:
        return None
    return class_id, cx, cy, bw, bh


def format_yolo_line(class_id: int, cx: float, cy: float, bw: float, bh: float) -> str:
    return f"{int(class_id)} {cx:.6f} {cy:.6f} {bw:.6f} {bh:.6f}"


def keep_plate_labels(lines: Iterable[str]) -> list[str]:
    """Pertahankan **hanya** baris ``0 number-plate`` dari label yang sudah ada.

    Baris kelas lain dibuang karena akan dihasilkan ulang oleh model COCO.
    """
    kept: list[str] = []
    for raw in lines:
        parsed = parse_yolo_line(raw)
        if parsed is None:
            continue
        if parsed[0] == PLATE_CLASS_ID:
            kept.append(format_yolo_line(*parsed))
    return kept


def merge_labels(
    existing_lines: Iterable[str],
    auto_boxes: Sequence[tuple[int, float, float, float, float]],
    *,
    keep_plates: bool = True,
    include_classes: Iterable[int] | None = None,
) -> list[str]:
    """Gabungkan label plat asli dengan hasil auto-label COCO.

    * ``keep_plates=True`` (mode normal) -> baris ``0 number-plate`` dipertahankan.
    * ``keep_plates=False`` (hard-negative ``person_with_plate``) -> baris plat
      sengaja dibuang; objek manusia tetap dilabeli ``5: person``.
    * ``include_classes`` membatasi kelas keluaran (mis. hanya ``{5}``).
    """
    allowed = set(include_classes) if include_classes is not None else None
    out: list[str] = list(keep_plate_labels(existing_lines)) if keep_plates else []
    for box in auto_boxes:
        class_id = int(box[0])
        if class_id not in COCO_TO_SGS.values():
            continue
        if allowed is not None and class_id not in allowed:
            continue
        if not keep_plates and class_id == PLATE_CLASS_ID:
            continue
        out.append(format_yolo_line(*box))
    return out


@dataclass
class ClassStats:
    """Ringkasan jumlah label per kelas untuk satu folder."""

    images: int = 0
    empty_labels: int = 0
    per_class: dict[str, int] = field(default_factory=dict)
    kept_plate_labels: int = 0
    dropped_plate_labels: int = 0
    auto_labels: int = 0
    skipped_images: int = 0

    def add(self, class_id: int, count: int = 1) -> None:
        key = sgs_class_name(class_id)
        self.per_class[key] = self.per_class.get(key, 0) + count

    def as_dict(self) -> dict[str, Any]:
        return {
            "images": self.images,
            "empty_labels": self.empty_labels,
            "skipped_images": self.skipped_images,
            "kept_plate_labels": self.kept_plate_labels,
            "dropped_plate_labels": self.dropped_plate_labels,
            "auto_labels": self.auto_labels,
            "per_class": {name: self.per_class.get(name, 0) for name in SGS_CLASS_NAMES},
        }

    def render(self) -> str:
        lines = [
            f"Citra diproses      : {self.images}",
            f"Label kosong (bg)   : {self.empty_labels}",
            f"Citra dilewati      : {self.skipped_images}",
            f"Plat dipertahankan  : {self.kept_plate_labels}",
            f"Plat dibuang (neg)  : {self.dropped_plate_labels}",
            f"Label auto COCO     : {self.auto_labels}",
            "Jumlah label per kelas:",
        ]
        for name in SGS_CLASS_NAMES:
            lines.append(f"  {self.per_class.get(name, 0):>6d}  {name}")
        return "\n".join(lines)


def load_coco_model(model_path: str | Path):
    """Muat model pretrained COCO via ``ultralytics``. Gagal -> ``None``."""
    try:
        from ultralytics import YOLO
    except (ImportError, OSError):
        return None
    try:
        return YOLO(str(model_path))
    except Exception:  # noqa: BLE001
        return None


def detect_coco_boxes(
    model: Any,
    image_path: Path,
    *,
    conf: float = 0.25,
    imgsz: int = 640,
) -> list[tuple[int, float, float, float, float]]:
    """Jalankan model COCO pada satu citra, kembalikan box skema v8.

    Hanya kelas COCO yang terpetakan ke v8 yang dikembalikan; sisanya
    (pohon, dinding, dst.) dibuang sebagai background negatif.
    """
    import cv2

    image = cv2.imread(str(image_path))
    if image is None:
        return []
    height, width = image.shape[:2]
    if height == 0 or width == 0:
        return []
    result = model.predict(image, conf=conf, imgsz=imgsz, verbose=False)[0]
    boxes: list[tuple[int, float, float, float, float]] = []
    if result.boxes is None:
        return boxes
    for box in result.boxes:
        coco_id = int(box.cls[0]) if getattr(box, "cls", None) is not None else -1
        sgs_id = map_coco_to_sgs(coco_id)
        if sgs_id is None:
            continue
        x1, y1, x2, y2 = (float(v) for v in box.xyxy[0].tolist())
        cx = ((x1 + x2) / 2.0) / width
        cy = ((y1 + y2) / 2.0) / height
        bw = (x2 - x1) / width
        bh = (y2 - y1) / height
        if bw <= 0 or bh <= 0:
            continue
        boxes.append((sgs_id, cx, cy, bw, bh))
    return boxes


def iter_images(images_dir: Path) -> list[Path]:
    return sorted(
        p for p in images_dir.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_EXTS
    )


def label_directory(
    images_dir: Path,
    labels_dir: Path,
    *,
    model: Any = None,
    conf: float = 0.25,
    imgsz: int = 640,
    hard_negative: str | None = None,
    dry_run: bool = False,
    keep_plates: bool = True,
) -> ClassStats:
    """Labeli seluruh citra di ``images_dir`` -> ``labels_dir``.

    Profil ``hard_negative``:

    * ``person_with_plate`` — hanya ``5: person``; label plat dibuang.
    * ``trees_walls`` — tulis ``.txt`` kosong (background negative) tanpa model.
    """
    stats = ClassStats()
    if hard_negative is not None and hard_negative not in HARD_NEGATIVE_PROFILES:
        raise ValueError(f"Profil hard-negative tak dikenal: {hard_negative}")

    images = iter_images(images_dir) if images_dir.is_dir() else []
    if not images_dir.is_dir():
        raise FileNotFoundError(f"Folder citra tidak ditemukan: {images_dir}")
    if not dry_run:
        labels_dir.mkdir(parents=True, exist_ok=True)

    # trees_walls: seluruh citra adalah background negatif -> label kosong.
    if hard_negative == "trees_walls":
        for image_path in images:
            stats.images += 1
            stats.empty_labels += 1
            label_path = labels_dir / f"{image_path.stem}.txt"
            if not dry_run:
                label_path.write_text("", encoding="utf-8")
        return stats

    include_classes = {PERSON_CLASS_ID} if hard_negative == "person_with_plate" else None
    effective_keep_plates = keep_plates and hard_negative != "person_with_plate"

    for image_path in images:
        stats.images += 1
        label_path = labels_dir / f"{image_path.stem}.txt"
        existing = (
            label_path.read_text(encoding="utf-8", errors="replace").splitlines()
            if label_path.is_file()
            else []
        )
        for raw in existing:
            parsed = parse_yolo_line(raw)
            if parsed is not None and parsed[0] == PLATE_CLASS_ID:
                if effective_keep_plates:
                    stats.kept_plate_labels += 1
                else:
                    stats.dropped_plate_labels += 1

        auto_boxes: list[tuple[int, float, float, float, float]] = []
        if model is not None and hard_negative != "trees_walls":
            auto_boxes = detect_coco_boxes(model, image_path, conf=conf, imgsz=imgsz)
        elif model is None and hard_negative is None:
            stats.skipped_images += 1

        lines = merge_labels(
            existing,
            auto_boxes,
            keep_plates=effective_keep_plates,
            include_classes=include_classes,
        )
        stats.auto_labels += len([ln for ln in lines if not ln.startswith(f"{PLATE_CLASS_ID} ")])
        if not lines:
            stats.empty_labels += 1
        for raw in lines:
            parsed = parse_yolo_line(raw)
            if parsed is not None:
                stats.add(parsed[0])
        if not dry_run:
            label_path.write_text(("\n".join(lines) + "\n") if lines else "", encoding="utf-8")
    return stats


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Semi-auto-labeling 6 kelas v8 (number-plate + 5 kelas COCO).",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Pemetaan COCO -> v8: 2->1 car, 3->2 motorcycle, 5->3 bus, "
            "7->4 truck, 0->5 person. Kelas lain = background negatif."
        ),
    )
    parser.add_argument("--images", type=Path, required=True, help="Folder citra")
    parser.add_argument("--labels", type=Path, required=True, help="Folder label YOLO .txt")
    parser.add_argument(
        "--model",
        default="yolo11n.pt",
        help="Bobot pretrained COCO (yolo11n.pt / yolov8n.pt). Default: yolo11n.pt",
    )
    parser.add_argument("--conf", type=float, default=0.25, help="Ambang confidence deteksi COCO")
    parser.add_argument("--imgsz", type=int, default=640, help="Ukuran inferensi COCO")
    parser.add_argument(
        "--hard-negative",
        choices=HARD_NEGATIVE_PROFILES,
        default=None,
        help="Profil folder distraktor/hard-negative",
    )
    parser.add_argument(
        "--drop-plate-labels",
        action="store_true",
        help="Jangan pertahankan label 0 number-plate yang sudah ada",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Hitung statistik saja, jangan tulis file label",
    )
    parser.add_argument(
        "--stats-json",
        type=Path,
        default=None,
        help="Opsional: tulis ringkasan statistik ke berkas JSON",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_arg_parser().parse_args(argv)

    model = None
    if args.hard_negative != "trees_walls":
        model = load_coco_model(args.model)
        if model is None:
            print(
                f"[peringatan] Model COCO '{args.model}' tidak bisa dimuat "
                "(ultralytics belum terpasang / bobot tidak ada). "
                "Hanya label 0 number-plate yang dipertahankan.",
                file=sys.stderr,
            )

    stats = label_directory(
        args.images,
        args.labels,
        model=model,
        conf=args.conf,
        imgsz=args.imgsz,
        hard_negative=args.hard_negative,
        dry_run=args.dry_run,
        keep_plates=not args.drop_plate_labels,
    )

    mode = "DRY-RUN" if args.dry_run else "TULIS"
    profile = args.hard_negative or "normal"
    print(f"[{mode}] profil={profile} model={args.model if model else 'none'}")
    print(stats.render())
    if args.stats_json is not None and not args.dry_run:
        args.stats_json.parent.mkdir(parents=True, exist_ok=True)
        args.stats_json.write_text(
            json.dumps(stats.as_dict(), indent=2, ensure_ascii=False), encoding="utf-8"
        )
        print(f"Ringkasan JSON: {args.stats_json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
