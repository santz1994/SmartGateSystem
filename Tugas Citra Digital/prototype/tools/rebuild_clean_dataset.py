#!/usr/bin/env python3
"""Clean Rebuild Dataset v8 dari sumber bersih (anti-kehilangan & anti-leakage).

Pipeline terstruktur 3 tahap untuk membangun ulang seluruh dataset training YOLO
dari sumber mentah bersih ke struktur kategori fisik v8 yang siap diaudit penguji:

1. **Tahap 1 — Pre-Flight Check Sumber Data (WAJIB sebelum menghapus apa pun)**:
   - Memindai arsip ZIP deteksi lokal di ``dataset_extra/downloads/``,
     ``Tugas Citra Digital/prototype/``, dan root repositori
     (``smartgate-dataset-merged.zip``, ``Indonesia License Plate Detection*.zip``,
     ``Kaggle plate dataset.zip``, dll.; mengabaikan arsip OCR-only & artefak bobot).
   - Memeriksa folder foto nyata lokal (``dataset_extra/plates``, ``dataset_extra/no_plates``)
     dan atribusi ``SOURCES.md``.
   - Memeriksa kredensial unduhan otomatis (``ROBOFLOW_API_KEY``, ``KAGGLE_USERNAME`` /
     ``KAGGLE_KEY`` / ``~/.kaggle/kaggle.json``).
   - Mendukung unduhan sumber publik tanpa login: **IndoTraffic Dataset**
     (``https://github.com/ekasuartawan82/indotraffic-dataset``) dan **Wikimedia Commons**
     (via ``tools/fetch_samples.py`` dengan mempertahankan ``SOURCES.md``).
   - **Aturan Pengaman Keras**: dilarang menghapus folder training lama bila sumber
     mentah tidak tersedia, kecuali ``--from-existing-backup`` diaktifkan (memindahkan
     foto bersih existing ke staging sementara sebelum membersihkan struktur lama).
   - **Pengecualian Penuh (tidak pernah disentuh/dihapus)**: ``data/``,
     ``dataset_extra/ocr_reference/``, ``dataset_extra/SOURCES.md``,
     ``data/samples/SOURCES.md``, ``runs/``, ``.venv/``, ``__pycache__/``.

2. **Tahap 2 — Pembersihan Total & Quality + Deduplication Filter**:
   - Mengirim folder training lama & artefak usang ke Recycle Bin via ``send2trash``:
     ``plat-nomor/{train,valid,test,distractors,categorized,folds}``,
     ``dataset_merged/``, ``datasets/detection/yolo_format/``.
   - Mengekstrak seluruh foto nyata dari sumber bersih ke staging area sementara.
   - Membuang file korup / 0 byte / tidak terbaca OpenCV, duplikat ``SHA-256``,
     *near-duplicate* ``dHash`` 64-bit, resolusi terlalu kecil (``w < 80`` atau
     ``h < 40``), buram/polos ekstrem (``Laplacian variance < 10``), diagram/PNG
     non-foto, dan kasus ``plate_outside``.

3. **Tahap 3 — Kategorisasi Fisik v8, Hold-Out Test 10%, Auto-Labeling & 5-Fold CV**:
   - Memakai YOLO COCO (``yolov8n.pt`` / ``yolo11n.pt``) + label plat asli
     (``0 number-plate``) + ``app.pipeline.plate_inside_vehicle()``.
   - Memisahkan **10% stratified hold-out test** ke ``plat-nomor/test/{images,labels}``
     (anti-leakage ``dHash``, tidak pernah masuk pool training 5-Fold).
   - Menyusun pool training/validasi ke ``plat-nomor/categorized/`` (7 folder fisik):
     ``kendaraan/{mobil,motor,truk,bus}``, ``plat_nomor``,
     ``non_kendaraan/{manusia,pohon_dinding}``.
   - Opsional (aktif secara default pada ``--apply``): menjalankan
     ``tools/autolabel_multiclass.py`` dan ``tools/prepare_kfold.py --multiclass``.

Pemakaian::

    # Pre-flight check + simulasi penuh tanpa menyentuh file apa pun
    python tools/rebuild_clean_dataset.py --dry-run

    # Eksekusi nyata clean rebuild (memakai sumber mentah bersih)
    python tools/rebuild_clean_dataset.py --apply

    # Fallback aman bila tidak ada ZIP lokal (backup existing ke staging dulu)
    python tools/rebuild_clean_dataset.py --apply --from-existing-backup
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Sequence

ROOT = Path(__file__).resolve().parent.parent
REPO_ROOT = ROOT.parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import pipeline as app_pipeline  # noqa: E402
from tools import autolabel_multiclass as _autolabel  # noqa: E402
from tools import organize_all_datasets as _org  # noqa: E402
from tools import prepare_kfold as _kfold  # noqa: E402

IMG_EXTS: frozenset[str] = frozenset({".jpg", ".jpeg", ".png", ".bmp", ".webp"})
PLATE_CLASS_ID = 0
PERSON_CLASS_ID = 5

INDOTRAFFIC_REPO_URL = "https://github.com/ekasuartawan82/indotraffic-dataset"
INDOTRAFFIC_ZIP_URLS = (
    "https://github.com/ekasuartawan82/indotraffic-dataset/archive/refs/heads/main.zip",
    "https://github.com/ekasuartawan82/indotraffic-dataset/archive/refs/heads/master.zip",
)

# Arsip yang BUKAN sumber deteksi kendaraan/plat (OCR glyphs / model artifacts)
NON_DETECTION_ZIP_KEYWORDS = (
    "alpr-indonesia-dataset",
    "smartgate-artifacts",
    "smartgate-model-test-bundle",
    "colab-2-results",
    "ocr",
)

# Pola nama ZIP deteksi mentah yang dikenali
DETECTION_ZIP_KEYWORDS = (
    "smartgate-dataset-merged",
    "smartgate-all-datasets",
    "indonesia license plate",
    "kaggle plate",
    "no-plate-backgrounds",
    "dataset-extra-package",
    "indotraffic",
    "plat-nomor",
    "license-plate",
    "license_plate",
)

# Folder training lama & artefak usang yang dibersihkan saat --apply
CLEANUP_TARGETS_REL: tuple[str, ...] = (
    "plat-nomor/train",
    "plat-nomor/valid",
    "plat-nomor/test",
    "plat-nomor/distractors",
    "plat-nomor/categorized",
    "plat-nomor/folds",
    "dataset_merged",
    "datasets/detection/yolo_format",
)

# Folder/berkas yang DILARANG KERAS disentuh atau dihapus
PROTECTED_REL_PREFIXES: tuple[str, ...] = (
    "data",
    "dataset_extra/ocr_reference",
    "dataset_extra/SOURCES.md",
    "data/samples/SOURCES.md",
    "runs",
    ".venv",
    "__pycache__",
)

CATEGORY_DIRS: tuple[str, ...] = _org.CATEGORY_DIRS
DEST_PLATE = _org.DEST_PLATE
DEST_PERSON = _org.DEST_PERSON
DEST_BACKGROUND = _org.DEST_BACKGROUND


# ---------------------------------------------------------------------------
# Pengaman Path & Recycle Bin
# ---------------------------------------------------------------------------

def is_protected_path(target: Path, prototype_root: Path = ROOT) -> bool:
    """Kembalikan ``True`` bila ``target`` berada di area yang dilindungi."""
    try:
        resolved_target = target.resolve()
        resolved_root = prototype_root.resolve()
    except OSError:
        return True

    # Juga lindungi .venv / .git di level repo root
    for part in resolved_target.parts:
        if part in {".venv", "venv", ".git", "__pycache__"}:
            return True

    if not resolved_target.is_relative_to(resolved_root):
        return False

    rel = resolved_target.relative_to(resolved_root).as_posix().lower()
    if rel in {"", "."}:
        return True
    for prefix in PROTECTED_REL_PREFIXES:
        p = prefix.lower()
        if rel == p or rel.startswith(p + "/"):
            return True
    return False


def safe_trash(path: Path, *, prototype_root: Path = ROOT) -> str:
    """Kirim berkas/folder ke Recycle Bin via ``send2trash`` dengan guard ketat.

    Menolak menghapus path apa pun yang termasuk area dilindungi
    (``data/``, ``dataset_extra/ocr_reference/``, ``SOURCES.md``, ``runs/``,
    ``.venv/``, ``__pycache__/``).
    """
    if is_protected_path(path, prototype_root):
        raise PermissionError(f"DITOLAK: path dilindungi tidak boleh dihapus: {path}")
    if not path.exists():
        return "missing"

    try:
        from send2trash import send2trash  # type: ignore[import-not-found]

        send2trash(str(path))
        return "send2trash"
    except ImportError:
        pass
    except Exception:  # noqa: BLE001
        pass

    return _org.trash_path(path)


# ---------------------------------------------------------------------------
# Tahap 1 — Pre-Flight Check Sumber Data
# ---------------------------------------------------------------------------

@dataclass
class SourceInventory:
    local_detection_zips: list[Path] = field(default_factory=list)
    local_extra_dirs: list[Path] = field(default_factory=list)
    local_sources_md: list[Path] = field(default_factory=list)
    existing_training_images: int = 0
    roboflow_api_key: bool = False
    kaggle_configured: bool = False
    indotraffic_cached: bool = False
    ready: bool = False
    missing_hints: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "local_detection_zips": [str(p) for p in self.local_detection_zips],
            "local_extra_dirs": [str(p) for p in self.local_extra_dirs],
            "local_sources_md": [str(p) for p in self.local_sources_md],
            "existing_training_images": self.existing_training_images,
            "roboflow_api_key": self.roboflow_api_key,
            "kaggle_configured": self.kaggle_configured,
            "indotraffic_cached": self.indotraffic_cached,
            "ready": self.ready,
            "missing_hints": list(self.missing_hints),
        }


def _is_detection_zip(path: Path) -> bool:
    name = path.name.lower()
    if any(bad in name for bad in NON_DETECTION_ZIP_KEYWORDS):
        return False
    if any(good in name for good in DETECTION_ZIP_KEYWORDS):
        return True
    # Fallback: cek apakah ZIP berisi struktur YOLO (images/ + labels/ atau banyak gambar)
    try:
        with zipfile.ZipFile(path) as zf:
            names = zf.namelist()[:200]
            has_img = any(Path(n).suffix.lower() in IMG_EXTS for n in names)
            has_lbl = any(n.lower().endswith(".txt") and "labels" in n.lower() for n in names)
            return has_img and has_lbl
    except (zipfile.BadZipFile, OSError):
        return False


def _has_json_key(path: Path, required_keys: tuple[str, ...]) -> bool:
    try:
        if not path.is_file():
            return False
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return False
        return all(bool(str(data.get(k, "")).strip()) for k in required_keys)
    except (PermissionError, OSError, json.JSONDecodeError):
        return False


def _has_kaggle_json(repo_root: Path | None = None, *, check_home: bool = True) -> bool:
    candidates: list[Path] = []
    if check_home:
        candidates.append(Path.home() / ".kaggle" / "kaggle.json")
    if repo_root is not None:
        candidates.append(repo_root / "docs" / "api" / "kaggle.json")
    return any(_has_json_key(p, ("username", "key")) for p in candidates)


def _has_roboflow_json(repo_root: Path | None = None) -> bool:
    if repo_root is None:
        return False
    return _has_json_key(repo_root / "docs" / "api" / "roboflow.json", ("key",))


def preflight_check(
    prototype_root: Path = ROOT,
    repo_root: Path | None = None,
    *,
    env: dict[str, str] | None = None,
    from_existing_backup: bool = False,
    check_home_kaggle: bool = True,
) -> SourceInventory:
    """Audit ketersediaan sumber data mentah lokal & kredensial online.

    WAJIB dipanggil sebelum menghapus folder training lama.
    """
    repo = repo_root or prototype_root.parent.parent
    environ = os.environ if env is None else env
    inv = SourceInventory()

    # 1. Pindai arsip ZIP deteksi lokal di downloads/, prototype/, dan repo root
    search_dirs = [
        prototype_root / "dataset_extra" / "downloads",
        prototype_root,
        repo,
    ]
    seen_zips: set[Path] = set()
    for folder in search_dirs:
        if not folder.is_dir():
            continue
        for candidate in sorted(folder.glob("*.zip")):
            resolved = candidate.resolve()
            if resolved in seen_zips:
                continue
            if _is_detection_zip(resolved):
                seen_zips.add(resolved)
                inv.local_detection_zips.append(resolved)
                if "indotraffic" in resolved.name.lower():
                    inv.indotraffic_cached = True

    # 2. Cek folder foto nyata tambahan lokal (Wikimedia) & SOURCES.md
    for rel in ("dataset_extra/plates", "dataset_extra/no_plates"):
        folder = prototype_root / rel
        if folder.is_dir() and any(
            p.is_file() and p.suffix.lower() in IMG_EXTS for p in folder.rglob("*")
        ):
            inv.local_extra_dirs.append(folder.resolve())

    for rel in ("dataset_extra/SOURCES.md", "data/samples/SOURCES.md"):
        src_md = prototype_root / rel
        if src_md.is_file():
            inv.local_sources_md.append(src_md.resolve())

    # 3. Hitung foto training existing (untuk informasi / mode --from-existing-backup)
    plat_root = prototype_root / "plat-nomor"
    if plat_root.is_dir():
        inv.existing_training_images = sum(
            1 for p in plat_root.rglob("*") if p.is_file() and p.suffix.lower() in IMG_EXTS
        )

    # 4. Cek kredensial unduhan otomatis (env vars, ~/.kaggle/kaggle.json, docs/api/*.json)
    inv.roboflow_api_key = bool(
        environ.get("ROBOFLOW_API_KEY", "").strip() or _has_roboflow_json(repo)
    )
    inv.kaggle_configured = bool(
        (environ.get("KAGGLE_USERNAME", "").strip() and environ.get("KAGGLE_KEY", "").strip())
        or _has_kaggle_json(repo, check_home=check_home_kaggle)
    )

    # 5. Evaluasi kesiapan (Aturan Pengaman Keras)
    has_raw_archive = len(inv.local_detection_zips) > 0
    has_api_creds = inv.roboflow_api_key or inv.kaggle_configured
    has_backup_fallback = from_existing_backup and inv.existing_training_images > 0

    inv.ready = has_raw_archive or has_api_creds or has_backup_fallback

    if not inv.ready:
        inv.missing_hints = [
            "Siapkan arsip ZIP mentah di 'Tugas Citra Digital/prototype/dataset_extra/downloads/' "
            "atau 'Tugas Citra Digital/prototype/' (mis. smartgate-dataset-merged.zip, "
            "Indonesia License Plate Detection.v1i.yolov8.zip, Kaggle plate dataset.zip).",
            "Atau set environment ROBOFLOW_API_KEY / KAGGLE_USERNAME+KAGGLE_KEY (~/.kaggle/kaggle.json).",
            "Atau jalankan dengan --from-existing-backup untuk mengamankan foto bersih existing "
            "ke staging sementara sebelum membersihkan struktur lama.",
        ]
    return inv


def fetch_indotraffic_dataset(downloads_dir: Path, *, timeout: int = 120) -> Path | None:
    """Unduh arsip publik IndoTraffic Dataset dari GitHub (tanpa login)."""
    import requests

    downloads_dir.mkdir(parents=True, exist_ok=True)
    target = downloads_dir / "indotraffic-dataset.zip"
    if target.is_file() and target.stat().st_size > 1024:
        print(f"  [IndoTraffic] arsip sudah ada: {target.name}")
        return target

    headers = {"User-Agent": "SmartGateCleanRebuild/1.0"}
    for url in INDOTRAFFIC_ZIP_URLS:
        try:
            print(f"  [IndoTraffic] mengunduh {url} ...", flush=True)
            resp = requests.get(url, headers=headers, timeout=timeout, stream=True)
            if resp.status_code != 200:
                continue
            with target.open("wb") as fh:
                for chunk in resp.iter_content(chunk_size=1 << 16):
                    if chunk:
                        fh.write(chunk)
            if zipfile.is_zipfile(target):
                print(f"  [IndoTraffic] berhasil: {target} ({target.stat().st_size:,} bytes)")
                return target
            target.unlink(missing_ok=True)
        except Exception as exc:  # noqa: BLE001
            print(f"  [IndoTraffic] gagal dari {url}: {exc}")
            target.unlink(missing_ok=True)
    return None


def fetch_wikimedia_samples(
    prototype_root: Path = ROOT, *, positives: int = 12, negatives: int = 12
) -> bool:
    """Panggil ``tools/fetch_samples.py`` untuk menambah foto Wikimedia berlisensi bebas."""
    script = prototype_root / "tools" / "fetch_samples.py"
    if not script.is_file():
        return False
    cmd = [
        sys.executable,
        str(script),
        "--positives",
        str(positives),
        "--negatives",
        str(negatives),
    ]
    res = subprocess.run(cmd, cwd=str(prototype_root), check=False)
    return res.returncode == 0


# ---------------------------------------------------------------------------
# Tahap 2 — Ekstraksi Staging, Quality Filter & Deduplication (SHA-256 + dHash)
# ---------------------------------------------------------------------------

@dataclass
class StagedSample:
    image_path: Path
    label_path: Path | None
    source_name: str
    origin_split: str = ""
    has_label_file: bool = False
    plate_boxes: list[tuple[float, float, float, float]] = field(default_factory=list)
    label_classes: set[int] = field(default_factory=set)
    detected: dict[str, Any] = field(default_factory=dict)
    diag: dict[str, Any] = field(default_factory=dict)
    sha256: str = ""
    dhash: int = 0
    width: int = 0
    height: int = 0
    category: str = ""
    destination: str = ""
    decision: str = "keep"   # keep | test | reject
    reason: str = ""


def _unique_staged_name(dest_dir: Path, stem: str, suffix: str) -> str:
    candidate = f"{stem}{suffix}"
    if not (dest_dir / candidate).exists():
        return candidate
    for idx in range(2, 100000):
        candidate = f"{stem}__{idx}{suffix}"
        if not (dest_dir / candidate).exists():
            return candidate
    return f"{stem}__{int(time.time())}{suffix}"


def _extract_detection_zip(zip_path: Path, stage_dir: Path) -> list[StagedSample]:
    """Ekstrak pasangan gambar + label YOLO dari arsip ZIP ke ``stage_dir``."""
    samples: list[StagedSample] = []
    img_out = stage_dir / "images"
    lbl_out = stage_dir / "labels"
    img_out.mkdir(parents=True, exist_ok=True)
    lbl_out.mkdir(parents=True, exist_ok=True)

    source_tag = zip_path.stem
    with zipfile.ZipFile(zip_path) as zf:
        entries = [n for n in zf.namelist() if not n.endswith("/")]
        # Indeks label berdasarkan (parent_dir_tanpa_images_labels, stem)
        label_map: dict[tuple[str, str], str] = {}
        label_by_stem: dict[str, str] = {}
        for name in entries:
            p = Path(name)
            if p.suffix.lower() != ".txt":
                continue
            parts_lower = [part.lower() for part in p.parts]
            if p.name.lower() in {"readme.txt", "readme.dataset.txt", "readme.roboflow.txt", "classes.txt"}:
                continue
            if "labels" in parts_lower:
                idx = parts_lower.index("labels")
                prefix = "/".join(p.parts[:idx])
                label_map[(prefix, p.stem)] = name
            label_by_stem.setdefault(p.stem, name)

        for name in entries:
            p = Path(name)
            if p.suffix.lower() not in IMG_EXTS:
                continue
            parts_lower = [part.lower() for part in p.parts]
            if any(skip in parts_lower for skip in ("ocr_reference", "__macosx")):
                continue

            origin_split = ""
            for sp in ("train", "valid", "val", "test"):
                if sp in parts_lower:
                    origin_split = sp
                    break

            lbl_entry: str | None = None
            if "images" in parts_lower:
                idx = parts_lower.index("images")
                prefix = "/".join(p.parts[:idx])
                lbl_entry = label_map.get((prefix, p.stem))
            if lbl_entry is None:
                lbl_entry = label_by_stem.get(p.stem)

            out_name = _unique_staged_name(img_out, p.stem, p.suffix.lower())
            out_img = img_out / out_name
            out_img.write_bytes(zf.read(name))

            out_lbl: Path | None = None
            has_lbl = False
            if lbl_entry is not None:
                out_lbl = lbl_out / f"{Path(out_name).stem}.txt"
                out_lbl.write_bytes(zf.read(lbl_entry))
                has_lbl = True

            samples.append(
                StagedSample(
                    image_path=out_img,
                    label_path=out_lbl,
                    source_name=source_tag,
                    origin_split=origin_split,
                    has_label_file=has_lbl,
                )
            )
    return samples


def _stage_directory(folder: Path, stage_dir: Path, source_name: str) -> list[StagedSample]:
    """Salin gambar (+ label YOLO bila ada) dari folder lokal ke ``stage_dir``."""
    samples: list[StagedSample] = []
    img_out = stage_dir / "images"
    lbl_out = stage_dir / "labels"
    img_out.mkdir(parents=True, exist_ok=True)
    lbl_out.mkdir(parents=True, exist_ok=True)

    for img in sorted(folder.rglob("*")):
        if not img.is_file() or img.suffix.lower() not in IMG_EXTS:
            continue
        if "ocr_reference" in img.as_posix().lower():
            continue

        lbl_src = _org.label_path_for(img)
        has_lbl = lbl_src.is_file()
        out_name = _unique_staged_name(img_out, img.stem, img.suffix.lower())
        out_img = img_out / out_name
        shutil.copy2(img, out_img)

        out_lbl: Path | None = None
        if has_lbl:
            out_lbl = lbl_out / f"{Path(out_name).stem}.txt"
            shutil.copy2(lbl_src, out_lbl)

        samples.append(
            StagedSample(
                image_path=out_img,
                label_path=out_lbl,
                source_name=source_name,
                has_label_file=has_lbl,
            )
        )
    return samples


def stage_clean_sources(
    inventory: SourceInventory,
    stage_dir: Path,
    *,
    prototype_root: Path = ROOT,
    from_existing_backup: bool = False,
) -> list[StagedSample]:
    """Kumpulkan seluruh foto sumber bersih ke folder staging sementara."""
    samples: list[StagedSample] = []

    for zp in inventory.local_detection_zips:
        print(f"  [stage] ekstrak ZIP: {zp.name} ...", flush=True)
        extracted = _extract_detection_zip(zp, stage_dir)
        print(f"          -> {len(extracted)} gambar", flush=True)
        samples.extend(extracted)

    for extra_dir in inventory.local_extra_dirs:
        rel_name = extra_dir.name
        print(f"  [stage] salin folder lokal: dataset_extra/{rel_name} ...", flush=True)
        copied = _stage_directory(extra_dir, stage_dir, source_name=f"dataset_extra/{rel_name}")
        print(f"          -> {len(copied)} gambar", flush=True)
        samples.extend(copied)

    if from_existing_backup and not inventory.local_detection_zips:
        plat_root = prototype_root / "plat-nomor"
        if plat_root.is_dir():
            print("  [stage] backup foto bersih existing dari plat-nomor/ ...", flush=True)
            backed = _stage_directory(plat_root, stage_dir, source_name="existing_backup")
            print(f"          -> {len(backed)} gambar", flush=True)
            samples.extend(backed)

    return samples


def check_sample_quality(image_path: Path, image_bgr: Any) -> tuple[dict[str, Any], str | None]:
    """Jalankan filter kualitas Tahap 2 pada satu berkas citra.

    Memeriksa:
    - File 0 byte / korup / tidak terbaca OpenCV
    - Resolusi minimum (``w >= 80`` dan ``h >= 40``)
    - Ketajaman (``Laplacian variance >= 10``)
    - Kecerahan ekstrem / warna polos / diagram non-foto
    """
    if not image_path.is_file() or image_path.stat().st_size == 0:
        return {"readable": False, "width": 0, "height": 0}, "file 0 byte"
    diag = _org.assess_quality(image_bgr)
    reason = _org.is_unsuitable(diag)
    return diag, reason


# Ambang Close-Up Plate Guard: jika plat memakan porsi besar frame,
# ini adalah foto close-up plat (`plat_nomor`), BUKAN bodi kendaraan/manusia.
CLOSEUP_PLATE_AREA_MIN = 0.12
CLOSEUP_PLATE_WIDTH_MIN = 0.45

# Ambang confidence ketat per kelas COCO (Perpol 7/2021 anti-noise):
# COCO sering salah melabeli MPV/SUV/minibus Indonesia sebagai bus/truck
# pada confidence rendah, sehingga bus & truck wajib confidence tinggi.
MIN_CONF_BUS_TRUCK = 0.55
MIN_CONF_PERSON_ONLY = 0.40


def is_closeup_plate(plate_boxes: Sequence[tuple[float, float, float, float]]) -> bool:
    """Deteksi foto close-up plat nomor dari proporsi luas/lebar bbox plat."""
    for x1, y1, x2, y2 in plate_boxes:
        bw = max(x2 - x1, 0.0)
        bh = max(y2 - y1, 0.0)
        if bw >= CLOSEUP_PLATE_WIDTH_MIN or (bw * bh) >= CLOSEUP_PLATE_AREA_MIN:
            return True
    return False


def dominant_vehicle_class_strict(
    plate_boxes: Sequence[tuple[float, float, float, float]],
    vehicles: Sequence[dict[str, Any]],
    size: tuple[int, int],
) -> int | None:
    """Pilih kelas kendaraan dominan berbasis containment + confidence (Perpol 7/2021).

    Menolak label ``bus`` (3) / ``truck`` (4) ber-confidence rendah (< 0.55) bila
    ada kandidat ``car`` (1) atau jika confidence di bawah ambang ketat.
    """
    if not vehicles:
        return None
    width, height = size

    # Saring bus/truck ber-confidence rendah agar MPV/SUV Indonesia tidak nyasar
    filtered = [
        v for v in vehicles
        if not (int(v["class_id"]) in (3, 4) and float(v.get("conf", 1.0)) < MIN_CONF_BUS_TRUCK)
    ]
    pool = filtered if filtered else list(vehicles)

    if width <= 0 or height <= 0 or not plate_boxes:
        best = max(pool, key=lambda v: (float(v.get("conf", 0.0)), _org._area(v["bbox"])))
        return int(best["class_id"])

    best_id: int | None = None
    best_key: tuple[int, float, float, float] | None = None
    for vehicle in pool:
        v_box = tuple(float(x) for x in vehicle["bbox"])
        v_conf = float(vehicle.get("conf", 0.5))
        max_cov = 0.0
        for px1, py1, px2, py2 in plate_boxes:
            plate_px = (px1 * width, py1 * height, px2 * width, py2 * height)
            max_cov = max(max_cov, _org.containment_ratio(plate_px, v_box))
        # Prioritas: (1) benar-benar membungkus plat, (2) confidence tertinggi,
        # (3) cakupan plat, (4) kotak paling spesifik (terkecil)
        wraps = 1 if max_cov >= _org.CONTAINMENT_OVERLAP_MIN else 0
        key = (wraps, round(v_conf, 3), round(max_cov, 3), -_org._area(v_box))
        if best_key is None or key > best_key:
            best_key = key
            best_id = int(vehicle["class_id"])
    return best_id


def classify_with_runtime_gate(
    plate_boxes: Sequence[tuple[float, float, float, float]],
    label_classes: set[int],
    detected: dict[str, Any],
    *,
    has_label_file: bool,
    source_name: str = "",
) -> tuple[str, str]:
    """Kategorisasi fisik v8 memakai ``app.pipeline.plate_inside_vehicle()`` + aturan ketat."""
    plates = list(plate_boxes) if has_label_file else []
    vehicles = list(detected.get("vehicles", []))
    persons = list(detected.get("persons", []))
    width, height = detected.get("size", (0, 0))

    # Guard 1: Foto dari dataset_extra/plates tanpa label .txt -> JANGAN pernah masuk pohon_dinding!
    if not plates and "plates" in source_name.lower() and "no_plates" not in source_name.lower():
        return _org.CATEGORY_PLATE_CLOSEUP, DEST_PLATE

    if plates:
        # Guard 2: Close-up plat nomor yang mengisi frame -> langsung plat_nomor
        if is_closeup_plate(plates):
            return _org.CATEGORY_PLATE_CLOSEUP, DEST_PLATE

        if vehicles and width > 0 and height > 0:
            vehicle_bboxes = [
                (int(round(v["bbox"][0])), int(round(v["bbox"][1])),
                 int(round(v["bbox"][2])), int(round(v["bbox"][3])))
                for v in vehicles
            ]
            inside = False
            for px1, py1, px2, py2 in plates:
                plate_px = (
                    int(round(px1 * width)),
                    int(round(py1 * height)),
                    int(round(px2 * width)),
                    int(round(py2 * height)),
                )
                if app_pipeline.plate_inside_vehicle(plate_px, vehicle_bboxes):
                    inside = True
                    break
            if inside:
                dom = dominant_vehicle_class_strict(plates, vehicles, (width, height))
                return _org.CATEGORY_PLATE_IN_VEHICLE, _org.VEHICLE_DIR.get(dom, "kendaraan/mobil")
            return _org.CATEGORY_PLATE_OUTSIDE, DEST_PLATE

        # Guard 3: Orang ya orang saja! Hanya masuk manusia bila person yakin & tidak ada kendaraan
        strong_persons = [p for p in persons if float(p.get("conf", 1.0)) >= MIN_CONF_PERSON_ONLY]
        if strong_persons and not vehicles:
            return _org.CATEGORY_PERSON, DEST_PERSON
        return _org.CATEGORY_PLATE_CLOSEUP, DEST_PLATE

    if vehicles:
        dom = dominant_vehicle_class_strict([], vehicles, (width, height))
        return _org.CATEGORY_VEHICLE_ONLY, _org.VEHICLE_DIR.get(dom, "kendaraan/mobil")
    strong_persons = [p for p in persons if float(p.get("conf", 1.0)) >= MIN_CONF_PERSON_ONLY]
    if strong_persons:
        return _org.CATEGORY_PERSON, DEST_PERSON
    return _org.CATEGORY_BACKGROUND, DEST_BACKGROUND


def _sample_rank(s: StagedSample) -> tuple[int, int, int]:
    """Prioritas sampel terbaik saat memilih satu salinan di antara duplikat."""
    return (
        1 if s.has_label_file else 0,
        len(s.plate_boxes),
        s.width * s.height,
    )


def deduplicate_samples(
    samples: list[StagedSample],
    *,
    hamming_threshold: int = 4,
) -> dict[str, int]:
    """Buang duplikat byte-identik (``SHA-256``) dan near-duplicate (``dHash`` 64-bit).

    Memodifikasi ``sample.decision = "reject"`` dan ``sample.reason`` secara in-place.
    """
    active = [s for s in samples if s.decision != "reject"]
    stats = {"sha256_duplicates": 0, "dhash_near_duplicates": 0}
    if not active:
        return stats

    # 1. Exact duplicate SHA-256
    by_sha: dict[str, StagedSample] = {}
    remaining: list[StagedSample] = []
    for s in active:
        prev = by_sha.get(s.sha256)
        if prev is not None and s.sha256:
            if _sample_rank(s) > _sample_rank(prev):
                prev.decision = "reject"
                prev.reason = f"duplikat identik SHA-256 dengan {s.image_path.name}"
                by_sha[s.sha256] = s
            else:
                s.decision = "reject"
                s.reason = f"duplikat identik SHA-256 dengan {prev.image_path.name}"
            stats["sha256_duplicates"] += 1
        else:
            if s.sha256:
                by_sha[s.sha256] = s
            remaining.append(s)

    remaining = [s for s in remaining if s.decision != "reject"]
    if hamming_threshold < 0 or len(remaining) < 2:
        return stats

    # 2. Near-duplicate dHash 64-bit via assign_visual_groups
    dhashes = [s.dhash for s in remaining]
    shas = [s.sha256 for s in remaining]
    groups = _kfold.assign_visual_groups(dhashes, shas, hamming_threshold=hamming_threshold)

    by_group: dict[int, list[StagedSample]] = defaultdict(list)
    for s, gid in zip(remaining, groups):
        by_group[gid].append(s)

    for _gid, members in by_group.items():
        if len(members) <= 1:
            continue
        # Pertahankan tepat 1 anggota terbaik
        members.sort(key=lambda m: (_sample_rank(m), m.image_path.name), reverse=True)
        winner = members[0]
        for loser in members[1:]:
            loser.decision = "reject"
            dist = _kfold.hamming_distance(winner.dhash, loser.dhash)
            loser.reason = f"near-duplicate dHash (dist={dist}) dengan {winner.image_path.name}"
            stats["dhash_near_duplicates"] += 1

    return stats


def analyze_and_filter(
    samples: list[StagedSample],
    *,
    model: Any,
    conf: float = 0.25,
    imgsz: int = 640,
    hamming_threshold: int = 4,
    limit: int | None = None,
) -> dict[str, int]:
    """Jalankan deteksi COCO batch, filter kualitas, kategorisasi, dan deduplikasi."""
    import cv2

    work = samples[:limit] if limit is not None else samples
    print(f"  [1/3] deteksi COCO batch untuk {len(work)} gambar staging ...", flush=True)
    detections: dict[str, dict[str, Any]] = {}
    batch_size = 32
    for start in range(0, len(work), batch_size):
        chunk_paths = [s.image_path for s in work[start : start + batch_size]]
        detections.update(
            _org.detect_objects_batch(
                model, chunk_paths, conf=conf, imgsz=imgsz, batch_size=batch_size
            )
        )
        done = min(start + batch_size, len(work))
        if done % 512 == 0 or done == len(work):
            print(f"        ... COCO {done}/{len(work)}", flush=True)

    print(f"  [2/3] filter kualitas, SHA-256, dHash & kategorisasi v8 ...", flush=True)
    for idx, s in enumerate(work, start=1):
        if idx % 500 == 0:
            print(f"        ... {idx}/{len(work)}", flush=True)

        img_bgr = cv2.imread(str(s.image_path))
        diag, bad_reason = check_sample_quality(s.image_path, img_bgr)
        s.diag = diag
        s.width = int(diag.get("width", 0))
        s.height = int(diag.get("height", 0))
        s.sha256 = _org.sha256_of(s.image_path) if s.image_path.is_file() else ""
        s.dhash = _kfold.compute_dhash(img_bgr) if img_bgr is not None else 0

        if s.label_path is not None and s.label_path.is_file():
            s.plate_boxes, s.label_classes = _org.parse_label_file(s.label_path)
            s.has_label_file = True

        detected = detections.get(str(s.image_path), {"vehicles": [], "persons": [], "size": (0, 0)})
        if detected["size"] == (0, 0) and diag.get("readable"):
            detected = {**detected, "size": (s.width, s.height)}
        s.detected = detected

        if bad_reason is not None:
            s.decision = "reject"
            s.reason = bad_reason
            continue

        category, destination = classify_with_runtime_gate(
            s.plate_boxes, s.label_classes, detected,
            has_label_file=s.has_label_file, source_name=s.source_name,
        )
        s.category = category
        s.destination = destination

        if category == _org.CATEGORY_PLATE_OUTSIDE:
            s.decision = "reject"
            s.reason = "plate_outside: kendaraan ada, plat di luar kotak kendaraan"
        else:
            s.decision = "keep"

    print(f"  [3/3] deduplikasi SHA-256 + dHash (hamming <= {hamming_threshold}) ...", flush=True)
    return deduplicate_samples(work, hamming_threshold=hamming_threshold)


# ---------------------------------------------------------------------------
# Tahap 3 — Stratified Hold-Out Test 10% (Anti-Leakage dHash) & Materialisasi
# ---------------------------------------------------------------------------

def assign_stratified_holdout_test(
    samples: list[StagedSample],
    *,
    test_ratio: float = 0.10,
    seed: int = 42,
    group_hamming: int = 6,
) -> dict[str, int]:
    """Pisahkan ``test_ratio`` (default 10%) secara stratified per kategori fisik.

    Anti-leakage: gambar dengan kemiripan visual (``dHash <= group_hamming``)
    selalu ditempatkan pada sisi yang sama (seluruh grup masuk ``test`` atau
    seluruh grup masuk ``categorized``).
    """
    kept = [s for s in samples if s.decision == "keep"]
    if not kept or test_ratio <= 0:
        return {"train_pool": len(kept), "test_holdout": 0}

    dhashes = [s.dhash for s in kept]
    shas = [s.sha256 for s in kept]
    groups = _kfold.assign_visual_groups(dhashes, shas, hamming_threshold=group_hamming)

    # Kumpulkan grup per kategori fisik dominan
    by_group: dict[int, list[StagedSample]] = defaultdict(list)
    for s, gid in zip(kept, groups):
        by_group[gid].append(s)

    by_dest: dict[str, list[list[StagedSample]]] = defaultdict(list)
    for gid, members in by_group.items():
        dom_dest = Counter(m.destination for m in members).most_common(1)[0][0]
        by_dest[dom_dest].append(members)

    test_count = 0
    for dest, group_list in sorted(by_dest.items()):
        # Urutan deterministik berbasis hash(seed, sha256)
        group_list.sort(
            key=lambda grp: hashlib.sha1(
                f"{seed}:{dest}:{grp[0].sha256}".encode("utf-8")
            ).hexdigest()
        )
        total_dest = sum(len(g) for g in group_list)
        target_test = max(1, round(total_dest * test_ratio)) if total_dest >= 5 else 0
        picked = 0
        for grp in group_list:
            if picked >= target_test:
                break
            # Jangan sampai mengambil seluruh sampel kategori kecil ke test
            if picked + len(grp) >= total_dest:
                continue
            for s in grp:
                s.decision = "test"
            picked += len(grp)
            test_count += len(grp)

    return {
        "train_pool": sum(1 for s in kept if s.decision == "keep"),
        "test_holdout": test_count,
    }


def _write_sample_pair(
    sample: StagedSample,
    dest_root: Path,
    *,
    force_label_lines: Sequence[str] | None = None,
) -> Path:
    """Salin gambar + label ke ``dest_root/{images,labels}`` dan kembalikan path baru."""
    img_dir = dest_root / "images"
    lbl_dir = dest_root / "labels"
    img_dir.mkdir(parents=True, exist_ok=True)
    lbl_dir.mkdir(parents=True, exist_ok=True)

    new_name = _unique_staged_name(img_dir, sample.image_path.stem, sample.image_path.suffix.lower())
    dst_img = img_dir / new_name
    shutil.copy2(sample.image_path, dst_img)

    dst_lbl = lbl_dir / f"{Path(new_name).stem}.txt"
    if force_label_lines is not None:
        dst_lbl.write_text(
            ("\n".join(force_label_lines) + "\n") if force_label_lines else "",
            encoding="utf-8",
        )
    elif sample.label_path is not None and sample.label_path.is_file():
        shutil.copy2(sample.label_path, dst_lbl)
    else:
        dst_lbl.write_text("", encoding="utf-8")

    return dst_img


def clean_old_training_dirs(prototype_root: Path = ROOT) -> list[dict[str, str]]:
    """Kirim seluruh folder training lama & artefak usang ke Recycle Bin."""
    cleaned: list[dict[str, str]] = []
    for rel in CLEANUP_TARGETS_REL:
        target = prototype_root / rel
        if not target.exists():
            continue
        method = safe_trash(target, prototype_root=prototype_root)
        cleaned.append({"path": rel, "method": method})
    return cleaned


def _rejection_bucket(reason: str) -> str:
    lowered = reason.lower()
    if "near-duplicate" in lowered or "dhash" in lowered:
        return "near_duplicate_dhash"
    return str(_org.reason_bucket(reason))


def _detected_to_auto_boxes(detected: dict[str, Any]) -> list[tuple[int, float, float, float, float]]:
    width, height = detected.get("size", (0, 0))
    if not width or not height:
        return []
    boxes: list[tuple[int, float, float, float, float]] = []
    for item in (*detected.get("vehicles", []), *detected.get("persons", [])):
        cls_id = int(item["class_id"])
        x1, y1, x2, y2 = (float(v) for v in item["bbox"])
        cx = ((x1 + x2) / 2.0) / width
        cy = ((y1 + y2) / 2.0) / height
        bw = (x2 - x1) / width
        bh = (y2 - y1) / height
        if bw > 0 and bh > 0:
            boxes.append((cls_id, cx, cy, bw, bh))
    return boxes


def materialize_clean_dataset(
    samples: list[StagedSample],
    data_root: Path,
    *,
    val_ratio: float = 0.10,
) -> tuple[dict[str, Any], dict[Path, tuple[dict[str, Any], str]]]:
    """Tulis struktur fisik v8 di ``plat-nomor/categorized/`` + ``plat-nomor/test/``."""
    cat_root = data_root / "categorized"
    test_root = data_root / "test"

    # Pastikan semua 7 folder kategori + test/ ada (meski 0 foto agar path valid)
    for dest in CATEGORY_DIRS:
        (cat_root / dest / "images").mkdir(parents=True, exist_ok=True)
        (cat_root / dest / "labels").mkdir(parents=True, exist_ok=True)
    (test_root / "images").mkdir(parents=True, exist_ok=True)
    (test_root / "labels").mkdir(parents=True, exist_ok=True)

    train_pool_paths: list[tuple[str, Path]] = []
    test_paths: list[Path] = []
    category_counts: Counter = Counter()
    test_category_counts: Counter = Counter()
    cached_meta: dict[Path, tuple[dict[str, Any], str]] = {}

    for s in samples:
        if s.decision not in ("keep", "test"):
            continue
        force_lines: list[str] | None = None
        if s.destination == DEST_PERSON:
            force_lines = _org.person_only_labels(s.detected)
        elif s.destination == DEST_BACKGROUND:
            force_lines = []

        if s.decision == "test":
            dst_img = _write_sample_pair(s, test_root, force_label_lines=force_lines)
            test_paths.append(dst_img)
            test_category_counts[s.destination] += 1
        else:
            dst_img = _write_sample_pair(s, cat_root / s.destination, force_label_lines=force_lines)
            train_pool_paths.append((s.sha256, dst_img))
            category_counts[s.destination] += 1
        cached_meta[dst_img.resolve()] = (s.detected, s.destination)

    # Tulis manifest train.txt / val.txt / test.txt untuk data_v8_multiclass.yaml
    train_pool_paths.sort(key=lambda item: (item[0], item[1].as_posix()))
    val_count = max(1, int(len(train_pool_paths) * val_ratio)) if train_pool_paths else 0
    val_shas = {sha for sha, _ in train_pool_paths[:val_count]}

    train_lines = [p.resolve().as_posix() for sha, p in train_pool_paths if sha not in val_shas]
    val_lines = [p.resolve().as_posix() for sha, p in train_pool_paths if sha in val_shas]
    test_lines = [p.resolve().as_posix() for p in sorted(test_paths)]

    (cat_root / "train.txt").write_text("\n".join(train_lines) + ("\n" if train_lines else ""), encoding="utf-8")
    (cat_root / "val.txt").write_text("\n".join(val_lines) + ("\n" if val_lines else ""), encoding="utf-8")
    (cat_root / "test.txt").write_text("\n".join(test_lines) + ("\n" if test_lines else ""), encoding="utf-8")

    return (
        {
            "categorized_counts": {d: category_counts.get(d, 0) for d in CATEGORY_DIRS},
            "test_counts": {d: test_category_counts.get(d, 0) for d in CATEGORY_DIRS},
            "manifests": {
                "train": len(train_lines),
                "val": len(val_lines),
                "test": len(test_lines),
            },
        },
        cached_meta,
    )


def run_autolabel_all(
    data_root: Path,
    *,
    model: Any,
    conf: float = 0.25,
    imgsz: int = 640,
    cached_meta: dict[Path, tuple[dict[str, Any], str]] | None = None,
) -> dict[str, Any]:
    """Jalankan skema ``tools/autolabel_multiclass.py`` pada seluruh folder kategori & ``test/``."""
    cat_root = data_root / "categorized"
    targets: list[tuple[str, Path, Path, str | None]] = [
        ("kendaraan/mobil", cat_root / "kendaraan/mobil/images", cat_root / "kendaraan/mobil/labels", None),
        ("kendaraan/motor", cat_root / "kendaraan/motor/images", cat_root / "kendaraan/motor/labels", None),
        ("kendaraan/truk", cat_root / "kendaraan/truk/images", cat_root / "kendaraan/truk/labels", None),
        ("kendaraan/bus", cat_root / "kendaraan/bus/images", cat_root / "kendaraan/bus/labels", None),
        ("plat_nomor", cat_root / "plat_nomor/images", cat_root / "plat_nomor/labels", None),
        ("non_kendaraan/manusia", cat_root / "non_kendaraan/manusia/images", cat_root / "non_kendaraan/manusia/labels", "person_with_plate"),
        ("non_kendaraan/pohon_dinding", cat_root / "non_kendaraan/pohon_dinding/images", cat_root / "non_kendaraan/pohon_dinding/labels", "trees_walls"),
        ("test", data_root / "test/images", data_root / "test/labels", None),
    ]
    results: dict[str, Any] = {}
    for label, img_dir, lbl_dir, profile in targets:
        if not img_dir.is_dir():
            continue
        if cached_meta is None:
            stats = _autolabel.label_directory(
                img_dir,
                lbl_dir,
                model=None if profile == "trees_walls" else model,
                conf=conf,
                imgsz=imgsz,
                hard_negative=profile,
                dry_run=False,
            )
        else:
            # Pakai hasil deteksi COCO batch yang sama + merge_labels() dari autolabel_multiclass.py
            lbl_dir.mkdir(parents=True, exist_ok=True)
            stats = _autolabel.ClassStats()
            for image_path in _autolabel.iter_images(img_dir):
                stats.images += 1
                lbl_path = lbl_dir / f"{image_path.stem}.txt"
                det_info = cached_meta.get(image_path.resolve())
                detected = det_info[0] if det_info else {"vehicles": [], "persons": [], "size": (0, 0)}
                orig_dest = det_info[1] if det_info else ""

                eff_profile = profile
                if eff_profile is None and label == "test":
                    if orig_dest == DEST_PERSON:
                        eff_profile = "person_with_plate"
                    elif orig_dest == DEST_BACKGROUND:
                        eff_profile = "trees_walls"

                if eff_profile == "trees_walls":
                    stats.empty_labels += 1
                    lbl_path.write_text("", encoding="utf-8")
                    continue

                existing = (
                    lbl_path.read_text(encoding="utf-8", errors="replace").splitlines()
                    if lbl_path.is_file()
                    else []
                )
                include_classes = {_autolabel.PERSON_CLASS_ID} if eff_profile == "person_with_plate" else None
                keep_plates = eff_profile != "person_with_plate"
                for raw in existing:
                    parsed = _autolabel.parse_yolo_line(raw)
                    if parsed is not None and parsed[0] == _autolabel.PLATE_CLASS_ID:
                        if keep_plates:
                            stats.kept_plate_labels += 1
                        else:
                            stats.dropped_plate_labels += 1

                auto_boxes = _detected_to_auto_boxes(detected)
                lines = _autolabel.merge_labels(
                    existing,
                    auto_boxes,
                    keep_plates=keep_plates,
                    include_classes=include_classes,
                )
                stats.auto_labels += len([ln for ln in lines if not ln.startswith(f"{_autolabel.PLATE_CLASS_ID} ")])
                if not lines:
                    stats.empty_labels += 1
                for raw in lines:
                    parsed = _autolabel.parse_yolo_line(raw)
                    if parsed is not None:
                        stats.add(parsed[0])
                lbl_path.write_text(("\n".join(lines) + "\n") if lines else "", encoding="utf-8")

        results[label] = stats.as_dict()
        print(
            f"  [autolabel] {label:<28} imgs={stats.images:>4} "
            f"kept_plates={stats.kept_plate_labels:>4} auto={stats.auto_labels:>5} "
            f"empty={stats.empty_labels:>3}",
            flush=True,
        )
    return results


def summarize_rebuild(
    samples: Sequence[StagedSample],
    inventory: SourceInventory,
    dedup_stats: dict[str, int],
) -> dict[str, Any]:
    by_source: Counter = Counter()
    by_dest_train: Counter = Counter()
    by_dest_test: Counter = Counter()
    by_reject_bucket: Counter = Counter()
    by_reject_reason: Counter = Counter()

    for s in samples:
        by_source[s.source_name] += 1
        if s.decision == "keep":
            by_dest_train[s.destination] += 1
        elif s.decision == "test":
            by_dest_test[s.destination] += 1
        elif s.decision == "reject":
            by_reject_reason[s.reason] += 1
            by_reject_bucket[_rejection_bucket(s.reason)] += 1

    return {
        "preflight": inventory.as_dict(),
        "total_staged": len(samples),
        "sources": dict(by_source),
        "categorized_train_pool": {d: by_dest_train.get(d, 0) for d in CATEGORY_DIRS},
        "test_holdout": {d: by_dest_test.get(d, 0) for d in CATEGORY_DIRS},
        "total_train_pool": sum(by_dest_train.values()),
        "total_test_holdout": sum(by_dest_test.values()),
        "total_rejected": sum(by_reject_reason.values()),
        "dedup": dedup_stats,
        "rejection_buckets": dict(by_reject_bucket),
        "rejection_reasons_top10": dict(by_reject_reason.most_common(10)),
    }


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-root", type=Path, default=ROOT / "plat-nomor")
    parser.add_argument("--model", default=None, help="Bobot COCO (default: yolov8n.pt lokal, fallback yolo11n.pt)")
    parser.add_argument("--conf", type=float, default=0.25)
    parser.add_argument("--imgsz", type=int, default=640)
    parser.add_argument("--test-ratio", type=float, default=0.10, help="Proporsi hold-out test stratified (default 0.10)")
    parser.add_argument("--hamming-threshold", type=int, default=4, help="Ambang dHash 64-bit near-duplicate")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--limit", type=int, default=None, help="Batas jumlah sampel (untuk uji cepat)")
    parser.add_argument("--from-existing-backup", action="store_true",
                        help="Izinkan backup foto bersih existing ke staging bila ZIP mentah tidak ada")
    parser.add_argument("--fetch-indotraffic", action="store_true",
                        help="Unduh IndoTraffic Dataset (GitHub publik) ke dataset_extra/downloads/")
    parser.add_argument("--fetch-wikimedia", action="store_true",
                        help="Unduh sampel foto nyata Wikimedia Commons via tools/fetch_samples.py")
    parser.add_argument("--skip-autolabel", action="store_true",
                        help="Lewati tahap autolabel_multiclass.py saat --apply")
    parser.add_argument("--skip-kfold", action="store_true",
                        help="Lewati tahap prepare_kfold.py --multiclass saat --apply")
    parser.add_argument("--dry-run", action="store_true", help="Pre-flight + simulasi tanpa mengubah file (default)")
    parser.add_argument("--apply", action="store_true", help="Eksekusi nyata clean rebuild")
    args = parser.parse_args(argv)

    started = time.time()
    data_root = args.data_root.resolve()
    prototype_root = ROOT.resolve()

    print("=== Smart Gate — Clean Rebuild Dataset v8 ===")
    print(f"Prototype root : {prototype_root}")
    print(f"Data root      : {data_root}")
    print(f"Mode           : {'APPLY (eksekusi nyata)' if args.apply else 'DRY-RUN (aman, tanpa ubah file)'}\n")

    # Opsional: unduh sumber publik tanpa login sebelum pre-flight
    if args.fetch_indotraffic:
        fetch_indotraffic_dataset(prototype_root / "dataset_extra" / "downloads")
    if args.fetch_wikimedia:
        fetch_wikimedia_samples(prototype_root)

    # --- TAHAP 1: Pre-Flight Check ---
    print("--- Tahap 1: Pre-Flight Check Sumber Data ---")
    inventory = preflight_check(
        prototype_root,
        REPO_ROOT,
        from_existing_backup=args.from_existing_backup,
    )
    print(f"  ZIP deteksi lokal       : {len(inventory.local_detection_zips)}")
    for zp in inventory.local_detection_zips:
        print(f"    - {zp.name} ({zp.stat().st_size / (1024 * 1024):.1f} MB)")
    print(f"  Folder ekstra lokal     : {[p.name for p in inventory.local_extra_dirs]}")
    print(f"  Atribusi SOURCES.md     : {len(inventory.local_sources_md)} file (dilindungi)")
    print(f"  Foto existing plat-nomor: {inventory.existing_training_images}")
    print(f"  ROBOFLOW_API_KEY        : {'tersedia' if inventory.roboflow_api_key else 'tidak diset'}")
    print(f"  Kaggle credentials      : {'tersedia' if inventory.kaggle_configured else 'tidak diset'}")
    print(f"  Status Pre-Flight       : {'SIAP' if inventory.ready else 'BELUM SIAP (DIHENTIKAN)'}\n")

    if not inventory.ready:
        print("ERROR: Sumber data mentah tidak lengkap. Proses dihentikan SEBELUM menghapus apa pun.")
        for hint in inventory.missing_hints:
            print(f"  * {hint}")
        return 2

    model, model_name = _org.resolve_coco_model(args.model)
    print(f"Model COCO     : {model_name}\n")

    # --- TAHAP 2: Ekstraksi ke staging sementara + Quality & Dedup Filter ---
    with tempfile.TemporaryDirectory(prefix="smartgate_clean_rebuild_") as tmp_dir:
        stage_dir = Path(tmp_dir)
        print("--- Tahap 2: Ekstraksi Sumber Bersih ke Staging & Quality/Dedup Filter ---")
        samples = stage_clean_sources(
            inventory,
            stage_dir,
            prototype_root=prototype_root,
            from_existing_backup=args.from_existing_backup,
        )
        if not samples:
            print("ERROR: Tidak ada foto yang berhasil diekstrak ke staging. Tidak ada file yang dihapus.")
            return 2

        dedup_stats = analyze_and_filter(
            samples,
            model=model,
            conf=args.conf,
            imgsz=args.imgsz,
            hamming_threshold=args.hamming_threshold,
            limit=args.limit,
        )

        # --- TAHAP 3: Split Hold-Out Test 10% Stratified (Anti-Leakage) ---
        split_stats = assign_stratified_holdout_test(
            samples[: args.limit] if args.limit is not None else samples,
            test_ratio=args.test_ratio,
            seed=args.seed,
            group_hamming=max(args.hamming_threshold, 6),
        )
        summary = summarize_rebuild(
            samples[: args.limit] if args.limit is not None else samples,
            inventory,
            dedup_stats,
        )

        print("\n--- Ringkasan Kategori Fisik v8 (Pool Training/Validasi) ---")
        for dest in CATEGORY_DIRS:
            tr_n = summary["categorized_train_pool"].get(dest, 0)
            te_n = summary["test_holdout"].get(dest, 0)
            print(f"    {dest:<30} train_pool={tr_n:>5}   test_holdout={te_n:>4}")
        print(f"\n  Total staged        : {summary['total_staged']}")
        print(f"  Total train/val pool: {split_stats['train_pool']}")
        print(f"  Total hold-out test : {split_stats['test_holdout']}")
        print(f"  Total ditolak/buang : {summary['total_rejected']}")
        for bucket, count in sorted(summary["rejection_buckets"].items(), key=lambda kv: -kv[1]):
            print(f"    - {bucket:<26}: {count}")

        if not args.apply:
            print("\n[DRY-RUN] Tidak ada folder lama yang dihapus atau diubah.")
            print(f"Selesai dalam {time.time() - started:.1f} detik.")
            return 0

        # --- Eksekusi Nyata (--apply) ---
        print("\n--- Eksekusi Nyata: Pembersihan Folder Lama (Recycle Bin) ---")
        cleaned = clean_old_training_dirs(prototype_root)
        for item in cleaned:
            print(f"  [trash] {item['path']} ({item['method']})")

        print("\n--- Materialisasi Struktur Bersih v8 ---")
        mat, cached_meta = materialize_clean_dataset(
            samples[: args.limit] if args.limit is not None else samples,
            data_root,
        )
        print(
            f"  [manifest] train={mat['manifests']['train']} "
            f"val={mat['manifests']['val']} test={mat['manifests']['test']}"
        )

        autolabel_summary: dict[str, Any] = {}
        if not args.skip_autolabel:
            print("\n--- Auto-Labeling 6 Kelas (tools/autolabel_multiclass.py) ---")
            autolabel_summary = run_autolabel_all(
                data_root, model=model, conf=args.conf, imgsz=args.imgsz, cached_meta=cached_meta
            )

        kfold_summary: dict[str, Any] = {}
        if not args.skip_kfold:
            print("\n--- 5-Fold Stratified Group CV (tools/prepare_kfold.py --multiclass) ---")
            kfold_summary = _kfold.prepare_kfold(
                data_root,
                k=5,
                seed=args.seed,
                splits=("train", "valid"),
                hamming_threshold=args.hamming_threshold,
                multiclass=True,
            )
            print(
                f"  [kfold] total={kfold_summary['total_images']} "
                f"groups={kfold_summary['unique_visual_groups']} k={kfold_summary['k']} nc={kfold_summary['nc']}"
            )

        summary["cleaned_old_dirs"] = cleaned
        summary["materialized"] = mat
        summary["autolabel"] = autolabel_summary
        summary["kfold"] = {
            "total_images": kfold_summary.get("total_images", 0),
            "unique_visual_groups": kfold_summary.get("unique_visual_groups", 0),
            "k": kfold_summary.get("k", 0),
            "nc": kfold_summary.get("nc", 0),
        } if kfold_summary else {}
        summary["elapsed_seconds"] = round(time.time() - started, 1)

        report_path = data_root / "categorized" / "rebuild_report.json"
        report_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"\n[APPLY] Laporan lengkap ditulis ke: {report_path}")
        print(f"Selesai dalam {summary['elapsed_seconds']} detik.")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
