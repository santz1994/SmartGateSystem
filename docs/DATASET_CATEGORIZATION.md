# Kategorisasi Dataset & Kebijakan Foto Nyata

> **Kebijakan utama: HANYA FOTO NYATA.** Seluruh citra sintetis/render/demo sudah
> dihapus permanen dari repositori beserta generatornya
> (`tools/make_samples.py`). Semua data latih, data uji, dan contoh foto harus
> berasal dari **foto nyata** (dataset lapangan / Wikimedia Commons berlisensi bebas).

Referensi: [TRAINING_GUIDE.md](TRAINING_GUIDE.md) · [TECHNICAL.md](TECHNICAL.md) · [SYSTEM_FLOW.md](SYSTEM_FLOW.md)

---

## 1. Inventaris Lokasi Data (Hasil Clean Rebuild v8 — Foto Nyata)

Seluruh dataset training telah dibangun ulang dari nol oleh
[`tools/rebuild_clean_dataset.py`](<../Tugas Citra Digital/prototype/tools/rebuild_clean_dataset.py>)
menggunakan sumber mentah bersih (`smartgate-dataset-merged.zip`, `dataset_extra/plates`,
dan `dataset_extra/no_plates`). Folder training lama (`plat-nomor/{train,valid,test,distractors}`
dan `dataset_merged/`) dikirim aman ke Recycle Bin via `send2trash`, sementara seluruh data
runtime (`data/`), ground-truth OCR (`dataset_extra/ocr_reference/`), dan atribusi
(`SOURCES.md`) **dikecualikan penuh dan tetap utuh**.

### Struktur Kategori Fisik v8 (`plat-nomor/categorized/` + `plat-nomor/test/`)

Seluruh folder kategori kecil (`bus`, `truk`, `non_kendaraan/manusia`, `non_kendaraan/pohon_dinding`)
dan guard *close-up* plat telah melalui **audit visual 100% sesuai golongan kendaraan Perpol No. 7 Tahun 2021**
(mobil penumpang/MPV/SUV/minibus → `mobil`, sepeda motor roda 2 & 3 → `motor`, mobil barang/truk/pickup niaga → `truk`,
bus penumpang besar → `bus`, orang saja tanpa kendaraan → `manusia`, background murni tanpa plat/kendaraan → `pohon_dinding`).

| Lokasi | Pool Train/Val | Hold-Out `test/` | Peran | Di-commit? |
| :--- | ---: | ---: | :--- | :--- |
| `plat-nomor/categorized/kendaraan/mobil` | 1.215 | 116 | Mobil penumpang (sedan, MPV, SUV, minibus/van — Perpol 7/2021) | Tidak (dataset) |
| `plat-nomor/categorized/kendaraan/motor` | 642 | 69 | Sepeda motor roda 2 & roda 3 (termasuk pengendara) | Tidak (dataset) |
| `plat-nomor/categorized/kendaraan/truk` | 76 | 28 | Mobil barang (truk box, bak, tangki, dump, pickup niaga — 100% terverifikasi visual) | Tidak (dataset) |
| `plat-nomor/categorized/kendaraan/bus` | 10 | 8 | Bus penumpang besar (100% terverifikasi visual, bebas MPV/van) | Tidak (dataset) |
| `plat-nomor/categorized/kendaraan/campuran` | 0* | — | Scene jalan ramai multi-kendaraan ($\ge 2$ jenis kendaraan, mis. mobil + motor); diisi otomatis saat *Teacher Audit* `yolo11l.pt` di Colab GPU T4 | Tidak (dataset) |
| `plat-nomor/categorized/plat_nomor` | 990 | 101 | Close-up plat nomor nyata (termasuk hasil *close-up guard* & `web_p_*`) | Tidak (dataset) |
| `plat-nomor/categorized/non_kendaraan/manusia` | 2 | 5 | Hard-negative manusia murni (orang saja / pegang plat, 0 motor/mobil) | Tidak (dataset) |
| `plat-nomor/categorized/non_kendaraan/pohon_dinding` | 5 | 1 | Hard-negative background murni (`.txt` kosong, 0 plat/kendaraan) | Tidak (dataset) |
| **Total dataset deteksi bersih v8** | **2.940** | **328** | **Total 3.268 foto nyata terverifikasi (0 duplikat, 0 leakage, bebas noise)** | Tidak (dataset) |

### Data Pendukung & Runtime (Dilindungi Penuh — Tidak Pernah Disentuh)

| Lokasi | Foto | Peran | Di-commit? |
| :--- | ---: | :--- | :--- |
| `dataset_extra/plates` | 26 | Foto plat Indonesia (Wikimedia Commons) | Tidak (berlisensi) |
| `dataset_extra/no_plates` | 9 | Negatif tanpa plat (Wikimedia Commons) | Tidak (berlisensi) |
| `dataset_extra/ocr_reference/plate_text_dataset/dataset` | 1.767 | Ground-truth teks untuk OCR (`label.csv` utuh) | Tidak |
| `data/samples` | 12 | Foto nyata untuk uji manual | Tidak (berlisensi) |

### Rincian Pembersihan & Filter Kualitas Clean Rebuild v8

Dari **4.185 foto** sumber bersih yang diekstrak ke staging (`4.150` dari
`smartgate-dataset-merged.zip`, `26` dari `dataset_extra/plates`, `9` dari
`dataset_extra/no_plates`), sebanyak **891 foto** ditolak otomatis sebelum masuk
struktur bersih:

| Alasan Penolakan / Pembersihan | Jumlah | Keterangan |
| :--- | ---: | :--- |
| `near_duplicate_dhash` | 682 | *Near-duplicate* visual (`dHash` 64-bit, Hamming $\le 4$) lintas split |
| `plate_outside` | 143 | Kendaraan terdeteksi tetapi plat berada di luar kotak kendaraan |
| `diagram_non_foto` | 26 | Diagram / render datar non-foto |
| `resolusi_terlalu_kecil` | 23 | Resolusi di bawah batas minimum ($w < 80$ atau $h < 40$) |
| `duplikat_identik` | 17 | Duplikat byte-identik (`SHA-256`) |
| **Total ditolak filter otomatis** | **891** | **Lolos filter otomatis: 3.294 foto (2.966 train/val + 328 hold-out test)** |
| Audit visual Perpol 7/2021 (noise tambahan) | 26 | Infografis, meme, lukisan, kolase, screenshot HP/TikTok, & duplikat visual (`7` dari `manusia`, `4` dari `bus`, `15` dari `truk`) |
| **Total ditolak keseluruhan** | **917** | **Dataset akhir bersih v8: 3.268 foto (2.940 pool train/val + 328 hold-out test)** |

> **Penjelasan selisih `3.294 → 3.268`:** Tahap filter otomatis meloloskan **3.294** foto (2.966 train/val + 328 test). Tahap audit visual Perpol No. 7 Tahun 2021 membuang **26 foto noise tambahan** dari pool training (sehingga pool train/val menjadi `2.966 − 26 = 2.940` foto dan total bersih menjadi `3.294 − 26 = 3.268` foto).

Folder usang yang dikirim ke Recycle Bin via `send2trash`: `plat-nomor/train`,
`plat-nomor/valid`, `plat-nomor/test` (lama), `plat-nomor/distractors`, dan
`dataset_merged`.

### Manifest & 5-Fold Stratified Group CV

- `plat-nomor/categorized/train.txt`: **2.646** citra · `val.txt`: **294** citra · `test.txt`: **328** citra (*hold-out* di `plat-nomor/test/images/`).
- `plat-nomor/folds/`: **5-Fold Stratified Group CV** (`--multiclass`, `nc=6`, **2.940** citra, **2.937** grup visual unik; `plat-nomor/test/` steril terpisah).

> Seluruh folder data bersifat **lokal saja** (`.gitignore`). Foto Wikimedia
> Commons memiliki syarat lisensi masing-masing sehingga **tidak boleh**
> didistribusikan ulang lewat git. Atribusi wajib dipertahankan di
> `dataset_extra/SOURCES.md` dan `data/samples/SOURCES.md`.

---

## 2. Skema Kategori Vehicle-First

Setiap foto dikelompokkan ke **tepat satu** kategori berdasarkan (1) label
`0 number-plate` yang sudah ada dan (2) deteksi objek dari model COCO nyata.

```mermaid
flowchart TD
    A[Foto nyata di plat-nomor/] --> B{Ada label plat '0'?}
    B -- Tidak / label kosong --> C["empty_label<br/>background negatif"]
    B -- Ya --> D{COCO mendeteksi kendaraan?<br/>car / motorcycle / bus / truck}
    D -- Tidak --> E{Ada 'person'?}
    E -- Ya --> F["person_with_plate<br/>HARD-NEGATIVE"]
    E -- Tidak --> G["plate_no_vehicle<br/>HARD-NEGATIVE"]
    D -- Ya --> H{Plat di DALAM kotak kendaraan?<br/>irisan/plat >= 0.65 ATAU pusat + margin 5%}
    H -- Ya --> I["plate_in_vehicle<br/>POSITIF UTAMA"]
    H -- Tidak --> J["plate_outside<br/>HARD-NEGATIVE"]
```

| Kategori | Definisi | Sifat | Jumlah nyata | % |
| :--- | :--- | :--- | ---: | ---: |
| `plate_in_vehicle` | Plat berada di dalam kotak kendaraan | **Positif utama** | 2.545 | 61,3% |
| `person_with_plate` | Plat + `person`, **tanpa** kendaraan | Hard-negative | 53 | 1,3% |
| `plate_outside` | Ada kendaraan, plat di **luar** kotaknya | Hard-negative | 142 | 3,4% |
| `plate_no_vehicle` | Plat tanpa kendaraan (crop close-up / tembok) | Hard-negative | 1.393 | 33,6% |
| `vehicle_no_plate` | Kendaraan tanpa label plat | — | 0 | 0% |
| `person_only` | Hanya `person` | — | 0 | 0% |
| `background` | Tanpa objek (pohon/dinding) | Negatif murni | 0 | 0% |
| `empty_label` | Label kosong / tak berlabel | Negatif murni | 17 | 0,4% |

**Total 4.150 foto nyata dipindai.**

Kendaraan yang terdeteksi pada kategori `plate_in_vehicle`:
**car 6.655** · **motorcycle 4.026** · **truck 1.481** · **bus 418**.

> Pengecekan "plat di dalam kendaraan" memakai fungsi
> [`app/pipeline.py`](<../Tugas Citra Digital/prototype/app/pipeline.py>)::`plate_inside_vehicle()`
> yang **sama persis** dengan runtime, sehingga hasil kategorisasi identik dengan
> yang diberlakukan oleh *Vehicle-First Containment Gate* saat inferensi.

---

## 3. Mengapa Kategori Ini Penting

| Kategori | Perilaku saat inferensi (gate `nc >= 6`) | Nilai untuk training |
| :--- | :--- | :--- |
| `plate_in_vehicle` | Plat **lolos** ke OCR | Positif utama detektor plat + kendaraan |
| `person_with_plate` | **Fast-exit, 0 panggilan OCR** — "Tidak ada kendaraan terdeteksi" | Mengajarkan gate menolak manusia bawa plat |
| `plate_outside` | **Ditolak** — "Plat tidak berada di dalam kotak kendaraan" | Mengajarkan gate menolak plat liar |
| `plate_no_vehicle` | **Fast-exit** di runtime bila bodi kendaraan tidak terlihat | Tetap berguna melatih kelas `number-plate` |
| `empty_label` | **Fast-exit** | Background negatif murni |

> **Catatan penting:** 1.393 foto `plate_no_vehicle` adalah **crop close-up plat**
> (median 416×416) di mana bodi kendaraan memang tidak berada di frame. Foto ini
> **tidak boleh dihapus** — ia melatih detektor mengenali plat. Namun pada kamera
> CCTV yang menampilkan bodi kendaraan, foto semacam ini tidak muncul; gate aman.

---

## 4. `tools/categorize_dataset.py`

Pemindai & kategorisasi seluruh foto sumber. Lihat
[`tools/categorize_dataset.py`](<../Tugas Citra Digital/prototype/tools/categorize_dataset.py>).

### Pemakaian

```powershell
cd "D:\Project\Smart Gate System"

# Pindai & kategorisasi seluruh split (train + valid + test)
.venv\Scripts\python.exe "Tugas Citra Digital\prototype\tools\categorize_dataset.py"

# Tulis manifest JSON per foto (untuk audit / scripting lanjutan)
.venv\Scripts\python.exe "Tugas Citra Digital\prototype\tools\categorize_dataset.py" `
    --manifest "Tugas Citra Digital\prototype\plat-nomor\category_manifest.json"

# Uji cepat pada satu split, batasi jumlah foto
.venv\Scripts\python.exe "Tugas Citra Digital\prototype\tools\categorize_dataset.py" `
    --split valid --limit 20

# Hitung saja, jangan tulis berkas apa pun
.venv\Scripts\python.exe "Tugas Citra Digital\prototype\tools\categorize_dataset.py" --dry-run
```

### Opsi

| Opsi | Default | Keterangan |
| :--- | :--- | :--- |
| `--data-root` | `plat-nomor` | Root dataset (harus punya `train/valid/test`) |
| `--split` | `train,valid,test` | Bisa diulang beberapa kali |
| `--model` | `yolov8n.pt` lokal | Bobot COCO nyata; fallback `yolo11n.pt` |
| `--conf` | `0.25` | Ambang confidence deteksi COCO |
| `--imgsz` | `640` | Ukuran inferensi |
| `--limit` | tanpa batas | Batas foto per split |
| `--manifest` | — | Tulis JSON kategori per foto |
| `--dry-run` | — | Jangan tulis berkas apa pun |

### Keluaran `--manifest`

```json
{
  "data_root": "D:\\...\\plat-nomor",
  "model": "yolov8n.pt",
  "splits": { "train": { "plate_in_vehicle": 2382 }, "valid": {...}, "test": {...} },
  "totals": { "plate_in_vehicle": 2545, "person_with_plate": 53, ... },
  "categories": ["plate_in_vehicle", "person_with_plate", ...],
  "hard_negatives": ["background", "empty_label", "plate_no_vehicle", "plate_outside", "person_with_plate"],
  "images": [
    {
      "split": "train",
      "image": "train/images/kg_00000.png",
      "category": "plate_in_vehicle",
      "hard_negative": false,
      "plate_boxes": 2,
      "vehicles": ["truck", "truck", "car", "truck", "bus"],
      "persons": 1,
      "width": 1280,
      "height": 720
    }
  ]
}
```

---

## 5. Kebijakan Foto Nyata

### Yang sudah dihapus permanen

| Berkas | Alasan |
| :--- | :--- |
| `data/samples/01_…` s.d. `06_…` (12 berkas `.jpg`) | Citra **sintetis** hasil render `app/simulate.py` — bukan foto |
| `tools/make_samples.py` | Generator citra sintetis — dihapus agar tidak bisa dihasilkan ulang |

### Penggantinya

`data/samples` kini berisi
**12 foto nyata** plat nomor Indonesia dari **Wikimedia Commons**
(CC BY-SA 3.0/4.0, CC BY 2.0, CC0). Atribusi lengkap (judul, pelisensi, pembuat,
URL halaman) tercatat di:

- `dataset_extra/SOURCES.md` — sumber utama, **jangan hapus**
- `data/samples/SOURCES.md` — pemetaan berkas lokal → sumber

### Mengambil foto nyata tambahan

`tools/fetch_samples.py` mengunduh dari Wikimedia Commons dan **otomatis
mencatat atribusi** ke `dataset_extra/SOURCES.md`:

```powershell
.venv\Scripts\python.exe "Tugas Citra Digital\prototype\tools\fetch_samples.py" `
    --positives 12 --negatives 12
```

Sifat skrip ini:

- Hanya menerima **foto** (`.jpg`/`.jpeg`/`.webp`) untuk data positif —
  berkas PNG/SVG pada kategori plat nomor Commons umumnya **diagram rancangan
  plat**, bukan foto, sehingga otomatis dilewati.
- Menangani **HTTP 429** (rate-limit Commons) dengan mundur bertahap.
- Menghapus hasil yang tidak lolos *pseudo-label* (tanpa bbox yakin) agar tidak
  ada foto tanpa label yang tersisa.

> **Jangan pernah** menghapus `SOURCES.md` — redistribusi foto berlisensi tanpa
> atribusi melanggar syarat lisensi masing-masing sumber.

---

## 6. Pembersihan Data yang Sudah Dilakukan

### Dipindah (reversible)

| Dari | Ke | Jumlah |
| :--- | :--- | ---: |
| `plat-nomor/{train,valid,test}` | `distractors/plate_only/` | 1.393 |
| `plat-nomor/{train,valid,test}` | `distractors/person_with_plate/` | 53 |
| `plat-nomor/{train,valid,test}` | `distractors/trees_walls/` | 17 |

Hasil akhir: **`train` 2.382 + `valid` 80 + `test` 83 = 2.545 foto, seluruhnya
positif `plate_in_vehicle`.**

### Dihapus (dikirim ke Recycle Bin — masih bisa dipulihkan)

| Objek | Jumlah | Keterangan |
| :--- | ---: | :--- |
| `plate_outside` | 142 | Plat di luar kotak kendaraan pada scene ramai |
| Duplikat identik `ocr_reference` | 96 | Berkas **byte-identik** + teks plat **sama** |
| Snapshot runtime `data/diag/` | 74 | Bukan data latih, dihasilkan ulang aplikasi |

`label.csv` dikurangi 1.863 → **1.767 baris** agar konsisten dengan berkas yang
tersedia. Backup asli tersimpan di `label.csv.bak`.

### Pemeriksaan kebersihan (hasil nyata)

| Pemeriksaan | Hasil |
| :--- | ---: |
| Duplikat identik (SHA-256) dalam `plat-nomor` | **0** |
| File 0 byte | **0** |
| Citra korup / tak terbaca | **0** |
| Label yatim (tanpa foto) | **0** |
| Foto tanpa label | **0** |
| Duplikat identik lintas folder | 451 (347 lintas folder) |

> Duplikat **lintas folder** (`dataset_extra/ocr_reference` ↔ `plat-nomor`) sengaja
> **tidak** dihapus: keduanya membawa label **berbeda** — yang satu label teks OCR,
> yang satu label kotak YOLO. Menghapus salah satunya akan memusnahkan ground truth.

---

## 7. Temuan Kualitas Data: 7 Label Bertentangan

Ditemukan **7 foto berpiksel identik namun teks platnya berbeda**. Semuanya
merupakan kasus ambigu karakter `O/0`, `D/0`, dan `1/7`:

| Foto A | Teks A | Foto B | Teks B | Ambiguitas |
| :--- | :--- | :--- | :--- | :--- |
| `DataTrain131.png` | `B1280QO` | `DataTrain458.png` | `B128000` | `O` / `0` |
| `DataTrain150.png` | `B1460TIQ` | `DataTrain245.png` | `B1460TIO` | `Q` / `O` |
| `DataTrain165.png` | `B1241PQO` | `DataTrain676.png` | `B121PQO` | `41` / `1` |
| `DataTrain198.png` | `B1855SLD` | `DataTrain552.png` | `B1855SLO` | `D` / `O` |
| `DataTrain325.png` | `AG8157U` | `DataTrain464.png` | `AG815U` | `7` / `1` |
| `DataTrain403.png` | `B1470TLQ` | `DataTrain640.png` | `B1470TLO` | `Q` / `O` |
| `DataTrain650.png` | `B1100SZO` | `DataTrain658.png` | `B1100SZD` | `O` / `D` |

**Status: TIDAK diubah.** Menentukan teks mana yang benar memerlukan verifikasi
manual terhadap foto asli — menebaknya justru akan merusak ground-truth OCR.
Pasangan ini perlu ditinjau manual sebelum training ulang model OCR.

---

## 8. Perintah Terkait

### Kategorisasi

```powershell
.venv\Scripts\python.exe "Tugas Citra Digital\prototype\tools\categorize_dataset.py" `
    --manifest "Tugas Citra Digital\prototype\plat-nomor\category_manifest.json"
```

### Semi-auto-labeling 6 kelas

```powershell
# Mode normal: pertahankan label 0 number-plate, tambah kelas 1..5 dari COCO
.venv\Scripts\python.exe "Tugas Citra Digital\prototype\tools\autolabel_multiclass.py" `
    --images "Tugas Citra Digital\prototype\plat-nomor\train\images" `
    --labels "Tugas Citra Digital\prototype\plat-nomor\train\labels" `
    --model "Tugas Citra Digital\prototype\yolov8n.pt" --conf 0.25 --imgsz 640

# Simulasi tanpa menyentuh file + statistik jumlah label per kelas
.venv\Scripts\python.exe "Tugas Citra Digital\prototype\tools\autolabel_multiclass.py" `
    --images "..." --labels "..." --model "Tugas Citra Digital\prototype\yolov8n.pt" --dry-run

# Hard-negative: hanya kelas 5 person (tanpa kendaraan & tanpa plat)
.venv\Scripts\python.exe "Tugas Citra Digital\prototype\tools\autolabel_multiclass.py" `
    --images "...\distractors\person_with_plate\images" `
    --labels "...\distractors\person_with_plate\labels" `
    --model "Tugas Citra Digital\prototype\yolov8n.pt" --hard-negative person_with_plate

# Hard-negative: .txt kosong = background negatif
.venv\Scripts\python.exe "Tugas Citra Digital\prototype\tools\autolabel_multiclass.py" `
    --images "...\distractors\trees_walls\images" `
    --labels "...\distractors\trees_walls\labels" --hard-negative trees_walls
```

### Statistik auto-label 6 kelas (Hasil Clean Rebuild v8 — 3.294 foto bersih)

| Kelas | Jumlah label |
| :--- | ---: |
| `0 number-plate` (dipertahankan dari anotasi asli) | 3.829 |
| `1 car` | 5.768 |
| `2 motorcycle` | 3.643 |
| `3 bus` | 192 |
| `4 truck` | 1.134 |
| `5 person` | 4.603 |
| **Total label 6 kelas** | **19.169** |

### Teacher Audit GPU T4 (`yolo11l.pt`) & Pemisahan `kendaraan/campuran/`

Untuk mengaudit `kendaraan/mobil/` & `kendaraan/motor/` tanpa membebani CPU lokal,
jalankan [`tools/audit_teacher_gpu.py`](<../Tugas Citra Digital/prototype/tools/audit_teacher_gpu.py>)
di **Google Colab GPU T4** (atau langsung lewat sel Teacher Audit di notebook lokal
`a_YOLOv11n.ipynb` / `a_YOLOv8n.ipynb` sebelum 5-Fold CV):

```powershell
# Auto-detect CUDA (device=0 di GPU T4, fallback CPU), default teacher yolo11l.pt
python "Tugas Citra Digital/prototype/tools/audit_teacher_gpu.py" --apply --model yolo11l.pt
```

Skrip ini memindahkan motor yang salah masuk `mobil/`, memisahkan foto jalan ramai
multi-kendaraan ($\ge 2$ kelas kendaraan dengan `conf >= 0.35`) ke
`plat-nomor/categorized/kendaraan/campuran/`, memperbarui label 6 kelas, dan
menulis ulang `train.txt` / `val.txt` / `test.txt` sebelum `prepare_kfold.py --multiclass`
berjalan (yang otomatis memindai `categorized/**/images` termasuk `kendaraan/campuran/`).

**Pengaman Audit Hold-Out `test/` & Anti-Leakage Hard-Negative:**
- Saat teacher `yolo11l.pt` mengaudit label hold-out `plat-nomor/test/labels/`, guard `_is_closeup_plate()` tetap diterapkan: foto close-up plat (lebar plat $\ge 45\%$ atau luas $\ge 12\%$ frame) hanya mempertahankan baris `0 number-plate` tanpa menambahkan kotak kendaraan palsu selebar frame.
- Pengukuran `hard_negative_fast_exit_rate` pada evaluasi notebook hanya dijalankan pada citra **unseen** (`test/hard_negatives/` jika tersedia dan/atau citra `non_kendaraan/{manusia,pohon_dinding}` yang hanya berada di `fold_{FOLD_INDEX}_val.txt` dan tidak pernah terlihat di `fold_{FOLD_INDEX}_train.txt`), sehingga bebas *data leakage*.

### Clean Rebuild dari sumber bersih

```powershell
# Simulasi & pre-flight check (aman, tanpa menghapus/mengubah berkas)
.venv\Scripts\python.exe "Tugas Citra Digital\prototype\tools\rebuild_clean_dataset.py" --dry-run

# Eksekusi nyata: bersihkan folder lama -> Recycle Bin, bangun v8 + autolabel + 5-Fold CV
.venv\Scripts\python.exe "Tugas Citra Digital\prototype\tools\rebuild_clean_dataset.py" --apply
```

### Stratifikasi 6 kelas + background

```powershell
.venv\Scripts\python.exe "Tugas Citra Digital\prototype\tools\prepare_kfold.py" `
    --data-root "Tugas Citra Digital\prototype\plat-nomor" --k 5 --multiclass
```

---

## 9. Referensi

- Skema 6 kelas: [`plat-nomor/data_v8_multiclass.yaml`](<../Tugas Citra Digital/prototype/plat-nomor/data_v8_multiclass.yaml>)
- Konstanta kelas & ambang gate: [`app/config.py`](<../Tugas Citra Digital/prototype/app/config.py>)
- Logika containment runtime: [`app/pipeline.py`](<../Tugas Citra Digital/prototype/app/pipeline.py>)
- Alur Vehicle-First: [SYSTEM_FLOW.md](SYSTEM_FLOW.md)
- Profil CPU & arsitektur: [TECHNICAL.md](TECHNICAL.md)
- Pelatihan & augmentasi: [TRAINING_GUIDE.md](TRAINING_GUIDE.md)
