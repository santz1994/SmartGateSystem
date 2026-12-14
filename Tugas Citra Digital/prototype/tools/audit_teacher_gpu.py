#!/usr/bin/env python3
"""Teacher Audit & Pemisahan ``kendaraan/campuran/`` berbasis ``yolo11l.pt`` (GPU T4 / CPU).

Dirancang untuk dijalankan di **Google Colab GPU T4** (via VS Code kernel atau
notebook ``a_YOLOv11n.ipynb`` / ``a_YOLOv8n.ipynb``) agar audit 1.850+ foto
``mobil/`` & ``motor/`` selesai dalam hitungan detik (bukan puluhan menit di CPU).

Fitur utama
-----------
1. **Auto-detect CUDA**: memakai ``device=0`` (GPU T4) otomatis bila
   ``torch.cuda.is_available()`` bernilai ``True``, fallback ke ``cpu``.
2. **Teacher Model Besar**: default ``yolo11l.pt`` (COCO 80 kelas, mAP 53.4)
   untuk memisahkan dengan akurat:
   - **Close-up plat** (lebar plat >= 45% atau luas >= 12% frame) → ``plat_nomor/``
     (label kendaraan palsu dibuang, hanya ``0 number-plate`` dipertahankan).
   - **Scene jalan ramai multi-kendaraan** (terdeteksi >= 2 jenis kendaraan berbeda
     dengan confidence >= ``mixed_conf``, mis. ``car`` + ``motorcycle`` dalam 1 frame)
     → ``kendaraan/campuran/`` (seluruh label 6 kelas dipertahankan untuk training).
   - **Kendaraan tunggal (Perpol No. 7 Tahun 2021)**:
     - ``car`` → ``kendaraan/mobil/``
     - ``motorcycle`` → ``kendaraan/motor/``
     - ``truck`` (conf >= 0.55) → ``kendaraan/truk/``
     - ``bus`` (conf >= 0.55) → ``kendaraan/bus/``
3. **Auto-Labeling 6 Kelas Konsisten**: mempertahankan seluruh label asli
   ``0 number-plate`` dan memperbarui kotak kelas ``1..5`` dari teacher
   ``yolo11l.pt`` melalui ``tools/autolabel_multiclass.py::merge_labels()``.
4. **Sinkronisasi Manifest**: menulis ulang ``categorized/train.txt``,
   ``val.txt``, ``test.txt``, dan ``teacher_audit_report.json``.

Pemakaian::

    # Simulasi saja (tanpa memindahkan berkas)
    python tools/audit_teacher_gpu.py --dry-run

    # Eksekusi nyata di Colab GPU T4 (auto-detect CUDA)
    python tools/audit_teacher_gpu.py --apply --model yolo11l.pt

    # Audit seluruh folder kendaraan (termasuk truk & bus)
    python tools/audit_teacher_gpu.py --apply --all-vehicles
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import autolabel_multiclass as _autolabel  # noqa: E402
from tools import organize_all_datasets as _org  # noqa: E402
from tools import rebuild_clean_dataset as _rcd  # noqa: E402

DEST_CAMPURAN = "kendaraan/campuran"
DEFAULT_TEACHER_MODEL = "yolo11l.pt"
DEFAULT_SCAN_FOLDERS: tuple[str, ...] = (
    "kendaraan/mobil",
    "kendaraan/motor",
    DEST_CAMPURAN,
)
ALL_VEHICLE_FOLDERS: tuple[str, ...] = (
    "kendaraan/mobil",
    "kendaraan/motor",
    "kendaraan/truk",
    "kendaraan/bus",
    DEST_CAMPURAN,
)

# Ambang minimum agar 2+ jenis kendaraan dalam 1 frame diklasifikasikan sebagai campuran
DEFAULT_MIXED_CONF = 0.35
DEFAULT_BUS_TRUCK_CONF = 0.55


def detect_device(requested: str | None = None) -> int | str:
    """Auto-detect CUDA (``0`` bila GPU tersedia, fallback ``'cpu'``)."""
    if requested is not None and str(requested).strip() != "":
        val = str(requested).strip().lower()
        if val == "cpu":
            return "cpu"
        try:
            return int(val)
        except ValueError:
            return val
    try:
        import torch  # type: ignore[import-not-found]

        if torch.cuda.is_available():
            return 0
    except Exception:  # noqa: BLE001
        pass
    return "cpu"


def classify_teacher_scene(
    plate_boxes: Sequence[tuple[float, float, float, float]],
    vehicles: Sequence[dict[str, Any]],
    size: tuple[int, int],
    *,
    current_dest: str = "kendaraan/mobil",
    mixed_conf: float = DEFAULT_MIXED_CONF,
    bus_truck_conf: float = DEFAULT_BUS_TRUCK_CONF,
) -> tuple[str, str]:
    """Tentukan folder tujuan v8 (termasuk ``kendaraan/campuran``) dari deteksi teacher.

    Mengembalikan ``(destination_subpath, reason)``.
    """
    # 1. Close-up plate guard -> selalu plat_nomor
    if plate_boxes and _rcd.is_closeup_plate(plate_boxes):
        return _rcd.DEST_PLATE, "closeup_plate"

    if not vehicles:
        if plate_boxes:
            return _rcd.DEST_PLATE, "no_vehicle_detected"
        return current_dest, "keep_current_no_vehicle"

    # 2. Saring deteksi kendaraan yang cukup yakin (bus/truck butuh conf lebih ketat)
    confident_vehicles: list[dict[str, Any]] = []
    for v in vehicles:
        cid = int(v["class_id"])
        conf = float(v.get("conf", 0.0))
        min_c = bus_truck_conf if cid in (3, 4) else mixed_conf
        if conf >= min_c:
            confident_vehicles.append(v)

    # 3. Cek apakah ada >= 2 jenis kendaraan berbeda yang sama-sama yakin -> campuran
    distinct_classes = {int(v["class_id"]) for v in confident_vehicles}
    if len(distinct_classes) >= 2:
        cls_names = "+".join(_autolabel.sgs_class_name(c) for c in sorted(distinct_classes))
        return DEST_CAMPURAN, f"multi_vehicle({cls_names})"

    # 4. Satu jenis kendaraan dominan -> ikuti aturan Perpol 7/2021
    dom = _rcd.dominant_vehicle_class_strict(plate_boxes, vehicles, size)
    if dom is None:
        return current_dest, "keep_current"
    dest = _org.VEHICLE_DIR.get(dom, "kendaraan/mobil")
    return dest, f"single_vehicle({_autolabel.sgs_class_name(dom)})"


@dataclass
class AuditMove:
    image_path: Path
    label_path: Path
    src_dest: str
    dst_dest: str
    reason: str
    detected: dict[str, Any]


def _predict_batch_with_device(
    model: Any,
    image_paths: Sequence[Path],
    *,
    device: int | str,
    conf: float = 0.25,
    imgsz: int = 640,
    batch_size: int = 32,
) -> dict[str, dict[str, Any]]:
    results_map: dict[str, dict[str, Any]] = {
        str(p): {"vehicles": [], "persons": [], "size": (0, 0)} for p in image_paths
    }
    if model is None or not image_paths:
        return results_map

    for start in range(0, len(image_paths), batch_size):
        chunk = [str(p) for p in image_paths[start : start + batch_size]]
        try:
            preds = model.predict(
                chunk, conf=conf, imgsz=imgsz, device=device, verbose=False
            )
        except Exception:  # noqa: BLE001
            continue
        for path_str, res in zip(chunk, preds):
            results_map[path_str] = _org._parse_coco_result(res)
        done = min(start + batch_size, len(image_paths))
        if done % 256 == 0 or done == len(image_paths):
            print(f"  [teacher] {done}/{len(image_paths)} gambar ...", flush=True)
    return results_map


def refresh_manifests(data_root: Path, *, val_ratio: float = 0.10) -> dict[str, int]:
    """Tulis ulang ``categorized/{train,val,test}.txt`` agar selalu sinkron."""
    cat_root = data_root / "categorized"
    pool_paths: list[tuple[str, Path]] = []
    for img in sorted(cat_root.rglob("*")):
        if not img.is_file() or img.suffix.lower() not in _rcd.IMG_EXTS:
            continue
        if img.parent.name != "images":
            continue
        pool_paths.append((_org.sha256_of(img), img))

    pool_paths.sort(key=lambda item: (item[0], item[1].as_posix()))
    val_count = max(1, int(len(pool_paths) * val_ratio)) if pool_paths else 0
    val_shas = {sha for sha, _ in pool_paths[:val_count]}

    train_lines = [p.resolve().as_posix() for sha, p in pool_paths if sha not in val_shas]
    val_lines = [p.resolve().as_posix() for sha, p in pool_paths if sha in val_shas]

    test_dir = data_root / "test" / "images"
    test_imgs = (
        sorted(p for p in test_dir.iterdir() if p.is_file() and p.suffix.lower() in _rcd.IMG_EXTS)
        if test_dir.is_dir()
        else []
    )
    test_lines = [p.resolve().as_posix() for p in test_imgs]

    (cat_root / "train.txt").write_text("\n".join(train_lines) + ("\n" if train_lines else ""), encoding="utf-8")
    (cat_root / "val.txt").write_text("\n".join(val_lines) + ("\n" if val_lines else ""), encoding="utf-8")
    (cat_root / "test.txt").write_text("\n".join(test_lines) + ("\n" if test_lines else ""), encoding="utf-8")
    return {"train": len(train_lines), "val": len(val_lines), "test": len(test_lines)}


def run_teacher_audit(
    data_root: Path,
    *,
    model_name: str = DEFAULT_TEACHER_MODEL,
    device: int | str | None = None,
    scan_folders: Sequence[str] = DEFAULT_SCAN_FOLDERS,
    conf: float = 0.25,
    mixed_conf: float = DEFAULT_MIXED_CONF,
    bus_truck_conf: float = DEFAULT_BUS_TRUCK_CONF,
    imgsz: int = 640,
    batch_size: int | None = None,
    apply: bool = False,
    update_labels: bool = True,
    limit: int | None = None,
    model_obj: Any = None,
) -> dict[str, Any]:
    """Jalankan audit teacher ``yolo11l.pt`` + pemisahan ``kendaraan/campuran/``."""
    started = time.time()
    cat_root = data_root / "categorized"
    resolved_device = detect_device(None if device is None else str(device))
    eff_batch = batch_size or (32 if resolved_device != "cpu" else 16)

    if model_obj is None:
        from ultralytics import YOLO

        model_obj = YOLO(model_name)

    entries: list[tuple[Path, Path, str]] = []
    for rel in scan_folders:
        img_dir = cat_root / rel / "images"
        lbl_dir = cat_root / rel / "labels"
        if not img_dir.is_dir():
            continue
        for img in sorted(img_dir.iterdir()):
            if img.is_file() and img.suffix.lower() in _rcd.IMG_EXTS:
                entries.append((img, lbl_dir / f"{img.stem}.txt", rel))

    if limit is not None:
        entries = entries[:limit]

    print(
        f"=== Teacher Audit ({model_name}) | device={resolved_device} | "
        f"batch={eff_batch} | gambar={len(entries)} | mode={'APPLY' if apply else 'DRY-RUN'} ===",
        flush=True,
    )

    detections = _predict_batch_with_device(
        model_obj,
        [e[0] for e in entries],
        device=resolved_device,
        conf=conf,
        imgsz=imgsz,
        batch_size=eff_batch,
    )

    moves: list[AuditMove] = []
    transitions: Counter = Counter()
    reasons: Counter = Counter()

    for img_path, lbl_path, src_rel in entries:
        plates, _ = _org.parse_label_file(lbl_path)
        det = detections.get(str(img_path), {"vehicles": [], "persons": [], "size": (0, 0)})
        dst_rel, reason = classify_teacher_scene(
            plates,
            det.get("vehicles", []),
            det.get("size", (0, 0)),
            current_dest=src_rel,
            mixed_conf=mixed_conf,
            bus_truck_conf=bus_truck_conf,
        )
        moves.append(AuditMove(img_path, lbl_path, src_rel, dst_rel, reason, det))
        transitions[f"{src_rel} -> {dst_rel}"] += 1
        reasons[reason] += 1

    moved_count = 0
    if apply:
        (cat_root / DEST_CAMPURAN / "images").mkdir(parents=True, exist_ok=True)
        (cat_root / DEST_CAMPURAN / "labels").mkdir(parents=True, exist_ok=True)

        for mv in moves:
            dst_img_dir = cat_root / mv.dst_dest / "images"
            dst_lbl_dir = cat_root / mv.dst_dest / "labels"
            dst_img_dir.mkdir(parents=True, exist_ok=True)
            dst_lbl_dir.mkdir(parents=True, exist_ok=True)

            target_img = mv.image_path
            target_lbl = mv.label_path
            if mv.dst_dest != mv.src_dest:
                new_name = _rcd._unique_staged_name(dst_img_dir, mv.image_path.stem, mv.image_path.suffix.lower())
                target_img = dst_img_dir / new_name
                shutil.move(str(mv.image_path), str(target_img))
                target_lbl = dst_lbl_dir / f"{Path(new_name).stem}.txt"
                if mv.label_path.is_file():
                    shutil.move(str(mv.label_path), str(target_lbl))
                else:
                    target_lbl.write_text("", encoding="utf-8")
                moved_count += 1

            if update_labels:
                existing = (
                    target_lbl.read_text(encoding="utf-8", errors="replace").splitlines()
                    if target_lbl.is_file()
                    else []
                )
                if mv.dst_dest == _rcd.DEST_PLATE:
                    # Close-up plate: pertahankan hanya 0 number-plate
                    lines = [ln for ln in existing if ln.strip().startswith("0 ")]
                else:
                    auto_boxes = _rcd._detected_to_auto_boxes(mv.detected)
                    lines = _autolabel.merge_labels(existing, auto_boxes, keep_plates=True)
                target_lbl.write_text(("\n".join(lines) + "\n") if lines else "", encoding="utf-8")

        manifests = refresh_manifests(data_root)
    else:
        manifests = {}

    summary = {
        "model": model_name,
        "device": str(resolved_device),
        "scanned": len(entries),
        "moved": moved_count if apply else sum(1 for m in moves if m.dst_dest != m.src_dest),
        "apply": apply,
        "transitions": dict(transitions.most_common()),
        "reasons": dict(reasons.most_common(15)),
        "manifests": manifests,
        "elapsed_seconds": round(time.time() - started, 1),
    }
    if apply:
        report_path = cat_root / "teacher_audit_report.json"
        report_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    return summary


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", type=Path, default=ROOT / "plat-nomor")
    parser.add_argument("--model", default=DEFAULT_TEACHER_MODEL, help="Teacher YOLO (default: yolo11l.pt)")
    parser.add_argument("--device", default=None, help="CUDA device (mis. 0) atau cpu (default: auto-detect)")
    parser.add_argument("--conf", type=float, default=0.25)
    parser.add_argument("--mixed-conf", type=float, default=DEFAULT_MIXED_CONF)
    parser.add_argument("--bus-truck-conf", type=float, default=DEFAULT_BUS_TRUCK_CONF)
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--batch-size", type=int, default=None)
    parser.add_argument("--all-vehicles", action="store_true", help="Pindai semua folder kendaraan (termasuk truk & bus)")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--dry-run", action="store_true", help="Simulasi saja (default)")
    parser.add_argument("--apply", action="store_true", help="Eksekusi pemindahan & update label 6 kelas")
    args = parser.parse_args(argv)

    scan = ALL_VEHICLE_FOLDERS if args.all_vehicles else DEFAULT_SCAN_FOLDERS
    summary = run_teacher_audit(
        args.data_root.resolve(),
        model_name=args.model,
        device=args.device,
        scan_folders=scan,
        conf=args.conf,
        mixed_conf=args.mixed_conf,
        bus_truck_conf=args.bus_truck_conf,
        imgsz=args.imgsz,
        batch_size=args.batch_size,
        apply=args.apply,
        limit=args.limit,
    )
    print("\n--- Ringkasan Transisi ---")
    for k, v in summary["transitions"].items():
        print(f"  {v:>5}  {k}")
    print(f"\nDipindah: {summary['moved']}/{summary['scanned']} ({summary['elapsed_seconds']}s)")
    if summary["manifests"]:
        print(f"Manifest: {summary['manifests']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
