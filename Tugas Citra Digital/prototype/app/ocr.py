"""OCR plat nomor.

Dua backend, dipilih otomatis saat runtime:

1. ``paddleocr`` — bila paket terpasang. Akurasi kelas produksi.
2. ``template_match`` — fallback murni pengolahan citra: segmentasi karakter
   lewat *vertical projection profile*, lalu pencocokan template dengan IoU.
   Tidak butuh model terlatih, jalan di mana saja, dan justru inilah bagian
   yang relevan untuk tugas Pengolahan Citra Digital.

Atlas template dibuat sekali lalu di-cache (``lru_cache``) — pembuatan 36 glyph
butuh ~40 ms, tidak perlu diulang tiap request.
"""

from __future__ import annotations

import re
import hashlib
import logging
import time
from functools import lru_cache
from typing import Any

from . import config

LOGGER = logging.getLogger(__name__)
from .pipeline import _cv2, _np, split_rows

CHARSET = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
GLYPH_SIZE = 32

# Struktur NRKB (Perpol No. 7 Tahun 2021 — menggantikan Perkapolri 5/2012):
#   [kode wilayah 1-2 huruf][nomor urut 1-4 angka][seri 0-3 huruf]
# Golongan nomor urut:
#   - Umum: 1-1999 mobil penumpang, 2000-6999 sepeda motor, 7000-7999 bus,
#           8000-8999 barang, 9000-9999 khusus.
#   - Polda Metro Jaya (B): 1-2999 mobil penumpang, 3000-6999 sepeda motor,
#           7000-7999 bus, 8000-8999 barang, 9000-9999 khusus.
# Struktur inilah pemutus sengketa B/8, 6/G, 1/I: tidak ada angka pada blok
# alfabet dan tidak ada alfabet pada blok angka.
_TO_DIGIT = str.maketrans({
    "O": "0", "I": "1", "L": "1", "Z": "2", "S": "5", "B": "8",
    "G": "6", "T": "7", "A": "4", "D": "0", "Q": "0",
})
_TO_ALPHA = str.maketrans({
    "0": "O", "1": "I", "2": "Z", "4": "A", "5": "S", "6": "G",
    "7": "T", "8": "B",
})
_AMBIGUOUS_ALPHA = frozenset("OQIZSBGTALD")
_AMBIGUOUS_DIGIT = frozenset("01245678")
_AMBIGUOUS = _AMBIGUOUS_ALPHA | _AMBIGUOUS_DIGIT  # pasangan huruf-angka yang sering tertukar

# Kode wilayah TNKB tidak pernah memakai O/Q/I/angka. Plat Makassar "DD"
# sering terbaca "00"/"O0" dan "B" terbaca "8" — koreksi HANYA blok prefix
# memakai peta visual yang sah ("0"/"O"->"D", "8"->"B"). JANGAN pernah
# memetakan "1"/"I" -> "D" karena plat yang kehilangan huruf depan (mis.
# "1798 XF" dari "L 1798 XF") akan berubah menjadi plat palsu "D798XF"!
_PREFIX_FIX = str.maketrans({"0": "D", "O": "D", "8": "B"})
VALID_PREFIXES = frozenset({
    "A","B","D","E","F","G","H","K","L","M","N","P","R","S","T","W","Z",
    "AA","AB","AD","AE","AG","BA","BB","BD","BE","BG","BH","BK","BL","BM",
    "BN","BP","DA","DB","DC","DD","DE","DG","DH","DK","DL","DM","DN","DP",
    "DR","DT","DW","EA","EB","ED","KB","KH","KT","KU","PA","PB","PG","PS",
    "PT","PY",
})
NUMBER_GROUPS_GENERAL = (
    (1, 1999, "car"),
    (2000, 6999, "motorcycle"),
    (7000, 7999, "bus"),
    (8000, 8999, "truck"),
    (9000, 9999, "custom"),
)
NUMBER_GROUPS = NUMBER_GROUPS_GENERAL
NUMBER_GROUPS_METRO = (
    (1, 2999, "car"),
    (3000, 6999, "motorcycle"),
    (7000, 7999, "bus"),
    (8000, 8999, "truck"),
    (9000, 9999, "custom"),
)

_FONT_CANDIDATES = (
    r"C:\Windows\Fonts\arialbd.ttf",
    r"C:\Windows\Fonts\arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "DejaVuSans-Bold.ttf",
)


def _char_scores(char: str) -> tuple[float, float]:
    """(skor di blok huruf, skor di blok angka) untuk satu karakter.

    Karakter ambigu memiliki prior lembut ke bentuk aslinya (digit asli sedikit
    lebih disukai di blok angka dibanding di blok huruf) agar digit terakhir
    pada plat tanpa/gagal baca suffix (mis. 'DD1407', 'DD2270') tidak dipaksa
    berubah menjadi huruf ('DD140T', 'DD227O').
    """
    if char in _AMBIGUOUS_ALPHA:
        return 0.75, 0.55
    if char in _AMBIGUOUS_DIGIT:
        return 0.45, 0.80
    return (1.0, 0.15) if char.isalpha() else (0.15, 1.0)

def number_group(text: str) -> int | None:
    """Nomor urut NRKB dari teks plat (blok angka pertama)."""
    compact = re.sub(r"[^A-Z0-9]", "", (text or "").upper())
    match = re.match(r"^[A-Z]{1,2}([0-9]{1,4})", compact)
    if not match or match.group(1).startswith("0"):
        return None
    return int(match.group(1))

def number_fits_class(text: str, vehicle_class: str | None) -> bool:
    """Nomor urut sesuai golongan kendaraan (Perpol No. 7 Tahun 2021)?

    Membedakan alokasi Polda Metro Jaya (kode wilayah 'B': mobil pribadi 1-2999,
    motor 3000-6999) dari wilayah umum (mobil pribadi 1-1999, motor 2000-6999).
    """
    compact = re.sub(r"[^A-Z0-9]", "", (text or "").upper())
    match = re.match(r"^([A-Z]{1,2})([0-9]{1,4})", compact)
    if not match or match.group(2).startswith("0") or not vehicle_class:
        return False
    prefix, number = match.group(1), int(match.group(2))
    groups = NUMBER_GROUPS_METRO if prefix == "B" else NUMBER_GROUPS
    return any(key == vehicle_class and low <= number <= high for low, high, key in groups)

def _fix_prefix(prefix: str) -> str:
    """Koreksi blok kode wilayah tanpa merusak kode wilayah yang sudah valid."""
    if prefix in VALID_PREFIXES:
        return prefix
    fixed = prefix.translate(_PREFIX_FIX)
    if fixed in VALID_PREFIXES:
        return fixed
    return prefix.translate(_TO_ALPHA)

def normalize_plate(text: str) -> str:
    """Rapikan hasil OCR memakai struktur NRKB (Perpol 7/2021) — pemutus sengketa B/8, 6/G, 1/I.

    Semua pemecahan panjang blok dicoba (kode wilayah 1-2 huruf, nomor urut 1-4
    angka, seri 0-3 huruf); skor tertinggi menang: tidak ada angka pada blok
    alfabet dan tidak ada alfabet pada blok angka.
    """
    compact = re.sub(r"[^A-Z0-9]", "", (text or "").upper())
    if len(compact) < 2:
        return compact
    best_score, best_text = -1.0, compact
    for prefix_len in (1, 2):
        for suffix_len in (0, 1, 2, 3):
            digit_len = len(compact) - prefix_len - suffix_len
            if not 1 <= digit_len <= 4:
                continue
            prefix = compact[:prefix_len]
            digits = compact[prefix_len : prefix_len + digit_len]
            suffix = compact[prefix_len + digit_len :]
            score = sum(_char_scores(c)[0] for c in prefix + suffix)
            score += sum(_char_scores(c)[1] for c in digits)
            score += 0.5 * digit_len
            prefix_fixed = _fix_prefix(prefix)
            if prefix in VALID_PREFIXES:
                score += 2.15  # prefix asli sudah sah sedikit lebih unggul dari hasil koreksi
            elif prefix_fixed in VALID_PREFIXES:
                score += 2.0  # kode wilayah valid mengalahkan split lain
            digits_fixed = digits.translate(_TO_DIGIT)
            if digits.startswith("0") or digits_fixed.startswith("0"):
                # NRKB tak pernah diawali 0; netralkan tie-split yang mencuri
                # angka ke blok prefix (mis. "O05441XS" -> DD5441XS, bukan D0544...).
                score -= 1.2
            suffix_fixed = suffix.translate(_TO_ALPHA)
            if not (prefix_fixed.isalpha() and digits_fixed.isdigit() and (not suffix_fixed or suffix_fixed.isalpha())):
                continue
            if score > best_score:
                best_score = score
                best_text = "".join((prefix_fixed, digits_fixed, suffix_fixed))
    return best_text


def koreksi_karakter_plat(teks_ocr: str) -> str:
    """Koreksi karakter ambigu berdasarkan blok NRKB, bukan penggantian global."""
    return normalize_plate(teks_ocr)


# --- Atlas template -----------------------------------------------------------

@lru_cache(maxsize=1)
def _load_font(size: int = 64):
    from PIL import ImageFont

    for path in _FONT_CANDIDATES:
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:  # Pillow < 10.1 tidak menerima argumen size
        return ImageFont.load_default()


def _normalize_glyph(arr: Any, size: int = GLYPH_SIZE) -> Any:
    """Crop ke bounding box tinta, skala proporsional, taruh di tengah kanvas."""
    cv2, np = _cv2(), _np()
    mask = (arr > 0).astype(np.uint8)
    ys, xs = np.nonzero(mask)
    if len(xs) == 0:
        return np.zeros((size, size), dtype=np.uint8)
    glyph = mask[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1]
    h, w = glyph.shape
    scale = (size - 4) / float(max(h, w))
    nh, nw = max(int(round(h * scale)), 1), max(int(round(w * scale)), 1)
    resized = cv2.resize(glyph * 255, (nw, nh), interpolation=cv2.INTER_AREA)
    canvas = np.zeros((size, size), dtype=np.uint8)
    oy, ox = (size - nh) // 2, (size - nw) // 2
    canvas[oy : oy + nh, ox : ox + nw] = resized
    return (canvas > 127).astype(np.uint8)


@lru_cache(maxsize=1)
def _templates() -> dict[str, Any]:
    """Atlas 36 glyph (A-Z, 0-9) yang dirender dari font sistem."""
    np = _np()
    from PIL import Image, ImageDraw

    font = _load_font(64)
    atlas: dict[str, Any] = {}
    for char in CHARSET:
        canvas = Image.new("L", (96, 96), 0)
        ImageDraw.Draw(canvas).text((48, 48), char, fill=255, font=font, anchor="mm")
        atlas[char] = _normalize_glyph(np.array(canvas))
    return atlas


# --- Segmentasi karakter ------------------------------------------------------

def _split_run(ink: Any, start: int, end: int, median_width: int) -> list[tuple[int, int]]:
    """Pecah satu run lebar jadi beberapa karakter di titik tinta minimum."""
    np = _np()
    parts = max(2, int(round((end - start) / max(median_width, 1))))
    bounds = [start]
    for i in range(1, parts):
        center = start + int((end - start) * i / parts)
        pad = max(int((end - start) * 0.15), 1)
        lo, hi = max(center - pad, bounds[-1] + 1), min(center + pad, end - 1)
        bounds.append(center if hi <= lo else int(lo + np.argmin(ink[lo:hi])))
    bounds.append(end)
    return [(bounds[i], bounds[i + 1]) for i in range(len(bounds) - 1)]


def _segment_glyphs(binary: Any) -> list[Any]:
    """Vertical projection profile: kolom ber-tinta = karakter."""
    h, w = binary.shape
    ink = (binary > 0).sum(axis=0)
    threshold = max(1, int(h * 0.08))

    runs: list[tuple[int, int]] = []
    start: int | None = None
    for x in range(w):
        if ink[x] > threshold:
            if start is None:
                start = x
        elif start is not None:
            runs.append((start, x))
            start = None
    if start is not None:
        runs.append((start, w))

    min_width = max(2, int(h * 0.06))
    runs = [(a, b) for a, b in runs if b - a >= min_width]
    if not runs:
        return []

    widths = sorted(b - a for a, b in runs)
    median = widths[len(widths) // 2]

    spans: list[tuple[int, int]] = []
    for a, b in runs:
        spans.extend(_split_run(ink, a, b, median) if b - a > median * 1.7 else [(a, b)])
    return [binary[:, a:b] for a, b in spans]


def _match_glyph(glyph: Any, atlas: dict[str, Any]) -> tuple[str, float, float]:
    """IoU glyph vs atlas. Kembalikan (karakter, skor terbaik, selisih ke-2)."""
    np = _np()
    probe = _normalize_glyph(glyph)
    probe_bool = probe > 0
    best_char, best, second = "?", -1.0, -1.0
    for char, template in atlas.items():
        template_bool = template > 0
        union = np.logical_or(probe_bool, template_bool).sum()
        if union == 0:
            continue
        score = float(np.logical_and(probe_bool, template_bool).sum() / union)
        if score > best:
            second, best, best_char = best, score, char
        elif score > second:
            second = score
    return best_char, max(best, 0.0), max(best - second, 0.0)


# --- Backend: template matching ----------------------------------------------

def _read_template(crop: Any) -> tuple[str, float]:
    cv2, np = _cv2(), _np()
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    scale = max(2.0, 64.0 / max(gray.shape[0], 1))  # baris pendek di-upscale lebih
    gray = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    gray = cv2.GaussianBlur(gray, (3, 3), 0)
    _, binary = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)

    h, w = binary.shape
    binary = binary[int(h * 0.10) : int(h * 0.90), int(w * 0.03) : int(w * 0.97)]
    if binary.size and float((binary > 0).mean()) > 0.55:
        binary = 255 - binary

    glyphs = _segment_glyphs(binary)
    if not glyphs:
        return "", 0.0

    atlas = _templates()
    chars, scores, margins = [], [], []
    for glyph in glyphs:
        char, score, margin = _match_glyph(glyph, atlas)
        chars.append(char)
        scores.append(score)
        margins.append(margin)

    text = best_plate_text(["".join(chars)])
    # Margin rendah = karakter ambigu (8 vs B). Turunkan keyakinan, jangan buang.
    confidence = float(np.mean(scores)) * min(1.0, 0.6 + 4.0 * float(np.mean(margins)))
    return text, round(min(confidence, 0.99), 4)

def _read_template_multiline(crop: Any) -> tuple[str, float]:
    """Plat 2 baris (truk/bus): baca tiap baris, gabung, agregat keyakinan.

    Setiap baris dinormalisasi sendiri lalu digabung, karena format TNKB 2 baris
    memecah prefix/angka/suffix ke baris berbeda.
    """
    np = _np()
    rows = split_rows(crop)
    if len(rows) < 2:
        return _read_template(crop)

    parts: list[str] = []
    confidences: list[float] = []
    for row in rows:
        text, confidence = _read_template(row)
        if text:
            parts.append(text)
            confidences.append(confidence)
    if not parts:
        return "", 0.0
    # Baris yang gagal dibaca menurunkan keyakinan keseluruhan (bukan diabaikan).
    coverage = len(parts) / len(rows)
    confidence = float(np.mean(confidences)) * (0.6 + 0.4 * coverage)
    return best_plate_text(parts), round(min(confidence, 0.99), 4)


# --- Backend: PaddleOCR -------------------------------------------------------

@lru_cache(maxsize=1)
def _configure_paddle_cpu() -> None:
    """Matikan oneDNN/PIR pada CPU Windows untuk semua model PaddleOCR & PaddleX.

    WAJIB dipanggil baik oleh ``_paddle_rec_model`` (jalur cepat) maupun
    ``_paddle_reader`` (jalur penuh). Tanpa ini, ``_paddle_rec_model`` yang
    dipanggil lebih dulu saat ``warmup()`` akan membuat predictor dengan oneDNN
    aktif, melempar ``NotImplementedError`` saat ``predict()``, lalu jatuh diam-diam
    ke ``_paddle_reader`` penuh (~2,9-3,5 dtk/panggilan).
    """
    import os

    os.environ["FLAGS_use_mkldnn"] = "0"
    os.environ["FLAGS_enable_pir_api"] = "0"
    # Muat paddlex (yang secara internal mengimpor modelscope/torch bila ada)
    # SEBELUM `import paddle`: pada Windows, memuat `paddle` lebih dulu
    # mengakibatkan konflik DLL `[WinError 127]` pada `torch\lib\shm.dll`
    # dan memicu `RuntimeError: PDX has already been initialized` pada import ulang.
    try:
        from paddlex.inference.models.runners.paddle_static.config.pp_option import (  # type: ignore[import-untyped]
            PaddlePredictorOption,
        )

        if not getattr(PaddlePredictorOption.setdefault_by_model_name, "_sgs_patched", False):
            original = PaddlePredictorOption.setdefault_by_model_name

            def _without_mkldnn(self: Any, model_name: str) -> None:
                self._cfg.setdefault("run_mode", "paddle")
                self._cfg.setdefault("cpu_threads", config.CPU_THREADS)
                original(self, model_name)

            _without_mkldnn._sgs_patched = True  # type: ignore[attr-defined]
            PaddlePredictorOption.setdefault_by_model_name = _without_mkldnn  # type: ignore[method-assign]
    except Exception:  # noqa: BLE001 - paddlex versi lain biarkan perilaku bawaan
        pass

    try:
        import paddle  # type: ignore[import-untyped]

        paddle.set_flags({"FLAGS_use_mkldnn": False})
    except Exception:  # noqa: BLE001
        pass


@lru_cache(maxsize=1)
def _paddle_reader():
    _configure_paddle_cpu()
    from paddleocr import PaddleOCR  # type: ignore[import-untyped]

    try:
        return PaddleOCR(
            use_doc_orientation_classify=False,
            use_doc_unwarping=False,
            use_textline_orientation=False,
            lang="en",
        )
    except (TypeError, ValueError):
        # Kompatibel dengan PaddleOCR 2.x yang masih memakai API lama.
        return PaddleOCR(use_angle_cls=False, lang="en", show_log=False)


@lru_cache(maxsize=1)
def _paddle_rec_model() -> Any | None:
    """Model recognizer saja (tanpa deteksi) untuk jalur cepat. ``None`` bila tak ada."""
    try:
        _configure_paddle_cpu()
        from paddlex import create_model  # type: ignore[import-untyped]

        return create_model(model_name="PP-OCRv6_medium_rec")
    except Exception:  # noqa: BLE001 — opsional; jalur penuh tetap tersedia
        return None

def _read_paddle_rec_only(crop: Any) -> tuple[str, float]:
    """Recognizer langsung pada pita teks — tanpa deteksi teks (~6x lebih cepat)."""
    model = _paddle_rec_model()
    if model is None or getattr(crop, "size", 0) == 0:
        return "", 0.0
    # Crop plat jarak jauh (tinggi < 56 px, mis. 28x97) mudah menyatukan huruf
    # tipis berdampingan (seperti "L 1" terbaca "D") saat di-resize bilinear di
    # dalam recognizer. Upscale ringan dengan INTER_LANCZOS4 menjaga tepi stroke.
    h, w = crop.shape[:2]
    if 0 < h < 56 and w > 0:
        cv2 = _cv2()
        scale = 64.0 / float(h)
        crop = cv2.resize(
            crop,
            (max(1, int(round(w * scale))), 64),
            interpolation=cv2.INTER_LANCZOS4,
        )
    texts: list[str] = []
    scores: list[float] = []
    for item in model.predict(input=crop, batch_size=1):
        data: Any = item
        json_fn = getattr(item, "json", None)
        if callable(json_fn):
            data = json_fn()
        if isinstance(data, str):
            import json

            data = json.loads(data)
        res = data.get("res", data) if isinstance(data, dict) else {}
        if res.get("rec_texts") is not None:
            texts.extend(str(value) for value in res["rec_texts"])
            scores.extend(float(value or 0.0) for value in res.get("rec_scores") or [])
        elif res.get("rec_text") is not None:
            texts.append(str(res["rec_text"]))
            scores.append(float(res.get("rec_score") or 0.0))
    if not texts:
        return "", 0.0
    confidence = sum(scores) / len(scores) if scores else 0.0
    return _extract_plate_or_suffix(texts), round(confidence, 4)


def _extract_plate_or_suffix(texts: list[str]) -> str:
    """Ambil kandidat plat terbaik atau token suffix 1-3 huruf untuk penggabungan plat 2 baris."""
    plate_text = best_plate_text(texts)
    if plate_text:
        return plate_text
    raw_clean = re.sub(r"[^A-Z0-9]", "", "".join(texts).upper())
    if 1 <= len(raw_clean) <= 3 and not _DATE_LIKE.match(raw_clean):
        return raw_clean.translate(_TO_ALPHA)
    return ""

def _reads_agree(a: str, b: str) -> bool:
    """Dua bacaan zoom dianggap sepakat bila sama, saling mengandung, atau
    berbeda satu karakter — blur tepi crop sering menukar/memotong satu glyph."""
    if not a or not b:
        return False
    if a == b or a in b or b in a:
        return True
    return len(a) == len(b) and sum(x != y for x, y in zip(a, b)) <= 1

def _read_paddle(
    crop: Any, *, fast: bool = False, allow_internal_zoom: bool = True
) -> tuple[str, float]:
    # Jalur cepat: recognizer tanpa deteksi teks. Crop sudah pita teks plat —
    # model deteksi justru memakan ~2,5 dari ~2,9 dtk per pembacaan di CPU uji.
    rec_model = _paddle_rec_model()
    if rec_model is not None:
        try:
            text, confidence = _read_paddle_rec_only(crop)
            if _looks_like_plate(text) and confidence >= 0.5:
                if confidence >= 0.95 or not allow_internal_zoom or fast:
                    return text, confidence
                cv2 = _cv2()
                zoom = cv2.resize(crop, None, fx=2.0, fy=2.0, interpolation=cv2.INTER_CUBIC)
                text2, confidence2 = _read_paddle_rec_only(zoom)
                if _reads_agree(text, text2):
                    if len(text2) > len(text):
                        text, confidence = text2, confidence2
                    return text, round((confidence + confidence2) / 2, 4)
            # Bila dipanggil dari tangga read_plate_robust (allow_internal_zoom=False)
            # atau pada mode cepat (fast=True), JANGAN jatuh ke _paddle_reader().predict()
            # (~2,9 dtk per sub-baris/varian) untuk setiap percobaan yang gagal!
            if fast or not allow_internal_zoom:
                return text, confidence
        except Exception:  # noqa: BLE001 — jalur cepat opsional, gagal = pakai jalur penuh
            pass
    reader = _paddle_reader()
    if hasattr(reader, "predict"):
        result = reader.predict(crop)
    else:
        legacy = reader.ocr(crop, cls=False)
        lines = legacy[0] if legacy else None
        if not lines:
            return "", 0.0
        confidence = float(sum(item[1][1] for item in lines) / len(lines))
        return best_plate_text([item[1][0] for item in lines]), round(confidence, 4)
    if not result:
        return "", 0.0
    texts: list[str] = []
    confidences: list[float] = []
    for page in result:
        data = getattr(page, "json", None)
        if callable(data):
            data = data()
        if isinstance(data, str):
            import json
            data = json.loads(data)
        data = data or {}
        ocr_res = data.get("res", data) if isinstance(data, dict) else {}
        texts.extend(str(value) for value in ocr_res.get("rec_texts", []))
        confidences.extend(float(value) for value in ocr_res.get("rec_scores", []))
    if not texts:
        return "", 0.0
    text = best_plate_text(texts)
    confidence = sum(confidences) / len(confidences) if confidences else 0.0
    return text, round(confidence, 4)


# --- Backend: EasyOCR ---------------------------------------------------------

_PLATE_ALLOW = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"

@lru_cache(maxsize=1)
def _easy_reader():
    import torch

    torch.set_num_threads(config.CPU_THREADS)
    import easyocr  # type: ignore[import-untyped]

    return easyocr.Reader(["en"], gpu=False, verbose=False)

def _read_easyocr(
    crop: Any, *, fast: bool = False, allow_internal_zoom: bool = True
) -> tuple[str, float]:
    np = _np()
    reader = _easy_reader()
    # Jalur cepat: recognizer saja. Deteksi (CRAFT) dilewati karena crop sudah
    # dipastikan pita teks plat oleh pipeline — hemat ~85% waktu. allowlist A-Z0-9
    # sekaligus mencegah karakter di luar format plat.
    rec_out = reader.recognize(crop, allowlist=_PLATE_ALLOW, detail=1)
    if rec_out:
        raw_items = [str(item[1] if len(item) == 3 else item[0]) for item in rec_out]
        text = _extract_plate_or_suffix(raw_items)
        conf = float(np.mean([item[2] if len(item) == 3 else item[1] for item in rec_out]))
        if _looks_like_plate(text) and conf >= 0.65:
            return (normalize_plate(text) or text), round(min(conf, 0.99), 4)
        if 1 <= len(text) <= 3 and conf >= 0.65:
            return text, round(min(conf, 0.99), 4)

    # Fallback: multi-baris (plat truk) atau hasil lemah -> deteksi penuh.
    results = reader.readtext(
        crop,
        allowlist=_PLATE_ALLOW,
        paragraph=False,
        width_ths=0.9,
        link_threshold=0.2,
        mag_ratio=1.5,
    )
    if not results:
        results = reader.readtext(
            crop,
            allowlist=_PLATE_ALLOW,
            paragraph=True,
            width_ths=0.9,
            link_threshold=0.2,
            mag_ratio=1.5,
        )
    if not results:
        return "", 0.0
    # Plat 2 baris = 2 kotak setinggi sebanding; baris tanggal/tambahan dibuang.
    boxes = []
    for item in results:
        if len(item) == 3:
            points, text, confidence = item
        elif len(item) == 2:
            points, text = item
            confidence = 0.5
        else:
            continue
        pts = np.asarray(points, dtype="float32")
        height = float(pts[:, 1].max() - pts[:, 1].min())
        baseline = float(pts[:, 1].max())
        left = float(pts[:, 0].min())
        boxes.append((baseline, left, height, float(confidence), text))
    if not boxes:
        return "", 0.0
    max_height = max(b[2] for b in boxes)
    rows = [b for b in boxes if b[2] >= 0.6 * max_height]
    if not rows:
        rows = [max(boxes, key=lambda b: b[2])]
    # Urut baca: sejajar baseline (baris) dulu, baru kiri->kanan.
    rows.sort(key=lambda b: (b[0], b[1]))
    text = _extract_plate_or_suffix([str(b[4]) for b in rows])
    confidence = float(np.mean([b[3] for b in rows]))
    return text, round(min(confidence, 0.99), 4)


# Kunci cache = digest SHA-1 crop (bukan bytes mentah yang mahal di-hash berulang
# dan boros memori), dengan TTL agar frame kamera yang lambat berubah tidak
# mengunci hasil lama selamanya (L6).
_ROBUST_CACHE: dict[tuple[str, str, bytes], tuple[float, tuple[str, float, str]]] = {}
_CACHE_TTL_SECONDS = 30.0

def _looks_like_plate(text: str) -> bool:
    compact = re.sub(r"[^A-Z0-9]", "", (text or "").upper())
    if len(compact) < 4:
        return False
    # Plat dengan 3 blok lengkap Perpol 7/2021 ([Prefix 1-2 Huruf][Nomor 1-4 Angka][Seri 1-3 Huruf])
    m = re.fullmatch(r"([A-Z]{1,2})[1-9][0-9]{0,3}[A-Z]{1,3}", compact)
    if m:
        return m.group(1) in VALID_PREFIXES
    # Plat tanpa seri huruf belakang minimal memiliki 5 karakter (mis. DD1407, B1234)
    # agar fragmen pendek 2-3 karakter seperti 'B4' atau 'A22' tidak lolos sebagai plat valid.
    m2 = re.fullmatch(r"([A-Z]{1,2})[1-9][0-9]{2,3}", compact)
    return bool(len(compact) >= 5 and m2 and m2.group(1) in VALID_PREFIXES)

def band_crops(crop: Any, count: int = 4, frac: float = 0.38) -> list[Any]:
    """Pita horizontal beririsan (zoom + crop otomatis saat belum terbaca).

    Deteksi teks OCR hanya akurat pada crop rapat. Pada crop besar/tinggi, baris
    plat tenggelam dan yang terbaca justru stiker tanggal. Pita beririsan
    menjamin baris plat selalu masuk satu pita yang cukup rapat.
    """
    height_total = int(getattr(crop, "shape", (0,))[0] or 0)
    if height_total < 40:
        return []
    height = max(int(height_total * frac), 32)
    span = max(height_total - height, 0)
    step = max(span // max(count - 1, 1), 1)
    starts = list(range(0, span + 1, step))[:count]
    return [crop[start : start + height] for start in starts]

# 4 digit angka di bawah TNKB ("09·23", "04 25", "12.26", "0425", "1228")
# adalah masa berlaku: 2 digit awal bulan (01-12), 2 digit belakang tahun.
# Saring baik dengan pemisah maupun 4 digit MMYY tanpa pemisah agar tidak
# menempel ke suffix plat.
_DATE_LIKE = re.compile(r"^(?:(0[1-9]|1[0-2])[.\-·\s]?\d{2}|\d{1,2}[.\-·\s]\d{2,4})$")
_AMBIGUOUS_PREFIX_LEAD = re.compile(r"^[08]{1,2}[0-9]{1,4}[A-Z]{1,3}$")
_NO_SUFFIX_PLATE = re.compile(r"^[A-Z]{1,2}[1-9][0-9]{0,3}$")
_SUFFIX_ONLY = re.compile(r"^[A-Z]{1,3}$")

def _plate_candidates(texts: list[str]) -> list[str]:
    """Kandidat teks plat dari kumpulan kotak hasil OCR.

    OCR mengembalikan banyak kotak ('H', '2518', 'OK', stiker '12·26').
    Menggabungkan semuanya selalu salah; teks plat biasanya hanya gabungan
    1-3 kotak berurutan.
    """
    compact = [
        re.sub(r"[^A-Z0-9]", "", (text or "").upper())
        for text in texts
        if not _DATE_LIKE.match((text or "").strip())
    ]
    compact = [text for text in compact if text and not _DATE_LIKE.match(text)]
    candidates: list[str] = []
    for size in (1, 2, 3):
        for index in range(len(compact) - size + 1):
            candidates.append("".join(compact[index : index + size]))
    joined = "".join(compact)
    if joined not in candidates:
        candidates.append(joined)
    return candidates

def best_plate_text(texts: list[str]) -> str:
    """Pilih kandidat paling menyerupai NRKB — bukan teks terpanjang/tergabung.

    Aturan keras (Perpol 7/2021): plat nomor SELALU diawali kode wilayah huruf.
    Kandidat murni angka / stiker tanggal ('04 25', '0425', '1226') ditolak.
    Namun kandidat panjang (>= 5) yang diawali digit ambigu ('0', '8', '1') dan
    diakhiri huruf seri ('005877US' -> 'DD5877US', '81234XYZ' -> 'B1234XYZ')
    diizinkan masuk ke :func:`normalize_plate` agar koreksi prefix bekerja.

    Skor = (berformat NRKB, panjang): 'H2518OK' menang atas '2518OK', 'OK',
    maupun gabungan penuh 'H2518OK1226' yang menyertakan stiker tanggal.
    """
    best_text, best_score = "", (-1, -1)
    for candidate in _plate_candidates(texts):
        if not candidate[:1].isalpha():
            if not (len(candidate) >= 5 and _AMBIGUOUS_PREFIX_LEAD.fullmatch(candidate)):
                continue
        normalized = normalize_plate(candidate)
        valid = 1 if _looks_like_plate(normalized) else 0
        score = (valid, len(normalized) if valid else 0)
        if score > best_score:
            best_score, best_text = score, normalized
    return best_text

def read_plate_robust(
    crop: Any, vehicle_class: str | None = None, *, fast: bool = False
) -> tuple[str, float, str]:
    """Baca plat dengan strategi ulang: baris per baris + zoom + deglare + threshold.

    Skor per pembacaan = (format plat, golongan NRKB cocok kelas kendaraan,
    keyakinan) — sengketa B/8, 6/G, 1/I diputus :func:`normalize_plate` sesuai
    struktur NRKB. Berhenti awal bila valid + conf >= 0.80. Hasil di-cache per
    crop: auto-scan frame sama jadi instan.
    """
    from . import pipeline

    np = _np()
    digest = hashlib.sha1(np.ascontiguousarray(crop)).digest()
    cache_key = (vehicle_class or "", "fast" if fast else "full", digest)
    cached = _ROBUST_CACHE.get(cache_key)
    if cached is not None and time.monotonic() - cached[0] < _CACHE_TTL_SECONDS:
        return cached[1]

    best = ("", 0.0, "")
    best_score = (-1, -1, -1, -1.0)
    attempts = 0
    row_readings: list[tuple[str, float, str]] = []

    def _record(text: str, confidence: float, backend: str) -> bool:
        nonlocal best, best_score
        valid = 1 if _looks_like_plate(text) else 0
        fits = 1 if number_fits_class(text, vehicle_class) else 0
        # Panjang mendahului keyakinan: 'A8X' conf 1.0 tidak boleh mengalahkan
        # 'L1399ABX' yang sama-sama berformat NRKB.
        score = (valid, fits, min(len(text), 9), confidence)
        if score > best_score:
            best_score, best = score, (text, confidence, backend)
        return bool(valid and confidence >= 0.80 and len(text) >= 5)

    def attempt(variant: Any, *, is_subrow: bool = False) -> bool:
        """Satu kali baca. True bila hasil sudah layak dan usaha boleh berhenti."""
        nonlocal attempts
        if getattr(variant, "size", 0) == 0:
            return False
        attempts += 1
        text, confidence, backend = read_plate(
            variant, fast=fast, allow_internal_zoom=False
        )
        if is_subrow and text:
            row_readings.append((text, confidence, backend))
        good = _record(text, confidence, backend)
        # Mode cepat: batas 2 percobaan agar preview webcam tetap responsif (< 1 dtk).
        if fast and attempts >= 2:
            return True
        # Pada potongan baris tunggal (plat 2 baris truk/bus: baris atas 'B9012',
        # baris bawah 'QWE'), jangan early-exit bila hasil belum punya suffix huruf.
        if is_subrow and _NO_SUFFIX_PLATE.fullmatch(text or ""):
            return False
        return good

    rows = pipeline.text_rows(crop) if getattr(crop, "size", 0) else []
    if len(rows) > 1:
        indexed_rows = sorted(
            enumerate(rows), key=lambda item: item[1].shape[0] * item[1].shape[1], reverse=True
        )[:2]
        largest_h = indexed_rows[0][1].shape[0]
        second_h = indexed_rows[1][1].shape[0]
        # Hanya urutkan atas->bawah bila kedua baris benar-benar sebanding tingginya
        # (plat 2 baris truk/bus: second_h >= 0.50 * largest_h). Bila baris kedua jauh
        # lebih pendek (stiker MMYY atau sisa bingkai), baca baris utama terbesar saja
        # lebih dulu agar tidak membuang panggilan OCR pada potongan stiker/bingkai.
        if second_h >= 0.50 * largest_h:
            indexed_rows.sort(key=lambda item: item[0])
            top_rows = [row for _, row in indexed_rows]
            if fast:
                bases: list[tuple[Any, bool]] = [(crop, False)] + [(r, True) for r in top_rows]
            else:
                bases = [(r, True) for r in top_rows] + [(crop, False)]
        else:
            main_row = indexed_rows[0][1]
            bases = [(main_row, False), (crop, False)]
    else:
        bases = [(crop, False)]

    stopped = False
    for base, is_subrow in bases:
        if attempt(base, is_subrow=is_subrow):
            stopped = True
            break
        # Gabungkan plat 2 baris bila baris atas = prefix+angka dan baris bawah = suffix huruf.
        if is_subrow and len(row_readings) >= 2:
            top_text, top_conf, top_backend = row_readings[0]
            bot_text, bot_conf, _ = row_readings[1]
            bot_clean = re.sub(r"[^A-Z0-9]", "", bot_text.upper())
            if _NO_SUFFIX_PLATE.fullmatch(top_text) and not _DATE_LIKE.match(bot_clean):
                bot_alpha = bot_clean.translate(_TO_ALPHA)
                if _SUFFIX_ONLY.fullmatch(bot_alpha):
                    merged_text = normalize_plate(top_text + bot_alpha)
                    merged_conf = round((top_conf + bot_conf) / 2.0, 4)
                    if _record(merged_text, merged_conf, top_backend):
                        stopped = True
                        break

    if not stopped:
        # Belum terbaca -> naikkan kelas citra: zoom polos dulu (terbukti
        # memulihkan huruf kecil pada foto jarak jauh), lalu deglare/binarisasi.
        target = bases[0][0]
        cv2 = _cv2()
        scales = (2.0,) if fast else (2.0, 4.0)
        ladder: list[Any] = [
            cv2.resize(target, None, fx=s, fy=s, interpolation=cv2.INTER_LANCZOS4) for s in scales
        ]
        if not fast:
            ladder += [pipeline.enhance_plate(target, 160), pipeline.deglare(target)]
        for variant in ladder:
            if attempt(variant):
                break
        # Fallback terakhir pada mode penuh (fast=False): bila seluruh tangga
        # recognizer cepat belum menghasilkan plat valid, jalankan det+rec penuh
        # (_paddle_reader) cukup 1 kali pada crop utuh.
        if not fast and not _looks_like_plate(best[0]) and getattr(crop, "size", 0) > 0:
            text, confidence, backend = read_plate(
                crop, fast=False, allow_internal_zoom=True
            )
            _record(text, confidence, backend)

    if len(_ROBUST_CACHE) >= 32:
        _ROBUST_CACHE.pop(next(iter(_ROBUST_CACHE)))
    _ROBUST_CACHE[cache_key] = (time.monotonic(), best)
    return best

@lru_cache(maxsize=1)
def active_backend() -> str:
    import importlib.util

    if config.OCR_BACKEND in {"paddleocr", "easyocr", "template_match"}:
        requested = config.OCR_BACKEND
    else:
        requested = "paddleocr"
    if requested == "paddleocr" and importlib.util.find_spec("paddleocr"):
        return "paddleocr"
    if requested == "easyocr" and importlib.util.find_spec("easyocr"):
        return "easyocr"
    if importlib.util.find_spec("paddleocr"):
        return "paddleocr"
    if importlib.util.find_spec("easyocr"):
        return "easyocr"
    return "template_match"

def warmup() -> None:
    """Muat & panaskan graf inferensi OCR di background saat server start.

    Menjalankan 1 inferensi dummy pada ``_paddle_rec_model`` agar kompilasi
    graf statis CPU selesai di background, bukan pada scan pertama pengguna.
    """
    try:
        np = _np()
        dummy = np.full((48, 160, 3), 220, dtype=np.uint8)
        backend = active_backend()
        if backend == "easyocr":
            _easy_reader()
        elif backend == "paddleocr":
            if _paddle_rec_model() is not None:
                _read_paddle_rec_only(dummy)
            else:
                _paddle_reader()
    except Exception:  # noqa: BLE001 - warmup gagal jangan menahan server
        pass

def read_plate(
    crop: Any, fast: bool = False, *, allow_internal_zoom: bool = True
) -> tuple[str, float, str]:
    """Baca plat dari crop yang sudah di-deskew. -> (teks, keyakinan, backend).

    Rantai fallback: backend utama (PaddleOCR) dulu — cepat dan akurat pada
    foto dataset. Bila hasilnya gagal format NRKB dan ``SGS_ENABLE_SECONDARY_OCR=1``
    diaktifkan, backend kedua mencoba menyelamatkan (default nonaktif, PERF-1,
    agar kegagalan baca tidak memuat PyTorch ±1,5 GB bersama PaddleOCR).
    """
    first = ("", 0.0, "template_match")
    if active_backend() == "paddleocr":
        try:
            text, confidence = _read_paddle(
                crop, fast=fast, allow_internal_zoom=allow_internal_zoom
            )
            first = (text, confidence, "paddleocr")
        except Exception:  # noqa: BLE001 - fallback tetap menjaga service hidup
            LOGGER.exception("PaddleOCR gagal membaca crop plat")
    elif active_backend() == "easyocr":
        try:
            text, confidence = _read_easyocr(
                crop, fast=fast, allow_internal_zoom=allow_internal_zoom
            )
            first = (text, confidence, "easyocr")
        except Exception:  # noqa: BLE001 - jatuh ke template_match bila model belum ada
            pass
    if _looks_like_plate(first[0]):
        return first

    second_backend = "easyocr" if first[2] == "paddleocr" else "paddleocr"
    if not fast and config.ENABLE_SECONDARY_OCR and importlib_available(second_backend):
        try:
            text, confidence = (
                _read_easyocr(crop)
                if second_backend == "easyocr"
                else _read_paddle(crop, allow_internal_zoom=allow_internal_zoom)
            )
            if _looks_like_plate(text):
                return text, confidence, second_backend
            if confidence > first[1]:
                first = (text, confidence, second_backend)
        except Exception:  # noqa: BLE001 - cukup pakai hasil pertama
            LOGGER.exception("%s gagal sebagai penyelamat", second_backend)

    if first[0] or first[1]:
        return first
    text, confidence = _read_template_multiline(crop)
    return text, confidence, "template_match"

def importlib_available(module: str) -> bool:
    import importlib.util

    return importlib.util.find_spec(module) is not None
