# Laporan Audit & Rencana Arsitektur Multi-Kamera 4 Channel (4CH) — Smart Gate System

**Tanggal:** 14 Desember 2026  
**Status:** **SELESAI DIIMPLEMENTASIKAN (Fase 1–4 + 2 Kamera Depan Gerbang, `GATE_VEHICLE_CACHE`, Logbook `/logs`, & WIB GMT+7)** — `tests/test_pipeline.py` (**512 pemeriksaan lulus**)  
**Target Topologi:** 4 Kamera — 2 Kamera Depan Gerbang per Jalur (`2 IN`: Plat Nomor + Jenis Kendaraan & Penguat Plat; `2 OUT`: Plat Nomor + Jenis Kendaraan & Penguat Plat) dengan opsi *Controlled Cross-Lane Assist*  
**Sumber Video:** Hybrid — **IP Camera RTSP** (produksi) + **USB Webcam / Browser WebRTC** (demo/prototipe)  
**Target Hardware:** PC/Laptop **CPU-only** (4–8 Core, RAM 8–16 GB, ONNX Runtime + PaddleOCR)

Referensi terkait: [PRD.md](PRD.md) · [SYSTEM_FLOW.md](SYSTEM_FLOW.md) · [TECHNICAL.md](TECHNICAL.md) · [DATABASE.md](DATABASE.md) · [API.md](API.md)

---

## 1. Ringkasan Eksekutif

Saat ini prototipe Flask (`Tugas Citra Digital/prototype/`) baru dapat mengaktifkan **1 kamera live sekaligus** pada halaman `/camera`, sementara skema lama di database (`gate_devices`) dan modul simulasi (`simulate.py`) hanya memodelkan **2 kamera satu arah (`IN`)** — yaitu `CCTV 1 - Zona Pendekatan` dan `CCTV 2 - Zona Gate`.

Dokumen ini menyajikan:
1. **Audit menyeluruh codebase saat ini** untuk memetakan seluruh titik *hardcoded* 1–2 kamera.
2. **Analisis dampak performa CPU, RAM, dan konflik antrean semaphore** pada perangkat CPU-only (4–8 core, RAM 8–16 GB) saat 4 kamera beroperasi bersamaan.
3. **Arsitektur target 4 kamera (2 IN + 2 OUT + *Controlled Cross-Lane Assist*)** beserta panduan teknis penggunaan kamera sisi seberang agar membantu pembacaan tanpa merusak deteksi arah (*direction*) maupun *pairing dwell time*.
4. **Rencana kerja implementasi bertahap** (persiapan hardware/konfigurasi, skema database, backend RTSP/WebRTC, antrean inferensi, hingga penyesuaian UI `camera.html` & `dashboard.html`).

---

## 2. Audit Dukungan Multi-Kamera Saat Ini

Hasil pemeriksaan langsung pada codebase di `Tugas Citra Digital/prototype/`:

| Komponen / File | Baris Kunci | Temuan & Akar Penyebab Terbatas 1–2 Kamera | Dampak terhadap 4 Kamera |
| :--- | :--- | :--- | :--- |
| `app/templates/camera.html` | `L12–34` | Hanya memiliki **1 elemen `<video id="cam-video">`**, 1 `<canvas id="cam-overlay">`, 1 `<canvas id="cam-canvas">`, 1 dropdown `<select id="cam-device">`, dan 1 tombol switch arah tunggal `#cam-direction` (`IN`/`OUT`). | Operator hanya dapat melihat & memindai 1 kamera pada satu waktu. |
| `app/static/app.js` | `L236–461` | Menggunakan state tunggal (`let stream = null`, `let timer = null`, `let busy = false`) dan hanya membuka 1 sesi `navigator.mediaDevices.getUserMedia()`. Tidak ada dukungan *multi-tile grid* maupun *preview* stream RTSP dari server. | Tidak bisa membuka 2–4 webcam bersamaan ataupun memantau stream IP Camera RTSP. |
| `app/web.py` (`/api/evaluate`) | `L430–466` | Menerima `1..6` file `images`, namun seluruh frame diberi label generik `manual1..manualN` dengan `cctv_role=None` (`L446`). Tidak menerima `device_id`, `camera_code`, `lane_id`, atau `cctv_role`. | Sistem tidak tahu kamera mana yang mengirim frame, sehingga tidak bisa membedakan peran `approach` vs `gate` maupun kamera `IN` vs `OUT` dari request live. |
| `app/web.py` (`/api/simulate`) & `app/simulate.py` | `web.py:L468–488`, `simulate.py:L306–338` | `cctv_pair()` hardcoded menghasilkan tepat **2 frame**: `("cctv1_approach", approach, "approach")` dan `("cctv2_gate", gate, "gate")`. | Simulasi belum menguji skenario 4 kamera (`IN` & `OUT`) maupun skenario *cross-lane assist*. |
| `app/db.py` (`gate_devices`) | `L44–51`, `L174–177` | Tabel `gate_devices` hanya punya kolom dasar (`id, name, direction, cctv_role, rtsp_url, is_active`) dan **belum pernah di-query** oleh `web.py` ataupun `service.py`. `SEED_DEVICES` hanya mengisi **2 kamera arah `'in'`** (tanpa kamera `'out'`). | Registry perangkat belum menjadi *source of truth* bagi runtime; tidak ada tempat menyimpan `source_type` (`rtsp`/`webcam`), `roi_json` per kamera, `lane_id`, `priority`, atau `assist_target_lane`. |
| `app/db.py` (`detection_events` & `gate_logs`) | `L94–145` | `detection_events` belum menyimpan `device_id` (FK ke `gate_devices`), `direction`, maupun flag `is_assist`. `gate_logs` belum mencatat `primary_device_id` dan `assist_used`. | Audit trail belum dapat melacak kamera spesifik mana yang memicu keputusan atau apakah bantuan lintas-kamera digunakan. |
| `app/config.py` | `L67–69` | `DETECTION_ROI` masih **1 nilai global** (`0.05,0.35,0.95,1.0`) yang berlaku sama untuk semua kamera. | Kamera `approach` (jauh, 8–12 m), kamera `gate` (dekat, 2–3 m), dan kamera `OUT` membutuhkan ROI kalibrasi masing-masing agar tidak saling menangkap kendaraan di lajur seberang. |
| `app/service.py` | `L161`, `L490–635` | `_INFERENCE_SLOTS = threading.Semaphore(int(os.getenv("SGS_MAX_CONCURRENT_INFER", "1")))` bersifat global blocking tanpa prioritas maupun *drop-stale-frame*. `evaluate()` sudah mendukung banyak frame dan `sources`, namun belum memisahkan korelasi sesi per jalur (`lane_id`). | Risiko *queue buildup* bila 4 kamera mengirim frame serentak; potensi salah gabung sesi bila frame `IN` dan `OUT` tidak diisolasi. |
| `app/fusion.py` | `L58–94`, `L127–150` | `vote_plate()` baru memberi bobot biner `2.0 if role == "gate" else 1.0`. `fuse_scores()` memberi `multi_camera_bonus` linear per `sources - 1`. | Perlu membedakan bobot peran `gate` (`2.0`), `approach` (`1.0`), dan `assist` (`0.75` pasif) agar frame *assist* tidak mengalahkan bukti kuat kamera utama maupun memberi bonus berlebihan. |
| `app/templates/dashboard.html` | `L39–64` | Masih menampilkan kartu **"Simulasi CCTV 1 + CCTV 2"** tanpa indikator status 4 kamera (*Camera Health Strip* online/offline/FPS) per jalur `IN` dan `OUT`. | Satpam tidak langsung melihat kamera mana yang aktif atau mengalami *degraded mode*. |

### Kesimpulan Audit
Mesin pengenalan inti (`pipeline.py`, `detect_yolo.py`, `ocr.py`, `fusion.py`) **pada dasarnya sudah mendukung multi-frame dan multi-sumber**, sehingga tidak perlu ditulis ulang. Hambatan utama berada pada **lapisan ingest kamera (UI & RTSP worker)**, **registry perangkat (`gate_devices` + ROI per kamera)**, **orkestrasi antrean inferensi**, dan **isolasi sesi per jalur (`IN`/`OUT`)**.

---

## 3. Analisis Dampak Performa CPU & RAM (4 Kamera pada CPU-Only)

### 3.1 Baseline Terukur (1 Kamera, CPU-Only)
Berdasarkan pengukuran aktual di [LAPORAN_KP_TEMUAN.md](LAPORAN_KP_TEMUAN.md) dan [AUDIT_FULL_CODE_ML.md](AUDIT_FULL_CODE_ML.md) (Intel Core i5-8250U 4C/8T, RAM 12 GB):
- **RAM RSS proses tunggal**: **±1,2 GB** (dengan `SGS_USE_ONNX=1` + `SGS_ENABLE_SECONDARY_OCR=0`; model YOLO ONNX & PaddleOCR Rec dimuat sekali sebagai singleton).
- **Latensi & CPU jalur cepat (`fast=1`, 1 frame, `MAX_OCR_CALLS_FAST=2`)**: **±1,4 detik**, beban CPU **±53%** (`SGS_CPU_THREADS = cpu_count // 2`).
- **Latensi jalur penuh (`fast=0`, 3 frame, `MAX_OCR_CALLS_FULL=6`)**: **±4–5 detik**.

### 3.2 Analisis Risiko Jika 4 Kamera Dijalankan Tanpa Orkestrasi

1. **Bottleneck Semaphore (`SGS_MAX_CONCURRENT_INFER=1`) — *Queue Buildup***:
   - Jika 4 kamera masing-masing memicu inferensi tiap 1,5 detik secara kontinu, laju kedatangan permintaan adalah $\lambda = 4 / 1{,}5 \approx 2{,}67\text{ req/dtk}$.
   - Kapasitas 1 slot inferensi CPU adalah $\mu = 1 / 1{,}4 \approx 0{,}71\text{ req/dtk}$.
   - Rasio utilisasi $\rho = \lambda / \mu \approx 3{,}75 > 1{,}0$ → antrean akan menumpuk tak terkendali, thread server Waitress/Flask habis, dan UI akan mengalami *lag* atau *timeout*.
2. **Risiko Menaikkan `SGS_MAX_CONCURRENT_INFER` Secara Naif ke `4`**:
   - Pada CPU 4–8 core, menjalankan 4 inferensi ONNX + PaddleOCR secara paralel menyebabkan *thread thrashing* (CPU terkunci 95–100%), latensi per frame justru membengkak 3–5×, dan lonjakan memori aktivasi sementara.
3. **Risiko Lonjakan RAM**:
   - **Skenario salah (4 proses terpisah / multi-process worker)**: $4 \times 1{,}2\text{ GB} \approx 4{,}8\text{ GB}$ hanya untuk model (belum termasuk OS, browser, dan stream buffer), sangat berisiko *OOM* di mesin RAM 8 GB.
   - **Skenario benar (Single-Process Shared Model + 4 Lightweight Capture Threads)**:
     - 1 instance model YOLO ONNX + PaddleOCR Rec di memori bersama: **±1,2 GB**.
     - 4 thread capture RTSP (decode 720p + *ring buffer* 6 frame per kamera ≈ $4 \times 6 \times 2{,}7\text{ MB} \approx 65\text{ MB}$ + overhead FFmpeg/OpenCV ≈ 150–250 MB): **±0,3–0,4 GB**.
     - Total RAM stabil: **±1,5–1,8 GB** (sangat aman untuk PC RAM 8–16 GB).

### 3.3 Strategi Pengendalian CPU, RAM & Antrean Inferensi

| Parameter / Mekanisme | Rekomendasi Konfigurasi 4CH (CPU-Only) | Alasan Teknis |
| :--- | :--- | :--- |
| **Arsitektur Model** | **Single-Process Singleton** (`SGS_USE_ONNX=1`, `SGS_ENABLE_SECONDARY_OCR=0`) | Mencegah duplikasi RAM model (hemat ~3,6 GB) dan mencegah PyTorch/EasyOCR memuat ±1,5 GB tambahan. |
| **Motion Gate (Pra-Inferensi)** | **Wajib aktif** di setiap RTSP/Webcam stream (deteksi gerak *frame diff* pada ROI *downscale* 320×180, beban < 2% CPU/kamera) | Kamera yang kosong **tidak pernah** masuk antrean YOLO+OCR. Di gerbang nyata, biasanya hanya 1–2 kamera yang benar-benar menangkap kendaraan secara bersamaan. |
| **Adaptive Frame Sampling** | Idle: `0,5 FPS` (hanya motion check); Aktif kendaraan: `2–3 FPS` (maks 3–5 frame per sesi) | Menekan beban decode dan mencegah antrean penuh saat kendaraan berhenti di depan palang. |
| **Semaphore (`SGS_MAX_CONCURRENT_INFER`)** | CPU 4 core / 8 thread: **`1`** (`SGS_CPU_THREADS=4`); CPU 8 core / 16 thread: **`2`** (`SGS_CPU_THREADS=3`) | Menjaga total thread aktif $\le$ jumlah core fisik agar tidak terjadi *thread contention*. |
| **Latest-Frame-Only Priority Queue** | Antrean terbatas **`maxsize=1` per kamera** (frame baru menimpa frame lama yang belum diproses) + **Prioritas `GATE` > `APPROACH` > `ASSIST`** + **TTL frame 1,5 detik** | Menghilangkan *queue buildup* selamanya: sistem tidak pernah membuang CPU untuk memproses frame basi dari 5 detik lalu. |
| **Anggaran OCR Keras & Upscale Lanczos** | Pertahankan `MAX_OCR_CALLS_FAST = 1`, `MAX_OCR_CALLS_FULL = 2` + *early-exit* + upscale otomatis `INTER_LANCZOS4` (`< 56 px → 64 px`) + mode **Plat-Only** default di kamera `gate` | Menjaga batas atas waktu eksekusi deterministik (`±161–175 ms` mode cepat di `onnxruntime`) walau 2 jalur aktif serentak sekaligus menjaga akurasi karakter plat jarak jauh. |
| **Buffer Sementara Kamera 2 (`GATE_VEHICLE_CACHE`)** | Cache RAM per jalur (`LANE_IN` / `LANE_OUT`), TTL `25 detik`, **non-persisten** (tidak menulis `gate_logs` ganda & tidak membuka modal sendiri) | Menyuplai jenis kendaraan (`Mobil`/`Motor`/`Bus`/`Truk`) ke Kamera 1 sekaligus memperkuat akurasi Kamera 1 **`+6%`** saat plat cocok; bila konflik, Kamera 1 (Plat Nomor) menang mutlak. |
| **Resolusi Stream** | **Sub-stream** (`640×360` / `720p` @ 10–15 FPS) untuk *live preview* UI & *motion check*; **Main-stream** (`1280×720` atau `1920×1080` *on-demand* / crop ROI) untuk inferensi | Mengurangi beban decode CPU & bandwidth jaringan LAN hingga 60–70%. |

---

## 4. Pemetaan Peran 4 Kamera & Desain *Controlled Cross-Lane Assist*

### 4.1 Topologi Utama: 2 Kamera `IN` + 2 Kamera `OUT`

```mermaid
flowchart LR
    subgraph LANE_IN["Jalur Masuk (LANE_IN — direction: IN)"]
        C1["CAM 1: cam_in_approach\n(Pendekatan Masuk, 8-12 m)\nBobot vote: 1.0"]
        C2["CAM 2: cam_in_gate\n(Gate Masuk, 2-3 m)\nBobot vote: 2.0 (Prioritas Tinggi)"]
    end

    subgraph LANE_OUT["Jalur Keluar (LANE_OUT — direction: OUT)"]
        C3["CAM 3: cam_out_approach\n(Pendekatan Keluar, 8-12 m)\nBobot vote: 1.0"]
        C4["CAM 4: cam_out_gate\n(Gate Keluar, 2-3 m)\nBobot vote: 2.0 (Prioritas Tinggi)"]
    end

    subgraph CORE["AI Inference & Session Orchestrator"]
        MG["Motion Gate + ROI per Kamera"]
        PQ["Priority Latest-Frame Queue\n(GATE > APPROACH > ASSIST)"]
        INF["Shared ONNX YOLO + PaddleOCR\n(Semaphore 1-2 slot)"]
        SM["Session Manager Terisolasi per Jalur\n(LANE_IN & LANE_OUT)"]
        CA["Controlled Cross-Lane Assist\n(Opsional, Pasif, Fallback-Only)"]
    end

    C1 --> MG
    C2 --> MG
    C3 --> MG
    C4 --> MG
    MG --> PQ --> INF --> SM
    SM -. "Hanya jika OCR_FAILED /\nLOW_CONFIDENCE" .-> CA
    CA -. "Ambil frame buffer sisi seberang\n(is_assist=1, tidak buat log baru)" .-> SM
```

| Kode Kamera (`code`) | Nama Perangkat | Jalur (`lane_id`) | Arah (`direction`) | Peran (`cctv_role`) | Fokus & Fungsi Operasional | Prioritas Antrean | Bobot Voting |
| :--- | :--- | :---: | :---: | :---: | :--- | :---: | :---: |
| `cam_in_gate` | CCTV 1 - Gerbang Masuk (Plat Nomor) | `LANE_IN` | `IN` | `gate` | Default **Plat-Only** (`object_detection_enabled=0`), penentu utama & pemicu modal konfirmasi ≥ `77%` + simpan foto bukti otomatis | 1 (Tinggi) | `2.0` (Prioritas Mutlak) |
| `cam_in_approach` | CCTV 2 - Gerbang Masuk (Jenis Kendaraan & Penguat Plat) | `LANE_IN` | `IN` | `gate_vehicle` | *Vehicle-First* 6 kelas: menentukan jenis kendaraan (`Mobil`/`Motor`/`Bus`/`Truk`) + penguat plat sementara di RAM (TTL `25 dtk`, non-persist) | 2 (Normal) | `1.0` (+6% boost) |
| `cam_out_gate` | CCTV 3 - Gerbang Keluar (Plat Nomor) | `LANE_OUT` | `OUT` | `gate` | Default **Plat-Only**, penentu utama keluar & pemicu *pairing* `Waktu (IN \| OUT)` + `dwell_minutes` (WIB GMT+7) | 1 (Tinggi) | `2.0` (Prioritas Mutlak) |
| `cam_out_approach` | CCTV 4 - Gerbang Keluar (Jenis Kendaraan & Penguat Plat) | `LANE_OUT` | `OUT` | `gate_vehicle` | *Vehicle-First* 6 kelas untuk jalur keluar + penguat plat sementara di RAM (TTL `25 dtk`, non-persist) | 2 (Normal) | `1.0` (+6% boost) |

### 4.2 Jawaban Arsitektural: Bagaimana Jika Kamera Sisi Lain Membantu Membaca (*Cross-Lane Assist*)?

Secara operasional, kebutuhan agar kamera sisi lain dapat membantu membaca kendaraan yang sedang melintas (misalnya saat plat depan kotor/silau/rusak, atau saat mobil baru keluar gerbang lalu plat belakangnya tertangkap kamera sisi seberang) **sangat valid**, namun harus dirancang secara **terkontrol** agar tidak menimbulkan masalah baru:

- **Bahaya jika 4 kamera digabung bebas tanpa isolasi jalur:**
  1. **Polusi Arah (*Direction Pollution*)**: Kendaraan yang baru masuk (`IN`) dan melintas melewati kamera `OUT` bisa memicu log `OUT` palsu 3 detik kemudian, sehingga sistem mengira mobil sudah keluar dengan `dwell_minutes = 0`.
  2. **Salah Pasang Kendaraan (*Cross-Vehicle Contamination*)**: Jika ada 1 mobil masuk di lajur `IN` dan 1 mobil keluar di lajur `OUT` pada detik yang sama, penggabungan sesi tanpa batas dapat mencampur plat mobil A dengan foto mobil B.

- **Desain Terbaik — *Controlled Cross-Lane Assist (Fallback Pasif)*:**
  1. **Isolasi Sesi Primer Wajib**: Sesi `IN` hanya dipicu dan dikorelasikan oleh `cam_in_approach` + `cam_in_gate`. Sesi `OUT` hanya dipicu oleh `cam_out_approach` + `cam_out_gate`.
  2. **Trigger Assist Hanya Saat Dibutuhkan**: Fitur *assist* (diaktifkan per kamera melalui kolom `assist_source_device_id` di `gate_devices`, default nonaktif jika gerbang `IN` dan `OUT` terpisah jauh secara fisik) **hanya dipanggil** apabila sesi primer berakhir `OCR_FAILED` atau `LOW_CONFIDENCE`.
  3. **Mekanisme Lookback Buffer Pasif**:
     - Ketika sesi primer gagal/ragu, *Session Manager* meminta 1–2 frame terbaru (jendela waktu `T .. T+4s`) dari *ring buffer* kamera pendukung (misalnya kamera sisi seberang yang sudutnya menjangkau plat belakang jalur primer).
     - Frame tersebut diproses dengan flag **`is_assist = 1`** dan bobot voting **`0.75`** (tidak boleh mengalahkan hasil valid dari kamera primer).
  4. **Aturan Pengaman Ketat (Fail-Safe)**:
     - Frame `is_assist = 1` **dilarang keras membuat `gate_logs` baru** atau memicu palang di jalur asalnya.
     - Bila keputusan bergantung penuh pada kamera *assist* (kamera primer gagal total), status yang disarankan untuk jalur otomatis adalah **`LOW_CONFIDENCE` (konfirmasi satpam dengan kandidat plat sudah terisi otomatis + foto bukti dari kedua kamera)**, kecuali layout fisik adalah *single-lane portal* (1 jalur bergantian) yang memang bebas dari kendaraan paralel.
     - **Cross-Direction Cooldown (`SGS_CROSS_DIR_COOLDOWN_SECONDS=15`)**: Setelah plat `X` tercatat `IN`, kemunculan plat `X` di kamera `OUT` dalam ≤ 15 detik tidak langsung menutup sesi `IN` sebagai `OUT` (mencegah false exit akibat pantulan/ekor kendaraan).

---

## 5. Rencana Persiapan & Implementasi Bertahap

### Fase 0 — Persiapan Hardware, Jaringan & Kalibrasi Lapangan
1. **Topologi Jaringan & Sumber Video (Mode Hybrid)**:
   - **Produksi (IP Camera RTSP)**: Tempatkan 4 IP Camera pada VLAN/subnet khusus kamera dengan IP statis (`192.168.10.11` s.d. `.14`), aktifkan RTSP H.264, dan sediakan **2 profil stream** per kamera:
     - *Main-stream*: `1280×720` @ 10–15 FPS (CBR 1,5–2 Mbps) untuk inferensi akurat.
     - *Sub-stream*: `640×360` @ 10 FPS untuk *live preview* UI dan *motion gate*.
   - **Demo / Prototipe (USB Webcam WebRTC)**: Jika memakai 4 USB webcam lokal pada 1 PC, gunakan minimal **2 USB Root Hub / Host Controller terpisah** (mis. 2 kamera di port USB-A kiri/belakang + 2 kamera di USB-C/hub bertenaga) dengan resolusi `640×480` atau `1280×720` MJPEG agar bandwidth USB 2.0 tidak jenuh.
2. **Sinkronisasi Waktu**: Aktifkan NTP lokal pada PC server dan seluruh IP Camera agar timestamp korelasi sesi (`session_window_seconds = 3s`) akurat.
3. **Kalibrasi Sudut & ROI per Kamera**:
   - Sudut vertikal kamera disarankan ≤ 30° terhadap plat, sudut horizontal ≤ 25°.
   - Tentukan poligon/kotak ROI (`x1,y1,x2,y2`) masing-masing untuk 4 kamera agar area lajur sebelah tidak ikut terpindai.

### Fase 1 — Penyesuaian Skema Database (`gate_devices`, `detection_events`, `gate_logs`)
Migrasi idempoten di `app/db.py` (SQLite prototipe) dan sinkronisasi dengan `docs/DATABASE.md` (PostgreSQL produksi):

1. **Perluasan Tabel `gate_devices`** (menggantikan seed 2 kamera lama menjadi **4 kamera default**):
   - Tambah kolom:
     - `code TEXT UNIQUE` (`cam_in_approach`, `cam_in_gate`, `cam_out_approach`, `cam_out_gate`)
     - `lane_id TEXT NOT NULL DEFAULT 'LANE_IN'` (`LANE_IN`, `LANE_OUT`)
     - `source_type TEXT NOT NULL DEFAULT 'rtsp'` (`rtsp`, `webcam`, `manual`)
     - `sub_rtsp_url TEXT` (opsional untuk preview & motion check ringan)
     - `webcam_device_id TEXT` (mapping `deviceId` WebRTC di browser untuk mode prototipe)
     - `roi_json TEXT` (override `SGS_DETECTION_ROI` per kamera, mis. `"[0.05,0.35,0.95,1.0]"`)
     - `priority INTEGER NOT NULL DEFAULT 2` (`1` = gate, `2` = approach)
     - `assist_source_code TEXT` (opsional, kode kamera pendukung lintas-jalur)
     - `status TEXT NOT NULL DEFAULT 'OFFLINE'` (`ONLINE`, `OFFLINE`, `DEGRADED`)
     - `last_seen_at TEXT`
2. **Perluasan Tabel `detection_events`**:
   - Tambah kolom `device_id INTEGER REFERENCES gate_devices(id)`, `camera_code TEXT`, `direction TEXT`, dan `is_assist INTEGER NOT NULL DEFAULT 0`.
3. **Perluasan Tabel `gate_logs`**:
   - Tambah kolom `primary_device_id INTEGER REFERENCES gate_devices(id)`, `lane_id TEXT`, dan `assist_used INTEGER NOT NULL DEFAULT 0`.
4. **Seed Default 4 Kamera**:
   - `cam_in_approach` (`IN`, `approach`, `LANE_IN`, prioritas 2)
   - `cam_in_gate` (`IN`, `gate`, `LANE_IN`, prioritas 1)
   - `cam_out_approach` (`OUT`, `approach`, `LANE_OUT`, prioritas 2)
   - `cam_out_gate` (`OUT`, `gate`, `LANE_OUT`, prioritas 1)

### Fase 2 — Backend Ingest Hybrid, Motion Gate & Priority Inference Queue
1. **Modul `app/camera_manager.py` (Baru pada fase implementasi)**:
   - Mengelola hingga 4 worker thread RTSP (`cv2.VideoCapture` dengan *auto-reconnect exponential backoff* dan *heartbeat* ke `gate_devices.last_seen_at`).
   - Menyimpan *ring buffer* 6 frame terbaru per kamera di memori.
   - Menjalankan *motion gate* ringan pada ROI kamera sebelum mengirim kandidat ke antrean inferensi.
   - Menyediakan endpoint *live preview* MJPEG ringan (`GET /api/cameras/<code_or_id>/stream`) atau snapshot (`GET /api/cameras/<code_or_id>/snapshot`) untuk UI.
2. **Penyesuaian `app/service.py` & `app/fusion.py`**:
   - Perluas `evaluate()` agar menerima `device_id`/`camera_code`, `lane_id`, dan ROI spesifik kamera (fallback ke `config.DETECTION_ROI`).
   - Terapkan **Priority Latest-Frame Queue** di depan `_INFERENCE_SLOTS` (`GATE` > `APPROACH` > `ASSIST`) dengan TTL frame 1,5 detik.
   - Pisahkan korelasi sesi berdasarkan `lane_id` (`LANE_IN` dan `LANE_OUT` berjalan independen), dan tambahkan *hook* opsional `_try_cross_lane_assist()` bila sesi primer gagal/ragu.
   - Perluas bobot `fusion.vote_plate()`: `gate = 2.0`, `approach = 1.0`, `assist = 0.75`.
   - Tambahkan *cross-direction cooldown* (`SGS_CROSS_DIR_COOLDOWN_SECONDS=15`) di samping cooldown per `(direction, plate_text)`.
3. **Penyesuaian API di `app/web.py`**:
   - `GET /api/cameras` — daftar 4 perangkat dari `gate_devices` beserta status `ONLINE`/`OFFLINE`, FPS, dan `last_seen_at`.
   - `POST /api/cameras/<id>/config` *(role: `admin`)* — ubah `source_type` (`rtsp`/`webcam`), `rtsp_url`, `roi_json`, `is_active`, `assist_source_code`.
   - Perluas `POST /api/evaluate` agar menerima `camera_code` / `device_id` dan `cctv_role` (selain `direction`).
   - Perluas `POST /api/simulate` agar mendukung mode simulasi 2 kamera (`IN`/`OUT`) maupun 4 kamera (*dual-lane* + uji *cross-lane assist*).

### Fase 3 — Penyesuaian UI `/cameras/settings`, `camera.html`, `dashboard.html` & `app.js`
1. **Halaman Pengaturan Kamera 4CH (`/cameras/settings`, Khusus Role `admin`)**:
   - **Manajemen 1–4 Slot Fleksibel**: Setiap slot (`cam_in_approach`, `cam_in_gate`, `cam_out_approach`, `cam_out_gate`) dapat diaktifkan atau dinonaktifkan secara independen tanpa memicu error bila kamera di lapangan belum terpasang lengkap (mis. baru 1–2 kamera).
   - **Pemilihan Sumber Hybrid per Slot**: Admin dapat memilih `source_type` per slot antara **IP Camera RTSP** (`rtsp_url` main-stream + `sub_rtsp_url` opsional) atau **USB Webcam WebRTC** (`webcam_device_id` dari enumerasi perangkat browser).
   - **Pengaturan Arah, Jalur, Peran & Prioritas**: Input terstruktur untuk `direction` (`IN`/`OUT`), `lane_id` (`LANE_IN`/`LANE_OUT`), `cctv_role` (`approach`/`gate`), dan `priority` (`1`=Tinggi/Gate, `2`=Normal/Approach).
   - **Kalibrasi ROI Visual Interaktif (`roi_json`: `[x1, y1, x2, y2]`)**: Kanvas interaktif di atas snapshot preview tiap kamera (slider/input koordinat ternormalisasi + kotak ROI *live* pada `<canvas>`) agar admin dapat mengkalibrasi zona baca plat tiap kamera secara visual.
   - **Kontrol *Motion Gate* & *Cross-Lane Assist***: Toggle global/per-sistem untuk `motion_gate_enabled`, `cross_lane_assist_enabled`, `cross_dir_cooldown_seconds` (default `15` detik), serta pemilih `assist_source_code` per kamera.
   - **Tombol *Test Stream* & *Hot-Reload***: Tombol **Uji Koneksi (Test Stream)** memanggil `POST /api/cameras/<id>/test` untuk memverifikasi stream RTSP dan menampilkan 1 frame uji (JPEG) sebelum disimpan. Saat konfigurasi disimpan (`POST /api/cameras/<id>/config`), perubahan ditulis ke `gate_devices` & `system_settings` lalu *camera worker* langsung di-*hot-reload* tanpa restart server.
   - **Keamanan & Kepatuhan CSP**:
     - Dilindungi `@auth.login_required` dan `@auth.admin_required` (role `satpam`, `hrga`, `beacukai` ditolak **`HTTP 403`**).
     - Seluruh aksi mutasi wajib menyertakan token **CSRF** (`X-CSRF-Token` / field `csrf`).
     - ***Credential Masking***: Kredensial di URL RTSP (`rtsp://user:pass@host/...`) disamarkan (`rtsp://user:****@host/...`) saat dikirim kembali ke UI/API; saat admin menyimpan tanpa mengubah password tersamar, password asli di DB tetap dipertahankan.
     - Mematuhi CSP ketat (`style-src 'self'`, tanpa inline `style="..."` maupun `<script>` inline).
2. **Halaman `/camera` (`camera.html` & `app.js`) — Grid Multi-Kamera 2×2 (4 Slot)**:
   - Ubah tampilan tunggal menjadi **Grid 2×2 responsif**:
     - Baris atas (Jalur Masuk `IN`): Slot 1 (`CAM 1 — IN Approach`) & Slot 2 (`CAM 2 — IN Gate`).
     - Baris bawah (Jalur Keluar `OUT`): Slot 3 (`CAM 3 — OUT Approach`) & Slot 4 (`CAM 4 — OUT Gate`).
   - Setiap slot memiliki:
     - Badge arah (`IN` / `OUT`), peran (`Approach` / `Gate`), status (`ONLINE` / `OFFLINE` / `IDLE` / `NONAKTIF`), dan indikator sumber (`RTSP` vs `Webcam`).
     - Pemilih sumber per slot: pada mode **Webcam**, masing-masing slot bisa memilih `deviceId` berbeda dari `enumerateDevices()`; pada mode **RTSP**, menampilkan feed `<img>` MJPEG / polling snapshot dari server.
     - Canvas overlay ROI & bounding box independen per slot.
     - Tombol kontrol global (**Aktifkan Semua**, **Matikan Semua**, **Auto Scan Multi-Slot Terjadwal/Round-Robin**) serta tombol aksi per slot (**Scan & Simpan Log**).
   - Pada mode **Browser WebRTC Auto Scan** (4 USB webcam): `app.js` menggunakan **penjadwalan bergilir (*round-robin*)** dengan antrean tunggal di klien, bukan menembak 4 request `/api/evaluate` serentak.
3. **Halaman Dashboard (`dashboard.html`) & Detail Log (`log_detail.html`)**:
   - Tambahkan **Camera Health Strip (4 Kartu Ringkas)**: status 4 kamera (`IN Approach`, `IN Gate`, `OUT Approach`, `OUT Gate`) yang diperbarui otomatis lewat `/api/alerts`.
   - Perbarui panel simulasi menjadi **Simulasi Multi-Kamera (2CH / 4CH — IN & OUT)** lengkap dengan opsi uji *Cross-Lane Assist*.
   - Tambahkan informasi sumber kamera (`camera_code`, `lane_id`, dan badge `Cross-Lane Assist` bila `assist_used=1`) pada tampilan detail log (`log_detail.html`).

### Fase 4 — Pengujian & Validasi Kriteria Terima (Acceptance Criteria)
1. **Unit & Integration Test (`tests/test_pipeline.py`)**:
   - Migrasi `gate_devices` dari 2 kamera lama ke 4 kamera tanpa memutus DB lama.
   - Isolasi sesi `LANE_IN` vs `LANE_OUT` (kendaraan masuk & keluar bersamaan tidak saling mencampur plat).
   - Pengujian *Cross-Lane Assist*: frame `assist` tidak boleh membuat log baru dan tidak boleh memicu false `OUT` dalam jendela *cross-direction cooldown*.
   - Pengujian *Latest-Frame-Only Queue*: frame usang (> 1,5 detik) dibuang, prioritas `gate` mendahului `approach`.
2. **Uji Beban CPU & RAM (4 Kamera Aktif Bersamaan di CPU-Only)**:
   - 4 stream aktif dalam kondisi idle (motion gate aktif): **CPU < 25%**, **RAM < 2,0 GB**.
   - 2 jalur aktif serentak (kendaraan di `IN` dan `OUT` bersamaan): **CPU terkendali ≤ 75–85%**, tidak ada *queue buildup*, latensi keputusan jalur otomatis tetap **≤ 2,5 detik** (CPU-only) / **≤ 1,5 detik** (dengan GPU/NPU).
   - Uji *failover* 1 kamera mati (mis. `cam_in_approach` offline): jalur `IN` tetap berjalan menggunakan `cam_in_gate` dengan status `DEGRADED`.

---

## 6. Variabel Lingkungan Baru yang Direncanakan (4CH)

| Variabel | Default | Fungsi |
| :--- | :--- | :--- |
| `SGS_CAMERA_MODE` | `hybrid` | Mode ingest kamera (`hybrid`, `rtsp`, `webcam`) |
| `SGS_CAM_IN_APPROACH_RTSP` | `(kosong)` | URL RTSP Kamera 1 (Pendekatan Masuk) |
| `SGS_CAM_IN_GATE_RTSP` | `(kosong)` | URL RTSP Kamera 2 (Gate Masuk) |
| `SGS_CAM_OUT_APPROACH_RTSP` | `(kosong)` | URL RTSP Kamera 3 (Pendekatan Keluar) |
| `SGS_CAM_OUT_GATE_RTSP` | `(kosong)` | URL RTSP Kamera 4 (Gate Keluar) |
| `SGS_MOTION_GATE_ENABLED` | `1` | Aktifkan deteksi gerak ringan sebelum YOLO+OCR pada stream RTSP |
| `SGS_ENABLE_CROSS_LANE_ASSIST` | `0` | Aktifkan (`1`) bantuan baca lintas-kamera pasif saat sesi primer `OCR_FAILED`/`LOW_CONFIDENCE` |
| `SGS_CROSS_DIR_COOLDOWN_SECONDS` | `15` | Cooldown minimum antar arah (`IN` → `OUT`) untuk plat yang sama agar ekor kendaraan tidak memicu log keluar palsu |
| `SGS_INFER_FRAME_TTL_SECONDS` | `1.5` | Batas usia frame di antrean inferensi sebelum dibuang (*drop stale frame*) |
