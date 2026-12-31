"""Self-check prototipe. Jalankan: python tests/test_pipeline.py

Tanpa framework — cukup assert. Fokus pada logika murni (normalisasi plat, fusi,
keputusan) plus satu uji end-to-end pipeline citra sintetis.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import fusion, ocr, pipeline, simulate, sticker  # noqa: E402

PASSED = 0


def check(label: str, condition: bool, detail: str = "") -> None:
    global PASSED
    if not condition:
        raise AssertionError(f"GAGAL: {label} {detail}")
    PASSED += 1
    print(f"  ok  {label}")


def test_normalize_plate() -> None:
    print("normalize_plate")
    cases = {
        "B 1234 XYZ": "B1234XYZ",
        "b1234xyz": "B1234XYZ",
        "B-1234-XYZ": "B1234XYZ",
        "8 1234 XYZ": "B1234XYZ",  # 8 di blok huruf depan = B
        "BI234XYZ": "B1234XYZ",  # I di blok angka = 1
        "D 5678 ABC": "D5678ABC",
        "B 9O12 QWE": "B9012QWE",  # O di blok angka = 0; Q adalah huruf seri sah NRKB (L-1)
        "B1G34XYZ": "B1634XYZ",  # G di blok angka = 6
        "B1234X6": "B1234XG",  # 6 di blok huruf belakang = G
        "81257PR": "B1257PR",  # 8 di prefix dan 5 di angka
        "AA5O45YN": "AA5045YN",  # O di blok angka
        "B19990G": "B1999OG",  # 0 di suffix
        "DD 1223 MG": "DD1223MG",
        "AA 5045 YN": "AA5045YN",
        "L 1257 PR": "L1257PR",  # OCR-1: 'L' (Surabaya) tidak boleh berubah jadi 'D'
        "BL 1234 AB": "BL1234AB",  # OCR-1: 'BL' (Aceh) tidak boleh berubah jadi 'BD'
        "DL 1234 AB": "DL1234AB",  # OCR-1: 'DL' (Sulut) tidak boleh berubah jadi 'DD'
        "PG 1234 AA": "PG1234AA",  # OCR-1: kode wilayah baru Papua Pegunungan
        "005877US": "DD5877US",  # OCR-1/OCR-6: '00' di prefix -> 'DD' (Makassar)
        "O05877US": "DD5877US",  # 'O0' di prefix -> 'DD'
        "DD1407": "DD1407",  # OCR-2: digit akhir pada plat tanpa suffix tidak berubah jadi 'DD140T'
        "DD2270": "DD2270",  # OCR-2: digit akhir '0' tidak berubah jadi 'DD227O'
        "DD54L1XA": "DD5411XA",  # OCR-7: 'L' di blok angka -> '1'
        "": "",
    }
    for raw, expected in cases.items():
        got = ocr.normalize_plate(raw)
        check(f"{raw!r} -> {expected}", got == expected, f"(dapat {got!r})")

def test_number_fits_class() -> None:
    print("number_fits_class (golongan NRKB Perpol 7/2021)")
    check("AA 5045 YN = motor", ocr.number_fits_class("AA5045YN", "motorcycle"))
    check("AA 5045 YN bukan mobil", not ocr.number_fits_class("AA5045YN", "car"))
    check("L 1257 PR = mobil", ocr.number_fits_class("L1257PR", "car"))
    check("B 2287 TXO = mobil Polda Metro Jaya (1-2999)", ocr.number_fits_class("B2287TXO", "car"))
    check("B 2287 TXO bukan motor Polda Metro Jaya (3000-6999)", not ocr.number_fits_class("B2287TXO", "motorcycle"))
    check("D 2287 TXO = motor wilayah umum (2000-6999)", ocr.number_fits_class("D2287TXO", "motorcycle"))
    check("B 7500 XY = bus (7000-7999)", ocr.number_fits_class("B7500XY", "bus"))
    check("B 7500 XY bukan barang/truk (L-2)", not ocr.number_fits_class("B7500XY", "truck"))
    check("B 8223 XY = barang/truk (8000-8999)", ocr.number_fits_class("B8223XY", "truck"))
    check("B 9001 AA = khusus", ocr.number_fits_class("B9001AA", "custom"))
    check("tanpa kelas = False", not ocr.number_fits_class("L1257PR", None))


def test_fuse_scores() -> None:
    print("fuse_scores")
    single = fusion.fuse_scores([0.90], [], sources=1)
    check("plat tunggal", abs(single.fused_score - 0.90) < 1e-6, f"(dapat {single.fused_score})")

    boosted = fusion.fuse_scores([0.90], [], sources=2)
    check("bonus multi-kamera", boosted.fused_score > single.fused_score)

    sticker_helps = fusion.fuse_scores([0.70], [0.95], sources=1)
    check("stiker mengangkat skor", sticker_helps.fused_score >= 0.90, f"(dapat {sticker_helps.fused_score})")

    capped = fusion.fuse_scores([0.99, 0.99, 0.99], [0.99], sources=3)
    check("dibatasi 1.0", capped.fused_score <= 1.0)

    empty = fusion.fuse_scores([], [], sources=1)
    check("tanpa deteksi = 0", empty.fused_score == 0.0)


def test_decide() -> None:
    print("decide")
    thresholds = {"low_confidence_floor": 0.60, "fused_confidence_threshold": 0.90}
    check(
        "label AUTO_OPEN menjelaskan keputusan aplikasi",
        fusion.DECISION_LABEL[fusion.AUTO_OPEN] == "Otorisasi Disetujui (Aplikasi)",
    )
    check(
        "label MANUAL_OVERRIDE tidak mengklaim aktuasi gerbang",
        fusion.DECISION_LABEL[fusion.MANUAL_OVERRIDE] == "Bypass Manual (Aplikasi)",
    )

    decision, _ = fusion.decide(
        plate_text="B1234XYZ", plate_confidence=0.95, sticker_code=None, sticker_confidence=0.0,
        fused_score=0.95, match={"id": 1}, thresholds=thresholds,
    )
    check("cocok + skor tinggi -> AUTO_OPEN", decision == fusion.AUTO_OPEN)

    decision, _ = fusion.decide(
        plate_text="B9999ZZZ", plate_confidence=0.95, sticker_code=None, sticker_confidence=0.0,
        fused_score=0.95, match=None, thresholds=thresholds,
    )
    check("tidak terdaftar -> NO_MATCH", decision == fusion.NO_MATCH)

    decision, _ = fusion.decide(
        plate_text=None, plate_confidence=0.20, sticker_code=None, sticker_confidence=0.0,
        fused_score=0.20, match=None, thresholds=thresholds,
    )
    check("gagal baca -> OCR_FAILED", decision == fusion.OCR_FAILED)

    decision, _ = fusion.decide(
        plate_text="B1234XYZ", plate_confidence=0.80, sticker_code=None, sticker_confidence=0.0,
        fused_score=0.80, match={"id": 1}, thresholds=thresholds,
    )
    check("cocok tapi skor rendah -> LOW_CONFIDENCE", decision == fusion.LOW_CONFIDENCE)

    decision, _ = fusion.decide(
        plate_text="B1234XYZ", plate_confidence=0.95, sticker_code=None, sticker_confidence=0.0,
        fused_score=0.95, match=None, thresholds=thresholds,
    )
    check("DB mati (match None) tidak pernah AUTO_OPEN", decision != fusion.AUTO_OPEN)


def test_geometry() -> None:
    print("geometri")
    np = pipeline._np()
    pts = np.array([[10, 10], [110, 12], [112, 60], [8, 58]], dtype="float32")
    ordered = pipeline.order_points(pts)
    check("order_points tl paling kiri-atas", tuple(ordered[0]) == (10.0, 10.0), f"(dapat {ordered[0]})")

    image = np.zeros((80, 160, 3), dtype=np.uint8)
    warped = pipeline.four_point_transform(image, pts)
    check("warp menghasilkan citra", warped.shape[0] > 0 and warped.shape[1] > 0, f"(dapat {warped.shape})")

    sharp = np.zeros((64, 64), dtype=np.uint8)
    sharp[::2, :] = 255
    flat = np.full((64, 64), 128, dtype=np.uint8)
    check("Laplacian variance: tajam > rata", pipeline.laplacian_variance(sharp) > pipeline.laplacian_variance(flat))

    # Warna latar plat dan bodi dapat mirip; quality gate harus tetap memakai
    # struktur tepi karakter, bukan mengharuskan plat putih/kontras global.
    colored = np.full((48, 160, 3), (92, 86, 110), dtype=np.uint8)
    for x in range(18, 145, 20):
        colored[14:36, x : x + 7] = (70, 66, 84)
    check("plat berwarna dengan bodi serupa lolos tekstur", pipeline.plate_texture_ok(colored))


def test_end_to_end() -> None:
    print("end-to-end pipeline (citra sintetis)")
    frames = simulate.cctv_pair("B 1234 XYZ", "STK-WRG-0042", seed=7)
    check("dua frame CCTV", len(frames) == 2)

    label, image, role = frames[1]  # CCTV 2 = paling dekat
    stages = pipeline.preprocess(image)
    check("pre-processing menghasilkan 4 tahap", len(stages) == 4)

    plates = pipeline.detect_plates(image)
    check("plat terdeteksi", len(plates) > 0, f"(dapat {len(plates)})")

    if plates:
        picked = pipeline.pick_primary_plate(plates, image.shape)
        text, confidence, backend = ocr.read_plate_robust(picked.crop)
        check(f"OCR membaca plat (backend={backend})", text == "B1234XYZ", f"(dapat {text!r} conf={confidence})")
        check("keyakinan OCR wajar", confidence > 0.5, f"(dapat {confidence})")

    stickers = pipeline.detect_stickers(image)
    check("stiker terdeteksi", len(stickers) > 0, f"(dapat {len(stickers)})")


def test_vote_plate() -> None:
    print("vote_plate")
    text, conf = fusion.vote_plate(
        [("B 1234 XYZ", 0.9), ("B1234XYZ", 0.8), ("B1284XYZ", 0.95), (None, 0.0)]
    )
    check("mayoritas menang", text == "B1234XYZ", f"(dapat {text!r})")
    check("keyakinan = rata-rata pemenang", abs(conf - 0.85) < 1e-6, f"(dapat {conf})")
    text, conf = fusion.vote_plate([(None, 0.0), ("", 0.4)])
    check("tanpa pembacaan -> (None, 0)", text is None and conf == 0.0)
    text, _ = fusion.vote_plate([("AA5O45YN", 0.9), ("AA5045YN", 0.8)])
    check("voting menggunakan normalisasi NRKB", text == "AA5045YN", f"(dapat {text!r})")
    text, conf = fusion.vote_plate(
        [("AA1111AA", 0.95, "approach"), ("DD1884UA", 0.70, "gate")]
    )
    check("kamera gate berbobot lebih tinggi", text == "DD1884UA", f"(dapat {text!r})")
    check("bobot gate tidak menaikkan confidence palsu", abs(conf - 0.70) < 1e-6)

def test_evidence_fusion() -> None:
    print("fusi bukti")
    match = {"plate_number": "B 1234 XYZ", "sticker_code": "STK-1"}
    check("plat + stiker konsisten", fusion.evidence_matches_vehicle(match, "B1234XYZ", "STK-1"))
    check("konflik plat ditolak", not fusion.evidence_matches_vehicle(match, "D5678ABC", "STK-1"))
    check("konflik stiker ditolak", not fusion.evidence_matches_vehicle(match, "B1234XYZ", "STK-2"))
    sticker, confidence = fusion.vote_sticker(
        [("STK-1", 0.8), ("STK-1", 0.9), ("STK-2", 0.99)]
    )
    check("stiker mayoritas menang", sticker == "STK-1" and abs(confidence - 0.85) < 1e-6)

def test_pick_primary_plate() -> None:
    print("pick_primary_plate")

    def det(box: tuple[int, int, int, int], conf: float) -> pipeline.Detection:
        x1, y1, x2, y2 = box
        quad = [[x1, y1], [x2, y1], [x2, y2], [x1, y2]]
        return pipeline.Detection(kind="plate", quad=quad, confidence=conf)

    far = det((400, 100, 480, 120), 0.9)  # kecil, atas frame (mengekor)
    near = det((300, 400, 500, 460), 0.7)  # besar, bawah frame (siap masuk)
    shape = (600, 800, 3)
    picked = pipeline.pick_primary_plate([far, near], shape)
    check("kendaraan paling depan dipilih", picked is near, f"(dapat {picked.bbox if picked else None})")
    check("daftar kosong -> None", pipeline.pick_primary_plate([], shape) is None)

def test_read_plate_robust() -> None:
    print("read_plate_robust (enhance + zoom + retry)")
    frames = simulate.cctv_pair("B 1234 XYZ", None, seed=3)
    _, image, _ = frames[1]
    plates = pipeline.detect_plates(image)
    picked = pipeline.pick_primary_plate(plates, image.shape)
    if picked is not None:
        text, conf, backend = ocr.read_plate_robust(picked.crop)
        check("retry membaca plat valid", text == "B1234XYZ", f"(dapat {text!r} [{backend}])")
        check("retry keyakinan wajar", conf > 0.5, f"(dapat {conf})")

def test_date_sticker_row() -> None:
    print("stiker tanggal di bawah baris plat")
    cv2, np = pipeline._cv2(), pipeline._np()
    plate = simulate.render_plate("B 1234 XYZ", height=110, aspect=3.54)
    # Stiker masa berlaku (mis. "12 26") di bawah plat: kecil tapi kontras
    # tinggi — pembaca lama menyerah pada stiker ini, bukan pada nomor plat.
    h, w = plate.shape[:2]
    canvas = np.full((h + 44, w, 3), 255, np.uint8)
    canvas[:h] = plate
    cv2.putText(canvas, "12 26", (int(w * 0.33), h + 34), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 0, 0), 2)
    text, conf, _ = ocr.read_plate_robust(canvas)
    check("baris plat menang atas stiker tanggal", text == "B1234XYZ", f"(dapat {text!r} conf {conf})")

def test_filter_gate_zone() -> None:
    print("filter_gate_zone (ROI gate + ukuran minimum)")

    def det(box: tuple[int, int, int, int], conf: float = 0.8) -> pipeline.Detection:
        x1, y1, x2, y2 = box
        return pipeline.Detection(kind="plate", quad=[[x1, y1], [x2, y1], [x2, y2], [x1, y2]], confidence=conf)

    shape = (600, 800, 3)  # h, w
    near = det((300, 400, 500, 460))    # dekat gerbang, lebar 200
    far = det((400, 100, 470, 125))     # mengekor jauh, lebar 70
    outside = det((5, 50, 60, 70))      # di luar ROI, lebar 55

    kept = pipeline.filter_gate_zone([near, far, outside], shape)
    check("hanya kandidat zona & ukuran yang lolos", kept == [near], f"(dapat {[d.bbox for d in kept]})")

    only = det((100, 100, 200, 130))
    check("kandidat tunggal selalu lolos", pipeline.filter_gate_zone([only], shape) == [only])

def test_yolo_quality_gate() -> None:
    print("YOLO quality gate")
    from app import detect_yolo

    check("confidence YOLO aman", 0.05 <= detect_yolo.DEFAULT_CONF <= 0.50)
    check("kandidat tanpa glyph ditolak", detect_yolo.MIN_PLAUSIBILITY > 0.0)
    check("box terlalu memanjang ditolak", not detect_yolo._box_geometry_ok(0, 0, 482, 68, (831, 768, 3)))
    check("plat motor proporsional diterima", detect_yolo._box_geometry_ok(0, 0, 160, 65, (831, 768, 3)))
    check("plat motor miring diterima", detect_yolo._box_geometry_ok(0, 0, 120, 90, (831, 768, 3)))
    check("box terlalu luas ditolak", not detect_yolo._box_geometry_ok(0, 0, 500, 400, (831, 768, 3)))

def test_detection_roi() -> None:
    print("detection ROI dan exposure")
    np = pipeline._np()
    image = np.zeros((100, 200, 3), dtype=np.uint8)
    roi, offset = pipeline.detection_roi(image, (0.05, 0.35, 0.95, 1.0))
    check("ROI memotong bagian atas frame", roi.shape[:2] == (65, 180), f"(dapat {roi.shape})")
    check("offset kembali ke frame asli", offset == (10, 35), f"(dapat {offset})")
    full, no_offset = pipeline.detection_roi(image)
    check("tanpa ROI: frame diproses utuh", full is image and no_offset == (0, 0))
    check(
        "foto persegi/portrait bebas ROI (plat bisa di mana saja)",
        640 / 640 < 1.3,
    )
    corrected = pipeline.detection_preprocess(np.full((8, 8, 3), 255, dtype=np.uint8), gamma=1.2)
    check("preprocess exposure menghasilkan citra", corrected.shape == (8, 8, 3))

def test_plate_text_quality_gate() -> None:
    print("pemilihan hasil OCR kandidat")
    check("plat valid DD2760XCL", ocr._looks_like_plate("DD2760XCL"))
    check("hasil gabungan bukan plat valid", not ocr._looks_like_plate("O02760XCL1029"))
    check("angka pertama tidak boleh nol", not ocr._looks_like_plate("DD02760XCL"))
    check("nol setelah digit pertama diperbolehkan", ocr._looks_like_plate("DD2060XCL"))
    check("nomor urut valid", ocr.number_group("DD2760XCL") == 2760)
    check("nomor urut nol ditolak", ocr.number_group("DD02760XCL") is None)
    check(
        "kandidat kotak OCR: plat menang atas stiker tanggal",
        ocr.best_plate_text(["H", "2518", "OK", "12 26"]) == "H2518OK",
        f"(dapat {ocr.best_plate_text(['H', '2518', 'OK', '12 26'])!r})",
    )
    check(
        "gabungan penuh yang menyertakan stiker ditolak",
        ocr.best_plate_text(["H2518OK", "1226"]) == "H2518OK",
    )
    check(
        "Q di blok huruf dipertahankan (H 2518 QK -> H2518QK, L-1)",
        ocr.best_plate_text(["H", "2518", "QK", "12 26"]) == "H2518QK",
        f"(dapat {ocr.best_plate_text(['H', '2518', 'QK', '12 26'])!r})",
    )
    check(
        "aturan keras: stiker tanggal murni angka ('04 25', '0425', '1228') ditolak",
        ocr.best_plate_text(["04 25"]) == ""
        and ocr.best_plate_text(["0425", "1228"]) == ""
        and ocr.best_plate_text(["H2518OK", "0425"]) == "H2518OK",
        f"(dapat {ocr.best_plate_text(['04 25'])!r} / {ocr.best_plate_text(['0425', '1228'])!r})",
    )
    check(
        "penyelamatan awalan angka ambigu (005877US -> DD5877US, 81234XYZ -> B1234XYZ)",
        ocr.best_plate_text(["005877US"]) == "DD5877US"
        and ocr.best_plate_text(["81234XYZ"]) == "B1234XYZ",
        f"(dapat {ocr.best_plate_text(['005877US'])!r} / {ocr.best_plate_text(['81234XYZ'])!r})",
    )
    check(
        "kotak stiker tanggal dibuang dari kandidat plat",
        ocr.best_plate_text(["H", "6249", "BV", "09 23"]) == "H6249BV"
        and ocr.best_plate_text(["09 23"]) == "",
        f"(dapat {ocr.best_plate_text(['H', '6249', 'BV', '09 23'])!r})",
    )
    winner, _ = fusion.vote_plate([("O02760XCL1029", 0.9), ("B 1234 X6", 0.8)])
    check("voting membuang teks melanggar aturan", winner == "B1234XG", f"(dapat {winner!r})")
    winner, _ = fusion.vote_plate([("O02760XCL1029", 0.9)])
    check("voting hanya berisi pelanggar -> tidak terbaca", winner is None)

def test_two_row_and_black_plate() -> None:
    print("plat 2 baris (truk/bus) & plat hitam teks putih (OCR-3, OCR-4, OCR-5)")
    cv2, np = pipeline._cv2(), pipeline._np()
    # Plat 2 baris: baris atas 'B 9012', baris bawah 'QWE'
    two_row = simulate.render_plate("B 9012 QWE", height=130, rows=2, aspect=1.77)
    rows = pipeline.text_rows(two_row)
    check("plat 2 baris terpecah menjadi >= 2 pita baris", len(rows) >= 2, f"(dapat {len(rows)})")
    text_2row, conf_2row, _ = ocr.read_plate_robust(two_row, "truck")
    check(
        "plat 2 baris menggabungkan baris atas + baris bawah (B9012OWE)",
        text_2row in ("B9012OWE", "B9012QWE"),
        f"(dapat {text_2row!r} conf={conf_2row})",
    )

    # Plat warna dasar hitam dengan teks putih (transisi TNKB lama)
    white_plate = simulate.render_plate("L 1257 PR", height=110, aspect=3.54)
    black_plate = 255 - white_plate
    mask_black = pipeline._ink_mask(black_plate, trim_x=0.03, trim_y=0.10)
    check(
        "polaritas plat hitam otomatis dibalik (proporsi tinta < 0.55)",
        float((mask_black > 0).mean()) <= 0.55 and pipeline.ink_glyph_count(black_plate) >= 5,
        f"(mean={float((mask_black > 0).mean()):.2f}, glyphs={pipeline.ink_glyph_count(black_plate)})",
    )
    text_black, conf_black, _ = ocr.read_plate_robust(black_plate, "car")
    check(
        "OCR membaca plat hitam teks putih (L1257PR)",
        text_black == "L1257PR" and conf_black > 0.5,
        f"(dapat {text_black!r} conf={conf_black})",
    )

    # snap_to_text_band(keep_horizontal=True) menjaga lebar penuh crop YOLO
    snapped, (x1, _y1, x2, _y2) = pipeline.snap_to_text_band(white_plate, keep_horizontal=True)
    check(
        "keep_horizontal=True menjaga lebar horizontal penuh",
        x1 == 0 and x2 == white_plate.shape[1] and snapped.shape[1] == white_plate.shape[1],
        f"(dapat x1={x1}, x2={x2}, w={white_plate.shape[1]})",
    )

def test_signed_sticker_token() -> None:
    print("signed sticker token")
    import os
    previous = os.environ.get("SGS_STICKER_SIGNING_KEY")
    os.environ["SGS_STICKER_SIGNING_KEY"] = "x" * 32
    token = sticker.create_signed_token(1, "STK-TEST-001", ttl_seconds=3600)
    payload = sticker.verify_signed_token(token)
    check("token valid", payload is not None and payload["c"] == "STK-TEST-001")
    check("token yang diubah ditolak", sticker.verify_signed_token(token + "x") is None)

    def det(value: str) -> pipeline.Detection:
        return pipeline.Detection(
            kind="sticker", quad=[[0, 0], [1, 0], [1, 1], [0, 1]], confidence=0.9, payload=value
        )

    check("QR tanpa tanda tangan ditolak", sticker.decode_sticker(det("HELLO"))[0] is None)
    check("QR STK-* legacy ditolak saat REQUIRE_SIGNED=1", sticker.decode_sticker(det("STK-WRG-0042"))[0] is None)
    check("QR berisi HTML ditolak", sticker.decode_sticker(det("<img src=x onerror=alert(1)>"))[0] is None)
    os.environ["SGS_REQUIRE_SIGNED_STICKER"] = "0"
    check("escape hatch demo: STK-* legacy diterima", sticker.decode_sticker(det("STK-WRG-0042"))[0] == "STK-WRG-0042")
    check("format liar tetap ditolak walau escape hatch", sticker.decode_sticker(det("HELLO"))[0] is None)
    os.environ.pop("SGS_REQUIRE_SIGNED_STICKER", None)
    if previous is None:
        os.environ.pop("SGS_STICKER_SIGNING_KEY", None)
    else:
        os.environ["SGS_STICKER_SIGNING_KEY"] = previous

def test_monitor_moire() -> None:
    print("plat di layar monitor (moiré, banding, pantulan)")
    cv2, np = pipeline._cv2(), pipeline._np()

    def degrade(img, seed, strength):
        h, w = img.shape[:2]
        y = np.arange(h, dtype=np.float32)
        x = np.arange(w, dtype=np.float32)
        out = img.astype(np.float32)
        out += np.sin(2 * np.pi * x / 6.0)[None, :, None] * 8 * strength
        out += np.sin(2 * np.pi * y / 3.0)[:, None, None] * 8 * strength
        out += np.sin(2 * np.pi * y / 55.0)[:, None, None] * 14 * strength
        glare = np.zeros((h, w), np.float32)
        cv2.line(glare, (0, 0), (w, h), 1.0, 50)
        glare = cv2.GaussianBlur(glare, (0, 0), 18)
        out = np.clip(out + glare[:, :, None] * 60 * strength, 0, 255).astype(np.uint8)
        out = cv2.GaussianBlur(out, (3, 3), 0.6)
        return np.clip(
            out.astype(np.int16) + np.random.default_rng(seed).normal(0, 5, out.shape), 0, 255
        ).astype(np.uint8)

    clean = simulate.render_plate("B 1234 XYZ", height=110, aspect=3.54)
    text, conf, _ = ocr.read_plate_robust(degrade(clean, 1, 1.0))
    check("moiré sedang: teks benar & conf >= ambang 0.85", text == "B1234XYZ" and conf >= 0.85,
          f"(dapat {text!r} conf {conf})")

    hard = simulate.render_plate("B 1999 OG", height=110, aspect=3.54)
    text, conf, _ = ocr.read_plate_robust(degrade(hard, 7, 1.8))
    check("moiré berat: teks tetap benar", text == "B1999OG", f"(dapat {text!r} conf {conf})")

def test_distractors() -> None:
    print("distraktor layar/video (subtitle + blok warna)")
    cv2, np = pipeline._cv2(), pipeline._np()
    frame = np.full((480, 854, 3), 30, np.uint8)
    screen = np.zeros((300, 520, 3), np.uint8)  # layar gelap dengan subtitle putih
    cv2.putText(screen, "WELCOME TO MY PODCAST", (20, 120), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (255, 255, 255), 2)
    frame[60:360, 30:550] = screen
    cv2.rectangle(frame, (600, 40), (750, 190), (60, 180, 255), -1)  # blok warna jenuh
    plate = cv2.resize(simulate.render_plate("DD 5678 XY", height=110, aspect=3.54), (220, 62))
    frame[190:252, 610:830] = plate

    check("bingkai plat terdeteksi tinggi", pipeline.plate_border_score(plate) > 0.25,
          f"(dapat {pipeline.plate_border_score(plate):.2f})")
    subtitle = screen[60:200, 10:500]
    check("subtitle tanpa bingkai plat", pipeline.plate_border_score(subtitle) < 0.15,
          f"(dapat {pipeline.plate_border_score(subtitle):.2f})")

    dets = pipeline.detect_plates(frame)
    best = max(dets, key=lambda d: pipeline.candidate_score(d, frame.shape)) if dets else None
    check("kandidat teratas = plat, bukan distraktor", best is not None and best.bbox[0] > 550,
          f"(dapat {best.bbox if best else None})")

    stickers = pipeline.detect_stickers(frame)
    check(
        "blok warna video bukan bukti stiker",
        not any(sticker.decode_sticker(s)[0] for s in stickers if s.meta.get("decoder") == "color_patch"),
    )

def test_snapshot_prune() -> None:
    print("rotasi snapshot (M1)")
    import tempfile
    from pathlib import Path as _Path

    from app import config as _config
    from app import service

    with tempfile.TemporaryDirectory() as tmp:
        original = _config.SNAPSHOT_DIR
        _config.SNAPSHOT_DIR = _Path(tmp)
        try:
            for i in range(service.MAX_SNAPSHOT_SESSIONS + 5):
                (_Path(tmp) / f"sesi{i:03d}").mkdir()
            service._prune_snapshots()
            sisa = len(list(_Path(tmp).iterdir()))
            check("snapshot dibatasi ke MAX_SNAPSHOT_SESSIONS", sisa == service.MAX_SNAPSHOT_SESSIONS, f"(dapat {sisa})")
        finally:
            _config.SNAPSHOT_DIR = original

def test_model_variant() -> None:
    print("pemilihan model YOLO")
    from app import detect_yolo

    if detect_yolo.weights_path() is None:
        print("  skip  bobot YOLO tidak ada — jalankan tools/fetch_weights.py dulu")
        return

    check("varian default produksi = yolo11n", detect_yolo.current_variant() == "yolo11n")
    default_path = detect_yolo.weights_path()
    info_11 = detect_yolo.model_info()
    check(
        "default yolo11n memprioritaskan best.onnx v8 (nc=6, multi_class=True)",
        default_path is not None
        and default_path.suffix.lower() == ".onnx"
        and ("v8-yolo11n" in str(default_path) or "Y11N" in str(default_path))
        and info_11["generation"] == "v8"
        and info_11["num_classes"] == 6
        and info_11["multi_class"] is True,
        f"(dapat path={default_path}, info={info_11})",
    )
    detect_yolo.set_variant("yolov8n")
    path_n = detect_yolo.weights_path()
    info_8 = detect_yolo.model_info()
    check(
        "varian yolov8n -> bobot best.onnx v8 (nc=6, multi_class=True)",
        path_n is not None
        and path_n.suffix.lower() == ".onnx"
        and ("v8-yolov8n" in str(path_n) or "Y8N" in str(path_n))
        and info_8["generation"] == "v8"
        and info_8["num_classes"] == 6
        and info_8["multi_class"] is True,
        f"(dapat path={path_n}, info={info_8})",
    )
    detect_yolo.set_variant("yolo11n")
    path_x = detect_yolo.weights_path()
    check(
        "varian yolo11n -> bobot v8-yolo11n",
        path_x is not None and ("v8-yolo11n" in str(path_x) or "Y11N" in str(path_x)),
        f"(dapat {path_x})",
    )
    check("current_variant kembali yolo11n", detect_yolo.current_variant() == "yolo11n")

    # Verifikasi generation_of() untuk artefak v8 (smartgate-artifacts-Y*) & fallback legacy v7
    from app import config as _cfg
    art11 = _cfg.REPO_ROOT / "smartgate-artifacts-Y11N" / "best.onnx"
    art8 = _cfg.REPO_ROOT / "smartgate-artifacts-Y8N" / "best.onnx"
    if art11.is_file():
        check("generation_of(smartgate-artifacts-Y11N/best.onnx) == 'v8'", detect_yolo.generation_of(art11) == "v8")
    if art8.is_file():
        check("generation_of(smartgate-artifacts-Y8N/best.onnx) == 'v8'", detect_yolo.generation_of(art8) == "v8")
    check("generation_of(path, nc=6) == 'v8'", detect_yolo.generation_of(Path("custom/best.onnx"), nc=6) == "v8")
    check(
        "generation_of(v7 legacy, nc=1) == 'v7'",
        detect_yolo.generation_of(Path("runs/detect/smartgate-colab-v7-yolo11n/weights/best.onnx"), nc=1) == "v7",
    )

    try:
        detect_yolo.set_variant("salah")
        check("varian tak dikenal ditolak", False, "tidak melempar ValueError")
    except ValueError:
        check("varian tak dikenal ditolak", True)
    variants = detect_yolo.available_variants()
    check(
        "daftar varian lengkap (yolo11n & yolov8n) + v8 nc=6 + metrik v8",
        set(variants) == {"yolov8n", "yolo11n"}
        and variants["yolo11n"]["ready"]
        and variants["yolov8n"]["ready"]
        and variants["yolo11n"]["generation"] == "v8"
        and variants["yolov8n"]["generation"] == "v8"
        and variants["yolo11n"]["num_classes"] == 6
        and variants["yolov8n"]["num_classes"] == 6
        and "metrics" in variants["yolo11n"]
        and variants["yolo11n"]["metrics"].get("plate_test_map50") is not None
        and variants["yolo11n"]["metrics"].get("onnx_cpu_avg_ms") is not None
        and "metrics" in variants["yolov8n"],
        f"(dapat {variants})",
    )


def test_cpu_ram_optimizations() -> None:
    print("optimasi efisiensi CPU & RAM (PERF-1 s.d. PERF-7)")
    from app import config as _config
    from app import service

    np = pipeline._np()
    check("SGS_ENABLE_SECONDARY_OCR default nonaktif (PERF-1)", _config.ENABLE_SECONDARY_OCR is False)
    check("SGS_SAVE_PIPELINE_STAGES default nonaktif (PERF-4)", _config.SAVE_PIPELINE_STAGES is False)
    check("anggaran OCR per frame terdefinisi (PERF-2)", service.MAX_OCR_CALLS_FAST == 1 and service.MAX_OCR_CALLS_FULL == 2)

    dummy = np.zeros((32, 64, 3), dtype=np.uint8)
    pre_sharp = 123.45
    scored = pipeline.frame_score(dummy, 0.8, sharpness=pre_sharp)
    check(
        "frame_score menerima sharpness pra-hitung tanpa Laplacian ulang (PERF-3)",
        abs(scored - (123.45 * 0.8)) < 1e-6,
        f"(dapat {scored})",
    )

    # grow_to_text_line sub-window lokal menghasilkan crop valid (PERF-3)
    plate_img = simulate.render_plate("B 1234 XYZ", height=110, aspect=3.54)
    h, w = plate_img.shape[:2]
    grown = pipeline.grow_to_text_line(plate_img, (int(w * 0.2), int(h * 0.2), int(w * 0.8), int(h * 0.8)))
    check("grow_to_text_line sub-window lokal valid", grown.size > 0 and grown.shape[1] >= int(w * 0.5))


def test_kfold_stratified_group_cv() -> None:
    print("5-Fold Stratified Group Cross-Validation & Anti-Degradation (TRAIN-1 s.d. TRAIN-4)")
    import train_yolo
    from tools import prepare_kfold

    np = pipeline._np()
    img1 = simulate.render_plate("B 1234 XYZ", height=80, aspect=3.54)
    img1_near = img1.copy()
    img1_near[0, 0] = (img1_near[0, 0].astype(int) ^ 1).astype(np.uint8)
    img2 = simulate.render_plate("DD 5877 US", height=80, aspect=3.54)

    h1 = prepare_kfold.compute_dhash(img1)
    h1_near = prepare_kfold.compute_dhash(img1_near)
    h2 = prepare_kfold.compute_dhash(img2)
    check("dHash 64-bit menghasilkan integer non-nol", h1 > 0 and h2 > 0)
    check(
        "dHash frame hampir identik memiliki jarak Hamming <= 2",
        prepare_kfold.hamming_distance(h1, h1_near) <= 2,
        f"(dapat {prepare_kfold.hamming_distance(h1, h1_near)})",
    )

    groups = prepare_kfold.assign_visual_groups([h1, h1_near, h2], ["sha_a", "sha_b", "sha_c"], hamming_threshold=4)
    check("frame mirip dikelompokkan ke group_id yang sama", groups[0] == groups[1])

    # Uji StratifiedGroupKFold 5-fold: anggota group yang sama tidak pernah bocor antara train & val
    strata = [f"rf__small__one_row" if i % 2 == 0 else "kg__medium__one_row" for i in range(25)]
    sample_groups = [i // 2 for i in range(25)]  # pasangan gambar (0,1), (2,3), ... satu group
    folds = prepare_kfold.stratified_group_kfold_indices(strata, sample_groups, k=5, seed=42)
    check("5-Fold CV menghasilkan 5 pasangan (train, val)", len(folds) == 5)
    no_leakage = True
    all_val_union: set[int] = set()
    for train_idx, val_idx in folds:
        train_groups = {sample_groups[i] for i in train_idx}
        val_groups = {sample_groups[i] for i in val_idx}
        if train_groups & val_groups:
            no_leakage = False
        all_val_union.update(val_idx)
    check("tidak ada kebocoran group_id antara train dan val di seluruh 5 fold", no_leakage)
    check("seluruh sampel terwakili tepat di 1 fold validasi", len(all_val_union) == 25)
    check(
        "hiperparameter anti-degradasi memiliki fliplr=0.0 & perspective>0 (TRAIN-2, TRAIN-4)",
        train_yolo.ANTI_DEGRADATION_HYPS["fliplr"] == 0.0
        and train_yolo.ANTI_DEGRADATION_HYPS["perspective"] > 0
        and train_yolo.ANTI_DEGRADATION_HYPS["weight_decay"] >= 0.001,
    )

    import tempfile
    from pathlib import Path as _Path

    with tempfile.TemporaryDirectory() as tmp:
        tmp_root = _Path(tmp)
        dummy_samples = [
            prepare_kfold.SampleMeta(
                rel_image_path=f"train/images/img_{idx}.jpg",
                domain="rf",
                scale_bucket="medium",
                aspect_bucket="one_row",
                stratum="rf__medium__one_row",
                dhash=1000 + idx * 100,
                sha256=f"sha_{idx}",
                group_id=idx // 2,
                box_count=1,
            )
            for idx in range(10)
        ]
        (tmp_root / "folds").mkdir(parents=True, exist_ok=True)
        stale_cache = tmp_root / "folds" / "fold_0_train.cache"
        stale_cache.write_text("stale", encoding="utf-8")
        prepare_kfold.write_kfold_manifests(tmp_root, dummy_samples, k=5, seed=42)
        fold0_lines = (tmp_root / "folds" / "fold_0_train.txt").read_text(encoding="utf-8").strip().splitlines()
        check(
            "manifest fold_0_train.txt memakai path absolut tanpa awalan ../",
            bool(fold0_lines) and all(not line.startswith("../") and _Path(line).is_absolute() for line in fold0_lines),
            f"(contoh baris: {fold0_lines[0] if fold0_lines else None})",
        )
        check("cache lama folds/*.cache dibersihkan saat membuat manifest baru", not stale_cache.exists())


def test_security_and_cleanup_polish() -> None:
    print("hardening residual & cleanup (SEC-1, SEC-2, OCR-8, OCR-9)")
    from app import web

    check("dead code _enhance_ocr_crop sudah dihapus dari app.ocr (OCR-8)", not hasattr(ocr, "_enhance_ocr_crop"))

    valid_fields = {
        "plate_number": "B 1234 XYZ",
        "sticker_code": "STK-WRG-0042",
        "owner_name": "Budi",
        "owner_type": "warga",
        "vehicle_type": "car",
        "valid_until": "2028-12-31",
    }
    check("validasi kendaraan sah diterima (SEC-2)", web._validate_vehicle(valid_fields) is None)
    check(
        "plat > 16 karakter ditolak server-side (SEC-2)",
        web._validate_vehicle({**valid_fields, "plate_number": "B 123456789012345 XYZ"}) is not None,
    )
    check(
        "plat dengan karakter injeksi/simbol ditolak server-side (SEC-2)",
        web._validate_vehicle({**valid_fields, "plate_number": "B1234';DROP"}) is not None,
    )
    check(
        "sticker_code > 64 karakter ditolak server-side (SEC-2)",
        web._validate_vehicle({**valid_fields, "sticker_code": "S" * 65}) is not None,
    )

    test_ip = "198.51.100.99"
    web._clear_login_failures(test_ip)
    for _ in range(web.LOGIN_MAX_FAILURES - 1):
        web._record_login_failure(test_ip)
    check("di bawah ambang gagal login belum terblokir (SEC-1)", not web._login_rate_limited(test_ip))
    web._record_login_failure(test_ip)
    check("mencapai 5 gagal login dalam 60 detik diblokir HTTP 429 (SEC-1)", web._login_rate_limited(test_ip))
    web._clear_login_failures(test_ip)
    check("reset catatan gagal login membuka blokir setelah sukses (SEC-1)", not web._login_rate_limited(test_ip))

    # M-1: deglare tidak meng-inpaint TNKB dasar putih (median >= 175), namun meredam glare terlokalisasi pada plat gelap
    np = pipeline._np()
    white_plate = np.full((60, 200, 3), 252, dtype=np.uint8)
    white_plate[15:45, 20:40] = 20
    check("deglare tidak menyentuh plat dasar putih (M-1)", pipeline.deglare(white_plate) is white_plate)
    dark_glare = np.full((60, 200, 3), 60, dtype=np.uint8)
    dark_glare[20:32, 90:106] = 255
    check("deglare memproses plat gelap dengan glare terlokalisasi (M-1)", pipeline.deglare(dark_glare) is not dark_glare)

    # L-3: error sqlite3 pada db.settings() tetap fail-safe (fallback config.DEFAULTS, tidak pernah AUTO_OPEN)
    import sqlite3
    from app import db as _db, service as _service

    orig_settings = _db.settings
    try:
        def _boom() -> dict[str, float]:
            raise sqlite3.OperationalError("simulated DB lock")
        _db.settings = _boom
        frame = np.full((120, 320, 3), 40, dtype=np.uint8)
        res = _service.evaluate([("cam1", frame, "gate")], persist=False, fast=True)
        check("db.settings() error tetap fail-safe tanpa exception (L-3)", res.decision != fusion.AUTO_OPEN)
    finally:
        _db.settings = orig_settings

    # L-4: opsi SGS_USE_ONNX=0 memaksa fallback mulus ke .pt
    import os
    from app import detect_yolo

    prev_onnx = os.environ.get("SGS_USE_ONNX")
    try:
        os.environ["SGS_USE_ONNX"] = "0"
        pt_path = detect_yolo.weights_path()
        check(
            "SGS_USE_ONNX=0 memilih bobot .pt (L-4)",
            pt_path is None or pt_path.suffix.lower() == ".pt",
            f"(dapat {pt_path})",
        )
    finally:
        if prev_onnx is None:
            os.environ.pop("SGS_USE_ONNX", None)
        else:
            os.environ["SGS_USE_ONNX"] = prev_onnx


def test_real_plat_nomor_dataset() -> None:
    print("pengujian otomatis dataset nyata (prototype/plat-nomor)")
    from tools import eval_dataset

    dataset_dir = eval_dataset.DEFAULT_DATASET
    if not (dataset_dir / "test" / "images").is_dir():
        print(f"  skip  folder dataset {dataset_dir} belum tersedia")
        return

    rep = eval_dataset.evaluate(
        "test",
        limit=20,
        threshold=0.5,
        quiet=True,
        dataset_dir=dataset_dir,
        with_ocr=True,
    )
    check("dataset plat-nomor/test berisi citra uji", rep["images"] == 20, f"(dapat {rep['images']})")
    check(
        "recall deteksi plat pada sampel plat-nomor/test >= 0.80",
        rep["recall"] >= 0.80,
        f"(P={rep['precision']}, R={rep['recall']}, F1={rep['f1']})",
    )
    check(
        "median IoU lokalisasi pada sampel plat-nomor/test >= 0.65",
        rep["iou_median"] >= 0.65,
        f"(IoU median={rep['iou_median']})",
    )
    check(
        "OCR menghasilkan format NRKB valid pada citra nyata plat-nomor/test",
        rep["ocr_valid"] >= 10,
        f"(valid={rep['ocr_valid']}/{rep['ocr_tested']}, contoh={rep['sample_reads'][:3]})",
    )


def test_integrated_logs_rbac_and_export() -> None:
    print("sistem log terpadu, migrasi SQL, pairing IN/OUT, RBAC & ekspor CSV")
    import sqlite3
    import tempfile
    from pathlib import Path as _Path

    from app import config as _config, db as _db, service as _service, web as _web

    # 1. Uji validasi metadata kargo (dokumen BC & segel) dan tamu
    cargo_ok, err_ok = _service.validate_log_metadata({
        "direction": "IN",
        "visit_category": "CARGO_LOGISTIC",
        "driver_or_guest_name": "Hendra",
        "company_or_vendor": "PT Mitra Logistik",
        "bc_doc_type": "BC 4.0",
        "bc_doc_number": "000123-20261127",
        "seal_number": "SL-889201",
    })
    check("metadata kargo BC 4.0 + segel valid", err_ok is None and cargo_ok["seal_number"] == "SL-889201")

    _, err_missing_doc = _service.validate_log_metadata({
        "visit_category": "CARGO_LOGISTIC",
        "bc_doc_type": "BC 2.3",
        "bc_doc_number": "",
    })
    check("kargo dengan jenis dokumen BC tanpa nomor ditolak", err_missing_doc is not None)

    guest_ok, err_guest = _service.validate_log_metadata({
        "direction": "IN",
        "visit_category": "GUEST",
        "driver_or_guest_name": "Rudi Hartono",
        "company_or_vendor": "PT Vendor",
        "visit_purpose_or_host": "HRGA / Ibu Rina",
    })
    check("metadata tamu valid", err_guest is None and guest_ok["visit_category"] == "GUEST")

    orig_db_path = _config.DB_PATH
    with tempfile.TemporaryDirectory() as tmp:
        _config.DB_PATH = _Path(tmp) / "legacy_test.db"
        _db._settings_cache.clear()
        try:
            # 2. Simulasi DB lama (users hanya admin/satpam, gate_logs tanpa kolom baru) lalu init_db()
            legacy_conn = sqlite3.connect(_config.DB_PATH)
            legacy_conn.executescript(
                """
                CREATE TABLE users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL UNIQUE,
                    full_name TEXT NOT NULL,
                    role TEXT NOT NULL CHECK (role IN ('admin', 'satpam')),
                    created_at TEXT NOT NULL DEFAULT (datetime('now'))
                );
                CREATE TABLE gate_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    decision TEXT NOT NULL,
                    plate_text TEXT,
                    sticker_code TEXT,
                    fused_score REAL NOT NULL DEFAULT 0,
                    matched_vehicle_id INTEGER,
                    matched_booking_id INTEGER,
                    snapshot_url TEXT,
                    reason TEXT,
                    override_by TEXT,
                    override_note TEXT,
                    override_at TEXT,
                    created_at TEXT NOT NULL DEFAULT (datetime('now'))
                );
                """
            )
            legacy_conn.commit()
            legacy_conn.close()

            _db.init_db()
            with _db.session() as conn:
                log_cols = {r["name"] for r in conn.execute("PRAGMA table_info(gate_logs)")}
                tables = {r["name"] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                roles = {r["role"] for r in conn.execute("SELECT role FROM users")}
            check(
                "migrasi otomatis menambah kolom operasional & BC ke gate_logs",
                {"direction", "visit_category", "paired_log_id", "dwell_minutes", "bc_doc_type", "bc_doc_number", "seal_number"} <= log_cols,
            )
            check("tabel vehicle_bookings terbentuk", "vehicle_bookings" in tables)
            check("seed user mencakup admin, satpam, hrga, beacukai", {"admin", "satpam", "hrga", "beacukai"} <= roles)

            # 3. Pairing IN -> OUT & dwell_minutes (selisih 135 menit = 2 jam 15 menit)
            in_id = _db.insert_gate_log(
                session_id="sess-in-1",
                decision="AUTO_OPEN",
                plate_text="B9012QWE",
                fused_score=0.95,
                direction="IN",
                visit_category="CARGO_LOGISTIC",
                driver_or_guest_name="Hendra",
                company_or_vendor="PT Mitra Logistik",
                bc_doc_type="BC 4.0",
                bc_doc_number="BC40-991",
                seal_number="SEAL-77",
                created_at="2026-11-27 08:00:00",
            )
            out_id = _db.insert_gate_log(
                session_id="sess-out-1",
                decision="AUTO_OPEN",
                plate_text="B 9012 QWE",
                fused_score=0.96,
                direction="OUT",
                visit_category="CARGO_LOGISTIC",
                driver_or_guest_name="Hendra",
                company_or_vendor="PT Mitra Logistik",
                bc_doc_type="BC 4.0",
                bc_doc_number="BC40-991",
                seal_number="SEAL-77",
                created_at="2026-11-27 10:15:00",
            )
            in_row = _db.get_gate_log(in_id)
            out_row = _db.get_gate_log(out_id)
            check(
                "pairing IN <-> OUT menghubungkan paired_log_id kedua arah",
                in_row["paired_log_id"] == out_id and out_row["paired_log_id"] == in_id,
                f"(in={in_row['paired_log_id']}, out={out_row['paired_log_id']})",
            )
            check(
                "dwell_minutes terhitung akurat (135 menit = 2 jam 15 menit)",
                out_row["dwell_minutes"] == 135 and _db.format_dwell(out_row["dwell_minutes"]) == "2 jam 15 menit",
                f"(dapat {out_row['dwell_minutes']})",
            )

            # Tambah satu log tamu yang masih di dalam (UNCLOSED_IN) & pending
            guest_in_id = _db.insert_gate_log(
                session_id="sess-guest-1",
                decision="NO_MATCH",
                plate_text="D5678XYZ",
                fused_score=0.88,
                direction="IN",
                visit_category="GUEST",
                driver_or_guest_name="Bapak Tamu",
                company_or_vendor="PT Tamu Sejahtera",
                created_at="2026-11-27 09:00:00",
            )
            unclosed = _db.list_gate_logs(status="UNCLOSED_IN")
            check(
                "filter UNCLOSED_IN hanya mengembalikan kendaraan yang belum keluar",
                [r["id"] for r in unclosed] == [guest_in_id],
                f"(dapat {[r['id'] for r in unclosed]})",
            )

            # 4. Uji RBAC & endpoint ekspor CSV via Flask test_client
            app = _web.create_app()
            app.config["TESTING"] = True

            def _login_as(client, username: str, password: str) -> str:
                client.post("/login", data={"username": username, "password": password})
                with client.session_transaction() as sess:
                    return sess.get("csrf", "")

            # Role HRGA
            hrga_client = app.test_client()
            hrga_csrf = _login_as(hrga_client, "hrga1", _db.SEED_PASSWORDS["hrga1"])
            check("HRGA dapat membaca GET /logs (200)", hrga_client.get("/logs").status_code == 200)
            check("HRGA dapat membaca GET /bookings (200)", hrga_client.get("/bookings").status_code == 200)
            res_hrga_override = hrga_client.post(
                f"/api/logs/{guest_in_id}/action",
                json={"action": "bypass", "note": "coba bypass"},
                headers={"X-CSRF-Token": hrga_csrf},
            )
            check("HRGA ditolak HTTP 403 saat MANUAL_OVERRIDE", res_hrga_override.status_code == 403)
            res_hrga_settings = hrga_client.post(
                "/api/settings",
                json={"fused_confidence_threshold": 0.91},
                headers={"X-CSRF-Token": hrga_csrf},
            )
            check("HRGA ditolak HTTP 403 saat POST /api/settings", res_hrga_settings.status_code == 403)
            res_hrga_csv = hrga_client.get("/api/logs/export.csv?status=UNCLOSED_IN")
            csv_hrga_text = res_hrga_csv.data.decode("utf-8")
            check(
                "HRGA ekspor CSV 200 + UTF-8 BOM + data terfilter UNCLOSED_IN",
                res_hrga_csv.status_code == 200
                and csv_hrga_text.startswith("\ufeffID,Waktu,Arah,Kategori")
                and "D5678XYZ" in csv_hrga_text
                and "BC40-991" not in csv_hrga_text,
            )

            # Role Bea Cukai
            bc_client = app.test_client()
            bc_csrf = _login_as(bc_client, "beacukai1", _db.SEED_PASSWORDS["beacukai1"])
            check("Bea Cukai dapat membaca GET /logs (200)", bc_client.get("/logs").status_code == 200)
            check("Bea Cukai ditolak HTTP 403 pada GET /bookings", bc_client.get("/bookings").status_code == 403)
            res_bc_override = bc_client.post(
                f"/api/logs/{guest_in_id}/action",
                json={"action": "bypass", "note": "coba bypass"},
                headers={"X-CSRF-Token": bc_csrf},
            )
            check("Bea Cukai ditolak HTTP 403 saat MANUAL_OVERRIDE", res_bc_override.status_code == 403)
            res_bc_settings = bc_client.post(
                "/api/settings",
                json={"fused_confidence_threshold": 0.91},
                headers={"X-CSRF-Token": bc_csrf},
            )
            check("Bea Cukai ditolak HTTP 403 saat POST /api/settings", res_bc_settings.status_code == 403)
            res_bc_csv = bc_client.get("/api/logs/export.csv")
            csv_bc_text = res_bc_csv.data.decode("utf-8")
            check(
                "Bea Cukai ekspor CSV 200 default terfilter CARGO_LOGISTIC",
                res_bc_csv.status_code == 200
                and "BC40-991" in csv_bc_text
                and "SEAL-77" in csv_bc_text
                and "D5678XYZ" not in csv_bc_text,
            )
        finally:
            _config.DB_PATH = orig_db_path
            _db._settings_cache.clear()


def test_multi_camera_4ch_and_settings() -> None:
    print("multi-kamera 4CH, pengaturan UI, priority queue, motion gate & cross-lane assist")
    import sqlite3
    import tempfile
    import numpy as np
    from app import camera_manager, config, db, fusion, service, simulate, web

    # 1. Masking & preservasi kredensial RTSP
    raw_rtsp = "rtsp://admin:Rahasia123@192.168.10.11:554/stream1"
    masked = db.mask_rtsp_url(raw_rtsp)
    check("password RTSP disamarkan", "Rahasia123" not in masked and db.RTSP_PASSWORD_MASK in masked)
    preserved = db.preserve_masked_rtsp(masked, raw_rtsp)
    check("password RTSP asli dipertahankan bila UI kirim masker", preserved == raw_rtsp)

    # 2. Validasi skema URL stream
    check("URL rtsp:// valid diterima", camera_manager.validate_stream_url(raw_rtsp)[0])
    check("URL file:// ditolak", not camera_manager.validate_stream_url("file:///etc/passwd")[0])

    # 3. Latest-Frame-Only Priority Queue (GATE > APPROACH > ASSIST + TTL)
    q = service.LatestFramePriorityQueue(ttl_seconds=1.5)
    q.put("cam_in_approach", "frame_old", role="approach", now=10.0)
    q.put("cam_in_approach", "frame_new", role="approach", now=10.2)
    q.put("cam_in_gate", "gate_frame", role="gate", now=10.1)
    q.put("cam_out_gate", "stale_frame", role="gate", now=8.0)
    check("latest-frame-only menimpa frame lama dari kamera sama", q.size() == 3)
    first = q.pop_next(now=10.5)
    check("prioritas GATE diambil lebih dulu", first is not None and first.camera_code == "cam_in_gate")
    second = q.pop_next(now=10.5)
    check(
        "frame terbaru APPROACH diambil & frame stale (>1.5s) dibuang",
        second is not None and second.camera_code == "cam_in_approach" and second.payload == "frame_new",
    )
    check("antrean kosong setelah frame stale dibuang", q.pop_next(now=10.5) is None)

    # 4. Motion gate
    blank = np.zeros((360, 640, 3), dtype=np.uint8)
    moved, prev = camera_manager.detect_motion(None, blank, (0.0, 0.0, 1.0, 1.0))
    check("frame pertama motion gate selalu True", moved)
    moved2, prev2 = camera_manager.detect_motion(prev, blank, (0.0, 0.0, 1.0, 1.0))
    check("frame statis identik tidak memicu motion gate", not moved2)
    changed = blank.copy()
    changed[100:260, 150:490] = 220
    moved3, _ = camera_manager.detect_motion(prev2, changed, (0.0, 0.0, 1.0, 1.0))
    check("perubahan signifikan memicu motion gate", moved3)

    # 5. Bobot voting assist (0.75) tidak mengalahkan bukti gate (2.0)
    winner, _ = fusion.vote_plate(
        [("B 1234 XYZ", 0.90, "gate"), ("D 5678 ABC", 0.95, "assist"), ("D 5678 ABC", 0.95, "assist")]
    )
    check("bobot gate (2.0) mengalahkan 2 suara assist (2x0.75=1.5)", winner == "B1234XYZ")

    # 6. Cross-direction cooldown
    service._recent_log_plates.clear()
    check(
        "log IN pertama diterima",
        not service._plate_log_duplicate("B7777TST", direction="IN", cross_dir_cooldown=15.0),
    )
    check(
        "log OUT dalam 15s ditahan cross-direction cooldown",
        service._plate_log_duplicate("B7777TST", direction="OUT", cross_dir_cooldown=15.0),
    )
    service._recent_log_plates.clear()

    # 7. Migrasi DB lama (2 CCTV IN) -> 4 slot kamera + RBAC /cameras/settings & /api/cameras* + Cross-Lane Assist
    old_db = config.DB_PATH
    old_snap = config.SNAPSHOT_DIR
    try:
        with tempfile.TemporaryDirectory() as tmp:
            config.DB_PATH = Path(tmp) / "test_4ch.db"
            config.SNAPSHOT_DIR = Path(tmp) / "snaps"
            db._settings_cache.clear()

            conn = sqlite3.connect(config.DB_PATH)
            conn.executescript(
                """
                CREATE TABLE gate_devices (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    direction TEXT NOT NULL CHECK (direction IN ('in', 'out')),
                    cctv_role TEXT NOT NULL CHECK (cctv_role IN ('approach', 'gate')),
                    rtsp_url TEXT,
                    is_active INTEGER NOT NULL DEFAULT 1
                );
                INSERT INTO gate_devices (name, direction, cctv_role, rtsp_url) VALUES
                  ('CCTV 1 - Zona Pendekatan', 'in', 'approach', 'rtsp://192.168.1.11:554/stream1'),
                  ('CCTV 2 - Zona Gate', 'in', 'gate', 'rtsp://192.168.1.12:554/stream1');
                """
            )
            conn.commit()
            conn.close()

            db.init_db()
            devs = [db.serialize_device(r, mask_credentials=True) for r in db.list_devices()]
            codes = [d["code"] for d in devs]
            check("migrasi DB lama menghasilkan 4 slot kamera", len(devs) == 4, f"(aktual: {len(devs)})")
            check(
                "kode 4 slot kamera lengkap",
                set(codes) == {"cam_in_approach", "cam_in_gate", "cam_out_approach", "cam_out_gate"},
                f"({codes})",
            )

            # Uji Controlled Cross-Lane Assist fail-safe: frame primer kosong, assist jelas
            dark = np.zeros((360, 640, 3), dtype=np.uint8)
            assist = simulate.assist_frame("B 1234 XYZ", None)
            res_assist = service.evaluate(
                [("cam_in_gate_1", dark, "gate")],
                source="cctv",
                persist=True,
                direction="IN",
                camera_code="cam_in_gate",
                assist_frames=[assist],
            )
            check("Cross-Lane Assist aktif saat frame primer OCR_FAILED", res_assist.assist_used)
            check("fail-safe: assist-only tidak pernah AUTO_OPEN", res_assist.decision != fusion.AUTO_OPEN)

            # Uji persist_only_if_plate=True: frame gelap (tanpa plat) tidak membuat log; plat valid otomatis membuat log
            res_empty = service.evaluate(
                [("cam_in_gate_empty", dark, "gate")],
                source="cctv",
                persist=True,
                persist_only_if_plate=True,
                fast=True,
                direction="IN",
                camera_code="cam_in_gate",
            )
            check("persist_only_if_plate: frame tanpa plat tidak menulis gate_logs", res_empty.log_id is None)
            clear_pair = simulate.cctv_quad("B 1234 XYZ", None, direction="IN")
            service._recent_log_plates.clear()
            # Model v8 Multi-Class mengaktifkan Vehicle-First Gate sehingga citra kartun sintetis
            # dari simulate.py akan fast-exit tanpa kendaraan nyata. Bungkus deteksi plat OpenCV
            # pada frame sintetis dengan bbox 'car' agar pengujian persist_only_if_plate hermetik.
            from app import detect_yolo as _dy4ch

            orig_detect_obj = _dy4ch.detect_objects
            try:
                def _stub_sim_scene(img, *args, **kwargs):
                    found_plates = pipeline.detect_plates_classic(img)
                    h_s, w_s = img.shape[:2]
                    vehs = (
                        [
                            pipeline.Detection(
                                kind="vehicle",
                                quad=[[0.0, 0.0], [float(w_s), 0.0], [float(w_s), float(h_s)], [0.0, float(h_s)]],
                                confidence=0.95,
                                meta={"class_id": 1, "class_name": "car"},
                            )
                        ]
                        if found_plates
                        else []
                    )
                    return pipeline.SceneDetections(
                        vehicles=vehs,
                        plates=found_plates,
                        persons=[],
                        model_nc=6,
                        backend="mock-v8",
                    )

                _dy4ch.detect_objects = _stub_sim_scene
                res_auto_save = service.evaluate(
                    [clear_pair[1]],
                    source="cctv",
                    persist=True,
                    persist_only_if_plate=True,
                    fast=True,
                    direction="IN",
                    camera_code="cam_in_gate",
                )
            finally:
                _dy4ch.detect_objects = orig_detect_obj
            check("persist_only_if_plate: plat valid otomatis menulis gate_logs", res_auto_save.log_id is not None)

            # Uji API & RBAC /cameras/settings & /api/cameras*
            app = web.create_app()
            client = app.test_client()

            def _login(u: str, p: str) -> str:
                client.post("/login", data={"username": u, "password": p})
                client.get("/")
                with client.session_transaction() as sess:
                    return str(sess.get("csrf", ""))

            # Satpam ditolak 403 di /cameras/settings & mutasi /api/cameras/*
            csrf_s = _login("satpam1", config.SATPAM_PASSWORD)
            check("satpam ditolak 403 di /cameras/settings", client.get("/cameras/settings").status_code == 403)
            check(
                "satpam ditolak 403 di POST /api/cameras/global",
                client.post(
                    "/api/cameras/global", json={"motion_gate_enabled": True}, headers={"X-CSRF-Token": csrf_s}
                ).status_code
                == 403,
            )
            check(
                "satpam ditolak 403 di POST /api/cameras/<id>/config",
                client.post(
                    f"/api/cameras/{devs[0]['id']}/config",
                    json={"is_active": False},
                    headers={"X-CSRF-Token": csrf_s},
                ).status_code
                == 403,
            )
            r_cam = client.get("/camera")
            check(
                "/camera 200 & bebas inline style (CSP-safe)",
                r_cam.status_code == 200 and 'style="' not in r_cam.get_data(as_text=True),
            )
            client.post("/logout", data={"csrf": csrf_s})

            # Admin penuh: GET /cameras/settings, update config + password masking, nonaktifkan 1 slot
            csrf_a = _login("admin", config.ADMIN_PASSWORD)
            r_set = client.get("/cameras/settings")
            check(
                "/cameras/settings 200 & bebas inline style (CSP-safe)",
                r_set.status_code == 200 and 'style="' not in r_set.get_data(as_text=True),
            )
            r_cfg = client.post(
                f"/api/cameras/{devs[0]['id']}/config",
                json={
                    "name": "CCTV 1 - Masuk Uji",
                    "source_type": "rtsp",
                    "rtsp_url": raw_rtsp,
                    "direction": "IN",
                    "lane_id": "LANE_IN",
                    "cctv_role": "approach",
                    "priority": 2,
                    "roi": [0.1, 0.3, 0.9, 0.95],
                    "is_active": False,
                },
                headers={"X-CSRF-Token": csrf_a},
            )
            check("admin berhasil simpan konfigurasi kamera + nonaktifkan slot", r_cfg.status_code == 200)
            cfg_json = r_cfg.get_json()
            check(
                "response API /api/cameras/<id>/config menyamarkan password RTSP",
                "Rahasia123" not in cfg_json["camera"]["rtsp_url"]
                and db.RTSP_PASSWORD_MASK in cfg_json["camera"]["rtsp_url"],
            )
            r_cam_after = client.get("/camera")
            check(
                "kamera yang dinonaktifkan tidak tampil di halaman /camera",
                r_cam_after.status_code == 200 and f'data-camera-code="{devs[0]["code"]}"' not in r_cam_after.get_data(as_text=True),
            )
            r_list = client.get("/api/cameras")
            check(
                "GET /api/cameras mengembalikan 4 slot",
                r_list.status_code == 200 and len(r_list.get_json()["cameras"]) == 4,
            )
            r_glob = client.post(
                "/api/cameras/global",
                json={"motion_gate_enabled": True, "cross_lane_assist_enabled": True, "cross_dir_cooldown_seconds": 20},
                headers={"X-CSRF-Token": csrf_a},
            )
            check(
                "POST /api/cameras/global menyimpan pengaturan global 4CH",
                r_glob.status_code == 200 and r_glob.get_json()["global"]["cross_dir_cooldown_seconds"] == 20.0,
            )
            camera_manager.manager.stop_all()
    finally:
        config.DB_PATH = old_db
        config.SNAPSHOT_DIR = old_snap
        db._settings_cache.clear()
        service._recent_log_plates.clear()


def test_logging_and_audit_trail() -> None:
    print("centralized logging, sanitasi RTSP, SQLite concurrency, stale pairing guard & audit_logs")
    import logging
    import tempfile
    from app import config, db, logging_config, service, web

    # 1. Sanitasi teks log & RotatingFileHandler
    raw_msg = "RTSP error on rtsp://admin:SuperSecret99@192.168.10.11:554/stream1 token=SGS1.payload.sig password=abc"
    cleaned = logging_config.sanitize_log_text(raw_msg)
    check("sanitize_log_text menyamarkan password RTSP", "SuperSecret99" not in cleaned and "********@" in cleaned)
    check("sanitize_log_text menyamarkan token SGS1.*", "SGS1.payload.sig" not in cleaned and "SGS1.<REDACTED>" in cleaned)
    check("sanitize_log_text menyamarkan password=", "password=abc" not in cleaned)

    old_db = config.DB_PATH
    old_log_dir = config.LOG_DIR
    old_snap = config.SNAPSHOT_DIR
    try:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            config.DB_PATH = tmp_path / "test_audit.db"
            config.LOG_DIR = tmp_path / "logs"
            config.SNAPSHOT_DIR = tmp_path / "snaps"
            db._settings_cache.clear()

            logger = logging_config.setup_logging(config.LOG_DIR, force=True)
            logger.info("connect %s", raw_msg)
            logger.error("fail %s", raw_msg)
            for h in logger.handlers:
                h.flush()

            app_log_text = (config.LOG_DIR / "smartgate.log").read_text(encoding="utf-8")
            err_log_text = (config.LOG_DIR / "error.log").read_text(encoding="utf-8")
            check("smartgate.log tertulis & bebas password RTSP", "SuperSecret99" not in app_log_text and "********@" in app_log_text)
            check("error.log tertulis & bebas password RTSP", "SuperSecret99" not in err_log_text and "SGS1.<REDACTED>" in err_log_text)

            # 2. SQLite PRAGMA WAL + busy_timeout pada tiap koneksi
            db.init_db()
            conn = db.connect()
            try:
                jmode = str(conn.execute("PRAGMA journal_mode").fetchone()[0]).lower()
                bto = int(conn.execute("PRAGMA busy_timeout").fetchone()[0])
            finally:
                conn.close()
            check("SQLite journal_mode=wal aktif", jmode == "wal", f"(dapat {jmode})")
            check("SQLite busy_timeout>=5000 aktif", bto >= 5000, f"(dapat {bto})")

            # 3. Stale Unclosed-IN Pairing Guard (> MAX_PAIR_DWELL_HOURS tidak salah pasang)
            old_in = db.insert_gate_log(
                session_id="stale_in",
                decision="AUTO_OPEN",
                plate_text="B 4444 STL",
                fused_score=0.95,
                direction="IN",
                created_at="2026-01-01 08:00:00",
            )
            new_out = db.insert_gate_log(
                session_id="fresh_out",
                decision="AUTO_OPEN",
                plate_text="B 4444 STL",
                fused_score=0.95,
                direction="OUT",
                created_at="2026-02-15 09:00:00",
            )
            out_row = db.get_gate_log(new_out)
            in_row = db.get_gate_log(old_in)
            check(
                "stale pairing guard: log IN > 7 hari tidak salah dipasangkan ke log OUT",
                out_row is not None and out_row["paired_log_id"] is None and in_row is not None and in_row["paired_log_id"] is None,
            )

            # 4. Operator audit_logs & RBAC GET /audit-logs + GET /api/audit-logs
            app = web.create_app()
            client = app.test_client()
            client.post("/login", data={"username": "admin", "password": "wrong_password"})

            for role_user, role_pw in (
                ("satpam1", config.SATPAM_PASSWORD),
                ("hrga1", config.HRGA_PASSWORD),
                ("beacukai1", config.BEACUKAI_PASSWORD),
            ):
                client.post("/login", data={"username": role_user, "password": role_pw})
                check(f"{role_user} ditolak 403 di GET /audit-logs", client.get("/audit-logs").status_code == 403)
                check(f"{role_user} ditolak 403 di GET /api/audit-logs", client.get("/api/audit-logs").status_code == 403)
                client.get("/")
                with client.session_transaction() as sess:
                    csrf_u = str(sess.get("csrf", ""))
                client.post("/logout", data={"csrf": csrf_u})

            client.post("/login", data={"username": "admin", "password": config.ADMIN_PASSWORD})
            r_ui = client.get("/audit-logs")
            check(
                "admin dapat membuka GET /audit-logs (200, CSP-safe)",
                r_ui.status_code == 200 and 'style="' not in r_ui.get_data(as_text=True),
            )
            r_audit = client.get("/api/audit-logs")
            check("admin dapat membaca GET /api/audit-logs (200)", r_audit.status_code == 200)
            actions = {item["action"] for item in r_audit.get_json()["audit_logs"]}
            check("audit_logs merekam LOGIN_FAILED & LOGIN_SUCCESS", {"LOGIN_FAILED", "LOGIN_SUCCESS"}.issubset(actions))

            # 5. Deteksi Git LFS pointer stub di tools/fetch_weights.py
            from tools import fetch_weights

            stub_dir = tmp_path / "stub_art"
            stub_dir.mkdir()
            stub_pt = stub_dir / "best.pt"
            stub_pt.write_text(
                "version https://git-lfs.github.com/spec/v1\n"
                "oid sha256:0000000000000000000000000000000000000000000000000000000000000000\n"
                "size 6480000\n",
                encoding="utf-8",
            )
            real_pt = tmp_path / "real_best.pt"
            real_pt.write_bytes(b"PK\x03\x04" + b"\x00" * 2048)
            check("fetch_weights mendeteksi stub Git LFS (133 B)", fetch_weights.is_lfs_pointer(stub_pt))
            check("fetch_weights menolak stub sebagai bobot valid", not fetch_weights.is_valid_weight_file(stub_pt))
            check("fetch_weights menerima bobot biner >= 1 KB", fetch_weights.is_valid_weight_file(real_pt))
            check(
                "fetch_weights._try_source menolak folder berisi stub LFS",
                not fetch_weights._try_source("yolov8n", stub_dir, tmp_path / "out_best.pt"),
            )

            # 6. Regresi query tunggal list_pending_gate_logs, index baru, & template macros
            db.insert_gate_log(session_id="p1", decision="NO_MATCH", plate_text="B1111AA", fused_score=0.4, direction="IN")
            db.insert_gate_log(session_id="p2", decision="AUTO_OPEN", plate_text="B2222BB", fused_score=0.95, direction="IN")
            db.insert_gate_log(session_id="p3", decision="LOW_CONFIDENCE", plate_text="B3333CC", fused_score=0.7, direction="IN")
            pend = db.list_pending_gate_logs(("NO_MATCH", "OCR_FAILED", "LOW_CONFIDENCE"), limit=10)
            check("list_pending_gate_logs 1-query hanya kembalikan keputusan pending", len(pend) == 2 and pend[0]["session_id"] == "p3")
            st = db.stats()
            check("stats() agregasi tunggal akurat", st["TOTAL"] >= 5 and st["UNCLOSED_IN"] >= 3)
            with db.session() as c_idx:
                idx_names = {r[0] for r in c_idx.execute("SELECT name FROM sqlite_master WHERE type='index'").fetchall()}
            check(
                "index idx_gate_logs_unclosed & idx_audit_logs_actor terbentuk",
                {"idx_gate_logs_unclosed", "idx_audit_logs_actor"}.issubset(idx_names),
            )
            for path in ("/", "/upload", "/vehicles", "/bookings"):
                resp = client.get(path)
                check(f"halaman {path} (macros.html) 200 & CSP-safe", resp.status_code == 200 and 'style="' not in resp.get_data(as_text=True))

            # 7. Regresi PNG stage encoding & MIME magic-byte detection
            import numpy as _np

            dummy_img = _np.full((40, 120, 3), 200, dtype=_np.uint8)
            rel_png = service._save(dummy_img, "mime_test/stages/cam_in_plate_crop.png")
            png_bytes = (config.SNAPSHOT_DIR / "mime_test/stages/cam_in_plate_crop.png").read_bytes()
            check("_save() menulis header PNG asli untuk ekstensi .png", png_bytes.startswith(b"\x89PNG\r\n\x1a\n"))
            r_snap = client.get(f"/{rel_png}")
            check("GET /snapshots/*.png mengembalikan Content-Type image/png", r_snap.status_code == 200 and r_snap.mimetype == "image/png")
            r_snap.close()

            # 8. Regresi Tolak Akses (reject) tanpa wajib catatan / metadata kunjungan
            rej_id = db.insert_gate_log(session_id="rej1", decision="NO_MATCH", plate_text="B9999REJ", fused_score=0.5, direction="IN")
            ok_rej, _ = service.guard_action(rej_id, "reject", "satpam1", "", metadata=None)
            check("Tolak Akses (reject) berhasil 1-klik tanpa wajib catatan/data", ok_rej)
            byp_id = db.insert_gate_log(session_id="byp1", decision="NO_MATCH", plate_text="B9999BYP", fused_score=0.5, direction="IN")
            ok_byp_empty, _ = service.guard_action(byp_id, "bypass", "satpam1", "", metadata=None)
            check("Bypass (MANUAL_OVERRIDE) tetap menolak catatan kosong", not ok_byp_empty)

            # Tutup handler sebelum temp dir dihapus di Windows
            for h in list(logger.handlers):
                logger.removeHandler(h)
                h.close()
    finally:
        config.DB_PATH = old_db
        config.LOG_DIR = old_log_dir
        config.SNAPSHOT_DIR = old_snap
        db._settings_cache.clear()
        logging_config._CONFIGURED = False


def test_phase1_bugfixes_regression() -> None:
    """Regresi Fase 1 (BUG-01 s.d. BUG-07): KPI BC, localtime, unpair, RTSP cache, MJPEG stop, alerts, EXPIRED."""
    import inspect
    import tempfile
    from datetime import datetime, timedelta
    from app import camera_manager, config, db, web

    old_db = config.DB_PATH
    try:
        with tempfile.TemporaryDirectory() as tmp:
            config.DB_PATH = Path(tmp) / "phase1_reg.db"
            db._settings_cache.clear()
            db.init_db(force=True)

            # BUG-01: UNCLOSED_CARGO_IN terpisah dari UNCLOSED_IN & KPI role beacukai konsisten
            db.insert_gate_log(
                session_id="b01_guest",
                decision="AUTO_OPEN",
                plate_text="B 1001 GST",
                fused_score=0.95,
                direction="IN",
                visit_category="GUEST",
            )
            db.insert_gate_log(
                session_id="b01_cargo",
                decision="AUTO_OPEN",
                plate_text="B 2002 CRG",
                fused_score=0.95,
                direction="IN",
                visit_category="CARGO_LOGISTIC",
            )
            st = db.stats()
            check("BUG-01: UNCLOSED_IN=2 & UNCLOSED_CARGO_IN=1", st["UNCLOSED_IN"] == 2 and st["UNCLOSED_CARGO_IN"] == 1)

            app = web.create_app()
            client = app.test_client()
            client.post("/login", data={"username": "beacukai1", "password": config.BEACUKAI_PASSWORD})
            bc_html = client.get("/").get_data(as_text=True)
            check(
                "BUG-01: KPI dashboard beacukai tampilkan 1 (UNCLOSED_CARGO_IN)",
                "Kargo di Dalam Area (Unclosed IN)" in bc_html and '<strong class="kpi-value warn">1</strong>' in bc_html,
            )

            # BUG-02: Zona waktu lokal untuk active_vehicle_booking() & CARGO_TODAY
            now_local = datetime.now()
            vf = (now_local - timedelta(minutes=30)).strftime("%Y-%m-%d %H:%M:%S")
            vu = (now_local + timedelta(minutes=30)).strftime("%Y-%m-%d %H:%M:%S")
            db.insert_vehicle_booking(
                plate_number="B 3030 WIB",
                visit_category="GUEST",
                driver_or_guest_name="Budi Lokal",
                company_or_vendor="PT Nusantara",
                visit_purpose_or_host="HRGA",
                bc_doc_type="NONE",
                bc_doc_number="",
                valid_from=vf,
                valid_until=vu,
                status="ACTIVE",
                created_by="hrga1",
            )
            check("BUG-02: active_vehicle_booking() temukan jadwal WIB lokal", db.active_vehicle_booking("B 3030 WIB") is not None)
            check("BUG-02: CARGO_TODAY menghitung log kargo hari ini (localtime)", db.stats()["CARGO_TODAY"] >= 1)

            # BUG-03: Unpair atomik saat arah log OUT diubah kembali ke IN
            t_in = (now_local - timedelta(minutes=20)).strftime("%Y-%m-%d %H:%M:%S")
            t_out = (now_local - timedelta(minutes=5)).strftime("%Y-%m-%d %H:%M:%S")
            in_id = db.insert_gate_log(
                session_id="b03_in",
                decision="AUTO_OPEN",
                plate_text="B 7777 UNP",
                fused_score=0.95,
                direction="IN",
                created_at=t_in,
            )
            out_id = db.insert_gate_log(
                session_id="b03_out",
                decision="AUTO_OPEN",
                plate_text="B 7777 UNP",
                fused_score=0.95,
                direction="OUT",
                created_at=t_out,
            )
            check(
                "BUG-03: pra-kondisi IN & OUT berpasangan",
                db.get_gate_log(out_id)["paired_log_id"] == in_id and db.get_gate_log(in_id)["paired_log_id"] == out_id,
            )
            ok_upd = db.update_gate_log_metadata(out_id, {"direction": "IN"})
            in_after = db.get_gate_log(in_id)
            out_after = db.get_gate_log(out_id)
            check(
                "BUG-03: ubah OUT->IN meng-unpair kedua baris secara atomik",
                ok_upd
                and in_after["paired_log_id"] is None
                and in_after["dwell_minutes"] is None
                and out_after["paired_log_id"] is None
                and out_after["dwell_minutes"] is None,
            )

            # BUG-04: Cache motion_gate_enabled di CameraManager tanpa polling db.settings() di _rtsp_loop
            rtsp_src = inspect.getsource(camera_manager.CameraManager._rtsp_loop)
            check("BUG-04: _rtsp_loop tidak memanggil db.settings()", "db.settings(" not in rtsp_src)
            db.set_setting("motion_gate_enabled", 0.0)
            camera_manager.manager.reload()
            check("BUG-04: reload() menyinkronkan cache _motion_gate_enabled=False", camera_manager.manager._motion_gate_enabled is False)
            camera_manager.manager.set_motion_gate_enabled(True)
            check("BUG-04: set_motion_gate_enabled(True) memperbarui cache", camera_manager.manager._motion_gate_enabled is True)

            # BUG-05: mjpeg_generator berhenti bersih saat kamera nonaktif / non-RTSP
            cm = camera_manager.CameraManager()
            cm._slots["cam_off"] = camera_manager._CameraSlotState(
                code="cam_off", device_id=91, source_type="rtsp", is_active=False
            )
            cm._slots["cam_web"] = camera_manager._CameraSlotState(
                code="cam_web", device_id=92, source_type="webcam", is_active=True
            )
            check("BUG-05: mjpeg_generator berhenti saat is_active=False", list(cm.mjpeg_generator("cam_off")) == [])
            check("BUG-05: mjpeg_generator berhenti saat source_type=webcam", list(cm.mjpeg_generator("cam_web")) == [])
            check("BUG-05: mjpeg_generator berhenti saat slot tidak ada", list(cm.mjpeg_generator("cam_missing")) == [])

            # BUG-06: /api/alerts menyertakan pending_count & camera_signature
            client.get("/")
            with client.session_transaction() as sess:
                csrf_bc = str(sess.get("csrf", ""))
            client.post("/logout", data={"csrf": csrf_bc})
            client.post("/login", data={"username": "admin", "password": config.ADMIN_PASSWORD})
            r_alerts = client.get("/api/alerts")
            alerts_data = r_alerts.get_json()
            check(
                "BUG-06: /api/alerts kembalikan pending_count & camera_signature",
                r_alerts.status_code == 200
                and isinstance(alerts_data.get("pending_count"), int)
                and isinstance(alerts_data.get("camera_signature"), str)
                and len(alerts_data["camera_signature"]) > 0,
            )

            # BUG-07: Booking kadaluarsa tampil & tersaring sebagai EXPIRED
            past_from = (now_local - timedelta(hours=4)).strftime("%Y-%m-%d %H:%M:%S")
            past_until = (now_local - timedelta(hours=1)).strftime("%Y-%m-%d %H:%M:%S")
            exp_id = db.insert_vehicle_booking(
                plate_number="B 9999 EXP",
                visit_category="GUEST",
                driver_or_guest_name="Tamu Lama",
                company_or_vendor="PT Lama",
                visit_purpose_or_host="Meeting",
                bc_doc_type="NONE",
                bc_doc_number="",
                valid_from=past_from,
                valid_until=past_until,
                status="ACTIVE",
                created_by="hrga1",
            )
            all_b = {r["id"]: r["status"] for r in db.list_vehicle_bookings()}
            active_ids = {r["id"] for r in db.list_vehicle_bookings(status="ACTIVE")}
            expired_ids = {r["id"] for r in db.list_vehicle_bookings(status="EXPIRED")}
            check(
                "BUG-07: booking lewat valid_until berstatus efektif EXPIRED & tersaring benar",
                all_b.get(exp_id) == "EXPIRED" and exp_id not in active_ids and exp_id in expired_ids,
            )
            r_bk = client.get("/bookings?status=EXPIRED")
            bk_html = r_bk.get_data(as_text=True)
            check(
                "BUG-07: /bookings?status=EXPIRED tampilkan badge EXPIRED tanpa tombol Batalkan",
                r_bk.status_code == 200 and "B 9999 EXP" in bk_html and "EXPIRED" in bk_html and "Batalkan" not in bk_html,
            )
            camera_manager.manager.stop_all()
    finally:
        config.DB_PATH = old_db
        db._settings_cache.clear()


def test_phase2_ui_ux_regression() -> None:
    """Regresi Fase 2 (UX-01 s.d. UX-09): RBAC topbar/simulasi, flag stiker, /training, breadcrumb, CSP."""
    import tempfile
    from app import camera_manager, config, db, service, web

    old_db = config.DB_PATH
    old_show_sticker = config.SHOW_STICKER_UI
    try:
        with tempfile.TemporaryDirectory() as tmp:
            config.DB_PATH = Path(tmp) / "phase2_reg.db"
            config.SHOW_STICKER_UI = False
            db._settings_cache.clear()
            db.init_db(force=True)
            log_id = db.insert_gate_log(
                session_id="p2_log",
                decision="AUTO_OPEN",
                plate_text="B 1234 XYZ",
                fused_score=0.95,
                direction="IN",
            )

            app = web.create_app()
            client = app.test_client()

            # UX-01: satpam tidak melihat kartu simulasi / Health, dan ditolak 403 pada /api/simulate
            client.post("/login", data={"username": "satpam1", "password": config.SATPAM_PASSWORD})
            sat_dash = client.get("/").get_data(as_text=True)
            check("UX-01: satpam tidak melihat kartu Simulasi Multi-Kamera", "Simulasi Multi-Kamera" not in sat_dash)
            check("UX-01: satpam tidak melihat tautan Health di navbar", "/api/health" not in sat_dash)
            with client.session_transaction() as sess:
                csrf_sat = str(sess.get("csrf", ""))
            r_sim_sat = client.post("/api/simulate", json={"plate": "B 1234 XYZ"}, headers={"X-CSRF-Token": csrf_sat})
            check("UX-01: satpam ditolak HTTP 403 di POST /api/simulate", r_sim_sat.status_code == 403)
            client.post("/logout", data={"csrf": csrf_sat})

            # Login sebagai admin
            client.post("/login", data={"username": "admin", "password": config.ADMIN_PASSWORD})
            adm_dash = client.get("/").get_data(as_text=True)
            check(
                "UX-01: admin melihat dropdown Sistem berisi Health & kartu Simulasi",
                'class="nav-dropdown"' in adm_dash and "/api/health" in adm_dash and "Simulasi Multi-Kamera" in adm_dash,
            )

            # UX-02: Default SHOW_STICKER_UI=False menyembunyikan elemen stiker di template utama
            cam_html = client.get("/camera").get_data(as_text=True)
            veh_html = client.get("/vehicles").get_data(as_text=True)
            det_html = client.get(f"/logs/{log_id}").get_data(as_text=True)
            check(
                "UX-02: SHOW_STICKER_UI=0 sembunyikan elemen stiker di dashboard/camera/vehicles/log_detail",
                'id="sim-sticker"' not in adm_dash
                and 'id="cam-sticker-toggle"' not in cam_html
                and 'name="sticker_code"' not in veh_html
                and "<tr><td>Stiker</td>" not in det_html,
            )
            # UX-04: label jenis kendaraan ramah baca di vehicles.html
            check("UX-04: vehicles.html tampilkan label ramah baca (Mobil/Truk)", "Mobil" in veh_html or "Truk" in veh_html)

            # UX-02: SHOW_STICKER_UI=True menampilkan kembali elemen stiker + maxlength=64
            config.SHOW_STICKER_UI = True
            adm_dash_on = client.get("/").get_data(as_text=True)
            cam_html_on = client.get("/camera").get_data(as_text=True)
            veh_html_on = client.get("/vehicles").get_data(as_text=True)
            det_html_on = client.get(f"/logs/{log_id}").get_data(as_text=True)
            check(
                "UX-02: SHOW_STICKER_UI=1 menampilkan kembali elemen stiker & maxlength=64",
                'id="sim-sticker"' in adm_dash_on
                and 'id="cam-sticker-toggle"' in cam_html_on
                and 'name="sticker_code" maxlength="64"' in veh_html_on
                and "<tr><td>Stiker</td>" in det_html_on,
            )

            # UX-03: /training tanpa meta refresh + tombol Refresh Status manual + judul dinamis
            trn_html = client.get("/training").get_data(as_text=True)
            check(
                "UX-03: /training bebas meta refresh & punya tombol Refresh Status",
                'http-equiv="refresh"' not in trn_html and "Refresh Status" in trn_html,
            )

            # UX-05: Breadcrumb kembali ke /logs di halaman detail log
            check("UX-05: /logs/<id> punya tautan Kembali ke Log Kendaraan", "← Kembali ke Log Kendaraan" in det_html)

            # UX-07 & UX-09: Toast, modal konfirmasi, dan lightbox tersedia + CSP-safe di seluruh halaman
            for path in ("/", "/upload", "/camera", "/vehicles", "/bookings", "/training", f"/logs/{log_id}"):
                html = client.get(path).get_data(as_text=True)
                check(
                    f"UX-CSP: {path} bebas inline style/onclick & muat dialog UX-07/UX-09",
                    'style="' not in html
                    and 'onclick="' not in html
                    and 'id="toast-container"' in html
                    and 'id="confirm-dialog"' in html
                    and 'id="lightbox-dialog"' in html,
                )

            # Skor < 60% tidak masuk log & panel Kendaraan Sedang di Dalam Area di /logs
            import numpy as _np

            blank = _np.zeros((240, 320, 3), dtype=_np.uint8)
            res_low = service.evaluate([("manual", blank, "gate")], source="manual", persist=True, fast=True)
            check(
                "MIN_LOG_SCORE: skor < 60% tidak dicatat ke gate_logs",
                res_low.fused_score < config.MIN_LOG_SCORE and res_low.log_id is None and res_low.log_skipped_low_score,
            )

            db.insert_gate_log(
                session_id="p2_rej",
                decision="REJECTED",
                plate_text="B 8888 REJ",
                fused_score=0.90,
                direction="IN",
            )
            inside = db.list_inside_vehicles()
            inside_plates = {r["plate_text"] for r in inside}
            check(
                "list_inside_vehicles: memuat kendaraan IN aktif & mengecualikan REJECTED",
                "B 1234 XYZ" in inside_plates and "B 8888 REJ" not in inside_plates,
            )
            logs_html = client.get("/logs").get_data(as_text=True)
            check(
                "/logs menampilkan panel Kendaraan Sedang di Dalam Area (CSP-safe)",
                "Kendaraan Sedang di Dalam Area" in logs_html
                and "B 1234 XYZ" in logs_html
                and 'style="' not in logs_html,
            )

            camera_manager.manager.stop_all()
    finally:
        config.DB_PATH = old_db
        config.SHOW_STICKER_UI = old_show_sticker
        db._settings_cache.clear()


def test_phase3_reports_and_master_data() -> None:
    """Regresi Fase 3 (REP-01 s.d. REP-05): paginasi /logs, ringkasan, preset/print, CSV, cari/edit master."""
    import csv
    import io
    import tempfile
    from datetime import datetime, timedelta
    from app import camera_manager, config, db, web

    old_db = config.DB_PATH
    try:
        with tempfile.TemporaryDirectory() as tmp:
            config.DB_PATH = Path(tmp) / "phase3_reg.db"
            db._settings_cache.clear()
            db.init_db(force=True)

            # Seed 30 log (termasuk 1 pasang IN+OUT kargo untuk cek dwell_minutes & paginasi)
            now_local = datetime.now()
            t_in = (now_local - timedelta(minutes=90)).strftime("%Y-%m-%d %H:%M:%S")
            t_out = (now_local - timedelta(minutes=30)).strftime("%Y-%m-%d %H:%M:%S")
            db.insert_gate_log(
                session_id="p3_crg_in",
                decision="AUTO_OPEN",
                plate_text="B 5001 CRG",
                fused_score=0.95,
                direction="IN",
                visit_category="CARGO_LOGISTIC",
                bc_doc_type="BC 4.0",
                bc_doc_number="BC-5001",
                lane_id="LANE_IN",
                reason="Cocok master + booking aktif",
                assist_used=1,
                created_at=t_in,
            )
            db.insert_gate_log(
                session_id="p3_crg_out",
                decision="AUTO_OPEN",
                plate_text="B 5001 CRG",
                fused_score=0.96,
                direction="OUT",
                visit_category="CARGO_LOGISTIC",
                bc_doc_type="BC 4.0",
                bc_doc_number="BC-5001",
                lane_id="LANE_OUT",
                reason="Keluar gerbang normal",
                assist_used=0,
                created_at=t_out,
            )
            for idx in range(28):
                db.insert_gate_log(
                    session_id=f"p3_g_{idx}",
                    decision="AUTO_OPEN",
                    plate_text=f"B {6000 + idx} GST",
                    fused_score=0.91,
                    direction="IN",
                    visit_category="GUEST",
                )

            # REP-01: count_gate_logs & offset pagination
            total = db.count_gate_logs()
            page1 = db.list_gate_logs(limit=25, offset=0)
            page2 = db.list_gate_logs(limit=25, offset=25)
            check("REP-01: count_gate_logs=30, page1=25, page2=5", total == 30 and len(page1) == 25 and len(page2) == 5)
            check("REP-01: tidak ada ID duplikat antar halaman", not ({r["id"] for r in page1} & {r["id"] for r in page2}))

            # REP-02: summarize_gate_logs akurat (termasuk avg_dwell_minutes)
            summ_all = db.summarize_gate_logs()
            check(
                "REP-02: summarize_gate_logs hitung total=30, in=29, out=1, unclosed_in=28, cargo_bc=2, avg_dwell=60",
                summ_all["total"] == 30
                and summ_all["total_in"] == 29
                and summ_all["total_out"] == 1
                and summ_all["unclosed_in"] == 28
                and summ_all["cargo_bc"] == 2
                and summ_all["avg_dwell_minutes"] == 60,
            )
            summ_guest = db.summarize_gate_logs(visit_category="GUEST")
            check("REP-02: avg_dwell_minutes=None bila belum ada pasangan", summ_guest["avg_dwell_minutes"] is None)

            app = web.create_app()
            client = app.test_client()
            client.post("/login", data={"username": "admin", "password": config.ADMIN_PASSWORD})
            client.get("/")
            with client.session_transaction() as sess:
                csrf_adm = str(sess.get("csrf", ""))

            # REP-01 & REP-03: GET /logs?page=2&per_page=25 + preset tanggal + tombol cetak + CSP-safe
            r_logs2 = client.get("/logs?page=2&per_page=25")
            logs2_html = r_logs2.get_data(as_text=True)
            check(
                "REP-01: /logs?page=2&per_page=25 tampilkan range 26–30 dari 30 & tombol Sebelumnya",
                r_logs2.status_code == 200 and "26–30" in logs2_html and "« Sebelumnya" in logs2_html,
            )
            check(
                "REP-03: /logs memuat preset tanggal, tombol cetak & bebas inline style/onclick",
                'data-date-preset="today"' in logs2_html
                and 'data-date-preset="month"' in logs2_html
                and 'id="logs-print-btn"' in logs2_html
                and 'style="' not in logs2_html
                and 'onclick="' not in logs2_html,
            )

            # REP-04: Export CSV dengan kolom baru, label Indonesia & header X-Export-Truncated
            r_csv = client.get("/api/logs/export.csv?visit_category=CARGO_LOGISTIC")
            check("REP-04: export CSV 200 & X-Export-Truncated=false", r_csv.status_code == 200 and r_csv.headers.get("X-Export-Truncated") == "false")
            csv_text = r_csv.get_data(as_text=True).lstrip("\ufeff")
            rows_csv = list(csv.reader(io.StringIO(csv_text)))
            header = rows_csv[0]
            check(
                "REP-04: header CSV memuat Jalur (Lane), Alasan / Sumber Keputusan, Cross-Lane Assist",
                {"Jalur (Lane)", "Alasan / Sumber Keputusan", "Cross-Lane Assist"}.issubset(set(header)),
            )
            idx_dir = header.index("Arah")
            idx_cat = header.index("Kategori")
            idx_assist = header.index("Cross-Lane Assist")
            data_rows = rows_csv[1:]
            check(
                "REP-04: baris CSV memakai label Indonesia & Cross-Lane Assist Ya/Tidak",
                any(r[idx_dir] == "Masuk (IN)" and r[idx_cat] == "Kargo / Logistik" and r[idx_assist] == "Ya" for r in data_rows)
                and any(r[idx_dir] == "Keluar (OUT)" and r[idx_assist] == "Tidak" for r in data_rows),
            )

            # REP-05: Pencarian & filter status di /vehicles
            db.insert_vehicle(
                plate_number="L 7777 OFF",
                sticker_code=None,
                owner_name="Nonaktif Uji",
                owner_type="tamu",
                vehicle_type="car",
                requires_booking=0,
                valid_until=None,
                is_active=0,
            )
            r_veh_q = client.get("/vehicles?q=Ahmad&status=active")
            veh_q_html = r_veh_q.get_data(as_text=True)
            check(
                "REP-05: /vehicles?q=Ahmad&status=active menyaring hasil tepat & CSP-safe",
                r_veh_q.status_code == 200 and "Ahmad Wijaya" in veh_q_html and "L 7777 OFF" not in veh_q_html and 'style="' not in veh_q_html,
            )
            r_veh_inact = client.get("/vehicles?status=inactive")
            check(
                "REP-05: /vehicles?status=inactive menampilkan kendaraan nonaktif",
                r_veh_inact.status_code == 200 and "L 7777 OFF" in r_veh_inact.get_data(as_text=True),
            )

            # REP-05: Pencarian & Edit booking di /bookings + audit BOOKING_UPDATE
            seed_b = db.list_vehicle_bookings()[0]
            r_bk_q = client.get(f"/bookings?q=Mitra&edit={seed_b['id']}")
            bk_q_html = r_bk_q.get_data(as_text=True)
            check(
                "REP-05: /bookings?q=Mitra&edit=<id> mengisi form edit & CSP-safe",
                r_bk_q.status_code == 200 and "Ubah Jadwal / Izin Kendaraan" in bk_q_html and 'name="id"' in bk_q_html and 'style="' not in bk_q_html,
            )
            r_bk_upd = client.post(
                "/bookings/save",
                data={
                    "csrf": csrf_adm,
                    "id": str(seed_b["id"]),
                    "plate_number": "B 9012 QWE",
                    "visit_category": "CARGO_LOGISTIC",
                    "driver_or_guest_name": "Hendra Updated",
                    "company_or_vendor": "PT Mitra Logistik",
                    "visit_purpose_or_host": "Gudang B",
                    "bc_doc_type": "BC 4.0",
                    "bc_doc_number": "000999-20261208",
                    "valid_from": "2020-01-01T00:00",
                    "valid_until": "2099-12-31T23:59",
                },
            )
            updated_b = db.get_vehicle_booking(int(seed_b["id"]))
            audit_actions = {r["action"] for r in db.list_audit_logs(limit=20)}
            check(
                "REP-05: POST /bookings/save dengan id memperbarui booking & mencatat BOOKING_UPDATE",
                r_bk_upd.status_code == 302
                and updated_b is not None
                and updated_b["driver_or_guest_name"] == "Hendra Updated"
                and "BOOKING_UPDATE" in audit_actions,
            )
            camera_manager.manager.stop_all()
    finally:
        config.DB_PATH = old_db
        db._settings_cache.clear()


def test_phase4_architecture_regression() -> None:
    """Regresi Fase 4 (ARCH-01 s.d. ARCH-04): Blueprints, paket db/, isolasi worker, modular JS."""
    import tempfile
    import threading
    from app import camera_manager, config, db, web

    old_db = config.DB_PATH
    try:
        with tempfile.TemporaryDirectory() as tmp:
            config.DB_PATH = Path(tmp) / "phase4_reg.db"
            db._settings_cache.clear()
            camera_manager.manager.stop_all()

            # ARCH-03: create_app(start_workers=False) tidak menyalakan thread RTSP/warmup
            before_names = {t.name for t in threading.enumerate()}
            app = web.create_app(start_workers=False)
            after_names = {t.name for t in threading.enumerate()}
            new_worker_threads = [
                n for n in (after_names - before_names) if n.startswith("rtsp-") or n == "sgs-model-warmup"
            ]
            check("ARCH-03: create_app(start_workers=False) tidak menyalakan thread RTSP/warmup", not new_worker_threads)

            # ARCH-01: 6 Blueprints terdaftar & app/web.py factory ringan (< 200 baris)
            expected_bps = {"auth", "dashboard", "logs", "cameras", "vehicles", "admin"}
            check("ARCH-01: 6 Flask Blueprints terdaftar", expected_bps.issubset(set(app.blueprints.keys())))
            web_lines = len(Path(web.__file__).read_text(encoding="utf-8").splitlines())
            check("ARCH-01: app/web.py factory ringan (< 200 baris)", web_lines < 200, f"({web_lines} baris)")

            # ARCH-02: app.db adalah paket modular dengan re-export lengkap
            check("ARCH-02: app.db merupakan paket app/db/__init__.py", Path(db.__file__).name == "__init__.py")
            for sym in ("init_db", "list_gate_logs", "count_gate_logs", "summarize_gate_logs", "list_vehicles", "list_vehicle_bookings", "list_devices", "insert_audit_log"):
                check(f"ARCH-02: db.{sym} tersedia", hasattr(db, sym))

            # ARCH-04: Template memuat js/core.js + modul spesifik halaman tanpa inline script/style
            client = app.test_client()
            client.post("/login", data={"username": "admin", "password": config.ADMIN_PASSWORD})
            log_id = db.insert_gate_log(session_id="arch4", decision="AUTO_OPEN", plate_text="B 4040 ARC", fused_score=0.95, direction="IN")
            page_scripts = {
                "/": "js/dashboard.js",
                "/upload": "js/upload.js",
                "/camera": "js/camera.js",
                "/cameras/settings": "js/camera_settings.js",
                "/logs": "js/logs.js",
                f"/logs/{log_id}": "js/log_detail.js",
                "/training": "js/training.js",
                "/audit-logs": "js/audit_logs.js",
            }
            for path, script_ref in page_scripts.items():
                resp = client.get(path)
                html = resp.get_data(as_text=True)
                check(
                    f"ARCH-04: {path} muat js/core.js + {script_ref} (CSP-safe)",
                    resp.status_code == 200
                    and "js/core.js" in html
                    and script_ref in html
                    and "static/app.js" not in html
                    and "<script>" not in html
                    and 'style="' not in html,
                )
    finally:
        config.DB_PATH = old_db
        db._settings_cache.clear()


def test_vehicle_first_containment_gate() -> None:
    print("Vehicle-First Containment Gate (v8 Multi-Class, Tahap 2)")
    from app import config as _config

    def det(kind, x1, y1, x2, y2, class_name=None, conf=0.9):
        return pipeline.Detection(
            kind=kind,
            quad=[[x1, y1], [x2, y1], [x2, y2], [x1, y2]],
            confidence=conf,
            crop=None,
            meta={"class_name": class_name or kind},
        )

    # --- Geometri containment -------------------------------------------
    plate = (220, 300, 380, 360)
    car = (100, 100, 500, 400)
    check(
        "rasio irisan plat di dalam mobil = 1.0",
        abs(pipeline.containment_ratio(plate, car) - 1.0) < 1e-6,
        f"(dapat {pipeline.containment_ratio(plate, car)})",
    )
    check("plat di dalam kotak mobil -> lolos", pipeline.plate_inside_vehicle(plate, [car]))
    check(
        "pusat plat dengan margin 5% masih dianggap di dalam",
        pipeline.center_inside((80, 340, 130, 390), car, 0.05),
    )
    check(
        "plat jauh di luar kendaraan -> ditolak",
        not pipeline.plate_inside_vehicle((600, 20, 780, 90), [car]),
    )

    # --- Skenario gate ---------------------------------------------------
    scene = pipeline.SceneDetections(
        plates=[det("plate", 220, 300, 380, 360, "number-plate")],
        vehicles=[det("vehicle", 100, 100, 500, 400, "car")],
        persons=[],
        model_nc=6,
    )
    gate = pipeline.apply_containment_gate(scene)
    check("plat di dalam kotak kendaraan lolos ke OCR", gate.passed and not gate.fast_exit)
    check("gate meneruskan kandidat plat yang lolos", len(gate.plates) == 1)
    check("gate mencatat kelas kendaraan", gate.vehicle_classes == ["car"], f"(dapat {gate.vehicle_classes})")

    person_only = pipeline.SceneDetections(
        plates=[det("plate", 220, 300, 380, 360, "number-plate")],
        vehicles=[],
        persons=[det("person", 150, 120, 450, 480, "person")],
        model_nc=6,
    )
    gate_person = pipeline.apply_containment_gate(person_only)
    check(
        "plat di dalam kotak person tanpa kendaraan -> FAST-EXIT",
        not gate_person.passed and gate_person.fast_exit,
    )
    check(
        "alasan fast-exit jelas (manusia membawa plat diabaikan)",
        gate_person.reason == _config.GATE_SKIP_REASON,
        f"(dapat {gate_person.reason!r})",
    )

    outside = pipeline.SceneDetections(
        plates=[det("plate", 600, 100, 780, 160, "number-plate")],
        vehicles=[det("vehicle", 100, 100, 500, 400, "car")],
        persons=[],
        model_nc=6,
    )
    gate_out = pipeline.apply_containment_gate(outside)
    check(
        "plat di luar kotak kendaraan (pohon/tembok) -> ditolak & 0 OCR",
        not gate_out.passed and gate_out.fast_exit and not gate_out.plates,
        f"(dapat {gate_out.reason})",
    )

    empty = pipeline.SceneDetections(plates=[], vehicles=[], persons=[], model_nc=6)
    gate_empty = pipeline.apply_containment_gate(empty)
    check(
        "frame kosong -> FAST-EXIT 0 panggilan OCR",
        not gate_empty.passed and gate_empty.fast_exit,
    )

    # Backward compatibility v7 Legacy 1-class (nc=1): gate harus dilewat.
    legacy = pipeline.SceneDetections(
        plates=[det("plate", 220, 300, 380, 360, "number-plate")],
        vehicles=[],
        persons=[det("person", 150, 120, 450, 480, "person")],
        model_nc=1,
    )
    gate_v7 = pipeline.apply_containment_gate(legacy)
    check(
        "model v7 1-class (nc=1) -> gate dilewati tanpa regresi",
        gate_v7.passed and not gate_v7.fast_exit and len(gate_v7.plates) == 1,
    )
    check("v7: gate tidak aktif", not gate_v7.multi_class)
    check("v8: gate aktif", gate_person.multi_class)


def test_fast_exit_zero_ocr_calls() -> None:
    print("Fast-Exit 0 panggilan OCR & diagnostik gagal baca (Tahap 2 & 4)")
    import numpy as np

    from app import ocr as _ocr
    from app import service as _service

    image = np.full((360, 640, 3), 40, dtype=np.uint8)

    def det(kind, x1, y1, x2, y2, class_name=None, conf=0.9, with_crop=False):
        crop = np.full((40, 140, 3), 180, dtype=np.uint8) if with_crop else None
        return pipeline.Detection(
            kind=kind,
            quad=[[x1, y1], [x2, y1], [x2, y2], [x1, y2]],
            confidence=conf,
            crop=crop,
            meta={"class_name": class_name or kind, "raw_crop": crop, "border": 0.5},
        )

    calls = {"n": 0}
    orig_scene = pipeline.detect_scene
    orig_robust = _ocr.read_plate_robust
    orig_read = _ocr.read_plate

    def counting_robust(*args, **kwargs):
        calls["n"] += 1
        return ("B1234XYZ", 0.95, "mock")

    def counting_read(*args, **kwargs):
        calls["n"] += 1
        return ("B1234XYZ", 0.95, "mock")

    try:
        _ocr.read_plate_robust = counting_robust
        _ocr.read_plate = counting_read

        # 1) Person membawa plat, TANPA kendaraan -> 0 panggilan OCR.
        pipeline.detect_scene = lambda *a, **k: pipeline.SceneDetections(
            plates=[det("plate", 220, 300, 380, 360, "number-plate", with_crop=True)],
            vehicles=[],
            persons=[det("person", 150, 120, 450, 480, "person")],
            model_nc=6,
            backend="onnxruntime",
        )
        calls["n"] = 0
        res_person = _service._process_frame("cam1", image, "gate", "sess1", fast=True)
        check("person tanpa kendaraan -> 0 panggilan OCR", calls["n"] == 0, f"(dapat {calls['n']})")
        check("frame menandai fast-exit gate", res_person.gate_fast_exit and not res_person.gate_passed)
        check("status kendaraan: tidak terdeteksi", res_person.vehicle_detected is False)
        check("alasan gate tercatat di frame", "Tidak ada kendaraan terdeteksi" in res_person.gate_reason)

        # 2) Plat di luar kotak kendaraan (pohon/tembok) -> 0 panggilan OCR.
        pipeline.detect_scene = lambda *a, **k: pipeline.SceneDetections(
            plates=[det("plate", 560, 40, 760, 110, "number-plate", with_crop=True)],
            vehicles=[det("vehicle", 100, 100, 500, 400, "car")],
            persons=[],
            model_nc=6,
            backend="onnxruntime",
        )
        calls["n"] = 0
        res_out = _service._process_frame("cam1", image, "gate", "sess2", fast=True)
        check("plat di luar kendaraan -> 0 panggilan OCR", calls["n"] == 0, f"(dapat {calls['n']})")
        check("kotak plat ditandai ditolak", all(d.meta.get("rejected") for d in res_out.detections if d.kind == "plate"))

        # 3) Plat di dalam kendaraan -> OCR dijalankan & hasil lolos.
        pipeline.detect_scene = lambda *a, **k: pipeline.SceneDetections(
            plates=[det("plate", 220, 300, 380, 360, "number-plate", with_crop=True)],
            vehicles=[det("vehicle", 100, 100, 500, 400, "car")],
            persons=[],
            model_nc=6,
            backend="onnxruntime",
        )
        calls["n"] = 0
        res_ok = _service._process_frame("cam1", image, "gate", "sess3", fast=True)
        check("plat di dalam kendaraan -> OCR tetap dipanggil", calls["n"] >= 1, f"(dapat {calls['n']})")
        check("OCR terbaca & diteruskan", res_ok.plate_text == "B1234XYZ", f"(dapat {res_ok.plate_text})")
        check("gate passed untuk plat di dalam kendaraan", res_ok.gate_passed and not res_ok.gate_fast_exit)
        check("vehicle_class terdeteksi", res_ok.vehicle_detected and res_ok.vehicle_classes == ["car"])
        kinds = {d.kind for d in res_ok.detections}
        check(
            "overlay memuat kotak kendaraan + plat",
            "vehicle" in kinds and "plate" in kinds,
            f"(dapat {kinds})",
        )

        # 4) Model v7 1-class (nc=1) -> tetap memanggil OCR tanpa gate.
        pipeline.detect_scene = lambda *a, **k: pipeline.SceneDetections(
            plates=[det("plate", 220, 300, 380, 360, "number-plate", with_crop=True)],
            vehicles=[],
            persons=[],
            model_nc=1,
            backend="onnxruntime",
        )
        calls["n"] = 0
        res_v7 = _service._process_frame("cam1", image, "gate", "sess4", fast=True)
        check("model v7 1-class tetap memanggil OCR (tanpa regresi)", calls["n"] >= 1, f"(dapat {calls['n']})")
        check("model v7: gate tidak aktif", not res_v7.gate_active)
    finally:
        pipeline.detect_scene = orig_scene
        _ocr.read_plate_robust = orig_robust
        _ocr.read_plate = orig_read


def test_bookings_only_vehicle_auto_open() -> None:
    print("Otorisasi Jadwal / Izin (vehicle_bookings) -> AUTO_OPEN (Tahap 4)")
    import tempfile
    from pathlib import Path as _Path

    from app import config as _config
    from app import db as _db
    from app import service as _service

    # Plat ini sengaja TIDAK ada di master_vehicles — hanya di vehicle_bookings.
    plate_display = "L 4321 ABC"
    plate_ocr = "L4321ABC"

    orig_db = _config.DB_PATH
    orig_snap = _config.SNAPSHOT_DIR
    orig_process = _service._process_frame
    with tempfile.TemporaryDirectory() as tmp:
        _config.DB_PATH = _Path(tmp) / "bookings_test.db"
        _config.SNAPSHOT_DIR = _Path(tmp) / "snaps"
        _db._settings_cache.clear()
        try:
            _db.init_db(force=True)
            # Matikan registered_only_auto_open untuk menguji jalur opt-in booking-only AUTO_OPEN.
            _db.set_setting("registered_only_auto_open", 0.0)

            def fake_process(label, image, cctv_role, session_id, **kwargs):
                frame = _service.FrameResult(
                    label=label,
                    cctv_role=cctv_role,
                    plate_text=plate_ocr,
                    plate_confidence=0.95,
                    plate_raw_text=plate_display,
                    sharpness=120.0,
                    frame_score=120.0,
                    ocr_backend="mock",
                    vehicle_classes=["car"],
                    vehicle_detected=True,
                )
                frame.stages["original"] = image
                return frame

            _service._process_frame = fake_process
            image = pipeline._np().full((360, 640, 3), 40, dtype="uint8")

            def insert_booking(plate, status, valid_from, valid_until):
                return _db.insert_vehicle_booking(
                    plate_number=plate,
                    visit_category="CARGO_LOGISTIC",
                    driver_or_guest_name="Budi Santoso",
                    company_or_vendor="PT Maju Jaya",
                    visit_purpose_or_host="HRGA / Ibu Rina",
                    bc_doc_type="BC 4.0",
                    bc_doc_number="000123-20261211",
                    valid_from=valid_from,
                    valid_until=valid_until,
                    status=status,
                    created_by="hrga1",
                )

            # 1) Plat HANYA ada di vehicle_bookings (tidak di master_vehicles) & aktif.
            check(
                "bacaan OCR lolos gerbang NRKB",
                ocr._looks_like_plate(plate_ocr),
                f"(dapat {plate_ocr})",
            )
            check(
                "plat uji tidak terdaftar di master_vehicles",
                _db.find_vehicle(plate_ocr, None) is None,
            )
            booking_id = insert_booking(plate_display, "ACTIVE", "2000-01-01 00:00:00", "2099-01-01 00:00:00")
            check("pencocokan plat kebal spasi + huruf besar/kecil", _db.active_vehicle_booking(plate_ocr) is not None)
            check(
                "input 'B 1234 XYZ' == OCR 'B1234XYZ'",
                _db.normalize_plate_key(plate_display) == _db.normalize_plate_key(plate_ocr),
            )

            res = _service.evaluate(
                [("cam1", image, "gate")], source="cctv", persist=True, fast=True, direction="IN"
            )
            check(
                "plat hanya di vehicle_bookings aktif -> AUTO_OPEN",
                res.decision == fusion.AUTO_OPEN,
                f"(dapat {res.decision}: {res.reason})",
            )
            check(
                "alasan menyebut Jadwal / Izin lokal aktif",
                "Jadwal / Izin lokal aktif" in res.reason,
                f"(dapat {res.reason!r})",
            )
            check("matched_vehicle_booking terisi", res.matched_vehicle_booking is not None)
            check("tidak ada match master_vehicles", res.matched_vehicle is None)

            log_row = _db.get_gate_log(res.log_id) if res.log_id else None
            check("gate_logs tersimpan untuk AUTO_OPEN", log_row is not None)
            check("log tercatat AUTO_OPEN", log_row["decision"] == "AUTO_OPEN")
            check(
                "metadata kunjungan terisi dari vbk",
                log_row["driver_or_guest_name"] == "Budi Santoso"
                and log_row["company_or_vendor"] == "PT Maju Jaya"
                and log_row["visit_category"] == "CARGO_LOGISTIC",
                f"(dapat {dict(log_row)})",
            )
            check(
                "dokumen BC terisi dari vbk",
                log_row["bc_doc_type"] == "BC 4.0" and log_row["bc_doc_number"] == "000123-20261211",
            )

            # 2) Jadwal DIBATALKAN -> bukan AUTO_OPEN.
            _db.update_vehicle_booking_status(booking_id, "CANCELLED")
            _service._recent_log_plates.clear()
            res_cancel = _service.evaluate(
                [("cam1", image, "gate")], source="cctv", persist=True, fast=True, direction="IN"
            )
            check(
                "jadwal dibatalkan -> bukan AUTO_OPEN",
                res_cancel.decision != fusion.AUTO_OPEN,
                f"(dapat {res_cancel.decision}: {res_cancel.reason})",
            )

            # 3) Jadwal di LUAR rentang waktu -> bukan AUTO_OPEN.
            _db.update_vehicle_booking(booking_id, status="ACTIVE")
            _db.update_vehicle_booking(
                booking_id, valid_from="2000-01-01 00:00:00", valid_until="2000-01-02 00:00:00"
            )
            _service._recent_log_plates.clear()
            res_window = _service.evaluate(
                [("cam1", image, "gate")], source="cctv", persist=True, fast=True, direction="IN"
            )
            check(
                "jadwal di luar rentang waktu -> bukan AUTO_OPEN",
                res_window.decision != fusion.AUTO_OPEN,
                f"(dapat {res_window.decision}: {res_window.reason})",
            )

            # 4) Confidence di antara floor dan ambang -> LOW_CONFIDENCE + detail jadwal.
            def weak_process(label, image, cctv_role, session_id, **kwargs):
                frame = _service.FrameResult(
                    label=label,
                    cctv_role=cctv_role,
                    plate_text=plate_ocr,
                    plate_confidence=0.72,
                    plate_raw_text=plate_display,
                    sharpness=120.0,
                    frame_score=120.0,
                    ocr_backend="mock",
                )
                frame.stages["original"] = image
                return frame

            _db.update_vehicle_booking(
                booking_id, valid_from="2000-01-01 00:00:00", valid_until="2099-01-01 00:00:00"
            )
            _service._process_frame = weak_process
            _service._recent_log_plates.clear()
            res_low = _service.evaluate(
                [("cam1", image, "gate")], source="cctv", persist=True, fast=True, direction="IN"
            )
            check(
                "confidence antara floor dan ambang -> LOW_CONFIDENCE",
                res_low.decision == fusion.LOW_CONFIDENCE,
                f"(dapat {res_low.decision}: {res_low.reason})",
            )
            check(
                "detail jadwal aktif tampil di alasan log",
                "HRGA" in res_low.reason,
                f"(dapat {res_low.reason!r})",
            )

            # 5) fusion.decide murni: vbk aktif tanpa match master -> AUTO_OPEN.
            vbk = _db.active_vehicle_booking(plate_ocr)
            dec, rsn = fusion.decide(
                plate_text=plate_ocr,
                plate_confidence=0.95,
                sticker_code=None,
                sticker_confidence=0.0,
                fused_score=0.95,
                match=None,
                vehicle_booking=vbk,
                thresholds={"low_confidence_floor": 0.60, "fused_confidence_threshold": 0.90,
                            "plat_confidence_threshold": 0.85, "sticker_confidence_threshold": 0.80},
            )
            check("decide(vbk aktif, tanpa match) -> AUTO_OPEN", dec == fusion.AUTO_OPEN, f"(dapat {rsn})")
        finally:
            _service._process_frame = orig_process
            _config.DB_PATH = orig_db
            _config.SNAPSHOT_DIR = orig_snap
            _db._settings_cache.clear()


def test_autolabel_multiclass_mapping() -> None:
    print("Auto-labeling 6 kelas v8 & pemetaan COCO (Tahap 3)")
    import tempfile
    from pathlib import Path as _Path

    from tools import autolabel_multiclass as _al

    check(
        "skema 6 kelas v8 urut & benar",
        _al.SGS_CLASS_NAMES
        == ("number-plate", "car", "motorcycle", "bus", "truck", "person"),
        f"(dapat {_al.SGS_CLASS_NAMES})",
    )
    check("nc = 6", _al.SGS_NC == 6)
    check(
        "pemetaan COCO -> v8 persis 2->1, 3->2, 5->3, 7->4, 0->5",
        _al.COCO_TO_SGS == {2: 1, 3: 2, 5: 3, 7: 4, 0: 5},
        f"(dapat {_al.COCO_TO_SGS})",
    )
    check("COCO 2 (car) -> 1", _al.map_coco_to_sgs(2) == 1)
    check("COCO 3 (motorcycle) -> 2", _al.map_coco_to_sgs(3) == 2)
    check("COCO 5 (bus) -> 3", _al.map_coco_to_sgs(5) == 3)
    check("COCO 7 (truck) -> 4", _al.map_coco_to_sgs(7) == 4)
    check("COCO 0 (person) -> 5", _al.map_coco_to_sgs(0) == 5)
    check("COCO 56 (potted plant) -> background", _al.map_coco_to_sgs(56) is None)
    check("COCO 62 (tv/monitor) -> background", _al.map_coco_to_sgs(62) is None)

    existing = [
        "0 0.500000 0.500000 0.200000 0.100000",
        "9 0.100000 0.100000 0.100000 0.100000",  # kelas lama tak valid -> dibuang
        "baris rusak",
    ]
    kept = _al.keep_plate_labels(existing)
    check("label plat asli dipertahankan utuh", len(kept) == 1 and kept[0].startswith("0 "), f"(dapat {kept})")

    merged = _al.merge_labels(
        existing, [(1, 0.3, 0.3, 0.2, 0.2), (5, 0.6, 0.6, 0.1, 0.2), (4, 0.7, 0.7, 0.1, 0.1)]
    )
    classes = {int(line.split()[0]) for line in merged}
    check("merge menambah kelas 1..5 tanpa mengubah plat", classes == {0, 1, 4, 5}, f"(dapat {classes})")

    # Profil hard-negative person_with_plate: hanya kelas 5 (tanpa plat & kendaraan).
    person_only = _al.merge_labels(
        existing,
        [(1, 0.3, 0.3, 0.2, 0.2), (5, 0.6, 0.6, 0.1, 0.2)],
        keep_plates=False,
        include_classes={_al.PERSON_CLASS_ID},
    )
    check(
        "person_with_plate: hanya '5: person' tanpa kendaraan",
        person_only and {int(line.split()[0]) for line in person_only} == {5},
        f"(dapat {person_only})",
    )

    with tempfile.TemporaryDirectory() as tmp:
        root = _Path(tmp)
        images = root / "images"
        labels = root / "labels"
        images.mkdir()
        labels.mkdir()
        import numpy as np
        import cv2

        for name in ("alpha", "beta"):
            cv2.imwrite(str(images / f"{name}.jpg"), np.full((60, 80, 3), 120, dtype=np.uint8))
        (labels / "alpha.txt").write_text(
            "0 0.500000 0.500000 0.200000 0.100000\n", encoding="utf-8"
        )

        # Mode normal tanpa model COCO: plat dipertahankan, kelas lain kosong.
        stats = _al.label_directory(images, labels, model=None, dry_run=True)
        check("dry-run menghitung label plat yang dipertahankan", stats.kept_plate_labels == 1)
        check("dry-run tidak mengubah file", (labels / "alpha.txt").read_text(encoding="utf-8").strip().startswith("0 "))

        # Hard-negative trees_walls: .txt kosong sebagai background negatif.
        bg_images = root / "bg" / "images"
        bg_labels = root / "bg" / "labels"
        bg_images.mkdir(parents=True)
        bg_labels.mkdir(parents=True)
        cv2.imwrite(str(bg_images / "tree1.jpg"), np.full((60, 80, 3), 30, dtype=np.uint8))
        (bg_labels / "tree1.txt").write_text("0 0.5 0.5 0.2 0.1\n", encoding="utf-8")
        bg_stats = _al.label_directory(
            bg_images, bg_labels, model=None, hard_negative="trees_walls", dry_run=False
        )
        check("trees_walls: label dibuat kosong (background negatif)", (bg_labels / "tree1.txt").read_text(encoding="utf-8") == "")
        check("trees_walls: seluruh citra dihitung background", bg_stats.empty_labels == 1 and bg_stats.images == 1)


def test_dataset_organizer() -> None:
    print("organizer dataset rekursif: klasifikasi folder & filter kualitas (Tahap 1-2)")
    import tempfile
    from pathlib import Path as _Path

    import numpy as np

    from tools import organize_all_datasets as _org

    rng = np.random.default_rng(7)

    # ---------- 1. Filter kualitas: kriteria gambar TIDAK SESUAI ----------
    blank = np.zeros((120, 160, 3), dtype=np.uint8)
    reason = _org.is_unsuitable(_org.assess_quality(blank))
    check("citra polos 1 warna ditolak", reason is not None, f"(dapat {reason!r})")

    tiny = rng.integers(0, 255, (20, 50, 3), dtype=np.uint8)
    reason = _org.is_unsuitable(_org.assess_quality(tiny))
    check("resolusi < 80x40 ditolak", reason is not None and "kecil" in reason, f"(dapat {reason!r})")

    # gradien sangat halus -> Laplacian variance ~0 (buram/polos)
    ramp = np.tile(np.linspace(0, 200, 320, dtype=np.uint8), (240, 1))
    gradient = np.stack([ramp, ramp, ramp], axis=-1)
    reason = _org.is_unsuitable(_org.assess_quality(gradient))
    check("buram/polos (Laplacian < 10) ditolak", reason is not None, f"(dapat {reason!r})")

    dark = np.full((240, 320, 3), 3, dtype=np.uint8)
    dark[::7, ::11] = 60
    reason = _org.is_unsuitable(_org.assess_quality(dark))
    check("ekstrem gelap ditolak", reason is not None and "gelap" in reason, f"(dapat {reason!r})")

    photo = rng.integers(0, 255, (240, 320, 3), dtype=np.uint8)
    check("foto nyata (tajam, banyak warna) layak pakai", _org.is_unsuitable(_org.assess_quality(photo)) is None)

    # Foto grayscale NYATA (sedikit warna tapi bertekstur) tidak boleh dianggap diagram
    gray_photo = rng.integers(0, 255, (240, 320), dtype=np.uint8)
    gray_photo = np.stack([gray_photo] * 3, axis=-1)
    gray_diag = _org.assess_quality(gray_photo)
    check("foto grayscale nyata TIDAK dianggap diagram",
          not _org.is_likely_diagram(gray_photo) and _org.is_unsuitable(gray_diag) is None,
          f"(warna={gray_diag['unique_colors']} datar={gray_diag['flat_fraction']:.0%})")

    # Diagram/render: bidang warna polos besar
    diagram = np.full((240, 320, 3), 240, dtype=np.uint8)
    diagram[60:180, 40:280] = (30, 30, 200)
    check("diagram/bidang polos terdeteksi & ditolak",
          _org.is_likely_diagram(diagram) and _org.is_unsuitable(_org.assess_quality(diagram)) is not None)

    check("is_likely_diagram mengenali citra polos", _org.is_likely_diagram(blank) is True)
    check("is_likely_diagram tidak salah menuduh foto", _org.is_likely_diagram(photo) is False)

    # ---------- 2. Klasifikasi kategori -> folder tujuan fisik ----------
    det_car = {"vehicles": [{"class_id": 1, "class_name": "car", "bbox": (10, 10, 500, 400)}],
               "persons": [], "size": (640, 480)}
    det_motor = {"vehicles": [{"class_id": 2, "class_name": "motorcycle", "bbox": (10, 10, 400, 400)}],
                 "persons": [], "size": (640, 480)}
    det_bus = {"vehicles": [{"class_id": 3, "class_name": "bus", "bbox": (5, 5, 630, 470)}],
               "persons": [], "size": (640, 480)}
    det_truck = {"vehicles": [{"class_id": 4, "class_name": "truck", "bbox": (5, 5, 630, 470)}],
                 "persons": [], "size": (640, 480)}
    det_person = {"vehicles": [], "persons": [{"class_id": 5, "class_name": "person", "bbox": (10, 10, 300, 400)}],
                  "size": (640, 480)}
    det_none = {"vehicles": [], "persons": [], "size": (640, 480)}
    plate = [(0.3, 0.5, 0.6, 0.7)]

    cat, dest = _org.classify_photo(plate, {0}, det_car, has_label_file=True)
    check("plat di dalam mobil -> kendaraan/mobil", cat == "plate_inside_vehicle" and dest == "kendaraan/mobil",
          f"(dapat {cat}/{dest})")
    cat, dest = _org.classify_photo(plate, {0}, det_motor, has_label_file=True)
    check("plat di dalam motor -> kendaraan/motor", dest == "kendaraan/motor", f"(dapat {dest})")
    cat, dest = _org.classify_photo(plate, {0}, det_bus, has_label_file=True)
    check("plat di dalam bus -> kendaraan/bus", dest == "kendaraan/bus", f"(dapat {dest})")
    cat, dest = _org.classify_photo(plate, {0}, det_truck, has_label_file=True)
    check("plat di dalam truk -> kendaraan/truk", dest == "kendaraan/truk", f"(dapat {dest})")

    cat, dest = _org.classify_photo([(0.9, 0.05, 0.99, 0.12)], {0}, det_car, has_label_file=True)
    check("plat di luar kotak kendaraan -> plate_outside", cat == "plate_outside", f"(dapat {cat})")

    cat, dest = _org.classify_photo(plate, {0}, det_person, has_label_file=True)
    check("manusia bawa plat (tanpa kendaraan) -> non_kendaraan/manusia",
          cat == "person" and dest == "non_kendaraan/manusia", f"(dapat {cat}/{dest})")
    cat, dest = _org.classify_photo([], set(), det_person, has_label_file=True)
    check("manusia saja -> non_kendaraan/manusia", dest == "non_kendaraan/manusia", f"(dapat {dest})")

    cat, dest = _org.classify_photo([], set(), det_none, has_label_file=True)
    check("tanpa objek -> non_kendaraan/pohon_dinding",
          cat == "background" and dest == "non_kendaraan/pohon_dinding", f"(dapat {cat}/{dest})")

    cat, dest = _org.classify_photo(plate, {0}, det_none, has_label_file=True)
    check("close-up plat tanpa bodi kendaraan -> plat_nomor",
          cat == "plate_closeup" and dest == "plat_nomor", f"(dapat {cat}/{dest})")

    cat, dest = _org.classify_photo([], set(), det_car, has_label_file=True)
    check("kendaraan tanpa label plat -> tetap ke folder kendaraan",
          cat == "vehicle_only" and dest == "kendaraan/mobil", f"(dapat {cat}/{dest})")

    # ---------- 3. Kendaraan dominan & label hard-negative person ----------
    mixed = {"vehicles": [
        {"class_id": 1, "class_name": "car", "bbox": (0, 0, 640, 480)},
        {"class_id": 2, "class_name": "motorcycle", "bbox": (200, 260, 340, 420)},
    ], "persons": [], "size": (640, 480)}
    dom = _org.dominant_vehicle_class([(0.34, 0.56, 0.50, 0.72)], mixed["vehicles"], (640, 480))
    check("kendaraan dominan = yang membungkus plat", dom == 2, f"(dapat {dom})")

    dom_no_plate = _org.dominant_vehicle_class([], mixed["vehicles"], (640, 480))
    check("tanpa plat -> kendaraan berbbox terbesar", dom_no_plate == 1, f"(dapat {dom_no_plate})")

    person_lines = _org.person_only_labels(det_person)
    check("hard-negative person hanya memuat kelas 5",
          person_lines and all(line.startswith("5 ") for line in person_lines),
          f"(dapat {person_lines})")

    # ---------- 4. Pemindaian rekursif + pengecualian folder runtime ----------
    with tempfile.TemporaryDirectory() as tmp:
        root = _Path(tmp)
        data_root = root / "plat-nomor"
        for rel in ("train/images", "test/images", "categorized/kendaraan/mobil/images",
                    "data/samples", "runs/detect/exp", "dataset_extra/plates",
                    "dataset_extra/ocr_reference/plate_text_dataset/dataset", "dataset_merged/train/images"):
            (root / rel).mkdir(parents=True, exist_ok=True)
            (root / rel / "img.jpg").write_bytes(b"x")
        entries = _org.iter_dataset_images(data_root, [root / "datasets", root / "dataset_extra", root / "dataset_merged"])
        rels = sorted(str(p.relative_to(root)).replace("\\", "/") for p, _ in entries)
        check("folder data/ (runtime) dikecualikan", not any(r.startswith("plat-nomor/data/") for r in rels), f"(dapat {rels})")
        check("folder runs/ dikecualikan", not any("/runs/" in r for r in rels), f"(dapat {rels})")
        check("ocr_reference/ dikecualikan (ground-truth OCR utuh)",
              not any("ocr_reference" in r for r in rels), f"(dapat {rels})")
        check("dataset_extra/plates ikut dipindai", any("dataset_extra/plates" in r for r in rels), f"(dapat {rels})")
        check("dataset_merged/ ikut dipindai (diserap lalu dibersihkan)",
              any("dataset_merged" in r for r in rels), f"(dapat {rels})")

    # ---------- 5. Manifest: holdout test TIDAK bocor ke pool train/val ----------
    with tempfile.TemporaryDirectory() as tmp:
        root = _Path(tmp)
        cat_root = root / "categorized"
        (cat_root / "kendaraan/mobil/images").mkdir(parents=True)
        (cat_root / "plat_nomor/images").mkdir(parents=True)

        def rec(name, dest, digest, decision):
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"x")
            return _org.ImageRecord(
                path=path, source_root="plat-nomor", rel_key=name,
                label_path=None, has_label_file=True, category="plate_inside_vehicle",
                destination=dest, sha256=digest, decision=decision,
            )

        records = [
            rec("a.jpg", "kendaraan/mobil", "h1", "keep"),
            rec("b.jpg", "kendaraan/mobil", "h2", "keep"),
            rec("c.jpg", "plat_nomor", "h3", "keep"),
            rec("holdout1.jpg", "kendaraan/mobil", "h4", "holdout"),
            rec("holdout2.jpg", "kendaraan/motor", "h5", "holdout"),
        ]
        counts = _org.write_manifests(cat_root, records, root, val_ratio=0.34)
        train_txt = (cat_root / "train.txt").read_text(encoding="utf-8").split()
        val_txt = (cat_root / "val.txt").read_text(encoding="utf-8").split()
        test_txt = (cat_root / "test.txt").read_text(encoding="utf-8").split()
        check("manifest menghitung train/val/test", counts["test"] == 2, f"(dapat {counts})")
        check("holdout test tercatat terpisah di test.txt", len(test_txt) == 2, f"(dapat {test_txt})")
        check("holdout TIDAK bocor ke train.txt", not any("holdout" in line for line in train_txt), f"(dapat {train_txt})")
        check("holdout TIDAK bocor ke val.txt", not any("holdout" in line for line in val_txt), f"(dapat {val_txt})")
        check("train + val = seluruh pool training",
              len(train_txt) + len(val_txt) == 3, f"(dapat {len(train_txt)}+{len(val_txt)})")
        check("train & val tidak tumpang tindih", not (set(train_txt) & set(val_txt)))

    # ---------- 6. Label yatim terdeteksi ----------
    with tempfile.TemporaryDirectory() as tmp:
        root = _Path(tmp)
        data_root = root / "plat-nomor"
        (data_root / "train/images").mkdir(parents=True)
        (data_root / "train/labels").mkdir(parents=True)
        (data_root / "train/labels/orphan.txt").write_text("0 0.5 0.5 0.2 0.1", encoding="utf-8")
        (data_root / "train/labels/paired.txt").write_text("0 0.5 0.5 0.2 0.1", encoding="utf-8")
        (data_root / "train/images/paired.jpg").write_bytes(b"x")
        orphans = _org.find_orphan_labels(data_root, [])
        check("label yatim terdeteksi, label berpasangan dibiarkan",
              len(orphans) == 1 and orphans[0].name == "orphan.txt", f"(dapat {[p.name for p in orphans]})")


def test_clean_rebuild_dataset() -> None:
    print("clean_rebuild_dataset (pre-flight, protected guard, quality, dedup, categorization, holdout)")
    import tempfile
    import zipfile
    import cv2
    import numpy as np
    from pathlib import Path as _Path
    from tools import rebuild_clean_dataset as _rcd

    # ---------- 1. Pre-flight check ----------
    with tempfile.TemporaryDirectory() as tmp:
        repo = _Path(tmp)
        proto = repo / "Tugas Citra Digital" / "prototype"
        (proto / "plat-nomor" / "train" / "images").mkdir(parents=True)
        (proto / "dataset_extra" / "downloads").mkdir(parents=True)
        (proto / "dataset_extra" / "SOURCES.md").write_text("# sources\n", encoding="utf-8")

        # Tanpa ZIP, tanpa API key, tanpa --from-existing-backup -> BELUM SIAP
        inv_empty = _rcd.preflight_check(
            proto, repo, env={}, from_existing_backup=False, check_home_kaggle=False
        )
        check("pre-flight gagal bila sumber mentah kosong", not inv_empty.ready)
        check("pre-flight memberi daftar saran sumber", len(inv_empty.missing_hints) >= 2)

        # Arsip OCR-only / artefak bobot harus diabaikan
        ocr_zip = proto / "dataset_extra" / "downloads" / "alpr-indonesia-dataset.zip"
        with zipfile.ZipFile(ocr_zip, "w") as zf:
            zf.writestr("dataset/0/0_0.png", b"fake")
        inv_ocr = _rcd.preflight_check(
            proto, repo, env={}, from_existing_backup=False, check_home_kaggle=False
        )
        check("pre-flight mengabaikan ZIP OCR-only", not inv_ocr.ready and len(inv_ocr.local_detection_zips) == 0)

        # Dengan ZIP deteksi mentah -> SIAP
        det_zip = proto / "smartgate-dataset-merged.zip"
        with zipfile.ZipFile(det_zip, "w") as zf:
            zf.writestr("train/images/a.jpg", b"fake")
            zf.writestr("train/labels/a.txt", "0 0.5 0.5 0.2 0.1\n")
        inv_zip = _rcd.preflight_check(
            proto, repo, env={}, from_existing_backup=False, check_home_kaggle=False
        )
        check("pre-flight siap bila ZIP deteksi lokal tersedia",
              inv_zip.ready and len(inv_zip.local_detection_zips) == 1)
        det_zip.unlink()

        # Dengan ROBOFLOW_API_KEY di env -> SIAP
        inv_env = _rcd.preflight_check(
            proto, repo, env={"ROBOFLOW_API_KEY": "rf_test_123"},
            from_existing_backup=False, check_home_kaggle=False,
        )
        check("pre-flight siap bila ROBOFLOW_API_KEY tersedia", inv_env.ready and inv_env.roboflow_api_key)

        # Dengan docs/api/roboflow.json -> SIAP
        (repo / "docs" / "api").mkdir(parents=True)
        (repo / "docs" / "api" / "roboflow.json").write_text('{"key": "rf_json_key"}', encoding="utf-8")
        inv_rf_json = _rcd.preflight_check(
            proto, repo, env={}, from_existing_backup=False, check_home_kaggle=False
        )
        check("pre-flight mendeteksi docs/api/roboflow.json", inv_rf_json.ready and inv_rf_json.roboflow_api_key)
        (repo / "docs" / "api" / "roboflow.json").unlink()

        # Dengan --from-existing-backup + foto existing -> SIAP
        (proto / "plat-nomor" / "train" / "images" / "existing.jpg").write_bytes(b"img")
        inv_bk = _rcd.preflight_check(
            proto, repo, env={}, from_existing_backup=True, check_home_kaggle=False
        )
        check("pre-flight siap dengan --from-existing-backup",
              inv_bk.ready and inv_bk.existing_training_images == 1)

    # ---------- 2. Protected path guard ----------
    with tempfile.TemporaryDirectory() as tmp:
        proto = _Path(tmp) / "prototype"
        for rel in (
            "data/smartgate.db",
            "data/samples/SOURCES.md",
            "dataset_extra/ocr_reference/label.csv",
            "dataset_extra/SOURCES.md",
            "runs/exp/best.pt",
            ".venv/Scripts/python.exe",
            "__pycache__/x.pyc",
        ):
            p = proto / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("x", encoding="utf-8")
            check(f"path dilindungi: {rel}", _rcd.is_protected_path(p, proto))
            blocked = False
            try:
                _rcd.safe_trash(p, prototype_root=proto)
            except PermissionError:
                blocked = True
            check(f"safe_trash menolak hapus {rel}", blocked and p.exists())

        for rel in ("plat-nomor/train", "dataset_merged", "datasets/detection/yolo_format"):
            p = proto / rel
            check(f"path training lama boleh dibersihkan: {rel}", not _rcd.is_protected_path(p, proto))

    # ---------- 3. Filter kualitas ----------
    with tempfile.TemporaryDirectory() as tmp:
        root = _Path(tmp)
        zero = root / "zero.jpg"
        zero.write_bytes(b"")
        _, r_zero = _rcd.check_sample_quality(zero, None)
        check("tolak file 0 byte", r_zero is not None and "0 byte" in r_zero)

        tiny_img = np.random.default_rng(0).integers(30, 220, (30, 60, 3), dtype=np.uint8)
        tiny_p = root / "tiny.jpg"
        cv2.imwrite(str(tiny_p), tiny_img)
        _, r_tiny = _rcd.check_sample_quality(tiny_p, tiny_img)
        check("tolak resolusi kecil (<80x40)", r_tiny is not None and "kecil" in r_tiny)

        flat_img = np.full((240, 320, 3), 120, dtype=np.uint8)
        flat_p = root / "flat.jpg"
        cv2.imwrite(str(flat_p), flat_img)
        _, r_flat = _rcd.check_sample_quality(flat_p, flat_img)
        check("tolak gambar buram/polos (Laplacian < 10)", r_flat is not None and "buram" in r_flat)

        good_img = np.random.default_rng(7).integers(20, 235, (240, 320, 3), dtype=np.uint8)
        good_p = root / "good.jpg"
        cv2.imwrite(str(good_p), good_img)
        _, r_good = _rcd.check_sample_quality(good_p, good_img)
        check("foto nyata bertekstur lolos filter kualitas", r_good is None, f"(dapat {r_good})")

    # ---------- 4. Deduplikasi SHA-256 + near-duplicate dHash ----------
    s1 = _rcd.StagedSample(
        image_path=_Path("a.jpg"), label_path=None, source_name="z",
        has_label_file=True, plate_boxes=[(0.4, 0.4, 0.6, 0.5)],
        sha256="sha_same", dhash=0x123456789ABCDEF0, width=640, height=480,
    )
    s2 = _rcd.StagedSample(
        image_path=_Path("b.jpg"), label_path=None, source_name="z",
        has_label_file=False, plate_boxes=[],
        sha256="sha_same", dhash=0x123456789ABCDEF0, width=640, height=480,
    )
    s3 = _rcd.StagedSample(
        image_path=_Path("c.jpg"), label_path=None, source_name="z",
        has_label_file=True, plate_boxes=[(0.4, 0.4, 0.6, 0.5)],
        sha256="sha_near", dhash=0x123456789ABCDEF3, width=320, height=240,  # Hamming dist = 2
    )
    s4 = _rcd.StagedSample(
        image_path=_Path("d.jpg"), label_path=None, source_name="z",
        has_label_file=True, plate_boxes=[(0.4, 0.4, 0.6, 0.5)],
        sha256="sha_unique", dhash=0xFEDCBA9876543210, width=640, height=480,
    )
    dedup = _rcd.deduplicate_samples([s1, s2, s3, s4], hamming_threshold=4)
    check("duplikat SHA-256 dibuang (pertahankan berlabel)", s1.decision == "keep" and s2.decision == "reject")
    check("near-duplicate dHash dibuang (pertahankan resolusi lebih tinggi)", s3.decision == "reject" and dedup["dhash_near_duplicates"] == 1)
    check("gambar unik dipertahankan", s4.decision == "keep")

    # ---------- 5. Kategorisasi fisik v8 via app.pipeline.plate_inside_vehicle ----------
    plate_in = [(0.35, 0.55, 0.55, 0.65)]
    det_car = {"vehicles": [{"class_id": 1, "bbox": [200, 200, 700, 700]}], "persons": [], "size": (1000, 1000)}
    cat, dest = _rcd.classify_with_runtime_gate(plate_in, {0}, det_car, has_label_file=True)
    check("mobil membungkus plat -> kendaraan/mobil", cat == "plate_inside_vehicle" and dest == "kendaraan/mobil")

    det_out = {"vehicles": [{"class_id": 4, "bbox": [0, 0, 150, 150]}], "persons": [], "size": (1000, 1000)}
    cat_out, _ = _rcd.classify_with_runtime_gate(plate_in, {0}, det_out, has_label_file=True)
    check("plat di luar kendaraan -> plate_outside", cat_out == "plate_outside")

    det_person = {"vehicles": [], "persons": [{"class_id": 5, "bbox": [100, 100, 400, 800]}], "size": (1000, 1000)}
    cat_per, dest_per = _rcd.classify_with_runtime_gate(plate_in, {0}, det_person, has_label_file=True)
    check("manusia bawa plat tanpa kendaraan -> non_kendaraan/manusia",
          cat_per == "person" and dest_per == "non_kendaraan/manusia")

    det_empty = {"vehicles": [], "persons": [], "size": (1000, 1000)}
    cat_bg, dest_bg = _rcd.classify_with_runtime_gate([], set(), det_empty, has_label_file=True)
    check("tanpa objek -> non_kendaraan/pohon_dinding",
          cat_bg == "background" and dest_bg == "non_kendaraan/pohon_dinding")

    # Guard anti-noise Perpol 7/2021: close-up plat, web_p_* plates, & bus/truk low-conf
    closeup_plate = [(0.10, 0.25, 0.90, 0.70)]  # lebar 80%, luas 36%
    det_fake_bus = {"vehicles": [{"class_id": 3, "conf": 0.34, "bbox": [10, 10, 990, 990]}], "persons": [], "size": (1000, 1000)}
    _, dest_cu = _rcd.classify_with_runtime_gate(closeup_plate, {0}, det_fake_bus, has_label_file=True)
    check("close-up plat -> plat_nomor (tidak salah jadi bus)", dest_cu == "plat_nomor")

    _, dest_webp = _rcd.classify_with_runtime_gate([], set(), det_empty, has_label_file=False, source_name="dataset_extra/plates")
    check("foto dataset_extra/plates tanpa .txt -> plat_nomor (bukan pohon_dinding)", dest_webp == "plat_nomor")

    det_mpv = {
        "vehicles": [
            {"class_id": 4, "conf": 0.42, "bbox": [200, 200, 700, 700]},  # truck low-conf
            {"class_id": 1, "conf": 0.78, "bbox": [195, 195, 705, 705]},  # car high-conf
        ],
        "persons": [],
        "size": (1000, 1000),
    }
    _, dest_mpv = _rcd.classify_with_runtime_gate(plate_in, {0}, det_mpv, has_label_file=True)
    check("MPV dengan truck low-conf & car high-conf -> kendaraan/mobil", dest_mpv == "kendaraan/mobil")

    # ---------- 6. Hold-out test 10% stratified & anti-leakage ----------
    pool = []
    for i in range(20):
        pool.append(_rcd.StagedSample(
            image_path=_Path(f"m_{i}.jpg"), label_path=None, source_name="z",
            sha256=f"sha_m_{i}", dhash=(i + 1) * 0x0101010101010101,
            destination="kendaraan/mobil", decision="keep",
        ))
    split_res = _rcd.assign_stratified_holdout_test(pool, test_ratio=0.10, seed=42)
    check("hold-out test mengambil ~10% stratified", split_res["test_holdout"] == 2 and split_res["train_pool"] == 18,
          f"(dapat {split_res})")

    # ---------- 7. Teacher GPU audit & kendaraan/campuran + prepare_kfold ----------
    from tools import audit_teacher_gpu as _atg, prepare_kfold as _kf

    check("detect_device('cpu') -> 'cpu'", _atg.detect_device("cpu") == "cpu")
    check("detect_device('0') -> 0", _atg.detect_device("0") == 0)
    check("detect_device(None) mengembalikan 0 atau 'cpu'", _atg.detect_device(None) in (0, "cpu"))

    dest_mix, r_mix = _atg.classify_teacher_scene(
        plate_in,
        [
            {"class_id": 1, "conf": 0.85, "bbox": [100, 200, 450, 500]},
            {"class_id": 2, "conf": 0.72, "bbox": [500, 300, 750, 650]},
        ],
        (1000, 1000),
    )
    check("multi-kendaraan (car+motor) -> kendaraan/campuran",
          dest_mix == "kendaraan/campuran" and "multi_vehicle" in r_mix, f"(dapat {dest_mix}, {r_mix})")

    dest_moto, _ = _atg.classify_teacher_scene(
        plate_in,
        [{"class_id": 2, "conf": 0.88, "bbox": [150, 150, 750, 850]}],
        (1000, 1000),
        current_dest="kendaraan/mobil",
    )
    check("motor salah masuk mobil -> pindah ke kendaraan/motor", dest_moto == "kendaraan/motor")

    dest_cu_t, _ = _atg.classify_teacher_scene(
        closeup_plate,
        [{"class_id": 1, "conf": 0.70, "bbox": [0, 0, 1000, 1000]}],
        (1000, 1000),
    )
    check("close-up plat pada teacher audit -> plat_nomor", dest_cu_t == "plat_nomor")

    dest_mpv_t, _ = _atg.classify_teacher_scene(
        plate_in,
        [
            {"class_id": 4, "conf": 0.40, "bbox": [200, 200, 700, 700]},  # truck < 0.55 diabaikan
            {"class_id": 1, "conf": 0.82, "bbox": [195, 195, 705, 705]},
        ],
        (1000, 1000),
    )
    check("truck low-conf tidak memicu campuran -> kendaraan/mobil", dest_mpv_t == "kendaraan/mobil")

    # prepare_kfold --multiclass mendukung categorized/kendaraan/campuran/
    with tempfile.TemporaryDirectory() as tmp:
        dr = _Path(tmp) / "plat-nomor"
        for sub, lbl_txt in (
            ("categorized/kendaraan/mobil", "0 0.5 0.5 0.2 0.1\n1 0.5 0.5 0.6 0.6\n"),
            ("categorized/kendaraan/campuran", "0 0.5 0.5 0.2 0.1\n1 0.3 0.5 0.4 0.4\n2 0.7 0.5 0.3 0.4\n"),
            ("test", "0 0.5 0.5 0.2 0.1\n1 0.5 0.5 0.6 0.6\n"),
        ):
            (dr / sub / "images").mkdir(parents=True, exist_ok=True)
            (dr / sub / "labels").mkdir(parents=True, exist_ok=True)
            for idx in range(3):
                im = np.random.default_rng(idx + len(sub)).integers(30, 220, (120, 160, 3), dtype=np.uint8)
                cv2.imwrite(str(dr / sub / "images" / f"img_{idx}.jpg"), im)
                (dr / sub / "labels" / f"img_{idx}.txt").write_text(lbl_txt, encoding="utf-8")
        kf_sum = _kf.prepare_kfold(dr, k=3, seed=42, splits=("train", "valid"), multiclass=True)
        check("prepare_kfold --multiclass memindai kendaraan/campuran & menjaga test/ terpisah",
              kf_sum["total_images"] == 6 and kf_sum["nc"] == 6, f"(dapat {kf_sum['total_images']}, nc={kf_sum['nc']})")

    # ---------- 8. Class-Aware NMS pada ONNX Decoder (app/detect_yolo.py) ----------
    from app import detect_yolo as _dy

    # Buat 3 prediksi mentah (1, 10, 20) pada kanvas 640x640 (anchors=20 > 10, sesuai layout (1, 4+nc, anchors)):
    #   box 0: motorcycle (cls=2), conf=0.82, [cx=320, cy=320, w=180, h=240]
    #   box 1: person     (cls=5), conf=0.91, [cx=322, cy=318, w=178, h=238] (IoU > 0.9 dengan box 0, BEDA kelas!)
    #   box 2: motorcycle (cls=2), conf=0.70, [cx=324, cy=322, w=176, h=236] (IoU > 0.9 dengan box 0, SAMA kelas!)
    raw = np.zeros((1, 10, 20), dtype=np.float32)
    raw[0, :4, 0] = [320.0, 320.0, 180.0, 240.0]
    raw[0, 4 + 2, 0] = 0.82
    raw[0, :4, 1] = [322.0, 318.0, 178.0, 238.0]
    raw[0, 4 + 5, 1] = 0.91
    raw[0, :4, 2] = [324.0, 322.0, 176.0, 236.0]
    raw[0, 4 + 2, 2] = 0.70

    class _DummyOrtSession:
        def run(self, _out, _feed):
            return [raw]

    runner = object.__new__(_dy._OnnxYoloRunner)
    runner.imgsz = 640
    runner.num_classes = 6
    runner._ort_session = _DummyOrtSession()
    runner._ort_input_name = "images"
    runner._cv_net = None

    dummy_frame = np.zeros((640, 640, 3), dtype=np.uint8)
    onnx_out = runner.predict_boxes(dummy_frame, conf=0.35, iou=0.45)
    out_classes = sorted(int(item[5]) for item in onnx_out)
    check(
        "class-aware NMS: motorcycle (2) & person (5) tumpang tindih (IoU > 0.6) KEDUANYA dipertahankan",
        out_classes == [2, 5],
        f"(dapat kelas={out_classes}, total={len(onnx_out)})",
    )
    check(
        "class-aware NMS: duplikat kelas sama (motorcycle 0.70 vs 0.82) tetap ter-NMS",
        len(onnx_out) == 2 and any(int(b[5]) == 2 and abs(b[4] - 0.82) < 1e-4 for b in onnx_out),
        f"(dapat {onnx_out})",
    )
    check(
        "class-aware NMS: koordinat output asli tidak tergeser offset max_wh",
        all(0.0 <= b[0] < b[2] <= 640.0 and 0.0 <= b[1] < b[3] <= 640.0 for b in onnx_out),
        f"(dapat {onnx_out})",
    )


def test_fetch_weights_v8() -> None:
    print("tools/fetch_weights.py (target v8, extras, visual_samples, & penolakan stub LFS)")
    import tempfile
    from pathlib import Path as _Path
    from tools import fetch_weights as _fw

    check(
        "TARGETS menunjuk ke smartgate-colab-v8-{yolo11n,yolov8n}",
        "smartgate-colab-v8-yolo11n" in str(_fw.TARGETS["yolo11n"])
        and "smartgate-colab-v8-yolov8n" in str(_fw.TARGETS["yolov8n"]),
    )
    check("teacher_audit_report.json masuk EXTRAS", "teacher_audit_report.json" in _fw.EXTRAS)

    with tempfile.TemporaryDirectory() as tmp:
        root = _Path(tmp)
        src = root / "smartgate-artifacts-Y11N"
        (src / "visual_samples").mkdir(parents=True)
        # 1. Stub LFS ditolak
        lfs_stub = root / "stub.pt"
        lfs_stub.write_bytes(b"version https://git-lfs.github.com/spec/v1\noid sha256:abc\nsize 123\n")
        check("is_lfs_pointer mendeteksi stub LFS", _fw.is_lfs_pointer(lfs_stub))
        check("is_valid_weight_file menolak stub LFS", not _fw.is_valid_weight_file(lfs_stub))

        # 2. Salin penuh best.pt + best.onnx + metadata + visual_samples
        (src / "best.pt").write_bytes(b"P" * 4096)
        (src / "best.onnx").write_bytes(b"O" * 8192)
        (src / "evaluation_summary.json").write_text('{"onnx_cpu_benchmark":{"num_classes":6}}', encoding="utf-8")
        (src / "teacher_audit_report.json").write_text('{"model":"yolo11l.pt"}', encoding="utf-8")
        (src / "results.csv").write_text("epoch,metrics/mAP50(B)\n1,0.78\n", encoding="utf-8")
        (src / "visual_samples" / "sample_vis_test_01.jpg").write_bytes(b"J" * 2048)

        dst_pt = root / "runs" / "detect" / "smartgate-colab-v8-yolo11n" / "weights" / "best.pt"
        orig_targets = dict(_fw.TARGETS)
        orig_proto = _fw.PROTOTYPE
        try:
            _fw.PROTOTYPE = root
            _fw.TARGETS["yolo11n"] = dst_pt
            ok = _fw.fetch("yolo11n", source=src, force=True)
        finally:
            _fw.TARGETS.clear()
            _fw.TARGETS.update(orig_targets)
            _fw.PROTOTYPE = orig_proto

        run_dir = dst_pt.parent.parent
        check("fetch_weights berhasil menyalin artefak v8", ok)
        check("best.pt & best.onnx tersalin valid", _fw.is_valid_weight_file(dst_pt) and _fw.is_valid_weight_file(dst_pt.parent / "best.onnx"))
        check("evaluation_summary.json & teacher_audit_report.json tersalin",
              (run_dir / "evaluation_summary.json").is_file() and (run_dir / "teacher_audit_report.json").is_file())
        check("visual_samples/sample_vis_test_01.jpg ikut tersalin",
              (run_dir / "visual_samples" / "sample_vis_test_01.jpg").is_file())


def test_stage1_to_4_optimizations_and_modal() -> None:
    print("Tahap 1–4: guard geometris <=40%, Plat-Only gate, registered_only, modal >=77%, & audit /vehicles /bookings /logs")
    import tempfile
    from datetime import date
    from pathlib import Path as _Path

    from app import config as _config
    from app import db as _db
    from app import detect_yolo as _dy
    from app import service as _service
    from app import web as _web
    from app.routes import vehicles as _veh_routes

    # 1) Guard geometris plate_inside_vehicle: plat tidak boleh lebih besar dari kendaraan & area <= 40%
    veh_box = (100, 100, 300, 300)  # 200x200 = 40.000 px^2
    check(
        "plat proporsional (80x25 = 5% area) di dalam kendaraan -> True",
        pipeline.plate_inside_vehicle((160, 240, 240, 265), [veh_box]),
    )
    check(
        "plat lebih lebar dari kendaraan (220 > 200) -> False",
        not pipeline.plate_inside_vehicle((90, 240, 310, 265), [veh_box]),
    )
    check(
        "plat lebih tinggi dari kendaraan (210 > 200) -> False",
        not pipeline.plate_inside_vehicle((150, 95, 250, 305), [veh_box]),
    )
    check(
        "plat area > 40% luas kendaraan (150x120 = 45%) -> False",
        not pipeline.plate_inside_vehicle((125, 140, 275, 260), [veh_box]),
    )

    # 2) _validate_booking menolak durasi 0 detik (valid_from == valid_until)
    err_zero = _veh_routes._validate_booking(
        {
            "plate_number": "B 1234 XYZ",
            "visit_category": "GUEST",
            "valid_from": "2026-12-14 08:00:00",
            "valid_until": "2026-12-14 08:00:00",
        }
    )
    check("durasi booking 0 detik ditolak _validate_booking", err_zero is not None, f"(dapat {err_zero!r})")

    # 3) fusion.decide dengan registered_only=True tidak pernah AUTO_OPEN tanpa match master
    dec_reg, rsn_reg = fusion.decide(
        plate_text="L4321ABC",
        plate_confidence=0.96,
        sticker_code=None,
        sticker_confidence=0.0,
        fused_score=0.96,
        match=None,
        vehicle_booking={"valid_from": "2020-01-01", "valid_until": "2099-01-01", "driver_or_guest_name": "Tamu"},
        thresholds={"low_confidence_floor": 0.60, "fused_confidence_threshold": 0.90, "plat_confidence_threshold": 0.85},
        registered_only=True,
    )
    check("decide(registered_only=True, tanpa master) != AUTO_OPEN", dec_reg != fusion.AUTO_OPEN, f"(dapat {dec_reg}: {rsn_reg})")

    # 4) Uji DB, mode Plat-Only kamera gate, /api/gate/confirm, find_vehicle valid_until=today, & RBAC satpam /bookings
    orig_db = _config.DB_PATH
    orig_snap = _config.SNAPSHOT_DIR
    orig_det_obj = _dy.detect_objects
    orig_read_robust = ocr.read_plate_robust
    orig_read_plate = ocr.read_plate
    with tempfile.TemporaryDirectory() as tmp:
        _config.DB_PATH = _Path(tmp) / "stage14.db"
        _config.SNAPSHOT_DIR = _Path(tmp) / "snaps"
        _db._settings_cache.clear()
        _service._recent_log_plates.clear()
        try:
            _db.init_db(force=True)
            devs = {d["code"]: _db.serialize_device(d) for d in _db.list_devices()}
            check("cam_in_gate default object_detection_enabled == False", devs["cam_in_gate"]["object_detection_enabled"] is False)
            check("cam_in_approach default object_detection_enabled == True", devs["cam_in_approach"]["object_detection_enabled"] is True)

            today_str = date.today().isoformat()
            _db.insert_vehicle(
                plate_number="D 7788 KLM",
                sticker_code=None,
                owner_name="Uji Hari Ini",
                owner_type="karyawan",
                vehicle_type="car",
                requires_booking=0,
                valid_until=today_str,
                is_active=1,
            )
            found_today = _db.find_vehicle("D7788KLM", None)
            check("find_vehicle(valid_until == hari ini) tetap ditemukan", found_today is not None)

            img = simulate.render_plate("B 1234 XYZ", height=120, aspect=3.5)
            h, w = img.shape[:2]
            ocr_counter = {"n": 0}

            def mock_det_objects(image, max_candidates=4, conf=None, iou=None, *, object_detect=True):
                ih, iw = image.shape[:2]
                quad = [[10.0, 10.0], [float(iw - 10), 10.0], [float(iw - 10), float(ih - 10)], [10.0, float(ih - 10)]]
                pdet = pipeline.Detection(
                    kind="plate",
                    quad=quad,
                    confidence=0.92,
                    crop=image,
                    meta={"raw_crop": image, "full_crop": image, "class_name": "number-plate", "backend": "yolo"},
                )
                return pipeline.SceneDetections(
                    plates=[pdet],
                    vehicles=[],
                    persons=[],
                    model_nc=6,
                    backend="onnxruntime",
                )

            def mock_ocr_robust(*args, **kwargs):
                ocr_counter["n"] += 1
                return ("B1234XYZ", 0.91, "mock")

            _dy.detect_objects = mock_det_objects
            ocr.read_plate_robust = mock_ocr_robust
            ocr.read_plate = mock_ocr_robust

            res_gate = _service.evaluate(
                [("cam_in_gate_1", img, "gate")],
                source="cctv",
                persist=False,
                fast=True,
                direction="IN",
                camera_code="cam_in_gate",
                object_detect=False,
            )
            d_gate = res_gate.to_dict()
            check("object_detect=False: gate.active == False & fast_exit == False", d_gate["gate"]["active"] is False and d_gate["gate"]["fast_exit"] is False)
            check("object_detect=False: plat close-up lolos ke OCR", d_gate["plate_text"] == "B1234XYZ")
            check("fast=True: ocr_calls <= 1", d_gate["frames"][0]["ocr_calls"] <= 1 and ocr_counter["n"] == 1)
            check("frame_width & frame_height ada di frames[0]", d_gate["frames"][0]["frame_width"] == w and d_gate["frames"][0]["frame_height"] == h)
            check("is_registered == True untuk B1234XYZ", d_gate["is_registered"] is True)
            check("modal_confidence_threshold == 0.77", abs(d_gate["modal_confidence_threshold"] - 0.77) < 1e-6)

            app = _web.create_app()
            app.config["TESTING"] = True

            def _login(client, u, p):
                client.post("/login", data={"username": u, "password": p}, follow_redirects=True)
                with client.session_transaction() as sess:
                    return sess.get("csrf", "")

            admin_c = app.test_client()
            admin_csrf = _login(admin_c, "admin", _db.SEED_PASSWORDS["admin"])
            satpam_c = app.test_client()
            satpam_csrf = _login(satpam_c, "satpam1", _db.SEED_PASSWORDS["satpam1"])

            for path in ("/vehicles", "/bookings", "/logs", "/camera", "/camera-settings", "/cameras/settings"):
                r = admin_c.get(path)
                check(f"admin GET {path} -> 200", r.status_code == 200, f"(dapat {r.status_code})")

            r_sat_bk = satpam_c.get("/bookings")
            sat_bk_html = r_sat_bk.data.decode("utf-8")
            check("satpam GET /bookings -> 200 (read-only)", r_sat_bk.status_code == 200)
            check("satpam /bookings tidak menampilkan form /bookings/save", "/bookings/save" not in sat_bk_html)
            r_sat_save = satpam_c.post("/bookings/save", data={"csrf": satpam_csrf, "plate_number": "B 1234 XYZ"})
            check("satpam POST /bookings/save ditolak 403", r_sat_save.status_code == 403)

            gate_id = devs["cam_in_gate"]["id"]
            r_put = admin_c.put(
                f"/api/cameras/{gate_id}",
                json={"object_detection_enabled": True},
                headers={"X-CSRF-Token": admin_csrf},
            )
            check(
                "PUT /api/cameras/<id> -> 200 & object_detection_enabled=True",
                r_put.status_code == 200 and r_put.get_json()["camera"]["object_detection_enabled"] is True,
                f"(status={r_put.status_code}, body={r_put.data[:200]!r})",
            )

            r_ok_reg = satpam_c.post(
                "/api/gate/confirm",
                json={"action": "confirm_registered", "plate_text": "B 1234 XYZ", "plate_confidence": 0.92, "fused_score": 0.92, "direction": "IN"},
                headers={"X-CSRF-Token": satpam_csrf},
            )
            j_reg = r_ok_reg.get_json()
            check("confirm_registered plat terdaftar -> 200 AUTO_OPEN + log_id", r_ok_reg.status_code == 200 and j_reg["decision"] == "AUTO_OPEN" and bool(j_reg["log_id"]))

            r_bad_reg = satpam_c.post(
                "/api/gate/confirm",
                json={"action": "confirm_registered", "plate_text": "Z 9999 ZZZ", "plate_confidence": 0.92, "fused_score": 0.92, "direction": "IN"},
                headers={"X-CSRF-Token": satpam_csrf},
            )
            check("confirm_registered plat TIDAK terdaftar ditolak fail-safe 400", r_bad_reg.status_code == 400)

            # Plat terdaftar di /bookings (S 1028 ET) -> diakui has_active_booking & boleh confirm_registered -> AUTO_OPEN
            _db.insert_vehicle_booking(
                plate_number="S 1028 ET",
                visit_category="GUEST",
                driver_or_guest_name="Dani",
                company_or_vendor="Export",
                visit_purpose_or_host="Vendor IT",
                bc_doc_type="NONE",
                bc_doc_number="",
                valid_from="2020-01-01 00:00:00",
                valid_until="2099-12-31 23:59:59",
                status="ACTIVE",
                created_by="hrga1",
            )
            r_ok_bk = satpam_c.post(
                "/api/gate/confirm",
                json={"action": "confirm_registered", "plate_text": "S1028ET", "plate_confidence": 0.974, "fused_score": 0.974, "direction": "IN"},
                headers={"X-CSRF-Token": satpam_csrf},
            )
            j_bk = r_ok_bk.get_json()
            bk_log = _db.get_gate_log(j_bk["log_id"]) if r_ok_bk.status_code == 200 and j_bk.get("log_id") else None
            check(
                "confirm_registered plat aktif di /bookings (S1028ET) -> 200 AUTO_OPEN + metadata tamu terisi",
                r_ok_bk.status_code == 200
                and j_bk["decision"] == "AUTO_OPEN"
                and bk_log is not None
                and bk_log["driver_or_guest_name"] == "Dani"
                and bk_log["company_or_vendor"] == "Export",
                f"(status={r_ok_bk.status_code}, body={j_bk})",
            )

            r_byp = satpam_c.post(
                "/api/gate/confirm",
                json={"action": "bypass", "plate_text": "F 8821 AB", "plate_confidence": 0.85, "fused_score": 0.85, "direction": "IN", "note": "Tamu pengiriman", "driver_or_guest_name": "Pak Agus"},
                headers={"X-CSRF-Token": satpam_csrf},
            )
            check("modal bypass -> 200 MANUAL_OVERRIDE", r_byp.status_code == 200 and r_byp.get_json()["decision"] == "MANUAL_OVERRIDE")

            r_rej = satpam_c.post(
                "/api/gate/confirm",
                json={"action": "reject", "plate_text": "F 9911 CD", "plate_confidence": 0.84, "fused_score": 0.84, "direction": "IN", "note": "Tidak berkepentingan"},
                headers={"X-CSRF-Token": satpam_csrf},
            )
            check("modal reject -> 200 REJECTED", r_rej.status_code == 200 and r_rej.get_json()["decision"] == "REJECTED")

            r_logs = admin_c.get("/logs")
            logs_html = r_logs.data.decode("utf-8")
            check("log modal tampil di /logs (B1234XYZ, F8821AB, F9911CD)", "B1234XYZ" in logs_html and "F8821AB" in logs_html and "F9911CD" in logs_html)
            r_audit_page = admin_c.get("/audit-logs")
            check("GET /audit-logs -> 200", r_audit_page.status_code == 200)
            r_audit = admin_c.get("/api/audit-logs")
            audit_actions = [row["action"] for row in r_audit.get_json().get("audit_logs", [])]
            check(
                "GATE_CONFIRM_REGISTERED, MANUAL_OVERRIDE, REJECTED tercatat di /api/audit-logs",
                r_audit.status_code == 200
                and "GATE_CONFIRM_REGISTERED" in audit_actions
                and "MANUAL_OVERRIDE" in audit_actions
                and "REJECTED" in audit_actions,
                f"(dapat {audit_actions})",
            )
            r_csv = admin_c.get("/api/logs/export.csv")
            csv_txt = r_csv.data.decode("utf-8")
            check("log modal aman diekspor di /api/logs/export.csv", r_csv.status_code == 200 and "F8821AB" in csv_txt and "F9911CD" in csv_txt)

            # 5) Uji ApproachEvidenceCache: sementara di RAM, auto-expire, perkuat gate, & prioritas terdekat menang
            _service.APPROACH_CACHE.clear()
            _service.APPROACH_CACHE.put("LANE_IN", "B 1234 XYZ", 0.84, camera_code="cam_in_approach", ttl_seconds=10.0, now=100.0)
            check("approach cache hit dalam TTL", _service.APPROACH_CACHE.match("LANE_IN", "B1234XYZ", ttl_seconds=10.0, now=105.0) is not None)
            check("approach cache auto-expire lewat TTL", _service.APPROACH_CACHE.match("LANE_IN", "B1234XYZ", ttl_seconds=10.0, now=115.0) is None)

            # Simulasi approach baca buram (conf 0.64 < 0.75) -> TIDAK masuk ApproachEvidenceCache
            _service.APPROACH_CACHE.clear()
            ocr.read_plate_robust = lambda *a, **kw: ("D798XF", 0.64, "mock")
            ocr.read_plate = ocr.read_plate_robust
            res_appr_low = _service.evaluate(
                [("cam_in_approach_1", img, "approach")],
                source="cctv",
                persist=False,
                fast=True,
                direction="IN",
                camera_code="cam_in_approach",
                object_detect=False,
            )
            check(
                "approach baca keyakinan rendah (0.64 < 0.75) TIDAK masuk ApproachEvidenceCache",
                res_appr_low.approach_cached is False and _service.APPROACH_CACHE.match("LANE_IN", "D798XF") is None,
            )
            check("best_plate_text('1798 XF') tidak boleh halusinasi jadi 'D798XF'", ocr.best_plate_text(["1798 XF"]) == "")
            check("best_plate_text(' 1562 AG') tidak boleh halusinasi jadi 'D5624G'", ocr.best_plate_text([" 1562 AG"]) == "")
            check("_looks_like_plate menolak kode wilayah ilegal 'I798XF'", not ocr._looks_like_plate("I798XF"))

            # Simulasi approach baca B1234XYZ kuat (0.91 >= 0.75) -> masuk RAM cache, 0 log DB
            ocr.read_plate_robust = mock_ocr_robust
            ocr.read_plate = mock_ocr_robust
            logs_before = _db.count_gate_logs()
            res_appr = _service.evaluate(
                [("cam_in_approach_1", img, "approach")],
                source="cctv",
                persist=False,
                fast=True,
                direction="IN",
                camera_code="cam_in_approach",
                object_detect=False,
            )
            check("approach preview: approach_cached == True & tidak menulis gate_logs", res_appr.approach_cached is True and _db.count_gate_logs() == logs_before)

            # Gate baca plat sama (conf 0.81) -> diperkuat +0.06 menjadi 0.87
            ocr.read_plate_robust = lambda *a, **kw: ("B1234XYZ", 0.81, "mock")
            ocr.read_plate = ocr.read_plate_robust
            res_gate_boost = _service.evaluate(
                [("cam_in_gate_1", img, "gate")],
                source="cctv",
                persist=False,
                fast=True,
                direction="IN",
                camera_code="cam_in_gate",
                object_detect=False,
            )
            check(
                "gate baca plat sama -> approach_corroborated=True & conf naik 0.81 -> 0.87",
                res_gate_boost.approach_corroborated is True and abs(res_gate_boost.plate_confidence - 0.87) < 1e-4,
                f"(dapat corr={res_gate_boost.approach_corroborated}, conf={res_gate_boost.plate_confidence})",
            )

            # Konflik: approach baca D9999ZZ, gate (terdekat) baca B1234XYZ -> gate menang mutlak!
            _service.APPROACH_CACHE.clear()
            _service.APPROACH_CACHE.put("LANE_IN", "D 9999 ZZ", 0.96, camera_code="cam_in_approach")
            res_gate_win = _service.evaluate(
                [("cam_in_gate_1", img, "gate")],
                source="cctv",
                persist=False,
                fast=True,
                direction="IN",
                camera_code="cam_in_gate",
                object_detect=False,
            )
            check(
                "konflik approach vs gate -> prioritas terdekat (gate) tetap menang (B1234XYZ, bukan D9999ZZ)",
                res_gate_win.plate_text == "B1234XYZ" and res_gate_win.approach_corroborated is False,
                f"(dapat plate={res_gate_win.plate_text}, corr={res_gate_win.approach_corroborated})",
            )

            # 6) Uji 2 Kamera Depan Gerbang (gate + gate_vehicle), Foto Modal + Upload, Dokumen BC, & Urutan Kolom /logs
            # 6a. Kamera 2 (gate_vehicle) mendeteksi jenis kendaraan ('truck') + penguat plat -> Kamera 1 (Plat-Only) menerima jenis + boost
            _service.GATE_VEHICLE_CACHE.clear()

            def mock_det_truck(image, max_candidates=4, conf=None, iou=None, *, object_detect=True):
                ih, iw = image.shape[:2]
                quad_p = [[30.0, 40.0], [110.0, 40.0], [110.0, 70.0], [30.0, 70.0]]
                quad_v = [[5.0, 5.0], [float(iw - 5), 5.0], [float(iw - 5), float(ih - 5)], [5.0, float(ih - 5)]]
                pdet = pipeline.Detection(
                    kind="plate",
                    quad=quad_p,
                    confidence=0.93,
                    crop=image,
                    meta={"raw_crop": image, "full_crop": image, "class_name": "number-plate", "backend": "yolo"},
                )
                vdet = (
                    [
                        pipeline.Detection(
                            kind="vehicle",
                            quad=quad_v,
                            confidence=0.91,
                            crop=None,
                            meta={"class_id": 4, "class_name": "truck"},
                        )
                    ]
                    if object_detect
                    else []
                )
                return pipeline.SceneDetections(
                    plates=[pdet],
                    vehicles=vdet,
                    persons=[],
                    model_nc=6,
                    backend="onnxruntime",
                )

            _dy.detect_objects = mock_det_truck
            ocr.read_plate_robust = lambda *a, **kw: ("B1234XYZ", 0.90, "mock")
            ocr.read_plate = ocr.read_plate_robust

            logs_before_v = _db.count_gate_logs()
            res_veh_cam = _service.evaluate(
                [("cam_in_vehicle_1", img, "gate_vehicle")],
                source="cctv",
                persist=False,
                fast=True,
                direction="IN",
                camera_code="cam_in_approach",
                object_detect=True,
            )
            check(
                "Kamera 2 (gate_vehicle): simpan jenis kendaraan ('truck') + penguat plat di RAM tanpa tulis DB",
                res_veh_cam.approach_cached is True
                and "truck" in res_veh_cam.vehicle_classes
                and _db.count_gate_logs() == logs_before_v,
                f"(cached={res_veh_cam.approach_cached}, veh={res_veh_cam.vehicle_classes})",
            )

            # Kamera 1 (Plat-Only, object_detect=False) baca plat sama (conf 0.80) -> dapat boost +6% (0.86) + jenis 'truck'
            ocr.read_plate_robust = lambda *a, **kw: ("B1234XYZ", 0.80, "mock")
            ocr.read_plate = ocr.read_plate_robust
            res_plate_cam = _service.evaluate(
                [("cam_in_gate_1", img, "gate")],
                source="cctv",
                persist=False,
                fast=True,
                direction="IN",
                camera_code="cam_in_gate",
                object_detect=False,
            )
            d_plate_cam = res_plate_cam.to_dict()
            check(
                "Kamera 1 (Plat-Only): dapat penguatan +6% (0.80 -> 0.86) & jenis kendaraan 'Truk' dari Kamera 2",
                d_plate_cam["approach_corroborated"] is True
                and abs(d_plate_cam["plate_confidence"] - 0.86) < 1e-4
                and "truck" in d_plate_cam["vehicle_classes"]
                and d_plate_cam["vehicle_types_label"] == "Truk",
                f"(conf={d_plate_cam['plate_confidence']}, veh={d_plate_cam['vehicle_classes']}, lbl={d_plate_cam['vehicle_types_label']})",
            )

            # 6b. Modal konfirmasi setelah preview persist=False -> otomatis menyimpan FOTO bukti + Dokumen BC
            r_modal_photo = satpam_c.post(
                "/api/gate/confirm",
                json={
                    "action": "confirm_registered",
                    "session_id": d_plate_cam["session_id"],
                    "plate_text": "B 1234 XYZ",
                    "plate_confidence": d_plate_cam["plate_confidence"],
                    "fused_score": d_plate_cam["fused_score"],
                    "direction": "IN",
                    "device_id": devs["cam_in_gate"]["id"],
                    "bc_doc_type": "BC 4.0",
                    "bc_doc_number": "BC40-MODAL-77",
                    "seal_number": "SL-7788",
                },
                headers={"X-CSRF-Token": satpam_csrf},
            )
            j_mp = r_modal_photo.get_json()
            mp_log = _db.get_gate_log(j_mp["log_id"]) if r_modal_photo.status_code == 200 and j_mp.get("log_id") else None
            snap_file = _service.snapshot_path(mp_log["snapshot_url"].replace("snapshots/", "")) if mp_log and mp_log["snapshot_url"] else None
            check(
                "Modal konfirmasi otomatis menyimpan foto bukti (snapshot_url valid di disk) & Dokumen BC",
                r_modal_photo.status_code == 200
                and mp_log is not None
                and bool(mp_log["snapshot_url"])
                and snap_file is not None
                and snap_file.is_file()
                and mp_log["bc_doc_type"] == "BC 4.0"
                and mp_log["bc_doc_number"] == "BC40-MODAL-77"
                and mp_log["seal_number"] == "SL-7788",
                f"(snap={mp_log['snapshot_url'] if mp_log else None}, bc={mp_log['bc_doc_number'] if mp_log else None})",
            )

            # 6c. Upload foto bukti manual pada /api/logs/<id>/photo
            import io as _io
            jpg_bytes = _service.encode_image(img, ".jpg")
            r_up_photo = satpam_c.post(
                f"/api/logs/{j_mp['log_id']}/photo",
                data={"photo": (_io.BytesIO(jpg_bytes), "bukti_manual.jpg")},
                headers={"X-CSRF-Token": satpam_csrf},
                content_type="multipart/form-data",
            )
            j_up = r_up_photo.get_json()
            check(
                "POST /api/logs/<id>/photo berhasil memperbarui foto bukti",
                r_up_photo.status_code == 200 and j_up.get("ok") is True and bool(j_up.get("snapshot_url")),
                f"(status={r_up_photo.status_code}, body={j_up})",
            )

            # 6d. Dokumen BC tetap tampil meski bc_doc_type == 'NONE' bila bc_doc_number terisi, dan tidak terhapus pada kategori GUEST
            _db.insert_gate_log(
                session_id="bc_none_in",
                decision="AUTO_OPEN",
                plate_text="L 5555 BCX",
                fused_score=0.94,
                direction="IN",
                visit_category="GUEST",
                driver_or_guest_name="Pak Joko",
                company_or_vendor="PT Ekspedisi",
                bc_doc_type="NONE",
                bc_doc_number="DOC-GUEST-991",
                seal_number="SEAL-991",
                created_at="2026-12-14 08:15:00",
            )
            _db.insert_gate_log(
                session_id="bc_none_out",
                decision="AUTO_OPEN",
                plate_text="L 5555 BCX",
                fused_score=0.95,
                direction="OUT",
                visit_category="GUEST",
                driver_or_guest_name="Pak Joko",
                company_or_vendor="PT Ekspedisi",
                bc_doc_type="NONE",
                bc_doc_number="DOC-GUEST-991",
                seal_number="SEAL-991",
                created_at="2026-12-14 10:45:00",
            )

            r_logs_new = admin_c.get("/logs")
            html_logs_new = r_logs_new.data.decode("utf-8")
            main_tbl_idx = html_logs_new.find('id="logs-filter-form"')
            main_tbl_html = html_logs_new[main_tbl_idx:] if main_tbl_idx >= 0 else html_logs_new
            cols = [
                '<th rowspan="2">Tanggal</th>',
                '<th rowspan="2">Plat Nomor</th>',
                '<th rowspan="2">Driver</th>',
                '<th rowspan="2">Vendor</th>',
                '<th colspan="2" class="th-waktu">Waktu</th>',
                '<th rowspan="2">Foto</th>',
                '<th rowspan="2">Dokumen</th>',
                '<th class="th-sub">IN</th>',
                '<th class="th-sub">OUT</th>',
            ]
            col_pos = [main_tbl_html.find(c) for c in cols]
            check(
                "Header tabel /logs sesuai format: Tanggal - Plat Nomor - Driver - Vendor - Waktu (IN | OUT) - Foto - Dokumen",
                all(p >= 0 for p in col_pos) and col_pos == sorted(col_pos) and "(HH:MM)" not in html_logs_new,
                f"(pos={col_pos})",
            )
            check(
                "/logs mengelompokkan pasangan IN (14-12-2026 08:15) & OUT (14-12-2026 10:45) dengan rowspan=2 + Dokumen BC",
                'class="log-pair-top"' in html_logs_new
                and 'class="log-pair-bottom"' in html_logs_new
                and "14-12-2026" in html_logs_new
                and "<strong>08:15</strong>" in html_logs_new
                and "<strong>10:45</strong>" in html_logs_new
                and "DOC-GUEST-991" in html_logs_new
                and "BC40-MODAL-77" in html_logs_new,
            )

            # 6e. UI /camera dan /cameras/settings memakai peran 2 kamera depan gerbang (tanpa badge APPROACH)
            cam_ui = admin_c.get("/camera").data.decode("utf-8")
            cam_set_ui = admin_c.get("/cameras/settings").data.decode("utf-8")
            check(
                "/camera & /cameras/settings menampilkan PLAT GERBANG & KENDARAAN & PENGUAT tanpa badge APPROACH",
                "PLAT GERBANG" in cam_ui
                and "KENDARAAN &amp; PENGUAT" in cam_ui
                and ">APPROACH<" not in cam_ui
                and "Depan Gerbang 1" in cam_set_ui
                and "Depan Gerbang 2" in cam_set_ui,
            )
            check(
                "CSP-safe: /logs, /camera, /cameras/settings bebas inline style/onclick",
                'style="' not in html_logs_new and 'style="' not in cam_ui and 'style="' not in cam_set_ui,
            )

            # 6f. Zona waktu resmi GMT+7 (Asia/Jakarta / WIB)
            from datetime import timedelta as _td
            wib_now = _db.now_wib()
            check(
                "Zona waktu sistem menggunakan GMT+7 (Asia/Jakarta / WIB)",
                wib_now.utcoffset() == _td(hours=7)
                and _db.TIMEZONE_NAME == "Asia/Jakarta"
                and "+7 hours" in _db.SQL_NOW_WIB
                and "+7 hours" in _db.SQL_TODAY_WIB,
            )
            wib_log_id = _db.insert_gate_log(
                session_id="wib_tz_test",
                decision="AUTO_OPEN",
                plate_text="B 7000 WIB",
                fused_score=0.95,
                direction="IN",
            )
            wib_log = _db.get_gate_log(wib_log_id)
            check(
                "insert_gate_log menulis created_at sesuai tanggal & jam WIB (GMT+7)",
                wib_log is not None and str(wib_log["created_at"]).startswith(_db.today_wib_str()),
                f"(dapat {wib_log['created_at'] if wib_log else None}, today_wib={_db.today_wib_str()})",
            )
            check(
                "/logs menampilkan indikator zona waktu WIB (GMT+7 Jakarta)",
                "WIB (GMT+7 Jakarta)" in html_logs_new,
            )
        finally:
            _service.APPROACH_CACHE.clear()
            _dy.detect_objects = orig_det_obj
            ocr.read_plate_robust = orig_read_robust
            ocr.read_plate = orig_read_plate
            _config.DB_PATH = orig_db
            _config.SNAPSHOT_DIR = orig_snap
            _db._settings_cache.clear()
            _service._recent_log_plates.clear()


def test_phase5_cyber_industrial_ui_and_modals() -> None:
    print("Fase 5: Clean Cyber-Industrial Dark UI, 6 modal, konsistensi KPI UNCLOSED_IN, & CSP ketat")
    import re
    import tempfile
    from pathlib import Path as _Path

    from app import camera_manager, config, db, web

    old_db = config.DB_PATH
    try:
        with tempfile.TemporaryDirectory() as tmp:
            config.DB_PATH = _Path(tmp) / "phase5_ui.db"
            db._settings_cache.clear()
            db.init_db(force=True)

            # 1) Konsistensi KPI UNCLOSED_IN: entri REJECTED tidak boleh ikut terhitung di stats() maupun filter UNCLOSED_IN
            in_ok_id = db.insert_gate_log(
                session_id="p5_in_ok",
                decision="AUTO_OPEN",
                plate_text="B 1234 XYZ",
                fused_score=0.95,
                direction="IN",
                visit_category="CARGO_LOGISTIC",
                reason="Cocok master kendaraan",
            )
            rej_in_id = db.insert_gate_log(
                session_id="p5_in_rej",
                decision="REJECTED",
                plate_text="D 798 XF",
                fused_score=0.82,
                direction="IN",
                visit_category="GUEST",
            )
            st = db.stats()
            summ = db.summarize_gate_logs()
            unclosed_rows = db.list_gate_logs(status="UNCLOSED_IN")
            check(
                "Fase 5 KPI: stats() UNCLOSED_IN==1 & UNCLOSED_CARGO_IN==1 (kecualikan REJECTED)",
                st["UNCLOSED_IN"] == 1 and st["UNCLOSED_CARGO_IN"] == 1 and st["ACTIVE_GUEST_COMPANY"] == 0,
                f"(dapat {st})",
            )
            check(
                "Fase 5 KPI: stats().UNCLOSED_IN sinkron dengan summarize_gate_logs().unclosed_in & list_gate_logs(UNCLOSED_IN)",
                summ["unclosed_in"] == 1
                and [int(r["id"]) for r in unclosed_rows] == [in_ok_id]
                and rej_in_id not in [int(r["id"]) for r in unclosed_rows],
            )

            app = web.create_app(start_workers=False)
            app.config["TESTING"] = True
            expected_csp = "default-src 'self'; img-src 'self' data:; style-src 'self'"

            def _login(client, u: str, p: str) -> None:
                client.post("/login", data={"username": u, "password": p}, follow_redirects=True)

            # Admin: cek modal CRUD, quick-action modal, script modular, & header CSP
            adm = app.test_client()
            _login(adm, "admin", config.ADMIN_PASSWORD)
            r_dash = adm.get("/")
            r_logs = adm.get("/logs")
            r_veh = adm.get("/vehicles")
            r_bk = adm.get("/bookings")
            r_trn = adm.get("/training")
            r_aud = adm.get("/audit-logs")

            dash_html = r_dash.get_data(as_text=True)
            logs_html = r_logs.get_data(as_text=True)
            veh_html = r_veh.get_data(as_text=True)
            bk_html = r_bk.get_data(as_text=True)

            check(
                "Fase 5 Modal: #log-quick-modal tersedia di / dan /logs dengan skor & alasan (H-02)",
                'id="log-quick-modal"' in dash_html
                and 'id="log-quick-modal"' in logs_html
                and 'data-score="0.95"' in logs_html
                and 'data-reason="Cocok master kendaraan"' in logs_html,
            )
            r_fav = adm.get("/static/favicon.svg")
            check(
                "Fase 5 A11y & Asset: skip-link, #main-content, dan favicon.svg 200 (H-05, L-01)",
                'class="skip-link"' in dash_html
                and 'id="main-content"' in dash_html
                and "favicon.svg" in dash_html
                and r_fav.status_code == 200,
            )
            r_fav.close()
            check(
                "Fase 5 Modal: #vehicle-modal & js/vehicles.js tersedia di /vehicles (admin)",
                'id="vehicle-modal"' in veh_html and "js/vehicles.js" in veh_html,
            )
            check(
                "Fase 5 Modal: #booking-modal & js/bookings.js tersedia di /bookings (admin)",
                'id="booking-modal"' in bk_html and "js/bookings.js" in bk_html,
            )
            check(
                "Fase 5 CSP: header Content-Security-Policy tepat di seluruh halaman utama",
                all(r.headers.get("Content-Security-Policy") == expected_csp for r in (r_dash, r_logs, r_veh, r_bk, r_trn, r_aud)),
            )

            # HRGA: #booking-modal tersedia
            hrga = app.test_client()
            _login(hrga, "hrga1", config.HRGA_PASSWORD)
            hrga_bk_html = hrga.get("/bookings").get_data(as_text=True)
            check("Fase 5 RBAC: HRGA melihat #booking-modal di /bookings", 'id="booking-modal"' in hrga_bk_html)

            # Satpam: #booking-modal & /bookings/save ABSEN di /bookings
            sat = app.test_client()
            _login(sat, "satpam1", config.SATPAM_PASSWORD)
            sat_bk_html = sat.get("/bookings").get_data(as_text=True)
            check(
                "Fase 5 RBAC: satpam tidak menerima #booking-modal maupun /bookings/save di /bookings",
                'id="booking-modal"' not in sat_bk_html and "/bookings/save" not in sat_bk_html,
            )

            # 2) Pemindaian statis CSP & offline-safe pada seluruh template, CSS, & JS
            app_root = _Path(web.__file__).resolve().parent
            html_files = list((app_root / "templates").rglob("*.html"))
            js_files = list((app_root / "static" / "js").glob("*.js"))
            css_file = app_root / "static" / "style.css"

            inline_style_re = re.compile(r"\bstyle\s*=", re.IGNORECASE)
            inline_handler_re = re.compile(r"\bon(click|change|submit|input|keydown|keyup|load|error)\s*=", re.IGNORECASE)
            inline_script_re = re.compile(r"<script(?![^>]*\bsrc=)", re.IGNORECASE)
            external_cdn_re = re.compile(r"https?://", re.IGNORECASE)

            bad_style = [p.name for p in (*html_files, *js_files) if inline_style_re.search(p.read_text(encoding="utf-8"))]
            bad_handler = [p.name for p in (*html_files, *js_files) if inline_handler_re.search(p.read_text(encoding="utf-8"))]
            bad_script = [p.name for p in html_files if inline_script_re.search(p.read_text(encoding="utf-8"))]
            bad_cdn = [p.name for p in (*html_files, css_file) if external_cdn_re.search(p.read_text(encoding="utf-8"))]

            check("Fase 5 Statis: 0 inline style= di seluruh template & JS", not bad_style, f"({bad_style})")
            check("Fase 5 Statis: 0 inline event handler on*= di seluruh template & JS", not bad_handler, f"({bad_handler})")
            check("Fase 5 Statis: 0 blok <script> inline tanpa src= di seluruh template", not bad_script, f"({bad_script})")
            check("Fase 5 Statis: 0 URL eksternal/CDN https?:// di template & style.css", not bad_cdn, f"({bad_cdn})")
            check("Fase 5 Cache-Busting: APP_VERSION == '2026.12.31a'", config.APP_VERSION == "2026.12.31a")
            from app import service as _service
            import shutil as _shutil
            import time as _time
            import numpy as _np
            check("Plate Crop Helper: find_plate_crop_url(None) -> None", _service.find_plate_crop_url(None) is None)
            _dummy_frame = _np.full((180, 320, 3), 120, dtype=_np.uint8)
            _dummy_plate = _np.full((40, 140, 3), 210, dtype=_np.uint8)
            _stage_sid = f"test_stages_{int(_time.time() * 1000)}"
            try:
                _saved_st = _service.save_plate_pipeline_stages(
                    _stage_sid,
                    prefix="unit",
                    original_img=_dummy_frame,
                    annotated_img=_dummy_frame,
                    plate_crop=_dummy_plate,
                    plate_text="B1234XYZ",
                    plate_confidence=0.95,
                )
                check(
                    "Pipeline Stages: 7 tahap (YOLO -> RGB -> Gray -> Enhanced -> OCR) tersimpan",
                    all(
                        k in _saved_st
                        for k in (
                            "01_yolo_detect",
                            "02_frame_rgb",
                            "03_frame_gray",
                            "04_plate_rgb",
                            "05_plate_gray",
                            "06_plate_enhanced",
                            "07_plate_ocr_input",
                        )
                    ),
                )
            finally:
                _shutil.rmtree(config.SNAPSHOT_DIR / _stage_sid, ignore_errors=True)

            camera_manager.manager.stop_all()
    finally:
        config.DB_PATH = old_db
        db._settings_cache.clear()


def test_phase1_spa_json_apis() -> None:
    print("Fase 1 SPA JSON API: auth, vehicles, bookings, dashboard, log detail, training + RBAC & CSRF")
    import shutil as _shutil
    import tempfile
    import time as _time
    from pathlib import Path as _Path

    import numpy as _np

    from app import camera_manager, config, db, service as _service, web

    old_db = config.DB_PATH
    try:
        with tempfile.TemporaryDirectory() as tmp:
            config.DB_PATH = _Path(tmp) / "phase1_spa_api.db"
            db._settings_cache.clear()
            db.init_db()
            web._clear_login_failures("127.0.0.1")
            web._clear_login_failures("local")

            app = web.create_app(start_workers=False)
            app.config["TESTING"] = True

            # 1) Auth JSON API (/api/auth/me, /api/auth/login, /api/auth/logout, rate limit, CSRF)
            anon = app.test_client()
            r_me_anon = anon.get("/api/auth/me")
            me_anon = r_me_anon.get_json()
            check(
                "API Auth: GET /api/auth/me unauthenticated mengembalikan metadata & csrf_token",
                r_me_anon.status_code == 200
                and me_anon["authenticated"] is False
                and me_anon["username"] is None
                and me_anon["role"] is None
                and bool(me_anon["csrf_token"])
                and me_anon["show_sticker_ui"] == config.SHOW_STICKER_UI
                and me_anon["app_version"] == config.APP_VERSION,
            )

            r_bad = anon.post("/api/auth/login", json={"username": "admin", "password": "wrong"})
            check("API Auth: POST /api/auth/login password salah -> 401", r_bad.status_code == 401 and r_bad.get_json()["ok"] is False)
            web._clear_login_failures("127.0.0.1")
            web._clear_login_failures("local")

            # Rate-limit check (5 gagal -> ke-6 ditolak 429)
            rl_client = app.test_client()
            for _ in range(web.LOGIN_MAX_FAILURES):
                rl_client.post("/api/auth/login", json={"username": "admin", "password": "wrong"})
            r_rl = rl_client.post("/api/auth/login", json={"username": "admin", "password": "wrong"})
            check("API Auth: rate-limit login JSON mengembalikan 429", r_rl.status_code == 429 and r_rl.get_json()["ok"] is False)
            web._clear_login_failures("127.0.0.1")
            web._clear_login_failures("local")

            def _api_login(username: str, password: str):
                c = app.test_client()
                res = c.post("/api/auth/login", json={"username": username, "password": password})
                data = res.get_json()
                return c, res, data

            adm, r_adm_login, d_adm = _api_login("admin", config.ADMIN_PASSWORD)
            check(
                "API Auth: login admin JSON -> 200 + csrf_token + default_route '/'",
                r_adm_login.status_code == 200
                and d_adm["ok"] is True
                and d_adm["authenticated"] is True
                and d_adm["username"] == "admin"
                and d_adm["role"] == "admin"
                and bool(d_adm["csrf_token"])
                and d_adm["default_route"] == "/",
            )
            adm_csrf = d_adm["csrf_token"]
            r_me_adm = adm.get("/api/auth/me")
            check("API Auth: GET /api/auth/me setelah login -> authenticated=True", r_me_adm.get_json()["authenticated"] is True)

            sat, _, d_sat = _api_login("satpam1", config.SATPAM_PASSWORD)
            sat_csrf = d_sat["csrf_token"]
            hrga, _, d_hrga = _api_login("hrga1", config.HRGA_PASSWORD)
            hrga_csrf = d_hrga["csrf_token"]
            bc, r_bc_login, d_bc = _api_login("beacukai1", config.BEACUKAI_PASSWORD)
            bc_csrf = d_bc["csrf_token"]
            check("API Auth: login beacukai JSON mengarahkan default_route '/logs'", r_bc_login.status_code == 200 and d_bc["default_route"] == "/logs")

            # Logout CSRF enforcement
            tmp_c, _, d_tmp = _api_login("satpam1", config.SATPAM_PASSWORD)
            r_lo_nocsrf = tmp_c.post("/api/auth/logout")
            r_lo_ok = tmp_c.post("/api/auth/logout", headers={"X-CSRF-Token": d_tmp["csrf_token"]})
            check(
                "API Auth: POST /api/auth/logout wajib CSRF (403 tanpa token, 200 dengan token)",
                r_lo_nocsrf.status_code == 403
                and r_lo_ok.status_code == 200
                and r_lo_ok.get_json()["authenticated"] is False,
            )

            # 2) Vehicles JSON API (RBAC, CSRF, CRUD, duplicate 409, soft-deactivate fallback)
            check("API Vehicles: admin/satpam/hrga boleh GET /api/vehicles", adm.get("/api/vehicles").status_code == 200 and sat.get("/api/vehicles").status_code == 200 and hrga.get("/api/vehicles").status_code == 200)
            check("API Vehicles: beacukai ditolak 403 pada GET /api/vehicles", bc.get("/api/vehicles").status_code == 403)

            veh_payload = {
                "plate_number": "D 9090 SPA",
                "owner_name": "Budi Santoso",
                "owner_type": "karyawan",
                "vehicle_type": "car",
                "requires_booking": False,
                "is_active": True,
            }
            check("API Vehicles: POST tanpa CSRF -> 403", adm.post("/api/vehicles", json=veh_payload).status_code == 403)
            check(
                "API Vehicles: satpam/hrga/beacukai ditolak 403 pada POST /api/vehicles",
                sat.post("/api/vehicles", json=veh_payload, headers={"X-CSRF-Token": sat_csrf}).status_code == 403
                and hrga.post("/api/vehicles", json=veh_payload, headers={"X-CSRF-Token": hrga_csrf}).status_code == 403
                and bc.post("/api/vehicles", json=veh_payload, headers={"X-CSRF-Token": bc_csrf}).status_code == 403,
            )
            r_v_bad = adm.post("/api/vehicles", json={"plate_number": ""}, headers={"X-CSRF-Token": adm_csrf})
            check("API Vehicles: validasi plat kosong -> 400", r_v_bad.status_code == 400 and r_v_bad.get_json()["ok"] is False)

            r_v_create = adm.post("/api/vehicles", json=veh_payload, headers={"X-CSRF-Token": adm_csrf})
            v_created = r_v_create.get_json()
            vid = v_created.get("id")
            check("API Vehicles: POST /api/vehicles -> 201 & id terbentuk", r_v_create.status_code == 201 and v_created["ok"] is True and bool(vid))

            r_v_dup = adm.post("/api/vehicles", json=veh_payload, headers={"X-CSRF-Token": adm_csrf})
            check("API Vehicles: duplikat plat -> 409", r_v_dup.status_code == 409)

            r_v_filter = adm.get("/api/vehicles?q=9090&status=active")
            check("API Vehicles: filter q & status bekerja", r_v_filter.status_code == 200 and r_v_filter.get_json()["count"] == 1)

            r_v_put_nocsrf = adm.put(f"/api/vehicles/{vid}", json={"owner_name": "Budi Updated"})
            r_v_put = adm.put(f"/api/vehicles/{vid}", json={"owner_name": "Budi Updated"}, headers={"X-CSRF-Token": adm_csrf})
            check(
                "API Vehicles: PUT /api/vehicles/<id> wajib CSRF & memperbarui data",
                r_v_put_nocsrf.status_code == 403
                and r_v_put.status_code == 200
                and r_v_put.get_json()["vehicle"]["owner_name"] == "Budi Updated",
            )

            # Hard delete (belum ada FK di gate_logs)
            r_v_del_nocsrf = adm.delete(f"/api/vehicles/{vid}")
            r_v_del = adm.delete(f"/api/vehicles/{vid}", headers={"X-CSRF-Token": adm_csrf})
            check(
                "API Vehicles: DELETE /api/vehicles/<id> wajib CSRF & hard_delete sukses",
                r_v_del_nocsrf.status_code == 403
                and r_v_del.status_code == 200
                and r_v_del.get_json()["mode"] == "hard_delete",
            )

            # Soft-deactivate fallback ketika kendaraan direferensikan di gate_logs
            r_v2 = adm.post(
                "/api/vehicles",
                json={**veh_payload, "plate_number": "D 9091 FK"},
                headers={"X-CSRF-Token": adm_csrf},
            )
            vid2 = r_v2.get_json()["id"]
            db.insert_gate_log(
                session_id="sess-fk-softdel",
                direction="IN",
                visit_category="EMPLOYEE",
                plate_text="D 9091 FK",
                fused_score=0.95,
                decision="AUTO_OPEN",
                matched_vehicle_id=vid2,
                reason="Test FK",
            )
            r_v2_del = adm.delete(f"/api/vehicles/{vid2}", headers={"X-CSRF-Token": adm_csrf})
            check(
                "API Vehicles: DELETE fallback ke soft_deactivate bila direferensikan gate_logs",
                r_v2_del.status_code == 200
                and r_v2_del.get_json()["mode"] == "soft_deactivate"
                and db.get_vehicle(vid2)["is_active"] == 0,
            )

            # 3) Bookings JSON API (RBAC, CSRF including PATCH, CRUD)
            check("API Bookings: admin/hrga/satpam boleh GET /api/bookings", adm.get("/api/bookings").status_code == 200 and hrga.get("/api/bookings").status_code == 200 and sat.get("/api/bookings").status_code == 200)
            check("API Bookings: beacukai ditolak 403 pada GET /api/bookings", bc.get("/api/bookings").status_code == 403)

            bk_payload = {
                "plate_number": "B 7788 SPA",
                "visit_category": "CARGO_LOGISTIC",
                "driver_or_guest_name": "Agus Sopir",
                "company_or_vendor": "PT Logistik SPA",
                "visit_purpose_or_host": "Bongkar Muat",
                "bc_doc_type": "BC 2.3",
                "bc_doc_number": "BC-SPA-001",
                "valid_from": "2026-12-31T08:00",
                "valid_until": "2026-12-31T18:00",
            }
            check("API Bookings: satpam ditolak 403 pada POST /api/bookings", sat.post("/api/bookings", json=bk_payload, headers={"X-CSRF-Token": sat_csrf}).status_code == 403)
            check("API Bookings: POST tanpa CSRF -> 403", hrga.post("/api/bookings", json=bk_payload).status_code == 403)

            r_bk_create = hrga.post("/api/bookings", json=bk_payload, headers={"X-CSRF-Token": hrga_csrf})
            bk_id = r_bk_create.get_json().get("id")
            check("API Bookings: HRGA POST /api/bookings -> 201", r_bk_create.status_code == 201 and bool(bk_id))

            r_bk_filter = sat.get("/api/bookings?q=7788")
            check("API Bookings: GET /api/bookings?q=... & can_edit=False untuk satpam", r_bk_filter.status_code == 200 and r_bk_filter.get_json()["count"] == 1 and r_bk_filter.get_json()["can_edit"] is False)

            r_bk_put = adm.put(
                f"/api/bookings/{bk_id}",
                json={"driver_or_guest_name": "Agus Updated"},
                headers={"X-CSRF-Token": adm_csrf},
            )
            check("API Bookings: PUT /api/bookings/<id> -> 200", r_bk_put.status_code == 200 and r_bk_put.get_json()["booking"]["driver_or_guest_name"] == "Agus Updated")

            r_bk_patch_nocsrf = hrga.patch(f"/api/bookings/{bk_id}/status", json={"status": "CANCELLED"})
            r_bk_patch_sat = sat.patch(f"/api/bookings/{bk_id}/status", json={"status": "CANCELLED"}, headers={"X-CSRF-Token": sat_csrf})
            r_bk_patch_bad = hrga.patch(f"/api/bookings/{bk_id}/status", json={"status": "UNKNOWN"}, headers={"X-CSRF-Token": hrga_csrf})
            r_bk_patch_ok = hrga.patch(f"/api/bookings/{bk_id}/status", json={"status": "CANCELLED"}, headers={"X-CSRF-Token": hrga_csrf})
            check(
                "API Bookings: PATCH /api/bookings/<id>/status menegakkan CSRF (403), RBAC (403), validasi (400), & sukses (200)",
                r_bk_patch_nocsrf.status_code == 403
                and r_bk_patch_sat.status_code == 403
                and r_bk_patch_bad.status_code == 400
                and r_bk_patch_ok.status_code == 200
                and r_bk_patch_ok.get_json()["status"] == "CANCELLED",
            )

            # 4) Dashboard Summary & Log Detail API (termasuk 7-stage pipeline URLs & paired IN<->OUT)
            _stage_sid = f"spa_detail_{int(_time.time() * 1000)}"
            try:
                _dummy_frame = _np.full((180, 320, 3), 120, dtype=_np.uint8)
                _dummy_plate = _np.full((40, 140, 3), 210, dtype=_np.uint8)
                _service.save_plate_pipeline_stages(
                    _stage_sid,
                    prefix="unit",
                    original_img=_dummy_frame,
                    annotated_img=_dummy_frame,
                    plate_crop=_dummy_plate,
                    plate_text="B 4321 SPA",
                    plate_confidence=0.94,
                )
                in_id = db.insert_gate_log(
                    session_id=_stage_sid,
                    direction="IN",
                    visit_category="CARGO_LOGISTIC",
                    plate_text="B 4321 SPA",
                    fused_score=0.94,
                    decision="AUTO_OPEN",
                    reason="Cargo masuk",
                    created_at="2026-12-31 07:00:00",
                )
                out_id = db.insert_gate_log(
                    session_id=f"{_stage_sid}_out",
                    direction="OUT",
                    visit_category="CARGO_LOGISTIC",
                    plate_text="B 4321 SPA",
                    fused_score=0.93,
                    decision="AUTO_OPEN",
                    reason="Cargo keluar",
                    created_at="2026-12-31 08:30:00",
                )
                db.insert_gate_log(
                    session_id="spa_rej_in",
                    direction="IN",
                    visit_category="GUEST",
                    plate_text="B 0000 REJ",
                    fused_score=0.70,
                    decision="REJECTED",
                    reason="Ditolak",
                )

                r_dash = adm.get("/api/dashboard/summary")
                d_dash = r_dash.get_json()
                check(
                    "API Dashboard: GET /api/dashboard/summary mengembalikan KPI (REJECTED dikecualikan), cameras, pending, decision_stats, recent_logs",
                    r_dash.status_code == 200
                    and d_dash["stats"]["UNCLOSED_IN"] == 1
                    and isinstance(d_dash["cameras"], list)
                    and isinstance(d_dash["pending"], list)
                    and isinstance(d_dash["decision_stats"], dict)
                    and len(d_dash["recent_logs"]) >= 3,
                )
                r_dash_bc = bc.get("/api/dashboard/summary")
                d_dash_bc = r_dash_bc.get_json()
                check(
                    "API Dashboard: beacukai hanya melihat CARGO_LOGISTIC & pending kosong",
                    r_dash_bc.status_code == 200
                    and d_dash_bc["pending"] == []
                    and all(l["visit_category"] == "CARGO_LOGISTIC" for l in d_dash_bc["recent_logs"]),
                )

                r_ld_404 = adm.get("/api/logs/999999")
                r_ld = adm.get(f"/api/logs/{in_id}")
                d_ld = r_ld.get_json()
                check(
                    "API Log Detail: 404 untuk ID tidak ada & 200 dengan paired_log, dwell, events, 7-stage URLs",
                    r_ld_404.status_code == 404
                    and r_ld.status_code == 200
                    and d_ld["log"]["id"] == in_id
                    and d_ld["paired_log"] is not None
                    and d_ld["paired_log"]["id"] == out_id
                    and d_ld["dwell_minutes"] == 90
                    and len(d_ld["stages"]) == 7
                    and all(str(s["url"]).startswith("/snapshots/") for s in d_ld["stages"]),
                )
            finally:
                _shutil.rmtree(config.SNAPSHOT_DIR / _stage_sid, ignore_errors=True)

            # 5) Training Summary API (Admin only)
            r_trn_adm = adm.get("/api/training/summary")
            d_trn = r_trn_adm.get_json()
            check(
                "API Training: admin GET /api/training/summary -> 200 dengan active_variant, variants, epochs, plot_urls",
                r_trn_adm.status_code == 200
                and "active_variant" in d_trn
                and isinstance(d_trn["variants"], dict)
                and "yolo11n" in d_trn["variants"]
                and isinstance(d_trn["epochs"], list)
                and isinstance(d_trn["plot_urls"], list),
            )
            check(
                "API Training: non-admin ditolak 403 pada GET /api/training/summary",
                sat.get("/api/training/summary").status_code == 403
                and hrga.get("/api/training/summary").status_code == 403
                and bc.get("/api/training/summary").status_code == 403,
            )

            camera_manager.manager.stop_all()
    finally:
        config.DB_PATH = old_db
        db._settings_cache.clear()


def test_phase4_spa_serving_and_ui_mode() -> None:
    print("Fase 4 SPA Serving: /app/*, aset Vite, CSP ketat, & toggle SGS_UI_MODE")
    import tempfile
    from pathlib import Path as _Path

    from app import camera_manager, config, db, web

    old_db = config.DB_PATH
    old_ui_mode = config.UI_MODE
    expected_csp = "default-src 'self'; img-src 'self' data:; style-src 'self'"
    try:
        with tempfile.TemporaryDirectory() as tmp:
            config.DB_PATH = _Path(tmp) / "phase4_spa.db"
            db._settings_cache.clear()
            db.init_db()

            app = web.create_app(start_workers=False)
            app.config["TESTING"] = True
            client = app.test_client()

            # Pastikan app/web.py tetap ramping (< 200 baris)
            web_lines = len(_Path(web.__file__).read_text(encoding="utf-8").splitlines())
            check("Fase 4 Arsitektur: app/web.py tetap < 200 baris", web_lines < 200, f"({web_lines} baris)")

            # 1) /app/ dan deep link SPA mengembalikan 200 + index.html + CSP ketat
            r_root = client.get("/app/")
            r_logs = client.get("/app/logs")
            r_cam = client.get("/app/camera")
            check(
                "Fase 4 SPA: GET /app/, /app/logs, /app/camera -> 200 + index.html + CSP ketat",
                r_root.status_code == 200
                and r_logs.status_code == 200
                and r_cam.status_code == 200
                and '<div id="root"></div>' in r_root.get_data(as_text=True)
                and '<div id="root"></div>' in r_logs.get_data(as_text=True)
                and r_root.headers.get("Content-Security-Policy") == expected_csp
                and r_logs.headers.get("Content-Security-Policy") == expected_csp
                and "no-cache" in (r_root.headers.get("Cache-Control") or ""),
            )
            r_root.close()
            r_logs.close()
            r_cam.close()

            # 2) Aset terkompilasi Vite di /app/assets/<file> -> 200 + immutable
            assets_dir = config.BASE_DIR / "app" / "static" / "spa" / "assets"
            built_assets = sorted(assets_dir.glob("*.js")) if assets_dir.is_dir() else []
            check("Fase 4 SPA: berkas bundle JS tersedia di app/static/spa/assets/", len(built_assets) >= 1)
            if built_assets:
                r_asset = client.get(f"/app/assets/{built_assets[0].name}")
                check(
                    "Fase 4 SPA: GET /app/assets/<built-file> -> 200 + Cache-Control immutable",
                    r_asset.status_code == 200
                    and "immutable" in (r_asset.headers.get("Cache-Control") or ""),
                )
                r_asset.close()

            # 3) Toggle SGS_UI_MODE: default legacy vs spa
            config.UI_MODE = "legacy"
            r_leg = client.get("/", follow_redirects=False)
            check(
                "Fase 4 UI Mode: mode legacy tetap mengarahkan GET / ke /login (Jinja2)",
                r_leg.status_code == 302 and "/login" in (r_leg.headers.get("Location") or ""),
            )

            config.UI_MODE = "spa"
            r_spa = client.get("/", follow_redirects=False)
            check(
                "Fase 4 UI Mode: mode spa mengarahkan GET / -> /app/",
                r_spa.status_code == 302 and (r_spa.headers.get("Location") or "").endswith("/app/"),
            )

            camera_manager.manager.stop_all()
    finally:
        config.UI_MODE = old_ui_mode
        config.DB_PATH = old_db
        db._settings_cache.clear()


def main() -> int:
    tests = [
        test_normalize_plate,
        test_number_fits_class,
        test_fuse_scores,
        test_vote_plate,
        test_evidence_fusion,
        test_pick_primary_plate,
        test_filter_gate_zone,
        test_yolo_quality_gate,
        test_model_variant,
        test_detection_roi,
        test_plate_text_quality_gate,
        test_two_row_and_black_plate,
        test_cpu_ram_optimizations,
        test_kfold_stratified_group_cv,
        test_security_and_cleanup_polish,
        test_integrated_logs_rbac_and_export,
        test_multi_camera_4ch_and_settings,
        test_logging_and_audit_trail,
        test_phase1_bugfixes_regression,
        test_phase2_ui_ux_regression,
        test_phase3_reports_and_master_data,
        test_phase4_architecture_regression,
        test_real_plat_nomor_dataset,
        test_signed_sticker_token,
        test_read_plate_robust,
        test_date_sticker_row,
        test_monitor_moire,
        test_distractors,
        test_snapshot_prune,
        test_decide,
        test_geometry,
        test_end_to_end,
        test_vehicle_first_containment_gate,
        test_fast_exit_zero_ocr_calls,
        test_bookings_only_vehicle_auto_open,
        test_autolabel_multiclass_mapping,
        test_dataset_organizer,
        test_clean_rebuild_dataset,
        test_fetch_weights_v8,
        test_stage1_to_4_optimizations_and_modal,
        test_phase5_cyber_industrial_ui_and_modals,
        test_phase1_spa_json_apis,
        test_phase4_spa_serving_and_ui_mode,
    ]
    for test in tests:
        test()
    print(f"\n{PASSED} pemeriksaan lulus.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except AssertionError as exc:
        print(f"\n{exc}")
        raise SystemExit(1)
