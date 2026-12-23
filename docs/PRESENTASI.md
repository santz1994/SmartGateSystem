# Pembacaan Plat Nomor dan Digitalisasi Pencatatan Kendaraan — Bahan Presentasi

> Dari awal sampai akhir: bagaimana satu kendaraan dikenali, diputuskan, dan
> dicatat — dalam bahasa yang mudah dipahami.
> Pendamping teknis: [TECHNICAL](TECHNICAL.md) · [SYSTEM_FLOW](SYSTEM_FLOW.md) ·
> panduan training: [TRAINING_GUIDE](TRAINING_GUIDE.md)
>
> **Cakupan KP:** pembacaan plat dan pencatatan digital kendaraan. `AUTO_OPEN`
> adalah status keputusan aplikasi, bukan perintah untuk membuka palang fisik.
> Jadwal `/bookings` adalah data lokal, bukan HRApp. Integrasi HRApp (HRGA
> Booking Kendaraan) merupakan rencana Skripsi, jika disetujui dan dikerjakan.

---

## 1. Ringkasan (Slide Pembuka)

**Masalah:** Petugas gerbang mencatat plat kendaraan secara manual — lambat,
rawan salah catat, dan tidak ada jejak audit.

**Solusi:** Sistem membaca plat dari kamera/citra (deteksi AI + OCR),
memeriksa hasil terhadap data kendaraan lokal, dan mencatat hasil serta bukti
digital agar dapat ditinjau operator.

**Hasil:** Akurasi deteksi **YOLO11n pada dataset v8 (multi-class, 6 kelas, 70 epoch)** mencapai **Test Hold-out `number-plate` mAP@50 `93,54%`** (`77,53%` mAP@50 rata-rata 6 kelas pada 328 citra; `84,81%` pada 5 kelas utama tanpa `bus`), bobot ONNX **`10,67 MB`**, inferensi ONNX CPU 1-thread rata-rata **`99,74 ms` (`~10,03 FPS`) / P95 `114,19 ms`**, **Vehicle-First Containment Gate** (`100%` *unseen hard-negative fast-exit* dengan `0` panggilan OCR),
validasi format NRKB berdasarkan **Perpol No. 7 Tahun 2021** pada prototipe web (**PaddleOCR** + **Flask/Waitress + SQLite WAL**), serta pencatatan keputusan dan bukti.

**Batas sistem:** hasil yang belum meyakinkan ditandai untuk ditinjau operator; aplikasi ini tidak mengendalikan palang fisik.

---

## 2. Alur dari Awal ke Akhir

```mermaid
flowchart TD
    A["1. Kendaraan mendekati gerbang"] --> B["2. Kamera CCTV mengambil gambar<br/>(3-5 frame per detik, hanya area gerbang)"]
    B -->     C["3. AI mencari plat nomor di gambar<br/>(YOLO11n ONNX + fallback)"]
    C --> D["4. Gambar plat dipotong & dipoles<br/>(kontras, anti-silau, anti-moiré)"]
    D --> E["5. OCR membaca teks plat<br/>(EasyOCR + koreksi aturan NRKB)"]
    E --> F{"6. Teks sesuai format NRKB?"}
    F -- Tidak --> G["Hasil OCR_FAILED<br/>alasan ditampilkan"]
    F -- Ya --> H["7. Normalisasi & pencocokan data lokal"]
    H --> I{"8. Ada kecocokan & keyakinan cukup?"}
    I -- Ya --> J["Keputusan aplikasi AUTO_OPEN<br/>dicatat bersama bukti"]
    I -- Perlu tinjauan --> K["LOW_CONFIDENCE / NO_MATCH"]
    G --> M["Operator meninjau dan mencatat tindak lanjut"]
    K --> M
    J --> N["Log digital: waktu, plat, hasil, foto"]
    M --> N
```

---

## 3. Penjelasan Tiap Tahap

### Tahap 1–2 — Ambil Gambar
Kamera CCTV tidak memproses semua frame (25–30 fps) — cukup **3–5 frame per
detik**. Manusia tidak akan sadar, tetapi beban CPU turun drastis. Pencarian
plat juga dibatasi ke **zona gerbang** (ROI) — langit, pohon, dan layar di
luar zona tidak ikut diproses.

### Tahap 3 — Cari Kendaraan & Plat (*Vehicle-First* Multi-Class)
Model **YOLO11n (Nano) pada dataset v8 (multi-class, 6 kelas, ONNX `10,67 MB`)** — default prototipe (dapat ditukar ke YOLOv8n pada dataset v8 di `/training`) — mendeteksi kendaraan (`car`, `motorcycle`, `bus`, `truck`), manusia (`person`), dan plat (`number-plate`) dalam **satu kali inferensi**. *Vehicle-First Containment Gate* memastikan hanya plat di dalam kotak kendaraan yang diteruskan ke OCR (manusia/pohon langsung *Fast-Exit* dengan `0` panggilan OCR). Bila model
ragu, detektor klasik OpenCV menjadi cadangan. Kandidat dinilai dari
**kemiripannya dengan papan plat** (ada bingkai gelap, struktur huruf/angka),
bukan sekadar "objek yang mirip teks". Inilah yang menahan distraktor seperti
subtitle video atau thumbnail YouTube.

### Tahap 4 — poles Gambar Plat
Hanya kotak kecil plat yang dipoles — bukan seluruh frame:
**CLAHE** (kontras), **bilateral filter** (haluskan noise), **median blur**
(meredam moiré layar monitor), dan margin tepi dijaga agar lengan huruf tidak
terpotong. Karena hanya crop kecil yang diproses, waktunya 1–2 ms.

### Tahap 5 — Baca Teks (OCR) & Aturan NRKB
EasyOCR membaca karakter; lalu **aturan plat Indonesia (NRKB)** ditegakkan:

| Aturan | Contoh |
| --- | --- |
| Bagian depan = kode wilayah, wajib **huruf** | `B`, `DD`, `AA` — bukan angka |
| Nomor urut **tidak pernah diawali `0`** | `B 1234 XY` sah, `B 0123 XY` tidak |
| Urutan blok: huruf → angka → huruf | `DD 5678 XY` |
| Golongan nomor = jenis kendaraan | 1–1999 mobil, 2000–6999 motor |

Hasil yang melanggar aturan **ditolak keras** — dianggap tidak terbaca,
bukan ditampilkan seadanya. Hasil yang meragukan ditandai untuk ditinjau
operator agar tidak diperlakukan sebagai data terverifikasi.

### Tahap 6–8 — Keputusan
Hasil pembacaan dinormalisasi dan dicocokkan dengan data lokal. Aplikasi
mencatat label keputusan (termasuk `AUTO_OPEN` jika aturan otorisasi terpenuhi)
serta bukti. Label tersebut tidak mengaktifkan palang fisik.

---

## 4. Tabel Keputusan (Ringkas)

| Situasi | Keputusan | Aksi |
| --- | --- | --- |
| Plat valid, keyakinan cukup, dan terdaftar | **AUTO_OPEN** | Status otorisasi dicatat di aplikasi |
| Plat valid tapi keyakinan rendah | **LOW_CONFIDENCE** | Ditinjau operator |
| Terbaca tapi tidak terdaftar | **NO_MATCH** | Ditinjau operator |
| Gagal baca / melanggar format | **OCR_FAILED** | Ditinjau operator |
| Operator menyetujui tindakan manual | **MANUAL_OVERRIDE** | Keputusan dan identitas dicatat |
| Operator menolak | **REJECTED** | Penolakan dan alasan dicatat |

---

## 5. Kenapa Ringan di Hardware Seadanya

| Trik | Efek |
| --- | --- |
| CLAHE hanya pada **crop plat**, bukan frame penuh | Ratusan ms → 1–2 ms |
| **Frame skipping** 3–5 fps + batasi zona ROI | CPU tidak memproses 30 fps |
| YOLO11n** / YOLOv8n** + ekspor **ONNX** | Model ringan untuk inferensi CPU |
| **Early stopping** (`patience` + callback target 98%) | Training berhenti saat cukup — hemat GPU |
| Cache hasil baca per frame sama | Auto scan tidak mengulang OCR |
| Retry berat hanya saat gagal | Jalur normal tetap cepat |
| Batas thread inferensi + `OMP_WAIT_POLICY=PASSIVE` | CPU saat scan 90% → ±53% |
| OCR jalur cepat: recognizer tanpa deteksi teks | 2,9 dtk → 0,45 dtk per pembacaan |

---

## 6. Hasil & Kejujuran Angka (Eksperimen Dataset v8, Multi-Class 6 Kelas — 70 Epoch, 3.268 Foto Nyata)

| Metrik | YOLOv8n (`v8-yolov8n`) | YOLO11n (`v8-yolo11n`, **Default**) |
| --- | ---: | ---: |
| Validation Fold 0 mAP@50 *(6 kelas / `number-plate`)* | **79,06%** / 92,30% | 78,72% / **92,86%** |
| **Test Hold-out mAP@50 *(6 kelas, 328 citra)*** | 74,90% | **77,53%** |
| **Test `number-plate` mAP@50** | 93,12% | **93,54%** |
| Test Hold-out mAP@50-95 *(6 kelas / `number-plate`)* | 53,89% / 63,03% | **56,40% / 63,90%** |
| Test Per Kelas (`car` / `motorcycle` / `person` / `truck` / `bus`) | 88,61% / 88,98% / 81,99% / 73,56% / 23,12% | **89,09% / 89,12% / 81,37% / 70,95% / 41,12%** |
| **ONNX CPU Avg / P95 Latency *(1 thread, 50 runs)*** | 143,86 ms / 171,60 ms | **99,74 ms / 114,19 ms** |
| Vehicle-First Gate *(Test Fast-Exit / Unseen Hard-Neg)* | 120/328 (36,59%) / 2/2 (0 OCR) | **119/328 (36,28%) / 2/2 (0 OCR)** |
| Paritas PyTorch ↔ ONNX (`nc=6`) | 5/5 exact match | **5/5 exact match** |
| OCR Valid Format Rate *(EasyOCR Colab, pasca-gate)* | 50,19% (132/263) | **51,17% (131/256)** |
| Ukuran Bobot `.pt` / `.onnx` | 6,50 MB / 12,78 MB | **5,50 MB / 10,67 MB** |

*(Catatan: benchmark OCR di Colab menggunakan EasyOCR hanya pada plat lolos Gate; produksi web memakai **PaddleOCR `PP-OCRv6_medium_rec` + parser Perpol No. 7 Tahun 2021**. Baseline historis v7 1-kelas pada 84 citra test: YOLO11n (dataset v7) `Test mAP@50 96,47%`, `10,17 MB` ONNX, `91,57 ms`.)*

**Target 98% belum tercapai (`detector_target_met: false`, `production_kpi_status: NOT_CLAIMED`) — dan itu disampaikan apa adanya.** Pelatihan v8 (6 kelas, 70 epoch, clean rebuild + Teacher Audit `yolo11l.pt`) mengonfirmasi **YOLO11n (dataset v8)** unggul di akurasi hold-out test (`77,53%` 6 kelas / `93,54%` plat), **30,7% lebih cepat di ONNX CPU (`99,74 ms`)**, dan **16,5% lebih kecil (`10,67 MB`)**; penurunan rata-rata 6 kelas terutama dipengaruhi kelangkaan sampel kelas `bus` (`16` foto latih, mAP@50 `41,12%`), sedangkan 5 kelas utama tanpa `bus` mencapai **`84,81%`** dan 4 kelas inti **`88,28%`**. Solusinya bersifat **data-centric**: menambah sampel nyata `bus`/`truk` dan *hard-negative* background lapangan.

---

## 7. Prinsip Keamanan (Fail-Safe)

1. **Ragu = tinjau ulang.** Komponen atau hasil bermasalah → catat status
   yang sesuai dan minta operator meninjau; prototipe tidak mengendalikan gate.
2. **Salah baca lebih berbahaya daripada tidak terbaca.** Hasil melanggar
   aturan NRKB dibuang, bukan ditampilkan.
3. **Semua tercatat.** Setiap keputusan menyimpan foto + metadata; bypass
   satpam wajib beralasan dan teraudit.
4. **Satpam memegang kendali akhir** — bypass dan penolakan selalu tersedia.

---

## 8. FAQ — Pertanyaan yang Sering Muncul

**Q: Kenapa tidak pakai Template Matching saja (lebih ringan)?**
Template matching statis — hancur menghadapi kemiringan, beda skala, dan font
tidak standar. Dipakai hanya sebagai **cadangan terakhir** bila OCR gagal.

**Q: Kenapa epoch tidak dinaikkan sampai akurasi 98%?**
Justru memicu *overfitting* — model menghafal data latih, lalu bingung pada
kondisi nyata. Solusinya penambahan variasi data (data-centric), bukan iterasi.

**Q: Bagaimana bila ada dua kendaraan sekaligus?**
Gerbang adalah serialisasi fisik — satu kendaraan melewati satu titik. Sistem
membuang kandidat di luar zona gerbang dan memilih plat paling meyakinkan.
Pelacakan multi-kendaraan penuh (ByteTrack/DeepSORT) adalah pengembangan lanjut.

**Q: Kalau plat difoto di layar monitor, bagaimana?**
Diuji lebih dulu sebagai kasus terberat pantulan/moiré. Median blur + retry
berbasis keyakinan menanganinya; untuk layar, hasil moiré parah tetap lebih
aman diserahkan ke satpam.

**Q: Kenapa kadang muncul "tidak terbaca" padahal jelas?**
Itu gerbang aturan NRKB bekerja. Citra kegagalan otomatis tersimpan untuk
diagnosis — jadi kasus tersebut jadi bahan perbaikan model, bukan kegagalan
diam-diam.

**Q: Berapa biaya komputasinya?**
Jalan di PC standar (tanpa GPU khusus): deteksi ±100 ms per frame, satu scan
plat penuh (YOLO + OCR) ±1,4 detik. Optimasi crop-only CLAHE, frame skipping,
pembatasan thread CPU, dan jalur cepat OCR (recognizer tanpa deteksi teks)
menjaga scan tetap di bawah 2 detik.

**Q: Kenapa memilih model ringan (YOLO11n & YOLOv8n), bukan model besar?**
Model *nano* generasi baru **YOLO11n**, yang dilatih pada **dataset v8 (multi-class, 6 kelas)** dengan bobot `5,50 MB` (`.pt`) / `10,67 MB` (`.onnx`), mencapai **Test `number-plate` mAP@50 `93,54%`** (`77,53%` 6 kelas / `88,28%` 4 kelas inti) dengan inferensi ONNX CPU 1-thread rata-rata **`99,74 ms` (`~10,03 FPS`, P95 `114,19 ms`)** — **30,7% lebih cepat** dan **16,5% lebih kecil** dibanding YOLOv8n pada dataset yang sama (`12,78 MB` ONNX, `143,86 ms`), sekaligus menjalankan *Vehicle-First Containment Gate* dalam satu kali inferensi tanpa GPU. Keduanya tetap dapat dibandingkan langsung di aplikasi lewat pemilih model di `/training`.

---

## 9. Rencana Skripsi dan Pengembangan (Bukan Implementasi KP)

| Tahap | Rencana | Status |
| :--- | :--- | :--- |
| **Skripsi, bila disetujui** | Integrasi jadwal kendaraan dengan HRApp (HRGA Booking Kendaraan). | Belum terhubung; perlu akses dan kontrak integrasi. |
| **Pengembangan lanjutan** | Integrasi RFID dan aktuator gerbang melalui ESP32/relay. | Belum diuji atau dikendalikan oleh prototipe. |
| **Pengembangan lanjutan** | OCR khusus font TNKB dan pelacakan multi-kendaraan. | Pekerjaan lanjutan; bukan hasil KP. |
| **Pengembangan lanjutan** | *Active learning* dari citra gagal baca. | Rencana pengembangan. |

---

## 10. Penutup

Prototipe mendukung pembacaan plat dan pencatatan digital yang dapat ditinjau
operator. Integrasi HRApp dan aktuasi gerbang fisik dipisahkan sebagai
kemungkinan tahap Skripsi/pengembangan berikutnya.

---

## 11. Referensi (Terdaftar di Mendeley / Crossref / Scopus — 5 Tahun Terakhir: 2021–2026)

> File siap impor 1-klik ke **Mendeley Reference Manager**: [`references_mendeley.ris`](references_mendeley.ris) dan [`references_mendeley.bib`](references_mendeley.bib).

- Ramadhani, A. D., dkk. (2026). *Analisis Akurasi Pembacaan Karakter Plat Nomor Kendaraan Indonesia Menggunakan YOLOv8 dan EasyOCR*. Jurnal Teknika, Vol. 18, No. 2, 147–154. DOI: [10.30736/jt.v18i2.1604](https://doi.org/10.30736/jt.v18i2.1604).
- Sutikno, Sugiharto, A., dan Kusumaningrum, R. (2025). *Enhanced Automatic License Plate Detection and Recognition using CLAHE and YOLOv11 for Seat Belt Compliance Detection*. ETASR, Vol. 15, No. 1, 20271–20278. DOI: [10.48084/etasr.9629](https://doi.org/10.48084/etasr.9629).
- Syihabuddin, E. R., Angela, W., Naufal, M., dan Pramunendar, R. A. (2025). *Pengenalan Plat Nomor Kendaraan dengan YOLOv8 dan PaddleOCR*. JCS-TECH, Vol. 5, No. 2, 66–72. DOI: [10.54840/jcstech.v5i2.374](https://doi.org/10.54840/jcstech.v5i2.374).
- Subekti, I., Hariyono, R. C. S., dan Sorikhi. (2025). *Pengenalan Plat Nomor Kendaraan Menggunakan Algoritma CNN Berbasis Tensorflow*. Remik, Vol. 9, No. 3. DOI: [10.33395/remik.v9i3.15169](https://doi.org/10.33395/remik.v9i3.15169). [PDF](artc/15169-Article%20Text-24310-1-10-20250811.pdf)
- Salsabila, N., dan Sriani. (2024). *Enhancing Automated Vehicle License Plate Recognition with YOLOv8 and EasyOCR*. Journal ISI, Vol. 6, No. 3, 1577–1597. DOI: [10.51519/journalisi.v6i3.848](https://doi.org/10.51519/journalisi.v6i3.848).
- Haidar, M. A., dan Arifin, F. (2024). *Evaluation of YOLOv8 Algorithm for Vehicle License Plate Detection System in UNY Integrated Parking Lot*. ELINVO, Vol. 9, No. 2, 220–229. DOI: [10.21831/elinvo.v9i2.70032](https://doi.org/10.21831/elinvo.v9i2.70032).
- Chandrawan, M. A., dkk. (2024). *Design and Build an Automatic AI-IoT Parking Barrier Management System Using YOLO & OCR*. JTRISTE, Vol. 10, No. 1, 41–49. DOI: [10.55645/jtriste.v10i1.389](https://doi.org/10.55645/jtriste.v10i1.389).
- Iriawan, A. D., dan Sunyoto, A. (2023). *Automatic License Plate Recognition System in Indonesia Using YOLOv8 and EasyOCR Algorithm*. IEEE 6th ICOIACT, 384–388. DOI: [10.1109/ICOIACT59844.2023.10455908](https://doi.org/10.1109/ICOIACT59844.2023.10455908).
- Peraturan Kepolisian Negara Republik Indonesia Nomor 7 Tahun 2021 tentang Registrasi dan Identifikasi Kendaraan Bermotor.
