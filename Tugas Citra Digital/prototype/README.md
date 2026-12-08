# Smart Gate System — Prototype (`Tugas Citra Digital/prototype`)

Prototipe aplikasi **Smart Gate System** berbasis Flask, Ultralytics **YOLOv8n / YOLOv11n**, dan **PaddleOCR / EasyOCR** dengan parser struktur **TNKB & NRKB sesuai Peraturan Kepolisian (Perpol) Nomor 7 Tahun 2021**.

---

## 1. Benchmark Model Detektor & OCR (v7 Multi-Domain Fold 0 — 70 Epoch)

Kedua model dilatih di Google Colab (GPU Tesla T4, **70 epoch**, `cls=0.7`, `hsv_v=0.55`, `degrees=10.0`, `perspective=0.0006`, `fliplr=0.0`, `seed=42`) menggunakan **5-Fold Stratified Group Cross-Validation (Fold 0: ~3.259 citra train : ~807 citra val multi-domain dengan anti-leakage `dHash` 64-bit + SHA-256)** dan regularisasi anti-degradasi (`ANTI_DEGRADATION_HYPS`):

| Metrik Evaluasi | YOLOv8n (`smartgate-colab-v7-yolov8n`) | YOLOv11n (`smartgate-colab-v7-yolo11n`) | Selisih / Keterangan |
| :--- | ---: | ---: | :--- |
| **Epoch & Durasi Training** | `70 epoch` (`4.266,81 dtk`) | `70 epoch` (`4.633,10 dtk`) | Y11n ~6 menit lebih lama saat training |
| **Ukuran Bobot (`best.pt` / `best.onnx`)** | `6,18 MB` / `12,18 MB` | **`5,23 MB` / `10,17 MB`** | **Y11n 16,5% lebih kecil (ONNX)** |
| **Validation mAP@50** | `0,8387` (`83,87%`) | **`0,8611` (`86,11%`)** | **+2,23 pp lebih tinggi** |
| **Validation mAP@50-95** | `0,5670` (`56,70%`) | **`0,5727` (`57,27%`)** | **+0,57 pp lebih tinggi** |
| **Test mAP@50 (84 gambar)** | `0,9369` (`93,69%`) | **`0,9647` (`96,47%`)** | **+2,78 pp lebih tinggi** |
| **Test mAP@50-95 (84 gambar)** | `0,5969` (`59,69%`) | **`0,6053` (`60,53%`)** | **+0,84 pp lebih tinggi** |
| **Confusion Matrix (TP / FP / FN)** | `177 / 24 / 45` | **`180 / 21 / 42`** | **Y11n deteksi lebih tinggi, miss & false alarm lebih rendah** |
| **ONNX CPU Avg Latency (1 thread)** | `113,14 ms` | **`91,57 ms`** | **19,1% lebih cepat (-21,57 ms)** |
| **ONNX CPU P95 Latency (1 thread)** | `156,49 ms` | **`105,84 ms`** | **32,4% lebih cepat (-50,65 ms)** |
| **OCR Valid Format Rate (EasyOCR Colab)** | `72,81%` (`83/114`) | `70,09%` (`82/117`) | Y11n menangkap 3 plat tambahan (117 vs 114) |
| **End-to-End Latency (EasyOCR Colab)** | `96,37 ms` (`P95: 184,24 ms`) | `103,45 ms` (`P95: 194,32 ms`) | Bottleneck di EasyOCR Colab (bukan PaddleOCR produksi) |
| **Status Target KPI (0.98)** | `detector_target_met: false` | `detector_target_met: false` | `production_kpi_status: NOT_CLAIMED` |

> **Catatan:** Benchmark OCR di Colab menggunakan **EasyOCR**, sedangkan aplikasi produksi CPU-only menjalankan **Python + Flask + Waitress (`--prod`) + SQLite WAL + `YOLOv11n` `best.onnx` + PaddleOCR (`PP-OCRv6_medium_rec`) + parser Perpol No. 7 Tahun 2021**.

### Penempatan Bobot Model (`runs/detect/` & `smartgate-artifacts-*/`)

Aplikasi secara otomatis menggunakan bobot hasil training **v7** (`YOLO_MODEL_PATH` di [`app/config.py`](app/config.py) dan `VARIANTS` / `ONNX_VARIANTS` / `ARTIFACT_FALLBACKS` di [`app/detect_yolo.py`](app/detect_yolo.py)) dengan default produksi **`yolo11n`** dan prioritas **`best.onnx`** murni (`SGS_USE_ONNX=1`, berjalan via `onnxruntime` dengan `ORT_ENABLE_ALL` tanpa memuat PyTorch sehingga bebas konflik DLL Windows dengan PaddlePaddle) serta fallback mulus ke `best.pt`:
1. `runs/detect/smartgate-colab-v7-yolo11n/weights/best.onnx` / `best.pt` (atau langsung dari `../../smartgate-artifacts-Y11N/`) — **default produksi**
2. `runs/detect/smartgate-colab-v7-yolov8n/weights/best.onnx` / `best.pt` (atau langsung dari `../../smartgate-artifacts-Y8N/`)

Untuk menyalin bobot beserta `evaluation_summary.json`, `results.csv`, dan `confusion_matrix.png` dari folder/ZIP artefak Colab di root repositori (`smartgate-artifacts-Y11N` dan `smartgate-artifacts-Y8N`), jalankan:

```powershell
python tools\fetch_weights.py
```

Varian model aktif (`yolo11n` atau `yolov8n`) dapat diganti langsung saat runtime melalui halaman **`/training`** atau variabel lingkungan `SGS_YOLO_VARIANT=yolo11n`.

---

## 2. Menjalankan Aplikasi, Docker & Pengujian

```powershell
# 1. Salin template env & ubah password sebelum deployment jaringan
copy .env.example .env

# 2. Jalankan server prototipe (lokal / produksi Waitress / Docker Compose)
python run.py
python run.py --prod --host 0.0.0.0 --port 5000
docker compose up -d --build

# 3. Jalankan suite regresi otomatis (301 pemeriksaan)
python tests\test_pipeline.py
```

Fitur operasional utama pada prototipe saat ini:
- **Multi-Kamera 4CH (`/camera` & `/cameras/settings`)**: 2 kamera `IN` + 2 kamera `OUT` (Hybrid RTSP + Webcam WebRTC), kalibrasi ROI drag-select visual + sinkronisasi otomatis `direction → lane_id`, *Test Stream*, *hot-reload*, cache *motion gate* tanpa polling DB di loop RTSP, dan opsi *Auto-simpan log bila plat valid terbaca*.
- **Filter Skor Minimum Log & Daftar Kendaraan di Dalam (`/logs`)**: Deteksi dengan skor fusi di bawah `60%` (`SGS_MIN_LOG_SCORE=0.60`) otomatis tidak ditulis ke `gate_logs`; halaman `/logs` dilengkapi panel lipat **Kendaraan Sedang di Dalam Area** (durasi real-time + Export CSV Di Dalam) dan lightbox foto bukti.
- **UI/UX CSP-Safe & Feature Flag Stiker (`SGS_SHOW_STICKER_UI=0`)**: Dropdown admin **Sistem ▾**, simulasi 4CH khusus `admin`, toast/modal konfirmasi non-blocking tanpa `alert()`/`confirm()`, kontras tombol bahaya WCAG AA, serta UI Stiker QR opsional yang disembunyikan secara default agar fokus ke TNKB.
- **Logging & Audit Trail (`app/logging_config.py`, `audit_logs`, `/audit-logs`, `GET /api/audit-logs`)**: Rotasi log (`data/logs/smartgate.log` & `error.log`) dengan filter sanitasi kredensial RTSP/token, halaman UI `/audit-logs` khusus `admin` dengan penampil `details_json`, SQLite `WAL` + `busy_timeout=5000` + konsistensi waktu lokal (`localtime`), *thread-safe cooldown*, serta *stale pairing guard* (`SGS_MAX_PAIR_DWELL_HOURS=168`).
- **Deployment Packaging & Guard Bobot LFS**: Dilengkapi `.env.example`, `Dockerfile` (instalasi `requirements-ocr.txt` default via `ARG INSTALL_OCR=1`, mendukung `--build-arg INSTALL_OCR=0` untuk CI), `docker-compose.yml` (volume persisten `data/` & `runs/`), serta deteksi otomatis stub Git LFS (< 1 KB) di `tools/fetch_weights.py`.

Lihat panduan training lengkap di [`../../docs/TRAINING_GUIDE.md`](../../docs/TRAINING_GUIDE.md), rencana 4CH di [`../../docs/RENCANA_MULTI_KAMERA_4CH.md`](../../docs/RENCANA_MULTI_KAMERA_4CH.md), dan laporan tugas di [`../../docs/TUGAS_PENGOLAHAN_CITRA_DIGITAL.md`](../../docs/TUGAS_PENGOLAHAN_CITRA_DIGITAL.md).
