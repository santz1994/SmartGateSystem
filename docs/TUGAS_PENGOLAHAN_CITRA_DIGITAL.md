# Tugas Pengolahan Citra Digital: Pembacaan Plat dan Pencatatan Kendaraan

**Mata kuliah:** Pengolahan Citra Digital
**Sistem:** Prototipe pembacaan plat nomor dan pencatatan kendaraan
**Status:** Implementasi dan evaluasi bertahap

> **Batas pembahasan:** sistem membaca plat dari citra/kamera dan mencatat hasil
> kendaraan secara digital. Nilai keputusan `AUTO_OPEN` tidak mengendalikan
> palang fisik. Jadwal `/bookings` disimpan lokal dan belum terhubung ke HRApp.
> Integrasi HRApp (HRGA Booking Kendaraan) serta aktuator merupakan rencana
> pengembangan lanjutan, bukan hasil tugas/KP saat ini.

## 1. Latar Belakang

Smart Gate System memproses citra kendaraan yang diambil dari kamera atau
diunggah operator. Beberapa sumber citra dapat dievaluasi oleh prototipe.
Plat nomor dibaca dengan OCR dan koreksi aturan NRKB sesuai
**Peraturan Kepolisian (Perpol) Nomor 7 Tahun 2021**.

Hasil pembacaan, skor, dan kecocokan data lokal dapat disimpan ke log digital
beserta foto bukti. `AUTO_OPEN`, `NO_MATCH`, atau `OCR_FAILED` adalah label
keputusan aplikasi; prototipe tidak mengirim perintah untuk membuka palang.
Operator dapat meninjau dan mencatat tindak lanjut sesuai hak akses.

Ringkasan eksperimen terbaru (**dataset v8 (multi-class, 6 kelas), 5-Fold Stratified Group CV Fold 0, 70 epoch, 3.268 foto hasil clean rebuild + Teacher Audit `yolo11l.pt`**):
- **YOLO11n (dataset v8) (`smartgate-colab-v8-yolo11n` — default runtime prototipe)**: Bobot `5,50 MB` (`.pt`) / `10,67 MB` (`.onnx`), **Validation mAP@50 (6 kelas) = `78,72%`** (`mAP@50-95 = 57,31%`, Val `number-plate = 92,86%`), **Test Hold-out mAP@50 (6 kelas, 328 citra) = `77,53%`** (`mAP@50-95 = 56,40%`), **Test `number-plate` mAP@50 = `93,54%`** (`mAP@50-95 = 63,90%`; 5 kelas utama tanpa `bus`: `84,81%`; 4 kelas inti: `88,28%`), **ONNX CPU 1-thread = `99,74 ms` avg (`~10,03 FPS`) / `114,19 ms` P95**, paritas PyTorch ↔ ONNX `5/5 exact match` (`[1, 10, 8400]`), *Vehicle-First Gate* (`5/5` unit PASS, `2/2` / `100%` *unseen hard-negative fast-exit* dengan `0` OCR, `119/328` / `36,28%` test frame di-skip fast-exit), dan EasyOCR Colab pasca-gate `51,17%` (`131/256`, E2E avg `56,07 ms`).
- **YOLOv8n (dataset v8) (`smartgate-colab-v8-yolov8n` — Pembanding)**: Bobot `6,50 MB` (`.pt`) / `12,78 MB` (`.onnx`), Validation mAP@50 (6 kelas) = `79,06%` (Val `number-plate = 92,30%`), Test Hold-out mAP@50 (6 kelas, 328 citra) = `74,90%` (`mAP@50-95 = 53,89%`), Test `number-plate` mAP@50 = `93,12%`, ONNX CPU 1-thread = `143,86 ms` avg (`~6,95 FPS`) / `171,60 ms` P95, paritas PyTorch ↔ ONNX `5/5 exact match`, *Vehicle-First Gate* (`120/328` / `36,59%` test fast-exit, `2/2` unseen hard-negative `0` OCR), dan EasyOCR Colab pasca-gate `50,19%` (`132/263`, E2E avg `54,29 ms`).
- Pipeline prototipe (**Python + Flask + Waitress `--prod` + SQLite WAL + YOLO11n (dataset v8, multi-class) ONNX + PaddleOCR**) divalidasi dengan pemeriksaan regresi di `tests/test_pipeline.py` (jumlah pemeriksaan mengikuti revisi suite; cakupan mencakup *Vehicle-First Containment Gate*, class-aware NMS ONNX, kompatibilitas mundur v7 `nc=1`, uji dataset `plat-nomor/test`, dan perlindungan `deglare()` TNKB putih). `--prod` adalah opsi mode server aplikasi, bukan klaim deployment di lokasi.

## 2. Tujuan

1. Mendeteksi area plat nomor pada gambar kendaraan.
2. Meningkatkan kualitas crop yang terkena noise, blur, dan pantulan cahaya.
3. Menerjemahkan karakter plat Indonesia dengan OCR dan validasi struktur NRKB.
4. Memilih kendaraan paling dekat ketika satu frame berisi beberapa kendaraan.
5. Menyimpan hasil pembacaan dan bukti kendaraan sebagai catatan digital.
6. Membandingkan hasil training detektor dengan hasil OCR end-to-end.

## 3. Arsitektur Sistem

```mermaid
flowchart LR
  C1[Sumber citra / RTSP / webcam] --> A[Akuisisi frame]
  C2[Unggah foto manual] --> A
  M[Foto manual] --> A
  A --> S[Pilih kendaraan terdekat + ROI]
  S --> D[YOLO deteksi plat / OpenCV fallback]
  D --> P[Crop, deskew, deglare, CLAHE, resize]
  P --> O[PaddleOCR/EasyOCR + voting + aturan NRKB]
  O --> F[Fusi bukti (voting antar-frame)]
  F --> DB[Pencocokan master_vehicles]
  DB -->|cocok dan valid| OPEN[Keputusan aplikasi: AUTO_OPEN]
  DB -->|gagal/tidak cocok| ALERT[NO_MATCH / OCR_FAILED]
  ALERT --> SAT[Tinjauan operator]
  SAT -->|disetujui| BYPASS[MANUAL_OVERRIDE]
  SAT -->|ditolak| REJECT[REJECTED]
  OPEN --> LOG[Catatan digital + snapshot]
  BYPASS --> LOG
  REJECT --> LOG
```

Prototipe Flask menyediakan halaman `/camera` untuk memilih sumber citra,
menjalankan scan manual/otomatis, dan menampilkan overlay runtime. ROI
berwarna cyan, kotak plat hijau, kotak stiker oranye, serta teks hasil OCR
dapat dilihat langsung. Preview menggunakan `persist=0` agar auto-scan tidak
membanjiri log.

## 4. Dataset dan Pelabelan

Dataset utama v8 berada di `prototype/plat-nomor/categorized/` (pool 5-Fold CV) dan `prototype/plat-nomor/test/` (hold-out terpisah) dengan total **3.268 foto nyata** bebas duplikat (`SHA-256` + `dHash` 64-bit) hasil *clean rebuild* + *Teacher Audit* (`yolo11l.pt`, 102,5 dtk):

- train (Fold 0): **2.646 gambar**;
- valid (Fold 0): **294 gambar**;
- test hold-out terpisah: **328 gambar**;
- enam kelas (`data_v8_multiclass.yaml`): `0 number-plate`, `1 car`, `2 motorcycle`, `3 bus`, `4 truck`, `5 person`, terstruktur ke 8 kategori fisik (`mobil`, `motor`, `truk`, `bus`, `campuran`, `plat_nomor`, `manusia`, `pohon_dinding`) sesuai aturan Perpol No. 7 Tahun 2021.

Sumbernya adalah dataset Roboflow "Indonesia License Plate Detection", dataset Kaggle "Indonesian Plate Number from Multi-Sources", serta foto nyata berlisensi bebas dari Wikimedia Commons (atribusi lengkap di `dataset_extra/SOURCES.md`). Dataset OCR `dataset_extra/ocr_reference/` dipertahankan terpisah untuk evaluasi teks OCR. Split `test/` dijaga steril dari pool training 5-Fold (`dHash` anti-leakage), dan arsip lama `dataset_merged/` telah dibersihkan.

Label positif adalah gambar dengan plat yang benar-benar terlihat dan dapat
diverifikasi. Label negatif adalah gambar bukan plat atau gambar yang
dideteksi sebagai false positive. Data internet ditinjau manual dan tidak
dianggap ground truth hanya karena diunduh otomatis.

## 5. Tahapan Pengolahan Citra

### 5.1 Seleksi spasial dan multi-kendaraan

Untuk webcam, input detector dibatasi ke ROI bawah frame secara default
(`x=5--95%`, `y=35--100%`) agar jaket/wajah di bagian atas tidak menjadi
false positive. ROI dapat dikalibrasi melalui `SGS_DETECTION_ROI`. Sebelum
deteksi, frame diberi koreksi gamma ringan (`SGS_DETECTION_GAMMA`, default
1,15; nilai lebih besar menggelapkan highlight) dan CLAHE terbatas. Frame asli
tetap dipakai untuk audit dan OCR.

Deteksi yang berada di luar ROI gate disaring sebelum OCR. Saat beberapa
kendaraan atau objek mirip plat muncul, urutan kandidat ditentukan
`candidate_score`: kemiripan bentuk plat (skor bingkai `plate_border_score` +
skor struktur `plate_plausibility`) didahulukan, kedekatan ke kamera (luas
bbox + posisi bawah) hanya pemecah seri. Skor bingkai menghukum blob teks/video
(subtitle, thumbnail) yang tidak memiliki bingkai papan plat sehingga distraktor
layar tidak mengambil slot OCR dari plat asli. Kandidat yang menelan kandidat lain
dibuang karena sering berupa gabungan bodi/lampu/logo. Maksimal kandidat terbaik
diteruskan ke OCR untuk menekan latency dan mencegah salah baca kendaraan
belakang. Pada tampilan, hanya kotak kandidat terpilih (`primary`) yang digambar
terang; kandidat sekunder digambar tipis transparan agar tidak "sibuk".

ROI default prototype adalah x 10--90% dan y 25--100%; nilai ini harus
dikalibrasi per kamera. Kandidat tunggal tetap dapat diproses untuk foto manual.

### 5.2 Enhancement dan ketahanan pantulan

Urutan pemrosesan crop dapat mencakup:

1. koreksi perspektif/penyempitan ke pita teks (`snap_to_text_band` dengan `keep_horizontal=True` pada bbox YOLO agar karakter tepi kiri/kanan tidak terpotong oleh ambang Otsu global, serta lokalisasi sub-window Otsu pada `grow_to_text_line` agar ~20× lebih cepat di CPU);
2. deteksi highlight dan inpainting `deglare`;
3. grayscale, adaptive threshold, morphology close, serta deteksi polaritas otomatis (`_ink_mask`: membalikkan mask `255 - binary` bila proporsi piksel aktif > 0,55 sehingga mendukung plat dasar putih, kuning, hijau, merah, maupun plat lama warna dasar hitam bertulisan putih);
4. CLAHE untuk kontras lokal;
5. median blur 3×3 untuk meredam moiré/pola piksel layar monitor sebelum
   penajaman;
6. upscale 160/240 piksel dan unsharp mask;
7. margin `pad_crop` dikembalikan setelah penyempitan pita teks agar lengan
   huruf (`Y`, `G`, `4`) yang samar tidak terpotong lalu salah baca
   (mis. `Y` terpotong → terbaca `1` → dinormalisasi `I`);
8. retry terbatas (`deglare`, adaptive threshold) sampai hasil valid **dan**
   keyakinan ≥ 0,80 — dengan penggabungan otomatis baris atas (`prefix + nomor`) dan baris bawah (`seri huruf`) pada plat 2 baris (truk/bus) tanpa *early-exit* prematur pada baris pertama.
9. pengendalian sumber daya CPU & RAM: pencegahan *dual-runtime memory bloat* (`SGS_ENABLE_SECONDARY_OCR=0` default, warmup hanya `_paddle_rec_model`), anggaran keras panggilan OCR per frame (`MAX_OCR_CALLS_FAST = 2`, `MAX_OCR_CALLS_FULL = 6`), penghapusan `zoom 2x` ganda, dan hashing `SHA-1` *zero-copy* (`np.ascontiguousarray`).

Pantulan monitor berbeda dari pantulan kendaraan nyata. Karena itu hasil dari
foto yang menampilkan plat pada layar monitor harus ditandai sebagai kasus
khusus, bukan bukti bahwa sistem sudah stabil untuk semua CCTV.

### 5.3 OCR dan aturan NRKB

Backend prototype memprioritaskan PaddleOCR CPU untuk crop plat kecil/distorsi.
Runtime saat ini masih memakai EasyOCR karena paket `paddleocr` dan
`paddlepaddle` belum terpasang; EasyOCR tetap sebagai fallback kompatibel dan
template matching sebagai fallback terakhir.
PaddleOCR memakai mode recognition pada crop yang sudah dideteksi, allowlist
`0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ`, warm-up, dan cache crop. Jika hasil
awal rendah, sistem mencoba crop deglare/enhancement lalu melakukan voting
lintas frame. Backend dapat dipilih dengan `SGS_OCR_BACKEND`.
Crop hasil YOLO diberi padding agar karakter suffix seperti `UL` tidak terpotong.
EasyOCR juga memakai `paragraph`, `width_ths`, dan `link_threshold` agar jarak
antara nomor dan suffix tetap digabung.

Struktur yang divalidasi mengacu pada **Peraturan Kepolisian (Perpol) Nomor 7 Tahun 2021** tentang Registrasi dan Identifikasi Kendaraan Bermotor:

- **Pola 3 blok pasti**: prefix kode wilayah **1--2 alfabet** (`[A]` atau `[AA]` sesuai `VALID_PREFIXES`, termasuk kode wilayah baru `PG`, `PS`, `PT`, `PY`), nomor urut registrasi **1--4 digit angka** (tidak diawali angka `0`), dan suffix seri akhir **1--3 alfabet** (`[A]`, `[AA]`, `[AAA]` sesuai wilayah Polda, mis. `[A] [9999] [AAA]`, `[A] [9999] [AA]`, `[A] [9999] [A]`, `[AA] [9999] [A]`, `[AA] [9999] [AA]`, `[AA] [9999] [AAA]`);
- **Pemisahan mutlak alfabet vs angka**: **tidak ada angka pada blok alfabet dan tidak ada alfabet pada blok angka**; karakter ambigu dikoreksi berdasarkan posisi blok (`_AMBIGUOUS_ALPHA` dengan prior `(0.75, 0.55)` vs `_AMBIGUOUS_DIGIT` dengan prior `(0.45, 0.80)` agar digit terakhir pada plat tanpa suffix seperti `DD1407` atau `DD2270` tidak berubah menjadi huruf `DD140T` atau `DD227O`). Koreksi prefix `_fix_prefix()` menjaga kode wilayah yang sudah valid (sehingga plat Surabaya `L`, Aceh `BL`, dan Sulut `DL` tidak pernah terubah menjadi `D`, `BD`, `DD`), sekaligus menyelamatkan awalan angka ambigu di `best_plate_text()` (`005877US` → `DD5877US`, `81234XYZ` → `B1234XYZ`);
- **4 digit angka di bawah TNKB (`MMYY`)**: merupakan masa berlaku TNKB (2 digit awal = bulan `01--12`, 2 digit belakang = tahun); dipisahkan oleh `text_rows` dan filter `_DATE_LIKE` (baik dengan pemisah maupun 4 digit rapat seperti `0425`, `1228`) agar tidak tergabung ke dalam nomor plat;
- **Warna dasar (Pasal 45 Perpol 7/2021) & patokan ukuran pada gambar bergerak**: mendukung TNKB Putih (tulisan hitam), Kuning (tulisan hitam), Merah (tulisan putih), Hijau (FTZ), lis biru (EV), serta plat lama Hitam (tulisan putih). Karena citra diambil dari kendaraan bergerak (perspektif/jarak berubah), ukuran & rasio fisik plat dipakai sebagai patokan luwes (*soft prior*) bersama golongan nomor urut.

Aturan di atas bukan sekadar pemeringkat: hasil OCR yang melanggar struktur
NRKB **ditolak keras** dan dianggap tidak terbaca (teks mentah tetap disimpan
di `plate_raw_text` untuk audit), confidence tidak ikut dihitung ke skor fusi,
dan alasan `OCR_FAILED` menjelaskan pelanggaran format. Voting antar-frame juga
membuang suara yang melanggar struktur sebelum penghitungan suara.

Alokasi nomor urut kendaraan berdasarkan **Perpol Nomor 7 Tahun 2021**:
- **Wilayah Umum (Nasional)**: `1--1999` Mobil Penumpang/Pribadi, `2000--6999` Sepeda Motor, `7000--7999` Mobil Bus, `8000--8999` Mobil Barang, `9000--9999` Kendaraan Khusus.
- **Wilayah Polda Metro Jaya (`B`)**: `1--2999` Mobil Penumpang/Pribadi, `3000--6999` Sepeda Motor, `7000--7999` Mobil Bus, `8000--8999` Mobil Barang, `9000--9999` Kendaraan Khusus.

### 5.4 Pengembangan Lanjutan (di luar lingkup KP)

| Status | Fitur |
| :--- | :--- |
| **Opsional, nonaktif di UI secara default** | Pembacaan stiker QR bertanda tangan. |
| **Rencana Skripsi, bila disetujui** | Integrasi jadwal dengan HRApp (HRGA Booking Kendaraan). |
| **Rencana pengembangan** | RFID, kontrol palang melalui ESP32/relay, dan tracking multi-kendaraan. |

Komponen stiker yang tersedia di kode bukan bagian dari tujuan KP dan tidak
mengubah batas bahwa keluaran KP berakhir pada pencatatan digital.

### 5.5 Perbandingan Arsitektur Detektor (Eksperimen Dataset v8, Multi-Class 6 Kelas — Fold 0, 70 Epoch)

Dua arsitektur ringan (*nano*) generasi berurutan (**YOLOv8n** vs **YOLO11n**) dilatih pada dataset bersih v8 **6 kelas** yang identik (`smartgate-dataset-v8-audited.zip`, 2.646 train / 294 val / 328 test) menggunakan **5-Fold Stratified Group Cross-Validation (Fold 0)** dan regularisasi anti-degradasi (`epochs=70`, `imgsz=640`, `batch=16`, `fliplr=0.0`, `cos_lr=True`, `close_mosaic=15`, GPU Tesla T4, `seed=42`). Keduanya dapat diuji dan diganti langsung saat runtime prototipe lewat pemilih model di halaman `/training` (default runtime: **`YOLO11n (dataset v8)` `best.onnx`**):

| Metrik Evaluasi | YOLOv8n (`smartgate-colab-v8-yolov8n`) | YOLO11n (`smartgate-colab-v8-yolo11n`) | Selisih / Keterangan |
| --- | ---: | ---: | --- |
| **Skema Kelas & Gate** | 6 kelas (`nc=6`, Vehicle-First) | **6 kelas (`nc=6`, Vehicle-First)** | Single-Pass ONNX (`0..5`) |
| **Ukuran Bobot (`best.pt` / `best.onnx`)** | 6,50 MB / 12,78 MB | **5,50 MB / 10,67 MB** | **Y11n 16,5% lebih kecil (ONNX)** |
| **Validation mAP@50 (6 kelas)** | **79,06%** (`mAP@50-95`: 57,17%) | 78,72% (`mAP@50-95`: **57,31%**) | Val `number-plate`: **Y11n 92,86%** vs Y8n 92,30% |
| **Test Hold-out mAP@50 (6 kelas, 328 citra)** | 74,90% (`mAP@50-95`: 53,89%) | **77,53% (`mAP@50-95`: 56,40%)** | **Y11n +2,63 pp lebih tinggi** |
| **Test `number-plate` mAP@50** | 93,12% (`mAP@50-95`: 63,03%) | **93,54% (`mAP@50-95`: 63,90%)** | **Y11n +0,42 pp lebih tinggi** |
| **Test Per Kelas (`car` / `motor` / `person` / `truck` / `bus`)** | 88,61% / 88,98% / 81,99% / 73,56% / 23,12% | **89,09% / 89,12% / 81,37% / 70,95% / 41,12%** | 5 kelas utama tanpa `bus`: **84,81%**; 4 kelas inti: **88,28%** |
| **ONNX CPU Avg Latency (1 thread, 50 runs)** | 143,86 ms (~6,95 FPS) | **99,74 ms (~10,03 FPS)** | **Y11n 30,7% lebih cepat (-44,12 ms)** |
| **ONNX CPU P95 Latency (1 thread)** | 171,60 ms (median 153,02 ms) | **114,19 ms (median 97,58 ms)** | **Y11n 33,5% lebih cepat (-57,41 ms)** |
| **Paritas PyTorch ↔ ONNX (`[1, 10, 8400]`)** | 5/5 exact match | **5/5 exact match** | Diverifikasi memakai decoder produksi |
| **Vehicle-First Gate (Test Fast-Exit / Unseen Hard-Neg)** | 120/328 (36,59%) / 2/2 (0 OCR) | **119/328 (36,28%) / 2/2 (0 OCR)** | 5/5 skenario unit Containment Gate PASS |
| **OCR Valid Format Rate (EasyOCR Colab, pasca-gate)** | 50,19% (132/263) | **51,17% (131/256)** | Produksi web memakai PaddleOCR + Perpol 7/2021 |
| **End-to-End Latency (EasyOCR Colab)** | 54,29 ms (P95: 148,69 ms) | 56,07 ms (P95: 149,25 ms) | Cepat berkat Fast-Exit frame non-kendaraan |
| **Status Target KPI (0.98)** | `detector_target_met: false` | `detector_target_met: false` | `production_kpi_status: NOT_CLAIMED` |

*(Baseline historis v7 1-kelas `number-plate` pada 84 citra test: YOLO11n (dataset v7) `Val mAP@50 86,11%`, `Test mAP@50 96,47%`, `10,17 MB` ONNX, `91,57 ms` avg; YOLOv8n (dataset v7) `Test mAP@50 93,69%`, `12,18 MB` ONNX, `113,14 ms` avg.)*

#### Analisis Ilmiah Hasil Eksperimen v8 (6 Kelas, 70 Epoch, Hold-out 328 Citra):
1. **Keunggulan Generalisasi Hold-out Test `YOLO11n` pada dataset v8**:
   - Pada hold-out `Test` (328 citra bebas kebocoran `dHash`), **YOLO11n (dataset v8)** mencapai **`Test mAP@50 = 77,53%`** (+2,63 pp di atas YOLOv8n `74,90%`) dan **`Test number-plate mAP@50 = 93,54%`** (+0,42 pp di atas YOLOv8n `93,12%`), dengan performa kelas minoritas `bus` yang jauh lebih baik (`41,12%` vs `23,12%`).
   - Rata-rata 5 kelas utama tanpa `bus` mencapai **`84,81%`** dan 4 kelas inti (`number-plate`, `car`, `motorcycle`, `person`) mencapai **`88,28%`**; nilai rata-rata 6 kelas tertahan terutama oleh kelangkaan data `bus` (`16` foto latih).
2. **Keunggulan Efisiensi Inferensi CPU-Only (`ONNX`) & Paritas Penuh**:
   - Di CPU 1-thread (`ORT_ENABLE_ALL`), `YOLO11n` pada dataset v8 `best.onnx` (`10,67 MB`, 16,5% lebih kecil) mencatat latensi rata-rata **`99,74 ms`** (~10,03 FPS, **30,7% lebih cepat** dibanding YOLOv8n (dataset v8) `143,86 ms`) dan **P95 `114,19 ms`** (33,5% lebih cepat dibanding `171,60 ms`), serta lolos **ONNX Parity Check `5/5 exact match`**.
3. **Efektivitas *Vehicle-First Containment Gate* & Catatan EasyOCR Colab vs PaddleOCR Web**:
   - Pada hold-out `Test` (328 citra), *Containment Gate* menyaring **119 frame (`36,28%`)** lewat *Fast-Exit* tanpa memanggil OCR dan menolak **`2/2` (`100%`)** *unseen hard-negative* dengan `0` panggilan OCR.
   - Angka *OCR Valid Format Rate* (`51,17%` vs `50,19%`) pada `evaluation_summary.json` berasal dari **EasyOCR di Colab** pada plat yang lolos Gate (termasuk banyak foto resolusi kecil & sudut miring di test set 328 citra). Konfigurasi prototipe web menjalankan **PaddleOCR (`PP-OCRv6_medium_rec`) + parser Perpol No. 7 Tahun 2021** bersama `YOLO11n (dataset v8)` `best.onnx` tanpa memuat PyTorch.

Arsip artefak eksperimen: `smartgate-artifacts-Y8N/` dan `smartgate-artifacts-Y11N/` di root repositori (berisi `best.pt`, `best.onnx`, `evaluation_summary.json`, `teacher_audit_report.json`, `results.csv`, `confusion_matrix.png`, dan `visual_samples/sample_vis_*.jpg`).

## 6. Keputusan Sistem

| Kode | Kondisi | Output |
| --- | --- | --- |
| `AUTO_OPEN` | Plat valid dan cocok dengan data lokal sesuai aturan | Status otorisasi aplikasi yang dicatat bersama log/foto; bukan perintah aktuator |
| `NO_MATCH` | Teks terbaca tetapi tidak terdaftar | Status ditampilkan untuk ditinjau operator |
| `OCR_FAILED` | Plat tidak cukup terbaca | Status dan alasan ditampilkan untuk ditinjau |
| `MANUAL_OVERRIDE` | Operator menyetujui tindak lanjut manual | Keputusan dan identitas operator dicatat |
| `REJECTED` | Operator menandai penolakan | Status penolakan dan alasan dicatat |

Jika database, kamera, atau komponen keputusan gagal, hasil harus ditinjau
operator dan tidak boleh dianggap sebagai otorisasi otomatis yang terverifikasi.
Pencatatan audit aplikasi bukan kendali gerbang fisik.

## 7. Training Model

Training utama menggunakan dataset v8 (multi-class) dan notebook Colab
`a_YOLOv11n.ipynb` / `a_YOLOv8n.ipynb`. Panduan, perintah aktif, dan evaluasi
terbaru tersedia di [TRAINING_GUIDE.md](TRAINING_GUIDE.md). File
`plat-nomor/data.yaml` adalah skema legacy v7 satu kelas; `dataset_merged/`
telah dihapus dan bukan lokasi training yang dapat digunakan.

Untuk mencegah **degradasi model** (*model degradation* akibat ketimpangan split
`3.982 train : 84 val` satu domain dan kenaikan `val/box_loss` pada paruh akhir
epoch), pipeline pelatihan Google Colab menerapkan **5-Fold Stratified Group
Cross-Validation** (`tools/prepare_kfold.py`) dan regularisasi anti-degradasi
(`ANTI_DEGRADATION_HYPS` di `train_yolo.py`):
- **Anti-leakage visual berbasis Perceptual Hash (`dHash` 64-bit) + SHA-256**:
  mengelompokkan frame CCTV berurutan atau kompresi ulang dari kendaraan yang
  sama (jarak Hamming $\le 4$) ke dalam satu `group_id` agar selalu berada di
  fold yang sama (*GroupKFold*).
- **Stratifikasi multi-dimensi ($K=5$)**: menyeimbangkan proporsi sumber domain
  (`orig`, `rf`, `kg`, `mg`, `bg`), skala luas bbox (`bg_empty`, `small`,
  `medium`, `large`), dan rasio aspek (`one_row` vs `two_row`) ke dalam 5
  manifest portabel `folds/data_fold_0.yaml` s.d. `folds/data_fold_4.yaml`
  (~3.253 `train` : ~813 `val` multi-domain per fold).
- **Regularisasi & augmentasi spesifik kamera gate**: `weight_decay=0.001`,
  `dropout=0.10`, `cos_lr=True`, `degrees=7.0`, `shear=2.5`,
  `perspective=0.0004`, `scale=0.45`, `erasing=0.25`, `close_mosaic=15`, dan
  **`fliplr=0.0`** (wajib `0.0` agar urutan karakter plat tidak terbalik cermin).

Eksperimen **pada dataset v8 (multi-class), Fold 0 (`smartgate-colab-v8-yolo11n` dan `smartgate-colab-v8-yolov8n`)** (Colab T4, **70 epoch**, 6 kelas, 5-Fold Stratified Group CV pada 3.268 foto bersih: 2.646 train / 294 val / 328 test) menghasilkan model yang dipakai sebagai default runtime prototipe (**YOLO11n `best.onnx`**):

| Metrik | YOLOv8n (`v8-yolov8n`) | YOLO11n (`v8-yolo11n`, **Default**) |
| --- | ---: | ---: |
| Validation Fold 0 mAP@50 *(6 kelas / `number-plate`)* | **79,06%** / 92,30% | 78,72% / **92,86%** |
| Test Hold-out mAP@50 *(6 kelas, 328 citra)* | 74,90% | **77,53%** |
| Test `number-plate` mAP@50 *(328 citra)* | 93,12% | **93,54%** |
| Test Hold-out mAP@50-95 *(6 kelas / `number-plate`)* | 53,89% / 63,03% | **56,40% / 63,90%** |
| ONNX CPU Avg / P95 Latency *(1 thread)* | 143,86 ms / 171,60 ms | **99,74 ms / 114,19 ms** |
| Vehicle-First Gate *(Test Fast-Exit / Unseen Hard-Neg)* | 120/328 (36,59%) / 2/2 (0 OCR) | **119/328 (36,28%) / 2/2 (0 OCR)** |
| OCR Valid Format Rate *(EasyOCR Colab, pasca-gate)* | 50,19% (132/263) | **51,17% (131/256)** |
| Ukuran Bobot `.pt` / `.onnx` | 6,50 MB / 12,78 MB | **5,50 MB / 10,67 MB** |

Bobot dipasang melalui:

```powershell
python tools/fetch_weights.py --force
$env:SGS_YOLO_VARIANT = "yolo11n"   # default runtime prototipe (atau yolov8n — juga bisa diganti di halaman /training)
python run.py
```

Tanpa `SGS_YOLO_WEIGHTS`, prototype memakai bobot model terbaru yang dilatih pada **dataset v8 (multi-class)** secara otomatis
(`runs/detect/smartgate-colab-v8-yolo11n/weights/best.onnx` dan
`runs/detect/smartgate-colab-v8-yolov8n/weights/best.onnx`, atau langsung dari
folder `smartgate-artifacts-Y11N/best.onnx` dan `smartgate-artifacts-Y8N/best.onnx`
di root repositori; fallback legacy v7 `nc=1` tetap didukung). Validasi detektor dan OCR harus dilaporkan terpisah:

```powershell
yolo val model=runs/detect/smartgate-colab-v8-yolo11n/weights/best.pt `
  data=plat-nomor/data_v8_multiclass.yaml
python tools/eval_dataset.py --dataset plat-nomor --split test
```

## 8. Evaluasi dan Hasil

Metrik detektor: precision, recall, mAP50, dan mAP50-95. Metrik OCR:
plate accuracy, character accuracy/CER, false accept rate, serta latency
p95. Target akademik dapat digunakan sebagai sasaran eksperimen, bukan klaim
hasil sebelum diuji pada dataset terpisah.

Uji manual yang sudah dicakup meliputi normalisasi NRKB (Perpol No. 7 Tahun
2021), pemilihan kandidat terdekat, ROI, voting OCR, retry enhancement,
penggabungan plat 2 baris, pembacaan plat hitam bertulisan putih, efisiensi
CPU/RAM, pembagian 5-Fold Stratified Group Cross-Validation (`dHash` 64-bit),
keamanan sesi/rate-limiting, fusi, dan alur end-to-end. Regresi otomatis
terkunci di `tests/test_pipeline.py` (assert tanpa framework, **458
pemeriksaan**): aturan NRKB Perpol 7/2021 (termasuk pelestarian huruf seri `Q`
dan pemisahan golongan `bus` 7000–7999 vs `truck` 8000–8999), *Vehicle-First
Containment Gate* & *Fast-Exit* 0 OCR, *class-aware NMS* pada ONNX decoder,
kompatibilitas mundur v7 `nc=1`, perlindungan
`deglare()` untuk TNKB dasar putih (`M-1`), *fail-safe* `db.settings()` (`L-3`),
dukungan pemuatan otomatis `best.onnx` v8 (`L-4`), voting, moiré monitor
(`test_monitor_moire`), distraktor layar/video (`test_distractors`), serta uji
deteksi & OCR otomatis pada dataset nyata `plat-nomor/test`.
Kasus seperti `L1257PR` berhasil dibantu penyempitan pita teks dan voting.
Kasus pantulan layar seperti `AA5045YN` masih tidak stabil karena detektor
klasik dapat memecah plat menjadi fragmen.

Untuk pantulan monitor, `SGS_CLAHE_CLIP_LIMIT` dapat diturunkan agar pola moire
tidak terlalu diperkuat. Beberapa frame dari kendaraan yang sama dinormalisasi
lebih dahulu, kemudian hasil mayoritas dipilih. Jika sumber berbeda mengarah
ke dua kendaraan berbeda, hasil tersebut ditolak sebagai konflik bukti dan
tidak boleh `AUTO_OPEN`. Stiker QR dan RFID direncanakan sebagai bukti
tambahan pada tahap pengembangan mendatang / bahan skripsi.

## 9. Keterbatasan dan Pengembangan

- YOLO harus menjadi detector utama pada deployment; OpenCV klasik adalah
  fallback dan lebih sensitif terhadap background terang.
- ROI dan ambang ukuran perlu konfigurasi per gate.
- Foto kendaraan langsung lebih representatif daripada foto layar monitor.
- Tracking antar-frame (ByteTrack/DeepSORT) belum diimplementasikan.
- Training OCR khusus karakter Indonesia masih merupakan pengembangan; saat ini
  sistem menggunakan recognizer pretrained, enhancement, voting, dan aturan
  NRKB.
- Tidak ada integrasi HRApp pada prototipe. Jadwal yang tersedia disimpan pada
  database lokal.
- Prototipe mencatat status keputusan aplikasi; aktuator gerbang fisik tidak
  dikendalikan atau diverifikasi.
- Data gagal yang telah dikonfirmasi satpam sebaiknya dianonimkan, diberi label,
  lalu dimasukkan ke evaluasi berikutnya.

## 10. Kesimpulan

Pipeline menghasilkan pembacaan plat yang divalidasi dan dapat disimpan sebagai
catatan digital beserta foto bukti. Kombinasi deteksi YOLO, pemrosesan citra,
OCR, aturan NRKB sesuai **Perpol Nomor 7 Tahun 2021**, dan data lokal membantu
operator meninjau hasil; prototipe tidak mengendalikan palang fisik.
Penerapan **5-Fold Stratified Group Cross-Validation (`dHash` 64-bit)**, *Teacher Audit* `yolo11l.pt`, dan
regularisasi anti-degradasi pada eksperimen **dataset v8 (multi-class, 6 kelas), Fold 0 (70 epoch)** menghasilkan
**YOLO11n (dataset v8) (`5,50 MB` `.pt` / `10,67 MB` `.onnx`)** sebagai model default runtime prototipe CPU-only
dengan **`Test number-plate mAP@50 = 93,54%`**, **`Test 6-kelas mAP@50 = 77,53%`** (`84,81%` pada 5 kelas utama tanpa `bus`, `88,28%` pada 4 kelas inti),
*Vehicle-First Containment Gate* (`100%` *unseen hard-negative fast-exit* dengan `0` OCR), serta latensi **ONNX CPU 1-thread `99,74 ms` avg / `114,19 ms` P95** (`5/5` paritas PyTorch ↔ ONNX),
didukung oleh suite berisi **530 pemeriksaan regresi otomatis** pada arsitektur **Python + Flask + Waitress (`--prod`) + SQLite WAL + YOLO11n (dataset v8, multi-class) ONNX + PaddleOCR**. Verifikasi penuh terakhir pada 23 Desember 2026: 40 tes lulus dan 1 gagal pada evaluasi OCR dataset nyata (8/20 hasil NRKB valid, di bawah ambang tes 10); dua tes terfokus untuk perubahan label keputusan dan jadwal/izin lokal lulus. Opsi `--prod` adalah mode server, bukan klaim deployment; evaluasi lapangan tetap memerlukan rekaman kamera nyata yang mencakup
siang, malam, hujan, pantulan, dan kendaraan tidak terdaftar.

## Referensi (Terdaftar di Mendeley / Crossref / Scopus — 5 Tahun Terakhir: 2021–2026)

> File siap impor 1-klik ke **Mendeley Reference Manager**: [`references_mendeley.ris`](references_mendeley.ris) dan [`references_mendeley.bib`](references_mendeley.bib).

1. Ramadhani, A. D., Amami, A. F., Lesmono, A. N., Pramulen, A. S., Nadziroh, F., dan Segara, A. J. T. (2026). *Analisis Akurasi Pembacaan Karakter Plat Nomor Kendaraan Indonesia Menggunakan YOLOv8 dan EASYOCR*. **Jurnal Teknika**, 18(2), 147–154. DOI: [10.30736/jt.v18i2.1604](https://doi.org/10.30736/jt.v18i2.1604). — Temuan: akurasi deteksi bbox tidak otomatis identik dengan akurasi OCR; margin horizontal kotak deteksi sangat menentukan keberhasilan pembacaan karakter tepi.
2. Sutikno, Sugiharto, A., dan Kusumaningrum, R. (2025). *Enhanced Automatic License Plate Detection and Recognition using CLAHE and YOLOv11 for Seat Belt Compliance Detection*. **Engineering, Technology & Applied Science Research (ETASR)**, 15(1), 20271–20278. DOI: [10.48084/etasr.9629](https://doi.org/10.48084/etasr.9629). *(Terindeks Scopus Q2 & Mendeley Catalog)* — Peningkatan kontras lokal menggunakan CLAHE (`clipLimit=2.0`, grid `8×8`) yang dipadukan dengan arsitektur YOLOv11 untuk mendongkrak keterbacaan plat pada pencahayaan rendah/silau tanpa menambah beban parameter model.
3. Syihabuddin, E. R., Angela, W., Naufal, M., dan Pramunendar, R. A. (2025). *Pengenalan Plat Nomor Kendaraan dengan YOLOv8 dan PaddleOCR*. **Journal of Computer Science and Technology (JCS-TECH)**, 5(2), 66–72. DOI: [10.54840/jcstech.v5i2.374](https://doi.org/10.54840/jcstech.v5i2.374). — Pipeline 2-tahap ringan (YOLOv8 untuk lokalisasi plat Indonesia + PaddleOCR untuk rekognisi karakter) dengan pra-pemrosesan terfokus pada crop plat agar tetap efisien di CPU.
4. Subekti, I., Hariyono, R. C. S., dan Sorikhi. (2025). *Pengenalan Plat Nomor Kendaraan Menggunakan Algoritma Convolutional Neural Network Berbasis Tensorflow*. **Remik**, 9(3). DOI: [10.33395/remik.v9i3.15169](https://doi.org/10.33395/remik.v9i3.15169). — ANPR dengan CNN LeNet-5, akurasi 89,86% (50 citra); usulan klasifikasi per blok (huruf awal / angka / huruf akhir) sejalan dengan aturan NRKB pada sistem ini. [PDF](artc/15169-Article%20Text-24310-1-10-20250811.pdf)
5. Salsabila, N., dan Sriani. (2024). *Enhancing Automated Vehicle License Plate Recognition with YOLOv8 and EasyOCR*. **Journal of Information Systems and Informatics (Journal ISI)**, 6(3), 1577–1597. DOI: [10.51519/journalisi.v6i3.848](https://doi.org/10.51519/journalisi.v6i3.848). *(Terindeks SINTA 2, DOAJ, Crossref & Mendeley)* — Peningkatan akurasi pengenalan plat nomor otomatis pada gerbang parkir menggunakan kombinasi YOLOv8 dan EasyOCR.
6. Haidar, M. A., dan Arifin, F. (2024). *Evaluation of YOLOv8 Algorithm for Vehicle License Plate Detection System in UNY Integrated Parking Lot*. **ELINVO (Electronics, Informatics, and Vocational Education)**, 9(2), 220–229. DOI: [10.21831/elinvo.v9i2.70032](https://doi.org/10.21831/elinvo.v9i2.70032). *(Terindeks SINTA 2, Crossref & Mendeley)* — Evaluasi deteksi plat nomor warna dasar putih dan hitam pada gerbang parkir nyata dengan pembatasan *Region of Interest* (ROI) untuk efisiensi komputasi *real-time*.
7. Chandrawan, M. A., Tanamal, E., Prasetya, A. I. D., Syariati, K., dan Suardi, C. (2024). *Design and Build an Automatic AI-IoT Parking Barrier Management System Using YOLO & OCR*. **JTRISTE**, 10(1), 41–49. DOI: [10.55645/jtriste.v10i1.389](https://doi.org/10.55645/jtriste.v10i1.389). — Integrasi detektor YOLO, OCR, dan verifikasi database kendaraan untuk sistem manajemen palang pintu otomatis (*smart barrier gate*).
8. Iriawan, A. D., dan Sunyoto, A. (2023). *Automatic License Plate Recognition System in Indonesia Using YOLOv8 and EasyOCR Algorithm*. **2023 6th International Conference on Information and Communications Technology (ICOIACT)**, IEEE, 384–388. DOI: [10.1109/ICOIACT59844.2023.10455908](https://doi.org/10.1109/ICOIACT59844.2023.10455908). *(Terindeks IEEE Xplore, Scopus & Mendeley Catalog)* — Implementasi spesifik pengenalan plat nomor kendaraan Indonesia berbasis YOLOv8 dan EasyOCR.
9. Peraturan Kepolisian Negara Republik Indonesia Nomor 7 Tahun 2021 tentang Registrasi dan Identifikasi Kendaraan Bermotor (NRKB & TNKB).
