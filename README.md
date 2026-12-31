# Smart Gate System

Prototipe **pembacaan plat nomor kendaraan dan digitalisasi pencatatan kendaraan** untuk satu gerbang. Aplikasi menggunakan **Python + Flask + SQLite**, deteksi plat/kendaraan **YOLO11n (dataset v8, multi-class) ONNX** dan **PaddleOCR**, lalu menyimpan hasil pembacaan, foto bukti, arah kendaraan, waktu, dan metadata pada log kendaraan. Parser memeriksa struktur TNKB/NRKB berdasarkan Perpol Nomor 7 Tahun 2021. Hasil keputusan seperti `AUTO_OPEN` adalah **status otorisasi di aplikasi**, bukan perintah ke palang atau bukti bahwa gerbang fisik telah terbuka.

> **Penamaan model:** YOLO11n adalah model default; YOLOv8n adalah model pembanding. “Dataset v8” dan `smartgate-colab-v8-*` menandai versi dataset/eksperimen multi-kelas, bukan versi arsitektur YOLO11n.

## Batas Lingkup Akademik

| Karya | Judul kerja (perlu disetujui pembimbing) | Batas lingkup |
| :--- | :--- | :--- |
| **Kerja Praktik (KP)** | **Implementasi Pembacaan Plat Nomor Kendaraan dan Digitalisasi Pencatatan Kendaraan di PT Quty Karunia (One Gate)** | Pembacaan plat dari citra/kamera dan pencatatan digital kendaraan beserta bukti dan log. Tidak mencakup integrasi aktuator gerbang atau HRApp. |
| **Skripsi (rencana)** | **Pengembangan Sistem Pembacaan Plat Nomor dan Pencatatan Kendaraan Terintegrasi HRApp (HRGA Booking Kendaraan)** | Rencana lanjutan; integrasi ke HRApp hanya menjadi lingkup jika disetujui dan benar-benar dikerjakan. Bukan fitur prototipe saat ini. |

Fitur QR bertanda tangan tersedia sebagai komponen opsional di kode, tetapi antarmuka stiker nonaktif secara default dan bukan fokus KP. RFID, ESP32/relay/palang fisik, serta koneksi ke **HRApp eksternal** belum terintegrasi. Tabel `/bookings` saat ini adalah modul lokal prototipe dan tidak sama dengan HRApp. Rencana tersebut dipisahkan dari implementasi pada dokumen terkait.

---

## Struktur Repositori

| Path | Isi & Peran |
| :--- | :--- |
| [`docs/`](docs/) | Dokumentasi prototipe, lampiran akademik, audit historis, dan blueprint/rencana. Status implementasi atau rencana dicantumkan pada setiap dokumen. |
| [Galeri Screenshot UI KP](docs/images/laporan_kp/ui/DAFTAR_SCREENSHOT_UI_KP.md) | Tangkapan layar rute utama aplikasi dari database demonstrasi terisolasi; bukan bukti uji lapangan. |
| [`Tugas Citra Digital/prototype/`](Tugas%20Citra%20Digital/prototype/) | **Aplikasi prototipe Flask**: pipeline pengolahan citra, detektor YOLO/OpenCV, OCR + normalisasi NRKB, antarmuka pemindaian dan pencatatan, serta test suite |
| `smartgate-artifacts-*/` | Artefak hasil training Colab/Kaggle (`best.pt`, `best.onnx`, `evaluation_summary.json`, `results.csv`, `confusion_matrix.png`) untuk YOLOv8n dan YOLO11n |

---

## Menjalankan Aplikasi (Prototype)

```powershell
cd "Tugas Citra Digital/prototype"

# 1. Pasang dependensi inti + backend OCR default (PaddleOCR)
pip install -r requirements.txt

# 2. (Opsional tapi disarankan) Pasang runtime deteksi YOLO
pip install -r requirements-yolo.txt

# 3. Salin/unduh bobot YOLO (`best.onnx` & `best.pt`) ke runs/detect/
#    Prioritas otomatis: dataset v8 (smartgate-colab-v8-*) -> fallback dataset v7 (smartgate-colab-v7-*)
python tools\fetch_weights.py

# 4. Jalankan server (development, produksi via Waitress, atau Docker)
python run.py
# mode produksi lokal:
python run.py --prod --host 127.0.0.1 --port 5000
# atau via Docker Compose (salin .env.example -> .env terlebih dahulu):
copy .env.example .env
docker compose up -d --build
```

Buka `http://localhost:5000` dan login terlebih dahulu (seluruh halaman dan endpoint `/api/*` dilindungi autentikasi sesi + RBAC + CSRF):
- **Admin**: `admin` / `admin123` (akses penuh: menu dropdown **Sistem ▾** berisi Pengaturan Kamera, Audit Operator, Training, & Health, simulasi 4CH `/api/simulate`, pengaturan model/ambang `/api/settings`, CRUD master kendaraan `/vehicles`, jadwal `/bookings`, dan seluruh log audit)
- **Satpam**: `satpam1` / `satpam123` (dashboard, kamera, foto manual, pencatatan log `IN`/`OUT`, `MANUAL_OVERRIDE` / `REJECTED`, dan lihat log; ditolak 403 dari simulasi & pengaturan sistem)
- **HRGA**: `hrga1` / `hrga123` (*read-only* pada log & master kendaraan, manajemen jadwal/izin lokal `/bookings`, serta ekspor CSV; ditolak 403 dari aksi keputusan dan pengaturan AI)
- **Bea Cukai**: `beacukai1` / `beacukai123` (*read-only* khusus pengawasan logistik/kepabeanan — default terfilter `CARGO_LOGISTIC` — melihat snapshot bukti plat & dokumen BC, serta ekspor CSV; ditolak 403 dari seluruh aksi mutasi)

> **Keamanan Kredensial**: Ganti password default sebelum menjalankan di jaringan lokal dengan mengatur variabel lingkungan `SGS_ADMIN_PASSWORD`, `SGS_SATPAM_PASSWORD`, `SGS_HRGA_PASSWORD`, `SGS_BEACUKAI_PASSWORD`, dan `SGS_SECRET_KEY`, lalu jalankan `python run.py --reset-db`.

### Pembacaan dan Pencatatan Kendaraan (Prototipe)

Fitur di bawah adalah kapabilitas perangkat lunak prototipe, bukan klaim bahwa
seluruhnya sudah dipakai di lokasi KP atau terhubung ke perangkat gerbang fisik.
`AUTO_OPEN` berarti hasil keputusan/otorisasi tersimpan di aplikasi; tidak ada
perintah motor/relay yang dijalankan oleh prototipe.

- **Pairing Otomatis `IN` ↔ `OUT`, Logbook `Waktu (IN | OUT)` (`rowspan="2"`), Foto Bukti & Zona Waktu WIB (`GMT+7`)**: Setiap log `OUT` otomatis dipasangkan ke log `IN` terbuka terbaru dengan plat sama (`paired_log_id`, `dwell_minutes`), ditampilkan pada `/logs` dalam format logbook gerbang (**`Tanggal | Plat Nomor | Driver | Vendor | Waktu (IN | OUT) | Foto | Dokumen`**) dengan tanggal `DD-MM-YYYY` dan seluruh pencatatan waktu terkunci ke **GMT+7 (Asia/Jakarta / WIB)**. Konfirmasi modal `/camera` otomatis menyimpan foto bukti beranotasi, dan operator dapat mengunggah/mengganti foto bukti via `/logs/<id>`. Deteksi dengan skor fusi di bawah **`60%`** (`SGS_MIN_LOG_SCORE=0.60`) otomatis disaring agar tidak mengotori log.
- **Klasifikasi Kunjungan & Dokumen Pabean**: Mendukung kategori `COMPANY_CAR`, `EMPLOYEE`, `CARGO_LOGISTIC`, dan `GUEST`, lengkap dengan jenis dokumen (`BC 2.3`, `BC 2.5`, `BC 2.7`, `BC 4.0`, `BC 4.1`, `SURAT_JALAN`), nomor dokumen/aju, dan nomor segel (*seal*) yang dapat diisi di modal `/camera` maupun `/logs/<id>` untuk seluruh kategori kunjungan.
- **Jadwal lokal (`vehicle_bookings`)**: Modul jadwal/izin lokal prototipe dapat mengisi metadata saat pemindaian. Fitur ini bukan integrasi dengan HRApp dan berada di luar lingkup KP yang diusulkan.
- **Ekspor Laporan Excel-Ready**: Endpoint `GET /api/logs/export.csv` menghasilkan berkas CSV UTF-8 dengan BOM sesuai filter aktif (`q`, `direction`, `visit_category`, `status=UNCLOSED_IN`, `bc_doc_type`, `date_from`, `date_to`). Lihat rincian perubahan di [`CHANGELOG.md`](CHANGELOG.md).
- **Konfigurasi kamera prototipe**: UI menyediakan slot kamera dan backend memiliki worker stream RTSP serta dukungan webcam browser. Ini menjelaskan dukungan perangkat lunak, bukan validasi deployment empat kamera serentak di lokasi KP. Rencana dan status rinci ada di [`docs/RENCANA_MULTI_KAMERA_4CH.md`](docs/RENCANA_MULTI_KAMERA_4CH.md).
- **Antarmuka Operator React 19 + Vite + TypeScript + Tailwind CSS v4 SPA (`/app/*`, `SGS_UI_MODE=spa|legacy`, `APP_VERSION = "2026.12.31a"`, 0 Inline Style, 0 CDN Eksternal)**:
  - Frontend modern di [`Tugas Citra Digital/prototype/frontend/`](Tugas%20Citra%20Digital/prototype/frontend/) dengan **Solid Industrial Dark/Light Theme** (toggle tersimpan di `localStorage`), Slim Sticky Topbar (`52px`) + mobile drawer (`≤ 860px`), Role Hierarchy Badges (`ADMIN`/`SATPAM`/`HRGA`/`BEACUKAI`), komponen plat TNKB `PlateChip`, 4CH WebRTC/RTSP overlay `object-fit: contain` + kalibrasi ROI visual, galeri 7 tahap pipeline pada `/app/logs/:id`, modal CRUD, `LogQuickModal`, `ConfirmDialog`, dan `ImageLightbox` (`1:1`).
  - Disajikan berdampingan oleh Flask melalui [`app/routes/spa.py`](Tugas%20Citra%20Digital/prototype/app/routes/spa.py) di `/app/*` tanpa menghapus template Jinja2 legacy; alihkan root `/` lewat `SGS_UI_MODE=spa|legacy`, dan dibangun dalam **single-container multi-stage `Dockerfile`** (`node:22-alpine` → `python:3.11-slim`, 0 runtime Node di produksi).
  - Didukung lapisan JSON API lengkap (`/api/auth/*`, `/api/vehicles`, `/api/bookings`, `/api/dashboard/summary`, `/api/logs/<id>`, `/api/training/summary`) dengan RBAC + CSRF (`POST`/`PUT`/`PATCH`/`DELETE`), terverifikasi oleh **567 pemeriksaan otomatis** (`tests/test_pipeline.py`). Modal `/camera` mengonfirmasi keputusan aplikasi; tidak mengendalikan palang fisik.
- **Logging Terpusat, Sanitasi Kredensial & Jejak Audit Operator (`app/logging_config.py`, `audit_logs`, `/audit-logs`)**: Rotasi log otomatis (`data/logs/smartgate.log` & `error.log`, 10 MB × 5 backup) dengan `SensitiveDataFilter` yang menyamarkan password RTSP & token `SGS1.*`, SQLite `WAL` + `busy_timeout=5000` per koneksi, *stale pairing guard* (`SGS_MAX_PAIR_DWELL_HOURS=168`), serta halaman UI **`/audit-logs`** & endpoint `GET /api/audit-logs` *(khusus `admin`)* untuk memfilter dan meninjau jejak login, override, serta perubahan kendaraan/booking/kamera/pengaturan.

---

## Vehicle-First Multi-Class (v8) & Otorisasi Jadwal / Izin

Bagian teknis berikut mendeskripsikan implementasi model dan logika aplikasi.
Keputusan aplikasi tidak mengendalikan aktuator gerbang, dan modul jadwal lokal
tidak berkomunikasi dengan HRApp.

**Skema 6 kelas** (`plat-nomor/data_v8_multiclass.yaml`, urutan wajib):
`0 number-plate` · `1 car` · `2 motorcycle` · `3 bus` · `4 truck` · `5 person`.

Satu model **Multi-Class ONNX** (*Single-Pass*, tanpa memuat PyTorch di runtime
web) mendeteksi kendaraan + plat + person sekaligus. Detektor membaca `nc`
model otomatis:

- `nc >= 6` (v8) → **Vehicle-First Containment Gate aktif**. Kandidat `number-plate`
  hanya diteruskan ke OCR bila **berada di dalam kotak kendaraan**
  (`intersection_area / plate_area >= 0.65` **atau** pusat plat di dalam bbox
  kendaraan + margin `5%`), dan tidak sekadar berada di kotak `person`.
- `nc == 1` (v7 Legacy `number-plate`) → gate **dilewat** (kompatibilitas mundur,
  tanpa regresi).

**Fast-Exit 0 panggilan OCR.** Tanpa kendaraan (hanya `person` membawa plat,
pohon/dinding, atau frame kosong) pipeline berhenti sebelum PaddleOCR dengan
alasan *"Tidak ada kendaraan terdeteksi — objek non-kendaraan/manusia membawa
plat diabaikan"*. Overlay kamera menggambar kotak kendaraan **cyan `#00e5ff`**
(label `car 0.91` / `motorcycle 0.88` / `truck 0.85`), kotak plat **hijau
`#22e06a`** di dalamnya, dan `person` tipis/redup sebagai info diagnostik.

**Pencocokan jadwal lokal (`vehicle_bookings`).** Plat yang hanya diinput pada
modul lokal `/bookings` dapat memenuhi aturan otorisasi aplikasi jika jadwal
aktif dan dalam rentang waktu. Status `AUTO_OPEN` yang dihasilkan tetap hanya
keputusan di database prototipe—bukan gerbang fisik yang terbuka, dan bukan
hasil integrasi HRApp. Pencocokan plat kebal spasi dan huruf besar-kecil
(`B 1234 XYZ` == `B1234XYZ`).

**Tooling dataset v8** — `tools/autolabel_multiclass.py` (semi-auto-label 6 kelas
dari pretrained COCO, mempertahankan label `0 number-plate`, mode `--dry-run`,
statistik per kelas, dan profil hard-negative `person_with_plate` / `trees_walls`),
`tools/categorize_dataset.py` (pemindai & kategorisasi **seluruh foto sumber
nyata** di `plat-nomor/` ke kategori Vehicle-First — `plate_in_vehicle`,
`person_with_plate`, `plate_outside`, `plate_no_vehicle`, `vehicle_no_plate`,
`person_only`, `background`, `empty_label` — memakai model COCO nyata dan fungsi
containment yang sama dengan runtime, dengan opsi `--manifest`), serta
`tools/prepare_kfold.py --multiclass` (stratifikasi 6 kelas + background).
Detail lengkap di [`docs/TRAINING_GUIDE.md`](docs/TRAINING_GUIDE.md) dan
[`docs/TECHNICAL.md`](docs/TECHNICAL.md).

**Kebijakan foto: HANYA foto nyata.** Generator citra sintetis
(`tools/make_samples.py`) beserta 12 gambar rendernya sudah dihapus permanen.
Contoh foto untuk uji manual (`data/samples/`) kini berisi **foto nyata** plat
nomor Indonesia dari Wikimedia Commons (berlisensi bebas), lengkap dengan
atribusi di `dataset_extra/SOURCES.md` dan `data/samples/SOURCES.md`. Folder
tersebut di-`.gitignore` karena setiap foto punya syarat lisensi masing-masing.
Rincian inventaris data, skema kategori Vehicle-First, hasil pembersihan, dan
temuan kualitas data ada di [`docs/DATASET_CATEGORIZATION.md`](docs/DATASET_CATEGORIZATION.md).

---

## Arsitektur Pengenalan Plat, Huruf, dan Angka (ALPR Pipeline)

Pipeline pengenalan dirancang berlapis di [`app/pipeline.py`](Tugas%20Citra%20Digital/prototype/app/pipeline.py), [`app/detect_yolo.py`](Tugas%20Citra%20Digital/prototype/app/detect_yolo.py), [`app/ocr.py`](Tugas%20Citra%20Digital/prototype/app/ocr.py), dan [`app/fusion.py`](Tugas%20Citra%20Digital/prototype/app/fusion.py):

1. **Seleksi Spasial & ROI Gerbang (`detection_roi` & `filter_gate_zone`)**:
   - Memotong area atas frame kamera lebar (`SGS_DETECTION_ROI=0.05,0.35,0.95,1.0`) sebelum pra-pemrosesan agar wajah/jaket/latar atas tidak memicu false positive dan menghemat komputasi CPU.
   - Menyaring kandidat di luar zona gerbang dan memilih kendaraan terdekat kamera.
2. **Deteksi Multi-Class Vehicle-First & Gerbang Kualitas Visual (`detect_objects` / `detect_plates`)**:
   - Menggunakan **YOLO11n pada dataset v8 (multi-class, 6 kelas)** sebagai model default runtime prototipe CPU-only via `ONNX Runtime` / `OpenCV DNN ONNX` (`SGS_USE_ONNX=1`, `best.onnx` 10,67 MB, `ORT_ENABLE_ALL`, `SGS_YOLO_CONF=0.35`, `SGS_YOLO_IOU=0.45`, *class-aware NMS*). Varian **YOLOv8n pada dataset v8** (`12,78 MB`) dapat dipilih; tersedia pula fallback otomatis untuk model legacy dataset v7 (`nc=1`) dan detektor morfologi-kontur OpenCV klasik.
   - Menjalankan **Vehicle-First Containment Gate**: hanya kandidat `0: number-plate` yang berada di dalam kotak kendaraan (`1: car`, `2: motorcycle`, `3: bus`, `4: truck`) yang diteruskan ke OCR; frame tanpa kendaraan (termasuk manusia membawa plat) langsung **Fast-Exit (`0` panggilan OCR)**.
   - Setiap kandidat plat juga lolos *geometry gate* (rasio aspek & proporsi luas), *texture gate* (tepi Canny pada kanal LAB), *plate border score*, serta *glyph plausibility*.
3. **Penyempitan Pita Teks & Restorasi Crop (`snap_to_text_band`, `pad_crop`, `enhance_plate`, `deglare`)**:
   - Memangkas bodi/lampu dari kandidat plat, mengembalikan margin tepi (`pad_crop`) agar lengan huruf seperti `Y`, `G`, `4` tidak terpotong, serta menerapkan median blur 3×3 (anti-moiré monitor), CLAHE, penutupan morfologi, dan *unsharp mask* pada saat retry.
4. **Pengenalan Karakter & Koreksi Struktur NRKB (`read_plate_robust`, `normalize_plate`, `best_plate_text`)**:
   - **Jalur Cepat (Recognizer-Only)**: Memakai `PP-OCRv6_medium_rec` langsung pada pita teks plat tanpa *text detector* (~6× lebih cepat di CPU), dengan verifikasi silang zoom 2× pada tingkat keyakinan menengah.
   - **Pemisahan 4 Digit Masa Berlaku (`MMYY`)**: Memisahkan baris bawah / 4 digit angka masa berlaku TNKB (2 digit awal bulan `01–12`, 2 digit belakang tahun, mis. `12·28`, `04 27`) dari baris nomor plat utama.
   - **Disambiguasi Huruf vs Angka Berbasis Blok (Perpol No. 7 Tahun 2021)**: Memecah string ke struktur `[Kode Wilayah 1–2 Huruf] [Nomor Urut 1–4 Angka] [Seri Akhir 1–3 Huruf]` dengan aturan mutlak **tidak ada angka pada blok alfabet dan tidak ada alfabet pada blok angka**. Sengketa karakter mirip (`B/8`, `D/0/O`, `I/1/L`, `S/5`, `G/6`, `Z/2`, `T/7`, `A/4`, `Q/O`) diputus sesuai posisinya di blok huruf atau blok angka, divalidasi terhadap daftar kode wilayah `VALID_PREFIXES` dan alokasi nomor urut registrasi (Umum vs Polda Metro Jaya).
   - **Hard Gate & Multi-Frame Voting (`vote_plate`)**: Teks yang tetap melanggar format NRKB (mis. nomor diawali `0` atau tanpa kode wilayah huruf) ditolak sebagai `OCR_FAILED`; pada sesi multi-frame, voting mayoritas berbobot kamera gate (`2.0×`) menentukan hasil akhir.

### Aturan Pembacaan TNKB & NRKB (Peraturan Kepolisian Nomor 7 Tahun 2021)

Sistem menegakkan aturan identifikasi plat nomor kendaraan Indonesia mengacu pada **Perpol Nomor 7 Tahun 2021** tentang Registrasi dan Identifikasi Kendaraan Bermotor:

1. **Pola Struktur Karakter TNKB**:
   - Struktur baku terdiri atas 3 blok: **`[Kode Wilayah (Alfabet)] [Nomor Urut (1–4 Angka)] [Seri Akhir (Alfabet)]`**.
   - Kombinasi yang sah mengikuti alokasi daerah Polda masing-masing:
     - **Kode Wilayah 1 Huruf**: `[A] [9999] [AAA]`, `[A] [9999] [AA]`, atau `[A] [9999] [A]` (contoh: `B 1234 XYZ`, `D 1234 AB`, `L 1234 A` — dengan nomor urut 1 s.d. 4 digit angka).
     - **Kode Wilayah 2 Huruf**: `[AA] [9999] [A]`, `[AA] [9999] [AA]`, atau `[AA] [9999] [AAA]` (contoh: `DD 1234 A`, `DD 1234 AB`, `DD 2760 XCL`, `KT 1234 AB`).
2. **Pemisahan Mutlak Alfabet dan Angka**:
   - **Tidak pernah ada angka pada blok alfabet** (kode wilayah & seri akhir) dan **tidak pernah ada alfabet pada blok angka** (nomor urut).
   - Digit pertama nomor urut tidak pernah diawali angka `0` (`1–9999`).
3. **Alokasi Nomor Urut Registrasi Berdasarkan Jenis Kendaraan (Umum vs Polda Metro Jaya)**:

   | Jenis Kendaraan | Wilayah Umum (Non-Metro Jaya) | Wilayah Polda Metro Jaya (Kode `B`) |
   | :--- | :---: | :---: |
   | **Mobil Penumpang / Pribadi** | **`1 – 1999`** | **`1 – 2999`** |
   | **Sepeda Motor** | **`2000 – 6999`** | **`3000 – 6999`** |
   | **Mobil Bus** | **`7000 – 7999`** | **`7000 – 7999`** |
   | **Mobil Barang (Truk / Pick-up)** | **`8000 – 8999`** | **`8000 – 8999`** |
   | **Kendaraan Khusus** | **`9000 – 9999`** | **`9000 – 9999`** |

4. **4 Digit Angka Masa Berlaku di Bawah TNKB (`MMYY`)**:
   - Empat digit angka kecil di bagian bawah TNKB adalah **tanggal masa berlaku (5 tahunan)**: **2 digit awal adalah Bulan (`01`–`12`)** dan **2 digit belakang adalah Tahun (mis. `26`–`31`)**.
   - Baris atau token 4 digit `MMYY` ini disaring agar tidak pernah dianggap sebagai nomor plat maupun tergabung menjadi seri huruf akhir.
5. **Ukuran Fisik, Warna Dasar, dan Toleransi Gambar Bergerak**:
   - **Warna Dasar (Pasal 45 Perpol 7/2021)**: Putih tulisan hitam (perseorangan/badan hukum), Kuning tulisan hitam (angkutan umum), Merah tulisan putih (instansi pemerintah), Hijau tulisan hitam (kawasan perdagangan bebas / FTZ), ditambah lis biru untuk kendaraan listrik (EV), serta dukungan masa transisi plat lama Hitam tulisan putih.
   - **Toleransi Ukuran pada Gambar Bergerak**: Ukuran fisik plat roda 4 (`±430–460 × 130–135 mm`, rasio ideal $\approx 3,26–3,54$; atau 2 baris rasio $\approx 1,77$) dan roda 2 (`±250–275 × 105–110 mm`, rasio ideal $\approx 2,38–2,50$) mengalami distorsi perspektif (*foreshortening*), perubahan skala jarak, dan *motion blur* saat kendaraan bergerak melewati kamera. Oleh karena itu, rasio dan ukuran piksel digunakan sebagai **patokan luwes (*soft prior* & rentang filter `1,20–5,00`)** yang dipadukan dengan golongan nomor urut kendaraan, bukan sebagai pemutus tunggal yang kaku.

---

## Perbandingan Model Detektor (Dataset v8, 6 Kelas — 70 Epoch, Runtime-Switchable)

Kedua model dilatih pada dataset hasil *clean rebuild* + *Teacher Audit* (`yolo11l.pt`, 102,5 dtk): **2.646 train / 294 val / 328 hold-out test** (3.268 foto, 8 kategori fisik, sesuai Perpol No. 7 Tahun 2021) dengan protokol **5-Fold Stratified Group Cross-Validation** (`dHash` 64-bit + profil 6 kelas) dan regularisasi anti-degradasi **70 epoch** (`fliplr=0.0`, `cos_lr=True`, `close_mosaic=15`, `seed=42`) di Google Colab GPU T4. Default model pada runtime prototipe CPU-only adalah **`YOLO11n` pada dataset v8 (`best.onnx`, 10,67 MB)** pada arsitektur **Python + Flask + Waitress (`--prod`) + SQLite WAL + ONNX + PaddleOCR** dan dapat diganti saat runtime dari halaman **`/training`**:

| Metrik Evaluasi | YOLOv8n (dataset v8) (`smartgate-colab-v8-yolov8n`) | YOLO11n (dataset v8) (`smartgate-colab-v8-yolo11n`, **Default**) | Selisih / Keterangan |
| :--- | ---: | ---: | :--- |
| **Skema Kelas & Output ONNX** | 6 kelas (`[1, 10, 8400]`) | **6 kelas (`[1, 10, 8400]`)** | Paritas PyTorch ↔ ONNX: **5/5 exact match** |
| **Ukuran Bobot (`best.pt` / `best.onnx`)** | 6,50 MB / 12,78 MB | **5,50 MB / 10,67 MB** | **Y11n 16,5% lebih kecil (ONNX)** |
| **Validation mAP@50 (6 kelas)** | 79,06% (mAP50-95: 57,17%) | **78,72%** (mAP50-95: **57,31%**) | Val `number-plate`: **92,86%** vs 92,30% |
| **Test mAP@50 (6 kelas, 328 citra)** | 74,90% (mAP50-95: 53,89%) | **77,53%** (mAP50-95: **56,40%**) | **Y11n +2,63 pp lebih tinggi** |
| **Test `number-plate` mAP@50** | 93,12% (mAP50-95: 63,03%) | **93,54%** (mAP50-95: **63,90%**) | 5 kelas utama tanpa `bus`: **84,81%**; 4 kelas inti: **88,28%** |
| **Test per Kelas (`car` / `motor` / `person` / `truck` / `bus`)** | 88,61% / 88,98% / 81,99% / 73,56% / 23,12% | **89,09% / 89,12% / 81,37% / 70,95% / 41,12%** | Y11n unggul signifikan di kelas langka `bus` (+18,00 pp) |
| **ONNX CPU 1-Thread Avg Latency** | 143,86 ms (~6,95 FPS) | **99,74 ms (~10,03 FPS)** | **30,7% lebih cepat (-44,12 ms)** |
| **ONNX CPU 1-Thread Median / P95** | 153,02 ms / 171,60 ms | **97,58 ms / 114,19 ms** | **33,5% P95 lebih cepat (-57,41 ms)** |
| **Vehicle-First Gate (Test / Unseen Hard-Neg)** | 120/328 skip · 2/2 (100%, 0 OCR) | **119/328 (36,28%) skip · 2/2 (100%, 0 OCR)** | 5/5 unit scenario PASS |
| **OCR Valid Format Rate (EasyOCR Colab)** | 50,19% (132/263) · E2E 54,29 ms | **51,17% (131/256) · E2E 56,07 ms (P95 149,25 ms)** | Hanya plat lolos Containment Gate *(bukan PaddleOCR produksi)* |
| **Status Target KPI (0.98)** | `detector_target_met: false` | `detector_target_met: false` | `production_kpi_status: NOT_CLAIMED` |

> **Baseline Historis v7 (1 kelas `number-plate`, 84 citra test):** `YOLO11n (dataset v7)` (`best.onnx` 10,17 MB) mencatat Val mAP@50 `86,11%`, Test mAP@50 `96,47%`, ONNX CPU `91,57 ms` avg / `105,84 ms` P95 — namun tanpa deteksi kendaraan sehingga tidak memiliki *Vehicle-First Containment Gate*. Model v8 menjadi default runtime prototipe dengan kompatibilitas mundur v7 (`nc == 1`) tetap terjaga.
>
> **Catatan Benchmark OCR:** Angka *OCR Valid Format Rate* pada tabel berasal dari benchmark **EasyOCR di Google Colab**. Pada runtime web prototipe CPU-only, aplikasi menjalankan **PaddleOCR (`PP-OCRv6_medium_rec` recognizer-only) + parser struktur TNKB/NRKB Perpol No. 7 Tahun 2021** bersama runner murni **`YOLO11n` pada dataset v8 `best.onnx`** tanpa memuat PyTorch.

### Strategi Generalisasi & Cross-Validation (Mitigasi Degradasi Model)

Untuk mengatasi fenomena *model degradation* (penurunan akurasi pada kamera nyata / overfitting di paruh akhir epoch akibat ketimpangan split `3.982 train : 84 val : 84 test`), pipeline pelatihan mendukung peningkatan **Generalization** dan **Cross-Validation** berikut (detail analisis di [`docs/SmartGateSystem-audit-report.md`](docs/SmartGateSystem-audit-report.md#4-audit-khusus-iii-degradasi-model-training-generalisasi--cross-validation) dan panduan teknis di [`docs/TRAINING_GUIDE.md`](docs/TRAINING_GUIDE.md)):

1. **5-Fold Stratified Group Cross-Validation (`K=5`)**:
   - Mengelompokkan gambar dengan *perceptual hash* (`dHash` 64-bit) agar frame berurutan dari kendaraan yang sama tidak bocor antar-fold (*GroupKFold*), sekaligus menjaga proporsi sumber domain (`plat-nomor`, `rf_`, `kg_`, `mg_`, `bg_`) dan skala ukuran bbox plat di setiap fold (~830 gambar validasi multi-domain per fold).
   - Memungkinkan *Out-of-Fold (OOF) Hard Sample & Label Noise Mining* untuk membersihkan anotasi yang meleset sebelum *refit* model final.
2. **Regularisasi & Augmentasi Spesifik Gate (Anti-Degradasi)**:
   - **Geometrik Perspektif Tanpa Flip Horizontal**: `degrees=7.0`, `shear=2.5`, `perspective=0.0004`, `scale=0.45`, dan **`fliplr=0.0`** (wajib `0.0` agar urutan karakter plat tidak terbalik cermin).
   - **Ketahanan Oklusi, Cuaca & Layar**: `erasing=0.25` (Random Erasing agar tahan silau/kotoran), `hsv_s=0.65`, `hsv_v=0.45`, `mosaic=0.8`, `mixup=0.05`, `close_mosaic=15`, `weight_decay=0.001`, serta `multi_scale=True` + `cos_lr=True`.
   - **Hard-Negative Background (5–10%) & Seleksi Berbasis OCR**: Menambahkan gambar negatif sulit (gril, bumper, subtitle video, marka jalan) ke split `train` & `val`, serta mengevaluasi *End-to-End Valid Format OCR Rate* saat memilih checkpoint `best.pt`.

---

## Efisiensi Penggunaan CPU & RAM serta Konfigurasi

Pada perangkat CPU standar tanpa GPU diskrit (diuji pada Intel Core i5-8250U, 4C/8T, RAM 12 GB — lihat [`docs/LAPORAN_KP_TEMUAN.md`](docs/LAPORAN_KP_TEMUAN.md)), aplikasi menerapkan pengendalian sumber daya berikut:

- **Pembatasan Thread Inferensi (`SGS_CPU_THREADS`)**: Membatasi thread pool OpenMP, MKL, OpenBLAS, PyTorch, OpenCV, dan Paddle ke setengah core logis (`OMP_WAIT_POLICY=PASSIVE`) agar thread pool tidak saling berebut CPU. Pemakaian CPU saat scan turun dari ~90–96% menjadi **±53%**.
- **Jalur Cepat vs Jalur Penuh (`fast=1` vs `fast=0`)**:
  - *Auto Scan Kamera* (`fast=1`, `persist=0`) mengambil 1 frame, melewati bilateral filter frame penuh, menggunakan recognizer-only dengan anggaran keras `MAX_OCR_CALLS_FAST=1`, upscale otomatis `cv2.INTER_LANCZOS4` (`< 56 px → 64 px`), serta mode default **Plat-Only** pada kamera `gate` → latensi CPU lokal **`±161–175 ms`/frame** (`onnxruntime` `ORT_ENABLE_ALL`: `94,78 ms` detektor avg).
  - *Scan & Simpan Log* (`fast=0`, `persist=1`) mengambil 3 frame berurutan (`MAX_OCR_CALLS_FULL=2`), menjalankan validasi NRKB Perpol 7/2021, dan menyimpan bukti audit.
  - **Kerja Sama 2 Kamera Depan Gerbang (`GATE_VEHICLE_CACHE`)**: Kamera 2 depan gerbang (**Jenis Kendaraan & Penguat Plat**) mengenali jenis kendaraan (`Mobil`/`Motor`/`Bus`/`Truk`) dan menyimpan penguat plat sementara di RAM (`TTL 25 detik`, tidak menulis `gate_logs` ganda & tidak membuka modal sendiri), lalu menyuplai jenis kendaraan sekaligus memperkuat akurasi Kamera 1 (**Plat Nomor**) **`+6%`** saat plat cocok (bila konflik, Kamera 1 tetap menang mutlak).
  - **Keputusan Kendaraan Lokal & Modal Konfirmasi (≥ 77%)**: Default `registered_only_auto_open=1.0`, modal keputusan 3-status di `/camera` (`POST /api/gate/confirm`: master kendaraan / jadwal lokal `/bookings` / tidak terdaftar → konfirmasi / bypass / reject) dengan penyimpanan foto bukti otomatis dan input Dokumen BC. Jadwal disimpan lokal, bukan HRApp; `AUTO_OPEN` tetap keputusan aplikasi, bukan aktuasi gerbang.
- **Semaphore Inferensi (`SGS_MAX_CONCURRENT_INFER=1`)**: Mencegah antrean request paralel melumpuhkan CPU/RAM.
- **Warmup Satu Backend & Rotasi Snapshot**: Hanya memanaskan backend OCR utama saat startup (RAM proses stabil di **±1,2 GB RSS** selama backend sekunder tidak dipicu) dan membatasi direktori snapshot ke `MAX_SNAPSHOT_SESSIONS = 200`.

### Ringkasan Temuan Audit & Status Remediasi Terbaru (23 November 2026)

Detail lengkap hasil pengecekan menyeluruh terhadap efisiensi CPU/RAM, akurasi pengenalan plat/huruf/angka, serta strategi pelatihan model terdokumentasi di **[`docs/SmartGateSystem-audit-report.md`](docs/SmartGateSystem-audit-report.md)**:

1. **[SELESAI DIIMPLEMENTASIKAN ✅] Fungsi Pengenalan Plat, Huruf & Angka Sesuai Perpol No. 7 Tahun 2021 (`OCR-1` s.d. `OCR-7`, `OCR-10`, `OCR-11`)**:
   - **Bebas Bias Wilayah (`OCR-1`)**: Menghapus pemetaan `"L" -> "D"` pada `_PREFIX_FIX` dan menjaga kode wilayah yang sudah terdaftar di `VALID_PREFIXES` (plat Surabaya `L`, Aceh `BL`, dan Sulut `DL` tidak lagi berubah menjadi `D`, `BD`, `DD`), serta menambahkan kode wilayah Papua baru (`PG`, `PS`, `PT`, `PY`).
   - **Struktur Blok & Alokasi Nomor Urut Perpol 7/2021 (`OCR-2`, `OCR-7`, `OCR-10`)**: Membatasi kode wilayah ke `1–2` huruf, membedakan prior skor huruf vs angka pada `_char_scores()` agar plat tanpa suffix (`DD1407`, `DD2270`) tidak berubah menjadi huruf (`DD140T`, `DD227O`), serta menerapkan alokasi khusus **Polda Metro Jaya (`B`: Mobil `1–2999`, Motor `3000–6999`)** vs **Wilayah Umum (Mobil `1–1999`, Motor `2000–6999`)** dan pemisahan Bus (`7000–7999`) vs Barang (`8000–8999`).
   - **Penyaringan 4 Digit Masa Berlaku `MMYY` Tanpa Pemisah (`OCR-11`)**: Menyaring token bulan+tahun baik dengan pemisah maupun 4 digit rapat (`0425`, `1228`) lewat `_DATE_LIKE`.
   - **Penyelamatan Awalan Angka Ambigu (`OCR-6`)**: Mengizinkan kandidat panjang `>= 5` berawalan `0/1/8` dan berakhiran huruf seri masuk ke `normalize_plate()` di `best_plate_text()`, sehingga `"005877US" -> "DD5877US"` dan `"81234XYZ" -> "B1234XYZ"` bekerja penuh di jalur OCR nyata.
   - **Penggabungan Plat 2 Baris (`OCR-3`)**: Menahan *early-exit* pada potongan sub-baris pertama yang belum memiliki seri huruf dan menggabungkan baris atas (`B 9012`) + baris bawah (`QWE`) menjadi `"B9012QWE"`.
   - **Dukungan Plat Hitam & Perlindungan Tepi Horizontal YOLO (`OCR-4`, `OCR-5`)**: Deteksi polaritas otomatis di `_ink_mask()` dan `_read_template()` untuk plat dasar hitam tulisan putih, serta `keep_horizontal=True` pada `snap_to_text_band()` di `app/detect_yolo.py`.
2. **[SELESAI DIIMPLEMENTASIKAN ✅] Efisiensi RAM & CPU (`PERF-1` s.d. `PERF-7`)**:
   - **Pencegahan Dual-Framework Memory Bloat (`PERF-1`)**: `ocr.warmup()` hanya memuat `_paddle_rec_model()` saat startup (tanpa menduplikasi `_paddle_reader()`), dan fallback lintas-framework ke EasyOCR/PyTorch dikontrol lewat `SGS_ENABLE_SECONDARY_OCR=0` (default nonaktif) agar proses tetap hemat di **±1,2 GB RSS** dan tidak membengkak ke ±3,5 GB saat ada frame gagal baca.
   - **Anggaran Panggilan OCR & Penghapusan Zoom Ganda (`PERF-2`)**: Menerapkan *hard budget* inferensi OCR per frame (`MAX_OCR_CALLS_FAST = 2`, `MAX_OCR_CALLS_FULL = 6`), menghentikan evaluasi view cadangan pada kandidat kosong (`conf < 0.20`), serta menonaktifkan `zoom 2x` internal di `_read_paddle()` saat dipanggil dari tangga retry `read_plate_robust()`.
   - **Pemangkasan Operasi Citra Penuh Redundan (`PERF-3`, `PERF-4`)**: Melewati `bilateralFilter` + CLAHE resolusi penuh kecuali `SGS_SAVE_PIPELINE_STAGES=1` diaktifkan; meneruskan `sharpness` pra-hitung ke `frame_score()`; memotong sub-window lokal pada `grow_to_text_line()` sebelum Otsu thresholding; serta memanggil `frame_text_candidate()` secara *lazy* hanya bila kandidat detektor utama gagal menghasilkan teks NRKB.
   - **Zero-Copy Hashing & Optimasi Detektor Klasik (`PERF-5`, `PERF-6`, `PERF-7`)**: Menggunakan `hashlib.sha1(np.ascontiguousarray(arr))` tanpa `.tobytes()`, mencache `_cv2()` dengan `@lru_cache(maxsize=1)`, mengeluarkan `adaptiveThreshold` dari loop `kernel_w` di `detect_plates_classic()`, dan membatasi input `_merge_fragments(candidates[:30])`.
3. **[SELESAI DIIMPLEMENTASIKAN ✅] Generalisasi Model & 5-Fold Cross-Validation untuk Google Colab (`TRAIN-1` s.d. `TRAIN-4`)**:
   - **Modul Pembagi Dataset `tools/prepare_kfold.py` (`TRAIN-1`, `TRAIN-3`)**: Mengelompokkan frame berurutan dari kendaraan yang sama menggunakan *perceptual hash* (`dHash` 64-bit, jarak Hamming $\le 4$) + `SHA-256` ke dalam satu `group_id` (*GroupKFold*), lalu membagi pool dataset secara berstrata lintas sumber domain (`orig`, `rf`, `kg`, `mg`, `bg`), skala luas bbox, dan rasio aspek menjadi 5 fold portabel (`folds/data_fold_0.yaml` s.d. `data_fold_4.yaml`) tanpa menduplikasi file gambar.
   - **Notebook Google Colab & `train_yolo.py` Anti-Degradasi (`TRAIN-2`, `TRAIN-4`)**: Notebook [`plat-nomor/a_YOLOv11n.ipynb`](Tugas%20Citra%20Digital/prototype/plat-nomor/a_YOLOv11n.ipynb), [`plat-nomor/a_YOLOv8n.ipynb`](Tugas%20Citra%20Digital/prototype/plat-nomor/a_YOLOv8n.ipynb), dan [`train_yolo.py`](Tugas%20Citra%20Digital/prototype/train_yolo.py) telah dilengkapi sel pembentukan 5-Fold CV otomatis, opsi `RUN_ALL_FOLDS = True/False` ($\text{mAP50}_{\text{CV}} = \mu \pm \sigma$), hiperparameter `ANTI_DEGRADATION_HYPS` (`weight_decay=0.001`, `dropout=0.10`, `degrees=7.0`, `shear=2.5`, `perspective=0.0004`, `erasing=0.25`, `close_mosaic=15`, `fliplr=0.0`), serta benchmark OCR Perpol No. 7 Tahun 2021.

### Variabel Lingkungan Utama

| Variabel | Default | Fungsi |
| :--- | :--- | :--- |
| `SGS_SECRET_KEY` | `(auto file)` | Kunci kriptografi sesi Flask (wajib diisi 32+ byte acak di produksi) |
| `SGS_ADMIN_PASSWORD` / `SGS_SATPAM_PASSWORD` | `admin123` / `satpam123` | Password akun seed `admin` & `satpam1` saat `init_db` / `--reset-db` |
| `SGS_HRGA_PASSWORD` / `SGS_BEACUKAI_PASSWORD` | `hrga123` / `beacukai123` | Password akun seed `hrga1` & `beacukai1` saat `init_db` / `--reset-db` |
| `SGS_OCR_BACKEND` | `paddleocr` | Pilihan mesin OCR utama (`paddleocr`, `easyocr`, `template_match`) |
| `SGS_ENABLE_SECONDARY_OCR` | `0` | Aktifkan (`1`) fallback lintas-engine OCR kedua (default `0` untuk mencegah dual-runtime RAM bloat) |
| `SGS_SAVE_PIPELINE_STAGES` | `0` | Simpan seluruh 8 tahap citra PNG per frame (`1`) untuk laporan, atau hanya crop bukti *best frame* (`0`) |
| `SGS_YOLO_VARIANT` / `SGS_YOLO_WEIGHTS` | `yolo11n` / `(auto)` | Varian model YOLO aktif (`yolo11n`, `yolov8n`) atau path ke `best.onnx` / `best.pt` |
| `SGS_USE_ONNX` | `1` | Prioritaskan runner ONNX murni (`best.onnx` via `onnxruntime` / `cv2.dnn` tanpa memuat PyTorch); set `0` untuk paksa `.pt` |
| `SGS_CPU_THREADS` | `cpu_count // 2` | Batas thread inferensi CPU untuk Paddle, PyTorch, dan OpenCV |
| `SGS_MAX_CONCURRENT_INFER` | `1` | Batas inferensi paralel lintas request HTTP |
| `SGS_DETECTION_ROI` | `0.05,0.35,0.95,1.0` | ROI deteksi bawah untuk frame kamera lebar (`x1,y1,x2,y2`) |
| `SGS_DETECTION_GAMMA` / `SGS_CLAHE_CLIP_LIMIT` | `1.15` / `2.0` | Koreksi eksposur & batas kontras CLAHE pra-deteksi |
| `SGS_REQUIRE_SIGNED_STICKER` | `1` | Wajibkan QR stiker bertanda tangan HMAC-SHA256 (`SGS1.*`) |
| `SGS_STICKER_SIGNING_KEY` | `(kosong)` | Kunci rahasia HMAC (minimal 32 byte) untuk verifikasi & pembuatan QR stiker |
| `SGS_LOG_COOLDOWN_SECONDS` | `60` | Jendela deduplikasi log untuk nomor plat yang sama |
| `SGS_CAMERA_MODE` | `hybrid` | Mode ingest 4 kamera (`hybrid`, `rtsp`, `webcam`) |
| `SGS_MOTION_GATE_ENABLED` | `1` | Aktifkan deteksi gerak ringan pada ROI sebelum inferensi RTSP |
| `SGS_ENABLE_CROSS_LANE_ASSIST` | `0` | Aktifkan bantuan baca lintas-kamera pasif saat sesi primer gagal/ragu |
| `SGS_CROSS_DIR_COOLDOWN_SECONDS` | `15` | Cooldown minimum antar arah (`IN` ↔ `OUT`) untuk plat sama |
| `SGS_INFER_FRAME_TTL_SECONDS` | `1.5` | Batas usia frame di *Latest-Frame-Only Priority Queue* sebelum dibuang |
| `SGS_LOG_DIR` | `data/logs` | Direktori file log aplikasi terotasi (`smartgate.log` & `error.log`) |
| `SGS_MAX_PAIR_DWELL_HOURS` | `168` | Batas maksimum umur log `IN` terbuka (jam) untuk auto-pairing dengan `OUT` |
| `SGS_MIN_LOG_SCORE` | `0.60` | Skor fusi minimum (`0.0–1.0`) agar deteksi dicatat ke `gate_logs` (di bawah 60% tidak masuk log) |
| `SGS_SHOW_STICKER_UI` | `0` | Feature flag tampilan UI Stiker QR (`0` = fokus TNKB, `1` = tampilkan input/kolom stiker) |

---

## Pengujian & Evaluasi

Jalankan suite pemeriksaan mandiri (**530 pemeriksaan** regresi utama, 4CH 2-kamera depan gerbang, logging WIB GMT+7, audit UI, LFS guard, Fase 1–5 Clean Cyber-Industrial Dark UI + Phase A/B & bukti foto kendaraan+crop plat + 7 tahap pipeline YOLO→OCR + konsistensi KPI `UNCLOSED_IN`, Vehicle-First Containment Gate + guard geometris `<= 40%` area, mode Plat-Only kamera `gate`, `GATE_VEHICLE_CACHE` TTL 25 detik, kebijakan `registered_only_auto_open` & modal konfirmasi 3-status `/api/gate/confirm` ≥ 77% + foto bukti & Dokumen BC, tata letak logbook `/logs` `rowspan="2"`, perbaikan audit `/vehicles`·`/bookings`·`/logs`, upscale `INTER_LANCZOS4`, dan kompatibilitas mundur v7 `nc=1` di `tests/test_pipeline.py` tanpa ketergantungan `pytest`):

```powershell
cd "Tugas Citra Digital/prototype"
python tests\test_pipeline.py
```

Suite ini menguji normalisasi karakter NRKB sesuai Perpol No. 7 Tahun 2021 (`B/8`, `I/1/L`, `O/0/D`, `G/6`, `Q/O`, kode wilayah `L`/`BL`/`DL`/`PG`, penyelamatan awalan `005877US -> DD5877US` & `81234XYZ -> B1234XYZ`, perlindungan angka akhir `DD1407` & `DD2270`), kesesuaian golongan nomor kendaraan (Polda Metro Jaya `B` vs Wilayah Umum), penyaringan 4 digit masa berlaku `MMYY` (`0425`, `1228`), penggabungan plat 2 baris (`B 9012` + `QWE` -> `B9012QWE`), pembacaan plat warna dasar hitam bertulisan putih, perlindungan lebar horizontal bbox YOLO (`keep_horizontal=True`), fusi skor & voting multi-kamera, ketahanan moiré layar monitor, penolakan distraktor subtitle/blok warna, verifikasi tanda tangan QR token `SGS1.*`, rotasi snapshot, **Vehicle-First Containment Gate (plat di dalam kotak kendaraan lolos; plat di kotak `person`/pohon/tembok ditolak dengan 0 panggilan OCR)**, **`AUTO_OPEN` untuk plat yang hanya terdaftar di `vehicle_bookings` aktif (plus metadata kunjungan & dokumen BC ke `gate_logs`)**, kompatibilitas mundur model v7 `nc=1`, serta pipeline end-to-end.

Untuk evaluasi akurasi deteksi (IoU/mAP) dan OCR (exact match & character alignment) pada dataset nyata:

```powershell
python tools\eval_dataset.py --split valid,test
python tools\eval_real.py --part both --limit 200
```

Panduan pelatihan ulang di Google Colab / Kaggle tersedia di [`docs/TRAINING_GUIDE.md`](docs/TRAINING_GUIDE.md).

## Rencana Terpisah (Bukan Implementasi KP)

| Tahap | Rencana | Status |
| :--- | :--- | :--- |
| **Skripsi / pengembangan lanjutan** | Integrasi jadwal dengan HRApp (HRGA Booking Kendaraan) | Belum terintegrasi; perlu akses/API dan persetujuan pihak terkait. |
| **Skripsi / pengembangan lanjutan** | Kontrol palang melalui ESP32/relay atau aktuator lain | Belum terhubung atau diuji sebagai kontrol fisik oleh prototipe. |
| **Rencana opsional** | RFID, pelacakan multi-kendaraan, dan deployment multi-kamera lapangan | Rencana/eksperimen terpisah; bukan cakupan KP. |

---

## Referensi (Terdaftar di Mendeley / Crossref / Scopus — 5 Tahun Terakhir: 2021–2026)

> File siap impor langsung ke **Mendeley Reference Manager**: [`docs/references_mendeley.ris`](docs/references_mendeley.ris) dan [`docs/references_mendeley.bib`](docs/references_mendeley.bib).

- Ramadhani, A. D., dkk. (2026). *Analisis Akurasi Pembacaan Karakter Plat Nomor Kendaraan Indonesia Menggunakan YOLOv8 dan EasyOCR*. Jurnal Teknika, Vol. 18, No. 2, 147–154. DOI: [10.30736/jt.v18i2.1604](https://doi.org/10.30736/jt.v18i2.1604).
- Sutikno, Sugiharto, A., dan Kusumaningrum, R. (2025). *Enhanced Automatic License Plate Detection and Recognition using CLAHE and YOLOv11 for Seat Belt Compliance Detection*. Engineering, Technology & Applied Science Research (ETASR), Vol. 15, No. 1, 20271–20278. DOI: [10.48084/etasr.9629](https://doi.org/10.48084/etasr.9629).
- Syihabuddin, E. R., Angela, W., Naufal, M., dan Pramunendar, R. A. (2025). *Pengenalan Plat Nomor Kendaraan dengan YOLOv8 dan PaddleOCR*. Journal of Computer Science and Technology (JCS-TECH), Vol. 5, No. 2, 66–72. DOI: [10.54840/jcstech.v5i2.374](https://doi.org/10.54840/jcstech.v5i2.374).
- Subekti, I., Hariyono, R. C. S., dan Sorikhi. (2025). *Pengenalan Plat Nomor Kendaraan Menggunakan Algoritma Convolutional Neural Network Berbasis Tensorflow*. Remik: Riset dan E-Jurnal Manajemen Informatika Komputer, Vol. 9, No. 3. DOI: [10.33395/remik.v9i3.15169](https://doi.org/10.33395/remik.v9i3.15169). [PDF](docs/artc/15169-Article%20Text-24310-1-10-20250811.pdf)
- Salsabila, N., dan Sriani. (2024). *Enhancing Automated Vehicle License Plate Recognition with YOLOv8 and EasyOCR*. Journal of Information Systems and Informatics (Journal ISI), Vol. 6, No. 3, 1577–1597. DOI: [10.51519/journalisi.v6i3.848](https://doi.org/10.51519/journalisi.v6i3.848).
- Haidar, M. A., dan Arifin, F. (2024). *Evaluation of YOLOv8 Algorithm for Vehicle License Plate Detection System in UNY Integrated Parking Lot*. ELINVO (Electronics, Informatics, and Vocational Education), Vol. 9, No. 2, 220–229. DOI: [10.21831/elinvo.v9i2.70032](https://doi.org/10.21831/elinvo.v9i2.70032).
- Chandrawan, M. A., dkk. (2024). *Design and Build an Automatic AI-IoT Parking Barrier Management System Using YOLO & OCR*. JTRISTE, Vol. 10, No. 1, 41–49. DOI: [10.55645/jtriste.v10i1.389](https://doi.org/10.55645/jtriste.v10i1.389).
- Iriawan, A. D., dan Sunyoto, A. (2023). *Automatic License Plate Recognition System in Indonesia Using YOLOv8 and EasyOCR Algorithm*. 2023 6th International Conference on Information and Communications Technology (ICOIACT), IEEE, 384–388. DOI: [10.1109/ICOIACT59844.2023.10455908](https://doi.org/10.1109/ICOIACT59844.2023.10455908).
- Peraturan Kepolisian Negara Republik Indonesia Nomor 7 Tahun 2021 tentang Registrasi dan Identifikasi Kendaraan Bermotor.
