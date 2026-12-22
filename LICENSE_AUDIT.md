# License and distribution audit

**Audit date:** 2026-12-22  
**Scope:** tracked source and assets, direct and resolved Python packages, build scripts/specifications, the PyInstaller output, bundled 7-Zip files, and the public GitHub release page.

## Findings and actions

| Priority | Finding | Action / status |
| --- | --- | --- |
| P0 | The public `v1.0.2` release page still describes that historical release as MIT, while the combined application in this source revision is AGPL-3.0-only. | **Newer release published.** The v1.0.3 source and binary were published with matching notices. The historical `v1.0.2` release was not edited or removed. The v1.0.4 release must include its matching source and notices. |
| P1 | `pdf2docx==0.5.8` requires OpenCV headless without an upper bound. A pre-existing build environment had OpenCV 4.6 and 5.1 at once and produced two FFmpeg DLLs. | **Fixed locally.** Pin `opencv-python-headless==4.6.0.66`, lock all resolved versions, rebuild in a fresh venv, and check the built output. The final audited output has one OpenCV FFmpeg DLL. |
| P1 | The primary `build_win7_venv.bat` omitted application and dependency license files from its payload. `build_exe.bat` also deleted the tracked PyInstaller spec. | **Fixed locally.** Both build routes now preserve/use the spec and include licenses/notices; installer creation checks that notices exist. |
| P1 | OpenCV 4.6's Windows wheel includes `opencv_videoio_ffmpeg460_64.dll` under LGPL-2.1, even though Filee's standalone FFmpeg engine is external. | **Documented locally.** The wheel notice, FFmpeg library versions, OpenCV pin, FFmpeg source, and OpenCV integration source are recorded in `THIRD_PARTY_NOTICES.md`. |
| P2 | The package needs Microsoft Visual C++ and Universal CRT runtime libraries. Microsoft restricts redistribution of its runtime files. | **Excluded from v1.0.4 payload.** Users must install a compatible runtime from Microsoft. The Windows 7 SP1 target may also need the Universal CRT update. The user reports the application worked in a manual Windows 7 SP1 test; exact runtime details were not recorded. |
| P2 | External Office/WPS, WinRAR, and user-supplied FFmpeg are discovered from the computer and are outside this bundle's license grant. | **Documented.** Their own terms apply to the user's installation. |

## Reviewed component groups

- Upstream Filee MIT attribution is kept verbatim in `LICENSES/FILEE-UPSTREAM-MIT.txt`; Filee Classic's combined application terms are stated separately in `LICENSE`.
- Direct and transitive Python versions are recorded in `requirements-win7.lock.txt`. `LICENSES/python/` is regenerated from the build environment by `tools/collect_python_licenses.py`.
- PyQt5, Qt, PyMuPDF, pdf2docx, PyInstaller, Python, and 7-Zip notices are included in the source and the application payload.
- The final PyInstaller output was checked for duplicate OpenCV FFmpeg binaries and for included license/notice files.
- The v1.0.4 PyInstaller spec excludes Microsoft Visual C++ and Universal CRT runtime DLLs; app startup still needs a compatible system runtime.
- Bundled visual assets were checked for repository presence and inclusion paths. This code audit cannot establish authorship or permission for any asset whose provenance is not recorded in the repository.

## Verification

- `tests/run_all_tests.py`: passed all repository suites (58, 8, and 5 tests, plus the remaining suites reported passed).
- Python syntax compilation for the license collector and affected Python modules: passed.
- `pip check` in the locked build environment: passed.
- PyInstaller build from the pinned Python 3.8.10 x64 environment: passed.
- The executable smoke launch encountered an already-running Filee instance and was forwarded to it, then exited with code 0. This does not count as an independent visual GUI startup test.
- Direct Windows 7 SP1 testing and installer compilation were not performed in this audit.
- After release, the user reported a successful manual test on Windows 7 SP1. This is user-reported and was not independently repeated in this audit environment.

This audit records repository and build findings; it is not a legal opinion and cannot guarantee that no future or third-party claim will arise. Re-audit whenever a dependency, bundled binary, asset, license, or release process changes.
