# Third-party notices

Filee Classic is a combined application. Its root `LICENSE` applies AGPL-3.0-only to the application as distributed. The original Filee source attribution and MIT text are preserved in `LICENSES/FILEE-UPSTREAM-MIT.txt`.

The following components are part of the pinned Windows build. Their license texts and package notices are included under `LICENSES/`.

| Component | Pinned version | License / note |
| --- | ---: | --- |
| PyQt5 | 5.15.9 | GPL-3.0; see `LICENSES/GPL-3.0.txt` and `LICENSES/PYQT5-GPL3.txt`. [Source package](https://pypi.org/project/PyQt5/5.15.9/#files); PyQt also offers a separate commercial license. |
| Qt runtime (`PyQt5-Qt5`) | 5.15.2 | LGPL-3.0 and Qt component notices; see `LICENSES/LGPL-3.0.txt` and `LICENSES/QT-5.15.2-LICENSE.txt`. [Qt source archive](https://download.qt.io/archive/qt/5.15/5.15.2/). |
| PyQt5-sip | 12.11.1 | Riverbank SIP license; see `LICENSES/PYQT5-SIP-LICENSE.txt` and the copied package notices. |
| PyMuPDF / MuPDF | 1.22.5 | AGPL-3.0; see `LICENSES/PYMUPDF-COPYING.txt`. [Source package](https://pypi.org/project/PyMuPDF/1.22.5/); Artifex also offers a commercial license. |
| pdf2docx | 0.5.8 | GPL-3.0; see `LICENSES/PDF2DOCX-LICENSE.txt`. [Source package](https://pypi.org/project/pdf2docx/0.5.8/). This is the older pinned release, not a later release with different metadata. |
| 7-Zip Extra | 26.06 x64 | LGPL with BSD notices and an unRAR restriction; see `LICENSES/7ZIP-EXTRA-LICENSE.txt` and `engines/7zip/License.txt`. Exact source archives are linked on [7-Zip's download page](https://www.7-zip.org/download.html). |
| py7zr and codec modules | pinned in `requirements.txt` | LGPL and other package terms; see `LICENSES/PY7ZR-LICENSE.txt` and `LICENSES/python/`. |
| PyInstaller | 5.13.2 | GPL-2.0-or-later with its bootloader exception; see `LICENSES/PYINSTALLER-COPYING.txt`. |
| Python runtime | 3.8.10 x64 | PSF License; see `LICENSES/PYTHON-3.8.10-LICENSE.txt`. |

Other direct Python dependencies are:

| Component | Pinned version | Declared license |
| --- | ---: | --- |
| Pillow | 9.5.0 | HPND |
| pillow-heif | 0.13.1 | BSD-3-Clause |
| psd-tools | 1.9.28 | MIT |
| pywin32 | 306 | PSF |
| python-docx | 1.1.2 | MIT |
| OpenCV headless | 4.6.0.66 | MIT; required by pdf2docx. Its bundled third-party notices are copied from the wheel. The Windows wheel also contains an FFmpeg video I/O DLL under LGPL-2.1. |
| NumPy | 1.24.4 | BSD-3-Clause |
| qrcode | 7.4.2 | BSD |
| pyzstd | 0.15.10 | BSD-3-Clause |

The corresponding license and copyright files for the resolved Python build environment are copied under `LICENSES/python/`. The release environment is locked in `requirements-win7.lock.txt`; direct application dependencies are listed in `requirements.txt`.

LibreOffice, Microsoft Office/WPS, WinRAR, and the standalone FFmpeg executable used by Filee's media tools are not bundled by this build. They are discovered or selected from the user's system and remain under their own licenses.

The OpenCV wheel does bundle `opencv_videoio_ffmpeg460_64.dll`. OpenCV declares its bundled FFmpeg as LGPL-2.1. The DLL is pinned by OpenCV 4.6.0 at [opencv_3rdparty commit 65ec04d](https://github.com/opencv/opencv_3rdparty/tree/65ec04d4573dcdfa4531f0b9e67f35d8ffff873e/ffmpeg); the recorded FFmpeg library versions are libavcodec 58.134.100, libavformat 58.76.100, libavutil 56.70.100, and libswscale 5.9.100. The corresponding FFmpeg 4.4.2 source is available from [FFmpeg releases](https://ffmpeg.org/releases/ffmpeg-4.4.2.tar.xz), and the OpenCV adapter/build configuration is in [OpenCV 4.6.0's FFmpeg integration](https://github.com/opencv/opencv/blob/4.6.0/3rdparty/ffmpeg/ffmpeg.cmake). The LGPL text and OpenCV wheel's third-party notices are included under `LICENSES/python/`.

The previous `imageio-ffmpeg` package, which contained a GPL-enabled executable with undocumented corresponding-source packaging, is not in the lockfile or current build.

The v1.0.4 application payload excludes Microsoft Visual C++ and Universal CRT runtime DLLs. A compatible runtime must be installed separately from [Microsoft's official downloads](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist). Windows 7 SP1 may also require the Universal CRT update. The application will not start if required system runtime files are missing. See [Microsoft's redistribution guidance](https://learn.microsoft.com/en-us/cpp/windows/redistributing-visual-cpp-files).

## Corresponding source

Before distributing any new binary, publish its matching Filee Classic source and build scripts, and keep the source revision, dependency lock, and binary release aligned. Source for 7-Zip is available from [7-zip.org](https://www.7-zip.org/); Qt 5.15.2, PyMuPDF, PyQt, pdf2docx, and Python package sources are available from their upstream links and package indexes. The `LICENSES/python/` directory carries notices copied from the pinned build environment.

## Release note

The combined application's AGPL-3.0-only terms apply to this repository revision and future releases. The previously published v1.0.2 assets were released before this licensing update and are not retroactively relicensed by this file.
