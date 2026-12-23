# Panduan Training Smart Gate System

Dokumen ini menjelaskan dataset, training detektor plat nomor, evaluasi OCR, dan
cara memasang model ke prototype Flask. Perintah pada contoh dijalankan dari
folder `prototype/`.

## 1. Komponen Dataset

> **Kebijakan foto: HANYA foto nyata.** Seluruh citra sintetis/render/demo sudah
> dihapus permanen berserta generatornya. Inventaris seluruh lokasi data,
> skema kategori Vehicle-First, hasil pembersihan, dan temuan kualitas data
> (termasuk 7 label OCR yang bertentangan) didokumentasikan di
> [DATASET_CATEGORIZATION.md](DATASET_CATEGORIZATION.md).

### Dataset lokal

| Folder | Format | Isi | Kegunaan |
| --- | --- | --- | --- |
| `plat-nomor/categorized/` | YOLO v8 (6 kelas) | 2.940 foto nyata terverifikasi dalam 8 kategori fisik (`kendaraan/{mobil,motor,truk,bus,campuran}`, `plat_nomor`, `non_kendaraan/{manusia,pohon_dinding}`) | Pool training/validasi 5-Fold CV (`train.txt` 2.646, `val.txt` 294) |
| `plat-nomor/test/` | YOLO v8 (6 kelas) | 328 foto nyata (10% stratified, anti-leakage `dHash`) | Hold-out test terpisah (tidak pernah masuk pool training) |
| `plat-nomor/folds/` | Manifest 5-Fold CV | `fold_{0..4}_{train,val}.txt` + `data_fold_{0..4}.yaml` (`nc: 6`) | 5-Fold Stratified Group Cross-Validation |
| `dataset_extra/ocr_reference/` | CSV + crop | 1.767 crop plat nyata dengan `label.csv` | Ground-truth teks evaluasi/pengembangan OCR (dilindungi penuh) |
| `dataset_extra/{plates,no_plates}` | Foto Wikimedia | 26 positif + 9 negatif (atribusi di `SOURCES.md`) | Sumber foto nyata tambahan |
| `dataset_merged/` | *(diarsipkan / dihapus)* | Sudah diserap ke `plat-nomor/categorized/` & dikirim ke Recycle Bin via `send2trash` | Artefak usang — tidak dipakai lagi |

> Untuk kompatibilitas mundur, `plat-nomor/data.yaml` masih mendefinisikan `nc: 1` (`['number-plate']`) untuk model legacy v7, sedangkan training utama **v8 Multi-Class** memakai `plat-nomor/data_v8_multiclass.yaml` (`nc: 6`). Stiker masih diproses oleh pipeline stiker/fallback dan belum menjadi kelas YOLO terpisah.

### Skema 6 Kelas v8 (Multi-Class — Vehicle-First)

Untuk model **v8 Multi-Class**, dataset memakai `plat-nomor/data_v8_multiclass.yaml`:

```yaml
nc: 6
names: ['number-plate', 'car', 'motorcycle', 'bus', 'truck', 'person']
```

| `class_id` | Nama | Asal label |
| :--- | :--- | :--- |
| `0` | `number-plate` | anotasi manual (dipertahankan apa adanya) |
| `1` | `car` | auto-label COCO (`2`) |
| `2` | `motorcycle` | auto-label COCO (`3`) |
| `3` | `bus` | auto-label COCO (`5`) |
| `4` | `truck` | auto-label COCO (`7`) |
| `5` | `person` | auto-label COCO (`0`) |

Urutan kelas **wajib** persis seperti di atas — juga di `app/config.py::MULTI_CLASS_NAMES`
dan `tools/autolabel_multiclass.py::SGS_CLASS_NAMES`. Model v8 mendukung
*Vehicle-First Containment Gate*; model v7 (1 kelas `number-plate`) tetap
didukung tanpa perubahan.

### Semi-Auto-Labeling 6 Kelas: `tools/autolabel_multiclass.py`

Skrip ini **mempertahankan seluruh label asli `0 number-plate`** lalu menambahkan
kelas `1..5` dari model pretrained COCO (`yolo11n.pt` / `yolov8n.pt`) dengan
pemetaan `2→1`, `3→2`, `5→3`, `7→4`, `0→5`. Kelas COCO lain (pohon, dinding,
monitor, dst.) **tidak** dipetakan — objek tersebut menjadi *background*.

```powershell
# 1) Label normal pada split train / valid / test
.venv\Scripts\python.exe "Tugas Citra Digital\prototype\tools\autolabel_multiclass.py" `
    --images "Tugas Citra Digital\prototype\plat-nomor\train\images" `
    --labels "Tugas Citra Digital\prototype\plat-nomor\train\labels" `
    --model yolo11n.pt --conf 0.25 --imgsz 640

# 2) Simulasi dulu tanpa menyentuh file + ringkasan statistik per kelas
.venv\Scripts\python.exe "...tools\autolabel_multiclass.py" --images ... --labels ... --dry-run

# 3) Hard-negative: manusia membawa plat (HANYA kelas 5, tanpa kendaraan & tanpa plat)
.venv\Scripts\python.exe "...tools\autolabel_multiclass.py" --images "...plat-nomor\distractors\person_with_plate" `
    --labels "...plat-nomor\distractors\person_with_plate\labels" --hard-negative person_with_plate

# 4) Hard-negative: pohon / dinding -> .txt KOSONG sebagai background negatif
.venv\Scripts\python.exe "...tools\autolabel_multiclass.py" --images "...plat-nomor\distractors\trees_walls" `
    --labels "...plat-nomor\distractors\trees_walls\labels" --hard-negative trees_walls
```

### Strategi Hard-Negative / Distraktor

*Vehicle-First Containment Gate* hanya kuat bila model **tidak pernah** melihat
plat tanpa kotak kendaraan sebagai contoh positif. Karena itu dua folder
distraktor wajib disertakan sebagai **latar negatif**:

| Folder | Profil `--hard-negative` | Label yang ditulis | Tujuan |
| :--- | :--- | :--- | :--- |
| `distractors/person_with_plate/` | `person_with_plate` | hanya `5 person` | manusia memegang plat **tanpa** kendaraan → gate harus *fast-exit* |
| `distractors/trees_walls/` | `trees_walls` | `.txt` **kosong** | pohon/dinding/tembok → *background negative* murni |
| `distractors/plate_only/` | *(dikategorisasi)* | `0 number-plate` | crop close-up plat tanpa bodi kendaraan → untuk melatih kelas plat |

> Pada profil `person_with_plate`, label `0 number-plate` yang mungkin sudah ada
> **sengaja dibuang** (`--drop-plate-labels` juga tersedia untuk mode normal).
> Ini adalah semantik hard-negative, bukan kehilangan data.
>
> Jumlah foto nyata per kategori dan cara memindahkannya ke folder-folder di
> atas tercatat di [DATASET_CATEGORIZATION.md](DATASET_CATEGORIZATION.md).

### Stratifikasi 6 Kelas + Background (`tools/prepare_kfold.py`)

```powershell
.venv\Scripts\python.exe "Tugas Citra Digital\prototype\tools\prepare_kfold.py" `
    --data-root "Tugas Citra Digital\prototype\plat-nomor" --k 5 --multiclass
```

Flag `--multiclass` menambahkan **profil kelas** ke stratum
(`background`, `plate`, `plate+veh12+person`, `veh34`, `person`, dst.) dan
menulis YAML fold dengan `nc: 6`. Tanpa flag tersebut, perilaku k-fold v7
(1 kelas `number-plate`) tetap identik dengan sebelumnya.

### Protokol Training Colab GPU T4 v8 (Hardened)

Kedua notebook training lokal (`plat-nomor/a_YOLOv11n.ipynb` dan `plat-nomor/a_YOLOv8n.ipynb`,
tetap lokal di `.gitignore`) menerapkan protokol training terstandar untuk GPU T4:

1. **Persistensi Dataset Ter-Audit (`smartgate-dataset-v8-audited.zip`):**
   - Sel 1 memprioritaskan mount Google Drive langsung (`/content/drive/MyDrive/SmartGateSystem/smartgate-dataset-v8-audited.zip`, dikontrol `USE_AUDITED_ZIP_IF_AVAILABLE = True`) sebelum `smartgate-dataset-merged.zip`, dengan fallback `gdown` berperingatan tegas bila File ID masih default lama.
   - Saat notebook pertama (mis. `YOLOv11n`) menyelesaikan *Teacher Audit* `yolo11l.pt`, hasilnya (`categorized/`, `test/`, `data_v8_multiclass.yaml`, `data.yaml`, `teacher_audit_report.json`) otomatis dikemas ke `smartgate-dataset-v8-audited.zip` dan disalin ke Google Drive.
   - Notebook kedua (`YOLOv8n`) otomatis memuat `smartgate-dataset-v8-audited.zip` dengan `RUN_TEACHER_AUDIT = False`, sehingga kedua model dilatih pada **dataset, label 6 kelas, dan 5-Fold split yang 100% identik**.
2. **Checkpoint Berkala ke Drive & Opsi Resume (`RESUME_TRAINING`):**
   - Callback `on_fit_epoch_end` menyalin `last.pt`, `best.pt`, dan `results.csv` ke `/content/drive/MyDrive/SmartGateSystem/checkpoints/<EXPERIMENT_NAME>/` setiap `CHECKPOINT_EVERY_N_EPOCHS = 10` epoch (dan pada epoch terakhir) secara non-blocking.
   - Bila sesi Colab terputus, cukup set `RESUME_TRAINING = True` untuk melanjutkan training langsung dari `last.pt` di Drive (`resume=True`).
3. **Evaluasi *Unseen* `hard_negative_fast_exit_rate` (Anti-Data Leakage):**
   - Evaluasi *fast-exit* hard-negative hanya memakai citra **unseen** dari `test/hard_negatives/` (jika ada) dan/atau citra `non_kendaraan/{manusia,pohon_dinding}` yang hanya berada di `fold_{FOLD_INDEX}_val.txt` (tidak pernah masuk `fold_{FOLD_INDEX}_train.txt`), dicatat sebagai `unseen_hard_negative_source`, `unseen_hard_negative_count`, `unseen_fast_exit_count`, dan `hard_negative_fast_exit_rate` (0 panggilan OCR) di `evaluation_summary.json`.
4. **ONNX vs PyTorch Parity Check (`nc=6`):**
   - Tepat setelah ekspor `best.onnx` (`imgsz=640`, `simplify=True`, `dynamic=False`, `opset=18`), notebook memverifikasi `assert nc_onnx == 6` (`(1, 10, anchors)`) dan menjalankan decoder identik dengan `app/detect_yolo.py` (letterbox, `conf >= 0.35`, argmax `0..5`, NMS `iou=0.45`) pada minimal 5 gambar nyata `test/images/`, membandingkan jumlah deteksi `vehicles` & `plates` terhadap `best.pt`, lalu mencatatnya ke `onnx_parity_check`.
5. **Bukti Visual Overlay (`visual_samples/`):**
   - Menyimpan 8–10 gambar bukti visual ke `visual_samples/` (6–8 citra `test/` dengan kotak kendaraan cyan `#00e5ff` + kotak plat hijau `#22e06a` + hasil baca NRKB Perpol 7/2021, serta 2 citra *unseen hard-negative* bertanda `FAST-EXIT (0 OCR)`) dan mengemasnya ke dalam `smartgate-artifacts-Y11N.zip` / `smartgate-artifacts-Y8N.zip` di Google Drive.

### Mengonversi dan menggabungkan data

Konversi COCO ke YOLO:

```powershell
python tools/convert_coco_to_yolo.py
```

Dataset hasil konversi berada di `datasets/detection/yolo_format/`. Saat
menggabungkan dataset, pastikan nama file tidak bentrok, setiap gambar memiliki
label dengan nama yang sama, dan split validasi/test tidak bocor ke train.

### Data dari internet

`tools/fetch_samples.py` mengambil contoh dari Wikimedia Commons, menyimpan
atribusi, dan memisahkan data positif (plat Indonesia) dari data negatif
(bukan plat). Jalankan dengan:

```powershell
python tools/fetch_samples.py
```

Periksa hasil manual sebelum dipakai training. Data web dapat memiliki lisensi,
resolusi, framing, atau label yang tidak sesuai. Daftar sumber dan lisensi wajib
dipertahankan di [`dataset_extra/SOURCES.md`](dataset_extra/SOURCES.md).
Jangan menggunakan gambar berhak cipta tanpa izin atau menghapus atribusinya.

## 2. Anotasi dan Augmentasi

Anotasi menggunakan format YOLO detection:

```text
class_id center_x center_y width height
```

Semua koordinat dinormalisasi ke 0--1. Kotak mencakup seluruh bidang plat,
bukan hanya beberapa karakter. Data dengan plat sangat terpotong, tertutup,
atau tidak dapat diverifikasi diberi label `bad`/dikeluarkan dari validasi,
bukan dipaksa menjadi label positif.

Augmentasi yang relevan:

- perubahan brightness/contrast dan HSV untuk siang, malam, dan lampu gate;
- blur ringan dan noise untuk simulasi CCTV;
- rotasi/perspektif kecil untuk kamera miring;
- crop dan resize yang mempertahankan karakter plat;
- pantulan/silau hanya sebagai variasi tambahan, bukan pengganti foto nyata.

Hindari flip vertikal, **flip horizontal (`fliplr=0.0` wajib karena urutan huruf plat tidak boleh terbalik cermin)**, distorsi ekstrem, atau augmentasi yang membuat bentuk plat tidak realistis. Pisahkan kendaraan yang sama antar split agar metrik tidak terlihat tinggi karena kebocoran frame.

### 2.1 Mitigasi Degradasi Model: Generalization & $K$-Fold Cross-Validation

Audit pada kurva pelatihan (`results.csv` run V6) menunjukkan dua penyebab utama terjadinya **degradasi model** (*model degradation*):
1. **Ketimpangan Split & Single-Domain Validation**: Penggabungan dataset saat ini menaruh 3.982 gambar multi-domain (`plat-nomor`, `rf_`, `kg_`, `mg_`, `bg_`) ke `train`, sementara `valid` (84 gambar) dan `test` (84 gambar) hanya berasal dari 1 sumber awal dan memiliki **0 gambar background negatif**. Akibatnya, pemilihan `best.pt` memiliki variansi tinggi dan bias ke satu domain kamera.
2. **Overfitting Paruh Akhir Epoch**: Pada model berkapasitas besar (mis. YOLOv8x), `val/box_loss` mencapai titik terbaik di sekitar Epoch 30 (`1.3188`), lalu mengalami degradasi (naik kembali ke `1.3945–1.4252`) pada Epoch 31–50 meskipun `train/box_loss` terus turun, terutama setelah `close_mosaic` mematikan augmentasi Mosaic.

Untuk mengatasinya, terapkan **Stratified Group $K$-Fold Cross-Validation ($K=5$)** dan **Regularisasi Generalisasi**:

#### A. Protokol 5-Fold Stratified Group Cross-Validation
1. **Anti-Leakage Berbasis Perceptual Hash (`dHash` 64-bit)**:
   Selain dedup `SHA-256` (byte identik), hitung `dHash` (ubah gambar ke grayscale `9×8`, bandingkan `img[:, 1:] > img[:, :-1]`) untuk mengelompokkan frame CCTV berurutan dari kendaraan yang sama ke dalam satu `group_id`. Semua gambar dengan `group_id` yang sama wajib berada di fold yang sama (*GroupKFold*).
2. **Stratifikasi Lintas Sumber & Skala Bbox**:
   Bagi gabungan pool data (~4.150 gambar) menjadi $K=5$ fold (~3.320 `train` dan ~830 `val` per fold) dengan menjaga proporsi:
   - Sumber domain (`orig`, `rf_`, `kg_`, `mg_`, `bg_`);
   - Ukuran relatif bbox plat (`small` < 1,5% luas frame, `medium`, `large`) dan rasio aspek (`1-baris` vs `2-baris`).
3. **Manifest Fold Tanpa Duplikasi File**:
   Tulis daftar path gambar ke `fold_0_train.txt`, `fold_0_val.txt`, ..., `fold_4_val.txt` dan buat `data_fold_k.yaml` yang menunjuk langsung ke file `.txt` tersebut (Ultralytics YOLO mendukung file `.txt` berisi daftar path gambar sebagai nilai `train:` dan `val:` di `data.yaml`).
4. **Evaluasi & Pemanfaatan Hasil $K$-Fold**:
   - Laporkan rata-rata dan simpangan baku lintas 5 fold: $\text{mAP50}_{\text{CV}} = \mu \pm \sigma$.
   - Gunakan prediksi *Out-of-Fold (OOF)* pada seluruh dataset untuk mendeteksi *label noise* (anotasi bbox yang meleset atau terlewat) lalu bersihkan sebelum melatih model produksi final.

#### B. Parameter Generalisasi Anti-Degradasi (Rekomendasi Training)
Saat melatih di `train_yolo.py` maupun notebook Colab/Kaggle, gunakan konfigurasi regularisasi berikut agar model tidak mengalami degradasi saat dipasang pada kamera gate nyata:

```python
model.train(
    data=str(RUNTIME_YAML),
    epochs=70,
    imgsz=640,
    batch=16,
    patience=15,
    cos_lr=True,          # Cosine annealing LR schedule
    lrf=0.01,
    warmup_epochs=3.0,
    weight_decay=0.001,   # Regularisasi L2 lebih kuat untuk menahan degradasi val/box_loss
    dropout=0.10,         # Regularisasi head deteksi
    box=7.5,
    cls=0.7,              # Bobot klasifikasi lebih tinggi untuk menekan FP background
    # --- Augmentasi Geometrik Spesifik Kamera Gate ---
    degrees=10.0,         # Rotasi kamera miring
    translate=0.10,
    scale=0.45,           # Variasi jarak kendaraan (CCTV 1 jauh vs CCTV 2 dekat)
    shear=2.5,            # Kemiringan sudut pandang samping
    perspective=0.0006,   # Distorsi perspektif 3D papan plat
    fliplr=0.0,           # WAJIB 0.0: jangan balik urutan karakter kiri-kanan!
    flipud=0.0,
    # --- Augmentasi Komposisi & Ketahanan Oklusi/Silau ---
    mosaic=0.8,
    mixup=0.05,
    copy_paste=0.10,
    erasing=0.25,         # Random erasing: paksa deteksi walau sebagian plat tertutup silau/kotoran
    close_mosaic=15,      # Matikan mosaic 15 epoch terakhir secara halus
    # --- Augmentasi Fotometrik (Siang / Malam / Plat Hitam / Monitor) ---
    hsv_h=0.015,
    hsv_s=0.65,
    hsv_v=0.55,
)
```

Selain itu, pastikan minimal **5–10% gambar di split `train` dan `val`** adalah *hard-negative background* (gambar tanpa plat: gril mobil, bumper, layar/subtitle, marka jalan) dan pilih checkpoint terbaik yang memaksimalkan kombinasi **`val mAP50` + `End-to-End Valid Format OCR Rate`**.

## 3. Training YOLO

### GPU/Colab

```powershell
pip install ultralytics
python train_yolo.py --data plat-nomor/data.yaml --epochs 50 `
  --imgsz 640 --batch 16 --device 0 --name smartgate-gpu
```

### CPU lokal

```powershell
python train_yolo.py --data plat-nomor/data.yaml --epochs 15 `
  --imgsz 416 --batch 8 --device cpu --patience 5 --name smartgate
```

CPU pada laptop i5-8250U berjalan sangat lambat. Untuk training panjang,
gunakan GPU. `best.pt` dipilih berdasarkan metrik validasi, bukan sekadar epoch
terakhir.

### Kaggle

Dataset gabungan sudah tersedia di [`plat-nomor/`](plat-nomor/) (train 3.982 /
valid 84 / test 84, dibangun dari semua sumber dengan anti-leakage SHA-256 oleh
[`tools/merge_datasets.py`](tools/merge_datasets.py)). Untuk Kaggle, unggah
**`smartgate-dataset-merged.zip`** (di root repo, 677 MB, siap pakai) sebagai
satu **Kaggle Dataset** lalu Add Data ke notebook — `a_kaggle.ipynb` otomatis
mendeteksinya dan melewati tahap merge.

Gunakan notebook [`plat-nomor/a_kaggle.ipynb`](plat-nomor/a_kaggle.ipynb)
(versi Kaggle dari `a.ipynb`, tanpa dependensi Colab):

1. Buat notebook baru di Kaggle, tempel isi `a_kaggle.ipynb`.
2. Panel kanan **Settings > Accelerator > GPU T4** (atau GPU T4 x2), **Internet ON**
   (bila pip gagal dengan `Temporary failure in name resolution`, Internet masih
   OFF — aktifkan lalu jalankan ulang sel). Sel setup hanya memasang paket yang
   belum ada di image kernel, jadi aman dijalankan berulang.
3. Dataset sudah di-**Add Data > Datasets** ke notebook — dibaca dari
   `/kaggle/input/`, tidak butuh Internet.
4. **Save & Run All**. Training berhenti otomatis saat `TARGET_MAP50` (0,98)
   tercapai atau `patience=15` tanpa perbaikan. Untuk perbandingan
   **YOLOv8n vs YOLOv11n**, ganti `BASE_MODEL` di sel training
   (`'yolov8n.pt'` / `'yolo11n.pt'`) lalu jalankan dua kali — nama run otomatis
   `smartgate-kaggle-v6-yolov8n` / `-yolo11n`, bandingkan kedua
   `evaluation_summary.json`.
5. Klik **Save Version (Commit)** — setelah selesai, unduh
   `smartgate-artifacts.zip` dari tab **Output**, lalu salin `best.pt` ke
   `runs/detect/smartgate-kaggle-v6/weights/` dan set `SGS_YOLO_WEIGHTS`.

Pelatihan berhenti otomatis lewat dua mekanisme: `patience` (berhenti bila
mAP50 tidak membaik) dan `--target-map50` (default `0.98`, nonaktifkan dengan
`0`) yang menghentikan training segera setelah target mAP50 tercapai —
mencegah overfitting sekaligus menghemat waktu komputasi. Notebook
`plat-nomor/a.ipynb` memakai mekanisme yang sama (`TARGET_MAP50 = 0.98`,
callback `on_fit_epoch_end`).

### Hasil yang sudah tercatat

> Run training terbaru (**v8 Multi-Class 6 kelas, 70 epoch**) bernama `smartgate-colab-v8-yolo11n`
> (**default runtime prototipe**) dan `smartgate-colab-v8-yolov8n`. Salin `best.onnx`, `best.pt`, serta metadata evaluasi
> ke `runs/detect/smartgate-colab-v8-<varian>/` memakai `python tools/fetch_weights.py --force` — model aktif bisa
> dipilih langsung dari halaman **/training** (bagian "Pilih Model Deteksi Aktif"), tersimpan di
> `system_settings` (`yolo_variant`, default `yolo11n`).

**Perbandingan 2 arsitektur detektor utama (v8 Multi-Class 6 Kelas — 70 Epoch, 5-Fold Stratified Group CV Fold 0, 2.646 train / 294 val / 328 test, T4, `seed=42`)**:

| Metrik Evaluasi | YOLOv8n (`smartgate-colab-v8-yolov8n`) | YOLOv11n (`smartgate-colab-v8-yolo11n`) | Selisih / Keterangan |
| :--- | ---: | ---: | :--- |
| Kelas & Mode Gate | 6 kelas (`nc=6`, Vehicle-First) | **6 kelas (`nc=6`, Vehicle-First)** | Single-Pass ONNX (`0..5`, Perpol 7/2021) |
| Ukuran Bobot (`best.pt` / `best.onnx`) | 6,50 MB / 12,78 MB | **5,50 MB / 10,67 MB** | **Y11n 16,5% lebih kecil (ONNX)** |
| Validation mAP@50 (6 kelas) | **79,06%** (`mAP@50-95`: 57,17%) | 78,72% (`mAP@50-95`: **57,31%**) | Val `number-plate`: **Y11n 92,86%** vs Y8n 92,30% |
| **Test Hold-out mAP@50 (6 kelas, 328 citra)** | 74,90% (`mAP@50-95`: 53,89%) | **77,53% (`mAP@50-95`: 56,40%)** | **Y11n +2,63 pp lebih tinggi** |
| **Test `number-plate` mAP@50** | 93,12% (`mAP@50-95`: 63,03%) | **93,54% (`mAP@50-95`: 63,90%)** | **Y11n +0,42 pp lebih tinggi** |
| Test Per Kelas (`car` / `motorcycle` / `person` / `truck` / `bus`) | 88,61% / 88,98% / 81,99% / 73,56% / 23,12% | **89,09% / 89,12% / 81,37% / 70,95% / 41,12%** | 5 kelas utama tanpa `bus`: **84,81%**; 4 kelas inti: **88,28%** |
| **ONNX CPU Avg Latency (1 thread, 50 runs)** | 143,86 ms (~6,95 FPS) | **99,74 ms (~10,03 FPS)** | **Y11n 30,7% lebih cepat (-44,12 ms)** |
| **ONNX CPU P95 Latency (1 thread)** | 171,60 ms (median 153,02 ms) | **114,19 ms (median 97,58 ms)** | **Y11n 33,5% lebih cepat (-57,41 ms)** |
| Paritas PyTorch ↔ ONNX (`nc=6`, `[1, 10, 8400]`) | 5/5 exact match | **5/5 exact match** | Diverifikasi memakai decoder identik produksi |
| Vehicle-First Gate (Test Fast-Exit / Unseen Hard-Neg) | 120/328 (36,59%) / 2/2 (100%, 0 OCR) | **119/328 (36,28%) / 2/2 (100%, 0 OCR)** | 5/5 skenario unit Containment Gate PASS |
| OCR Valid Format Rate (EasyOCR Colab, pasca-gate) | 50,19% (132/263) | **51,17% (131/256)** | Hanya plat lolos Gate; produksi web memakai PaddleOCR |
| End-to-End Latency (EasyOCR Colab) | 54,29 ms (P95: 148,69 ms) | 56,07 ms (P95: 149,25 ms) | Cepat berkat Fast-Exit pada frame non-kendaraan |
| Status Target KPI (0.98) | `detector_target_met: false` | `detector_target_met: false` | `production_kpi_status: NOT_CLAIMED` |

*(Baseline historis v7 1-kelas `number-plate` pada 84 citra test: YOLOv11n v7 `Test mAP@50 96,47%`, `Val mAP@50 86,11%`, `10,17 MB` ONNX, `91,57 ms` avg; YOLOv8n v7 `Test mAP@50 93,69%`, `12,18 MB` ONNX, `113,14 ms` avg. Kompatibilitas mundur v7 `nc=1` tetap dijaga otomatis oleh loader.)*

Kesimpulan:
1. **YOLOv11n v8 Multi-Class unggul menyeluruh untuk produksi CPU-only** — lebih akurat di hold-out test (`Test mAP@50 77,53%` 6 kelas / `93,54%` `number-plate`, `bus` jauh lebih tinggi `41,12%` vs `23,12%`), **30,7% lebih cepat di ONNX CPU (`99,74 ms` avg / `114,19 ms` P95)**, dan **16,5% lebih kecil (`10,67 MB` ONNX)** dengan paritas PyTorch ↔ ONNX `5/5 exact match`.
2. **Benchmark OCR di Colab memakai EasyOCR**, sedangkan aplikasi web produksi memakai **PaddleOCR (`PP-OCRv6_medium_rec`) + parser Perpol No. 7 Tahun 2021** setelah *Vehicle-First Containment Gate*.
3. Keduanya dapat diuji dan ditukar langsung di aplikasi lewat **/training → Pilih Model Deteksi Aktif** (`runs/detect/smartgate-colab-v8-yolo11n/weights/best.onnx` dan `runs/detect/smartgate-colab-v8-yolov8n/weights/best.onnx`).

Artefak training terbaru (**v8 Multi-Class 6 Kelas Fold 0, 70 Epoch**):

```text
runs/detect/smartgate-colab-v8-yolo11n/   # YOLOv11n v8 — Default Produksi (sumber: smartgate-artifacts-Y11N/)
├── results.csv
├── evaluation_summary.json
├── teacher_audit_report.json
├── confusion_matrix.png
├── visual_samples/sample_vis_*.jpg
└── weights/best.pt, best.onnx
runs/detect/smartgate-colab-v8-yolov8n/   # YOLOv8n v8 — Pembanding (sumber: smartgate-artifacts-Y8N/)
├── results.csv
├── evaluation_summary.json
├── teacher_audit_report.json
├── confusion_matrix.png
├── visual_samples/sample_vis_*.jpg
└── weights/best.pt, best.onnx
```

Halaman [`/training`](http://localhost:5000/training) menampilkan status epoch,
loss, precision, recall, mAP 6 kelas & `number-plate`, status *Vehicle-First Gate*, plot yang tersedia, serta metrik evaluasi terbaru
dari `evaluation_summary.json` sesuai varian aktif (`yolo11n` / `yolov8n`).

## 4. Evaluasi

Validasi detektor & OCR pada dataset `plat-nomor` v8:

```powershell
yolo val model=runs/detect/smartgate-colab-v8-yolo11n/weights/best.pt `
  data=plat-nomor/data_v8_multiclass.yaml
python tools/eval_dataset.py --dataset plat-nomor --split test
```

Evaluasi tambahan pada dataset `Datasheet 2`:

```powershell
python tools/eval_real.py --part both --limit 200
```

Laporkan sedikitnya precision, recall, mAP50, mAP50-95, plate accuracy,
character error rate (CER), dan latency. Bedakan metrik deteksi dari metrik
OCR: mAP tidak berarti teks plat pasti terbaca benar.

## 5. Memakai Bobot di Prototype

```powershell
$env:SGS_YOLO_WEIGHTS = "D:\Project\Smart Gate System\Tugas Citra Digital\prototype\runs\detect\smartgate-colab-v8-yolo11n\weights\best.onnx"
python run.py
```

Jika `SGS_YOLO_WEIGHTS` tidak diisi, prototype memakai bobot varian aktif (default `yolo11n`, prioritas `best.onnx` dengan `SGS_USE_ONNX=1`) dari
`runs/detect/smartgate-colab-v8-<varian>/weights/best.onnx` atau langsung dari
folder `smartgate-artifacts-Y11N/best.onnx` dan `smartgate-artifacts-Y8N/best.onnx`
di root repositori (varian dipilih di **/training**, `yolo11n` atau `yolov8n`; fallback legacy `smartgate-colab-v7-*` tetap didukung bila artefak v8 belum tersedia).
Hasil YOLO v8 (`nc=6`) langsung melewati **Vehicle-First Containment Gate** (`app/pipeline.py::apply_containment_gate`), diikuti gerbang confidence, rasio plat, tekstur, dan jumlah
glyph; objek tanpa kendaraan langsung **Fast-Exit (`0` panggilan OCR)** dan kotak yang hanya menyerupai gril/emblem tidak diteruskan ke OCR.

Pada model **v8 Multi-Class (`nc=6`)**, satu kali inferensi ONNX mengembalikan kelas `0 number-plate`, `1 car`, `2 motorcycle`, `3 bus`, `4 truck`, dan `5 person` dengan **class-aware NMS** (offset koordinat `class_id * 7680` agar kotak `person` tidak menindih kotak `motorcycle`). Hanya kotak `class_id=0` yang berada di dalam kotak kendaraan (`car`/`motorcycle`/`bus`/`truck`) yang lolos ke OCR. Pada model legacy **v7 (`nc=1`)**, detektor otomatis melewati containment gate dan hanya menerima `class_id=0`. Kandidat plat juga wajib memiliki rasio lebar/tinggi 1,4--5,0
dan luas maksimal 20% frame. Rentang ini menjaga plat motor (sekitar 1,5--3,2)
tetap diterima, tetapi menolak box bodi motor atau box yang terlalu memanjang.
NMS YOLO tetap digunakan, lalu kandidat diurutkan berdasarkan confidence
sebelum jumlah kandidat dibatasi.

Pada webcam, detector secara default hanya memproses ROI bawah
`0.05,0.35,0.95,1.0` (x1,y1,x2,y2) untuk mengurangi false positive jaket/wajah.
ROI dapat dikalibrasi dengan `SGS_DETECTION_ROI`. Koreksi gamma `1.15` dan
CLAHE ringan diterapkan khusus pada input detector; gambar asli tetap dipakai
untuk snapshot dan crop OCR. Nilai gamma dapat diatur lewat
`SGS_DETECTION_GAMMA` (nilai lebih besar menggelapkan frame overexposed).

Periksa `http://localhost:5001/api/health`. Backend harus menunjukkan `yolo`
bila bobot berhasil dimuat. Jika bobot tidak tersedia, prototype memakai
deteksi klasik OpenCV sebagai fallback; fallback ini lebih rentan terhadap
silau, pantulan monitor, dan objek terang di background.

## 6. Pipeline OCR Setelah Deteksi

Deteksi plat hanya menghasilkan kandidat untuk pemrosesan OCR; prototipe tidak
mengendalikan aktuator atau membuka palang. Crop kandidat diproses melalui:

1. ROI dan pemilihan kendaraan terdekat;
2. `drop_swallowed` dan deduplikasi kandidat;
3. deglare, CLAHE, morphology, upscale, dan unsharp mask;
4. PaddleOCR recognizer-only (EasyOCR menjadi fallback bila PaddleOCR belum terpasang) dengan allowlist `A-Z0-9`;
5. padding crop 8% horizontal/12% vertikal, retry deglare, adaptive threshold, dan dua ukuran enhancement;
6. voting/cache hasil OCR dan validasi struktur NRKB.

Retry dibatasi dan model di-warm-up agar latency tidak membengkak. Test pipeline
terakhir mencakup normalisasi NRKB, ROI, pemilihan kendaraan, retry OCR, dan
fusi hasil.

Aturan TNKB & NRKB berdasarkan **Peraturan Kepolisian (Perpol) Nomor 7 Tahun 2021** tentang Registrasi dan Identifikasi Kendaraan Bermotor ditegakkan sebagai spesifikasi validasi dan koreksi karakter:

1. **Pola Struktur Pasti (`[Kode Wilayah] [Nomor Urut] [Seri Huruf]`)**:
   - Prefix kode wilayah **1 atau 2 huruf** (`[A]` atau `[AA]`) sesuai daerah Polda (`VALID_PREFIXES`);
   - Nomor urut registrasi **1--4 digit angka** (`[Angka]` s.d. `[Angka][Angka][Angka][Angka]`) dan digit pertamanya bukan `0`;
   - Suffix seri akhir **1--3 huruf** (`[A]`, `[AA]`, atau `[AAA]`) sesuai ketetapan daerah Polda masing-masing (mis. `[A] [9999] [AAA]`, `[A] [9999] [AA]`, `[A] [9999] [A]`, `[AA] [9999] [A]`, `[AA] [9999] [AA]`, `[AA] [9999] [AAA]`);
2. **Pemisahan Mutlak Alfabet dan Angka**:
   - **Tidak ada angka pada blok alfabet dan tidak ada alfabet pada blok angka**;
   - Konteks posisi blok membedakan karakter ambigu `B/8`, `6/G`, `1/I`, `O/0`, `I/1`, `L/1`, `S/5`, `T/7`, `A/4`, `D/0`, `Z/2`, `Q/O`;
   - Koreksi blok prefix dilakukan hanya bila prefix mentah mengandung digit atau belum termasuk kode wilayah sah di `VALID_PREFIXES` (mis. `005877US` → `DD5877US` untuk plat Makassar, tanpa merusak prefix sah seperti `L` atau `BL`);
3. **Alokasi Nomor Urut Kendaraan (Umum vs Polda Metro Jaya `B`)**:
   - **Wilayah Umum**: Mobil Pribadi `1--1999`, Sepeda Motor `2000--6999`, Mobil Bus `7000--7999`, Mobil Barang `8000--8999`, Kendaraan Khusus `9000--9999`;
   - **Wilayah Polda Metro Jaya (`B`)**: Mobil Pribadi `1--2999`, Sepeda Motor `3000--6999`, Mobil Bus `7000--7999`, Mobil Barang `8000--8999`, Kendaraan Khusus `9000--9999`;
4. **4 Digit Masa Berlaku di Bawah TNKB (`MMYY`)**:
   - 4 digit angka di baris bawah TNKB adalah masa berlaku: **2 digit awal bulan (`01--12`)** dan **2 digit belakang tahun (`YY`)**; wajib dipisahkan dan dibuang dari kandidat teks plat utama;
5. **Warna Dasar (Pasal 45 Perpol 7/2021) & Ukuran pada Gambar Bergerak**:
   - Mendukung warna dasar Putih-tulisan-Hitam (pribadi/badan hukum), Kuning-tulisan-Hitam (umum), Merah-tulisan-Putih (pemerintah), Hijau-tulisan-Hitam (FTZ), lis biru (kendaraan listrik), serta plat lama Hitam-tulisan-Putih (dua polaritas mask);
   - Karena gambar diambil dari kendaraan yang bergerak (distorsi sudut perspektif & jarak), ukuran dan rasio aspek plat dijadikan patokan toleran (*soft prior* `1,20--5,00`) yang disilangkan dengan alokasi nomor urut di atas.

Referensi regulasi: **Peraturan Kepolisian Negara Republik Indonesia Nomor 7 Tahun 2021** tentang Registrasi dan Identifikasi Kendaraan Bermotor.

## 7. Pantulan dan Kasus Sulit

`deglare` melakukan inpainting pada highlight yang jenuh lalu CLAHE. Nilai
`SGS_CLAHE_CLIP_LIMIT` dapat diturunkan untuk menekan moire layar. Ini
membantu pantulan lampu, tetapi tidak menjamin keberhasilan ketika kamera
merekam foto kendaraan dari layar monitor. Moire, perspektif layar, dan
fragmen karakter dapat membuat satu plat terpecah menjadi beberapa kontur.

Untuk deployment:

- kalibrasikan ROI per kamera;
- gunakan YOLO sebagai detector utama;
- ambil foto kendaraan langsung, bukan foto dari monitor;
- simpan frame gagal yang sudah dikonfirmasi satpam sebagai data evaluasi;
- jangan menurunkan ambang sampai sistem membuka kendaraan yang salah.

## 8. Checklist Sebelum Deployment

- [ ] Tidak ada duplikasi kendaraan antar train/valid/test.
- [ ] Semua gambar valid memiliki label yang benar.
- [ ] Data web memiliki atribusi dan sudah ditinjau manual.
- [ ] `best.pt` berasal dari run yang selesai dan tervalidasi.
- [ ] Precision/false accept diuji pada kendaraan yang tidak terdaftar.
- [ ] ROI dan ukuran minimum dikalibrasi untuk kamera gate.
- [ ] Gagal OCR menghasilkan alert satpam, bukan auto-open.
- [ ] Snapshot dan keputusan tersimpan di audit log.

## 9. Referensi (Terdaftar di Mendeley / Crossref / Scopus — 5 Tahun Terakhir: 2021–2026)

- Ramadhani, A. D., dkk. (2026). *Analisis Akurasi Pembacaan Karakter Plat Nomor Kendaraan Indonesia Menggunakan YOLOv8 dan EasyOCR*. Jurnal Teknika, Vol. 18, No. 2, 147–154. DOI: [10.30736/jt.v18i2.1604](https://doi.org/10.30736/jt.v18i2.1604).
- Sutikno, Sugiharto, A., dan Kusumaningrum, R. (2025). *Enhanced Automatic License Plate Detection and Recognition using CLAHE and YOLOv11 for Seat Belt Compliance Detection*. Engineering, Technology & Applied Science Research (ETASR), Vol. 15, No. 1, 20271–20278. DOI: [10.48084/etasr.9629](https://doi.org/10.48084/etasr.9629).
- Syihabuddin, E. R., Angela, W., Naufal, M., dan Pramunendar, R. A. (2025). *Pengenalan Plat Nomor Kendaraan dengan YOLOv8 dan PaddleOCR*. Journal of Computer Science and Technology (JCS-TECH), Vol. 5, No. 2, 66–72. DOI: [10.54840/jcstech.v5i2.374](https://doi.org/10.54840/jcstech.v5i2.374).
- Subekti, I., Hariyono, R. C. S., dan Sorikhi. (2025). *Pengenalan Plat Nomor Kendaraan Menggunakan Algoritma CNN Berbasis Tensorflow*. Remik Vol. 9 No. 3. DOI [10.33395/remik.v9i3.15169](https://doi.org/10.33395/remik.v9i3.15169). [PDF](artc/15169-Article%20Text-24310-1-10-20250811.pdf)
- Salsabila, N., dan Sriani. (2024). *Enhancing Automated Vehicle License Plate Recognition with YOLOv8 and EasyOCR*. Journal of Information Systems and Informatics (Journal ISI), Vol. 6, No. 3, 1577–1597. DOI: [10.51519/journalisi.v6i3.848](https://doi.org/10.51519/journalisi.v6i3.848).
- Haidar, M. A., dan Arifin, F. (2024). *Evaluation of YOLOv8 Algorithm for Vehicle License Plate Detection System in UNY Integrated Parking Lot*. ELINVO, Vol. 9, No. 2, 220–229. DOI: [10.21831/elinvo.v9i2.70032](https://doi.org/10.21831/elinvo.v9i2.70032).
- Chandrawan, M. A., dkk. (2024). *Design and Build an Automatic AI-IoT Parking Barrier Management System Using YOLO & OCR*. JTRISTE, Vol. 10, No. 1, 41–49. DOI: [10.55645/jtriste.v10i1.389](https://doi.org/10.55645/jtriste.v10i1.389).
- Iriawan, A. D., dan Sunyoto, A. (2023). *Automatic License Plate Recognition System in Indonesia Using YOLOv8 and EasyOCR Algorithm*. 2023 6th International Conference on Information and Communications Technology (ICOIACT), IEEE, 384–388. DOI: [10.1109/ICOIACT59844.2023.10455908](https://doi.org/10.1109/ICOIACT59844.2023.10455908).
- Peraturan Kepolisian Negara Republik Indonesia Nomor 7 Tahun 2021 tentang Registrasi dan Identifikasi Kendaraan Bermotor.

---

## 10. Lampiran: Atribusi Lisensi Sumber Data Unduhan

### A. Gambar Wikimedia Commons
- `File:License plate from Indonesia.jpg` — CC BY-SA 3.0 — brew (Indonesian Wikipedia) — https://commons.wikimedia.org/wiki/File:License_plate_from_Indonesia.jpg
- `File:A Vehicle registration plate from Yogyakarta Special District.png` — CC BY-SA 3.0 — Crisco 1492 — https://commons.wikimedia.org/wiki/File:A_Vehicle_registration_plate_from_Yogyakarta_Special_District.png
- `File:INDONESIA 1979 license plate - Flickr - woody1778a.jpg` — CC BY-SA 2.0 — Jerry "Woody" — https://commons.wikimedia.org/wiki/File:INDONESIA_1979_license_plate_-_Flickr_-_woody1778a.jpg
- `File:Indonesian registration plate for Jakarta, Depok, Tangerang and Bekasi.jpg` — GFDL — Iwansw — https://commons.wikimedia.org/wiki/File:Indonesian_registration_plate_for_Jakarta,_Depok,_Tangerang_and_Bekasi.jpg
- `File:Plat D.jpg` — CC BY-SA 4.0 — Nd8792 — https://commons.wikimedia.org/wiki/File:Plat_D.jpg
- `File:Indonesian personalized number plate with FE-Schrift.jpg` — CC BY-SA 4.0 — AdityaPrasetyo — https://commons.wikimedia.org/wiki/File:Indonesian_personalized_number_plate_with_FE-Schrift.jpg
- `File:2019 indonesian plate.png` — CC0 — Thegunkid — https://commons.wikimedia.org/wiki/File:2019_indonesian_plate.png
- `File:Indonesian diplomatic registration plate.png` — CC0 — IseDaByThatEditsTheBoat — https://commons.wikimedia.org/wiki/File:Indonesian_diplomatic_registration_plate.png
- `File:2008 indonesian plate yellow.png` — CC BY-SA 4.0 — Althaf aristo — https://commons.wikimedia.org/wiki/File:2008_indonesian_plate_yellow.png
- `File:Plat Nomor Kab.Sidoarjo.jpg` — CC BY-SA 4.0 — Erikodiony — https://commons.wikimedia.org/wiki/File:Plat_Nomor_Kab.Sidoarjo.jpg
- `File:East Timor vehicle license plate under Indonesian Occupation.png` — CC0 — Bennyesp23 — https://commons.wikimedia.org/wiki/File:East_Timor_vehicle_license_plate_under_Indonesian_Occupation.png
- `File:Contoh Plat nomor Karesidenan Surakarta.jpg` — CC BY-SA 4.0 — Hendy Sannidhya — https://commons.wikimedia.org/wiki/File:Contoh_Plat_nomor_Karesidenan_Surakarta.jpg
- `File:Plat Nomor BG.jpg` — CC BY-SA 4.0 — Hendy Sannidhya — https://commons.wikimedia.org/wiki/File:Plat_Nomor_BG.jpg
- `File:Nieuwe Kadijk Breda DSCF5276.jpg` — CC BY 4.0 — G.Lanting — https://commons.wikimedia.org/wiki/File:Nieuwe_Kadijk_Breda_DSCF5276.jpg

### B. Sumber Dataset Publik Tambahan
- **ALPR Indonesia Character Crops**: `img88/ALPR_IndonesiaPlateNumber_ComputerVision` (360 crop karakter A–Z/0–9, lisensi MIT) — https://github.com/img88/ALPR_IndonesiaPlateNumber_ComputerVision
- **IndoTraffic Dataset**: `ekasuartawan82/indotraffic-dataset` (CC BY 4.0, kandidat *hard-negative background* setelah inspeksi manual) — https://github.com/ekasuartawan82/indotraffic-dataset
- **Indonesia License Plate Detection (Roboflow Universe, CC BY 4.0)** — https://universe.roboflow.com/deteksi-topi/indonesia-license-plate-detection-fjfht-p6vj2
- **Indonesian Plate Number from Multi-Sources (Kaggle)** — https://www.kaggle.com/datasets/linkgish/indonesian-plate-number-from-multi-sources
