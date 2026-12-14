"""Isi bobot YOLO ke layout yang diharapkan aplikasi (runs/detect/.../weights/).

Bobot tidak berada di git (atau berupa Git LFS pointer saat diunduh via ZIP).
Sumber pencarian, berurutan:
1. berkas/URL eksplisit dari CLI (``--source`` / ``--url``);
2. folder artefak lokal ``smartgate-artifacts-<VAR>`` (hasil ekspor Colab);
3. arsip ``smartgate-artifacts-<VAR>.zip`` di root repo;
4. URL unduhan per varian: env ``SGS_WEIGHTS_URL_<VAR>``.

Dilengkapi deteksi stub Git LFS (< 1 KB / header ``version https://git-lfs.github.com/spec/v1``)
agar stub tidak pernah dianggap sebagai model valid.
Jalan: ``python tools/fetch_weights.py`` (idempoten — model valid dibiarkan).
Hanya stdlib; tidak butuh dependency tambahan.
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent.parent
PROTOTYPE = Path(__file__).resolve().parent.parent

MIN_WEIGHT_BYTES = 1024
LFS_HEADER = b"version https://git-lfs.github.com/spec/v1"

VARIANTS = {
    "yolo11n": "Y11N",
    "yolov8n": "Y8N",
}
TARGETS = {
    name: PROTOTYPE / "runs" / "detect" / f"smartgate-colab-v8-{name}" / "weights" / "best.pt"
    for name in VARIANTS
}
# File pendukung untuk halaman /training (metrik evaluasi per varian).
EXTRAS = (
    "evaluation_summary.json",
    "results.csv",
    "confusion_matrix.png",
    "teacher_audit_report.json",
)


def is_lfs_pointer(path: Path) -> bool:
    """True bila berkas merupakan Git LFS pointer stub (< 1 KB atau diawali header LFS)."""
    if not path.is_file():
        return False
    try:
        size = path.stat().st_size
        with path.open("rb") as fh:
            head = fh.read(len(LFS_HEADER))
    except OSError:
        return False
    return head.startswith(LFS_HEADER) or size < MIN_WEIGHT_BYTES


def is_valid_weight_file(path: Path) -> bool:
    """True bila berkas bobot ada, berukuran >= 1 KB, dan bukan Git LFS pointer stub."""
    if not path.is_file():
        return False
    return not is_lfs_pointer(path)


def _copy_extras(source_dir: Path, target: Path) -> None:
    run_dir = target.parent.parent
    for name in EXTRAS:
        candidate = source_dir / name
        if candidate.is_file():
            shutil.copy2(candidate, run_dir / name)
    # Salin bukti visual overlay (visual_samples/sample_vis_*.jpg atau top-level sample_vis_*.jpg)
    vis_sources: list[Path] = []
    vis_dir = source_dir / "visual_samples"
    if vis_dir.is_dir():
        vis_sources.extend(sorted(p for p in vis_dir.glob("sample_vis_*.jpg") if p.is_file()))
    vis_sources.extend(sorted(p for p in source_dir.glob("sample_vis_*.jpg") if p.is_file()))
    if vis_sources:
        vis_dst_dir = run_dir / "visual_samples"
        vis_dst_dir.mkdir(parents=True, exist_ok=True)
        for vp in vis_sources:
            shutil.copy2(vp, vis_dst_dir / vp.name)

    onnx_src = source_dir / "best.onnx"
    if is_valid_weight_file(onnx_src):
        shutil.copy2(onnx_src, target.parent / "best.onnx")
    elif onnx_src.is_file():
        print(f"  PERINGATAN: {onnx_src} adalah stub Git LFS ({onnx_src.stat().st_size} B), dilewati.")


def _from_zip(archive: Path, target: Path) -> bool:
    if not archive.is_file():
        return False
    if is_lfs_pointer(archive):
        print(f"  PERINGATAN: {archive.name} adalah stub Git LFS ({archive.stat().st_size} B), dilewati.")
        return False
    try:
        with zipfile.ZipFile(archive) as handle:
            members = [n for n in handle.namelist() if n.endswith("best.pt")]
            if not members:
                return False
            info = handle.getinfo(members[0])
            if info.file_size < MIN_WEIGHT_BYTES:
                print(f"  PERINGATAN: {members[0]} di {archive.name} terlalu kecil ({info.file_size} B), dilewati.")
                return False
            target.parent.mkdir(parents=True, exist_ok=True)
            with handle.open(members[0]) as src, target.open("wb") as dst:
                shutil.copyfileobj(src, dst)
            if not is_valid_weight_file(target):
                target.unlink(missing_ok=True)
                return False
            onnx_members = [n for n in handle.namelist() if n.endswith("best.onnx")]
            if onnx_members and handle.getinfo(onnx_members[0]).file_size >= MIN_WEIGHT_BYTES:
                onnx_dst = target.parent / "best.onnx"
                with handle.open(onnx_members[0]) as src, onnx_dst.open("wb") as dst:
                    shutil.copyfileobj(src, dst)
                if not is_valid_weight_file(onnx_dst):
                    onnx_dst.unlink(missing_ok=True)
            extras = [n for n in handle.namelist() if Path(n).name in EXTRAS]
            for name in extras:
                with handle.open(name) as src, (target.parent.parent / Path(name).name).open("wb") as dst:
                    shutil.copyfileobj(src, dst)
            vis_members = [
                n for n in handle.namelist()
                if not n.endswith("/") and Path(n).name.startswith("sample_vis_") and Path(n).suffix.lower() == ".jpg"
            ]
            if vis_members:
                vis_dst_dir = target.parent.parent / "visual_samples"
                vis_dst_dir.mkdir(parents=True, exist_ok=True)
                for vm in vis_members:
                    with handle.open(vm) as src, (vis_dst_dir / Path(vm).name).open("wb") as dst:
                        shutil.copyfileobj(src, dst)
    except zipfile.BadZipFile:
        print(f"  PERINGATAN: {archive.name} bukan arsip ZIP valid, dilewati.")
        return False
    return True


def _from_url(url: str, target: Path) -> bool:
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".part")
    try:
        urllib.request.urlretrieve(url, tmp)  # noqa: S310 - URL berasal dari operator
        if not is_valid_weight_file(tmp):
            print(f"  PERINGATAN: berkas unduhan dari {url} adalah stub/tidak valid (< {MIN_WEIGHT_BYTES} B).")
            tmp.unlink(missing_ok=True)
            return False
        tmp.replace(target)
        return True
    except OSError:
        tmp.unlink(missing_ok=True)
        return False


def _try_source(name: str, source: Path | None, target: Path) -> bool:
    if source is None:
        return False
    if source.is_dir():
        found = source / "best.pt"
        if not found.is_file():
            return False
        if not is_valid_weight_file(found):
            print(
                f"  PERINGATAN: {found} adalah Git LFS pointer stub ({found.stat().st_size} B). "
                "Jalankan `git lfs pull` atau unduh bobot asli lewat --url."
            )
            return False
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(found, target)
        _copy_extras(source, target)
        print(f"  salin  {name}: {found} -> {target.relative_to(PROTOTYPE)}")
        return True
    if _from_zip(source, target):
        print(f"  zip    {name}: {source.name} -> {target.relative_to(PROTOTYPE)}")
        return True
    return False


def fetch(
    name: str,
    source: Path | None = None,
    url: str | None = None,
    *,
    force: bool = False,
) -> bool:
    target = TARGETS[name]
    onnx_target = target.parent / "best.onnx"
    if not force and target.is_file() and is_valid_weight_file(target) and (
        not onnx_target.exists() or is_valid_weight_file(onnx_target)
    ):
        print(f"  ada    {name}: {target.relative_to(PROTOTYPE)}")
        return True
    if target.is_file() and not is_valid_weight_file(target):
        print(
            f"  PERINGATAN: {target.relative_to(PROTOTYPE)} adalah stub Git LFS ({target.stat().st_size} B) — "
            "menghapus stub dan mencari bobot asli..."
        )
        target.unlink(missing_ok=True)
    if _try_source(name, source, target):
        return True
    artifacts = VARIANTS[name]
    for candidate in (ROOT / f"smartgate-artifacts-{artifacts}", ROOT / f"smartgate-artifacts-{artifacts}.zip"):
        if _try_source(name, candidate, target):
            return True
    env_url = url or os.getenv(f"SGS_WEIGHTS_URL_{name.upper()}", "").strip()
    if env_url and _from_url(env_url, target):
        print(f"  unduh  {name}: {env_url}")
        return True
    print(f"  GAGAL  {name}: bobot valid tidak ditemukan (jalankan `git lfs pull` atau berikan --url)")
    return False


def main() -> int:
    parser = argparse.ArgumentParser(description="Isi bobot YOLO ke runs/detect/")
    parser.add_argument("variants", nargs="*", help="varian yang diisi: yolov8n yolo11n (default: semua)")
    parser.add_argument("--source", type=Path, help="folder/zip artefak lokal")
    parser.add_argument("--url", help="URL unduhan best.pt")
    parser.add_argument("--force", action="store_true", help="Timpa bobot & metadata lama bila sudah ada")
    args = parser.parse_args()
    unknown = [name for name in args.variants if name not in VARIANTS]
    if unknown:
        parser.error(f"varian tidak dikenal: {', '.join(unknown)}")
    ok = all(
        fetch(name, args.source, args.url, force=args.force)
        for name in (args.variants or sorted(VARIANTS))
    )
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
