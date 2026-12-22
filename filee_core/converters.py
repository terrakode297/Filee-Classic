# -*- coding: utf-8 -*-
"""
Offline High-Fidelity / Lossless Conversion Engine for Windows 7 SP1.
Prioritizes ZERO quality degradation on format conversions (PDF, Images, SVG, Office, Media),
only reducing quality when an explicit Compress/Lite action is chosen.
Strictly Python 3.8 compatible.
"""

import os
import gc
import io
import hashlib
import codecs
import re
import csv
import time
import json
import html
import shutil
import tarfile
import zipfile
import tempfile
import threading
import importlib
import importlib.util
import subprocess
import xml.etree.ElementTree as ET

from PyQt5 import QtGui, QtCore
from PyQt5.QtCore import Qt, QThread, pyqtSignal, QSizeF
from PyQt5.QtGui import QPainter, QTextDocument, QFont


def _spec_exists(mod_name):
    try:
        return importlib.util.find_spec(mod_name) is not None
    except Exception:
        return False


class _LazyModuleProxy(object):
    """Loads heavy native modules (fitz, cv2, pdf2docx, psd_tools, py7zr) only on first real use."""
    def __init__(self, mod_name, attr_name=None):
        self._mod_name = mod_name
        self._attr_name = attr_name
        self._target = None

    def _load(self):
        if self._target is None:
            mod = importlib.import_module(self._mod_name)
            self._target = getattr(mod, self._attr_name) if self._attr_name else mod
        return self._target

    def __getattr__(self, name):
        return getattr(self._load(), name)

    def __call__(self, *args, **kwargs):
        return self._load()(*args, **kwargs)


_HEIF_REGISTERED = False


def _ensure_heif_registered():
    global _HEIF_REGISTERED
    if _HEIF_REGISTERED or not HAS_HEIF:
        return
    try:
        import pillow_heif
        pillow_heif.register_heif_opener()
        if hasattr(pillow_heif, "register_avif_opener"):
            pillow_heif.register_avif_opener()
        _HEIF_REGISTERED = True
    except Exception:
        pass


try:
    from PyQt5 import QtPrintSupport
    HAS_QTPRINT = True
except Exception:
    HAS_QTPRINT = False

try:
    from PyQt5 import QtSvg
    HAS_QTSVG = True
except Exception:
    HAS_QTSVG = False

try:
    from PIL import Image, ImageOps, ImageEnhance, ImageFilter
    HAS_PIL = True
except Exception:
    HAS_PIL = False

HAS_HEIF = _spec_exists("pillow_heif")
HAS_PSD = _spec_exists("psd_tools")
HAS_FITZ = _spec_exists("fitz")
HAS_PY7ZR = _spec_exists("py7zr")
HAS_PDF2DOCX = _spec_exists("pdf2docx")
HAS_PYTHON_DOCX = _spec_exists("docx")

PSDImage = _LazyModuleProxy("psd_tools", "PSDImage")
fitz = _LazyModuleProxy("fitz")
py7zr = _LazyModuleProxy("py7zr")
Pdf2DocxConverter = _LazyModuleProxy("pdf2docx", "Converter")
python_docx = _LazyModuleProxy("docx")
DocxInches = _LazyModuleProxy("docx.shared", "Inches")

from .win7_compat import find_ffmpeg, find_soffice, find_7zip, find_7zip_full, find_rar, find_unrar, find_office_com_engines
from .output_naming import (
    inspect_multipart_archive,
    sanitize_filename_stem,
    suggest_output_stem,
    find_existing_archive_family,
    find_safe_archive_stem,
)
from .archive_ops import (
    validate_safe_extract_member,
    redact_secrets_text,
    redact_secrets_bytes,
    inspect_archive_status,
)
from .logging_utils import get_logger
from .profiles import (
    HEIC_EXTS, PSD_EXTS, SVG_EXTS, PDF_EXTS, ALL_IMAGE_EXTS,
    DOC_EXTS, SHEET_EXTS, PRES_EXTS,
)


def get_engine_status(cfg):
    """Returns dict of available built-in and external engines for the UI."""
    com_eng = find_office_com_engines()
    has_com = any(bool(v) for v in com_eng.values())
    return {
        "Pillow (Gambar)": HAS_PIL,
        "PyMuPDF (PDF Lossless)": HAS_FITZ,
        "pdf2docx (PDF -> Word HQ)": HAS_PDF2DOCX,
        "pillow-heif (HEIC/HEIF)": HAS_HEIF,
        "psd-tools (PSD/PSB)": HAS_PSD,
        "PyQt5.QtSvg (Vektor SVG)": HAS_QTSVG,
        "QtPrintSupport (Vector PDF)": HAS_QTPRINT,
        "FFmpeg (Video/Audio)": bool(find_ffmpeg(cfg)),
        "7-Zip (Arsip .7z)": bool(find_7zip(cfg)) or HAS_PY7ZR,
        "WinRAR (Buat & Ekstrak RAR)": bool(find_rar(cfg)),
        "MS Office / WPS (COM)": has_com,
        "LibreOffice (Office HQ)": bool(find_soffice(cfg)),
    }


def image_compression_extension(path, smart=False, image=None):
    ext = os.path.splitext(path)[1].lower()
    if ext in (".gif", ".png", ".webp") or (not smart and ext in (".jpg", ".jpeg")):
        return ext
    if image is not None:
        return ext if getattr(image, "is_animated", False) else ".jpg"
    if HAS_PIL and ext not in (".jpg", ".jpeg"):
        try:
            with Image.open(path) as source:
                if getattr(source, "is_animated", False):
                    return ext
        except (OSError, ValueError):
            pass
    return ".jpg"


def _output_path_key(path):
    return os.path.normcase(os.path.realpath(os.path.abspath(path)))


def get_unique_output_path(base_dir, stem, ext, overwrite=False, protected_paths=()):
    if ext and not ext.startswith("."):
        ext = "." + ext
    idx = 0
    while True:
        suffix = "_{0}".format(idx) if idx else ""
        candidate = os.path.join(base_dir, stem + suffix + ext)
        if ((not protected_paths or _output_path_key(candidate) not in protected_paths)
                and ((overwrite and not idx) or not os.path.lexists(candidate))):
            return candidate
        idx += 1


def resolve_out_dir(src_path, cfg):
    if cfg.get("output_mode") == "custom_folder":
        cdir = cfg.get("custom_output_dir", "").strip()
        if cdir and os.path.isdir(cdir):
            return cdir
    return os.path.dirname(os.path.abspath(src_path))


# Actions whose top-level output can be named without running an external engine.
_BATCH_FIXED_OUTPUTS = {
    "img_jpg": ("", ".jpg"), "img_png": ("", ".png"), "img_webp": ("", ".webp"),
    "img_gif": ("", ".gif"), "img_trace_svg": ("", ".svg"), "img_tiff": ("", ".tiff"),
    "img_bmp": ("", ".bmp"), "img_ico": ("", ".ico"), "img_icns": ("", ".icns"),
    "pdf_long_image": ("_long", ".png"), "pdf_to_cbz": ("", ".cbz"),
    "pdf_to_txt": ("", ".txt"), "pdf_to_md": ("", ".md"), "pdf_to_html": ("", ".html"),
    "pdf_extract_images": ("_images", ""),
    "file_sha256": ("", ".sha256"),
    "pdf_to_xlsx": ("", ".xlsx"), "pdf_to_pptx": ("", ".pptx"), "pdf_to_docx": ("", ".docx"),
    "pdf_protect": ("_locked", ".pdf"), "pdf_unlock": ("_unlocked", ".pdf"),
    "pdf_watermark": ("_watermark", ".pdf"), "pdf_page_numbers": ("_numbered", ".pdf"),
    "pdf_repair": ("_repaired", ".pdf"), "pdf_rotate_left": ("_left", ".pdf"),
    "pdf_rotate_right": ("_right", ".pdf"), "text_to_pdf": ("", ".pdf"),
    "text_to_html": ("", ".html"), "text_to_utf8": ("_utf8", ".txt"), "text_to_md": ("", ".md"),
    "media_mp4": ("", ".mp4"), "media_remux_mp4": ("_remux", ".mp4"), "media_mov": ("", ".mov"),
    "media_mkv": ("", ".mkv"), "media_mp4_720": ("_720p", ".mp4"), "media_comp": ("_compressed", ".mp4"),
    "media_gif": ("", ".gif"), "media_audio_copy": ("_audio", ".mka"), "media_mp3": ("", ".mp3"),
    "media_mp3_128": ("_128k", ".mp3"), "media_wav": ("", ".wav"), "media_flac": ("", ".flac"),
    "media_m4a": ("", ".m4a"), "media_ogg": ("", ".ogg"), "media_opus": ("", ".opus"),
    "data_json": ("", ".json"), "data_json_min": (".min", ".json"), "data_yaml": ("", ".yaml"),
    "data_xml": ("", ".xml"), "data_csv": ("", ".csv"), "data_html": ("", ".html"),
}
_BATCH_GROUPED = {
    "tar_gz_pack": ("", ".tar.gz", "Filee_Archive"), "tar_pack": ("", ".tar", "Filee_Archive"),
    "pdf_merge": ("_merged", ".pdf", "Filee_Output"), "pdf_merge_order": ("_merged", ".pdf", "Filee_Output"),
    "img_pdf": ("_combined", ".pdf", "Filee_Output"),
    "img_merge_pdf_order": ("_combined", ".pdf", "Filee_Output"),
    "img_merge_vertical": ("_merged", ".png", "Filee_Output"), "img_merge_jpg": ("_merged", ".jpg", "Filee_Output"),
    "text_merge": ("_merged", ".txt", "Filee_Output"),
    "media_merge_video": ("_merged", "", "Filee_Output"),
    "media_merge_audio": ("_merged", "", "Filee_Output"),
}
_BATCH_ARCHIVES = {"zip_pack": ".zip", "sevenz_pack": ".7z", "rar_pack": ".rar"}


def _conversion_stem(path, stem_map):
    original = os.path.splitext(os.path.basename(path))[0]
    mapped = stem_map.get(os.path.abspath(path), "")
    custom = bool(mapped and str(mapped).strip())
    return sanitize_filename_stem(mapped, fallback=original) if custom else original, custom


def _archive_extract_stem(stem, multipart):
    if not multipart["is_multipart"]:
        return stem
    name = os.path.basename(multipart["first_part"])
    name = re.sub(r"\.(7z|zip)\.\d{3}$", "", name, flags=re.IGNORECASE)
    name = re.sub(r"\.part\d+\.rar$", "", name, flags=re.IGNORECASE)
    name = re.sub(r"\.\d{3}$", "", name)
    return sanitize_filename_stem(name, fallback=stem)


def _batch_file_targets(path, action, stem, custom):
    ext = os.path.splitext(path)[1].lower()
    if action == "file_sha256":
        return [(os.path.basename(path), ".sha256")]
    if action in ("img_half_size", "img_watermark", "img_upscale_2x", "img_upscale_4x"):
        suffix = {"img_half_size": "_50", "img_watermark": "_watermark",
                  "img_upscale_2x": "_2x", "img_upscale_4x": "_4x"}[action]
        return [(stem + suffix, ext if ext in (".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tiff") else ".png")]
    if action == "img_grayscale":
        return [(stem + "_gray", ext if ext in (".jpg", ".jpeg", ".png", ".webp") else ".png")]
    if action == "strip_metadata":
        return [(stem + "_clean", ext if ext in (".jpg", ".jpeg", ".png", ".webp", ".pdf") else ".png")]
    if action in ("media_mute", "media_strip_meta", "media_clip"):
        return [(stem + {"media_mute": "_muted", "media_strip_meta": "_clean", "media_clip": "_clip"}[action], ext)]
    if action in ("zip_extract", "archive_extract"):
        multipart = inspect_multipart_archive(path)
        if multipart["error"]:
            raise ValueError(multipart["error"])
        return [(_archive_extract_stem(stem, multipart), "")]
    fixed = _BATCH_FIXED_OUTPUTS.get(action)
    if fixed:
        return [(stem + fixed[0], fixed[1])]
    if action in ("svg_pdf", "svg_png", "svg_jpg", "svg_webp", "svg_ico", "svg_tiff", "svg_bmp", "svg_icns"):
        return [(stem, "." + action[4:])]
    if action in ("img_compress_smart", "img_compress_custom"):
        smart = action == "img_compress_smart"
        return [(stem if custom else stem + ("_compressed" if smart else "_custom"),
                 image_compression_extension(path, smart=smart))]
    compression = {"pdf_compress": ("_compressed", ".pdf"), "pdf_compress_strong": ("_compact", ".pdf"),
                   "pdf_compress_custom": ("_custom", ".pdf"), "img_jpg_comp": ("_70", ".jpg")}
    if action in compression:
        suffix, extension = compression[action]
        return [(stem if custom else stem + suffix, extension)]
    if action in ("pdf_to_png", "pdf_to_jpg", "pdf_to_tiff", "pdf_to_webp") and HAS_FITZ:
        with fitz.open(path) as doc:
            if doc.needs_pass or len(doc) > 5000:
                return None
            return [("{0}_page_{1:03d}".format(stem, i + 1), "." + action[7:]) for i in range(len(doc))]
    return None


def batch_preview(files, action, cfg, extra=None):
    """Build a read-only plan. Leave engine-dependent output explicitly unresolved."""
    extra = extra or {}
    overwrite = bool(cfg.get("overwrite_existing", False))
    custom_dir = str(extra.get("output_dir", "") or "").strip()
    stem_map = dict(extra.get("stem_map", {}) or {})
    protected = {_output_path_key(path) for path in files}
    used = set()
    requested_before = set()
    rows = []

    def directory(path):
        return custom_dir if os.path.isdir(custom_dir) else resolve_out_dir(path, cfg)

    def row(source, destination="", status="ready", detail="Siap", files_on_disk=(), requested=""):
        signatures = []
        for existing in files_on_disk:
            try:
                st = os.stat(existing)
                signatures.append((existing, st.st_size, st.st_mtime_ns))
            except OSError:
                signatures.append((existing, None, None))
        rows.append(dict(source=source, destination=destination, status=status, detail=detail,
                         requested=requested, signatures=tuple(signatures)))

    def plan(source, folder, stem, ext, archive=False):
        requested = os.path.join(folder, stem + ext)
        key = _output_path_key(requested)
        occupied = (find_existing_archive_family(folder, stem, ext) if archive else
                    ([requested] if os.path.lexists(requested) else []))
        protected_hit = key in protected or any(_output_path_key(path) in protected for path in occupied)
        batch_hit = key in used or key in requested_before
        requested_before.add(key)
        may_replace = overwrite and not protected_hit and not batch_hit and not os.path.isdir(requested) and bool(ext)
        blocked = protected | used
        if archive and not may_replace:
            chosen = find_safe_archive_stem(folder, stem, ext)
            sequence = 1
            while _output_path_key(os.path.join(folder, chosen + ext)) in blocked:
                chosen = find_safe_archive_stem(folder, "{0}_{1}".format(stem, sequence), ext)
                sequence += 1
            destination = os.path.join(folder, chosen + ext)
        else:
            destination = get_unique_output_path(folder, stem, ext, may_replace, blocked)
        used.add(_output_path_key(destination))
        if destination != requested:
            status, detail = "renamed", ("File sumber dilindungi" if protected_hit else
                                           "Nama sama dalam batch" if batch_hit else "Nama sudah dipakai")
        elif occupied:
            status, detail = "replace", "File yang ada akan diganti"
        else:
            status, detail = "ready", "Siap"
        if archive and extra.get("split_bytes"):
            detail += " · dapat terbagi menjadi beberapa volume"
        row(source, destination, status, detail, occupied, requested)

    missing = {path for path in files if not os.path.exists(path)}
    for path in files:
        if path in missing:
            row(path, status="blocked", detail="File sumber tidak ditemukan")
    if action in _BATCH_GROUPED or (action in _BATCH_ARCHIVES and extra.get("archive_mode") != "separate"):
        suffix, ext, fallback = _BATCH_GROUPED.get(action, ("", _BATCH_ARCHIVES.get(action), "Filee_Archive"))
        stem = str(extra.get("output_stem") or "").strip() or suggest_output_stem(files, suffix, fallback)
        if files:
            if action in ("media_merge_video", "media_merge_audio"):
                ext = os.path.splitext(files[0])[1].lower()
            plan(tuple(files), directory(files[0]), sanitize_filename_stem(stem, fallback=fallback), ext,
                 archive=action in _BATCH_ARCHIVES)
        return rows

    for path in files:
        if path in missing:
            continue
        if action in _BATCH_ARCHIVES:
            name = os.path.basename(os.path.normpath(path))
            base = name if os.path.isdir(path) else os.path.splitext(name)[0]
            stem = sanitize_filename_stem(stem_map.get(os.path.abspath(path), base), fallback="Filee_Archive")
            plan(path, directory(path), stem, _BATCH_ARCHIVES[action], archive=True)
            continue
        stem, custom = _conversion_stem(path, stem_map)
        try:
            targets = _batch_file_targets(path, action, stem, custom)
        except (OSError, RuntimeError, ValueError):
            targets = None
        if not targets:
            row(path, directory(path), "dynamic", "Nama hasil ditentukan saat proses")
            continue
        for out_stem, ext in targets:
            plan(path, directory(path), out_stem, ext)
    return rows


def read_text_smart(path):
    """Reads text with automatic encoding detection (UTF-8, BOM, CP1252, CP949, Latin-1)."""
    with open(path, "rb") as f:
        raw = f.read()
    # UTF-16/32 without a BOM can silently decode unrelated legacy bytes.
    if raw.startswith((codecs.BOM_UTF32_LE, codecs.BOM_UTF32_BE)):
        return raw.decode("utf-32")
    if raw.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return raw.decode("utf-16")
    if raw.startswith(codecs.BOM_UTF8):
        return raw.decode("utf-8-sig")
    for encoding in ("utf-8", "cp1252", "cp949", "shift_jis"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1")


# ---------------------------------------------------------------------------
# PURE-PYTHON HELPERS (DOCX/PPTX/XLSX, DATA, SUBTITLES)
# ---------------------------------------------------------------------------
def extract_docx_text(path):
    texts = []
    with zipfile.ZipFile(path, "r") as zf:
        if "word/document.xml" not in zf.namelist():
            return ""
        root = ET.fromstring(zf.read("word/document.xml"))
        ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
        for p in root.findall(".//w:p", ns):
            parts = [t.text for t in p.findall(".//w:t", ns) if t.text]
            if parts:
                texts.append("".join(parts))
    return "\n".join(texts)


def extract_pptx_text(path):
    slides = []
    with zipfile.ZipFile(path, "r") as zf:
        slide_names = sorted(
            [n for n in zf.namelist() if re.match(r"ppt/slides/slide\d+\.xml$", n)],
            key=lambda s: int(re.findall(r"\d+", s)[-1])
        )
        ns = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main"}
        for idx, sname in enumerate(slide_names, 1):
            root = ET.fromstring(zf.read(sname))
            lines = [t.text for t in root.findall(".//a:t", ns) if t.text]
            slides.append("--- Slide {0} ---\n{1}".format(idx, "\n".join(lines)))
    return "\n\n".join(slides)


def read_xlsx_rows(path):
    """Pure-Python XLSX reader (first worksheet) without requiring openpyxl."""
    with zipfile.ZipFile(path, "r") as zf:
        shared = []
        if "xl/sharedStrings.xml" in zf.namelist():
            sroot = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in sroot.iter():
                if si.tag.endswith("}si") or si.tag == "si":
                    txt = "".join(t.text or "" for t in si.iter() if t.tag.endswith("}t") or t.tag == "t")
                    shared.append(txt)
        sheet_names = sorted([n for n in zf.namelist() if re.match(r"xl/worksheets/sheet\d+\.xml$", n)])
        if not sheet_names:
            return []
        root = ET.fromstring(zf.read(sheet_names[0]))
        rows = []
        for row_el in root.iter():
            if not (row_el.tag.endswith("}row") or row_el.tag == "row"):
                continue
            row_vals = []
            for c in row_el:
                if not (c.tag.endswith("}c") or c.tag == "c"):
                    continue
                ctype = c.attrib.get("t", "")
                val = ""
                for child in c:
                    if child.tag.endswith("}v") or child.tag == "v":
                        val = child.text or ""
                    elif child.tag.endswith("}is") or child.tag == "is":
                        val = "".join(t.text or "" for t in child.iter() if t.tag.endswith("}t") or t.tag == "t")
                if ctype == "s" and val.isdigit() and int(val) < len(shared):
                    val = shared[int(val)]
                row_vals.append(val)
            rows.append(row_vals)
        return rows


def read_table_rows(path):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        txt = read_text_smart(path)
        return list(csv.reader(io.StringIO(txt)))
    elif ext == ".tsv":
        txt = read_text_smart(path)
        return list(csv.reader(io.StringIO(txt), delimiter="\t"))
    elif ext in (".xlsx", ".xlsm"):
        return read_xlsx_rows(path)
    return []


def write_docx_from_text(text_content, out_path):
    """Pure-Python minimal valid DOCX generator (zero external dependencies)."""
    paras = []
    for line in text_content.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        paras.append("<w:p><w:r><w:t xml:space=\"preserve\">{0}</w:t></w:r></w:p>".format(html.escape(line)))
    doc_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        '<w:body>{0}<w:sectPr/></w:body></w:document>'
    ).format("".join(paras))
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        '</Types>'
    )
    rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
        '</Relationships>'
    )
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", rels)
        zf.writestr("word/document.xml", doc_xml)


def _col_letter(idx):
    s = ""
    n = idx + 1
    while n > 0:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


def write_xlsx_from_rows(rows, out_path):
    """Pure-Python minimal valid XLSX generator using inline strings."""
    row_xmls = []
    for r_idx, row in enumerate(rows, 1):
        cells = []
        for c_idx, val in enumerate(row):
            ref = "{0}{1}".format(_col_letter(c_idx), r_idx)
            sval = "" if val is None else str(val)
            cells.append('<c r="{0}" t="inlineStr"><is><t xml:space="preserve">{1}</t></is></c>'.format(ref, html.escape(sval)))
        row_xmls.append('<row r="{0}">{1}</row>'.format(r_idx, "".join(cells)))
    sheet_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<sheetData>{0}</sheetData></worksheet>'
    ).format("".join(row_xmls))
    wb_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        '<sheets><sheet name="Sheet1" sheetId="1" r:id="rId1"/></sheets></workbook>'
    )
    wb_rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
        '</Relationships>'
    )
    rels = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
        '</Relationships>'
    )
    content_types = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        '</Types>'
    )
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", rels)
        zf.writestr("xl/workbook.xml", wb_xml)
        zf.writestr("xl/_rels/workbook.xml.rels", wb_rels)
        zf.writestr("xl/worksheets/sheet1.xml", sheet_xml)


def write_pptx_from_images(slide_items, out_path):
    """
    Pure-Python valid PPTX generator embedding high-resolution PNG page images
    as full-bleed slides matching the first page aspect ratio.
    slide_items: list of (png_bytes, width_px, height_px)
    """
    if not slide_items:
        return
    _, w0, h0 = slide_items[0]
    slide_cx = 12192000  # 13.333 in (widescreen base) or scaled height
    slide_cy = max(1800000, int(round(slide_cx * (float(h0) / max(1, w0)))))
    if slide_cy > 12192000:
        slide_cy = 9144000
        slide_cx = max(1800000, int(round(slide_cy * (float(w0) / max(1, h0)))))

    ct_slides = []
    prs_sld_ids = []
    prs_rels = [
        '<Relationship Id="rIdMaster1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="slideMasters/slideMaster1.xml"/>'
    ]

    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for idx, (png_bytes, w_px, h_px) in enumerate(slide_items, 1):
            img_name = "slide{0}.png".format(idx)
            zf.writestr("ppt/media/" + img_name, png_bytes)

            slide_xml = (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<p:sld xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
                'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
                'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
                '<p:cSld><p:spTree>'
                '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
                '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/>'
                '<a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
                '<p:pic>'
                '<p:nvPicPr><p:cNvPr id="2" name="Page {0}"/><p:cNvPicPr/><p:nvPr/></p:nvPicPr>'
                '<p:blipFill><a:blip r:embed="rIdImg"/><a:stretch><a:fillRect/></a:stretch></p:blipFill>'
                '<p:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{1}" cy="{2}"/></a:xfrm>'
                '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr>'
                '</p:pic>'
                '</p:spTree></p:cSld>'
                '<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr>'
                '</p:sld>'
            ).format(idx, slide_cx, slide_cy)
            zf.writestr("ppt/slides/slide{0}.xml".format(idx), slide_xml)

            s_rels = (
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                '<Relationship Id="rIdLayout" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>'
                '<Relationship Id="rIdImg" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="../media/{0}"/>'
                '</Relationships>'
            ).format(img_name)
            zf.writestr("ppt/slides/_rels/slide{0}.xml.rels".format(idx), s_rels)

            rid = "rIdSlide{0}".format(idx)
            sid = 255 + idx
            prs_sld_ids.append('<p:sldId id="{0}" r:id="{1}"/>'.format(sid, rid))
            prs_rels.append(
                '<Relationship Id="{0}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="slides/slide{1}.xml"/>'.format(rid, idx)
            )
            ct_slides.append(
                '<Override PartName="/ppt/slides/slide{0}.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>'.format(idx)
            )

        layout_xml = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<p:sldLayout xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
            'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" type="blank">'
            '<p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
            '<p:grpSpPr/></p:spTree></p:cSld></p:sldLayout>'
        )
        zf.writestr("ppt/slideLayouts/slideLayout1.xml", layout_xml)
        zf.writestr(
            "ppt/slideLayouts/_rels/slideLayout1.xml.rels",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="../slideMasters/slideMaster1.xml"/>'
            '</Relationships>'
        )

        master_xml = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<p:sldMaster xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
            'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
            '<p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
            '<p:grpSpPr/></p:spTree></p:cSld>'
            '<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>'
            '<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst>'
            '</p:sldMaster>'
        )
        zf.writestr("ppt/slideMasters/slideMaster1.xml", master_xml)
        zf.writestr(
            "ppt/slideMasters/_rels/slideMaster1.xml.rels",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>'
            '</Relationships>'
        )

        prs_xml = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<p:presentation xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
            'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
            '<p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rIdMaster1"/></p:sldMasterIdLst>'
            '<p:sldIdLst>{0}</p:sldIdLst>'
            '<p:sldSz cx="{1}" cy="{2}" type="custom"/>'
            '<p:notesSz cx="{2}" cy="{1}"/>'
            '</p:presentation>'
        ).format("".join(prs_sld_ids), slide_cx, slide_cy)
        zf.writestr("ppt/presentation.xml", prs_xml)
        zf.writestr(
            "ppt/_rels/presentation.xml.rels",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            + "".join(prs_rels) + "</Relationships>"
        )
        zf.writestr(
            "_rels/.rels",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="ppt/presentation.xml"/>'
            '</Relationships>'
        )
        zf.writestr(
            "[Content_Types].xml",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Default Extension="png" ContentType="image/png"/>'
            '<Override PartName="/ppt/presentation.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/>'
            '<Override PartName="/ppt/slideMasters/slideMaster1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideMaster+xml"/>'
            '<Override PartName="/ppt/slideLayouts/slideLayout1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml"/>'
            + "".join(ct_slides) + "</Types>"
        )


def parse_simple_kv(raw_txt):
    """Lightweight pure-Python key-value parser for simple YAML/TOML/INI files."""
    data = {}
    for line in raw_txt.splitlines():
        s = line.strip()
        if not s or s.startswith("#") or s.startswith("["):
            continue
        sep = ":" if ":" in s and ("=" not in s or s.index(":") < s.index("=")) else ("=" if "=" in s else None)
        if sep:
            k, v = s.split(sep, 1)
            k = k.strip().strip('"').strip("'")
            v = v.strip().strip('"').strip("'")
            data[k] = v
    return data if data else {"content": raw_txt}


def dump_simple_yaml(obj, indent=0):
    """Lightweight pure-Python YAML serializer."""
    sp = "  " * indent
    if isinstance(obj, dict):
        lines = []
        for k, v in obj.items():
            if isinstance(v, (dict, list)):
                lines.append("{0}{1}:\n{2}".format(sp, k, dump_simple_yaml(v, indent + 1)))
            else:
                lines.append("{0}{1}: {2}".format(sp, k, json.dumps(v, ensure_ascii=False)))
        return "\n".join(lines)
    elif isinstance(obj, list):
        lines = []
        for item in obj:
            if isinstance(item, (dict, list)):
                lines.append("{0}-\n{1}".format(sp, dump_simple_yaml(item, indent + 1)))
            else:
                lines.append("{0}- {1}".format(sp, json.dumps(item, ensure_ascii=False)))
        return "\n".join(lines)
    return "{0}{1}".format(sp, json.dumps(obj, ensure_ascii=False))


def dict_to_xml(tag, obj):
    elem = ET.Element(re.sub(r"[^a-zA-Z0-9_.-]", "_", str(tag)) or "item")
    if isinstance(obj, dict):
        for k, v in obj.items():
            elem.append(dict_to_xml(k, v))
    elif isinstance(obj, list):
        for item in obj:
            elem.append(dict_to_xml("item", item))
    else:
        elem.text = "" if obj is None else str(obj)
    return elem


def xml_to_dict(elem):
    children = list(elem)
    if not children:
        return elem.text or ""
    result = {}
    for ch in children:
        tag = ch.tag.split("}")[-1]
        val = xml_to_dict(ch)
        if tag in result:
            if not isinstance(result[tag], list):
                result[tag] = [result[tag]]
            result[tag].append(val)
        else:
            result[tag] = val
    return result


def parse_subtitles(path):
    """Parses SRT, VTT, ASS/SSA, LRC into list of (start_sec, end_sec, text)."""
    ext = os.path.splitext(path)[1].lower()
    txt = read_text_smart(path).replace("\r\n", "\n").replace("\r", "\n")
    cues = []

    def to_sec(h, m, s, ms):
        return int(h) * 3600 + int(m) * 60 + int(s) + int(ms.ljust(3, "0")[:3]) / 1000.0

    if ext in (".srt", ".vtt"):
        blocks = re.split(r"\n\s*\n", txt.strip())
        for blk in blocks:
            lines = [l.strip() for l in blk.split("\n") if l.strip()]
            if not lines or lines[0].upper().startswith("WEBVTT"):
                continue
            ts_idx = -1
            for i, l in enumerate(lines):
                if "-->" in l:
                    ts_idx = i
                    break
            if ts_idx < 0:
                continue
            m = re.search(
                r"(?:(\d+):)?(\d+):(\d+)[,.](\d+)\s*-->\s*(?:(\d+):)?(\d+):(\d+)[,.](\d+)",
                lines[ts_idx]
            )
            if m:
                s1 = to_sec(m.group(1) or 0, m.group(2), m.group(3), m.group(4))
                s2 = to_sec(m.group(5) or 0, m.group(6), m.group(7), m.group(8))
                body = "\n".join(lines[ts_idx + 1:])
                body = re.sub(r"<[^>]+>", "", body)
                cues.append((s1, s2, body))
    elif ext in (".ass", ".ssa"):
        for line in txt.split("\n"):
            if line.startswith("Dialogue:"):
                parts = line.split(",", 9)
                if len(parts) >= 10:
                    m1 = re.match(r"(\d+):(\d+):(\d+)\.(\d+)", parts[1].strip())
                    m2 = re.match(r"(\d+):(\d+):(\d+)\.(\d+)", parts[2].strip())
                    if m1 and m2:
                        s1 = to_sec(m1.group(1), m1.group(2), m1.group(3), m1.group(4) + "0")
                        s2 = to_sec(m2.group(1), m2.group(2), m2.group(3), m2.group(4) + "0")
                        body = re.sub(r"\{[^}]*\}", "", parts[9]).replace("\\N", "\n").replace("\\n", "\n")
                        cues.append((s1, s2, body))
    elif ext == ".lrc":
        raw_cues = []
        for line in txt.split("\n"):
            m = re.match(r"\[(\d+):(\d+)(?:\.(\d+))?\](.*)", line.strip())
            if m:
                s1 = int(m.group(1)) * 60 + int(m.group(2)) + int((m.group(3) or "0").ljust(3, "0")[:3]) / 1000.0
                raw_cues.append((s1, m.group(4).strip()))
        for i, (s1, body) in enumerate(raw_cues):
            s2 = raw_cues[i + 1][0] if i + 1 < len(raw_cues) else s1 + 4.0
            cues.append((s1, s2, body))
    return cues


def format_subtitles(cues, fmt):
    def fmt_ts(sec, sep=","):
        ms = int(round((sec - int(sec)) * 1000))
        tot = int(sec)
        h = tot // 3600
        m = (tot % 3600) // 60
        s = tot % 60
        return "{0:02d}:{1:02d}:{2:02d}{3}{4:03d}".format(h, m, s, sep, ms)

    if fmt == "srt":
        out = []
        for idx, (s1, s2, body) in enumerate(cues, 1):
            out.append("{0}\n{1} --> {2}\n{3}\n".format(idx, fmt_ts(s1, ","), fmt_ts(s2, ","), body))
        return "\n".join(out)
    elif fmt == "vtt":
        out = ["WEBVTT\n"]
        for s1, s2, body in cues:
            out.append("{0} --> {1}\n{2}\n".format(fmt_ts(s1, "."), fmt_ts(s2, "."), body))
        return "\n".join(out)
    elif fmt == "ass":
        header = (
            "[Script Info]\nScriptType: v4.00+\nPlayResX: 1920\nPlayResY: 1080\n\n"
            "[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n"
            "Style: Default,Segoe UI,48,&H00FFFFFF,&H000000FF,&H00000000,&H64000000,0,0,0,0,100,100,0,0,1,2,1,2,10,10,30,1\n\n"
            "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
        )
        lines = []
        for s1, s2, body in cues:
            t1 = fmt_ts(s1, ".")[:-1]
            t2 = fmt_ts(s2, ".")[:-1]
            lines.append("Dialogue: 0,{0},{1},Default,,0,0,0,,{2}".format(t1, t2, body.replace("\n", "\\N")))
        return header + "\n".join(lines)
    elif fmt == "lrc":
        lines = []
        for s1, _, body in cues:
            m = int(s1) // 60
            s = int(s1) % 60
            cs = int(round((s1 - int(s1)) * 100))
            lines.append("[{0:02d}:{1:02d}.{2:02d}]{3}".format(m, s, cs, body.replace("\n", " ")))
        return "\n".join(lines)
    else:
        return "\n".join(body for _, _, body in cues)


def parse_page_ranges(range_str, total_pages):
    """Parses strings like '1-3, 5, 8-10' into 0-based page indices."""
    pages = []
    if not range_str or not range_str.strip():
        return list(range(total_pages))
    for part in range_str.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            start = max(1, int(a.strip())) if a.strip().isdigit() else 1
            end = min(total_pages, int(b.strip())) if b.strip().isdigit() else total_pages
            for p in range(start, end + 1):
                pages.append(p - 1)
        elif part.isdigit():
            p = int(part)
            if 1 <= p <= total_pages:
                pages.append(p - 1)
    return pages


def parse_page_groups(group_str, total_pages):
    """Parse groups such as ``1-3;4-6;8`` into ordered page-index groups."""
    groups = []
    for raw in str(group_str or "").split(";"):
        raw = raw.strip()
        if raw:
            pages = parse_page_ranges(raw, total_pages)
            if pages:
                groups.append(pages)
    return groups


def parse_bookmark_groups(toc, total_pages, bookmark_level=1, selected_pages=None):
    """Return ordered page groups starting at PDF outline entries of a level."""
    try:
        level = max(1, int(bookmark_level))
    except (TypeError, ValueError):
        level = 1
    starts = []
    for row in toc or []:
        if len(row) < 3:
            continue
        try:
            row_level, page_no = int(row[0]), int(row[1])
        except (TypeError, ValueError):
            continue
        if row_level == level and 1 <= page_no <= total_pages:
            start = page_no - 1
            if not starts or starts[-1] != start:
                starts.append(start)
    starts = sorted(set(starts))
    if not starts:
        return []
    selected = set(range(total_pages) if selected_pages is None else selected_pages)
    bounds = starts + [total_pages]
    groups = []
    for idx in range(len(starts)):
        group = [page for page in range(bounds[idx], bounds[idx + 1]) if page in selected]
        if group:
            groups.append(group)
    return groups


class _ConversionCancelled(Exception):
    """Internal signal raised when the user cancels an active ConversionWorker."""
    pass


# ---------------------------------------------------------------------------
# MAIN CONVERSION WORKER (HIGH FIDELITY / LOSSLESS BY DEFAULT)
# ---------------------------------------------------------------------------
class ConversionWorker(QThread):
    progress_changed = pyqtSignal(int, str)
    finished_batch = pyqtSignal(bool, str, str, list)  # success, msg, out_dir, created_files

    def __init__(self, files, action_id, cfg, extra_params=None):
        super(ConversionWorker, self).__init__()
        self.files = list(files)
        self.action_id = action_id
        self.cfg = dict(cfg)
        self.extra = dict(extra_params or {})
        self._cancel_event = threading.Event()
        self._proc_lock = threading.Lock()
        self._active_proc = None
        self._temp_parts = []
        self.last_report = {}

    def cancel(self):
        """Requests cooperative cancellation and terminates any active child subprocess."""
        self._cancel_event.set()
        with self._proc_lock:
            proc = self._active_proc
        if proc is not None and proc.poll() is None:
            try:
                proc.terminate()
            except Exception:
                pass
            try:
                proc.wait(timeout=1.0)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass

    def is_cancelled(self):
        return self._cancel_event.is_set()

    def _check_cancelled(self):
        if self._cancel_event.is_set():
            raise _ConversionCancelled()

    def _make_part_path(self, final_path):
        part_p = final_path + ".filee_part"
        self._temp_parts.append(part_p)
        return part_p

    def _register_temp_artifact(self, path):
        if path and path not in self._temp_parts:
            self._temp_parts.append(path)

    def _unregister_temp_artifact(self, path):
        if path in self._temp_parts:
            self._temp_parts.remove(path)

    def _commit_part(self, part_path, final_path):
        self._check_cancelled()
        os.replace(part_path, final_path)
        self._unregister_temp_artifact(part_path)

    def _cleanup_parts(self):
        for p in list(self._temp_parts):
            try:
                if os.path.isdir(p):
                    shutil.rmtree(p, ignore_errors=True)
                elif os.path.exists(p):
                    os.remove(p)
            except OSError:
                pass
        self._temp_parts.clear()

    def _open_image_any(self, path):
        ext = os.path.splitext(path)[1].lower()
        if ext in HEIC_EXTS or ext == ".avif":
            if not HAS_HEIF:
                raise RuntimeError("pillow-heif tidak tersedia untuk file HEIC/AVIF: " + os.path.basename(path))
            _ensure_heif_registered()
        if ext in PSD_EXTS and HAS_PSD:
            try:
                psd = PSDImage.open(path)
                comp = psd.composite()
                if comp is not None:
                    return comp.convert("RGBA")
            except Exception:
                pass
        if not HAS_PIL:
            raise RuntimeError("Library Pillow (PIL) tidak terpasang.")
        img = Image.open(path)
        if not (getattr(img, "is_animated", False) and getattr(img, "n_frames", 1) > 1):
            try:
                img = ImageOps.exif_transpose(img)
            except Exception:
                pass
        return img

    def _is_animated_image(self, im):
        return bool(getattr(im, "is_animated", False) and getattr(im, "n_frames", 1) > 1)

    def _save_animated_image(self, im, out_path, fmt, transform_fn=None, quality=None):
        """Preserves all frames, per-frame duration, loop count, and transparency for GIF/WebP/APNG."""
        from PIL import ImageSequence
        frames = []
        durations = []
        loop = int(im.info.get("loop", 0) or 0)
        for frame in ImageSequence.Iterator(im):
            self._check_cancelled()
            dur = int(frame.info.get("duration", im.info.get("duration", 100)) or 100)
            f_copy = frame.convert("RGBA")
            if transform_fn is not None:
                f_copy = transform_fn(f_copy)
            frames.append(f_copy)
            durations.append(max(10, dur))
        if not frames:
            return
        fmt_u = fmt.upper()
        if fmt_u == "GIF":
            frames[0].save(
                out_path, "GIF",
                save_all=True,
                append_images=frames[1:],
                duration=durations,
                loop=loop,
                disposal=2,
            )
        elif fmt_u == "WEBP":
            q = int(quality if quality is not None else self.cfg.get("webp_quality", 95))
            frames[0].save(
                out_path, "WEBP",
                save_all=True,
                append_images=frames[1:],
                duration=durations,
                loop=loop,
                quality=q,
                lossless=bool(self.cfg.get("webp_lossless", False)),
                method=4,
            )
        else:
            frames[0].save(
                out_path, "PNG",
                save_all=True,
                append_images=frames[1:],
                duration=durations,
                loop=loop,
            )

    def _animation_frames(self, image):
        frames, durations = [], []
        for index in range(image.n_frames):
            self._check_cancelled()
            image.seek(index)
            image.load()  # WebP exposes timing after decoding the frame.
            frames.append(image.convert("RGBA"))
            durations.append(image.info.get("duration"))
        return frames, durations

    def _animation_encoder(self, image, ext):
        """Reject candidates whose encoder merged frames or changed timing."""
        formats = {".gif": "GIF", ".png": "PNG", ".webp": "WEBP"}
        fmt = formats.get(ext)
        if fmt is None or image.format != fmt:
            return None

        loop = image.info.get("loop")
        default_image = bool(image.info.get("default_image"))
        original_frames, durations = self._animation_frames(image)
        if fmt == "PNG" and all(frame.getchannel("A").getextrema() == (255, 255)
                                for frame in original_frames):
            original_frames = [frame.convert("RGB") for frame in original_frames]
        frame_times = durations[1:] if default_image else durations
        base_options = {}
        if loop is not None:
            base_options["loop"] = loop
        if default_image:
            base_options["default_image"] = True
        if any(duration is not None for duration in frame_times):
            base_options["duration"] = [duration if duration is not None else 0 for duration in frame_times]

        def encode(size, quality):
            self._check_cancelled()
            frames = original_frames
            if size != original_frames[0].size:
                frames = []
                for frame in original_frames:
                    self._check_cancelled()
                    frames.append(frame.resize(size, Image.LANCZOS))
            options = dict(base_options)
            if fmt == "WEBP":
                options.update(quality=quality, method=4,
                               lossless=bool(self.cfg.get("webp_lossless", False)))
            elif fmt == "GIF":
                options.update(optimize=True, disposal=2)
            else:
                options.update(compress_level=9, blend=0, disposal=0)

            buffer = io.BytesIO()
            try:
                frames[0].save(buffer, fmt, save_all=True, append_images=frames[1:], **options)
                buffer.seek(0)
                with Image.open(buffer) as result:
                    if (result.n_frames != len(durations) or result.info.get("loop") != loop
                            or bool(result.info.get("default_image")) != default_image):
                        return None
                    for index, expected in enumerate(durations):
                        self._check_cancelled()
                        result.seek(index)
                        result.load()
                        if result.info.get("duration") != expected:
                            return None
            except (OSError, ValueError):
                return None
            return buffer.getvalue()

        return encode

    def _search_image_size(self, dimensions, encoder, target, min_quality, use_quality, resize_floor):
        """Favor the highest feasible resolution, then search quality at that size."""
        width, height = dimensions
        smallest = None

        def sample(size, quality):
            nonlocal smallest
            self._check_cancelled()
            data = encoder(size, quality)
            if data is not None and (smallest is None or len(data) < len(smallest)):
                smallest = data
            return data if data is not None and len(data) <= target else None

        maximum_quality = max(95, min_quality) if use_quality else min_quality
        best = sample(dimensions, maximum_quality)
        if best is not None:
            return best
        low_scale = 1.0
        if maximum_quality != min_quality:
            best = sample(dimensions, min_quality)
        best_size = dimensions
        if best is None and resize_floor:
            longest = max(dimensions)
            minimum_scale = min(1.0, resize_floor / float(longest))
            high_scale = 1.0

            def scaled(scale):
                return max(1, round(width * scale)), max(1, round(height * scale))

            for scale in (0.88, 0.76, 0.64, 0.52, 0.42, 0.34, 0.26, 0.20, minimum_scale):
                scale = max(scale, minimum_scale)
                if scale >= high_scale:
                    continue
                size = scaled(scale)
                candidate = sample(size, min_quality)
                if candidate is not None:
                    low_scale, best, best_size = scale, candidate, size
                    break
                high_scale = scale
            if best is not None:
                # The coarse probes can land well below the target after a resize.
                # Refine the scale until the encoded size sits close to the
                # requested ceiling. Three probes could undershoot by a wide
                # margin on large images, leaving useful bytes unused.
                for _ in range(12):
                    scale = (low_scale + high_scale) / 2.0
                    size = scaled(scale)
                    if size == best_size:
                        break
                    candidate = sample(size, min_quality)
                    if candidate is None:
                        high_scale = scale
                    else:
                        low_scale, best, best_size = scale, candidate, size

        if best is None:
            return smallest
        lo, hi = min_quality + 1, maximum_quality
        while lo <= hi:
            quality = (lo + hi) // 2
            candidate = sample(best_size, quality)
            if candidate is None:
                hi = quality - 1
            else:
                lo = quality + 1
                best = candidate
        return best

    def _write_image_compression(self, source, destination, extension, data):
        part = self._make_part_path(destination)
        same_format = os.path.splitext(source)[1].lower() == extension
        if same_format and (data is None or len(data) >= os.path.getsize(source)):
            shutil.copyfile(source, part)
        elif data is not None:
            with open(part, "wb") as stream:
                stream.write(data)
        else:
            raise RuntimeError("Kompresi tidak dapat mempertahankan animasi asli.")
        self._commit_part(part, destination)

    def _flatten_to_rgb(self, img, bg_color=(255, 255, 255)):
        if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
            rgba = img.convert("RGBA")
            bg = Image.new("RGB", rgba.size, bg_color)
            bg.paste(rgba, mask=rgba.split()[3])
            return bg
        return img.convert("RGB")

    def _save_jpg_hq(self, img, out_path, quality=None, strip_meta=False):
        q = int(quality if quality is not None else self.cfg.get("jpeg_quality", 98))
        save_kwargs = {"quality": q, "optimize": True}
        if self.cfg.get("jpeg_subsampling_444", True) and q >= 90:
            save_kwargs["subsampling"] = 0  # 4:4:4 chroma — zero color degradation!
        if not strip_meta:
            if "icc_profile" in img.info and img.info["icc_profile"]:
                save_kwargs["icc_profile"] = img.info["icc_profile"]
            if "exif" in img.info and img.info["exif"]:
                save_kwargs["exif"] = img.info["exif"]
        self._flatten_to_rgb(img).save(out_path, "JPEG", **save_kwargs)

    def _save_png_lossless(self, img, out_path, strip_meta=False):
        # PNG is 100% lossless at every compress_level; level 3 is 5x-10x faster than optimize=True (level 9)
        save_kwargs = {"compress_level": 3}
        if not strip_meta and "icc_profile" in img.info and img.info["icc_profile"]:
            save_kwargs["icc_profile"] = img.info["icc_profile"]
        img.save(out_path, "PNG", **save_kwargs)

    def _fast_upscale_image(self, im, scale):
        """
        High-speed, crisp HD Upscale (2x/4x) optimized for low-spec CPUs without GPU.
        Uses OpenCV multi-threaded SIMD Lanczos4 + gentle UnsharpMask when available
        (6x-12x faster than Pillow LANCZOS + PIL UnsharpMask), with RAM-safe 8192px cap.
        """
        max_dim = 8192
        orig_w, orig_h = im.size
        target_w = max(1, orig_w * scale)
        target_h = max(1, orig_h * scale)
        if max(target_w, target_h) > max_dim:
            ratio = float(max_dim) / float(max(target_w, target_h))
            target_w = max(orig_w, int(round(target_w * ratio)))
            target_h = max(orig_h, int(round(target_h * ratio)))

        try:
            import cv2
            import numpy as np
            src_mode = im.mode
            work = im if src_mode in ("RGB", "RGBA", "L") else im.convert("RGBA")
            arr = np.asarray(work)
            up_arr = cv2.resize(arr, (target_w, target_h), interpolation=cv2.INTER_LANCZOS4)
            del arr
            if up_arr.ndim == 3 and up_arr.shape[2] == 4:
                rgb = np.ascontiguousarray(up_arr[:, :, :3])
                blur = cv2.GaussianBlur(rgb, (0, 0), sigmaX=1.0)
                cv2.addWeighted(rgb, 1.35, blur, -0.35, 0, dst=rgb)
                del blur
                up_arr[:, :, :3] = rgb
                del rgb
                out_im = Image.fromarray(up_arr, "RGBA")
            elif up_arr.ndim == 3:
                blur = cv2.GaussianBlur(up_arr, (0, 0), sigmaX=1.0)
                cv2.addWeighted(up_arr, 1.35, blur, -0.35, 0, dst=up_arr)
                del blur
                out_im = Image.fromarray(up_arr, "RGB")
            else:
                out_im = Image.fromarray(up_arr, "L")
            del up_arr
            if im.info.get("icc_profile"):
                out_im.info["icc_profile"] = im.info["icc_profile"]
            return out_im
        except Exception:
            up = im.resize((target_w, target_h), Image.BICUBIC if max(target_w, target_h) > 3200 else Image.LANCZOS)
            if up.mode in ("RGB", "RGBA"):
                up = up.filter(ImageFilter.UnsharpMask(radius=1.0, percent=110, threshold=2))
            return up

    def _render_svg_qimage(self, svg_path, scale=None):
        if not HAS_QTSVG:
            raise RuntimeError("PyQt5.QtSvg tidak tersedia untuk merender file SVG.")
        sc = float(scale if scale is not None else self.cfg.get("svg_scale", 4.0))
        renderer = QtSvg.QSvgRenderer(svg_path)
        if not renderer.isValid():
            raise RuntimeError("File SVG tidak valid: " + os.path.basename(svg_path))
        default_size = renderer.defaultSize()
        w = max(128, int(default_size.width() * sc))
        h = max(128, int(default_size.height() * sc))
        qimg = QtGui.QImage(w, h, QtGui.QImage.Format_ARGB32_Premultiplied)
        qimg.fill(Qt.transparent)
        painter = QPainter(qimg)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)
        renderer.render(painter)
        painter.end()
        return qimg

    def _svg_to_vector_pdf(self, svg_path, out_pdf):
        """Exports SVG directly to crisp VECTOR PDF via QPrinter (zero rasterization)."""
        if HAS_QTSVG and HAS_QTPRINT:
            renderer = QtSvg.QSvgRenderer(svg_path)
            if renderer.isValid():
                sz = renderer.defaultSize()
                w = max(64.0, float(sz.width()))
                h = max(64.0, float(sz.height()))
                printer = QtPrintSupport.QPrinter(QtPrintSupport.QPrinter.HighResolution)
                printer.setOutputFormat(QtPrintSupport.QPrinter.PdfFormat)
                printer.setOutputFileName(out_pdf)
                printer.setFullPage(True)
                # Convert pixels at 96 dpi to mm
                w_mm = w * 25.4 / 96.0
                h_mm = h * 25.4 / 96.0
                printer.setPaperSize(QSizeF(w_mm, h_mm), QtPrintSupport.QPrinter.Millimeter)
                painter = QPainter(printer)
                renderer.render(painter)
                painter.end()
                if os.path.exists(out_pdf) and os.path.getsize(out_pdf) > 0:
                    return
        # Fallback: ultra high-res 4x raster embedded losslessly into PDF
        qimg = self._render_svg_qimage(svg_path, scale=4.0)
        pil_im = self._qimage_to_pil(qimg)
        self._images_to_lossless_pdf([pil_im], out_pdf)

    def _qimage_to_pil(self, qimg):
        qimg_rgba = qimg.convertToFormat(QtGui.QImage.Format_RGBA8888)
        w = qimg_rgba.width()
        h = qimg_rgba.height()
        ptr = qimg_rgba.bits()
        ptr.setsize(qimg_rgba.byteCount())
        return Image.frombytes("RGBA", (w, h), bytes(ptr), "raw", "RGBA")

    def _images_to_lossless_pdf(self, items, out_pdf):
        """
        Embeds images and/or PDFs into a single PDF at FULL ORIGINAL RESOLUTION
        without re-compressing JPEGs or downscaling PNGs!
        """
        if HAS_FITZ:
            doc = fitz.open()
            for item in items:
                if isinstance(item, str):
                    ext = os.path.splitext(item)[1].lower()
                    if ext == ".pdf":
                        src_pdf = fitz.open(item)
                        doc.insert_pdf(src_pdf)
                        src_pdf.close()
                        continue
                    elif ext in (".jpg", ".jpeg"):
                        # Direct raw JPEG byte insertion — 100% original quality, zero re-encoding!
                        im = self._open_image_any(item)
                        w, h = im.size
                        dpi_x = 72.0
                        if isinstance(im.info.get("dpi"), tuple) and im.info["dpi"][0] >= 72:
                            dpi_x = float(im.info["dpi"][0])
                        page_w = w * 72.0 / dpi_x
                        page_h = h * 72.0 / dpi_x
                        page = doc.new_page(width=page_w, height=page_h)
                        # Check if EXIF orientation needed transpose
                        exif_ori = 1
                        try:
                            exif_ori = im.getexif().get(274, 1)
                        except Exception:
                            pass
                        if exif_ori == 1:
                            page.insert_image(fitz.Rect(0, 0, page_w, page_h), filename=item)
                        else:
                            buf = io.BytesIO()
                            self._save_jpg_hq(im, buf, quality=98, strip_meta=True)
                            page.insert_image(fitz.Rect(0, 0, page_w, page_h), stream=buf.getvalue())
                        continue
                    elif ext in SVG_EXTS:
                        im = self._qimage_to_pil(self._render_svg_qimage(item, scale=4.0))
                    else:
                        im = self._open_image_any(item)
                else:
                    im = item  # PIL Image

                w, h = im.size
                dpi_x = 72.0
                if isinstance(im.info.get("dpi"), tuple) and im.info["dpi"][0] >= 72:
                    dpi_x = float(im.info["dpi"][0])
                page_w = w * 72.0 / dpi_x
                page_h = h * 72.0 / dpi_x
                buf = io.BytesIO()
                self._flatten_to_rgb(im).save(buf, format="PNG")  # Lossless PNG stream in PDF!
                page = doc.new_page(width=page_w, height=page_h)
                page.insert_image(fitz.Rect(0, 0, page_w, page_h), stream=buf.getvalue())

            doc.save(out_pdf, deflate=True)
            doc.close()
            return

        # Fallback to Pillow at 300 DPI if fitz is absent
        pil_pages = []
        for item in items:
            if isinstance(item, str):
                im = self._open_image_any(item)
            else:
                im = item
            pil_pages.append(self._flatten_to_rgb(im))
        if pil_pages:
            pil_pages[0].save(
                out_pdf, "PDF", resolution=300.0, save_all=True, append_images=pil_pages[1:]
            )

    def _run_subprocess_hidden(self, cmd, cwd=None, stdin_data=None, timeout_sec=None, redact_secrets=None):
        self._check_cancelled()
        startupinfo = None
        if os.name == "nt":
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW

        stdin_mode = subprocess.PIPE if stdin_data is not None else subprocess.DEVNULL
        proc = subprocess.Popen(
            cmd,
            stdin=stdin_mode,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            startupinfo=startupinfo,
            cwd=cwd,
        )
        with self._proc_lock:
            self._active_proc = proc

        # Write stdin payload ONCE and close stdin before entering polling loop
        if stdin_data is not None and proc.stdin is not None:
            payload = stdin_data.encode("utf-8") if isinstance(stdin_data, str) else bytes(stdin_data)
            try:
                proc.stdin.write(payload)
                proc.stdin.flush()
            except OSError:
                pass
            finally:
                try:
                    proc.stdin.close()
                except OSError:
                    pass

        deadline = (time.time() + float(timeout_sec)) if timeout_sec else None
        out, err = b"", b""
        try:
            while True:
                if self.is_cancelled():
                    try:
                        proc.terminate()
                    except Exception:
                        pass
                    try:
                        proc.wait(timeout=1.0)
                    except Exception:
                        try:
                            proc.kill()
                        except Exception:
                            pass
                    raise _ConversionCancelled()
                if deadline is not None and time.time() > deadline:
                    try:
                        proc.terminate()
                    except Exception:
                        pass
                    try:
                        proc.wait(timeout=1.0)
                    except Exception:
                        try:
                            proc.kill()
                        except Exception:
                            pass
                    raise TimeoutError("Proses eksternal melebihi batas waktu ({0} detik).".format(int(timeout_sec)))
                try:
                    out, err = proc.communicate(timeout=0.1)
                    break
                except subprocess.TimeoutExpired:
                    continue
        finally:
            with self._proc_lock:
                if self._active_proc is proc:
                    self._active_proc = None

        if self.is_cancelled():
            raise _ConversionCancelled()

        if redact_secrets:
            out = redact_secrets_bytes(out, redact_secrets)
            err = redact_secrets_bytes(err, redact_secrets)

        if proc.returncode != 0:
            combined = (err.decode("utf-8", errors="ignore").strip() or out.decode("utf-8", errors="ignore").strip())
            combined = redact_secrets_text(combined, redact_secrets)
            low_c = combined.lower()
            if (
                "enter password" in low_c
                or "wrong password" in low_c
                or "cannot open encrypted archive" in low_c
                or "can not open encrypted archive" in low_c
            ):
                raise RuntimeError("Password arsip salah atau diperlukan password untuk membuka arsip ini.")
            raise RuntimeError(combined[-350:] if combined else "Subprocess failed (code {0})".format(proc.returncode))
        return out

    def _run_soffice(self, soffice, src, target_fmt, out_dir):
        """
        Runs LibreOffice with an isolated temp user profile (prevents Win7 hangs)
        and lossless PDF export settings when converting to PDF.
        """
        tmp_profile = tempfile.mkdtemp(prefix="filee_lo_")
        try:
            prof_url = "file:///" + tmp_profile.replace("\\", "/")
            convert_arg = target_fmt
            if target_fmt == "pdf" and self.cfg.get("preserve_quality", True):
                # Force lossless image compression & no downsampling inside exported PDF
                ext_in = os.path.splitext(src)[1].lower()
                if ext_in in (".xlsx", ".xls", ".ods", ".csv"):
                    lo_filter = "calc_pdf_Export"
                elif ext_in in (".pptx", ".ppt", ".odp"):
                    lo_filter = "impress_pdf_Export"
                else:
                    lo_filter = "writer_pdf_Export"
                convert_arg = (
                    'pdf:{0}:{{"UseLosslessCompression":{{"type":"boolean","value":"true"}},'
                    '"ReduceImageResolution":{{"type":"boolean","value":"false"}}}}'
                ).format(lo_filter)

            cmd = [
                soffice,
                "-env:UserInstallation=" + prof_url,
                "--headless", "--nologo", "--nofirststartwizard",
                "--convert-to", convert_arg,
                "--outdir", out_dir,
                src,
            ]
            try:
                self._run_subprocess_hidden(cmd)
            except Exception:
                # Fallback for older LibreOffice versions that don't accept JSON filter params
                cmd_simple = [
                    soffice,
                    "-env:UserInstallation=" + prof_url,
                    "--headless", "--nologo", "--nofirststartwizard",
                    "--convert-to", target_fmt,
                    "--outdir", out_dir,
                    src,
                ]
                self._run_subprocess_hidden(cmd_simple)
        finally:
            shutil.rmtree(tmp_profile, ignore_errors=True)

    def _try_office_com_convert(self, src, target_fmt, out_path):
        """
        Converts Office/WPS documents using installed Microsoft Office or WPS Office COM
        (100% original layout, fonts, tables, and embedded images preserved).
        Returns True on success, False if unavailable or failed.
        """
        if os.name != "nt":
            return False
        ext_in = os.path.splitext(src)[1].lower()
        # Avoid Word PDF-reflow modal hangs, slow COM for plain text, and Excel locale-delimiter quirks on CSV/TSV
        if ext_in in (".pdf", ".txt", ".md", ".markdown", ".log", ".csv", ".tsv"):
            return False
        com_eng = find_office_com_engines()

        if ext_in in SHEET_EXTS:
            kind = "excel"
        elif ext_in in PRES_EXTS:
            kind = "powerpoint"
        else:
            kind = "word"

        prog_ids = com_eng.get(kind, [])
        if not prog_ids:
            return False

        try:
            import pythoncom
            import win32com.client
        except Exception:
            return False

        abs_src = os.path.abspath(src)
        abs_dst = os.path.abspath(out_path)
        tfmt = target_fmt.lower()

        for pid in prog_ids:
            app_obj = None
            doc_obj = None
            pythoncom.CoInitialize()
            try:
                app_obj = win32com.client.DispatchEx(pid)
                if kind == "word":
                    try:
                        app_obj.Visible = False
                    except Exception:
                        pass
                    try:
                        app_obj.DisplayAlerts = 0
                    except Exception:
                        pass
                    try:
                        doc_obj = app_obj.Documents.Open(
                            abs_src,
                            ConfirmConversions=False,
                            ReadOnly=True,
                            AddToRecentFiles=False,
                            NoEncodingDialog=True,
                        )
                    except Exception:
                        doc_obj = app_obj.Documents.Open(abs_src, ReadOnly=True, AddToRecentFiles=False)
                    if tfmt == "pdf":
                        try:
                            doc_obj.ExportAsFixedFormat(abs_dst, 17)
                        except Exception:
                            doc_obj.SaveAs2(abs_dst, FileFormat=17)
                    else:
                        wd_map = {"docx": 16, "doc": 0, "rtf": 6, "html": 8, "txt": 7, "odt": 23}
                        if tfmt not in wd_map:
                            continue
                        try:
                            doc_obj.SaveAs2(abs_dst, FileFormat=wd_map[tfmt])
                        except Exception:
                            doc_obj.SaveAs(abs_dst, FileFormat=wd_map[tfmt])
                elif kind == "excel":
                    try:
                        app_obj.Visible = False
                        app_obj.DisplayAlerts = False
                        app_obj.ScreenUpdating = False
                    except Exception:
                        pass
                    doc_obj = app_obj.Workbooks.Open(abs_src, ReadOnly=True, UpdateLinks=0)
                    if tfmt == "pdf":
                        doc_obj.ExportAsFixedFormat(0, abs_dst)
                    else:
                        xl_map = {"xlsx": 51, "xls": 56, "csv": 6, "ods": 60, "html": 44}
                        if tfmt not in xl_map:
                            continue
                        doc_obj.SaveAs(abs_dst, FileFormat=xl_map[tfmt])
                elif kind == "powerpoint":
                    try:
                        app_obj.DisplayAlerts = 1
                    except Exception:
                        pass
                    doc_obj = app_obj.Presentations.Open(abs_src, ReadOnly=True, Untitled=False, WithWindow=False)
                    pp_map = {"pdf": 32, "pptx": 24, "ppt": 1, "odp": 35}
                    if tfmt not in pp_map:
                        continue
                    doc_obj.SaveAs(abs_dst, pp_map[tfmt])

                if os.path.exists(abs_dst) and os.path.getsize(abs_dst) > 0:
                    return True
            except Exception:
                pass
            finally:
                try:
                    if doc_obj is not None:
                        doc_obj.Close(False) if kind in ("word", "excel") else doc_obj.Close()
                except Exception:
                    pass
                try:
                    if app_obj is not None:
                        app_obj.Quit()
                except Exception:
                    pass
                pythoncom.CoUninitialize()
        return False

    def _render_pdf_page_pil(self, page, dpi):
        zoom = dpi / 72.0
        mat = fitz.Matrix(zoom, zoom)
        pix = page.get_pixmap(matrix=mat, alpha=False)
        return Image.frombytes("RGB", [pix.width, pix.height], pix.samples)

    def _text_to_vector_pdf(self, text_content, out_pdf, is_html=False):
        """Exports text/code/markdown/HTML directly to crisp vector PDF via Qt."""
        if not HAS_QTPRINT:
            raise RuntimeError("QtPrintSupport tidak tersedia untuk membuat PDF.")
        doc = QTextDocument()
        doc.setDefaultFont(QFont("Segoe UI", 10))
        if is_html:
            doc.setHtml(text_content)
        else:
            doc.setPlainText(text_content)
        printer = QtPrintSupport.QPrinter(QtPrintSupport.QPrinter.HighResolution)
        printer.setOutputFormat(QtPrintSupport.QPrinter.PdfFormat)
        printer.setOutputFileName(out_pdf)
        printer.setPageSize(QtPrintSupport.QPrinter.A4)
        printer.setPageMargins(15, 15, 15, 15, QtPrintSupport.QPrinter.Millimeter)
        doc.print_(printer)

    def _link_or_copy(self, src, dst):
        parent = os.path.dirname(dst)
        if parent:
            os.makedirs(parent, exist_ok=True)
        try:
            os.link(src, dst)
        except OSError:
            shutil.copy2(src, dst)

    def _build_collision_free_entries(self, items, folder_structure="keep"):
        """
        Builds a list of (src_file_or_empty_dir, arcname_posix, is_empty_dir)
        with guaranteed zero path collisions when combining files from multiple folders.
        """
        entries = []
        used_arcnames = set()

        def _unique_arcname(rel_posix):
            low = rel_posix.lower()
            if low not in used_arcnames:
                used_arcnames.add(low)
                return rel_posix
            dir_part, base_part = os.path.split(rel_posix)
            stem, ext = os.path.splitext(base_part)
            n = 2
            while True:
                cand_base = "{0}_{1}{2}".format(stem, n, ext)
                cand = (dir_part + "/" + cand_base) if dir_part else cand_base
                if cand.lower() not in used_arcnames:
                    used_arcnames.add(cand.lower())
                    return cand
                n += 1

        # Detect top-level basename collisions across distinct folders
        top_names = {}
        for item in items:
            bn = os.path.basename(os.path.normpath(item)).lower()
            top_names[bn] = top_names.get(bn, 0) + 1

        for item in items:
            self._check_cancelled()
            abs_item = os.path.abspath(item)
            bn = os.path.basename(os.path.normpath(abs_item))
            parent_bn = os.path.basename(os.path.normpath(os.path.dirname(abs_item)))
            has_top_collision = top_names.get(bn.lower(), 0) > 1

            if os.path.isfile(abs_item):
                if folder_structure == "flatten":
                    arc = _unique_arcname(bn)
                elif has_top_collision and parent_bn and not parent_bn.endswith(":"):
                    arc = _unique_arcname(parent_bn + "/" + bn)
                else:
                    arc = _unique_arcname(bn)
                entries.append((abs_item, arc, False))
            elif os.path.isdir(abs_item):
                root_prefix = (parent_bn + "/" + bn) if (has_top_collision and folder_structure != "flatten" and parent_bn and not parent_bn.endswith(":")) else bn
                for root_d, dirnames, fnames in os.walk(abs_item):
                    self._check_cancelled()
                    rel_dir = os.path.relpath(root_d, abs_item)
                    if not fnames and not dirnames and folder_structure != "flatten":
                        dir_arc = root_prefix if rel_dir == "." else (root_prefix + "/" + rel_dir.replace("\\", "/"))
                        entries.append((root_d, dir_arc.rstrip("/") + "/", True))
                    for fn in fnames:
                        self._check_cancelled()
                        fp = os.path.join(root_d, fn)
                        if folder_structure == "flatten":
                            arc = _unique_arcname(fn)
                        else:
                            sub_rel = fn if rel_dir == "." else (rel_dir.replace("\\", "/") + "/" + fn)
                            arc = _unique_arcname(root_prefix + "/" + sub_rel)
                        entries.append((fp, arc, False))
        return entries

    def _needs_archive_staging(self, items, folder_structure="keep"):
        if folder_structure == "flatten":
            return True
        seen = set()
        for item in items:
            bn = os.path.basename(os.path.normpath(item)).lower()
            if bn in seen:
                return True
            seen.add(bn)
        return False

    def _stage_archive_entries(self, items, folder_structure="keep"):
        """Stages collision-free archive hierarchy in a temp dir using fast hard links."""
        stage_dir = tempfile.mkdtemp(prefix="filee_arc_stage_")
        entries = self._build_collision_free_entries(items, folder_structure=folder_structure)
        for src_p, arc_posix, is_empty_dir in entries:
            self._check_cancelled()
            rel_os = arc_posix.rstrip("/").replace("/", os.sep)
            dst_p = os.path.join(stage_dir, rel_os)
            if is_empty_dir:
                os.makedirs(dst_p, exist_ok=True)
            else:
                self._link_or_copy(src_p, dst_p)
        return stage_dir

    def _verify_7zip_entries_safe(self, sz_exe, archive_path, abs_extract_dir, password=""):
        """Lists archive members via `7za l -slt` (password via stdin, never in argv) and checks Zip-Slip."""
        cmd = [sz_exe, "l", "-slt", "-y", archive_path]
        stdin_pw = (password + "\n").encode("utf-8") if password else None
        secrets = [password] if password else []
        out = self._run_subprocess_hidden(
            cmd, stdin_data=stdin_pw, redact_secrets=secrets
        ).decode("utf-8", errors="ignore")
        in_entries = False
        for line in out.splitlines():
            s = line.strip()
            if s.startswith("----------"):
                in_entries = True
                continue
            if in_entries and s.startswith("Path = "):
                member_p = s[len("Path = "):].strip()
                if member_p:
                    validate_safe_extract_member(abs_extract_dir, member_p)

    def _move_volume_file(self, src_path, dst_path):
        """Moves a single staged volume into destination (separated for deterministic commit tests)."""
        os.replace(src_path, dst_path)

    def _rename_volume_basename(self, bname, old_stem, new_stem, ext):
        """Maps a volume basename from old_stem to new_stem preserving split suffixes."""
        if old_stem == new_stem:
            return bname
        old_base = old_stem + ext
        new_base = new_stem + ext
        if bname.lower() == old_base.lower():
            return new_base
        if bname.lower().startswith(old_base.lower() + "."):
            return new_base + bname[len(old_base):]
        if ext.lower() == ".rar" and bname.lower().startswith(old_stem.lower() + ".part"):
            return new_stem + bname[len(old_stem):]
        if bname.lower().startswith(old_stem.lower() + "."):
            return new_stem + bname[len(old_stem):]
        return bname

    def _pack_single_archive_unit(self, fmt, items, out_dir, stem, overwrite, opts, reserved_outputs=()):
        """
        Packs `items` into one archive (or multipart volume set) of format 'zip', '7z', or 'rar':
        - Writes and verifies inside a same-filesystem temp work_dir inside out_dir.
        - Never leaves partial/corrupt volumes on cancel, error, or failed verification.
        - Checks collisions for all volume patterns pre-write AND re-checks pre-commit (TOCTOU).
        - On overwrite=True, moves old archive family to a temp backup dir first, moves new volumes,
          restores old set if any move fails, and deletes backup only after all new volumes succeed.
        - Delivers 7-Zip & Rar.exe passwords via stdin pipe (never in command-line argv).
        """
        split_bytes = max(0, int(opts.get("split_bytes", 0) or 0))
        password = str(opts.get("password", "") or "")
        level = max(0, min(9, int(opts.get("compression_level", 5))))
        folder_structure = str(opts.get("folder_structure", "keep") or "keep")
        verify_after = bool(opts.get("verify_after", True))
        ext = ".zip" if fmt == "zip" else (".7z" if fmt == "7z" else ".rar")
        safe_stem = sanitize_filename_stem(stem, fallback="Filee_Archive")
        secrets = [password] if password else []

        os.makedirs(out_dir, exist_ok=True)
        # Pre-write collision check across ALL archive/volume patterns
        target_stem = safe_stem if overwrite else find_safe_archive_stem(out_dir, safe_stem, ext)

        # Short temp dir on the SAME filesystem as out_dir (Win7 MAX_PATH friendly)
        work_dir = tempfile.mkdtemp(prefix=".fw_", dir=out_dir)
        self._register_temp_artifact(work_dir)
        work_base = os.path.join(work_dir, target_stem + ext)

        def _collect_work_volumes(base_path, stem_name):
            bname = os.path.basename(base_path)
            vols = []
            for fn in sorted(os.listdir(work_dir)):
                low = fn.lower()
                if low.startswith(bname.lower() + ".") and fn[len(bname) + 1:].isdigit():
                    vols.append(os.path.join(work_dir, fn))
                elif fmt == "rar" and re.match(r"^" + re.escape(stem_name) + r"\.part\d+\.rar$", fn, re.IGNORECASE):
                    vols.append(os.path.join(work_dir, fn))
            if vols:
                return vols
            return [base_path] if os.path.exists(base_path) else []

        sz = find_7zip(self.cfg)
        stage_dir = None
        bak_dir = None
        staged_vols = []
        final_created = []
        verified = False
        engine_used = ""

        try:
            if fmt in ("zip", "7z"):
                use_7z = bool(sz)
                if fmt == "zip" and not sz:
                    if split_bytes > 0 or password:
                        raise RuntimeError("Split volume atau enkripsi AES-256 pada ZIP membutuhkan 7-Zip CLI (7za.exe / 7z.exe).")
                    use_7z = False

                if use_7z:
                    engine_used = os.path.basename(sz)
                    t_flag = "-tzip" if fmt == "zip" else "-t7z"
                    cmd = [sz, "a", t_flag, "-mx={0}".format(level), "-y"]
                    if split_bytes > 0:
                        cmd.append("-v{0}b".format(split_bytes))
                    stdin_pw = None
                    if password:
                        # Pass -p WITHOUT value in argv; deliver password via stdin pipe
                        if fmt == "zip":
                            cmd.extend(["-mem=AES256", "-p"])
                        else:
                            cmd.extend(["-mhe=on", "-p"])
                        stdin_pw = (password + "\n" + password + "\n").encode("utf-8")

                    if self._needs_archive_staging(items, folder_structure):
                        stage_dir = self._stage_archive_entries(items, folder_structure)
                        cmd.extend([work_base, "."])
                        self._run_subprocess_hidden(cmd, cwd=stage_dir, stdin_data=stdin_pw, redact_secrets=secrets)
                    else:
                        cmd.append(work_base)
                        cmd.extend(items)
                        self._run_subprocess_hidden(cmd, stdin_data=stdin_pw, redact_secrets=secrets)

                    vols = _collect_work_volumes(work_base, target_stem)
                    # If split was enabled but archive fit inside 1 single volume (.001), normalize inside work_dir
                    if split_bytes > 0 and len(vols) == 1 and vols[0].lower().endswith(".001"):
                        os.replace(vols[0], work_base)
                        vols = [work_base]
                    staged_vols = vols

                    if verify_after and staged_vols:
                        vcmd = [sz, "t", "-y", staged_vols[0]]
                        v_stdin = (password + "\n").encode("utf-8") if password else None
                        self._run_subprocess_hidden(vcmd, stdin_data=v_stdin, redact_secrets=secrets)
                        verified = True

                elif fmt == "zip":
                    engine_used = "Python zipfile"
                    entries = self._build_collision_free_entries(items, folder_structure=folder_structure)
                    comp_mode = zipfile.ZIP_STORED if level == 0 else zipfile.ZIP_DEFLATED
                    with zipfile.ZipFile(work_base, "w", comp_mode, compresslevel=max(1, level) if level > 0 else 0) as zf:
                        for src_p, arc_posix, is_empty_dir in entries:
                            self._check_cancelled()
                            if is_empty_dir:
                                zf.writestr(arc_posix, "")
                            else:
                                zf.write(src_p, arc_posix)
                    staged_vols = [work_base]
                    if verify_after:
                        with zipfile.ZipFile(work_base, "r") as zf:
                            bad = zf.testzip()
                            if bad is not None:
                                raise RuntimeError("Uji integritas ZIP gagal pada berkas: " + str(bad))
                        verified = True

                else:
                    if split_bytes > 0 or password:
                        raise RuntimeError("Split volume atau enkripsi 7z membutuhkan 7-Zip CLI (7za.exe / 7z.exe).")
                    if not HAS_PY7ZR:
                        raise RuntimeError("7za.exe / 7z.exe tidak ditemukan.")
                    engine_used = "py7zr"
                    entries = self._build_collision_free_entries(items, folder_structure=folder_structure)
                    with py7zr.SevenZipFile(work_base, "w") as zf:
                        for src_p, arc_posix, is_empty_dir in entries:
                            self._check_cancelled()
                            if not is_empty_dir:
                                zf.write(src_p, arcname=arc_posix)
                    staged_vols = [work_base]
                    if verify_after:
                        with py7zr.SevenZipFile(work_base, "r") as zf:
                            if zf.testzip() is not None:
                                raise RuntimeError("Uji integritas 7z gagal.")
                        verified = True

            elif fmt == "rar":
                rar_exe = find_rar(self.cfg)
                if not rar_exe:
                    raise RuntimeError(
                        "Pembuatan arsip RAR membutuhkan WinRAR (Rar.exe / WinRAR.exe) yang tidak ditemukan. "
                        "7-Zip hanya mendukung pembuatan ZIP dan 7z."
                    )
                engine_used = os.path.basename(rar_exe)
                rar_lvl = {0: 0, 1: 1, 2: 2, 3: 2, 4: 3, 5: 3, 6: 4, 7: 4, 8: 5, 9: 5}.get(level, 3)
                is_gui_winrar = (engine_used.lower() == "winrar.exe")
                cmd = [rar_exe, "a", "-ep1", "-r", "-y", "-m{0}".format(rar_lvl)]
                if is_gui_winrar:
                    cmd.append("-ibck")
                if split_bytes > 0:
                    cmd.append("-v{0}b".format(split_bytes))

                stdin_pw = None
                if password:
                    if is_gui_winrar:
                        # Limitation: GUI WinRAR.exe cannot read console stdin; must use switch (redacted in logs/errors)
                        cmd.append("-hp" + password)
                    else:
                        # Console Rar.exe reads a SINGLE password line from redirected stdin when -hp has no inline value
                        cmd.append("-hp")
                        stdin_pw = (password + "\n").encode("utf-8")

                if self._needs_archive_staging(items, folder_structure):
                    stage_dir = self._stage_archive_entries(items, folder_structure)
                    cmd.extend([work_base, "."])
                    self._run_subprocess_hidden(cmd, cwd=stage_dir, stdin_data=stdin_pw, redact_secrets=secrets)
                else:
                    cmd.append(work_base)
                    cmd.extend(items)
                    self._run_subprocess_hidden(cmd, stdin_data=stdin_pw, redact_secrets=secrets)

                staged_vols = _collect_work_volumes(work_base, target_stem)
                if verify_after and staged_vols:
                    vcmd = [rar_exe, "t", "-y"]
                    v_stdin = None
                    if is_gui_winrar:
                        vcmd.append("-ibck")
                    if password:
                        if is_gui_winrar:
                            vcmd.append("-p" + password)
                        else:
                            v_stdin = (password + "\n").encode("utf-8")
                    else:
                        vcmd.append("-p-")
                    vcmd.append(staged_vols[0])
                    self._run_subprocess_hidden(vcmd, stdin_data=v_stdin, redact_secrets=secrets)
                    verified = True

            if not staged_vols:
                raise RuntimeError("Tidak ada file arsip yang dihasilkan.")

            # --- COMMIT PHASE (After creation & verification succeeded inside work_dir) ---
            self._check_cancelled()
            commit_stem = target_stem
            inputs = {_output_path_key(path) for path in self.files}
            inputs.update(_output_path_key(path) for path in reserved_outputs)
            if overwrite and any(_output_path_key(path) in inputs
                                 for path in find_existing_archive_family(out_dir, commit_stem, ext)):
                overwrite = False
            if not overwrite:
                # Pre-commit TOCTOU re-check: ensure nothing appeared in out_dir while packing
                if find_existing_archive_family(out_dir, commit_stem, ext):
                    commit_stem = find_safe_archive_stem(out_dir, safe_stem, ext)
                moved_new = []
                try:
                    for sv in staged_vols:
                        self._check_cancelled()
                        dst_name = self._rename_volume_basename(os.path.basename(sv), target_stem, commit_stem, ext)
                        dst_p = os.path.join(out_dir, dst_name)
                        self._move_volume_file(sv, dst_p)
                        moved_new.append(dst_p)
                except Exception:
                    for mp in moved_new:
                        try:
                            if os.path.exists(mp):
                                os.remove(mp)
                        except OSError:
                            pass
                    raise
                final_created = moved_new
            else:
                # Overwrite with temporary backup & rollback recovery if multi-volume commit fails midway
                old_family = find_existing_archive_family(out_dir, commit_stem, ext)
                moved_old = []  # (orig_path, backup_path)
                moved_new = []
                if old_family:
                    bak_dir = tempfile.mkdtemp(prefix=".fb_", dir=out_dir)
                try:
                    for old_p in old_family:
                        self._check_cancelled()
                        bak_p = os.path.join(bak_dir, os.path.basename(old_p))
                        self._move_volume_file(old_p, bak_p)
                        moved_old.append((old_p, bak_p))

                    for sv in staged_vols:
                        self._check_cancelled()
                        dst_p = os.path.join(out_dir, os.path.basename(sv))
                        self._move_volume_file(sv, dst_p)
                        moved_new.append(dst_p)
                except Exception:
                    # Rollback newly moved partial volumes and restore old archive family intact
                    for mp in moved_new:
                        try:
                            if os.path.exists(mp):
                                os.remove(mp)
                        except OSError:
                            pass
                    for orig_p, bak_p in reversed(moved_old):
                        try:
                            if os.path.exists(bak_p):
                                os.replace(bak_p, orig_p)
                        except OSError:
                            pass
                    if bak_dir and os.path.isdir(bak_dir):
                        shutil.rmtree(bak_dir, ignore_errors=True)
                    raise
                else:
                    # Delete backup ONLY after ALL new volumes have been moved successfully
                    if bak_dir and os.path.isdir(bak_dir):
                        shutil.rmtree(bak_dir, ignore_errors=True)
                final_created = moved_new

        finally:
            password = ""
            secrets = []
            if stage_dir and os.path.isdir(stage_dir):
                shutil.rmtree(stage_dir, ignore_errors=True)
            if os.path.isdir(work_dir):
                shutil.rmtree(work_dir, ignore_errors=True)
            self._unregister_temp_artifact(work_dir)

        total_sz = sum(os.path.getsize(p) for p in final_created if os.path.isfile(p))
        return final_created, {
            "format": fmt,
            "engine": engine_used,
            "volumes": list(final_created),
            "is_split": len(final_created) > 1,
            "total_bytes": total_sz,
            "verified": verified,
            "encrypted": bool(opts.get("password")),
        }

    def run(self):
        protected_paths = {_output_path_key(path) for path in self.files}
        seen_outputs = 0

        def output_path(directory, stem, ext, overwrite=False):
            nonlocal seen_outputs
            protected_paths.update(_output_path_key(path) for path in created_files[seen_outputs:])
            seen_outputs = len(created_files)
            return get_unique_output_path(directory, stem, ext, overwrite, protected_paths)

        overwrite = bool(self.cfg.get("overwrite_existing", False))
        custom_out_dir = str(self.extra.get("output_dir", "") or "").strip()
        if custom_out_dir and os.path.isdir(custom_out_dir):
            last_out_dir = custom_out_dir
        else:
            last_out_dir = resolve_out_dir(self.files[0], self.cfg)
        created_files = []
        errors = []
        self.last_report = {}

        try:
            aid = self.action_id
            reviewed = self.extra.get("batch_review")
            if reviewed is not None and batch_preview(self.files, aid, self.cfg, self.extra) != reviewed:
                raise RuntimeError("Pratinjau batch berubah. Buka ulang pratinjau sebelum menjalankan.")

            # --- BATCH ACTIONS ---
            if aid in ("zip_pack", "sevenz_pack", "rar_pack"):
                fmt = "zip" if aid == "zip_pack" else ("7z" if aid == "sevenz_pack" else "rar")
                arc_mode = str(self.extra.get("archive_mode", "combined") or "combined")
                stem_map = dict(self.extra.get("stem_map", {}) or {})
                arc_reports = []

                if arc_mode == "separate" and len(self.files) > 1:
                    total = len(self.files)
                    for idx, item in enumerate(self.files):
                        self._check_cancelled()
                        self.progress_changed.emit(int(10 + 85 * idx / max(1, total)), os.path.basename(item))
                        item_out_dir = custom_out_dir if (custom_out_dir and os.path.isdir(custom_out_dir)) else resolve_out_dir(item, self.cfg)
                        default_s = os.path.basename(os.path.normpath(item)) if os.path.isdir(item) else os.path.splitext(os.path.basename(item))[0]
                        item_stem = stem_map.get(os.path.abspath(item), default_s)
                        last_out_dir = item_out_dir
                        vols, rep = self._pack_single_archive_unit(
                            fmt, [item], item_out_dir, item_stem, overwrite, self.extra, created_files)
                        created_files.extend(vols)
                        arc_reports.append(rep)
                else:
                    self.progress_changed.emit(15, "Mengarsipkan ke {0}...".format(fmt.upper()))
                    out_stem = str(self.extra.get("output_stem", "") or "").strip()
                    if not out_stem:
                        out_stem = suggest_output_stem(self.files, fallback="Filee_Archive")
                    vols, rep = self._pack_single_archive_unit(fmt, self.files, last_out_dir, out_stem, overwrite, self.extra)
                    created_files.extend(vols)
                    arc_reports.append(rep)

                self.last_report["archive"] = arc_reports

            elif aid in ("tar_gz_pack", "tar_pack"):
                ext = ".tar.gz" if aid == "tar_gz_pack" else ".tar"
                mode = "w:gz" if aid == "tar_gz_pack" else "w"
                out_stem = str(self.extra.get("output_stem", "") or "").strip() or suggest_output_stem(self.files, fallback="Filee_Archive")
                out_tar = output_path(last_out_dir, sanitize_filename_stem(out_stem), ext, overwrite)
                part_tar = self._make_part_path(out_tar)
                entries = self._build_collision_free_entries(self.files, folder_structure=str(self.extra.get("folder_structure", "keep")))
                with tarfile.open(part_tar, mode) as tf:
                    for idx, (src_p, arc_posix, is_empty_dir) in enumerate(entries):
                        self._check_cancelled()
                        self.progress_changed.emit(int(15 + 80 * idx / max(1, len(entries))), os.path.basename(src_p))
                        tf.add(src_p, arcname=arc_posix.rstrip("/"), recursive=False)
                self._commit_part(part_tar, out_tar)
                created_files.append(out_tar)

            elif aid in ("pdf_merge", "pdf_merge_order"):
                if not HAS_FITZ:
                    raise RuntimeError("PyMuPDF (fitz) tidak tersedia.")
                out_stem = str(self.extra.get("output_stem", "") or "").strip() or suggest_output_stem(self.files, default_suffix="_merged")
                out_pdf = output_path(last_out_dir, sanitize_filename_stem(out_stem), ".pdf", overwrite)
                part_pdf = self._make_part_path(out_pdf)
                merged = fitz.open()
                try:
                    for idx, p in enumerate(self.files):
                        self._check_cancelled()
                        self.progress_changed.emit(int(10 + 80 * idx / len(self.files)), os.path.basename(p))
                        src_doc = fitz.open(p)
                        try:
                            merged.insert_pdf(src_doc)
                        finally:
                            src_doc.close()
                    # Lossless structural merge — zero rasterization!
                    merged.save(part_pdf, garbage=3, deflate=True)
                finally:
                    merged.close()
                self._commit_part(part_pdf, out_pdf)
                created_files.append(out_pdf)

            elif aid in ("img_pdf", "img_merge_pdf_order"):
                default_suf = "_combined" if len(self.files) > 1 else ""
                out_stem = str(self.extra.get("output_stem", "") or "").strip() or suggest_output_stem(self.files, default_suffix=default_suf)
                out_pdf = output_path(last_out_dir, sanitize_filename_stem(out_stem), ".pdf", overwrite)
                part_pdf = self._make_part_path(out_pdf)
                self.progress_changed.emit(25, "Menyusun PDF Resolusi Penuh...")
                self._images_to_lossless_pdf(self.files, part_pdf)
                self._commit_part(part_pdf, out_pdf)
                created_files.append(out_pdf)

            elif aid in ("img_merge_vertical", "img_merge_jpg"):
                if not HAS_PIL:
                    raise RuntimeError("Pillow tidak tersedia.")
                # Two-pass streaming merge: avoids keeping all images decoded in RAM at once
                dims = []
                for p in self.files:
                    self._check_cancelled()
                    tmp_im = self._open_image_any(p)
                    dims.append(tmp_im.size)
                    tmp_im.close()
                max_w = max(w for w, _h in dims)
                total_h = sum(h for _w, h in dims)
                bg = (255, 255, 255, 255) if aid == "img_merge_jpg" else (255, 255, 255, 0)
                canvas = Image.new("RGBA", (max_w, total_h), bg)
                y = 0
                for p in self.files:
                    self._check_cancelled()
                    im = self._open_image_any(p).convert("RGBA")
                    canvas.paste(im, ((max_w - im.width) // 2, y), im)
                    y += im.height
                    im.close()
                out_stem = str(self.extra.get("output_stem", "") or "").strip() or suggest_output_stem(self.files, default_suffix="_merged")
                safe_s = sanitize_filename_stem(out_stem)
                if aid == "img_merge_jpg":
                    out_p = output_path(last_out_dir, safe_s, ".jpg", overwrite)
                    part_p = self._make_part_path(out_p)
                    self._save_jpg_hq(canvas, part_p)
                else:
                    out_p = output_path(last_out_dir, safe_s, ".png", overwrite)
                    part_p = self._make_part_path(out_p)
                    self._save_png_lossless(canvas, part_p)
                canvas.close()
                self._commit_part(part_p, out_p)
                gc.collect()
                created_files.append(out_p)

            elif aid == "text_merge":
                out_stem = str(self.extra.get("output_stem", "") or "").strip() or suggest_output_stem(self.files, default_suffix="_merged")
                out_p = output_path(last_out_dir, sanitize_filename_stem(out_stem), ".txt", overwrite)
                part_p = self._make_part_path(out_p)
                chunks = []
                for p in self.files:
                    self._check_cancelled()
                    chunks.append("=== {0} ===\n{1}".format(os.path.basename(p), read_text_smart(p)))
                with open(part_p, "w", encoding="utf-8") as f:
                    f.write("\n\n".join(chunks))
                self._commit_part(part_p, out_p)
                created_files.append(out_p)

            elif aid in ("media_merge_video", "media_merge_audio"):
                ffmpeg = find_ffmpeg(self.cfg)
                if not ffmpeg:
                    raise RuntimeError("FFmpeg tidak ditemukan.")
                ext = os.path.splitext(self.files[0])[1].lower()
                out_stem = str(self.extra.get("output_stem", "") or "").strip() or suggest_output_stem(self.files, default_suffix="_merged")
                out_p = output_path(last_out_dir, sanitize_filename_stem(out_stem), ext, overwrite)
                self._register_temp_artifact(out_p)
                fd, lst_file = tempfile.mkstemp(prefix="filee_concat_", suffix=".txt")
                try:
                    with os.fdopen(fd, "w", encoding="utf-8") as f:
                        for p in self.files:
                            safe_p = os.path.abspath(p).replace("\\", "/").replace("'", "'\\''")
                            f.write("file '{0}'\n".format(safe_p))
                    cmd = [ffmpeg, "-y", "-f", "concat", "-safe", "0", "-i", lst_file, "-c", "copy", out_p]
                    self._run_subprocess_hidden(cmd)
                finally:
                    try:
                        os.remove(lst_file)
                    except OSError:
                        pass
                self._unregister_temp_artifact(out_p)
                if os.path.exists(out_p):
                    created_files.append(out_p)

            # --- PER-FILE ACTIONS ---
            else:
                total = len(self.files)
                stem_map = dict(self.extra.get("stem_map", {}) or {})
                comp_reports = []
                for idx, src in enumerate(self.files):
                    self._check_cancelled()
                    pct = int(5 + (90.0 * idx / max(1, total)))
                    bname = os.path.basename(src)
                    stem, ext_in = os.path.splitext(bname)
                    ext_in = ext_in.lower()
                    stem, has_custom_stem = _conversion_stem(src, stem_map)
                    out_dir = custom_out_dir if (custom_out_dir and os.path.isdir(custom_out_dir)) else resolve_out_dir(src, self.cfg)
                    last_out_dir = out_dir
                    self.progress_changed.emit(pct, bname)
                    self._check_cancelled()

                    try:
                        if aid == "file_sha256":
                            if not os.path.isfile(src):
                                raise RuntimeError("Checksum SHA-256 hanya dapat dibuat untuk file, bukan folder.")
                            digest = hashlib.sha256()
                            temp_checksum = None
                            read_bytes = 0
                            try:
                                with open(src, "rb") as source_file:
                                    before = os.fstat(source_file.fileno())
                                    total_bytes = before.st_size
                                    while True:
                                        self._check_cancelled()
                                        chunk = source_file.read(1024 * 1024)
                                        if not chunk:
                                            break
                                        digest.update(chunk)
                                        read_bytes += len(chunk)
                                        if total_bytes:
                                            self.progress_changed.emit(
                                                min(95, int(5 + 90 * read_bytes / total_bytes)),
                                                "SHA-256: " + bname,
                                            )
                                    after = os.fstat(source_file.fileno())
                                current = os.stat(src)
                                def file_signature(stat_result):
                                    mtime_ns = getattr(stat_result, "st_mtime_ns", None)
                                    if mtime_ns is None:
                                        mtime_ns = int(getattr(stat_result, "st_mtime", 0) * 1000000000)
                                    return (stat_result.st_size, mtime_ns,
                                            getattr(stat_result, "st_ino", 0), getattr(stat_result, "st_dev", 0))
                                if file_signature(before) != file_signature(after) or file_signature(after) != file_signature(current):
                                    raise RuntimeError("File berubah saat SHA-256 dihitung; jalankan ulang setelah file stabil.")
                                self._check_cancelled()
                                out_p = output_path(out_dir, bname, ".sha256", overwrite)
                                fd, temp_checksum = tempfile.mkstemp(prefix=".filee_sha256_", suffix=".tmp", dir=out_dir)
                                self._register_temp_artifact(temp_checksum)
                                try:
                                    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as checksum_file:
                                        checksum_file.write("{0} *{1}\n".format(digest.hexdigest(), bname))
                                        checksum_file.flush()
                                        os.fsync(checksum_file.fileno())
                                    self._check_cancelled()
                                    if overwrite:
                                        os.replace(temp_checksum, out_p)
                                    else:
                                        os.rename(temp_checksum, out_p)
                                    self._unregister_temp_artifact(temp_checksum)
                                    temp_checksum = None
                                finally:
                                    if temp_checksum and os.path.exists(temp_checksum):
                                        try:
                                            os.remove(temp_checksum)
                                        except OSError:
                                            pass
                                    if temp_checksum:
                                        self._unregister_temp_artifact(temp_checksum)
                                created_files.append(out_p)
                            finally:
                                if temp_checksum:
                                    self._unregister_temp_artifact(temp_checksum)
                            continue

                        # 1. IMAGES (Full Quality / Lossless by default)
                        if aid in (
                            "img_jpg", "img_jpg_comp", "img_compress_smart", "img_compress_custom", "img_png", "img_webp", "img_gif", "img_trace_svg",
                            "img_tiff", "img_bmp", "img_ico", "img_icns", "img_half_size",
                            "img_upscale_2x", "img_upscale_4x", "img_watermark",
                            "img_grayscale", "strip_metadata"
                        ):
                            if aid == "strip_metadata" and ext_in == ".pdf":
                                if not HAS_FITZ:
                                    raise RuntimeError("PyMuPDF tidak tersedia.")
                                doc = fitz.open(src)
                                doc.set_metadata({})
                                out_p = output_path(out_dir, stem + "_clean", ".pdf", overwrite)
                                doc.save(out_p, garbage=3, deflate=True)
                                doc.close()
                                created_files.append(out_p)
                                continue

                            im = self._open_image_any(src)
                            if aid == "img_jpg":
                                out_p = output_path(out_dir, stem, ".jpg", overwrite)
                                self._save_jpg_hq(im, out_p)
                            elif aid == "img_jpg_comp":
                                out_p = output_path(out_dir, stem if has_custom_stem else (stem + "_70"), ".jpg", overwrite)
                                self._save_jpg_hq(im, out_p, quality=int(self.cfg.get("jpeg_compress_quality", 70)))
                            elif aid == "img_compress_smart":
                                smart_stem = stem if has_custom_stem else (stem + "_compressed")
                                if self._is_animated_image(im):
                                    out_ext = image_compression_extension(src, smart=True, image=im)
                                    out_p = output_path(out_dir, smart_stem, out_ext, overwrite)
                                    encoder = self._animation_encoder(im, out_ext)
                                    data = encoder(im.size, 75) if encoder is not None else None
                                    im.close()
                                    self._write_image_compression(src, out_p, out_ext, data)
                                elif ext_in == ".png":
                                    out_p = output_path(out_dir, smart_stem, ".png", overwrite)
                                    q_im = im.convert("RGBA").quantize(colors=256, method=Image.FASTOCTREE)
                                    q_im.save(out_p, "PNG", optimize=True)
                                elif ext_in == ".webp":
                                    out_p = output_path(out_dir, smart_stem, ".webp", overwrite)
                                    im.save(out_p, "WEBP", quality=75, method=6)
                                else:
                                    out_p = output_path(out_dir, smart_stem, ".jpg", overwrite)
                                    self._save_jpg_hq(im, out_p, quality=75, strip_meta=True)
                            elif aid == "img_compress_custom":
                                target_bytes = int(self.extra.get("target_bytes", 300 * 1024))
                                priority = str(self.extra.get("priority", "") or "")
                                if not priority:
                                    priority = "quality" if bool(self.extra.get("anti_pecah", True)) else "size"
                                anti_pecah = (priority == "quality")
                                aggressive_pass = (priority == "size_harder")
                                default_min_q = 80 if anti_pecah else (35 if aggressive_pass else 55)
                                min_q = int(self.extra.get("min_quality", default_min_q))
                                orig_bytes = os.path.getsize(src)
                                out_ext = image_compression_extension(src, image=im)
                                out_stem_use = stem if has_custom_stem else (stem + "_custom")
                                out_p = output_path(out_dir, out_stem_use, out_ext, overwrite)

                                def encode_static(size, quality):
                                    buf = io.BytesIO()
                                    pil_obj = im if size == im.size else im.resize(size, Image.LANCZOS)
                                    if out_ext == ".png":
                                        if not anti_pecah:
                                            pil_obj = pil_obj.convert("RGBA").quantize(colors=256, method=Image.FASTOCTREE)
                                        pil_obj.save(buf, "PNG", optimize=True)
                                    elif out_ext == ".gif":
                                        pil_obj.save(buf, "GIF", optimize=True)
                                    elif out_ext == ".webp":
                                        pil_obj.save(buf, "WEBP", quality=quality, method=6)
                                    else:
                                        kw = {"quality": quality, "optimize": True}
                                        if quality >= 85:
                                            kw["subsampling"] = 0
                                        self._flatten_to_rgb(pil_obj).save(buf, "JPEG", **kw)
                                    return buf.getvalue()

                                encoder = (self._animation_encoder(im, out_ext)
                                           if self._is_animated_image(im) else encode_static)
                                best_bytes = None
                                if encoder is not None:
                                    # Both modes can reach the requested size. Quality priority
                                    # first tries the full resolution down to min_quality; only
                                    # then does it resize as little as possible. Size priority is
                                    # more aggressive about quality, but also searches fully.
                                    floor = 1
                                    best_bytes = self._search_image_size(
                                        im.size, encoder, target_bytes, min_q,
                                        out_ext in (".jpg", ".jpeg", ".webp"), floor)
                                im.close()
                                self._write_image_compression(src, out_p, out_ext, best_bytes)
                                actual_bytes = os.path.getsize(out_p)
                                comp_reports.append({
                                    "src": src,
                                    "out": out_p,
                                    "orig_bytes": orig_bytes,
                                    "target_bytes": target_bytes,
                                    "actual_bytes": actual_bytes,
                                    "target_met": actual_bytes <= target_bytes,
                                    "rasterized": False,
                                    "priority": priority,
                                    "is_pdf": False,
                                })
                            elif aid == "img_png":
                                out_p = output_path(out_dir, stem, ".png", overwrite)
                                if self._is_animated_image(im):
                                    self._save_animated_image(im, out_p, "PNG")
                                else:
                                    self._save_png_lossless(im, out_p)
                            elif aid == "img_webp":
                                out_p = output_path(out_dir, stem, ".webp", overwrite)
                                if self._is_animated_image(im):
                                    self._save_animated_image(im, out_p, "WEBP")
                                else:
                                    im.save(
                                        out_p, "WEBP",
                                        quality=int(self.cfg.get("webp_quality", 95)),
                                        lossless=bool(self.cfg.get("webp_lossless", False)),
                                        method=4,
                                    )
                            elif aid == "img_gif":
                                out_p = output_path(out_dir, stem, ".gif", overwrite)
                                if self._is_animated_image(im):
                                    self._save_animated_image(im, out_p, "GIF")
                                else:
                                    im.convert("RGBA").save(out_p, "GIF")
                            elif aid == "img_trace_svg":
                                out_p = output_path(out_dir, stem, ".svg", overwrite)
                                q_im = im.convert("RGBA")
                                if max(q_im.width, q_im.height) > 256:
                                    q_im.thumbnail((256, 256), Image.LANCZOS)
                                px = q_im.load()
                                w_px, h_px = q_im.size
                                svg_rects = []
                                for y_i in range(h_px):
                                    x_i = 0
                                    while x_i < w_px:
                                        r_c, g_c, b_c, a_c = px[x_i, y_i]
                                        if a_c < 16:
                                            x_i += 1
                                            continue
                                        run_len = 1
                                        while x_i + run_len < w_px and px[x_i + run_len, y_i] == (r_c, g_c, b_c, a_c):
                                            run_len += 1
                                        op_attr = ' fill-opacity="{0:.2f}"'.format(a_c / 255.0) if a_c < 255 else ""
                                        svg_rects.append(
                                            '<rect x="{0}" y="{1}" width="{2}" height="1" fill="#{3:02X}{4:02X}{5:02X}"{6}/>'.format(
                                                x_i, y_i, run_len, r_c, g_c, b_c, op_attr
                                            )
                                        )
                                        x_i += run_len
                                svg_doc = (
                                    '<?xml version="1.0" encoding="UTF-8"?>\n'
                                    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {0} {1}" width="{0}" height="{1}" shape-rendering="crispEdges">\n'
                                    '{2}\n</svg>\n'
                                ).format(w_px, h_px, "\n".join(svg_rects))
                                with open(out_p, "w", encoding="utf-8") as sf:
                                    sf.write(svg_doc)

                            elif aid == "img_tiff":
                                out_p = output_path(out_dir, stem, ".tiff", overwrite)
                                im.save(out_p, "TIFF", compression="tiff_deflate")
                            elif aid == "img_bmp":
                                out_p = output_path(out_dir, stem, ".bmp", overwrite)
                                self._flatten_to_rgb(im).save(out_p, "BMP")
                            elif aid == "img_ico":
                                out_p = output_path(out_dir, stem, ".ico", overwrite)
                                ico_sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
                                im.convert("RGBA").save(out_p, format="ICO", sizes=ico_sizes)
                            elif aid == "img_icns":
                                out_p = output_path(out_dir, stem, ".icns", overwrite)
                                im.convert("RGBA").save(out_p, format="ICNS")
                            elif aid in ("img_upscale_2x", "img_upscale_4x"):
                                scale = 4 if aid == "img_upscale_4x" else 2
                                self.progress_changed.emit(25, "Upscaling {0}x HD...".format(scale))
                                up = self._fast_upscale_image(im, scale)
                                self.progress_changed.emit(75, "Menyimpan hasil HD...")
                                out_ext = ext_in if ext_in in (".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tiff") else ".png"
                                out_p = output_path(out_dir, "{0}_{1}x".format(stem, scale), out_ext, overwrite)
                                if out_ext in (".jpg", ".jpeg"):
                                    self._save_jpg_hq(up, out_p)
                                elif out_ext == ".webp":
                                    up.save(out_p, "WEBP", quality=int(self.cfg.get("webp_quality", 95)), method=4)
                                elif out_ext in (".tif", ".tiff"):
                                    up.save(out_p, "TIFF", compression="tiff_deflate")
                                elif out_ext == ".bmp":
                                    self._flatten_to_rgb(up).save(out_p, "BMP")
                                else:
                                    self._save_png_lossless(up, out_p)
                                up.close()
                                del up
                            elif aid == "img_watermark":
                                from PIL import ImageDraw, ImageFont
                                wm_text = str(self.extra.get("text", "RAHASIA") or "RAHASIA")
                                wm_pos = str(self.extra.get("position", "center_diag"))
                                wm_hex = str(self.extra.get("color", "#808080")).lstrip("#")
                                wm_op = max(0.05, min(1.0, float(self.extra.get("opacity", 0.30))))
                                wm_size = max(12, int(self.extra.get("font_size", 42)))
                                try:
                                    r_c = int(wm_hex[0:2], 16)
                                    g_c = int(wm_hex[2:4], 16)
                                    b_c = int(wm_hex[4:6], 16)
                                except Exception:
                                    r_c, g_c, b_c = 128, 128, 128
                                alpha_c = int(round(255 * wm_op))

                                base_rgba = im.convert("RGBA")
                                bw, bh = base_rgba.size
                                scaled_fs = max(14, int(round(wm_size * max(bw, bh) / 1000.0)))
                                font_obj = None
                                for fpath in (
                                    r"C:\Windows\Fonts\segoeuib.ttf",
                                    r"C:\Windows\Fonts\segoeui.ttf",
                                    r"C:\Windows\Fonts\arialbd.ttf",
                                    r"C:\Windows\Fonts\arial.ttf",
                                ):
                                    if os.path.exists(fpath):
                                        try:
                                            font_obj = ImageFont.truetype(fpath, scaled_fs)
                                            break
                                        except Exception:
                                            pass
                                if font_obj is None:
                                    font_obj = ImageFont.load_default()

                                overlay = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
                                tmp_d = ImageDraw.Draw(overlay)
                                bbox = tmp_d.textbbox((0, 0), wm_text, font=font_obj)
                                tw, th = max(1, bbox[2] - bbox[0]), max(1, bbox[3] - bbox[1])

                                def _make_stamp(rot_deg=0):
                                    st = Image.new("RGBA", (tw + 24, th + 24), (0, 0, 0, 0))
                                    sd = ImageDraw.Draw(st)
                                    sd.text((12 - bbox[0], 12 - bbox[1]), wm_text, font=font_obj, fill=(r_c, g_c, b_c, alpha_c))
                                    if rot_deg:
                                        st = st.rotate(rot_deg, expand=True, resample=Image.BICUBIC)
                                    return st

                                if wm_pos == "center_diag":
                                    st = _make_stamp(35)
                                    overlay.alpha_composite(st, ((bw - st.width) // 2, (bh - st.height) // 2))
                                elif wm_pos == "tiled":
                                    st = _make_stamp(35)
                                    step_x = max(st.width + 60, bw // 3)
                                    step_y = max(st.height + 60, bh // 3)
                                    for yy in range(-st.height // 2, bh + st.height, step_y):
                                        for xx in range(-st.width // 2, bw + st.width, step_x):
                                            overlay.alpha_composite(st, (xx, yy))
                                else:
                                    st = _make_stamp(0)
                                    pad = max(16, min(bw, bh) // 30)
                                    if wm_pos == "bottom_right":
                                        px_o, py_o = bw - st.width - pad, bh - st.height - pad
                                    elif wm_pos == "bottom_left":
                                        px_o, py_o = pad, bh - st.height - pad
                                    elif wm_pos == "top_center":
                                        px_o, py_o = (bw - st.width) // 2, pad
                                    else:
                                        px_o, py_o = (bw - st.width) // 2, (bh - st.height) // 2
                                    overlay.alpha_composite(st, (px_o, py_o))

                                merged = Image.alpha_composite(base_rgba, overlay)
                                out_ext = ext_in if ext_in in (".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tiff") else ".png"
                                out_p = output_path(out_dir, stem + "_watermark", out_ext, overwrite)
                                if out_ext in (".jpg", ".jpeg"):
                                    self._save_jpg_hq(merged.convert("RGB"), out_p)
                                elif out_ext == ".webp":
                                    merged.save(out_p, "WEBP", quality=int(self.cfg.get("webp_quality", 95)), method=6)
                                elif out_ext == ".tiff":
                                    merged.save(out_p, "TIFF", compression="tiff_deflate")
                                elif out_ext == ".bmp":
                                    merged.convert("RGB").save(out_p, "BMP")
                                else:
                                    self._save_png_lossless(merged, out_p)
                            elif aid == "img_half_size":
                                new_w = max(1, im.width // 2)
                                new_h = max(1, im.height // 2)
                                resized = im.resize((new_w, new_h), Image.LANCZOS)
                                out_ext = ext_in if ext_in in (".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tiff") else ".png"
                                out_p = output_path(out_dir, stem + "_50", out_ext, overwrite)
                                if out_ext in (".jpg", ".jpeg"):
                                    self._save_jpg_hq(resized, out_p)
                                else:
                                    self._save_png_lossless(resized, out_p)
                            elif aid == "img_grayscale":
                                gray = ImageOps.grayscale(im)
                                out_ext = ext_in if ext_in in (".jpg", ".jpeg", ".png", ".webp") else ".png"
                                out_p = output_path(out_dir, stem + "_gray", out_ext, overwrite)
                                if out_ext in (".jpg", ".jpeg"):
                                    gray.save(out_p, "JPEG", quality=int(self.cfg.get("jpeg_quality", 98)), optimize=True)
                                else:
                                    gray.save(out_p, "PNG", optimize=True)
                            elif aid == "strip_metadata":
                                src_im = im.convert("RGBA") if im.mode in ("P", "PA", "LA") else im
                                clean = Image.frombytes(src_im.mode, src_im.size, src_im.tobytes())
                                out_ext = ext_in if ext_in in (".jpg", ".jpeg", ".png", ".webp") else ".png"
                                out_p = output_path(out_dir, stem + "_clean", out_ext, overwrite)
                                if out_ext in (".jpg", ".jpeg"):
                                    self._save_jpg_hq(clean, out_p, strip_meta=True)
                                elif out_ext == ".webp":
                                    clean.save(out_p, "WEBP", quality=int(self.cfg.get("webp_quality", 95)), method=4)
                                else:
                                    self._save_png_lossless(clean, out_p, strip_meta=True)
                                clean.close()
                                del clean
                            created_files.append(out_p)

                        # 2. SVG VECTOR
                        elif aid.startswith("svg_"):
                            if aid == "svg_pdf":
                                out_p = output_path(out_dir, stem, ".pdf", overwrite)
                                self._svg_to_vector_pdf(src, out_p)
                                created_files.append(out_p)
                            else:
                                qimg = self._render_svg_qimage(src)
                                if aid == "svg_png":
                                    out_p = output_path(out_dir, stem, ".png", overwrite)
                                    qimg.save(out_p, "PNG")
                                elif aid == "svg_jpg":
                                    out_p = output_path(out_dir, stem, ".jpg", overwrite)
                                    self._save_jpg_hq(self._qimage_to_pil(qimg), out_p)
                                elif aid == "svg_webp":
                                    out_p = output_path(out_dir, stem, ".webp", overwrite)
                                    self._qimage_to_pil(qimg).save(out_p, "WEBP", quality=int(self.cfg.get("webp_quality", 95)), method=6)
                                elif aid == "svg_ico":
                                    out_p = output_path(out_dir, stem, ".ico", overwrite)
                                    ico_sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
                                    self._qimage_to_pil(qimg).save(out_p, format="ICO", sizes=ico_sizes)
                                elif aid == "svg_tiff":
                                    out_p = output_path(out_dir, stem, ".tiff", overwrite)
                                    self._qimage_to_pil(qimg).save(out_p, "TIFF", compression="tiff_deflate")
                                elif aid == "svg_bmp":
                                    out_p = output_path(out_dir, stem, ".bmp", overwrite)
                                    self._flatten_to_rgb(self._qimage_to_pil(qimg)).save(out_p, "BMP")
                                elif aid == "svg_icns":
                                    out_p = output_path(out_dir, stem, ".icns", overwrite)
                                    self._qimage_to_pil(qimg).save(out_p, format="ICNS")
                                created_files.append(out_p)

                        # 3. PDF (Lossless structural ops + 300 DPI rendering)
                        elif aid.startswith("pdf_"):
                            if not HAS_FITZ:
                                raise RuntimeError("PyMuPDF (fitz) tidak tersedia.")
                            dpi = int(self.cfg.get("pdf_dpi", 300))

                            if aid in ("pdf_to_png", "pdf_to_jpg", "pdf_to_tiff", "pdf_to_webp"):
                                doc = fitz.open(src)
                                ext_out = {
                                    "pdf_to_png": ".png",
                                    "pdf_to_jpg": ".jpg",
                                    "pdf_to_tiff": ".tiff",
                                    "pdf_to_webp": ".webp",
                                }[aid]
                                for pno in range(len(doc)):
                                    self._check_cancelled()
                                    page = doc.load_page(pno)
                                    pil_im = self._render_pdf_page_pil(page, dpi)
                                    pstem = "{0}_page_{1:03d}".format(stem, pno + 1)
                                    out_p = output_path(out_dir, pstem, ext_out, overwrite)
                                    if aid == "pdf_to_jpg":
                                        self._save_jpg_hq(pil_im, out_p)
                                    elif aid == "pdf_to_png":
                                        self._save_png_lossless(pil_im, out_p)
                                    elif aid == "pdf_to_webp":
                                        pil_im.save(
                                            out_p, "WEBP",
                                            quality=int(self.cfg.get("webp_quality", 95)),
                                            lossless=bool(self.cfg.get("webp_lossless", False)),
                                            method=6,
                                        )
                                    else:
                                        pil_im.save(out_p, "TIFF", compression="tiff_deflate", dpi=(dpi, dpi))
                                    created_files.append(out_p)
                                doc.close()

                            elif aid == "pdf_extract_images":
                                doc = fitz.open(src)
                                if doc.needs_pass:
                                    doc.close()
                                    raise RuntimeError("PDF ini terkunci. Buka kuncinya sebelum mengekstrak gambar.")
                                sub_dir = output_path(out_dir, stem + "_images", "", overwrite)
                                extracted = []
                                seen_xrefs = set()
                                try:
                                    for pno in range(len(doc)):
                                        self._check_cancelled()
                                        page = doc.load_page(pno)
                                        for image_info in page.get_images(full=True):
                                            xref = int(image_info[0])
                                            if xref <= 0 or xref in seen_xrefs:
                                                continue
                                            seen_xrefs.add(xref)
                                            data = doc.extract_image(xref)
                                            image_bytes = data.get("image")
                                            if not image_bytes:
                                                continue
                                            ext = str(data.get("ext", "bin")).lower()
                                            if not re.match(r"^[a-z0-9]{1,8}$", ext):
                                                ext = "bin"
                                            extracted.append((pno + 1, ext, image_bytes))
                                    if not extracted:
                                        raise RuntimeError("PDF ini tidak memiliki gambar tertanam yang dapat diekstrak.")
                                    os.makedirs(sub_dir, exist_ok=True)
                                    for image_no, item in enumerate(extracted, 1):
                                        self._check_cancelled()
                                        page_no, ext, image_bytes = item
                                        out_p = os.path.join(
                                            sub_dir,
                                            "{0}_image_{1:03d}_p{2:03d}.{3}".format(stem, image_no, page_no, ext),
                                        )
                                        with open(out_p, "wb") as image_file:
                                            image_file.write(image_bytes)
                                        created_files.append(out_p)
                                finally:
                                    doc.close()

                            elif aid == "pdf_long_image":
                                doc = fitz.open(src)
                                pages_im = [self._render_pdf_page_pil(doc.load_page(i), dpi) for i in range(len(doc))]
                                doc.close()
                                if pages_im:
                                    max_w = max(im.width for im in pages_im)
                                    tot_h = sum(im.height for im in pages_im)
                                    canvas = Image.new("RGB", (max_w, tot_h), (255, 255, 255))
                                    y = 0
                                    for im in pages_im:
                                        canvas.paste(im, ((max_w - im.width) // 2, y))
                                        y += im.height
                                    out_p = output_path(out_dir, stem + "_long", ".png", overwrite)
                                    self._save_png_lossless(canvas, out_p)
                                    created_files.append(out_p)

                            elif aid == "pdf_to_cbz":
                                doc = fitz.open(src)
                                out_p = output_path(out_dir, stem, ".cbz", overwrite)
                                with zipfile.ZipFile(out_p, "w", zipfile.ZIP_STORED) as zf:
                                    for pno in range(len(doc)):
                                        pil_im = self._render_pdf_page_pil(doc.load_page(pno), dpi)
                                        buf = io.BytesIO()
                                        pil_im.save(buf, "PNG")
                                        zf.writestr("{0:03d}.png".format(pno + 1), buf.getvalue())
                                doc.close()
                                created_files.append(out_p)

                            elif aid == "pdf_to_txt":
                                doc = fitz.open(src)
                                pages_txt = []
                                total_p = len(doc)
                                for i in range(total_p):
                                    ptxt = doc.load_page(i).get_text("text", sort=True).strip()
                                    if total_p > 1:
                                        pages_txt.append("--- Halaman {0} ---\n{1}".format(i + 1, ptxt))
                                    else:
                                        pages_txt.append(ptxt)
                                doc.close()
                                out_p = output_path(out_dir, stem, ".txt", overwrite)
                                with open(out_p, "w", encoding="utf-8") as f:
                                    f.write("\n\n".join(pages_txt))
                                created_files.append(out_p)

                            elif aid == "pdf_to_md":
                                doc = fitz.open(src)
                                md_blocks = []
                                for i in range(len(doc)):
                                    page = doc.load_page(i)
                                    if i > 0:
                                        md_blocks.append("---")
                                    # Extract tables if PyMuPDF supports find_tables
                                    if hasattr(page, "find_tables"):
                                        try:
                                            tset = page.find_tables()
                                            for tb in tset.tables:
                                                trows = tb.extract()
                                                if trows:
                                                    hdr = [str(c or "").replace("\n", " ").strip() for c in trows[0]]
                                                    md_blocks.append("| " + " | ".join(hdr) + " |")
                                                    md_blocks.append("| " + " | ".join("---" for _ in hdr) + " |")
                                                    for r in trows[1:]:
                                                        cells = [str(c or "").replace("\n", " ").strip() for c in r]
                                                        md_blocks.append("| " + " | ".join(cells) + " |")
                                        except Exception:
                                            pass
                                    pdict = page.get_text("dict", sort=True)
                                    for blk in pdict.get("blocks", []):
                                        if blk.get("type") != 0:
                                            continue
                                        for line in blk.get("lines", []):
                                            spans = line.get("spans", [])
                                            txt_line = "".join(s.get("text", "") for s in spans).strip()
                                            if not txt_line:
                                                continue
                                            max_sz = max((s.get("size", 10.0) for s in spans), default=10.0)
                                            if max_sz >= 18.0:
                                                md_blocks.append("# " + txt_line)
                                            elif max_sz >= 14.0:
                                                md_blocks.append("## " + txt_line)
                                            else:
                                                md_blocks.append(txt_line)
                                doc.close()
                                out_p = output_path(out_dir, stem, ".md", overwrite)
                                with open(out_p, "w", encoding="utf-8") as f:
                                    f.write("\n\n".join(md_blocks))
                                created_files.append(out_p)

                            elif aid == "pdf_to_html":
                                doc = fitz.open(src)
                                page_divs = []
                                for i in range(len(doc)):
                                    p_html = doc.load_page(i).get_text("html")
                                    page_divs.append('<div class="pdf-page">{0}</div>'.format(p_html))
                                doc.close()
                                out_p = output_path(out_dir, stem, ".html", overwrite)
                                html_doc = (
                                    "<!DOCTYPE html><html><head><meta charset='utf-8'>"
                                    "<style>body{background:#e5e7eb;margin:0;padding:24px;font-family:'Segoe UI',sans-serif;}"
                                    ".pdf-page{background:#fff;margin:0 auto 24px auto;padding:20px;box-shadow:0 4px 16px rgba(0,0,0,0.12);"
                                    "border-radius:6px;max-width:960px;overflow:auto;position:relative;}</style>"
                                    "</head><body>" + "\n".join(page_divs) + "</body></html>"
                                )
                                with open(out_p, "w", encoding="utf-8") as f:
                                    f.write(html_doc)
                                created_files.append(out_p)

                            elif aid == "pdf_to_xlsx":
                                doc = fitz.open(src)
                                all_rows = []
                                for i in range(len(doc)):
                                    page = doc.load_page(i)
                                    found_tbl = False
                                    if hasattr(page, "find_tables"):
                                        try:
                                            tset = page.find_tables()
                                            for tb in tset.tables:
                                                trows = tb.extract()
                                                if trows:
                                                    found_tbl = True
                                                    for r in trows:
                                                        all_rows.append([str(c or "").strip() for c in r])
                                                    all_rows.append([])
                                        except Exception:
                                            pass
                                    if not found_tbl:
                                        for ln in page.get_text("text", sort=True).splitlines():
                                            s_ln = ln.strip()
                                            if s_ln:
                                                cols = re.split(r"\s{2,}", s_ln)
                                                all_rows.append(cols)
                                doc.close()
                                if not all_rows:
                                    all_rows = [["PDF tanpa teks/tabel terdeteksi"]]
                                out_p = output_path(out_dir, stem, ".xlsx", overwrite)
                                write_xlsx_from_rows(all_rows, out_p)
                                created_files.append(out_p)

                            elif aid == "pdf_to_pptx":
                                doc = fitz.open(src)
                                slide_dpi = min(dpi, 220)
                                slide_items = []
                                for i in range(len(doc)):
                                    pil_im = self._render_pdf_page_pil(doc.load_page(i), slide_dpi)
                                    buf = io.BytesIO()
                                    pil_im.save(buf, "PNG", optimize=True)
                                    slide_items.append((buf.getvalue(), pil_im.width, pil_im.height))
                                doc.close()
                                out_p = output_path(out_dir, stem, ".pptx", overwrite)
                                write_pptx_from_images(slide_items, out_p)
                                created_files.append(out_p)

                            elif aid == "pdf_to_docx":
                                out_p = output_path(out_dir, stem, ".docx", overwrite)
                                done_docx = False
                                if HAS_PDF2DOCX:
                                    try:
                                        cv = Pdf2DocxConverter(src)
                                        try:
                                            cv.convert(out_p, start=0, end=None)
                                        finally:
                                            cv.close()
                                        if os.path.exists(out_p) and os.path.getsize(out_p) > 0:
                                            done_docx = True
                                    except Exception:
                                        done_docx = False
                                if not done_docx:
                                    soffice = find_soffice(self.cfg)
                                    if soffice:
                                        self._run_soffice(soffice, src, "docx", out_dir)
                                        exp = os.path.join(out_dir, stem + ".docx")
                                        if os.path.exists(exp):
                                            done_docx = True
                                            created_files.append(exp)
                                if not done_docx:
                                    # Smart fallback: text + 300 DPI embedded image for scanned pages
                                    doc = fitz.open(src)
                                    if HAS_PYTHON_DOCX:
                                        wdoc = python_docx.Document()
                                        for i in range(len(doc)):
                                            page = doc.load_page(i)
                                            ptxt = page.get_text("text", sort=True).strip()
                                            if ptxt:
                                                for para_line in ptxt.splitlines():
                                                    wdoc.add_paragraph(para_line)
                                            else:
                                                pil_im = self._render_pdf_page_pil(page, dpi)
                                                buf = io.BytesIO()
                                                pil_im.save(buf, "PNG")
                                                buf.seek(0)
                                                wdoc.add_picture(buf, width=DocxInches(6.5))
                                            if i < len(doc) - 1:
                                                wdoc.add_page_break()
                                        wdoc.save(out_p)
                                    else:
                                        text_all = "\n\n".join(doc.load_page(i).get_text("text") for i in range(len(doc)))
                                        write_docx_from_text(text_all or "[PDF tanpa teks terdeteksi]", out_p)
                                    doc.close()
                                    created_files.append(out_p)
                                elif out_p not in created_files and os.path.exists(out_p):
                                    created_files.append(out_p)

                            elif aid == "pdf_split":
                                doc = fitz.open(src)
                                range_str = self.extra.get("page_range", "")
                                split_mode = self.extra.get("split_mode", "separate")
                                if split_mode == "groups":
                                    groups = parse_page_groups(self.extra.get("page_groups", ""), len(doc))
                                elif split_mode == "chunks":
                                    try:
                                        chunk_size = max(1, int(self.extra.get("chunk_size", 1)))
                                    except (TypeError, ValueError):
                                        chunk_size = 1
                                    selected = parse_page_ranges(range_str, len(doc))
                                    groups = [selected[i:i + chunk_size] for i in range(0, len(selected), chunk_size)]
                                elif split_mode == "bookmarks":
                                    selected = parse_page_ranges(range_str, len(doc))
                                    groups = parse_bookmark_groups(
                                        doc.get_toc(), len(doc), self.extra.get("bookmark_level", 1), selected
                                    )
                                else:
                                    groups = [parse_page_ranges(range_str, len(doc))]
                                if not groups or not any(groups):
                                    doc.close()
                                    raise RuntimeError("Rentang halaman tidak valid atau di luar jumlah halaman PDF.")
                                if split_mode == "extract_one":
                                    indices = groups[0]
                                    new_doc = fitz.open()
                                    for i in indices:
                                        new_doc.insert_pdf(doc, from_page=i, to_page=i)
                                    out_p = output_path(out_dir, stem + "_extracted", ".pdf", overwrite)
                                    new_doc.save(out_p, deflate=True)
                                    new_doc.close()
                                    created_files.append(out_p)
                                elif split_mode in ("groups", "chunks"):
                                    sub_dir = output_path(out_dir, stem + "_parts", "", overwrite)
                                    os.makedirs(sub_dir, exist_ok=True)
                                    for group_no, indices in enumerate(groups, 1):
                                        self._check_cancelled()
                                        part_doc = fitz.open()
                                        for i in indices:
                                            part_doc.insert_pdf(doc, from_page=i, to_page=i)
                                        out_p = os.path.join(sub_dir, "{0}_part_{1:03d}.pdf".format(stem, group_no))
                                        part_doc.save(out_p, deflate=True)
                                        part_doc.close()
                                        created_files.append(out_p)
                                else:
                                    indices = groups[0]
                                    sub_dir = output_path(out_dir, stem + "_pages", "", overwrite)
                                    os.makedirs(sub_dir, exist_ok=True)
                                    for i in indices:
                                        single = fitz.open()
                                        single.insert_pdf(doc, from_page=i, to_page=i)
                                        out_p = os.path.join(sub_dir, "{0}_p{1:03d}.pdf".format(stem, i + 1))
                                        single.save(out_p, deflate=True)
                                        single.close()
                                        created_files.append(out_p)
                                doc.close()

                            elif aid in ("pdf_rotate_left", "pdf_rotate_right"):
                                delta = -90 if aid == "pdf_rotate_left" else 90
                                suffix = "_left" if delta < 0 else "_right"
                                doc = fitz.open(src)
                                for i in range(len(doc)):
                                    page = doc.load_page(i)
                                    page.set_rotation((page.rotation + delta) % 360)
                                out_p = output_path(out_dir, stem + suffix, ".pdf", overwrite)
                                doc.save(out_p, deflate=True)
                                doc.close()
                                created_files.append(out_p)

                            elif aid == "pdf_compress":
                                doc = fitz.open(src)
                                out_p = output_path(out_dir, stem if has_custom_stem else (stem + "_compressed"), ".pdf", overwrite)
                                doc.save(out_p, garbage=4, deflate=True, clean=True)
                                doc.close()
                                created_files.append(out_p)

                            elif aid == "pdf_compress_strong":
                                doc = fitz.open(src)
                                out_doc = fitz.open()
                                max_side_px = 1400
                                out_p = output_path(out_dir, stem if has_custom_stem else (stem + "_compact"), ".pdf", overwrite)
                                part_p = self._make_part_path(out_p)
                                try:
                                    for pno in range(len(doc)):
                                        self._check_cancelled()
                                        pg = doc.load_page(pno)
                                        long_pt = max(1.0, pg.rect.width, pg.rect.height)
                                        zoom = min(150.0 / 72.0, max_side_px / long_pt)
                                        pix = pg.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
                                        pil_im = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                                        buf = io.BytesIO()
                                        pil_im.save(buf, "JPEG", quality=75, optimize=True)
                                        new_pg = out_doc.new_page(width=pg.rect.width, height=pg.rect.height)
                                        new_pg.insert_image(new_pg.rect, stream=buf.getvalue())
                                    out_doc.save(part_p, garbage=4, deflate=True, clean=True)
                                finally:
                                    doc.close()
                                    out_doc.close()
                                self._commit_part(part_p, out_p)
                                created_files.append(out_p)

                            elif aid == "pdf_compress_custom":
                                target_bytes = int(self.extra.get("target_bytes", 500 * 1024))
                                priority = str(self.extra.get("priority", "") or "")
                                if not priority:
                                    priority = "quality" if bool(self.extra.get("anti_pecah", True)) else "size"
                                anti_pecah = (priority == "quality")
                                aggressive_pass = (priority == "size_harder")
                                allow_raster = bool(self.extra.get("allow_pdf_raster", False))
                                default_min_q = 80 if anti_pecah else (38 if aggressive_pass else 55)
                                min_q = int(self.extra.get("min_quality", default_min_q))
                                orig_bytes = os.path.getsize(src) if os.path.isfile(src) else 0
                                out_stem_use = stem if has_custom_stem else (stem + "_custom")
                                out_p = output_path(out_dir, out_stem_use, ".pdf", overwrite)
                                part_p = self._make_part_path(out_p)
                                rasterized = False

                                # 1. Try 100% lossless structural compression first (preserves vector text!)
                                doc = fitz.open(src)
                                try:
                                    doc.save(part_p, garbage=4, deflate=True, clean=True)
                                finally:
                                    doc.close()

                                if orig_bytes and os.path.getsize(part_p) >= orig_bytes:
                                    shutil.copyfile(src, part_p)
                                best_size = os.path.getsize(part_p)
                                if best_size > target_bytes and allow_raster:
                                    raster_part = self._make_part_path(out_p + ".raster")
                                    if anti_pecah:
                                        steps = [
                                            (220, 2200, max(min_q, 85)),
                                            (180, 1750, max(min_q, 82)),
                                            (150, 1400, min_q),
                                            (130, 1100, min_q),
                                        ]
                                    elif aggressive_pass:
                                        steps = [
                                            (140, 1280, 62),
                                            (110, 960, 52),
                                            (90, 720, 44),
                                            (72, 560, min_q),
                                            (60, 440, min_q),
                                        ]
                                    else:
                                        steps = [
                                            (180, 1750, 78),
                                            (150, 1400, 72),
                                            (120, 1024, 66),
                                            (96, 760, min_q),
                                            (80, 560, min_q),
                                        ]
                                    doc = fitz.open(src)
                                    try:
                                        for c_dpi, max_px, c_q in steps:
                                            self._check_cancelled()
                                            with open(raster_part, "wb"):
                                                pass
                                            out_doc = fitz.open()
                                            try:
                                                for pno in range(len(doc)):
                                                    self._check_cancelled()
                                                    pg = doc.load_page(pno)
                                                    long_pt = max(1.0, pg.rect.width, pg.rect.height)
                                                    zoom = min(c_dpi / 72.0, float(max_px) / long_pt)
                                                    pix = pg.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
                                                    pil_im = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                                                    buf = io.BytesIO()
                                                    kw = {"quality": c_q, "optimize": True}
                                                    if c_q >= 85:
                                                        kw["subsampling"] = 0
                                                    pil_im.save(buf, "JPEG", **kw)
                                                    new_pg = out_doc.new_page(width=pg.rect.width, height=pg.rect.height)
                                                    new_pg.insert_image(new_pg.rect, stream=buf.getvalue())
                                                out_doc.save(raster_part, garbage=4, deflate=True, clean=True)
                                            finally:
                                                out_doc.close()
                                            candidate_size = os.path.getsize(raster_part)
                                            if candidate_size < best_size:
                                                os.replace(raster_part, part_p)
                                                best_size = candidate_size
                                                rasterized = True
                                            if best_size <= target_bytes:
                                                break
                                    finally:
                                        doc.close()
                                self._commit_part(part_p, out_p)
                                actual_bytes = os.path.getsize(out_p)
                                comp_reports.append({
                                    "src": src,
                                    "out": out_p,
                                    "orig_bytes": orig_bytes,
                                    "target_bytes": target_bytes,
                                    "actual_bytes": actual_bytes,
                                    "target_met": actual_bytes <= target_bytes,
                                    "rasterized": rasterized,
                                    "allow_pdf_raster": allow_raster,
                                    "priority": priority,
                                    "is_pdf": True,
                                })
                                created_files.append(out_p)

                            elif aid == "pdf_protect":
                                pw = str(self.extra.get("password", ""))
                                if not pw:
                                    raise RuntimeError("Password PDF tidak boleh kosong.")
                                allow_print = bool(self.extra.get("allow_print", True))
                                allow_copy = bool(self.extra.get("allow_copy", True))
                                perms = fitz.PDF_PERM_ACCESSIBILITY
                                if allow_print:
                                    perms |= fitz.PDF_PERM_PRINT | fitz.PDF_PERM_PRINT_HQ
                                if allow_copy:
                                    perms |= fitz.PDF_PERM_COPY
                                doc = fitz.open(src)
                                out_p = output_path(out_dir, stem + "_locked", ".pdf", overwrite)
                                doc.save(
                                    out_p,
                                    encryption=fitz.PDF_ENCRYPT_AES_256,
                                    user_pw=pw,
                                    owner_pw=pw,
                                    permissions=perms,
                                    deflate=True,
                                )
                                doc.close()
                                created_files.append(out_p)

                            elif aid == "pdf_unlock":
                                pw = str(self.extra.get("password", ""))
                                doc = fitz.open(src)
                                if doc.is_encrypted:
                                    ok_auth = doc.authenticate(pw)
                                    if not ok_auth:
                                        doc.close()
                                        raise RuntimeError("Password PDF salah! Gagal membuka kunci dokumen.")
                                out_p = output_path(out_dir, stem + "_unlocked", ".pdf", overwrite)
                                doc.save(out_p, encryption=fitz.PDF_ENCRYPT_NONE, deflate=True)
                                doc.close()
                                created_files.append(out_p)

                            elif aid == "pdf_watermark":
                                wm_text = str(self.extra.get("text", "RAHASIA") or "RAHASIA")
                                wm_pos = str(self.extra.get("position", "center_diag"))
                                wm_hex = str(self.extra.get("color", "#808080")).lstrip("#")
                                wm_op = max(0.05, min(1.0, float(self.extra.get("opacity", 0.30))))
                                wm_size = max(12, int(self.extra.get("font_size", 48)))
                                try:
                                    rgb = (
                                        int(wm_hex[0:2], 16) / 255.0,
                                        int(wm_hex[2:4], 16) / 255.0,
                                        int(wm_hex[4:6], 16) / 255.0,
                                    )
                                except Exception:
                                    rgb = (0.5, 0.5, 0.5)

                                doc = fitz.open(src)
                                for pno in range(len(doc)):
                                    pg = doc.load_page(pno)
                                    r = pg.rect
                                    tw = fitz.get_text_length(wm_text, fontname="helv", fontsize=wm_size)
                                    if wm_pos == "center_diag":
                                        cx, cy = r.width / 2.0, r.height / 2.0
                                        pt = fitz.Point(cx - tw / 2.0, cy + wm_size * 0.35)
                                        pg.insert_text(
                                            pt, wm_text, fontname="helv", fontsize=wm_size,
                                            color=rgb, fill_opacity=wm_op,
                                            morph=(fitz.Point(cx, cy), fitz.Matrix(35)),
                                        )
                                    elif wm_pos == "tiled":
                                        step_x = max(tw + 90.0, r.width / 2.5)
                                        step_y = max(wm_size * 3.5, r.height / 3.5)
                                        yy = 60.0
                                        while yy < r.height:
                                            xx = 40.0
                                            while xx < r.width:
                                                pt = fitz.Point(xx, yy)
                                                pg.insert_text(
                                                    pt, wm_text, fontname="helv", fontsize=max(14, int(wm_size * 0.72)),
                                                    color=rgb, fill_opacity=wm_op,
                                                    morph=(pt, fitz.Matrix(35)),
                                                )
                                                xx += step_x
                                            yy += step_y
                                    else:
                                        pad = 36.0
                                        if wm_pos == "bottom_right":
                                            pt = fitz.Point(max(pad, r.width - tw - pad), r.height - pad)
                                        elif wm_pos == "bottom_left":
                                            pt = fitz.Point(pad, r.height - pad)
                                        elif wm_pos == "top_center":
                                            pt = fitz.Point(max(pad, (r.width - tw) / 2.0), pad + wm_size)
                                        else:
                                            pt = fitz.Point(max(pad, (r.width - tw) / 2.0), r.height / 2.0 + wm_size * 0.35)
                                        pg.insert_text(
                                            pt, wm_text, fontname="helv", fontsize=wm_size,
                                            color=rgb, fill_opacity=wm_op,
                                        )
                                out_p = output_path(out_dir, stem + "_watermark", ".pdf", overwrite)
                                doc.save(out_p, deflate=True)
                                doc.close()
                                created_files.append(out_p)

                            elif aid == "pdf_page_numbers":
                                fmt = str(self.extra.get("fmt", "{n}") or "{n}")
                                pos = str(self.extra.get("position", "bottom_center"))
                                start_pg = max(1, int(self.extra.get("start_page", 1)))
                                first_num = max(1, int(self.extra.get("first_num", 1)))
                                fsize = max(8, int(self.extra.get("font_size", 11)))

                                doc = fitz.open(src)
                                total_pgs = len(doc)
                                num_cur = first_num
                                for pno in range(total_pgs):
                                    if (pno + 1) < start_pg:
                                        continue
                                    pg = doc.load_page(pno)
                                    r = pg.rect
                                    lbl = fmt.replace("{n}", str(num_cur)).replace("{total}", str(total_pgs))
                                    tw = fitz.get_text_length(lbl, fontname="helv", fontsize=fsize)
                                    margin_x = 32.0
                                    margin_y = 24.0
                                    if "left" in pos:
                                        x = margin_x
                                    elif "right" in pos:
                                        x = max(margin_x, r.width - tw - margin_x)
                                    else:
                                        x = max(margin_x, (r.width - tw) / 2.0)
                                    if "top" in pos:
                                        y = margin_y + fsize
                                    else:
                                        y = r.height - margin_y
                                    pg.insert_text(
                                        fitz.Point(x, y), lbl,
                                        fontname="helv", fontsize=fsize,
                                        color=(0.2, 0.2, 0.2),
                                    )
                                    num_cur += 1
                                out_p = output_path(out_dir, stem + "_numbered", ".pdf", overwrite)
                                doc.save(out_p, deflate=True)
                                doc.close()
                                created_files.append(out_p)

                            elif aid == "pdf_repair":
                                doc = fitz.open(src)
                                out_doc = fitz.open()
                                out_doc.insert_pdf(doc)
                                doc.close()
                                out_p = output_path(out_dir, stem + "_repaired", ".pdf", overwrite)
                                out_doc.save(out_p, garbage=4, deflate=True, clean=True)
                                out_doc.close()
                                created_files.append(out_p)

                        # 4. OFFICE DOCUMENTS & PRESENTATIONS
                        elif aid.startswith("office_"):
                            if aid == "office_txt" and ext_in == ".docx":
                                out_p = output_path(out_dir, stem, ".txt", overwrite)
                                with open(out_p, "w", encoding="utf-8") as f:
                                    f.write(extract_docx_text(src))
                                created_files.append(out_p)
                                continue
                            if aid == "office_txt" and ext_in == ".pptx":
                                out_p = output_path(out_dir, stem, ".txt", overwrite)
                                with open(out_p, "w", encoding="utf-8") as f:
                                    f.write(extract_pptx_text(src))
                                created_files.append(out_p)
                                continue
                            if aid == "office_md" and ext_in == ".docx":
                                out_p = output_path(out_dir, stem, ".md", overwrite)
                                with open(out_p, "w", encoding="utf-8") as f:
                                    f.write(extract_docx_text(src))
                                created_files.append(out_p)
                                continue

                            soffice = find_soffice(self.cfg)
                            if aid in ("office_png", "office_jpg"):
                                tmp_dir = tempfile.mkdtemp(prefix="filee_off_")
                                try:
                                    tmp_pdf = os.path.join(tmp_dir, stem + ".pdf")
                                    ok_pdf = self._try_office_com_convert(src, "pdf", tmp_pdf)
                                    if not ok_pdf and soffice:
                                        self._run_soffice(soffice, src, "pdf", tmp_dir)
                                        ok_pdf = os.path.exists(tmp_pdf)
                                    if not ok_pdf:
                                        raise RuntimeError(
                                            "Ekspor gambar halaman Office membutuhkan Microsoft Office, WPS Office, atau LibreOffice."
                                        )
                                    if os.path.exists(tmp_pdf) and HAS_FITZ:
                                        doc = fitz.open(tmp_pdf)
                                        dpi = int(self.cfg.get("pdf_dpi", 300))
                                        ext_out = ".png" if aid == "office_png" else ".jpg"
                                        for pno in range(len(doc)):
                                            pil_im = self._render_pdf_page_pil(doc.load_page(pno), dpi)
                                            pstem = "{0}_page_{1:03d}".format(stem, pno + 1)
                                            out_p = output_path(out_dir, pstem, ext_out, overwrite)
                                            if aid == "office_jpg":
                                                self._save_jpg_hq(pil_im, out_p)
                                            else:
                                                self._save_png_lossless(pil_im, out_p)
                                            created_files.append(out_p)
                                        doc.close()
                                finally:
                                    shutil.rmtree(tmp_dir, ignore_errors=True)
                            else:
                                fmt_map = {
                                    "office_pdf": "pdf", "office_docx": "docx", "office_xlsx": "xlsx",
                                    "office_pptx": "pptx", "office_odt": "odt", "office_ods": "ods",
                                    "office_odp": "odp", "office_rtf": "rtf", "office_html": "html",
                                    "office_txt": "txt", "office_md": "txt",
                                }
                                target_fmt = fmt_map.get(aid, "pdf")
                                out_p = output_path(out_dir, stem, "." + target_fmt, overwrite)
                                if self._try_office_com_convert(src, target_fmt, out_p):
                                    created_files.append(out_p)
                                elif soffice:
                                    self._run_soffice(soffice, src, target_fmt, out_dir)
                                    expected = os.path.join(out_dir, stem + "." + target_fmt)
                                    if os.path.exists(expected):
                                        created_files.append(expected)
                                else:
                                    # Pure-Python fallback when neither MS Office/WPS nor LibreOffice is installed
                                    if aid == "office_pdf":
                                        if ext_in == ".docx":
                                            self._text_to_vector_pdf(extract_docx_text(src), out_p, is_html=False)
                                            created_files.append(out_p)
                                            continue
                                        elif ext_in == ".pptx":
                                            self._text_to_vector_pdf(extract_pptx_text(src), out_p, is_html=False)
                                            created_files.append(out_p)
                                            continue
                                        elif ext_in in (".xlsx", ".xlsm", ".csv", ".tsv"):
                                            rows = read_table_rows(src)
                                            tr_list = []
                                            for idx_r, r_vals in enumerate(rows):
                                                tag = "th" if idx_r == 0 else "td"
                                                cells = "".join("<{0}>{1}</{0}>".format(tag, html.escape(str(c))) for c in r_vals)
                                                tr_list.append("<tr>" + cells + "</tr>")
                                            tbl_html = (
                                                "<html><body style='font-family:Segoe UI,sans-serif;'>"
                                                "<table border='1' cellspacing='0' cellpadding='4'>"
                                                + "".join(tr_list) + "</table></body></html>"
                                            )
                                            self._text_to_vector_pdf(tbl_html, out_p, is_html=True)
                                            created_files.append(out_p)
                                            continue
                                    elif aid == "office_html" and ext_in == ".docx":
                                        txt = extract_docx_text(src)
                                        paras = "".join("<p>{0}</p>".format(html.escape(line)) for line in txt.splitlines() if line.strip())
                                        with open(out_p, "w", encoding="utf-8") as f:
                                            f.write("<!DOCTYPE html><html><head><meta charset='utf-8'></head><body>" + paras + "</body></html>")
                                        created_files.append(out_p)
                                        continue
                                    elif aid == "office_docx" and ext_in in (".txt", ".md", ".markdown", ".html", ".htm", ".log", ".rtf"):
                                        raw = read_text_smart(src)
                                        if ext_in in (".html", ".htm"):
                                            raw = re.sub(r"<[^>]+>", " ", raw)
                                        write_docx_from_text(raw, out_p)
                                        created_files.append(out_p)
                                        continue
                                    raise RuntimeError(
                                        "Konversi format Office ini membutuhkan Microsoft Office, WPS Office, atau LibreOffice (soffice.exe)."
                                    )

                        # 5. SPREADSHEETS (Pure Python + LibreOffice fallback)
                        elif aid.startswith("sheet_"):
                            rows = read_table_rows(src)
                            if rows and aid in ("sheet_csv", "sheet_tsv", "sheet_json", "sheet_html", "sheet_md", "sheet_xlsx"):
                                if aid == "sheet_xlsx":
                                    out_p = output_path(out_dir, stem, ".xlsx", overwrite)
                                    write_xlsx_from_rows(rows, out_p)
                                elif aid == "sheet_csv":
                                    out_p = output_path(out_dir, stem, ".csv", overwrite)
                                    with open(out_p, "w", encoding="utf-8-sig", newline="") as f:
                                        csv.writer(f).writerows(rows)
                                elif aid == "sheet_tsv":
                                    out_p = output_path(out_dir, stem, ".tsv", overwrite)
                                    with open(out_p, "w", encoding="utf-8", newline="") as f:
                                        csv.writer(f, delimiter="\t").writerows(rows)
                                elif aid == "sheet_json":
                                    out_p = output_path(out_dir, stem, ".json", overwrite)
                                    headers = rows[0] if rows else []
                                    objs = [dict(zip(headers, r)) for r in rows[1:]] if len(rows) > 1 else rows
                                    with open(out_p, "w", encoding="utf-8") as f:
                                        json.dump(objs, f, indent=2, ensure_ascii=False)
                                elif aid == "sheet_html":
                                    out_p = output_path(out_dir, stem, ".html", overwrite)
                                    tr_list = []
                                    for i, r in enumerate(rows):
                                        tag = "th" if i == 0 else "td"
                                        cells = "".join("<{0}>{1}</{0}>".format(tag, html.escape(str(c))) for c in r)
                                        tr_list.append("<tr>" + cells + "</tr>")
                                    doc_html = (
                                        "<!DOCTYPE html><html><head><meta charset='utf-8'>"
                                        "<style>table{border-collapse:collapse;font-family:Segoe UI,sans-serif;}"
                                        "th,td{border:1px solid #ccc;padding:6px 10px;}</style></head><body><table>"
                                        + "\n".join(tr_list) + "</table></body></html>"
                                    )
                                    with open(out_p, "w", encoding="utf-8") as f:
                                        f.write(doc_html)
                                elif aid == "sheet_md":
                                    out_p = output_path(out_dir, stem, ".md", overwrite)
                                    md_lines = []
                                    if rows:
                                        md_lines.append("| " + " | ".join(str(c) for c in rows[0]) + " |")
                                        md_lines.append("| " + " | ".join("---" for _ in rows[0]) + " |")
                                        for r in rows[1:]:
                                            md_lines.append("| " + " | ".join(str(c) for c in r) + " |")
                                    with open(out_p, "w", encoding="utf-8") as f:
                                        f.write("\n".join(md_lines))
                                created_files.append(out_p)
                            else:
                                target = aid.replace("sheet_", "")
                                out_p = output_path(out_dir, stem, "." + target, overwrite)
                                if self._try_office_com_convert(src, target, out_p):
                                    created_files.append(out_p)
                                else:
                                    soffice = find_soffice(self.cfg)
                                    if not soffice:
                                        raise RuntimeError("Butuh Microsoft Office, WPS Office, atau LibreOffice untuk format spreadsheet ini.")
                                    self._run_soffice(soffice, src, target, out_dir)
                                    exp = os.path.join(out_dir, stem + "." + target)
                                    if os.path.exists(exp):
                                        created_files.append(exp)

                        # 6. DATA (JSON / XML / YAML / CSV / HTML)
                        elif aid.startswith("data_"):
                            raw_txt = read_text_smart(src)
                            if ext_in in (".json", ".jsonl"):
                                if ext_in == ".jsonl":
                                    obj = [json.loads(l) for l in raw_txt.splitlines() if l.strip()]
                                else:
                                    obj = json.loads(raw_txt)
                            elif ext_in == ".xml":
                                root = ET.fromstring(raw_txt)
                                obj = {root.tag.split("}")[-1]: xml_to_dict(root)}
                            elif ext_in in (".yaml", ".yml", ".toml"):
                                obj = parse_simple_kv(raw_txt)
                            else:
                                # Basic key: value fallback
                                obj = {"content": raw_txt}

                            if aid == "data_json":
                                out_p = output_path(out_dir, stem, ".json", overwrite)
                                with open(out_p, "w", encoding="utf-8") as f:
                                    json.dump(obj, f, indent=2, ensure_ascii=False)
                            elif aid == "data_json_min":
                                out_p = output_path(out_dir, stem + ".min", ".json", overwrite)
                                with open(out_p, "w", encoding="utf-8") as f:
                                    json.dump(obj, f, separators=(",", ":"), ensure_ascii=False)
                            elif aid == "data_yaml":
                                out_p = output_path(out_dir, stem, ".yaml", overwrite)
                                with open(out_p, "w", encoding="utf-8") as f:
                                    f.write(dump_simple_yaml(obj))
                            elif aid == "data_xml":
                                out_p = output_path(out_dir, stem, ".xml", overwrite)
                                root_el = dict_to_xml("root", obj)
                                ET.ElementTree(root_el).write(out_p, encoding="utf-8", xml_declaration=True)
                            elif aid == "data_csv":
                                out_p = output_path(out_dir, stem, ".csv", overwrite)
                                rows_list = obj if isinstance(obj, list) else [obj]
                                keys = []
                                for item in rows_list:
                                    if isinstance(item, dict):
                                        for k in item.keys():
                                            if k not in keys:
                                                keys.append(k)
                                with open(out_p, "w", encoding="utf-8-sig", newline="") as f:
                                    w = csv.writer(f)
                                    if keys:
                                        w.writerow(keys)
                                        for item in rows_list:
                                            if isinstance(item, dict):
                                                w.writerow([item.get(k, "") for k in keys])
                                    else:
                                        for item in rows_list:
                                            w.writerow([item])
                            elif aid == "data_html":
                                out_p = output_path(out_dir, stem, ".html", overwrite)
                                pretty = html.escape(json.dumps(obj, indent=2, ensure_ascii=False))
                                with open(out_p, "w", encoding="utf-8") as f:
                                    f.write("<!DOCTYPE html><html><head><meta charset='utf-8'></head><body><pre>" + pretty + "</pre></body></html>")
                            created_files.append(out_p)

                        # 7. SUBTITLES
                        elif aid.startswith("sub_"):
                            cues = parse_subtitles(src)
                            target = aid.replace("sub_", "")
                            out_p = output_path(out_dir, stem, "." + target, overwrite)
                            with open(out_p, "w", encoding="utf-8") as f:
                                f.write(format_subtitles(cues, target))
                            created_files.append(out_p)

                        # 8. TEXT & CODE
                        elif aid.startswith("text_"):
                            txt = read_text_smart(src)
                            if aid == "text_to_pdf":
                                out_p = output_path(out_dir, stem, ".pdf", overwrite)
                                self._text_to_vector_pdf(txt, out_p, is_html=(ext_in in (".html", ".htm")))
                            elif aid == "text_to_html":
                                out_p = output_path(out_dir, stem, ".html", overwrite)
                                esc = html.escape(txt)
                                with open(out_p, "w", encoding="utf-8") as f:
                                    f.write("<!DOCTYPE html><html><head><meta charset='utf-8'><style>pre{font-family:Consolas,monospace;white-space:pre-wrap;}</style></head><body><pre>" + esc + "</pre></body></html>")
                            elif aid == "text_to_utf8":
                                out_p = output_path(out_dir, stem + "_utf8", ".txt", overwrite)
                                with open(out_p, "w", encoding="utf-8") as f:
                                    f.write(txt)
                            elif aid == "text_to_md":
                                out_p = output_path(out_dir, stem, ".md", overwrite)
                                with open(out_p, "w", encoding="utf-8") as f:
                                    f.write(txt)
                            created_files.append(out_p)

                        # 9. VIDEO & AUDIO (FFmpeg High Quality / Lossless)
                        elif aid.startswith("media_"):
                            ffmpeg = find_ffmpeg(self.cfg)
                            if not ffmpeg:
                                raise RuntimeError(
                                    "FFmpeg tidak ditemukan. Letakkan ffmpeg.exe di folder yang sama dengan Filee_Win7.exe."
                                )
                            crf = str(int(self.cfg.get("video_crf", 18)))
                            ab = str(self.cfg.get("audio_bitrate", "320k"))
                            out_p = None
                            if aid == "media_mp4":
                                out_p = output_path(out_dir, stem, ".mp4", overwrite)
                                cmd = [ffmpeg, "-y", "-i", src, "-c:v", "libx264", "-crf", crf, "-preset", "medium", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", ab, out_p]
                            elif aid == "media_remux_mp4":
                                out_p = output_path(out_dir, stem + "_remux", ".mp4", overwrite)
                                cmd = [ffmpeg, "-y", "-i", src, "-c", "copy", out_p]
                            elif aid == "media_mov":
                                out_p = output_path(out_dir, stem, ".mov", overwrite)
                                cmd = [ffmpeg, "-y", "-i", src, "-c:v", "libx264", "-crf", crf, "-preset", "medium", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", ab, out_p]
                            elif aid == "media_mkv":
                                out_p = output_path(out_dir, stem, ".mkv", overwrite)
                                cmd = [ffmpeg, "-y", "-i", src, "-c", "copy", out_p]
                            elif aid == "media_mp4_720":
                                out_p = output_path(out_dir, stem + "_720p", ".mp4", overwrite)
                                cmd = [ffmpeg, "-y", "-i", src, "-vf", "scale=-2:720", "-c:v", "libx264", "-crf", "20", "-preset", "fast", "-c:a", "aac", "-b:a", "192k", out_p]
                            elif aid == "media_comp":
                                out_p = output_path(out_dir, stem + "_compressed", ".mp4", overwrite)
                                cmd = [ffmpeg, "-y", "-i", src, "-c:v", "libx264", "-crf", "28", "-preset", "faster", "-c:a", "aac", "-b:a", "128k", out_p]
                            elif aid == "media_gif":
                                out_p = output_path(out_dir, stem, ".gif", overwrite)
                                cmd = [
                                    ffmpeg, "-y", "-i", src,
                                    "-vf", "fps=15,scale=640:-1:flags=lanczos,split[s0][s1];[s0]palettegen[p];[s1][p]paletteuse",
                                    out_p
                                ]
                            elif aid == "media_audio_copy":
                                out_p = output_path(out_dir, stem + "_audio", ".mka", overwrite)
                                cmd = [ffmpeg, "-y", "-i", src, "-vn", "-c:a", "copy", out_p]
                            elif aid == "media_mp3":
                                out_p = output_path(out_dir, stem, ".mp3", overwrite)
                                cmd = [ffmpeg, "-y", "-i", src, "-vn", "-c:a", "libmp3lame", "-b:a", ab, out_p]
                            elif aid == "media_mp3_128":
                                out_p = output_path(out_dir, stem + "_128k", ".mp3", overwrite)
                                cmd = [ffmpeg, "-y", "-i", src, "-vn", "-c:a", "libmp3lame", "-b:a", "128k", out_p]
                            elif aid == "media_wav":
                                out_p = output_path(out_dir, stem, ".wav", overwrite)
                                cmd = [ffmpeg, "-y", "-i", src, "-vn", "-c:a", "pcm_s16le", out_p]
                            elif aid == "media_flac":
                                out_p = output_path(out_dir, stem, ".flac", overwrite)
                                cmd = [ffmpeg, "-y", "-i", src, "-vn", "-c:a", "flac", out_p]
                            elif aid == "media_m4a":
                                out_p = output_path(out_dir, stem, ".m4a", overwrite)
                                cmd = [ffmpeg, "-y", "-i", src, "-vn", "-c:a", "aac", "-b:a", ab, out_p]
                            elif aid == "media_ogg":
                                out_p = output_path(out_dir, stem, ".ogg", overwrite)
                                cmd = [ffmpeg, "-y", "-i", src, "-vn", "-c:a", "libvorbis", "-q:a", "7", out_p]
                            elif aid == "media_opus":
                                out_p = output_path(out_dir, stem, ".opus", overwrite)
                                cmd = [ffmpeg, "-y", "-i", src, "-vn", "-c:a", "libopus", "-b:a", "192k", out_p]
                            elif aid == "media_mute":
                                out_p = output_path(out_dir, stem + "_muted", ext_in, overwrite)
                                cmd = [ffmpeg, "-y", "-i", src, "-an", "-c:v", "copy", out_p]
                            elif aid == "media_strip_meta":
                                out_p = output_path(out_dir, stem + "_clean", ext_in, overwrite)
                                cmd = [ffmpeg, "-y", "-i", src, "-map_metadata", "-1", "-c", "copy", out_p]
                            elif aid == "media_frames_png":
                                fdir = output_path(out_dir, stem + "_frames", "", overwrite)
                                os.makedirs(fdir, exist_ok=True)
                                out_p = fdir
                                cmd = [ffmpeg, "-y", "-i", src, os.path.join(fdir, "frame_%05d.png")]
                            elif aid == "media_clip":
                                start_t = self.extra.get("start", "00:00:00")
                                end_t = self.extra.get("end", "")
                                lossless = bool(self.extra.get("lossless", True))
                                out_p = output_path(out_dir, stem + "_clip", ext_in, overwrite)
                                cmd = [ffmpeg, "-y", "-ss", start_t, "-i", src]
                                if end_t:
                                    cmd += ["-to", end_t]
                                if lossless:
                                    cmd += ["-c", "copy"]
                                else:
                                    cmd += ["-c:v", "libx264", "-crf", crf, "-c:a", "aac", "-b:a", ab]
                                cmd.append(out_p)
                            self._run_subprocess_hidden(cmd)
                            if out_p and os.path.exists(out_p):
                                created_files.append(out_p)

                        # 10. ARCHIVE EXTRACTION (Multipart detection + Zip-Slip guard)
                        elif aid in ("archive_extract", "zip_extract"):
                            mp_info = inspect_multipart_archive(src)
                            if mp_info["error"]:
                                raise RuntimeError(mp_info["error"])
                            src_ext_target = mp_info["first_part"]
                            ext_target_low = os.path.splitext(src_ext_target)[1].lower()
                            out_folder_stem = _archive_extract_stem(stem, mp_info)
                            extract_dir = output_path(out_dir, out_folder_stem, "", False)
                            abs_extract_dir = os.path.abspath(extract_dir)
                            # Never register or remove a directory that existed before extraction.
                            os.makedirs(abs_extract_dir, exist_ok=False)
                            self._register_temp_artifact(abs_extract_dir)
                            arc_pw = str(self.extra.get("password", "") or "")
                            arc_secrets = [arc_pw] if arc_pw else []
                            pw_stdin_1 = (arc_pw + "\n").encode("utf-8") if arc_pw else None

                            def _run_7z_extract(sz_bin, archive_p):
                                self._verify_7zip_entries_safe(sz_bin, archive_p, abs_extract_dir, arc_pw)
                                ecmd = [sz_bin, "x", archive_p, "-o" + abs_extract_dir, "-y"]
                                self._run_subprocess_hidden(ecmd, stdin_data=pw_stdin_1, redact_secrets=arc_secrets)

                            def _run_rar_extract(unrar_bin, archive_p):
                                is_gui_wr = os.path.basename(unrar_bin).lower() == "winrar.exe"
                                ecmd = [unrar_bin, "x", "-y"]
                                if is_gui_wr:
                                    ecmd.append("-ibck")
                                r_stdin = None
                                if arc_pw:
                                    if is_gui_wr:
                                        ecmd.append("-p" + arc_pw)
                                    else:
                                        r_stdin = pw_stdin_1
                                else:
                                    ecmd.append("-p-")
                                ecmd.extend([archive_p, abs_extract_dir + os.sep])
                                self._run_subprocess_hidden(ecmd, stdin_data=r_stdin, redact_secrets=arc_secrets)

                            if mp_info["is_multipart"] and ext_target_low == ".rar":
                                unrar_exe = find_unrar(self.cfg)
                                if unrar_exe:
                                    _run_rar_extract(unrar_exe, src_ext_target)
                                else:
                                    sz_full = find_7zip_full(self.cfg)
                                    if not sz_full:
                                        raise RuntimeError("Ekstrak RAR multipart membutuhkan WinRAR/UnRAR atau 7-Zip penuh (7z.exe + 7z.dll).")
                                    _run_7z_extract(sz_full, src_ext_target)
                            elif mp_info["is_multipart"] or ext_target_low in (".001", ".z01"):
                                sz = find_7zip(self.cfg)
                                if not sz:
                                    raise RuntimeError("Butuh 7-Zip untuk ekstrak arsip multipart.")
                                _run_7z_extract(sz, src_ext_target)
                            elif ext_target_low in (".zip", ".cbz"):
                                use_7z_zip = False
                                if arc_pw:
                                    use_7z_zip = True
                                else:
                                    with zipfile.ZipFile(src_ext_target, "r") as zf:
                                        infos = zf.infolist()
                                        for info in infos:
                                            validate_safe_extract_member(abs_extract_dir, info.filename)
                                            if info.flag_bits & 0x1:
                                                raise RuntimeError("Password arsip salah atau diperlukan password untuk membuka arsip ini.")
                                        try:
                                            for info in infos:
                                                self._check_cancelled()
                                                target_p = validate_safe_extract_member(abs_extract_dir, info.filename)
                                                if info.is_dir():
                                                    os.makedirs(target_p, exist_ok=True)
                                                else:
                                                    parent_d = os.path.dirname(target_p)
                                                    if parent_d:
                                                        os.makedirs(parent_d, exist_ok=True)
                                                    with zf.open(info, "r") as z_src, open(target_p, "wb") as z_dst:
                                                        shutil.copyfileobj(z_src, z_dst)
                                        except NotImplementedError:
                                            use_7z_zip = True
                                if use_7z_zip:
                                    sz = find_7zip(self.cfg)
                                    if not sz:
                                        raise RuntimeError("ZIP terenkripsi AES-256 membutuhkan 7-Zip CLI (7za.exe / 7z.exe).")
                                    _run_7z_extract(sz, src_ext_target)
                            elif ext_target_low in (".tar", ".gz", ".tgz", ".bz2", ".tbz2", ".xz", ".txz"):
                                with tarfile.open(src_ext_target, "r:*") as tf:
                                    safe_members = []
                                    for member in tf.getmembers():
                                        if member.issym() or member.islnk():
                                            continue
                                        if not (member.isfile() or member.isdir()):
                                            raise RuntimeError("Arsip TAR berisi tipe entri yang tidak didukung.")
                                        validate_safe_extract_member(abs_extract_dir, member.name)
                                        safe_members.append(member)
                                    for member in safe_members:
                                        self._check_cancelled()
                                        tf.extract(member, abs_extract_dir, set_attrs=False)
                            elif ext_target_low == ".rar":
                                unrar_exe = find_unrar(self.cfg)
                                if unrar_exe:
                                    _run_rar_extract(unrar_exe, src_ext_target)
                                else:
                                    sz_full = find_7zip_full(self.cfg)
                                    if not sz_full:
                                        raise RuntimeError("Ekstrak RAR membutuhkan WinRAR/UnRAR atau 7-Zip penuh (7z.exe + 7z.dll).")
                                    _run_7z_extract(sz_full, src_ext_target)
                            elif ext_target_low == ".7z" and find_7zip(self.cfg):
                                sz = find_7zip(self.cfg)
                                _run_7z_extract(sz, src_ext_target)
                            elif ext_target_low == ".7z" and HAS_PY7ZR:
                                with py7zr.SevenZipFile(src_ext_target, mode="r", password=arc_pw or None) as zf:
                                    for m_name in zf.getnames():
                                        validate_safe_extract_member(abs_extract_dir, m_name)
                                    self._check_cancelled()
                                    zf.extractall(path=abs_extract_dir)
                            else:
                                sz = find_7zip(self.cfg)
                                if not sz:
                                    raise RuntimeError("Format arsip ini membutuhkan 7-Zip CLI (7za.exe / 7z.exe).")
                                _run_7z_extract(sz, src_ext_target)
                            self._unregister_temp_artifact(abs_extract_dir)
                            created_files.append(abs_extract_dir)

                    except _ConversionCancelled:
                        raise
                    except Exception as file_err:
                        self._cleanup_parts()
                        self.last_report.setdefault("failed_inputs", []).append(src)
                        errors.append("{0}: {1}".format(bname, redact_secrets_text(str(file_err),
                                      [self.extra["password"]] if self.extra.get("password") else [])))
                    finally:
                        if total >= 2 or aid in ("img_upscale_2x", "img_upscale_4x", "pdf_to_png", "pdf_to_jpg", "pdf_compress_custom"):
                            gc.collect()

                if comp_reports:
                    self.last_report["compression"] = comp_reports

            # Preserve original file timestamps if user enabled keep_file_dates
            if self.cfg.get("keep_file_dates", False) and self.files and created_files:
                try:
                    ref_src = next((p for p in self.files if os.path.exists(p)), None)
                    if ref_src:
                        st = os.stat(ref_src)
                        for out_item in created_files:
                            if os.path.isfile(out_item):
                                try:
                                    os.utime(out_item, (st.st_atime, st.st_mtime))
                                except Exception:
                                    pass
                except Exception:
                    pass

            self.progress_changed.emit(100, "Selesai")
            if errors and not created_files:
                self.finished_batch.emit(False, "\n".join(errors), last_out_dir, created_files)
            elif errors:
                msg = "Selesai {0} item, gagal {1}:\n{2}".format(len(created_files), len(errors), errors[0])
                self.finished_batch.emit(True, msg, last_out_dir, created_files)
            else:
                msg = "Berhasil memproses {0} item (Kualitas Penuh)!".format(len(created_files))
                self.finished_batch.emit(True, msg, last_out_dir, created_files)

        except _ConversionCancelled:
            self._cleanup_parts()
            en = str(self.cfg.get("language", "id")) == "en"
            self.last_report["cancelled"] = True
            if created_files:
                cancel_msg = ("Cancelled. {0} completed file(s) were kept." if en else
                              "Dibatalkan. {0} hasil yang sudah selesai tetap tersimpan.").format(len(created_files))
            else:
                cancel_msg = "Cancelled by user." if en else "Dibatalkan oleh pengguna."
            self.finished_batch.emit(False, cancel_msg, last_out_dir, created_files)
        except Exception as e:
            self._cleanup_parts()
            pw_sec = [str(self.extra.get("password", ""))] if self.extra.get("password") else []
            safe_err = redact_secrets_text(str(e), pw_sec)
            try:
                get_logger().error("ConversionWorker failed (action=%s): %s", self.action_id, safe_err)
            except Exception:
                pass
            self.finished_batch.emit(False, safe_err, last_out_dir, created_files)
        finally:
            self.extra.pop("password", None)
            self._cleanup_parts()
            gc.collect()
