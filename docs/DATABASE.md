# Database & Relasi — Smart Gate System

> **Cakupan KP:** data hasil pembacaan plat dan pencatatan digital kendaraan.
> Prototipe memakai SQLite. ERD dan DDL PostgreSQL pada bagian 1–8 adalah
> **rancangan target**, bukan skema yang digunakan runtime saat ini. Bagian 9
> mendeskripsikan implementasi SQLite aktual.
>
> `vehicle_bookings` merupakan tabel lokal prototipe, bukan integrasi HRApp.
> Tidak ada tabel/perintah aktuator yang membuktikan gerbang fisik dikendalikan.

Referensi: [PRD.md](PRD.md) · [SYSTEM_FLOW.md](SYSTEM_FLOW.md) · [API.md](API.md) · [TECHNICAL.md](TECHNICAL.md) · [RENCANA_MULTI_KAMERA_4CH.md](RENCANA_MULTI_KAMERA_4CH.md)

DBMS blueprint: **PostgreSQL 16** (+ ekstensi `pgcrypto` dan `pg_trgm`). Runtime prototipe: **SQLite dengan WAL**.

---

## 1. ERD

```mermaid
erDiagram
    users ||--o{ gate_logs : "override_by"
    users ||--o{ car_bookings : "requested_by"
    gate_devices ||--o{ detection_events : "camera_id"
    gate_devices ||--o{ gate_logs : "gate_device_id"
    master_vehicles ||--o{ car_bookings : "vehicle_id"
    master_vehicles ||--o{ gate_logs : "vehicle_id (nullable)"
    gate_logs ||--o{ detection_events : "session_id"

    users {
        uuid id PK
        varchar username UK
        varchar full_name
        varchar role
        boolean is_active
    }
    gate_devices {
        uuid id PK
        varchar code UK
        varchar device_type
        varchar direction
        varchar ip_address
        varchar status
    }
    master_vehicles {
        uuid id PK
        varchar plat_nomor UK
        varchar sticker_code UK
        varchar rfid_tag UK
        varchar jenis
        varchar owner_name
        boolean is_active
    }
    car_bookings {
        uuid id PK
        uuid vehicle_id FK
        uuid requested_by FK
        timestamptz start_time
        timestamptz end_time
        varchar status
    }
    detection_events {
        uuid id PK
        varchar session_id
        uuid camera_id FK
        varchar plat_text
        numeric plat_confidence
        varchar sticker_code
        numeric sticker_confidence
        varchar image_path
    }
    gate_logs {
        uuid id PK
        varchar session_id UK
        uuid vehicle_id FK
        uuid gate_device_id FK
        varchar decision
        varchar match_result
        varchar snapshot_url
        uuid override_by FK
    }
    system_settings {
        varchar key PK
        varchar value
    }
```

---

## 2. DDL

```sql
CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- ============ ENUM ============
CREATE TYPE user_role       AS ENUM ('SATPAM', 'ADMIN', 'SUPERVISOR');
CREATE TYPE device_type     AS ENUM ('CCTV_APPROACH', 'CCTV_GATE', 'GATE_MOTOR', 'RFID_READER');
CREATE TYPE device_dir      AS ENUM ('IN', 'OUT', 'BOTH');
CREATE TYPE device_status   AS ENUM ('ONLINE', 'OFFLINE', 'MAINTENANCE');
CREATE TYPE vehicle_jenis   AS ENUM ('WARGA', 'KARYAWAN', 'OPERASIONAL', 'TAMU');
CREATE TYPE booking_status  AS ENUM ('PENDING', 'APPROVED', 'ACTIVE', 'COMPLETED', 'CANCELLED');
CREATE TYPE match_result    AS ENUM ('MATCH', 'NO_MATCH', 'LOW_CONFIDENCE', 'OCR_FAILED');
CREATE TYPE gate_decision   AS ENUM ('AUTO_OPEN', 'MANUAL_OVERRIDE', 'REJECTED');

-- ============ USERS ============
CREATE TABLE users (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    username      VARCHAR(64)  NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,   -- prototipe: PBKDF2-HMAC-SHA256 (lihat app/auth.py)
    full_name     VARCHAR(128) NOT NULL,
    role          user_role    NOT NULL DEFAULT 'SATPAM',
    is_active     BOOLEAN      NOT NULL DEFAULT TRUE,
    created_at    TIMESTAMPTZ  NOT NULL DEFAULT now(),
    updated_at    TIMESTAMPTZ  NOT NULL DEFAULT now()
);

-- ============ GATE DEVICES ============
CREATE TABLE gate_devices (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    code        VARCHAR(64)  NOT NULL UNIQUE,   -- 'cam_gate_masuk_1', 'gate_in_motor'
    name        VARCHAR(128) NOT NULL,
    device_type device_type  NOT NULL,
    direction   device_dir   NOT NULL DEFAULT 'BOTH',
    ip_address  INET,
    mqtt_topic  VARCHAR(128),
    status      device_status NOT NULL DEFAULT 'OFFLINE',
    last_seen_at TIMESTAMPTZ,
    created_at  TIMESTAMPTZ  NOT NULL DEFAULT now()
);

-- ============ MASTER VEHICLES ============
CREATE TABLE master_vehicles (
    id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    plat_nomor   VARCHAR(16)  NOT NULL UNIQUE,   -- disimpan UPPERCASE tanpa spasi
    sticker_code VARCHAR(64)  UNIQUE,            -- stiker khusus warga/karyawan
    rfid_tag     VARCHAR(64)  UNIQUE,            -- opsional
    jenis        vehicle_jenis NOT NULL DEFAULT 'TAMU',
    owner_name   VARCHAR(128),
    owner_dept   VARCHAR(128),
    phone        VARCHAR(32),
    is_active    BOOLEAN      NOT NULL DEFAULT TRUE,
    created_at   TIMESTAMPTZ  NOT NULL DEFAULT now(),
    updated_at   TIMESTAMPTZ  NOT NULL DEFAULT now()
);

-- ============ CAR BOOKINGS ============
CREATE TABLE car_bookings (
    id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    vehicle_id   UUID NOT NULL REFERENCES master_vehicles(id) ON DELETE RESTRICT,
    requested_by UUID REFERENCES users(id) ON DELETE SET NULL,
    purpose      VARCHAR(255),
    start_time   TIMESTAMPTZ NOT NULL,
    end_time     TIMESTAMPTZ NOT NULL,
    status       booking_status NOT NULL DEFAULT 'APPROVED',
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT chk_booking_range CHECK (end_time > start_time)
);

-- ============ DETECTION EVENTS (raw per frame/gambar) ============
CREATE TABLE detection_events (
    id                 UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id         VARCHAR(64) NOT NULL,     -- korelasi CCTV 1 + CCTV 2
    camera_id          UUID NOT NULL REFERENCES gate_devices(id) ON DELETE RESTRICT,
    direction          device_dir NOT NULL DEFAULT 'IN',
    plat_text          VARCHAR(32),
    plat_confidence    NUMERIC(5,4) CHECK (plat_confidence BETWEEN 0 AND 1),
    sticker_code       VARCHAR(64),
    sticker_confidence NUMERIC(5,4) CHECK (sticker_confidence BETWEEN 0 AND 1),
    is_best_frame      BOOLEAN NOT NULL DEFAULT FALSE,
    image_path         VARCHAR(512) NOT NULL,    -- path di NAS
    captured_at        TIMESTAMPTZ NOT NULL,
    created_at         TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ============ GATE LOGS (hasil akhir per sesi) ============
CREATE TABLE gate_logs (
    id                 UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id         VARCHAR(64) NOT NULL UNIQUE,
    vehicle_id         UUID REFERENCES master_vehicles(id) ON DELETE SET NULL,  -- NULL = tidak dikenal
    gate_device_id     UUID REFERENCES gate_devices(id) ON DELETE SET NULL,
    booking_id         UUID REFERENCES car_bookings(id) ON DELETE SET NULL,
    direction          device_dir NOT NULL DEFAULT 'IN',
    plate_final        VARCHAR(32),
    plate_confidence   NUMERIC(5,4),
    sticker_final      VARCHAR(64),
    sticker_confidence NUMERIC(5,4),
    match_result       match_result NOT NULL,
    decision           gate_decision NOT NULL,
    snapshot_url       VARCHAR(512) NOT NULL,     -- best frame
    snapshot_urls      JSONB NOT NULL DEFAULT '[]'::jsonb, -- semua CCTV di sesi
    override_by        UUID REFERENCES users(id) ON DELETE SET NULL,
    override_note      TEXT,
    override_at        TIMESTAMPTZ,
    created_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    -- audit: bypass wajib punya pelaku + catatan
    CONSTRAINT chk_override_required CHECK (
        decision <> 'MANUAL_OVERRIDE' OR (override_by IS NOT NULL AND override_note IS NOT NULL)
    )
);

-- ============ SYSTEM SETTINGS ============
CREATE TABLE system_settings (
    key         VARCHAR(64) PRIMARY KEY,
    value       TEXT NOT NULL,
    description VARCHAR(255),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
```

---

## 3. Indeks

```sql
CREATE INDEX idx_events_session        ON detection_events(session_id);
CREATE INDEX idx_events_captured       ON detection_events(captured_at DESC);
CREATE INDEX idx_events_best_frame     ON detection_events(session_id) WHERE is_best_frame;

CREATE INDEX idx_logs_created          ON gate_logs(created_at DESC);
CREATE INDEX idx_logs_decision         ON gate_logs(decision);
CREATE INDEX idx_logs_vehicle          ON gate_logs(vehicle_id);
CREATE INDEX idx_logs_match_result     ON gate_logs(match_result);
CREATE INDEX idx_logs_override_by      ON gate_logs(override_by);

CREATE INDEX idx_booking_vehicle_time  ON car_bookings(vehicle_id, start_time, end_time);
CREATE INDEX idx_booking_active        ON car_bookings(status, start_time, end_time);

-- pencarian plat toleran typo OCR (mis. B1234XYZ vs 81234XYZ)
CREATE INDEX idx_vehicles_plat_trgm    ON master_vehicles USING gin (plat_nomor gin_trgm_ops);
```

---

## 4. Query Kunci

### 4.1 Pencocokan kendaraan (plat ATAU stiker)

```sql
SELECT id, plat_nomor, sticker_code, jenis, owner_name, is_active
FROM master_vehicles
WHERE is_active
  AND (plat_nomor = $1 OR sticker_code = $2)
LIMIT 1;
```

### 4.2 Fallback pencarian plat mirip (hanya bila confidence sedang)

```sql
SELECT id, plat_nomor, similarity(plat_nomor, $1) AS sim
FROM master_vehicles
WHERE is_active AND plat_nomor % $1
ORDER BY sim DESC
LIMIT 3;
```

### 4.3 Cek booking aktif pada saat kejadian

```sql
SELECT id
FROM car_bookings
WHERE vehicle_id = $1
  AND status IN ('APPROVED', 'ACTIVE')
  AND $2 BETWEEN start_time AND end_time
LIMIT 1;
```

### 4.4 Ambil seluruh gambar satu sesi

```sql
SELECT e.camera_id, g.code, e.plat_text, e.plat_confidence,
       e.sticker_code, e.sticker_confidence, e.image_path, e.captured_at
FROM detection_events e
JOIN gate_devices g ON g.id = e.camera_id
WHERE e.session_id = $1
ORDER BY e.captured_at;
```

### 4.5 Rekap harian

```sql
SELECT decision, match_result, COUNT(*) AS total
FROM gate_logs
WHERE created_at >= CURRENT_DATE
GROUP BY decision, match_result
ORDER BY total DESC;
```

---

## 5. Data Awal (Seed)

```sql
INSERT INTO system_settings (key, value, description) VALUES
  ('plat_confidence_threshold',     '0.85', 'Ambang minimum confidence plat untuk auto match'),
  ('sticker_confidence_threshold',  '0.80', 'Ambang minimum confidence stiker untuk auto match'),
  ('fused_confidence_threshold',    '0.90', 'Ambang skor fusi untuk AUTO_OPEN tanpa booking'),
  ('session_window_seconds',        '3',    'Jendela korelasi gambar antar CCTV dalam satu sesi'),
  ('min_images_per_session',        '2',    'Minimum jumlah gambar (dari 2 CCTV) sebelum evaluasi'),
  ('require_booking_for_operational','true','Kendaraan operasional wajib punya booking aktif'),
  ('snapshot_retention_days',       '90',   'Retensi file snapshot di NAS'),
  ('log_retention_days',            '365',  'Retensi baris gate_logs');

INSERT INTO gate_devices (code, name, device_type, direction, mqtt_topic) VALUES
  ('cam_in_approach',  'CCTV 1 - Pendekatan Masuk',  'CCTV_APPROACH', 'IN',  NULL),
  ('cam_in_gate',      'CCTV 2 - Gate Masuk',        'CCTV_GATE',     'IN',  NULL),
  ('cam_out_approach', 'CCTV 3 - Pendekatan Keluar', 'CCTV_APPROACH', 'OUT', NULL),
  ('cam_out_gate',     'CCTV 4 - Gate Keluar',       'CCTV_GATE',     'OUT', NULL),
  ('gate_in_motor',    'Motor Gate Masuk',           'GATE_MOTOR',    'IN',  'gate/in/motor/cmd'),
  ('gate_out_motor',   'Motor Gate Keluar',          'GATE_MOTOR',    'OUT', 'gate/out/motor/cmd');
```

---

## 6. Retensi & Backup

| Data | Retensi | Aksi |
| :--- | :--- | :--- |
| `detection_events` | 90 hari | `DELETE` harian via pg_cron |
| `gate_logs` | 365 hari | Arsip ke tabel `gate_logs_archive`, lalu `DELETE` |
| File snapshot di NAS | 90 hari | Pembersihan oleh job `snapshot-cleanup` |
| Backup PostgreSQL | Harian | `pg_dump` ke NAS, retensi 30 hari |

```sql
-- contoh job harian
DELETE FROM detection_events WHERE captured_at < now() - INTERVAL '90 days';
DELETE FROM gate_logs        WHERE created_at  < now() - INTERVAL '365 days';
```

---

## 7. Catatan Integritas

- `chk_override_required` menjamin setiap bypass menyertakan pelaku dan alasan — inilah bukti audit yang tidak dapat dilewati aplikasi.
- `gate_logs.vehicle_id` sengaja `NULLABLE`; `NULL` berarti **kendaraan tidak dikenal** dan pasangan yang sah adalah `match_result = 'NO_MATCH'`.
- Normalisasi `plat_nomor` dilakukan di aplikasi: uppercase, hapus spasi/tanda hubung — sebelum `INSERT` maupun `SELECT`.
- `session_id` disimpan sebagai `VARCHAR(64)` (bukan UUID khusus) agar AI worker bebas memakai format apa pun asalkan unik per kendaraan-lewat.

---

## 8. Referensi

- Subekti, I., Hariyono, R. C. S., dan Sorikhi. (2025). *Pengenalan Plat Nomor Kendaraan Menggunakan Algoritma CNN Berbasis Tensorflow*. Remik Vol. 9 No. 3. DOI [10.33395/remik.v9i3.15169](https://doi.org/10.33395/remik.v9i3.15169). [PDF](artc/15169-Article%20Text-24310-1-10-20250811.pdf)
- Harani, N. H., Prianto, C., dan Hasanah, M. (2019). *Deteksi Objek dan Pengenalan Karakter Plat Nomor Kendaraan Indonesia Menggunakan Metode CNN Berbasis Python*. Jurnal Teknik Informatika Vol. 11 No. 3. [PDF](artc/658-Article%20Text-963-1-10-20200213.pdf)


---

## 9. Implementasi Prototipe SQLite — Log Kendaraan (`app/db/`)

Untuk pencatatan kendaraan dan kebutuhan aplikasi prototipe (`Tugas Citra Digital/prototype/app/db/`), tabel `gate_logs` dan `users` diperluas dengan migrasi otomatis idempoten tanpa memutus database SQLite lama. Tabel `vehicle_bookings` tetap lokal dan tidak melakukan sinkronisasi ke HRApp:

### 9.1 Kolom Baru pada `gate_logs`
| Kolom | Tipe & Constraint | Keterangan |
| :--- | :--- | :--- |
| `direction` | `TEXT NOT NULL DEFAULT 'IN'` (`'IN'`, `'OUT'`) | Arah pergerakan kendaraan di gerbang. |
| `visit_category` | `TEXT NOT NULL DEFAULT 'GUEST'` (`'COMPANY_CAR'`, `'EMPLOYEE'`, `'CARGO_LOGISTIC'`, `'GUEST'`) | Klasifikasi operasional kendaraan. |
| `paired_log_id` | `INTEGER NULL REFERENCES gate_logs(id)` | Tautan dua arah antara log `IN` dan log `OUT` pada plat nomor yang sama. |
| `dwell_minutes` | `INTEGER NULL` | Durasi kunjungan otomatis (menit) dari selisih waktu `IN` ke `OUT`. |
| `driver_or_guest_name` | `TEXT NOT NULL DEFAULT ''` | Nama pengemudi / tamu / sopir. |
| `company_or_vendor` | `TEXT NOT NULL DEFAULT ''` | Nama perusahaan / instansi / ekspedisi. |
| `visit_purpose_or_host` | `TEXT NOT NULL DEFAULT ''` | Tujuan kunjungan / PIC HRGA / departemen / gudang. |
| `bc_doc_type` | `TEXT NOT NULL DEFAULT 'NONE'` (`'NONE'`, `'BC 2.3'`, `'BC 2.5'`, `'BC 2.7'`, `'BC 4.0'`, `'BC 4.1'`, `'SURAT_JALAN'`) | Jenis dokumen kepabeanan atau surat jalan. |
| `bc_doc_number` | `TEXT NOT NULL DEFAULT ''` | Nomor dokumen pabean / nomor aju / nomor surat jalan. |
| `seal_number` | `TEXT NOT NULL DEFAULT ''` | Nomor segel kontainer/box (*seal*). |

**Indeks tambahan:**
- `idx_gate_logs_dir_cat_created ON gate_logs(direction, visit_category, created_at DESC)` — mempercepat filter HRGA & Bea Cukai.
- `idx_gate_logs_bc_doc ON gate_logs(bc_doc_number)` — mempercepat pencarian berdasarkan nomor dokumen pabean.

### 9.2 Tabel `vehicle_bookings` (Jadwal & Izin HRGA)
```sql
CREATE TABLE IF NOT EXISTS vehicle_bookings (
    id                     INTEGER PRIMARY KEY AUTOINCREMENT,
    plate_number           TEXT NOT NULL,
    visit_category         TEXT NOT NULL DEFAULT 'GUEST',
    driver_or_guest_name   TEXT NOT NULL DEFAULT '',
    company_or_vendor      TEXT NOT NULL DEFAULT '',
    visit_purpose_or_host  TEXT NOT NULL DEFAULT '',
    bc_doc_type            TEXT NOT NULL DEFAULT 'NONE',
    bc_doc_number          TEXT NOT NULL DEFAULT '',
    valid_from             TEXT NOT NULL,
    valid_until            TEXT NOT NULL,
    status                 TEXT NOT NULL DEFAULT 'ACTIVE'
                           CHECK (status IN ('ACTIVE', 'USED', 'EXPIRED', 'CANCELLED')),
    created_by             TEXT NOT NULL DEFAULT '',
    created_at             TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);
CREATE INDEX IF NOT EXISTS idx_vehicle_bookings_plate_status ON vehicle_bookings(plate_number, status);
```

### 9.3 Mekanisme Pairing `IN` ↔ `OUT`, Stale Guard, Unpair Atomik & Daftar Kendaraan di Dalam
- **Auto-Pairing & Stale Guard**: Ketika log baru disimpan dengan `direction='OUT'` (atau log diperbarui menjadi `direction='OUT'`), fungsi `_pair_exit_in_tx()` mencari log `direction='IN'` terbaru dengan `paired_log_id IS NULL` dan nomor plat (tanpa spasi, *case-insensitive*) yang cocok, menghubungkan kedua baris secara timbal balik (`paired_log_id`), serta menghitung `dwell_minutes = max(0, round((t_out - t_in) / 60))`. Pairing dibatasi maksimal `SGS_MAX_PAIR_DWELL_HOURS` (default `168` jam / 7 hari).
- **Unpair Atomik (`OUT` → `IN`)**: Bila operator mengubah arah log `OUT` yang sudah berpasangan kembali menjadi `IN` lewat `update_gate_log_metadata()`, sistem secara atomik mereset `paired_log_id = NULL` dan `dwell_minutes = NULL` pada kedua baris log terkait.
- **Konsistensi Waktu Lokal (WIB) & Status Efektif `EXPIRED`**: Seluruh default timestamp dan perbandingan waktu di `app/db.py` menggunakan `datetime('now', 'localtime')` / `date('now', 'localtime')` agar selaras dengan input `datetime-local` di `/bookings`. Query `list_vehicle_bookings()` otomatis mengevaluasi status efektif `EXPIRED` untuk jadwal `ACTIVE` yang melewati `valid_until`.
- **Metrik `UNCLOSED_CARGO_IN` & `list_inside_vehicles()`**: `db.stats()` memisahkan `UNCLOSED_CARGO_IN` (khusus `CARGO_LOGISTIC` untuk KPI Bea Cukai) dari `UNCLOSED_IN`; `db.list_inside_vehicles()` mengambil seluruh kendaraan `direction='IN' AND paired_log_id IS NULL AND decision <> 'REJECTED'` beserta `elapsed_minutes` real-time untuk panel **Kendaraan Sedang di Dalam Area** di `/logs`.

### 9.4 Ekstensi Skema Multi-Kamera 4 Channel (Terimplementasi di `app/db.py`)
Untuk mendukung 4 kamera simultan (`2 IN + 2 OUT`) dalam mode hybrid RTSP + USB Webcam serta *Controlled Cross-Lane Assist* (detail lengkap di [RENCANA_MULTI_KAMERA_4CH.md](RENCANA_MULTI_KAMERA_4CH.md)), skema SQLite prototipe (`app/db.py`) telah diperluas secara idempoten melalui `_migrate()` dengan:
- **`gate_devices`**: penambahan kolom `code` (`UNIQUE`), `lane_id` (`LANE_IN` / `LANE_OUT`), `source_type` (`rtsp` / `webcam` / `manual`), `sub_rtsp_url`, `webcam_device_id`, `roi_json`, `priority` (`1`=gate, `2`=approach), `assist_source_code`, `status`, dan `last_seen_at`, serta seed default 4 kamera (`cam_in_approach`, `cam_in_gate`, `cam_out_approach`, `cam_out_gate`).
- **`detection_events`**: penambahan kolom `device_id` (FK ke `gate_devices`), `camera_code`, `direction`, dan `is_assist` (`0`/`1`).
- **`gate_logs`**: penambahan kolom `primary_device_id` (FK ke `gate_devices`), `lane_id`, dan `assist_used` (`0`/`1`).

### 9.5 Tabel Jejak Audit Operator (`audit_logs`) & Concurrency SQLite
- Setiap koneksi SQLite di `app/db.py:connect()` menegakkan `PRAGMA journal_mode = WAL`, `PRAGMA busy_timeout = 5000`, `PRAGMA synchronous = NORMAL`, dan `PRAGMA foreign_keys = ON` agar penulisan log paralel dari 4 kamera bebas error `database is locked`.
- Tabel **`audit_logs`** (`id, actor, role, action, target_type, target_id, details_json, ip_address, created_at`) mencatat aksi administratif & keamanan secara terpisah dari `gate_logs` (login sukses/gagal/rate-limited, logout, override/tolak/update metadata log, CRUD kendaraan & booking, perubahan konfigurasi kamera 4CH dengan URL RTSP tersamar, dan perubahan `system_settings`).
