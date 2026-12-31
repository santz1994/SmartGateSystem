# Smart Gate System — Prototype (`Tugas Citra Digital/prototype`)

Prototipe aplikasi **Smart Gate System** berbasis Flask, Ultralytics **YOLOv8n / YOLO11n**, dan **PaddleOCR / EasyOCR** dengan parser struktur **TNKB & NRKB sesuai Peraturan Kepolisian (Perpol) Nomor 7 Tahun 2021**.

> **Penamaan model:** YOLO11n adalah model default; YOLOv8n adalah model pembanding. “Dataset v8” dan `smartgate-colab-v8-*` menandai versi dataset/eksperimen multi-kelas, bukan versi arsitektur YOLO11n.

> **Cakupan KP:** pembacaan plat dan digitalisasi pencatatan kendaraan. `AUTO_OPEN` adalah status keputusan aplikasi, bukan perintah aktuator. Modul `/bookings` adalah data lokal, bukan integrasi HRApp (HRGA Booking Kendaraan). Integrasi HRApp dan aktuasi gerbang fisik merupakan kemungkinan pengembangan Skripsi, bukan kapabilitas yang sudah tersedia.
>
> Istilah `--prod` dan "produksi" di dokumen ini merujuk pada mode runtime/konfigurasi aplikasi atau model default, bukan bukti deployment operasional di lokasi. Konfigurasi empat slot kamera juga bukan bukti pengujian empat kamera fisik secara bersamaan.

---

## 1. Benchmark Model Detektor & OCR (Dataset v8, 6 Kelas — 70 Epoch)

Kedua model dilatih di Google Colab (GPU Tesla T4, **70 epoch**, `fliplr=0.0`, `cos_lr=True`, `close_mosaic=15`, `seed=42`) pada dataset bersih hasil *clean rebuild* + *Teacher Audit* (`yolo11l.pt`, 102,5 dtk): **2.646 train / 294 val / 328 hold-out test** (3.268 foto nyata, 8 kategori fisik, sesuai Perpol No. 7 Tahun 2021):

| Metrik Evaluasi | YOLOv8n (dataset v8) (`smartgate-colab-v8-yolov8n`) | YOLO11n (dataset v8) (`smartgate-colab-v8-yolo11n`, **Default**) | Selisih / Keterangan |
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

> **Catatan:** Benchmark OCR di Colab menggunakan **EasyOCR**, sedangkan runtime prototipe CPU-only dapat dijalankan dengan **Python + Flask + Waitress (`--prod`) + SQLite WAL + `YOLO11n` pada dataset v8 (multi-class) `best.onnx` + PaddleOCR (`PP-OCRv6_medium_rec`) + parser Perpol No. 7 Tahun 2021**.

### Penempatan Bobot Model (`runs/detect/` & `smartgate-artifacts-*/`)

Aplikasi secara otomatis menggunakan bobot hasil training pada **dataset v8 (multi-class, 6 kelas)** (`YOLO_ONNX_CANDIDATES` / `YOLO_MODEL_CANDIDATES` di [`app/config.py`](app/config.py) dan `VARIANTS` / `ONNX_VARIANTS` di [`app/detect_yolo.py`](app/detect_yolo.py)) dengan default runtime prototipe **`yolo11n`** dan prioritas **`best.onnx`** murni (`SGS_USE_ONNX=1`, tanpa memuat PyTorch) serta fallback otomatis ke `best.pt` dan kompatibilitas mundur v7 (`nc == 1`):
1. `runs/detect/smartgate-colab-v8-yolo11n/weights/best.onnx` / `best.pt` (atau langsung dari `../../smartgate-artifacts-Y11N/`) — **default prototipe**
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

# 3. Jalankan suite regresi otomatis (567 pemeriksaan)
python tests\test_pipeline.py

# 4. (Opsional) Pengembangan frontend React + Vite SPA (`frontend/`)
cd frontend && npm ci && npm run dev   # http://127.0.0.1:5173/app/ (proxy -> Flask :5000)
npm run typecheck && npm run build     # output -> ../app/static/spa/ (disajikan di /app/*)
```

Fitur perangkat lunak yang tersedia pada prototipe saat ini:
- **Multi-Kamera 4CH — 2 Kamera Depan Gerbang per Jalur (`/camera` & `/cameras/settings`)**: 2 kamera `IN` + 2 kamera `OUT` (Hybrid RTSP + Webcam WebRTC): **Kamera 1 Plat Nomor** (`PLAT GERBANG`, default mode cepat **Plat-Only** `object_detection_enabled=0`) dan **Kamera 2 Jenis Kendaraan & Penguat Plat** (`KENDARAAN & PENGUAT`, `object_detection_enabled=1`), lengkap dengan kalibrasi ROI drag-select visual, overlay canvas 1:1 (`frame_width`/`frame_height` + `object-fit: contain`), tombol **Muat Daftar Webcam**, simpan perubahan slot *dirty* otomatis, perpindahan stream webcam *real-time*, serta *Test Stream* & *hot-reload*.
- **`GATE_VEHICLE_CACHE` & Penguatan Akurasi Kamera Plat**: Kamera 2 (**Jenis Kendaraan & Penguat Plat**) menyimpan jenis kendaraan (`Mobil`/`Motor`/`Bus`/`Truk`) & penguat plat **sementara di RAM (`TTL 25 detik`)** tanpa menulis `gate_logs` ganda dan tanpa membuka modal sendiri; saat Kamera 1 (**Plat Nomor**) membaca plat pada jalur sama, jenis kendaraan otomatis disematkan dan kecocokan plat memperkuat keyakinan **`+6%`** (bila konflik, Kamera 1 tetap menang mutlak).
- **Optimasi ONNX & OCR Plat Jauh**: Runtime `onnxruntime` (`ORT_ENABLE_ALL`, `94,78 ms` avg / `103,62 ms` P95 di CPU lokal), anggaran keras `MAX_OCR_CALLS_FAST=1` / `FULL=2`, *tight crop* YOLO (`OCR_PADDING_X=0.03`, `OCR_PADDING_Y=0.05`), penghapusan halusinasi awalan `1/I → D`, dan upscale otomatis `cv2.INTER_LANCZOS4` (`< 56 px → 64 px`) sebelum `PP-OCRv6_medium_rec` (`kg_00102.jpg` → `L1798XF` `88,85%`).
- **Kebijakan data kendaraan lokal & Modal Keputusan (≥ 77%)**: Default `registered_only_auto_open=1.0`, modal keputusan di `/camera` (`POST /api/gate/confirm`: master kendaraan / jadwal lokal `/bookings` / tidak terdaftar → Konfirmasi / Bypass / Reject, cooldown 25 dtk), simpan foto bukti otomatis dari preview cache RAM + input Dokumen BC / Surat Jalan & Segel, serta akses *read-only* `/bookings` untuk `satpam`. Istilah HRGA pada peran atau UI tidak menyatakan integrasi HRApp.
- **Logbook Gerbang `/logs`, Foto Bukti & Zona Waktu WIB (`GMT+7`)**: Header 2 baris **`Tanggal | Plat Nomor | Driver | Vendor | Waktu (IN | OUT) | Foto | Dokumen`** dengan pengelompokan pasangan `IN` ↔ `OUT` (`rowspan="2"`, tanggal `DD-MM-YYYY`), unggah/ganti foto bukti via `POST /api/logs/<id>/photo`, lightbox zoom `img.thumb`/`img.snapshot`, Dokumen BC lintas kategori, dan seluruh pencatatan waktu terkunci ke **GMT+7 (`Asia/Jakarta` / WIB)**.
- **Frontend React 19 + Vite + TypeScript + Tailwind CSS v4 SPA (`frontend/`, `/app/*`, `SGS_UI_MODE=spa|legacy`, `APP_VERSION = "2026.12.31a"`, `SGS_SHOW_STICKER_UI=0`)**: Antarmuka Solid Industrial Dark/Light (toggle persisten di `localStorage`), Slim Sticky Topbar (`52px`) + mobile drawer (`≤ 860px`), Role Hierarchy Badges, `PlateChip`, 4CH Live Camera + ROI canvas, galeri 7 tahap pipeline di `/app/logs/:id`, modal CRUD & `ConfirmDialog`, `ImageLightbox` `1:1`, 0 inline style, 0 CDN eksternal, serta lapisan Flask JSON API lengkap (`/api/auth/*`, `/api/vehicles`, `/api/bookings`, `/api/dashboard/summary`, `/api/logs/<id>`, `/api/training/summary`). Rute Jinja2 legacy tetap dipertahankan dan dapat dipilih lewat `SGS_UI_MODE=legacy`.
- **Single-Container Multi-Stage Docker/Coolify (`Dockerfile` & `docker-compose.coolify.yml`)**: Stage 1 (`node:22-alpine`) membangun `frontend/` ke `app/static/spa/`; Stage 2 (`python:3.11-slim`) hanya menyalin hasil build statis (0 runtime Node.js di produksi) dengan `SGS_UI_MODE=${SGS_UI_MODE:-spa}`.
- **Logging & Audit Trail (`app/logging_config.py`, `audit_logs`, `/audit-logs`, `GET /api/audit-logs`)**: Rotasi log (`data/logs/smartgate.log` & `error.log`) berzona waktu **GMT+7 (WIB)** dengan filter sanitasi kredensial RTSP/token, halaman UI `/audit-logs` khusus `admin`, SQLite `WAL` + `busy_timeout=5000`, *thread-safe cooldown*, serta *stale pairing guard* (`SGS_MAX_PAIR_DWELL_HOURS=168`).
- **Deployment Packaging & Guard Bobot LFS**: Dilengkapi `.env.example`, `Dockerfile` (instalasi `requirements-ocr.txt` default via `ARG INSTALL_OCR=1`, mendukung `--build-arg INSTALL_OCR=0` untuk CI), `docker-compose.yml` (volume persisten `data/` & `runs/`), serta deteksi otomatis stub Git LFS (< 1 KB) di `tools/fetch_weights.py`.

Lihat panduan training lengkap di [`../../docs/TRAINING_GUIDE.md`](../../docs/TRAINING_GUIDE.md), rencana 4CH di [`../../docs/RENCANA_MULTI_KAMERA_4CH.md`](../../docs/RENCANA_MULTI_KAMERA_4CH.md), dan laporan tugas di [`../../docs/TUGAS_PENGOLAHAN_CITRA_DIGITAL.md`](../../docs/TUGAS_PENGOLAHAN_CITRA_DIGITAL.md).
