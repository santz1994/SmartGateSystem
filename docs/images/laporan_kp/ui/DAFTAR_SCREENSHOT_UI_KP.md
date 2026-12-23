# Tangkapan Layar Antarmuka — KP dan Skripsi

Set ini diambil dari aplikasi prototipe yang berjalan secara lokal pada
23 Desember 2026. Data kendaraan, pengguna, jadwal, dan log pada database demo
terisolasi menggunakan identitas contoh; gambar ini bukan data operasional atau
bukti uji lapangan.

**Cakupan KP:** pembacaan plat dan digitalisasi pencatatan kendaraan. `AUTO_OPEN`
adalah keputusan aplikasi, bukan aktuasi gerbang fisik. Halaman `/bookings`
merupakan modul lokal, bukan HRApp. Konfigurasi empat slot kamera juga bukan
bukti empat kamera fisik telah dipasang atau diuji bersamaan.

Semua halaman utama yang tersedia dicantumkan di bawah: `/login`, `/`,
`/upload`, `/camera`, `/cameras/settings`, `/vehicles`, `/bookings`, `/logs`,
`/logs/<id>`, `/training`, dan `/audit-logs`. Alias `/camera-settings`
menampilkan halaman pengaturan kamera yang sama dengan `/cameras/settings`.
Beberapa gambar tambahan memperlihatkan modal atau perbedaan akses peran, bukan
halaman terpisah.

| No. | Berkas Gambar | Halaman / Fungsi | Caption untuk Laporan |
| :-: | :--- | :--- | :--- |
| 1 | [`01_login.png`](01_login.png) | Login (`/login`) | **Gambar UI-1.** Halaman autentikasi operator pada prototipe Smart Gate System. |
| 2 | [`02_dashboard_admin.png`](02_dashboard_admin.png) | Dashboard Admin (`/`) | **Gambar UI-2.** Dashboard dengan ringkasan keputusan aplikasi, log contoh, serta empat slot kamera yang dikonfigurasi. Status slot bukan bukti kamera fisik terpasang. |
| 3 | [`03_dashboard_quick_modal.png`](03_dashboard_quick_modal.png) | Modal Ringkas (`/`) | **Gambar UI-3.** Modal ringkasan log untuk meninjau keputusan aplikasi dan data demo. |
| 4 | [`04_camera_4ch.png`](04_camera_4ch.png) | Kamera (`/camera`) | **Gambar UI-4.** Antarmuka pemantauan slot kamera prototipe; bukan bukti uji empat kamera fisik bersamaan. |
| 5 | [`05_camera_settings.png`](05_camera_settings.png) | Pengaturan Kamera (`/cameras/settings`) | **Gambar UI-5.** Formulir pengaturan sumber kamera, mode pembacaan, dan ROI; tidak membuktikan validasi lapangan. |
| 6 | [`06_upload_manual.png`](06_upload_manual.png) | Foto Manual (`/upload`) | **Gambar UI-6.** Halaman untuk memilih dan mengevaluasi foto secara manual. |
| 7 | [`07_logs_terpadu.png`](07_logs_terpadu.png) | Log Kendaraan (`/logs`) | **Gambar UI-7.** Tabel pencatatan digital kendaraan dengan arah, kategori, keputusan aplikasi, filter, dan ringkasan data demo. |
| 8 | [`08_log_detail_demo.png`](08_log_detail_demo.png) | Detail Log (`/logs/1`) | **Gambar UI-8.** Detail metadata log contoh. Database demo tidak berisi foto bukti, sehingga gambar ini tidak menunjukkan hasil pembacaan visual atau foto kendaraan. |
| 9 | [`09_dashboard_quick_action_modal.png`](09_dashboard_quick_action_modal.png) | Modal tindakan cepat (`/`) | **Gambar UI-9.** Panel tindakan cepat untuk meninjau log dan memilih tindakan aplikasi; tangkapan ini tidak mengonfirmasi aktuasi gerbang. |
| 10 | [`11_vehicles_table.png`](11_vehicles_table.png) | Master Kendaraan (`/vehicles`) | **Gambar UI-10.** Tabel master kendaraan dengan data contoh yang telah dianonimkan untuk dokumentasi. |
| 11 | [`12_vehicles_modal.png`](12_vehicles_modal.png) | Modal Kendaraan (`/vehicles`) | **Gambar UI-11.** Modal untuk menambah data kendaraan pada master lokal prototipe. |
| 12 | [`13_bookings_table.png`](13_bookings_table.png) | Jadwal / Izin Lokal (`/bookings`) | **Gambar UI-12.** Tabel jadwal/izin lokal dengan periode contoh; bukan integrasi atau sinkronisasi HRApp. |
| 13 | [`14_bookings_modal.png`](14_bookings_modal.png) | Modal Jadwal / Izin Lokal | **Gambar UI-13.** Modal untuk menambah jadwal/izin pada database lokal. |
| 14 | [`15_training_yolo.png`](15_training_yolo.png) | Training (`/training`) | **Gambar UI-14.** Halaman informasi evaluasi dan model yang tersedia pada prototipe. Metrik pada halaman harus dibaca sebagai hasil evaluasi yang tercantum, bukan jaminan akurasi lapangan. |
| 15 | [`16_audit_logs.png`](16_audit_logs.png) | Audit Aplikasi (`/audit-logs`) | **Gambar UI-15.** Jejak audit aktivitas aplikasi pada database demonstrasi, bukan log aktuasi gerbang atau aktivitas operasional. |
| 16 | [`17_rbac_satpam_bookings.png`](17_rbac_satpam_bookings.png) | Jadwal / Izin sebagai Satpam | **Gambar UI-16.** Tampilan baca-saja untuk peran Satpam pada halaman jadwal/izin lokal. |
| 17 | [`18_rbac_beacukai_logs.png`](18_rbac_beacukai_logs.png) | Log sebagai Bea Cukai (`/logs`) | **Gambar UI-17.** Tampilan baca-saja dengan filter kategori Kargo / Bea Cukai; pada database demo saat tangkapan dibuat belum ada log yang cocok. |
| 18 | [`19_mobile_responsive.png`](19_mobile_responsive.png) | Dashboard Mobile (viewport CSS `375×812 px`) | **Gambar UI-18.** Tampilan responsif dashboard pada viewport CSS ponsel `375×812 px`. |

Lightbox tidak disertakan pada set ini karena database demonstrasi tidak berisi
foto bukti. Gunakan sumber foto yang memiliki atribusi dan izin distribusi
sesuai ketentuan proyek apabila laporan memerlukan contoh bukti citra.
