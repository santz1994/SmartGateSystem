# Smart Gate System — Prototype (`Tugas Citra Digital/prototype`)

Prototipe aplikasi **Smart Gate System** berbasis Flask, Ultralytics **YOLOv8n / YOLOv11n**, dan **PaddleOCR / EasyOCR** dengan parser struktur **TNKB & NRKB sesuai Peraturan Kepolisian (Perpol) Nomor 7 Tahun 2021**.

---

## 1. Benchmark Model Detektor & OCR (v6 Multi-Domain Fold 0)

Kedua model dilatih di Google Colab (GPU Tesla T4, 50 epoch, `seed=42`) menggunakan **5-Fold Stratified Group Cross-Validation (Fold 0: ~3.253 citra train : ~813 citra val multi-domain dengan anti-leakage `dHash` 64-bit + SHA-256)** dan regularisasi anti-degradasi (`ANTI_DEGRADATION_HYPS`):

| Metrik Evaluasi | YOLOv8n (`smartgate-colab-v6-yolov8n`) | YOLOv11n (`smartgate-colab-v6-yolo11n`) |
| :--- | ---: | ---: |
| **Bobot `.pt` / `.onnx`** | `6,48 MB` / `12,77 MB` | **`5,48 MB` / `10,66 MB`** |
| **Validation Fold 0 mAP50** *(multi-domain)* | **`0,8488`** | `0,8464` |
| **Validation Fold 0 mAP50-95** *(multi-domain)* | `0,5669` | **`0,5686`** |
| **Test Hold-out mAP50** *(84 citra)* | `0,9617` | **`0,9693`** |
| **Test Hold-out mAP50-95** *(84 citra)* | `0,5931` | **`0,6150`** |
| **End-to-End OCR Valid Format Rate** | **`75,96%` (`79/104`)** | `74,07%` (`80/108`) |
| **Latency End-to-End Rata-rata / P95** | **`76,50 ms` / `157,19 ms`** | `87,43 ms` / `161,03 ms` |

### Penempatan Bobot Model (`runs/detect/` & `smartgate-artifacts-*/`)

Aplikasi secara otomatis menggunakan bobot hasil training v6 (`YOLO_MODEL_PATH` di [`app/config.py`](app/config.py) dan `VARIANTS` / `ONNX_VARIANTS` / `ARTIFACT_FALLBACKS` di [`app/detect_yolo.py`](app/detect_yolo.py)) dengan prioritas **`best.onnx`** murni (`SGS_USE_ONNX=1`, berjalan via `onnxruntime` atau `cv2.dnn` bawaan OpenCV tanpa memuat PyTorch sehingga bebas konflik DLL Windows dengan PaddlePaddle) dan fallback mulus ke `best.pt`:
1. `runs/detect/smartgate-colab-v6-yolo11n/weights/best.onnx` / `best.pt` (atau langsung dari `../../smartgate-artifacts-Y11N/`)
2. `runs/detect/smartgate-colab-v6-yolov8n/weights/best.onnx` / `best.pt` (atau langsung dari `../../smartgate-artifacts-Y8N/`)

Untuk menyalin bobot beserta `evaluation_summary.json`, `results.csv`, dan `confusion_matrix.png` dari folder/ZIP artefak Colab di root repositori (`smartgate-artifacts-Y11N` dan `smartgate-artifacts-Y8N`), jalankan:

```powershell
python tools\fetch_weights.py
```

Varian model aktif (`yolo11n` atau `yolov8n`) dapat diganti langsung saat runtime melalui halaman **`/training`** atau variabel lingkungan `SGS_YOLO_VARIANT=yolo11n`.

---

## 2. Menjalankan Aplikasi, Docker & Pengujian

```powershell
# 1. Salin template env & ubah password sebelum deployment jaringan
copy .env.example .env

# 2. Jalankan server prototipe (lokal / produksi Waitress / Docker Compose)
python run.py
python run.py --prod --host 0.0.0.0 --port 5000
docker compose up -d --build

# 3. Jalankan suite regresi otomatis (221 pemeriksaan)
python tests\test_pipeline.py
```

Fitur operasional utama pada prototipe saat ini:
- **Multi-Kamera 4CH (`/camera` & `/cameras/settings`)**: 2 kamera `IN` + 2 kamera `OUT` (Hybrid RTSP + Webcam WebRTC), kalibrasi ROI visual, *Test Stream*, *hot-reload*, dan opsi *Auto-simpan log bila plat valid terbaca*.
- **Logging & Audit Trail (`app/logging_config.py`, `audit_logs`, `/audit-logs`, `GET /api/audit-logs`)**: Rotasi log (`data/logs/smartgate.log` & `error.log`) dengan filter sanitasi kredensial RTSP/token, halaman UI `/audit-logs` khusus `admin` dengan penampil `details_json`, SQLite `WAL` + `busy_timeout=5000`, *thread-safe cooldown*, serta *stale pairing guard* (`SGS_MAX_PAIR_DWELL_HOURS=168`).
- **Deployment Packaging & Guard Bobot LFS**: Dilengkapi `.env.example`, `Dockerfile`, `docker-compose.yml` (volume persisten `data/` & `runs/`), serta deteksi otomatis stub Git LFS (< 1 KB) di `tools/fetch_weights.py`.

Lihat panduan training lengkap di [`../../docs/TRAINING_GUIDE.md`](../../docs/TRAINING_GUIDE.md), rencana 4CH di [`../../docs/RENCANA_MULTI_KAMERA_4CH.md`](../../docs/RENCANA_MULTI_KAMERA_4CH.md), dan laporan tugas di [`../../docs/TUGAS_PENGOLAHAN_CITRA_DIGITAL.md`](../../docs/TUGAS_PENGOLAHAN_CITRA_DIGITAL.md).
