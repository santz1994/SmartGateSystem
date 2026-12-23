# Product Requirements Document (PRD): Smart Gate System

> **Status dokumen:** Bagian kebutuhan dan arsitektur di bawah adalah **blueprint target**, bukan bukti bahwa seluruh rancangan sudah berjalan. Semua kata kerja persyaratan seperti "harus", "membuka", dan "terintegrasi" mengacu pada target rancangan. Prototipe yang ada menggunakan Flask, SQLite, YOLO11n (dataset v8) ONNX, dan PaddleOCR untuk membaca plat serta membuat catatan digital. Status implementasi aktual diringkas terpisah di [README.md](../README.md).
>
> **KP:** dibatasi pada pembacaan plat dan digitalisasi pencatatan kendaraan.
> **Skripsi (rencana):** dapat mengembangkan integrasi HRApp (HRGA Booking Kendaraan) jika disepakati dan benar-benar diimplementasikan.
>
> `AUTO_OPEN` adalah kode keputusan aplikasi; prototipe tidak mengirim perintah ke motor/relay. Tabel `/bookings` adalah modul lokal, bukan koneksi ke HRApp. Stiker QR/RFID, aktuator fisik, dan layanan eksternal adalah rencana tersendiri.

## 1. Ikhtisar Produk
**Nama Produk:** Smart Gate System (prototipe pencatatan kendaraan)
**Tujuan Blueprint:** Menggambarkan kebutuhan target untuk pembacaan kendaraan, pencatatan digital, dan kemungkinan integrasi lanjutan. Untuk cakupan KP, keluaran sistem berhenti pada hasil pembacaan dan pencatatan digital; aktuasi gerbang fisik tidak termasuk.

**Ringkasan Alur Target (bukan alur implementasi KP):**
1. **Kamera Approach** (`CCTV 1 - IN Approach` pada jalur masuk / `CCTV 3 - OUT Approach` pada jalur keluar) menangkap gambar kendaraan mendekat (8–12 m) → mencoba membaca **plat nomor** *dan* **stiker khusus**. Hasil keduanya dipakai sebagai penguat skor keberhasilan (*confidence fusion*).
2. **Kamera Gate** (`CCTV 2 - IN Gate` / `CCTV 4 - OUT Gate`, jarak 2–3 m) menangkap gambar detail **plat nomor** dan/atau **stiker khusus** sebagai sumber kedua dengan bobot voting lebih tinggi (`2.0×`).
3. Dua gambar atau lebih pada jalur yang sama diproses melalui **pipeline pengolahan citra** (seleksi frame terbaik, pre-processing, OCR, dekode stiker, fusi skor). Bila sesi primer gagal/ragu (`OCR_FAILED`/`LOW_CONFIDENCE`), sistem dapat memanggil *Controlled Cross-Lane Assist* pasif (`is_assist=1`) tanpa membuat log arah baru.
4. Jika plat nomor didapatkan dengan **akurasi tinggi** ATAU bukti lain lolos aturan → blueprint melakukan **pencocokan data**.
5. **Target rancangan:** hasil cocok dapat memicu aktuator melalui integrasi perangkat keras yang direncanakan dan dicatat beserta foto.
6. **Target rancangan:** hasil tidak cocok/gagal dibaca ditinjau operator; semua tindakan manual hanya dapat mengendalikan gate bila integrasi aktuator kelak dibuat dan diuji.

## 2. Requirements

### Functional Requirements (Kebutuhan Fungsional)
1. **Multi-Camera Detection (4 Channel: 2 IN + 2 OUT):** Sistem harus mendukung hingga **4 kamera aktif sekaligus** secara terisolasi per jalur — **2 CCTV jalur `IN`** (`cam_in_approach`, `cam_in_gate`) dan **2 CCTV jalur `OUT`** (`cam_out_approach`, `cam_out_gate`) — dalam mode ingest **Hybrid** (IP Camera RTSP untuk produksi & USB Webcam WebRTC untuk prototipe/demo), dengan korelasi sesi per jalur (*session correlation window* ≤ 3 detik) serta opsi *Controlled Cross-Lane Assist* pasif saat sesi primer `OCR_FAILED`/`LOW_CONFIDENCE`. Detail rencana & audit tersedia di [RENCANA_MULTI_KAMERA_4CH.md](RENCANA_MULTI_KAMERA_4CH.md).
2. **Multi-Modal Recognition:** Setiap gambar diproses untuk dua target sekaligus:
   - **Plat Nomor (ALPR):** deteksi plat + OCR karakter, menghasilkan string dan *confidence*.
   - **Stiker Khusus:** deteksi & dekode ID stiker kendaraan (warga/karyawan), menghasilkan kode stiker dan *confidence*.
3. **Image Processing Pipeline:** Sistem harus memilih *best frame* dari setiap CCTV, melakukan pre-processing (de-noise, koreksi perspektif/*deskew*, peningkatan kontras, *resize*), lalu menyimpan snapshot hasil terbaik.
4. **Confidence Fusion:** Skor akhir dihitung dari kombinasi hasil CCTV 1, CCTV 2, plat, dan stiker. Hasil stiker berfungsi sebagai **penguat** kemungkinan keberhasilan identifikasi, bukan syarat tunggal.
5. **Double-Validation Logic:** Gerbang otomatis terbuka jika:
   `(Plat Nomor cocok di database DAN confidence ≥ ambang) ATAU (Stiker Khusus cocok di database DAN confidence ≥ ambang)`
   dengan tambahan validasi jadwal *Car Booking* bilamana kendaraan terikat pada booking aktif.
6. **Real-time Dashboard:** Satpam harus menerima notifikasi *pop-up* dan *live snapshot* kurang dari 1 detik setelah keputusan dibuat, dibedakan warna: **HIJAU** (kendaraan dikenali / warga-karyawan), **MERAH** (kendaraan tidak dikenal / gagal baca).
7. **Manual Override (Bypass):** Satpam dapat membuka gerbang secara manual melalui *dashboard*, yang **wajib** merekam identitas satpam (`override_by`), waktu, alasan/catatan, dan foto kejadian.
8. **Complete Audit Log:** Setiap kejadian — baik *auto open*, *manual override*, maupun *rejected* — wajib tercatat lengkap dengan minimal satu foto snapshot.
9. **Car Booking Integration:** Sistem harus mengecek status pemesanan kendaraan operasional sebelum memberikan izin masuk/keluar.
10. **Realtime Alerting:** Alert harus terkirim ke seluruh *dashboard* satpam yang aktif (WebSocket broadcast) dengan latensi < 1 detik.

### Non-Functional Requirements (Kebutuhan Non-Fungsional)
1. **Latency:** Total waktu dari frame terakhir diterima hingga *relay*/motor terbuka maksimal **1.5 detik** (jalur otomatis). Jalur manual oleh satpam tidak dihitung dalam SLA ini.
2. **Accuracy:** Target *plate recognition rate* ≥ 98% pada kondisi siang, ≥ 90% pada kondisi malam/hujan; target *sticker decode rate* ≥ 95%.
3. **High Availability:** Semua *service* AI dan backend berjalan di atas *container* Docker lokal (Proxmox) agar tetap berfungsi meski koneksi internet eksternal terputus.
4. **Storage:** Foto *snapshot* disimpan di NAS/Lokal, database hanya menyimpan URL/Path gambar.
5. **Fault Tolerance:** Kegagalan salah satu CCTV, AI service, atau koneksi MQTT **tidak boleh** mengunci gerbang; sistem turun ke mode *manual override* dengan alert ke satpam.
6. **Security:** Autentikasi JWT untuk *dashboard*, komunikasi antar-service ter-enkripsi di jaringan lokal, seluruh aksi bypass tercatat sebagai audit trail yang tidak dapat diubah.
7. **Scalability:** Arsitektur harus mendukung penambahan gate/CCTV berikutnya hanya dengan menambah entri pada `gate_devices` tanpa perubahan kode inti.
8. **Availability Target:** ≥ 99.5% *uptime* bulanan untuk layanan gerbang.
9. **Robustness Citra:** Sistem harus menolak distraktor tampilan
   (subtitle/video, blok warna, objek mirip teks) dan memberlakukan aturan
   struktur NRKB secara **keras** — hasil yang melanggar format dianggap
   tidak terbaca, bukan diterima sebagian. Moiré/pantulan layar ditangani di
   lapisan pra-pemrosesan, bukan dengan menurunkan ambang keputusan.

---

## 3. System Flow (Alur Sistem)

Detail lengkap (diagram *sequence*, *state machine*, tabel keputusan) ada di [SYSTEM_FLOW.md](SYSTEM_FLOW.md). Ringkasan fase:

1. **Fase Pendekatan (Approach) — CCTV 1:** Kendaraan memasuki radius 5–10 meter dari gerbang. CCTV 1 menangkap *frame* keseluruhan kendaraan dan mencoba membaca **plat nomor** serta **stiker khusus**. Hasil keduanya dipakai sebagai penguat skor keberhasilan.
2. **Fase Konfirmasi (Gate Zone) — CCTV 2:** CCTV 2 (dekat gate) menangkap gambar tambahan untuk **plat nomor** dan/atau **stiker khusus**. Minimal **2 gambar** dari 2 CCTV yang dikorelasikan dalam satu `session_id` (jendela korelasi ≤ 3 detik).
3. **Fase Ekstraksi & Pengolahan Citra (Edge Inference):** Seluruh gambar sesi dikirim ke Inference Server lokal (detektor YOLO ONNX; model default prototipe saat ini **YOLO11n pada dataset v8**, dengan **YOLOv8n** sebagai pembanding + OCR + *sticker decoder*). Server melakukan seleksi *best frame*, pre-processing citra, OCR plat, dekode stiker, lalu menghitung **skor fusi** `(plat_confidence, sticker_confidence)`.
4. **Fase Evaluasi (Backend FastAPI):** Backend mencocokkan hasil ke PostgreSQL.
   - Plat terbaca dengan akurasi tinggi → cari `master_vehicles.plat_nomor`.
   - Stiker sesuai → cari `master_vehicles.sticker_code`.
   - Jika kendaraan ditemukan → validasi status aktif dan (bila ada) jadwal `car_bookings` yang sedang berlaku.
5. **Fase Keputusan (Action/Override):**
   - **Data Cocok (Valid):** Backend mengirim sinyal via MQTT ke ESP32 untuk menggerakkan **motor/relay** membuka gate. Dashboard satpam menampilkan alert **HIJAU**: *"Kendaraan warga/karyawan perusahaan"*. Log tersimpan lengkap dengan foto.
   - **Tidak Cocok / Gagal Baca:** Dashboard satpam menampilkan alert **MERAH**: *"Kendaraan tidak dikenal"* + foto. Satpam melakukan pengecekan visual. Jika dirasa aman, satpam menekan **Bypass** → gate dibuka manual, log tetap tersimpan beserta foto, identitas satpam, dan catatan alasan. Jika tidak aman → satpam menekan **Tolak (Rejected)**; gate tetap tertutup dan kendaraan dialihkan untuk pemeriksaan lanjutan.

---

## 4. Skema Database & Relasi (PostgreSQL)

DDL lengkap, indeks, dan kebijakan retensi ada di [DATABASE.md](DATABASE.md). Ringkasan tabel:

| Tabel | Fungsi |
| :--- | :--- |
| `users` | Akun satpam/admin (pelaku `manual override`). |
| `gate_devices` | Registry perangkat 4 kamera (`cam_in_approach`, `cam_in_gate`, `cam_out_approach`, `cam_out_gate`), konfigurasi sumber (`rtsp`/`webcam`), ROI per kamera, motor/relay gate, dan reader RFID (opsional). |
| `master_vehicles` | Master kendaraan warga/karyawan/tamu beserta `plat_nomor` dan `sticker_code`. |
| `car_bookings` | Jadwal pemesanan kendaraan operasional (integrasi modul GA). |
| `detection_events` | Data mentah per frame/gambar dari tiap CCTV (hasil OCR & dekode stiker). |
| `gate_logs` | Hasil akhir keputusan per sesi: auto open / bypass / rejected + foto + audit. |
| `system_settings` | Ambang batas *confidence* dan parameter operasional (dapat diubah tanpa deploy). |

**Relasi Data:**
- `users` **(1)** memiliki **(N)** `gate_logs` (relasi `override_by` — satpam yang melakukan bypass)
- `gate_devices` **(1)** memiliki **(N)** `detection_events`
- `gate_devices` **(1)** memiliki **(N)** `gate_logs` (perangkat gate yang dieksekusi)
- `master_vehicles` **(1)** memiliki **(N)** `car_bookings`
- `master_vehicles` **(1)** memiliki **(N)** `gate_logs` (Nullable — `NULL` bila kendaraan tidak dikenal)
- `gate_logs` **(1)** terhubung ke **(N)** `detection_events` melalui `session_id` (satu sesi = minimal 2 gambar dari 2 CCTV)

---

## 5. Spesifikasi API (FastAPI)

Kontrak lengkap (payload, response, *error code*, WebSocket event) ada di [API.md](API.md). Ringkasan endpoint utama:

| Method | Endpoint | Fungsi |
| :--- | :--- | :--- |
| `POST` | `/api/v1/detection/push` | AI Inference Server mengirim hasil OCR plat / dekode stiker + gambar per CCTV. |
| `POST` | `/api/v1/detection/session/close` | Menutup sesi deteksi dan memicu evaluasi fusi + keputusan. |
| `GET` | `/api/v1/gate/decision/{session_id}` | Mengambil hasil keputusan sesi (MATCH / NO_MATCH). |
| `POST` | `/api/v1/gate/{session_id}/override` | Satpam melakukan **bypass** manual (wajib catatan + identitas satpam). |
| `POST` | `/api/v1/gate/{session_id}/reject` | Satpam menolak akses kendaraan tidak dikenal. |
| `POST` | `/api/v1/gate/{device_id}/open` | Perintah buka gate langsung (role ADMIN / darurat). |
| `GET` | `/api/v1/logs` | Riwayat log gate dengan filter tanggal, status, plat. |
| `GET`/`POST`/`PUT` | `/api/v1/vehicles` | CRUD master kendaraan (plat + stiker khusus). |
| `GET`/`POST` | `/api/v1/bookings` | Modul Car Booking kendaraan operasional. |
| `POST` | `/api/v1/auth/login` | Autentikasi dashboard satpam (JWT). |
| `WS` | `/ws/alerts` | Siaran realtime alert HIJAU/MERAH ke seluruh dashboard satpam. |
| `POST` | `/api/v1/devices/heartbeat` | Heartbeat perangkat (CCTV, motor relay). |

### A. Endpoint Ingestion (AI Inference Server → Backend)
- **Endpoint:** `POST /api/v1/detection/push`
- **Fungsi:** Menerima hasil OCR plat dan/atau dekode stiker khusus beserta gambar dari *container* AI.
- **Payload:**
  ```json
  {
    "session_id": "3f8c1e42-...",
    "camera_id": "cam_gate_masuk_1",
    "direction": "IN",
    "plat_text": "B1234XYZ",
    "plat_confidence": 0.92,
    "sticker_code": "STK-WRG-0042",
    "sticker_confidence": 0.88,
    "image_base64": "..."
  }
  ```

---

## 6. Log & Audit

Setiap `gate_logs` **wajib** menyimpan:
- `session_id` — pengait ke seluruh `detection_events` (minimal 2 gambar, 2 CCTV)
- `snapshot_url` — foto terbaik (best frame) yang menjadi dasar keputusan
- `snapshot_urls` — seluruh foto dari setiap CCTV pada sesi tersebut
- `plat_final`, `plat_confidence`, `sticker_final`, `sticker_confidence`
- `match_result` dan `decision` (`AUTO_OPEN`, `MANUAL_OVERRIDE`, `REJECTED`)
- `override_by`, `override_note`, `override_at` — hanya terisi saat bypass manual

---

## 7. Metrik Keberhasilan (KPI)

| Metrik | Target |
| :--- | :--- |
| Plate recognition rate (siang) | ≥ 98% |
| Plate recognition rate (malam/hujan) | ≥ 90% |
| Sticker decode rate | ≥ 95% |
| False accept rate (kendaraan asing diizinkan otomatis) | ≤ 0.1% |
| Waktu keputusan otomatis (frame akhir → motor bergerak) | ≤ 1.5 detik |
| Latensi alert ke dashboard satpam | ≤ 1 detik |
| Kelengkapan log (ada foto) | 100% |
| Ketepatan pembacaan plat nomor & stiker (fusion) | ≥ 99% |
| Kecepatan pemrosesan *best frame* & OCR | ≤ 0.5 detik per frame |

---

## 8. Asumsi & Batasan

Persyaratan pada bagian 1–8 berikut adalah rancangan target. Penerapan yang
benar-benar ada pada prototipe dijelaskan di catatan implementasi dokumen teknis.
Pisahkan capaian prototipe dari rencana:

| Status | Komponen |
| :--- | :--- |
| **Prototipe saat ini** | Pembacaan plat, pemeriksaan format, pencocokan pada data lokal, dan penyimpanan log/foto. |
| **Di luar lingkup KP** | Modul booking lokal yang lebih luas dari kebutuhan pencatatan KP; modul ini bukan HRApp. |
| **Rencana Skripsi (bila disetujui)** | Integrasi ke HRApp untuk HRGA Booking Kendaraan. |
| **Belum diimplementasikan sebagai kontrol fisik** | ESP32, MQTT, relay, sensor, dan gerakan palang. |

- Kebutuhan stiker khusus, perangkat CCTV penuh, booking eksternal, ESP32, dan MQTT adalah asumsi rancangan target, bukan kapabilitas yang dibuktikan oleh prototipe.
- Sistem prototipe menyimpan data booking pada database lokal. Pertukaran data dengan HRApp belum tersedia.

---

## 9. Referensi Dokumen

| Dokumen | Isi |
| :--- | :--- |
| [DATABASE.md](DATABASE.md) | DDL PostgreSQL, ERD, relasi, indeks, retensi data |
| [SYSTEM_FLOW.md](SYSTEM_FLOW.md) | Diagram alur, *state machine*, tabel keputusan, urutan waktu |
| [API.md](API.md) | Spesifikasi lengkap endpoint, payload, response, WebSocket |
| [TECHNICAL.md](TECHNICAL.md) | Arsitektur, stack, deployment, model AI, keamanan, pengujian |
| [RENCANA_MULTI_KAMERA_4CH.md](RENCANA_MULTI_KAMERA_4CH.md) | Status konfigurasi multi-kamera prototipe, batas verifikasi lapangan, serta rencana implementasi yang masih tersisa |

**Jurnal & referensi eksternal:**

- Harani, N. H., Prianto, C., dan Hasanah, M. (2019). *Deteksi Objek dan Pengenalan Karakter Plat Nomor Kendaraan Indonesia Menggunakan Metode CNN Berbasis Python*. Jurnal Teknik Informatika Vol. 11 No. 3. [PDF](artc/658-Article%20Text-963-1-10-20200213.pdf)
- Subekti, I., Hariyono, R. C. S., dan Sorikhi. (2025). *Pengenalan Plat Nomor Kendaraan Menggunakan Algoritma CNN Berbasis Tensorflow*. Remik Vol. 9 No. 3. DOI [10.33395/remik.v9i3.15169](https://doi.org/10.33395/remik.v9i3.15169). [PDF](artc/15169-Article%20Text-24310-1-10-20250811.pdf)
- [Axelera AI — Home Assistant CCTV Object and Motion Detection Using Metis](https://community.axelera.ai/the-axelera-forum-52/home-assistant-cctv-object-and-motion-detection-using-metis-1226) · [`axelera-ai-hub/voyager-sdk`](https://github.com/axelera-ai-hub/voyager-sdk) — referensi NPU (Axelera Metis) & cascaded pipeline LPR untuk pengembangan lanjutan.