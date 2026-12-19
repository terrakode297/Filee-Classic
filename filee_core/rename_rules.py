# -*- coding: utf-8 -*-
"""
Rename Rule Engine matched to Filee-main (OutputPathResolver + RenameToolViewModel).
Supports Base Name Patterns with tokens + sequential RenameStep transformations
and ready-made Recipes. Strictly Python 3.8 compatible.
"""

import re
import datetime

RENAME_STEP_KINDS = [
    ("replace", "Ganti teks (Find -> Replace)"),
    ("remove", "Hapus teks (Remove)"),
    ("prefix", "Tambah awalan (Prefix)"),
    ("suffix", "Tambah akhiran (Suffix)"),
    ("regex", "Ganti Regex (Pattern -> Replace)"),
    ("strip_spaces", "Ganti spasi menjadi '_'"),
    ("lower", "Huruf kecil semua (lowercase)"),
    ("upper", "Huruf besar semua (UPPERCASE)"),
    ("title", "Huruf Kapital Awal Kata"),
]

RENAME_TOKENS = [
    ("{name}", "Nama Asli"),
    ("{date}", "Tanggal (YYYY-MM-DD)"),
    ("{time}", "Jam (HHMMSS)"),
    ("{index}", "Nomor Urut"),
]

RENAME_RECIPES = [
    {
        "title": "Ganti spasi dengan underscore (_)",
        "example": "laporan bulanan -> laporan_bulanan",
        "step": {"kind": "strip_spaces", "find": "", "replace": ""},
    },
    {
        "title": "Tambah tanggal di akhir nama",
        "example": "foto -> foto_2026-12-15",
        "step": {"kind": "suffix", "find": "", "replace": "_{date}"},
    },
    {
        "title": "Tambah awalan 'hasil_'",
        "example": "dokumen -> hasil_dokumen",
        "step": {"kind": "prefix", "find": "", "replace": "hasil_"},
    },
    {
        "title": "Ubah ke huruf kecil semua",
        "example": "INVOICE_2026 -> invoice_2026",
        "step": {"kind": "lower", "find": "", "replace": ""},
    },
    {
        "title": "Hapus tanda kurung & isinya",
        "example": "file (1) -> file",
        "step": {"kind": "regex", "find": r"\s*\([^)]*\)", "replace": ""},
    },
    {
        "title": "Hapus semua angka",
        "example": "scan001 -> scan",
        "step": {"kind": "regex", "find": r"\d+", "replace": ""},
    },
    {
        "title": "Ganti tanda hubung '-' menjadi '_'",
        "example": "data-baru -> data_baru",
        "step": {"kind": "replace", "find": "-", "replace": "_"},
    },
]

_INVALID_WIN_CHARS = re.compile(r'[<>:"/\\|?*]+')


def _expand_tokens(text, orig_stem, orig_ext="", index=1):
    if not text:
        return ""
    now = datetime.datetime.now()
    rep = {
        "{name}": orig_stem,
        "{ext}": orig_ext.lstrip("."),
        "{date}": now.strftime("%Y-%m-%d"),
        "{time}": now.strftime("%H%M%S"),
        "{year}": now.strftime("%Y"),
        "{month}": now.strftime("%m"),
        "{day}": now.strftime("%d"),
        "{index}": "{0:03d}".format(max(1, int(index))),
    }
    out = text
    for k, v in rep.items():
        out = out.replace(k, v)
    return out


def apply_rename_rules(orig_stem, name_pattern="", steps=None, orig_ext="", index=1):
    """
    Applies Filee-style NamePattern tokens + sequential RenameStep rules
    to produce a sanitized filename stem (without extension).
    """
    base = _expand_tokens((name_pattern or "").strip(), orig_stem, orig_ext, index)
    name = base if base else orig_stem

    for st in (steps or []):
        kind = st.get("kind", "replace")
        find = st.get("find", "")
        repl = _expand_tokens(st.get("replace", ""), orig_stem, orig_ext, index)

        if kind == "replace" and find:
            pattern = re.compile(re.escape(find), re.IGNORECASE)
            name = pattern.sub(lambda _m: repl, name)
        elif kind == "remove" and find:
            pattern = re.compile(re.escape(find), re.IGNORECASE)
            name = pattern.sub("", name)
        elif kind == "prefix" and repl:
            name = repl + name
        elif kind == "suffix" and repl:
            name = name + repl
        elif kind == "regex" and find:
            try:
                name = re.sub(find, repl, name)
            except re.error:
                pass
        elif kind == "strip_spaces":
            name = re.sub(r"\s+", "_", name)
        elif kind == "lower":
            name = name.lower()
        elif kind == "upper":
            name = name.upper()
        elif kind == "title":
            name = name.title()

    cleaned = _INVALID_WIN_CHARS.sub("_", name).strip(" .")
    return cleaned if cleaned else orig_stem


def summarize_rename_rule(name_pattern="", steps=None):
    parts = []
    if (name_pattern or "").strip():
        parts.append("Pola: " + name_pattern.strip())
    if steps:
        parts.append("{0} langkah aturan".format(len(steps)))
    return ", ".join(parts) if parts else "Nama default (tanpa aturan tambahan)"
