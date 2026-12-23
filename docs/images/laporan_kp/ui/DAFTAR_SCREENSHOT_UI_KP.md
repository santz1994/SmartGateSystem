# Daftar Screenshot Prototipe — Laporan Kerja Praktik

Tangkapan layar berikut mendokumentasikan UI prototipe Smart Gate System
(tema *Clean Cyber-Industrial Dark*). Istilah "produksi" pada opsi server
`--prod` berarti mode penyajian aplikasi dengan Waitress, bukan bukti aplikasi
telah diterapkan sebagai sistem produksi di lokasi. UI hanya menjadi bukti
fungsi perangkat lunak; keputusan tidak mengendalikan palang fisik.

**Batas laporan KP:** fokus utama adalah pembacaan plat dan digitalisasi
pencatatan kendaraan. Halaman jadwal `/bookings` merupakan modul lokal, bukan
HRApp; halaman konfigurasi 4 slot kamera bukan bukti empat kamera fisik telah
dipasang atau diuji bersamaan. Gunakan gambar fitur tersebut sebagai lampiran
atau konteks prototipe, bukan capaian inti KP.

| No | Berkas Gambar | Halaman / Fungsi | Caption Siap Salin untuk Laporan KP |
| :-: | :--- | :--- | :--- |
| 1 | [`01_login.png`](01_login.png) | Halaman Login (`/login`) | **Gambar UI-1.** Halaman autentikasi Smart Gate System dengan perlindungan CSRF, pembatasan percobaan login (*rate limiting*), dan tombol tampil/sembunyikan kata sandi. |
| 2 | [`02_dashboard_admin.png`](02_dashboard_admin.png) | Dashboard Utama (`/`) | **Gambar UI-2.** Dashboard prototipe peran Admin yang menampilkan ringkasan data aplikasi, status slot kamera yang dikonfigurasi, keputusan, serta tabel log dengan bukti foto kendaraan dan *crop* plat nomor. Status slot tidak membuktikan kamera fisik terpasang. |
| 3 | [`03_dashboard_quick_modal.png`](03_dashboard_quick_modal.png) | Modal Aksi Cepat Log (`#log-quick-modal`) | **Gambar UI-3.** Modal *Ringkas / Aksi Cepat* pada Dashboard untuk meninjau foto bukti, skor fusi, alasan keputusan, dan tindakan cepat satpam tanpa berpindah halaman. |
| 4 | [`04_camera_4ch.png`](04_camera_4ch.png) | Kamera / slot konfigurasi (`/camera`) | **Gambar UI-4.** Antarmuka prototipe untuk slot kamera, *auto-scan*, interval, dan deteksi objek. Konfigurasi 4 slot bukan bukti uji 4 kamera fisik bersamaan. |
| 5 | [`05_camera_settings.png`](05_camera_settings.png) | Pengaturan slot kamera (`/cameras/settings`) | **Gambar UI-5.** Halaman konfigurasi sumber RTSP/Webcam, mode Plat-Only, dan ROI; tidak membuktikan kalibrasi atau validasi lapangan telah dilakukan. |
| 6 | [`06_upload_manual.png`](06_upload_manual.png) | Foto Manual (`/upload`) | **Gambar UI-6.** Halaman pengujian dan pemindaian foto manual dengan zona seret-dan-lepas (*drag-and-drop*), pilihan arah gerbang (`IN`/`OUT`), serta pratinjau citra sebelum evaluasi. |
| 7 | [`07_logs_terpadu.png`](07_logs_terpadu.png) | Log digital kendaraan (`/logs`) | **Gambar UI-7.** Catatan digital kendaraan berzona waktu WIB dengan pasangan `IN ↔ OUT` bila tersedia, filter, ekspor CSV, serta foto kendaraan dan *crop* plat nomor. |
| 8 | [`08_log_detail_foto_plat.png`](08_log_detail_foto_plat.png) | Detail log dan bukti (`/logs/5`) | **Gambar UI-8.** Halaman detail log prototipe yang menampilkan metadata, status keputusan aplikasi, serta bukti **Foto Kendaraan** dan **Crop Plat Nomor Terdeteksi**. Samarkan data identitas sebelum memasukkan screenshot ke laporan. |
| 9 | [`09_log_detail_confirm_modal.png`](09_log_detail_confirm_modal.png) | Modal Konfirmasi Kustom (`#confirm-dialog`) | **Gambar UI-9.** Modal konfirmasi kustom (*danger variant*) untuk mencegah kesalahan klik pada aksi sensitif seperti penolakan akses (`Tolak Akses`), penghapusan kendaraan, dan pembatalan jadwal. |
| 10 | [`10_lightbox_zoom.png`](10_lightbox_zoom.png) | Lightbox Pratinjau Foto (`#lightbox-dialog`) | **Gambar UI-10.** Modal *Lightbox* resolusi penuh dengan fitur perbesaran `1:1` untuk memeriksa kejelasan plat nomor dan foto kendaraan bukti secara langsung. |
| 11 | [`11_vehicles_table.png`](11_vehicles_table.png) | Master Kendaraan (`/vehicles`) | **Gambar UI-11.** Halaman Master Kendaraan terdaftar dengan tabel *full-width*, pencarian cepat, status aktif, dan chip plat nomor TNKB. |
| 12 | [`12_vehicles_modal.png`](12_vehicles_modal.png) | Modal CRUD Kendaraan (`#vehicle-modal`) | **Gambar UI-12.** Modal tambah/ubah data master kendaraan 2 kolom yang terintegrasi langsung di atas tabel tanpa berpindah halaman. |
| 13 | [`13_bookings_table.png`](13_bookings_table.png) | Jadwal / izin lokal (`/bookings`) | **Gambar UI-13.** Modul jadwal/izin lokal prototipe dengan rentang waktu, kategori kunjungan, dan nomor dokumen; bukan HRApp. |
| 14 | [`14_bookings_modal.png`](14_bookings_modal.png) | Modal jadwal lokal (`/bookings`) | **Gambar UI-14.** Modal pembuatan/pengubahan data jadwal lokal. Fitur ini tidak menyinkronkan data dengan HRApp. |
| 15 | [`15_training_yolo.png`](15_training_yolo.png) | Evaluasi & Model YOLO (`/training`) | **Gambar UI-15.** Halaman perbandingan *benchmark* model `YOLOv11n` v8 vs `YOLOv8n` v8 (mAP@50, latensi ONNX CPU, *Vehicle-First Gate*), pemilihan model aktif, tabel 70 epoch, dan grafik evaluasi. |
| 16 | [`16_audit_logs.png`](16_audit_logs.png) | Jejak audit aplikasi (`/audit-logs`) | **Gambar UI-16.** Halaman audit aplikasi yang mencatat aktivitas login, keputusan operator, perubahan data master, dan konfigurasi; bukan catatan aktuasi gerbang fisik. |
| 17 | [`17_rbac_satpam_bookings.png`](17_rbac_satpam_bookings.png) | RBAC Peran Satpam (`/bookings`) | **Gambar UI-17.** Penerapan *Role-Based Access Control* (RBAC) pada akun Satpam: menu administrasi sistem disembunyikan dan halaman Jadwal/Izin tampil dalam mode baca saja (*read-only*). |
| 18 | [`18_rbac_beacukai_logs.png`](18_rbac_beacukai_logs.png) | RBAC Peran Bea Cukai (`/logs`) | **Gambar UI-18.** Penerapan RBAC pada akun Bea Cukai: akses *read-only* kepatuhan yang otomatis terfilter pada kategori `Kargo / Bea Cukai` beserta tombol ekspor laporan CSV. |
| 19 | [`19_mobile_responsive.png`](19_mobile_responsive.png) | Tampilan Responsif Mobile (`375×812`) | **Gambar UI-19.** Tampilan antarmuka responsif pada layar ponsel (`375×812`) dengan *topbar* ringkas dan menu navigasi lipat (*hamburger menu*) tanpa *horizontal overflow*. |
