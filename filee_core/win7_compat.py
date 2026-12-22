# -*- coding: utf-8 -*-
"""
Windows 7 SP1 Compatibility, Portable Storage (Deep Freeze Safe),
COM Explorer Selection Reader, Registry Integration, and Engine Discovery.
Strictly Python 3.8 compatible.
"""

import os
import sys
import json
import shutil
import tempfile
import subprocess
import ctypes
from ctypes import wintypes

# ---------------------------------------------------------------------------
# 1. PORTABLE PATH & DEEP FREEZE AWARE RESOLUTION
# ---------------------------------------------------------------------------
def get_app_dir():
    """Returns the real folder where Filee_Win7.exe or filee_win7.py lives."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    # Go up from filee_core/ to project root
    here = os.path.dirname(os.path.abspath(__file__))
    if os.path.basename(here) == "filee_core":
        return os.path.dirname(here)
    return here


def get_resource_path(relative_path):
    """Resolves bundled PyInstaller _MEIPASS assets or local assets folder."""
    app_dir = get_app_dir()
    local_override = os.path.join(app_dir, relative_path)
    if os.path.exists(local_override):
        return local_override
    base_path = getattr(sys, "_MEIPASS", app_dir)
    return os.path.join(base_path, relative_path)


APP_DIR = get_app_dir()
PORTABLE_FLAG_NAME = "portable.flag"
STORAGE_MODE = "installed"
STORAGE_WRITABLE = True
STORAGE_WARNING = ""
LAST_STORAGE_ERROR = ""
DATA_DIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "Filee")
CONFIG_PATH = os.path.join(DATA_DIR, "settings.json")
HISTORY_PATH = os.path.join(DATA_DIR, "history.json")
LOG_PATH = os.path.join(DATA_DIR, "filee.log")


def resolve_storage_dir(app_dir=None):
    """
    Determines storage mode & directory without ever moving/deleting old data
    and without silently falling back when portable mode is read-only.
    Returns (mode, data_dir, writable, warning_msg).
    """
    base_app = os.path.abspath(app_dir) if app_dir else get_app_dir()
    flag_path = os.path.join(base_app, PORTABLE_FLAG_NAME)
    is_portable = os.path.exists(flag_path)
    if is_portable:
        mode = "portable"
        target_dir = os.path.join(base_app, "filee_data")
    else:
        mode = "installed"
        target_dir = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "Filee")

    writable = False
    warning_msg = ""
    try:
        os.makedirs(target_dir, exist_ok=True)
        test_file = os.path.join(target_dir, ".write_test_{0}".format(os.getpid()))
        with open(test_file, "w", encoding="utf-8") as f:
            f.write("ok")
            f.flush()
        os.remove(test_file)
        writable = True
    except Exception as exc:
        writable = False
        if is_portable:
            warning_msg = (
                "Mode portabel aktif (portable.flag ditemukan), tetapi folder data '{0}' "
                "tidak dapat ditulisi ({1}). Pengaturan tidak akan disimpan ke lokasi lain secara diam-diam."
            ).format(target_dir, exc)
        else:
            warning_msg = (
                "Folder data '{0}' tidak dapat ditulisi ({1}). Pengaturan mungkin tidak tersimpan."
            ).format(target_dir, exc)
    return mode, target_dir, writable, warning_msg


def ensure_portable_dirs(app_dir=None):
    """
    Initializes global storage paths according to dual-mode rules:
    - portable.flag next to EXE -> <APP_DIR>/filee_data (NO silent fallback if read-only)
    - otherwise -> %APPDATA%/Filee
    """
    global APP_DIR, STORAGE_MODE, STORAGE_WRITABLE, STORAGE_WARNING
    global DATA_DIR, CONFIG_PATH, HISTORY_PATH, LOG_PATH
    if app_dir:
        APP_DIR = os.path.abspath(app_dir)
    mode, target_dir, writable, warning_msg = resolve_storage_dir(APP_DIR)
    STORAGE_MODE = mode
    STORAGE_WRITABLE = writable
    STORAGE_WARNING = warning_msg
    DATA_DIR = target_dir
    CONFIG_PATH = os.path.join(DATA_DIR, "settings.json")
    HISTORY_PATH = os.path.join(DATA_DIR, "history.json")
    LOG_PATH = os.path.join(DATA_DIR, "filee.log")
    return writable


def get_storage_status():
    return {
        "mode": STORAGE_MODE,
        "data_dir": DATA_DIR,
        "writable": STORAGE_WRITABLE,
        "warning": STORAGE_WARNING,
        "last_error": LAST_STORAGE_ERROR,
    }


ensure_portable_dirs()

# ---------------------------------------------------------------------------
# 2. WINDOWS 7 DWM / AERO & WIN32 API HELPERS
# ---------------------------------------------------------------------------
IS_WINDOWS = (sys.platform == "win32")

if IS_WINDOWS:
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
else:
    user32 = None
    kernel32 = None

VK_LBUTTON = 0x01
VK_RBUTTON = 0x02
VK_MBUTTON = 0x04
VK_SHIFT = 0x10
VK_CONTROL = 0x11
VK_LCONTROL = 0xA2
VK_RCONTROL = 0xA3
VK_TAB = 0x09
VK_ALT = 0x12
VK_ESCAPE = 0x1B
VK_SPACE = 0x20


class POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


def is_dwm_aero_enabled():
    """Checks DwmIsCompositionEnabled via dwmapi.dll (Win7 Aero vs Classic)."""
    if not IS_WINDOWS:
        return True
    try:
        dwmapi = ctypes.windll.dwmapi
        enabled = wintypes.BOOL()
        hr = dwmapi.DwmIsCompositionEnabled(ctypes.byref(enabled))
        if hr == 0:
            return bool(enabled.value)
    except Exception:
        pass
    return False


def is_key_down(vk_code):
    if not IS_WINDOWS:
        return False
    return (user32.GetAsyncKeyState(vk_code) & 0x8000) != 0


def get_cursor_pos():
    if not IS_WINDOWS:
        return 0, 0
    pt = POINT()
    if user32.GetCursorPos(ctypes.byref(pt)):
        return pt.x, pt.y
    return 0, 0


def get_foreground_process_name():
    """Returns lowercase executable basename of the foreground window (e.g. 'photoshop.exe')."""
    if not IS_WINDOWS:
        return ""
    try:
        hwnd = user32.GetForegroundWindow()
        if not hwnd:
            return ""
        pid = wintypes.DWORD(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if not pid.value:
            return ""
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        hproc = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid.value)
        if not hproc:
            return ""
        try:
            buf = ctypes.create_unicode_buffer(512)
            size = wintypes.DWORD(512)
            if kernel32.QueryFullProcessImageNameW(hproc, 0, buf, ctypes.byref(size)):
                return os.path.basename(buf.value).lower()
        finally:
            kernel32.CloseHandle(hproc)
    except Exception:
        pass
    return ""


_NAMED_VKS = {
    "SPACE": 0x20,
    "TAB": 0x09,
    "RETURN": 0x0D,
    "ENTER": 0x0D,
    "ESC": 0x1B,
    "ESCAPE": 0x1B,
    "BACKSPACE": 0x08,
    "INS": 0x2D,
    "INSERT": 0x2D,
    "DEL": 0x2E,
    "DELETE": 0x2E,
    "HOME": 0x24,
    "END": 0x23,
    "PGUP": 0x21,
    "PAGEUP": 0x21,
    "PGDOWN": 0x22,
    "PAGEDOWN": 0x22,
    "LEFT": 0x25,
    "UP": 0x26,
    "RIGHT": 0x27,
    "DOWN": 0x28,
    ";": 0xBA,
    "=": 0xBB,
    ",": 0xBC,
    "-": 0xBD,
    ".": 0xBE,
    "/": 0xBF,
    "`": 0xC0,
    "[": 0xDB,
    "\\": 0xDC,
    "]": 0xDD,
    "'": 0xDE,
}


def parse_hotkey_to_vks_ex(hotkey_str):
    """
    Parses a shortcut string (e.g. 'Ctrl', 'Win+Shift+/', 'Alt+Q', 'F8')
    into (req_ctrl, req_alt, req_shift, req_win, main_vk). Returns None if empty/invalid.
    """
    if not hotkey_str or not isinstance(hotkey_str, str):
        return None
    parts = [p.strip() for p in hotkey_str.split("+") if p.strip()]
    if not parts:
        return None
    req_ctrl = False
    req_alt = False
    req_shift = False
    req_win = False
    main_vk = 0
    for p in parts:
        up = p.upper()
        if up in ("CTRL", "CONTROL"):
            req_ctrl = True
        elif up == "ALT":
            req_alt = True
        elif up == "SHIFT":
            req_shift = True
        elif up in ("WIN", "META", "WINDOWS"):
            req_win = True
        elif len(up) == 1 and ("A" <= up <= "Z" or "0" <= up <= "9"):
            main_vk = ord(up)
        elif up.startswith("F") and up[1:].isdigit():
            fnum = int(up[1:])
            if 1 <= fnum <= 24:
                main_vk = 0x6F + fnum
        elif up in _NAMED_VKS:
            main_vk = _NAMED_VKS[up]
    if main_vk == 0 and not (req_ctrl or req_alt or req_shift or req_win):
        return None
    return (req_ctrl, req_alt, req_shift, req_win, main_vk)


def parse_hotkey_to_vks(hotkey_str):
    """
    Parses a QKeySequence-style string (e.g. 'Alt+Q', 'Ctrl+Shift+D', 'F8', 'Ctrl+Alt+Space')
    into (req_ctrl, req_alt, req_shift, main_vk). Returns None if empty/invalid.
    """
    ex = parse_hotkey_to_vks_ex(hotkey_str)
    if not ex:
        return None
    return (ex[0], ex[1], ex[2], ex[4])


def get_foreground_window_class():
    if not IS_WINDOWS:
        return 0, ""
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return 0, ""
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buf, 256)
    return hwnd, buf.value


# ---------------------------------------------------------------------------
# 3. PURE COM EXPLORER SELECTION READER (NO CLIPBOARD HACK)
# ---------------------------------------------------------------------------
def get_explorer_selected_files():
    """
    Reads selected items directly from the active Windows Explorer window
    using Shell.Application COM (IShellWindows / ShellFolderView.SelectedItems).
    Works cleanly on Windows 7 SP1 without touching the clipboard.
    """
    if not IS_WINDOWS:
        return []
    selected_paths = []
    try:
        import pythoncom
        import win32com.client

        pythoncom.CoInitialize()
        try:
            fg_hwnd = user32.GetForegroundWindow()
            shell = win32com.client.Dispatch("Shell.Application")
            windows = shell.Windows()
            target_win = None

            for i in range(windows.Count):
                try:
                    win = windows.Item(i)
                    if win is not None and int(win.HWND) == int(fg_hwnd):
                        target_win = win
                        break
                except Exception:
                    continue

            if target_win is None and windows.Count > 0:
                for i in range(windows.Count - 1, -1, -1):
                    try:
                        win = windows.Item(i)
                        if win is not None and hasattr(win, "Document"):
                            target_win = win
                            break
                    except Exception:
                        continue

            if target_win is not None:
                doc = target_win.Document
                items = doc.SelectedItems()
                for idx in range(items.Count):
                    item = items.Item(idx)
                    path = getattr(item, "Path", "")
                    if path and os.path.exists(path):
                        selected_paths.append(os.path.abspath(path))
        finally:
            pythoncom.CoUninitialize()
    except Exception:
        try:
            ps_script = (
                "$fg = [Int64](Add-Type -MemberDefinition '[DllImport(\"user32.dll\")] "
                "public static extern IntPtr GetForegroundWindow();' -Name W32 -Namespace F -PassThru)::GetForegroundWindow();"
                "$sh = New-Object -ComObject Shell.Application;"
                "foreach ($w in $sh.Windows()) { if ($w.HWND -eq $fg) { "
                "foreach ($it in $w.Document.SelectedItems()) { $it.Path }; break } }"
            )
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            out = subprocess.check_output(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
                startupinfo=startupinfo,
                timeout=1.5,
                stderr=subprocess.DEVNULL,
            )
            for line in out.decode("utf-8", errors="ignore").splitlines():
                p = line.strip()
                if p and os.path.exists(p):
                    selected_paths.append(os.path.abspath(p))
        except Exception:
            pass

    seen = set()
    unique_paths = []
    for p in selected_paths:
        if p not in seen:
            seen.add(p)
            unique_paths.append(p)
    return unique_paths


# ---------------------------------------------------------------------------
# 4. CONFIGURATION, HISTORY & THEME ENGINE
# ---------------------------------------------------------------------------
DEFAULT_CONFIG = {
    "language": "id",
    "show_tray_icon": True,
    "theme_file": "filee_soft.json",
    "theme_mode": "dark",
    "ctrl_drag_enabled": True,
    "drag_modifiers": ["Ctrl"],
    "drag_mouse_button": "left",
    "drag_scope": "explorer",
    "drag_open_face": "front",
    "show_floating_badge": False,
    "progress_ring_style": "arc",
    "ui_scale": 100,
    "nav_collapsed": False,
    "use_system_font": False,
    "ctrl_hold_enabled": False,
    "ctrl_hold_ms": 500,
    "allow_late_modifier": True,
    "flip_with_wheel": True,
    "flip_key": "tab",
    "excluded_apps": [],
    "trigger_modifier": "ctrl",
    "key_chord_enabled": True,
    "chord_scope": "explorer",
    "chord_open_face": "front",
    "custom_hotkey": "Ctrl",
    "disabled_actions": [],
    "donut_outer_radius": 190,
    "donut_hole_ratio": 36,
    "donut_slice_opacity": 95,
    "donut_show_captions": True,
    "custom_accent": "",
    "corner_radius": 14,
    "reduce_animations": False,
    "badge_x": -1,
    "badge_y": -1,
    "output_mode": "same_folder",  # "same_folder" or "custom_folder"
    "custom_output_dir": "",
    "overwrite_existing": False,
    "open_folder_after": False,
    "close_action": "tray",  # "tray" or "exit"
    "keep_file_dates": False,
    "no_history": False,
    "history_limit": 100,
    # Lossless / Maximum Quality defaults (no quality degradation!)
    "preserve_quality": True,
    "jpeg_quality": 98,
    "jpeg_subsampling_444": True,
    "jpeg_compress_quality": 70,
    "webp_quality": 95,
    "webp_lossless": False,
    "pdf_dpi": 300,
    "svg_scale": 4.0,
    "video_crf": 18,
    "audio_bitrate": "320k",
    "ffmpeg_path": "",
    "soffice_path": "",
    "sevenzip_path": "",
    "rar_path": "",
    "donut_opacity": 0.94,
    "auto_start": False,
    "watch_folders": [],
}


_EXTERNAL_EXE_CONFIG_KEYS = ("ffmpeg_path", "soffice_path", "sevenzip_path", "rar_path")


def _clamp_int(val, default, lo, hi):
    try:
        iv = int(val)
    except Exception:
        return default
    return max(lo, min(hi, iv))


def _clamp_float(val, default, lo, hi):
    try:
        fv = float(val)
    except Exception:
        return default
    return max(lo, min(hi, fv))


def validate_and_sanitize_config(raw_dict, base_cfg=None):
    """
    Validates & sanitizes a config dict (from disk or JSON import) against DEFAULT_CONFIG.
    Returns (sanitized_cfg, warnings_list, external_exe_paths_dict).
    Never executes external paths; callers importing untrusted JSON should confirm external_exe_paths.
    """
    base = dict(DEFAULT_CONFIG)
    if isinstance(base_cfg, dict):
        base.update({k: v for k, v in base_cfg.items() if k in DEFAULT_CONFIG})
    warnings = []
    external_paths = {}

    if not isinstance(raw_dict, dict):
        warnings.append("Format konfigurasi bukan objek JSON yang valid.")
        return base, warnings, external_paths

    out = dict(base)
    int_ranges = {
        "ui_scale": (80, 130),
        "ctrl_hold_ms": (250, 1500),
        "donut_outer_radius": (130, 240),
        "donut_hole_ratio": (25, 60),
        "donut_slice_opacity": (40, 100),
        "corner_radius": (0, 24),
        "badge_x": (-1, 10000),
        "badge_y": (-1, 10000),
        "history_limit": (10, 2000),
        "jpeg_quality": (50, 100),
        "jpeg_compress_quality": (30, 95),
        "webp_quality": (30, 100),
        "pdf_dpi": (72, 600),
        "video_crf": (10, 35),
    }
    float_ranges = {
        "svg_scale": (1.0, 8.0),
        "donut_opacity": (0.4, 1.0),
    }
    enum_values = {
        "language": ("id", "en"),
        "theme_mode": ("light", "dark"),
        "drag_mouse_button": ("left", "middle", "right"),
        "drag_scope": ("explorer", "anywhere"),
        "chord_scope": ("explorer", "anywhere"),
        "drag_open_face": ("front", "back"),
        "chord_open_face": ("front", "back"),
        "progress_ring_style": ("arc", "ticks"),
        "flip_key": ("tab", "space"),
        "trigger_modifier": ("ctrl", "custom", "alt", "ctrl_alt", "shift_alt", "ctrl_shift"),
        "output_mode": ("same_folder", "custom_folder"),
        "close_action": ("tray", "exit"),
    }

    for k, v in raw_dict.items():
        if k not in DEFAULT_CONFIG:
            warnings.append("Kunci tidak dikenal diabaikan: {0}".format(k))
            continue
        default_v = DEFAULT_CONFIG[k]
        if k in _EXTERNAL_EXE_CONFIG_KEYS:
            s = str(v or "").strip() if isinstance(v, str) else ""
            if s and ("\x00" in s or len(s) > 400):
                warnings.append("Path engine tidak valid diabaikan: {0}".format(k))
                continue
            if s != str(base.get(k, "") or "").strip() and s:
                external_paths[k] = s
            out[k] = s
        elif isinstance(default_v, bool):
            out[k] = bool(v)
        elif k in int_ranges:
            lo, hi = int_ranges[k]
            out[k] = _clamp_int(v, default_v, lo, hi)
        elif k in float_ranges:
            lo, hi = float_ranges[k]
            out[k] = _clamp_float(v, default_v, lo, hi)
        elif k in enum_values:
            sv = str(v or "").strip().lower()
            if sv in enum_values[k]:
                out[k] = sv
            else:
                warnings.append("Nilai tidak valid untuk {0}: {1}".format(k, v))
        elif k == "watch_folders":
            if isinstance(v, list):
                clean_rules = []
                for rule in v:
                    if not isinstance(rule, dict):
                        continue
                    folder = str(rule.get("folder", "") or "").strip()
                    action = str(rule.get("action", "") or "").strip()
                    if not folder or not action or "\x00" in folder:
                        continue
                    clean_rules.append({
                        "folder": folder,
                        "action": action,
                        "enabled": bool(rule.get("enabled", True)),
                        "extensions": str(rule.get("extensions", "") or "").strip(),
                    })
                out[k] = clean_rules
            else:
                warnings.append("watch_folders bukan daftar yang valid.")
        elif isinstance(default_v, list):
            if isinstance(v, list):
                out[k] = [str(x).strip() for x in v if isinstance(x, (str, int, float)) and str(x).strip()]
            else:
                warnings.append("{0} bukan daftar yang valid.".format(k))
        elif isinstance(default_v, str):
            sv = str(v or "").strip() if isinstance(v, str) else default_v
            if k == "theme_file":
                sv = os.path.basename(sv)
                if not sv.endswith(".json"):
                    sv = default_v
            elif k == "custom_accent":
                if sv and not (len(sv) == 7 and sv.startswith("#")):
                    warnings.append("Format warna aksen tidak valid: {0}".format(sv))
                    sv = ""
            out[k] = sv
    return out, warnings, external_paths


def _atomic_write_json(path, data):
    """Writes JSON atomically via temp file + flush + fsync + os.replace."""
    global LAST_STORAGE_ERROR
    if not STORAGE_WRITABLE:
        LAST_STORAGE_ERROR = STORAGE_WARNING or ("Folder data tidak dapat ditulisi: " + DATA_DIR)
        return False
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    tmp_path = "{0}.{1}.tmp".format(path, os.getpid())
    try:
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
            f.flush()
            try:
                os.fsync(f.fileno())
            except Exception:
                pass
        os.replace(tmp_path, path)
        LAST_STORAGE_ERROR = ""
        return True
    except Exception as exc:
        LAST_STORAGE_ERROR = str(exc)
        try:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
        except Exception:
            pass
        return False


def load_config():
    cfg = dict(DEFAULT_CONFIG)
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                sanitized, _, _ = validate_and_sanitize_config(loaded, base_cfg=cfg)
                cfg = sanitized
        except Exception:
            pass
    return cfg


def save_config(cfg):
    sanitized, _, _ = validate_and_sanitize_config(cfg, base_cfg=DEFAULT_CONFIG)
    return _atomic_write_json(CONFIG_PATH, sanitized)


def load_history():
    if os.path.exists(HISTORY_PATH):
        try:
            with open(HISTORY_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, list):
                return [item for item in data if isinstance(item, dict)]
        except Exception:
            pass
    return []


def save_history(items, limit=None):
    lim = _clamp_int(limit if limit is not None else 100, 100, 10, 2000)
    clean_items = [item for item in (items or []) if isinstance(item, dict)][:lim]
    return _atomic_write_json(HISTORY_PATH, clean_items)


def _rgb(hex_color):
    value = hex_color.lstrip("#")
    if len(value) == 3:
        value = "".join(ch * 2 for ch in value)
    try:
        return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))
    except (ValueError, IndexError):
        return (0, 0, 0)


def contrast_ratio(foreground, background):
    def luminance(color):
        channels = [v / 255.0 for v in _rgb(color)]
        linear = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in channels]
        return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]
    a, b = luminance(foreground), luminance(background)
    return (max(a, b) + 0.05) / (min(a, b) + 0.05)


def contrast_text(background):
    return "#000000" if contrast_ratio("#000000", background) >= contrast_ratio("#FFFFFF", background) else "#FFFFFF"


def readable_color(foreground, background, minimum=4.5):
    """Adjust a semantic color toward black or white until text is readable."""
    if contrast_ratio(foreground, background) >= minimum:
        return foreground
    source = _rgb(foreground)
    target = _rgb(contrast_text(background))
    for step in range(1, 101):
        rgb = tuple(int(round(a + (b - a) * step / 100.0)) for a, b in zip(source, target))
        candidate = "#{:02X}{:02X}{:02X}".format(*rgb)
        if contrast_ratio(candidate, background) >= minimum:
            return candidate
    return contrast_text(background)


def active_theme_palette():
    # Dialogs should follow the active preview, not only the last saved setting.
    try:
        from PyQt5 import QtWidgets
        app = QtWidgets.QApplication.instance()
        palette = app.property("fileeActivePalette") if app else None
        if isinstance(palette, dict):
            return palette
    except Exception:
        pass
    cfg = load_config()
    return load_theme_palette(cfg.get("theme_file", "filee_soft.json"), cfg.get("theme_mode", "dark"), cfg.get("custom_accent", ""))


def load_theme_palette(theme_file, mode="dark", custom_accent=""):
    fallback = {
        "page": "#F6F5F1",
        "surface": "#FFFFFF",
        "surfaceAlt": "#EFEDE6",
        "hover": "#E6E3DA",
        "border": "#DEDCD5",
        "accent": "#7F77DD",
        "accentStrong": "#5F59A6",
        "accentSoft": "#E7E5F9",
        "accentFaint": "#F3F2FC",
        "onAccent": "#FFFFFF",
        "text": "#1F1E1D",
        "textSecondary": "#6B6A66",
        "danger": "#C73A39",
        "error": "#C73A39",
        "warning": "#9A5B0C",
        "success": "#0F7A5A",
    }
    path = get_resource_path(os.path.join("assets", "themes", theme_file))
    pal = {}
    if not os.path.exists(path):
        merged = dict(fallback)
    else:
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            pal = data.get(mode) or data.get("light") or data.get("dark") or fallback
            merged = dict(fallback)
            merged.update(pal)
        except Exception:
            merged = dict(fallback)
    if custom_accent and isinstance(custom_accent, str) and custom_accent.startswith("#") and len(custom_accent) in (4, 7):
        merged["accent"] = custom_accent
        merged["accentStrong"] = custom_accent
    # Sparse theme files must derive missing values from their own surfaces,
    # rather than silently inheriting the light fallback palette.
    if "accentSoft" not in pal:
        merged["accentSoft"] = merged["surfaceAlt"]
    if "accentFaint" not in pal:
        merged["accentFaint"] = merged["surfaceAlt"]
    if "hover" not in pal:
        merged["hover"] = merged["surfaceAlt"]
    if "accentStrong" not in pal:
        merged["accentStrong"] = readable_color(merged["accent"], merged["accentSoft"])
    if "error" not in pal:
        merged["error"] = merged["danger"]
    # Pick the most demanding of the page and card backgrounds.
    for key in ("textSecondary", "success", "warning", "danger", "error"):
        worst = min((merged[name] for name in ("page", "surface", "surfaceAlt")),
                    key=lambda bg: contrast_ratio(merged[key], bg))
        merged[key] = readable_color(merged[key], worst)
    merged["onAccent"] = contrast_text(merged["accent"])
    return merged


# ---------------------------------------------------------------------------
# 5. EXTERNAL ENGINE AUTO-DISCOVERY (PORTABLE FIRST)
# ---------------------------------------------------------------------------
def find_ffmpeg(cfg):
    candidates = [
        cfg.get("ffmpeg_path", "").strip(),
        os.path.join(APP_DIR, "ffmpeg.exe"),
        os.path.join(APP_DIR, "engines", "ffmpeg.exe"),
        os.path.join(APP_DIR, "engines", "ffmpeg", "bin", "ffmpeg.exe"),
        os.path.join(APP_DIR, "bin", "ffmpeg.exe"),
        shutil.which("ffmpeg") or "",
    ]
    for c in candidates:
        if c and os.path.isfile(c):
            return c
    try:
        import imageio_ffmpeg
        bundled = imageio_ffmpeg.get_ffmpeg_exe()
        if bundled and os.path.isfile(bundled):
            return bundled
    except Exception:
        pass
    return ""


def find_soffice(cfg):
    candidates = [
        cfg.get("soffice_path", "").strip(),
        os.path.join(APP_DIR, "LibreOffice", "program", "soffice.exe"),
        os.path.join(APP_DIR, "LibreOfficePortable", "App", "libreoffice", "program", "soffice.exe"),
        os.path.join(APP_DIR, "engines", "LibreOffice", "program", "soffice.exe"),
        r"C:\Program Files\LibreOffice\program\soffice.exe",
        r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
        shutil.which("soffice") or "",
    ]
    if IS_WINDOWS:
        try:
            import winreg
            for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
                for sub in (
                    r"SOFTWARE\LibreOffice\UNO\InstallPath",
                    r"SOFTWARE\WOW6432Node\LibreOffice\UNO\InstallPath",
                ):
                    try:
                        with winreg.OpenKey(hive, sub) as k:
                            val, _ = winreg.QueryValueEx(k, "")
                            if val:
                                candidates.append(os.path.join(val, "soffice.exe"))
                    except OSError:
                        pass
        except Exception:
            pass
    for c in candidates:
        if c and os.path.isfile(c):
            return c
    return ""


def find_office_com_engines():
    """
    Fast registry check (HKCR) for Microsoft Office & WPS Office COM ProgIDs
    without launching any Office process during status checks.
    """
    found = {"word": [], "excel": [], "powerpoint": []}
    if not IS_WINDOWS:
        return found
    try:
        import winreg
        checks = [
            ("word", "Word.Application"),
            ("word", "KWPS.Application"),
            ("excel", "Excel.Application"),
            ("excel", "KET.Application"),
            ("powerpoint", "PowerPoint.Application"),
            ("powerpoint", "KWPP.Application"),
        ]
        for kind, prog_id in checks:
            try:
                with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, prog_id):
                    found[kind].append(prog_id)
            except OSError:
                pass
    except Exception:
        pass
    return found


def find_7zip(cfg):
    """Finds 7-Zip CLI (bundled official 7za.exe or installed 7z.exe) for 7z/ZIP split/AES-256/verify."""
    candidates = [
        cfg.get("sevenzip_path", "").strip(),
        get_resource_path(os.path.join("engines", "7zip", "7za.exe")),
        get_resource_path(os.path.join("engines", "7zip", "7z.exe")),
        os.path.join(APP_DIR, "engines", "7zip", "7za.exe"),
        os.path.join(APP_DIR, "engines", "7zip", "7z.exe"),
        os.path.join(APP_DIR, "7za.exe"),
        os.path.join(APP_DIR, "7z.exe"),
        os.path.join(APP_DIR, "engines", "7z.exe"),
        os.path.join(APP_DIR, "engines", "7-Zip", "7z.exe"),
        r"C:\Program Files\7-Zip\7z.exe",
        r"C:\Program Files (x86)\7-Zip\7z.exe",
        shutil.which("7z") or "",
        shutil.which("7za") or "",
    ]
    for c in candidates:
        if c and os.path.isfile(c):
            return c
    return ""


def find_7zip_full(cfg):
    """Finds full 7z.exe (with 7z.dll / unRAR plugin) needed for .rar extraction when WinRAR is absent."""
    candidates = [
        cfg.get("sevenzip_path", "").strip(),
        get_resource_path(os.path.join("engines", "7zip", "7z.exe")),
        os.path.join(APP_DIR, "engines", "7zip", "7z.exe"),
        os.path.join(APP_DIR, "7z.exe"),
        os.path.join(APP_DIR, "engines", "7z.exe"),
        os.path.join(APP_DIR, "engines", "7-Zip", "7z.exe"),
        r"C:\Program Files\7-Zip\7z.exe",
        r"C:\Program Files (x86)\7-Zip\7z.exe",
        shutil.which("7z") or "",
    ]
    for c in candidates:
        if c and os.path.isfile(c) and os.path.basename(c).lower() == "7z.exe":
            return c
    return ""


def find_rar(cfg):
    """Auto-detects WinRAR CLI (Rar.exe) or WinRAR.exe for creating/extracting .rar archives."""
    candidates = [
        cfg.get("rar_path", "").strip(),
        os.path.join(APP_DIR, "Rar.exe"),
        os.path.join(APP_DIR, "WinRAR.exe"),
        os.path.join(APP_DIR, "engines", "Rar.exe"),
        os.path.join(APP_DIR, "engines", "WinRAR", "Rar.exe"),
        r"C:\Program Files\WinRAR\Rar.exe",
        r"C:\Program Files (x86)\WinRAR\Rar.exe",
        r"C:\Program Files\WinRAR\WinRAR.exe",
        r"C:\Program Files (x86)\WinRAR\WinRAR.exe",
        shutil.which("rar") or "",
        shutil.which("WinRAR") or "",
    ]
    for c in candidates:
        if c and os.path.isfile(c):
            return c
    return ""


def find_unrar(cfg):
    """Finds UnRAR.exe, Rar.exe, or WinRAR.exe for extracting .rar archives."""
    rar = find_rar(cfg)
    if rar:
        return rar
    candidates = [
        os.path.join(APP_DIR, "UnRAR.exe"),
        os.path.join(APP_DIR, "engines", "UnRAR.exe"),
        r"C:\Program Files\WinRAR\UnRAR.exe",
        r"C:\Program Files (x86)\WinRAR\UnRAR.exe",
        shutil.which("unrar") or "",
    ]
    for c in candidates:
        if c and os.path.isfile(c):
            return c
    return ""


RUN_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_VALUE_NAME = "FileeWin7Portable"


def get_startup_command():
    if getattr(sys, "frozen", False):
        return '"{0}" --tray'.format(os.path.abspath(sys.executable))
    pyw = sys.executable.replace("python.exe", "pythonw.exe")
    if not os.path.exists(pyw):
        pyw = sys.executable
    main_py = os.path.join(APP_DIR, "filee_win7.py")
    return '"{0}" "{1}" --tray'.format(pyw, main_py)


def is_autostart_enabled():
    if not IS_WINDOWS:
        return False
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_REG_PATH, 0, winreg.KEY_READ) as k:
            val, _ = winreg.QueryValueEx(k, RUN_VALUE_NAME)
            return bool(val)
    except Exception:
        return False


def set_autostart_enabled(enabled):
    if not IS_WINDOWS:
        return False
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_REG_PATH, 0, winreg.KEY_SET_VALUE) as k:
            if enabled:
                winreg.SetValueEx(k, RUN_VALUE_NAME, 0, winreg.REG_SZ, get_startup_command())
            else:
                try:
                    winreg.DeleteValue(k, RUN_VALUE_NAME)
                except FileNotFoundError:
                    pass
        return True
    except Exception:
        return False

# ---------------------------------------------------------------------------
# 6. HKCU CONTEXT MENU INTEGRATION (NO ADMIN NEEDED)
# ---------------------------------------------------------------------------
REG_PATHS = [
    r"Software\Classes\*\shell\FileeConvert",
    r"Software\Classes\Directory\shell\FileeConvert",
]


def get_exe_launch_command():
    if getattr(sys, "frozen", False):
        return '"{0}" "%1"'.format(os.path.abspath(sys.executable))
    pyw = sys.executable.replace("python.exe", "pythonw.exe")
    if not os.path.exists(pyw):
        pyw = sys.executable
    main_py = os.path.join(APP_DIR, "filee_win7.py")
    return '"{0}" "{1}" "%1"'.format(pyw, main_py)


def is_context_menu_installed():
    if not IS_WINDOWS:
        return False
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_PATHS[0]):
            return True
    except Exception:
        return False


def install_context_menu():
    if not IS_WINDOWS:
        return False
    import winreg
    cmd = get_exe_launch_command()
    icon_path = get_resource_path(os.path.join("assets", "filee.ico"))
    for base in REG_PATHS:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, base) as k:
            winreg.SetValueEx(k, "", 0, winreg.REG_SZ, "Convert with Filee")
            if os.path.exists(icon_path):
                winreg.SetValueEx(k, "Icon", 0, winreg.REG_SZ, icon_path)
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, base + r"\command") as ck:
            winreg.SetValueEx(ck, "", 0, winreg.REG_SZ, cmd)
    return True


def uninstall_context_menu():
    if not IS_WINDOWS:
        return False
    import winreg
    for base in REG_PATHS:
        for sub in (base + r"\command", base):
            try:
                winreg.DeleteKey(winreg.HKEY_CURRENT_USER, sub)
            except Exception:
                pass
    return True


def export_portable_reg_files():
    ensure_portable_dirs()
    cmd_escaped = get_exe_launch_command().replace("\\", "\\\\").replace('"', '\\"')
    icon_escaped = get_resource_path(os.path.join("assets", "filee.ico")).replace("\\", "\\\\")

    install_reg = os.path.join(DATA_DIR, "Install_Filee_ContextMenu.reg")
    uninstall_reg = os.path.join(DATA_DIR, "Uninstall_Filee_ContextMenu.reg")

    content_in = (
        "Windows Registry Editor Version 5.00\r\n\r\n"
        "[HKEY_CURRENT_USER\\Software\\Classes\\*\\shell\\FileeConvert]\r\n"
        "@=\"Convert with Filee\"\r\n"
        "\"Icon\"=\"{icon}\"\r\n\r\n"
        "[HKEY_CURRENT_USER\\Software\\Classes\\*\\shell\\FileeConvert\\command]\r\n"
        "@=\"{cmd}\"\r\n\r\n"
        "[HKEY_CURRENT_USER\\Software\\Classes\\Directory\\shell\\FileeConvert]\r\n"
        "@=\"Convert with Filee\"\r\n"
        "\"Icon\"=\"{icon}\"\r\n\r\n"
        "[HKEY_CURRENT_USER\\Software\\Classes\\Directory\\shell\\FileeConvert\\command]\r\n"
        "@=\"{cmd}\"\r\n"
    ).format(icon=icon_escaped, cmd=cmd_escaped)

    content_out = (
        "Windows Registry Editor Version 5.00\r\n\r\n"
        "[-HKEY_CURRENT_USER\\Software\\Classes\\*\\shell\\FileeConvert]\r\n"
        "[-HKEY_CURRENT_USER\\Software\\Classes\\Directory\\shell\\FileeConvert]\r\n"
    )

    with open(install_reg, "w", encoding="utf-16") as f:
        f.write(content_in)
    with open(uninstall_reg, "w", encoding="utf-16") as f:
        f.write(content_out)

    return install_reg, uninstall_reg
