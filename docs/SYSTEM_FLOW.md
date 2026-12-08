# System Flow — Enterprise Smart Gate System

> **Catatan lingkup & implementasi aktual:** Fitur stiker QR dan RFID dalam dokumen ini adalah
> **rencana pengembangan mendatang / bahan skripsi**. Lingkup produksi/prototipe aktual saat ini:
> pengenalan plat nomor TNKB (**Python + Flask + Waitress `--prod` + SQLite WAL + YOLOv11n v7 ONNX + PaddleOCR** + aturan NRKB Perpol No. 7 Tahun 2021 + keputusan *fail-safe*).

Referensi: [PRD.md](PRD.md) · [DATABASE.md](DATABASE.md) · [API.md](API.md) · [TECHNICAL.md](TECHNICAL.md) · [RENCANA_MULTI_KAMERA_4CH.md](RENCANA_MULTI_KAMERA_4CH.md)

---

## 1. Alur Utama (High Level)

```mermaid
flowchart TD
    A[Kendaraan mendekat] --> B[CCTV 1: ambil frame kendaraan]
    B --> C[Baca plat nomor + stiker khusus]
    C --> D[CCTV 2 dekat gate: ambil frame plat/stiker]
    D --> E{Minimal 2 gambar dari 2 CCTV?}
    E -- Belum --> F[Tunggu dalam session window 3 detik]
    F --> E
    E -- Ya --> G[Image processing: best frame, deskew, denoise, contrast]
    G --> H[OCR plat + decode stiker per gambar]
    H --> I[Fusion score: plat_conf + sticker_conf + jumlah sumber]
    I --> J{Plat akurasi tinggi ATAU stiker sesuai?}
    J -- Tidak --> K[match_result = NO_MATCH / OCR_FAILED]
    J -- Ya --> L[Pencocokan ke database master_vehicles]
    L --> M{Data cocok?}
    M -- Tidak --> K
    M -- Ya --> N{Kendaraan operasional?}
    N -- Ya --> O{Ada booking aktif?}
    O -- Tidak --> K
    O -- Ya --> P[MATCH]
    N -- Tidak --> P
    P --> Q[Perintah MQTT ke motor gate]
    Q --> R[Gate terbuka otomatis]
    R --> S[Alert HIJAU: kendaraan warga/karyawan]
    K --> T[Alert MERAH: kendaraan tidak dikenal]
    T --> U{Satpam cek visual}
    U -- Aman --> V[Bypass: gate dibuka manual]
    U -- Tidak aman --> W[Tolak: gate tetap tertutup]
    S --> X[(gate_logs + foto disimpan)]
    V --> X
    W --> X
```

---

## 2. Sequence Diagram Detail

```mermaid
sequenceDiagram
    autonumber
    participant V as Kendaraan
    participant C1 as CCTV 1 (pendekatan)
    participant C2 as CCTV 2 (gate)
    participant AI as Inference Server (YOLOv8+OCR)
    participant API as Backend FastAPI
    participant DB as PostgreSQL
    participant MQ as MQTT Broker
    participant M as Motor / Relay Gate
    participant UI as Dashboard Satpam

    V->>C1: Kendaraan masuk radius 5-10 m
    C1->>AI: frame kendaraan (plat + stiker)
    V->>C2: Kendaraan tiba di gate
    C2->>AI: frame plat / stiker

    AI->>AI: best-frame selection + preprocessing
    AI->>AI: OCR plat + decode stiker
    AI->>AI: hitung fused confidence
    AI->>API: POST /api/v1/detection/push (per gambar, session_id sama)
    API->>DB: INSERT detection_events
    AI->>API: POST /api/v1/detection/session/close
    API->>DB: SELECT master_vehicles (plat OR sticker)
    API->>DB: SELECT car_bookings (bila operasional)
    DB-->>API: hasil pencocokan
    API->>DB: INSERT gate_logs (decision, snapshot_url, snapshot_urls)

    alt Data cocok
        API->>MQ: publish gate/in/motor/cmd = OPEN
        MQ->>M: relay aktif
        M-->>V: Gate terbuka
        API-->>UI: WS alert HIJAU "kendaraan warga/karyawan"
    else Tidak cocok / gagal baca
        API-->>UI: WS alert MERAH "kendaraan tidak dikenal"
        UI->>API: (satpam cek visual) POST /override atau /reject
        API->>DB: UPDATE gate_logs (override_by, note, decision)
        API->>MQ: publish OPEN (bila bypass)
        MQ->>M: relay aktif
        M-->>V: Gate terbuka manual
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

| Kondisi | Plat | Stiker | Booking | Hasil | Aksi Sistem |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 1 | Cocok, conf ≥ 0.85 | apa pun | tidak perlu | **MATCH** | AUTO_OPEN + alert HIJAU |
| 2 | Gagal / conf rendah | Cocok, conf ≥ 0.80 | tidak perlu | **MATCH** | AUTO_OPEN + alert HIJAU |
| 3 | Cocok | Cocok | tidak perlu | **MATCH** (fusi) | AUTO_OPEN + alert HIJAU |
| 4 | Cocok tapi kendaraan OPERASIONAL | — | tidak ada booking aktif | **NO_MATCH** | alert MERAH + bypass manual |
| 5 | Cocok tapi kendaraan OPERASIONAL | — | ada booking aktif | **MATCH** | AUTO_OPEN + alert HIJAU |
| 6 | Gagal | Gagal | — | **OCR_FAILED** | alert MERAH + bypass manual |
| 7 | Cocok | — | — | tidak terdaftar di DB | **NO_MATCH** | alert MERAH + bypass manual |
| 8 | Apa pun (kendaraan sudah diizinkan satpam) | — | — | **MANUAL_OVERRIDE** | gate dibuka, log + identitas satpam |
| 9 | Apa pun, satpam menilai tidak aman | — | — | **REJECTED** | gate tetap tertutup, log + foto |

Prioritas: baris 4 (booking) dievaluasi **setelah** identitas kendaraan cocok. Stiker berfungsi sebagai penguat/pengganti plat, bukan penurun keputusan.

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
| `IN` (`LANE_IN`) | **CCTV 1** (`cam_in_approach`, 8–12 m, bobot `1.0`) + **CCTV 2** (`cam_in_gate`, 2–3 m, bobot `2.0`, prioritas tinggi) | Wajib match di `master_vehicles`; kendaraan operasional wajib booking aktif (`vehicle_bookings` / `car_bookings`). Log tercatat sebagai `UNCLOSED_IN` sampai kendaraan keluar. |
| `OUT` (`LANE_OUT`) | **CCTV 3** (`cam_out_approach`, 8–12 m, bobot `1.0`) + **CCTV 4** (`cam_out_gate`, 2–3 m, bobot `2.0`, prioritas tinggi) | Match di `master_vehicles` membuka gate keluar dan otomatis memicu *pairing* ke log `IN` terbuka terbaru untuk menghitung `dwell_minutes`. |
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
