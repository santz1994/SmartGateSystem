# Changelog

All notable changes to **Smart Gate System** are documented in this file.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

> **Catatan status:** Entri changelog adalah riwayat perubahan kode prototipe,
> bukan pernyataan bahwa fitur telah dipakai pada lokasi KP. Istilah historis
> `AUTO_OPEN` berarti keputusan otorisasi pada aplikasi; tidak ada aktuator
> gerbang fisik atau integrasi HRApp yang dibuktikan oleh entri-entri ini.
> Cakupan KP adalah pembacaan plat dan digitalisasi pencatatan kendaraan.

## [2026-12-31 (React + Vite + TypeScript Industrial SPA & JSON API Layer)] — Migrasi Frontend SPA `/app/*`, API JSON Lengkap, & Multi-Stage Docker (`APP_VERSION = "2026.12.31a"`)

### Added
- **Lapisan Flask JSON API Lengkap (`app/routes/auth.py`, `vehicles.py`, `dashboard.py`, `logs.py`, `admin.py`, `app/web.py`)**:
  - Menambahkan `GET /api/auth/me`, `POST /api/auth/login`, `POST /api/auth/logout` dengan rate-limiting & audit logging.
  - Menambahkan CRUD JSON `GET/POST/PUT/DELETE /api/vehicles` (termasuk fallback *soft-deactivate* bila direferensikan `gate_logs`) serta `GET/POST/PUT/PATCH /api/bookings` dan `/api/bookings/<id>/status` dengan penegakan RBAC + CSRF (`POST`/`PUT`/`PATCH`/`DELETE`).
  - Menambahkan `GET /api/dashboard/summary`, `GET /api/logs/<id>` (termasuk pasangan `IN↔OUT`, dwell time, detection events, dan URL 7 tahap pipeline via `ensure_log_pipeline_stages()`), serta `GET /api/training/summary`.
- **Frontend SPA React 19 + Vite + TypeScript + Tailwind CSS v4 (`Tugas Citra Digital/prototype/frontend/`)**:
  - Palet **Solid Industrial Dark/Light** (toggle persisten di `localStorage`), Slim Sticky Topbar (`52px`) + mobile drawer (`≤ 860px`), Role Hierarchy Badges, `DataTable`, `PlateChip`, `Modal`, `ConfirmDialog`, `ImageLightbox` (`1:1`), `Toast`, dan typed API client (`src/lib/api.ts`) dengan injeksi `X-CSRF-Token` otomatis.
  - Paritas penuh untuk seluruh 11 halaman operasional: `/login`, `/` (Dashboard + polling 3 dtk + Simulator 4CH), `/camera` (4CH WebRTC/RTSP + overlay `object-fit: contain` + modal konfirmasi ≥ 77%), `/cameras/settings` (kalibrasi ROI 3×3 + batch save), `/upload`, `/logs`, `/logs/:id` (galeri 7 tahap), `/vehicles`, `/bookings` (WIB local datetime + read-only satpam), `/training`, dan `/audit-logs`.
  - 0 inline `style={}` dan 0 CDN eksternal — lolos CSP ketat Flask (`style-src 'self'`).
- **Penyajian `/app/*` & Multi-Stage Docker (`app/routes/spa.py`, `app/config.py`, `Dockerfile`, `docker-compose.coolify.yml`, `.env.example`)**:
  - Blueprint `spa.py` menyajikan bundle Vite di `/app/*` (`Cache-Control: immutable` untuk `/app/assets/*`, `no-cache` untuk `index.html`) tanpa merusak rute Jinja2 legacy (`SGS_UI_MODE=legacy|spa`).
  - `Dockerfile` 2-tahap (`node:22-alpine` → `python:3.11-slim`) menghasilkan single-container Coolify tanpa runtime Node.js di produksi.
- **Pengujian & QA (`tests/test_pipeline.py`)**: Menambahkan `test_phase1_spa_json_apis()` dan `test_phase4_spa_serving_and_ui_mode()` — total **567/567 pemeriksaan lulus (0 failed, 0 errors)**, serta QA browser langsung di `1440×900`, `1366×768`, dan `375×812` pada 4 role (`admin`, `satpam1`, `hrga1`, `beacukai1`) dengan 0 console error, 0 CSP violation, dan 0 HTTP 404.

---

## [2026-12-23 (Klarifikasi Keputusan Otorisasi Aplikasi)] — Pemisahan Bahasa UI dari Aktuasi Gerbang

### Changed
- Label, pesan, dan alasan keputusan `AUTO_OPEN`/`MANUAL_OVERRIDE` menegaskan bahwa hasilnya adalah keputusan yang dicatat aplikasi, bukan konfirmasi gerbang fisik terbuka.
- Istilah jadwal aktif diperjelas sebagai jadwal/izin lokal; modul `/bookings` tidak terhubung ke HRApp.

## [2026-12-21 (7-Stage YOLO-to-OCR Plate Reading Pipeline Visualization)] — Galeri 7 Tahap Pengolahan Citra di Detail Log (`/logs/<id>`) & On-Demand Backfill (`APP_VERSION = "2026.12.21a"`)

### Added
- **Visualisasi 7 Tahap Pipeline Pelacakan & Pembacaan Plat Nomor (`app/service.py`, `app/routes/logs.py`, `app/templates/log_detail.html`, `app/static/style.css`)**:
  - Menambahkan `service.save_plate_pipeline_stages()` untuk menyimpan 7 tahap berurutan pada setiap deteksi baru (`/upload`, `/camera`, dan konfirmasi modal `/api/gate/confirm`): **Tahap 1 Pelacakan & Deteksi YOLO** → **Tahap 2 Citra Frame RGB** → **Tahap 3 Citra Frame Grayscale** → **Tahap 4 Crop Plat YOLO (RGB)** → **Tahap 5 Crop Plat Grayscale** → **Tahap 6 Crop Plat Enhanced** → **Tahap 7 Siap Baca OCR** (`deglare()` + `INTER_LANCZOS4` ≥ 64px + label hasil baca PaddleOCR).
  - Menambahkan `service.ensure_log_pipeline_stages()` untuk menghasilkan & men-cache ke-7 tahap secara *on-demand* saat halaman `/logs/<id>` dibuka pada log lama.
  - Memperbarui galeri `.stages--pipeline` pada `log_detail.html` dengan badge `Tahap 1`–`Tahap 7`, judul, deskripsi teknis, dan dukungan klik Lightbox zoom `1:1` (tetap 0 inline style & CSP ketat).
- **Uji Regresi (`tests/test_pipeline.py`)**: Pembaruan `APP_VERSION == "2026.12.21a"` dan verifikasi penyimpanan 7 tahap pipeline — total **528/528 pemeriksaan lulus (0 failed, 0 errors)**.

---

## [2026-12-17 (Vehicle + Plate Crop Evidence & Laptop 1280–1366px Layout Polish)] — Foto Kendaraan & Crop Plat di Log, Dashboard Full-Width, & Perbaikan Clipping Layar Laptop (`APP_VERSION = "2026.12.17a"`)

### Added
- **Bukti Foto Kendaraan + Crop Plat Nomor Terpadu (`app/service.py`, `app/routes/dashboard.py`, `app/routes/logs.py`, `app/templates/dashboard.html`, `logs.html`, `log_detail.html`, `app/static/js/core.js`, `style.css`)**:
  - Menambahkan helper `service.find_plate_crop_url(session_id)` serta penyimpanan otomatis crop plat (`stages/confirm_plate_crop.png`) saat konfirmasi modal `/camera` (`_save_preview_snapshot()`).
  - Kolom foto pada Dashboard (`LOG TERBARU`), `/logs`, `/logs/<id>` (`Snapshot Bukti (Kendaraan & Plat)`), dan hasil evaluasi `/upload` kini menampilkan **foto kendaraan beranotasi** sekaligus **crop plat nomor** (`.thumb-plate` / `.snapshot-plate`) yang dapat diperbesar `1:1` lewat Lightbox.
- **Uji Regresi (`tests/test_pipeline.py`)**: Pembaruan `APP_VERSION == "2026.12.17a"` dan verifikasi `service.find_plate_crop_url` — total **527/527 pemeriksaan lulus (0 failed, 0 errors)**.

### Fixed
- **Perbaikan Clipping Layar Laptop `1366×768` & `1280×720` (`dashboard.html`, `logs.html`, `audit_logs.html`, `camera.html`, `log_detail.html`, `style.css`)**:
  - Memindahkan kartu `LOG TERBARU` di Dashboard menjadi **full-width** di bawah `.dash-workspace` agar tombol `Ringkas` & `Detail` tidak terpotong (`0px` horizontal scroll).
  - Mengubah `.cam-health-card strong` agar wrap rapi 2 baris (`white-space: normal`) tanpa pemotongan `...`.
  - Menambahkan header kolom `Aksi` pada tabel `/logs` dengan padding lebih ringkas (`8px 9px`), menghapus *nested vertical scroll* sempit pada `/audit-logs` & melonggarkan `.audit-json` (`max-height: 360px`), menambahkan atribut `name="device_<code >"` pada `<select class="slot-device">` di `/camera` (0 peringatan DevTools), serta memperbaiki *double-escape* `&amp;` pada judul panel tindakan di `/logs/<id>`.

---

## [2026-12-15 (Post-Redesign Polish Phase A & B — Desktop/Mobile, Modal Data Parity & WCAG A11y)] — Perbaikan Cascade Topbar, Overflow Mobile 375px, Sticky Table Header, Macro DRY, & Aksesibilitas (`APP_VERSION = "2026.12.15b"`)

### Added
- **Ikon Lokal & Aksesibilitas WCAG (`app/static/favicon.svg`, `app/templates/base.html`, `app/templates/login.html`)**:
  - Menambahkan `app/static/favicon.svg` (menghilangkan `404 /favicon.ico`), tautan *Skip-to-Main-Content* (`.skip-link` → `#main-content`), `aria-hidden="true"` pada glyph ikon, serta `width="84" height="54" loading="lazy"` pada `img.thumb`.
- **Macro DRY `log_quick_btn(...)` (`app/templates/partials/macros.html`, `dashboard.html`, `logs.html`)**: Mengekstrak 5 blok duplikat tombol `.js-log-quick` menjadi satu macro Jinja2 terpusat.
- **UX Asinkron & Pengaman Interaksi (`app/static/js/log_detail.js`, `audit_logs.js`, `upload.js`, `dashboard.js`, `core.js`)**:
  - Konfirmasi modal `showConfirm(..., { variant: 'danger' })` sebelum aksi `reject` di `/logs/<id>`.
  - Shimmer skeleton rows & status `.is-loading` saat memuat `/audit-logs`.
  - Validasi ukuran/jumlah berkas (`MAX_FILES=6`, `MAX_BYTES=16 MB`) + pembersihan `URL.revokeObjectURL` saat `pagehide` di `/upload`.
  - Proteksi fokus keyboard saat polling di `dashboard.js` serta restorasi fokus aman saat menutup `#lightbox-dialog` di atas `#log-quick-modal`.
- **Uji Regresi (`tests/test_pipeline.py`)**: Verifikasi paritas `data-score`/`data-reason` pada `/logs`, `.skip-link`, `#main-content`, `GET /static/favicon.svg == 200`, serta `APP_VERSION == "2026.12.15b"` — total **526/526 pemeriksaan lulus (0 failed, 0 errors)**.

### Fixed
- **Cascade `#nav-toggle` & Layout Desktop/Mobile (`app/static/style.css`, `camera.html`, `dashboard.html`)**:
  - Memindahkan aturan `button.nav-toggle, .nav-toggle { display: none; }` setelah `button.btn-icon` agar tombol hamburger `☰` tidak tampil di desktop (`1440×900` & `1366×768`) dan tetap `inline-grid` di `≤ 860px`.
  - Menutup *horizontal overflow* `/camera` dan *right-edge clipping* `/training` di mobile `375×812` (`min-width: 0`, wrap badge/control bar, `overflow-wrap: anywhere` pada `table.kv`), menerapkan `.table-scroll--page` (`max-height: calc(100dvh - 240px)`) untuk sticky `thead th`, memperbesar `.cam-stage` di `≥ 1400px` (`clamp(210px, 31vh, 360px)`), menyelaraskan `.cam-interval-field` di toolbar `/camera`, menambahkan state `:active`, menaikkan `.btn-sm` ke `min-height: 40px` pada `≤ 640px`, serta menyesuaikan pesan kosong `Log Terbaru` di Dashboard untuk peran *read-only* (`beacukai`, `hrga`).
- **Paritas Data `#log-quick-modal` di `/logs` (`app/routes/logs.py`, `app/templates/logs.html`)**: Menambahkan `fused_score` dan `reason` di `_group_log_entries()` sehingga `#log-quick-modal` pada `/logs` menampilkan `Skor Fusi` dan `Alasan` aktual.
- **Semantik Form WCAG & Label UI (`app/templates/upload.html`, `log_detail.html`, `vehicles.html`)**: Menambahkan `id="guard-officer" name="guard_officer"` pada input petugas, mengganti 3 `<label>` non-control dengan `.field-label` + `aria-labelledby`, serta merapikan label tampilan `warga` → `Internal / Operasional` (nilai DB tetap `warga`).

---

## [2026-12-15 (UI/UX Redesign — Clean Cyber-Industrial Dark Theme & Unified Modal Engine)] — Redesign Frontend Fase 1–5, 6 Modal Terpadu, Full-Width Tables, & Sinkronisasi KPI `UNCLOSED_IN`

### Added
- **Design System Clean Cyber-Industrial Dark Theme (`app/static/style.css`, `APP_VERSION = "2026.12.15a"`)**:
  - Token `:root` slate industri solid (`#0f172a`, `#1e293b`, `#162032`, `#0b1120`, `#334155`, `#818cf8`, `#fbbf24`, semantik WCAG AA), `font-variant-numeric: tabular-nums`, inline `<code>` netral, serta komponen **License-Plate Chip (`.plate-chip` / `.plate-lg`)** anti-wrap untuk keterbacaan plat TNKB `< 1 detik`.
  - **Button Taxonomy seragam** (`.btn-primary`, `.btn-secondary`, `.btn-success`, `.btn-warning`, `.btn-danger`, `.btn-ghost`, `.btn-icon`, `.btn-toggle`, `.is-loading`) dan **Role Hierarchy Badges** berbeda tegas per peran (`ADMIN`, `SATPAM`, `HRGA`, `BEA CUKAI`).
- **Refined Slim Sticky Topbar (`52px`) & Mobile Collapse (`app/templates/base.html`, `app/static/js/core.js`)**:
  - Menjaga 100% lebar horizontal desktop (`1366×768`) untuk grid 4 kamera & tabel lebar, sekaligus melipat navigasi mobile (`≤ 860px`) ke tombol `#nav-toggle` agar sticky header tidak memakan tinggi layar ponsel.
- **Unified Modal Engine & 6 Modal Terpadu (`app/static/js/core.js`, `app/templates/partials/log_quick_modal.html`, `app/static/js/vehicles.js`, `app/static/js/bookings.js`)**:
  1. **`#vehicle-modal` (`/vehicles`)**: Mengubah layout 2-kolom sempit menjadi **Full-Width Table (100%)** + modal CRUD 2-kolom (`+ Tambah Kendaraan` & edit instan `0ms`, backward-compatible `?edit=<id>`).
  2. **`#booking-modal` (`/bookings`)**: **Full-Width Table (100%)** + modal CRUD 2-kolom dengan pre-fill waktu lokal WIB, dibungkus ketat `{% if can_edit %}` (absen penuh untuk peran `satpam`).
  3. **`#log-quick-modal` (`/` & `/logs`)**: Pratinjau cepat snapshot, metadata, tautan pasangan `IN↔OUT`, serta Bypass/Reject instan via `POST /api/logs/<id>/action` (diletakkan di luar 5 kontainer polling Dashboard).
  4. **`#confirm-dialog` Upgraded**: Mendukung judul konteks, varian `danger`/`warning`/`primary` (termasuk konfirmasi ganti model YOLO di `/training`), dan fokus aman pada `Batal` untuk aksi destruktif.
  5. **`#lightbox-dialog` Zoom `1:1`**: Diperluas ke tahap pipeline `/logs/<id>` dan plot evaluasi `/training` dengan toggle `Perbesar 1:1` / `Pas Layar`.
  6. **`#gate-confirm-modal` Polished (`/camera` ≥ 77%)**: Banner status hijau (*Authorized*) vs amber (*Unregistered*), plaque plat besar `.plate-chip.plate-lg`, input `.form-grid-2`, dan petunjuk keyboard `Enter ↵` / `Esc`.
- **Peningkatan Operasional per Halaman (`login.html`, `dashboard.html`, `camera.html`, `camera_settings.html`, `upload.html`, `logs.html`, `log_detail.html`, `training.html`, `audit_logs.html`)**:
  - Toggle Lihat/Sembunyikan password di `/login`; re-prioritas Dashboard (Antrean Satpam & Log Terbaru naik ke kolom kiri utama 65%, Simulasi Admin di `<details class="sim-drawer">` kanan); grid `/camera` 4CH lebih padat (`clamp(190px, 27vh, 320px)` + `max-height: 62vh` saat `.cols-1`); dropdown `.field-full` & grid panduan ROI `3×3` di `/cameras/settings`; `.file-dropzone` drag-and-drop + thumbnail pratinjau di `/upload`; tabel 70 epoch scrollable (`max-height: 360px`) & sanitasi path bobot lintas OS di `/training`; serta smart deep-link target ter-escape di `/audit-logs`.
- **Uji Regresi Fase 5 (`tests/test_pipeline.py::test_phase5_cyber_industrial_ui_and_modals`)**: Memverifikasi keberadaan seluruh modal, RBAC `satpam`/`hrga`/`admin`, konsistensi KPI `UNCLOSED_IN`, header CSP ketat, `APP_VERSION == "2026.12.15a"`, serta 0 temuan statis inline style/handler/script/CDN — total **525/525 pemeriksaan lulus (0 failed, 0 errors)**.

### Fixed
- **Sinkronisasi KPI `UNCLOSED_IN` (`app/db/logs_repo.py`)**: Menambahkan `AND decision <> 'REJECTED'` pada `stats()` (`unclosed_in`, `unclosed_cargo_in`, `active_guest_company`) dan filter `UNCLOSED_IN` di `_build_gate_log_where()` agar angka *Kendaraan di Dalam Area* antara Dashboard dan `/logs` konsisten 100%.

### Changed
- **Blueprint & Dokumentasi**: Menandai `docs/UI_UX_REDESIGN_BLUEPRINT.md` sebagai `IMPLEMENTED` serta memperbarui `docs/AUDIT_UI_UX_FRONTEND.md`, `README.md`, `Tugas Citra Digital/prototype/README.md`, dan `docs/LAPORAN_KP_TEMUAN.md`.

---

## [2026-12-14 (v8 Dual Front-Gate, Logbook `/logs`, Foto/BC & WIB GMT+7)] — 2 Kamera Depan Gerbang, Tata Letak Logbook `Waktu (IN | OUT)`, Perbaikan Foto & Dokumen BC, & Zona Waktu GMT+7 Jakarta

### Added
- **Arsitektur 2 Kamera Depan Gerbang per Jalur (`app/db/schema.py`, `app/db/connection.py`, `app/db/cameras_repo.py`, `app/service.py`, `app/templates/camera*.html`, `app/static/js/camera*.js`)**:
  - Menghilangkan peran lama `approach` di antarmuka dan menggantinya dengan 2 peran kamera depan gerbang (migrasi idempoten `_migrate_gate_devices_roles()`):
    1. **Depan Gerbang 1 — Plat Nomor (`PLAT GERBANG`, `gate`)**: Mode cepat **Plat + OCR Saja** (`object_detection_enabled=0`), prioritas 1, penentu utama & pemicu modal konfirmasi.
    2. **Depan Gerbang 2 — Jenis Kendaraan & Penguat Plat (`KENDARAAN & PENGUAT`, `gate_vehicle`)**: Deteksi objek 6 kelas (`car`/`motorcycle`/`bus`/`truck`) + penguat pembacaan plat sementara di RAM (`GATE_VEHICLE_CACHE`, TTL 25 detik, non-persisten) yang menyuplai jenis kendaraan ke Kamera 1 sekaligus memperkuat akurasi plat **`+6%`** saat cocok (Kamera 1 tetap menang mutlak bila konflik).
- **Tata Letak Logbook Gerbang `/logs` (`app/routes/logs.py`, `app/db/logs_repo.py`, `app/templates/logs.html`, `app/static/style.css`)**:
  - Header 2 baris: **`Tanggal`** | **`Plat Nomor`** | **`Driver`** | **`Vendor`** | **`Waktu` (`IN` | `OUT`)** | **`Foto`** | **`Dokumen`** | **`Detail`**.
  - Pasangan log `IN` ↔ `OUT` otomatis dikelompokkan dalam 1 blok `rowspan="2"` (format tanggal `DD-MM-YYYY`, aksen kuning untuk `IN`, hijau untuk `OUT`, sel kosong gelap diagonal) baik di UI gelap maupun mode cetak (`@media print`).
- **Standarisasi Zona Waktu GMT+7 (`Asia/Jakarta` / WIB) (`app/db/connection.py`, `app/db/*_repo.py`, `app/db/schema.py`, `app/service.py`, `app/routes/logs.py`, `app/logging_config.py`, `app/static/js/logs.js`)**:
  - Seluruh timestamp SQLite (`datetime('now', '+7 hours')`, `date('now', '+7 hours')`), helper Python (`db.now_wib()`, `db.now_wib_str()`, `db.today_wib_str()`), file log (`smartgate.log`/`error.log`), nama ekspor CSV/foto, dan preset tanggal `/logs` dikunci eksplisit ke **GMT+7 (WIB)**.
- **Upload Foto Bukti Manual & Preview Cache Modal (`app/service.py`, `app/routes/logs.py`, `app/templates/log_detail.html`, `app/static/js/log_detail.js`, `app/static/js/core.js`)**:
  - Cache frame preview di RAM (`_PREVIEW_SNAPSHOT_CACHE`) agar konfirmasi modal `/camera` (`POST /api/gate/confirm`) otomatis menyimpan foto bukti beranotasi ke `data/snapshots/<session_id>/confirm.jpg`.
  - Endpoint `POST /api/logs/<id>/photo` + form unggah/ganti foto bukti di `/logs/<id>` dan zoom lightbox pada `img.thumb` maupun `img.snapshot`.
- **Unit Test Regresi (`tests/test_pipeline.py`)**: Penambahan pengujian 2 kamera depan gerbang (`gate_vehicle` → `gate`), penyimpanan foto otomatis modal & upload `/api/logs/<id>/photo`, Dokumen BC lintas kategori, tata letak logbook `rowspan="2"`, modal 3-status `/bookings` aktif (`S 1028 ET`), dan zona waktu GMT+7 (WIB) — total **512/512 pemeriksaan lulus (0 failed, 0 errors)**.

### Fixed
- **Pengenalan Jadwal Aktif `/bookings` di Modal `/camera` (`app/service.py`, `app/static/js/camera.js`)**: Kendaraan yang terdaftar di jadwal/izin aktif HRGA (`/bookings`, mis. `S 1028 ET`) kini dikenali sebagai **`TERDAFTAR DI JADWAL / IZIN (HRGA)`** (`has_active_booking=True`, `is_authorized=True`) dan dapat langsung dikonfirmasi via `confirm_registered` → `AUTO_OPEN`.
- **Dokumen BC / Surat Jalan & Segel (`app/templates/logs.html`, `app/templates/log_detail.html`, `app/templates/dashboard.html`, `app/templates/camera.html`, `app/static/js/log_detail.js`, `app/static/js/camera.js`, `app/db/logs_repo.py`)**:
  - Nomor dokumen (`bc_doc_number`) & segel kini selalu tampil dan terhitung di ringkasan `Kargo / Dok. BC` meski `bc_doc_type == 'NONE'`.
  - Panel input **Dokumen BC / Surat Jalan & Segel** dibuka untuk semua kategori kunjungan di `/logs/<id>` (tidak lagi terhapus saat menyimpan kategori non-kargo) serta tersedia langsung di modal konfirmasi `/camera`.
- **Anti-Halusinasi Awalan `D` & Stabilitas Tampilan `/camera` (`app/ocr.py`, `app/detect_yolo.py`, `app/service.py`, `app/static/style.css`)**: Menghapus pemetaan paksa `"1"->"D"`/`"I"->"D"` pada `_PREFIX_FIX`, memprioritaskan crop ketat YOLO (`OCR_PADDING_X=0.03`, `OCR_PADDING_Y=0.05`), serta mengunci tinggi baris status `.cam-status-line` / `.slot-status` agar tampilan kamera tidak naik-turun saat auto-scan.

---

## [2026-12-14 (v8 Operational Polish, Approach Cache & KP Figures)] — Akselerasi `onnxruntime`, Mode Plat-Only Gate, Modal Konfirmasi ≥ 77%, Upscale Lanczos, `ApproachEvidenceCache`, & Paket Gambar KP

### Added
- **Mode Kamera Depan Gerbang Plat-Only & Toggle Deteksi Objek (`app/db/schema.py`, `app/db/cameras_repo.py`, `app/routes/cameras.py`, `app/routes/dashboard.py`, `app/templates/camera.html`, `app/templates/camera_settings.html`)**:
  - Kolom `object_detection_enabled` (migrasi `ALTER TABLE` idempoten; default `0` untuk `gate`, `1` untuk `approach`), alias rute `/camera-settings` & `PUT /api/cameras/<id>`, checkbox konfigurasi per slot, toggle cepat per slot & global di `/camera`, serta dukungan parameter `object_detect=0/1` di `POST /api/evaluate`.
- **Kebijakan Kendaraan Terdaftar & Modal Konfirmasi Satpam (≥ 77%) (`app/config.py`, `app/fusion.py`, `app/service.py`, `app/routes/logs.py`, `app/static/js/camera.js`, `app/static/style.css`)**:
  - Setting `registered_only_auto_open=1.0` & `modal_confidence_threshold=0.77`, parameter `registered_only` pada `fusion.decide()`, endpoint `POST /api/gate/confirm` (`confirm_registered` dengan verifikasi ulang fail-safe `master_vehicles`, `bypass`, `reject`) yang mencatat `gate_logs` + `audit_logs` (`GATE_CONFIRM_REGISTERED`, `MANUAL_OVERRIDE`, `REJECTED`), serta modal konfirmasi otomatis di `/camera` dengan jeda/lanjut auto-scan dan cooldown 25 detik.
- **`ApproachEvidenceCache` — Buffer Sementara RAM (TTL 25 detik) (`app/service.py`, `app/config.py`, `app/static/js/camera.js`)**:
  - Kamera `approach` menyimpan pra-baca valid sementara di RAM (`TTL 25 dtk`, non-persisten — tidak menulis `gate_logs` permanen & tidak membuka modal sendiri). Saat kamera `gate` (terdekat) membaca plat yang sama pada jalur sama, skor keyakinan diperkuat **`+6%`** (`approach_corroborated=True`); saat konflik, kamera `gate` tetap menang mutlak.
- **Paket Gambar Akademik Laporan KP 300 DPI (`tools/generate_kp_figures.py`, `docs/images/laporan_kp/`)**:
  - Generator reprodusibel untuk 8 gambar siap cetak 300 DPI (`01_perbandingan_yolo11n_vs_yolov8n_dataset_v8.png` s.d. `08_uji_vehicle_first_dan_gate_mode.png`) + katalog caption akademik `DAFTAR_GAMBAR_KP.md`, tertaut di `docs/LAPORAN_KP_TEMUAN.md`.
- **Unit Test Regresi (`tests/test_pipeline.py`)**: Penambahan 38 pemeriksaan baru (guard `<= 40%` area, mode Plat-Only, `onnxruntime`, `registered_only`, `/api/gate/confirm`, `valid_until = hari ini`, durasi booking 0 detik, RBAC read-only `satpam` `/bookings`, `PUT /api/cameras/<id>`, dan `ApproachEvidenceCache`) — total **496/496 pemeriksaan lulus (0 failed, 0 errors)**.

### Fixed
- **Akselerasi ONNX CPU & Anggaran OCR (`app/pipeline.py`, `app/detect_yolo.py`, `app/service.py`)**:
  - Instalasi `onnxruntime` (`ORT_ENABLE_ALL`) di `.venv` menurunkan latensi detektor CPU lokal dari `154,27 ms` (`P95 322,48 ms`) menjadi **`94,78 ms` (`P95 103,62 ms`)** (**38,6% lebih cepat**).
  - Pemangkasan `MAX_OCR_CALLS_FAST=1`, `MAX_OCR_CALLS_FULL=2`, *tight crop* YOLO (`OCR_PADDING_X=0.08`, `OCR_PADDING_Y=0.10`), menonaktifkan fallback `detect_plates_classic()` & `frame_text_candidate()` saat YOLO aktif di mode cepat, serta guard geometris `plate_inside_vehicle()` (`pw <= vw`, `ph <= vh`, `plate_area <= 40% vehicle_area`).
- **OCR Plat Kecil/Jauh (`app/ocr.py`, `app/service.py`)**: Upscale otomatis crop `< 56 px → 64 px` memakai `cv2.INTER_LANCZOS4` sebelum `PP-OCRv6_medium_rec` mencegah karakter tipis menyatu (`kg_00102.jpg` kini terbaca tepat **`L1798XF`** `82,43%`, bukan `D`).
- **Presisi Overlay 1:1 & UI Multi-Kamera (`app/service.py`, `app/static/js/camera.js`, `app/static/js/camera_settings.js`, `app/templates/camera_settings.html`)**:
  - Menambahkan `frame_width`/`frame_height` di payload evaluasi + perhitungan `object-fit: contain` agar kotak overlay menempel tepat 1:1.
  - Tombol **Simpan Pengaturan Global** ikut menyimpan seluruh kartu slot yang berubah (`data-dirty="1"`), penambahan tombol **Muat Daftar Webcam**, dan perpindahan stream webcam *real-time* saat dropdown perangkat di `/camera` diubah.
- **Audit `/vehicles` & `/bookings` (`app/db/vehicles_repo.py`, `app/routes/vehicles.py`, `app/templates/bookings.html`, `app/templates/base.html`)**: Perbaikan batas `valid_until >= date('now', 'localtime')` di `find_vehicle()`, penolakan booking durasi 0 detik (`valid_from >= valid_until`), serta akses *read-only* `GET /bookings` dan tautan menu bagi `satpam`.

---

## [2026-12-14 (Dataset v8 Multi-Class Weights Integration)] — Integrasi Bobot YOLO11n dan YOLOv8n pada dataset v8 (6 kelas), Perbaikan Loader/Generasi, & Pemutakhiran `/training`

### Added
- **Integrasi Artefak YOLO11n dan YOLOv8n pada dataset v8 (6 kelas, 70 epoch)**:
  - **YOLO11n (dataset v8) (`smartgate-colab-v8-yolo11n`, default produksi)**: `best.onnx` (`10,67 MB`, `[1, 10, 8400]`, `nc=6`), `best.pt` (`5,50 MB`), Test Hold-out mAP@50 `77,53%` (6 kelas) / `93,54%` (`number-plate`), ONNX CPU 1-thread `99,74 ms` avg / `114,19 ms` P95, paritas PyTorch ↔ ONNX `5/5 exact match`, serta *Vehicle-First Gate* `100%` (`2/2`, `0` OCR) pada *unseen hard-negative* dan `119/328` (`36,28%`) *fast-exit* di test set.
  - **YOLOv8n (dataset v8) (`smartgate-colab-v8-yolov8n`, pembanding)**: `best.onnx` (`12,78 MB`, `nc=6`), `best.pt` (`6,50 MB`), Test Hold-out mAP@50 `74,90%` (6 kelas) / `93,12%` (`number-plate`), ONNX CPU 1-thread `143,86 ms` avg / `171,60 ms` P95, paritas `5/5 exact match`.
- **Upgrade `tools/fetch_weights.py`**: Menargetkan `runs/detect/smartgate-colab-v8-{yolo11n,yolov8n}/`, menambahkan flag `--force` untuk menimpa artefak lama secara aman, menyalin `teacher_audit_report.json` serta seluruh bukti visual `visual_samples/sample_vis_*.jpg`, dan tetap menolak stub Git LFS (`< 1 MB`).
- **Unit Test Regresi v8 (`tests/test_pipeline.py`)**: Pembaruan `test_model_variant()` (verifikasi default `yolo11n` & switch `yolov8n` memuat `best.onnx` generasi `v8`, `nc=6`, `multi_class=True`, plus `generation_of()` pada `smartgate-artifacts-Y*` & legacy v7 `nc=1`) dan penambahan `test_fetch_weights_v8()` — total **458 pemeriksaan lulus (0 failed, 0 errors)**.

### Fixed
- **Deteksi Generasi & Prioritas Bobot (`app/config.py`, `app/detect_yolo.py`)**:
  - Memperbaiki urutan `YOLO_ONNX_CANDIDATES` dan `YOLO_MODEL_CANDIDATES` agar kandidat `v8` dan folder `smartgate-artifacts-Y11N`/`Y8N` selalu dievaluasi sebelum fallback legacy `smartgate-colab-v7-*`.
  - Memperbaiki bug `generation_of(path, nc=None)` yang sebelumnya memaksa path `smartgate-artifacts-Y*` menjadi `"v7"`; kini membaca parameter `nc`, `evaluation_summary.json` saudara, atau dimensi output tensor ONNX sebelum fallback `"v7"`.
  - Memperbarui `available_variants()`, `status()`, dan `model_info()` agar mengekspor metrik lengkap v8 (`test_map50`, `plate_test_map50`, `onnx_cpu_avg_ms`, `onnx_cpu_p95_ms`, `fast_exit_skipped`, `hard_negative_ocr_calls`) secara kompatibel mundur dengan v7.
- **Resolver Dinamis Halaman `/training` (`app/routes/admin.py`, `app/templates/training.html`)**:
  - Mengganti konstanta statis direktori training dengan `_active_train_run_dir()` yang mengikuti `detect_yolo.current_variant()` sehingga metrik, tabel epoch, status bobot `best.onnx` & `best.pt`, serta plot `confusion_matrix.png` otomatis berubah saat admin menukar `yolo11n` ↔ `yolov8n`.
  - Memperbarui template `/training` untuk menampilkan generasi & mode *Vehicle-First Gate*, `Test mAP@50 (6 kelas)` & `Test number-plate mAP@50`, latensi ONNX CPU 1-thread, serta ringkasan *fast-exit* dengan guard Jinja aman.
- **`.env.example`**: Memperbarui contoh `SGS_YOLO_WEIGHTS` ke `runs/detect/smartgate-colab-v8-yolo11n/weights/best.onnx`.

### Changed
- **Sinkronisasi Dokumentasi Proyek**: Memperbarui `README.md`, `Tugas Citra Digital/prototype/README.md`, `docs/TECHNICAL.md`, `docs/TRAINING_GUIDE.md`, `docs/SYSTEM_FLOW.md`, `docs/PRESENTASI.md`, `docs/LAPORAN_KP_TEMUAN.md`, dan `docs/TUGAS_PENGOLAHAN_CITRA_DIGITAL.md` ke angka resmi **YOLO11n (dataset v8)** & **YOLOv8n (dataset v8)** dengan tetap mempertahankan v7 sebagai *baseline* historis.

---

## [2026-12-14 (v8 Dataset Clean Rebuild & Colab Hardening)] — Clean Rebuild Perpol 7/2021, Teacher Audit GPU T4, ONNX Parity & Anti-Leakage

### Added
- **`tools/rebuild_clean_dataset.py`**: Pipeline *clean rebuild* dataset v8 dari sumber bersih dengan *pre-flight check* sumber mentah (ZIP lokal & kredensial API), guard path dilindungi (`data/`, `dataset_extra/ocr_reference/`, `SOURCES.md`, `runs/`, `.venv/`), pembersihan folder lama ke Recycle Bin via `send2trash`, filter kualitas OpenCV, deduplikasi `SHA-256` + *near-duplicate* `dHash` 64-bit, kategorisasi fisik v8 memakai `app/pipeline.py::plate_inside_vehicle()` + aturan Perpol No. 7 Tahun 2021 (*close-up plate guard* `_is_closeup_plate()` & seleksi confidence ketat), hold-out `test/` 10% stratified anti-leakage, auto-labeling 6 kelas, dan 5-Fold Stratified Group CV.
- **`tools/audit_teacher_gpu.py`**: Skrip *Teacher Audit* berbasis `yolo11l.pt` dengan auto-detect CUDA (`device=0` di Colab GPU T4, fallback CPU) untuk memisahkan `kendaraan/mobil/`, `kendaraan/motor/`, `plat_nomor/`, dan **`kendaraan/campuran/`** (scene jalan ramai multi-kendaraan $\ge 2$ kelas) serta memperbarui label 6 kelas dan manifest `train.txt`/`val.txt`/`test.txt`.
- **Hardening Pipeline Training Colab v8 (`a_YOLOv11n.ipynb` & `a_YOLOv8n.ipynb`, lokal di `.gitignore`)**:
  - Persistensi dataset ter-audit `smartgate-dataset-v8-audited.zip` ke Google Drive (`USE_AUDITED_ZIP_IF_AVAILABLE = True`) agar `YOLO11n` dan `YOLOv8n` dilatih pada dataset & 5-Fold split yang 100% identik, dengan pengaman peringatan tegas pada fallback `gdown`.
  - Checkpoint berkala ke Google Drive (`CHECKPOINT_EVERY_N_EPOCHS = 10`) dan opsi `RESUME_TRAINING` dari `last.pt`.
  - Evaluasi *unseen* `hard_negative_fast_exit_rate` anti-*data leakage* (hanya dari `test/hard_negatives/` dan/atau `fold_{FOLD_INDEX}_val.txt`).
  - **ONNX vs PyTorch Parity Check (`nc=6`)** memakai decoder identik `app/detect_yolo.py` pada 5 gambar nyata `test/images/`, tersimpan ke `evaluation_summary.json::onnx_parity_check`.
  - Penerapan `_is_closeup_plate()` saat audit label hold-out `test/` serta penyimpanan 8–10 bukti visual overlay *Vehicle-First* (`visual_samples/sample_vis_*.jpg`) ke dalam arsip artefak ZIP.
- **Unit Test Regresi (`tests/test_pipeline.py`)**: Penambahan pengujian *pre-flight check*, protected path guard, filter kualitas, deduplikasi `SHA-256` + `dHash`, guard Perpol 7/2021, `audit_teacher_gpu`, dan dukungan `prepare_kfold --multiclass` pada `kendaraan/campuran/` (total **443 pemeriksaan lulus**).

### Fixed
- **`tools/eval_dataset.py`**: `read_labels()` kini menyaring khusus `class_id == 0` (`number-plate`) agar evaluasi lokalisasi plat tetap akurat pada label 6-kelas v8.
- **`.gitignore`**: Menambahkan `docs/api/`, `yolo11l.pt`, dan `yolov8l.pt` agar kredensial API lokal dan bobot teacher besar tidak pernah ikut ter-commit.

---

## [2026-12-11 (v8 Vehicle-First)] — Multi-Class 6 Kelas, Containment Gate, Otorisasi `/bookings`, & Tooling Dataset

### Added
- **Skema 6 kelas pada dataset v8 (multi-class) (`plat-nomor/data_v8_multiclass.yaml`)**: `0 number-plate`, `1 car`, `2 motorcycle`, `3 bus`, `4 truck`, `5 person` dengan konstanta `PLATE_CLASS_ID`, `VEHICLE_CLASS_IDS = {1,2,3,4}`, `PERSON_CLASS_ID`, `MULTI_CLASS_MIN_NC = 6` di `app/config.py`. Detektor membaca `nc` model otomatis dari bentuk keluaran ONNX `(1, 4+nc, anchors)`, metadata `names` Ultralytics, atau `model.names` untuk `.pt`.
- **`tools/categorize_dataset.py`**: Pemindai & kategorisasi **seluruh foto sumber nyata** di `plat-nomor/` ke kategori Vehicle-First (`plate_in_vehicle`, `person_with_plate`, `plate_outside`, `plate_no_vehicle`, `vehicle_no_plate`, `person_only`, `background`, `empty_label`) memakai model COCO nyata dan fungsi `plate_inside_vehicle()` yang sama persis dengan runtime, plus opsi `--manifest` (JSON per foto), `--split`, `--limit`, dan `--dry-run`.
- **`docs/DATASET_CATEGORIZATION.md`**: Dokumentasi lengkap kebijakan foto nyata & kategorisasi dataset — inventaris seluruh lokasi data (jumlah foto nyata per folder), diagram Mermaid alur kategorisasi Vehicle-First, tabel definisi & distribusi 8 kategori, panduan `tools/categorize_dataset.py` + `tools/autolabel_multiclass.py`, hasil pembersihan data (move/hapus/dedup), serta temuan **7 label OCR yang bertentangan** (ambiguitas `O/0`, `D/0`, `1/7`) untuk ditinjau manual. Dihubungkan dari `README.md`, `docs/TECHNICAL.md`, `docs/SYSTEM_FLOW.md`, dan `docs/TRAINING_GUIDE.md`.
- **Single-Pass Multi-Class Detection (`app/detect_yolo.py`)**: `detect_objects()` mengembalikan `SceneDetections` (`vehicles`, `plates`, `persons`) lengkap dengan `bbox`, `class_name`, dan `confidence` dalam satu kali inferensi ONNX (tanpa memuat PyTorch di runtime web). Prioritas kandidat bobot `runs/detect/smartgate-colab-v8-yolo11n/weights/best.onnx` → `smartgate-colab-v8-yolov8n` → fallback otomatis ke artefak **v7** (`smartgate-artifacts-Y11N` / `smartgate-artifacts-Y8N`).
- **Vehicle-First Containment Gate (`app/pipeline.py`, `app/service.py`)**: Pada `nc >= 6`, kandidat `number-plate` hanya diteruskan ke OCR bila (1) ada minimal satu kotak kendaraan, (2) `intersection_area / plate_area >= 0.65` **atau** pusat plat di dalam bbox kendaraan + margin `5%`, dan (3) plat tidak sekadar di kotak `person` tanpa kendaraan. **Fast-Exit 0 panggilan OCR** dengan alasan *"Tidak ada kendaraan terdeteksi — objek non-kendaraan/manusia membawa plat diabaikan"*.
- **Backward Compatibility v7 (`nc == 1`)**: Model legacy `number-plate` otomatis melewati containment gate tanpa error maupun regresi perilaku.
- **Overlay Kendaraan & Plat (`app/static/js/camera.js`)**: Kotak kendaraan **cyan `#00e5ff`** dengan label `car 0.91` / `motorcycle 0.88` / `truck 0.85`, kotak plat **hijau `#22e06a`** di dalam kendaraan, serta `person` tipis/redup sebagai info diagnostik yang tidak pernah memicu OCR.
- **Panel Diagnostik Gagal Baca (`app/static/js/core.js`, `app/static/style.css`)**: `#cam-result` kini menampilkan alasan spesifik (`data.reason`), status deteksi kendaraan (`vehicle_class` / tidak terdeteksi), status Vehicle-First Gate, dan teks mentah OCR (`plate_raw_text`) untuk status *"Kendaraan Tidak Dikenali (Gagal Baca)"* termasuk mode preview cepat `fast=1`.
- **`tools/autolabel_multiclass.py`**: Semi-auto-labeling 6 kelas yang **mempertahankan seluruh label `0 number-plate`**, menambahkan kelas `1..5` dari pretrained COCO (`2→1`, `3→2`, `5→3`, `7→4`, `0→5`), mendukung `--dry-run`, ringkasan statistik jumlah label per kelas, `--stats-json`, dan mode hard-negative `person_with_plate` (hanya `5 person`) / `trees_walls` (`.txt` kosong = background negatif).
- **Stratifikasi 6 Kelas + Background (`tools/prepare_kfold.py --multiclass`)**: Profil kelas (`background`, `plate`, `plate+veh12+person`, `veh34`, `person`, dst.) ikut menjadi dimensi stratifikasi, dan YAML fold ditulis dengan `nc: 6`. Tanpa flag, perilaku k-fold v7 tetap identik.
- **Notebook Colab v8 (`plat-nomor/a_YOLOv11n.ipynb`, `a_YOLOv8n.ipynb`)**: `EXPERIMENT_NAME = smartgate-colab-v8-{yolo11n|yolov8n}`, cell semi-auto-labeling 6 kelas + slot hard-negative distraktor (manusia bawa plat, pohon, dinding), evaluasi **mAP@50 per kelas**, simulasi *Vehicle-First Containment Gate*, ekspor `best.onnx` CPU-friendly (`opset=18`, `dynamic=False`), dan benchmark **ONNX CPU 1-thread** untuk profil Dell Inspiron 5570.
- **61 Pemeriksaan Regresi Baru (`tests/test_pipeline.py`)** — `test_vehicle_first_containment_gate`, `test_fast_exit_zero_ocr_calls`, `test_bookings_only_vehicle_auto_open`, `test_autolabel_multiclass_mapping` (total **362 pemeriksaan lulus**).

### Fixed
- **Otorisasi `vehicle_bookings` pada `/bookings` (`app/fusion.py`, `app/service.py`)**: Plat yang hanya terdaftar di **Jadwal / Izin** (`vehicle_bookings`) tanpa masuk `master_vehicles` sebelumnya selalu ditolak `NO_MATCH` karena `fusion.decide()` hanya memeriksa `match` (`master_vehicles`) dan mengabaikan `vbk`. Kini `fusion.decide(..., vehicle_booking=vbk)` memperlakukan jadwal **aktif** (status `ACTIVE`, dalam rentang `valid_from`–`valid_until` waktu lokal WIB) sebagai sumber otorisasi setara: `plate_confidence >= plat_confidence_threshold` dan `fused_score >= fused_confidence_threshold` → **`AUTO_OPEN`** dengan alasan *"Cocok dengan Jadwal / Izin aktif (HRGA)"* + metadata kunjungan & dokumen BC otomatis terisi ke `gate_logs`; confidence antara `floor` dan ambang → **`LOW_CONFIDENCE`** dengan detail jadwal aktif tampil di log.
- **Pencocokan Plat Kebal Spasi & Huruf Besar-Kecil (`app/db/vehicles_repo.py`)**: `normalize_plate_key()` + ekspresi SQL yang menghapus spasi/tab/baris-baru dan menyeragamkan kapital pada `master_vehicles`, `car_bookings`, dan `vehicle_bookings` sehingga input `POST /bookings/save` (`B 1234 XYZ`) selalu cocok dengan hasil OCR (`B1234XYZ`).

### Changed
- **`FrameResult` / `EvaluationResult` (`app/service.py`)**: Menambahkan `vehicle_classes`, `vehicle_detected`, `gate_active`, `gate_passed`, `gate_fast_exit`, `gate_reason`, `model_nc`, `detector_backend`, `matched_vehicle_booking`, dan `plate_raw_text` ke JSON `POST /api/evaluate`; setiap `detections[]` kini memuat `class_name` dan penanda `rejected`.
- **`pipeline.annotate`**: Warna kotak disamakan dengan overlay kamera (kendaraan cyan, plat hijau, stiker oranye, person abu-abu) dan kandidat yang ditolak gate diberi label `[ditolak gate]`.
- **`app/config.py`**: Prioritas kandidat bobot v8 → v7, konstanta skema kelas & ambang containment (`CONTAINMENT_OVERLAP_MIN=0.65`, `CONTAINMENT_CENTER_MARGIN=0.05`), serta `APP_VERSION` cache-busting ke `2026.12.11a`.
- **Dokumentasi (`docs/SYSTEM_FLOW.md`, `docs/TECHNICAL.md`, `docs/TRAINING_GUIDE.md`, `README.md`)**: Diagram Mermaid *flowchart* & *sequence UML* diperbarui ke alur **Vehicle-First** (Deteksi Kendaraan → Validasi Plat di Dalam Kotak Kendaraan → Skip OCR bila Non-Kendaraan/Manusia → OCR Perpol 7/2021 → Cek `master_vehicles` **ATAU** `vehicle_bookings` aktif → `AUTO_OPEN`), ditambah tabel keputusan lapis gate, skema 6 kelas, strategi hard-negative, dan profil CPU Dell Inspiron 5570 (i5-8250U, 12 GB RAM, Single-Pass ONNX, `SGS_CPU_THREADS=4`, `OMP_WAIT_POLICY=PASSIVE`, RAM ≤ 1,5 GB).

### Removed
- **Colab `.ipynb` dari Git**: `*.ipynb` ditambahkan ke `.gitignore` dan dilepas dari index (`git rm --cached`) — berkas tetap utuh di disk lokal.
- **Seluruh Citra Sintetis/Demo (`data/samples/*.jpg`, `tools/make_samples.py`)**: 12 gambar hasil render `app/simulate.py` dihapus permanen dari repo beserta generatornya. **Kebijakan: hanya foto nyata yang boleh dipakai.** Slot `data/samples/` kini diisi 12 **foto nyata** plat nomor Indonesia dari Wikimedia Commons (berlisensi bebas — CC BY-SA 3.0/4.0, CC BY 2.0, CC0) dengan atribusi lengkap di `dataset_extra/SOURCES.md` dan `data/samples/SOURCES.md`. Folder `data/samples/` di-`.gitignore` agar foto berlisensi tidak didistribusikan ulang lewat git.

## [2026-12-08 (Fase 3–4)] — Laporan & Master Data, Modularisasi Blueprints, DB Repository, Worker Lifecycle & Frontend JS (Audit 27/27 Tuntas)

### Added
- **Paginasi & Ringkasan Dinamis `/logs` (`REP-01`, `REP-02`)**: Menambahkan `_build_gate_log_where()`, `db.count_gate_logs()`, `db.summarize_gate_logs()` (agregasi 1-pass: Total Pergerakan, IN, OUT, Masih di Dalam non-REJECTED, Kargo/BC, Rata-rata Dwell), serta navigasi halaman (`?page=`, `?per_page=25|50|100`) di `logs.html`.
- **Preset Tanggal Cepat & Mode Cetak Laporan (`REP-03`)**: Tombol preset **Hari Ini**, **Kemarin**, **7 Hari Terakhir**, **Bulan Ini** (`data-date-preset`), tombol **Cetak Laporan** (`#logs-print-btn`), dan gaya `@media print` bersih (latar putih, teks hitam, menyembunyikan `.topbar`, `footer`, `.no-print`).
- **Pencarian & Edit Master Data (`REP-05`)**: Pencarian + filter status di `/vehicles` (`db.list_vehicles(q, status)`), serta pencarian, form edit (`?edit=<id>`), `db.update_vehicle_booking()`, dan pencatatan audit `BOOKING_UPDATE` di `/bookings`.
- **33 Pemeriksaan Regresi Baru (`tests/test_pipeline.py`)**: Menambahkan `test_phase3_reports_and_master_data()` (`REP-01`–`REP-05`) dan `test_phase4_architecture_regression()` (`ARCH-01`–`ARCH-04`) — **total 301 pemeriksaan lulus**.

### Changed
- **Penyempurnaan Export CSV (`REP-04`)**: Memetakan Arah (`Masuk (IN)`/`Keluar (OUT)`), Kategori (`VISIT_CATEGORY_LABELS`), dan Keputusan (`DECISION_LABEL`) ke label Indonesia ramah auditor; menambahkan kolom `Jalur (Lane)`, `Alasan / Sumber Keputusan`, dan `Cross-Lane Assist` (`Ya`/`Tidak`); serta menambahkan deteksi batas `5000` baris dengan catatan peringatan + header HTTP `X-Export-Truncated`.
- **Modularisasi Flask Blueprints (`ARCH-01`)**: Memecah `app/web.py` menjadi app factory ringan (`135` baris) + paket `app/routes/` (`common.py`, `auth.py`, `dashboard.py`, `logs.py`, `cameras.py`, `vehicles.py`, `admin.py`, `__init__.py`) dengan 6 Blueprints terdaftar.
- **Paket Schema & Repository SQLite (`ARCH-02`)**: Memecah `app/db.py` menjadi paket `app/db/` (`connection.py`, `schema.py`, `logs_repo.py`, `vehicles_repo.py`, `cameras_repo.py`, `audit_repo.py`, `__init__.py`) dengan re-export penuh 72 simbol publik (`from app import db` 100% backward-compatible).
- **Isolasi Lifecycle Background Worker (`ARCH-03`)**: Menambahkan `create_app(start_workers: bool = False)` di `app/web.py` agar unit test/CLI tidak menyalakan thread RTSP/warmup, sementara `run.py` memanggil `create_app(start_workers=True)` dengan `atexit.register(camera_manager.manager.stop_all)`.
- **Modularisasi Frontend JS (`ARCH-04`)**: Memecah `app/static/app.js` menjadi `app/static/js/` (`core.js` via `window.SGS`, `dashboard.js`, `camera.js`, `camera_settings.js`, `logs.js`, `log_detail.js`, `upload.js`, `training.js`, `audit_logs.js`) yang dimuat spesifik per halaman via `{% block scripts %}`.

---

## [2026-12-08 (Fase 0–2 & Operasional)] — Perbaikan DevOps, Bug Kritis, UI/UX CSP-Safe & Filter Skor Log

### Added
- **Filter Skor Minimum Log (`SGS_MIN_LOG_SCORE=0.60`) (`app/config.py`, `app/service.py`, `app/static/app.js`, `.env.example`)**: Hasil deteksi dengan `fused_score < 0.60` (di bawah 60%) tidak dicatat ke `gate_logs` / `detection_events` (`log_skipped_low_score=True`, `log_id=None`), sehingga halaman `/logs` bebas dari noise pembacaan berkeyakinan rendah.
- **Panel *Kendaraan Sedang di Dalam Area* di `/logs` (`app/db.py`, `app/web.py`, `app/templates/logs.html`, `app/static/style.css`)**: Menambahkan fungsi `db.list_inside_vehicles()` (`direction='IN' AND paired_log_id IS NULL AND decision <> 'REJECTED'`, dengan perhitungan durasi real-time `elapsed_minutes`) serta panel lipat (`<details class="inside-panel">`, scroll terbatas `360px` dengan header sticky) di atas halaman `/logs` beserta tombol cepat **Filter di Tabel Utama** dan **Export CSV Di Dalam**.
- **Feature Flag UI Stiker QR (`SGS_SHOW_STICKER_UI=0`, `UX-02`)**: Menyembunyikan input, tombol toggle, dan kolom Stiker QR secara default pada `dashboard.html`, `camera.html`, `upload.html`, `vehicles.html`, `log_detail.html`, serta `renderResult()` di `app.js` agar fokus pada pembacaan TNKB (dapat diaktifkan kembali via `SGS_SHOW_STICKER_UI=1`).
- **Komponen Toast, Modal Konfirmasi & Lightbox Foto CSP-Safe (`UX-07`, `UX-09`)**: Menggantikan seluruh `alert()` / `confirm()` native dengan `showToast()` & `showConfirm()` berbasis `<dialog>`, serta menambahkan lightbox klik pada thumbnail foto bukti (`.thumb`) melalui event delegation.
- **Kalibrasi ROI Drag-Select & Sinkronisasi Jalur (`UX-06`)**: Admin dapat menggambar kotak ROI langsung dengan pointer drag pada `<canvas class="roi-canvas">` di `/cameras/settings`, dan perubahan `direction` (`IN`/`OUT`) otomatis menyinkronkan `lane_id` (`LANE_IN`/`LANE_OUT`).
- **34 Pemeriksaan Regresi Baru (`tests/test_pipeline.py`)**: Mencakup `test_phase1_bugfixes_regression()` (`BUG-01`–`BUG-07`), `test_phase2_ui_ux_regression()` (`UX-01`–`UX-09` + verifikasi CSP), filter `MIN_LOG_SCORE=0.60`, dan `list_inside_vehicles()` (**total 268 pemeriksaan lulus**).

### Changed
- **Topbar Dropdown & RBAC Simulasi/Health (`UX-01`)**: Menu sekunder `admin` (`Pengaturan Kamera`, `Audit Operator`, `Training`, `Health`) dikelompokkan dalam `<details class="nav-dropdown">` (**Sistem ▾**); tautan `Health`, kartu **Simulasi Multi-Kamera**, dan endpoint `POST /api/simulate` dibatasi khusus role `admin` (`@auth.admin_required`).
- **Perbaikan Halaman `/training` (`UX-03`)**: Menghapus `<meta http-equiv="refresh" content="15">` yang mereset pilihan radio model, menggantinya dengan tombol **Refresh Status** manual dan judul dinamis mengikuti model aktif (`status.active_variant`).
- **Proteksi Double-Submit, Breadcrumb & Kontras Aksesibilitas (`UX-04`, `UX-05`, `UX-08`)**: Menambahkan state `button:disabled`, disable otomatis pada seluruh handler `fetch`, `maxlength="64"` stiker & label kendaraan ramah baca di `vehicles.html`, tombol **← Kembali ke Log Kendaraan** di `log_detail.html`, kontras `button.bad` (`#ffffff` di atas merah), serta perataan horizontal tombol `.filter-actions`.
- **Docker Build OCR Opsional (`OPS-01`)**: Memperbaiki `Dockerfile` dengan `ARG INSTALL_OCR=1` agar secara default menginstal `requirements-ocr.txt` (engine OCR aktif, tidak jatuh ke fallback template) sambil mendukung `--build-arg INSTALL_OCR=0` untuk CI ringan.

### Fixed
- **`BUG-01` (KPI Bea Cukai)**: Menambahkan metrik `UNCLOSED_CARGO_IN` di `db.stats()` sehingga KPI *Kargo di Dalam Area* role `beacukai` konsisten 100% dengan filter `CARGO_LOGISTIC`.
- **`BUG-02` (Zona Waktu UTC vs WIB)**: Menstandarkan seluruh `datetime('now')` / `date('now')` di `app/db.py` menjadi `datetime('now', 'localtime')` / `date('now', 'localtime')` agar selaras dengan input `datetime-local` di `/bookings`.
- **`BUG-03` (Unpair Atomik `OUT` → `IN`)**: Mengubah arah log `OUT` yang sudah berpasangan kembali ke `IN` di `db.update_gate_log_metadata()` kini mereset `paired_log_id` & `dwell_minutes` menjadi `NULL` pada kedua baris log terkait.
- **`BUG-04` & `BUG-05` (Optimasi RTSP & MJPEG)**: Menghapus polling `db.settings()` dari `_rtsp_loop()` dengan cache `_motion_gate_enabled` di `CameraManager`, serta menghentikan `mjpeg_generator()` segera saat kamera dinonaktifkan atau non-RTSP.
- **`BUG-06` (Polling Dashboard)**: `/api/alerts` kini menyertakan `pending_count` dan `camera_signature` sehingga panel dashboard otomatis ter-refresh saat status kamera atau antrean pending berubah meski `latest_id` tetap.
- **`BUG-07` (Status Booking Kadaluarsa)**: `db.list_vehicle_bookings()` dan `bookings.html` mengevaluasi status efektif `EXPIRED` untuk jadwal `ACTIVE` yang melewati `valid_until` (tampil dengan badge `MUTED` tanpa tombol **Batalkan**).

---

## [2026-12-08] — Audit & Hardening Sistem Logging, Audit Operator & Concurrency SQLite

### Added
- **Halaman UI Audit Logs Operator (`/audit-logs`, Khusus `admin`)**: Template `app/templates/audit_logs.html` (CSP-safe), navigasi khusus `admin` di `base.html`, filter `action`/`actor`/`limit`, tombol Refresh, empty/error state, serta penampil `details_json` terformat di `app/static/app.js` terhubung ke `GET /api/audit-logs` (`satpam`, `hrga`, `beacukai` ditolak HTTP 403).
- **Packaging Deployment Prototipe**: Penambahan `.env.example`, `Dockerfile`, dan `docker-compose.yml` di `Tugas Citra Digital/prototype/` untuk menjalankan Flask + Waitress (`python run.py --prod`) dengan volume persisten `data/` dan `runs/`.
- **Deteksi Stub Git LFS (`tools/fetch_weights.py`)**: Penambahan `is_lfs_pointer()` & `is_valid_weight_file()` (`MIN_WEIGHT_BYTES = 1024`) untuk mendeteksi dan menolak stub Git LFS (~132–133 byte) serta menyalin `best.onnx` valid bersama `best.pt`.
- **Logging Aplikasi Terpusat (`app/logging_config.py`)**: Konfigurasi `RotatingFileHandler` untuk `data/logs/smartgate.log` (INFO+, 10 MB × 5) dan `data/logs/error.log` (ERROR+, 10 MB × 5) dengan `SensitiveDataFilter` otomatis yang menyamarkan kredensial RTSP (`rtsp://user:********@host`), token stiker `SGS1.*`, dan `password=...`.
- **Tabel Jejak Audit Operator (`audit_logs`) & API `GET /api/audit-logs`** *(role: `admin`)*: Mencatat seluruh aksi operator/admin secara terpisah dari `gate_logs`, meliputi `LOGIN_SUCCESS`, `LOGIN_FAILED`, `LOGIN_RATE_LIMITED`, `LOGOUT`, `MANUAL_OVERRIDE`, `REJECTED`, `LOG_METADATA_UPDATE`, `VEHICLE_CREATE/UPDATE/DELETE`, `BOOKING_CREATE/STATUS`, `CAMERA_CONFIG_UPDATE`, `CAMERA_GLOBAL_UPDATE`, dan `SETTINGS_UPDATE`.
- **Opsi Auto-Simpan Log Plat Valid (`persist_only_if_plate=1`)**: Mode *Auto Scan* di `/camera` kini menyediakan centang *Auto-simpan log bila plat valid terbaca* (frame kosong tidak menulis log, plat NRKB valid otomatis tersimpan dengan proteksi cooldown).
- **24 Pemeriksaan Otomatis Baru (`tests/test_pipeline.py`)**: Mencakup sanitasi log, `RotatingFileHandler`, `PRAGMA journal_mode=wal` & `busy_timeout`, *stale pairing guard*, `audit_logs` & `/audit-logs` RBAC lintas 4 peran, deteksi stub Git LFS di `tools/fetch_weights.py`, `persist_only_if_plate`, dan penyembunyian kamera nonaktif di `/camera` (**total 221 pemeriksaan lulus**).

### Changed
- **Upgrade Model Produksi Default ke `YOLO11n` pada dataset v7 ONNX (70 Epoch) (`app/config.py`, `app/detect_yolo.py`, `app/db.py`, `app/web.py`, `tools/fetch_weights.py`, `.env.example`, `docs/*.md`)**:
  - Menyinkronkan bobot training **v7 (70 epoch)** dari `smartgate-artifacts-Y11N/` & `smartgate-artifacts-Y8N/` ke `runs/detect/smartgate-colab-v7-yolo11n/weights/` dan `runs/detect/smartgate-colab-v7-yolov8n/weights/`.
  - Mengubah varian default produksi (`SGS_YOLO_VARIANT` dan `system_settings.yolo_variant`) menjadi **`yolo11n`** dengan prioritas runner ONNX murni (`SGS_USE_ONNX=1`, `best.onnx` **10,17 MB**, `ORT_ENABLE_ALL`, tanpa memuat PyTorch): Validation mAP@50 **86,11%**, Test mAP@50 **96,47%**, Confusion Matrix **TP=180 / FP=21 / FN=42**, dan ONNX CPU **91,57 ms avg / 105,84 ms P95** (**234/234 pemeriksaan lulus**).
  - Menyelaraskan seluruh dokumentasi KP (`README.md`, `Tugas Citra Digital/prototype/README.md`, `docs/TECHNICAL.md`, `docs/SYSTEM_FLOW.md`, `docs/API.md`, `docs/DATABASE.md`, `docs/PRD.md`, `docs/TRAINING_GUIDE.md`, `docs/LAPORAN_KP_TEMUAN.md`, `docs/PRESENTASI.md`, `docs/TUGAS_PENGOLAHAN_CITRA_DIGITAL.md`) ke model v7 & arsitektur produksi aktual (**Python + Flask + Waitress `--prod` + SQLite WAL + YOLO11n (dataset v7) ONNX + PaddleOCR**), serta mengecualikan berkas notebook Colab (`*.ipynb`) di `.gitignore`.
- **Tuning Inferensi Web CPU-Only v6 (`app/config.py`, `app/detect_yolo.py`, `app/pipeline.py`)**:
  - Memprioritaskan bobot **`YOLOv8n` (`best.onnx`)** sebagai varian default pada runner ONNX murni (`SGS_USE_ONNX=1`) sesuai hasil audit bobot v6 (OCR Valid Rate lebih tinggi, latensi lebih rendah, dan ~30% lebih sedikit FP background dibanding `YOLO11n`).
  - Mengoptimalkan `onnxruntime.SessionOptions()` dengan `intra_op_num_threads=SGS_CPU_THREADS`, `inter_op_num_threads=1`, dan `graph_optimization_level=ORT_ENABLE_ALL`.
  - Menaikkan ambang deteksi default ke `SGS_YOLO_CONF=0.35` dan `SGS_YOLO_IOU=0.45` (dapat dioverride via env/parameter `detect_plates`) untuk menekan false positive background tanpa mengorbankan recall plat asli (**232/232 pemeriksaan lulus**).
- **Pembaruan Notebook Training Colab ke v7 (`plat-nomor/a_YOLOv8n.ipynb`, `plat-nomor/a_YOLOv11n.ipynb`)**:
  - Menaikkan `EXPERIMENT_NAME` ke `smartgate-colab-v7-*`, membersihkan `DOWNLOAD_DIR` sebelum pengemasan ZIP, dan memperbarui panduan akhir agar menyertakan penyalinan `best.onnx`.
  - Memperbarui hiperparameter training ke `epochs=70`, `cls=0.7`, `hsv_v=0.55`, `degrees=10.0`, `perspective=0.0006` (mempertahankan `fliplr=0.0`, `flipud=0.0`, `cos_lr=True`, `close_mosaic=15`, `seed=42`) serta menambahkan slot opsional `no-plate-backgrounds.zip` di `DRIVE_FILES` untuk hard-negative background 8–10%.
  - Menambahkan benchmark inferensi `onnxruntime` CPU pada `best.onnx` di cell evaluasi serta memberi label eksplisit bahwa benchmark OCR Colab menggunakan EasyOCR (bukan PaddleOCR produksi).
- **Audit Teknis & Refactoring Menyeluruh (`app/db.py`, `app/service.py`, `app/web.py`, `app/static/app.js`, `app/templates/partials/macros.html`)**:
  - Menghilangkan pola multi-query 3-koneksi di `service.pending_logs()` menjadi 1 query tunggal `db.list_pending_gate_logs()`, serta mengonsolidasikan 5 query `gate_logs` di `db.stats()` menjadi 1 agregasi `SUM(CASE WHEN ...)`.
  - Menambahkan indeks SQLite `idx_gate_logs_unclosed(direction, paired_log_id, created_at DESC)` dan `idx_audit_logs_actor(actor, created_at DESC)`.
  - Mengekstrak helper bersama `_insert_row()`, `_maybe_pair_after_update()`, `_ALLOWED_LOG_METADATA` (`app/db.py`), `_validate_plate_input()` (`app/web.py`), `populateVideoSelects()` (`app/static/app.js`), serta Jinja2 macros `csrf_input` & `dir_switch` di `app/templates/partials/macros.html`.
  - Menghapus unused imports (`vehicles` di `app/detect_yolo.py`, `pipeline` di `app/web.py`), dead CSS (`.map-bar`, `#cam-overlay`, `.cam-slot-disabled`), dan memperbarui `cv2.QRCodeEncoder.create()` di `app/simulate.py` (**total 228 pemeriksaan lulus**).

### Fixed
- **Penomoran Heading Duplikat di Dokumentasi**: Merapikan bagian duplikat pada `docs/DATABASE.md` (`## 9.` + urutan `9.4`/`9.5`), `docs/SYSTEM_FLOW.md` (`## 12.`), dan `docs/API.md` (`## 13.`).
- **Thread-Safety Deduplikasi (`app/service.py`)**: Menambahkan `_RECENT_LOG_LOCK` (`threading.Lock`) pada `_recent_log_plates` untuk mencegah *race condition* pada penulisan log multi-kamera konkuren.
- **SQLite Concurrency (`app/db.py`)**: Menegakkan `PRAGMA journal_mode = WAL`, `PRAGMA busy_timeout = 5000`, dan `PRAGMA synchronous = NORMAL` pada setiap koneksi di `db.connect()`.
- **Stale Unclosed-IN Pairing Guard (`app/db.py`)**: Mencegah `_pair_exit_in_tx()` memasangkan log `OUT` ke log `IN` terbuka yang sudah kadaluwarsa melebihi `SGS_MAX_PAIR_DWELL_HOURS` (default `168` jam / 7 hari).
- **Filter Kamera Nonaktif & Mypy (`app/web.py`, `app/db.py`, `camera.html`)**: Menyembunyikan kamera yang dinonaktifkan (`is_active=0`) dari halaman `/camera` serta memperbaiki 5 peringatan tipe Mypy pada `cur.lastrowid` dan `api_alerts()`.

---

## [2026-12-07] — Implementasi Multi-Kamera 4 Channel (4CH) & Pengaturan Kamera UI

### Added
- **Manajer Multi-Kamera Hybrid (`app/camera_manager.py`)**:
  - Worker RTSP server-side ringan dalam 1 proses bersama (tanpa duplikasi model AI), dilengkapi *ring buffer* 6 frame per kamera, *exponential backoff auto-reconnect*, *motion gate* ringan pada ROI sub-stream (`320×180`), *hot-reload* otomatis saat konfigurasi diubah, generator *live preview* MJPEG, serta utilitas *Test Stream* dengan validasi skema URL (`rtsp://`, `rtsps://`, `http://`, `https://`).
- **Halaman Pengaturan Kamera 4CH (`/cameras/settings`, Khusus Role `admin`)**:
  - Manajemen 1–4 slot kamera fleksibel (aktif/nonaktif per slot tanpa error jika kamera lapangan belum lengkap), pemilihan sumber Hybrid per slot (**IP Camera RTSP** main/sub-stream vs **USB Webcam WebRTC**), pengaturan `direction`, `lane_id`, `cctv_role`, dan `priority`.
  - **Kalibrasi ROI Visual Interaktif (`roi_json`)** di atas kanvas preview, tombol **Uji Koneksi (Test Stream)**, kontrol global (*Motion Gate*, *Controlled Cross-Lane Assist*, *Cross-Direction Cooldown*), serta *hot-reload* langsung ke DB (`gate_devices` & `system_settings`).
- **API Multi-Kamera 4CH (`app/web.py`)**: `GET /api/cameras`, `POST /api/cameras/<id>/config`, `POST /api/cameras/global`, `POST /api/cameras/<id>/test`, `GET /api/cameras/<ref>/snapshot`, dan `GET /api/cameras/<ref>/stream`.
- **Orkestrasi Antrean & *Controlled Cross-Lane Assist* (`app/service.py`, `app/fusion.py`, `app/simulate.py`)**:
  - `LatestFramePriorityQueue` (*latest-frame-only* 1 slot per kamera, prioritas `GATE > APPROACH > ASSIST`, TTL `1,5` detik).
  - Isolasi jalur `LANE_IN` / `LANE_OUT`, ROI spesifik per kamera di `pipeline.detect_plates()`, bobot voting `assist = 0.75`, *cross-direction cooldown* (`SGS_CROSS_DIR_COOLDOWN_SECONDS=15`), serta mekanisme *Controlled Cross-Lane Assist* pasif yang *fail-safe* (tidak pernah `AUTO_OPEN` hanya dari kamera assist dan tidak pernah membuat log arah baru).
- **UI Live Grid 2×2 & Dashboard Health Strip**:
  - `/camera` ditingkatkan menjadi **Grid 2×2 (4 Slot)** dengan mode RTSP stream + Webcam WebRTC *round-robin* (CSP-safe tanpa inline `style`).
  - `dashboard.html` dilengkapi **Camera Health Strip (4 kartu status kamera)** dan simulasi **4CH / 2CH / Cross-Lane Assist**; `log_detail.html` menampilkan jalur, kamera pemicu, dan badge `Cross-Lane Assist`.
- **Laporan Audit & Rencana (`docs/RENCANA_MULTI_KAMERA_4CH.md`)** serta **27 pemeriksaan otomatis baru** di `tests/test_pipeline.py` (**total 197 pemeriksaan lulus**).

### Changed
- **Migrasi Database Idempoten (`app/db.py`)**: Perluasan `gate_devices` (4 slot default: `cam_in_approach`, `cam_in_gate`, `cam_out_approach`, `cam_out_gate` + kolom `code`, `lane_id`, `source_type`, `sub_rtsp_url`, `webcam_device_id`, `roi_json`, `priority`, `assist_source_code`, `status`, `last_seen_at`), `detection_events` (`device_id`, `camera_code`, `direction`, `is_assist`), dan `gate_logs` (`primary_device_id`, `lane_id`, `assist_used`).
- Sinkronisasi seluruh dokumentasi (`README.md`, `CHANGELOG.md`, `docs/RENCANA_MULTI_KAMERA_4CH.md`, `docs/PRD.md`, `docs/SYSTEM_FLOW.md`, `docs/TECHNICAL.md`, `docs/DATABASE.md`, dan `docs/API.md`).

### Security
- Penegakan `@auth.admin_required` (HTTP 403 bagi `satpam`, `hrga`, `beacukai`) dan proteksi CSRF pada `/cameras/settings` serta seluruh mutasi `/api/cameras/*`.
- ***Credential Masking*** (`mask_rtsp_url` & `preserve_masked_rtsp`) pada URL `rtsp://user:pass@...` di seluruh response UI/API, validasi skema URL stream, serta kepatuhan penuh CSP `style-src 'self'` tanpa inline `style`.

---

## [2026-11-27] — Sistem Log Kendaraan Terpadu & Kepatuhan (Satpam, HRGA, Bea Cukai)

### Added
- **Skema Log Kendaraan Terpadu (`gate_logs`)**: Penambahan kolom `direction` (`IN`/`OUT`), `visit_category` (`COMPANY_CAR`, `EMPLOYEE`, `CARGO_LOGISTIC`, `GUEST`), `paired_log_id`, `dwell_minutes`, `driver_or_guest_name`, `company_or_vendor`, `visit_purpose_or_host`, `bc_doc_type` (`NONE`, `BC 2.3`, `BC 2.5`, `BC 2.7`, `BC 4.0`, `BC 4.1`, `SURAT_JALAN`), `bc_doc_number`, dan `seal_number`.
- **Tabel Penjadwalan & Izin (`vehicle_bookings`)**: Halaman manajemen `/bookings` (HRGA & Admin) untuk penjadwalan mobil dinas, tamu, dan kargo; metadata otomatis terisi ke `gate_logs` saat plat aktif dipindai di gerbang.
- **Pairing Otomatis `IN` ↔ `OUT` & Durasi Kunjungan (`dwell_minutes`)**: Log `OUT` otomatis dipasangkan ke log `IN` terbuka terbaru dengan plat yang sama dan menghitung durasi kunjungan secara otomatis.
- **Peran RBAC Baru**: Penambahan peran `hrga` (`hrga1`) dan `beacukai` (`beacukai1`) dengan password seed yang dapat dikonfigurasi via `SGS_HRGA_PASSWORD` dan `SGS_BEACUKAI_PASSWORD`.
- **API Pencarian & Ekspor Laporan**:
  - `GET /api/logs` dengan filter terpadu (`q`, `direction`, `visit_category`, `status` termasuk `UNCLOSED_IN`, `bc_doc_type`, `date_from`, `date_to`).
  - `GET /api/logs/export.csv` dengan UTF-8 BOM (`\ufeff`) siap dibuka langsung di Microsoft Excel serta proteksi *CSV formula injection*.
- **UI/UX Terpadu**:
  - Navigasi dinamis berbasis peran + badge peran aktif di `base.html`.
  - Kartu KPI operasional di `dashboard.html` (*Kendaraan di Dalam Area*, *Kargo/Bea Cukai Hari Ini*, *Tamu & Mobil Dinas Aktif*) serta pemilih arah cepat (`IN`/`OUT`) di `dashboard.html` dan `camera.html`.
  - Form dinamis berbasis JavaScript vanilla di `log_detail.html` (panel Tamu, panel Kargo & Bea Cukai, panel Mobil Perusahaan/Karyawan) + kartu relasi Pasangan Log `IN` ↔ `OUT` beserta durasi kunjungan.
- **Pengujian Otomatis**: Penambahan uji migrasi skema lama, pairing `IN`↔`OUT`, validasi metadata kargo/tamu, RBAC `hrga` & `beacukai` (HTTP 403), dan ekspor CSV di `tests/test_pipeline.py` (**170 pemeriksaan lulus**).
- **Audit & Perbaikan UI/UX Frontend (`docs/AUDIT_UI_UX_FRONTEND.md`)**: Target sentuh ≥ 44px untuk `.dir-btn`/`.cat-btn`, tata letak sel bertingkat (`.cell-stack`) + `.table-scroll` (termasuk tabel hasil `renderResult()` di `app.js`), panel kategori CSP-safe (`.is-hidden` + `aria-hidden`/`aria-pressed`), pemilih arah `IN`/`OUT` di `upload.html`, KPI dashboard ter-scope untuk `beacukai`, serta penghapusan seluruh inline `style="..."` di `login.html` & `training.html` sehingga CSP diperketat menjadi `style-src 'self'` (tanpa `'unsafe-inline'`).

### Changed
- `service.evaluate()` kini menerima parameter `direction` dan `metadata`, melakukan deduplikasi cooldown per kombinasi `(direction, plate_text)`, serta menggabungkan metadata otomatis dari `vehicle_bookings` dan `master_vehicles`.
- `service.guard_action()` mendukung pembaruan metadata terstruktur pada aksi `bypass`, `reject`, dan `update`.
- `logs.html` diperbarui dengan bar filter multi-kriteria, badge arah/kategori/durasi, dan tombol **Export CSV (HRGA / Bea Cukai)**.

### Security
- Penegakan `@auth.roles_required(...)` ketat pada seluruh endpoint HTML dan `/api/*`:
  - `hrga` dan `beacukai` ditolak (`HTTP 403`) dari `MANUAL_OVERRIDE`, `REJECTED`, `/api/settings`, `/camera`, `/upload`, `/api/evaluate`, dan `/api/simulate`.
  - `beacukai` otomatis terfilter pada kategori `CARGO_LOGISTIC` secara default dan ditolak dari `/bookings` serta `/vehicles`.
- Proteksi *CSV formula injection* (`_csv_safe`) pada seluruh sel ekspor CSV.
- Seluruh query filter menggunakan parameterized SQL dan seluruh rendering dinamis di `app.js` tetap memakai `esc()`.

### Database Migration
- Migrasi otomatis idempoten di `app/db.py:_migrate()` menambahkan 10 kolom baru pada `gate_logs` via `ALTER TABLE`, memperluas `CHECK` constraint `users.role` untuk DB lama agar menerima `hrga` & `beacukai`, membuat tabel `vehicle_bookings`, serta menambahkan indeks `(direction, visit_category, created_at DESC)` dan `(bc_doc_number)`.

---

## [2026-11-24] — Penutupan Audit Penuh Kode + ML & Runner ONNX Murni

### Added
- Runner deteksi YOLO ONNX murni (`_OnnxYoloRunner` di `app/detect_yolo.py`) menggunakan `onnxruntime` atau `cv2.dnn.readNetFromONNX` tanpa mengimpor `torch`/`ultralytics` (`SGS_USE_ONNX=1`).
- Laporan audit kode & ML lengkap di `docs/AUDIT_FULL_CODE_ML.md`.

### Changed
- Perbaikan `deglare()` untuk melindungi papan TNKB dasar putih Perpol 7/2021 (`M-1`), pelestarian huruf seri `Q` (`L-1`), pemisahan golongan `bus` (`7000–7999`) vs `truck` (`8000–8999`) (`L-2`), dan *fail-safe* `db.settings()` (`L-3`).
- Urutan import `paddlex` sebelum `paddle` di `_configure_paddle_cpu()` untuk mencegah konflik DLL Windows `torch\lib\shm.dll` (`WinError 127`) dan `PDX has already been initialized`.
