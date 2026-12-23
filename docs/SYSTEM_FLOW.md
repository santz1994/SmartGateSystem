# Alur Sistem — Pembacaan Plat dan Pencatatan Kendaraan

> **Cakupan KP:** pembacaan plat dari citra/kamera dan pencatatan digital hasil kendaraan. Diagram ini menjelaskan prototipe Flask yang ada, bukan sistem aktuasi palang.
>
> `AUTO_OPEN` adalah nilai keputusan/otorisasi pada aplikasi. Tidak ada perintah motor, relay, ESP32, atau MQTT yang dikirim untuk membuka gerbang. Data `/bookings` disimpan lokal; belum terhubung ke HRApp (HRGA Booking Kendaraan).

Referensi: [README.md](../README.md) · [TECHNICAL.md](TECHNICAL.md) · [API.md](API.md) · [DATABASE.md](DATABASE.md)

## 1. Alur Prototipe Saat Ini

```mermaid
flowchart TD
    A["Operator memilih kamera atau mengunggah foto"] --> B["Akuisisi citra (webcam browser / stream yang dikonfigurasi)"]
    B --> C["YOLO ONNX mendeteksi plat dan, bila mode aktif, objek kendaraan"]
    C --> D{"Model multi-kelas dan plat di dalam kendaraan?"}
    D -- Tidak ada kendaraan / plat tidak lolos gate --> X["Lewati OCR kandidat"]
    D -- Lolos atau model legacy / mode plat-saja --> E["Crop dan peningkatan citra"]
    E --> F["PaddleOCR membaca teks"]
    F --> G["Normalisasi dan pemeriksaan format TNKB/NRKB"]
    G --> H["Pencocokan terhadap data kendaraan lokal"]
    H --> I["Hasil pembacaan + skor + metadata"]
    I --> J["Operator konfirmasi / koreksi bila diperlukan"]
    J --> K[("gate_logs: catatan digital + foto bukti")]
    X --> L["Tampilkan status/alasan kepada operator"]
    I --> L
    K --> M["Lihat detail, cari, filter, atau ekspor CSV"]
```

### Langkah-langkah

1. Operator memindai melalui halaman kamera atau mengirim foto melalui `/upload`. Prototipe juga memiliki worker RTSP yang dapat dikonfigurasi; keberadaan konfigurasi kamera tidak membuktikan bahwa empat kamera telah diuji serentak di lokasi.
2. Detektor ONNX mencari plat. Untuk model enam kelas, *Vehicle-First Containment Gate* dapat menolak kandidat sebelum OCR. Mode kamera plat-saja dan model legacy memiliki alur deteksi yang berbeda.
3. Kandidat plat dipotong, ditingkatkan kualitas citranya, lalu dibaca oleh OCR. Parser menormalkan teks dan memeriksa pola NRKB.
4. Hasil dibandingan dengan master kendaraan lokal dan, bila opsi aplikasi mengizinkan, jadwal pada tabel `vehicle_bookings` lokal. Ini bukan panggilan ke sistem HRApp.
5. Backend menghasilkan keputusan aplikasi seperti `AUTO_OPEN`, `LOW_CONFIDENCE`, `NO_MATCH`, atau `OCR_FAILED`. Keputusan dapat dikonfirmasi, diubah menjadi bypass manual, atau ditolak oleh pengguna yang berwenang.
6. Hasil yang dicatat menyimpan teks plat, keputusan, waktu, arah, metadata yang tersedia, serta foto bukti. Operator dapat melihat detail dan mengekspor laporan.

## 2. Batas Makna Keputusan

| Nilai/aksi | Makna di prototipe | Bukan berarti |
| :--- | :--- | :--- |
| `AUTO_OPEN` | Keputusan aplikasi bahwa data/ambang memenuhi aturan otorisasi; dicatat pada log. | Palang fisik menerima sinyal atau benar-benar terbuka. |
| `MANUAL_OVERRIDE` | Operator berwenang menyetujui catatan secara manual. | Relay atau motor telah diaktifkan. |
| `REJECTED` | Operator menandai akses sebagai ditolak pada aplikasi. | Sistem mengendalikan penghalang fisik. |
| `/bookings` | Data jadwal lokal pada tabel `vehicle_bookings`. | Sinkronisasi atau integrasi dengan HRApp. |

## 3. Sumber Data dan Pencatatan

- **Citra:** hasil pemindaian kamera, stream yang dikonfigurasi, atau berkas unggahan.
- **Identitas kendaraan:** tabel lokal `master_vehicles`.
- **Jadwal opsional:** tabel lokal `vehicle_bookings`; akses dan penggunaannya mengikuti konfigurasi prototipe.
- **Log:** tabel SQLite `gate_logs`, termasuk hasil keputusan, waktu, arah, dan rujukan foto.
- **Audit operator:** tabel `audit_logs` untuk aksi pengguna pada aplikasi; berbeda dari catatan pergerakan kendaraan.

## 4. Fitur Prototipe Tambahan di Luar Batas KP

Kode prototipe juga memuat fitur administrasi dan pencatatan lebih luas, seperti konfigurasi beberapa slot kamera, log keluar-masuk, metadata kunjungan, jadwal lokal, dan peran HRGA/Bea Cukai. Kehadiran fitur tersebut tidak memperluas batas KP yang disepakati: fokus laporan KP tetap pada pembacaan plat dan digitalisasi pencatatan kendaraan.

## 5. Rencana Pengembangan — Terpisah dari Implementasi

Setiap butir di bawah merupakan kemungkinan pengembangan; belum menjadi klaim fungsi prototipe:

| Tahap | Rencana | Status |
| :--- | :--- | :--- |
| **Skripsi (bila disetujui)** | Integrasi jadwal kendaraan dengan HRApp (HRGA Booking Kendaraan). | Belum terintegrasi; perlu rancangan API, akses, dan pengujian bersama pemilik sistem. |
| **Pengembangan lanjutan** | Integrasi aktuator gerbang melalui ESP32/relay dan validasi keselamatan perangkat keras. | Belum diimplementasikan/dibuktikan pada prototipe ini. |
| **Pengembangan lanjutan** | RFID, notifikasi eksternal, dan verifikasi lapangan multi-kamera. | Rencana terpisah; tidak termasuk lingkup KP. |
