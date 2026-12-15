# Blueprint Redesign UI/UX & Rencana Eksekusi Frontend — Smart Gate System

> **STATUS: IMPLEMENTED (Fase 1–5 Selesai, 15 Des 2026)** — Seluruh redesign Clean Cyber-Industrial Dark Theme, 6 modal terpadu, Full-Width Tables, sinkronisasi KPI `UNCLOSED_IN`, dan hardening CSP telah selesai dieksekusi (`APP_VERSION = "2026.12.15a"`, **525/525** pemeriksaan `tests/test_pipeline.py` lulus, 0 temuan statis inline style/handler/script/CDN).

- **Versi Dokumen:** `1.0.0-FINAL` (Implemented)
- **Tanggal Audit:** 15 Desember 2026 (WIB / GMT+7)
- **Peran Penyusun:** Principal UI/UX Architect & Frontend Systems Auditor (Mode Read-Only Codebase)
- **Target Aplikasi:** `Tugas Citra Digital/prototype` (`APP_VERSION = "2026.12.14i"` → bump ke `"2026.12.15a"` saat eksekusi)
- **Metode Audit:** Pembacaan penuh 100% kode aktual (13 template Jinja2, `style.css` 777 baris, 9 modul JS vanilla, 6 Flask Blueprints, `web.py`, dan 3.609 baris `tests/test_pipeline.py`) **ditambah inspeksi visual nyata & 23 screenshot langsung** pada server `http://127.0.0.1:5000` di viewport laptop pos satpam (`1366×768`) dan mobile (`390×844`).
- **Arah Estetika:** **Clean Cyber-Industrial Dark Theme** — palet slate gelap solid ergonomis 24/7 tanpa gradien neon AI, tanpa glassmorphism berat, kontras WCAG AA, angka `tabular-nums`, dan chip plat TNKB terbaca < 1 detik.
- **Batasan Mutlak:** **0** atribut inline `style="..."`, **0** inline JS handler (`onclick`/`onchange`/`onsubmit`), **0** CDN eksternal (100% offline/LAN-safe), CSP tetap `default-src 'self'; img-src 'self' data:; style-src 'self'`, `100%` interpolasi `innerHTML` melalui `esc()`, `100%` mutasi `fetch()` menyertakan `X-CSRF-Token`, dan `496/496` pengujian `tests/test_pipeline.py` wajib lulus.

---

## 1. Executive Audit & Skor Kondisi Saat Ini (Per Halaman & Aset)

> **Catatan Metodologi Skor:** Dokumen lama `docs/AUDIT_UI_UX_FRONTEND.md` menilai kepatuhan teknis dasar (bebas inline style & target sentuh 44px) dengan rata-rata `9.72/10`. Namun, inspeksi visual nyata pada resolusi kerja pos satpam (`1366×768`) dan mobile (`390×844`) mengungkap masalah tata letak, hierarki tombol, keterbacaan plat nomor, dan kepadatan vertikal yang signifikan. Skor di bawah ini adalah **Skor Ergonomi & Visual Operasional Nyata** (skala 0–10).

### 1.1 Tabel Audit Menyeluruh (13 Template + CSS + 9 Modul JS)

| Halaman / Aset | File & Baris Aktual | Masalah Ergonomi, Visual Clutter, Inkonsistensi, & Friksi Klik/Scroll (Bukti Kode + Screenshot `1366×768` & `390×844`) | Skor Saat Ini | Skor Target |
| :--- | :--- | :--- | :-: | :-: |
| **Layout Shell & Navigasi** | `app/templates/base.html:14-83`<br>`app/static/style.css:25-39, 208-213, 352-395` | 1. Tombol **`Keluar`** (`base.html:53` `<button class="small">`) mewarisi warna biru primer terang (`var(--accent)`) sehingga menjadi CTA paling mencolok di seluruh halaman (risiko salah klik logout).<br>2. Pada mobile `390×844`, `.topbar` tidak memiliki tombol collapse/hamburger sehingga membungkus menjadi **4 baris vertikal setinggi `~160px` (20% tinggi layar)** dalam kondisi `position: sticky`.<br>3. Badge peran (`role-admin`, dll.) berukuran kecil (`11px`) dengan kontras tipis dan nama `admin` tampil polos tanpa pembatas visual dari navigasi.<br>4. `#confirm-dialog` (`base.html:67-73`) belum memiliki header judul/ikon konteks, dan `#lightbox-dialog` (`base.html:74-80`) belum mendukung toggle zoom `1:1` untuk gambar matriks rapat. | **6.8 / 10** | **9.6 / 10** |
| **Partial Macros** | `app/templates/partials/macros.html:1-11` | Macro `dir_switch` bekerja baik dan aksesibel (`aria-pressed`), namun tombol tidak aktif terlalu gelap menyatu dengan kartu dan belum memiliki indikator ikon/arah (`↙ IN` / `↗ OUT`) yang tegas. | **8.2 / 10** | **9.5 / 10** |
| **1. Login** (`/login`) | `app/templates/login.html:1-36`<br>`style.css:203` | 1. Tidak mewarisi struktur komponen form modern: tidak ada toggle **Lihat/Sembunyikan Password** (rawan salah ketik di pos jaga malam).<br>2. Heading `LOGIN OPERATOR` (`h2`) berwarna abu-abu redup (`var(--muted)`) dengan ukuran `15px`, kurang tegas sebagai identitas gerbang utama.<br>3. Pesan error (`<p class="bad">`) hanya teks merah polos tanpa kotak alert berbingkai (`role="alert"`). | **7.6 / 10** | **9.5 / 10** |
| **2. Dashboard** (`/`) | `app/templates/dashboard.html:1-163`<br>`js/dashboard.js:1-67` | 1. **Prioritas terbalik di `1366×768`:** Kartu dev/uji **`Simulasi Multi-Kamera`** menempati kolom tengah utama (`dashboard.html:53-83`), mendorong **`Menunggu Tindakan Satpam`** ke pojok kanan dan melempar tabel **`Log Terbaru` sepenuhnya ke bawah fold** (butuh scroll `478px`, `scrollHeight: 1246px`).<br>2. **Diskrepansi angka KPI nyata:** KPI `Kendaraan di Dalam Area (Unclosed IN)` menampilkan **`1`** (karena `db.stats()` di `logs_repo.py:347` ikut menghitung log `REJECTED`), sedangkan `/logs` menampilkan **`0`**!<br>3. Tabel `Statistik Keputusan` (`table.kv`, `style.css:89`) meratakan angka ke kiri pada posisi `45%` lebar kartu sehingga separuh kanan kartu kosong.<br>4. Plat nomor di `Log Terbaru` (`S1028ET`) tampil sebagai `<code>` biru kecil tanpa gaya plat TNKB, dan tombol `Tangani`/`Detail` memaksa pindah halaman tanpa opsi **Quick-Action Modal**. | **6.5 / 10** | **9.5 / 10** |
| **3. Kamera 4CH** (`/camera`) | `app/templates/camera.html:1-174`<br>`js/camera.js:1-727` | 1. **Gagal memuat 4 kamera dalam 1 layar `1366×768` (`scrollHeight: 1556px`):** Toolbar atas memakan `~230px` + header kartu kamera tidak sejajar (pada `CCTV 2`, badge panjang mendorong `cam_in_approach` turun baris sehingga kotak video `CCTV 2` turun `~28px` dibanding `CCTV 1`) + dropdown webcam penuh + baris 4 tombol → **seluruh kamera jalur OUT (`CCTV 3` & `CCTV 4`) terlempar keluar layar**.<br>2. **"Lautan tombol biru identik":** 4 tombol di toolbar (`Aktifkan Semua`, `Matikan Semua`, `Plat: Aktif`, `Deteksi Objek`) dan 3 tombol per slot (`Aktifkan`, `Matikan`, `Plat + OCR Saja`) semuanya berwarna biru primer menyala (bahkan `Matikan` tetap biru terang saat kamera mati).<br>3. Badge `IN` dan `READY` memakai warna biru yang sama persis (`style.css:225, 323`).<br>4. Modal gerbang (`#gate-confirm-modal`, `camera.html:117-172`) belum memiliki pembeda aksen header tegas antara *Authorized* vs *Unregistered* serta belum menampilkan petunjuk tombol cepat (`Enter` / `Esc`). | **6.0 / 10** | **9.4 / 10** |
| **4. Pengaturan Kamera** (`/cameras/settings`) | `app/templates/camera_settings.html:1-151`<br>`js/camera_settings.js:1-264` | 1. **Pemotongan teks `<select>`:** Grid 2 kolom di dalam kartu 2 kolom menyisakan `~285px` per dropdown sehingga label penting terpotong (`Depan Gerbang 1 — Plat Nomor (Fokus TNKI...`).<br>2. Tombol global `Muat Daftar Webcam` dan `Simpan Pengaturan Global & Perubahan Slot` (`camera_settings.html:27-30`) bertumpuk canggung di kolom ke-4.<br>3. Kanvas `Kalibrasi ROI Visual` (`camera_settings.html:130-133`) menampilkan persegi cyan di atas kotak hitam kosong tanpa grid bantu / petunjuk ambil snapshot referensi terlebih dahulu, dan halaman memanjang `>2.500px` untuk 4 slot. | **6.6 / 10** | **9.3 / 10** |
| **5. Foto Manual** (`/upload`) | `app/templates/upload.html:1-28`<br>`js/upload.js:1-37` | 1. Menggunakan `<input type="file">` mentah bawaan browser (tombol putih terang OS berbenturan dengan dark theme dan menempel `~6px` ke tombol `Proses Foto`) tanpa *dropzone* visual dan tanpa pratinjau thumbnail berkas yang dipilih.<br>2. Deskripsi penuh jargon algoritma CV (`CLAHE → bilateral → koreksi perspektif → fusi`) yang tidak relevan bagi operator pos satpam. | **7.2 / 10** | **9.4 / 10** |
| **6. Log Kendaraan** (`/logs`) | `app/templates/logs.html:1-347`<br>`js/logs.js:1-44` | 1. **Overhead vertikal `~580px` sebelum baris tabel pertama:** Kartu `Kendaraan Sedang di Dalam Area (0)` tetap memakan `~120px` walau kosong + 6 kartu ringkasan + 2 baris filter membuat hanya **1 baris log terlihat tanpa scroll di `1366×768`** (dan di mobile `390×844` butuh scroll `~1.600px` melewati 8 input filter!).<br>2. **Filter bar timpang:** Input terpenting `Cari (Plat / Nama / Vendor / No. BC)` hanya mendapat lebar `~170px` (setara dropdown `Arah`), sedangkan `Baris / Halaman` jatuh sendirian ke baris ke-2. Tombol `Cetak Laporan` berwarna biru primer mencolok.<br>3. **Friksi tabel berpasangan (`rowspan=2`):** Kolom aksi hanya merender **1 tombol `Detail`** (menuju log `OUT`), sehingga operator kehilangan akses 1-klik ke log pasangan `IN` dari tabel; selain itu belum ada **Quick-Action / Preview Modal**. Pada baris `Tolak Akses` tanpa vendor, nama kategori `"Tamu / Vendor"` tercetak ganda (teks + badge), dan waktu `09:02` tetap diberi latar kuning seolah masuk area. | **6.7 / 10** | **9.5 / 10** |
| **7. Detail Log** (`/logs/<id>`) | `app/templates/log_detail.html:1-230`<br>`js/log_detail.js:1-122` | 1. Di kartu tengah, heading `SNAPSHOT BUKTI` (`log_detail.html:62`) menempel rapat di bawah tabel pasangan log sementara menyisakan ruang kosong `~350px` di bawahnya.<br>2. Tombol `Kategori Kunjungan` (`.cat-switch`, 4 tombol) terlipat tanggung `3 + 1` baris di `1366×768` (seharusnya grid `2×2` rapi).<br>3. Tabel `Frame Terdeteksi` (`log_detail.html:187-212`) hanya merender `<thead>` kosong tanpa baris *empty state* saat `events` kosong, dan gambar `.stages figure img` (`log_detail.html:222`) tidak memiliki kelas `thumb`/`snapshot` sehingga **tidak bisa dibuka di Lightbox** (`core.js:78`). | **7.5 / 10** | **9.5 / 10** |
| **8. Master Kendaraan** (`/vehicles`) | `app/templates/vehicles.html:1-108` | 1. **Layout 2 kolom permanen 50/50 merusak tabel:** Form `Tambah Kendaraan` memakan separuh layar kiri secara permanen, menjepit tabel 8 kolom di kanan hingga **plat nomor patah menjadi 2 baris** (`B 1234` / `XYZ`), header `BERLAKU S.D.` patah 2 baris, dan aksi menumpuk vertikal.<br>2. **Bahaya UX:** Tombol destruktif **`Hapus`** (`vehicles.html:89`) berwarna **biru primer terang** (tampak seperti CTA utama!), sedangkan `Ubah` berwarna gelap redup.<br>3. Pada mobile `390×844`, pengguna harus men-scroll melewati seluruh form tambah sebelum bisa melihat 1 baris kendaraan. | **5.8 / 10** | **9.6 / 10** |
| **9. Jadwal / Izin** (`/bookings`) | `app/templates/bookings.html:1-121` | **Kerusakan tata letak terparah di `1366×768`:**<br>1. Form permanen 9 field di kolom kiri (50% layar) menjepit tabel 9 kolom di kanan hingga **plat nomor patah menjadi 3 baris vertikal (`S` / `1028` / `ET`)**, kolom **`BERLAKU` patah menjadi 6 baris per entri**, dan tombol **`Ubah`/`Batalkan` terpotong di tepi kanan kartu** disertai horizontal scrollbar putih kasar di tengah kartu.<br>2. Form kiri sendiri terlalu panjang sehingga tombol `Simpan Jadwal / Izin` jatuh ke bawah fold. | **5.2 / 10** | **9.6 / 10** |
| **10. Training YOLO** (`/training`) | `app/templates/training.html:1-149`<br>`js/training.js:1-28` | 1. **Tabel `Riwayat Epoch` merender 70 baris penuh tanpa batas tinggi (`~3.200px` vertikal)** sehingga admin harus scroll >5 layar untuk mencapai plot evaluasi, dan kolom ke-9 memiliki `<th>` kosong (`training.html:116`).<br>2. Plot `confusion_matrix.png` dirender selebar kolom penuh dengan tinggi `>900px` (melebihi tinggi layar `768px`, mustahil dibaca utuh sekaligus) dengan latar putih `#ffffff` menyilaukan.<br>3. Tombol `Aktifkan` model deteksi produksi tidak memiliki dialog konfirmasi (`data-confirm`). | **6.8 / 10** | **9.4 / 10** |
| **11. Audit Operator** (`/audit-logs`) | `app/templates/audit_logs.html:1-78`<br>`js/audit_logs.js:1-99` | 1. Tombol sekunder `Refresh` (`audit_logs.html:9`) dan `Reset` (`audit_logs.html:52`) memakai `<button>` polos sehingga keduanya tampil biru primer menyala.<br>2. Kolom `Target` merender `<code>gate_log</code> #3` dengan warna biru seperti tautan, padahal bukan hyperlink menuju `/logs/3` (atau `/vehicles`, `/bookings`, `/cameras/settings`). | **7.8 / 10** | **9.5 / 10** |
| **Design System CSS** | `app/static/style.css:1-777` | 1. Palet lama (`#0f1216`, `#171c23`, `#4aa3ff`, `#2ecc71`, `#e74c3c`, `#f1c40f`) belum mengikuti standar slate cyber-industrial modern dan mencampur belasan warna hardcoded (`#f39c12`, `#c39bd3`, `#cfd8e3`, `#d2a8ff`, `#b58900`, `#ffe27a`, `#8af0b4`, `#080b10`).<br>2. Selector global `button { background: var(--accent) }` (`style.css:66-69`) dan `code { color: var(--accent) }` (`style.css:23`) merusak hierarki tombol dan membuat semua teks teknis tampak seperti link.<br>3. Belum memiliki token spacing, radius, z-index, `.plate-chip`, `.btn-*` taxonomy, maupun `tabular-nums`. | **6.4 / 10** | **9.7 / 10** |
| **Modul JS Vanilla** | `app/static/js/*.js` (9 berkas) | 1. Arsitektur modular & keamanan (`esc()`, `X-CSRF-Token`, 0 inline handler) sudah sangat bersih (**9.8/10 untuk keamanan**).<br>2. Namun `core.js` belum memiliki **Unified Modal Engine** untuk CRUD modal (`/vehicles`, `/bookings`), Quick-Action Log Modal, zoom `1:1` pada Lightbox, toggle mobile navbar, maupun state `.is-loading` terpusat. | **7.9 / 10** | **9.7 / 10** |
| **RATA-RATA** | **Seluruh Sistem Frontend** | **Keamanan CSP & RBAC sudah kuat, tetapi ergonomi operator `1366×768`, taksonomi tombol, keterbacaan plat, dan modalisasi CRUD membutuhkan perombakan terstruktur.** | **6.87 / 10** | **9.51 / 10** |

---

### 1.2 Lima Akar Masalah Sistemik (Root Causes) yang Wajib Diselesaikan

1. **Global `<button>` & `<code>` Styling Collision (`style.css:23, 66-83`):** Semua `<button>` tanpa kelas otomatis menjadi tombol CTA biru terang (`Keluar`, `Hapus`, `Reset`, `Refresh`, `Cetak Laporan`, `Matikan`), sementara `<a class="btn">` menjadi outline gelap. Semua `<code>` otomatis berwarna biru aksen tanpa `white-space: nowrap`, sehingga plat nomor terpecah vertikal dan tidak dapat dibedakan dari ID sesi atau IP address.
2. **Layout 2-Kolom Permanen 50/50 pada Halaman Tabel Lebar (`vehicles.html:6`, `bookings.html:6`):** Menempatkan form input permanen bersebelahan `1fr : 1fr` dengan tabel 8–9 kolom di layar `1366px` menghancurkan keterbacaan tabel master & jadwal. Memindahkan form tambah/ubah ke **Modal CRUD** dan memberikan **100% lebar layar untuk tabel** menyelesaikan masalah ini secara tuntas.
3. **Defisit Ruang Vertikal (*Above-the-Fold Starvation*) di `1366×768` (`camera.html`, `dashboard.html`, `logs.html`, `training.html`):** Padding toolbar yang boros, kartu simulasi dev di posisi utama dashboard, panel kosong yang tidak mengecil di `/logs`, serta tabel 70 epoch tanpa `max-height` di `/training` memaksa operator melakukan scroll panjang untuk tugas inti.
4. **Ketiadaan Alur Tindakan Cepat (*Quick-Action Modal*) untuk Log & Navigasi Pasangan `IN↔OUT`:** Operator di `/` atau `/logs` harus berpindah halaman penuh ke `/logs/<id>` hanya untuk melihat foto besar + alasan gagal baca lalu menekan *Bypass* atau *Tolak*, serta kehilangan tautan 1-klik ke log `IN` pada baris berpasangan `rowspan=2`.
5. **Sticky Topbar Tanpa Mode Collapse di Layar Sempit (`style.css:25-35, 208-213`):** Di layar `≤ 860px` (`390×844`), topbar membungkus menjadi 4 baris setinggi `~160px` yang terus menempel di atas layar saat scroll.

---

## 2. Design System & Token Spesifikasi (`app/static/style.css`)

### 2.1 CSS Custom Properties (`:root`) — Clean Cyber-Industrial Dark Theme

Dilarang menggunakan gradien neon ungu-biru, `backdrop-filter: blur(...)` berat, atau drop-shadow warna-warni. Gunakan permukaan slate bertingkat solid dengan garis batas tegas yang nyaman untuk mata operator pos jaga 24 jam. Pertahankan alias variabel lama (`--bg`, `--panel`, dll.) di bawah token baru agar kompatibilitas komponen transisi tetap 100% terjaga.

```css
:root {
  /* 1. Surface Hierarchy (Clean Cyber-Industrial Slate) */
  --bg-canvas: #0f172a;        /* Slate-900: Latar utama halaman */
  --bg-surface: #1e293b;       /* Slate-800: Kartu & panel utama */
  --bg-elevated: #162032;      /* Header tabel sticky, topbar, header/footer modal */
  --bg-inset: #0b1120;         /* Slate-950: Field input, stage kamera, chip plat, blok JSON */
  --bg-hover: #263349;         /* Hover baris tabel & tombol ghost/secondary */
  --bg-active: #2d3d56;        /* State aktif ringan */

  /* 2. Borders & Dividers */
  --border-subtle: #334155;    /* Slate-700: Garis kartu, sel tabel, divider */
  --border-strong: #475569;    /* Slate-600: Border input, chip plat, hover kartu */
  --border-focus: #818cf8;     /* Indigo-400: Focus ring aksesibilitas keyboard */

  /* 3. Typography Colors (WCAG AA Verified on #0f172a & #1e293b) */
  --text-primary: #f1f5f9;     /* Slate-100: Rasio kontras > 13:1 */
  --text-secondary: #cbd5e1;   /* Slate-300: Label form, teks tabel sekunder */
  --text-muted: #94a3b8;       /* Slate-400: Metadata, timestamp, caption (rasio >= 4.7:1) */
  --text-on-accent: #0b1120;   /* Teks gelap kontras tinggi di atas tombol solid terang */

  /* 4. Brand & Accent (Solid, Non-Neon) */
  --accent-primary: #818cf8;         /* Indigo-400 */
  --accent-primary-hover: #a5b4fc;   /* Indigo-300 */
  --accent-primary-soft: rgba(129, 140, 248, 0.16);
  --accent-secondary: #fbbf24;       /* Amber-400: Sorotan operasional */
  --accent-secondary-soft: rgba(251, 191, 36, 0.16);

  /* 5. High-Contrast Semantic Statuses (WCAG AA) */
  --status-ok: #10b981;              /* Emerald-500: Tombol sukses / konfirmasi gerbang */
  --status-ok-text: #34d399;         /* Emerald-400: Teks & badge sukses / IN / ONLINE */
  --status-ok-bg: rgba(16, 185, 129, 0.16);
  --status-ok-border: rgba(52, 211, 153, 0.35);

  --status-danger: #ef4444;          /* Red-500: Tombol hapus / reject */
  --status-danger-text: #f87171;     /* Red-400: Teks & badge bahaya / OFFLINE / REJECTED */
  --status-danger-bg: rgba(239, 68, 68, 0.16);
  --status-danger-border: rgba(248, 113, 113, 0.35);

  --status-warn: #f59e0b;            /* Amber-500: Tombol bypass / peringatan */
  --status-warn-text: #fbbf24;       /* Amber-400: Teks & badge OUT / LOW_CONF / UNCLOSED */
  --status-warn-bg: rgba(245, 158, 11, 0.16);
  --status-warn-border: rgba(251, 191, 36, 0.35);

  --status-info: #0ea5e9;            /* Sky-500 */
  --status-info-text: #38bdf8;       /* Sky-400: Info / READY / Kargo BC */
  --status-info-bg: rgba(56, 189, 248, 0.16);
  --status-info-border: rgba(56, 189, 248, 0.35);

  /* 6. Font Stacks (100% Offline-Safe, 0 External Google Fonts CDN) */
  --font-sans: "Inter", "Segoe UI", system-ui, -apple-system, BlinkMacSystemFont, sans-serif;
  --font-mono: "JetBrains Mono", "Cascadia Mono", Consolas, "Liberation Mono", monospace;

  /* 7. Spacing Scale (4px Base Grid) */
  --sp-1: 4px;
  --sp-2: 8px;
  --sp-3: 12px;
  --sp-4: 16px;
  --sp-5: 20px;
  --sp-6: 24px;
  --sp-8: 32px;

  /* 8. Border Radius Scale */
  --radius-sm: 6px;   /* Input, tombol, badge, plate-chip, thumbnail */
  --radius-md: 8px;   /* Sub-panel, ROI stage, toast, dropdown */
  --radius-lg: 12px;  /* Card utama, KPI tile, modal dialog */

  /* 9. Minimal Industrial Shadows (Solid Dark Depth, No Colored Glow) */
  --shadow-sm: 0 1px 2px rgba(2, 6, 23, 0.45);
  --shadow-md: 0 8px 20px rgba(2, 6, 23, 0.55);
  --shadow-lg: 0 18px 40px rgba(2, 6, 23, 0.72);

  /* 10. Z-Index Layer Contract */
  --z-sticky-cell: 5;
  --z-topbar: 40;
  --z-dropdown: 60;
  --z-modal-backdrop: 90;
  --z-modal: 100;
  --z-toast: 120;

  /* 11. Legacy Compatibility Aliases (JANGAN DIHAPUS) */
  --bg: var(--bg-canvas);
  --panel: var(--bg-surface);
  --panel-2: var(--bg-inset);
  --line: var(--border-subtle);
  --text: var(--text-primary);
  --muted: var(--text-muted);
  --ok: var(--status-ok-text);
  --bad: var(--status-danger-text);
  --warn: var(--status-warn-text);
  --accent: var(--accent-primary);
}
```

### 2.2 Aturan Tipografi & Keterbacaan Plat Nomor (1-Detik Readability)

1. **Angka Tabular Wajib (`font-variant-numeric: tabular-nums`):** Terapkan pada `table.data td`, `table.kv td`, `.kpi-value`, `.summary-val`, `.plate-chip`, `.badge`, `.log-time-cell`, dan `<time>` agar kolom waktu `08:15` vs `11:42`, skor `0.95`, serta angka KPI sejajar vertikal sempurna dan tidak bergeser saat polling live.
2. **Netralisasi `<code>` Umum vs `.plate-chip` Khusus TNKB:**
   - Ubah `code` umum (`style.css:23`) dari warna teks link biru menjadi inline code chip netral: `font-family: var(--font-mono); font-size: 12.5px; color: var(--text-secondary); background: var(--bg-inset); border: 1px solid var(--border-subtle); padding: 1px 6px; border-radius: 4px;` sehingga tidak menipu mata sebagai tautan aktif.
   - Buat komponen khusus **`.plate-chip`** untuk seluruh nomor plat kendaraan di tabel, kartu antrean, dan detail log:
     ```css
     .plate-chip {
       display: inline-flex;
       align-items: center;
       padding: 3px 10px;
       background: #0b1120;
       color: #f8fafc;
       border: 1.5px solid #64748b;
       border-radius: var(--radius-sm);
       font-family: var(--font-mono);
       font-size: 13.5px;
       font-weight: 700;
       letter-spacing: 0.08em;
       line-height: 1.3;
       white-space: nowrap; /* WAJIB: cegah plat patah jadi 2-3 baris vertikal! */
       font-variant-numeric: tabular-nums;
       box-shadow: inset 0 1px 0 rgba(255, 255, 255, 0.06);
     }
     .plate-chip.plate-lg {
       font-size: 28px;
       padding: 6px 16px;
       border-width: 2px;
       border-color: var(--accent-primary);
       letter-spacing: 0.10em;
     }
     ```
   - **Guardrail Kontrak Test pada `.plate-chip`:** Tetap render string asli dari database di dalam elemen `<code class="plate-chip">{{ row.plate_number }}</code>` / `<code class="plate-chip">{{ log.plate_text or '—' }}</code>` tanpa menyisipkan spasi buatan yang menghapus substring ternormalisasi (karena `tests/test_pipeline.py:3215` memeriksa `"B1234XYZ" in logs_html` dan `:1712` memeriksa `"B 1234 XYZ" in logs_html`). `letter-spacing: 0.08em` sudah memberikan pemisahan karakter yang sangat jelas secara visual!

---

### 2.3 Evaluasi & Keputusan Layout Shell (`app/templates/base.html`)

#### Perbandingan Arsitektur Navigasi pada Layar Pos Satpam (`1366×768`)

| Kriteria Operasional | Opsi A: Compact Collapsible Sidebar (`220px` / `64px`) + Slim Topbar | Opsi B (DIPILIH): Refined Slim Sticky Topbar (`52px` Desktop + Collapsible Drawer `≤ 860px`) |
| :--- | :--- | :--- |
| **Lebar Horizontal Tersedia di `1366×768`** | Hanya **`1.114px`** (saat terbuka `220px`) atau `1.270px` (saat ikon `64px`). Mempersempit tabel 9 kolom `/logs`, `/bookings`, `/vehicles` dan memotong rasio 16:9 grid 2×2 `/camera`. | **`1.334px` penuh** (`100%` viewport dikurangi `2 × 16px` padding `main`, `max-width: 1440px`). Memberi ruang maksimal bagi tabel 9 kolom dan 2×2 video 16:9. |
| **Tinggi Vertikal Tersedia di `1366×768`** | Tetap butuh slim topbar (`~44px`) untuk breadcrumb/status user → sisa tinggi sama (`~724px`). | Tinggi terkunci **`52px` (1 baris tunggal)** di desktop `≥ 861px` → menyisakan **`716px`** bersih untuk grid 4 kamera. |
| **Jumlah Item Menu Smart Gate** | Hanya **6–7 item tingkat atas** (`Dashboard`, `Foto Manual`, `Kamera`, `Kendaraan`, `Jadwal / Izin`, `Log Kendaraan`, `Sistem ▾`) — terlalu sedikit untuk membenarkan sidebar permanen. | **6–7 item muat sempurna dalam 1 baris horizontal** tanpa wrapping pada `1024px–1920px`. |
| **Responsivitas Mobile (`360–860px`)** | Butuh off-canvas drawer + overlay JS tambahan. | Tombol `#nav-toggle` (`40×40px`) melipat `<nav>` & `.userbar` ke panel dropdown rapi; tinggi sticky header di mobile turun dari **`160px` → `52px`**! |
| **Risiko Regresi Test (`test_pipeline.py`)** | Berisiko merusak selector `<details class="nav-dropdown">` bila dipindah ke accordion vertikal. | **0 risiko regresi** — mempertahankan `<nav aria-label="Navigasi Utama">` dan `<details class="nav-dropdown">` persis sesuai kontrak `UX-01`. |

**Keputusan Final:** Gunakan **Opsi B — Refined Slim Sticky Topbar (`52px`) dengan Mobile Hamburger Collapse (`≤ 860px`)**.

#### Spesifikasi Detail Shell Baru (`base.html`)
1. **Struktur `.topbar` (`background: var(--bg-elevated); border-bottom: 1px solid var(--border-subtle); min-height: 52px; padding: 0 16px; z-index: var(--z-topbar);`):**
   - **Kiri (`.brand`):** Indikator live dot (`.dot` tanpa neon glow berlebihan: `width: 8px; height: 8px; background: var(--status-ok); box-shadow: 0 0 0 3px var(--status-ok-bg);`), teks **`Smart Gate`** (`font-weight: 700; color: var(--text-primary)`), dan sub-label ringkas `.brand-sub` (`Sistem Log Kendaraan Terpadu`, disembunyikan otomatis pada `@media (max-width: 1180px)` agar menu tidak pernah terlipat menjadi 2 baris di layar `1024px`–`1180px`).
   - **Tombol Mobile Menu (`#nav-toggle`, hanya tampil di `≤ 860px`):** `<button type="button" id="nav-toggle" class="btn-icon nav-toggle" aria-expanded="false" aria-controls="topbar-collapse" aria-label="Buka menu navigasi">☰</button>`.
   - **Tengah + Kanan (`#topbar-collapse.topbar-collapse`):** Membungkus `<nav aria-label="Navigasi Utama">` dan `.userbar`.
     - Link `<nav> a`: `display: inline-flex; align-items: center; height: 52px; padding: 0 10px; font-size: 13.5px; font-weight: 500; color: var(--text-muted); border-bottom: 2px solid transparent;`
     - Aktif `a[aria-current="page"]`: `color: var(--text-primary); font-weight: 600; border-bottom-color: var(--accent-primary); background: rgba(129, 140, 248, 0.06);`
     - **WAJIB PERTAHANKAN:** `<details class="nav-dropdown">` (atribut `class="nav-dropdown"` **harus persis** tanpa tambahan kelas lain karena diuji literal oleh `tests/test_pipeline.py:1632` `'class="nav-dropdown"' in adm_dash`!).
2. **Role Hierarchy Badges & Userbar (`.userbar`):**
   - Tampilkan chip identitas operator terstruktur + badge peran kontras tinggi berbingkai tegas + tombol **`Keluar`** bergaya **`.btn-ghost .btn-sm`** (bukan biru primer menyala!):
     - `.badge.role-admin`: `background: rgba(244, 63, 94, 0.18); color: #fda4af; border: 1px solid rgba(251, 113, 133, 0.40);` (`ADMIN` — otoritas tertinggi, rose tegas).
     - `.badge.role-satpam`: `background: var(--status-ok-bg); color: var(--status-ok-text); border: 1px solid var(--status-ok-border);` (`SATPAM` — operasional gerbang aktif, emerald).
     - `.badge.role-hrga`: `background: var(--status-info-bg); color: var(--status-info-text); border: 1px solid var(--status-info-border);` (`HRGA` — izin & jadwal kunjungan, sky).
     - `.badge.role-beacukai`: `background: var(--status-warn-bg); color: var(--status-warn-text); border: 1px solid var(--status-warn-border);` (`BEA CUKAI` — pengawasan pabean, amber).
3. **Slim System Status Footer (`footer.app-footer`):**
   - Baris ringkas 1 baris (`padding: 12px 16px 24px; font-size: 12px; color: var(--text-muted);`) menampilkan status sistem: `Smart Gate System · WIB (GMT+7) · SQLite WAL + ONNX Runtime · OCR: <code>{{ backend if backend is defined else 'n/a' }}</code>`.

---

### 2.4 Sistem Tombol Seragam (Button Taxonomy)

#### Perbaikan Akar Masalah `button` Global
Hapus warna biru primer otomatis dari bare `button`! Namun agar `<button type="submit">` lama yang belum diberi kelas varian tetap tampak rapi, definisikan base button netral-sekunder dan terapkan kelas eksplisit di seluruh template:

| Kelas Varian | Warna Visual (`bg` / `text` / `border`) | Penggunaan Resmi di Smart Gate System |
| :--- | :--- | :--- |
| **`.btn-primary`** | `bg: #818cf8` (`--accent-primary`), `color: #0b1120`, `font-weight: 600` | **1 CTA utama per panel/modal:** `Masuk` (`/login`), `+ Tambah Kendaraan`, `+ Tambah Jadwal / Izin`, `Simpan` (di footer modal), `Proses Foto` (`/upload`), `Terapkan Filter` / `Cari`, `Aktifkan` model (`/training`). |
| **`.btn-secondary`** (juga default `.btn`) | `bg: #1e293b` / `#263349`, `color: #f1f5f9`, `border: 1px solid #475569` | Aksi sekunder setara: `Ubah` di baris tabel, `Detail`, `Reset`, `Refresh`, `Cetak Laporan`, `Muat Daftar Webcam`, `Uji Koneksi`, `Batal` di footer modal. |
| **`.btn-success`** (alias `.ok`) | `bg: #10b981`, `color: #052e16`, `font-weight: 600` | Aksi fisik pembukaan/penyimpanan gerbang & ekspor resmi: `Konfirmasi Buka Gerbang`, `Scan & Simpan Log`, `Simpan & Hot-Reload`, `Export CSV`. |
| **`.btn-warning`** (alias `.warn`) | `bg: #f59e0b`, `color: #1c1002`, `font-weight: 600` | Tindakan override berisiko yang butuh audit: `Buka Manual (Bypass)` di modal gerbang, quick-action log, dan `/logs/<id>`. |
| **`.btn-danger`** (alias `.bad`) | `bg: rgba(239, 68, 68, 0.16)`, `color: #fca5a5`, `border: 1px solid rgba(248, 113, 113, 0.45)` (hover solid `#ef4444` teks `#fff`) | **Aksi destruktif / penolakan:** `Hapus` kendaraan (`/vehicles`), `Batalkan` booking (`/bookings`), `Tolak Akses (Reject)` gerbang/log, `#confirm-ok` pada konfirmasi hapus. *(Outline merah gelap saat diam mencegah salah klik, berubah merah solid saat hover/konfirmasi!)* |
| **`.btn-ghost`** | `bg: transparent`, `color: #cbd5e1`, `border: 1px solid transparent` (hover `bg: var(--bg-hover)`, `border-color: var(--border-subtle)`) | Navigasi tersier & aksi berfrekuensi rendah/berbahaya bila mencolok: **`Keluar` (Logout)** di topbar, `← Kembali ke Log`, `Abaikan / Tutup`, preset tanggal cepat (`Hari Ini`, `7 Hari`). |
| **`.btn-icon`** | Kotak `40×40px`, `padding: 0`, `display: inline-grid; place-items: center;` | Tombol tutup modal (`×`), hamburger `#nav-toggle`, toggle Lihat/Sembunyikan password di `/login`, toggle zoom Lightbox. |
| **Toggle Button (`[aria-pressed]`)** | Saat `aria-pressed="false"`: `.btn-secondary` redup; saat `aria-pressed="true"`: `bg: var(--accent-primary-soft); color: #c7d2fe; border-color: var(--accent-primary);` | Toggle toolbar & slot `/camera` (`Plat: Aktif`, `Deteksi Objek`, `Objek + Plat` vs `Plat + OCR Saja`) agar operator langsung membedakan fitur ON vs OFF dalam sekali lirik! |

#### Skala Ukuran & State Interaktif
- **Ukuran:**
  - `.btn-sm` (dan alias `.small`): `min-height: 36px; padding: 5px 10px; font-size: 12.5px;` (khusus di dalam baris tabel padat & toolbar sekunder; tetap memiliki area klik nyaman dengan `gap: 6px`).
  - `.btn-md` (default): `min-height: 42px; padding: 8px 16px; font-size: 13.5px;` (standar ergonomi sentuh/klik operator `40–44px`).
  - `.btn-lg`: `min-height: 48px; padding: 10px 20px; font-size: 15px;` (CTA utama modal pembukaan gerbang `#gm-confirm-reg` & tombol `Masuk` login).
- **State Wajib:**
  - `:hover`: transisi `120ms ease` pada `background-color` & `border-color` (jangan hanya `filter: brightness(1.1)` yang membuat teks pudar).
  - `:focus-visible`: `outline: 2px solid var(--border-focus); outline-offset: 2px;` (wajib untuk navigasi keyboard operator).
  - `:disabled`, `[aria-disabled="true"]`: `opacity: 0.45; cursor: not-allowed; pointer-events: none;`.
  - `.is-loading`: mengunci klik ganda, menampilkan spinner CSS murni `14×14px` (`border: 2px solid currentColor; border-right-color: transparent; border-radius: 50%; animation: sgs-spin .65s linear infinite;`) di sebelah kiri teks tombol.
- **Aturan Penempatan Aksi:**
  - **Header Card (`.card-head`):** Judul + counter di kiri; tombol aksi sekunder (`Cetak`, `Export CSV`) diikuti CTA primer (`+ Tambah ...`) paling kanan.
  - **Footer Modal (`.sgs-modal-footer`):** Rata kanan (`justify-content: flex-end`); tombol `Batal`/`Tutup` (`.btn-secondary` / `.btn-ghost`) di kiri, tombol primer/konfirmasi di paling kanan.

---

### 2.5 Sistem Tabel Data Modern (Unified Data Table)

1. **Container & Sticky Header:**
   - `.table-scroll`: `overflow-x: auto; border: 1px solid var(--border-subtle); border-radius: var(--radius-md); background: var(--bg-surface);`
   - `.table-scroll--bounded` (untuk `/training` 70 epoch & `inside-scroll`): `max-height: 380px; overflow-y: auto;`
   - `table.data thead th`: `position: sticky; top: 0; z-index: var(--z-sticky-cell); background: var(--bg-elevated); color: var(--text-muted); font-size: 11.5px; font-weight: 600; text-transform: uppercase; letter-spacing: 0.05em; padding: 10px 12px; border-bottom: 1px solid var(--border-strong); white-space: nowrap;`
2. **Baris, Zebra/Hover, & Perataan Kolom:**
   - `table.data tbody td`: `padding: 10px 12px; border-bottom: 1px solid var(--border-subtle); vertical-align: middle; font-variant-numeric: tabular-nums;`
   - `table.data tbody tr:hover td`: `background-color: rgba(38, 51, 73, 0.55);` (kecuali sel waktu khusus yang sudah memiliki aksen status, gunakan `filter: brightness(1.08)`).
   - `.col-num` / `.text-right`: rata kanan untuk angka metrik & skor; `.col-actions`: `text-align: right; white-space: nowrap;` dengan grup tombol `.row-actions { display: inline-flex; gap: 6px; align-items: center; justify-content: flex-end; }` sehingga tombol `Ubah` dan `Hapus` **selalu berjejer horizontal rapi, tidak pernah bertumpuk vertikal atau terpotong**!
   - `table.kv td:last-child`: pada kartu ringkasan angka (`#stats-table` di `/`), ratakan nilai angka ke kanan (`text-align: right; font-variant-numeric: tabular-nums;`) agar tidak menggantung di tengah kartu.
3. **Status Pill Seragam (`.badge`):**
   - `display: inline-flex; align-items: center; gap: 4px; padding: 2px 9px; border-radius: 999px; font-size: 11.5px; font-weight: 600; letter-spacing: 0.03em; white-space: nowrap;` (**WAJIB `white-space: nowrap`** agar pill `"Buka Pintu Otomatis"` tidak pernah terlipat menjadi 3 baris vertikal di layar mobile!).
   - Bedakan warna badge arah vs kesehatan kamera (perbaikan temuan screenshot `/camera` & `/`):
     - `.badge.dir-IN`: `background: rgba(16, 185, 129, 0.15); color: #34d399; border: 1px solid rgba(52, 211, 153, 0.35);` (Selaras dengan tombol aktif `dir-btn[data-dir="IN"]` hijau masuk!).
     - `.badge.dir-OUT`: `background: rgba(245, 158, 11, 0.16); color: #fbbf24; border: 1px solid rgba(251, 191, 36, 0.35);` (Amber keluar).
     - `.badge.cam-ONLINE`: `background: var(--status-ok-bg); color: var(--status-ok-text); border: 1px solid var(--status-ok-border);`
     - `.badge.cam-READY`: `background: var(--status-info-bg); color: var(--status-info-text); border: 1px solid var(--status-info-border);` (Sky biru info — kini kontras jelas dari `dir-IN` hijau!).
     - `.badge.cam-DEGRADED`: `background: var(--status-warn-bg); color: var(--status-warn-text);`
     - `.badge.cam-OFFLINE`: `background: var(--status-danger-bg); color: var(--status-danger-text);`
     - `.badge.cam-DISABLED`: `background: rgba(148, 163, 184, 0.14); color: var(--text-muted);`
4. **Filter Bar Proporsional (`.filter-bar`):**
   - Ganti `repeat(auto-fit, minmax(170px, 1fr))` yang menyamakan lebar kolom pencarian dengan dropdown kecil menjadi grid proporsional:
     - `.filter-bar--logs`: baris 1 memiliki `.filter-search { grid-column: span 2; }` (lebar 2× untuk input `Cari Plat / Nama / Vendor / No. BC`), diikuti `Arah`, `Kategori`, `Status`, `Dokumen BC`; baris 2 memuat `Dari Tanggal`, `Sampai Tanggal`, `Baris / Halaman`, grup preset tanggal cepat, serta tombol `Terapkan Filter` (`.btn-primary`) + `Reset` (`.btn-secondary`) dalam 1 baris sejajar!
     - Pada mobile `≤ 640px`, bungkus filter sekunder di `/logs` dengan `<details class="mobile-filter-drawer" open>` (atau di-collapse via CSS/JS di `< 640px` saat filter tidak aktif) sehingga tabel log langsung terlihat tanpa scroll `1.600px`.
5. **Empty State Terstruktur (`.empty-state`) & Pagination Modern (`.pagination-bar`):**
   - `.empty-state`: `padding: 28px 16px; text-align: center; color: var(--text-muted);` dengan judul singkat + sub-instruksi tindakan.
   - `.pagination-bar`: halaman aktif memakai `.page-current` (`display: inline-flex; align-items: center; justify-content: center; min-width: 36px; height: 36px; border-radius: var(--radius-sm); background: var(--accent-primary); color: var(--text-on-accent); font-weight: 700;`) menggantikan `<span class="badge GREEN">1</span>` kecil di pojok kanan bawah.

---

### 2.6 Sistem Form, Card, KPI Stat Tile, & Toast Notification

1. **Input & Select (`min-height: 40px`):**
   - `background: var(--bg-inset); color: var(--text-primary); border: 1px solid var(--border-strong); border-radius: var(--radius-sm); padding: 8px 11px; min-height: 40px;`
   - `:focus`: `outline: none; border-color: var(--border-focus); box-shadow: 0 0 0 3px rgba(129, 140, 248, 0.20);`
   - `.form-grid-2`: `display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px 16px;` (menjadi `1fr` di `@media (max-width: 640px)`). Digunakan di dalam Modal Kendaraan, Modal Booking, dan Kartu Pengaturan Kamera agar form tidak memanjang ke bawah.
   - `.field-full`: `grid-column: 1 / -1;` untuk field lebar penuh seperti `Tujuan / PIC` atau `RTSP URL`.
2. **Custom File Dropzone (`.file-dropzone` untuk `/upload` & `/logs/<id>`):**
   - Menggantikan `<input type="file">` mentah yang memunculkan tombol putih terang OS. Bungkus `<input type="file" class="file-input-native">` di dalam `<label class="file-dropzone">` berbingkai garis putus-putus (`border: 1.5px dashed var(--border-strong); background: var(--bg-inset); border-radius: var(--radius-md); padding: 18px; text-align: center; cursor: pointer;`) dengan highlight `is-dragover` dan daftar preview nama/thumbnail berkas terpilih.
3. **KPI Stat Tile (`.kpi-card` & `.summary-chip`):**
   - Tambahkan aksen indikator kiri tipis `border-left: 3px solid var(--border-strong)` (`.kpi-card--warn` amber, `.kpi-card--info` sky, `.kpi-card--ok` emerald), `kpi-value` memakai `font-size: 28px; font-weight: 700; font-variant-numeric: tabular-nums;`.
   - **PERINGATAN GUARDRAIL TEST (`tests/test_pipeline.py:1462`):** Pada `dashboard.html:10`, elemen `<strong class="kpi-value warn">{{ ... }}</strong>` **DILARANG** diubah tag atau atribut `class`-nya (test memeriksa literal substring `'<strong class="kpi-value warn">1</strong>'`)! Styling warna cukup diarahkan lewat selector `.kpi-value.warn { color: var(--status-warn-text); }`.
4. **Toast Notification (`#toast-container` / `.toast`):**
   - Pertahankan `#toast-container` di kanan-bawah (`z-index: var(--z-toast)`), tingkatkan `.toast` dengan layout flex (`display: flex; align-items: flex-start; justify-content: space-between; gap: 10px; background: var(--bg-elevated); border: 1px solid var(--border-strong); border-left-width: 4px;`) + tombol tutup `×` kecil agar operator bisa menutup pesan error panjang secara manual sebelum 4 detik.

---

## 3. Peta Konversi ke Modal / Drawer (Modalization Plan)

### 3.1 Arsitektur Unified Modal Engine (`app/static/js/core.js`)

Bangun **1 mesin modal terpusat** `window.SGS.modal` di `app/static/js/core.js` menggunakan elemen standar `<dialog class="sgs-modal">` (didukung penuh oleh Chromium/Edge/Firefox/Safari modern tanpa library eksternal, otomatis memiliki top-layer backdrop, focus-trap native browser, `aria-modal="true"`, dan penutupan tombol `Esc`).

```mermaid
flowchart LR
  Trigger["Trigger Klik\n[data-modal-open] / .js-edit-* / .js-log-quick / [data-confirm] / img.thumb"] --> Engine["window.SGS.modal\n(app/static/js/core.js)"]
  AutoOpen["Server Render\n?edit=ID atau HTTP 400 error\n(data-auto-open='1')"] --> Engine
  Engine --> Open["dialog.showModal()\nSimpan lastFocusedEl\nAuto-focus field pertama\nLock body scroll"]
  Open --> Close["Tutup via:\n1. Tombol [data-modal-close]\n2. Tombol Esc (event cancel)\n3. Klik area ::backdrop\n4. Submit sukses"]
  Close --> Restore["dialog.close()\nKembalikan fokus ke lastFocusedEl\nUnlock body scroll"]
```

#### Kontrak Teknis `window.SGS.modal` di `core.js`
1. **Struktur HTML Standar Semua Modal:**
   ```html
   <dialog id="contoh-modal" class="sgs-modal sgs-modal--md" aria-labelledby="contoh-modal-title">
     <div class="sgs-modal-header">
       <h2 id="contoh-modal-title" class="sgs-modal-title">Judul Modal</h2>
       <button type="button" class="btn-icon btn-ghost" data-modal-close aria-label="Tutup dialog">✕</button>
     </div>
     <div class="sgs-modal-body">
       <!-- Isi form atau pratinjau -->
     </div>
     <div class="sgs-modal-footer">
       <button type="button" class="btn btn-secondary" data-modal-close>Batal</button>
       <button type="submit" form="id-form" class="btn btn-primary">Simpan</button>
     </div>
   </dialog>
   ```
   - Ukuran standar: `.sgs-modal--sm` (`max-width: 440px`, confirm), `.sgs-modal--md` (`max-width: 560px`, kendaraan & gerbang), `.sgs-modal--lg` (`max-width: 680px`, booking & quick-action log), `.sgs-modal--xl` (`max-width: min(94vw, 1080px)`, lightbox).
2. **API Publik `window.SGS` (Backward-Compatible + Ekstensi):**
   - `SGS.openModal(dialogOrId, { focusSelector } = {})`: menyimpan `document.activeElement`, menambahkan `document.body.classList.add('has-modal-open')`, memanggil `dialog.showModal()`, dan memfokuskan `focusSelector` atau `[data-autofocus], input:not([type=hidden]):not([readonly]), button.btn-primary`.
   - `SGS.closeModal(dialogOrId)`: memanggil `dialog.close()`, melepas `has-modal-open` bila tidak ada `<dialog open>` lain, dan mengembalikan fokus ke pemicu awal.
   - **Event Delegation Global di `core.js`:**
     - Klik `[data-modal-open="<id>"]` → membuka `#<id>`.
     - Klik `[data-modal-close]` di dalam `<dialog>` → menutup `<dialog>` terdekat.
     - Klik backdrop (`dialog.addEventListener('click', (ev) => { if (ev.target === dialog) SGS.closeModal(dialog); })`) — aktif pada semua `.sgs-modal` & `.sgs-lightbox` kecuali bila dialog memiliki `data-backdrop-static="1"`.
     - Auto-open dari server: saat `DOMContentLoaded`, setiap `<dialog data-auto-open="1">` otomatis dibuka melalui `SGS.openModal(dialog)` (menjamin progressive enhancement untuk `?edit=<id>` dan validasi error HTTP `400`!).

---

### 3.2 Spesifikasi Detail 6 Modal Utama

#### Modal 1 — `/vehicles`: Full-Width Table + Modal Tambah/Ubah Kendaraan (`#vehicle-modal`)
- **Perubahan Layout Halaman:** Hapus `<section class="grid">` 2 kolom di `vehicles.html:6`. Jadikan kartu `Daftar Kendaraan ({{ rows|length }})` **100% Full-Width** sehingga seluruh 8 kolom (`#`, `Plat`, `[Stiker]`, `Pemilik`, `Jenis`, `Booking`, `Berlaku s.d.`, `Status`, `Aksi`) tampil lega dalam 1 baris tanpa patah kata!
- **Trigger:**
  1. Tombol CTA di `.card-head` kanan: `<button type="button" id="btn-add-vehicle" class="btn btn-primary" data-modal-open="vehicle-modal">+ Tambah Kendaraan</button>` (hanya dirender bila `{% if can_edit %}`).
  2. Tombol **`Ubah`** pada tiap baris tabel (`{% if can_edit %}`):
     ```html
     <a class="btn btn-secondary btn-sm js-edit-vehicle"
        href="{{ url_for('vehicles.vehicles_page', edit=row.id) }}"
        data-id="{{ row.id }}"
        data-plate="{{ row.plate_number }}"
        data-sticker="{{ row.sticker_code or '' }}"
        data-owner-name="{{ row.owner_name }}"
        data-owner-type="{{ row.owner_type }}"
        data-vehicle-type="{{ row.vehicle_type }}"
        data-valid-until="{{ row.valid_until or '' }}"
        data-requires-booking="{{ '1' if row.requires_booking else '0' }}"
        data-is-active="{{ '1' if row.is_active else '0' }}">Ubah</a>
     ```
- **Isi Form & Kontrak Field (`#vehicle-form` di dalam `<dialog id="vehicle-modal" class="sgs-modal sgs-modal--md"{% if edit or error %} data-auto-open="1"{% endif %}>`):**
  - Hanya dirender bila `{% if can_edit %}` (`admin`).
  - `method="post" action="{{ url_for('vehicles.vehicles_save') }}"` + `{{ csrf_input(csrf_token) }}`.
  - Input tersembunyi ID: `<input type="hidden" name="id" id="vf-id" value="{{ edit.id if edit and edit.id else '' }}">` *(catatan backend `app/routes/vehicles.py:205`: `request.form.get("id", type=int)` mengembalikan `None` bila string kosong `""`, sehingga `100%` kompatibel untuk mode Tambah maupun Ubah tanpa mengubah 1 baris pun di Python!)*.
  - Susun dalam `.form-grid-2`:
    - `name="plate_number"` (`id="vf-plate"`, `required maxlength="16"`, placeholder `"B 1234 XYZ"`)
    - `{% if show_sticker_ui %}` → `<input name="sticker_code" maxlength="64" id="vf-sticker" ...>` (**WAJIB** urutan atribut `name="sticker_code" maxlength="64"` untuk lulus `tests/test_pipeline.py:1659`!)
    - `name="owner_name"` (`id="vf-owner-name"`, `required`, `.field-full`)
    - `name="owner_type"` (`id="vf-owner-type"`, opsi `owner_types`)
    - `name="vehicle_type"` (`id="vf-vehicle-type"`, opsi `vehicle_types`)
    - `name="valid_until"` (`id="vf-valid-until"`, `type="date"`)
    - Grup checkbox: `name="requires_booking"` (`id="vf-requires-booking"`) & `name="is_active"` (`id="vf-is-active"`).
- **Perilaku JS (`app/static/js/vehicles.js` baru, dimuat di `vehicles.html`):**
  - Klik `#btn-add-vehicle`: reset `#vehicle-form`, kosongkan `#vf-id`, set `#vf-is-active.checked = true`, sembunyikan alert error lama, ubah judul `#vehicle-modal-title` menjadi `"Tambah Kendaraan"`, buka modal.
  - Klik `.js-edit-vehicle`: `ev.preventDefault()`, isi seluruh `#vf-*` dari `dataset`, ubah judul menjadi `"Ubah Data Kendaraan"`, buka modal dalam `0ms` tanpa reload halaman.
- **Fallback Non-JS / URL Langsung (`GET /vehicles?edit=<id>`) & Validasi Server (`400`):** Server tetap mengisi nilai Jinja2 `edit.*` dan `error`, atribut `data-auto-open="1"` otomatis membuka modal saat halaman termuat.

---

#### Modal 2 — `/bookings`: Full-Width Table + Modal Tambah/Ubah Jadwal & Izin (`#booking-modal`)
- **Perubahan Layout Halaman:** Hapus `<section class="{% if can_edit %}grid{% endif %}">` di `bookings.html:6`. Jadikan kartu `Daftar Jadwal & Izin ({{ rows|length }})` **100% Full-Width** untuk semua peran (`admin`, `hrga`, `satpam`)! Ini menghentikan pemotongan 9 kolom yang sebelumnya menghancurkan tampilan di `1366×768`.
- **RBAC Ketat (`satpam` Read-Only Guardrail):**
  - Seluruh tombol `#btn-add-booking` **DAN** seluruh blok `<dialog id="booking-modal">...</dialog>` **WAJIB** berada di dalam `{% if can_edit %}...{% endif %}`!
  - Alasan mutlak: `tests/test_pipeline.py:3137` melakukan assertion `"/bookings/save" not in sat_bk_html`. Dengan membungkus modal di dalam `{% if can_edit %}`, HTML milik `satpam` dijamin bersih 100% dari form `/bookings/save`!
- **Trigger (`{% if can_edit %}`):**
  1. Tombol header kanan: `<button type="button" id="btn-add-booking" class="btn btn-primary" data-modal-open="booking-modal">+ Tambah Jadwal / Izin</button>`.
  2. Tombol baris **`Ubah`**: `<a class="btn btn-secondary btn-sm js-edit-booking" href="{{ url_for('vehicles.bookings_page', edit=row.id, status=status_filter or None, q=q or None) }}" data-id="{{ row.id }}" data-plate="{{ row.plate_number }}" data-category="{{ row.visit_category }}" data-driver="{{ row.driver_or_guest_name or '' }}" data-vendor="{{ row.company_or_vendor or '' }}" data-purpose="{{ row.visit_purpose_or_host or '' }}" data-bc-type="{{ row.bc_doc_type or 'NONE' }}" data-bc-number="{{ row.bc_doc_number or '' }}" data-valid-from="{{ (row.valid_from or '')[:16]|replace(' ', 'T') }}" data-valid-until="{{ (row.valid_until or '')[:16]|replace(' ', 'T') }}">Ubah</a>`.
- **Isi Form & Kontrak Field (`#booking-form` di dalam `<dialog id="booking-modal" class="sgs-modal sgs-modal--lg"{% if form_data.get('id') or error %} data-auto-open="1"{% endif %}>`):**
  - Judul `#booking-modal-title`: `{{ 'Ubah Jadwal / Izin Kendaraan' if form_data.get('id') else 'Tambah Jadwal / Izin Kendaraan (HRGA)' }}` (**WAJIB** teks persis `"Ubah Jadwal / Izin Kendaraan"` saat `edit` aktif demi lulus `tests/test_pipeline.py:1873`!).
  - Input hidden ID: `<input type="hidden" name="id" id="bf-id" value="{{ form_data.get('id', '') }}">` (**WAJIB** memuat `'name="id"'` saat `edit` aktif demi lulus `tests/test_pipeline.py:1873`!).
  - Susun dalam `.form-grid-2` agar seluruh 9 field muat dalam 1 layar `1366×768` tanpa scroll di dalam modal:
    - Baris 1: `plate_number` (`#bf-plate`, required, maxlength=16) | `visit_category` (`#booking-category`)
    - Baris 2: `driver_or_guest_name` (`#bf-driver`) | `company_or_vendor` (`#bf-vendor`)
    - Baris 3 (`.field-full`): `visit_purpose_or_host` (`#bf-purpose`)
    - Baris 4: `bc_doc_type` (`#bf-bc-type`) | `bc_doc_number` (`#bf-bc-number`)
    - Baris 5: `valid_from` (`#bf-valid-from`, `datetime-local`, required) | `valid_until` (`#bf-valid-until`, `datetime-local`, required).
- **Perilaku JS (`app/static/js/bookings.js` baru):**
  - Klik `#btn-add-booking`: reset `#booking-form`, kosongkan `#bf-id`, pre-fill `valid_from` ke jam sekarang WIB dan `valid_until` ke `+8 jam` untuk menghemat waktu ketik HRGA, set judul `"Tambah Jadwal / Izin Kendaraan (HRGA)"`, buka modal.
  - Klik `.js-edit-booking`: `ev.preventDefault()`, isi semua `#bf-*` dari `dataset`, set judul `"Ubah Jadwal / Izin Kendaraan"`, buka modal seketika.

---

#### Modal 3 — `/logs` & `/dashboard`: Modal Quick-Action / Preview Log (`#log-quick-modal`)
- **Tujuan Ergonomi:** Memungkinkan satpam/admin melihat foto bukti ukuran besar, alasan gagal OCR/tidak terdaftar, pasangan waktu `IN↔OUT`, dan langsung mengeksekusi **Bypass** atau **Tolak Akses** dari tabel Dashboard (`/`) maupun tabel Log (`/logs`) dalam **1 klik tanpa pindah halaman**, sekaligus memberi pratinjau cepat *read-only* bagi HRGA & Bea Cukai, sambil tetap mempertahankan halaman penuh `/logs/<id>`.
- **Zero Backend Modification Architecture:**
  - Tidak perlu menambah endpoint baru di backend! Gunakan dataset atribut HTML5 `data-*` pada tombol pemicu `.js-log-quick` untuk membuka pratinjau dalam **`0ms` (instan & kompatibel penuh dengan DOM polling `replaceChildren` di `dashboard.js:40`)**, lalu kirim keputusan Bypass/Reject ke endpoint resmi yang sudah ada: `POST /api/logs/<int:log_id>/action` (`app/routes/logs.py:357`).
- **Trigger di `dashboard.html` & `logs.html`:**
  - Pada kartu `Menunggu Tindakan Satpam` (`dashboard.html:92-102`): tambahkan tombol `<button type="button" class="btn btn-warning btn-sm js-log-quick" data-log-id="{{ log.id }}" ...>Tangani Cepat</button>` di sebelah `<a class="btn btn-secondary btn-sm" href="{{ url_for('logs.log_detail', log_id=log.id) }}">Detail</a>`.
  - Pada tabel `Log Terbaru` (`dashboard.html:151`) & kedua tabel di `logs.html` (`inside_vehicles` & `log_entries`): tombol `<button type="button" class="btn btn-ghost btn-sm js-log-quick" ...>Ringkas</button>` berdampingan dengan `<a class="btn btn-secondary btn-sm" href="/logs/{{ entry.id }}">Detail</a>` (dan bila `entry.is_paired` memiliki `entry.paired_id`, tampilkan juga tautan langsung ke log pasangan di dalam modal maupun menu aksi!).
- **Struktur Konten `<dialog id="log-quick-modal" class="sgs-modal sgs-modal--lg">`:**
  - **Header:** `<code id="qm-plate" class="plate-chip">—</code>`, badge keputusan `#qm-decision-badge`, badge arah `#qm-dir-badge`, dan teks `#qm-id-meta` (`Log #12 · 14-12-2026 13:21 WIB`).
  - **Body (2 kolom pada `> 640px`):**
    - **Kiri:** Gambar `#qm-snapshot` (`class="snapshot"`, klik gambar langsung membuka `#lightbox-dialog` di atasnya!) atau placeholder `"Tidak ada foto bukti"`; di bawahnya `Skor Fusi` & `Alasan Keputusan`.
    - **Kanan:** Ringkasan `Pengemudi`, `Vendor/Instansi`, `Kategori`, `Tujuan`, `Dokumen BC & Segel`, serta status pasangan (`IN #2 ↔ OUT #3 · Durasi 1 menit`).
    - **Panel Tindakan Cepat (`#qm-guard-box`, hanya tampil bila `data-can-act="1"` DAN keputusan masih pending `NO_MATCH` / `OCR_FAILED` / `LOW_CONFIDENCE`):**
      - Input `#qm-driver` (opsional), `#qm-vendor` (opsional), dan `#qm-note` (`Catatan Audit — wajib untuk Bypass`).
      - Tombol `.btn-danger` **`Tolak Akses`** (`action: "reject"`) & `.btn-warning` **`Bypass — Buka Manual`** (`action: "bypass"`). Setelah `POST /api/logs/<id>/action` sukses (`200`), tampilkan `showToast(data.message, 'ok')`, tutup modal, dan panggil refresh parsial (di `/`) atau `window.location.reload()` (di `/logs`).
  - **Footer:** Tombol `Tutup` (`[data-modal-close]`), tautan `#qm-pair-link` (`Lihat Log Pasangan #...`, muncul bila berpasangan), dan tautan `#qm-detail-link` (`.btn .btn-secondary` **`Buka Halaman Detail Lengkap →`** menuju `/logs/<id>`).

---

#### Modal 4 — Universal Confirm Modal (`#confirm-dialog` / `[data-confirm]`)
- **Upgrade pada `base.html:67-73` & `core.js:26-53, 103-120`:**
  - Pertahankan seluruh ID wajib test: `#confirm-dialog`, `#confirm-dialog-msg`, `#confirm-cancel`, `#confirm-ok` (`tests/test_pipeline.py:1681`).
  - Tambahkan struktur header `#confirm-dialog-title` dan dukungan atribut opsional pada elemen pemicu:
    - `data-confirm="Pesan konfirmasi..."`
    - `data-confirm-title="Konfirmasi Hapus Kendaraan"` (default: `"Konfirmasi Tindakan"`)
    - `data-confirm-ok="Ya, Hapus"` (default: `"Lanjutkan"`)
    - `data-confirm-variant="danger|warning|primary"` (default `"danger"` → tombol `#confirm-ok` memakai `.btn-danger`; untuk ganti model YOLO di `/training` memakai `"primary"` → `.btn-primary`).
  - **Perluasan Cakupan:** Selain `button[data-confirm]` pada hapus kendaraan (`/vehicles`) dan batalkan jadwal (`/bookings`), dukung juga `form[data-confirm]` atau tombol submit `#model-form` di `/training` (`data-confirm="Aktifkan varian model deteksi YOLO terpilih untuk seluruh kamera produksi?" data-confirm-title="Ganti Model Deteksi Aktif" data-confirm-variant="primary" data-confirm-ok="Ya, Aktifkan Model"`).
  - **Ergonomi Fokus:** Saat `variant === 'danger'`, fokus awal jatuh ke `#confirm-cancel` agar menekan `Enter` tanpa sengaja tidak menghapus data!

---

#### Modal 5 — Image Lightbox Modal (`#lightbox-dialog`)
- **Upgrade pada `base.html:74-80` & `core.js:63-85`:**
  - Pertahankan seluruh ID wajib test: `#lightbox-dialog`, `#lightbox-caption`, `#lightbox-close`, `#lightbox-img` (`tests/test_pipeline.py:1682`).
  - **Perluas Event Delegation Selector (`core.js:78`):**
    - Dari `img.thumb, img.snapshot` diperluas menjadi:
      `img.thumb, img.snapshot, .stages figure img, .training-plot-img`
      sehingga seluruh gambar tahap pengolahan citra (`original`, `clahe`, `plate_crop`, dll. di `/logs/<id>`) dan seluruh grafik evaluasi (`results.png`, `confusion_matrix.png`, `confusion_matrix_normalized.png` di `/training`) otomatis dapat diperbesar!
  - **Fitur Baru Toggle Zoom `Fit` vs `1:1` (`#lightbox-zoom-toggle`):**
    - Tambahkan tombol `.btn .btn-secondary .btn-sm` `Perbesar 1:1` di `.sgs-lightbox-bar`. Saat aktif (`.is-zoomed`), container body lightbox mengaktifkan `overflow: auto` dan `max-height: none; max-width: none; width: auto;` pada `#lightbox-img` sehingga angka kecil pada sel `confusion_matrix.png` atau detail piksel plat nomor dapat di-scroll dan dibaca tajam!
  - **Reduksi Silau Plot Putih:** Bungkus `#lightbox-img` dalam `.sgs-lightbox-stage` (`background: #0b1120; padding: 8px; border-radius: var(--radius-md);`).

---

#### Modal 6 — `/camera`: Poles Modal Konfirmasi Pembukaan Gerbang ≥ 77% (`#gate-confirm-modal`)
- **Kontrak Anti-Regresi:** Pertahankan **seluruh 18 ID DOM** di `camera.html:117-172` & `camera.js:22-39` (`#gate-confirm-modal`, `#gm-badge`, `#gm-meta-line`, `#gm-title`, `#gm-details`, `#gm-booking-box`, `#gm-unreg-fields`, `#gm-driver-name`, `#gm-company`, `#gm-note`, `#gm-bc-panel`, `#gm-visit-category`, `#gm-bc-type`, `#gm-bc-number`, `#gm-seal-number`, `#gm-error`, `#gm-actions-reg`, `#gm-cancel-reg`, `#gm-confirm-reg`, `#gm-actions-unreg`, `#gm-cancel-unreg`, `#gm-reject-btn`, `#gm-bypass-btn`).
- **Peningkatan Visual & Ergonomi Operator:**
  1. **State Banner Berbeda Tegas (via class pada `#gate-confirm-modal`):**
     - `gate-modal--authorized` (kendaraan terdaftar / jadwal HRGA aktif): `border-top: 4px solid var(--status-ok);`
     - `gate-modal--unregistered` (kendaraan asing): `border-top: 4px solid var(--status-warn);`
  2. **Plaque Plat TNKB Kontras Tinggi:** Ubah `#gm-title.gate-modal-plate` menggunakan gaya `.plate-chip.plate-lg` (`30px` monospace putih tegas di atas latar `#0b1120` berbingkai ganda) di tengah-atas modal agar satpam dapat mencocokkan plat fisik di balik kaca pos dalam `< 0.5 detik`.
  3. **Layout Field Kendaraan Asing Ringkas:** Ubah `#gm-unreg-fields` memakai `.form-grid-2` untuk `Nama Pengemudi` (kiri) dan `Perusahaan / Ekspedisi` (kanan), diikuti `Catatan Keputusan Satpam` lebar penuh (`.field-full`) sehingga tinggi modal tidak melebihi `700px` pada layar `1366×768` walau panel Dokumen BC dibuka!
  4. **Keyboard Ergonomics & Hint Visual:**
     - Pada `#gm-confirm-reg` (`.btn-success .btn-lg`), tampilkan hint `<kbd class="kbd-hint">Enter ↵</kbd>`; pada tombol batal/abaikan tampilkan `<kbd class="kbd-hint">Esc</kbd>`.
     - Saat `!isAuthorized`, fokus otomatis diarahkan ke `#gm-note` (`camera.js:343`) agar satpam bisa langsung mengetik alasan bypass tanpa memindahkan tangan ke mouse; pastikan handler `keydown` `Enter` di `camera.js:417-422` hanya memicu `confirm_registered` bila `modalCtx?.isAuthorized && !modalSubmitting` (tetap aman seperti saat ini).
  5. **Alert Error Jelas:** Ubah `<p id="gm-error">` dari sekadar `.badge.RED` kecil menjadi blok `.form-alert.form-alert--danger` lebar penuh (`padding: 8px 12px; border-radius: var(--radius-sm);`) agar pesan `"Catatan wajib diisi untuk Buka Manual (Bypass)."` terlihat jelas tepat di atas tombol aksi.

---

## 4. Redesign Blueprint Per Halaman (Halaman demi Halaman)

### 4.1 Halaman Login (`app/templates/login.html`)

#### Struktur Layout Target & Breakpoint (`1366px` / `1024px` / `640px`)
```text
+--------------------------------------------------------------------------+
| [●] Smart Gate · Sistem Log Kendaraan Terpadu              WIB (GMT+7)   |
+--------------------------------------------------------------------------+
|                                                                          |
|                    +--------------------------------+                    |
|                    |  [Ikon Gerbang / Shield Badge] |                    |
|                    |  Login Operator Smart Gate     |                    |
|                    |  Pos Pengawasan & Log Terpadu  |                    |
|                    |  [Alert Error bila gagal]      |                    |
|                    |  Username                      |                    |
|                    |  [__________________________]  |                    |
|                    |  Password                      |                    |
|                    |  [_____________________] [👁]  |                    |
|                    |  [          Masuk           ]  |                    |
|                    +--------------------------------+                    |
|                                                                          |
+--------------------------------------------------------------------------+
```
- **Grid Breakpoint:**
  - `1366px` & `1024px`: `.login-shell` terpusat vertikal & horizontal (`min-height: calc(100vh - 56px); display: grid; place-items: center; padding: 24px;`), `.login-card` `width: 100%; max-width: 400px;`.
  - `≤ 640px`: `.login-card` `max-width: 100%; padding: 20px 16px;`.
- **Daftar Perbaikan Komponen:**
  1. Ganti `<h2>Login Operator</h2>` abu-abu kecil menjadi `.login-header` dengan `<h1 class="login-title">Login Operator</h1>` (`font-size: 20px; color: var(--text-primary); margin: 0 0 4px;`) + subjudul `.muted.small` `"Autentikasi Pos Gerbang & Pengawasan Terpadu"`.
  2. Ubah `<p class="bad">{{ error }}</p>` menjadi `<div class="form-alert form-alert--danger" role="alert">{{ error }}</div>`.
  3. Bungkus input password dalam `.password-field` (`position: relative; display: flex; gap: 6px;`) + tombol `<button type="button" id="toggle-password" class="btn-icon btn-secondary" aria-label="Tampilkan password" aria-pressed="false">👁</button>`.
  4. Tombol submit memakai `class="btn btn-primary btn-lg block"`.
- **Perubahan Minimal Jinja2 & JS:**
  - Muat `<script src="{{ url_for('static', filename='js/core.js', v=app_version) }}"></script>` di bawah `login.html` dan tambahkan handler 10 baris di `core.js` untuk `#toggle-password` (mengubah `input[name="password"]` antara `type="password"` dan `type="text"` tanpa inline `onclick`). Kontrak `POST /login` (`username`, `password`, `csrf`) tetap 100% utuh.

---

### 4.2 Halaman Dashboard (`app/templates/dashboard.html` & `js/dashboard.js`)

#### Struktur Layout Target & Breakpoint (`1366px` / `1024px` / `640px`)
```text
+-----------------------------------------------------------------------------------+
| Baris 1 (#kpi-strip): [KPI 1: Di Dalam Area] [KPI 2: Kargo BC Hari Ini] [KPI 3]   |
+-----------------------------------------------------------------------------------+
| Baris 2 (#cam-health-strip): [CCTV 1 IN] [CCTV 2 IN] [CCTV 3 OUT] [CCTV 4 OUT]    |
+---------------------------------------------------------+-------------------------+
| Kolom Kiri Utama (65% / ~860px):                        | Kolom Kanan (35%):      |
| [Card: Menunggu Tindakan Satpam (#pending-list)]        | [Card: Statistik        |
|   [LOW_CONF] [IN] [B1234XYZ] skor 0.81 [Cepat] [Detail] |  Keputusan (#stats-tbl)]|
| [Card: Log Terbaru (#log-table-body) — NAIK KE ATAS!]   |                         |
|   # | Waktu | Arah/Kat | Plat Chip | BC | Status | Aksi | [Accordion <details>:   |
|   3 | 13:22 | OUT/Tamu | [S1028ET] | .. | AUTO   | [⚡] |  Simulasi 4CH (Admin)]  |
+---------------------------------------------------------+-------------------------+
```
- **Grid Breakpoint:**
  - `≥ 1200px` (`1366px`): `.kpi-grid` 3 kolom (`2 kolom` untuk `beacukai`); `.cam-health-strip` 4 kolom padat (`padding: 10px 12px`); `.dash-workspace` memakai `grid-template-columns: minmax(0, 1.85fr) minmax(300px, 1fr); gap: 16px; align-items: start;`.
  - `768px–1199px` (`1024px`): `.cam-health-strip` 2×2; `.dash-workspace` `1fr` (Antrean + Log Terbaru tetap paling atas!).
  - `≤ 640px`: Semua grid `1fr`; `.pending-item` menjadi kartu bertumpuk rapi dengan grup tombol penuh di kanan/bawah.
- **Daftar Perbaikan Komponen:**
  1. **Re-prioritas Above-the-Fold (`1366×768`):** Naikkan **`Menunggu Tindakan Satpam`** dan **`Log Terbaru`** ke kolom utama kiri (`65%`) sehingga baris log terbaru langsung terlihat tanpa scroll!
  2. **De-emphasize Kartu Dev `Simulasi Multi-Kamera` (Khusus Admin):** Pindahkan ke kolom kanan di bawah `Statistik Keputusan` di dalam `<details class="sim-drawer">` dengan `<summary>Simulasi Multi-Kamera (4CH: IN &amp; OUT)</summary>` (**WAJIB** mempertahankan teks `"Simulasi Multi-Kamera"` untuk lulus `tests/test_pipeline.py:1619, 1632`, serta seluruh ID `#sim-direction`, `#sim-mode`, `#sim-plate`, `#plate-list`, `#sim-sticker` di dalam `{% if show_sticker_ui %}`, `#sim-hard`, `#sim-run`).
  3. **Kartu Kamera Health Padat & Sejajar:** Gunakan `white-space: nowrap; overflow: hidden; text-overflow: ellipsis;` (`title="{{ cam.name }}"`) pada judul kartu `.cam-health-card strong` agar seluruh 4 kartu memiliki tinggi seragam `~68px` (menghemat `~45px` vertikal).
  4. **Perataan Kanan `#stats-table`:** Nilai angka di kolom ke-2 rata kanan (`text-align: right; font-variant-numeric: tabular-nums;`).
  5. **Chip Plat & Quick-Action Modal:** Ganti `<code>{{ log.plate_text or '—' }}</code>` menjadi `<code class="plate-chip">{{ log.plate_text or '—' }}</code>`, dan tambahkan tombol `.js-log-quick` (`Tangani Cepat` / `Ringkas`) yang membuka `#log-quick-modal` (Modal 3).
- **Perubahan Minimal Jinja2 & JS:**
  - Sertakan markup `<dialog id="log-quick-modal">` (dapat dijadikan macro/include `partials/log_quick_modal.html` yang dipakai bersama oleh `dashboard.html` dan `logs.html`!).
  - Pastikan seluruh 5 selector polling di `dashboard.js:37` (`#kpi-strip`, `#cam-health-strip`, `#pending-list`, `#stats-table`, `#log-table-body`) tetap ada dengan ID yang sama persis, dan handler klik `.js-log-quick` menggunakan **event delegation pada `document`** sehingga tetap bekerja mulus setelah `replaceChildren(...)` polling!

---

### 4.3 Halaman Live Multi-Kamera 4CH (`app/templates/camera.html` & `js/camera.js`)

#### Struktur Layout Target & Breakpoint (`1366px` / `1024px` / `640px`)
```text
+-----------------------------------------------------------------------------------+
| Slim Control Strip (#cam-toolbar, ~88px):                                         |
| Baris 1: LIVE 4CH (3/4 aktif) · Status: [Siap.]   [▶ Aktifkan] [■ Matikan] [⚙ Set]|
| Baris 2: [x] Auto-scan [x] Auto-simpan [1.5s v]  | Toggle: [Plat:ON] [Objek:Slot] |
+-----------------------------------------+-----------------------------------------+
| [IN] [PLAT GERBANG] [READY] cam_in_gate | [IN] [KENDARAAN] [READY] cam_in_approach|
| CCTV 1 - Gerbang Masuk (Plat)           | CCTV 2 - Gerbang Masuk (Kendaraan)      |
| +-------------------------------------+ | +-------------------------------------+ |
| |        16:9 Compact Stage           | | |        16:9 Compact Stage           | |
| +-------------------------------------+ | +-------------------------------------+ |
| [Cam v] [▶] [■] [Plat+OCR] [Scan&Simpan]| [Cam v] [▶] [■] [Obj+Plat] [Scan&Simpan]|
+-----------------------------------------+-----------------------------------------+
| CCTV 3 - Gerbang Keluar (Plat)          | CCTV 4 (Slot Nonaktif / Placeholder)    |
+-----------------------------------------+-----------------------------------------+
| Drawer / Panel Hasil Scan Terbaru (#cam-result)                                   |
+-----------------------------------------------------------------------------------+
```
- **Grid Breakpoint:**
  - `≥ 1024px` (`1366px`): `.cam-grid-4ch` 2×2 (`gap: 12px`); setiap `.cam-stage` memakai `aspect-ratio: 16 / 9; max-height: 215px;` (`object-fit: contain` pada `<video>` & `<img>` — selaras 100% dengan `computeContainRect()` yang sudah ada di `camera.js:66-87`!) sehingga **keempat slot kamera IN + OUT terlihat dalam 1 layar `1366×768` dengan minimal/tanpa scroll**!
  - `≤ 900px`: `.cam-grid-4ch` `1fr` (1 kolom vertikal).
- **Daftar Perbaikan Komponen:**
  1. **Pemangkasan Tinggi `#cam-toolbar` (`~230px` → `~92px`):** Hapus paragraf penjelasan panjang 3 baris (`camera.html:33-36`, pindahkan ke atribut `title` atau `<details class="help-inline">Info Mode 4CH</details>`); gabungkan kontrol auto-scan, interval, status global `#cam-status`, dan tombol grup dalam 2 baris tipis.
  2. **Perbaikan Taksonomi Tombol Kamera (Akhiri "Lautan Biru"):**
     - `#cam-start-all` & `.slot-start`: `.btn-primary .btn-sm`
     - `#cam-stop-all` & `.slot-stop`: `.btn-secondary .btn-sm` (dan di `camera.js`, tambahkan `slot.stopBtn.disabled = !slot.stream` untuk slot webcam agar tombol `Matikan` otomatis nonaktif/redup saat kamera belum menyala!)
     - `#cam-plate-toggle`, `#cam-object-toggle`, `#cam-sticker-toggle`, `.slot-object-toggle`: `.btn-toggle .btn-sm` (visual ON indigo-soft berbingkai vs OFF slate gelap berdasarkan `aria-pressed="true|false"`).
     - `.slot-scan`: `.btn-success .btn-sm` (`Scan & Simpan Log`).
  3. **Penyejajaran Header Kartu Slot (`0px` Misalignment):**
     - Baris atas kartu `.cam-slot-head`: Judul `<h2>{{ cam.name }}</h2>` (`1-line ellipsis`) di kiri + `<code class="small">{{ cam.code }}</code>` di kanan.
     - Baris kedua `.badge-row` memiliki `min-height: 24px` tetap (`flex-wrap: nowrap; overflow-x: auto;`) sehingga tinggi header `CCTV 1` dan `CCTV 2` **identik hingga ke piksel**!
     - **GUARDRAIL TEST (`tests/test_pipeline.py:3506-3508`):** Pertahankan teks badge `{{ cam.role_badge }}` (`PLAT GERBANG` dan `KENDARAAN & PENGUAT`, tanpa `>APPROACH<`)!
  4. **Inline Compact Device Bar:** Pada slot `webcam`, gabungkan `<select class="slot-device">` (`flex: 1; min-width: 120px;`) sebaris dengan tombol aksi slot dalam `.slot-control-bar` (menghemat `~58px` vertikal per kartu kamera = `~116px` untuk 2 baris grid!).
  5. **Poles `#gate-confirm-modal`:** Terapkan desain Modal 6 pada Bagian 3.2.

---

### 4.4 Halaman Pengaturan Kamera 4CH (`app/templates/camera_settings.html` & `js/camera_settings.js`)

#### Struktur Layout Target & Breakpoint (`1366px` / `1024px` / `640px`)
```text
+-----------------------------------------------------------------------------------+
| Card Global (#cam-global-card):                                                   |
| [Pengaturan Global Multi-Kamera 4 Channel]                    [Buka Live Grid 4CH]|
| [x] Motion Gate  | [x] Cross-Lane Assist  | Cooldown (dtk): [15]                  |
| Footer Bar: Status (#g-cam-msg)       [Muat Daftar Webcam] [Simpan Global & Slot] |
+-----------------------------------------+-----------------------------------------+
| Card Slot 1 (CCTV 1 - IN Plat)          | Card Slot 2 (CCTV 2 - IN Kendaraan)     |
| [Header + Badges]          [x] Aktif    | [Header + Badges]          [x] Aktif    |
| Nama Perangkat (Full Width)             | Nama Perangkat (Full Width)             |
| Sumber Video    | Arah   | Jalur        | Sumber Video    | Arah   | Jalur        |
| Peran Kamera Depan Gerbang (Full Width!)| Peran Kamera Depan Gerbang (Full Width!)|
| Prioritas Antrean Inferensi (Full Width)| Prioritas Antrean Inferensi (Full Width)|
| [Box RTSP / Webcam] + [x] Vehicle-First | [Box RTSP / Webcam] + [x] Vehicle-First |
| [Accordion/Panel Kalibrasi ROI Visual]  | [Accordion/Panel Kalibrasi ROI Visual]  |
| [Uji Koneksi]      [Simpan & Hot-Reload]| [Uji Koneksi]      [Simpan & Hot-Reload]|
+-----------------------------------------+-----------------------------------------+
```
- **Grid Breakpoint:**
  - `≥ 1024px` (`1366px`): `#cam-settings-list` 2 kolom; di dalam tiap `.cam-setting-card`, gunakan `.cam-form-grid` 2 kolom **tetapi berikan `.field-full` (`grid-column: 1 / -1`) pada `Nama Perangkat`, `Peran Kamera Depan Gerbang`, dan `Prioritas Antrean Inferensi`**!
  - `≤ 900px`: `#cam-settings-list` `1fr`.
- **Daftar Perbaikan Komponen:**
  1. **Hentikan Pemotongan Teks Dropdown:** Dengan menjadikan `Peran Kamera Depan Gerbang` dan `Prioritas Antrean Inferensi` `.field-full`, teks panjang `"Depan Gerbang 1 — Plat Nomor (Fokus TNKB + OCR)"` dan `"2 — Normal (Kamera Jenis Kendaraan & Penguat)"` terbaca **100% utuh** tanpa terpotong di tengah kata!
  2. **Perbaikan Tata Letak Tombol Global (`#cam-global-card`):** Pisahkan `.actions` dari kolom ke-4 grid sempit ke baris footer `.card-footer-bar` (`display: flex; justify-content: space-between; align-items: center;`), dengan `#g-cam-probe` memakai `.btn-secondary` dan `#g-cam-save` memakai `.btn-success`.
  3. **Peningkatan Kanvas ROI (`drawRoiPreview` di `camera_settings.js:9-32`):**
     - Gambar grid panduan tipis `3×3` (*rule-of-thirds* slate `#1e293b`) dan teks instruksi tengah `"Klik 'Uji Koneksi' (RTSP) atau tarik kursor di sini untuk mengatur zona ROI"` di atas kanvas saat `.roi-preview-img` masih `.is-hidden`, sehingga kanvas tidak tampak seperti kotak hitam rusak/mati.
     - Tambahkan indikator badge `"Belum Disimpan"` pada header kartu saat `card.dataset.dirty === '1'`.

---

### 4.5 Halaman Foto Manual (`app/templates/upload.html` & `js/upload.js`)

#### Struktur Layout Target & Breakpoint (`1366px` / `1024px` / `640px`)
```text
+-----------------------------------+-----------------------------------------------+
| Kolom Kiri (42% / ~540px):        | Kolom Kanan (58% / ~760px):                   |
| INPUT FOTO MANUAL                 | HASIL PEMINDAIAN & KEPUTUSAN                  |
| Pilih Arah Gerbang:               | [Empty State Terstruktur / Hasil Evaluasi     |
| [↙ Gerbang Masuk] [↗ Gerbang Out] |  Chip Plat Besar + Badge Keputusan +          |
| +-------------------------------+ |  Snapshot Klik-ke-Lightbox + Tabel Frame]     |
| |   Tarik & Lepas 1-2 Foto      | |                                               |
| |   atau Klik Pilih Berkas      | |                                               |
| |   (JPG/PNG/BMP · Maks 16 MB)  | |                                               |
| +-------------------------------+ |                                               |
| [Thumbnail Preview File 1, 2]     |                                               |
| [       Proses Foto (CTA)       ] |                                               |
+-----------------------------------+-----------------------------------------------+
```
- **Grid Breakpoint:**
  - `≥ 1024px`: `.upload-grid` `grid-template-columns: minmax(340px, 5fr) minmax(0, 7fr); gap: 16px;`.
  - `≤ 1023px`: `1fr`.
- **Daftar Perbaikan Komponen:**
  1. Ganti deskripsi penuh istilah algoritma (`CLAHE → bilateral...`) menjadi panduan operator ringkas: `"Unggah 1–2 foto kendaraan dengan plat nomor terlihat jelas untuk evaluasi akses gerbang manual."` (simpan info backend OCR di baris metadata kecil bawah).
  2. Bungkus `<input type="file" id="upload-files" name="images" accept="image/*" multiple required>` dengan `.file-dropzone` (mendukung drag-and-drop berkas + menampilkan pratinjau thumbnail lokal via `URL.createObjectURL()` di `#upload-preview-strip` sebelum tombol `Proses Foto` ditekan, dengan jarak `margin-bottom: 14px` yang lega).
  3. Tombol submit memakai `class="btn btn-primary block"` dengan state `.is-loading` saat memproses.

---

### 4.6 Halaman Log Kendaraan (`app/templates/logs.html` & `js/logs.js`)

#### Struktur Layout Target & Breakpoint (`1366px` / `1024px` / `640px`)
```text
+-----------------------------------------------------------------------------------+
| Baris Slim Banner "Kendaraan Sedang di Dalam Area (N)" — 1 baris tipis (48px)     |
| saat N=0; atau <details class="inside-panel"> saat N>0                            |
+-----------------------------------------------------------------------------------+
| Card Utama: LOG KENDARAAN TERPADU (N) · WIB (GMT+7 Jakarta)  [Cetak] [Export CSV] |
| [Total: 3] [IN: 2] [OUT: 1] [Masih di Dalam: 0] [Kargo/BC: 2] [Avg Dwell: 1 mnt]  |
| Filter Baris 1: [Cari Plat/Nama/Vendor/BC (2fr)] [Arah] [Kategori] [Status] [BC]  |
| Filter Baris 2: [Dari Tgl] [Sampai Tgl] [Per Hal] [Hari Ini|Kemarin|7H|Bln] [Cari]|
| +-------------------------------------------------------------------------------+ |
| | TANGGAL | PLAT NOMOR | DRIVER | VENDOR | WAKTU (IN | OUT) | FOTO | DOK | AKSI | |
| |---------+------------+--------+--------+------------------+------+-----+------| |
| |14-12-26 | [S1028ET]  | Dani   | Export | 13:21 | —        | [img]| BC  |[⚡]  | |
| |14-12-26 | [AUTO_OPEN]|        | [Tamu] |   —   | 13:22    |      |     |[#3][#2]|
| +-------------------------------------------------------------------------------+ |
| Menampilkan 1–3 dari 3 log                                      [«] [1] [2] [»]   |
+-----------------------------------------------------------------------------------+
```
- **Grid Breakpoint:**
  - `≥ 1200px` (`1366px`): `.report-summary` 6 kolom padat (`padding: 8px 12px`, menghemat `~24px`); `.filter-bar--logs` 6 kolom (`Cari` mengambil `span 2`).
  - `768px–1199px` (`1024px`): `.report-summary` 3×2; `.filter-bar--logs` 3 kolom.
  - `≤ 640px`: `.report-summary` 2×3; filter sekunder dibungkus toggle/collapsible; `.table-scroll` tetap aktif dengan sticky kolom/header rapi dan `.badge` `white-space: nowrap`.
- **Daftar Perbaikan Komponen (DENGAN KEPATUHAN KONTRAK TEST `test_pipeline.py:3471-3499`!):**
  1. **Slim Empty Banner untuk `Kendaraan Sedang di Dalam Area`:** Saat `inside_vehicles|length == 0`, render kartu `.card--slim` 1 baris (`padding: 10px 16px`, judul + teks status sebaris dengan tombol filter/export) sehingga tinggi turun dari `~120px` menjadi **`~52px`**! (**WAJIB** mempertahankan teks `"Kendaraan Sedang di Dalam Area"` / `"Kargo Sedang di Dalam Area"` untuk lulus `tests/test_pipeline.py:1711`).
  2. **PERTAHANKAN Struktur Header & Pasangan `rowspan="2"` Tabel Utama (`logs.html:185-259`), Namun Perbaiki Visual & Navigasi Aksinya:**
     - **PERINGATAN KRITIS:** `tests/test_pipeline.py:3473-3496` memeriksa **exact literal HTML tags** pada tabel utama `/logs`:
       - `<th rowspan="2">Tanggal</th>`
       - `<th rowspan="2">Plat Nomor</th>`
       - `<th rowspan="2">Driver</th>`
       - `<th rowspan="2">Vendor</th>`
       - `<th colspan="2" class="th-waktu">Waktu</th>`
       - `<th rowspan="2">Foto</th>`
       - `<th rowspan="2">Dokumen</th>`
       - `<th class="th-sub">IN</th>`
       - `<th class="th-sub">OUT</th>`
       - `<tr class="log-pair-top">`, `<tr class="log-pair-bottom">`, dan `<strong>{{ entry.in_time }}</strong>` / `<strong>{{ entry.out_time }}</strong>`.
     - Oleh karena itu, **JANGAN mengubah struktur `rowspan="2"` atau menambahkan atribut `class` pada `<th>` tersebut**! Sebagai gantinya, poles keterbacaannya melalui CSS `.log-tbl-grouped`:
       - Ganti warna `.log-cell-blank` dari hitam pekat `#080b10` (yang membuat efek lubang papan catur) menjadi `background: rgba(15, 23, 42, 0.45);` dengan tanda strip halus `—` via CSS `::after` pada sel kosong sehingga pasangan baris tampak menyatu elegan.
       - Pada baris `entry.decision == 'REJECTED'`, tambahkan kelas `.log-cell-rejected` pada sel waktu (`background: var(--status-danger-bg); color: var(--status-danger-text);`) agar kendaraan yang **ditolak** tidak tampak berwarna kuning/hijau seperti kendaraan yang berhasil masuk!
       - Hentikan duplikasi teks kategori pada kolom `Vendor` (`logs.html:216, 274`): jika `entry.vendor` kosong, tampilkan `<span class="muted">—</span>` di atas badge kategori, jangan mengulang `visit_category_labels` dua kali!
       - Gunakan `<code class="plate-chip">{{ entry.plate_text or '—' }}</code>` pada kolom Plat Nomor.
  3. **Solusi Akses 1-Klik ke Kedua Log (`IN` & `OUT`) + Quick-Action Modal di Kolom Aksi:**
     - Pada baris berpasangan (`entry.is_paired`), tampilkan tombol `.js-log-quick` (`Ringkas`), tombol `<a class="btn btn-secondary btn-sm" href="/logs/{{ entry.id }}">Detail #{{ entry.id }}</a>`, **DAN** bila `entry.paired_id`, tautan kompak `<a class="btn btn-ghost btn-sm" href="/logs/{{ entry.paired_id }}" title="Buka log pasangan">#{{ entry.paired_id }}</a>`! Kini operator dapat membuka baik log `IN` maupun log `OUT` dalam 1 klik.
  4. **Perbaikan Warna Tombol `#logs-print-btn`:** Tambahkan `class="btn btn-secondary btn-sm"` pada `#logs-print-btn` (`logs.html:79`) agar tidak berwarna biru primer menyala.

---

### 4.7 Halaman Detail Log (`app/templates/log_detail.html` & `js/log_detail.js`)

#### Struktur Layout Target & Breakpoint (`1366px` / `1024px` / `640px`)
```text
+-----------------------------------------------------------------------------------+
| [← Kembali ke Log Kendaraan]                              [Cetak Detail Log (btn)]|
+-------------------------+-------------------------+-------------------------------+
| Kolom 1: Metadata Log   | Kolom 2: Pasangan &     | Kolom 3 (can_act):            |
| LOG #3  [Chip Plat Lg]  | Bukti Visual            | Tindakan Satpam / Metadata    |
| [AUTO_OPEN][OUT][Tamu]  | [Pasangan IN #2 ↔ OUT#3]| Arah: [Masuk IN] [Keluar OUT] |
| Session  | 3dac8390...  | Durasi: [1 menit]       | Kategori (Grid 2x2 Rapi!):    |
| Waktu    | 2026-12-14.. | ----------------------- | [Mobil Dinas] [Karyawan     ] |
| Jalur    | LANE_OUT...  | SNAPSHOT BUKTI (spaced) | [Kargo / BC ] [Tamu / Vendor] |
| ...      | ...          | [Foto / Dropzone Ganti] | [Panel Input Dinamis + BC]    |
+-------------------------+-------------------------+-------------------------------+
| Card Full-Width: Frame Terdeteksi (dengan Empty State rapi bila 0 frame)          |
+-----------------------------------------------------------------------------------+
| Card Full-Width (bila ada stages): Tahap Pipeline Citra (klik -> Lightbox!)       |
+-----------------------------------------------------------------------------------+
```
- **Grid Breakpoint:**
  - `≥ 1180px` (`1366px`): `.detail-grid` 3 kolom (`1.1fr 1fr 1.15fr`, atau `1.15fr 1fr` 2 kolom saat `not can_act` untuk HRGA/Bea Cukai).
  - `768px–1179px` (`1024px`): 2 kolom di atas + form metadata lebar penuh di bawah.
  - `≤ 640px`: `1fr`.
- **Daftar Perbaikan Komponen:**
  1. Pisahkan bagian `Pasangan Log Masuk ↔ Keluar` dan `Snapshot Bukti` di kolom tengah dengan `.section-divider` (`margin-top: 20px; padding-top: 16px; border-top: 1px solid var(--border-subtle);`) agar judul `SNAPSHOT BUKTI` tidak menempel pada garis tabel pasangan log.
  2. Ubah `.cat-switch` (`style.css:165`) menjadi **grid `2×2` simetris** (`display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px;`) sehingga keempat tombol kategori kunjungan memiliki lebar sama rata dan tidak pernah terlipat tanggung `3 + 1`!
  3. Bungkus `#log-photo-input` (`log_detail.html:71`) dengan `.file-dropzone--compact` dan beri `#log-photo-upload-btn` kelas `.btn .btn-secondary .btn-sm`.
  4. Tambahkan baris `{% else %}<tr><td colspan="{{ 10 if show_sticker_ui else 8 }}" class="empty-state">Tidak ada rincian frame deteksi tersimpan untuk entri log ini.</td></tr>` pada tabel `Frame Terdeteksi` (`log_detail.html:192-210`).
  5. Tambahkan `class="stage-img"` + `data-caption="Tahap Pipeline: {{ s.name }}"` pada `.stages figure img` (`log_detail.html:222`) agar terhubung ke Lightbox Modal (`core.js`).
  6. **GUARDRAIL TEST (`tests/test_pipeline.py:1644, 1660, 1671`):** Pertahankan literal `"← Kembali ke Log Kendaraan"` dan baris `{% if show_sticker_ui %}<tr><td>Stiker</td><td><code>{{ log.sticker_code or '—' }}</code></td></tr>{% endif %}`!

---

### 4.8 Halaman Master Kendaraan (`app/templates/vehicles.html` & `js/vehicles.js`)

#### Struktur Layout Target & Breakpoint (`1366px` / `1024px` / `640px`)
```text
+-----------------------------------------------------------------------------------+
| Card Full-Width (100%):                                                           |
| DAFTAR KENDARAAN TERDAFTAR (3)                         [+ Tambah Kendaraan (CTA)] |
| Filter 1 Baris: [Cari Plat / Pemilik (flex: 2)] [Status: Semua v] [Cari] [Reset]  |
| +-------------------------------------------------------------------------------+ |
| | # | PLAT          | PEMILIK               | JENIS    | BOOKING | S.D. | STATUS | AKSI          |
| |---+---------------+-----------------------+----------+---------+------+--------+---------------|
| | 1 | [B 1234 XYZ]  | Ahmad Wijaya (warga)  | Mobil    | Tidak   | —    | Aktif  | [Ubah] [Hapus]|
| | 2 | [D 5678 ABC]  | Siti Rahayu (karyawan)| Mobil    | Tidak   | —    | Aktif  | [Ubah] [Hapus]|
| | 3 | [B 9012 QWE]  | PT Mitra (tamu)       | Truk/Bus | Ya      | —    | Aktif  | [Ubah] [Hapus]|
| +-------------------------------------------------------------------------------+ |
| Catatan Audit: Kendaraan yang sudah tercatat di log dinonaktifkan otomatis...     |
+-----------------------------------------------------------------------------------+
  +--> Klik [+ Tambah Kendaraan] atau [Ubah] membuka <dialog id="vehicle-modal">
```
- **Grid Breakpoint:**
  - `1366px` & `1024px`: Kartu tabel `100%` lebar penuh; filter bar 1 baris (`grid-template-columns: minmax(240px, 2fr) minmax(160px, 1fr) auto`).
  - `≤ 640px`: Filter bar `1fr`; tabel langsung terlihat di layar pertama ponsel tanpa terhalang form tambah!
- **Daftar Perbaikan Komponen:**
  1. Konversi penuh form kiri menjadi `<dialog id="vehicle-modal">` sesuai spesifikasi **Modal 1 (Bagian 3.2)**.
  2. Gunakan `<code class="plate-chip">{{ row.plate_number }}</code>` (`white-space: nowrap`) — plat `B 1234 XYZ` tidak pernah lagi patah menjadi 2 baris.
  3. **Perbaikan Kritis Warna Tombol `Hapus`:** Ubah `<button class="small" type="submit" data-confirm="...">Hapus</button>` menjadi `<button class="btn btn-danger btn-sm" type="submit" data-confirm="Hapus kendaraan {{ row.plate_number|e }}?" data-confirm-title="Hapus / Nonaktifkan Kendaraan" data-confirm-ok="Ya, Hapus">Hapus</button>`, sejajar horizontal di dalam `<div class="row-actions">` di sebelah tombol `Ubah` (`.btn .btn-secondary .btn-sm .js-edit-vehicle`).

---

### 4.9 Halaman Jadwal & Izin Kendaraan (`app/templates/bookings.html` & `js/bookings.js`)

#### Struktur Layout Target & Breakpoint (`1366px` / `1024px` / `640px`)
```text
+-----------------------------------------------------------------------------------+
| Card Full-Width (100%):                                                           |
| DAFTAR JADWAL & IZIN KENDARAAN (2)                [+ Tambah Jadwal / Izin (HRGA)] |
| Filter 1 Baris: [Cari Plat / Pengemudi / Vendor / No. BC] [Status v] [Filter][Rst]|
| +-------------------------------------------------------------------------------+ |
| | # | PLAT         | KATEGORI       | PENGEMUDI/VENDOR | TUJUAN | BC   | BERLAKU          | STATUS | AKSI            |
| |---+--------------+----------------+------------------+--------+------+------------------+--------+-----------------|
| | 2 | [S 1028 ET]  | [Tamu/Vendor]  | Dani · Export    | IT     | —    | 10-12 11:21      | ACTIVE | [Ubah][Batalkan]|
| |   |              |                |                  |        |      | s.d. 16-12 11:21 |        |                 |
| +-------------------------------------------------------------------------------+ |
+-----------------------------------------------------------------------------------+
  +--> Klik [+ Tambah Jadwal / Izin] atau [Ubah] membuka <dialog id="booking-modal">
```
- **Grid Breakpoint:**
  - `1366px` & `1024px`: Kartu tabel `100%` lebar penuh (menggandakan ruang horizontal tabel dari `~640px` menjadi **`~1.300px`**!).
  - `≤ 640px`: Filter `1fr`; `.table-scroll` mulus tanpa terpotong di luar kartu.
- **Daftar Perbaikan Komponen:**
  1. Konversi form panjang 9 field menjadi `<dialog id="booking-modal">` ber-grid 2 kolom sesuai spesifikasi **Modal 2 (Bagian 3.2)**, dibungkus penuh di dalam `{% if can_edit %}...{% endif %}`.
  2. Gunakan `<code class="plate-chip">{{ row.plate_number }}</code>` (`white-space: nowrap`) — memperbaiki plat yang tadinya terpecah menjadi 3 baris vertikal (`S` / `1028` / `ET`).
  3. Format kolom `Berlaku` dengan `.cell-date-range` (`white-space: nowrap; font-variant-numeric: tabular-nums; font-size: 12px;`) menampilkan `{{ (row.valid_from or '')[:16] }}` di baris 1 dan `<span class="muted">s.d. {{ (row.valid_until or '')[:16] }}</span>` di baris 2 (dari 6 baris sempit menjadi 2 baris rapi!).
  4. Kolom `Aksi` (`{% if can_edit %}`) memakai `.col-actions` + `.row-actions` (`Ubah` `.btn-secondary .btn-sm .js-edit-booking` + `Batalkan` `.btn-danger .btn-sm` hanya bila `row.status == 'ACTIVE'` — menjaga kontrak `BUG-07` `tests/test_pipeline.py:1584`).

---

### 4.10 Halaman Training & Evaluasi YOLO (`app/templates/training.html` & `js/training.js`)

#### Struktur Layout Target & Breakpoint (`1366px` / `1024px` / `640px`)
```text
+-----------------------------------------------------------------------------------+
| Card Header: PROSES TRAINING YOLO11N — smartgate-colab-v8-yolo11n [Refresh Status]|
| KPI Strip 4 Metrik Utama:                                                         |
| [Test mAP@50: 77.53%] [Plat mAP@50: 93.54%] [ONNX CPU: 99.7 ms] [Gate Skip: 100%] |
+---------------------------------------------+-------------------------------------+
| Kolom Kiri (58%): Detail Benchmark & Runtime| Kolom Kanan (42%): Pilih Model Aktif|
| Tabel KV ringkas (Generasi, Bobot ONNX/PT,  | Radio Card: [●] yolo11n (Aktif)     |
| Precision/Recall, Valid Format OCR, E2E)    | Radio Card: [ ] yolov8n             |
|                                             | [Aktifkan Model Terpilih (Confirm)] |
+---------------------------------------------+-------------------------------------+
| Card: Riwayat Epoch (70 Epoch) — Scrollable Container (max-height: 360px, Sticky!)|
| EPOCH | WAKTU (S) | BOX_LOSS | CLS_LOSS | PRECISION | RECALL | MAP50 | ... | TREN |
+-----------------------------------------------------------------------------------+
| Grid Plot Evaluasi (2-3 Kolom Compact Preview, max-height: 340px, Klik->Lightbox!)|
| [results.png]        [confusion_matrix_normalized.png]       [confusion_matrix.png]|
+-----------------------------------------------------------------------------------+
```
- **Grid Breakpoint:**
  - `≥ 1024px`: `.training-top-grid` 2 kolom (`7fr 5fr`); `.plots-grid` `repeat(auto-fit, minmax(360px, 1fr))`.
  - `≤ 1023px`: `1fr`.
- **Daftar Perbaikan Komponen:**
  1. **Bounded Scrollable Epoch Table:** Bungkus tabel `Riwayat Epoch` dengan `.table-scroll.table-scroll--bounded` (`max-height: 360px; overflow-y: auto;`) dengan `thead th` sticky, dan isi header kolom ke-9 yang tadinya kosong (`training.html:116`) menjadi `<th>Visual mAP50</th>`! Tinggi halaman turun drastis dari `>4.200px` menjadi `~1.450px`.
  2. **Kontrol Ukuran Plot & Lightbox Zoom `1:1`:** Pada gambar plot (`training.html:143`), tambahkan `class="snapshot training-plot-img"` dengan CSS `.training-plot-img { max-height: 340px; width: 100%; object-fit: contain; background: #0b1120; padding: 8px; }` + petunjuk kecil `"Klik grafik untuk perbesar 1:1"`. Kini `confusion_matrix.png` muat utuh dalam 1 layar dan dapat di-zoom `1:1` di dalam Lightbox!
  3. **Selectable Radio Cards & Konfirmasi Model Produksi:** Desain `.model-choice` sebagai kartu radio berbingkai (`border: 1px solid var(--border-subtle); border-radius: var(--radius-md); padding: 12px;`) dan tambahkan `data-confirm="Aktifkan model deteksi terpilih untuk jalur produksi?" data-confirm-title="Konfirmasi Ganti Model YOLO" data-confirm-variant="primary" data-confirm-ok="Aktifkan"` pada tombol submit `#model-form` (atau tangani via `showConfirm` di `training.js`).
  4. **Sanitasi Visual Path Bobot:** Tampilkan hanya nama relatif / basename bobot (`.../{{ status.plate_backend.weights.split('\\')[-3:]|join('/') }}`) di teks utama dan simpan path lengkap pada atribut `title` agar rapi dan tidak membocorkan struktur direktori server secara mencolok.

---

### 4.11 Halaman Jejak Audit Operator (`app/templates/audit_logs.html` & `js/audit_logs.js`)

#### Struktur Layout Target & Breakpoint (`1366px` / `1024px` / `640px`)
```text
+-----------------------------------------------------------------------------------+
| Card (#audit-logs-page):                                                          |
| JEJAK AUDIT OPERATOR & KEAMANAN (21)                        [↻ Refresh (Secondary)]|
| Filter 1 Baris: [Aksi v] [Actor (Username)] [Batas Baris v] [Terapkan] [Reset]    |
| Status: Menampilkan 21 entri audit terbaru.                                       |
| +-------------------------------------------------------------------------------+ |
| | WAKTU              | ACTOR | ROLE    | ACTION                | TARGET         | IP        | DETAIL JSON |
| |--------------------+-------+---------+-----------------------+----------------+-----------+-------------|
| | 2026-12-15 06:52   | admin | [admin] | [GATE_CONFIRM_REG]    | gate_log #3 ↗  | 127.0.0.1 | ▶ Lihat JSON|
| +-------------------------------------------------------------------------------+ |
+-----------------------------------------------------------------------------------+
```
- **Grid Breakpoint:**
  - `≥ 900px`: `.filter-bar--audit` 1 baris sejajar (`grid-template-columns: minmax(210px, 1.4fr) minmax(180px, 1fr) 130px auto`).
  - `≤ 899px`: `1fr`.
- **Daftar Perbaikan Komponen:**
  1. **Perbaikan Hierarki Tombol:** Ubah `#audit-refresh` (`audit_logs.html:9`) dan `#audit-reset` (`audit_logs.html:52`) menggunakan `class="btn btn-secondary"` (dan `#audit-refresh` `btn-sm`), sehingga hanya `Terapkan Filter` yang memakai `class="btn btn-primary"`.
  2. **Smart Deep-Link pada Kolom `Target` (`audit_logs.js:58-60`):**
     - Di `audit_logs.js`, buat helper `renderTargetCell(targetType, targetId)` (100% di-escape via `esc()`):
       - Bila `targetType === 'gate_log'` dan `/^\d+$/.test(targetId)` → `<a class="target-link" href="/logs/${esc(targetId)}"><code>gate_log</code> #${esc(targetId)} ↗</a>`
       - Bila `targetType === 'master_vehicle'` dan `/^\d+$/.test(targetId)` → `<a class="target-link" href="/vehicles?edit=${esc(targetId)}"><code>master_vehicle</code> #${esc(targetId)} ↗</a>`
       - Bila `targetType === 'vehicle_booking'` dan `/^\d+$/.test(targetId)` → `<a class="target-link" href="/bookings?edit=${esc(targetId)}"><code>vehicle_booking</code> #${esc(targetId)} ↗</a>`
       - Bila `targetType === 'gate_device'` atau `'camera_global'` → `<a class="target-link" href="/cameras/settings"><code>${esc(targetType)}</code> #${esc(targetId)} ↗</a>`
       - Selain itu (`auth`, `system_settings`) → chip `<code>` netral non-biru agar tidak menipu sebagai tautan!

---

## 5. Kontrak Anti-Regresi & Daftar Guardrail untuk Sonnet

> **PERINGATAN KERAS UNTUK CLAUDE SONNET:** Suite pengujian `Tugas Citra Digital/prototype/tests/test_pipeline.py` memiliki **496 pemeriksaan otomatis**, termasuk puluhan pencocokan *exact HTML substring* pada output `client.get(...)`. Melanggar **satu saja** string/atribut di tabel bawah ini akan mematahkan build!

### 5.1 Tabel Kontrak Exact DOM, Class, Input `name`, & Literal HTML Substring (`tests/test_pipeline.py`)

| Lokasi File | Kontrak Elemen / String HTML yang Diuji | Baris di `test_pipeline.py` | Aturan Guardrail Wajib untuk Sonnet |
| :--- | :--- | :---: | :--- |
| **Seluruh Template (`*.html`) & JS (`js/*.js`)** | `'style="' not in html`<br>`'onclick="' not in html`<br>`"<script>" not in html`<br>`"static/app.js" not in html` | `1192, 1201, 1344, 1389, 1678-1679, 1713, 1820-1821, 1859, 1873, 1961-1963, 3514` | **0** inline `style="..."` (termasuk di HTML yang di-generate JS!), **0** inline `on*=`, **0** blok `<script>` inline. Semua JS wajib berupa file eksternal di `static/js/*.js`. |
| **`base.html`** | `'class="nav-dropdown"' in adm_dash`<br>`"/api/health" in adm_dash` (dan `not in sat_dash`)<br>`'id="toast-container"'`<br>`'id="confirm-dialog"'`<br>`'id="lightbox-dialog"'`<br>`"js/core.js" in html` | `1620, 1632, 1680-1682, 1959` | **JANGAN** menambah kelas lain pada `<details class="nav-dropdown">` (karena test memeriksa string literal `'class="nav-dropdown"'` tertutup tanda kutip!). Pertahankan ID `#toast-container`, `#confirm-dialog`, `#confirm-dialog-msg`, `#confirm-cancel`, `#confirm-ok`, `#lightbox-dialog`, `#lightbox-caption`, `#lightbox-close`, `#lightbox-img`. |
| **`dashboard.html` & `js/dashboard.js`** | `"Kargo di Dalam Area (Unclosed IN)"`<br>`'<strong class="kpi-value warn">1</strong>'`<br>`"Simulasi Multi-Kamera"` (ada di `admin`, tidak ada di `satpam`)<br>`id="sim-sticker"` (hanya saat `show_sticker_ui`)<br>ID polling: `#kpi-strip`, `#cam-health-strip`, `#pending-list`, `#stats-table`, `#log-table-body` | `1462, 1619, 1632, 1641, 1657` | **JANGAN** mengubah `<strong class="kpi-value warn">` menjadi tag lain atau menambah kelas di dalamnya! Pertahankan seluruh ID `#sim-*` dan 5 ID target `DOMParser` polling. |
| **`camera.html` & `camera_settings.html`** | `data-camera-code="{{ cam.code }}"`<br>`id="cam-sticker-toggle"` (hanya saat `show_sticker_ui`)<br>`"PLAT GERBANG"` & `"KENDARAAN &amp; PENGUAT"` (`>APPROACH<` dilarang)<br>`"Depan Gerbang 1"` & `"Depan Gerbang 2"`<br>`js/camera.js` & `js/camera_settings.js` | `1228, 1642, 1658, 1946-1947, 3506-3510` | Pertahankan seluruh `data-*` pada `.cam-slot` dan `.cam-setting-card`, seluruh class `.cs-*` & `.slot-*`, serta seluruh 18 ID `#gm-*` pada `#gate-confirm-modal`. |
| **`upload.html`** | `#upload-form`, `#upload-direction` (`name="direction"`), `#upload-files` (`name="images"`), `#upload-result`, `js/upload.js` | `1389, 1674, 1945` | Pertahankan ID & `name` form upload agar `FormData` ke `/api/evaluate` tidak berubah. |
| **`logs.html` & `js/logs.js`** | `"Kendaraan Sedang di Dalam Area"`<br>`"WIB (GMT+7 Jakarta)"`<br>`id="logs-filter-form"`, `id="logs-print-btn"`<br>`data-date-preset="today"`, `data-date-preset="month"`<br>`"26–30"` & `"« Sebelumnya"`<br>**10 tag `<th>` literal berurutan:**<br>`<th rowspan="2">Tanggal</th>`<br>`<th rowspan="2">Plat Nomor</th>`<br>`<th rowspan="2">Driver</th>`<br>`<th rowspan="2">Vendor</th>`<br>`<th colspan="2" class="th-waktu">Waktu</th>`<br>`<th rowspan="2">Foto</th>`<br>`<th rowspan="2">Dokumen</th>`<br>`<th class="th-sub">IN</th>`<br>`<th class="th-sub">OUT</th>`<br>`'class="log-pair-top"'` & `'class="log-pair-bottom"'`<br>`"<strong>08:15</strong>"` & `"<strong>10:45</strong>"`<br>`"(HH:MM)" not in html_logs_new` | `1711, 1813, 1817-1819, 1948, 3215, 3471-3499, 3542` | **SANGAT KRITIS:** Jangan menambahkan atribut `class`/`scope` pada ke-10 `<th>` tabel utama `/logs` dan jangan menambah kelas kedua pada `<tr class="log-pair-top">` maupun `<tr class="log-pair-bottom">`! Gunakan descendant selector CSS `.log-tbl-grouped th`, `.log-pair-top td`, `.log-pair-bottom td` untuk seluruh styling tabel `/logs`! Jangan menulis teks `(HH:MM)` di mana pun di `logs.html`. |
| **`log_detail.html` & `js/log_detail.js`** | `"← Kembali ke Log Kendaraan"`<br>`"<tr><td>Stiker</td>"` (hanya saat `show_sticker_ui`)<br>`js/log_detail.js`<br>ID form metadata: `#log-direction`, `#log-category`, `#f-guest-*`, `#f-cargo-*`, `#f-emp-*`, `#f-bc-*`, `#f-seal-number`, `#guard-note`, `#guard-msg`, `#log-photo-input`, `#log-photo-upload-btn` | `1644, 1660, 1671, 1949` | Pertahankan string `"<tr><td>Stiker</td>"` tanpa tambahan atribut pada `<tr>` atau `<td>` pertamanya saat `show_sticker_ui` aktif! |
| **`vehicles.html`** | `'name="sticker_code" maxlength="64"'` (hanya saat `show_sticker_ui`)<br>`"Mobil" in veh_html or "Truk" in veh_html`<br>Field POST `/vehicles/save`: `csrf`, `id`, `plate_number`, `sticker_code`, `owner_name`, `owner_type`, `vehicle_type`, `valid_until`, `requires_booking`, `is_active` | `1643, 1647, 1659, 1859` | Saat merender input stiker di `#vehicle-modal`, tulis persis `<input name="sticker_code" maxlength="64" ...>` (jangan membalik urutan `maxlength` sebelum `name`!). |
| **`bookings.html`** | `"Ubah Jadwal / Izin Kendaraan"` & `'name="id"'` saat `?edit=<id>`<br>`"/bookings/save" not in sat_bk_html` (untuk role `satpam`)<br>`"Batalkan" not in bk_html` saat booking berstatus `EXPIRED`<br>Field POST `/bookings/save`: `csrf`, `id`, `plate_number`, `visit_category`, `driver_or_guest_name`, `company_or_vendor`, `visit_purpose_or_host`, `bc_doc_type`, `bc_doc_number`, `valid_from`, `valid_until` | `1584, 1873, 3137` | Bungkus seluruh `#btn-add-booking` & `<dialog id="booking-modal">` di dalam `{% if can_edit %}...{% endif %}` agar `satpam` tidak menerima string `/bookings/save` sama sekali! |
| **`training.html` & `audit_logs.html`** | `'http-equiv="refresh"' not in trn_html` & `"Refresh Status" in trn_html`<br>`js/training.js` & `js/audit_logs.js` | `1344, 1667, 1950-1951` | Pertahankan teks tombol `"Refresh Status"`, `#model-form`, `input[name="yolo_variant"]`, serta seluruh `#audit-*` ID. |

---

### 5.2 Batasan File Backend yang Boleh vs Dilarang Disentuh

1. **DILARANG Disentuh:**
   - `app/web.py` (kecuali bila mutlak diperlukan, dan **wajib tetap `< 200` baris** serta CSP **wajib tetap** `"default-src 'self'; img-src 'self' data:; style-src 'self'"` — `tests/test_pipeline.py:1932`).
   - `app/pipeline.py`, `app/detect_yolo.py`, `app/ocr.py`, `app/fusion.py`, `app/sticker.py`, `app/camera_manager.py`, `app/service.py`, `app/auth.py`.
   - Seluruh kontrak URL, HTTP status code, dan nama field form/JSON pada `app/routes/*.py`.
2. **BOLEH Disentuh (Terbatas & Terkontrol):**
   - `app/config.py:26` — **WAJIB** menaikkan `APP_VERSION` (mis. `"2026.12.15a"`) di Fase 5 untuk cache-busting `style.css` dan `js/*.js`.
   - `app/db/logs_repo.py:179, 347-350` — **OPSIONAL / DIREKOMENDASIKAN (1 baris guard SQL)** untuk memperbaiki diskrepansi KPI nyata yang ditemukan saat uji live screenshot (`Dashboard UNCLOSED_IN = 1` vs `Logs MASIH DI DALAM = 0` akibat entri `REJECTED`):
     - Tambahkan `AND decision <> 'REJECTED'` pada ekspresi `unclosed_in`, `unclosed_cargo_in`, dan `active_guest_company` di `stats()` (`logs_repo.py:347, 348, 350`) serta pada cabang `if status == "UNCLOSED_IN":` di `_build_gate_log_where()` (`logs_repo.py:179`) agar `100%` konsisten dengan `summarize_gate_logs()` (`logs_repo.py:312`) dan `list_inside_vehicles()`. *(Verifikasi: seluruh test `UNCLOSED_IN` di `test_pipeline.py:914, 1380, 1454, 1705` menggunakan keputusan `AUTO_OPEN`/`NO_MATCH`/`LOW_CONFIDENCE`, sehingga perbaikan ini lulus 100% test lama dan bisa ditambah 1 assertion regresi baru).*

---

### 5.3 Checklist Verifikasi Otomatis Wajib di Akhir Setiap Fase

Sonnet **WAJIB** menjalankan perintah PowerShell berikut dari direktori `Tugas Citra Digital\prototype` pada akhir **setiap fase** sebelum lanjut ke fase berikutnya:

```powershell
# 1. Pastikan 0 atribut inline style="..." di seluruh template & JS
Select-String -Path "app\templates\*.html","app\templates\partials\*.html","app\static\js\*.js" -Pattern 'style\s*='

# 2. Pastikan 0 inline event handler (onclick/onchange/onsubmit/onload/onerror) di seluruh template & JS
Select-String -Path "app\templates\*.html","app\templates\partials\*.html","app\static\js\*.js" -Pattern '\bon(click|change|submit|input| keydown|keyup|load|error)\s*='

# 3. Pastikan 0 blok <script> inline tanpa src= di seluruh template
Select-String -Path "app\templates\*.html","app\templates\partials\*.html" -Pattern '<script(?![^>]*\bsrc=)'

# 4. Pastikan 0 ketergantungan CDN eksternal (http:// atau https://) di CSS & template
Select-String -Path "app\static\style.css","app\templates\*.html","app\templates\partials\*.html" -Pattern 'https?://'

# 5. Jalankan penuh test suite (496+ pemeriksaan wajib 100% PASS, exit code 0)
..\..\.venv\Scripts\python.exe tests\test_pipeline.py
```

*(Kriteria Lulus: Perintah 1–4 menghasilkan **0 baris output**, dan Perintah 5 mencetak `496 pemeriksaan lulus.` dengan `$LASTEXITCODE -eq 0`).*

---

## 6. Rencana Eksekusi Bertahap untuk Claude Sonnet (Phased Task Breakdown)

Eksekusi dibagi menjadi **5 Fase Atomik**. Setiap fase menghasilkan aplikasi yang tetap berjalan utuh dan lulus `tests/test_pipeline.py` `100%`.

---

### Fase 1: Foundation — Design System CSS, Layout Shell, Login, & Unified Modal Engine
- **File yang Diubah:**
  - `app/static/style.css`
  - `app/templates/base.html`
  - `app/templates/login.html`
  - `app/templates/partials/macros.html`
  - `app/static/js/core.js`
- **Rincian Tugas Sonnet:**
  1. Tulis ulang `app/static/style.css` dengan arsitektur berlapis bersih:
     - Token `:root` Clean Cyber-Industrial Dark (`#0f172a`, `#1e293b`, `#162032`, `#0b1120`, `#334155`, `#818cf8`, `#fbbf24`, semantik WCAG AA) + alias legacy (`--bg`, `--panel`, dll.).
     - Base typography + `tabular-nums`, inline `code` netral, dan komponen `.plate-chip` (`.plate-lg`).
     - Slim Sticky Topbar (`52px`) + mobile hamburger collapse (`@media (max-width: 860px)`) + Role Hierarchy Badges (`role-admin`, `role-satpam`, `role-hrga`, `role-beacukai`).
     - Button Taxonomy lengkap (`.btn-primary`, `.btn-secondary`, `.btn-success`, `.btn-warning`, `.btn-danger`, `.btn-ghost`, `.btn-icon`, `.btn-toggle`, ukuran `.btn-sm`/`.btn-md`/`.btn-lg`, state `:focus-visible`, `:disabled`, `.is-loading`) serta kompatibilitas alias lama (`.ok`, `.bad`, `.warn`, `.small`).
     - Unified Data Table (`.table-scroll`, `.table-scroll--bounded`, sticky `thead th`, `.col-actions`, `.row-actions`, `.empty-state`, `.filter-bar`, `.pagination-bar`), Form System (`.form-grid-2`, `.field-full`, `.file-dropzone`, `.form-alert`), Unified Modal System (`.sgs-modal`, `.sgs-modal-header/body/footer`, `.sgs-modal--sm/md/lg/xl`), Lightbox zoom `1:1`, dan `@media print` yang tetap bersih.
  2. Perbarui `base.html`: tambahkan `#nav-toggle` + `#topbar-collapse`, ubah tombol `Keluar` menjadi `class="btn btn-ghost btn-sm"`, tingkatkan struktur `#confirm-dialog` (tambah `#confirm-dialog-title`) dan `#lightbox-dialog` (tambah `#lightbox-zoom-toggle`), sambil menjaga `'class="nav-dropdown"'` dan seluruh ID wajib.
  3. Perbarui `login.html`: terapkan `.login-shell`, `.login-header`, `.form-alert--danger`, dan `#toggle-password` + muat `js/core.js`.
  4. Perbarui `core.js`: implementasikan `SGS.openModal`, `SGS.closeModal`, auto-open `[data-auto-open="1"]`, backdrop click, upgraded `showConfirm(msg, opts)` (mendukung `data-confirm-title`, `data-confirm-ok`, `data-confirm-variant`), perluasan Lightbox selector (`.stages figure img, .training-plot-img`) + toggle zoom `1:1`, handler `#nav-toggle`, dan handler `#toggle-password`.
- **Verifikasi Fase 1:** Jalankan 5 perintah checklist Bagian 5.3 (`496/496` PASS).

---

### Fase 2: Operasional Pos Gerbang — Dashboard, Kamera 4CH, Pengaturan Kamera, & Foto Manual
- **File yang Diubah:**
  - `app/templates/partials/log_quick_modal.html` *(file partial baru untuk dipakai bersama)*
  - `app/templates/dashboard.html` & `app/static/js/dashboard.js`
  - `app/templates/camera.html` & `app/static/js/camera.js`
  - `app/templates/camera_settings.html` & `app/static/js/camera_settings.js`
  - `app/templates/upload.html` & `app/static/js/upload.js`
  - *(Opsional direkomendasikan)* `app/db/logs_repo.py:179, 347-350` (sinkronisasi `AND decision <> 'REJECTED'` pada KPI `UNCLOSED_IN`)
- **Rincian Tugas Sonnet:**
  1. Buat `partials/log_quick_modal.html` + fungsi pengendali `initLogQuickModal()` di `core.js` (event delegation `.js-log-quick` + submit Bypass/Reject ke `POST /api/logs/<id>/action`).
  2. Tata ulang `dashboard.html` menjadi `.dash-workspace` 2 kolom (`Antrean Satpam` + `Log Terbaru` di kiri utama `65%`; `Statistik Keputusan` + `<details class="sim-drawer">` di kanan `35%`), terapkan `.plate-chip`, rata kanan angka `#stats-table`, tombol `.js-log-quick`, dan jaga `<strong class="kpi-value warn">` tetap persis.
  3. Padatkan `camera.html`: pangkas tinggi `#cam-toolbar`, sejajarkan header 4 kartu slot kamera (`0px` offset), satukan dropdown webcam + tombol slot dalam `.slot-control-bar`, batasi tinggi `.cam-stage` (`max-height: 215px; aspect-ratio: 16/9`) agar 4 kamera IN & OUT muat di `1366×768`, terapkan `.btn-toggle` & state `disabled` tombol `Matikan` di `camera.js`, serta poles penuh `#gate-confirm-modal` (plaque plat `30px`, banner hijau vs amber, `.form-grid-2`, hint `Enter ↵` / `Esc`).
  4. Rapikan `camera_settings.html` & `camera_settings.js`: beri `.field-full` pada dropdown panjang (`Nama`, `Peran Kamera`, `Prioritas`), pindahkan tombol global ke `.card-footer-bar`, dan gambar grid panduan `3×3` + teks instruksi pada kanvas ROI kosong.
  5. Tingkatkan `upload.html` & `upload.js`: tambahkan `.file-dropzone` drag-and-drop + strip thumbnail preview berkas sebelum upload + loading state tombol `Proses Foto`.
- **Verifikasi Fase 2:** Jalankan 5 perintah checklist Bagian 5.3 (`496/496` PASS).

---

### Fase 3: Manajemen Data & Modal CRUD — Master Kendaraan, Jadwal/Izin, Log Terpadu, & Detail Log
- **File yang Diubah:**
  - `app/templates/vehicles.html` & `app/static/js/vehicles.js` *(modul JS baru)*
  - `app/templates/bookings.html` & `app/static/js/bookings.js` *(modul JS baru)*
  - `app/templates/logs.html` & `app/static/js/logs.js`
  - `app/templates/log_detail.html` & `app/static/js/log_detail.js`
- **Rincian Tugas Sonnet:**
  1. **`vehicles.html` + `js/vehicles.js`:** Ubah ke **Full-Width Table (100%)** + tombol `#btn-add-vehicle` (`+ Tambah Kendaraan`) + `<dialog id="vehicle-modal">` (`.form-grid-2`, auto-open saat `edit` atau `error`, edit instan `0ms` via `.js-edit-vehicle`), terapkan `.plate-chip`, `.row-actions`, dan ubah tombol `Hapus` ke `.btn-danger .btn-sm`! Pastikan urutan atribut `'name="sticker_code" maxlength="64"'` tetap persis.
  2. **`bookings.html` + `js/bookings.js`:** Ubah ke **Full-Width Table (100%)** + tombol `#btn-add-booking` + `<dialog id="booking-modal">` (`.form-grid-2`, seluruh tombol & dialog dibungkus `{% if can_edit %}` agar HTML `satpam` bebas dari `/bookings/save`!), format `.cell-date-range` 2 baris rapi, `.plate-chip`, dan `.row-actions`.
  3. **`logs.html` + `js/logs.js`:** Terapkan `.card--slim` saat `inside_vehicles` kosong, `.filter-bar--logs` proporsional (`Cari` `span 2`), tombol `#logs-print-btn` `.btn-secondary`, poles CSS `.log-tbl-grouped` **tanpa menyentuh ke-10 literal `<th>` dan `<tr class="log-pair-top/bottom">`** (`tests/test_pipeline.py:3473-3496`), perbaiki duplikasi teks vendor & warna baris `REJECTED`, serta tambahkan tombol `.js-log-quick` (`#log-quick-modal`) dan tautan langsung ke `#{{ entry.paired_id }}`.
  4. **`log_detail.html` + `js/log_detail.js`:** Tambahkan `.section-divider` sebelum `Snapshot Bukti`, ubah `.cat-switch` menjadi grid `2×2`, tambahkan `.file-dropzone--compact` untuk ganti foto bukti, baris `.empty-state` pada tabel `Frame Terdeteksi`, dan hubungkan `.stages figure img` ke Lightbox.
- **Verifikasi Fase 3:** Jalankan 5 perintah checklist Bagian 5.3 (`496/496` PASS).

---

### Fase 4: Administrasi, Analitik Model, & Pemolesan Responsif (`360px–1920px`)
- **File yang Diubah:**
  - `app/templates/training.html` & `app/static/js/training.js`
  - `app/templates/audit_logs.html` & `app/static/js/audit_logs.js`
  - `app/static/style.css` *(fine-tuning media queries `1366px`, `1024px`, `860px`, `640px`, `360px`)*
- **Rincian Tugas Sonnet:**
  1. **`training.html` + `js/training.js`:** Tambahkan KPI strip 4 metrik puncak di atas, tata ulang ringkasan benchmark & kartu radio pemilih model dalam 2 kolom, batasi tinggi tabel 70 epoch dengan `.table-scroll--bounded` (`max-height: 360px`) + judul kolom ke-9 `<th>Visual mAP50</th>`, batasi tinggi preview plot `.training-plot-img` (`max-height: 340px`, klik untuk Lightbox `1:1`), dan tambahkan konfirmasi modal (`showConfirm` varian `primary`) sebelum mengganti model YOLO aktif.
  2. **`audit_logs.html` + `js/audit_logs.js`:** Ubah `#audit-refresh` & `#audit-reset` ke `.btn-secondary`, sejajarkan filter dalam 1 baris, dan aktifkan deep-link cerdas `renderTargetCell()` menuju `/logs/<id>`, `/vehicles?edit=<id>`, `/bookings?edit=<id>`, dan `/cameras/settings`.
  3. **Responsive Stress-Test CSS:** Pastikan pada `360px–640px` tidak ada horizontal overflow pada `body` (`overflow-x: hidden` hanya pada level komponen bila perlu, tabel tetap scroll di dalam `.table-scroll`), sticky topbar terkunci `52px`, dan semua modal `.sgs-modal` memiliki `max-height: calc(100dvh - 24px); overflow-y: auto;`.
- **Verifikasi Fase 4:** Jalankan 5 perintah checklist Bagian 5.3 (`496/496` PASS).

---

### Fase 5: Final Hardening, Cache-Busting `APP_VERSION`, Visual QA, & Dokumentasi Audit
- **File yang Diubah:**
  - `app/config.py:26` (`APP_VERSION = "2026.12.15a"`)
  - `tests/test_pipeline.py` *(tambahkan pengujian regresi untuk modal `#vehicle-modal`, `#booking-modal`, `#log-quick-modal`, `js/vehicles.js`, `js/bookings.js`, dan konsistensi `UNCLOSED_IN` tanpa merusak 496 test lama)*
  - `docs/AUDIT_UI_UX_FRONTEND.md` *(perbarui laporan audit dengan hasil redesign baru)*
- **Rincian Tugas Sonnet:**
  1. Naikkan `APP_VERSION` di `app/config.py:26`.
  2. Tambahkan fungsi uji regresi baru (mis. `test_phase5_cyber_industrial_ui_and_modals()`) di `tests/test_pipeline.py` yang memverifikasi:
     - Keberadaan `#vehicle-modal`, `#booking-modal` (hanya untuk `admin`/`hrga`, absen untuk `satpam`), dan `#log-quick-modal` di `/` serta `/logs`.
     - Ketiadaan `style="`, `onclick="`, `<script>` inline, dan URL `http://`/`https://` eksternal di seluruh halaman & aset statis.
     - Header `Content-Security-Policy` tetap persis `"default-src 'self'; img-src 'self' data:; style-src 'self'"`.
  3. Jalankan penuh `python tests/test_pipeline.py` dan pastikan **100% pemeriksaan lulus (exit code `0`)**.
  4. Lakukan uji visual browser pada `1366×768` dan `390×844` untuk memastikan 4 kamera `/camera` sejajar, tabel `/vehicles` & `/bookings` tampil 100% lebar penuh tanpa plat patah, serta seluruh 6 modal berjalan mulus dengan keyboard (`Tab`, `Enter`, `Esc`) dan mouse.
  5. Perbarui `docs/AUDIT_UI_UX_FRONTEND.md` sebagai catatan penutupan implementasi.
