# -*- coding: utf-8 -*-
"""
Modular Archive Security, Secret Redaction, and 5-Status Archive Inspection Helpers.
Extracted from converters.py to keep core archive validation independently testable and maintainable.
Strictly Python 3.8 compatible.
"""

import os
import tarfile
import zipfile
import subprocess
import importlib.util

from .win7_compat import find_7zip, find_7zip_full, find_unrar
from .output_naming import inspect_multipart_archive


HAS_PY7ZR = importlib.util.find_spec("py7zr") is not None


def validate_safe_extract_member(abs_extract_dir, member_name):
    """
    Validates that an archive member path cannot escape abs_extract_dir (Zip-Slip guard).
    Raises RuntimeError on absolute paths, drive-letter prefixes, null bytes, or '..' escapes.
    """
    if not member_name or "\x00" in member_name:
        raise RuntimeError("Path arsip tidak aman (Zip-Slip): {0}".format(member_name))
    norm_raw = member_name.replace("\\", "/")
    if norm_raw.startswith("/") or norm_raw.startswith("//"):
        raise RuntimeError("Path arsip tidak aman (Zip-Slip): {0}".format(member_name))
    if len(norm_raw) >= 2 and norm_raw[1] == ":":
        raise RuntimeError("Path arsip tidak aman (Zip-Slip): {0}".format(member_name))
    parts = [p for p in norm_raw.split("/") if p]
    if any(p == ".." for p in parts):
        raise RuntimeError("Path arsip tidak aman (Zip-Slip): {0}".format(member_name))
    base_dir = os.path.abspath(abs_extract_dir)
    target_path = os.path.abspath(os.path.join(base_dir, *parts)) if parts else base_dir
    try:
        if os.path.commonpath([base_dir, target_path]) != base_dir:
            raise RuntimeError("Path arsip tidak aman (Zip-Slip): {0}".format(member_name))
    except ValueError:
        raise RuntimeError("Path arsip tidak aman (Zip-Slip): {0}".format(member_name))
    return target_path


def redact_secrets_text(text, secrets):
    """Masks any non-empty secret strings in process output or error messages."""
    if not text or not secrets:
        return text
    out = str(text)
    for sec in secrets:
        s = str(sec or "")
        if s:
            out = out.replace(s, "***")
    return out


def redact_secrets_bytes(raw_bytes, secrets):
    """Masks any non-empty secret values in raw stdout/stderr byte streams."""
    if not raw_bytes or not secrets:
        return raw_bytes
    out = bytes(raw_bytes)
    for sec in secrets:
        s = str(sec or "")
        if not s:
            continue
        for enc in ("utf-8", "cp1252"):
            try:
                b = s.encode(enc)
                if b:
                    out = out.replace(b, b"***")
            except Exception:
                pass
    return out


def inspect_archive_status(path, cfg, timeout_sec=6.0):
    """
    Safely inspects an archive (with DEVNULL stdin and hard timeout) to distinguish:
      - 'ok': readable unencrypted archive
      - 'encrypted': password-protected archive (headers or data encrypted)
      - 'missing_volumes': multipart archive with missing volume(s)
      - 'corrupt': damaged / truncated / invalid archive
      - 'unsupported_or_timeout': unsupported format, missing engine, or inspection timeout
    Never prompts interactively and never misclassifies corrupt/missing archives as encrypted.
    """
    abs_p = os.path.abspath(path)
    if not os.path.isfile(abs_p):
        return {"status": "corrupt", "detail": "File arsip tidak ditemukan.", "first_part": abs_p}

    mp_info = inspect_multipart_archive(abs_p)
    if mp_info["error"]:
        return {"status": "missing_volumes", "detail": mp_info["error"], "first_part": mp_info["first_part"]}

    target = mp_info["first_part"]
    ext = os.path.splitext(target)[1].lower()

    def _run_probe(cmd):
        startupinfo = None
        if os.name == "nt":
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            startupinfo=startupinfo,
        )
        try:
            out_b, err_b = proc.communicate(timeout=timeout_sec)
            return proc.returncode, (out_b + b"\n" + err_b).decode("utf-8", errors="ignore"), False
        except subprocess.TimeoutExpired:
            try:
                proc.terminate()
                proc.wait(timeout=1.0)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
            return -1, "", True

    def _classify_7z_output(rc, text, timed_out):
        if timed_out:
            return {"status": "unsupported_or_timeout", "detail": "Pemeriksaan arsip melebihi batas waktu.", "first_part": target}
        low = text.lower()
        if (
            "encrypted = +" in low
            or "enter password" in low
            or "wrong password" in low
            or "cannot open encrypted archive" in low
            or "can not open encrypted archive" in low
        ):
            return {"status": "encrypted", "detail": "Arsip dilindungi password.", "first_part": target}
        if rc == 0:
            return {"status": "ok", "detail": "", "first_part": target}
        if (
            "headers error" in low
            or "is not archive" in low
            or "cannot open the file as archive" in low
            or "can not open the file as archive" in low
            or "unexpected end of data" in low
            or "data error" in low
            or "crc failed" in low
        ):
            return {"status": "corrupt", "detail": "Arsip rusak atau format tidak valid.", "first_part": target}
        return {"status": "corrupt", "detail": "Gagal membaca arsip (kode {0}).".format(rc), "first_part": target}

    # 1. TAR family
    if ext in (".tar", ".gz", ".tgz", ".bz2", ".tbz2", ".xz", ".txz"):
        try:
            with tarfile.open(target, "r:*") as tf:
                tf.getmembers()
            return {"status": "ok", "detail": "", "first_part": target}
        except Exception:
            return {"status": "corrupt", "detail": "Arsip TAR rusak atau tidak valid.", "first_part": target}

    # 2. RAR / multipart RAR
    if ext == ".rar":
        unrar_exe = find_unrar(cfg)
        if unrar_exe and os.path.basename(unrar_exe).lower() != "winrar.exe":
            rc, txt, tout = _run_probe([unrar_exe, "lt", "-p-", target])
            if tout:
                return {"status": "unsupported_or_timeout", "detail": "Pemeriksaan arsip RAR melebihi batas waktu.", "first_part": target}
            low = txt.lower()
            if "encrypted" in low or "password" in low or "flags: encrypted" in low:
                return {"status": "encrypted", "detail": "Arsip RAR dilindungi password.", "first_part": target}
            if rc == 0:
                return {"status": "ok", "detail": "", "first_part": target}
            return {"status": "corrupt", "detail": "Arsip RAR rusak atau tidak valid.", "first_part": target}
        sz_full = find_7zip_full(cfg)
        if sz_full:
            rc, txt, tout = _run_probe([sz_full, "l", "-slt", "-y", target])
            return _classify_7z_output(rc, txt, tout)
        if unrar_exe:
            return {"status": "ok", "detail": "", "first_part": target}
        return {
            "status": "unsupported_or_timeout",
            "detail": "Ekstrak RAR membutuhkan WinRAR/UnRAR atau 7-Zip penuh (7z.exe + 7z.dll).",
            "first_part": target,
        }

    # 3. Single ZIP / CBZ (non-multipart)
    if ext in (".zip", ".cbz") and not mp_info["is_multipart"]:
        try:
            with zipfile.ZipFile(target, "r") as zf:
                for info in zf.infolist():
                    if info.flag_bits & 0x1:
                        return {"status": "encrypted", "detail": "Arsip ZIP dilindungi password.", "first_part": target}
            return {"status": "ok", "detail": "", "first_part": target}
        except zipfile.BadZipFile:
            sz = find_7zip(cfg)
            if sz:
                rc, txt, tout = _run_probe([sz, "l", "-slt", "-y", target])
                return _classify_7z_output(rc, txt, tout)
            return {"status": "corrupt", "detail": "Arsip ZIP rusak atau tidak valid.", "first_part": target}
        except Exception:
            return {"status": "corrupt", "detail": "Arsip ZIP rusak atau tidak dapat dibaca.", "first_part": target}

    # 4. 7z / Multipart numeric (.001) / Legacy ZIP split (.z01) / ISO
    if mp_info["is_multipart"] or ext in (".7z", ".001", ".z01", ".iso", ".dmg"):
        sz = find_7zip(cfg)
        if sz:
            rc, txt, tout = _run_probe([sz, "l", "-slt", "-y", target])
            return _classify_7z_output(rc, txt, tout)
        if ext == ".7z" and HAS_PY7ZR:
            try:
                import py7zr
                with py7zr.SevenZipFile(target, mode="r") as zf:
                    if zf.needs_password():
                        return {"status": "encrypted", "detail": "Arsip 7z dilindungi password.", "first_part": target}
                return {"status": "ok", "detail": "", "first_part": target}
            except Exception as exc:
                if "password" in str(exc).lower():
                    return {"status": "encrypted", "detail": "Arsip 7z dilindungi password.", "first_part": target}
                return {"status": "corrupt", "detail": "Arsip 7z rusak atau tidak valid.", "first_part": target}
        return {"status": "unsupported_or_timeout", "detail": "Format arsip ini membutuhkan 7-Zip CLI (7za.exe / 7z.exe).", "first_part": target}

    return {"status": "unsupported_or_timeout", "detail": "Format arsip tidak didukung: " + (ext or "(tanpa ekstensi)"), "first_part": target}
