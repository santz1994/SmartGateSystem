# Status dan Rencana Multi-Kamera — Smart Gate System

**Status catatan:** 23 Desember 2026
**Cakupan KP:** pembacaan plat dan digitalisasi pencatatan kendaraan.
**Pemisahan penting:** `AUTO_OPEN` merupakan status keputusan aplikasi, bukan sinyal ke palang. Konfigurasi kamera tidak membuktikan uji empat kamera fisik di lokasi. Integrasi HRApp (HRGA Booking Kendaraan) belum tersedia.

## 1. Kapabilitas yang Ada di Kode

Prototipe Flask memiliki konfigurasi empat slot perangkat, tabel `gate_devices`,
halaman `/camera` dan `/cameras/settings`, route/API kamera, preview dan test
stream RTSP, serta `CameraManager` yang dapat mengelola worker stream RTSP.
Webcam browser juga dapat dipilih melalui antarmuka. Ini adalah kapabilitas
perangkat lunak; belum menjadi klaim deployment empat kamera serentak atau
validasi penerimaan di lokasi KP.

| Area | Status |
| :--- | :--- |
| Slot konfigurasi kamera dan metadata arah/peran | Diimplementasikan pada prototipe. |
| Worker, preview, dan pengaturan stream RTSP | Diimplementasikan pada prototipe; perlu konfigurasi dan sumber kamera yang tersedia. |
| Webcam browser | Didukung oleh UI prototipe. |
| Uji empat kamera fisik serentak pada lokasi | Belum dibuktikan dalam dokumentasi pengujian yang tersedia. |
| Integrasi palang/relay/ESP32/MQTT | Tidak diimplementasikan sebagai kontrol fisik pada prototipe. |
| Integrasi HRApp (HRGA Booking Kendaraan) | Belum diimplementasikan. `/bookings` adalah data lokal. |

## 2. Batas Penggunaan untuk Laporan KP

Untuk laporan KP, cukup bahas alur citra masuk ke detektor/OCR dan hasilnya
menjadi catatan kendaraan digital yang dapat ditinjau. Dukungan slot kamera,
fitur jadwal lokal, konfigurasi admin, dan modul audit lain di aplikasi bukan
berarti semuanya harus dimasukkan sebagai tujuan atau capaian KP.

Jangan menyebut `AUTO_OPEN` sebagai palang terbuka otomatis. Gunakan istilah
**keputusan otorisasi pada aplikasi** atau **status hasil pencocokan**.
Pencatatan pada `gate_logs` menunjukkan bahwa hasil tersimpan secara digital;
hal itu tidak membuktikan integrasi ke sistem gerbang fisik.

## 3. Catatan Performa

Angka CPU, RAM, kapasitas antrean, jumlah frame buffer, dan latensi yang
disebutkan pada analisis arsitektur merupakan pengukuran/estimasi dengan
kondisi yang tertulis pada masing-masing bagian. Jangan menganggapnya sebagai
hasil uji beban empat stream fisik kecuali eksperimen itu benar-benar dijalankan
dan hasilnya dicatat tersendiri. Uji lapangan perlu menyebut perangkat, jumlah
stream aktif, resolusi/FPS, lama uji, dan metrik yang diukur.

## 4. Rencana Pengembangan — Pisahkan dari Implementasi

| Tahap | Rencana | Status / prasyarat |
| :--- | :--- | :--- |
| **Validasi lapangan** | Jalankan hingga empat kamera bersamaan dan ukur kestabilan stream, CPU/RAM, latensi, serta ketepatan arah. | Belum dibuktikan di lokasi; memerlukan perangkat dan skenario uji. |
| **Skripsi (bila disetujui)** | Integrasikan booking kendaraan dengan HRApp (HRGA Booking Kendaraan). | Belum terhubung; perlu persetujuan, dokumentasi API, kredensial resmi, dan pengujian pemilik HRApp. |
| **Pengembangan lanjutan** | Integrasikan ESP32/relay/sensor untuk kontrol gerbang fisik. | Belum ada aktuasi dari prototipe; perlu desain keselamatan dan uji perangkat keras. |
| **Pengembangan lanjutan** | RFID, notifikasi eksternal, dan strategi *cross-lane assist*. | Rencana terpisah; tidak termasuk lingkup KP. |

## 5. Referensi Implementasi

- `Tugas Citra Digital/prototype/app/camera_manager.py` — worker stream dan pengelola konfigurasi kamera.
- `Tugas Citra Digital/prototype/app/routes/cameras.py` — endpoint kamera.
- [DATABASE.md](DATABASE.md) — struktur SQLite aktual dan blueprint PostgreSQL.
- [SYSTEM_FLOW.md](SYSTEM_FLOW.md) — alur pencatatan prototipe dan batas keputusan aplikasi.
