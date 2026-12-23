Kedua file notebook Jupyter (`.ipynb`) tersebut merupakan *pipeline* pelatihan dan evaluasi model deteksi objek untuk sistem **Smart Gate** menggunakan **dataset v8 (multi-class, Vehicle-First)** yang dirancang berjalan di **Google Colab GPU T4**. Keduanya memiliki arsitektur alur yang identik, tetapi melatih dua varian model *student* yang berbeda untuk perbandingan adil (*apple-to-apple*): **`yolov8n.pt`** dan **`yolo11n.pt`**.

Berikut adalah penjelasan menyeluruh mengenai konsep, alur teknis, cara kerja, dan hasil dari kedua notebook tersebut.

---

### 1. Konsep Utama: *Vehicle-First Multi-Class* (6 Kelas)

Berbeda dari pendekatan lama (v7) yang hanya mendeteksi 1 kelas (`number-plate`), versi v8 mendeteksi **6 kelas** secara bersamaan:
`0: number-plate`, `1: car`, `2: motorcycle`, `3: bus`, `4: truck`, dan `5: person`.

Tujuannya adalah menerapkan ***Vehicle-First Containment Gate***: sistem hanya akan meneruskan potongan gambar plat nomor ke tahap OCR jika plat tersebut benar-benar berada di dalam kotak deteksi (*bounding box*) kendaraan (`car`, `motorcycle`, `bus`, `truck`). Jika yang terlihat hanya `person` (manusia membawa plat) atau objek latar (pohon/dinding), sistem akan melakukan **fast-exit (0 panggilan OCR)** untuk mencegah *false positive* dan menghemat komputasi CPU.

---

### 2. Alur Kerja (Pipeline) dari Awal hingga Akhir

1. **Mounting Google Drive & Ekstraksi Dataset Deterministik**
* Notebook memprioritaskan pembacaan `smartgate-dataset-v8-audited.zip` dari Google Drive (jika tidak ada, memakai `smartgate-dataset-merged.zip`, atau *fallback* via `gdown`).
* Dataset diekstrak ke folder tetap (`/content/smartgate-sources/dataset-active`) dengan verifikasi metadata (ukuran & *mtime*). Tujuannya agar *path* konfigurasi di dalam *checkpoint* tetap konsisten saat fitur `RESUME_TRAINING` digunakan.




2. **Validasi Struktur & Format Label**
* Memastikan struktur v8 terdiri dari 8 subfolder di `categorized/` (`mobil`, `motor`, `truk`, `bus`, `campuran`, `plat_nomor`, `manusia`, `pohon_dinding`) serta folder `test/` (*hold-out* 10% terpisah).
* Memvalidasi setiap file `.txt` anotasi memiliki 5 kolom (`class_id cx cy w h`), ID kelas `0..5`, dan koordinat ternormalisasi `0.0..1.0`.
* Total awal yang tervalidasi adalah **3.268 gambar**.




3. **Teacher Audit & Auto-Labeling (`yolo11l.pt`)**
* Notebook `YOLO11n` menjalankan tahap ini lebih dulu memakai model besar **`yolo11l.pt`** di GPU T4 selama **102,5 detik**.


* *Teacher* mengaudit folder `mobil`/`motor`/`campuran`, memindahkan gambar multi-kendaraan ke `kendaraan/campuran/` (total 867 gambar), mengisolasi foto plat *close-up* (`bw >= 0.45` atau area `>= 0.12`) agar tidak diberi label kendaraan palsu, serta mengisi label *hard-negative* pada `manusia` dan label kosong pada `pohon_dinding`.


* Pada folder *hold-out* `test/`, 327/328 label diperbarui dengan *close-up plate guard* pada 94 gambar.


* Hasil audit (6.543 file, 446,73 MB) dikemas ke `smartgate-dataset-v8-audited.zip` dan disimpan ke Drive. Saat notebook `YOLOv8n` dijalankan, tahap ini otomatis dilewati (`RUN_TEACHER_AUDIT=False`) sehingga kedua model memakai **label dan jumlah anotasi yang 100% identik (21.462 kotak anotasi)**.




4. **5-Fold Stratified Group Cross-Validation (`dHash` 64-bit)**
* Mencegah *data leakage* (gambar duplikat/serupa bocor antara `train` dan `val`) dengan mengelompokkan gambar menggunakan **SHA-256** (duplikat persis) dan **dHash 64-bit** (*Hamming distance* `<= 4`).
* Ditemukan **2.937 grup visual unik** dari 2.940 gambar *pool*.


* Stratifikasi dilakukan berdasarkan domain asal (`orig`, `rf`, `kg`, `mg`, `bg`, `web`), skala kotak, rasio aspek plat, dan profil kombinasi 6 kelas. Tiap *fold* berisi `2.352 train` dan `588 val`.




5. **Training Student (`ANTI_DEGRADATION_HYPS`) & Checkpoint Berkala**
* Melatih `yolov8n.pt` atau `yolo11n.pt` pada `Fold 0` selama **70 epoch**, `imgsz=640`, `batch=16`, `optimizer=AdamW` (otomatis), `cache='disk'`, `seed=42`, dan `patience=15`.


* **Hiperparameter Anti-Degradasi:** `fliplr=0.0` dan `flipud=0.0` (kritis agar karakter plat nomor tidak terbalik seperti cermin), `cos_lr=True` (*cosine learning rate decay*), `close_mosaic=15` (mematikan augmentasi *mosaic* pada 15 epoch terakhir untuk kalibrasi batas kotak), serta augmentasi geometris/warna moderat (`degrees=10.0`, `scale=0.45`, `hsv_s=0.65`, `hsv_v=0.55`, `erasing=0.25`).


* *Callback* menyinkronkan `last.pt`, `best.pt`, dan `results.csv` ke Google Drive setiap **10 epoch** agar aman dari pemutusan sesi Colab.




6. **Evaluasi, Simulasi Gate, & EasyOCR**
* Evaluasi utama dilakukan **tanpa TTA** (*Test-Time Augmentation*) agar mencerminkan performa produksi CPU ONNX.


* Melakukan uji unit *Vehicle-First Containment Gate* pada 5 skenario (menggunakan ambang *overlap* `>= 0.65` atau titik tengah plat di dalam kotak kendaraan dengan margin `5%`).


* Mengukur `hard_negative_fast_exit_rate` **hanya pada citra unseen** (yang ada di `fold_0_val` dan tidak di `train`) untuk mencegah *data leakage*.


* Menjalankan *pipeline* pembacaan plat dengan **EasyOCR** pada plat yang lolos gate (deteksi warna plat HSV, *crop* area atas 70% untuk membuang tanggal masa berlaku, CLAHE, dan *regex scoring* kode wilayah Indonesia `VALID_PREFIXES`).




7. **Ekspor ONNX, Parity Check, & Benchmark CPU 1-Thread**
* Mengekspor `best.pt` ke **`best.onnx`** (`opset=18`, `simplify=True`, `dynamic=False`).


* **ONNX Parity Check:** membandingkan keluaran *decoder* ONNX (menggunakan *letterbox* dan *class-aware NMS* yang identik dengan kode produksi `app/detect_yolo.py`) melawan PyTorch pada 5 gambar `test/`.


* **Benchmark CPU 1-Thread:** mengukur latensi inferensi murni di CPU dengan `OMP_NUM_THREADS=1` dan `intra_op_num_threads=1` selama 50 *run* untuk mensimulasikan target perangkat produksi (`i5-8250U 12 GB RAM`).


* Semua artefak (`best.pt`, `best.onnx`, `evaluation_summary.json`, grafik metrik, `visual_samples/`) dikemas menjadi ZIP dan disalin ke Google Drive.





---

### 3. Perbandingan Hasil Kedua Notebook

| Aspek / Metrik | `YOLOv8n` (`smartgate-colab-v8-yolov8n`) | `YOLO11n` (`smartgate-colab-v8-yolo11n`) |
| --- | --- | --- |
| **Peran Teacher Audit** | Dilewati (memakai ZIP ter-audit) | Menjalankan audit `yolo11l.pt` (102,5 s) |
| **Jumlah Parameter & GFLOPs** | 3.133.922 params / 8,6 GFLOPs | 2.598.266 params / 6,4 GFLOPs |
| **Waktu Training (70 Epoch)** | 1,175 jam (~70,5 menit) | 1,144 jam (~68,6 menit) |
| **Validation `mAP@50` / `mAP@50-95`** | 0,7906 / 0,5717 | 0,7872 / 0,5731 |
| **Test `mAP@50` / `mAP@50-95` (non-TTA)** | 0,7490 / 0,5389 | 0,7753 / 0,5640 |
| **Test `mAP@50` — `number-plate`** | 0,9312 | 0,9354 |
| **Test `mAP@50` — `car` / `motorcycle`** | 0,8861 / 0,8898 | 0,8909 / 0,8912 |
| **Test `mAP@50` — `bus` / `truck`** | 0,2312 / 0,7356 | 0,4112 / 0,7095 |
| **Test `mAP@50` — `person`** | 0,8199 | 0,8137 |
| **Unseen Hard-Neg Fast-Exit Rate** | 1,0 (2/2, 0 panggilan OCR) | 1,0 (2/2, 0 panggilan OCR) |
| **ONNX vs PyTorch Parity (`nc=6`)** | 5/5 (*exact match*) | 5/5 (*exact match*) |
| **EasyOCR Valid Format Rate** | 50,19% (132/263) | 51,17% (131/256) |
| **Ukuran Model ONNX** | 12,78 MB | 10,67 MB |
| **ONNX CPU 1-Thread Avg / P95** | 143,86 ms / 171,6 ms | 99,74 ms / 114,19 ms |
| **Artefak ZIP Output** | `smartgate-artifacts-Y8N.zip` (18,09 MB) | `smartgate-artifacts-Y11N.zip` (15,61 MB)

 |

---

### 4. Ringkasan Poin Penting untuk Presentasi / Penjelasan

* **Keunggulan `YOLO11n`:** Meskipun ukurannya lebih kecil (~17% lebih ringan di ONNX) dan jumlah parameternya lebih sedikit, **`YOLO11n` lebih unggul** secara keseluruhan pada data *test* (`mAP@50` 0,7753 vs 0,7490) dan **~30% lebih cepat** pada inferensi CPU 1-thread (99,74 ms vs 143,86 ms).


* **Kelemahan Data (Kelas `bus`):** Kedua model memiliki `mAP@50` rendah pada kelas `bus` (0,2312 pada Y8N dan 0,4112 pada Y11N) karena jumlah sampel yang sangat minim (hanya 16 gambar di kategori `bus` dan 8 *instance* di data `test/`).


* **Evaluasi Target:** Kedua notebook mencatat target `detector_target_mAP50` sebesar `0.98` belum tercapai secara rata-rata 6 kelas (`detector_target_met: False`), meskipun untuk kelas utama `number-plate` keduanya sudah mencapai **~93%**.