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
| 7-Zip Extra | 26.06 x64 | LGPL with BSD notices and an unRAR restriction; see `LICENSES/7ZIP-EXTRA-LICENSE.txt` and `engines/7zip/License.txt`. |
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
| OpenCV | 4.6.0.66 | MIT; bundled third-party notices are copied from the wheel. |
| NumPy | 1.24.4 | BSD-3-Clause |
| qrcode | 7.4.2 | BSD |
| pyzstd | 0.15.10 | BSD-3-Clause |

The corresponding license and copyright files for these and the resolved Python dependencies are copied under `LICENSES/python/`. Their pinned versions are recorded in `requirements.txt`.

LibreOffice, Microsoft Office/WPS, WinRAR, and an external FFmpeg installation are not bundled by this build. They are discovered or selected from the user's system and remain under their own licenses.

FFmpeg is not bundled by the current build because the previous imageio-ffmpeg package contained a GPL-enabled executable whose exact corresponding-source packaging was not documented by this project. Video/audio tools use an FFmpeg executable supplied by the user, installed separately, or selected in Filee settings; that external executable has its own license terms.

## Corresponding source

The source for Filee Classic and its build scripts is published in this repository. For a binary release, use the matching source tag and the exact dependency pins in `requirements.txt`. Source for 7-Zip is available from [7-zip.org](https://www.7-zip.org/); Qt 5.15.2, PyMuPDF, PyQt, pdf2docx, and Python package sources are available from their upstream links and package indexes. The `LICENSES/python/` directory carries notices copied from the pinned build environment.

## Release note

The combined application's AGPL-3.0-only terms apply to this repository revision and future releases. The previously published v1.0.2 assets were released before this licensing update and are not retroactively relicensed by this file.
