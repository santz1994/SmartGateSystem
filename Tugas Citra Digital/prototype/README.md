# Smart Gate System — Prototype (`Tugas Citra Digital/prototype`)

Prototipe aplikasi **Smart Gate System** berbasis Flask, Ultralytics **YOLOv8n / YOLOv11n**, dan **PaddleOCR / EasyOCR** dengan parser struktur **TNKB & NRKB sesuai Peraturan Kepolisian (Perpol) Nomor 7 Tahun 2021**.

---

## 1. Benchmark Model Detektor & OCR (v8 Multi-Class 6 Kelas — 70 Epoch)

Kedua model dilatih di Google Colab (GPU Tesla T4, **70 epoch**, `fliplr=0.0`, `cos_lr=True`, `close_mosaic=15`, `seed=42`) pada dataset bersih hasil *clean rebuild* + *Teacher Audit* (`yolo11l.pt`, 102,5 dtk): **2.646 train / 294 val / 328 hold-out test** (3.268 foto nyata, 8 kategori fisik, sesuai Perpol No. 7 Tahun 2021):

| Metrik Evaluasi | YOLOv8n v8 (`smartgate-colab-v8-yolov8n`) | YOLOv11n v8 (`smartgate-colab-v8-yolo11n`, **Default**) | Selisih / Keterangan |
| :--- | ---: | ---: | :--- |
| **Skema Kelas & Output ONNX** | `6 kelas` (`[1, 10, 8400]`) | **`6 kelas` (`[1, 10, 8400]`)** | Paritas PyTorch ↔ ONNX: **5/5 exact match** |
| **Ukuran Bobot (`best.pt` / `best.onnx`)** | `6,50 MB` / `12,78 MB` | **`5,50 MB` / `10,67 MB`** | **Y11n 16,5% lebih kecil (ONNX)** |
| **Validation mAP@50 (6 kelas)** | `79,06%` (`57,17%` mAP50-95) | **`78,72%`** (`57,31%` mAP50-95) | Val `number-plate`: **`92,86%`** vs `92,30%` |
| **Test mAP@50 (6 kelas, 328 citra)** | `74,90%` (`53,89%` mAP50-95) | **`77,53%`** (`56,40%` mAP50-95) | **+2,63 pp lebih tinggi** |
| **Test `number-plate` mAP@50** | `93,12%` (`63,03%` mAP50-95) | **`93,54%`** (`63,90%` mAP50-95) | 5 kelas utama tanpa `bus`: `84,81%`; 4 kelas inti: `88,28%` |
| **ONNX CPU 1-Thread Avg Latency** | `143,86 ms` (`~6,95 FPS`) | **`99,74 ms` (`~10,03 FPS`)** | **30,7% lebih cepat (-44,12 ms)** |
| **ONNX CPU 1-Thread Median / P95** | `153,02 ms` / `171,60 ms` | **`97,58 ms` / `114,19 ms`** | **33,5% P95 lebih cepat (-57,41 ms)** |
| **Vehicle-First Gate (Test / Unseen HN)** | `120/328` skip · `2/2` (`0` OCR) | **`119/328` (`36,28%`) skip · `2/2` (`100%`, `0` OCR)** | `5/5` unit scenario PASS |
| **OCR Valid Format Rate (EasyOCR Colab)** | `50,19%` (`132/263`) · E2E `54,29 ms` | **`51,17%` (`131/256`) · E2E `56,07 ms` (P95 `149,25 ms`)** | Hanya plat lolos Containment Gate *(bukan PaddleOCR produksi)* |
| **Status Target KPI (0.98)** | `detector_target_met: false` | `detector_target_met: false` | `production_kpi_status: NOT_CLAIMED` |

> **Catatan:** Benchmark OCR di Colab menggunakan **EasyOCR**, sedangkan aplikasi produksi CPU-only menjalankan **Python + Flask + Waitress (`--prod`) + SQLite WAL + `YOLOv11n` v8 Multi-Class `best.onnx` + PaddleOCR (`PP-OCRv6_medium_rec`) + parser Perpol No. 7 Tahun 2021**.

### Penempatan Bobot Model (`runs/detect/` & `smartgate-artifacts-*/`)

Aplikasi secara otomatis menggunakan bobot hasil training **v8 Multi-Class (6 kelas)** (`YOLO_ONNX_CANDIDATES` / `YOLO_MODEL_CANDIDATES` di [`app/config.py`](app/config.py) dan `VARIANTS` / `ONNX_VARIANTS` di [`app/detect_yolo.py`](app/detect_yolo.py)) dengan default produksi **`yolo11n`** dan prioritas **`best.onnx`** murni (`SGS_USE_ONNX=1`, tanpa memuat PyTorch) serta fallback otomatis ke `best.pt` dan kompatibilitas mundur v7 (`nc == 1`):
1. `runs/detect/smartgate-colab-v8-yolo11n/weights/best.onnx` / `best.pt` (atau langsung dari `../../smartgate-artifacts-Y11N/`) — **default produksi**
2. `runs/detect/smartgate-colab-v8-yolov8n/weights/best.onnx` / `best.pt` (atau langsung dari `../../smartgate-artifacts-Y8N/`)

Untuk menyalin bobot beserta `evaluation_summary.json`, `results.csv`, `confusion_matrix.png`, `teacher_audit_report.json`, dan `visual_samples/` dari folder/ZIP artefak Colab di root repositori (`smartgate-artifacts-Y11N` dan `smartgate-artifacts-Y8N`), jalankan:

```powershell
python tools\fetch_weights.py --force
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

# 3. Jalankan suite regresi otomatis (496 pemeriksaan)
python tests\test_pipeline.py
```

Fitur operasional utama pada prototipe saat ini:
- **Multi-Kamera 4CH (`/camera` & `/cameras/settings`)**: 2 kamera `IN` + 2 kamera `OUT` (Hybrid RTSP + Webcam WebRTC), kalibrasi ROI drag-select visual + sinkronisasi otomatis `direction → lane_id`, overlay canvas 1:1 (`frame_width`/`frame_height` + `object-fit: contain`), mode default **Plat-Only** (`object_detection_enabled=0`) pada kamera `gate` dengan toggle cepat per slot, tombol **Muat Daftar Webcam**, simpan perubahan slot *dirty* otomatis dari tombol simpan global, perpindahan stream webcam *real-time* saat dropdown diubah, serta *Test Stream* & *hot-reload*.
- **`ApproachEvidenceCache` & Prioritas Terdekat (`gate`)**: Kamera `approach` menyimpan pra-baca valid **sementara di RAM (`TTL 25 detik`)** tanpa menulis `gate_logs` permanen dan tanpa membuka modal sendiri; saat kendaraan tiba di kamera `gate` pada jalur sama, kecocokan plat memperkuat keyakinan **`+6%`** (`approach_corroborated=True`), sedangkan bila konflik kamera `gate` terdekat tetap menang mutlak.
- **Optimasi ONNX & OCR Plat Jauh**: Runtime `onnxruntime` (`ORT_ENABLE_ALL`, `94,78 ms` avg / `103,62 ms` P95 di CPU lokal), anggaran keras `MAX_OCR_CALLS_FAST=1` / `FULL=2`, *tight crop* YOLO (padding 8% X / 10% Y), dan upscale otomatis `cv2.INTER_LANCZOS4` (`< 56 px → 64 px`) sebelum `PP-OCRv6_medium_rec` (`kg_00102.jpg` → `L1798XF` `82,43%`).
- **Kebijakan Kendaraan Terdaftar & Modal Konfirmasi (≥ 77%)**: Default `registered_only_auto_open=1.0`, modal konfirmasi otomatis di `/camera` (`POST /api/gate/confirm`: Konfirmasi Terdaftar / Bypass / Reject, cooldown 25 dtk, jeda auto-scan otomatis), plus akses *read-only* `/bookings` untuk `satpam` dan perbaikan batas kedaluwarsa hari ini di `/vehicles`.
- **Filter Skor Minimum Log & Daftar Kendaraan di Dalam (`/logs`)**: Deteksi dengan skor fusi di bawah `60%` (`SGS_MIN_LOG_SCORE=0.60`) otomatis tidak ditulis ke `gate_logs`; halaman `/logs` dilengkapi panel lipat **Kendaraan Sedang di Dalam Area** (durasi real-time + Export CSV Di Dalam) dan lightbox foto bukti.
- **UI/UX CSP-Safe & Feature Flag Stiker (`SGS_SHOW_STICKER_UI=0`)**: Dropdown admin **Sistem ▾**, simulasi 4CH khusus `admin`, toast/modal konfirmasi non-blocking tanpa `alert()`/`confirm()`, kontras tombol bahaya WCAG AA, serta UI Stiker QR opsional yang disembunyikan secara default agar fokus ke TNKB.
- **Logging & Audit Trail (`app/logging_config.py`, `audit_logs`, `/audit-logs`, `GET /api/audit-logs`)**: Rotasi log (`data/logs/smartgate.log` & `error.log`) dengan filter sanitasi kredensial RTSP/token, halaman UI `/audit-logs` khusus `admin` dengan penampil `details_json`, SQLite `WAL` + `busy_timeout=5000` + konsistensi waktu lokal (`localtime`), *thread-safe cooldown*, serta *stale pairing guard* (`SGS_MAX_PAIR_DWELL_HOURS=168`).
- **Deployment Packaging & Guard Bobot LFS**: Dilengkapi `.env.example`, `Dockerfile` (instalasi `requirements-ocr.txt` default via `ARG INSTALL_OCR=1`, mendukung `--build-arg INSTALL_OCR=0` untuk CI), `docker-compose.yml` (volume persisten `data/` & `runs/`), serta deteksi otomatis stub Git LFS (< 1 KB) di `tools/fetch_weights.py`.

Lihat panduan training lengkap di [`../../docs/TRAINING_GUIDE.md`](../../docs/TRAINING_GUIDE.md), rencana 4CH di [`../../docs/RENCANA_MULTI_KAMERA_4CH.md`](../../docs/RENCANA_MULTI_KAMERA_4CH.md), dan laporan tugas di [`../../docs/TUGAS_PENGOLAHAN_CITRA_DIGITAL.md`](../../docs/TUGAS_PENGOLAHAN_CITRA_DIGITAL.md).
