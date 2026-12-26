# Verifikasi Dokumen Kegiatan IO Personil (PT KAI DAOP 8 Surabaya)

Aplikasi web lokal: unggah PDF laporan IO bulanan (smartcard, daftar hadir, satu halaman per hari), lalu
sistem menunjukkan letak kesalahan per tanggal dan, bila dokumen sudah benar, mengonfirmasi "siap upload".

Data diproses di komputer Anda saja (tidak ada pengiriman ke internet atau layanan AI eksternal).

## Pemasangan (Windows)
1. Pasang Python 3.10+ (centang "Add python.exe to PATH").
2. Pasang Tesseract OCR (installer UB Mannheim). Bila dipasang di lokasi standar
   `C:\Program Files\Tesseract-OCR\tesseract.exe`, aplikasi menemukannya otomatis.
   Lokasi lain: ubah `TESSERACT_CMD` di `config.py`.
3. Di folder ini jalankan:
   ```
   python -m pip install -r requirements.txt
   python app.py
   ```
4. Buka http://127.0.0.1:5000 di browser.

Linux: `sudo apt install tesseract-ocr`, lalu `pip install -r requirements.txt` dan `python app.py`.

Folder sebaiknya BUKAN di dalam OneDrive/Google Drive, karena folder `data` memuat foto dan data pribadi personil.

## Halaman sambutan
Aplikasi dibuka dengan halaman sambutan. Tekan "Masuk ke aplikasi" untuk memulai. Tidak ada akun, nama, atau kata sandi,
dan tidak ada basis data tambahan. Tombol "Keluar" di kanan atas menutup sesi dan kembali ke sambutan. Halaman aplikasi
tidak bisa dibuka langsung tanpa melewati sambutan. Ini penanda sesi, bukan pengamanan: aplikasi hanya aktif di komputer
Anda (127.0.0.1).

## Cara pakai
1. Unggah PDF (klik atau tarik berkasnya ke kotak unggah). Tunggu sekitar 1-2 menit; kereta di layar menunjukkan progres.
2. Baca status pada tiket di bagian atas, rangkaian gerbong (satu gerbong per tanggal; klik untuk melompat ke temuannya),
   dan daftar "Yang perlu diperbaiki atau dicek". Filter dengan tombol Semua / Wajib diperbaiki / Perlu dicek, atau klik
   salah satu dari empat kartu kriteria. Tombol "Daftar revisi" menghasilkan pesan untuk personil; tersedia juga CSV dan Cetak.
3. Bila tidak ada kesalahan otomatis, selesaikan Lembar cek cepat (lihat gambar, centang yang bermasalah), centang pernyataan
   konfirmasi, lalu klik "Konfirmasi dokumen 100% benar". PDF disalin ke `siap_upload/DAOP_8_Surabaya/<tahun-bulan>/`.
   (Unggah ke cloud KAI masih manual dari folder itu; integrasi menunggu info sistem cloud yang dipakai.)

## Yang diperiksa dan seberapa andal
| Kriteria | Pemeriksaan | Cara | Keandalan |
|---|---|---|---|
| 1 Smartcard | masa berlaku, kategori sesuai jabatan | OCR | Cukup; nama pada kartu dicek manual |
| 2 Jadwal | 1 halaman/hari lengkap, label kegiatan, format tanggal, bukti cuti, ada daftar hadir | Teks PDF + OCR | Tinggi untuk struktur; isi tulisan tangan daftar hadir dicek manual |
| 3 Foto | tanggal & hari pada timestamp, ada nama jalan, foto dipakai ulang antar hari | OCR + sidik jari gambar | Duplikat: tinggi. Tanggal/alamat: sedang (OCR gagal pada teks putih di latar terang, ditandai "perlu dicek"). Jam tidak dibaca |
| 4 Serah terima | ada, tidak dipakai ulang, ketajaman relatif | Analisis gambar | Rendah-sedang; tanggal tulisan tangan dicek manual lewat lembar cek cepat |

Tidak bisa diotomasi dan sengaja diserahkan ke manusia: foto benar-benar sedang bertugas (bukan selfie),
tanggal tulisan tangan pada serah terima, dan kecocokan daftar hadir dengan jadwal.

Tingkat: WAJIB DIPERBAIKI (kesalahan pasti) dan PERLU DICEK (indikasi; bisa false alarm OCR). INFO hanya catatan.

## Pengaturan
Semua ada di `config.py`: ambang duplikat, kata kunci wilayah, pemetaan jabatan ke kategori smartcard
(baru PPKA yang terkonfirmasi; isi PLR, PAP, dst. sesuai isi smartcard sebenarnya), peringatan masa berlaku.
Tampilan ada di `static/app.css` (warna logo: biru #231f5c, oranye #d96003) dan `templates/`.

## Uji dari terminal
`python run_sample.py file.pdf` menulis hasil ke `data/<nama>/result.json`.

## Batasan yang perlu diketahui
- Diuji pada 1 dokumen (PPKA, Juli 2026). Ambang batas perlu dikalibrasi dengan dokumen lain.
- Template PDF diasumsikan sama (halaman 1 smartcard, halaman 2 daftar hadir, lalu satu halaman per hari).
- Dokumen memuat data pribadi: jangan unggah folder `data/` ke repositori publik atau layanan eksternal.
