@echo off
setlocal
title Build Filee Classic - Windows 7 SP1 64-bit (.exe)
echo ============================================================================
echo  Memulai Build Filee Classic (Python 3.8.10 64-bit + PyQt5 5.15.9)
echo  Mode: Filee Classic UI + Full iLovePDF + Lossless + Win7 SP1 Safe
echo ============================================================================

if not exist ".venv_win7\Scripts\python.exe" (
    echo [ERROR] Jalankan build_win7_venv.bat untuk membuat lingkungan build terkunci.
    pause
    exit /b 1
)
set "PYTHON=.venv_win7\Scripts\python.exe"
"%PYTHON%" -c "import struct, sys; assert sys.version_info[:3] == (3, 8, 10) and struct.calcsize('P') == 8"
if errorlevel 1 (
    echo [ERROR] Build harus memakai Python 3.8.10 64-bit.
    pause
    exit /b 1
)

echo.
echo [1/3] Memastikan dependency khusus Windows 7 terpasang...
"%PYTHON%" -m pip check
if errorlevel 1 (
    echo [ERROR] Dependency build tidak konsisten dengan requirements-win7.lock.txt.
    pause
    exit /b 1
)
"%PYTHON%" -c "import cv2; assert cv2.__version__ == '4.6.0', cv2.__version__"
if errorlevel 1 (
    echo [ERROR] OpenCV bukan versi pin Windows 7 4.6.0.66.
    pause
    exit /b 1
)
"%PYTHON%" tools\collect_python_licenses.py
if errorlevel 1 exit /b 1

echo.
echo [2/3] Membersihkan folder build sebelumnya...
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist

echo.
echo [3/3] Mengompilasi menjadi folder aplikasi Filee_Win7 (--onedir)...
"%PYTHON%" -m PyInstaller --noconfirm --clean Filee_Win7.spec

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
