@echo off
setlocal
title Build Filee Classic v1.0.2 - Windows 7 SP1 64-bit (.exe)
echo ============================================================================
echo  Memulai Build Filee Classic v1.0.2 (Python 3.8.10 64-bit + PyQt5 5.15.9)
echo  Mode: Filee Classic UI + Full iLovePDF + Lossless + Win7 SP1 Safe
echo ============================================================================

python --version
if errorlevel 1 (
    echo [ERROR] Python 3.8.10 tidak ditemukan di PATH!
    pause
    exit /b 1
)

echo.
echo [1/3] Memastikan dependency khusus Windows 7 terpasang...
python -m pip install -r requirements.txt
if errorlevel 1 (
    echo [ERROR] Gagal menginstal requirements.txt.
    pause
    exit /b 1
)

echo.
echo [2/3] Membersihkan folder build sebelumnya...
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist
if exist Filee_Win7.spec del /f /q Filee_Win7.spec

echo.
echo [3/3] Mengompilasi menjadi folder aplikasi Filee_Win7 (--onedir)...
python -m PyInstaller ^
    --noconfirm ^
    --onedir ^
    --windowed ^
    --clean ^
    --name "Filee_Win7" ^
    --icon "assets\filee.ico" ^
    --version-file "version_info.txt" ^
    --manifest "win7_compat.manifest" ^
    --add-data "assets;assets" ^
    --add-data "engines\7zip;engines\7zip" ^
    --add-data "LICENSE;." ^
    --add-data "LICENSES;LICENSES" ^
    --add-data "THIRD_PARTY_NOTICES.md;." ^
    --hidden-import "PyQt5.QtSvg" ^
    --hidden-import "PyQt5.QtPrintSupport" ^
    --hidden-import "PyQt5.QtNetwork" ^
    --hidden-import "pillow_heif" ^
    --hidden-import "psd_tools" ^
    --hidden-import "fitz" ^
    --hidden-import "pdf2docx" ^
    --hidden-import "docx" ^
    --hidden-import "docx.shared" ^
    --hidden-import "cv2" ^
    --hidden-import "numpy" ^
    --hidden-import "qrcode" ^
    --collect-all "py7zr" ^
    --hidden-import "win32com.client" ^
    --hidden-import "pythoncom" ^
    --hidden-import "filee_core.win7_compat" ^
    --hidden-import "filee_core.logging_utils" ^
    --hidden-import "filee_core.archive_ops" ^
    --hidden-import "filee_core.output_naming" ^
    --hidden-import "filee_core.icons" ^
    --hidden-import "filee_core.i18n" ^
    --hidden-import "filee_core.profiles" ^
    --hidden-import "filee_core.converters" ^
    --hidden-import "filee_core.file_ops" ^
    --hidden-import "filee_core.tools_ui" ^
    --hidden-import "filee_core.donut_menu" ^
    --hidden-import "filee_core.toast" ^
    --hidden-import "filee_core.main_window" ^
    filee_win7.py

if errorlevel 1 (
    echo [ERROR] Kompilasi PyInstaller gagal!
    pause
    exit /b 1
)

echo.
echo ============================================================================
echo  BUILD BERHASIL!
echo  Folder aplikasi (--onedir) siap pakai ada di: dist\Filee_Win7\Filee_Win7.exe
echo  Untuk mode portabel, buat file kosong 'portable.flag' di sebelah Filee_Win7.exe.
echo ============================================================================
pause
