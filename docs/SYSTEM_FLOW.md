# System Flow — Enterprise Smart Gate System

> **Catatan lingkup & implementasi aktual:** Fitur stiker QR dan RFID dalam dokumen ini adalah
> **rencana pengembangan mendatang / bahan skripsi**. Lingkup produksi/prototipe aktual saat ini:
> pengenalan plat nomor TNKB (**Python + Flask + Waitress `--prod` + SQLite WAL + YOLOv11n v8 Multi-Class ONNX + PaddleOCR** + aturan NRKB Perpol No. 7 Tahun 2021 + *Vehicle-First Containment Gate* + keputusan *fail-safe*).

Referensi: [PRD.md](PRD.md) · [DATABASE.md](DATABASE.md) · [API.md](API.md) · [TECHNICAL.md](TECHNICAL.md) · [RENCANA_MULTI_KAMERA_4CH.md](RENCANA_MULTI_KAMERA_4CH.md) · [DATASET_CATEGORIZATION.md](DATASET_CATEGORIZATION.md)

---

## 1. Alur Utama (High Level) — Vehicle-First Multi-Class

Satu model **Multi-Class ONNX** (6 kelas) dideteksi dalam **satu kali inferensi**
(*Single-Pass*), lalu *Vehicle-First Containment Gate* menentukan apakah kandidat
plat boleh diteruskan ke OCR.

```mermaid
flowchart TD
    A[Kendaraan mendekat] --> B[CCTV: ambil frame]
    B --> C["Single-Pass ONNX (6 kelas)<br/>0 number-plate · 1 car · 2 motorcycle<br/>3 bus · 4 truck · 5 person"]
    C --> D{Ada kotak kendaraan?<br/>car / motorcycle / bus / truck}
    D -- Tidak --> Z["FAST-EXIT: 0 panggilan OCR<br/>'Tidak ada kendaraan terdeteksi —<br/>objek non-kendaraan/manusia membawa plat diabaikan'"]
    D -- Ya --> E{Plat di DALAM kotak kendaraan?<br/>irisan/plat ≥ 0.65 ATAU pusat plat<br/>di dalam bbox + margin 5%}
    E -- Tidak --> Z2["Tolak kandidat: plat di luar kendaraan<br/>(pohon / dinding / objek lepas) — 0 panggilan OCR"]
    E -- Ya --> F[Image processing: best frame, deskew, denoise, contrast]
    F --> G["OCR plat Perpol No. 7 Tahun 2021 (NRKB)"]
    G --> H[Fusion score: plat_conf + sticker_conf + jumlah sumber]
    H --> I{Keyakinan cukup?}
    I -- Tidak --> K[NO_MATCH / OCR_FAILED / LOW_CONFIDENCE]
    I -- Ya --> L["Cek master_vehicles ATAU vehicle_bookings aktif (HRGA)"]
    L --> M{Cocok salah satu sumber?}
    M -- Tidak --> K
    M -- Ya --> N{Confidence ≥ ambang<br/>dan fused_score ≥ ambang?}
    N -- Tidak --> K2[LOW_CONFIDENCE + detail jadwal aktif]
    N -- Ya --> P[AUTO_OPEN]
    K --> T[Alert MERAH: kendaraan tidak dikenal]
    Z --> T
    Z2 --> T
    K2 --> U2[Alert AMBER: perlu konfirmasi satpam]
    T --> U{Satpam cek visual}
    U -- Aman --> V[Bypass: gate dibuka manual]
    U -- Tidak aman --> W[Tolak: gate tetap tertutup]
    P --> Q[Perintah buka motor gate]
    Q --> R[Gate terbuka otomatis]
    R --> S[Alert HIJAU: kendaraan terotorisasi]
    S --> X[(gate_logs + foto + metadata kunjungan/BC disimpan)]
    V --> X
    W --> X
    U2 --> X
```

> **Status Bobot Produksi Aktif & Operasional:** Model **YOLOv11n v8 Multi-Class (`nc == 6`, `best.onnx` `10,67 MB`, `99,74 ms` avg CPU 1-thread)** aktif sebagai default produksi dengan 2 kamera depan gerbang per jalur (**Kamera 1 Plat Nomor** mode *Plat-Only* + **Kamera 2 Jenis Kendaraan & Penguat Plat** `GATE_VEHICLE_CACHE` `+6%`), modal konfirmasi 3-status ≥ `77%` (termasuk pengenalan jadwal aktif `/bookings` HRGA + simpan foto bukti otomatis & Dokumen BC), tata letak logbook `/logs` `Waktu (IN | OUT)` (`rowspan="2"`), serta seluruh waktu dikunci ke **GMT+7 (`Asia/Jakarta` / WIB)**. **Model v7 Legacy (`nc == 1`)** tetap didukung penuh untuk kompatibilitas mundur.

---

## 2. Sequence Diagram Detail (UML)

```mermaid
sequenceDiagram
    autonumber
    participant V as Kendaraan / Objek
    participant C as CCTV (Plat Gerbang / Kendaraan & Penguat)
    participant AI as Inference (Single-Pass ONNX + OCR)
    participant GATE as Vehicle-First Gate
    participant API as Backend Flask
    participant DB as SQLite (WAL)
    participant MQ as Motor / Relay Gate
    participant UI as Dashboard Satpam

    V->>C: Objek mendekat (kendaraan / manusia / latar)
    C->>AI: frame (BGR)
    AI->>AI: Single-Pass ONNX nc=6 — vehicles + plates + persons

    AI->>GATE: SceneDetections (vehicles, plates, persons, nc)
    alt Tidak ada kotak kendaraan (manusia bawa plat / pohon / frame kosong)
        GATE-->>AI: FAST-EXIT (0 panggilan OCR)
        AI-->>UI: alasan "Tidak ada kendaraan terdeteksi..." + status deteksi
        Note over AI,UI: PaddleOCR TIDAK dipanggil sama sekali
    else Plat berada di luar kotak kendaraan
        GATE-->>AI: kandidat ditolak (0 panggilan OCR)
        AI-->>UI: alasan "Plat tidak berada di dalam kotak kendaraan"
    else Plat berada di dalam kotak kendaraan
        GATE-->>AI: kandidat diteruskan
        AI->>AI: OCR Perpol 7/2021 (NRKB) + normalisasi
        AI->>AI: hitung fused confidence
        AI->>API: hasil sesi (plate_text, plate_raw_text, vehicle_class, gate)
        API->>DB: INSERT detection_events
        API->>DB: SELECT master_vehicles (plat OR sticker)
        API->>DB: SELECT vehicle_bookings status=ACTIVE dalam rentang waktu (WIB)
        DB-->>API: master match ATAU booking aktif

        alt Tercatat di master_vehicles ATAU vehicle_bookings aktif
            alt confidence ≥ plat_threshold dan fused_score ≥ fused_threshold
                API->>DB: INSERT gate_logs (AUTO_OPEN + metadata kunjungan & dokumen BC dari booking)
                API->>MQ: perintah OPEN
                MQ-->>V: Gate terbuka otomatis
                API-->>UI: alert HIJAU "Cocok dengan Jadwal / Izin aktif (HRGA)"
            else confidence antara floor dan ambang
                API->>DB: INSERT gate_logs (LOW_CONFIDENCE + detail jadwal aktif)
                API-->>UI: alert AMBER "Perlu Konfirmasi Satpam"
            end
        else Tidak cocok / gagal baca
            API->>DB: INSERT gate_logs (NO_MATCH / OCR_FAILED)
            API-->>UI: alert MERAH "Kendaraan Tidak Dikenali" + diagnostik
            UI->>API: (satpam) POST /guard/bypass atau /guard/reject
            API->>DB: UPDATE gate_logs (override_by, note, decision)
            API->>MQ: publish OPEN (bila bypass)
        end
    end
```

---

## 3. State Machine Gate

```mermaid
stateDiagram-v2
    [*] --> IDLE
    IDLE --> CAPTURING : kendaraan terdeteksi
    CAPTURING --> PROCESSING : ≥ 2 gambar terkumpul
    CAPTURING --> IDLE : timeout 3 s (sesi batal)
    PROCESSING --> MATCHED : skor fusi lolos ambang & data cocok
    PROCESSING --> UNKNOWN : skor rendah / tidak ada di database
    MATCHED --> OPENING : perintah MQTT terkirim
    OPENING --> OPEN : sensor gate terbuka
    UNKNOWN --> AWAITING_SATPAM : alert MERAH dikirim
    AWAITING_SATPAM --> OPENING : satpam klik Bypass
    AWAITING_SATPAM --> REJECTED : satpam klik Tolak
    AWAITING_SATPAM --> AWAITING_SATPAM : tetap menunggu (tidak ada timeout otomatis)
    OPEN --> CLOSING : kendaraan lewat
    CLOSING --> IDLE : gate tertutup
    REJECTED --> IDLE
```

---

## 4. Tabel Keputusan

**Lapis 0 — Vehicle-First Containment Gate (khusus model multi-class, `nc >= 6`):**

| Kondisi | Kendaraan | Plat | Hasil | Panggilan OCR |
| :--- | :--- | :--- | :--- | :--- |
| G0 | Tidak ada (hanya `person` bawa plat / pohon / frame kosong) | apa pun | **FAST-EXIT** — *"Tidak ada kendaraan terdeteksi — objek non-kendaraan/manusia membawa plat diabaikan"* | **0** |
| G1 | Ada | di luar kotak kendaraan | Ditolak — *"Plat tidak berada di dalam kotak kendaraan"* | **0** |
| G2 | Ada | irisan/plat ≥ 0.65 **atau** pusat plat di dalam bbox + margin 5% | Lolos ke OCR | ≥ 1 |
| G3 | Model v7 Legacy (`nc == 1`) | apa pun | Gate dilewat (kompatibilitas mundur) | ≥ 1 |

**Lapis 1 — Keputusan akses (setelah OCR):**

| Kondisi | Plat | Stiker | Sumber otorisasi | Hasil | Aksi Sistem |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | Cocok, conf ≥ 0.85 | apa pun | `master_vehicles` | **AUTO_OPEN** | alert HIJAU |
| 2 | Gagal / conf rendah | Cocok, conf ≥ 0.80 | `master_vehicles` | **AUTO_OPEN** | alert HIJAU |
| 3 | Cocok | Cocok | `master_vehicles` | **AUTO_OPEN** (fusi) | alert HIJAU |
| 4 | Cocok tapi kendaraan OPERASIONAL | — | tidak ada booking aktif | **NO_MATCH** | alert MERAH + bypass manual |
| 5 | Cocok tapi kendaraan OPERASIONAL | — | `car_bookings` aktif | **AUTO_OPEN** | alert HIJAU |
| 6 | **Plat hanya terdaftar di `vehicle_bookings` (HRGA), status `ACTIVE`, dalam rentang waktu** | — | `vehicle_bookings` | **AUTO_OPEN** — *"Cocok dengan Jadwal / Izin aktif (HRGA)"* + metadata kunjungan & dokumen BC terisi otomatis | alert HIJAU |
| 7 | Plat di `vehicle_bookings` aktif, tapi conf antara `floor` (0.60) dan ambang (0.85) / `fused_score` < 0.90 | — | `vehicle_bookings` | **LOW_CONFIDENCE** + detail jadwal aktif | alert AMBER |
| 8 | Gagal | Gagal | — | **OCR_FAILED** | alert MERAH + bypass manual |
| 9 | Cocok | — | tidak ada di `master_vehicles` **dan** tidak ada `vehicle_bookings` aktif | **NO_MATCH** | alert MERAH + bypass manual |
| 10 | Apa pun (kendaraan sudah diizinkan satpam) | — | — | **MANUAL_OVERRIDE** | gate dibuka, log + identitas satpam |
| 11 | Apa pun, satpam menilai tidak aman | — | — | **REJECTED** | gate tetap tertutup, log + foto |

Prioritas: *Vehicle-First Containment Gate* (lapis 0) dievaluasi **sebelum OCR**.
Otorisasi datang dari **salah satu** sumber: `master_vehicles` **ATAU**
`vehicle_bookings` yang masih aktif (baris 6). Pencocokan plat kebal spasi dan
huruf besar-kecil (`B 1234 XYZ` == `B1234XYZ`). Stiker berfungsi sebagai
penguat/pengganti plat, bukan penurun keputusan.

---

## 5. Timeline Satu Sesi (contoh normal)

```mermaid
gantt
    title Timeline keputusan gate (target ≤ 1.5 s)
    dateFormat X
    axisFormat %L ms
    section CCTV
    CCTV 1 capture           :a1, 0, 120
    CCTV 2 capture           :a2, 120, 180
    section AI
    Best frame + preprocess  :b1, 180, 420
    OCR plat + decode stiker :b2, 420, 800
    Fusion score             :b3, 800, 880
    section Backend
    Match database           :c1, 880, 1060
    Publish MQTT             :c2, 1060, 1180
    WebSocket alert          :c3, 1060, 1260
    section Gate
    Motor relay bergerak     :d1, 1180, 1450
```

---

## 6. Penanganan Kondisi Gagal

| Skenario | Deteksi | Penanganan |
| :--- | :--- | :--- |
| CCTV 1 mati | Heartbeat timeout 30 s | Alert ke admin, sistem tetap lanjut dengan CCTV 2 saja (min 1 gambar), beri flag `degraded_mode` di log |
| CCTV 2 mati | Heartbeat timeout 30 s | Idem — lanjut dengan CCTV 1 saja |
| Inference server mati | Tidak ada response 5 s | Alert admin, semua deteksi masuk mode manual; satpam bypass |
| MQTT broker mati | Publish gagal 3× retry | Fallback HTTP langsung ke ESP32 (`POST /relay/open`); jika gagal → alert HIJAU tetap tampil tapi gate harus dibuka manual |
| Motor tidak merespons | Tidak ada ACK 2 s | Alert dashboard: "gate gagal terbuka otomatis", satpam buka manual via tombol darurat |
| Database tidak tersedia | Query timeout 2 s | Deteksi diperlakukan `NO_MATCH` (fail-safe: **jangan** buka gate otomatis) |
| Plat terbaca ganda (dua kendaraan) | Dua `session_id` overlap | Sesi lama ditutup sebagai `REJECTED`, sesi terbaru diprioritaskan; keduanya tetap dicatat |
| Stiker rusak / tidak terbaca | `sticker_confidence` = 0 | Jalur plat tetap dipakai; tidak memblokir keputusan |

---

## 7. Interaksi Dashboard Satpam

```mermaid
sequenceDiagram
    participant S as Satpam
    participant UI as Dashboard
    participant API as Backend

    Note over UI: WS alert masuk (< 1 s)
    UI->>S: Pop-up + live snapshot + plat/stiker terbaca
    alt Kendaraan dikenali (HIJAU)
        S->>S: Tidak ada aksi (gate otomatis)
    else Kendaraan tidak dikenal (MERAH)
        S->>UI: Buka panel detail (semua foto CCTV 1 & 2)
        S->>UI: Isi catatan alasan
        alt Aman
            S->>UI: Klik BYPASS
            UI->>API: POST /api/v1/gate/{session_id}/override
            API-->>UI: 200 OK + decision = MANUAL_OVERRIDE
        else Tidak aman
            S->>UI: Klik TOLAK
            UI->>API: POST /api/v1/gate/{session_id}/reject
            API-->>UI: 200 OK + decision = REJECTED
        end
    end
```

---

## 8. Normalisasi & Korelasi Sesi

1. **Pembuatan `session_id`** — dibuat oleh AI worker saat kendaraan pertama masuk area CCTV 1 (format bebas, contoh UUIDv4).
2. **Korelasi** — semua deteksi dari CCTV 1 dan CCTV 2 dengan `captured_at` dalam jendela ≤ `session_window_seconds` (default 3 s) dan `direction` sama dianggap satu sesi.
3. **Penutupan sesi** — terjadi bila:
   - jumlah gambar ≥ `min_images_per_session` **dan** tidak ada deteksi baru selama 1 detik, atau
   - timeout total 5 detik (dipaksa tutup, diproses dengan gambar yang ada).
4. **Best frame** — dipilih per CCTV dengan skor tertinggi `(plat_confidence + sticker_confidence)`; ditandai `is_best_frame = TRUE`.
5. **Fusi** — `fused_score = max(plat_confidence di semua CCTV) + 0.1 × jumlah_cctv_berhasil`, dibatasi ≤ 1.0. Stiker memberi bobot setara plat (`max(sticker_confidence) + 0.1 × jumlah_cctv_berhasil`); keputusan ambil yang tertinggi.

---

## 9. Skema Prioritas Arah (IN/OUT — Arsitektur 4 Kamera)

| Arah / Jalur | CCTV aktif | Aturan & Korelasi |
| :--- | :--- | :--- |
| `IN` (`LANE_IN`) | **CCTV 1** (`cam_in_approach`, 8–12 m, buffer RAM TTL `25 dtk`, bobot `1.0`) + **CCTV 2** (`cam_in_gate`, 2–3 m, mode default **Plat-Only**, bobot `2.0`, prioritas mutlak terdekat) | Kamera `approach` menyimpan pra-baca sementara di RAM (`ApproachEvidenceCache`, tidak menulis `gate_logs` permanen & tidak membuka modal). Saat kendaraan tiba di `gate`, kecocokan plat memperkuat keyakinan **`+6%`** (`approach_corroborated=True`); saat konflik, hasil `gate` menang mutlak. Kebijakan default `registered_only_auto_open=1.0` & modal konfirmasi satpam (≥ `77%`). Log tercatat sebagai `UNCLOSED_IN` sampai kendaraan keluar. |
| `OUT` (`LANE_OUT`) | **CCTV 3** (`cam_out_approach`, 8–12 m, buffer RAM TTL `25 dtk`, bobot `1.0`) + **CCTV 4** (`cam_out_gate`, 2–3 m, mode default **Plat-Only**, bobot `2.0`, prioritas mutlak terdekat) | Mekanisme penguatan sementara `approach → gate` identik dengan `LANE_IN`; konfirmasi keluar di `gate` otomatis memicu *pairing* ke log `IN` terbuka terbaru untuk menghitung `dwell_minutes`. |
| *Cross-Lane Assist* (Opsional, Pasif) | Kamera sisi seberang (`assist_source_code`, bobot `0.75`, flag `is_assist=1`) | **Hanya aktif sebagai fallback** bila sesi primer menghasilkan `OCR_FAILED` atau `LOW_CONFIDENCE`. Dilarang membuat sesi/log arah baru; dilindungi *cross-direction cooldown* (`SGS_CROSS_DIR_COOLDOWN_SECONDS=15`) agar ekor kendaraan yang baru masuk tidak memicu log `OUT` palsu. Detail lengkap di [RENCANA_MULTI_KAMERA_4CH.md](RENCANA_MULTI_KAMERA_4CH.md). |

---

## 10. Catatan Implementasi Prototype

Pada prototype Flask saat ini (`Tugas Citra Digital/prototype/`):

- **Gerbang keras aturan NRKB** — hasil OCR yang melanggar struktur (bagian
  depan huruf, nomor tidak diawali `0`) dianggap tidak terbaca; confidence
  tidak ikut `fused_score`, dan alasan `OCR_FAILED` menjelaskan pelanggaran
  format. Voting antar-frame membuang suara yang melanggar struktur.
- **Tolak distraktor** — kandidat diurutkan `candidate_score` (bingkai plat +
  struktur + kedekatan); subtitle/objek video tidak mengambil slot OCR. Blok
  warna fallback stiker yang gagal didekode dibuang, bukan bukti.
- **Efisiensi CPU** — gamma+CLAHE hanya pada ROI deteksi dan crop plat (bukan
  frame penuh); auto scan memakai jalur `fast` (preview, tanpa simpan log),
  unggahan manual & scan-simpan-log selalu jalur penuh.
- **Ketahanan moiré layar** — median blur 3×3 pada enhancement crop, retry
  berbasis keyakinan (< 0,80), dan margin crop OCR dijaga (`pad_crop`) agar
  tepi huruf tidak terpotong.
- **Optimasi CPU (29 Okt 2026)** — batas thread inferensi
  (`OMP_WAIT_POLICY=PASSIVE`, `SGS_CPU_THREADS`) + jalur cepat OCR recognizer
  tanpa deteksi teks: scan cepat ±1,4 detik (dulu ±4,5) dengan CPU ±53%
  (dulu ~90%). Detail pengukuran: [LAPORAN_KP_TEMUAN.md](LAPORAN_KP_TEMUAN.md).
- **Hardening Logging, IN/OUT, Filter Skor Log & Audit Trail (8 Des 2026)** — penentuan `IN`/`OUT` memakai **Camera-Role Mapping** dari `gate_devices` (`cam_in_*` → `IN`, `cam_out_*` → `OUT`); mode *Auto Scan* mendukung opsi *Auto-simpan log plat valid* (`persist_only_if_plate=1`); hasil evaluasi dengan `fused_score < SGS_MIN_LOG_SCORE` (default `0.60` / 60%) tidak ditulis ke `gate_logs` (`log_skipped_low_score=True`); deduplikasi `_plate_log_duplicate()` dilindungi `_RECENT_LOG_LOCK` (60 detik per arah, 15 detik lintas arah); pairing `IN`↔`OUT` dilindungi *stale pairing guard* (`SGS_MAX_PAIR_DWELL_HOURS=168`) dan *unpair* atomik saat koreksi `OUT → IN`; halaman `/logs` menampilkan panel lipat **Kendaraan Sedang di Dalam Area** (`direction='IN' AND paired_log_id IS NULL AND decision <> 'REJECTED'`); serta seluruh aksi operator tercatat di `audit_logs` dan log aplikasi terotasi di `data/logs/` dengan filter sanitasi kredensial RTSP (`app/logging_config.py`).
- **Optimasi ONNX/OCR, Mode Plat-Only Gate, Modal Konfirmasi (≥ 77%), & `ApproachEvidenceCache` (14 Des 2026)** — `onnxruntime` (`ORT_ENABLE_ALL`) memangkas latensi detektor CPU lokal ke `94,78 ms` avg (`103,62 ms` P95); crop plat kecil/jauh (`< 56 px`) otomatis di-upscale ke `64 px` dengan `cv2.INTER_LANCZOS4` sebelum `PP-OCRv6_medium_rec` (`kg_00102.jpg` → `L1798XF` `82,43%`); anggaran OCR dipangkas ke `MAX_OCR_CALLS_FAST=1`, `MAX_OCR_CALLS_FULL=2`; kamera `gate` default pada mode **Plat-Only** (`object_detection_enabled=0`) dengan toggle cepat di `/camera`; kamera `approach` menyimpan pra-baca sementara di RAM (`ApproachEvidenceCache`, TTL `25 dtk`, non-persisten) untuk memperkuat kamera `gate` **`+6%`** saat cocok (kamera `gate` menang mutlak saat konflik); serta modal konfirmasi otomatis di `/camera` (ambang ≥ `77%`, `POST /api/gate/confirm`) dengan kebijakan default `registered_only_auto_open=1.0` dan akses *read-only* `/bookings` bagi `satpam`.

---

## 11. Referensi

- Harani, N. H., Prianto, C., dan Hasanah, M. (2019). *Deteksi Objek dan Pengenalan Karakter Plat Nomor Kendaraan Indonesia Menggunakan Metode CNN Berbasis Python*. Jurnal Teknik Informatika Vol. 11 No. 3. [PDF](artc/658-Article%20Text-963-1-10-20200213.pdf)
- Subekti, I., Hariyono, R. C. S., dan Sorikhi. (2025). *Pengenalan Plat Nomor Kendaraan Menggunakan Algoritma CNN Berbasis Tensorflow*. Remik Vol. 9 No. 3. DOI [10.33395/remik.v9i3.15169](https://doi.org/10.33395/remik.v9i3.15169). [PDF](artc/15169-Article%20Text-24310-1-10-20250811.pdf)
- [Axelera AI — Home Assistant CCTV Object and Motion Detection Using Metis](https://community.axelera.ai/the-axelera-forum-52/home-assistant-cctv-object-and-motion-detection-using-metis-1226) · [`axelera-ai-hub/voyager-sdk`](https://github.com/axelera-ai-hub/voyager-sdk) — referensi NPU & cascaded pipeline LPR.


---

## 12. Alur Log Kendaraan Terpadu & Kepatuhan (Satpam, HRGA, Bea Cukai)

```mermaid
flowchart TD
    A["Kendaraan Tiba (Pilih Arah: IN / OUT)"] --> B["Scan Kamera / Simulasi / Upload"]
    B --> C["Deteksi YOLO ONNX + OCR Perpol 7/2021"]
    C --> D["Cek master_vehicles & vehicle_bookings (ACTIVE)"]
    D --> E{"Cocok & Skor >= Ambang?"}
    E -- Ya --> F["AUTO_OPEN + Auto-fill Metadata Kategori & Dokumen BC"]
    E -- Tidak --> G["Alert Satpam (NO_MATCH / OCR_FAILED / LOW_CONFIDENCE)"]
    G --> H["Form Dinamis Satpam: Kategori (Mobil Dinas / Karyawan / Kargo BC / Tamu)"]
    H --> I{"Keputusan Satpam"}
    I -- Bypass --> J["MANUAL_OVERRIDE + Catatan Wajib"]
    I -- Tolak --> K["REJECTED (1-klik, tidak masuk daftar Di Dalam)"]
    F --> L{"Arah = OUT?"}
    J --> L
    L -- Ya --> M["Pairing Otomatis ke Log IN Terbuka + Hitung dwell_minutes"]
    L -- Tidak --> N["Tercatat sebagai UNCLOSED_IN (Di Dalam Area)"]
    M --> O[("gate_logs + Snapshot Bukti")]
    N --> O
    K --> O
    O --> P["HRGA: Audit Log, Kelola /bookings, Export CSV"]
    O --> Q["Bea Cukai: Log CARGO_LOGISTIC, Cek Dokumen BC & Segel, Export CSV"]
```

### Matriks RBAC Prototipe

| Peran | Dashboard & Scan (`IN`/`OUT`) | `MANUAL_OVERRIDE` / `REJECTED` | `/bookings` (Jadwal HRGA) | `/vehicles` (Master) | `/logs` & Export CSV | `/api/settings` & `/training` |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **`admin`** | Penuh (+ Simulasi 4CH) | Penuh | Penuh | CRUD Penuh | Semua Kategori | Penuh (+ Health & Audit) |
| **`satpam`** | Penuh (tanpa Simulasi 4CH) | Penuh | Ditolak (403) | *Read-only* | Semua Kategori | Ditolak (403) |
| **`hrga`** | Ringkasan (*Read-only*) | Ditolak (403) | CRUD Penuh | *Read-only* | Semua Kategori | Ditolak (403) |
| **`beacukai`** | Ringkasan Kargo (*Read-only*) | Ditolak (403) | Ditolak (403) | Ditolak (403) | Default `CARGO_LOGISTIC` | Ditolak (403) |
