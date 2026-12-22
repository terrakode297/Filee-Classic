# Filee Classic v1.0.2 — Windows 7 SP1 (64-bit) & Modern Windows

Filee Classic adalah aplikasi terpisah yang dikembangkan dari source code proyek sumber terbuka [KnifeLemon/Filee](https://github.com/KnifeLemon/Filee). Ini bukan aplikasi yang sama atau rilis resmi dari proyek asal. Antarmuka, fitur, alur kerja, installer, dan target kompatibilitasnya dikembangkan berbeda untuk **Windows 7 SP1 64-bit (x64)** serta Windows 10/11. Atribusi dan lisensi MIT sumber asal tetap disertakan.

## Pembaruan
Menu **Tentang → Periksa Pembaruan** membaca rilis stabil dari `Baihq297/Filee-Classic`. Lampirkan installer bernama `Filee_Classic_Setup.exe` pada GitHub Release; pengguna dapat menjalankannya untuk memperbarui instalasi tanpa uninstall.

## Mode Penyimpanan Data (Otomatis 2 Mode)
Filee Classic mendukung dua mode penyimpanan otomatis tanpa memindahkan atau menghapus data lama secara diam-diam:
- **Mode Instalasi (bawaan)**: menyimpan pengaturan, preset, riwayat, dan log di `%APPDATA%\Filee`.
- **Mode Portabel**: jika terdapat file penanda `portable.flag` di sebelah `Filee_Win7.exe`, Filee otomatis menyimpan data di folder `filee_data` di sebelah `Filee_Win7.exe` (cocok untuk USB/Deep Freeze). Jika folder portabel tidak dapat ditulis (read-only), Filee menampilkan peringatan secara eksplisit dan tidak diam-diam mengalihkan data ke folder lain.

## Fitur Utama
1. **Konversi Kualitas Penuh (Zero Quality Loss by Default)**:
   - **Gambar ↔ PDF**: Menggunakan PyMuPDF (`fitz`) untuk menyisipkan byte JPEG asli tanpa re-encode ulang dan stream PNG lossless pada resolusi piksel asli.
   - **PDF → JPG / PNG / TIFF / WEBP / Long PNG**: Default render **300 DPI** (dapat diatur hingga **600 DPI**), PNG lossless, TIFF deflate, dan JPG **98%** dengan chroma subsampling **4:4:4**.
   - **Alat PDF Lengkap**: Merge, Split visual/rentang, Rotate, Page Editor (urut/hapus/putar), Protect/Unlock, Watermark, Page Numbers, Repair, Compress (Lossless / Strong / Target Kustom), serta PDF → Word/XLSX/PPTX/HTML/MD/TXT.
   - **SVG → PDF**: Ekspor langsung ke **PDF Vektor** via `QPrinter`.
   - **Office**: Mendukung Microsoft Office / WPS Office (COM) dan LibreOffice (`soffice.exe` dengan profil terisolasi agar aman di Windows 7).
   - **Video / Audio (FFmpeg)**: Default HQ (`CRF 18`, Audio `320k`), Remux MP4/MKV, Audio Copy, dan Cut Clip lossless (`-c copy`).
   - **Arsip (7-Zip CLI Resmi + WinRAR)**: Dialog arsip ringkas dengan saran nama otomatis (tombol `Enter` langsung jalan), opsi lanjutan terlipat (Split Volume `10 MB` / `17 MiB` / `100 MB` / `700 MB` / `1,9 GB` / `3,8 GiB` / Kustom, Enkripsi AES-256, Level Kompresi, Struktur Folder anti-benturan, Mode Gabung vs Terpisah per item, dan Uji Integritas otomatis), deteksi bagian hilang pada ekstraksi multipart, serta perlindungan **Zip-Slip**. Paket CLI resmi **7-Zip Extra 26.06 (x64)** dibundle di `engines\7zip\` beserta `License.txt` (GNU LGPL) dan `VERSION_CHECKSUM.txt`; pembuatan RAR tetap membutuhkan WinRAR (`Rar.exe`).
   - **Kompresi Jujur & Kontrol Nama Output**: Pilihan **Prioritas Kualitas** vs **Prioritas Ukuran**, peringatan eksplisit bila rasterisasi PDF menghilangkan kemampuan pilih/cari teks, kontrol nama & folder hasil (termasuk Prefix/Suffix cepat, prefix nama folder induk, edit per file, dan deteksi konflik), serta laporan `Target vs Aktual` setelah kompresi.
2. **Donut Menu 2 Sisi & Pintasan Gaya PowerToys**:
   - Buka dengan seret-tahan (`Ctrl + Drag`), pintasan kustom gaya PowerToys, atau klik kanan Explorer *"Convert with Filee"*.
   - Tekan **Tab** atau putar roda mouse untuk membalik sisi depan/belakang Donut Menu.
3. **Tool Visual Interaktif**:
   - Crop Visual, Image Edit, Hide/Blur/Pixelate, Watermark, Upscale HD 2x/4x (OpenCV SIMD), PDF Page Editor, PDF Split Visual, Merge Order, Cut Clip Video/Audio, dan Kompresi Kustom.
4. **Watch Folders Aman & Anti-Loop**:
   - Mendukung jeda/aktifkan per aturan, filter ekstensi opsional, pengabaian file unduhan sementara (`.crdownload`, `.part`, `.tmp`, `.filee_part`), pengecekan kestabilan ukuran file sebelum diproses, anti-loop agar output Filee tidak diproses ulang, serta batas percobaan ulang (*retry*) saat gagal.
5. **Filee Connect (Berbagi QR Lokal dengan Token & PIN)**:
   - Server HTTP lokal dengan token sesi acak per sesi (`/s/<token>/`), opsi **PIN** akses, tombol rotasi token, pilihan cakupan ikatan (IP LAN saja secara bawaan), serta *auto-stop* otomatis setelah 15 menit tidak aktif.
6. **CLI, Antrean Job FIFO, Logging Rotasi & Pembatalan Aman**:
   - Mode baris perintah: `Filee_Win7.exe convert foto.png --to pdf`.
   - Jika konversi lain masih berjalan, pekerjaan baru otomatis masuk **antrean FIFO** dan berjalan berurutan (bisa dibersihkan dari menu Tray *"Bersihkan Antrean"*).
   - Proses konversi aktif dapat dibatalkan dengan aman dari menu Tray tanpa meninggalkan file parsial (`.filee_part`).
   - Log aktivitas & *crash* otomatis dicatat ke `filee.log` (rotasi 2 MB × 3 arsip) di folder data aktif dengan penyamaran otomatis token sesi, PIN, dan kata sandi.

## Spesifikasi Target, Pengujian & Cara Build
- **Target Arsitektur**: Windows 7 SP1 **64-bit (x64)** & Windows 10/11 64-bit.
- **Runtime**: Python **3.8.10 (64-bit)** + PyQt5 `5.15.9` (`PyQt5-Qt5==5.15.2` untuk kompatibilitas Win7).

### Menjalankan Seluruh Suite Uji Regresi
```bat
python tests\run_all_tests.py
```

### Langkah Build Bersih (Direkomendasikan)
1. Pasang **Python 3.8.10 (64-bit)**.
2. Jalankan `build_win7_venv.bat` untuk:
   - membuat lingkungan terisolasi `.venv_win7` dengan versi paket persis sesuai `requirements.txt`,
   - menjalankan seluruh suite uji otomatis (`tests\run_all_tests.py`),
   - membangun paket `--onedir` di `dist\Filee_Win7\Filee_Win7.exe`,
   - (opsional) membangun installer `dist\Filee_Classic_Setup.exe`, dan
   - menghasilkan checksum SHA-256 di `dist\SHA256SUMS.txt`.
3. Atau jalankan `build_exe.bat` langsung bila lingkungan Python 3.8.10 sudah siap.
   - Pada saat uninstall, pengaturan pengguna di `%APPDATA%\Filee` **tidak** dihapus secara otomatis kecuali pengguna mencentang opsi penghapusan data secara eksplisit.
