# Technical Document — Smart Gate System

> **Cakupan KP:** pembacaan plat dan digitalisasi pencatatan kendaraan. Prototipe aktual menggunakan **Python + Flask + Waitress (opsi `--prod`) + SQLite WAL + YOLO11n (dataset v8, multi-class) ONNX + PaddleOCR**.
>
> Bagian yang menyebut FastAPI, PostgreSQL, Redis, MQTT, ESP32/relay, RFID, atau aktuasi palang adalah **arsitektur target**, bukan implementasi yang dijalankan oleh prototipe. `AUTO_OPEN` merupakan nilai keputusan aplikasi saja. Booking saat ini berada di database lokal dan belum terhubung ke HRApp.

Referensi: [PRD.md](PRD.md) · [DATABASE.md](DATABASE.md) · [SYSTEM_FLOW.md](SYSTEM_FLOW.md) · [DATASET_CATEGORIZATION.md](DATASET_CATEGORIZATION.md) · [API.md](API.md) · [RENCANA_MULTI_KAMERA_4CH.md](RENCANA_MULTI_KAMERA_4CH.md)

---

## 1. Arsitektur Target (Belum Diimplementasikan sebagai Satu Sistem)

Diagram berikut adalah rancangan arsitektur masa depan. Prototipe tidak memiliki
backend FastAPI/PostgreSQL/Redis atau jalur aktuasi MQTT/ESP32 yang digambarkan.

```mermaid
flowchart LR
    subgraph EDGE["Edge / Lapangan (4 Kamera: 2 IN + 2 OUT)"]
        C1["CCTV 1 - IN Approach"]
        C2["CCTV 2 - IN Gate"]
        C3["CCTV 3 - OUT Approach"]
        C4["CCTV 4 - OUT Gate"]
        ESP["ESP32 + Relay (IN & OUT)"]
        MOT["Motor Gate (IN & OUT)"]
        RD["RFID Reader (opsional)"]
    end

    subgraph SRV["Server Lokal (Proxmox - Docker)"]
        AI["AI Inference Container\nYOLO detector (prototype default: YOLO11n, dataset v8) + OCR + Sticker Decoder"]
        BE["Backend FastAPI"]
        MQ["MQTT Broker (Mosquitto)"]
        RDIS["Redis (state sesi)"]
        DB[("PostgreSQL 16")]
        WK["Worker / Scheduler"]
    end

    subgraph NAS["NAS / Storage"]
        FS["Snapshot + Model + Backup"]
    end

    subgraph CLIENT["Client"]
        DASH["Dashboard Satpam (Web)"]
        ADM["Panel Admin"]
    end

    C1 -- RTSP / WebRTC --> AI
    C2 -- RTSP / WebRTC --> AI
    C3 -- RTSP / WebRTC --> AI
    C4 -- RTSP / WebRTC --> AI
    RD -. MQTT .-> MQ
    AI -- HTTP push --> BE
    BE -- SQL --> DB
    BE -- state --> RDIS
    BE -- publish cmd --> MQ
    MQ -- MQTT --> ESP
    ESP --> MOT
    AI -- simpan gambar --> FS
    BE -- simpan gambar --> FS
    WK -- retensi/backup --> DB
    WK --> FS
    DASH -- HTTPS + WS --> BE
    ADM -- HTTPS --> BE
```

Prinsip target blueprint: **seluruh jalur kritis on-premise**. Pernyataan ini
menjelaskan desain yang diusulkan, bukan hasil uji operasi gerbang.

---

## 2. Stack Teknologi

| Lapisan | Teknologi | Alasan |
| :--- | :--- | :--- |
| Deteksi objek | **YOLO11n pada dataset v8** (default prototipe, 6 kelas, `best.onnx` 10,67 MB) / **YOLOv8n pada dataset v8** (`12,78 MB`, runtime-switchable) | *Vehicle-First Containment Gate* pada pipeline perangkat lunak via ONNX tanpa PyTorch |
| OCR plat | **PaddleOCR (`PP-OCRv6_medium_rec`)** / EasyOCR (benchmark Colab & fallback opsional) | Pengenalan recognizer-only + parser Perpol No. 7 Tahun 2021 |
| Dekode stiker | Detektor QR/AprilTag + klasifikasi warna/pola *(rencana lanjut)* | Tahan kompresi CCTV, cepat |
| Inference runtime | **ONNX Runtime (`ORT_ENABLE_ALL`, `SGS_USE_ONNX=1`)** / OpenCV DNN ONNX fallback | Latensi rendah (`99,74 ms` avg / `114,19 ms` P95 di CPU 1-thread, ~10,03 FPS), deterministik |
| Backend | **Python + Flask + Waitress (`--prod`)** *(aktual)* / FastAPI *(blueprint produksi skala besar)* | Ringan untuk deployment on-premise CPU-only |
| Broker | Mosquitto (MQTT 3.1.1/5) *(blueprint integrasi ESP32)* | Ringan, cocok untuk ESP32 |
| State sesi | In-memory + SQLite *(aktual)* / Redis 7 *(blueprint skala besar)* | TTL jendela sesi, counter gambar |
| Database | **SQLite (WAL, `busy_timeout=5000`)** *(aktual)* / PostgreSQL 16 *(blueprint skala besar)* | Zero-config on-premise dengan konkurensi aman |
| Antrean | Celery + Redis (opsional) | Job retensi, backup, export laporan |
| Frontend | **React 19 + Vite + TypeScript + Tailwind CSS v4 SPA** (`frontend/`, disajikan di `/app/*` via `app/routes/spa.py`, toggle `SGS_UI_MODE=spa|legacy`, tema Solid Industrial Dark/Light, 0 CDN/inline style) + fallback template Flask Jinja2 | Dashboard satpam, Live 4CH WebRTC/RTSP, & panel admin dalam single-container multi-stage Docker |
| Realtime | WebSocket (`/ws/alerts`) *(blueprint)* | Alert < 1 detik |
| Kontainer | Docker Compose di Proxmox LXC/VM *(opsi deployment target)* | Portabilitas, mudah di-restart |
| Reverse proxy | Nginx / Caddy *(opsi blueprint)* | TLS internal, sertifikat self-signed |
| Monitoring | Prometheus + Grafana + Loki *(blueprint)* | Latensi, akurasi, status perangkat |

### 2.1 Ringkasan Benchmark Model pada Dataset v8 (Multi-Class, 6 Kelas, 70 Epoch)

| Metrik Evaluasi | YOLOv8n (dataset v8) (`v8-yolov8n`) | YOLO11n (dataset v8) (`v8-yolo11n`, **Default**) | Selisih / Keterangan |
| :--- | ---: | ---: | :--- |
| **Ukuran Bobot (`best.pt` / `best.onnx`)** | 6,50 MB / 12,78 MB | **5,50 MB / 10,67 MB** | **Y11n 16,5% lebih kecil (ONNX)** |
| **Validation mAP@50 (6 kelas / `number-plate`)** | 79,06% / 92,30% | **78,72% / 92,86%** | mAP50-95 Val: **57,31%** (`number-plate` 64,96%) |
| **Test mAP@50 (6 kelas / `number-plate`, 328 citra)** | 74,90% / 93,12% | **77,53% / 93,54%** | **+2,63 pp (6 kelas)** · 5 kelas tanpa `bus`: **84,81%** |
| **ONNX CPU 1-Thread Avg / P95 Latency** | 143,86 ms / 171,60 ms | **99,74 ms / 114,19 ms** | **30,7% avg / 33,5% P95 lebih cepat (~10,03 FPS)** |
| **Paritas PyTorch ↔ ONNX (`[1, 10, 8400]`)** | 5/5 exact match (`nc=6`) | **5/5 exact match (`nc=6`)** | *Class-aware NMS* (`max_wh = 7680.0`) |
| **Vehicle-First Gate (Test / Unseen Hard-Neg)** | 120/328 skip · 2/2 (0 OCR) | **119/328 (36,28%) skip · 2/2 (100%, 0 OCR)** | 5/5 unit scenario PASS |
| **OCR Valid Rate (EasyOCR Colab, lolos Gate)** | 50,19% (132/263) | **51,17% (131/256)** | E2E `56,07 ms` avg / `149,25 ms` P95 *(produksi web memakai PaddleOCR)* |
| **Status Target KPI (0.98)** | `false` (`NOT_CLAIMED`) | `false` (`NOT_CLAIMED`) | Pelaporan transparan tanpa klaim prematur |

> *Baseline historis v7 (1 kelas `number-plate`, 84 citra test):* `YOLO11n (dataset v7)` (`best.onnx` 10,17 MB) mencatat Test mAP@50 `96,47%`, Val mAP@50 `86,11%`, ONNX CPU `91,57 ms` avg / `105,84 ms` P95 (tanpa deteksi kendaraan/gate).

---

## 3. Struktur Repositori (usulan)

```
smart-gate-system/
├─ docker-compose.yml
├─ .env.example
├─ backend/
│  ├─ app/
│  │  ├─ main.py
│  │  ├─ core/          # config, security, logging
│  │  ├─ api/v1/        # routers: auth, detection, gate, vehicles, bookings, logs, devices, settings
│  │  ├─ models/        # SQLAlchemy ORM
│  │  ├─ schemas/       # Pydantic
│  │  ├─ services/      # matching.py, decision.py, snapshot.py, mqtt_publisher.py
│  │  └─ ws/            # connection manager & broadcaster
│  ├─ alembic/          # migrasi database
│  └─ tests/
├─ ai-worker/
│  ├─ app/
│  │  ├─ capture.py     # baca RTSP dari CCTV 1 & 2
│  │  ├─ preprocess.py  # deskew, denoise, contrast, best-frame
│  │  ├─ plate_ocr.py
│  │  ├─ sticker_decode.py
│  │  ├─ fusion.py
│  │  └─ push_client.py # POST /detection/push
│  └─ tests/
├─ firmware/
│  └─ esp32-gate/       # Arduino/PlatformIO: MQTT client, relay, sensor
├─ frontend/
│  ├─ src/pages/        # Dashboard, Logs, Vehicles, Bookings, Devices, Settings
│  └─ src/components/
├─ models/              # *.onnx / *.pt
└─ docs/                # opsional: salinan dokumen ini
```

---

## 4. Komponen & Tanggung Jawab

### 4.1 Komponen Prototipe: Deteksi dan Kamera

Kode prototipe memiliki modul manajer kamera RTSP dan UI webcam browser serta
slot konfigurasi beberapa kamera. Hal itu bukan bukti uji lapangan empat kamera
secara bersamaan atau integrasi kamera di lokasi KP.
- Membaca hingga **4 stream kamera paralel** (2 kamera depan gerbang `IN` + 2 kamera depan gerbang `OUT`: **Kamera 1 Plat Nomor** `gate` & **Kamera 2 Jenis Kendaraan & Penguat Plat** `gate_vehicle`) dalam mode **Hybrid**: RTSP server-side (`opencv-python`/FFmpeg dengan sub-stream 640×360 untuk preview & motion gate, main-stream 720p untuk inferensi) maupun USB Webcam WebRTC dari browser pada mode prototipe.
- **Single-Process Shared Model**: Seluruh 4 kamera berbagi **1 instance model YOLO ONNX + 1 instance PaddleOCR** di memori proses bersama (RAM stabil ±1,5–1,8 GB pada PC CPU-only 8–16 GB, bukan 4 proses terpisah).
- **Motion Gate, `GATE_VEHICLE_CACHE`, & Latest-Frame-Only Priority Queue**: Hanya kamera yang mendeteksi gerakan pada ROI masing-masing (`roi_json` per perangkat di `gate_devices`) yang mengirim frame ke antrean inferensi berbatas (`maxsize=1` per kamera, TTL 1,5 detik, prioritas `PLAT GERBANG > KENDARAAN & PENGUAT > ASSIST`) di depan `_INFERENCE_SLOTS` (`SGS_MAX_CONCURRENT_INFER=1` pada 4 core / `2` pada 8 core). Kamera 2 (**Jenis Kendaraan & Penguat Plat**) menyimpan jenis kendaraan (`car`/`motorcycle`/`bus`/`truck`) dan penguat bacaan plat **sementara di RAM** (`GATE_VEHICLE_CACHE`, alias kompatibel `APPROACH_CACHE`, TTL `25 dtk`, non-persisten — tidak menulis `gate_logs` ganda & tidak membuka modal sendiri), lalu menyuplai jenis kendaraan sekaligus memperkuat persentase keyakinan Kamera 1 (**Plat Nomor**) **`+6%`** bila plat pada jalur sama cocok; bila konflik, Kamera 1 tetap menang mutlak.
- **Mode Plat-Only Kamera Gerbang & Overlay 1:1**: Kamera 1 (`gate`) secara default berjalan pada mode **Plat-Only** (`object_detection_enabled=0`, dapat diubah di `/cameras/settings` maupun toggle cepat `/camera`) untuk memfokuskan kelas `0: number-plate` + OCR langsung pada plat *close-up*, sementara Kamera 2 (`gate_vehicle`) menjalankan *Vehicle-First Containment Gate* penuh (termasuk guard geometris `plate_w <= vehicle_w`, `plate_h <= vehicle_h`, `plate_area <= 40% vehicle_area`). Payload evaluasi menyertakan `frame_width`/`frame_height` sehingga overlay canvas memperhitungkan `object-fit: contain` tepat 1:1.
- Deteksi kendaraan → buat/gunakan `session_id` terisolasi per jalur (`LANE_IN` vs `LANE_OUT`); opsi *Controlled Cross-Lane Assist* pasif (`is_assist=1`, bobot `0.75`) hanya dipanggil bila sesi primer `OCR_FAILED`/`LOW_CONFIDENCE`.
- Segmentasi ROI & pengolahan citra: *tight crop* YOLO (`OCR_PADDING_X=0.03`, `OCR_PADDING_Y=0.05`), upscale otomatis `cv2.INTER_LANCZOS4` ke tinggi `64 px` bagi crop kecil/jauh (`< 56 px`, mencegah karakter tipis seperti `L 1` menyatu menjadi `D`), grayscale, CLAHE, *unsharp mask*, serta koreksi perspektif via 4 titik plat.
- Pilih *best frame* berdasarkan skor ketajaman (Laplacian variance) × *confidence* deteksi.
- Menjalankan OCR plat dengan anggaran keras (`MAX_OCR_CALLS_FAST=1`, `MAX_OCR_CALLS_FULL=2`), kebijakan default `registered_only_auto_open=1.0`, modal konfirmasi satpam otomatis 3-status di `/camera` pada keyakinan ≥ `77%` (`POST /api/gate/confirm` — Master Kendaraan / Jadwal Aktif HRGA `/bookings` / Tidak Terdaftar) dengan penyimpanan **foto bukti otomatis** dari `_PREVIEW_SNAPSHOT_CACHE`, input **Dokumen BC / Surat Jalan & Segel** lintas kategori, tata letak logbook `/logs` `Waktu (IN | OUT)` (`rowspan="2"`), serta pencatatan waktu terkunci ke **GMT+7 (`Asia/Jakarta` / WIB)**. Rencana implementasi 4CH lengkap ada di [RENCANA_MULTI_KAMERA_4CH.md](RENCANA_MULTI_KAMERA_4CH.md).

### 4.2 Backend FastAPI
- Menyimpan `detection_events` + menulis gambar ke NAS.
- Mengelola state sesi di Redis: kunci `session:{id}` dengan TTL = `session_window_seconds`.
- Evaluasi fusi lalu pencocokan database (`services/matching.py`).
- Menyusun keputusan (`services/decision.py`) dan menulis `gate_logs`.
- Menerbitkan MQTT `OPEN` ke gate dan menyiarkan alert WebSocket.
- Menyediakan seluruh REST API + WebSocket ([API.md](API.md)).

### 4.3 MQTT Broker + ESP32
- Backend publish `gate/{direction}/motor/cmd`.
- ESP32 (Arduino/PlatformIO): subscribe topik cmd, menyalakan relay dengan `duration_ms`, memantau sensor gate, mengirim `ack` + `sensor` + heartbeat.
- *Last Will and Testament* di set ke `OFFLINE` untuk mendeteksi perangkat mati.

### 4.4 Frontend Dashboard
- Halaman utama satpam: daftar alert realtime (HIJAU/MERAH), panel detail berisi semua snapshot CCTV 1 & 2, tombol **Bypass** dan **Tolak**.
- Panel admin: master kendaraan (plat + stiker), booking, perangkat, pengaturan ambang.
- Audio notifikasi berbeda untuk HIJAU dan MERAH.

---

## 5. Algoritma Inti

### 5.1 Pengolahan Citra
1. Ambil 5–10 *frame* terakhir per CCTV saat kendaraan ada di ROI; jalur live
   memproses 3–5 *frame* per detik (*frame skipping*).
2. Skor ketajaman: `sharpness = variance(Laplacian(gray))`.
3. Pilih *frame* dengan skor `sharpness × detect_conf` tertinggi.
4. Crop ROI deteksi **sebelum** pemrosesan berat; gamma + CLAHE hanya pada kotak
   ROI/plat, tidak pernah pada seluruh frame CCTV (kunci latensi rendah).
5. Deteksi plat (YOLO11n / YOLOv8n ONNX, fallback klasik) → penyempitan ke pita teks →
   **kembalikan margin** (`pad_crop`) agar lengan huruf tepi tidak terpotong →
   koreksi perspektif (4 *point transform*) → *resize* tinggi tetap.
6. Enhancement crop plat: deglare → CLAHE kanal L → median blur 3×3
   (anti-moiré layar) → unsharp mask; retry terbatas bila hasil belum valid
   atau keyakinan < 0,80.
7. Deteksi stiker (ROI kaca depan/bumper) → *crop* → dekode QR/AprilTag; bila
   gagal, fallback klasifikasi pola/warna — kandidat yang gagal didekode
   dibuang, bukan bukti.
8. Kandidat diurutkan `candidate_score` (bingkai plat + struktur + kedekatan);
   teks yang melanggar struktur NRKB ditolak keras (dianggap tidak terbaca).

### 5.2 Fusi Skor

```
plat_score    = max(plat_confidence semua kamera)    + 0.05 × (jumlah_kamera_berhasil - 1)
sticker_score = max(sticker_confidence semua kamera) + 0.05 × (jumlah_kamera_berhasil - 1)
fused_score   = min(1.0, max(plat_score, sticker_score))
```

- `plat_score ≥ 0.85` → jalur plat valid.
- `sticker_score ≥ 0.80` → jalur stiker valid.
- Keduanya di bawah ambang tetapi salah satu di atas `plausible_threshold` (0.60) → cari plat terdekat dengan `pg_trgm` (maks 3 kandidat) → bila tepat 1 kandidat cocok dengan jarak ≤ 1 karakter, perlakukan sebagai `LOW_CONFIDENCE`; satpam tetap diminta konfirmasi (alert KUNING).

### 5.3 Aturan Keputusan
Lihat tabel keputusan di [SYSTEM_FLOW.md](SYSTEM_FLOW.md#4-tabel-keputusan). Urutan evaluasi:
1. Ada plat/stiker valid? Bila tidak → `OCR_FAILED`.
2. Cocok di `master_vehicles` dan `is_active`? Bila tidak → `NO_MATCH`.
3. Kendaraan `jenis = OPERASIONAL` dan `require_booking_for_operational = true`? Wajib booking aktif, bila tidak → `NO_MATCH`.
4. `fused_score ≥ fused_confidence_threshold` → `MATCH` → `AUTO_OPEN`. Selain itu → alert KUNING, minta konfirmasi satpam.

### 5.4 Normalisasi Plat (Peraturan Kepolisian Nomor 7 Tahun 2021)

Normalisasi bersifat **block-aware** mengacu pada **Perpol Nomor 7 Tahun 2021** tentang Registrasi dan Identifikasi Kendaraan Bermotor:
1. **Pola 3 Blok Pasti**: Teks dipecah menjadi blok Kode Wilayah (**1–2 alfabet** sesuai daerah Polda, mis. `[A]` atau `[AA]`), Nomor Urut Registrasi (**1–4 angka**, digit pertama `1–9`), dan Seri Huruf Akhir (**1–3 alfabet**: `[A]`, `[AA]`, atau `[AAA]` sesuai wilayah Polda).
2. **Pemisahan Mutlak Alfabet dan Angka**: **Tidak ada angka pada blok alfabet dan tidak ada alfabet pada blok angka**. Koreksi karakter ambigu dilakukan ketat per blok (`8→B`, `0/O→D` pada prefix yang tidak valid; `O/D→0`, `I/L→1`, `Z→2`, `A→4`, `S→5`, `G→6`, `T→7`, `B→8` pada blok angka; dan digit→alfabet pada blok suffix).
3. **Alokasi Nomor Urut (Umum vs Polda Metro Jaya)**:
   - **Umum**: Mobil Pribadi `1–1999`, Motor `2000–6999`, Bus `7000–7999`, Barang `8000–8999`, Khusus `9000–9999`.
   - **Polda Metro Jaya (`B`)**: Mobil Pribadi `1–2999`, Motor `3000–6999`, Bus `7000–7999`, Barang `8000–8999`, Khusus `9000–9999`.
4. **Penyaringan 4 Digit Masa Berlaku (`MMYY`)**: Empat digit angka di bagian bawah TNKB (2 digit awal bulan `01–12`, 2 digit belakang tahun) dipisahkan dan tidak boleh masuk ke dalam nomor plat maupun seri huruf akhir.
5. **Toleransi Ukuran pada Gambar Bergerak**: Karena perspektif dan gerak kendaraan mengubah dimensi piksel di kamera, rasio ukuran fisik TNKB dipakai sebagai *soft prior* bersama alokasi nomor urut di atas.

Hasil akhir yang tetap melanggar struktur NRKB (bagian depan wajib kode wilayah huruf, nomor tidak diawali `0`, urutan blok alfabet→angka→alfabet) **ditolak keras** sebagai tidak terbaca (`OCR_FAILED`) dan confidence-nya tidak dihitung ke skor fusi.

---

### 5.5 Pemilihan Varian Model Deteksi

Dua bobot custom **YOLO11n dan YOLOv8n yang dilatih pada dataset v8 (multi-class, 6 kelas, 70 epoch)** tersedia dan dapat ditukar saat runtime (model dimuat ulang
otomatis): **`yolo11n` (default runtime prototipe, prioritas `best.onnx` 10,67 MB)** dan `yolov8n` (`12,78 MB`) — dipetakan di
`app/detect_yolo.py::ONNX_VARIANTS` / `VARIANTS` (dan `app/config.py::YOLO_ONNX_CANDIDATES` / `YOLO_MODEL_CANDIDATES`) ke
`runs/detect/smartgate-colab-v8-yolo11n/weights/best.onnx` (`best.pt`) dan
`runs/detect/smartgate-colab-v8-yolov8n/weights/best.onnx` (`best.pt`), dengan fallback otomatis ke artefak lokal repo (`smartgate-artifacts-Y11N` / `Y8N`) dan v7 legacy (`nc == 1`).

- Pilih lewat halaman **/training** ("Pilih Model Deteksi Aktif") atau
  `POST /api/settings {"yolo_variant": "yolo11n"}`.
- Persistensi: `system_settings.yolo_variant` (dipulihkan saat aplikasi start).
- Override lingkungan: `SGS_YOLO_VARIANT` (nama varian) atau `SGS_YOLO_WEIGHTS`
  (path bobot penuh, prioritas tertinggi).
- Fallback aman: bobot varian belum disalin ke `runs/detect/` → otomatis memuat langsung dari `smartgate-artifacts-Y11N/best.pt` atau `smartgate-artifacts-Y8N/best.pt`.
- Metrik evaluasi tiap varian (`evaluation_summary.json` di folder run)
  ditampilkan di `/training` untuk perbandingan kecepatan/ketepatan.

### 5.6 Skema 6 Kelas v8 & Vehicle-First Containment Gate

Sejak **v8**, satu model **Multi-Class ONNX** (Single-Pass) mendeteksi seluruh
objek relevan dalam satu kali inferensi. Urutan kelas **wajib** persis seperti
`plat-nomor/data_v8_multiclass.yaml` dan `app/config.py::MULTI_CLASS_NAMES`:

| `class_id` | Nama | Peran |
| :--- | :--- | :--- |
| `0` | `number-plate` | Satu-satunya kelas yang diteruskan ke OCR |
| `1` | `car` | Kendaraan (gerbang containment) |
| `2` | `motorcycle` | Kendaraan (gerbang containment) |
| `3` | `bus` | Kendaraan (gerbang containment) |
| `4` | `truck` | Kendaraan (gerbang containment) |
| `5` | `person` | Diagnostik — **tidak pernah** memicu OCR |

Konstanta: `PLATE_CLASS_ID = 0`, `VEHICLE_CLASS_IDS = {1, 2, 3, 4}`,
`PERSON_CLASS_ID = 5`, `MULTI_CLASS_MIN_NC = 6`.

**Detektor membaca `nc` model secara otomatis** (`app/detect_yolo.py::model_num_classes`),
baik dari bentuk keluaran ONNX `(1, 4 + nc, anchors)`, metadata `names`
Ultralytics, maupun `model.names` untuk bobot `.pt`:

- `nc >= 6` (model multi-class yang dilatih pada dataset v8) → *Vehicle-First Containment Gate* **aktif**.
- `nc == 1` (model **v7 Legacy** `number-plate`) → gate **dilewat**, perilaku
  identik dengan sebelumnya (kompatibilitas mundur, tanpa regresi).

**Aturan containment** (`app/pipeline.py::apply_containment_gate`) — kandidat
`number-plate` hanya diteruskan ke OCR bila **semua** syarat terpenuhi:

1. ada minimal satu kotak kendaraan (`car`/`motorcycle`/`bus`/`truck`), **dan**
2. plat berada di dalam kotak kendaraan:
   `intersection_area / plate_area >= 0.65` **atau** titik pusat plat berada di
   dalam bbox kendaraan dengan toleransi margin `5%` (`CONTAINMENT_CENTER_MARGIN`),
   **dan**
3. plat tidak sekadar berada di dalam kotak `person` tanpa kendaraan.

**Fast-Exit — 0 panggilan OCR.** Bila tidak ada kendaraan terdeteksi (hanya
`person` membawa plat, pohon/dinding, atau frame kosong), pipeline berhenti
**sebelum** memanggil PaddleOCR dengan alasan
*"Tidak ada kendaraan terdeteksi — objek non-kendaraan/manusia membawa plat diabaikan"*.
Kandidat plat yang ditolak tetap dikirim ke overlay sebagai info diagnostik
dengan penanda `rejected` (digambar tipis/redup).

**Keluaran terstruktur**: `FrameResult` / JSON `POST /api/evaluate` kini memuat
`vehicle_classes`, `vehicle_detected`, `gate` (`active`, `passed`, `fast_exit`,
`reason`, `model_nc`) serta `plate_raw_text` dan `class_name` per kotak deteksi.
Overlay `app/static/js/camera.js` menggambar kotak kendaraan **cyan `#00e5ff`**
(dengan label `car 0.91` / `motorcycle 0.88` / `truck 0.85`), kotak plat
**hijau `#22e06a`** di dalamnya, dan kotak `person` tipis/redup.

### 5.7 Profil CPU Target: Dell Inspiron 5570 (CPU-Only)

| Aspek | Nilai | Sumber |
| :--- | :--- | :--- |
| CPU | Intel Core i5-8250U (4C/8T) | target mesin produksi lokal |
| RAM | 12 GB | target mesin produksi lokal |
| Backend inferensi | **Single-Pass ONNX** (`SGS_USE_ONNX=1`) | tanpa memuat PyTorch di runtime web |
| Thread | `SGS_CPU_THREADS=4` | `app/config.py::CPU_THREADS` |
| `OMP_WAIT_POLICY` | `PASSIVE` | thread tidur saat idle, tidak memutar CPU |
| Target RAM | stabil **≤ 1,5 GB** | `ENABLE_SECONDARY_OCR=0` (fallback EasyOCR/PyTorch dimatikan) |
| Anggaran OCR | maks 2 panggilan (`fast=1`) / 6 panggilan (mode penuh) per frame | `service.MAX_OCR_CALLS_FAST/FULL` |
| Benchmark standar | ONNX CPU **1-thread** | cell notebook `ONNX_CPU_BENCHMARK` |

Bobot diprioritaskan: `runs/detect/smartgate-colab-v8-yolo11n/weights/best.onnx`
→ `smartgate-colab-v8-yolov8n` → fallback otomatis ke artefak **v7**
(`smartgate-artifacts-Y11N/best.onnx`, `smartgate-artifacts-Y8N/best.onnx`).
Lihat [TRAINING_GUIDE.md](TRAINING_GUIDE.md) untuk pelatihan,
[DATASET_CATEGORIZATION.md](DATASET_CATEGORIZATION.md) untuk inventaris data &
skema kategori Vehicle-First, dan `tools/autolabel_multiclass.py` untuk
pembuatan label 6 kelas.

## 6. Deployment

### 6.1 Deploy prototipe melalui Coolify

Compose khusus Coolify ada di root repositori sebagai
[`docker-compose.coolify.yml`](../docker-compose.coolify.yml). Gunakan berkas ini
agar path Compose tidak mengandung spasi dan build context dapat mengambil model
YOLO yang berada di root repositori. Jangan pilih Compose rancangan FastAPI,
PostgreSQL, Redis, atau MQTT; stack tersebut belum menjadi implementasi prototipe.

1. Di Coolify, buat aplikasi dari GitHub App/repository `santz1994/SmartGateSystem`.
2. Pilih branch `main`, build pack **Docker Compose**, dan Compose file
   `docker-compose.coolify.yml` pada root (`/`). Jika konfigurasi lama hasil
   Smart Scan masih terpilih, ubah lokasinya ke berkas root ini lalu reload
   konfigurasi.
3. Pastikan Git checkout menyertakan blob Git LFS. Build sengaja gagal dengan
   pesan jelas bila `best.onnx` masih berupa pointer Git LFS, bukan bobot model.
4. Isi variabel rahasia pada bagian **Environment Variables** sesuai daftar di
   bawah sebelum deploy.
5. Tambahkan domain melalui **Domains** untuk service `smartgate`, protokol
   HTTPS, dan port internal `5000`: `https://smartgate.dnkproject.me:5000`.
   Coolify mengatur routing dan sertifikat TLS; Compose tidak membuka port
   langsung ke host.
6. Deploy, tunggu status container sehat, lalu buka
   `https://smartgate.dnkproject.me`.

Di DNS penyedia domain, buat record `A` untuk `SmartGate` yang menunjuk ke IP
publik server Coolify. Jika menggunakan IPv6, record `AAAA` harus menunjuk ke
server yang benar. Pastikan trafik masuk TCP `80` dan `443` diizinkan agar proxy
Coolify dapat menerbitkan sertifikat.

> Pesan **“Invalid repository data: The docker compose location field format is
> invalid”** pada konfigurasi yang menunjuk ke
> `Tugas Citra Digital/prototype/docker-compose.yml` dapat dihindari dengan
> memilih Compose root `docker-compose.coolify.yml` dan base directory `/`.

### 6.2 Environment variables wajib

Tambahkan semua variabel berikut di Coolify. Gunakan nilai rahasia yang unik;
jangan gunakan placeholder dari `.env.example` atau password seed bawaan.

| Variabel | Nilai |
| :--- | :--- |
| `SGS_SECRET_KEY` | Kunci acak minimal 32 byte; contoh generator: `python -c "import secrets; print(secrets.token_hex(32))"` |
| `SGS_ADMIN_PASSWORD` | Password unik untuk akun awal `admin` |
| `SGS_SATPAM_PASSWORD` | Password unik untuk akun awal `satpam1` |
| `SGS_HRGA_PASSWORD` | Password unik untuk akun awal `hrga1` |
| `SGS_BEACUKAI_PASSWORD` | Password unik untuk akun awal `beacukai1` |

Compose menolak deployment jika variabel wajib kosong. Password akun seed
diterapkan saat database pertama kali dibuat; mengubah environment variable
kemudian tidak mengubah hash password yang sudah tersimpan. Perbarui password
akun melalui aplikasi setelah login awal.

`SGS_COOKIE_SECURE=1`, `SGS_USE_ONNX=1`, serta direktori database, log, dan data
ditetapkan oleh Compose Coolify. Flag cookie Secure aktif karena akses publik
menggunakan HTTPS.

### 6.3 Penyimpanan dan model

Named volume `smartgate_data` menyimpan SQLite, foto snapshot, log, dan kunci sesi
secara persisten ketika container diperbarui atau dibangun ulang. Jangan hapus
volume saat redeploy; atur backup volume/database di server Coolify untuk
pemulihan bencana.

Kedua bobot ONNX dataset v8 disalin dari `smartgate-artifacts-Y11N/` dan
`smartgate-artifacts-Y8N/` ke image saat build. Hanya direktori data runtime yang
menjadi volume, sehingga volume tidak menutupi model yang disertakan di image.
Jika build berhenti pada pemeriksaan bobot, pastikan GitHub App/Coolify mengambil
objek Git LFS penuh untuk kedua `best.onnx`.

### 6.4 Verifikasi dan troubleshooting

- Halaman login publik: `https://smartgate.dnkproject.me/login`.
- Status container: **Healthy**; health check internal menguji halaman `/login`
  (endpoint `/api/health` memerlukan autentikasi dan bukan probe publik).
- Pemeriksaan backend terautentikasi: `GET /api/health` setelah login.
- Periksa **Deployment Logs** untuk error build/Git LFS dan **Runtime Logs**
  untuk startup, OCR, atau izin volume.
- Jika Coolify tidak menerbitkan TLS, periksa DNS `A`/`AAAA` dan akses inbound
  TCP `80`/`443`.

Deployment ini menjalankan prototipe pencatatan/pembacaan kendaraan saja.
`AUTO_OPEN` bukan aktuasi gerbang fisik, dan jadwal kendaraan lokal belum
terintegrasi dengan HRApp.

---

## 7. Keamanan

| Area | Kendali |
| :--- | :--- |
| Autentikasi dashboard | JWT HS256, `JWT_SECRET` ≥ 32 byte acak, TTL 8 jam |
| Otorisasi | RBAC: `SATPAM` (alert + override/reject), `SUPERVISOR`, `ADMIN` |
| API internal | Header `X-Internal-Key`, hanya menerima dari subnet Docker internal |
| Transport | TLS di Nginx; RTSP di VLAN kamera terpisah |
| Kredensial | Disimpan di `.env` (izin `600`), tidak pernah masuk repositori |
| Password | Argon2id (atau bcrypt *cost* 12) |
| Audit bypass | Constraint DB mewajibkan `override_by` + `override_note`; tercatat permanen |
| File snapshot | Direktori hanya-baca untuk frontend; nama file berisi UUID sesi, bukan plat |
| Rate limiting | 60 req/menit per IP pada endpoint login, 20/menit pada override |
| Hardening MQTT | Autentikasi pengguna + ACL topik per perangkat, TLS bila *broker* lintas host |
| Retensi | Sesuai [DATABASE.md](DATABASE.md#6-retensi--backup) |

---

## 8. Observabilitas

| Metrik | Sumber | Ambang peringatan |
| :--- | :--- | :--- |
| `gate_decision_latency_seconds` | Backend | p95 > 1.5 s |
| `ai_inference_duration_seconds` | AI worker | p95 > 0.8 s |
| `plate_recognition_rate` | Log harian | < 95% (siang) |
| `sticker_decode_rate` | Log harian | < 90% |
| `false_accept_rate` | Audit manual | > 0.1% |
| `device_offline_total` | Heartbeat | > 0 |
| `mqtt_publish_failures_total` | Backend | > 0 |
| `db_connection_errors_total` | Backend | > 0 |

Log terstruktur JSON dengan `session_id` sebagai korelasi utama; dikumpulkan oleh Loki.

> **Implementasi Prototipe Flask (`app/logging_config.py` & `audit_logs`)**:
> - Rotasi log terpusat via `RotatingFileHandler` ke `data/logs/smartgate.log` (`INFO+`, 10 MB × 5) dan `data/logs/error.log` (`ERROR+`, 10 MB × 5) dengan `SensitiveDataFilter` otomatis untuk menyamarkan kredensial RTSP (`rtsp://user:********@host`), token `SGS1.*`, dan `password=...`.
> - Setiap evaluasi di `app/service.py` mencatat `session_id`, `direction`, `lane_id`, `camera_code`, `plate`, `decision`, dan `log_id`; `app/camera_manager.py` menerapkan *rate-limited logging* (maks 1×/30 detik saat kamera offline).
> - Jejak audit operator terpisah disimpan pada tabel `audit_logs` dan diekspos khusus admin di `GET /api/audit-logs`.

---

## 9. Pengujian

| Jenis | Cakupan | Alat |
| :--- | :--- | :--- |
| Unit | Normalisasi plat, fungsi fusi, aturan keputusan | pytest |
| Integration | Alur push → sesi → keputusan → log | pytest + testcontainers (Postgres, Mosquitto) |
| Kontrak API | Skema request/response sesuai [API.md](API.md) | schemathesis / pytest + httpx |
| AI offline | Dataset gambar uji siang/malam/hujan, ukur akurasi & latensi | skrip benchmark, *confusion matrix* |
| End-to-end | Simulasi CCTV, ESP32 virtual (MQTT *mock*), verifikasi gate terbuka & log | pytest + mosquitto mock |
| Beban | 50 kendaraan/menit, ukur latensi p95 | Locust |
| Failover | Matikan satu per satu: CCTV, AI, MQTT, DB | manual / chaos script |
| UAT | Skenario nyata bersama satpam (warga, karyawan, tamu, tidak dikenal) | checklist manual |

### Target Kelulusan
- Seluruh kasus uji keputusan (9 baris tabel keputusan) lulus.
- Latensi p95 ≤ 1.5 s pada beban 50 kendaraan/menit.
- Setiap bypass tersimpan lengkap dengan foto + identitas satpam.

---

## 10. Pemeliharaan Operasional

| Tugas | Frekuensi | Prosedur |
| :--- | :--- | :--- |
| Cek status container | Harian | `docker compose ps` |
| Cek akurasi OCR | Mingguan | Tinjau `gate_logs` `match_result = LOW_CONFIDENCE` |
| Kalibrasi ROI & *exposure* kamera | Bulanan | Bersihkan lensa, sesuaikan sudut & ROI di config |
| Pembaruan model AI | Per rilis | *Retrain* dengan gambar salah klasifikasi, ekspor ONNX, uji A/B lalu promosikan |
| Backup DB | Harian | `pg_dump` terjadwal → `/mnt/nas/backup` |
| Uji restore | Per kuartal | Restore ke DB sementara dan verifikasi jumlah baris |
| Rotasi JWT secret & kunci internal | Per kuartal | Update `.env`, restart backend |
| Pembersihan snapshot | Harian | Job Celery sesuai `snapshot_retention_days` |
| Uji gate darurat | Bulanan | Tombol darurat fisik dipastikan berfungsi |

---

## 11. Risiko & Mitigasi pada Blueprint Target

| Risiko | Dampak | Mitigasi |
| :--- | :--- | :--- |
| Plat kotor/terhalang | OCR gagal | Manfaatkan stiker khusus sebagai jalur alternatif + bypass satpam |
| Stiker pudar/tergores | Decode gagal | Jalur plat tetap dipakai; jadwalkan penggantian stiker |
| Kamera tergeser angin | ROI meleset | Bracket kokoh + pemeriksaan kalibrasi bulanan + alert penurunan akurasi |
| Hujan/malam | Akurasi turun | Inframerah/IR, lampu LED gate, ambang *confidence* adaptif per kondisi |
| Motor gate mogok | Kendaraan tertahan | Tombol darurat fisik + jalur bypass manual terekam |
| Database lambat | Deteksi gagal | *Fail-safe*: tidak pernah membuka gate otomatis saat DB tidak tersedia |
| Bypass tanpa jejak | Risiko penyalahgunaan | Constraint DB + laporan harian jumlah bypass per satpam |
| Deteksi ganda satu kendaraan | Log ganda | Jendela korelasi sesi + deduplikasi berdasarkan `session_id` |

---

## 12. Roadmap

| Fase | Cakupan |
| :--- | :--- |
| Fase 1 (MVP) | 1 gate, 2 CCTV, OCR plat + stiker, dashboard satpam, auto open, bypass, log |
| Fase 2 | Booking kendaraan operasional penuh, laporan/export, panel admin kendaraan |
| Fase 3 | Multi-gate, RFID UHF sebagai jalur ketiga, analitik akurasi & dasbor KPI |
| Fase 4 | Pembelajaran ulang otomatis dari kasus salah klasifikasi, OCR adaptif per gate |

### Status Hardening Implementasi Prototipe (`Tugas Citra Digital/prototype/`)
- **DevOps & Container (`Dockerfile`)**: Mendukung `ARG INSTALL_OCR=1` untuk menginstal `requirements-ocr.txt` secara default di image produksi (tidak jatuh ke fallback template OCR) serta `--build-arg INSTALL_OCR=0` untuk build ringan CI.
- **Konkurensi & Efisiensi Runtime**: SQLite `WAL` + `busy_timeout=5000` + konsistensi waktu lokal (`localtime`), unpair atomik `OUT → IN`, cache `_motion_gate_enabled` di `CameraManager` (tanpa polling `db.settings()` di loop RTSP), penghentian bersih `mjpeg_generator()` saat kamera nonaktif/non-RTSP, dan filter `SGS_MIN_LOG_SCORE=0.60` (skor `< 60%` tidak masuk `gate_logs`).
- **UI/UX CSP-Safe (`style-src 'self'`, `script-src 'self'`) & Arsitektur Modular**: Topbar dropdown admin **Sistem ▾**, RBAC ketat simulasi 4CH & `Health` khusus `admin`, feature flag `SGS_SHOW_STICKER_UI=0`, toast/modal `<dialog>` non-blocking, lightbox `.thumb`, kalibrasi ROI drag-select, panel lipat **Kendaraan Sedang di Dalam Area** + paginasi/ringkasan/cetak `@media print` di `/logs`, serta modularisasi penuh **6 Flask Blueprints (`app/routes/`)**, **paket repository SQLite (`app/db/`)**, isolasi worker (`create_app(start_workers=...)` + `atexit`), dan **modul frontend JS (`app/static/js/`)** — suite berisi **530 pemeriksaan** (`tests/test_pipeline.py`). Verifikasi penuh terakhir (23 Desember 2026): 40 tes lulus, 1 gagal pada evaluasi OCR dataset nyata (8/20 hasil NRKB valid; ambang 10); dua tes terfokus untuk perubahan label keputusan dan jadwal/izin lokal lulus.

---

## 13. Referensi

- Harani, N. H., Prianto, C., dan Hasanah, M. (2019). *Deteksi Objek dan Pengenalan Karakter Plat Nomor Kendaraan Indonesia Menggunakan Metode CNN Berbasis Python*. Jurnal Teknik Informatika Vol. 11 No. 3. [PDF](artc/658-Article%20Text-963-1-10-20200213.pdf)
- Subekti, I., Hariyono, R. C. S., dan Sorikhi. (2025). *Pengenalan Plat Nomor Kendaraan Menggunakan Algoritma CNN Berbasis Tensorflow*. Remik Vol. 9 No. 3. DOI [10.33395/remik.v9i3.15169](https://doi.org/10.33395/remik.v9i3.15169). [PDF](artc/15169-Article%20Text-24310-1-10-20250811.pdf)
- [Axelera AI — Home Assistant CCTV Object and Motion Detection Using Metis](https://community.axelera.ai/the-axelera-forum-52/home-assistant-cctv-object-and-motion-detection-using-metis-1226) · [`axelera-ai-hub/voyager-sdk`](https://github.com/axelera-ai-hub/voyager-sdk) · [`graffitiwriter/Metis-for-Home-Assistant-Motion-Detection`](https://github.com/graffitiwriter/Metis-for-Home-Assistant-Motion-Detection) — referensi NPU (Axelera Metis), zona deteksi per-koordinat, dan cascaded pipeline untuk LPR.
