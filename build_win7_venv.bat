@echo off
setlocal
title Build Filee Classic (Clean Windows 7 SP1 x64 Pinned Venv)
echo ============================================================================
echo  Filee Classic v1.0.2 - Clean Windows 7 SP1 x64 Pinned Build (.venv_win7)
echo ============================================================================

set "PY38=C:\Users\baiha\AppData\Local\Programs\Python\Python38\python.exe"
if not exist "%PY38%" (
    for /f "delims=" %%P in ('where python 2^>nul') do set "PY38=%%P"
)
if not exist "%PY38%" (
    echo [ERROR] Python 3.8.10 x64 tidak ditemukan!
    exit /b 1
)
"%PY38%" -c "import struct, sys; assert sys.version_info[:3] == (3, 8, 10) and struct.calcsize('P') == 8"
if errorlevel 1 (
    echo [ERROR] Build harus memakai Python 3.8.10 64-bit.
    exit /b 1
)

echo [1/5] Membuat ulang venv bersih (.venv_win7) dengan Python 3.8...
if exist ".venv_win7\Scripts\python.exe" rmdir /s /q .venv_win7
"%PY38%" -m venv .venv_win7
if errorlevel 1 exit /b 1

echo [2/5] Memasang versi dependensi yang dipin khusus Windows 7 SP1 (requirements.txt)...
".venv_win7\Scripts\python.exe" -m pip install --upgrade "pip<24.1"
".venv_win7\Scripts\python.exe" -m pip install -r requirements-win7.lock.txt
if errorlevel 1 (
    echo [ERROR] Gagal memasang pin requirements.txt di .venv_win7!
    exit /b 1
)
".venv_win7\Scripts\python.exe" -m pip check
if errorlevel 1 exit /b 1
".venv_win7\Scripts\python.exe" -c "import cv2; assert cv2.__version__ == '4.6.0', cv2.__version__"
if errorlevel 1 (
    echo [ERROR] OpenCV is not the pinned Windows 7-compatible version 4.6.0.66!
    exit /b 1
)
".venv_win7\Scripts\python.exe" tools\collect_python_licenses.py
if errorlevel 1 exit /b 1

echo [3/5] Menjalankan seluruh suite uji regresi di .venv_win7...
set "QT_QPA_PLATFORM=offscreen"
".venv_win7\Scripts\python.exe" tests\run_all_tests.py
if errorlevel 1 (
    echo [ERROR] Suite uji gagal; build dibatalkan!
    exit /b 1
)

echo [4/5] Mem-build dist\Filee_Win7\Filee_Win7.exe dan dist\Filee_Classic_Setup.exe...
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist
".venv_win7\Scripts\python.exe" -m PyInstaller ^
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
    --hidden-import "filee_core.tools_ui" ^
    --hidden-import "filee_core.donut_menu" ^
    --hidden-import "filee_core.toast" ^
    --hidden-import "filee_core.main_window" ^
    filee_win7.py
if errorlevel 1 exit /b 1

call build_installer.bat
if errorlevel 1 exit /b 1

echo [5/5] Membuat checksum SHA-256 rilis di dist\SHA256SUMS.txt...
powershell -NoProfile -Command "$f1 = Get-FileHash 'dist\Filee_Classic_Setup.exe' -Algorithm SHA256; $f2 = Get-FileHash 'dist\Filee_Win7\Filee_Win7.exe' -Algorithm SHA256; @(\"$($f1.Hash.ToLower())  Filee_Classic_Setup.exe\", \"$($f2.Hash.ToLower())  Filee_Win7\Filee_Win7.exe\") | Set-Content -Encoding UTF8 'dist\SHA256SUMS.txt'"
echo.
echo [OK] Build bersih Windows 7 selesai! Cek dist\Filee_Classic_Setup.exe dan dist\SHA256SUMS.txt.
echo      Uji 1x pada PC/VM Windows 7 SP1 x64 asli sebelum publikasi rilis.
