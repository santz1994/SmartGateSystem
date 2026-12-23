"""Fusi skor & logika keputusan.

Fungsi di sini **murni** (tanpa I/O, tanpa DB) supaya bisa diuji langsung —
lihat ``tests/test_pipeline.py``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .config import FUSION_WEIGHTS

# Kode keputusan final.
AUTO_OPEN = "AUTO_OPEN"
NO_MATCH = "NO_MATCH"
OCR_FAILED = "OCR_FAILED"
LOW_CONFIDENCE = "LOW_CONFIDENCE"
MANUAL_OVERRIDE = "MANUAL_OVERRIDE"
REJECTED = "REJECTED"

# Keputusan yang masih menunggu tindakan satpam.
PENDING_DECISIONS = (NO_MATCH, OCR_FAILED, LOW_CONFIDENCE)

DECISION_LABEL = {
    AUTO_OPEN: "Otorisasi Disetujui (Aplikasi)",
    NO_MATCH: "Kendaraan Tidak Dikenali",
    OCR_FAILED: "Kendaraan Tidak Dikenali (Gagal Baca)",
    LOW_CONFIDENCE: "Perlu Konfirmasi Satpam",
    MANUAL_OVERRIDE: "Bypass Manual (Aplikasi)",
    REJECTED: "Tolak Akses",
}

DECISION_ALERT = {
    AUTO_OPEN: "GREEN",
    NO_MATCH: "RED",
    OCR_FAILED: "RED",
    LOW_CONFIDENCE: "AMBER",
    MANUAL_OVERRIDE: "AMBER",
    REJECTED: "RED",
}


@dataclass
class FusionResult:
    plate_score: float
    sticker_score: float
    fused_score: float
    sources: int

def normalize_evidence_text(text: str | None) -> str | None:
    import re

    compact = re.sub(r"[^A-Z0-9]", "", (text or "").upper())
    return compact or None


def vote_plate(
    readings: list[tuple[str | None, float] | tuple[str | None, float, str | None]],
) -> tuple[str | None, float]:
    """Voting mayoritas antar-frame: teks paling sering muncul menang.

    Satu frame buram sering salah baca; mengumpulkan 5-10 frame lalu voting
    menaikkan akurasi tanpa model yang lebih berat. Kembalikan
    ``(teks_pemenang, keyakinan_rata2_pembacaan_pemenang)``.
    """
    buckets: dict[str, list[tuple[float, float]]] = {}
    for reading in readings:
        text, confidence = reading[:2]
        role = reading[2] if len(reading) > 2 else None
        # Kamera gate lebih dekat sehingga detail karakter lebih tinggi.
        # Bobot dipakai untuk voting, bukan untuk menaikkan confidence mentah.
        # Kamera assist bersifat pasif (0.75) agar tidak mengalahkan bukti primer.
        if role == "gate":
            weight = 2.0
        elif role == "assist":
            weight = 0.75
        else:
            weight = 1.0
        key = normalize_evidence_text(text)
        if key:
            from .ocr import normalize_plate, _looks_like_plate
            key = normalize_plate(key)
            if not _looks_like_plate(key):
                continue  # buang suara yang melanggar struktur NRKB
            buckets.setdefault(key, []).append((float(confidence), weight))
    if not buckets:
        return None, 0.0
    winner = max(
        buckets,
        key=lambda key: (
            sum(weight for _, weight in buckets[key]),
            sum(confidence * weight for confidence, weight in buckets[key]),
        ),
    )
    votes = buckets[winner]
    total_weight = sum(weight for _, weight in votes)
    confidence = sum(value * weight for value, weight in votes) / total_weight
    return winner, round(confidence, 4)


def vote_sticker(readings: list[tuple[str | None, float]]) -> tuple[str | None, float]:
    """Voting stiker antar-frame, dengan bobot frekuensi lalu confidence."""
    import re

    buckets: dict[str, list[float]] = {}
    for text, confidence in readings:
        key = re.sub(r"\s+", "", (text or "").upper()) or None
        if key:
            buckets.setdefault(key, []).append(float(confidence))
    if not buckets:
        return None, 0.0
    winner = max(buckets, key=lambda key: (len(buckets[key]), sum(buckets[key])))
    values = buckets[winner]
    return winner, round(sum(values) / len(values), 4)


def evidence_matches_vehicle(
    match: Any | None, plate_text: str | None, sticker_code: str | None
) -> bool:
    """Tolak hasil OR yang menggabungkan plat dan stiker kendaraan berbeda."""
    if match is None:
        return False
    if plate_text:
        registered_plate = normalize_evidence_text(match["plate_number"])
        if registered_plate != normalize_evidence_text(plate_text):
            return False
    if sticker_code and match["sticker_code"] != sticker_code:
        return False
    return True


def fuse_scores(
    plate_confs: list[float],
    sticker_confs: list[float],
    sources: int = 1,
    bonus: float = 0.05,
) -> FusionResult:
    """Gabungkan keyakinan plat & stiker dari semua frame dalam satu sesi.

    Stiker adalah **penguat**, bukan syarat: skor akhir = max(plat, stiker) plus
    bonus kecil per sumber tambahan (korelasi multi-kamera), dibatasi 1.0.
    """
    plate_score = (max(plate_confs) if plate_confs else 0.0) + bonus * max(len(plate_confs) - 1, 0)
    sticker_score = (max(sticker_confs) if sticker_confs else 0.0) + bonus * max(len(sticker_confs) - 1, 0)
    plate_score = min(plate_score * FUSION_WEIGHTS["plate"], 1.0)
    sticker_score = min(sticker_score * FUSION_WEIGHTS["sticker"], 1.0)
    camera_bonus = bonus * max(sources - 1, 0)
    fused = min(1.0, max(plate_score, sticker_score) + camera_bonus)
    return FusionResult(
        plate_score=round(plate_score, 4),
        sticker_score=round(sticker_score, 4),
        fused_score=round(fused, 4),
        sources=sources,
    )


def _row_value(row: Any, key: str) -> Any:
    """Ambil kolom dari ``sqlite3.Row`` / dict tanpa melempar error bila absen."""
    if row is None:
        return None
    try:
        return row[key]
    except (KeyError, IndexError, TypeError):
        return None


def booking_active_reason(vehicle_booking: Any, plate_text: str | None) -> str:
    """Rangkai detail jadwal/izin lokal aktif untuk ditampilkan di log."""
    valid_from = _row_value(vehicle_booking, "valid_from") or ""
    valid_until = _row_value(vehicle_booking, "valid_until") or ""
    window = f" berlaku {valid_from} s.d. {valid_until}" if valid_from or valid_until else ""
    details: list[str] = []
    for key, label in (
        ("driver_or_guest_name", "pengemudi/tamu"),
        ("company_or_vendor", "perusahaan"),
        ("visit_purpose_or_host", "tujuan/PIC"),
        ("bc_doc_number", "dokumen BC"),
    ):
        value = _row_value(vehicle_booking, key)
        if value:
            details.append(f"{label} {value}")
    extra = f" ({'; '.join(details)})" if details else ""
    return f"Jadwal / Izin lokal aktif untuk plat {plate_text or '-'}{window}{extra}"


def decide(
    *,
    plate_text: str | None,
    plate_confidence: float,
    sticker_code: str | None,
    sticker_confidence: float,
    fused_score: float,
    match: Any | None,
    thresholds: dict[str, float],
    vehicle_booking: Any | None = None,
    registered_only: bool = False,
) -> tuple[str, str]:
    """Tentukan kode keputusan + alasan. -> (decision, reason).

    Dua lapis ambang:
    * ambang per sumber (plat/stiker) menentukan apakah identitas boleh dipercaya;
    * ambang fusi menentukan apakah bukti gabungan cukup untuk buka otomatis.

    Otorisasi datang dari ``match`` (``master_vehicles``), atau dari
    ``vehicle_booking`` aktif bila ``registered_only=False``. Saat
    ``registered_only=True`` dan ``match is None``, sistem **tidak pernah**
    mengembalikan ``AUTO_OPEN`` — jadwal tamu tetap membutuhkan verifikasi
    satpam.

    Fail-safe: pemanggil wajib memastikan ``match`` **dan** ``vehicle_booking``
    bernilai None bila DB tidak tersedia, sehingga sistem tidak pernah membuka
    pintu tanpa verifikasi.
    """
    floor = thresholds.get("low_confidence_floor", 0.60)
    fused_threshold = thresholds.get("fused_confidence_threshold", 0.90)
    plate_threshold = thresholds.get("plat_confidence_threshold", 0.85)
    sticker_threshold = thresholds.get("sticker_confidence_threshold", 0.80)

    plate_ok = bool(plate_text) and plate_confidence >= plate_threshold
    sticker_ok = bool(sticker_code) and sticker_confidence >= sticker_threshold
    booking_active = vehicle_booking is not None
    authorized = (match is not None) if registered_only else (match is not None or booking_active)

    if not authorized:
        if plate_confidence < floor and sticker_confidence < floor:
            return OCR_FAILED, "Plat & stiker gagal dibaca (di bawah ambang minimum)"
        if plate_text and not plate_ok:
            extra = f" — {booking_active_reason(vehicle_booking, plate_text)}" if booking_active else ""
            return LOW_CONFIDENCE, (
                f"Plat {plate_text} terbaca {plate_confidence:.2f} < ambang {plate_threshold:.2f}{extra}"
            )
        if sticker_code and not sticker_ok:
            return LOW_CONFIDENCE, (
                f"Stiker {sticker_code} terbaca {sticker_confidence:.2f} < ambang {sticker_threshold:.2f}"
            )
        if booking_active and registered_only:
            return LOW_CONFIDENCE, (
                f"{booking_active_reason(vehicle_booking, plate_text)} — "
                "belum terdaftar di master kendaraan, perlu verifikasi satpam"
            )
        if plate_text:
            return NO_MATCH, f"Plat {plate_text} tidak terdaftar di database"
        if sticker_code:
            return NO_MATCH, f"Stiker {sticker_code} tidak terdaftar di database"
        return OCR_FAILED, "Tidak ada identitas kendaraan yang terbaca"

    if plate_confidence < floor and sticker_confidence < floor:
        return OCR_FAILED, (
            "Identitas gagal dibaca (di bawah ambang minimum)"
            + (f" — {booking_active_reason(vehicle_booking, plate_text)}" if booking_active else "")
        )

    if not (plate_ok or sticker_ok):
        prefix = (
            f"{booking_active_reason(vehicle_booking, plate_text)} — "
            if booking_active
            else "Data cocok tapi "
        )
        return LOW_CONFIDENCE, (
            f"{prefix}keyakinan identitas di bawah ambang "
            f"(plat {plate_confidence:.2f}/{plate_threshold:.2f}, "
            f"stiker {sticker_confidence:.2f}/{sticker_threshold:.2f})"
        )

    if fused_score < fused_threshold:
        prefix = (
            f"{booking_active_reason(vehicle_booking, plate_text)} — "
            if booking_active
            else "Data cocok tapi "
        )
        return LOW_CONFIDENCE, (
            f"{prefix}skor fusi {fused_score:.2f} < ambang {fused_threshold:.2f}"
        )

    if booking_active and match is None:
        return AUTO_OPEN, f"{booking_active_reason(vehicle_booking, plate_text)} — keyakinan tinggi"
    if booking_active:
        return AUTO_OPEN, booking_active_reason(vehicle_booking, plate_text)
    return AUTO_OPEN, "Data cocok di database dengan keyakinan tinggi"
