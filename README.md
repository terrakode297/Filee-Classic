<div align="center">
  <img src="assets/filee.png" alt="Logo Filee Classic" width="96">
  <h1>Filee Classic</h1>
  <p><strong>Alat file serbaguna, berjalan lokal di Windows.</strong></p>
  <p>Konversi, edit, kompres, dan kelola file dari satu aplikasi.</p>

  <p>
    <a href="https://github.com/Baihq297/Filee-Classic/releases/latest"><img src="https://img.shields.io/github/v/release/Baihq297/Filee-Classic?label=Rilis" alt="Rilis terbaru"></a>
    <img src="https://img.shields.io/badge/Windows-7%20SP1%20%7C%2010%20%7C%2011-2563eb" alt="Windows 7 SP1, Windows 10, dan Windows 11">
    <img src="https://img.shields.io/badge/Arsitektur-64--bit-64748b" alt="64 bit">
    <a href="LICENSE"><img src="https://img.shields.io/badge/Lisensi-AGPL--3.0-blue" alt="Lisensi AGPL 3.0"></a>
  </p>

  <p>
    <a href="https://github.com/Baihq297/Filee-Classic/releases/latest">Unduh versi terbaru</a>
    · <a href="#fitur">Fitur</a>
    · <a href="#instalasi">Instalasi</a>
    · <a href="#kompatibilitas">Kompatibilitas</a>
  </p>
</div>

---

## Sekilas

Filee Classic adalah aplikasi Windows untuk pekerjaan PDF, gambar, dokumen, media, dan arsip. File diproses secara lokal; aplikasi tidak mengunggahnya ke layanan web.

> **Filee Classic adalah proyek turunan yang dikembangkan secara mandiri** dari source code terbuka [KnifeLemon/Filee](https://github.com/KnifeLemon/Filee). Ini bukan aplikasi yang sama atau rilis resmi dari proyek sumber. Atribusi dan teks MIT sumber tetap disertakan terpisah; lisensi aplikasi gabungan dijelaskan di bawah.

## Tampilan

<div align="center">
  <img src="docs/demo-filee-classic.gif" alt="Animasi pengenalan Filee Classic dan tampilan pemeriksaan pembaruan" width="900">
  <p><em>Animasi pengenalan Filee Classic.</em></p>
</div>

### Demo fitur

<div align="center">
  <img src="docs/demo-menu-donut.gif" alt="Animasi menu Donut Filee Classic untuk kategori gambar, PDF, dan video" width="49%">
  <img src="docs/demo-tools.gif" alt="Animasi Beranda, Folder Pantau, dan Mesin Konversi Filee Classic" width="49%">
</div>

<div align="center">
  <img src="docs/screenshots/filee-classic-about.png" alt="Tampilan Tentang Filee Classic dengan tombol periksa pembaruan" width="900">
  <p><em>Halaman Tentang menampilkan versi, target Windows, ringkasan fitur, dan pemeriksaan pembaruan.</em></p>
</div>

### Progres proses

<div align="center">
  <img src="docs/screenshots/progress-working.png" alt="Jendela proses menampilkan progres konversi sebesar 63 persen dan tombol batal" width="49%">
  <img src="docs/screenshots/progress-success.png" alt="Hasil proses berhasil dengan tombol buka folder dan tutup" width="49%">
</div>

## Unduh

| Paket | Untuk | Unduhan |
| --- | --- | --- |
| **Installer** | Instalasi Windows biasa dan pembaruan versi | [Filee_Classic_Setup.exe](https://github.com/Baihq297/Filee-Classic/releases/latest/download/Filee_Classic_Setup.exe) |
| **Portable** | Jalankan dari folder atau USB tanpa instalasi | [Filee_Win7_Portable_v1.0.4.zip](https://github.com/Baihq297/Filee-Classic/releases/latest/download/Filee_Win7_Portable_v1.0.4.zip) |
| **Checksum** | Verifikasi file unduhan | [SHA256SUMS.txt](https://github.com/Baihq297/Filee-Classic/releases/latest/download/SHA256SUMS.txt) |

Installer dapat dipakai untuk memperbarui instalasi yang ada tanpa uninstall. Pengaturan pengguna tetap tersimpan.

> **Prasyarat Windows:** Paket ini tidak menyertakan DLL runtime Microsoft. Pasang Visual C++ Redistributable x64 yang cocok dari [Microsoft](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist) sebelum menjalankan aplikasi. Windows 7 SP1 mungkin juga memerlukan pembaruan Universal CRT dari Microsoft Update Catalog.

## Fitur

### File dan gambar

- Konversi gambar, dokumen, media, dan arsip.
- Edit gambar: crop, resize, putar, balik, warna, blur, pixelate, anotasi, dan watermark.
- Kompres gambar dengan prioritas kualitas atau ukuran, serta pratinjau batch dan pemeriksaan benturan nama.
- Pemrosesan batch, antrean, riwayat, dan folder pantau dengan perlindungan agar hasil tidak diproses berulang.
- Progres langsung, pembatalan proses, status berhasil/gagal, dan tombol buka folder hasil.

### PDF dan dokumen

- Gabung, pisah, putar, susun, lindungi, buka kunci, beri watermark, dan kompres PDF.
- Ekspor PDF ke gambar dan format dokumen yang didukung.
- Konversi dokumen Office menggunakan Microsoft Office/WPS atau LibreOffice yang tersedia.

### Media dan alat lain

- Konversi serta potong video/audio memakai FFmpeg yang dipasang atau dipilih pengguna.
- Buat dan ekstrak arsip; tersedia enkripsi, pemecahan volume, serta pemeriksaan integritas.
- Menu Donut dua sisi, pintasan Explorer, CLI, berbagi QR lokal, dan pemeriksaan pembaruan.

## Instalasi

1. Unduh **Filee_Classic_Setup.exe** dari bagian [Rilis](https://github.com/Baihq297/Filee-Classic/releases/latest).
2. Jalankan installer dan ikuti petunjuknya.
3. Untuk versi portable, ekstrak ZIP lalu jalankan `Filee_Win7.exe`.

Pemeriksaan versi baru tersedia di **Tentang → Periksa Pembaruan**. Pembaruan installer mempertahankan pengaturan pengguna.

## Kompatibilitas

- **Target:** Windows 7 SP1 64-bit, Windows 10 64-bit, dan Windows 11 64-bit.
- **Build:** Python 3.8.10 64-bit dan PyQt5 dengan paket Qt untuk kompatibilitas Windows 7.
- Paket yang tersedia saat ini menargetkan sistem 64-bit.
- Pengguna melaporkan uji manual berhasil pada Windows 7 SP1. Versi runtime dan konfigurasi mesin uji tidak tercatat dalam audit ini.

## Bangun dari source

Siapkan Python 3.8.10 64-bit, lalu jalankan:

```bat
build_win7_venv.bat
```

Skrip membuat lingkungan virtual baru dari `requirements-win7.lock.txt`, menyalin notice lisensi dari paket yang terpasang, menjalankan suite tes, membangun paket, dan menghasilkan checksum. Jangan mengubah pin lock tanpa audit dan uji Windows yang sesuai. Untuk menjalankan tes saja:

```bat
python tests\run_all_tests.py
```

## Lisensi dan sumber

Source dan build Filee Classic dalam revisi ini dilisensikan di bawah **AGPL-3.0-only** karena dependensi runtime GPL/AGPL yang dibundel. Atribusi dan teks MIT dari [KnifeLemon/Filee](https://github.com/KnifeLemon/Filee) dipertahankan di [LICENSES/FILEE-UPSTREAM-MIT.txt](LICENSES/FILEE-UPSTREAM-MIT.txt). Notice komponen, lisensi yang dibundel, dan catatan sumber ada di [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

Ketentuan AGPL pada revisi ini berlaku untuk rilis berikutnya. Aset rilis v1.0.2 yang sudah diterbitkan sebelumnya tidak diubah secara retroaktif oleh pembaruan ini.
