# Daftar Gambar & Grafik Akademik — Laporan Kerja Praktik

Seluruh grafik dan visualisasi di direktori ini dihasilkan secara reprodusibel oleh
`Tugas Citra Digital/prototype/tools/generate_kp_figures.py` pada resolusi **300 DPI**
(latar putih/terang siap cetak ke Microsoft Word / PDF) menggunakan metrik aktual
`evaluation_summary.json`, `results.csv`, benchmark CPU lokal nyata, serta foto kendaraan
nyata dari `plat-nomor/test/` dan `dataset_extra/no_plates/`.

> **Batas interpretasi untuk laporan KP:** visualisasi ini mendukung pembahasan
> pengolahan citra, hasil training, dan evaluasi perangkat lunak. Istilah
> *gate* pada nama metode merujuk pada penyaringan kandidat di pipeline, bukan
> aktuator/palang fisik. Konfigurasi kamera pada aplikasi juga bukan bukti
> pemasangan atau pengujian beberapa kamera secara bersamaan di lokasi.
> Pembahasan utama KP tetap pembacaan plat dan digitalisasi pencatatan kendaraan.

## 1. Tabel Gambar Siap Pakai (Otomatis Dihasilkan)

| No. Gambar | Nama Berkas | Ukuran | Resolusi | Penempatan Bab / Sub-bab | Caption Akademik & Narasi Singkat Siap Salin |
| :--- | :--- | ---: | ---: | :--- | :--- |
| **Gambar 4.1** | `01_perbandingan_yolov11n_vs_yolov8n_v8.png` | 293.1 KB | 3960×1410 px | Bab IV — Evaluasi Model Detektor | **Perbandingan Performa YOLOv11n v8 vs YOLOv8n v8 (6 Kelas, 70 Epoch).** YOLOv11n v8 unggul pada akurasi hold-out test (77.53% vs 74.90%), deteksi plat nomor (93.54% vs 93.12%), kecepatan inferensi ONNX CPU 1-thread (99.74 ms vs 143.86 ms), dan ukuran bobot (10.67 MB vs 12.78 MB). |
| **Gambar 4.2** | `02_kurva_training_yolov11n_v8.png` | 570.9 KB | 3900×1470 px | Bab IV — Hasil Pelatihan Model | **Kurva Pelatihan 70 Epoch YOLOv11n v8 Multi-Class (5-Fold Stratified Group CV Fold 0).** Penurunan *box_loss*, *cls_loss*, dan *dfl_loss* berlangsung stabil tanpa gejala *overfitting* akut, dengan stabilisasi tambahan setelah fase *Close Mosaic* dan pencapaian *Best Fitness* optimal. |
| **Gambar 4.3** | `03_map50_per_kelas_yolov11n_v8.png` | 199.7 KB | 3450×1560 px | Bab IV — Analisis Akurasi Per Kelas | **Evaluasi mAP@50 dan mAP@50-95 Per Kelas YOLOv11n v8.** Empat kelas inti (`number-plate` 93,54%, `car` 89,09%, `motorcycle` 89,12%, `person` 81,37%) mencapai performa tinggi; rata-rata 5 kelas utama tanpa `bus` mencapai 84,81%, sedangkan rata-rata makro 6 kelas (77,53%) dipengaruhi kelangkaan sampel kelas `bus` (16 foto latih). |
| **Gambar 4.4** | `04_confusion_matrix_yolov11n_v8.png` | 183.4 KB | 3000×2250 px | Bab IV — Confusion Matrix | **Confusion Matrix YOLOv11n v8 Multi-Class (Model Default Prototipe).** Menunjukkan proporsi prediksi benar pada kelas `number-plate`, `car`, `motorcycle`, dan `person` serta prediksi latar belakang pada data uji. |
| **Gambar 4.5** | `05_confusion_matrix_yolov8n_v8.png` | 176.5 KB | 3000×2250 px | Bab IV — Confusion Matrix Pembanding | **Confusion Matrix YOLOv8n v8 Multi-Class (Varian Pembanding).** Digunakan sebagai pembanding *head-to-head* terhadap YOLOv11n v8 pada dataset dan split 5-Fold yang 100% identik. |
| **Gambar 4.6** | `06_benchmark_latensi_cpu_lokal.png` | 237.9 KB | 3660×1440 px | Bab IV — Pengujian Kinerja CPU Lokal | **Benchmark Latensi Inferensi Nyata pada CPU Lokal (Dell Inspiron 5570 i5-8250U).** Pemasangan `onnxruntime` (`ORT_ENABLE_ALL`) memangkas latensi detektor dari 154.27 ms (P95 322.48 ms) menjadi 94.78 ms (P95 103.62 ms), serta mode cepat (`MAX_OCR_CALLS_FAST=1`) menjaga latensi frame end-to-end tetap responsif pada mode *approach* (175.1 ms) maupun mode *gate* Plat-Only (161.2 ms). |
| **Gambar 4.7** | `07_pipeline_pengolahan_citra_tnkb.png` | 2595.7 KB | 4200×2040 px | Bab III / IV — Pipeline Pengolahan Citra | **Visualisasi Tahapan Pengolahan Citra Nyata TNKB (Mobil & Sepeda Motor).** Memperlihatkan alur dari deteksi *single-pass* YOLOv11n v8 ONNX, pemotongan plat ketat (*tight padding* 8% X / 10% Y), peningkatan kontras (CLAHE + bilateral + median + unsharp), hingga pembacaan PaddleOCR dan validasi format NRKB sesuai Perpol No. 7 Tahun 2021. |
| **Gambar 4.8** | `08_uji_vehicle_first_dan_gate_mode.png` | 4537.2 KB | 4200×1470 px | Bab IV — Uji Pipeline dan Mode Deteksi | **Perbandingan Skenario Pemrosesan pada Data Uji:** (a) pipeline menyaring plat yang berada dalam kotak kendaraan; (b) objek non-kendaraan/manusia dilewati tanpa panggilan OCR; (c) konfigurasi Plat-Only (`object_detect=0`) memproses citra plat tanpa deteksi kotak kendaraan. Gambar menunjukkan pengujian perangkat lunak, bukan uji palang atau skenario lapangan. |

## 2. Checklist Tangkapan Layar UI Prototipe (Manual — 1440×900)

Ambil tangkapan layar antarmuka prototipe berikut pada resolusi **1440×900**
(server dapat dijalankan via `python run.py --prod`) dan simpan di folder ini
dengan nama persis seperti di bawah. Screenshot hanya membuktikan tampilan dan
fungsi aplikasi yang terlihat, bukan deployment produksi atau aktuasi gerbang.

| No. Gambar | Nama Berkas Target | Rute / Skenario | Keterangan Penempatan KP |
| :--- | :--- | :--- | :--- |
| **Gambar 4.9** | `09_ui_camera_modal_terdaftar.png` | `/camera` — Scan plat cocok dengan data lokal | Lampiran/fitur pendukung — Modal menampilkan keputusan aplikasi (`AUTO_OPEN`), bukan membuka gerbang. |
| **Gambar 4.10** | `10_ui_camera_modal_tidak_terdaftar.png` | `/camera` — Scan plat tak terdaftar | Lampiran/fitur pendukung — Operator dapat mencatat keputusan `Bypass` / `Reject`; jadwal yang ditampilkan berasal dari database lokal, bukan HRApp. |
| **Gambar 4.11** | `11_ui_vehicles.png` | `/vehicles` | Lampiran/fitur pendukung — Data master kendaraan lokal. |
| **Gambar 4.12** | `12_ui_bookings.png` | `/bookings` (akun `hrga1` / `satpam1`) | Lampiran/fitur pendukung — Jadwal/izin lokal dan pembatasan akses peran; bukan integrasi HRApp. |
| **Gambar 4.13** | `13_ui_logs.png` | `/logs` & `/training` | Bab IV atau lampiran — Catatan digital kendaraan dan evaluasi model prototipe. |
