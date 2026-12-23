# SmartGateSystem — Engineering Task Tracker & Audit Remediation Plan

> **Catatan status:** Daftar ini adalah tracker historis untuk baseline commit
> yang disebut di bawah. Status dan jumlah pemeriksaan di dalamnya tidak
> menggambarkan keseluruhan implementasi saat ini. Untuk lingkup laporan KP,
> gunakan pembacaan plat dan pencatatan digital; integrasi HRApp dan aktuasi
> palang fisik masih di luar cakupan.

> **Repositori:** `SmartGateSystem` (Prototipe di `Tugas Citra Digital/prototype/`)  
> **Baseline Review:** Commit `718fc527` (*Tune CPU ONNX inference defaults for v6 YOLOv8n and update training notebooks to v7*)  
> **Sinkronisasi HEAD Lokal:** Commit `b189727` (*feat(model): upgrade default detector to YOLO11n (dataset v7) ONNX and sync KP docs*)
>
> **Status Dokumen:** Master Task List — Eksekusi bertahap per fase dengan verifikasi `pytest` wajib di setiap gerbang fase.

---

## 1. Baseline Perbaikan yang Sudah Selesai (Jangan Dikerjakan Ulang)

Berdasarkan pemeriksaan riwayat commit hingga `718fc527` (dan `b189727`), item-item fondasi berikut **sudah diimplementasikan dan terverifikasi** pada kode lokal saat ini:

- **Thread-safety deduplikasi log kamera:** `_RECENT_LOG_LOCK = threading.Lock()` di `Tugas Citra Digital/prototype/app/service.py` (baris `254`, `282`).
- **Konkurensi SQLite (WAL + Busy Timeout):** `PRAGMA journal_mode = WAL` dan `PRAGMA busy_timeout = 5000` di `Tugas Citra Digital/prototype/app/db.py` (baris `39`, `344–345`).
- **Stale pairing guard:** Penjaga sesi `IN` terbuka yang melampaui `MAX_PAIR_DWELL_HOURS` di `Tugas Citra Digital/prototype/app/db.py` (baris `786`).
- **Optimasi query & indeks SQLite:** Indeks `idx_gate_logs_unclosed` (`app/db.py:470`), agregasi satu pass pada `db.stats()` (`app/db.py:905`), dan optimasi `service.pending_logs()` (`app/service.py:1017`).
- **Centralized logging:** Modul `Tugas Citra Digital/prototype/app/logging_config.py` yang diinisialisasi di `Tugas Citra Digital/prototype/run.py` (baris `29`).
- **Halaman Audit Operator (`/audit-logs` & `/api/audit-logs`):** Route di `app/web.py` (baris `379`, `913`) beserta template `app/templates/audit_logs.html` dan pemisahan label navbar `Log Kendaraan` vs `Audit Operator` (`app/templates/base.html:36, 39`).
- **Upgrade bobot produksi YOLO11n (dataset v7) (70 epoch) & sinkronisasi dokumentasi KP (`MDL-01`):** Sudah mendarat pada commit `b189727` (bobot `best.onnx` 10,17 MB & `best.pt` 5,23 MB sudah berada di `runs/detect/smartgate-colab-v7-yolo11n/weights/` serta `runs/detect/smartgate-colab-v7-yolov8n/weights/`).
- **Eksekusi Seluruh Fase 0–4 (`MDL-01`, `OPS-01`, `BUG-01`–`BUG-07`, `UX-01`–`UX-09`, `REP-01`–`REP-05`, `ARCH-01`–`ARCH-04`) & Tambahan Operasional:** Seluruh **27/27 tugas (100%)** selesai dan terverifikasi **301 pemeriksaan lulus** (`tests/test_pipeline.py`), termasuk filter skor minimum log `SGS_MIN_LOG_SCORE=0.60` serta panel lipat **Kendaraan Sedang di Dalam Area** (`db.list_inside_vehicles()`) di `/logs`.

---

## 2. Tabel Ringkasan Progres

| Fase | Ruang Lingkup | Kode ID | Jumlah Tugas | Status | Target Penyelesaian |
| :--- | :--- | :--- | :---: | :--- | :--- |
| **Fase 0** | Model Produksi v7 & Perbaikan DevOps | `MDL-01`, `OPS-01` | 2 (2 selesai, 0 terbuka) | ✅ Selesai | Pra-rilis / Immediate |
| **Fase 1** | Perbaikan Bug Kritis & Logika | `BUG-01` s.d. `BUG-07` | 7 (7 selesai, 0 terbuka) | ✅ Selesai | Sprint 1 (Prioritas P0/P1) |
| **Fase 2** | Perbaikan UI/UX, Navigasi & Operasional | `UX-01` s.d. `UX-09` | 9 (9 selesai, 0 terbuka) | ✅ Selesai | Sprint 2 (Operasional Pos) |
| **Fase 3** | Peningkatan Laporan, Audit & Master Data | `REP-01` s.d. `REP-05` | 5 (5 selesai, 0 terbuka) | ✅ Selesai | Sprint 3 (HRGA & Bea Cukai) |
| **Fase 4** | Refactoring Arsitektur & Maintainability | `ARCH-01` s.d. `ARCH-04` | 4 (4 selesai, 0 terbuka) | ✅ Selesai | Sprint 4 (Hardening Kode) |
| **Total** | **Seluruh Audit Remediation** | **27 Tugas** | **27 (27 selesai, 0 terbuka)** | **100% Selesai** | **4 Fase Terukur** |

---

## 3. Aturan Eksekusi & Urutan Kerja

1. **Eksekusi Berurutan per Fase:** Pekerjaan dilakukan ketat mengikuti urutan **Fase 0 → Fase 1 → Fase 2 → Fase 3 → Fase 4**. Dilarang melompat ke refactoring arsitektur (`ARCH-*`) sebelum seluruh bug logika (`BUG-*`) tertutup dan teruji.
2. **Gerbang Uji Otomatis (`pytest`):** Setiap selesai 1 tugas (atau 1 sub-fase), wajib menjalankan seluruh suite pengujian:
   ```powershell
   pytest "Tugas Citra Digital/prototype/tests" -q
   ```
   Seluruh tes wajib **PASS (0 failed)** sebelum lanjut ke tugas/fase berikutnya. Setiap perbaikan bug di Fase 1 wajib disertai penambahan unit/integration test regresi baru.
3. **Isolasi Commit & Kebersihan Git:**
   - Gunakan format *Conventional Commits* (`fix(...)`, `feat(...)`, `refactor(...)`, `build(...)`, `docs(...)`).
   - Pastikan notebook Colab (`Tugas Citra Digital/prototype/plat-nomor/a_YOLOv8n.ipynb`, `a_YOLOv11n.ipynb`) dan file log runtime lokal (`data/logs/`) **tidak** ikut di-stage atau di-push ke GitHub.
4. **Pembaruan Status:** Centang `- [x]` pada tugas yang selesai beserta hash commit penyelesaiannya dan perbarui **Tabel Ringkasan Progres** di bagian atas dokumen ini.

---

## 4. Daftar Pekerjaan per Fase

### Fase 0 — Model Produksi v7 & Perbaikan DevOps (`MDL-01`, `OPS-01`)

- [x] **`MDL-01` `[P0-Kritis]` Upgrade Model Produksi ke YOLO11n (dataset v7) (70 Epoch) & Sinkronisasi Dokumentasi** *(Selesai di commit `b189727`)*
  - **File Terdampak:**
    - `Tugas Citra Digital/prototype/runs/detect/smartgate-colab-v7-yolo11n/weights/` (`best.onnx` 10,17 MB, `best.pt` 5,23 MB)
    - `Tugas Citra Digital/prototype/runs/detect/smartgate-colab-v7-yolov8n/weights/` (`best.onnx` 12,18 MB, `best.pt` 6,18 MB)
    - `Tugas Citra Digital/prototype/app/detect_yolo.py`, `app/config.py`, `app/web.py`, `.env.example`
    - `README.md`, `Tugas Citra Digital/prototype/README.md`, `docs/TECHNICAL.md`, `docs/SYSTEM_FLOW.md`, `docs/API.md`, `docs/DATABASE.md`
  - **Deskripsi Masalah & Solusi:**
    - *Masalah:* Pada commit `718fc527`, konfigurasi default aplikasi masih menunjuk ke model `v6` (`yolov8n`), sementara artefak pelatihan terbaru `v7` (70 epoch) berada di folder `smartgate-artifacts-Y11N` dan `smartgate-artifacts-Y8N`.
    - *Solusi:* Bobot `v7` sudah disalin ke `runs/detect/smartgate-colab-v7-yolo11n/weights/` dan `runs/detect/smartgate-colab-v7-yolov8n/weights/`, default detektor diperbarui ke `v7` (`yolo11n` + `best.onnx` 10,17 MB), dan metrik benchmark v7 sudah disinkronkan di seluruh dokumentasi `.md` pada commit `b189727`.
  - **Acceptance Criteria / Definition of Done (DoD):**
    - [x] Bobot `best.onnx` (10,17 MB) dan `best.pt` (5,23 MB) terverifikasi ada di `runs/detect/smartgate-colab-v7-yolo11n/weights/`.
    - [x] Default `detect_yolo.py`, `config.py`, `web.py`, dan `.env.example` menunjuk ke `v7` (`yolo11n`).
    - [x] Metrik benchmark v7 sinkron di seluruh file `.md` laporan KP.
    - [x] File notebook Colab (`*.ipynb`) tidak ikut ter-push ke remote GitHub.

- [x] **`OPS-01` `[P0-Kritis]` Perbaiki `Dockerfile` agar Menginstal Dependensi OCR**
  - **File Terdampak:**
    - `Tugas Citra Digital/prototype/Dockerfile` (baris `17–19`)
    - `Tugas Citra Digital/prototype/requirements-ocr.txt`
  - **Deskripsi Masalah & Solusi:**
    - *Masalah:* Pada `Dockerfile` baris `17`, `requirements-ocr.txt` sudah di-`COPY`, namun baris `18–19` hanya menjalankan `pip install -r requirements.txt` dan `onnxruntime`. Akibatnya, image Docker tidak memiliki engine OCR (EasyOCR/PaddleOCR) dan selalu jatuh ke fallback template matching OCR dengan akurasi rendah.
    - *Solusi:* Tambahkan `ARG INSTALL_OCR=1` (atau instalasi langsung `pip install --no-cache-dir -r requirements-ocr.txt`) pada `Dockerfile` dengan opsi build-arg agar image produksi membawa dependensi OCR secara default namun tetap bisa membangun image ringan bila dibutuhkan untuk CI.
  - **Acceptance Criteria / Definition of Done (DoD):**
    - `docker build` selesai tanpa error dan `python -c "from app import ocr; print(ocr.active_backend())"` di dalam container tidak jatuh ke fallback template.
    - Build-arg opsional (mis. `--build-arg INSTALL_OCR=0`) terdokumentasi di komentar `Dockerfile`.
    - Container dapat boot dengan `CMD ["python", "run.py", "--prod", ...]` dan merespons `GET /api/health` dengan HTTP `200`.

---

### Fase 1 — Perbaikan Bug Kritis & Logika (`BUG-01` s.d. `BUG-07`)

- [x] **`BUG-01` `[P0-Kritis]` KPI Bea Cukai Tidak Terfilter Kategori Kargo**
  - **File Terdampak:**
    - `Tugas Citra Digital/prototype/app/db.py` (`stats()`, baris `905–926`)
    - `Tugas Citra Digital/prototype/app/web.py` (`dashboard()`, baris `278–299`)
    - `Tugas Citra Digital/prototype/app/templates/dashboard.html` (baris `6–11`)
  - **Deskripsi Masalah & Solusi:**
    - *Masalah:* Di `dashboard.html:9–10`, ketika `is_bc` (`role == 'beacukai'`), label KPI menampilkan *"Kargo di Dalam Area (Unclosed IN)"* dan tautannya mengarah ke `visit_category='CARGO_LOGISTIC'`, namun angka yang ditampilkan masih memakai `stats.get('UNCLOSED_IN', 0)` yang menghitung **semua** kendaraan (`GUEST`, `EMPLOYEE`, `CARGO_LOGISTIC`). Akibatnya angka KPI tidak cocok dengan isi tabel saat diklik.
    - *Solusi:* Tambahkan agregasi `unclosed_cargo_in` (`direction = 'IN' AND paired_log_id IS NULL AND visit_category = 'CARGO_LOGISTIC'`) di `db.stats()` sebagai key `UNCLOSED_CARGO_IN`, lalu gunakan `stats.get('UNCLOSED_CARGO_IN', 0)` pada kartu KPI `dashboard.html` saat `is_bc` bernilai `True`.
  - **Acceptance Criteria / Definition of Done (DoD):**
    - `db.stats()` mengembalikan `UNCLOSED_IN` (semua kategori) dan `UNCLOSED_CARGO_IN` (khusus `CARGO_LOGISTIC`).
    - Saat login sebagai `beacukai`, angka pada kartu *"Kargo di Dalam Area (Unclosed IN)"* sama persis dengan jumlah baris pada halaman `/logs?status=UNCLOSED_IN&visit_category=CARGO_LOGISTIC`.
    - Ditambahkan unit test regresi di `tests/test_pipeline.py` untuk memverifikasi kedua metrik.

- [x] **`BUG-02` `[P0-Kritis]` Konflik Zona Waktu UTC vs WIB (+7 Jam)**
  - **File Terdampak:**
    - `Tugas Citra Digital/prototype/app/db.py` (baris `48, 109, 131, 166, 186, 382, 596, 608, 614–623, 911, 918, 943, 1109, 1114`)
    - `Tugas Citra Digital/prototype/app/web.py` (`_normalize_dt_input()`, baris `1025–1032`)
    - `Tugas Citra Digital/prototype/app/templates/bookings.html` (baris `50–53`)
  - **Deskripsi Masalah & Solusi:**
    - *Masalah:* Input `datetime-local` di `bookings.html` mengirimkan waktu lokal operator (WIB, UTC+7) yang disimpan apa adanya oleh `_normalize_dt_input()`, sedangkan query SQLite di `db.py` (`active_bookings`, `active_vehicle_booking`, `stats()` untuk `CARGO_TODAY` & booking aktif, serta `DEFAULT (datetime('now'))`) menggunakan UTC. Hal ini menyebabkan selisih 7 jam sehingga jadwal izin baru dianggap belum/sudah kadaluarsa dan hitungan `CARGO_TODAY` meleset antara pukul 00:00–07:00 WIB.
    - *Solusi:* Standarkan seluruh timestamp dan perbandingan waktu SQLite menggunakan waktu lokal server (`datetime('now', 'localtime')` dan `date('now', 'localtime')`) secara konsisten di `db.py` (DDL default, query booking, `CARGO_TODAY`, `override_at`, `last_seen_at`).
  - **Acceptance Criteria / Definition of Done (DoD):**
    - Tidak ada lagi perbandingan campuran UTC (`datetime('now')` / `date('now')`) terhadap kolom input lokal di `db.py`.
    - Booking yang dibuat melalui form `bookings.html` untuk rentang waktu WIB saat ini langsung terdeteksi aktif oleh `active_vehicle_booking()`.
    - Test regresi memverifikasi pencocokan booking & hitungan `CARGO_TODAY` konsisten dengan zona waktu lokal.

- [x] **`BUG-03` `[P0-Kritis]` Data Pairing Korup Saat Arah Log Diubah `OUT` → `IN`**
  - **File Terdampak:**
    - `Tugas Citra Digital/prototype/app/db.py` (`_maybe_pair_after_update()` baris `663–685`, `update_gate_log_metadata()` baris `958–1000+`)
  - **Deskripsi Masalah & Solusi:**
    - *Masalah:* Bila sebuah log `OUT` yang sudah terpasangan (`paired_log_id IS NOT NULL`) dikoreksi arahnya menjadi `IN` oleh operator, `paired_log_id` dan `dwell_minutes` pada log tersebut maupun pada pasangan log `IN` asalnya tidak dibersihkan. Akibatnya tercipta referensi silang `IN ↔ IN` dan durasi dwell korup.
    - *Solusi:* Di `update_gate_log_metadata()` / `_maybe_pair_after_update()`, sebelum memproses pairing baru, periksa apakah log sedang diubah dari `OUT` ke `IN` (atau `plate_text` berubah pada log yang sudah berpasangan). Jika ya, jalankan logika *unpair* atomik dalam satu transaksi: set `paired_log_id = NULL, dwell_minutes = NULL` pada log yang diubah **dan** pada pasangan `paired_log_id` terkait.
  - **Acceptance Criteria / Definition of Done (DoD):**
    - Mengubah arah log `OUT` yang sudah berpasangan menjadi `IN` mereset `paired_log_id` dan `dwell_minutes` menjadi `NULL` pada kedua baris log terkait.
    - Log `IN` asal kembali terhitung dalam `UNCLOSED_IN` secara akurat.
    - Test regresi memverifikasi skenario `IN → OUT (paired) → edit OUT ke IN (unpaired)` tanpa meninggalkan referensi yatim.

- [x] **`BUG-04` `[P0-Kritis]` Polling Database di Dalam Loop Frame RTSP**
  - **File Terdampak:**
    - `Tugas Citra Digital/prototype/app/camera_manager.py` (`_rtsp_loop()` baris `183–260`, khususnya baris `244`, serta `reload()` baris `98`)
    - `Tugas Citra Digital/prototype/app/web.py` (`api_cameras_global()` baris `632–665`)
  - **Deskripsi Masalah & Solusi:**
    - *Masalah:* Pada `camera_manager.py:244`, `db.settings().get("motion_gate_enabled", 1.0)` dipanggil berulang kali di dalam loop frame RTSP untuk setiap kamera aktif. Ini membuka koneksi SQLite berkali-kali per detik per kamera, memicu lock contention dan pemborosan I/O.
    - *Solusi:* Tambahkan atribut cache thread-safe pada `CameraManager` (mis. `self._motion_gate_enabled: bool`) yang diisi saat `reload()` dan diperbarui lewat method khusus (mis. `set_motion_gate_enabled(bool)`) ketika `/api/cameras/global` atau `/api/settings` diubah. Hapus pemanggilan `db.settings()` dari `_rtsp_loop()`.
  - **Acceptance Criteria / Definition of Done (DoD):**
    - Tidak ada panggilan `db.settings()` di dalam `_rtsp_loop()`.
    - Perubahan toggle `motion_gate_enabled` melalui `/api/cameras/global` langsung tercermin di `CameraManager` tanpa query DB per frame.
    - Unit test memverifikasi perubahan setting memperbarui cache `CameraManager`.

- [x] **`BUG-05` `[P1-Tinggi]` Generator MJPEG Tidak Berhenti Saat Kamera Dinonaktifkan**
  - **File Terdampak:**
    - `Tugas Citra Digital/prototype/app/camera_manager.py` (`mjpeg_generator()`, baris `416–439`)
  - **Deskripsi Masalah & Solusi:**
    - *Masalah:* Ketika kamera dinonaktifkan (`is_active = False`) atau diubah dari `rtsp` ke `browser`/`simulation`, koneksi HTTP stream pada `mjpeg_generator()` tetap terbuka dan terus melakukan loop pengiriman atau menunggu frame hingga timeout klien, menghabiskan thread worker Waitress.
    - *Solusi:* Tambahkan pengecekan kondisi `if not slot.is_active or slot.source_type != "rtsp": break` di dalam loop `mjpeg_generator()` (serta cek event stop) agar stream berhenti bersih dan melepaskan thread HTTP segera setelah konfigurasi berubah.
  - **Acceptance Criteria / Definition of Done (DoD):**
    - Generator MJPEG segera berhenti (`StopIteration`) saat kamera dinonaktifkan atau sumbernya diganti ke non-RTSP.
    - Tidak ada thread Waitress yang tertahan setelah kamera dimatikan via `/api/cameras/<id>/config`.

- [x] **`BUG-06` `[P1-Tinggi]` Dashboard Auto-Refresh Hanya Mendeteksi `latest_id`**
  - **File Terdampak:**
    - `Tugas Citra Digital/prototype/app/web.py` (`api_alerts()`, baris `923–938`)
    - `Tugas Citra Digital/prototype/app/static/app.js` (polling dashboard, baris `773–810`, khususnya baris `792–793`)
  - **Deskripsi Masalah & Solusi:**
    - *Masalah:* Di `app.js:792`, `refreshPanels()` hanya dipicu jika `data.latest_id > lastId`. Jika terjadi perubahan status kamera (`ONLINE` → `OFFLINE`/`DEGRADED`) atau operator menyelesaikan antrean pending (`pending_count` berkurang) tanpa ada insert log baru, tampilan dashboard menjadi basi (*stale*).
    - *Solusi:* Perkaya payload `/api/alerts` dengan ringkasan status kamera (mis. `camera_signature` atau array `{code, status}`) dan `pending_count` (serta `latest_updated_at` bila relevan). Di `app.js`, bandingkan signature gabungan (`latest_id`, `pending_count`, `camera_signature`) dan panggil `refreshPanels()` whenever ada perubahan pada salah satu nilai tersebut.
  - **Acceptance Criteria / Definition of Done (DoD):**
    - `/api/alerts` mengembalikan `latest_id`, `pending_count`, dan status kamera ringkas.
    - Dashboard otomatis memperbarui `#cam-health-strip`, `#pending-list`, dan `#kpi-strip` saat status kamera berubah atau item pending di-approve/reject meski `latest_id` tidak bertambah.

- [x] **`BUG-07` `[P1-Tinggi]` Status Jadwal Izin Kadaluarsa Tetap Tampil `ACTIVE`**
  - **File Terdampak:**
    - `Tugas Citra Digital/prototype/app/db.py` (`list_vehicle_bookings()`, `BOOKING_STATUSES`, query terkait)
    - `Tugas Citra Digital/prototype/app/templates/bookings.html` (baris `62–66`, `87–95`)
  - **Deskripsi Masalah & Solusi:**
    - *Masalah:* Booking dengan status tersimpan `ACTIVE` yang sudah melewati `valid_until < datetime('now', 'localtime')` tetap ditampilkan dengan badge hijau `ACTIVE` dan tombol aksi batal di `bookings.html:87–95`.
    - *Solusi:* Tambahkan evaluasi status efektif (`EXPIRED` jika `status = 'ACTIVE' AND valid_until < datetime('now', 'localtime')`) di query `db.py` (baik untuk tampilan maupun filter status `EXPIRED`), serta tampilkan badge khusus `EXPIRED` (mis. gaya netral/abu-abu atau merah redup) di `bookings.html` tanpa tombol batalkan.
  - **Acceptance Criteria / Definition of Done (DoD):**
    - Booking yang melewati `valid_until` otomatis tampil sebagai `EXPIRED` di tabel `bookings.html` dan tidak memunculkan tombol "Batalkan".
    - Filter status pada `/bookings` mendukung pemilihan `EXPIRED` dan mengembalikan data yang sesuai.

---

### Fase 2 — Perbaikan UI/UX, Navigasi Menu & Operasional (`UX-01` s.d. `UX-09`)

- [x] **`UX-01` `[P1-Tinggi]` Rapikan Topbar (10 Item Menu Admin) & Hak Akses**
  - **File Terdampak:**
    - `Tugas Citra Digital/prototype/app/templates/base.html` (baris `22–41`)
    - `Tugas Citra Digital/prototype/app/templates/dashboard.html` (baris `54–82`)
    - `Tugas Citra Digital/prototype/app/static/style.css` (`.topbar`, baris `25–35, 189–192`)
  - **Deskripsi Masalah & Solusi:**
    - *Masalah:* Topbar sticky untuk role `admin` memiliki 10 tautan sejajar yang padat dan mudah membungkus ke dua baris pada layar laptop/pos satpam; tautan `Health` terbuka untuk semua role, dan kartu *Simulasi Multi-Kamera* di `dashboard.html:54` juga tampil untuk `satpam` sehingga berisiko mengotori log produksi dengan data sintetis.
    - *Solusi:* Kelompokkan menu sekunder admin (mis. `Pengaturan Kamera`, `Audit Operator`, `Training`, `Health`) ke dalam dropdown/grup ringkas *"Sistem ▾"* di `base.html`, batasi tautan `Health` hanya untuk `admin`, dan batasi kartu *Simulasi Multi-Kamera* (serta endpoint `/api/simulate` bila sesuai kebijakan) khusus role `admin`.
  - **Acceptance Criteria / Definition of Done (DoD):**
    - Topbar admin tampil dalam 1 baris rapi pada viewport desktop (`≥ 1024px`) tanpa crowding.
    - Role `satpam`, `hrga`, dan `beacukai` tidak melihat tautan `Health` maupun kartu *Simulasi Multi-Kamera*.

- [x] **`UX-02` `[P1-Tinggi]` Feature Flag UI Stiker QR (`SGS_SHOW_STICKER_UI`)**
  - **File Terdampak:**
    - `Tugas Citra Digital/prototype/app/config.py` & `app/web.py` (context processor template)
    - `Tugas Citra Digital/prototype/.env.example`
    - `Tugas Citra Digital/prototype/app/templates/dashboard.html` (baris `71–72, 79`), `camera.html` (baris `12`), `upload.html` (baris `10–12`), `vehicles.html` (baris `18–19, 60`), `log_detail.html` (baris `20, 181–182`)
  - **Deskripsi Masalah & Solusi:**
    - *Masalah:* Sesuai ruang lingkup KP saat ini, fokus operasional adalah pembacaan plat nomor (TNKB), namun input, toggle, dan kolom Stiker QR masih tampil menonjol di 5 halaman utama sehingga membingungkan operator.
    - *Solusi:* Tambahkan konfigurasi `SGS_SHOW_STICKER_UI` (default `0` / `False`) di `config.py`, injeksikan ke context Jinja (`show_sticker_ui`), dan bungkus seluruh elemen UI stiker pada 5 template di atas agar tersembunyi secara default namun tetap dapat diaktifkan kembali via `.env` tanpa menghapus logika backend.
  - **Acceptance Criteria / Definition of Done (DoD):**
    - Saat `SGS_SHOW_STICKER_UI=0` (default), tidak ada input/toggle/kolom stiker yang tampil di `dashboard.html`, `camera.html`, `upload.html`, `vehicles.html`, dan `log_detail.html`.
    - Saat `SGS_SHOW_STICKER_UI=1`, seluruh elemen UI stiker kembali tampil dan berfungsi normal.

- [x] **`UX-03` `[P1-Tinggi]` Perbaikan Halaman `/training`**
  - **File Terdampak:**
    - `Tugas Citra Digital/prototype/app/templates/training.html` (baris `2–3, 8, 10, 35–44`)
    - `Tugas Citra Digital/prototype/app/web.py` (`training_status()`, baris `1084–1109`)
  - **Deskripsi Masalah & Solusi:**
    - *Masalah:* `training.html:3` masih menggunakan `<meta http-equiv="refresh" content="15">` yang me-reload seluruh halaman setiap 15 detik dan mereset pilihan radio model yang sedang diklik admin; selain itu judul halaman (`training.html:2, 8`) belum secara dinamis menampilkan label model aktif (mis. `YOLO11n` vs `YOLOv8n`).
    - *Solusi:* Hapus `<meta http-equiv="refresh" content="15">`, tambahkan tombol **Refresh Status** manual (atau refresh parsial tanpa mereset form radio), dan tampilkan nama varian model aktif secara dinamis dari `status.active_variant` pada judul halaman.
  - **Acceptance Criteria / Definition of Done (DoD):**
    - Halaman `/training` tidak melakukan full-page reload otomatis yang mereset pilihan radio `#model-form`.
    - Judul halaman secara dinamis mencerminkan model deteksi aktif (mis. `YOLO11n` / `YOLOv8n`).

- [x] **`UX-04` `[P2-Sedang]` Proteksi Double-Submit & Konsistensi Form**
  - **File Terdampak:**
    - `Tugas Citra Digital/prototype/app/static/app.js`
    - `Tugas Citra Digital/prototype/app/static/style.css`
    - `Tugas Citra Digital/prototype/app/templates/log_detail.html`
    - `Tugas Citra Digital/prototype/app/templates/vehicles.html` (baris `18, 62`)
  - **Deskripsi Masalah & Solusi:**
    - *Masalah:* Beberapa tombol aksi berbasis `fetch` (seperti override/verifikasi log, simpan kamera, ganti model) belum menonaktifkan tombol selama request berlangsung sehingga rentan double-submit; `style.css` belum memiliki aturan `button:disabled`; input `sticker_code` di `vehicles.html:18` memiliki `maxlength="32"` sementara backend `web.py:1117` mengizinkan `64`; tabel `vehicles.html:62` menampilkan kode mentah `row.vehicle_type` (mis. `TRUCK_BOX`) alih-alih label ramah baca.
    - *Solusi:* Tambahkan helper disable/loading pada semua handler `fetch`, tambahkan gaya `button:disabled { opacity: 0.55; cursor: not-allowed; }` di `style.css`, ubah `maxlength="64"` di `vehicles.html`, dan tampilkan label kendaraan ramah baca via helper/dict `vehicles.label()`.
  - **Acceptance Criteria / Definition of Done (DoD):**
    - Tombol aksi tidak dapat diklik ganda selama request `fetch` sedang berjalan dan menampilkan state visual disabled.
    - `maxlength` input stiker di frontend konsisten `64` dengan validasi backend.
    - Kolom jenis kendaraan di `vehicles.html` menampilkan label manusiawi (bukan enum mentah).

- [x] **`UX-05` `[P2-Sedang]` Breadcrumb & Navigasi Balik di Detail Log**
  - **File Terdampak:**
    - `Tugas Citra Digital/prototype/app/templates/log_detail.html` (bagian atas `{% block content %}`)
  - **Deskripsi Masalah & Solusi:**
    - *Masalah:* Halaman detail log (`/logs/<id>`) tidak memiliki tautan navigasi balik ke daftar log, memaksa operator memakai tombol Back browser atau menu topbar.
    - *Solusi:* Tambahkan bar navigasi / breadcrumb ringkas dengan tombol `"← Kembali ke Log Kendaraan"` (mengarah ke `url_for('logs_page')` dengan label menyesuaikan role `beacukai`) di bagian atas `log_detail.html`.
  - **Acceptance Criteria / Definition of Done (DoD):**
    - Tautan `"← Kembali ke Log Kendaraan"` (atau `"← Kembali ke Log Bea Cukai"` untuk role `beacukai`) tampil jelas di atas kartu detail log dan mengarah ke `/logs`.

- [x] **`UX-06` `[P2-Sedang]` UX Kalibrasi ROI & Konsistensi Jalur Kamera**
  - **File Terdampak:**
    - `Tugas Citra Digital/prototype/app/templates/camera_settings.html` (baris `64–75, 124–130`)
    - `Tugas Citra Digital/prototype/app/static/app.js` (baris `554–655`)
  - **Deskripsi Masalah & Solusi:**
    - *Masalah:* Saat admin mengubah dropdown `.cs-direction` (`IN` ↔ `OUT`), dropdown `.cs-lane` tidak ikut menyesuaikan sehingga rawan salah konfigurasi (`OUT` dengan `LANE_IN`). Selain itu, pengaturan koordinat ROI (`X1, Y1, X2, Y2`) hanya bisa diisi manual lewat input angka.
    - *Solusi:* Sinkronkan otomatis `.cs-lane` saat `.cs-direction` berubah (`IN` → `LANE_IN`, `OUT` → `LANE_OUT`), dan tambahkan interaksi *mouse/pointer drag-select* langsung di atas `<canvas class="roi-canvas">` yang otomatis mengisi input `X1, Y1, X2, Y2` dan menggambar ulang kotak ROI.
  - **Acceptance Criteria / Definition of Done (DoD):**
    - Mengubah `direction` otomatis memperbarui `lane_id` yang sesuai.
    - Admin dapat menarik kotak (drag-select) langsung pada `<canvas class="roi-canvas">` dan nilai `X1..Y2` (0.00–1.00) terbarui real-time serta tersimpan benar ke backend.

- [x] **`UX-07` `[P2-Sedang]` Ganti `alert()` / `confirm()` Native dengan Toast & Modal**
  - **File Terdampak:**
    - `Tugas Citra Digital/prototype/app/static/app.js` (baris `142, 182, 767` dan panggilan dialog lainnya)
    - `Tugas Citra Digital/prototype/app/static/style.css`
    - `Tugas Citra Digital/prototype/app/templates/base.html`
  - **Deskripsi Masalah & Solusi:**
    - *Masalah:* Pemakaian `alert()` dan `confirm()` bawaan browser memblokir thread UI (menghentikan sementara polling & preview kamera) dan tampil tidak konsisten dengan tema gelap pos satpam.
    - *Solusi:* Implementasikan komponen toast notifikasi non-blocking (sukses/peringatan/galat, auto-dismiss) dan dialog konfirmasi `<dialog>` / modal kustom untuk tombol `[data-confirm]`.
  - **Acceptance Criteria / Definition of Done (DoD):**
    - Tidak ada lagi pemanggilan `window.alert(` atau `window.confirm(` di `app.js`.
    - Notifikasi kesalahan/sukses muncul sebagai toast non-blocking dan aksi destruktif memakai modal konfirmasi yang mendukung tombol `Esc` & klik batal.

- [x] **`UX-08` `[P2-Sedang]` Aksesibilitas & Kontras Visual Tombol Bahaya**
  - **File Terdampak:**
    - `Tugas Citra Digital/prototype/app/static/style.css` (baris `73`)
  - **Deskripsi Masalah & Solusi:**
    - *Masalah:* Pada `style.css:73`, aturan `button.bad { background: var(--bad); color: #2a0703; }` menghasilkan kontras rendah di monitor pos satpam yang terang/silau.
    - *Solusi:* Perbaiki kontras teks `button.bad` menjadi `color: #ffffff;` (dan pastikan hover/focus state tetap memenuhi rasio kontras WCAG AA `≥ 4.5:1`).
  - **Acceptance Criteria / Definition of Done (DoD):**
    - Teks pada seluruh tombol `button.bad` (Tolak Akses, Hapus, Batalkan) menggunakan warna `#ffffff` dengan kontras jelas di atas latar merah.

- [x] **`UX-09` `[P2-Sedang]` Lightbox Preview Foto Bukti**
  - **File Terdampak:**
    - `Tugas Citra Digital/prototype/app/templates/dashboard.html` (baris `146`)
    - `Tugas Citra Digital/prototype/app/templates/logs.html` (baris `126`)
    - `Tugas Citra Digital/prototype/app/static/app.js` & `style.css` (`.thumb`, baris `98`)
  - **Deskripsi Masalah & Solusi:**
    - *Masalah:* Thumbnail foto bukti (`.thumb`, lebar `96px`) di Dashboard dan Log Kendaraan terlalu kecil untuk membaca plat secara visual; operator harus membuka halaman detail log hanya untuk melihat foto lebih besar.
    - *Solusi:* Buat gambar `.thumb` dapat diklik (`cursor: zoom-in`) untuk membuka overlay lightbox sederhana berisi gambar penuh + info plat/waktu singkat, dapat ditutup via klik luar, tombol tutup, atau tombol `Esc`.
  - **Acceptance Criteria / Definition of Done (DoD):**
    - Mengklik `.thumb` di Dashboard maupun Log Kendaraan membuka lightbox gambar resolusi penuh tanpa berpindah halaman.
    - Lightbox tetap berfungsi setelah `refreshPanels()` mengganti isi `#log-table-body` (gunakan event delegation pada `document`).

---

### Fase 3 — Peningkatan Halaman Laporan, Audit & Master Data (`REP-01` s.d. `REP-05`)

- [x] **`REP-01` `[P1-Tinggi]` Paginasi Halaman Log Kendaraan**
  - **File Terdampak:**
    - `Tugas Citra Digital/prototype/app/db.py` (`list_gate_logs()`, baris `828–903`, + fungsi hitung total `count_gate_logs()`)
    - `Tugas Citra Digital/prototype/app/web.py` (`logs_page()`, baris `306–322`, `_query_logs_from_filters()`)
    - `Tugas Citra Digital/prototype/app/templates/logs.html`
  - **Deskripsi Masalah & Solusi:**
    - *Masalah:* `web.py:311` membatasi hasil secara statis `limit=200` tanpa offset sehingga data audit lama tidak bisa ditelusuri di UI saat volume kendaraan melewati 200 log.
    - *Solusi:* Tambahkan parameter `offset` pada `db.list_gate_logs()` dan query `COUNT(*)` dengan kondisi `WHERE` yang sama; dukung query string `page` dan `per_page` (default `50`, opsi `25/50/100`) di `/logs` beserta navigasi halaman (Sebelumnya / Nomor Halaman / Berikutnya) yang mempertahankan seluruh parameter filter aktif.
  - **Acceptance Criteria / Definition of Done (DoD):**
    - Halaman `/logs` menampilkan informasi *"Menampilkan X–Y dari Z log"* dan kontrol navigasi halaman.
    - Berpindah halaman tetap mempertahankan filter (`plate`, `decision`, `direction`, `visit_category`, `date_from`, `date_to`).
    - Unit test memverifikasi `offset`, `limit`, dan `total_count` di `db.py`.

- [x] **`REP-02` `[P1-Tinggi]` Strip Ringkasan Laporan Dinamis**
  - **File Terdampak:**
    - `Tugas Citra Digital/prototype/app/db.py` (fungsi agregasi ringkasan berdasarkan filter aktif)
    - `Tugas Citra Digital/prototype/app/web.py` (`logs_page()`, baris `306–322`)
    - `Tugas Citra Digital/prototype/app/templates/logs.html`
  - **Deskripsi Masalah & Solusi:**
    - *Masalah:* Halaman `/logs` hanya menampilkan tabel baris tanpa ringkasan metrik untuk rentang filter yang dipilih HRGA atau Bea Cukai.
    - *Solusi:* Tambahkan fungsi agregasi di `db.py` dengan filter identik `list_gate_logs()` untuk menghitung: **Total Pergerakan**, **Total IN**, **Total OUT**, **Unclosed IN**, **Total Kargo BC**, dan **Rata-rata Dwell Time (menit)**, lalu tampilkan sebagai strip ringkasan di atas tabel `logs.html`.
  - **Acceptance Criteria / Definition of Done (DoD):**
    - Strip ringkasan otomatis berubah mengikuti filter tanggal/kategori/keputusan yang diterapkan.
    - Nilai rata-rata dwell time aman saat tidak ada data berpasangan (tampil `—` atau `0` tanpa error pembagian nol).

- [x] **`REP-03` `[P2-Sedang]` Preset Tanggal & Mode Cetak Laporan**
  - **File Terdampak:**
    - `Tugas Citra Digital/prototype/app/templates/logs.html` (baris `58–68`)
    - `Tugas Citra Digital/prototype/app/static/app.js`
    - `Tugas Citra Digital/prototype/app/static/style.css`
  - **Deskripsi Masalah & Solusi:**
    - *Masalah:* Auditor harus mengisi input `date_from` dan `date_to` secara manual setiap kali ingin melihat laporan harian/mingguan/bulanan, dan mencetak halaman ikut mencetak topbar gelap serta form filter.
    - *Solusi:* Tambahkan tombol preset tanggal (**Hari Ini**, **Kemarin**, **7 Hari Terakhir**, **Bulan Ini**) yang mengisi input tanggal dan langsung submit filter, serta tombol **Cetak Laporan** (`window.print()`) dengan aturan `@media print` di `style.css` (latar putih, teks hitam, menyembunyikan `.topbar`, form filter, tombol aksi, dan kolom aksi).
  - **Acceptance Criteria / Definition of Done (DoD):**
    - Keempat preset tanggal mengisi rentang tanggal lokal yang tepat dan menyaring tabel.
    - Pratinjau cetak (`Ctrl+P` / tombol Cetak) menampilkan header laporan, strip ringkasan, dan tabel bersih tanpa topbar/filter/tombol.

- [x] **`REP-04` `[P2-Sedang]` Penyempurnaan Export CSV**
  - **File Terdampak:**
    - `Tugas Citra Digital/prototype/app/web.py` (`api_export_logs_csv()`, baris `811–878`)
  - **Deskripsi Masalah & Solusi:**
    - *Masalah:* Export CSV saat ini mencetak kode enum mentah (`CARGO_LOGISTIC`, `APPROVED`, `IN`) dan belum menyertakan kolom `lane_id`, `reason`, serta `assist_used`; selain itu batas `limit=5000` memotong data secara diam-diam tanpa peringatan kepada auditor.
    - *Solusi:* Petakan nilai arah, kategori kunjungan, dan keputusan ke label Indonesia yang ramah auditor (atau tampilkan label jelas), tambahkan kolom `Jalur (lane_id)`, `Alasan / Sumber Keputusan (reason)`, dan `Cross-Lane Assist (assist_used)`. Bila jumlah baris mencapai batas ekspor (`5000`), tambahkan baris catatan peringatan di akhir CSV dan header HTTP `X-Export-Truncated: true`.
  - **Acceptance Criteria / Definition of Done (DoD):**
    - File CSV dibuka bersih di Microsoft Excel (UTF-8 BOM tetap terjaga) dengan kolom `lane_id`, `reason`, `assist_used` serta label ramah auditor.
    - Proteksi CSV injection (`_csv_safe`) tetap diterapkan pada semua kolom baru.
    - Test regresi memverifikasi header kolom baru dan perilaku tanda batas ekspor.

- [x] **`REP-05` `[P2-Sedang]` Pencarian & Edit Master Data (Kendaraan & Jadwal/Izin)**
  - **File Terdampak:**
    - `Tugas Citra Digital/prototype/app/db.py` (`list_vehicles()`, `list_vehicle_bookings()`, `update_vehicle_booking()`)
    - `Tugas Citra Digital/prototype/app/web.py` (`vehicles_page()` baris `449–486`, `bookings_page()` baris `404–448`, `_bookings_page()` baris `1057–1072`)
    - `Tugas Citra Digital/prototype/app/templates/vehicles.html`, `app/templates/bookings.html`
  - **Deskripsi Masalah & Solusi:**
    - *Masalah:* Halaman `/vehicles` belum memiliki kotak pencarian plat/pemilik maupun filter status aktif/nonaktif; halaman `/bookings` belum memiliki pencarian plat/perusahaan dan belum menyediakan aksi **Ubah (Edit)** untuk mengoreksi jadwal izin yang sudah dibuat.
    - *Solusi:* Tambahkan filter pencarian (`q`) dan status (`all`/`active`/`inactive`) di `/vehicles`, serta tambahkan pencarian (`q`) dan alur edit booking (`GET /bookings?edit=<id>` + update di `POST /bookings/save`) di `/bookings`.
  - **Acceptance Criteria / Definition of Done (DoD):**
    - Admin/HRGA dapat mencari kendaraan berdasarkan plat/nama pemilik dan memfilter status aktif di `/vehicles`.
    - Admin/HRGA dapat mencari dan mengedit jadwal izin yang sudah ada di `/bookings` (dengan pencatatan audit log operator).

---

### Fase 4 — Refactoring Arsitektur & Maintainability (`ARCH-01` s.d. `ARCH-04`)

- [x] **`ARCH-01` `[P3-Arsitektur]` Modularisasi `app/web.py` dengan Flask Blueprints**
  - **File Terdampak:**
    - `Tugas Citra Digital/prototype/app/web.py` (saat ini `1.151` baris)
    - Paket baru `Tugas Citra Digital/prototype/app/routes/` (`auth.py`, `dashboard.py`, `logs.py`, `cameras.py`, `vehicles.py`, `admin.py`, `__init__.py`)
  - **Deskripsi Masalah & Solusi:**
    - *Masalah:* Seluruh 29+ endpoint HTML dan JSON API berkumpul dalam satu file monolitik `app/web.py` (1.151 baris), menyulitkan navigasi kode, review PR, dan pengujian terisolasi.
    - *Solusi:* Pecah route menjadi Flask Blueprints terpisah per domain (`auth`, `dashboard`, `logs`, `cameras`, `vehicles`, `admin`) sambil mempertahankan nama endpoint/URL existing (atau memperbarui `url_for()` secara konsisten di seluruh template & test).
  - **Acceptance Criteria / Definition of Done (DoD):**
    - `app/web.py` menjadi factory ringan (`< 200` baris) yang mendaftarkan blueprint dan error/context handler.
    - Seluruh URL route, template `url_for(...)`, dan suite `pytest` tetap 100% kompatibel tanpa regresi.

- [x] **`ARCH-02` `[P3-Arsitektur]` Pemisahan Schema & Repository di `app/db.py`**
  - **File Terdampak:**
    - `Tugas Citra Digital/prototype/app/db.py` (saat ini `1.179` baris)
    - Paket baru `Tugas Citra Digital/prototype/app/db/` (`connection.py`, `schema.py`, `logs_repo.py`, `vehicles_repo.py`, `cameras_repo.py`, `audit_repo.py`, `__init__.py`)
  - **Deskripsi Masalah & Solusi:**
    - *Masalah:* `app/db.py` (1.179 baris) mencampurkan konfigurasi koneksi, DDL skema, migrasi alter table, seeding, dan seluruh query CRUD lintas domain dalam satu file.
    - *Solusi:* Ubah menjadi paket `app/db/` dengan modul terpisah per tanggung jawab, lalu re-export fungsi publik di `app/db/__init__.py` agar seluruh pemanggil existing (`from app import db`) tetap bekerja tanpa breaking change.
  - **Acceptance Criteria / Definition of Done (DoD):**
    - DDL/migrasi terpisah di `schema.py` dan query terpisah per domain (`logs`, `vehicles`, `cameras`, `audit`).
    - Semua impor `from app import db` dan seluruh suite `pytest` berjalan hijau tanpa perubahan kontrak API internal.

- [x] **`ARCH-03` `[P3-Arsitektur]` Isolasi Lifecycle Background Worker (`web.py`, `run.py`)**
  - **File Terdampak:**
    - `Tugas Citra Digital/prototype/app/web.py` (`create_app()`, baris `160–180`)
    - `Tugas Citra Digital/prototype/run.py` (baris `35–46`)
    - `Tugas Citra Digital/prototype/app/camera_manager.py` (`stop_all()`, baris `178`)
  - **Deskripsi Masalah & Solusi:**
    - *Masalah:* `create_app()` secara langsung memanggil `camera_manager.manager.reload()` (baris `164`) dan memulai thread daemon `_warmup_models` (baris `178`). Hal ini memicu side-effect background thread setiap kali `create_app()` dipanggil di unit test atau CLI, dan belum ada shutdown hook untuk menutup koneksi RTSP secara bersih.
    - *Solusi:* Tambahkan parameter `create_app(start_workers: bool = False)` (atau pindahkan startup worker ke `run.py` saat menjalankan server), dan daftarkan `atexit.register(camera_manager.manager.stop_all)` agar seluruh stream RTSP berhenti bersih saat proses dihentikan.
  - **Acceptance Criteria / Definition of Done (DoD):**
    - Pemanggilan `create_app()` dalam `pytest` tidak menyalakan thread RTSP atau warmup yang tidak diperlukan.
    - Menjalankan `python run.py` (dev maupun `--prod`) tetap menyalakan `camera_manager` + warmup dan memanggil `stop_all()` bersih saat aplikasi berhenti.

- [x] **`ARCH-04` `[P3-Arsitektur]` Modularisasi Frontend `app/static/app.js`**
  - **File Terdampak:**
    - `Tugas Citra Digital/prototype/app/static/app.js` (saat ini `810` baris)
    - Modul baru `Tugas Citra Digital/prototype/app/static/js/` (`core.js`, `dashboard.js`, `camera.js`, `camera_settings.js`, `logs.js`, `audit_logs.js`)
    - `Tugas Citra Digital/prototype/app/templates/base.html` (`{% block scripts %}`, baris `61`) & template halaman terkait
  - **Deskripsi Masalah & Solusi:**
    - *Masalah:* Seluruh logika frontend (toast/modal, simulasi, live kamera, kalibrasi ROI, filter log, polling dashboard) menumpuk di satu file `app.js` (810 baris) yang dimuat di setiap halaman meskipun tidak digunakan.
    - *Solusi:* Pisahkan utilitas bersama (fetch helper, toast, modal konfirmasi, lightbox) ke `js/core.js` yang dimuat di `base.html`, lalu muat skrip spesifik halaman melalui `{% block scripts %}` di masing-masing template.
  - **Acceptance Criteria / Definition of Done (DoD):**
    - Setiap halaman hanya memuat `js/core.js` dan skrip spesifik halamannya sendiri.
    - Tidak ada console error pada seluruh halaman (`dashboard`, `camera`, `camera_settings`, `logs`, `log_detail`, `vehicles`, `bookings`, `audit_logs`, `training`).

---

## 5. Strategi Verifikasi & QA Checklist

Setiap fase dianggap selesai hanya setelah seluruh kriteria berikut terverifikasi:

### A. Pengujian Otomatis (`pytest`)
- [ ] Jalankan seluruh suite pengujian dari root repositori:
  ```powershell
  pytest "Tugas Citra Digital/prototype/tests" -v
  ```
- [ ] Pastikan `0 failed, 0 errors`, serta setiap perbaikan `BUG-01` s.d. `BUG-07` dan `REP-01` s.d. `REP-05` memiliki test regresi baru.
- [ ] Jalankan pengecekan tipe statis (bila terpasang di `.venv`):
  ```powershell
  mypy "Tugas Citra Digital/prototype/app"
  ```

### B. Pengujian Manual per Role (RBAC Matrix)
- [ ] **`admin`:** Dapat mengakses seluruh menu (topbar rapi 1 baris), mengelola kamera & ROI drag-select, mengganti model di `/training` tanpa reset form, mengelola master kendaraan/jadwal, melihat `/audit-logs`, dan menjalankan simulasi.
- [ ] **`satpam`:** Tidak melihat `Health`, `Training`, `Audit Operator`, maupun kartu *Simulasi Multi-Kamera*; dapat melakukan scan kamera/upload, verifikasi/override antrean pending, membuka lightbox foto, dan mengedit metadata kunjungan.
- [ ] **`hrga`:** Dapat mengelola master kendaraan & jadwal/izin (termasuk pencarian & edit), melihat log kendaraan dengan paginasi + ringkasan + preset tanggal, mencetak laporan bersih, dan mengekspor CSV.
- [ ] **`beacukai`:** Angka KPI *Kargo di Dalam Area (Unclosed IN)* cocok 100% dengan daftar `/logs?status=UNCLOSED_IN&visit_category=CARGO_LOGISTIC`; hanya melihat data kategori kargo; export CSV memuat kolom dokumen BC, segel, jalur, alasan, dan label ramah auditor.

### C. Pengujian Responsif & UI/UX
- [ ] Uji tampilan pada viewport **Desktop** (`1366×768` & `1920×1080`) dan **Mobile/Tablet** (`375×812` & `768×1024`).
- [ ] Pastikan tidak ada horizontal overflow tak terduga pada tabel/kartu, kontras `button.bad` terbaca jelas (`#ffffff` di atas merah), dan pratinjau cetak (`@media print`) pada `/logs` rapi.

### D. Pengujian Docker Build & Runtime (`OPS-01`)
- [ ] Jalankan build & smoke test container:
  ```powershell
  docker build -t smartgate:audit-test "Tugas Citra Digital/prototype"
  docker run --rm -p 5000:5000 smartgate:audit-test
  ```
- [ ] Verifikasi `GET http://127.0.0.1:5000/api/health` mengembalikan HTTP `200` dengan backend OCR aktif (bukan fallback template) dan model `YOLO11n (dataset v7) ONNX` termuat.

### E. Standar Commit & Kebersihan Repositori
- [ ] Gunakan format *Conventional Commits* (`fix(db): ...`, `feat(reports): ...`, `ui(nav): ...`, `refactor(web): ...`, `build(docker): ...`).
- [ ] Jalankan `git status` sebelum setiap commit untuk memastikan tidak ada file `*.ipynb`, `data/logs/*`, atau artefak sementara yang ikut ter-stage.
