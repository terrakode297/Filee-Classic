# -*- coding: utf-8 -*-
"""
Unified Output Naming, Path Validation, Split Volume Presets, and Multipart Archive Inspection.
Designed for Phase 2 (P1): reusable across Archive, Compress, Merge, and Combine dialogs.
Strictly Python 3.8 + PyQt5 compatible.
"""

import os
import re

from PyQt5 import QtCore, QtGui, QtWidgets
from PyQt5.QtCore import Qt, pyqtSignal
from .win7_compat import active_theme_palette


WINDOWS_INVALID_CHARS = set('<>:"/\\|?*')
WINDOWS_RESERVED_NAMES = frozenset([
    "CON", "PRN", "AUX", "NUL",
    "COM1", "COM2", "COM3", "COM4", "COM5", "COM6", "COM7", "COM8", "COM9",
    "LPT1", "LPT2", "LPT3", "LPT4", "LPT5", "LPT6", "LPT7", "LPT8", "LPT9",
])

# Exact user-locked split volume presets with consistent decimal (MB/GB) & binary (MiB/GiB) byte sizes
SPLIT_VOLUME_PRESETS = [
    ("none", "Tidak dipecah (1 file)", 0),
    ("10mb", "10 MB  (10.000.000 B)", 10 * 1000 * 1000),
    ("17mib", "17 MiB — Email konservatif  (17.825.792 B)", 17 * 1024 * 1024),
    ("100mb", "100 MB — Ukuran umum  (100.000.000 B)", 100 * 1000 * 1000),
    ("700mb", "700 MB — CD  (700.000.000 B)", 700 * 1000 * 1000),
    ("1_9gb", "1,9 GB — Dokumen WhatsApp (maks. 2 GB/file)", int(1.9 * 1000 * 1000 * 1000)),
    ("3_8gib", "3,8 GiB — FAT32 (maks. 4 GiB - 1 B)", int(3.8 * 1024 * 1024 * 1024)),
    ("custom", "Ukuran kustom...", -1),
]

SPLIT_UNITS = [
    ("MB", 1000 * 1000),
    ("MiB", 1024 * 1024),
    ("GB", 1000 * 1000 * 1000),
    ("GiB", 1024 * 1024 * 1024),
]

SPLIT_LIMIT_NOTE = (
    "Catatan: Batas dokumen WhatsApp adalah 2 GB per file. Gmail membatasi total seluruh lampiran "
    "hingga 25 MB per email, sehingga pecahan kecil pun tidak memungkinkan mengirim semua bagian "
    "dalam satu email. Pemecahan hanya terjadi bila ukuran arsip melebihi ukuran volume."
)


def compute_split_bytes(preset_key, custom_val=0.0, custom_unit="MB"):
    """Converts a preset key or custom value+unit into exact byte size (0 = no split)."""
    for key, _lbl, bval in SPLIT_VOLUME_PRESETS:
        if key == preset_key:
            if key == "custom":
                mult = 1000 * 1000
                for u_lbl, u_mult in SPLIT_UNITS:
                    if u_lbl == custom_unit:
                        mult = u_mult
                        break
                try:
                    val = float(custom_val)
                except Exception:
                    return 0
                if val <= 0:
                    return 0
                return max(65536, int(round(val * mult)))
            return max(0, int(bval))
    return 0


def format_bytes_human(num_bytes):
    """Formats a byte count cleanly with clear decimal/binary reference."""
    try:
        b = int(num_bytes)
    except Exception:
        return "0 B"
    if b < 1024:
        return "{0} B".format(b)
    if b < 1024 * 1024:
        return "{0:.1f} KB".format(b / 1024.0)
    if b < 1024 * 1024 * 1024:
        return "{0:.2f} MB".format(b / (1024.0 * 1024.0))
    return "{0:.2f} GB".format(b / (1024.0 * 1024.0 * 1024.0))


def sanitize_filename_stem(stem, fallback="Filee_Output"):
    """Removes invalid Windows filename characters and avoids reserved device names."""
    s = str(stem or "").strip()
    cleaned = "".join("_" if (ch in WINDOWS_INVALID_CHARS or ord(ch) < 32) else ch for ch in s)
    cleaned = cleaned.strip(" .")
    if not cleaned:
        cleaned = fallback
    if cleaned.upper() in WINDOWS_RESERVED_NAMES:
        cleaned = cleaned + "_file"
    return cleaned


def validate_filename_stem(stem):
    """Returns (is_valid, error_message) for a Windows filename stem (without extension)."""
    s = str(stem or "")
    if not s.strip():
        return False, "Nama file tidak boleh kosong."
    if s != s.strip(" ") or s.endswith("."):
        return False, "Nama tidak boleh diakhiri titik atau spasi."
    for ch in s:
        if ch in WINDOWS_INVALID_CHARS or ord(ch) < 32:
            return False, 'Mengandung karakter tidak valid: <>:"/\\|?*'
    base_upper = s.split(".")[0].strip().upper()
    if base_upper in WINDOWS_RESERVED_NAMES:
        return False, "Nama '{0}' adalah nama tercadang Windows.".format(base_upper)
    return True, ""


def get_parent_folder_name(path):
    """Returns the immediate parent folder name of path (empty if drive root)."""
    if not path:
        return ""
    parent = os.path.dirname(os.path.abspath(path))
    name = os.path.basename(os.path.normpath(parent))
    # Drive roots like 'C:\\' or 'C:' yield empty or drive string
    if not name or name.endswith(":") or name in ("\\", "/"):
        return ""
    return sanitize_filename_stem(name, fallback="")


def suggest_output_stem(files, default_suffix="", fallback="Filee_Output"):
    """
    Suggests an intelligent editable output stem:
    - Single file/folder: uses that file stem or folder name + default_suffix.
    - Multiple items in the same parent folder: uses the parent folder name + default_suffix.
    - Multiple items from different folders: uses first item's stem + default_suffix.
    """
    valid = [p for p in (files or []) if p]
    if not valid:
        return sanitize_filename_stem(fallback + default_suffix)
    if len(valid) == 1:
        p0 = valid[0]
        if os.path.isdir(p0):
            base = os.path.basename(os.path.normpath(p0))
        else:
            base = os.path.splitext(os.path.basename(p0))[0]
        return sanitize_filename_stem(base + default_suffix, fallback=fallback)

    parents = set(os.path.normcase(os.path.dirname(os.path.abspath(p))) for p in valid)
    if len(parents) == 1:
        folder_name = get_parent_folder_name(valid[0])
        if folder_name:
            return sanitize_filename_stem(folder_name + default_suffix, fallback=fallback)
    p0 = valid[0]
    base0 = os.path.basename(os.path.normpath(p0)) if os.path.isdir(p0) else os.path.splitext(os.path.basename(p0))[0]
    return sanitize_filename_stem(base0 + default_suffix, fallback=fallback)


_ARCHIVE_FAMILY_EXTS = frozenset([".zip", ".7z", ".rar", ".tar", ".gz", ".tgz"])


def find_existing_archive_family(out_dir, stem, ext):
    """
    Finds all existing files in `out_dir` belonging to an archive stem & extension,
    including single archives, numeric split volumes (.001..9999, including orphans),
    WinRAR modern padded volumes (.part1.rar, .part01.rar, .part001.rar),
    and legacy split volumes (.z01.., .r00..). Case-insensitive for Windows.
    """
    if not out_dir or not os.path.isdir(out_dir) or not stem:
        return []
    ext_norm = ext if (not ext or ext.startswith(".")) else ("." + ext)
    base_name = stem + ext_norm
    base_low = base_name.lower()
    stem_esc = re.escape(stem)
    base_esc = re.escape(base_name)

    p_num = re.compile(r"^" + base_esc + r"\.\d{3,4}$", re.IGNORECASE)
    p_rar_part = re.compile(r"^" + stem_esc + r"\.part\d+\.rar$", re.IGNORECASE)
    p_z_leg = re.compile(r"^" + stem_esc + r"\.z\d{2,}$", re.IGNORECASE)
    p_r_leg = re.compile(r"^" + stem_esc + r"\.r\d{2,}$", re.IGNORECASE)

    ext_low = ext_norm.lower()
    found = []
    try:
        names = sorted(os.listdir(out_dir))
    except OSError:
        return []
    for fn in names:
        fn_low = fn.lower()
        matched = False
        if fn_low == base_low:
            matched = True
        elif p_num.match(fn):
            matched = True
        elif ext_low == ".rar" and (p_rar_part.match(fn) or p_r_leg.match(fn)):
            matched = True
        elif ext_low == ".zip" and p_z_leg.match(fn):
            matched = True
        if matched:
            found.append(os.path.join(out_dir, fn))
    return found


def find_safe_archive_stem(out_dir, stem, ext):
    """
    Returns the first stem (`stem`, `stem_1`, `stem_2`, ...) for which
    `find_existing_archive_family(out_dir, cand, ext)` is completely empty.
    """
    safe = sanitize_filename_stem(stem, fallback="Filee_Archive")
    if not find_existing_archive_family(out_dir, safe, ext):
        return safe
    idx = 1
    while True:
        cand = "{0}_{1}".format(safe, idx)
        if not find_existing_archive_family(out_dir, cand, ext):
            return cand
        idx += 1


def detect_output_conflicts(planned_items, overwrite=False):
    """
    Inspects planned output entries: list of (idx, stem, ext, out_dir).
    Returns dict {idx: {"error": str, "warning": str, "full_path": str}}.
    Errors block execution (invalid name or duplicate target within batch).
    Warnings inform user (existing file or archive volume family on disk).
    """
    results = {}
    seen_targets = {}

    for idx, stem, ext, out_dir in planned_items:
        ok, err = validate_filename_stem(stem)
        ext_norm = ext if (not ext or ext.startswith(".")) else ("." + ext)
        fname = (stem or "") + ext_norm
        full_p = os.path.join(out_dir, fname) if out_dir else fname
        info = {"error": "", "warning": "", "full_path": full_p, "filename": fname}
        if not ok:
            info["error"] = err
        else:
            norm_key = os.path.normcase(os.path.abspath(full_p))
            if norm_key in seen_targets:
                info["error"] = "Nama duplikat di dalam daftar!"
                prev_idx = seen_targets[norm_key]
                if not results[prev_idx]["error"]:
                    results[prev_idx]["error"] = "Nama duplikat di dalam daftar!"
            else:
                seen_targets[norm_key] = idx
                exists_fam = bool(
                    out_dir
                    and ext_norm.lower() in _ARCHIVE_FAMILY_EXTS
                    and find_existing_archive_family(out_dir, stem, ext_norm)
                )
                if os.path.exists(full_p) or exists_fam:
                    if overwrite:
                        info["warning"] = "File/volume sudah ada (akan diganti bersih)"
                    else:
                        info["warning"] = "File/volume sudah ada (otomatis tambah akhiran unik)"
        results[idx] = info
    return results


def inspect_multipart_archive(archive_path):
    """
    Inspects whether archive_path is part of a split/multipart archive and detects missing volumes.
    Supports:
      - 7-Zip / generic numeric volumes: *.7z.001, *.zip.001, *.001 .. *.999
      - WinRAR modern volumes: *.part1.rar, *.part01.rar ..
      - Legacy ZIP split: *.z01 .. + *.zip
      - Legacy RAR split: *.rar + *.r00 ..
    Returns dict:
      {
        "is_multipart": bool,
        "first_part": str,
        "found_parts": list[str],
        "missing_parts": list[str],
        "error": str,
      }
    """
    abs_p = os.path.abspath(archive_path)
    folder = os.path.dirname(abs_p)
    bname = os.path.basename(abs_p)
    out = {
        "is_multipart": False,
        "first_part": abs_p,
        "found_parts": [abs_p] if os.path.exists(abs_p) else [],
        "missing_parts": [],
        "error": "",
    }
    if not os.path.isdir(folder):
        return out

    # 1. Numeric split volumes: something.001, something.002, ... (3 or 4 digits)
    m_num = re.match(r"^(.+)\.(\d{3,4})$", bname, re.IGNORECASE)
    if m_num:
        out["is_multipart"] = True
        prefix = m_num.group(1)
        pad_len = len(m_num.group(2))
        part_map = {}
        for fn in os.listdir(folder):
            mm = re.match(r"^" + re.escape(prefix) + r"\.(\d{" + str(pad_len) + r"})$", fn, re.IGNORECASE)
            if mm:
                part_map[int(mm.group(1))] = os.path.join(folder, fn)
        if not part_map:
            return out
        max_n = max(part_map.keys())
        found = []
        missing = []
        for n in range(1, max_n + 1):
            if n in part_map:
                found.append(part_map[n])
            else:
                missing.append("{0}.{1}".format(prefix, str(n).zfill(pad_len)))
        out["found_parts"] = found
        out["missing_parts"] = missing
        if 1 in part_map:
            out["first_part"] = part_map[1]
        if missing:
            out["error"] = "Bagian arsip multipart tidak lengkap! Bagian yang hilang: " + ", ".join(missing)
        return out

    # 2. WinRAR .part1.rar / .part01.rar
    m_rar = re.match(r"^(.+)\.part(\d+)\.rar$", bname, re.IGNORECASE)
    if m_rar:
        out["is_multipart"] = True
        prefix = m_rar.group(1)
        pad_len = len(m_rar.group(2))
        part_map = {}
        for fn in os.listdir(folder):
            mm = re.match(r"^" + re.escape(prefix) + r"\.part(\d+)\.rar$", fn, re.IGNORECASE)
            if mm:
                part_map[int(mm.group(1))] = os.path.join(folder, fn)
        if not part_map:
            return out
        max_n = max(part_map.keys())
        found = []
        missing = []
        for n in range(1, max_n + 1):
            if n in part_map:
                found.append(part_map[n])
            else:
                missing.append("{0}.part{1}.rar".format(prefix, str(n).zfill(pad_len)))
        out["found_parts"] = found
        out["missing_parts"] = missing
        if 1 in part_map:
            out["first_part"] = part_map[1]
        if missing:
            out["error"] = "Bagian arsip RAR multipart tidak lengkap! Bagian yang hilang: " + ", ".join(missing)
        return out

    # 3. Legacy ZIP split (.z01, .z02, ... + .zip)
    m_zsplit = re.match(r"^(.+)\.(z\d{2}|zip)$", bname, re.IGNORECASE)
    if m_zsplit:
        prefix = m_zsplit.group(1)
        z_map = {}
        zip_main = ""
        for fn in os.listdir(folder):
            if fn.lower() == (prefix + ".zip").lower():
                zip_main = os.path.join(folder, fn)
            else:
                mz = re.match(r"^" + re.escape(prefix) + r"\.z(\d{2})$", fn, re.IGNORECASE)
                if mz:
                    z_map[int(mz.group(1))] = os.path.join(folder, fn)
        if z_map:
            out["is_multipart"] = True
            max_n = max(z_map.keys())
            found = []
            missing = []
            for n in range(1, max_n + 1):
                if n in z_map:
                    found.append(z_map[n])
                else:
                    missing.append("{0}.z{1:02d}".format(prefix, n))
            if zip_main:
                found.append(zip_main)
                out["first_part"] = zip_main
            else:
                missing.append(prefix + ".zip")
            out["found_parts"] = found
            out["missing_parts"] = missing
            if missing:
                out["error"] = "Bagian arsip ZIP split tidak lengkap! Bagian yang hilang: " + ", ".join(missing)
            return out

    return out


# ---------------------------------------------------------------------------
# REUSABLE QT WIDGETS FOR OUTPUT NAMING & DESTINATION
# ---------------------------------------------------------------------------
class SingleOutputControlWidget(QtWidgets.QWidget):
    """Compact output filename + destination folder selector with auto-suggestion & conflict check."""
    validity_changed = pyqtSignal(bool, str)

    def __init__(self, files, ext, cfg, default_suffix="", parent=None):
        super(SingleOutputControlWidget, self).__init__(parent)
        self.files = list(files or [])
        self.ext = ext if (not ext or ext.startswith(".")) else ("." + ext)
        self.cfg = dict(cfg or {})
        self._overwrite = bool(self.cfg.get("overwrite_existing", False))

        default_dir = ""
        if self.cfg.get("output_mode") == "custom_folder":
            cdir = str(self.cfg.get("custom_output_dir", "") or "").strip()
            if cdir and os.path.isdir(cdir):
                default_dir = cdir
        if not default_dir and self.files:
            default_dir = os.path.dirname(os.path.abspath(self.files[0]))

        suggested = suggest_output_stem(self.files, default_suffix=default_suffix)

        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)

        form = QtWidgets.QFormLayout()
        form.setSpacing(8)

        name_row = QtWidgets.QHBoxLayout()
        name_row.setSpacing(6)
        self.ed_name = QtWidgets.QLineEdit(suggested)
        self.ed_name.setPlaceholderText("Nama file hasil...")
        self.ed_name.textChanged.connect(self._validate)
        self.lbl_ext = QtWidgets.QLabel(self.ext)
        self.lbl_ext.setObjectName("MutedText")
        name_row.addWidget(self.ed_name, 1)
        if self.ext:
            name_row.addWidget(self.lbl_ext)
        form.addRow("Nama Hasil:", name_row)

        dir_row = QtWidgets.QHBoxLayout()
        dir_row.setSpacing(6)
        self.ed_dir = QtWidgets.QLineEdit(default_dir)
        self.ed_dir.setPlaceholderText("Folder tujuan penyimpanan...")
        self.ed_dir.textChanged.connect(self._validate)
        btn_browse = QtWidgets.QPushButton("Pilih...")
        btn_browse.clicked.connect(self._pick_dir)
        dir_row.addWidget(self.ed_dir, 1)
        dir_row.addWidget(btn_browse)
        form.addRow("Lokasi Simpan:", dir_row)
        lay.addLayout(form)

        self.lbl_status = QtWidgets.QLabel("")
        self.lbl_status.setWordWrap(True)
        lay.addWidget(self.lbl_status)
        self._validate()

    def set_extension(self, ext):
        self.ext = ext if (not ext or ext.startswith(".")) else ("." + ext)
        self.lbl_ext.setText(self.ext)
        self._validate()

    def _pick_dir(self):
        d = QtWidgets.QFileDialog.getExistingDirectory(self, "Pilih Folder Tujuan", self.ed_dir.text().strip())
        if d:
            self.ed_dir.setText(d)

    def _validate(self):
        stem = self.ed_name.text().strip()
        out_dir = self.ed_dir.text().strip()
        ok, err = validate_filename_stem(stem)
        if not ok:
            self.lbl_status.setText("Tidak Valid: " + err)
            self.lbl_status.setStyleSheet("color: {0}; font-size: 8.8pt; font-weight: bold;".format(active_theme_palette()["error"]))
            self.validity_changed.emit(False, err)
            return
        if not out_dir or not os.path.isdir(out_dir):
            msg = "Folder tujuan tidak ditemukan. Pilih folder lain."
            self.lbl_status.setText("Tidak Valid: " + msg)
            self.lbl_status.setStyleSheet("color: {0}; font-size: 8.8pt; font-weight: bold;".format(active_theme_palette()["error"]))
            self.validity_changed.emit(False, msg)
            return
        full_p = os.path.join(out_dir, stem + self.ext)
        has_existing = os.path.exists(full_p) or (
            self.ext.lower() in _ARCHIVE_FAMILY_EXTS
            and bool(find_existing_archive_family(out_dir, stem, self.ext))
        )
        if has_existing:
            note = "Akan ditimpa." if self._overwrite else "Nama hasil akan disesuaikan."
            self.lbl_status.setText("Catatan: " + note)
            self.lbl_status.setStyleSheet("color: {0}; font-size: 8.8pt;".format(active_theme_palette()["warning"]))
        else:
            self.lbl_status.setText("Hasil: " + stem + self.ext)
            self.lbl_status.setStyleSheet("color: {0}; font-size: 8.8pt;".format(active_theme_palette()["success"]))
        self.validity_changed.emit(True, "")

    def get_output_stem(self):
        return self.ed_name.text().strip()

    def get_output_dir(self):
        return self.ed_dir.text().strip()

    def is_valid(self):
        ok, _ = validate_filename_stem(self.ed_name.text().strip())
        d = self.ed_dir.text().strip()
        return ok and bool(d) and os.path.isdir(d)


class MultiFileOutputNamingWidget(QtWidgets.QWidget):
    """
    Multi-file output naming control:
    - Quick Prefix & Suffix fields above the list
    - Checkbox: Use parent folder name as prefix
    - Per-file individual editable output stem (double-click or type directly)
    - Live final preview + duplicate/invalid/existing-file conflict detection
    - Output destination selector (same folder as source vs custom folder)
    """
    validity_changed = pyqtSignal(bool, str)

    def __init__(self, files, ext_resolver, cfg, default_suffix="", parent=None):
        super(MultiFileOutputNamingWidget, self).__init__(parent)
        self.files = list(files or [])
        self.ext_resolver = ext_resolver
        self.cfg = dict(cfg or {})
        self._overwrite = bool(self.cfg.get("overwrite_existing", False))
        self._manual_stems = {}  # row_idx -> user-edited stem
        self._updating_table = False

        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)

        # Quick Prefix / Suffix row
        quick_row = QtWidgets.QHBoxLayout()
        quick_row.setSpacing(8)
        quick_row.addWidget(QtWidgets.QLabel("Awalan:"))
        self.ed_prefix = QtWidgets.QLineEdit("")
        self.ed_prefix.setPlaceholderText("Awalan (opsional)")
        self.ed_prefix.textChanged.connect(self._recompute_table)
        quick_row.addWidget(self.ed_prefix, 1)

        quick_row.addWidget(QtWidgets.QLabel("Akhiran:"))
        self.ed_suffix = QtWidgets.QLineEdit(default_suffix)
        self.ed_suffix.setPlaceholderText("Akhiran (opsional)")
        self.ed_suffix.textChanged.connect(self._recompute_table)
        quick_row.addWidget(self.ed_suffix, 1)

        btn_reset = QtWidgets.QPushButton("Atur Ulang")
        btn_reset.setToolTip("Pulihkan nama sesuai awalan dan akhiran.")
        btn_reset.clicked.connect(self._reset_manual_edits)
        quick_row.addWidget(btn_reset)
        lay.addLayout(quick_row)

        # Parent folder prefix toggle + Destination folder
        opt_row = QtWidgets.QHBoxLayout()
        opt_row.setSpacing(10)
        self.chk_parent_prefix = QtWidgets.QCheckBox("Awalan dari folder")
        self.chk_parent_prefix.toggled.connect(self._recompute_table)
        opt_row.addWidget(self.chk_parent_prefix)
        opt_row.addStretch()
        lay.addLayout(opt_row)

        dir_row = QtWidgets.QHBoxLayout()
        dir_row.setSpacing(6)
        dir_row.addWidget(QtWidgets.QLabel("Folder Hasil:"))
        default_dir = ""
        if self.cfg.get("output_mode") == "custom_folder":
            cdir = str(self.cfg.get("custom_output_dir", "") or "").strip()
            if cdir and os.path.isdir(cdir):
                default_dir = cdir
        self.ed_dir = QtWidgets.QLineEdit(default_dir)
        self.ed_dir.setPlaceholderText("Kosong = folder sumber")
        self.ed_dir.textChanged.connect(self._recompute_table)
        btn_dir = QtWidgets.QPushButton("Pilih...")
        btn_dir.clicked.connect(self._pick_dir)
        dir_row.addWidget(self.ed_dir, 1)
        dir_row.addWidget(btn_dir)
        lay.addLayout(dir_row)

        # Editable preview table
        self.tbl = QtWidgets.QTableWidget(len(self.files), 3)
        self.tbl.setHorizontalHeaderLabels(["Sumber", "Nama Hasil", "Hasil"])
        self.tbl.verticalHeader().setVisible(False)
        self.tbl.setMinimumHeight(140)
        self.tbl.setMaximumHeight(220)
        hdr = self.tbl.horizontalHeader()
        hdr.setSectionResizeMode(QtWidgets.QHeaderView.Stretch)
        self.tbl.horizontalHeaderItem(1).setToolTip("Klik dua kali untuk mengubah nama.")
        self.tbl.itemChanged.connect(self._on_item_edited)
        lay.addWidget(self.tbl, 1)

        self.lbl_summary = QtWidgets.QLabel("")
        self.lbl_summary.setWordWrap(True)
        lay.addWidget(self.lbl_summary)

        self._has_errors = False
        self._recompute_table()

    def _pick_dir(self):
        start_d = self.ed_dir.text().strip() or (os.path.dirname(os.path.abspath(self.files[0])) if self.files else "")
        d = QtWidgets.QFileDialog.getExistingDirectory(self, "Pilih Folder Tujuan", start_d)
        if d:
            self.ed_dir.setText(d)

    def _reset_manual_edits(self):
        self._manual_stems.clear()
        self._recompute_table()

    def _default_stem_for_row(self, idx):
        p = self.files[idx]
        base = os.path.basename(os.path.normpath(p)) if os.path.isdir(p) else os.path.splitext(os.path.basename(p))[0]
        parts = []
        if self.chk_parent_prefix.isChecked():
            pf = get_parent_folder_name(p)
            if pf:
                parts.append(pf + "_")
        pref = self.ed_prefix.text()
        if pref:
            parts.append(pref)
        parts.append(base)
        suff = self.ed_suffix.text()
        if suff:
            parts.append(suff)
        return "".join(parts)

    def _resolve_dir_for_row(self, idx):
        custom_d = self.ed_dir.text().strip()
        if custom_d:
            return custom_d
        return os.path.dirname(os.path.abspath(self.files[idx]))

    def _resolve_ext_for_row(self, idx):
        ext = self.ext_resolver(self.files[idx]) if callable(self.ext_resolver) else str(self.ext_resolver or "")
        if ext and not ext.startswith("."):
            ext = "." + ext
        return ext

    def _on_item_edited(self, item):
        if self._updating_table or item.column() != 1:
            return
        row = item.row()
        if 0 <= row < len(self.files):
            self._manual_stems[row] = item.text()
            self._refresh_conflict_status()

    def _recompute_table(self):
        self._updating_table = True
        try:
            self.tbl.setRowCount(len(self.files))
            for i, p in enumerate(self.files):
                it_src = QtWidgets.QTableWidgetItem(os.path.basename(p))
                it_src.setFlags(it_src.flags() & ~Qt.ItemIsEditable)
                it_src.setToolTip(p)
                self.tbl.setItem(i, 0, it_src)

                stem = self._manual_stems.get(i, self._default_stem_for_row(i))
                it_edit = QtWidgets.QTableWidgetItem(stem)
                it_edit.setFlags(it_edit.flags() | Qt.ItemIsEditable)
                self.tbl.setItem(i, 1, it_edit)

                it_prev = QtWidgets.QTableWidgetItem("")
                it_prev.setFlags(it_prev.flags() & ~Qt.ItemIsEditable)
                self.tbl.setItem(i, 2, it_prev)
        finally:
            self._updating_table = False
        self._refresh_conflict_status()

    def _refresh_conflict_status(self):
        self._updating_table = True
        try:
            custom_d = self.ed_dir.text().strip()
            dir_invalid = bool(custom_d) and not os.path.isdir(custom_d)
            planned = []
            for i in range(len(self.files)):
                it_edit = self.tbl.item(i, 1)
                stem = it_edit.text().strip() if it_edit is not None else self._default_stem_for_row(i)
                ext = self._resolve_ext_for_row(i)
                out_d = self._resolve_dir_for_row(i)
                planned.append((i, stem, ext, out_d))

            conflicts = detect_output_conflicts(planned, overwrite=self._overwrite)
            err_cnt = 0
            warn_cnt = 0
            for i, info in conflicts.items():
                it_prev = self.tbl.item(i, 2)
                if it_prev is None:
                    it_prev = QtWidgets.QTableWidgetItem("")
                    it_prev.setFlags(it_prev.flags() & ~Qt.ItemIsEditable)
                    self.tbl.setItem(i, 2, it_prev)
                if info["error"]:
                    err_cnt += 1
                    it_prev.setText("{0}  [KONFLIK: {1}]".format(info["filename"], info["error"]))
                    it_prev.setForeground(QtGui.QColor(active_theme_palette()["error"]))
                elif info["warning"]:
                    warn_cnt += 1
                    it_prev.setText("{0}  ({1})".format(info["filename"], info["warning"]))
                    it_prev.setForeground(QtGui.QColor(active_theme_palette()["warning"]))
                else:
                    it_prev.setText(info["filename"])
                    it_prev.setForeground(QtGui.QColor(active_theme_palette()["success"]))
                it_prev.setToolTip(it_prev.text())

            if dir_invalid:
                self._has_errors = True
                msg = "Folder tujuan tidak ditemukan. Pilih folder lain."
                self.lbl_summary.setText("Tidak Valid: " + msg)
                self.lbl_summary.setStyleSheet("color: {0}; font-size: 8.8pt; font-weight: bold;".format(active_theme_palette()["error"]))
                self.validity_changed.emit(False, msg)
            elif err_cnt > 0:
                self._has_errors = True
                msg = "{0} nama bentrok atau tidak valid. Perbaiki sebelum lanjut.".format(err_cnt)
                self.lbl_summary.setText("Tidak Valid: " + msg)
                self.lbl_summary.setStyleSheet("color: {0}; font-size: 8.8pt; font-weight: bold;".format(active_theme_palette()["error"]))
                self.validity_changed.emit(False, msg)
            elif warn_cnt > 0:
                self._has_errors = False
                self.lbl_summary.setText("Diperbaiki: {0} nama".format(warn_cnt))
                self.lbl_summary.setStyleSheet("color: {0}; font-size: 8.8pt;".format(active_theme_palette()["warning"]))
                self.validity_changed.emit(True, "")
            else:
                self._has_errors = False
                self.lbl_summary.setText("Siap: {0} file".format(len(self.files)))
                self.lbl_summary.setStyleSheet("color: {0}; font-size: 8.8pt;".format(active_theme_palette()["success"]))
                self.validity_changed.emit(True, "")
        finally:
            self._updating_table = False

    def is_valid(self):
        return not self._has_errors

    def get_output_dir(self):
        return self.ed_dir.text().strip()

    def get_stem_map(self):
        """Returns dict {abs_src_path: custom_stem} for every file in the list."""
        out = {}
        for i, p in enumerate(self.files):
            it_edit = self.tbl.item(i, 1)
            stem = it_edit.text().strip() if it_edit is not None else self._default_stem_for_row(i)
            out[os.path.abspath(p)] = stem
        return out
