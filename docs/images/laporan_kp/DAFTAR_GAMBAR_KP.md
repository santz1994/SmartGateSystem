# Daftar Gambar & Grafik Akademik — Laporan KP

> Grafik diperbarui pada **2026-12-23 15:49 WIB** dari artefak evaluasi model yang tersimpan (tanggal sumber terbaru: **2026-12-14**). Regenerasi gambar tidak menandakan training atau evaluasi model baru.
>
> Benchmark CPU dihitung ulang saat generator dijalankan. Foto pada visualisasi pipeline berasal dari dataset lokal; tidak membuktikan uji kamera atau palang di lokasi.

Semua grafik dibuat ulang oleh `Tugas Citra Digital/prototype/tools/generate_kp_figures.py` pada resolusi **300 DPI**. Metrik model dibaca dari `evaluation_summary.json` dan `results.csv`; confusion matrix diambil dari artefak training.

Penamaan: **YOLO11n** adalah model default, **YOLOv8n** model pembanding, sedangkan **dataset v8** adalah versi dataset/eksperimen multi-kelas.

## 1. Grafik Evaluasi dan Contoh Pipeline

| No. Gambar | Berkas | Ukuran | Resolusi | Penempatan | Caption akademik |
| :--- | :--- | ---: | ---: | :--- | :--- |
| **Gambar 4.1** | [`01_perbandingan_yolo11n_vs_yolov8n_dataset_v8.png`](01_perbandingan_yolo11n_vs_yolov8n_dataset_v8.png) | 275.6 KB | 3960×1410 px | Bab IV — Evaluasi Model Detektor | Perbandingan metrik tersimpan YOLO11n dan YOLOv8n pada dataset v8 (6 kelas, 70 epoch, 328 citra hold-out). mAP@50 test: 77.53% vs 74.90%; mAP@50 kelas plat nomor: 93.54% vs 93.12%; latensi ONNX CPU: 99.74 ms vs 143.86 ms. |
| **Gambar 4.2** | [`02_kurva_training_yolo11n_dataset_v8.png`](02_kurva_training_yolo11n_dataset_v8.png) | 571.7 KB | 3900×1470 px | Bab IV — Hasil Pelatihan Model | Kurva train/validation YOLO11n pada dataset v8 selama 70 epoch pada eksperimen Fold 0. Kurva ini menggambarkan proses training; evaluasi akhir tetap mengacu pada metrik validation dan hold-out test. |
| **Gambar 4.3** | [`03_map50_per_kelas_yolo11n_dataset_v8.png`](03_map50_per_kelas_yolo11n_dataset_v8.png) | 201.5 KB | 3450×1560 px | Bab IV — Analisis Akurasi Per Kelas | Perbandingan mAP@50 dan mAP@50-95 pada validation dan 328 citra test. mAP@50 test: plat nomor 93.54%, mobil 89.09%, sepeda motor 89.12%; rerata makro semua kelas 77.53% dan rerata tanpa bus 84.81%. |
| **Gambar 4.4** | [`04_confusion_matrix_yolo11n_dataset_v8.png`](04_confusion_matrix_yolo11n_dataset_v8.png) | 170.2 KB | 3000×2250 px | Bab IV — Confusion Matrix Model Prototipe | Matriks konfusi YOLO11n pada dataset v8 dan split evaluasi yang tersimpan; dibaca bersama mAP dan metrik per kelas, bukan sebagai klaim akurasi lapangan. |
| **Gambar 4.5** | [`05_confusion_matrix_yolov8n_dataset_v8.png`](05_confusion_matrix_yolov8n_dataset_v8.png) | 164.1 KB | 3000×2250 px | Bab IV — Confusion Matrix Pembanding | Matriks konfusi YOLOv8n pada dataset v8 dari artefak eksperimen pembanding. |
| **Gambar 4.6** | [`06_benchmark_latensi_cpu_lokal.png`](06_benchmark_latensi_cpu_lokal.png) | 236.0 KB | 3660×1440 px | Bab IV — Benchmark CPU Lokal | Benchmark lokal saat grafik dibuat. Latensi ONNX CPU berubah dari 142.12 ms menjadi 100.82 ms; mode approach 127.7 ms dan mode gate Plat-Only 119.0 ms. Hasil bergantung pada perangkat dan kondisi pengujian. |
| **Gambar 4.7** | [`07_pipeline_pengolahan_citra_tnkb.png`](07_pipeline_pengolahan_citra_tnkb.png) | 2792.0 KB | 4200×2040 px | Bab III / IV — Pipeline Pembacaan Plat | Contoh tahapan deteksi, crop, enhancement, OCR (easyocr), dan validasi NRKB pada citra dataset. Ini bukan rekaman uji lokasi. |
| **Gambar 4.8** | [`08_uji_vehicle_first_dan_gate_mode.png`](08_uji_vehicle_first_dan_gate_mode.png) | 4731.8 KB | 4200×1470 px | Bab IV — Skenario Pengolahan Citra | Contoh Vehicle-First, fast-exit non-kendaraan, dan mode deteksi plat-saja pada citra dataset. Istilah gate merujuk pada jalur pipeline perangkat lunak; gambar ini tidak menunjukkan aktuasi palang atau kamera lapangan. |

## 2. Screenshot Antarmuka

Screenshot seluruh rute utama dan variasi UI yang diperbarui dikelola terpisah pada [galeri UI KP](ui/DAFTAR_SCREENSHOT_UI_KP.md). Galeri tersebut menggunakan data demonstrasi lokal dan membedakannya dari bukti uji lapangan.
