# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['installer/setup_wizard.py'],
    pathex=[],
    binaries=[],
    datas=[
        ('dist/Filee_Win7.exe', 'payload'),
        ('README.md', 'payload'),
        ('LICENSE', 'payload'),
        ('THIRD_PARTY_NOTICES.md', 'payload'),
        ('LICENSES', 'payload/LICENSES'),
        ('assets', 'assets'),
    ],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='Filee_Win7_Setup',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    version='version_info.txt',
    icon=['assets/filee.ico'],
    manifest='win7_compat.manifest',
)
