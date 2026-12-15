# Laporan Audit & Redesign UI/UX Frontend — Smart Gate System

**Tanggal Audit & Finalisasi:** 15 Desember 2026 (WIB / GMT+7)  
**Versi Aset Statis:** `APP_VERSION = "2026.12.15a"`  
**Cakupan:** Seluruh 14 template Jinja2 (`app/templates/*.html` + `partials/macros.html`, `partials/log_quick_modal.html`), stylesheet (`app/static/style.css`), 11 modul JavaScript vanilla (`app/static/js/*.js`), header keamanan CSP (`app/web.py`), serta sinkronisasi query KPI (`app/db/logs_repo.py`).  
**Status Akhir:** **ALL PHASES (1–5) IMPLEMENTED & VERIFIED (0 Inline Style · 0 Inline Handler · 0 Inline Script · 0 External CDN · CSP `style-src 'self'` · 525/525 Test Lulus)**

---

## 1. Kartu Skor Audit per Halaman & Aset (Skala 0–10)

| Halaman / Aset | Skor Sebelum Redesign | Skor Sesudah Redesign | Status | Ringkasan Peningkatan Kunci |
| :--- | :-: | :-: | :---: | :--- |
| **Layout Shell (`base.html`)** | 6.8 / 10 | **9.7 / 10** | ✅ Lulus | Slim Sticky Topbar (`52px`) + mobile hamburger collapse `#nav-toggle` (`≤ 860px`), Role Hierarchy Badges (`ADMIN`, `SATPAM`, `HRGA`, `BEA CUKAI`), tombol `Keluar` `.btn-ghost .btn-sm`, `<details class="nav-dropdown">` utuh, serta `#confirm-dialog` & `#lightbox-dialog` (zoom `1:1`). |
| **Login (`login.html`)** | 7.6 / 10 | **9.6 / 10** | ✅ Lulus | Layout `.login-shell` terpusat, alert error `.form-alert--danger`, toggle Lihat/Sembunyikan Password `#toggle-password` (tanpa inline JS), dan tombol CTA `.btn-primary .btn-lg`. |
| **Dashboard (`dashboard.html`)** | 6.5 / 10 | **9.6 / 10** | ✅ Lulus | Layout `.dash-workspace` (Antrean Satpam & Log Terbaru naik ke kolom kiri utama 65%; Statistik Keputusan & `<details class="sim-drawer">` admin di kanan 35%), `.plate-chip`, tombol Quick-Action `#log-quick-modal` (di luar 5 kontainer polling), serta sinkronisasi KPI `UNCLOSED_IN` (mengecualikan `REJECTED`). |
| **Kamera 4CH (`camera.html`)** | 6.0 / 10 | **9.5 / 10** | ✅ Lulus | Toolbar ramping 2 baris, header slot sejajar 0px, `.cam-stage` memakai `clamp(190px, 27vh, 320px)` (`max-height: 62vh` saat `.cols-1`), `.slot-control-bar` inline (`.slot-stop` otomatis `disabled` saat webcam mati), dan poles `#gate-confirm-modal` (banner hijau vs amber, plaque plat `28px`, `.form-grid-2`, hint `Enter ↵`/`Esc`). |
| **Pengaturan Kamera (`camera_settings.html`)** | 6.6 / 10 | **9.4 / 10** | ✅ Lulus | Dropdown panjang (`.field-full`) bebas pemotongan teks, tombol global pada `.card-footer-bar`, badge `.cs-dirty-badge`, dan grid panduan `3×3` + instruksi di kanvas ROI kosong. |
| **Foto Manual (`upload.html`)** | 7.2 / 10 | **9.5 / 10** | ✅ Lulus | `.upload-grid`, `.file-dropzone` drag-and-drop, strip thumbnail pratinjau lokal (`#upload-preview-strip`), copy operator ringkas (fokus TNKB), dan state `.is-loading`. |
| **Log Kendaraan (`logs.html`)** | 6.7 / 10 | **9.6 / 10** | ✅ Lulus | Banner `.card--slim` saat area kosong, `.filter-bar--logs` proporsional (`Cari` `span 2`), `.plate-chip`, divider dashed halus antarbaris pasangan `IN↔OUT`, warna `.log-cell-rejected` untuk baris ditolak, `#log-quick-modal` + tautan `#paired_id`, serta seluruh kontrak tabel `rowspan="2"` & `WIB (GMT+7 Jakarta)` terjaga utuh. |
| **Detail Log (`log_detail.html`)** | 7.5 / 10 | **9.5 / 10** | ✅ Lulus | `.detail-grid`, `.section-divider` sebelum `Snapshot Bukti`, `.cat-switch` grid `2×2`, `.file-dropzone--compact`, `.empty-state` pada `Frame Terdeteksi`, tombol cetak `#log-detail-print-btn`, dan Lightbox pada `.stages figure img`. |
| **Master Kendaraan (`vehicles.html`)** | 5.8 / 10 | **9.7 / 10** | ✅ Lulus | Dikonversi dari 2-kolom sempit menjadi **Full-Width Table (100%)** + Modal CRUD `#vehicle-modal` (`js/vehicles.js`, auto-open `?edit=<id>`/error `400`), `.plate-chip` anti-wrap, dan tombol `Hapus` `.btn-danger .btn-sm`. |
| **Jadwal / Izin (`bookings.html`)** | 5.2 / 10 | **9.7 / 10** | ✅ Lulus | Dikonversi dari 2-kolom terpotong menjadi **Full-Width Table (100%)** + Modal CRUD `#booking-modal` (`js/bookings.js`, pre-fill waktu lokal WIB, dibungkus penuh `{% if can_edit %}` agar HTML `satpam` bebas `/bookings/save`), dan `.cell-date-range` 2 baris. |
| **Training YOLO (`training.html`)** | 6.8 / 10 | **9.5 / 10** | ✅ Lulus | KPI strip 4 metrik puncak, `.training-top-grid` 2 kolom, sanitasi path bobot lintas OS, tabel 70 epoch `.table-scroll--bounded` (`max-height: 360px`, sticky header, `<th>Visual mAP50</th>`), preview plot `.training-plot-img` (klik → Lightbox `1:1`), dan konfirmasi modal `showConfirm` sebelum mengganti model aktif. |
| **Audit Operator (`audit_logs.html`)** | 7.8 / 10 | **9.5 / 10** | ✅ Lulus | Filter 1 baris `.filter-bar--audit`, tombol `#audit-refresh`/`#audit-reset` `.btn-secondary`, serta smart deep-link `renderTargetCell()` (ter-escape `esc()`) menuju `/logs/<id>`, `/vehicles?edit=<id>`, `/bookings?edit=<id>`, dan `/cameras/settings`. |
| **Design System & JS (`style.css` + `js/*`)** | 6.4 / 10 | **9.7 / 10** | ✅ Lulus | Clean Cyber-Industrial Dark Theme (`#0f172a` / `#1e293b` / `#162032` / `#0b1120` / `#818cf8` / `#fbbf24`), `tabular-nums`, Button Taxonomy seragam, Unified Modal Engine (`core.js`), 100% `esc()`, 100% `X-CSRF-Token`, dan 0 CDN eksternal. |
| **Rata-Rata Keseluruhan** | **6.87 / 10** | **9.58 / 10** | **✅ Lulus** | **Clean Cyber-Industrial Dark · 6 Modal Terpadu · 525/525 Test PASS** |

---

## 2. Daftar 6 Sistem Modal Terpadu (Unified Modal Engine — `core.js`)

1. **`#vehicle-modal` (`/vehicles` + `js/vehicles.js`):** Modal CRUD 2-kolom Tambah/Ubah kendaraan di atas Full-Width Table, mendukung progressive enhancement `?edit=<id>` & validasi HTTP `400` via `data-auto-open="1"`.
2. **`#booking-modal` (`/bookings` + `js/bookings.js`):** Modal CRUD 2-kolom Tambah/Ubah jadwal/izin HRGA dengan pre-fill waktu lokal WIB, terproteksi RBAC `{% if can_edit %}` (absen penuh pada peran `satpam`).
3. **`#log-quick-modal` (`/` & `/logs`, `partials/log_quick_modal.html`):** Pratinjau cepat foto bukti, metadata kunjungan, tautan ke log pasangan `IN↔OUT`, serta aksi cepat Bypass / Tolak Akses ke `POST /api/logs/<id>/action` via event delegation (diletakkan di luar 5 kontainer polling Dashboard).
4. **`#confirm-dialog` (Universal Confirm Modal `[data-confirm]`):** Pengganti `window.confirm()` dengan judul konteks, varian warna (`danger`/`warning`/`primary`), fokus aman pada `#confirm-cancel` untuk aksi destruktif, digunakan pada hapus kendaraan, batal booking, dan ganti model YOLO aktif.
5. **`#lightbox-dialog` (Image Lightbox + Zoom `1:1`):** Pratinjau resolusi penuh untuk `img.thumb`, `img.snapshot`, `.stages figure img`, dan `.training-plot-img` dengan tombol toggle `Perbesar 1:1` / `Pas Layar`.
6. **`#gate-confirm-modal` (`/camera` ≥ 77%):** Poles modal konfirmasi pembukaan gerbang dengan aksen status hijau (*Authorized*) vs amber (*Unregistered*), plaque plat `.plate-chip.plate-lg`, input `.form-grid-2`, serta petunjuk keyboard `Enter ↵` dan `Esc`.

---

## 3. Verifikasi Keamanan, CSP, & Regresi Akhir

- **Header Keamanan (`app/web.py`):** `Content-Security-Policy: default-src 'self'; img-src 'self' data:; style-src 'self'` terverifikasi identik di seluruh halaman.
- **Pemindaian Statis Otomatis (seluruh template, `style.css`, & 11 berkas `js/*.js`):**
  - Inline `\bstyle\s*=`: **0 temuan**
  - Inline event handler `\bon(click|change|submit|input|keydown|keyup|load|error)\s*=`: **0 temuan**
  - Blok `<script>` inline tanpa `src=`: **0 temuan**
  - URL eksternal / CDN `https?://`: **0 temuan**
- **Sinkronisasi KPI Backend (`app/db/logs_repo.py`):** Menambahkan `AND decision <> 'REJECTED'` pada `stats()` dan filter `UNCLOSED_IN` agar angka *Kendaraan di Dalam Area* di Dashboard dan `/logs` konsisten 100%.
- **Suite Pengujian Otomatis (`python tests\test_pipeline.py`):** **`525/525` pemeriksaan lulus (exit code `0`)**, termasuk `test_phase5_cyber_industrial_ui_and_modals()`.
