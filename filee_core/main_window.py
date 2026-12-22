# -*- coding: utf-8 -*-
"""
Fluent Main Window matched to KnifeLemon/Filee (Filee-main/src/Filee.App).
- Soft cream/charcoal surfaces (#F6F5F1 / #1B1B19), elevated rounded cards (16px),
  signature #7F77DD violet accent, filled Material SVG icons, and collapsible 64/230px nav rail.
- 8 Pages mirroring MainWindowViewModel:
  Beranda, Umum, Pemicu, Toolbar Donut, Watch Folders, Tema, Mesin, Tentang.
Strictly Python 3.8 compatible.
"""

import os
import json
import math

from PyQt5 import QtCore, QtGui, QtWidgets
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QIcon, QFont, QPixmap

from .win7_compat import (
    is_autostart_enabled,
    set_autostart_enabled,
    get_resource_path,
    is_context_menu_installed,
    install_context_menu,
    uninstall_context_menu,
    export_portable_reg_files,
    validate_and_sanitize_config,
    get_storage_status,
    contrast_text,
    readable_color,
    APP_DIR,
    DATA_DIR,
)
from .converters import get_engine_status
from .icons import get_svg_icon, get_svg_pixmap
from .i18n import tr
from .i18n import ui_text
from .update_checker import APP_VERSION, GITHUB_REPOSITORY, UpdateCheckWorker, compare_versions, is_valid_repository
from .profiles import (
    ALL_PRESET_ACTIONS,
    preset_actions_for_language,
    ALL_IMAGE_EXTS,
    PDF_EXTS,
    DOC_EXTS,
    SHEET_EXTS,
    PRES_EXTS,
    TEXT_EXTS,
    DATA_EXTS,
    SUBTITLE_EXTS,
    SVG_EXTS,
    VIDEO_EXTS,
    AUDIO_EXTS,
    ARCHIVE_EXTS,
    classify_files_chapters,
)


_ENGINE_NOTES = {
    "Pillow (Gambar)": "JPG, PNG, WEBP, TIFF, BMP, ICO, ICNS, GIF, Upscale 2x/4x HD",
    "PyMuPDF (PDF Lossless)": "Merge, Split, Rotate, PDF <-> Gambar 300 DPI, XLSX/PPTX/MD",
    "pdf2docx (PDF -> Word HQ)": "Rekonstruksi layout, tabel & gambar PDF ke .docx offline",
    "pillow-heif (HEIC/HEIF)": "Foto iPhone / Apple HEIC & HEIF",
    "psd-tools (PSD/PSB)": "Adobe Photoshop PSD / PSB ke PNG/JPG/PDF",
    "PyQt5.QtSvg (Vektor SVG)": "Render SVG 4x Ultra Anti-Aliasing",
    "QtPrintSupport (Vector PDF)": "Ekspor SVG & Teks ke PDF Vektor",
    "FFmpeg (Video/Audio)": "MP4, MKV, MOV, GIF, MP3, WAV, FLAC, Trim",
    "7-Zip (Arsip .7z)": "Buat & Ekstrak arsip .7z dan ekstrak .iso (bawaan / 7z.exe)",
    "WinRAR (Buat & Ekstrak RAR)": "Buat & Ekstrak arsip .rar via WinRAR",
    "MS Office / WPS (COM)": "Word, Excel, PowerPoint & WPS (Layout Asli 100% Utuh)",
    "LibreOffice (Office HQ)": "Opsional untuk konversi layout Office penuh (DOCX/XLSX/PPTX -> PDF)",
}

_ENGINE_DISPLAY_EN = {
    "Pillow (Gambar)": "Pillow (Images)",
    "PyMuPDF (PDF Lossless)": "PyMuPDF (Lossless PDF)",
    "pdf2docx (PDF -> Word HQ)": "pdf2docx (PDF -> Word HQ)",
    "pillow-heif (HEIC/HEIF)": "pillow-heif (HEIC/HEIF)",
    "psd-tools (PSD/PSB)": "psd-tools (PSD/PSB)",
    "PyQt5.QtSvg (Vektor SVG)": "PyQt5.QtSvg (Vector SVG)",
    "QtPrintSupport (Vector PDF)": "QtPrintSupport (Vector PDF)",
    "FFmpeg (Video/Audio)": "FFmpeg (Video/Audio)",
    "7-Zip (Arsip .7z)": "7-Zip (.7z Archives)",
    "WinRAR (Buat & Ekstrak RAR)": "WinRAR (Create & Extract RAR)",
    "MS Office / WPS (COM)": "MS Office / WPS (COM)",
    "LibreOffice (Office HQ)": "LibreOffice (Office HQ)",
}

_ENGINE_NOTES_EN = {
    "Pillow (Gambar)": "JPG, PNG, WEBP, TIFF, BMP, ICO, ICNS, GIF, HD 2x/4x Upscale",
    "PyMuPDF (PDF Lossless)": "Merge, Split, Rotate, PDF <-> Images 300 DPI, XLSX/PPTX/MD",
    "pdf2docx (PDF -> Word HQ)": "Reconstructs PDF layout, tables & images into offline .docx",
    "pillow-heif (HEIC/HEIF)": "Apple iPhone HEIC & HEIF photos",
    "psd-tools (PSD/PSB)": "Adobe Photoshop PSD / PSB to PNG/JPG/PDF",
    "PyQt5.QtSvg (Vektor SVG)": "4x Ultra Anti-Aliased SVG rasterization",
    "QtPrintSupport (Vector PDF)": "Direct SVG & Text export to crisp Vector PDF",
    "FFmpeg (Video/Audio)": "MP4, MKV, MOV, GIF, MP3, WAV, FLAC, Clip Trim",
    "7-Zip (Arsip .7z)": "Create & extract .7z archives and extract .iso (built-in / 7z.exe)",
    "WinRAR (Buat & Ekstrak RAR)": "Create & extract .rar archives via WinRAR",
    "MS Office / WPS (COM)": "Word, Excel, PowerPoint & WPS (100% original layout)",
    "LibreOffice (Office HQ)": "Optional full Office layout converter (DOCX/XLSX/PPTX -> PDF)",
}

_THEME_LABELS = {
    "filee_soft.json": ("Filee Soft", "Palet lembut asli Filee", "Original Filee soft palette"),
    "catppuccin.json": ("Catppuccin", "Pastel Mocha / Latte", "Mocha / Latte pastels"),
    "nord.json": ("Nord", "Biru Arktik tenang", "Calm Arctic blue"),
    "dracula.json": ("Dracula", "Gelap kontras tinggi", "High-contrast dark"),
    "monokai.json": ("Monokai", "Klasik editor hangat", "Warm classic editor"),
}


def _contrast_text_for(hex_color):
    return contrast_text(hex_color)


def build_app_stylesheet(pal, radius=14, scale_pct=100):
    r_card = max(0, min(24, int(radius)))
    r_btn = max(0, min(14, max(0, r_card - 5)))
    r_drop = max(0, min(26, r_card + 6))
    r_choice = max(0, min(18, max(0, r_card - 2)))
    sc = max(80, min(130, int(scale_pct))) / 100.0
    p = dict(pal)
    p["onAccent"] = _contrast_text_for(p.get("accent", "#7F77DD"))
    app = QtWidgets.QApplication.instance()
    if app is not None:
        app.setProperty("fileeActivePalette", p)
    p["onAccentHover"] = _contrast_text_for(p.get("accentStrong", p.get("accent", "#7F77DD")))
    p["accentText"] = readable_color(p["accentStrong"], p["accentSoft"])
    p["r_card"] = r_card
    p["r_btn"] = r_btn
    p["r_drop"] = r_drop
    p["r_choice"] = r_choice
    p["fs_base"] = round(9.5 * sc, 1)
    p["fs_muted"] = round(8.5 * sc, 1)
    p["fs_title"] = round(17.0 * sc, 1)
    p["fs_sec"] = round(11.0 * sc, 1)
    return """
    QMainWindow, QDialog, QWidget {{
        background-color: {page};
        color: {text};
        font-family: 'Segoe UI';
        font-size: {fs_base}pt;
    }}
    QLabel {{
        background-color: transparent;
        color: {text};
    }}
    QLabel#MutedText {{
        color: {textSecondary};
        font-size: {fs_muted}pt;
    }}
    QLabel#PageTitle {{
        font-size: {fs_title}pt;
        font-weight: bold;
        color: {text};
    }}
    QLabel#SectionTitle {{
        font-size: {fs_sec}pt;
        font-weight: bold;
        color: {text};
    }}
    QFrame#Sidebar {{
        background-color: {surface};
        border-right: 1px solid {border};
    }}
    QFrame#Sidebar QWidget {{
        background-color: transparent;
    }}
    QFrame#Card, QFrame#ShortcutCard {{
        background-color: {surface};
        border: 1px solid {border};
        border-radius: {r_card}px;
    }}
    QFrame#Card > QLabel, QFrame#ShortcutCard > QLabel {{
        background-color: transparent;
    }}
    QFrame#ShortcutCard {{
        background-color: {page};
        border-radius: {r_choice}px;
    }}
    QLabel#ShortcutPill {{
        color: {accentStrong};
        font-weight: bold;
        font-size: 8.5pt;
    }}
    QFrame#DropZone {{
        background-color: {accentFaint};
        border: 1.5px solid {accentSoft};
        border-radius: {r_drop}px;
    }}
    QFrame#DropZone:hover {{
        background-color: {accentSoft};
        border-color: {accent};
    }}
    QPushButton#NavBtn {{
        background-color: transparent;
        color: {text};
        border: none;
        border-radius: {r_btn}px;
        padding: 9px 12px;
        text-align: left;
        font-size: 9.5pt;
        font-weight: 500;
    }}
    QPushButton#NavBtn:hover {{
        background-color: {surfaceAlt};
        color: {text};
    }}
    QPushButton#NavBtn[active="true"] {{
        background-color: {accentSoft};
        color: {text};
        font-weight: bold;
    }}
    QPushButton#NavBtn[collapsed="true"] {{
        padding: 9px 0px;
        text-align: center;
    }}
    QPushButton {{
        background-color: {surface};
        color: {text};
        border: 1px solid {border};
        padding: 7px 14px;
        border-radius: {r_btn}px;
        font-weight: 500;
        min-height: 20px;
        outline: none;
    }}
    QPushButton[compact="true"] {{
        padding: 3px 7px;
    }}
    QPushButton:focus {{
        border-color: {accent};
    }}
    QPushButton:hover {{
        background-color: {surfaceAlt};
        border-color: {accent};
    }}
    QPushButton:pressed {{
        background-color: {hover};
    }}
    QPushButton:checked {{
        background-color: {accentSoft};
        border-color: {accent};
        color: {text};
    }}
    QPushButton:disabled {{
        color: {textSecondary};
        border-color: {border};
    }}
    QPushButton#PrimaryBtn, QFrame#Card QPushButton#PrimaryBtn {{
        background-color: {accent};
        color: {onAccent};
        border: 1px solid {accent};
        padding: 8px 18px;
        border-radius: {r_btn}px;
        font-weight: bold;
    }}
    QPushButton#PrimaryBtn:hover, QFrame#Card QPushButton#PrimaryBtn:hover {{
        background-color: {accentStrong};
        border-color: {accentStrong};
        color: {onAccentHover};
    }}
    QPushButton#PrimaryBtn:disabled, QFrame#Card QPushButton#PrimaryBtn:disabled {{
        background-color: {surfaceAlt};
        border-color: {border};
        color: {textSecondary};
    }}
    QPushButton#GhostDangerBtn {{
        background-color: transparent;
        color: {danger};
        border: 1px solid transparent;
        padding: 6px 10px;
        border-radius: {r_btn}px;
        font-weight: 600;
    }}
    QPushButton#GhostDangerBtn:hover {{
        background-color: {surfaceAlt};
        border-color: {danger};
    }}
    QPushButton#ChoiceCard, QFrame#Card QPushButton#ChoiceCard {{
        background-color: {surface};
        color: {text};
        border: 1.5px solid {border};
        border-radius: {r_choice}px;
        padding: 12px 14px;
        text-align: left;
    }}
    QPushButton#ChoiceCard:hover, QFrame#Card QPushButton#ChoiceCard:hover {{
        background-color: {surfaceAlt};
        border-color: {accent};
    }}
    QPushButton#ChoiceCard[selected="true"], QFrame#Card QPushButton#ChoiceCard[selected="true"] {{
        background-color: {accentSoft};
        border: 1.5px solid {accent};
        color: {accentText};
        font-weight: bold;
    }}
    QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QListWidget, QTableWidget {{
        background-color: {surface};
        color: {text};
        border: 1px solid {border};
        border-radius: 9px;
        padding: 6px 10px;
        selection-background-color: {accent};
        selection-color: {onAccent};
    }}
    QTableWidget {{
        alternate-background-color: {surfaceAlt};
        gridline-color: {border};
    }}
    QTableWidget#BatchPreview {{
        alternate-background-color: {surfaceAlt};
    }}
    QTableWidget#CompressionResults {{
        selection-background-color: {accentSoft};
        selection-color: {text};
    }}
    QHeaderView {{
        background-color: {surfaceAlt};
        color: {text};
        border: none;
    }}
    QHeaderView::section {{
        background-color: {surfaceAlt};
        color: {text};
        border: none;
        border-right: 1px solid {border};
        border-bottom: 1px solid {border};
        padding: 7px 10px;
        font-weight: bold;
    }}
    QTableCornerButton::section {{
        background-color: {surfaceAlt};
        border: 1px solid {border};
    }}
    QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{
        border: 1.5px solid {accent};
    }}
    QComboBox QAbstractItemView {{
        background-color: {surface};
        color: {text};
        border: 1px solid {border};
        selection-background-color: {accentSoft};
        selection-color: {accentText};
        outline: 0;
    }}
    QCheckBox, QRadioButton {{
        spacing: 8px;
        color: {text};
        background-color: transparent;
    }}
    QCheckBox::indicator {{
        width: 17px;
        height: 17px;
        border-radius: 5px;
        border: 1.5px solid {border};
        background-color: {surface};
    }}
    QCheckBox::indicator:checked {{
        background-color: {accent};
        border-color: {accent};
    }}
    QToolTip {{
        background-color: {surfaceAlt};
        color: {text};
        border: 1px solid {border};
        padding: 4px 7px;
    }}
    QScrollArea {{
        border: none;
        background-color: transparent;
    }}
    QScrollBar:vertical {{
        background: transparent;
        width: 8px;
        margin: 2px 1px 2px 1px;
        border: none;
    }}
    QScrollBar::handle:vertical {{
        background-color: {border};
        border-radius: 3px;
        min-height: 32px;
    }}
    QScrollBar::handle:vertical:hover {{
        background-color: {accent};
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
        height: 0px;
        background: transparent;
        border: none;
    }}
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
        background: transparent;
        border: none;
    }}
    QScrollBar:horizontal {{
        background: transparent;
        height: 8px;
        margin: 1px 2px 1px 2px;
        border: none;
    }}
    QScrollBar::handle:horizontal {{
        background-color: {border};
        border-radius: 3px;
        min-width: 32px;
    }}
    QScrollBar::handle:horizontal:hover {{
        background-color: {accent};
    }}
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
        width: 0px;
        background: transparent;
        border: none;
    }}
    QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{
        background: transparent;
        border: none;
    }}
    QSlider::groove:horizontal {{
        height: 4px;
        background: {border};
        border-radius: 2px;
    }}
    QSlider::sub-page:horizontal {{
        background: {accent};
        border-radius: 2px;
    }}
    QSlider::handle:horizontal {{
        background: {accent};
        border: none;
        width: 16px;
        height: 16px;
        margin: -6px 0;
        border-radius: 8px;
    }}
    """.format(**p)


def _render_keycaps_into(layout, hotkey_str, pal, powertoys_blue=False):
    while layout.count():
        item = layout.takeAt(0)
        w = item.widget()
        if w is not None:
            w.hide()
            w.setParent(None)
            w.deleteLater()
    parts = [p.strip() for p in (hotkey_str or "Ctrl").split("+") if p.strip()]
    if not parts:
        parts = ["Ctrl"]
    bg_col = pal.get("accent", "#7F77DD")
    fg_col = _contrast_text_for(bg_col)
    for p in parts:
        low = p.lower()
        cap = QtWidgets.QLabel()
        cap.setAlignment(QtCore.Qt.AlignCenter)
        cap.setMinimumSize(36, 32)
        cap.setFixedHeight(32)
        cap.setSizePolicy(QtWidgets.QSizePolicy.Fixed, QtWidgets.QSizePolicy.Fixed)
        if low in ("win", "meta", "windows"):
            cap.setPixmap(get_svg_pixmap("windows", fg_col, 14))
            cap.setStyleSheet(
                "background-color: {bg}; border-radius: 7px; padding: 0px 10px;".format(bg=bg_col)
            )
        else:
            cap.setText(p)
            cap.setStyleSheet(
                "background-color: {bg}; color: {fg}; border-radius: 7px; "
                "padding: 0px 12px; font-weight: bold; font-size: 9.5pt;".format(bg=bg_col, fg=fg_col)
            )
        layout.addWidget(cap)


class ShortcutRecorderDialog(QtWidgets.QDialog):
    """Dialog perekam pintasan bergaya Microsoft PowerToys (mendukung Ctrl, Win, atau kombinasi bebas)."""
    def __init__(self, initial_hotkey, palette, lang="id", parent=None, modifiers_only=False):
        super(ShortcutRecorderDialog, self).__init__(parent)
        self.palette = palette
        self._lang = lang
        self._modifiers_only = bool(modifiers_only)
        self._hotkey = (initial_hotkey or "Ctrl").strip()
        self._peak_mods = []
        self._has_main_key = False
        self.setWindowTitle(tr("trig_drag_title" if self._modifiers_only else "trig_act_title", lang))
        self.setModal(True)
        self.setMinimumWidth(440)

        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 20)
        lay.setSpacing(14)

        lbl_title = QtWidgets.QLabel(tr("trig_rec_mod_title" if self._modifiers_only else "trig_rec_title", lang))
        lbl_title.setStyleSheet("font-size: 12.5pt; font-weight: bold; background: transparent;")
        lay.addWidget(lbl_title)

        lbl_sub = QtWidgets.QLabel(tr("trig_rec_mod_sub" if self._modifiers_only else "trig_rec_sub", lang))
        lbl_sub.setWordWrap(True)
        lbl_sub.setStyleSheet("color: {textSecondary}; font-size: 9pt; background: transparent;".format(**palette))
        lay.addWidget(lbl_sub)

        box = QtWidgets.QFrame()
        box.setStyleSheet(
            "background-color: {surfaceAlt}; border: 1.5px solid {accent}; "
            "border-radius: 12px; padding: 14px;".format(**palette)
        )
        self.cap_row = QtWidgets.QHBoxLayout(box)
        self.cap_row.setContentsMargins(12, 12, 12, 12)
        self.cap_row.setSpacing(8)
        self.cap_row.setAlignment(QtCore.Qt.AlignCenter)
        _render_keycaps_into(self.cap_row, self._hotkey, self.palette, powertoys_blue=True)
        lay.addWidget(box)

        btn_row = QtWidgets.QHBoxLayout()
        btn_reset = QtWidgets.QPushButton(ui_text("Reset (Ctrl)", self._lang))
        btn_reset.setAutoDefault(False)
        btn_reset.setFocusPolicy(QtCore.Qt.NoFocus)
        btn_reset.clicked.connect(self._reset_ctrl)
        btn_cancel = QtWidgets.QPushButton(tr("th_cancel", lang))
        btn_cancel.setAutoDefault(False)
        btn_cancel.setFocusPolicy(QtCore.Qt.NoFocus)
        btn_cancel.clicked.connect(self.reject)
        btn_save = QtWidgets.QPushButton(tr("th_save", lang))
        btn_save.setObjectName("PrimaryBtn")
        btn_save.setAutoDefault(False)
        btn_save.setFocusPolicy(QtCore.Qt.NoFocus)
        btn_save.clicked.connect(self.accept)
        btn_row.addWidget(btn_reset)
        btn_row.addStretch()
        btn_row.addWidget(btn_cancel)
        btn_row.addWidget(btn_save)
        lay.addLayout(btn_row)

    def _reset_ctrl(self):
        self._hotkey = "Ctrl"
        _render_keycaps_into(self.cap_row, self._hotkey, self.palette, powertoys_blue=True)

    def hotkey_text(self):
        return self._hotkey or "Ctrl"

    def _mods_from_event(self, event):
        mods = event.modifiers()
        parts = []
        if mods & QtCore.Qt.MetaModifier or event.key() == QtCore.Qt.Key_Meta:
            parts.append("Win")
        if mods & QtCore.Qt.ControlModifier or event.key() == QtCore.Qt.Key_Control:
            parts.append("Ctrl")
        if mods & QtCore.Qt.AltModifier or event.key() in (QtCore.Qt.Key_Alt, QtCore.Qt.Key_AltGr):
            parts.append("Alt")
        if mods & QtCore.Qt.ShiftModifier or event.key() == QtCore.Qt.Key_Shift:
            parts.append("Shift")
        return parts

    def keyPressEvent(self, event):
        key = event.key()
        if key == QtCore.Qt.Key_unknown:
            return
        mods_list = self._mods_from_event(event)
        is_mod_only = key in (
            QtCore.Qt.Key_Control,
            QtCore.Qt.Key_Shift,
            QtCore.Qt.Key_Alt,
            QtCore.Qt.Key_Meta,
            QtCore.Qt.Key_AltGr,
        )
        if is_mod_only:
            self._has_main_key = False
            if len(mods_list) >= len(self._peak_mods):
                self._peak_mods = mods_list
            if mods_list:
                self._hotkey = "+".join(mods_list)
                _render_keycaps_into(self.cap_row, self._hotkey, self.palette, powertoys_blue=True)
            event.accept()
            return

        if key == QtCore.Qt.Key_Escape and not mods_list:
            self.reject()
            return

        if self._modifiers_only:
            if mods_list:
                self._hotkey = "+".join(mods_list)
                _render_keycaps_into(self.cap_row, self._hotkey, self.palette, powertoys_blue=True)
            event.accept()
            return

        if key == QtCore.Qt.Key_Space:
            key_name = "Space"
        else:
            key_name = QtGui.QKeySequence(key).toString()
        if not key_name:
            return
        self._has_main_key = True
        self._peak_mods = []
        parts = list(mods_list) + [key_name]
        self._hotkey = "+".join(parts)
        _render_keycaps_into(self.cap_row, self._hotkey, self.palette, powertoys_blue=True)
        event.accept()

    def keyReleaseEvent(self, event):
        if not self._has_main_key and self._peak_mods:
            self._hotkey = "+".join(self._peak_mods)
            _render_keycaps_into(self.cap_row, self._hotkey, self.palette, powertoys_blue=True)
            self._peak_mods = []
        super(ShortcutRecorderDialog, self).keyReleaseEvent(event)


class ActivationShortcutField(QtWidgets.QFrame):
    """Tampilan keycap badge + tombol edit pensil bergaya Microsoft PowerToys."""
    hotkey_changed = pyqtSignal(str)

    def __init__(self, initial="Ctrl", palette=None, lang="id", parent=None, modifiers_only=False, suffix_badge=""):
        super(ActivationShortcutField, self).__init__(parent)
        self.palette = palette or {}
        self._lang = lang
        self._modifiers_only = bool(modifiers_only)
        self._suffix_badge = (suffix_badge or "").strip()
        self._hotkey = (initial or "Ctrl").strip()
        self.setObjectName("ShortcutBox")
        self.setCursor(QtCore.Qt.PointingHandCursor)
        self.setSizePolicy(QtWidgets.QSizePolicy.Fixed, QtWidgets.QSizePolicy.Fixed)
        self._apply_box_style()
        lay = QtWidgets.QHBoxLayout(self)
        lay.setContentsMargins(10, 8, 10, 8)
        lay.setSpacing(8)

        self.cap_lay = QtWidgets.QHBoxLayout()
        self.cap_lay.setContentsMargins(0, 0, 0, 0)
        self.cap_lay.setSpacing(6)
        lay.addLayout(self.cap_lay)

        self.btn_edit = QtWidgets.QPushButton()
        self.btn_edit.setToolTip(tr("trig_drag_title" if self._modifiers_only else "trig_act_title", lang))
        self.btn_edit.setFixedSize(30, 30)
        self.btn_edit.setAutoDefault(False)
        self.btn_edit.setFocusPolicy(QtCore.Qt.NoFocus)
        self.btn_edit.setIcon(get_svg_icon("edit", self.palette.get("text", "#F1EFE8"), 15))
        self.btn_edit.setStyleSheet(
            "QPushButton { background: transparent; border: none; border-radius: 6px; padding: 0px; }"
            "QPushButton:hover { background-color: rgba(255,255,255,0.10); }"
        )
        self.btn_edit.clicked.connect(self.open_recorder)
        lay.addWidget(self.btn_edit)
        self._refresh_caps()

    def _apply_box_style(self):
        self.setStyleSheet(
            "QFrame#ShortcutBox {{ background-color: {surfaceAlt}; "
            "border: 1px solid {border}; border-radius: 11px; }}".format(**self.palette)
        )

    def update_palette(self, palette):
        self.palette = palette
        self._apply_box_style()
        self.btn_edit.setIcon(get_svg_icon("edit", self.palette.get("text", "#F1EFE8"), 15))
        self._refresh_caps()

    def set_suffix_badge(self, text):
        self._suffix_badge = (text or "").strip()
        self._refresh_caps()

    def _refresh_caps(self):
        disp = self._hotkey
        if self._suffix_badge:
            disp = disp + "+" + self._suffix_badge
        _render_keycaps_into(self.cap_lay, disp, self.palette, powertoys_blue=True)

    def hotkey_text(self):
        return self._hotkey or "Ctrl"

    def set_hotkey_text(self, text):
        self._hotkey = (text or "Ctrl").strip()
        self._refresh_caps()

    def mousePressEvent(self, event):
        if event.button() == QtCore.Qt.LeftButton:
            self.open_recorder()
        super(ActivationShortcutField, self).mousePressEvent(event)

    def open_recorder(self):
        dlg = ShortcutRecorderDialog(self._hotkey, self.palette, self._lang, self, modifiers_only=self._modifiers_only)
        if dlg.exec_() == QtWidgets.QDialog.Accepted:
            self.set_hotkey_text(dlg.hotkey_text())
            self.hotkey_changed.emit(self._hotkey)


class _SmoothScrollArea(QtWidgets.QScrollArea):
    """QScrollArea with silky 60fps eased wheel scrolling matching Filee's Avalonia ScrollViewer."""
    def __init__(self, cfg_owner=None, parent=None):
        super(_SmoothScrollArea, self).__init__(parent)
        self._cfg_owner = cfg_owner
        self._target_y = None
        self._timer = QtCore.QTimer(self)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._step_scroll)
        self.setWidgetResizable(True)
        self.setFrameShape(QtWidgets.QFrame.NoFrame)

    def wheelEvent(self, event):
        sb = self.verticalScrollBar()
        if sb is None or sb.maximum() <= 0:
            super(_SmoothScrollArea, self).wheelEvent(event)
            return
        delta = event.angleDelta().y()
        if delta == 0:
            super(_SmoothScrollArea, self).wheelEvent(event)
            return
        reduce_anim = False
        if self._cfg_owner is not None and hasattr(self._cfg_owner, "cfg"):
            reduce_anim = bool(self._cfg_owner.cfg.get("reduce_animations", False))
        step = int(round(-delta * 0.72))
        if reduce_anim:
            sb.setValue(max(sb.minimum(), min(sb.maximum(), sb.value() + step)))
            event.accept()
            return
        if self._target_y is None or not self._timer.isActive():
            self._target_y = float(sb.value())
        self._target_y = max(float(sb.minimum()), min(float(sb.maximum()), self._target_y + step))
        if not self._timer.isActive():
            self._timer.start()
        event.accept()

    def _step_scroll(self):
        sb = self.verticalScrollBar()
        if sb is None or self._target_y is None:
            self._timer.stop()
            return
        cur = float(sb.value())
        diff = self._target_y - cur
        if abs(diff) < 0.8:
            sb.setValue(int(round(self._target_y)))
            self._target_y = None
            self._timer.stop()
            return
        nxt = cur + diff * 0.24
        if int(round(nxt)) == int(cur):
            nxt = cur + (1.0 if diff > 0 else -1.0)
        sb.setValue(int(round(nxt)))


class ToggleSwitch(QtWidgets.QWidget):
    """Pill toggle switch with animated knob + optional On/Off label matching original Filee."""
    toggled = pyqtSignal(bool)

    def __init__(self, checked=False, palette=None, parent=None, show_label=True):
        super(ToggleSwitch, self).__init__(parent)
        self._checked = bool(checked)
        self._pos = 1.0 if self._checked else 0.0
        self._show_label = bool(show_label)
        self.palette = palette or {}
        self._anim = None
        self.setCursor(QtCore.Qt.PointingHandCursor)
        self.setFixedSize(76 if self._show_label else 44, 24)
        self.setSizePolicy(QtWidgets.QSizePolicy.Fixed, QtWidgets.QSizePolicy.Fixed)

    def isChecked(self):
        return self._checked

    def setChecked(self, val):
        new_val = bool(val)
        if new_val == self._checked:
            return
        self._checked = new_val
        self._animate_to(1.0 if new_val else 0.0)
        self.toggled.emit(self._checked)

    def update_palette(self, pal):
        self.palette = pal or {}
        self.update()

    def _animate_to(self, target):
        if self._anim is not None:
            try:
                self._anim.stop()
            except Exception:
                pass
        anim = QtCore.QVariantAnimation(self)
        anim.setDuration(140)
        anim.setStartValue(float(self._pos))
        anim.setEndValue(float(target))
        anim.setEasingCurve(QtCore.QEasingCurve.OutCubic)
        anim.valueChanged.connect(self._on_anim_val)
        self._anim = anim
        anim.start()

    def _on_anim_val(self, val):
        self._pos = float(val)
        self.update()

    def mouseReleaseEvent(self, event):
        if event.button() == QtCore.Qt.LeftButton and self.rect().contains(event.pos()):
            self.setChecked(not self._checked)
        super(ToggleSwitch, self).mouseReleaseEvent(event)

    def paintEvent(self, event):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing, True)
        tw, th = 40.0, 20.0
        ty = (self.height() - th) / 2.0
        track_rect = QtCore.QRectF(1.0, ty, tw, th)

        accent = QtGui.QColor(self.palette.get("accent", "#7F77DD"))
        text_col = QtGui.QColor(self.palette.get("text", "#F1EFE8"))
        muted_col = QtGui.QColor(self.palette.get("textSecondary", "#AEACA4"))
        page_col = QtGui.QColor(self.palette.get("page", "#1B1B19"))

        if self._pos > 0.5:
            p.setPen(QtCore.Qt.NoPen)
            p.setBrush(accent)
            p.drawRoundedRect(track_rect, th / 2.0, th / 2.0)
            knob_col = page_col
        else:
            p.setPen(QtGui.QPen(muted_col, 1.3))
            p.setBrush(QtCore.Qt.NoBrush)
            p.drawRoundedRect(track_rect, th / 2.0, th / 2.0)
            knob_col = text_col

        kr = 6.0
        kx = 1.0 + 4.0 + kr + self._pos * (tw - 8.0 - 2.0 * kr)
        ky = ty + th / 2.0
        p.setPen(QtCore.Qt.NoPen)
        p.setBrush(knob_col)
        p.drawEllipse(QtCore.QPointF(kx, ky), kr, kr)

        if self._show_label:
            p.setPen(text_col)
            p.setFont(QtGui.QFont("Segoe UI", 9.5))
            lbl = "On" if self._checked else "Off"
            p.drawText(QtCore.QRectF(tw + 11.0, 0.0, self.width() - tw - 11.0, self.height()),
                       QtCore.Qt.AlignVCenter | QtCore.Qt.AlignLeft, lbl)
        p.end()


class _DonutPreviewCanvas(QtWidgets.QWidget):
    """Interactive radial Donut wheel preview matching Filee's Donut toolbar center card."""
    def __init__(self, palette=None, parent=None):
        super(_DonutPreviewCanvas, self).__init__(parent)
        self.palette = palette or {}
        self._title = "Gambar"
        self._slices = []
        self._hovered = -1
        self.setMinimumSize(230, 230)
        self.setFixedHeight(236)
        self.setMouseTracking(True)

    def set_data(self, title, slices):
        self._title = title
        self._slices = list(slices)[:12]
        self._hovered = -1
        self.update()

    def update_palette(self, pal):
        self.palette = pal or {}
        self.update()

    def mouseMoveEvent(self, event):
        cx, cy = self.width() / 2.0, self.height() / 2.0
        r_out = min(self.width(), self.height()) / 2.0 - 8.0
        r_in = r_out * 0.42
        dx, dy = event.pos().x() - cx, event.pos().y() - cy
        dist = math.hypot(dx, dy)
        n = len(self._slices)
        if n > 0 and r_in <= dist <= r_out:
            ang = (math.degrees(math.atan2(dy, dx)) + 90.0) % 360.0
            idx = int(ang // (360.0 / n)) % n
        else:
            idx = -1
        if idx != self._hovered:
            self._hovered = idx
            self.update()

    def leaveEvent(self, event):
        if self._hovered != -1:
            self._hovered = -1
            self.update()

    def paintEvent(self, event):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing, True)
        p.setRenderHint(QtGui.QPainter.TextAntialiasing, True)

        cx, cy = self.width() / 2.0, self.height() / 2.0
        r_out = min(self.width(), self.height()) / 2.0 - 8.0
        r_in = r_out * 0.42

        surf = QtGui.QColor(self.palette.get("surfaceAlt", "#31312E"))
        hub_bg = QtGui.QColor(self.palette.get("surface", "#262624"))
        border = QtGui.QColor(self.palette.get("border", "#454542"))
        accent = QtGui.QColor(self.palette.get("accent", "#7F77DD"))
        text_c = QtGui.QColor(self.palette.get("text", "#F1EFE8"))
        muted_c = QtGui.QColor(self.palette.get("textSecondary", "#AEACA4"))

        n = len(self._slices)
        if n > 0:
            span = 360.0 / n
            gap = 2.6 if n <= 6 else 1.8
            for i, sl in enumerate(self._slices):
                start_clk = i * span + gap / 2.0
                sweep_clk = span - gap
                path = QtGui.QPainterPath()
                ro = QtCore.QRectF(cx - r_out, cy - r_out, r_out * 2, r_out * 2)
                ri = QtCore.QRectF(cx - r_in, cy - r_in, r_in * 2, r_in * 2)
                sr = math.radians(start_clk - 90.0)
                er = math.radians(start_clk + sweep_clk - 90.0)
                path.moveTo(cx + r_in * math.cos(sr), cy + r_in * math.sin(sr))
                path.lineTo(cx + r_out * math.cos(sr), cy + r_out * math.sin(sr))
                path.arcTo(ro, 90.0 - start_clk, -sweep_clk)
                path.lineTo(cx + r_in * math.cos(er), cy + r_in * math.sin(er))
                path.arcTo(ri, 90.0 - (start_clk + sweep_clk), sweep_clk)
                path.closeSubpath()

                is_h = (i == self._hovered)
                p.setPen(QtGui.QPen(accent if is_h else border, 1.4 if is_h else 1.0))
                p.setBrush(accent if is_h else surf)
                p.drawPath(path)

                mid_rad = math.radians(start_clk + sweep_clk / 2.0 - 90.0)
                mid_r = (r_out + r_in) / 2.0
                tx = cx + mid_r * math.cos(mid_rad)
                ty = cy + mid_r * math.sin(mid_rad)

                lbl = str(sl.get("label", ""))
                if len(lbl) > 11:
                    lbl = lbl[:10] + "…"
                p.setPen(QtGui.QColor(self.palette.get("onAccent", "#FFFFFF")) if is_h else text_c)
                p.setFont(QtGui.QFont("Segoe UI", 8 if n <= 7 else 7, QtGui.QFont.Bold))
                p.drawText(QtCore.QRectF(tx - 34, ty - 11, 68, 22), Qt.AlignCenter, lbl)
        else:
            p.setPen(QtGui.QPen(border, 1.2))
            p.setBrush(surf)
            p.drawEllipse(QtCore.QPointF(cx, cy), r_out, r_out)

        # Center hub
        p.setPen(QtGui.QPen(border, 1.2))
        p.setBrush(hub_bg)
        p.drawEllipse(QtCore.QPointF(cx, cy), r_in - 2.0, r_in - 2.0)

        p.setPen(text_c)
        p.setFont(QtGui.QFont("Segoe UI", 9, QtGui.QFont.Bold))
        p.drawText(QtCore.QRectF(cx - r_in + 4, cy - 16, (r_in - 4) * 2, 18), Qt.AlignCenter, self._title)
        p.setPen(muted_c)
        p.setFont(QtGui.QFont("Segoe UI", 8))
        p.drawText(QtCore.QRectF(cx - r_in + 4, cy + 2, (r_in - 4) * 2, 16), Qt.AlignCenter, "{0} / 12".format(n))
        p.end()


class _ThemeDonutPreviewCard(QtWidgets.QWidget):
    """Live animated gradient backdrop + interactive Donut preview matching Filee's ThemePage."""
    def __init__(self, palette=None, opacity_pct=95, parent=None):
        super(_ThemeDonutPreviewCard, self).__init__(parent)
        self.palette = palette or {}
        self.opacity_pct = int(opacity_pct)
        self._slices = ["PNG", "PDF", "WEBP", "GIF", "JPG 98%", "TIFF"]
        self._hover_idx = -1
        self._phase = 0.0
        self._pulse_ticks = 0
        self._anim_enabled = True
        self._reduce_anim = False
        self.setMouseTracking(True)
        self.setCursor(QtCore.Qt.PointingHandCursor)
        self.setMinimumSize(220, 210)
        self.setFixedHeight(214)

        self._timer = QtCore.QTimer(self)
        self._timer.setInterval(33)  # smooth 30fps, zero CPU when hidden
        self._timer.timeout.connect(self._tick)

    def set_animations_enabled(self, enabled, reduce_anim=False):
        self._anim_enabled = bool(enabled)
        self._reduce_anim = bool(reduce_anim)
        self._sync_timer()
        self.update()

    def trigger_pulse(self):
        self._pulse_ticks = 26
        self._sync_timer()
        self.update()

    def _sync_timer(self):
        should_run = self.isVisible() and (not self._reduce_anim) and (self._anim_enabled or self._pulse_ticks > 0)
        if should_run:
            if not self._timer.isActive():
                self._timer.start()
        else:
            if self._timer.isActive():
                self._timer.stop()

    def showEvent(self, event):
        super(_ThemeDonutPreviewCard, self).showEvent(event)
        self._sync_timer()

    def hideEvent(self, event):
        if self._timer.isActive():
            self._timer.stop()
        super(_ThemeDonutPreviewCard, self).hideEvent(event)

    def _tick(self):
        self._phase = (self._phase + 0.032) % (len(self._slices) * 2.0)
        if self._pulse_ticks > 0:
            self._pulse_ticks -= 1
            if self._pulse_ticks == 0 and not self._anim_enabled:
                self._sync_timer()
        self.update()

    def update_state(self, pal, opacity_pct=95):
        self.palette = pal or {}
        self.opacity_pct = max(40, min(100, int(opacity_pct)))
        self.update()

    def _slice_at_pos(self, pos):
        cx, cy = self.width() / 2.0, self.height() / 2.0
        dx, dy = pos.x() - cx, pos.y() - cy
        dist = math.hypot(dx, dy)
        r_out = min(self.width(), self.height()) / 2.0 - 16.0
        r_in = r_out * 0.42
        if dist < r_in or dist > r_out + 6:
            return -1
        ang = (math.degrees(math.atan2(dy, dx)) + 90.0) % 360.0
        return int(ang // (360.0 / len(self._slices))) % len(self._slices)

    def mouseMoveEvent(self, event):
        idx = self._slice_at_pos(event.pos())
        if idx != self._hover_idx:
            self._hover_idx = idx
            self.update()
        super(_ThemeDonutPreviewCard, self).mouseMoveEvent(event)

    def leaveEvent(self, event):
        if self._hover_idx != -1:
            self._hover_idx = -1
            self.update()
        super(_ThemeDonutPreviewCard, self).leaveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == QtCore.Qt.LeftButton:
            self.trigger_pulse()
        super(_ThemeDonutPreviewCard, self).mouseReleaseEvent(event)

    def paintEvent(self, event):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing, True)
        p.setRenderHint(QtGui.QPainter.TextAntialiasing, True)

        accent = QtGui.QColor(self.palette.get("accent", "#7F77DD"))
        accent_s = QtGui.QColor(self.palette.get("accentStrong", "#6A60D4"))
        surf = QtGui.QColor(self.palette.get("surface", "#262624"))
        border = QtGui.QColor(self.palette.get("border", "#454542"))
        text_c = QtGui.QColor(self.palette.get("text", "#F1EFE8"))
        on_acc = QtGui.QColor(self.palette.get("onAccent", "#FFFFFF"))

        # Soft animated gradient rounded backdrop
        bg_rect = QtCore.QRectF(0, 0, self.width(), self.height())
        shift = math.sin(self._phase * 0.65) * 18.0 if (self._anim_enabled and not self._reduce_anim) else 0.0
        grad = QtGui.QLinearGradient(shift, 0, self.width() - shift, self.height())
        c1 = QtGui.QColor(accent)
        c1.setAlpha(185)
        c2 = QtGui.QColor(accent_s)
        c2.setAlpha(235)
        grad.setColorAt(0.0, c1.lighter(128))
        grad.setColorAt(0.55, c1)
        grad.setColorAt(1.0, c2.darker(125))
        p.setPen(QtCore.Qt.NoPen)
        p.setBrush(grad)
        p.drawRoundedRect(bg_rect, 16, 16)

        cx, cy = self.width() / 2.0, self.height() / 2.0
        r_out = min(self.width(), self.height()) / 2.0 - 18.0
        r_in = r_out * 0.42
        slices = self._slices
        n = len(slices)
        span = 360.0 / n
        gap = 3.0
        alpha_val = int(round(255 * self.opacity_pct / 100.0))
        slice_fill = QtGui.QColor(surf)
        slice_fill.setAlpha(alpha_val)

        # Determine active highlighted slice (mouse hover overrides gentle auto-spotlight)
        if self._hover_idx >= 0:
            active_idx = self._hover_idx
            active_strength = 1.0
        elif self._anim_enabled and not self._reduce_anim:
            active_idx = int(self._phase * 0.5) % n
            frac = (self._phase * 0.5) - int(self._phase * 0.5)
            active_strength = math.sin(frac * math.pi)
        else:
            active_idx = -1
            active_strength = 0.0

        for i, lbl in enumerate(slices):
            is_hi = (i == active_idx and active_strength > 0.05)
            pop = 4.5 * active_strength if is_hi else 0.0
            start_clk = i * span + gap / 2.0
            sweep_clk = span - gap
            mid_rad = math.radians(start_clk + sweep_clk / 2.0 - 90.0)
            ox = cx + pop * math.cos(mid_rad)
            oy = cy + pop * math.sin(mid_rad)

            path = QtGui.QPainterPath()
            ro = QtCore.QRectF(ox - r_out, oy - r_out, r_out * 2, r_out * 2)
            ri = QtCore.QRectF(ox - r_in, oy - r_in, r_in * 2, r_in * 2)
            sr = math.radians(start_clk - 90.0)
            er = math.radians(start_clk + sweep_clk - 90.0)
            path.moveTo(ox + r_in * math.cos(sr), oy + r_in * math.sin(sr))
            path.lineTo(ox + r_out * math.cos(sr), oy + r_out * math.sin(sr))
            path.arcTo(ro, 90.0 - start_clk, -sweep_clk)
            path.lineTo(ox + r_in * math.cos(er), oy + r_in * math.sin(er))
            path.arcTo(ri, 90.0 - (start_clk + sweep_clk), sweep_clk)
            path.closeSubpath()

            if is_hi:
                hi_fill = QtGui.QColor(
                    int(surf.red() + (accent.red() - surf.red()) * 0.72 * active_strength),
                    int(surf.green() + (accent.green() - surf.green()) * 0.72 * active_strength),
                    int(surf.blue() + (accent.blue() - surf.blue()) * 0.72 * active_strength),
                    min(255, alpha_val + 25),
                )
                p.setPen(QtGui.QPen(accent.lighter(120), 1.4))
                p.setBrush(hi_fill)
            else:
                p.setPen(QtGui.QPen(border, 1.0))
                p.setBrush(slice_fill)
            p.drawPath(path)

            mid_r = (r_out + r_in) / 2.0
            tx = ox + mid_r * math.cos(mid_rad)
            ty = oy + mid_r * math.sin(mid_rad)
            p.setPen(on_acc if (is_hi and active_strength > 0.45) else text_c)
            p.setFont(QtGui.QFont("Segoe UI", 8, QtGui.QFont.Bold))
            p.drawText(QtCore.QRectF(tx - 28, ty - 10, 56, 20), Qt.AlignCenter, lbl)

        # Center hub + animated progress ring arc
        p.setPen(QtGui.QPen(border, 1.2))
        p.setBrush(slice_fill)
        p.drawEllipse(QtCore.QPointF(cx, cy), r_in - 2.5, r_in - 2.5)

        if self._pulse_ticks > 0:
            prog = 1.0 - (self._pulse_ticks / 26.0)
            ring_pen = QtGui.QPen(QtGui.QColor("#2ECC71") if prog > 0.75 else accent.lighter(125), 2.6)
            ring_pen.setCapStyle(Qt.RoundCap)
            p.setPen(ring_pen)
            p.setBrush(Qt.NoBrush)
            hr = r_in - 4.5
            p.drawArc(QtCore.QRectF(cx - hr, cy - hr, hr * 2, hr * 2), 90 * 16, int(-360 * prog * 16))
        elif self._anim_enabled and not self._reduce_anim:
            ring_pen = QtGui.QPen(accent.lighter(120), 2.0)
            ring_pen.setCapStyle(Qt.RoundCap)
            p.setPen(ring_pen)
            p.setBrush(Qt.NoBrush)
            hr = r_in - 4.5
            start_a = int((90.0 - self._phase * 58.0) * 16)
            p.drawArc(QtCore.QRectF(cx - hr, cy - hr, hr * 2, hr * 2), start_a, -95 * 16)

        hub_txt = "✓ OK" if (self._pulse_ticks > 0 and self._pulse_ticks < 9) else (
            slices[self._hover_idx] if self._hover_idx >= 0 else "JPG × 3"
        )
        p.setPen(QtGui.QColor("#2ECC71") if hub_txt == "✓ OK" else text_c)
        p.setFont(QtGui.QFont("Segoe UI", 8.5, QtGui.QFont.Bold))
        p.drawText(QtCore.QRectF(cx - r_in, cy - 10, r_in * 2, 20), Qt.AlignCenter, hub_txt)
        p.end()


class _ProgressRingPreviewCard(QtWidgets.QWidget):
    """Clickable animated visual selector card for Arc vs Ticks progress ring (ThemePage)."""
    clicked = pyqtSignal(str)

    def __init__(self, style_key, label, palette=None, selected=False, parent=None):
        super(_ProgressRingPreviewCard, self).__init__(parent)
        self.style_key = style_key
        self.label = label
        self.palette = palette or {}
        self.selected = bool(selected)
        self._pct = 72
        self._anim_t = 0.0
        self._reduce_anim = False
        self.setCursor(QtCore.Qt.PointingHandCursor)
        self.setMinimumSize(145, 138)
        self.setFixedHeight(140)
        self._timer = QtCore.QTimer(self)
        self._timer.setInterval(45)
        self._timer.timeout.connect(self._tick)

    def set_reduce_anim(self, reduce_anim):
        self._reduce_anim = bool(reduce_anim)
        if self._reduce_anim:
            self._timer.stop()
            self._pct = 72
            self.update()
        elif self.isVisible():
            self._timer.start()

    def showEvent(self, event):
        super(_ProgressRingPreviewCard, self).showEvent(event)
        if not self._reduce_anim and not self._timer.isActive():
            self._timer.start()

    def hideEvent(self, event):
        if self._timer.isActive():
            self._timer.stop()
        super(_ProgressRingPreviewCard, self).hideEvent(event)

    def _tick(self):
        self._anim_t = (self._anim_t + 0.04) % (2.0 * math.pi)
        self._pct = int(round(58 + 30 * (0.5 + 0.5 * math.sin(self._anim_t))))
        self.update()

    def update_state(self, pal, selected):
        self.palette = pal or {}
        self.selected = bool(selected)
        self.update()

    def mouseReleaseEvent(self, event):
        if event.button() == QtCore.Qt.LeftButton and self.rect().contains(event.pos()):
            self.clicked.emit(self.style_key)
        super(_ProgressRingPreviewCard, self).mouseReleaseEvent(event)

    def paintEvent(self, event):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing, True)
        p.setRenderHint(QtGui.QPainter.TextAntialiasing, True)

        accent = QtGui.QColor(self.palette.get("accent", "#7F77DD"))
        acc_soft = QtGui.QColor(self.palette.get("accentSoft", "#2D2A42"))
        surf_alt = QtGui.QColor(self.palette.get("surfaceAlt", "#31312E"))
        border = QtGui.QColor(self.palette.get("border", "#454542"))
        text_c = QtGui.QColor(self.palette.get("text", "#F1EFE8"))

        rect = QtCore.QRectF(1.5, 1.5, self.width() - 3.0, self.height() - 3.0)
        p.setPen(QtGui.QPen(accent if self.selected else border, 1.8 if self.selected else 1.0))
        p.setBrush(acc_soft if self.selected else surf_alt)
        p.drawRoundedRect(rect, 14, 14)

        cx, cy = self.width() / 2.0, 56.0
        r = 34.0
        p.setPen(QtCore.Qt.NoPen)
        p.setBrush(QtGui.QColor(self.palette.get("page", "#1B1B19")))
        p.drawEllipse(QtCore.QPointF(cx, cy), r + 4, r + 4)

        pct = self._pct
        if self.style_key == "ticks":
            total = 36
            lit = int(round(total * (pct / 100.0)))
            for ti in range(total):
                ang = math.radians(ti * (360.0 / total) - 90.0)
                p.setPen(QtGui.QPen(accent if ti < lit else border, 1.6, Qt.SolidLine, Qt.RoundCap))
                p.drawLine(
                    QtCore.QPointF(cx + (r - 6) * math.cos(ang), cy + (r - 6) * math.sin(ang)),
                    QtCore.QPointF(cx + r * math.cos(ang), cy + r * math.sin(ang)),
                )
        else:
            p.setPen(QtGui.QPen(border, 4.5))
            p.setBrush(QtCore.Qt.NoBrush)
            p.drawEllipse(QtCore.QPointF(cx, cy), r - 2, r - 2)
            pen_a = QtGui.QPen(accent, 4.5)
            pen_a.setCapStyle(Qt.RoundCap)
            p.setPen(pen_a)
            ar = QtCore.QRectF(cx - (r - 2), cy - (r - 2), (r - 2) * 2, (r - 2) * 2)
            p.drawArc(ar, 90 * 16, int(-3.6 * pct * 16))

        p.setPen(text_c)
        p.setFont(QtGui.QFont("Segoe UI", 10, QtGui.QFont.Bold))
        p.drawText(QtCore.QRectF(cx - 28, cy - 11, 56, 22), Qt.AlignCenter, "{0}%".format(pct))

        p.setPen(accent if self.selected else text_c)
        p.setFont(QtGui.QFont("Segoe UI", 9.5, QtGui.QFont.Bold))
        p.drawText(QtCore.QRectF(0, self.height() - 32, self.width(), 22), Qt.AlignCenter, self.label)
        p.end()


class _DropZoneWidget(QtWidgets.QFrame):
    files_dropped = pyqtSignal(list)
    clicked = pyqtSignal()

    def __init__(self, palette, lang="id", parent=None):
        super(_DropZoneWidget, self).__init__(parent)
        self.palette = palette
        self.setObjectName("DropZone")
        self.setAcceptDrops(True)
        self.setMinimumHeight(215)
        self.setCursor(Qt.PointingHandCursor)

        lay = QtWidgets.QVBoxLayout(self)
        lay.setAlignment(Qt.AlignCenter)
        lay.setSpacing(10)

        self.badge = QtWidgets.QLabel()
        self.badge.setFixedSize(62, 62)
        self.badge.setAlignment(Qt.AlignCenter)
        lay.addWidget(self.badge, 0, Qt.AlignCenter)

        t = QtWidgets.QLabel(tr("home_drop_title", lang))
        t.setAlignment(Qt.AlignCenter)
        t.setFont(QFont("Segoe UI", 12, QFont.Bold))
        s = QtWidgets.QLabel(tr("home_drop_sub", lang))
        s.setObjectName("MutedText")
        s.setWordWrap(True)
        s.setMaximumWidth(460)
        s.setAlignment(Qt.AlignCenter)
        lay.addWidget(t)
        lay.addWidget(s)
        self.update_palette(palette)

    def update_palette(self, pal):
        self.palette = pal
        self.badge.setStyleSheet(
            "background-color: {accentSoft}; border-radius: 31px;".format(**pal)
        )
        self.badge.setPixmap(get_svg_pixmap("upload", pal.get("accentStrong", pal["accent"]), 28))

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit()
        super(_DropZoneWidget, self).mousePressEvent(event)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        paths = [
            u.toLocalFile()
            for u in event.mimeData().urls()
            if u.isLocalFile() and os.path.exists(u.toLocalFile())
        ]
        if paths:
            self.files_dropped.emit(paths)
        event.acceptProposedAction()


class MainDashboardWindow(QtWidgets.QMainWindow):
    files_submitted = pyqtSignal(list)
    settings_saved = pyqtSignal(dict)
    browse_requested = pyqtSignal()
    history_cleared = pyqtSignal()

    def __init__(self, cfg, history, palette, parent=None):
        super(MainDashboardWindow, self).__init__(parent)
        self.cfg = dict(cfg)
        self.history = list(history)
        self.palette = palette
        self._lang = str(self.cfg.get("language", "id") or "id")
        self._nav_collapsed = False
        self._search_query = ""
        self._engine_cards = []
        self._theme_cards = {}
        self._mode_cards = {}
        self._accent_swatches = {}
        self._pastel_btns = {}
        self._ring_cards = {}
        self._toggle_switches = []
        self._lib_btns = []
        self._custom_accent = str(self.cfg.get("custom_accent", "") or "")
        self._progress_ring_style = str(self.cfg.get("progress_ring_style", "arc") or "arc")
        self._ui_scale = int(self.cfg.get("ui_scale", 100))
        self._nav_anim_group = None
        self._page_fade_anim = None

        self.setWindowTitle("Filee Classic")
        icon_p = get_resource_path(os.path.join("assets", "filee.ico"))
        if os.path.exists(icon_p):
            self.setWindowIcon(QIcon(icon_p))
        self.resize(1040, 720)
        self.setMinimumSize(800, 560)

        central = QtWidgets.QWidget()
        root_lay = QtWidgets.QHBoxLayout(central)
        root_lay.setContentsMargins(0, 0, 0, 0)
        root_lay.setSpacing(0)

        # --- LEFT COLLAPSIBLE FLUENT NAVIGATION RAIL (MainWindow.axaml) ---
        self.sidebar = QtWidgets.QFrame()
        self.sidebar.setObjectName("Sidebar")
        self.sidebar.setMinimumWidth(230)
        self.sidebar.setMaximumWidth(230)
        self._sidebar_lay = QtWidgets.QVBoxLayout(self.sidebar)
        slay = self._sidebar_lay
        slay.setContentsMargins(14, 18, 14, 14)
        slay.setSpacing(4)

        brand_row = QtWidgets.QHBoxLayout()
        brand_row.setSpacing(10)
        logo_lbl = QtWidgets.QLabel()
        png_p = get_resource_path(os.path.join("assets", "filee.png"))
        if os.path.exists(png_p):
            logo_lbl.setPixmap(QPixmap(png_p).scaled(32, 32, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        brand_row.addWidget(logo_lbl)

        self.title_box = QtWidgets.QWidget()
        title_col = QtWidgets.QVBoxLayout(self.title_box)
        title_col.setContentsMargins(0, 0, 0, 0)
        title_col.setSpacing(0)
        lbl_app = QtWidgets.QLabel("Filee Classic")
        lbl_app.setFont(QFont("Segoe UI", 13, QFont.Bold))
        lbl_ver = QtWidgets.QLabel(tr("tagline", self._lang))
        lbl_ver.setObjectName("MutedText")
        title_col.addWidget(lbl_app)
        title_col.addWidget(lbl_ver)
        brand_row.addWidget(self.title_box)
        brand_row.addStretch()
        slay.addLayout(brand_row)
        slay.addSpacing(14)

        self._nav_btns = []
        self._nav_items = [
            (tr("nav_home", self._lang), 0, "home"),
            (tr("nav_general", self._lang), 1, "settings"),
            (tr("nav_triggers", self._lang), 2, "keyboard"),
            (tr("nav_toolbar", self._lang), 3, "donut"),
            (tr("nav_watch", self._lang), 4, "folder"),
            (tr("nav_theme", self._lang), 5, "palette"),
            (tr("nav_engines", self._lang), 6, "cpu"),
            (tr("nav_about", self._lang), 7, "info"),
        ]
        for label, idx, icon_name in self._nav_items:
            b = QtWidgets.QPushButton("  " + label)
            b.setObjectName("NavBtn")
            b.setToolTip(label)
            b.setAutoDefault(False)
            b.setDefault(False)
            b.setFocusPolicy(Qt.NoFocus)
            b.setIconSize(QtCore.QSize(17, 17))
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _chk=False, i=idx: self._switch_page(i))
            slay.addWidget(b)
            self._nav_btns.append(b)

        slay.addStretch()

        self.btn_nav_toggle = QtWidgets.QPushButton("")
        self.btn_nav_toggle.setObjectName("NavBtn")
        self.btn_nav_toggle.setToolTip(tr("collapse_tip", self._lang))
        self.btn_nav_toggle.setFixedSize(36, 36)
        self.btn_nav_toggle.setAutoDefault(False)
        self.btn_nav_toggle.setFocusPolicy(Qt.NoFocus)
        self.btn_nav_toggle.setIconSize(QtCore.QSize(18, 18))
        self.btn_nav_toggle.setCursor(Qt.PointingHandCursor)
        self.btn_nav_toggle.clicked.connect(self._toggle_nav)
        slay.addWidget(self.btn_nav_toggle, 0, Qt.AlignLeft)

        root_lay.addWidget(self.sidebar)

        # --- RIGHT CONTENT AREA ---
        right_wrap = QtWidgets.QWidget()
        rlay = QtWidgets.QVBoxLayout(right_wrap)
        rlay.setContentsMargins(28, 22, 28, 22)
        rlay.setSpacing(12)

        # Explicit non-blocking warning banner when portable.flag is present but folder is read-only
        storage_st = get_storage_status()
        if storage_st.get("warning"):
            warn_banner = QtWidgets.QFrame()
            warn_banner.setObjectName("StorageWarnBanner")
            warn_banner.setStyleSheet(
                "QFrame#StorageWarnBanner { background-color: rgba(231, 76, 60, 0.16); "
                "border: 1px solid #E74C3C; border-radius: 10px; }"
            )
            wbl = QtWidgets.QHBoxLayout(warn_banner)
            wbl.setContentsMargins(14, 10, 14, 10)
            wbl.setSpacing(10)
            w_title = QtWidgets.QLabel(
                "<b>{0}:</b> {1}".format(self._t("storage_warn_title"), storage_st["warning"])
            )
            w_title.setWordWrap(True)
            wbl.addWidget(w_title, 1)
            rlay.addWidget(warn_banner)

        self.stack = QtWidgets.QStackedWidget()
        rlay.addWidget(self.stack, 1)
        root_lay.addWidget(right_wrap, 1)
        self.setCentralWidget(central)

        # Hidden backward-compatible table kept synced for tests/audits
        self.tbl_eng = QtWidgets.QTableWidget(0, 3)
        self.tbl_eng.setVisible(False)

        self._build_home_tab()       # 0
        self._build_general_page()   # 1
        self._build_triggers_page()  # 2
        self._build_toolbar_page()   # 3
        self._build_watch_tab()      # 4
        self._build_theme_page()     # 5
        self._build_engines_tab()    # 6
        self._build_about_page()     # 7

        # Subtle floating micro-notification pill when settings are saved/changed
        self._saved_pill = QtWidgets.QFrame(self)
        self._saved_pill.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        sp_lay = QtWidgets.QHBoxLayout(self._saved_pill)
        sp_lay.setContentsMargins(12, 7, 14, 7)
        sp_lay.setSpacing(7)
        self._saved_pill_ic = QtWidgets.QLabel()
        self._saved_pill_ic.setFixedSize(16, 16)
        self._saved_pill_lbl = QtWidgets.QLabel(self._t("saved_pill"))
        self._saved_pill_lbl.setFont(QFont("Segoe UI", 8.8, QFont.Bold))
        sp_lay.addWidget(self._saved_pill_ic)
        sp_lay.addWidget(self._saved_pill_lbl)
        self._saved_pill.hide()
        self._saved_pill_timer = QtCore.QTimer(self)
        self._saved_pill_timer.setSingleShot(True)
        self._saved_pill_timer.timeout.connect(self._saved_pill.hide)

        # Debounce timers for theme sliders so dragging never flickers or stutters
        self._softness_timer = QtCore.QTimer(self)
        self._softness_timer.setSingleShot(True)
        self._softness_timer.setInterval(120)
        self._softness_timer.timeout.connect(lambda: self._save_settings(silent=True))

        self._opacity_timer = QtCore.QTimer(self)
        self._opacity_timer.setSingleShot(True)
        self._opacity_timer.setInterval(120)
        self._opacity_timer.timeout.connect(lambda: self._save_settings(silent=True))

        self._hold_timer = QtCore.QTimer(self)
        self._hold_timer.setSingleShot(True)
        self._hold_timer.setInterval(120)
        self._hold_timer.timeout.connect(lambda: self._save_settings(silent=True))

        self._engines_loaded = False
        self._initializing = True
        self._update_shortcut_pill()
        self._switch_page(0)
        self.apply_palette(palette)
        self.refresh_engines()
        self._engines_loaded = True
        if bool(self.cfg.get("nav_collapsed", False)):
            self._apply_nav_collapsed_state(True, animate=False)
        self._initializing = False

    def _style_saved_pill(self):
        if not hasattr(self, "_saved_pill"):
            return
        pal = self.palette
        surf = pal.get("surface", "#262624")
        bd = pal.get("accent", "#7F77DD")
        fg = pal.get("text", "#F1EFE8")
        ok_col = pal.get("success", "#2ECC71")
        self._saved_pill.setStyleSheet(
            "QFrame {{ background-color: {surf}; border: 1.2px solid {bd}; border-radius: 16px; }}".format(
                surf=surf, bd=bd
            )
        )
        self._saved_pill_ic.setPixmap(get_svg_pixmap("check", ok_col, 14))
        self._saved_pill_ic.setStyleSheet("background: transparent; border: none;")
        self._saved_pill_lbl.setStyleSheet("background: transparent; border: none; color: {0};".format(fg))

    def _position_saved_pill(self):
        if not hasattr(self, "_saved_pill") or not self._saved_pill.isVisible():
            return
        self._saved_pill.adjustSize()
        x = self.width() - self._saved_pill.width() - 24
        y = self.height() - self._saved_pill.height() - 18
        self._saved_pill.move(max(12, x), max(12, y))
        self._saved_pill.raise_()

    def _show_saved_pill(self, text=None):
        if getattr(self, "_initializing", False) or not self.isVisible():
            return
        if not hasattr(self, "_saved_pill"):
            return
        self._saved_pill_lbl.setText(text or self._t("saved_pill"))
        self._style_saved_pill()
        self._saved_pill.show()
        self._position_saved_pill()
        self._saved_pill_timer.start(1500)

    def resizeEvent(self, event):
        super(MainDashboardWindow, self).resizeEvent(event)
        self._position_saved_pill()

    def _apply_nav_collapsed_state(self, collapsed, animate=True):
        self._nav_collapsed = bool(collapsed)
        target_w = 64 if self._nav_collapsed else 230
        if self._nav_collapsed:
            self._sidebar_lay.setContentsMargins(8, 18, 8, 14)
        else:
            self._sidebar_lay.setContentsMargins(14, 18, 14, 14)
        self.title_box.setVisible(not self._nav_collapsed)
        for btn, (label, _idx, _ic) in zip(self._nav_btns, self._nav_items):
            btn.setText("" if self._nav_collapsed else ("  " + label))
            btn.setProperty("collapsed", "true" if self._nav_collapsed else "false")
            btn.style().unpolish(btn)
            btn.style().polish(btn)
        self.btn_nav_toggle.setProperty("collapsed", "true")
        self.btn_nav_toggle.style().unpolish(self.btn_nav_toggle)
        self.btn_nav_toggle.style().polish(self.btn_nav_toggle)

        if self._nav_anim_group is not None:
            try:
                self._nav_anim_group.stop()
            except Exception:
                pass
            self._nav_anim_group = None

        if not animate or self.cfg.get("reduce_animations", False):
            self.sidebar.setMinimumWidth(target_w)
            self.sidebar.setMaximumWidth(target_w)
            return

        cur_w = self.sidebar.width()
        grp = QtCore.QParallelAnimationGroup(self)
        for prop in (b"minimumWidth", b"maximumWidth"):
            anim = QtCore.QPropertyAnimation(self.sidebar, prop, grp)
            anim.setDuration(200)
            anim.setStartValue(cur_w)
            anim.setEndValue(target_w)
            anim.setEasingCurve(QtCore.QEasingCurve.OutCubic)
            grp.addAnimation(anim)
        self._nav_anim_group = grp
        grp.start()

    def _toggle_nav(self):
        self._apply_nav_collapsed_state(not self._nav_collapsed, animate=True)
        self.cfg["nav_collapsed"] = self._nav_collapsed
        self._save_settings(silent=True)

    def _switch_page(self, idx):
        self.stack.setCurrentIndex(idx)
        for i, btn in enumerate(self._nav_btns):
            active = (i == idx)
            btn.setProperty("active", "true" if active else "false")
            col = self.palette.get("accent", "#7F77DD") if active else self.palette.get("text", "#F1EFE8")
            if i < len(self._nav_items):
                btn.setIcon(get_svg_icon(self._nav_items[i][2], col, 17))
            btn.style().unpolish(btn)
            btn.style().polish(btn)
        if idx == 3 and getattr(self, "_toolbar_dirty", False):
            self._toolbar_dirty = False
            if hasattr(self, "_refresh_toolbar_page"):
                self._refresh_toolbar_page()
        if idx == 6 and not getattr(self, "_engines_loaded", False):
            self.refresh_engines()
            self._engines_loaded = True
        self._position_saved_pill()

    def _update_shortcut_pill(self):
        pass

    def _t(self, key):
        return tr(key, self._lang)

    def apply_palette(self, pal):
        self.palette = pal
        qss = build_app_stylesheet(
            pal,
            radius=int(self.cfg.get("corner_radius", 14)),
            scale_pct=int(self.cfg.get("ui_scale", 100)),
        )
        self.setUpdatesEnabled(False)
        try:
            app = QtWidgets.QApplication.instance()
            if app is not None:
                app.setStyleSheet(qss)
            else:
                self.setStyleSheet(qss)
            cur = self.stack.currentIndex()
            for i, btn in enumerate(self._nav_btns):
                col = pal.get("accent", "#7F77DD") if i == cur else pal.get("text", "#F1EFE8")
                btn.setIcon(get_svg_icon(self._nav_items[i][2], col, 17))
            self.btn_nav_toggle.setIcon(get_svg_icon("sidebar", pal.get("textSecondary", "#AEACA4"), 18))
            self.drop_zone.update_palette(pal)
            self.ed_hotkey.update_palette(pal)
            if hasattr(self, "ed_drag_hotkey"):
                self.ed_drag_hotkey.update_palette(pal)
            if hasattr(self, "_pt_icon_lbl"):
                self._pt_icon_lbl.setPixmap(get_svg_pixmap("keyboard", pal.get("accent", "#7F77DD"), 20))
            if hasattr(self, "_drag_icon_lbl"):
                self._drag_icon_lbl.setPixmap(get_svg_pixmap("mouse", pal.get("accent", "#7F77DD"), 20))
            if hasattr(self, "btn_qr"):
                self.btn_qr.setIcon(get_svg_icon("qr", pal.get("accent", "#7F77DD"), 16))
            self.btn_preset.setIcon(get_svg_icon("tune", pal.get("accent", "#7F77DD"), 16))
            self.btn_recheck_eng.setIcon(get_svg_icon("refresh", pal.get("text", "#F1EFE8"), 14))
            if hasattr(self, "_lbl_about_ver"):
                self._lbl_about_ver.setStyleSheet(
                    "background-color: {accentSoft}; color: {accent}; border-radius: 8px; "
                    "padding: 2px 9px; font-weight: bold; font-size: 8.5pt;".format(**pal)
                )
            for sw in self._toggle_switches:
                sw.update_palette(pal)
            for btn, ic_name in self._lib_btns:
                btn.setIcon(get_svg_icon(ic_name, pal.get("text", "#F1EFE8"), 15))
            self._style_saved_pill()
            self._refresh_theme_cards()
            self._refresh_trigger_pills()
            if cur == 3 and hasattr(self, "_refresh_toolbar_page"):
                self._toolbar_dirty = False
                self._refresh_toolbar_page()
            else:
                self._toolbar_dirty = True
            if cur == 0:
                self.refresh_history()
        finally:
            self.setUpdatesEnabled(True)
            self.update()

    def _make_page_header(self, title_str, subtitle_str=""):
        box = QtWidgets.QVBoxLayout()
        box.setSpacing(3)
        t = QtWidgets.QLabel(title_str)
        t.setObjectName("PageTitle")
        box.addWidget(t)
        if subtitle_str:
            s = QtWidgets.QLabel(subtitle_str)
            s.setObjectName("MutedText")
            s.setWordWrap(True)
            box.addWidget(s)
        return box

    def _make_setting_card(self, title, subtitle, right_widget):
        card = QtWidgets.QFrame()
        card.setObjectName("Card")
        row = QtWidgets.QHBoxLayout(card)
        row.setContentsMargins(18, 14, 18, 14)
        row.setSpacing(14)
        col = QtWidgets.QVBoxLayout()
        col.setSpacing(3)
        t_lbl = QtWidgets.QLabel(title)
        t_lbl.setFont(QFont("Segoe UI", 10, QFont.Bold))
        s_lbl = QtWidgets.QLabel(subtitle)
        s_lbl.setObjectName("MutedText")
        s_lbl.setWordWrap(True)
        col.addWidget(t_lbl)
        col.addWidget(s_lbl)
        row.addLayout(col, 1)
        if right_widget is not None:
            row.addWidget(right_widget, 0, Qt.AlignVCenter)
        return card

    def _make_toggle_block(self, title, checked, desc="", on_toggle=None):
        box = QtWidgets.QVBoxLayout()
        box.setSpacing(6)
        t_lbl = QtWidgets.QLabel(title)
        t_lbl.setFont(QFont("Segoe UI", 9.5, QFont.DemiBold))
        t_lbl.setWordWrap(True)
        box.addWidget(t_lbl)
        sw = ToggleSwitch(checked, self.palette)
        self._toggle_switches.append(sw)
        if on_toggle is not None:
            sw.toggled.connect(on_toggle)
        box.addWidget(sw, 0, Qt.AlignLeft)
        if desc:
            d_lbl = QtWidgets.QLabel(desc)
            d_lbl.setObjectName("MutedText")
            d_lbl.setWordWrap(True)
            box.addWidget(d_lbl)
        return box, sw

    def _make_field_block(self, label_text, widget):
        box = QtWidgets.QVBoxLayout()
        box.setSpacing(5)
        lbl = QtWidgets.QLabel(label_text)
        lbl.setObjectName("MutedText")
        box.addWidget(lbl)
        box.addWidget(widget, 0, Qt.AlignLeft)
        return box

    # ------------------------------------------------------------------
    # PAGE 0: BERANDA (HomePage.axaml)
    # ------------------------------------------------------------------
    def _build_home_tab(self):
        tab = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(tab)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(14)

        lay.addLayout(self._make_page_header(self._t("nav_home")))

        self.drop_zone = _DropZoneWidget(self.palette, lang=self._lang)
        self.drop_zone.files_dropped.connect(self.files_submitted.emit)
        self.drop_zone.clicked.connect(self.browse_requested.emit)
        lay.addWidget(self.drop_zone)

        bar = QtWidgets.QHBoxLayout()
        lbl_hist = QtWidgets.QLabel(self._t("home_recent"))
        lbl_hist.setObjectName("SectionTitle")
        btn_clr = QtWidgets.QPushButton(self._t("home_clear"))
        btn_clr.setObjectName("GhostDangerBtn")
        btn_clr.setStyleSheet("border: none; background: transparent;")
        btn_clr.clicked.connect(self._clear_history)
        bar.addWidget(lbl_hist)
        bar.addStretch()
        bar.addWidget(btn_clr)
        lay.addLayout(bar)

        self.ed_hist_search = QtWidgets.QLineEdit()
        self.ed_hist_search.setPlaceholderText(self._t("home_search"))
        self.ed_hist_search.textChanged.connect(self._on_history_search)
        lay.addWidget(self.ed_hist_search)

        self.hist_scroll = _SmoothScrollArea(self)
        self.hist_scroll.setWidgetResizable(True)
        self.hist_container = QtWidgets.QWidget()
        self.hist_list_lay = QtWidgets.QVBoxLayout(self.hist_container)
        self.hist_list_lay.setContentsMargins(0, 2, 6, 4)
        self.hist_list_lay.setSpacing(8)
        self.hist_scroll.setWidget(self.hist_container)
        lay.addWidget(self.hist_scroll, 1)

        self.stack.addWidget(tab)
        self.refresh_history()

    def _on_history_search(self, txt):
        self._search_query = (txt or "").strip().lower()
        self.refresh_history()

    def add_history_entry(self, entry):
        self.history.insert(0, entry)
        self.history = self.history[:80]
        self.refresh_history()

    def refresh_history(self, history=None):
        if history is not None:
            self.history = list(history)
        while self.hist_list_lay.count():
            it = self.hist_list_lay.takeAt(0)
            w = it.widget()
            if w is not None:
                w.deleteLater()

        if hasattr(self, "lbl_hist_count"):
            self.lbl_hist_count.setText("{0} item tersimpan".format(len(self.history)))
        self.ed_hist_search.setVisible(bool(self.history))
        q = self._search_query
        items = [
            h for h in self.history
            if not q or q in (h.get("action", "") + " " + h.get("output", "")).lower()
        ]
        if not items:
            empty = QtWidgets.QLabel(
                self._t("home_empty") if not self.history else self._t("home_no_match")
            )
            empty.setObjectName("MutedText")
            empty.setAlignment(Qt.AlignLeft | Qt.AlignTop)
            empty.setContentsMargins(2, 6, 0, 12)
            self.hist_list_lay.addWidget(empty)
            self.hist_list_lay.addStretch()
            return

        for h in items[:30]:
            out_path = h.get("output", "")
            ext = os.path.splitext(out_path)[1].lstrip(".").upper()[:5] or "OK"
            card = QtWidgets.QFrame()
            card.setObjectName("Card")
            row = QtWidgets.QHBoxLayout(card)
            row.setContentsMargins(14, 10, 14, 10)
            row.setSpacing(12)

            badge = QtWidgets.QLabel(ext)
            badge.setFixedSize(42, 42)
            badge.setAlignment(Qt.AlignCenter)
            badge.setStyleSheet(
                "background-color: {accentSoft}; color: {accentStrong}; "
                "border-radius: 9px; font-weight: bold; font-size: 8.5pt;".format(**self.palette)
            )
            row.addWidget(badge)

            info = QtWidgets.QVBoxLayout()
            info.setSpacing(2)
            lbl_name = QtWidgets.QLabel(os.path.basename(out_path) or out_path)
            lbl_name.setFont(QFont("Segoe UI", 9.5, QFont.Bold))
            lbl_name.setWordWrap(True)
            lbl_sub = QtWidgets.QLabel("{0}  ·  {1}".format(h.get("action", ""), h.get("time", "")))
            lbl_sub.setObjectName("MutedText")
            lbl_sub.setWordWrap(True)
            info.addWidget(lbl_name)
            info.addWidget(lbl_sub)
            row.addLayout(info, 1)

            btn_open = QtWidgets.QPushButton(self._t("open_file"))
            btn_open.setIcon(get_svg_icon("file", self.palette.get("text", "#1F1E1D"), 13))
            btn_open.clicked.connect(lambda _c=False, p=out_path: self._open_path(p))
            btn_dir = QtWidgets.QPushButton(self._t("open_folder"))
            btn_dir.setIcon(get_svg_icon("folder", self.palette.get("text", "#1F1E1D"), 13))
            btn_dir.clicked.connect(lambda _c=False, p=out_path: self._open_folder_for(p))
            row.addWidget(btn_open)
            row.addWidget(btn_dir)
            self.hist_list_lay.addWidget(card)

        self.hist_list_lay.addStretch()

    def _open_path(self, p):
        if p and os.path.exists(p):
            os.startfile(p)
        else:
            QtWidgets.QMessageBox.information(self, "Filee Classic", self._t("msg_file_missing"))

    def _open_folder_for(self, p):
        if not p:
            return
        folder = p if os.path.isdir(p) else os.path.dirname(p)
        if folder and os.path.exists(folder):
            os.startfile(folder)

    def _clear_history(self):
        self.history = []
        self.refresh_history()
        self.history_cleared.emit()

    # ------------------------------------------------------------------
    # PAGE 1: UMUM (GeneralPage.axaml — exact Filee layout & toggles)
    # ------------------------------------------------------------------
    def _build_general_page(self):
        tab = QtWidgets.QWidget()
        vlay = QtWidgets.QVBoxLayout(tab)
        vlay.setContentsMargins(0, 0, 0, 0)
        vlay.setSpacing(12)
        vlay.addLayout(self._make_page_header(self._t("nav_general")))

        scroll = _SmoothScrollArea(self)
        scroll.setWidgetResizable(True)
        cont = QtWidgets.QWidget()
        mlay = QtWidgets.QVBoxLayout(cont)
        mlay.setContentsMargins(0, 2, 10, 12)
        mlay.setSpacing(14)

        # --- CARD 1: Startup, Tray, Close Behavior, Explorer Context Menu ---
        card_sys = QtWidgets.QFrame()
        card_sys.setObjectName("Card")
        cs_lay = QtWidgets.QVBoxLayout(card_sys)
        cs_lay.setContentsMargins(20, 18, 20, 18)
        cs_lay.setSpacing(14)

        self.cb_lang = QtWidgets.QComboBox()
        self.cb_lang.setFixedWidth(250)
        self.cb_lang.addItem("Bahasa Indonesia", "id")
        self.cb_lang.addItem("English", "en")
        li = self.cb_lang.findData(self._lang)
        if li >= 0:
            self.cb_lang.setCurrentIndex(li)
        self.cb_lang.currentIndexChanged.connect(lambda _i: self._save_settings(silent=True))
        cs_lay.addLayout(self._make_field_block(self._t("gen_lang"), self.cb_lang))

        blk_auto, self.chk_autostart = self._make_toggle_block(
            self._t("gen_autostart"),
            bool(self.cfg.get("auto_start", False)) or is_autostart_enabled(),
            on_toggle=lambda _v: self._save_settings(silent=True),
        )
        cs_lay.addLayout(blk_auto)

        blk_tray, self.chk_show_tray = self._make_toggle_block(
            self._t("gen_tray"),
            bool(self.cfg.get("show_tray_icon", True)),
            on_toggle=lambda _v: self._save_settings(silent=True),
        )
        cs_lay.addLayout(blk_tray)

        self.cb_close_action = QtWidgets.QComboBox()
        self.cb_close_action.setFixedWidth(250)
        self.cb_close_action.addItem(self._t("gen_close_tray"), "tray")
        self.cb_close_action.addItem(self._t("gen_close_exit"), "exit")
        ca_idx = self.cb_close_action.findData(self.cfg.get("close_action", "tray"))
        if ca_idx >= 0:
            self.cb_close_action.setCurrentIndex(ca_idx)
        self.cb_close_action.currentIndexChanged.connect(lambda _i: self._save_settings(silent=True))
        cs_lay.addLayout(self._make_field_block(self._t("gen_close"), self.cb_close_action))

        ctx_on = is_context_menu_installed()
        blk_ctx, self.chk_ctx_menu = self._make_toggle_block(
            self._t("gen_ctx"),
            ctx_on,
            on_toggle=self._on_ctx_switch_toggled,
        )
        cs_lay.addLayout(blk_ctx)

        self._lbl_ctx_note = QtWidgets.QLabel(
            self._t("gen_ctx_on") if ctx_on else self._t("gen_ctx_off")
        )
        self._lbl_ctx_note.setObjectName("MutedText")
        cs_lay.addWidget(self._lbl_ctx_note)

        reg_row = QtWidgets.QHBoxLayout()
        reg_row.setSpacing(8)
        self.btn_reg = QtWidgets.QPushButton()
        self._refresh_reg_btn()
        self.btn_reg.clicked.connect(self._toggle_reg)
        btn_exp = QtWidgets.QPushButton(self._t("gen_export_reg"))
        btn_exp.clicked.connect(self._export_reg)
        reg_row.addWidget(self.btn_reg)
        reg_row.addWidget(btn_exp)
        reg_row.addStretch()
        cs_lay.addLayout(reg_row)
        mlay.addWidget(card_sys)

        # --- CARD 2: Default Save Location ---
        card_out = QtWidgets.QFrame()
        card_out.setObjectName("Card")
        co_lay = QtWidgets.QVBoxLayout(card_out)
        co_lay.setContentsMargins(20, 18, 20, 18)
        co_lay.setSpacing(14)

        lbl_out = QtWidgets.QLabel(self._t("gen_save_loc"))
        lbl_out.setObjectName("SectionTitle")
        co_lay.addWidget(lbl_out)
        lbl_out_sub = QtWidgets.QLabel(self._t("gen_save_loc_sub"))
        lbl_out_sub.setObjectName("MutedText")
        lbl_out_sub.setWordWrap(True)
        co_lay.addWidget(lbl_out_sub)

        self.cb_outmode = QtWidgets.QComboBox()
        self.cb_outmode.setFixedWidth(250)
        self.cb_outmode.addItem(self._t("gen_same_dir"), "same_folder")
        self.cb_outmode.addItem(self._t("gen_custom_dir"), "custom_folder")
        om_idx = self.cb_outmode.findData(self.cfg.get("output_mode", "same_folder"))
        if om_idx >= 0:
            self.cb_outmode.setCurrentIndex(om_idx)
        self.cb_outmode.currentIndexChanged.connect(self._on_outmode_changed)
        co_lay.addWidget(self.cb_outmode, 0, Qt.AlignLeft)

        self._custom_dir_wrap = QtWidgets.QWidget()
        od_row = QtWidgets.QHBoxLayout(self._custom_dir_wrap)
        od_row.setContentsMargins(0, 0, 0, 0)
        od_row.setSpacing(8)
        self.ed_outdir = QtWidgets.QLineEdit(self.cfg.get("custom_output_dir", ""))
        self.ed_outdir.setPlaceholderText(self._t("gen_outdir_ph"))
        self.ed_outdir.editingFinished.connect(lambda: self._save_settings(silent=True))
        btn_od = QtWidgets.QPushButton(self._t("gen_browse"))
        btn_od.clicked.connect(self._browse_out_dir)
        od_row.addWidget(self.ed_outdir, 1)
        od_row.addWidget(btn_od)
        self._custom_dir_wrap.setVisible(self.cfg.get("output_mode", "same_folder") == "custom_folder")
        co_lay.addWidget(self._custom_dir_wrap)

        blk_dates, self.chk_keep_dates = self._make_toggle_block(
            self._t("gen_keep_dates"),
            bool(self.cfg.get("keep_file_dates", False)),
            self._t("gen_keep_dates_sub"),
            on_toggle=lambda _v: self._save_settings(silent=True),
        )
        co_lay.addLayout(blk_dates)

        blk_over, self.chk_over = self._make_toggle_block(
            self._t("gen_overwrite"),
            bool(self.cfg.get("overwrite_existing", False)),
            self._t("gen_overwrite_sub"),
            on_toggle=lambda _v: self._save_settings(silent=True),
        )
        co_lay.addLayout(blk_over)

        blk_open, self.chk_open = self._make_toggle_block(
            self._t("gen_open_after"),
            bool(self.cfg.get("open_folder_after", False)),
            self._t("gen_open_after_sub"),
            on_toggle=lambda _v: self._save_settings(silent=True),
        )
        co_lay.addLayout(blk_open)
        mlay.addWidget(card_out)

        # --- CARD 3: Conversion History ---
        card_hist = QtWidgets.QFrame()
        card_hist.setObjectName("Card")
        ch_lay = QtWidgets.QVBoxLayout(card_hist)
        ch_lay.setContentsMargins(20, 18, 20, 18)
        ch_lay.setSpacing(12)
        lbl_hh = QtWidgets.QLabel(self._t("gen_hist_title"))
        lbl_hh.setObjectName("SectionTitle")
        ch_lay.addWidget(lbl_hh)

        blk_nh, self.chk_no_history = self._make_toggle_block(
            self._t("gen_no_hist"),
            bool(self.cfg.get("no_history", False)),
            on_toggle=lambda _v: self._save_settings(silent=True),
        )
        ch_lay.addLayout(blk_nh)

        self.sp_history_limit = QtWidgets.QSpinBox()
        self.sp_history_limit.setFixedWidth(140)
        self.sp_history_limit.setRange(50, 500)
        self.sp_history_limit.setSingleStep(50)
        self.sp_history_limit.setValue(int(self.cfg.get("history_limit", 100)))
        self.sp_history_limit.valueChanged.connect(lambda _v: self._save_settings(silent=True))
        ch_lay.addLayout(self._make_field_block(self._t("gen_hist_limit"), self.sp_history_limit))

        hr_btns = QtWidgets.QHBoxLayout()
        hr_btns.setSpacing(12)
        btn_clr_g = QtWidgets.QPushButton(self._t("gen_clear_hist"))
        btn_clr_g.clicked.connect(self._clear_history)
        self.lbl_hist_count = QtWidgets.QLabel(self._t("gen_hist_count").format(len(self.history)))
        self.lbl_hist_count.setObjectName("MutedText")
        hr_btns.addWidget(btn_clr_g)
        hr_btns.addWidget(self.lbl_hist_count)
        hr_btns.addStretch()
        ch_lay.addLayout(hr_btns)
        mlay.addWidget(card_hist)

        # --- CARD 4: Presets & Settings (3 columns with vertical dividers, matching screenshot 4) ---
        card_lib = QtWidgets.QFrame()
        card_lib.setObjectName("Card")
        cl_lay = QtWidgets.QVBoxLayout(card_lib)
        cl_lay.setContentsMargins(20, 18, 20, 18)
        cl_lay.setSpacing(14)
        lbl_lib = QtWidgets.QLabel(self._t("gen_lib_title"))
        lbl_lib.setObjectName("SectionTitle")
        cl_lay.addWidget(lbl_lib)

        lib_cols = QtWidgets.QHBoxLayout()
        lib_cols.setSpacing(16)
        cols_spec = [
            (self._t("gen_export"), self._t("gen_export_sub"), "upload", self._export_settings_json),
            (self._t("gen_import"), self._t("gen_import_sub"), "download", self._import_settings_json),
            (self._t("gen_reset"), self._t("gen_reset_sub"), "undo", self._reset_settings_default),
        ]
        for ci, (col_title, col_desc, ic_name, handler) in enumerate(cols_spec):
            if ci > 0:
                div = QtWidgets.QFrame()
                div.setFrameShape(QtWidgets.QFrame.VLine)
                div.setFixedWidth(1)
                div.setStyleSheet("background-color: {border};".format(**self.palette))
                lib_cols.addWidget(div)
            cbox = QtWidgets.QVBoxLayout()
            cbox.setSpacing(8)
            b = QtWidgets.QPushButton("  " + col_title)
            b.setIcon(get_svg_icon(ic_name, self.palette.get("text", "#F1EFE8"), 15))
            b.setIconSize(QtCore.QSize(15, 15))
            b.clicked.connect(handler)
            self._lib_btns.append((b, ic_name))
            d = QtWidgets.QLabel(col_desc)
            d.setObjectName("MutedText")
            d.setWordWrap(True)
            cbox.addWidget(b, 0, Qt.AlignLeft)
            cbox.addWidget(d)
            cbox.addStretch()
            lib_cols.addLayout(cbox, 1)
        cl_lay.addLayout(lib_cols)
        mlay.addWidget(card_lib)

        # --- CARD 5: Settings Folder (matching screenshot 4) ---
        card_dir = QtWidgets.QFrame()
        card_dir.setObjectName("Card")
        cd_row = QtWidgets.QHBoxLayout(card_dir)
        cd_row.setContentsMargins(20, 18, 20, 18)
        cd_row.setSpacing(14)
        cd_col = QtWidgets.QVBoxLayout()
        cd_col.setSpacing(4)
        lbl_df = QtWidgets.QLabel(self._t("gen_folder_title"))
        lbl_df.setObjectName("SectionTitle")
        lbl_dp = QtWidgets.QLabel(DATA_DIR)
        lbl_dp.setFont(QFont("Segoe UI", 9.5, QFont.Bold))
        lbl_dp.setWordWrap(True)
        lbl_dd = QtWidgets.QLabel(self._t("gen_folder_sub"))
        lbl_dd.setObjectName("MutedText")
        lbl_dd.setWordWrap(True)
        cd_col.addWidget(lbl_df)
        cd_col.addWidget(lbl_dp)
        cd_col.addWidget(lbl_dd)
        cd_row.addLayout(cd_col, 1)
        btn_open_data = QtWidgets.QPushButton(self._t("gen_open"))
        btn_open_data.clicked.connect(self._open_data_folder)
        cd_row.addWidget(btn_open_data, 0, Qt.AlignVCenter)
        mlay.addWidget(card_dir)
        mlay.addStretch()

        scroll.setWidget(cont)
        vlay.addWidget(scroll, 1)
        self.stack.addWidget(tab)

    def _on_outmode_changed(self, _idx):
        is_custom = (self.cb_outmode.currentData() == "custom_folder")
        self._custom_dir_wrap.setVisible(is_custom)
        self._save_settings(silent=True)

    def _on_ctx_switch_toggled(self, checked):
        try:
            if checked and not is_context_menu_installed():
                install_context_menu()
            elif not checked and is_context_menu_installed():
                uninstall_context_menu()
            self._refresh_reg_btn()
        except Exception as e:
            QtWidgets.QMessageBox.warning(self, "Registry", str(e))

    def _browse_out_dir(self):
        d = QtWidgets.QFileDialog.getExistingDirectory(self, "Pilih Folder Output Kustom")
        if d:
            self.ed_outdir.setText(d)
            self._save_settings(silent=True)

    # ------------------------------------------------------------------
    # PAGE 2: PEMICU (Clean 3-Card Zero-Collision Shortcuts Layout)
    # ------------------------------------------------------------------
    def _build_triggers_page(self):
        tab = QtWidgets.QWidget()
        vlay = QtWidgets.QVBoxLayout(tab)
        vlay.setContentsMargins(0, 0, 0, 0)
        vlay.setSpacing(12)

        # Clean header row (no fake/duplicate "+ Add gesture" button)
        hdr_row = QtWidgets.QHBoxLayout()
        hdr_row.addLayout(self._make_page_header(
            self._t("nav_triggers"),
            self._t("trig_sub")
        ))
        hdr_row.addStretch()
        btn_retry = QtWidgets.QPushButton(self._t("trig_retry"))
        btn_retry.setAutoDefault(False)
        btn_retry.setFocusPolicy(Qt.NoFocus)
        btn_retry.setCursor(Qt.PointingHandCursor)
        btn_retry.clicked.connect(lambda: self._save_settings(silent=True))
        hdr_row.addWidget(btn_retry, 0, Qt.AlignTop)
        vlay.addLayout(hdr_row)

        # Hidden backward-compatible widgets kept synced for _save_settings & audits
        self.cb_trigger = QtWidgets.QComboBox()
        for label, key in [("Tahan Ctrl (Asli Filee)", "ctrl"), ("Custom shortcut", "custom")]:
            self.cb_trigger.addItem(label, key)
        cur_trig = str(self.cfg.get("trigger_modifier", "ctrl"))
        if cur_trig not in ("ctrl", "custom"):
            cur_trig = "custom" if self.cfg.get("custom_hotkey", "Ctrl") != "Ctrl" else "ctrl"
        idx = self.cb_trigger.findData(cur_trig)
        if idx >= 0:
            self.cb_trigger.setCurrentIndex(idx)
        self.cb_trigger.setVisible(False)

        cur_hk = str(self.cfg.get("custom_hotkey", "Ctrl"))
        if cur_trig == "ctrl":
            cur_hk = "Ctrl"
        self.ed_hotkey = ActivationShortcutField(cur_hk, self.palette, self._lang)
        self.ed_hotkey.hotkey_changed.connect(self._on_powertoys_hotkey_changed)

        self.sp_hold_ms = QtWidgets.QSpinBox()
        self.sp_hold_ms.setRange(250, 1500)
        self.sp_hold_ms.setSingleStep(50)
        init_hold = int(round(int(self.cfg.get("ctrl_hold_ms", 500)) / 50.0) * 50)
        init_hold = max(250, min(1500, init_hold))
        self.sp_hold_ms.setValue(init_hold)
        self.sp_hold_ms.setVisible(False)

        self.chk_hold = ToggleSwitch(bool(self.cfg.get("ctrl_hold_enabled", False)), self.palette)
        self.chk_hold.setVisible(False)

        scroll = _SmoothScrollArea(self)
        scroll.setWidgetResizable(True)
        cont = QtWidgets.QWidget()
        mlay = QtWidgets.QVBoxLayout(cont)
        mlay.setContentsMargins(0, 2, 10, 22)
        mlay.setSpacing(14)

        lbl_stat = QtWidgets.QLabel(self._t("trig_status"))
        lbl_stat.setObjectName("MutedText")
        mlay.addWidget(lbl_stat)

        # --- CARD 1: POWERTOYS-STYLE CUSTOM ACTIVATION SHORTCUT ---
        card_pt = QtWidgets.QFrame()
        card_pt.setObjectName("Card")
        pt_lay = QtWidgets.QVBoxLayout(card_pt)
        pt_lay.setContentsMargins(20, 18, 20, 18)
        pt_lay.setSpacing(14)

        pt_top = QtWidgets.QHBoxLayout()
        pt_top.setSpacing(12)
        self.chk_chord = ToggleSwitch(bool(self.cfg.get("key_chord_enabled", True)), self.palette, show_label=False)
        self._toggle_switches.append(self.chk_chord)
        self.chk_chord.toggled.connect(lambda _v: (self._refresh_trigger_pills(), self._save_settings(silent=True)))
        pt_ic = QtWidgets.QLabel()
        pt_ic.setFixedSize(28, 28)
        pt_ic.setAlignment(Qt.AlignCenter)
        pt_ic.setPixmap(get_svg_pixmap("keyboard", self.palette.get("accent", "#7F77DD"), 20))
        self._pt_icon_lbl = pt_ic

        pt_col = QtWidgets.QVBoxLayout()
        pt_col.setSpacing(2)
        pt_t = QtWidgets.QLabel(self._t("trig_act_title"))
        pt_t.setFont(QFont("Segoe UI", 10.5, QFont.Bold))
        pt_d = QtWidgets.QLabel(self._t("trig_act_sub"))
        pt_d.setObjectName("MutedText")
        pt_d.setWordWrap(True)
        pt_col.addWidget(pt_t)
        pt_col.addWidget(pt_d)

        btn_del_kb = QtWidgets.QPushButton()
        btn_del_kb.setFixedSize(28, 28)
        btn_del_kb.setAutoDefault(False)
        btn_del_kb.setFocusPolicy(Qt.NoFocus)
        btn_del_kb.setCursor(Qt.PointingHandCursor)
        btn_del_kb.setIcon(get_svg_icon("undo", self.palette.get("textSecondary", "#AEACA4"), 15))
        btn_del_kb.setToolTip(self._t("trig_reset_tip"))
        btn_del_kb.setStyleSheet("QPushButton { background: transparent; border: none; padding: 0; }")
        btn_del_kb.clicked.connect(self._clear_kb_hotkey)

        pt_top.addWidget(self.chk_chord, 0, Qt.AlignVCenter)
        pt_top.addWidget(pt_ic, 0, Qt.AlignVCenter)
        pt_top.addLayout(pt_col, 1)
        pt_top.addWidget(self.ed_hotkey, 0, Qt.AlignVCenter)
        pt_top.addWidget(btn_del_kb, 0, Qt.AlignVCenter)
        pt_lay.addLayout(pt_top)

        g_pt = QtWidgets.QGridLayout()
        g_pt.setHorizontalSpacing(18)
        g_pt.setVerticalSpacing(10)
        cb_act_pt = QtWidgets.QComboBox()
        cb_act_pt.addItem(self._t("trig_scope_exp"), "explorer")
        cb_act_pt.addItem(self._t("trig_scope_any"), "anywhere")
        si = cb_act_pt.findData(str(self.cfg.get("chord_scope", "explorer")).lower())
        if si >= 0:
            cb_act_pt.setCurrentIndex(si)
        cb_act_pt.currentIndexChanged.connect(lambda _i: self._save_settings(silent=True))
        self._cb_act_pt = cb_act_pt
        g_pt.addLayout(self._make_stretch_field(self._t("trig_active_in"), cb_act_pt), 0, 0)

        cb_face_pt = QtWidgets.QComboBox()
        cb_face_pt.addItem(self._t("trig_face_front"), "front")
        cb_face_pt.addItem(self._t("trig_face_back"), "back")
        fi = cb_face_pt.findData(str(self.cfg.get("chord_open_face", "front")).lower())
        if fi >= 0:
            cb_face_pt.setCurrentIndex(fi)
        cb_face_pt.currentIndexChanged.connect(lambda _i: self._save_settings(silent=True))
        self._cb_face_pt = cb_face_pt
        g_pt.addLayout(self._make_stretch_field(self._t("trig_opens_on"), cb_face_pt), 0, 1)
        g_pt.setColumnStretch(0, 1)
        g_pt.setColumnStretch(1, 1)
        pt_lay.addLayout(g_pt)

        self._lbl_conflict_warn = QtWidgets.QLabel(self._t("trig_conflict_warn"))
        self._lbl_conflict_warn.setWordWrap(True)
        self._lbl_conflict_warn.setStyleSheet(
            ("background-color: rgba(239, 159, 39, 0.14); color: {0}; "
             "border: 1px solid rgba(239, 159, 39, 0.35); border-radius: 8px; "
             "padding: 6px 10px; font-size: 8.5pt;").format(self.palette["warning"])
        )
        self._lbl_conflict_warn.setVisible(False)
        pt_lay.addWidget(self._lbl_conflict_warn)
        mlay.addWidget(card_pt)

        # --- CARD 2: EXPLORER DRAG & HOLD GESTURE (Unified PowerToys Keycap Style) ---
        card_drag = QtWidgets.QFrame()
        card_drag.setObjectName("Card")
        cd_lay = QtWidgets.QVBoxLayout(card_drag)
        cd_lay.setContentsMargins(20, 18, 20, 18)
        cd_lay.setSpacing(14)

        saved_dm = [str(x).strip() for x in self.cfg.get("drag_modifiers", ["Ctrl"]) if str(x).strip()]
        if not saved_dm:
            saved_dm = ["Ctrl"]
        init_drag_mods = "+".join(saved_dm)
        mouse_disp_map = {
            "left": "Left" if self._lang == "en" else "Kiri",
            "middle": "Middle" if self._lang == "en" else "Tengah",
            "right": "Right" if self._lang == "en" else "Kanan",
        }
        init_mouse_key = str(self.cfg.get("drag_mouse_button", "left")).lower()
        init_is_hold = bool(self.cfg.get("ctrl_hold_enabled", False)) and not bool(self.cfg.get("ctrl_drag_enabled", True))

        d_top = QtWidgets.QHBoxLayout()
        d_top.setSpacing(12)
        self.chk_ctrl = ToggleSwitch(bool(self.cfg.get("ctrl_drag_enabled", True)), self.palette, show_label=False)
        self._toggle_switches.append(self.chk_ctrl)
        self.chk_ctrl.toggled.connect(lambda _v: (self._refresh_trigger_pills(), self._save_settings(silent=True)))

        drag_ic = QtWidgets.QLabel()
        drag_ic.setFixedSize(28, 28)
        drag_ic.setAlignment(Qt.AlignCenter)
        drag_ic.setPixmap(get_svg_pixmap("mouse", self.palette.get("accent", "#7F77DD"), 20))
        self._drag_icon_lbl = drag_ic

        d_title_col = QtWidgets.QVBoxLayout()
        d_title_col.setSpacing(2)
        lbl_dt = QtWidgets.QLabel(self._t("trig_drag_title"))
        lbl_dt.setFont(QFont("Segoe UI", 10.5, QFont.Bold))
        lbl_ds = QtWidgets.QLabel(self._t("trig_drag_sub"))
        lbl_ds.setObjectName("MutedText")
        lbl_ds.setWordWrap(True)
        d_title_col.addWidget(lbl_dt)
        d_title_col.addWidget(lbl_ds)

        self.ed_drag_hotkey = ActivationShortcutField(
            init_drag_mods,
            self.palette,
            self._lang,
            modifiers_only=True,
            suffix_badge="" if init_is_hold else mouse_disp_map.get(init_mouse_key, mouse_disp_map["left"]),
        )
        self.ed_drag_hotkey.hotkey_changed.connect(self._on_drag_hotkey_recorded)

        btn_del_drag = QtWidgets.QPushButton()
        btn_del_drag.setFixedSize(28, 28)
        btn_del_drag.setAutoDefault(False)
        btn_del_drag.setFocusPolicy(Qt.NoFocus)
        btn_del_drag.setCursor(Qt.PointingHandCursor)
        btn_del_drag.setIcon(get_svg_icon("undo", self.palette.get("textSecondary", "#AEACA4"), 15))
        btn_del_drag.setToolTip(self._t("trig_reset_tip"))
        btn_del_drag.setStyleSheet("QPushButton { background: transparent; border: none; padding: 0; }")
        btn_del_drag.clicked.connect(self._reset_drag_gesture)

        d_top.addWidget(self.chk_ctrl, 0, Qt.AlignVCenter)
        d_top.addWidget(drag_ic, 0, Qt.AlignVCenter)
        d_top.addLayout(d_title_col, 1)
        d_top.addWidget(self.ed_drag_hotkey, 0, Qt.AlignVCenter)
        d_top.addWidget(btn_del_drag, 0, Qt.AlignVCenter)
        cd_lay.addLayout(d_top)

        # Hidden backward-compatible modifier buttons kept synced for _save_settings & audits
        self._drag_mod_btns = {}
        saved_dm_low = [x.lower() for x in saved_dm]
        for m_name in ("Ctrl", "Alt", "Shift", "Win"):
            mb = QtWidgets.QPushButton(m_name)
            mb.setCheckable(True)
            mb.setChecked(m_name.lower() in saved_dm_low)
            mb.setVisible(False)
            self._drag_mod_btns[m_name] = mb

        g1 = QtWidgets.QGridLayout()
        g1.setHorizontalSpacing(18)
        g1.setVerticalSpacing(12)
        cb_gest1 = QtWidgets.QComboBox()
        cb_gest1.addItem(self._t("trig_drag_opt"), "drag")
        cb_gest1.addItem(self._t("trig_hold_opt"), "hold")
        cb_gest1.setCurrentIndex(1 if init_is_hold else 0)
        cb_gest1.currentIndexChanged.connect(self._on_drag_mode_changed)
        self._cb_gest1 = cb_gest1
        g1.addLayout(self._make_stretch_field(self._t("trig_gesture"), cb_gest1), 0, 0)

        cb_mouse1 = QtWidgets.QComboBox()
        cb_mouse1.addItem("Left" if self._lang == "en" else "Kiri", "left")
        cb_mouse1.addItem("Middle" if self._lang == "en" else "Tengah", "middle")
        cb_mouse1.addItem("Right" if self._lang == "en" else "Kanan", "right")
        mi = cb_mouse1.findData(init_mouse_key)
        if mi >= 0:
            cb_mouse1.setCurrentIndex(mi)
        cb_mouse1.currentIndexChanged.connect(lambda _i: (self._refresh_trigger_pills(), self._save_settings(silent=True)))
        self._cb_mouse1 = cb_mouse1
        g1.addLayout(self._make_stretch_field(self._t("trig_mouse_btn"), cb_mouse1), 0, 1)

        cb_act_d = QtWidgets.QComboBox()
        cb_act_d.addItem(self._t("trig_scope_exp"), "explorer")
        cb_act_d.addItem(self._t("trig_scope_any"), "anywhere")
        di = cb_act_d.findData(str(self.cfg.get("drag_scope", "explorer")).lower())
        if di >= 0:
            cb_act_d.setCurrentIndex(di)
        cb_act_d.currentIndexChanged.connect(lambda _i: self._save_settings(silent=True))
        self._cb_act_d = cb_act_d
        g1.addLayout(self._make_stretch_field(self._t("trig_active_in"), cb_act_d), 1, 0)

        cb_face1 = QtWidgets.QComboBox()
        cb_face1.addItem(self._t("trig_face_front"), "front")
        cb_face1.addItem(self._t("trig_face_back"), "back")
        dfi = cb_face1.findData(str(self.cfg.get("drag_open_face", "front")).lower())
        if dfi >= 0:
            cb_face1.setCurrentIndex(dfi)
        cb_face1.currentIndexChanged.connect(lambda _i: self._save_settings(silent=True))
        self._cb_face1 = cb_face1
        g1.addLayout(self._make_stretch_field(self._t("trig_opens_on"), cb_face1), 1, 1)
        g1.setColumnStretch(0, 1)
        g1.setColumnStretch(1, 1)
        cd_lay.addLayout(g1)

        # Late-modifier row with right-aligned ToggleSwitch
        lm_row = QtWidgets.QHBoxLayout()
        lm_row.setSpacing(14)
        lm_col = QtWidgets.QVBoxLayout()
        lm_col.setSpacing(2)
        lm_t = QtWidgets.QLabel(self._t("trig_late_title"))
        lm_t.setFont(QFont("Segoe UI", 9.5, QFont.DemiBold))
        lm_d = QtWidgets.QLabel(self._t("trig_late_sub"))
        lm_d.setObjectName("MutedText")
        lm_d.setWordWrap(True)
        lm_col.addWidget(lm_t)
        lm_col.addWidget(lm_d)
        self.chk_late_modifier = ToggleSwitch(bool(self.cfg.get("allow_late_modifier", True)), self.palette, show_label=False)
        self._toggle_switches.append(self.chk_late_modifier)
        self.chk_late_modifier.toggled.connect(lambda _v: self._save_settings(silent=True))
        lm_row.addLayout(lm_col, 1)
        lm_row.addWidget(self.chk_late_modifier, 0, Qt.AlignVCenter)
        cd_lay.addLayout(lm_row)

        # Hold duration slider (snapped cleanly to 50 ms steps: 250..1500 ms)
        sl_hdr = QtWidgets.QHBoxLayout()
        lbl_hd = QtWidgets.QLabel(self._t("trig_hold_dur"))
        lbl_hd.setObjectName("MutedText")
        self._lbl_hold_val = QtWidgets.QLabel("{0} ms".format(self.sp_hold_ms.value()))
        self._lbl_hold_val.setFont(QFont("Segoe UI", 9.5, QFont.Bold))
        sl_hdr.addWidget(lbl_hd)
        sl_hdr.addStretch()
        sl_hdr.addWidget(self._lbl_hold_val)
        cd_lay.addLayout(sl_hdr)

        self._sl_hold = QtWidgets.QSlider(Qt.Horizontal)
        self._sl_hold.setRange(5, 30)  # steps of 50ms -> 250ms to 1500ms
        self._sl_hold.setSingleStep(1)
        self._sl_hold.setPageStep(2)
        self._sl_hold.setValue(max(5, min(30, self.sp_hold_ms.value() // 50)))
        self._sl_hold.valueChanged.connect(self._on_hold_slider_changed)
        cd_lay.addWidget(self._sl_hold)
        mlay.addWidget(card_drag)

        # --- CARD 3: FLIP THE DONUT ---
        card_flip = QtWidgets.QFrame()
        card_flip.setObjectName("Card")
        fl_lay = QtWidgets.QVBoxLayout(card_flip)
        fl_lay.setContentsMargins(20, 18, 20, 18)
        fl_lay.setSpacing(12)
        lbl_fl = QtWidgets.QLabel(self._t("trig_flip_title"))
        lbl_fl.setFont(QFont("Segoe UI", 10, QFont.Bold))
        lbl_fl_d = QtWidgets.QLabel(self._t("trig_flip_sub"))
        lbl_fl_d.setObjectName("MutedText")
        lbl_fl_d.setWordWrap(True)
        fl_lay.addWidget(lbl_fl)
        fl_lay.addWidget(lbl_fl_d)

        fk_row = QtWidgets.QHBoxLayout()
        fk_row.setSpacing(8)
        lbl_fk = QtWidgets.QLabel(self._t("trig_flip_key_lbl"))
        lbl_fk.setFont(QFont("Segoe UI", 9.5, QFont.DemiBold))
        fk_row.addWidget(lbl_fk)
        self._flip_key = str(self.cfg.get("flip_key", "tab")).lower()
        self._flip_key_btns = {}
        for fkey, flbl in [("tab", "Tab"), ("space", "Space")]:
            fb = QtWidgets.QPushButton(flbl)
            fb.setCheckable(True)
            fb.setAutoDefault(False)
            fb.setFocusPolicy(Qt.NoFocus)
            fb.setCursor(Qt.PointingHandCursor)
            fb.setFixedHeight(32)
            fb.setMinimumWidth(70)
            fb.setChecked(self._flip_key == fkey)
            fb.clicked.connect(lambda _c=False, k=fkey: self._select_flip_key(k))
            self._flip_key_btns[fkey] = fb
            fk_row.addWidget(fb)
        fk_row.addStretch()
        fl_lay.addLayout(fk_row)

        fw_row = QtWidgets.QHBoxLayout()
        lbl_fw = QtWidgets.QLabel(self._t("trig_wheel_flip"))
        lbl_fw.setFont(QFont("Segoe UI", 9.5, QFont.DemiBold))
        self.chk_flip_wheel = ToggleSwitch(bool(self.cfg.get("flip_with_wheel", True)), self.palette, show_label=False)
        self._toggle_switches.append(self.chk_flip_wheel)
        self.chk_flip_wheel.toggled.connect(lambda _v: self._save_settings(silent=True))
        fw_row.addWidget(lbl_fw)
        fw_row.addStretch()
        fw_row.addWidget(self.chk_flip_wheel)
        fl_lay.addLayout(fw_row)
        mlay.addWidget(card_flip)

        # --- CARD 4: NEVER TRIGGER IN THESE APPS ---
        card_excl = QtWidgets.QFrame()
        card_excl.setObjectName("Card")
        ex_lay = QtWidgets.QVBoxLayout(card_excl)
        ex_lay.setContentsMargins(20, 18, 20, 18)
        ex_lay.setSpacing(10)
        lbl_ex = QtWidgets.QLabel(self._t("trig_excl_title"))
        lbl_ex.setFont(QFont("Segoe UI", 10, QFont.Bold))
        ex_lay.addWidget(lbl_ex)

        self.ed_excl_app = QtWidgets.QLineEdit()
        self.ed_excl_app.setPlaceholderText(self._t("trig_excl_ph"))
        self.ed_excl_app.returnPressed.connect(self._add_excluded_app)
        ex_lay.addWidget(self.ed_excl_app)

        ex_btn_row = QtWidgets.QHBoxLayout()
        ex_btn_row.setSpacing(8)
        btn_ex_add = QtWidgets.QPushButton(self._t("trig_excl_add"))
        btn_ex_add.setAutoDefault(False)
        btn_ex_add.clicked.connect(self._add_excluded_app)
        btn_ex_del = QtWidgets.QPushButton(self._t("trig_excl_del"))
        btn_ex_del.setObjectName("GhostDangerBtn")
        btn_ex_del.setAutoDefault(False)
        btn_ex_del.clicked.connect(self._del_excluded_app)
        ex_btn_row.addWidget(btn_ex_add)
        ex_btn_row.addWidget(btn_ex_del)
        ex_btn_row.addStretch()
        ex_lay.addLayout(ex_btn_row)

        self.lst_excluded = QtWidgets.QListWidget()
        self.lst_excluded.setMaximumHeight(88)
        for app_nm in self.cfg.get("excluded_apps", []):
            self.lst_excluded.addItem(app_nm)
        self.lst_excluded.setVisible(self.lst_excluded.count() > 0)
        ex_lay.addWidget(self.lst_excluded)

        lbl_ex_d = QtWidgets.QLabel(self._t("trig_excl_sub"))
        lbl_ex_d.setObjectName("MutedText")
        lbl_ex_d.setWordWrap(True)
        ex_lay.addWidget(lbl_ex_d)
        mlay.addWidget(card_excl)
        mlay.addStretch()

        scroll.setWidget(cont)
        vlay.addWidget(scroll, 1)
        self._refresh_trigger_pills()
        self.stack.addWidget(tab)

    def _make_stretch_field(self, label_text, widget):
        box = QtWidgets.QVBoxLayout()
        box.setSpacing(5)
        lbl = QtWidgets.QLabel(label_text)
        lbl.setObjectName("MutedText")
        box.addWidget(lbl)
        box.addWidget(widget)
        return box

    def _extract_main_key(self, hk_str):
        mods = {"ctrl", "alt", "shift", "win", "meta", "windows"}
        parts = [p.strip() for p in (hk_str or "").split("+") if p.strip()]
        non_mods = [p for p in parts if p.lower() not in mods]
        return non_mods[-1] if non_mods else ""

    def _refresh_trigger_pills(self):
        if not hasattr(self, "_drag_mod_btns"):
            return
        pal = self.palette
        on_acc = _contrast_text_for(pal.get("accent", "#7F77DD"))
        active_css = (
            "QPushButton {{ background-color: {accent}; color: {oa}; border: none; "
            "border-radius: 9px; font-weight: bold; padding: 4px 12px; }}"
        ).format(accent=pal["accent"], oa=on_acc)
        idle_css = (
            "QPushButton {{ background-color: {surfaceAlt}; color: {text}; border: none; "
            "border-radius: 9px; font-weight: 600; padding: 4px 12px; }}"
        ).format(**pal)
        drag_active = [nm for nm, btn in self._drag_mod_btns.items() if btn.isChecked()] or ["Ctrl"]
        mouse_txt = self._cb_mouse1.currentText() if hasattr(self, "_cb_mouse1") else ("Left" if self._lang == "en" else "Kiri")
        is_hold_mode = hasattr(self, "_cb_gest1") and self._cb_gest1.currentData() == "hold"
        if hasattr(self, "ed_drag_hotkey"):
            self.ed_drag_hotkey.set_hotkey_text("+".join(drag_active))
            self.ed_drag_hotkey.set_suffix_badge("" if is_hold_mode else mouse_txt)
        if hasattr(self, "_cb_mouse1"):
            self._cb_mouse1.setEnabled(not is_hold_mode)
        if hasattr(self, "_flip_key_btns"):
            for fk, fb in self._flip_key_btns.items():
                fb.setStyleSheet(active_css if fk == self._flip_key else idle_css)

        # Smart collision detection between PowerToys keyboard shortcut & drag/hold modifier
        if hasattr(self, "_lbl_conflict_warn"):
            hk_norm = "+".join(sorted(p.strip().lower() for p in (self.ed_hotkey.hotkey_text() or "").split("+") if p.strip()))
            drag_norm = "+".join(sorted(m.lower() for m in drag_active))
            has_conflict = (
                self.chk_chord.isChecked()
                and self.chk_ctrl.isChecked()
                and is_hold_mode
                and hk_norm == drag_norm
            )
            self._lbl_conflict_warn.setVisible(has_conflict)

    def _on_drag_hotkey_recorded(self, new_mods_str):
        parts_l = [p.strip().lower() for p in (new_mods_str or "Ctrl").split("+") if p.strip()]
        valid = [nm for nm in ("Ctrl", "Alt", "Shift", "Win") if nm.lower() in parts_l] or ["Ctrl"]
        for nm, btn in self._drag_mod_btns.items():
            btn.blockSignals(True)
            btn.setChecked(nm in valid)
            btn.blockSignals(False)
        self._refresh_trigger_pills()
        self._save_settings(silent=True)

    def _on_drag_mode_changed(self, _idx):
        is_hold = hasattr(self, "_cb_gest1") and self._cb_gest1.currentData() == "hold"
        self.chk_hold.setChecked(is_hold)
        self._refresh_trigger_pills()
        self._save_settings(silent=True)

    def _select_flip_key(self, key_name):
        self._flip_key = key_name
        for fk, fb in self._flip_key_btns.items():
            fb.blockSignals(True)
            fb.setChecked(fk == key_name)
            fb.blockSignals(False)
        self._refresh_trigger_pills()
        self._save_settings(silent=True)

    def _on_drag_mod_toggled(self, _checked):
        self._refresh_trigger_pills()
        self._save_settings(silent=True)

    def _reset_drag_gesture(self):
        for nm, btn in self._drag_mod_btns.items():
            btn.blockSignals(True)
            btn.setChecked(nm == "Ctrl")
            btn.blockSignals(False)
        if hasattr(self, "_cb_gest1"):
            self._cb_gest1.setCurrentIndex(0)
        self._refresh_trigger_pills()
        self._save_settings(silent=True)

    def _on_hold_slider_changed(self, step_val):
        ms_val = int(step_val) * 50
        self.sp_hold_ms.setValue(ms_val)
        self._lbl_hold_val.setText("{0} ms".format(ms_val))
        if hasattr(self, "_hold_timer"):
            self._hold_timer.start()
        else:
            self._save_settings(silent=True)

    def _on_powertoys_hotkey_changed(self, new_hk):
        self._on_custom_hotkey_edited(new_hk)
        self._refresh_trigger_pills()

    def _open_kb_recorder(self):
        dlg = ShortcutRecorderDialog(self.ed_hotkey.hotkey_text(), self.palette, self._lang, self)
        if dlg.exec_() == QtWidgets.QDialog.Accepted:
            new_hk = dlg.hotkey_text()
            self.ed_hotkey.set_hotkey_text(new_hk)
            self._on_powertoys_hotkey_changed(new_hk)

    def _clear_kb_hotkey(self):
        self.ed_hotkey.set_hotkey_text("Ctrl")
        self._on_custom_hotkey_edited("Ctrl")
        self._refresh_trigger_pills()

    # ------------------------------------------------------------------
    # PAGE 3: TOOLBAR DONUT (3-column Filee Donut toolbar — real features only)
    # ------------------------------------------------------------------
    def _build_toolbar_page(self):
        tab = QtWidgets.QWidget()
        vlay = QtWidgets.QVBoxLayout(tab)
        vlay.setContentsMargins(0, 0, 0, 0)
        vlay.setSpacing(12)
        vlay.addLayout(self._make_page_header(self._t("nav_toolbar")))

        # Real Filee Classic profiles (ONLY profiles actually supported by profiles.py)
        self._tb_profiles = [
            (self._t("prof_img"), sorted(ALL_IMAGE_EXTS), "sample.png", "cat_img"),
            (self._t("prof_pdf"), sorted(PDF_EXTS), "sample.pdf", "cat_pdf"),
            (self._t("prof_doc"), sorted(DOC_EXTS), "sample.docx", "cat_doc"),
            (self._t("prof_sheet"), sorted(SHEET_EXTS), "sample.xlsx", "cat_doc"),
            (self._t("prof_pres"), sorted(PRES_EXTS), "sample.pptx", "cat_doc"),
            (self._t("prof_text"), sorted(TEXT_EXTS), "sample.txt", "cat_doc"),
            (self._t("prof_data"), sorted(DATA_EXTS), "sample.json", "cat_doc"),
            (self._t("prof_video"), sorted(VIDEO_EXTS), "sample.mp4", "cat_media"),
            (self._t("prof_audio"), sorted(AUDIO_EXTS), "sample.mp3", "cat_media"),
            (self._t("prof_sub"), sorted(SUBTITLE_EXTS), "sample.srt", "cat_media"),
            (self._t("prof_svg"), sorted(SVG_EXTS), "sample.svg", "cat_img"),
            (self._t("prof_arc"), sorted(ARCHIVE_EXTS), "sample.zip", "cat_arc"),
        ]
        self._tb_selected_idx = 0
        self._tb_face = "front"
        self._tb_preset_cat = "cat_all"
        self._tb_profile_btns = []
        self._tb_cat_btns = {}

        # Build Edit Donut Size & Quality Dialog (keeps all sp_*/chk_* attributes live!)
        self._donut_size_dlg = QtWidgets.QDialog(self)
        self._donut_size_dlg.setWindowTitle(self._t("tb_dlg_title"))
        self._donut_size_dlg.setMinimumWidth(480)
        dl = QtWidgets.QVBoxLayout(self._donut_size_dlg)
        dl.setContentsMargins(20, 18, 20, 18)
        dl.setSpacing(12)

        lbl_lk = QtWidgets.QLabel(self._t("tb_dlg_look"))
        lbl_lk.setObjectName("SectionTitle")
        dl.addWidget(lbl_lk)

        f_lk = QtWidgets.QFormLayout()
        f_lk.setSpacing(8)
        self.sp_donut_size = QtWidgets.QSpinBox()
        self.sp_donut_size.setRange(130, 240)
        self.sp_donut_size.setSingleStep(5)
        self.sp_donut_size.setValue(int(self.cfg.get("donut_outer_radius", 190)))
        self.sp_donut_size.setSuffix(" px")
        self.sp_donut_size.valueChanged.connect(lambda _v: self._save_settings(silent=True))
        f_lk.addRow(self._t("tb_dlg_radius"), self.sp_donut_size)

        self.sp_donut_hole = QtWidgets.QSpinBox()
        self.sp_donut_hole.setRange(25, 60)
        self.sp_donut_hole.setSingleStep(1)
        self.sp_donut_hole.setValue(int(self.cfg.get("donut_hole_ratio", 36)))
        self.sp_donut_hole.setSuffix(" %")
        self.sp_donut_hole.valueChanged.connect(lambda _v: self._save_settings(silent=True))
        f_lk.addRow(self._t("tb_dlg_hole"), self.sp_donut_hole)

        self.sp_donut_opacity = QtWidgets.QSpinBox()
        self.sp_donut_opacity.setRange(40, 100)
        self.sp_donut_opacity.setSingleStep(5)
        self.sp_donut_opacity.setValue(int(self.cfg.get("donut_slice_opacity", 95)))
        self.sp_donut_opacity.setSuffix(" %")
        self.sp_donut_opacity.valueChanged.connect(lambda _v: self._save_settings(silent=True))
        f_lk.addRow(self._t("tb_dlg_opacity"), self.sp_donut_opacity)
        dl.addLayout(f_lk)

        bc, self.chk_donut_captions = self._make_toggle_block(
            self._t("tb_dlg_captions"),
            bool(self.cfg.get("donut_show_captions", True)),
            on_toggle=lambda _v: self._save_settings(silent=True),
        )
        dl.addLayout(bc)

        bb, self.chk_badge = self._make_toggle_block(
            self._t("tb_dlg_badge"),
            bool(self.cfg.get("show_floating_badge", False)),
            self._t("tb_dlg_badge_sub"),
            on_toggle=lambda _v: self._save_settings(silent=True),
        )
        dl.addLayout(bb)

        lbl_q = QtWidgets.QLabel(self._t("tb_dlg_qual"))
        lbl_q.setObjectName("SectionTitle")
        dl.addWidget(lbl_q)

        bl, self.chk_lossless = self._make_toggle_block(
            self._t("tb_dlg_lossless"),
            bool(self.cfg.get("preserve_quality", True)),
            on_toggle=lambda _v: self._save_settings(silent=True),
        )
        dl.addLayout(bl)

        f_qual = QtWidgets.QFormLayout()
        f_qual.setSpacing(8)
        self.sp_pdf_dpi = QtWidgets.QSpinBox()
        self.sp_pdf_dpi.setRange(150, 600)
        self.sp_pdf_dpi.setSingleStep(50)
        self.sp_pdf_dpi.setValue(int(self.cfg.get("pdf_dpi", 300)))
        self.sp_pdf_dpi.setSuffix(" DPI")
        self.sp_pdf_dpi.valueChanged.connect(lambda _v: self._save_settings(silent=True))
        f_qual.addRow(self._t("tb_dlg_dpi"), self.sp_pdf_dpi)

        self.sp_jpg_q = QtWidgets.QSpinBox()
        self.sp_jpg_q.setRange(70, 100)
        self.sp_jpg_q.setValue(int(self.cfg.get("jpeg_quality", 98)))
        self.sp_jpg_q.setSuffix(" %")
        self.sp_jpg_q.valueChanged.connect(lambda _v: self._save_settings(silent=True))
        f_qual.addRow(self._t("tb_dlg_jpgq"), self.sp_jpg_q)

        self.sp_crf = QtWidgets.QSpinBox()
        self.sp_crf.setRange(14, 28)
        self.sp_crf.setValue(int(self.cfg.get("video_crf", 18)))
        self.sp_crf.valueChanged.connect(lambda _v: self._save_settings(silent=True))
        f_qual.addRow(self._t("tb_dlg_crf"), self.sp_crf)
        dl.addLayout(f_qual)

        bs, self.chk_sub444 = self._make_toggle_block(
            self._t("tb_dlg_sub444"),
            bool(self.cfg.get("jpeg_subsampling_444", True)),
            on_toggle=lambda _v: self._save_settings(silent=True),
        )
        dl.addLayout(bs)

        btn_dlg_ok = QtWidgets.QPushButton(self._t("tb_dlg_done"))
        btn_dlg_ok.setObjectName("PrimaryBtn")
        btn_dlg_ok.clicked.connect(self._donut_size_dlg.accept)
        dl.addWidget(btn_dlg_ok, 0, Qt.AlignRight)

        # --- MAIN 3-COLUMN LAYOUT (matching Donut toolbar screenshots) ---
        cols = QtWidgets.QHBoxLayout()
        cols.setSpacing(14)

        # === COLUMN 1: 1. Pilih profil ===
        col1 = QtWidgets.QVBoxLayout()
        col1.setSpacing(8)
        lbl_c1 = QtWidgets.QLabel(self._t("tb_col1"))
        lbl_c1.setObjectName("MutedText")
        col1.addWidget(lbl_c1)

        self._ed_prof_search = QtWidgets.QLineEdit()
        self._ed_prof_search.setPlaceholderText(self._t("tb_search_prof"))
        self._ed_prof_search.textChanged.connect(self._refresh_tb_profile_list)
        col1.addWidget(self._ed_prof_search)

        prof_scroll = _SmoothScrollArea(self)
        prof_scroll.setWidgetResizable(True)
        prof_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        prof_scroll.setFixedWidth(200)
        prof_cont = QtWidgets.QWidget()
        self._tb_prof_lay = QtWidgets.QVBoxLayout(prof_cont)
        self._tb_prof_lay.setContentsMargins(0, 0, 4, 0)
        self._tb_prof_lay.setSpacing(3)
        prof_scroll.setWidget(prof_cont)
        col1.addWidget(prof_scroll, 1)
        cols.addLayout(col1)

        # === COLUMN 2: 2. Atur preset ===
        col2 = QtWidgets.QVBoxLayout()
        col2.setSpacing(8)
        lbl_c2 = QtWidgets.QLabel(self._t("tb_col2"))
        lbl_c2.setObjectName("MutedText")
        col2.addWidget(lbl_c2)

        c2_scroll = _SmoothScrollArea(self)
        c2_scroll.setWidgetResizable(True)
        c2_cont = QtWidgets.QWidget()
        c2_lay = QtWidgets.QVBoxLayout(c2_cont)
        c2_lay.setContentsMargins(0, 0, 6, 8)
        c2_lay.setSpacing(12)

        # Card 2A: Front/Back toggle + Radial Donut Preview + Edit Donut Size button
        card_wheel = QtWidgets.QFrame()
        card_wheel.setObjectName("Card")
        cw_lay = QtWidgets.QVBoxLayout(card_wheel)
        cw_lay.setContentsMargins(16, 16, 16, 16)
        cw_lay.setSpacing(8)

        face_row = QtWidgets.QHBoxLayout()
        face_row.addStretch()
        face_pill = QtWidgets.QFrame()
        face_pill.setStyleSheet(
            "background-color: {surfaceAlt}; border-radius: 14px; padding: 2px;".format(**self.palette)
        )
        fp_lay = QtWidgets.QHBoxLayout(face_pill)
        fp_lay.setContentsMargins(3, 3, 3, 3)
        fp_lay.setSpacing(4)
        self._btn_face_front = QtWidgets.QPushButton(self._t("tb_front"))
        self._btn_face_front.setCursor(Qt.PointingHandCursor)
        self._btn_face_front.clicked.connect(lambda: self._set_tb_face("front"))
        self._btn_face_back = QtWidgets.QPushButton(self._t("tb_back"))
        self._btn_face_back.setCursor(Qt.PointingHandCursor)
        self._btn_face_back.clicked.connect(lambda: self._set_tb_face("back"))
        fp_lay.addWidget(self._btn_face_front)
        fp_lay.addWidget(self._btn_face_back)
        face_row.addWidget(face_pill)
        face_row.addStretch()
        cw_lay.addLayout(face_row)

        lbl_flip_hint = QtWidgets.QLabel(self._t("tb_flip_hint"))
        lbl_flip_hint.setObjectName("MutedText")
        lbl_flip_hint.setAlignment(Qt.AlignCenter)
        cw_lay.addWidget(lbl_flip_hint)

        self._donut_preview = _DonutPreviewCanvas(self.palette)
        cw_lay.addWidget(self._donut_preview)

        self._btn_edit_size = QtWidgets.QPushButton("  " + self._t("tb_edit_size"))
        self._btn_edit_size.setIcon(get_svg_icon("donut", self.palette.get("text", "#F1EFE8"), 15))
        self._btn_edit_size.setCursor(Qt.PointingHandCursor)
        self._btn_edit_size.clicked.connect(self._donut_size_dlg.exec_)
        cw_lay.addWidget(self._btn_edit_size, 0, Qt.AlignCenter)
        c2_lay.addWidget(card_wheel)

        # Card 2B: Name + Extensions used by this profile
        card_ext = QtWidgets.QFrame()
        card_ext.setObjectName("Card")
        ce_lay = QtWidgets.QVBoxLayout(card_ext)
        ce_lay.setContentsMargins(16, 14, 16, 14)
        ce_lay.setSpacing(10)

        lbl_nm = QtWidgets.QLabel(self._t("tb_name"))
        lbl_nm.setObjectName("MutedText")
        self._ed_prof_name = QtWidgets.QLineEdit(self._t("prof_img"))
        self._ed_prof_name.setReadOnly(True)
        ce_lay.addWidget(lbl_nm)
        ce_lay.addWidget(self._ed_prof_name)

        lbl_ex_t = QtWidgets.QLabel(self._t("tb_exts"))
        lbl_ex_t.setObjectName("MutedText")
        ce_lay.addWidget(lbl_ex_t)

        ext_box = QtWidgets.QFrame()
        ext_box.setStyleSheet(
            "background-color: {page}; border: 1px solid {border}; border-radius: 10px;".format(**self.palette)
        )
        self._tb_ext_grid = QtWidgets.QGridLayout(ext_box)
        self._tb_ext_grid.setContentsMargins(10, 10, 10, 10)
        self._tb_ext_grid.setSpacing(6)
        ce_lay.addWidget(ext_box)
        c2_lay.addWidget(card_ext)
        c2_lay.addStretch()

        c2_scroll.setWidget(c2_cont)
        col2.addWidget(c2_scroll, 1)
        cols.addLayout(col2, 1)

        # === COLUMN 3: Preset tersedia ===
        col3 = QtWidgets.QVBoxLayout()
        col3.setSpacing(8)
        lbl_c3 = QtWidgets.QLabel(self._t("tb_col3"))
        lbl_c3.setObjectName("MutedText")
        col3.addWidget(lbl_c3)

        top_btns = QtWidgets.QHBoxLayout()
        top_btns.setSpacing(6)
        self.btn_preset = QtWidgets.QPushButton("  " + self._t("tb_btn_preset"))
        self.btn_preset.setCursor(Qt.PointingHandCursor)
        self.btn_preset.clicked.connect(self._open_preset_editor)
        self.btn_qr = QtWidgets.QPushButton("  " + self._t("tb_btn_qr"))
        self.btn_qr.setCursor(Qt.PointingHandCursor)
        self.btn_qr.clicked.connect(self._open_filee_connect)
        top_btns.addWidget(self.btn_preset)
        top_btns.addWidget(self.btn_qr)
        col3.addLayout(top_btns)

        self._ed_preset_search = QtWidgets.QLineEdit()
        self._ed_preset_search.setPlaceholderText(self._t("tb_search_preset"))
        self._ed_preset_search.textChanged.connect(self._refresh_tb_presets_list)
        col3.addWidget(self._ed_preset_search)

        # Category filter pills (strictly real categories!)
        cat_grid = QtWidgets.QGridLayout()
        cat_grid.setSpacing(5)
        for ci, ckey in enumerate(["cat_all", "cat_img", "cat_pdf", "cat_doc", "cat_media", "cat_arc"]):
            cb = QtWidgets.QPushButton(self._t(ckey))
            cb.setAutoDefault(False)
            cb.setFocusPolicy(Qt.NoFocus)
            cb.setCursor(Qt.PointingHandCursor)
            cb.setFixedHeight(26)
            cb.clicked.connect(lambda _c=False, cn=ckey: self._set_tb_preset_cat(cn))
            self._tb_cat_btns[ckey] = cb
            cat_grid.addWidget(cb, ci // 3, ci % 3)
        col3.addLayout(cat_grid)

        card_pr = QtWidgets.QFrame()
        card_pr.setObjectName("Card")
        cpr_lay = QtWidgets.QVBoxLayout(card_pr)
        cpr_lay.setContentsMargins(8, 8, 8, 8)
        pr_scroll = _SmoothScrollArea(self)
        pr_scroll.setWidgetResizable(True)
        pr_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        pr_scroll.setFixedWidth(240)
        pr_cont = QtWidgets.QWidget()
        self._tb_presets_lay = QtWidgets.QVBoxLayout(pr_cont)
        self._tb_presets_lay.setContentsMargins(2, 2, 4, 2)
        self._tb_presets_lay.setSpacing(6)
        pr_scroll.setWidget(pr_cont)
        cpr_lay.addWidget(pr_scroll)
        col3.addWidget(card_pr, 1)
        cols.addLayout(col3)

        vlay.addLayout(cols, 1)
        self._refresh_toolbar_page()
        self.stack.addWidget(tab)

    def _get_profile_front_back(self, sample_name):
        dis = set(self.cfg.get("disabled_actions", []))
        _cat, chapters = classify_files_chapters([sample_name], disabled_actions=dis, assume_exists=True, language=self._lang) if "assume_exists" in classify_files_chapters.__code__.co_varnames else ("", [])
        if not chapters:
            # Build front/back directly from ALL_PRESET_ACTIONS matched to sample_name ext
            ext = os.path.splitext(sample_name)[1].lower()
            front, back = [], []
            for aid, lbl, cat in preset_actions_for_language(self._lang):
                if aid in dis:
                    continue
                if ext in PDF_EXTS and cat in ("PDF", "PDF Tools", "Kompres"):
                    (front if cat == "PDF" else back).append({"id": aid, "label": lbl.replace("PDF -> ", "")})
                elif ext in ALL_IMAGE_EXTS and cat in ("Gambar", "Edit Gambar"):
                    (front if cat == "Gambar" else back).append({"id": aid, "label": lbl.replace("Gambar -> ", "")})
                elif ext in (DOC_EXTS | SHEET_EXTS | PRES_EXTS | TEXT_EXTS | DATA_EXTS) and cat in ("Office", "Dokumen", "PDF"):
                    if "pdf_to" not in aid:
                        front.append({"id": aid, "label": lbl})
                elif ext in (VIDEO_EXTS | AUDIO_EXTS | SUBTITLE_EXTS) and cat in ("Video", "Audio", "Media"):
                    front.append({"id": aid, "label": lbl})
                elif ext in ARCHIVE_EXTS and cat in ("Arsip", "Kompres"):
                    front.append({"id": aid, "label": lbl})
                elif ext in SVG_EXTS and cat in ("Gambar", "Vektor"):
                    front.append({"id": aid, "label": lbl.replace("Gambar -> ", "")})
                elif cat in ("Arsip", "Berbagi"):
                    back.append({"id": aid, "label": lbl})
            if not front and not back:
                for aid, lbl, cat in preset_actions_for_language(self._lang):
                    if aid not in dis and cat in ("Arsip", "Berbagi"):
                        front.append({"id": aid, "label": lbl})
            return front[:12], back[:12]
        front = list(chapters[0].get("children", [])) if chapters else []
        back = []
        for ch in chapters[1:]:
            back.extend(ch.get("children", []))
        return front[:12], back[:12]

    def _set_tb_profile(self, idx):
        self._tb_selected_idx = idx
        self._refresh_toolbar_page()

    def _set_tb_face(self, face):
        self._tb_face = face
        self._refresh_toolbar_page()

    def _set_tb_preset_cat(self, cat):
        self._tb_preset_cat = cat
        self._refresh_tb_presets_list()

    def _toggle_preset_action(self, aid):
        dis = list(self.cfg.get("disabled_actions", []))
        if aid in dis:
            dis.remove(aid)
        else:
            dis.append(aid)
        self.cfg["disabled_actions"] = dis
        self._save_settings(silent=True)
        self._refresh_toolbar_page()

    def _refresh_tb_profile_list(self):
        if not hasattr(self, "_tb_prof_lay"):
            return
        while self._tb_prof_lay.count():
            it = self._tb_prof_lay.takeAt(0)
            w = it.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        q = self._ed_prof_search.text().strip().lower()
        pal = self.palette
        for idx, (pname, _exts, sample_nm, _grp) in enumerate(self._tb_profiles):
            if q and q not in pname.lower():
                continue
            fr, bk = self._get_profile_front_back(sample_nm)
            sel = (idx == self._tb_selected_idx)
            row_btn = QtWidgets.QPushButton()
            row_btn.setCursor(Qt.PointingHandCursor)
            row_btn.setFixedHeight(34)
            row_btn.setStyleSheet(
                "QPushButton {{ background-color: {bg}; color: {fg}; border: none; border-radius: 8px; "
                "text-align: left; padding: 0 10px; font-weight: {fw}; }}"
                "QPushButton:hover {{ background-color: {hov}; }}".format(
                    bg=pal["accentSoft"] if sel else "transparent",
                    fg=pal["text"],
                    fw="bold" if sel else "500",
                    hov=pal["accentSoft"] if sel else pal["surfaceAlt"],
                )
            )
            rl = QtWidgets.QHBoxLayout(row_btn)
            rl.setContentsMargins(10, 0, 8, 0)
            lbl_n = QtWidgets.QLabel(pname)
            lbl_n.setStyleSheet("background: transparent; font-weight: {0};".format("bold" if sel else "500"))
            lbl_c = QtWidgets.QLabel("{0} · {1}".format(len(fr), len(bk)) if bk else str(len(fr)))
            lbl_c.setStyleSheet(
                "background-color: {bg}; color: {fg}; border-radius: 9px; padding: 1px 7px; font-size: 8pt;".format(
                    bg=pal["surfaceAlt"], fg=pal["textSecondary"]
                )
            )
            rl.addWidget(lbl_n)
            rl.addStretch()
            rl.addWidget(lbl_c)
            row_btn.clicked.connect(lambda _c=False, i=idx: self._set_tb_profile(i))
            self._tb_prof_lay.addWidget(row_btn)
        self._tb_prof_lay.addStretch()

    def _refresh_tb_presets_list(self):
        if not hasattr(self, "_tb_presets_lay"):
            return
        pal = self.palette
        for cname, cb in self._tb_cat_btns.items():
            sel = (cname == self._tb_preset_cat)
            cb.setStyleSheet(
                "QPushButton {{ background-color: {bg}; color: {fg}; border: none; border-radius: 12px; "
                "font-size: 8pt; font-weight: {fw}; padding: 2px 8px; }}".format(
                    bg=pal["accent"] if sel else pal["surfaceAlt"],
                    fg=_contrast_text_for(pal["accent"]) if sel else pal["textSecondary"],
                    fw="bold" if sel else "500",
                )
            )
        while self._tb_presets_lay.count():
            it = self._tb_presets_lay.takeAt(0)
            w = it.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        q = self._ed_preset_search.text().strip().lower()
        dis = set(self.cfg.get("disabled_actions", []))
        cat_map = {
            "cat_img": ("Gambar", "Edit Gambar", "Vektor"),
            "cat_pdf": ("PDF", "PDF Tools", "Kompres"),
            "cat_doc": ("Office", "Dokumen"),
            "cat_media": ("Video", "Audio", "Media"),
            "cat_arc": ("Arsip", "Berbagi", "Kompres"),
        }
        allowed_cats = cat_map.get(self._tb_preset_cat)
        for aid, lbl, cat in preset_actions_for_language(self._lang):
            if allowed_cats and cat not in allowed_cats:
                continue
            if q and q not in (lbl + " " + cat).lower():
                continue
            enabled = (aid not in dis)
            short_lbl = lbl if len(lbl) <= 24 else (lbl[:23] + "…")
            b = QtWidgets.QPushButton(short_lbl)
            b.setMaximumWidth(218)
            b.setAutoDefault(False)
            b.setFocusPolicy(Qt.NoFocus)
            b.setCursor(Qt.PointingHandCursor)
            b.setToolTip(self._t("tb_preset_tip").format(lbl, cat))
            b.setStyleSheet(
                "QPushButton {{ background-color: {bg}; color: {fg}; border: 1px solid {bd}; "
                "border-radius: 11px; text-align: left; padding: 6px 12px; font-size: 8.5pt; font-weight: {fw}; }}"
                "QPushButton:hover {{ border-color: {acc}; }}".format(
                    bg=pal["surfaceAlt"] if enabled else "transparent",
                    fg=pal["text"] if enabled else pal["textSecondary"],
                    bd=pal["border"] if enabled else pal["surfaceAlt"],
                    fw="600" if enabled else "400",
                    acc=pal["accent"],
                )
            )
            b.clicked.connect(lambda _c=False, a=aid: self._toggle_preset_action(a))
            self._tb_presets_lay.addWidget(b)
        self._tb_presets_lay.addStretch()

    def _refresh_toolbar_page(self):
        if not hasattr(self, "_tb_profiles"):
            return
        pal = self.palette
        pname, exts, sample_nm, _grp = self._tb_profiles[self._tb_selected_idx]
        fr, bk = self._get_profile_front_back(sample_nm)
        self._btn_face_front.setText("{0}  {1}".format(self._t("tb_front"), len(fr)))
        self._btn_face_back.setText("{0}  {1}".format(self._t("tb_back"), len(bk)))
        for btn, is_sel in [(self._btn_face_front, self._tb_face == "front"), (self._btn_face_back, self._tb_face == "back")]:
            btn.setStyleSheet(
                "QPushButton {{ background-color: {bg}; color: {fg}; border: none; "
                "border-radius: 11px; padding: 5px 16px; font-weight: bold; font-size: 9pt; }}".format(
                    bg=pal["accent"] if is_sel else "transparent",
                    fg=_contrast_text_for(pal["accent"]) if is_sel else pal["textSecondary"],
                )
            )
        self._donut_preview.update_palette(pal)
        self._donut_preview.set_data(pname, fr if self._tb_face == "front" else bk)
        self._btn_edit_size.setIcon(get_svg_icon("donut", pal.get("text", "#F1EFE8"), 15))
        self._ed_prof_name.setText(pname)

        # Populate real extension chips
        while self._tb_ext_grid.count():
            it = self._tb_ext_grid.takeAt(0)
            w = it.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        for ei, ext in enumerate(exts):
            chip = QtWidgets.QLabel(ext)
            chip.setAlignment(Qt.AlignCenter)
            chip.setStyleSheet(
                "background-color: {surfaceAlt}; color: {text}; border-radius: 9px; "
                "padding: 3px 9px; font-size: 8.5pt;".format(**pal)
            )
            self._tb_ext_grid.addWidget(chip, ei // 4, ei % 4)

        self._refresh_tb_profile_list()
        self._refresh_tb_presets_list()

    # ------------------------------------------------------------------
    # PAGE 4: WATCH FOLDERS (Screenshot 1 — clean minimal Filee Watch folders)
    # ------------------------------------------------------------------
    def _build_watch_tab(self):
        tab = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(tab)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(14)

        lay.addLayout(self._make_page_header(self._t("nav_watch")))

        lbl_sub = QtWidgets.QLabel(self._t("wf_sub"))
        lbl_sub.setObjectName("MutedText")
        lbl_sub.setWordWrap(True)
        lay.addWidget(lbl_sub)

        btn_add = QtWidgets.QPushButton(self._t("wf_add"))
        btn_add.setObjectName("PrimaryBtn")
        btn_add.setCursor(Qt.PointingHandCursor)
        btn_add.clicked.connect(self._open_add_watch_dialog)
        lay.addWidget(btn_add, 0, Qt.AlignLeft)

        scroll = _SmoothScrollArea(self)
        scroll.setWidgetResizable(True)
        cont = QtWidgets.QWidget()
        self._wf_cards_lay = QtWidgets.QVBoxLayout(cont)
        self._wf_cards_lay.setContentsMargins(0, 4, 8, 8)
        self._wf_cards_lay.setSpacing(10)
        scroll.setWidget(cont)
        lay.addWidget(scroll, 1)

        # Hidden backward-compatible widgets kept synced for tests
        self.lst_watch = QtWidgets.QListWidget()
        self.lst_watch.setVisible(False)
        self.ed_wdir = QtWidgets.QLineEdit()
        self.ed_wdir.setVisible(False)
        self.cb_waction = QtWidgets.QComboBox()
        if self._lang == "en":
            self.cb_waction.addItems([
                "img_png (Image -> PNG Lossless)",
                "img_jpg (Image -> JPG 98%)",
                "img_pdf (Image -> Full-Res PDF)",
                "pdf_to_png (PDF -> PNG 300 DPI)",
                "office_pdf (Office -> Lossless PDF)",
                "media_mp4 (Video -> MP4 HQ)",
                "media_mp3 (Media -> MP3 320k)",
            ])
        else:
            self.cb_waction.addItems([
                "img_png (Gambar -> PNG Lossless)",
                "img_jpg (Gambar -> JPG 98%)",
                "img_pdf (Gambar -> PDF Resolusi Penuh)",
                "pdf_to_png (PDF -> PNG 300 DPI)",
                "office_pdf (Office -> PDF Lossless)",
                "media_mp4 (Video -> MP4 HQ)",
                "media_mp3 (Media -> MP3 320k)",
            ])
        self.cb_waction.setVisible(False)

        self.stack.addWidget(tab)
        self._refresh_watch_list()

    def _open_add_watch_dialog(self):
        dlg = QtWidgets.QDialog(self)
        dlg.setWindowTitle(self._t("wf_add").replace("+ ", ""))
        dlg.setMinimumWidth(460)
        dl = QtWidgets.QVBoxLayout(dlg)
        dl.setContentsMargins(20, 18, 20, 18)
        dl.setSpacing(12)

        ed = QtWidgets.QLineEdit()
        ed.setPlaceholderText("C:\\Users\\...\\Downloads")
        btn_b = QtWidgets.QPushButton(self._t("gen_browse"))

        def _pick():
            d = QtWidgets.QFileDialog.getExistingDirectory(dlg, self._t("nav_watch"))
            if d:
                ed.setText(d)

        btn_b.clicked.connect(_pick)
        r1 = QtWidgets.QHBoxLayout()
        r1.addWidget(ed, 1)
        r1.addWidget(btn_b)
        dl.addWidget(QtWidgets.QLabel(ui_text("Folder:", self._lang)))
        dl.addLayout(r1)

        cb = QtWidgets.QComboBox()
        for i in range(self.cb_waction.count()):
            cb.addItem(self.cb_waction.itemText(i))
        dl.addWidget(QtWidgets.QLabel(self._t("wf_action_lbl")))
        dl.addWidget(cb)

        ed_ext = QtWidgets.QLineEdit()
        ed_ext.setPlaceholderText(self._t("wf_ext_ph"))
        dl.addWidget(QtWidgets.QLabel(self._t("wf_ext_lbl")))
        dl.addWidget(ed_ext)

        br = QtWidgets.QHBoxLayout()
        br.addStretch()
        bc = QtWidgets.QPushButton(self._t("th_cancel"))
        bc.clicked.connect(dlg.reject)
        bs = QtWidgets.QPushButton(self._t("th_save"))
        bs.setObjectName("PrimaryBtn")
        bs.clicked.connect(dlg.accept)
        br.addWidget(bc)
        br.addWidget(bs)
        dl.addLayout(br)

        if dlg.exec_() == QtWidgets.QDialog.Accepted:
            d = ed.text().strip()
            if d and os.path.isdir(d):
                aid = cb.currentText().split(" ")[0].strip()
                ext_f = ed_ext.text().strip()
                rules = list(self.cfg.get("watch_folders", []))
                rules.append({"folder": d, "action": aid, "enabled": True, "extensions": ext_f})
                self.cfg["watch_folders"] = rules
                self._refresh_watch_list()
                self.settings_saved.emit(dict(self.cfg))

    def _browse_watch_dir(self):
        d = QtWidgets.QFileDialog.getExistingDirectory(self, self._t("nav_watch"))
        if d:
            self.ed_wdir.setText(d)

    def _refresh_watch_list(self):
        self.lst_watch.clear()
        while self._wf_cards_lay.count():
            it = self._wf_cards_lay.takeAt(0)
            w = it.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()

        rules = self.cfg.get("watch_folders", [])
        if not rules:
            emp = QtWidgets.QLabel(self._t("wf_empty"))
            emp.setObjectName("MutedText")
            self._wf_cards_lay.addWidget(emp)
            self._wf_cards_lay.addStretch()
            return

        for idx, rule in enumerate(rules):
            folder = rule.get("folder", "")
            act = rule.get("action", "")
            enabled = bool(rule.get("enabled", True))
            ext_f = str(rule.get("extensions", "") or "").strip()
            self.lst_watch.addItem("{0}  --->  [{1}]".format(folder, act))
            card = QtWidgets.QFrame()
            card.setObjectName("Card")
            row = QtWidgets.QHBoxLayout(card)
            row.setContentsMargins(18, 14, 18, 14)
            row.setSpacing(12)
            col = QtWidgets.QVBoxLayout()
            col.setSpacing(2)
            lf = QtWidgets.QLabel(folder)
            lf.setFont(QFont("Segoe UI", 9.5, QFont.Bold))
            lf.setWordWrap(True)
            status_txt = self._t("wf_active") if enabled else self._t("wf_paused")
            ext_txt = ext_f if ext_f else self._t("wf_ext_all")
            la = QtWidgets.QLabel("{0}{1}  •  {2}{3}  •  {4}".format(
                self._t("wf_action_prefix"), act, self._t("wf_ext_prefix"), ext_txt, status_txt
            ))
            la.setObjectName("MutedText")
            col.addWidget(lf)
            col.addWidget(la)
            row.addLayout(col, 1)
            sw_rule = ToggleSwitch(self.palette, checked=enabled, show_label=False)
            sw_rule.toggled.connect(lambda chk, i=idx: self._toggle_watch_rule_idx(i, chk))
            row.addWidget(sw_rule)
            btn_rm = QtWidgets.QPushButton(self._t("wf_remove"))
            btn_rm.setObjectName("GhostDangerBtn")
            btn_rm.clicked.connect(lambda _c=False, i=idx: self._del_watch_rule_idx(i))
            row.addWidget(btn_rm)
            self._wf_cards_lay.addWidget(card)
        self._wf_cards_lay.addStretch()

    def _toggle_watch_rule_idx(self, idx, enabled):
        rules = list(self.cfg.get("watch_folders", []))
        if 0 <= idx < len(rules):
            r = dict(rules[idx])
            r["enabled"] = bool(enabled)
            rules[idx] = r
            self.cfg["watch_folders"] = rules
            self._refresh_watch_list()
            self.settings_saved.emit(dict(self.cfg))

    def _add_watch_rule(self):
        d = self.ed_wdir.text().strip()
        if not d or not os.path.isdir(d):
            return
        aid = self.cb_waction.currentText().split(" ")[0].strip()
        rules = list(self.cfg.get("watch_folders", []))
        rules.append({"folder": d, "action": aid, "enabled": True})
        self.cfg["watch_folders"] = rules
        self._refresh_watch_list()
        self.ed_wdir.clear()
        self.settings_saved.emit(dict(self.cfg))

    def _del_watch_rule_idx(self, idx):
        rules = list(self.cfg.get("watch_folders", []))
        if 0 <= idx < len(rules):
            rules.pop(idx)
            self.cfg["watch_folders"] = rules
            self._refresh_watch_list()
            self.settings_saved.emit(dict(self.cfg))

    def _del_watch_rule(self):
        self._del_watch_rule_idx(self.lst_watch.currentRow())

    # ------------------------------------------------------------------
    # PAGE 5: TEMA (Screenshots 2, 3, 4 — 2-column Filee Theme page)
    # ------------------------------------------------------------------
    def _build_theme_page(self):
        tab = QtWidgets.QWidget()
        vlay = QtWidgets.QVBoxLayout(tab)
        vlay.setContentsMargins(0, 0, 0, 0)
        vlay.setSpacing(12)
        vlay.addLayout(self._make_page_header(self._t("nav_theme")))

        scroll = _SmoothScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        cont = QtWidgets.QWidget()
        two_col = QtWidgets.QHBoxLayout(cont)
        two_col.setContentsMargins(0, 2, 8, 12)
        two_col.setSpacing(14)

        # === LEFT COLUMN ===
        left_col = QtWidgets.QVBoxLayout()
        left_col.setSpacing(14)

        # Card 1: Theme style (palettes)
        card_style = QtWidgets.QFrame()
        card_style.setObjectName("Card")
        st_lay = QtWidgets.QVBoxLayout(card_style)
        st_lay.setContentsMargins(18, 16, 18, 16)
        st_lay.setSpacing(10)
        lbl_st = QtWidgets.QLabel(self._t("th_style"))
        lbl_st.setObjectName("MutedText")
        st_lay.addWidget(lbl_st)

        themes_dir = get_resource_path(os.path.join("assets", "themes"))
        themes = sorted([f for f in os.listdir(themes_dir) if f.endswith(".json")]) if os.path.isdir(themes_dir) else ["filee_soft.json"]
        if "filee_soft.json" in themes:
            themes.remove("filee_soft.json")
            themes.insert(0, "filee_soft.json")

        grid = QtWidgets.QGridLayout()
        grid.setSpacing(8)
        for idx, fname in enumerate(themes):
            t_info = _THEME_LABELS.get(fname, (fname.replace(".json", "").title(), "Tema warna kustom Filee", "Custom Filee color theme"))
            title = t_info[0]
            desc = t_info[2] if self._lang == "en" else t_info[1]
            b = QtWidgets.QPushButton("{0}\n{1}".format(title, desc))
            b.setObjectName("ChoiceCard")
            b.setAutoDefault(False)
            b.setDefault(False)
            b.setFocusPolicy(Qt.NoFocus)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _c=False, fn=fname: self._select_theme(fn))
            self._theme_cards[fname] = b
            grid.addWidget(b, idx // 2, idx % 2)
        st_lay.addLayout(grid)
        left_col.addWidget(card_style)

        # Card 2: Appearance (Light / Dark pills)
        card_app = QtWidgets.QFrame()
        card_app.setObjectName("Card")
        ap_lay = QtWidgets.QVBoxLayout(card_app)
        ap_lay.setContentsMargins(18, 16, 18, 16)
        ap_lay.setSpacing(10)
        lbl_ap = QtWidgets.QLabel(self._t("th_appearance"))
        lbl_ap.setObjectName("MutedText")
        ap_lay.addWidget(lbl_ap)

        mode_row = QtWidgets.QHBoxLayout()
        mode_row.setSpacing(10)
        for m_key, m_lbl, ic_name in [
            ("light", self._t("th_light"), "theme_light"),
            ("dark", self._t("th_dark"), "theme_dark"),
        ]:
            b = QtWidgets.QPushButton("  " + m_lbl)
            b.setObjectName("ChoiceCard")
            b.setAutoDefault(False)
            b.setDefault(False)
            b.setFocusPolicy(Qt.NoFocus)
            b.setIconSize(QtCore.QSize(17, 17))
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _c=False, mk=m_key: self._select_mode(mk))
            self._mode_cards[m_key] = (b, ic_name)
            mode_row.addWidget(b, 1)
        ap_lay.addLayout(mode_row)
        left_col.addWidget(card_app)

        # Card 3: Accent colour (Vibrant swatches + Custom Hex + Pastel presets)
        card_acc = QtWidgets.QFrame()
        card_acc.setObjectName("Card")
        acc_lay = QtWidgets.QVBoxLayout(card_acc)
        acc_lay.setContentsMargins(18, 16, 18, 16)
        acc_lay.setSpacing(12)
        lbl_acc = QtWidgets.QLabel(self._t("th_accent"))
        lbl_acc.setObjectName("MutedText")
        acc_lay.addWidget(lbl_acc)

        lbl_vib = QtWidgets.QLabel(self._t("th_vibrant"))
        lbl_vib.setFont(QFont("Segoe UI", 9, QFont.Bold))
        acc_lay.addWidget(lbl_vib)

        swatch_row = QtWidgets.QHBoxLayout()
        swatch_row.setSpacing(8)
        accent_presets = [
            ("#7F77DD", "Filee Violet"),
            ("#10B981", "Emerald"),
            ("#E25B2A", "Coral"),
            ("#3B82F6", "Blue"),
            ("#D9468F", "Berry"),
            ("#C88A1E", "Amber"),
            ("#65A30D", "Lime"),
            ("#71717A", "Slate"),
        ]
        for hex_col, tip in accent_presets:
            sw = QtWidgets.QPushButton("")
            sw.setFixedSize(30, 30)
            sw.setAutoDefault(False)
            sw.setFocusPolicy(Qt.NoFocus)
            sw.setToolTip("{0} ({1})".format(tip, hex_col))
            sw.setCursor(Qt.PointingHandCursor)
            sw.clicked.connect(lambda _c=False, hc=hex_col: self._select_accent(hc))
            self._accent_swatches[hex_col.upper()] = sw
            swatch_row.addWidget(sw)
        swatch_row.addStretch()
        acc_lay.addLayout(swatch_row)

        # Custom hex picker row
        cust_row = QtWidgets.QHBoxLayout()
        cust_row.setSpacing(8)
        lbl_cust = QtWidgets.QLabel(self._t("th_custom"))
        lbl_cust.setObjectName("MutedText")
        self._btn_acc_swatch_pick = QtWidgets.QPushButton("")
        self._btn_acc_swatch_pick.setFixedSize(56, 30)
        self._btn_acc_swatch_pick.setCursor(Qt.PointingHandCursor)
        self._btn_acc_swatch_pick.clicked.connect(self._pick_custom_accent)
        self._ed_acc_hex = QtWidgets.QLineEdit((self._custom_accent or self.palette.get("accent", "#7F77DD")).upper())
        self._ed_acc_hex.setFixedWidth(106)
        self._ed_acc_hex.returnPressed.connect(self._apply_hex_input)
        self._ed_acc_hex.editingFinished.connect(self._apply_hex_input)
        btn_reset_acc = QtWidgets.QPushButton(self._t("th_reset"))
        btn_reset_acc.clicked.connect(lambda: self._select_accent(""))
        cust_row.addWidget(lbl_cust)
        cust_row.addWidget(self._btn_acc_swatch_pick)
        cust_row.addWidget(self._ed_acc_hex)
        cust_row.addWidget(btn_reset_acc)
        cust_row.addStretch()
        acc_lay.addLayout(cust_row)

        lbl_pas = QtWidgets.QLabel(self._t("th_pastel"))
        lbl_pas.setFont(QFont("Segoe UI", 9, QFont.Bold))
        acc_lay.addWidget(lbl_pas)

        pastel_grid = QtWidgets.QGridLayout()
        pastel_grid.setSpacing(8)
        pastel_items = [
            ("Monochrome", "#D6D3CB"),
            ("Lavender", "#B4A7F5"),
            ("Peach", "#F2A295"),
            ("Mint", "#8CD9B8"),
            ("Rose", "#F29CB8"),
            ("Sky", "#8BB9F5"),
            ("Amber", "#EDB972"),
            ("Sage", "#9AC98C"),
        ]
        for pi, (pname, phex) in enumerate(pastel_items):
            pb = QtWidgets.QPushButton("  " + pname)
            pb.setCursor(Qt.PointingHandCursor)
            pb.setFixedHeight(32)
            dot_pm = QtGui.QPixmap(12, 12)
            dot_pm.fill(Qt.transparent)
            dp = QtGui.QPainter(dot_pm)
            dp.setRenderHint(QtGui.QPainter.Antialiasing, True)
            dp.setPen(Qt.NoPen)
            dp.setBrush(QtGui.QColor(phex))
            dp.drawEllipse(1, 1, 10, 10)
            dp.end()
            pb.setIcon(QtGui.QIcon(dot_pm))
            pb.setIconSize(QtCore.QSize(12, 12))
            pb.clicked.connect(lambda _c=False, hc=phex: self._select_accent(hc))
            self._pastel_btns[phex.upper()] = pb
            pastel_grid.addWidget(pb, pi // 2, pi % 2)
        acc_lay.addLayout(pastel_grid)
        left_col.addWidget(card_acc)

        # Card 4: Softness slider (0-22)
        card_soft = QtWidgets.QFrame()
        card_soft.setObjectName("Card")
        sf_lay = QtWidgets.QVBoxLayout(card_soft)
        sf_lay.setContentsMargins(18, 14, 18, 14)
        sf_lay.setSpacing(10)
        sf_hdr = QtWidgets.QHBoxLayout()
        lbl_sf = QtWidgets.QLabel(self._t("th_softness"))
        lbl_sf.setObjectName("MutedText")
        self._lbl_soft_val = QtWidgets.QLabel(str(int(self.cfg.get("corner_radius", 14))))
        self._lbl_soft_val.setFont(QFont("Segoe UI", 9.5, QFont.Bold))
        sf_hdr.addWidget(lbl_sf)
        sf_hdr.addStretch()
        sf_hdr.addWidget(self._lbl_soft_val)
        sf_lay.addLayout(sf_hdr)
        self._sl_soft = QtWidgets.QSlider(Qt.Horizontal)
        self._sl_soft.setRange(0, 22)
        self._sl_soft.setValue(int(self.cfg.get("corner_radius", 14)))
        self._sl_soft.valueChanged.connect(self._on_softness_slider)
        sf_lay.addWidget(self._sl_soft)
        left_col.addWidget(card_soft)

        # Card 5: Donut toolbar opacity slider (40-100%)
        card_op = QtWidgets.QFrame()
        card_op.setObjectName("Card")
        op_lay = QtWidgets.QVBoxLayout(card_op)
        op_lay.setContentsMargins(18, 14, 18, 14)
        op_lay.setSpacing(10)
        op_hdr = QtWidgets.QHBoxLayout()
        lbl_op = QtWidgets.QLabel(self._t("th_opacity"))
        lbl_op.setObjectName("MutedText")
        self._lbl_op_val = QtWidgets.QLabel("{0}%".format(int(self.cfg.get("donut_slice_opacity", 95))))
        self._lbl_op_val.setFont(QFont("Segoe UI", 9.5, QFont.Bold))
        op_hdr.addWidget(lbl_op)
        op_hdr.addStretch()
        op_hdr.addWidget(self._lbl_op_val)
        op_lay.addLayout(op_hdr)
        self._sl_opacity = QtWidgets.QSlider(Qt.Horizontal)
        self._sl_opacity.setRange(40, 100)
        self._sl_opacity.setValue(int(self.cfg.get("donut_slice_opacity", 95)))
        self._sl_opacity.valueChanged.connect(self._on_opacity_slider)
        op_lay.addWidget(self._sl_opacity)
        left_col.addWidget(card_op)

        # Card 6: Progress ring (Arc vs Ticks — Screenshot 4)
        card_ring = QtWidgets.QFrame()
        card_ring.setObjectName("Card")
        rg_lay = QtWidgets.QVBoxLayout(card_ring)
        rg_lay.setContentsMargins(18, 16, 18, 16)
        rg_lay.setSpacing(10)
        lbl_rg = QtWidgets.QLabel(self._t("th_ring"))
        lbl_rg.setObjectName("MutedText")
        rg_lay.addWidget(lbl_rg)

        rg_row = QtWidgets.QHBoxLayout()
        rg_row.setSpacing(10)
        for rkey, rlbl in [("arc", "Arc"), ("ticks", "Ticks")]:
            rc = _ProgressRingPreviewCard(rkey, rlbl, self.palette, selected=(self._progress_ring_style == rkey))
            rc.clicked.connect(self._select_ring_style)
            self._ring_cards[rkey] = rc
            rg_row.addWidget(rc, 1)
        rg_lay.addLayout(rg_row)

        lbl_rg_sub = QtWidgets.QLabel(self._t("th_ring_sub"))
        lbl_rg_sub.setObjectName("MutedText")
        lbl_rg_sub.setWordWrap(True)
        rg_lay.addWidget(lbl_rg_sub)
        left_col.addWidget(card_ring)
        left_col.addStretch()
        two_col.addLayout(left_col, 3)

        # === RIGHT COLUMN: Preview + Display ===
        right_col = QtWidgets.QVBoxLayout()
        right_col.setSpacing(14)

        card_prev = QtWidgets.QFrame()
        card_prev.setObjectName("Card")
        pv_lay = QtWidgets.QVBoxLayout(card_prev)
        pv_lay.setContentsMargins(18, 16, 18, 16)
        pv_lay.setSpacing(12)
        lbl_pv = QtWidgets.QLabel(self._t("th_preview"))
        lbl_pv.setObjectName("MutedText")
        pv_lay.addWidget(lbl_pv)

        self._theme_donut_preview = _ThemeDonutPreviewCard(self.palette, int(self.cfg.get("donut_slice_opacity", 95)))
        self._theme_donut_preview.set_animations_enabled(True, bool(self.cfg.get("reduce_animations", False)))
        pv_lay.addWidget(self._theme_donut_preview)

        pv_btns = QtWidgets.QHBoxLayout()
        pv_btns.setSpacing(10)
        pv_btns.addStretch()
        b_pv_save = QtWidgets.QPushButton(self._t("th_save"))
        b_pv_save.setObjectName("PrimaryBtn")
        b_pv_save.setAutoDefault(False)
        b_pv_save.setFocusPolicy(Qt.NoFocus)
        b_pv_save.setCursor(Qt.PointingHandCursor)
        b_pv_save.clicked.connect(self._on_preview_save_clicked)
        b_pv_cancel = QtWidgets.QPushButton(self._t("th_cancel"))
        b_pv_cancel.setAutoDefault(False)
        b_pv_cancel.setFocusPolicy(Qt.NoFocus)
        b_pv_cancel.setCursor(Qt.PointingHandCursor)
        b_pv_cancel.clicked.connect(self._on_preview_cancel_clicked)
        pv_btns.addWidget(b_pv_save)
        pv_btns.addWidget(b_pv_cancel)
        pv_btns.addStretch()
        pv_lay.addLayout(pv_btns)

        pv_sw_row = QtWidgets.QHBoxLayout()
        pv_sw_row.setSpacing(8)
        pv_sw_row.addStretch()
        lbl_pv_anim = QtWidgets.QLabel(self._t("th_preview_anim"))
        lbl_pv_anim.setObjectName("MutedText")
        self._demo_anim_sw = ToggleSwitch(not bool(self.cfg.get("reduce_animations", False)), self.palette)
        self._toggle_switches.append(self._demo_anim_sw)
        self._demo_anim_sw.toggled.connect(self._on_preview_anim_toggled)
        pv_sw_row.addWidget(lbl_pv_anim)
        pv_sw_row.addWidget(self._demo_anim_sw)
        pv_sw_row.addStretch()
        pv_lay.addLayout(pv_sw_row)
        right_col.addWidget(card_prev)

        # Card Display: Reduce animations + Window size (- 100% + Reset)
        card_disp = QtWidgets.QFrame()
        card_disp.setObjectName("Card")
        ds_lay = QtWidgets.QVBoxLayout(card_disp)
        ds_lay.setContentsMargins(18, 16, 18, 16)
        ds_lay.setSpacing(14)
        lbl_ds = QtWidgets.QLabel(self._t("th_display"))
        lbl_ds.setObjectName("MutedText")
        ds_lay.addWidget(lbl_ds)

        ra_row = QtWidgets.QHBoxLayout()
        ra_col = QtWidgets.QVBoxLayout()
        ra_col.setSpacing(2)
        ra_t = QtWidgets.QLabel(self._t("th_reduce_anim"))
        ra_t.setFont(QFont("Segoe UI", 9.5, QFont.Bold))
        ra_d = QtWidgets.QLabel(self._t("th_reduce_anim_sub"))
        ra_d.setObjectName("MutedText")
        ra_d.setWordWrap(True)
        ra_col.addWidget(ra_t)
        ra_col.addWidget(ra_d)
        self.chk_reduce_anim = ToggleSwitch(bool(self.cfg.get("reduce_animations", False)), self.palette)
        self._toggle_switches.append(self.chk_reduce_anim)
        self.chk_reduce_anim.toggled.connect(self._on_reduce_anim_toggled)
        ra_row.addLayout(ra_col, 1)
        ra_row.addWidget(self.chk_reduce_anim, 0, Qt.AlignVCenter)
        ds_lay.addLayout(ra_row)

        lbl_ws = QtWidgets.QLabel(self._t("th_win_size"))
        lbl_ws.setFont(QFont("Segoe UI", 9.5, QFont.Bold))
        ds_lay.addWidget(lbl_ws)

        ws_row = QtWidgets.QHBoxLayout()
        ws_row.setSpacing(10)
        btn_sc_dec = QtWidgets.QPushButton("−")
        btn_sc_dec.setProperty("compact", True)
        btn_sc_dec.setAccessibleName("Decrease UI scale" if self._lang == "en" else "Kecilkan skala antarmuka")
        btn_sc_dec.clicked.connect(lambda: self._adjust_ui_scale(-10))
        self._lbl_scale_val = QtWidgets.QLabel("{0}%".format(self._ui_scale))
        self._lbl_scale_val.setFont(QFont("Segoe UI", 10, QFont.Bold))
        self._lbl_scale_val.setAlignment(Qt.AlignCenter)
        self._lbl_scale_val.setMinimumWidth(48)
        btn_sc_inc = QtWidgets.QPushButton("+")
        btn_sc_inc.setProperty("compact", True)
        btn_sc_inc.setAccessibleName("Increase UI scale" if self._lang == "en" else "Besarkan skala antarmuka")
        btn_sc_inc.clicked.connect(lambda: self._adjust_ui_scale(10))
        btn_sc_rst = QtWidgets.QPushButton(self._t("th_reset"))
        btn_sc_rst.clicked.connect(lambda: self._set_ui_scale(100))
        ws_row.addWidget(btn_sc_dec)
        ws_row.addWidget(self._lbl_scale_val)
        ws_row.addWidget(btn_sc_inc)
        ws_row.addStretch()
        ws_row.addWidget(btn_sc_rst)
        ds_lay.addLayout(ws_row)

        lbl_ws_d = QtWidgets.QLabel(self._t("th_win_size_sub"))
        lbl_ws_d.setObjectName("MutedText")
        lbl_ws_d.setWordWrap(True)
        ds_lay.addWidget(lbl_ws_d)
        right_col.addWidget(card_disp)
        right_col.addStretch()
        two_col.addLayout(right_col, 2)

        # Hidden backward-compatible spinbox & combos kept synced
        self.sp_corner_radius = QtWidgets.QSpinBox()
        self.sp_corner_radius.setRange(0, 22)
        self.sp_corner_radius.setValue(int(self.cfg.get("corner_radius", 14)))
        self.sp_corner_radius.setVisible(False)
        self.cb_theme = QtWidgets.QComboBox()
        self.cb_theme.addItems(themes)
        if self.cfg.get("theme_file") in themes:
            self.cb_theme.setCurrentText(self.cfg["theme_file"])
        self.cb_theme.setVisible(False)
        self.cb_mode = QtWidgets.QComboBox()
        self.cb_mode.addItems(["light", "dark"])
        self.cb_mode.setCurrentText(self.cfg.get("theme_mode", "dark"))
        self.cb_mode.setVisible(False)

        scroll.setWidget(cont)
        vlay.addWidget(scroll, 1)
        self._refresh_theme_cards()
        self.stack.addWidget(tab)

    def _on_preview_save_clicked(self):
        if hasattr(self, "_theme_donut_preview"):
            self._theme_donut_preview.trigger_pulse()
        self._save_settings(silent=True)

    def _on_preview_cancel_clicked(self):
        if hasattr(self, "_demo_anim_sw"):
            self._demo_anim_sw.setChecked(not self.chk_reduce_anim.isChecked())

    def _on_preview_anim_toggled(self, checked):
        if hasattr(self, "_theme_donut_preview"):
            self._theme_donut_preview.set_animations_enabled(bool(checked), self.chk_reduce_anim.isChecked())

    def _on_reduce_anim_toggled(self, checked):
        red = bool(checked)
        if hasattr(self, "_theme_donut_preview"):
            en = self._demo_anim_sw.isChecked() if hasattr(self, "_demo_anim_sw") else True
            self._theme_donut_preview.set_animations_enabled(en, red)
        for card in self._ring_cards.values():
            card.set_reduce_anim(red)
        self._save_settings(silent=True)

    def _on_softness_slider(self, val):
        self.sp_corner_radius.setValue(int(val))
        self._lbl_soft_val.setText(str(int(val)))
        if hasattr(self, "_softness_timer"):
            self._softness_timer.start()
        else:
            self._save_settings(silent=True)

    def _on_opacity_slider(self, val):
        self.sp_donut_opacity.setValue(int(val))
        self._lbl_op_val.setText("{0}%".format(int(val)))
        if hasattr(self, "_theme_donut_preview"):
            self._theme_donut_preview.update_state(self.palette, int(val))
        if hasattr(self, "_opacity_timer"):
            self._opacity_timer.start()
        else:
            self._save_settings(silent=True)

    def _select_ring_style(self, rkey):
        self._progress_ring_style = rkey
        for k, card in self._ring_cards.items():
            card.update_state(self.palette, k == rkey)
        self._save_settings(silent=True)

    def _adjust_ui_scale(self, delta):
        self._set_ui_scale(self._ui_scale + delta)

    def _set_ui_scale(self, val):
        self._ui_scale = max(80, min(130, int(val)))
        self._lbl_scale_val.setText("{0}%".format(self._ui_scale))
        self._save_settings(silent=True)

    def _apply_hex_input(self):
        txt = self._ed_acc_hex.text().strip()
        if len(txt) == 7 and txt.startswith("#"):
            try:
                int(txt[1:], 16)
                self._select_accent(txt.upper())
            except Exception:
                pass

    def _select_mode(self, mode_key):
        self.cb_mode.setCurrentText(mode_key)
        self._save_settings(silent=True)

    def _select_theme(self, fname):
        self.cb_theme.setCurrentText(fname)
        self._save_settings(silent=True)

    def _select_accent(self, hex_col):
        self._custom_accent = (hex_col or "").strip()
        self._save_settings(silent=True)

    def _pick_custom_accent(self):
        cur = self._custom_accent or self.palette.get("accent", "#7F77DD")
        col = QtWidgets.QColorDialog.getColor(QtGui.QColor(cur), self, self._t("th_accent"))
        if col.isValid():
            self._select_accent(col.name().upper())

    def _refresh_theme_cards(self):
        cur_m = self.cb_mode.currentText() if hasattr(self, "cb_mode") else self.cfg.get("theme_mode", "dark")
        cur_t = self.cb_theme.currentText() if hasattr(self, "cb_theme") else self.cfg.get("theme_file", "filee_soft.json")
        for m_key, (btn, ic_name) in self._mode_cards.items():
            sel = (m_key == cur_m)
            btn.setProperty("selected", "true" if sel else "false")
            col = self.palette.get("accentStrong", self.palette["accent"]) if sel else self.palette.get("textSecondary", "#6B6A66")
            btn.setIcon(get_svg_icon(ic_name, col, 17))
            btn.style().unpolish(btn)
            btn.style().polish(btn)
        for fname, btn in self._theme_cards.items():
            sel = (fname == cur_t)
            btn.setProperty("selected", "true" if sel else "false")
            btn.style().unpolish(btn)
            btn.style().polish(btn)
        cur_acc = (self._custom_accent or self.palette.get("accent", "#7F77DD")).upper()
        ring_col = self.palette.get("text", "#F1EFE8")
        for hc, sw in self._accent_swatches.items():
            if hc == cur_acc:
                sw.setText("")
                sw.setIcon(get_svg_icon("check", _contrast_text_for(hc), 14))
                sw.setIconSize(QtCore.QSize(14, 14))
                sw.setStyleSheet(
                    "QPushButton {{ background-color: {0}; border: 2px solid {1}; "
                    "border-radius: 15px; min-width: 26px; max-width: 26px; "
                    "min-height: 26px; max-height: 26px; padding: 0px; }}".format(hc, ring_col)
                )
            else:
                sw.setText("")
                sw.setIcon(QtGui.QIcon())
                sw.setStyleSheet(
                    "QPushButton {{ background-color: {0}; border: 1px solid rgba(128,128,128,0.4); "
                    "border-radius: 15px; min-width: 28px; max-width: 28px; "
                    "min-height: 28px; max-height: 28px; padding: 0px; }}".format(hc)
                )
        for phex, pb in self._pastel_btns.items():
            sel = (phex == cur_acc)
            pb.setStyleSheet(
                "QPushButton {{ background-color: {bg}; color: {fg}; border: 1.5px solid {bd}; "
                "border-radius: 15px; text-align: left; padding: 4px 12px; font-weight: {fw}; }}".format(
                    bg=self.palette["accentSoft"] if sel else "transparent",
                    fg=self.palette["text"],
                    bd=self.palette["accent"] if sel else self.palette["border"],
                    fw="bold" if sel else "500",
                )
            )
        if hasattr(self, "_btn_acc_swatch_pick"):
            self._btn_acc_swatch_pick.setStyleSheet(
                "background-color: {0}; border: 1px solid {1}; border-radius: 8px;".format(
                    cur_acc, self.palette.get("border", "#454542")
                )
            )
            self._ed_acc_hex.blockSignals(True)
            self._ed_acc_hex.setText(cur_acc)
            self._ed_acc_hex.blockSignals(False)
        if hasattr(self, "_theme_donut_preview"):
            self._theme_donut_preview.update_state(self.palette, int(self.cfg.get("donut_slice_opacity", 95)))
        for k, card in self._ring_cards.items():
            card.update_state(self.palette, k == self._progress_ring_style)

    # ------------------------------------------------------------------
    # PAGE 6: MESIN (Screenshots 5 & 6 — Conversion engines, real engines only)
    # ------------------------------------------------------------------
    def _build_engines_tab(self):
        tab = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(tab)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)

        top_bar = QtWidgets.QHBoxLayout()
        top_bar.addLayout(self._make_page_header(self._t("eng_title"), self._t("eng_sub")))
        top_bar.addStretch()
        self.btn_recheck_eng = QtWidgets.QPushButton("  " + self._t("eng_recheck"))
        self.btn_recheck_eng.clicked.connect(self.refresh_engines)
        top_bar.addWidget(self.btn_recheck_eng, 0, Qt.AlignTop)
        lay.addLayout(top_bar)

        # Hidden line edits kept synced for _save_settings & compatibility
        self.ed_ffmpeg = QtWidgets.QLineEdit(self.cfg.get("ffmpeg_path", ""))
        self.ed_soffice = QtWidgets.QLineEdit(self.cfg.get("soffice_path", ""))
        self.ed_7z = QtWidgets.QLineEdit(self.cfg.get("sevenzip_path", ""))
        self.ed_rar = QtWidgets.QLineEdit(self.cfg.get("rar_path", ""))
        for ed in (self.ed_ffmpeg, self.ed_soffice, self.ed_7z, self.ed_rar):
            ed.setVisible(False)

        scroll = _SmoothScrollArea(self)
        scroll.setWidgetResizable(True)
        self._eng_cont = QtWidgets.QWidget()
        self.eng_scroll_lay = QtWidgets.QVBoxLayout(self._eng_cont)
        self.eng_scroll_lay.setContentsMargins(0, 2, 10, 16)
        self.eng_scroll_lay.setSpacing(12)

        self.eng_cards_lay = QtWidgets.QVBoxLayout()
        self.eng_cards_lay.setSpacing(10)
        self.eng_scroll_lay.addLayout(self.eng_cards_lay)
        self.eng_scroll_lay.addStretch()

        scroll.setWidget(self._eng_cont)
        lay.addWidget(scroll, 1)

        self.stack.addWidget(tab)

    def _pick_engine_exe(self, edit_widget, file_filter):
        p, _ = QtWidgets.QFileDialog.getOpenFileName(self, self._t("eng_use_copy"), APP_DIR, file_filter)
        if p:
            edit_widget.setText(p)
            self._save_settings(silent=True)
            self.refresh_engines()

    def refresh_engines(self):
        status = get_engine_status(self.cfg)
        self.tbl_eng.setRowCount(len(status))
        while self.eng_cards_lay.count():
            it = self.eng_cards_lay.takeAt(0)
            w = it.widget()
            if w is not None:
                w.hide()
                w.setParent(None)
                w.deleteLater()

        ok_col = self.palette.get("success", "#2ECC71")
        muted_col = self.palette.get("textSecondary", "#AEACA4")
        opt_map = {
            "LibreOffice (Office HQ)": (self.ed_soffice, "soffice.exe (*.exe)"),
            "FFmpeg (Video/Audio)": (self.ed_ffmpeg, "ffmpeg.exe (*.exe)"),
            "7-Zip (Arsip .7z)": (self.ed_7z, "7z.exe (*.exe)"),
            "WinRAR (Buat & Ekstrak RAR)": (self.ed_rar, "Rar.exe / WinRAR.exe (*.exe)"),
        }
        notes_map = _ENGINE_NOTES_EN if self._lang == "en" else _ENGINE_NOTES
        disp_map = _ENGINE_DISPLAY_EN if self._lang == "en" else {}

        optional_items = []
        builtin_items = []
        for r, (name, ok) in enumerate(status.items()):
            disp_name = disp_map.get(name, name)
            self.tbl_eng.setItem(r, 0, QtWidgets.QTableWidgetItem(disp_name))
            self.tbl_eng.setItem(r, 1, QtWidgets.QTableWidgetItem(self._t("eng_ready") if ok else self._t("eng_not_inst")))
            self.tbl_eng.setItem(r, 2, QtWidgets.QTableWidgetItem(notes_map.get(name, "")))
            if name in opt_map:
                optional_items.append((name, disp_name, ok))
            else:
                builtin_items.append((name, disp_name, ok))

        # Section 1: Optional engines
        lbl_opt = QtWidgets.QLabel(self._t("eng_opt_title"))
        lbl_opt.setObjectName("SectionTitle")
        lbl_opt_d = QtWidgets.QLabel(self._t("eng_opt_sub"))
        lbl_opt_d.setObjectName("MutedText")
        lbl_opt_d.setWordWrap(True)
        self.eng_cards_lay.addWidget(lbl_opt)
        self.eng_cards_lay.addWidget(lbl_opt_d)

        for name, disp_name, ok in optional_items:
            ed_w, ffilt = opt_map[name]
            card = QtWidgets.QFrame()
            card.setObjectName("Card")
            card.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Minimum)
            card.setMinimumHeight(74)
            crow = QtWidgets.QHBoxLayout(card)
            crow.setContentsMargins(18, 14, 18, 14)
            crow.setSpacing(14)

            col = QtWidgets.QVBoxLayout()
            col.setSpacing(4)
            tline = QtWidgets.QHBoxLayout()
            tline.setSpacing(8)
            lbl_n = QtWidgets.QLabel(disp_name)
            lbl_n.setFont(QFont("Segoe UI", 10, QFont.Bold))
            pill = QtWidgets.QLabel(self._t("eng_ready") if ok else self._t("eng_not_inst"))
            pill.setStyleSheet(
                "background-color: {bg}; color: {fg}; border-radius: 8px; "
                "padding: 2px 9px; font-weight: bold; font-size: 8pt;".format(
                    bg="rgba(46, 204, 113, 0.16)" if ok else self.palette.get("surfaceAlt", "#31312E"),
                    fg=ok_col if ok else muted_col,
                )
            )
            tline.addWidget(lbl_n)
            tline.addWidget(pill)
            tline.addStretch()
            col.addLayout(tline)

            desc_txt = notes_map.get(name, "")
            if ed_w.text().strip():
                desc_txt += "\nPath: " + ed_w.text().strip()
            lbl_d = QtWidgets.QLabel(desc_txt)
            lbl_d.setObjectName("MutedText")
            lbl_d.setWordWrap(True)
            col.addWidget(lbl_d)
            crow.addLayout(col, 1)

            btn_pick = QtWidgets.QPushButton(self._t("eng_use_copy"))
            btn_pick.setAutoDefault(False)
            btn_pick.setCursor(Qt.PointingHandCursor)
            btn_pick.clicked.connect(lambda _c=False, e=ed_w, f=ffilt: self._pick_engine_exe(e, f))
            crow.addWidget(btn_pick, 0, Qt.AlignVCenter)
            self.eng_cards_lay.addWidget(card)

        # Section 2: All built-in engines
        lbl_all = QtWidgets.QLabel(self._t("eng_all_title"))
        lbl_all.setObjectName("SectionTitle")
        lbl_all.setContentsMargins(0, 8, 0, 0)
        lbl_all_d = QtWidgets.QLabel(self._t("eng_all_sub"))
        lbl_all_d.setObjectName("MutedText")
        self.eng_cards_lay.addWidget(lbl_all)
        self.eng_cards_lay.addWidget(lbl_all_d)

        for name, disp_name, ok in builtin_items:
            card = QtWidgets.QFrame()
            card.setObjectName("Card")
            card.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Minimum)
            card.setMinimumHeight(66)
            crow = QtWidgets.QHBoxLayout(card)
            crow.setContentsMargins(16, 12, 16, 12)
            crow.setSpacing(12)

            dot = QtWidgets.QLabel()
            dot.setFixedSize(10, 10)
            dot.setStyleSheet("background-color: {0}; border-radius: 5px;".format(ok_col if ok else muted_col))
            crow.addWidget(dot, 0, Qt.AlignVCenter)

            col = QtWidgets.QVBoxLayout()
            col.setSpacing(3)
            tline = QtWidgets.QHBoxLayout()
            tline.setSpacing(8)
            lbl_n = QtWidgets.QLabel(disp_name)
            lbl_n.setFont(QFont("Segoe UI", 9.5, QFont.Bold))
            pill = QtWidgets.QLabel(self._t("eng_ready") if ok else self._t("eng_not_inst"))
            pill.setStyleSheet(
                "background-color: {bg}; color: {fg}; border-radius: 8px; "
                "padding: 2px 9px; font-weight: bold; font-size: 8pt;".format(
                    bg="rgba(46, 204, 113, 0.16)" if ok else self.palette.get("surfaceAlt", "#31312E"),
                    fg=ok_col if ok else muted_col,
                )
            )
            tline.addWidget(lbl_n)
            tline.addWidget(pill)
            tline.addStretch()
            col.addLayout(tline)

            lbl_d = QtWidgets.QLabel(notes_map.get(name, ""))
            lbl_d.setObjectName("MutedText")
            lbl_d.setWordWrap(True)
            col.addWidget(lbl_d)
            crow.addLayout(col, 1)
            self.eng_cards_lay.addWidget(card)
        if hasattr(self, "_eng_cont"):
            self._eng_cont.updateGeometry()
            self._eng_cont.adjustSize()

    # ------------------------------------------------------------------
    # PAGE 7: TENTANG (AboutPage.axaml)
    # ------------------------------------------------------------------
    def _build_about_page(self):
        tab = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(tab)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(14)
        lay.addLayout(self._make_page_header(self._t("about_title")))

        card = QtWidgets.QFrame()
        card.setObjectName("Card")
        c_lay = QtWidgets.QVBoxLayout(card)
        c_lay.setContentsMargins(22, 20, 22, 20)
        c_lay.setSpacing(12)

        hrow = QtWidgets.QHBoxLayout()
        hrow.setSpacing(16)
        lg = QtWidgets.QLabel()
        png_p = get_resource_path(os.path.join("assets", "filee.png"))
        if os.path.exists(png_p):
            lg.setPixmap(QPixmap(png_p).scaled(64, 64, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        hrow.addWidget(lg, 0, Qt.AlignTop)

        tcol = QtWidgets.QVBoxLayout()
        tcol.setSpacing(4)
        title_line = QtWidgets.QHBoxLayout()
        title_line.setSpacing(8)
        t1 = QtWidgets.QLabel("Filee Classic")
        t1.setFont(QFont("Segoe UI", 15, QFont.Bold))
        self._lbl_about_ver = QtWidgets.QLabel("v" + APP_VERSION)
        self._lbl_about_ver.setStyleSheet(
            "background-color: {accentSoft}; color: {accent}; border-radius: 8px; "
            "padding: 2px 9px; font-weight: bold; font-size: 8.5pt;".format(**self.palette)
        )
        title_line.addWidget(t1)
        title_line.addWidget(self._lbl_about_ver, 0, Qt.AlignVCenter)
        title_line.addStretch()
        tcol.addLayout(title_line)

        t2 = QtWidgets.QLabel(self._t("about_tagline"))
        t2.setObjectName("MutedText")
        t2.setWordWrap(True)
        tcol.addWidget(t2)
        hrow.addLayout(tcol, 1)
        c_lay.addLayout(hrow)

        ref = QtWidgets.QLabel(self._t("about_desc"))
        ref.setWordWrap(True)
        c_lay.addWidget(ref)

        update_row = QtWidgets.QHBoxLayout()
        update_row.setSpacing(10)
        self.btn_update_check = QtWidgets.QPushButton(self._t("about_update_check"))
        self.btn_update_check.setCursor(Qt.PointingHandCursor)
        self.btn_update_check.clicked.connect(self._check_for_updates)
        update_row.addWidget(self.btn_update_check, 0)
        self._lbl_update_status = QtWidgets.QLabel("")
        self._lbl_update_status.setObjectName("MutedText")
        self._lbl_update_status.setWordWrap(True)
        update_row.addWidget(self._lbl_update_status, 1)
        c_lay.addLayout(update_row)
        lay.addWidget(card)

        card_spec = QtWidgets.QFrame()
        card_spec.setObjectName("Card")
        s_lay = QtWidgets.QVBoxLayout(card_spec)
        s_lay.setContentsMargins(20, 16, 20, 16)
        s_lay.setSpacing(8)
        lbl_s = QtWidgets.QLabel(self._t("about_info"))
        lbl_s.setObjectName("SectionTitle")
        s_lay.addWidget(lbl_s)

        info_form = QtWidgets.QFormLayout()
        info_form.setSpacing(6)
        for k_txt, v_txt in [
            (self._t("about_target_k"), self._t("about_target_v")),
            (self._t("about_mode_k"), self._t("about_mode_v")),
            (self._t("about_feat_k"), self._t("about_feat_v")),
        ]:
            v_lbl = QtWidgets.QLabel(v_txt)
            v_lbl.setWordWrap(True)
            info_form.addRow(k_txt, v_lbl)
        s_lay.addLayout(info_form)
        lay.addWidget(card_spec)

        lay.addStretch()
        self.stack.addWidget(tab)

    def _check_for_updates(self):
        if getattr(self, "_update_worker", None) is not None and self._update_worker.isRunning():
            return
        repo = str(self.cfg.get("update_github_repo", GITHUB_REPOSITORY) or "").strip()
        if not repo:
            repo, accepted = QtWidgets.QInputDialog.getText(
                self,
                self._t("about_update_repo_title"),
                self._t("about_update_repo_prompt"),
                QtWidgets.QLineEdit.Normal,
                "",
            )
            if not accepted:
                return
            repo = str(repo or "").strip()
            if not repo:
                QtWidgets.QMessageBox.warning(
                    self, self._t("about_update_repo_title"), self._t("about_update_error").format("repository kosong")
                )
                return
            if not is_valid_repository(repo):
                QtWidgets.QMessageBox.warning(
                    self,
                    self._t("about_update_repo_title"),
                    self._t("about_update_error").format("gunakan format pemilik/nama-repo"),
                )
                return
            self.cfg["update_github_repo"] = repo
            self.settings_saved.emit(dict(self.cfg))

        self.btn_update_check.setEnabled(False)
        self.btn_update_check.setText(self._t("about_update_checking"))
        self._lbl_update_status.setText("")
        self._update_worker = UpdateCheckWorker(repo, self)
        self._update_worker.completed.connect(self._on_update_check_complete)
        self._update_worker.failed.connect(self._on_update_check_failed)
        self._update_worker.start()

    def _finish_update_check(self):
        self.btn_update_check.setEnabled(True)
        self.btn_update_check.setText(self._t("about_update_check"))

    def _on_update_check_complete(self, release):
        self._finish_update_check()
        version = release.get("version", "")
        try:
            is_newer = compare_versions(version, APP_VERSION) > 0
        except ValueError:
            self._on_update_check_failed(self._t("about_update_error").format("versi rilis tidak valid"))
            return
        if not is_newer:
            self._lbl_update_status.setText(self._t("about_update_current"))
            QtWidgets.QMessageBox.information(self, self._t("about_update_check"), self._t("about_update_current"))
            return
        self._lbl_update_status.setText(self._t("about_update_ready").format(version))
        setup_url = str(release.get("setup_url") or "")
        if not setup_url:
            QtWidgets.QMessageBox.information(
                self,
                self._t("about_update_available_title"),
                self._t("about_update_no_asset").format(version),
            )
            return
        box = QtWidgets.QMessageBox(self)
        box.setWindowTitle(self._t("about_update_available_title"))
        box.setText(self._t("about_update_available").format(version))
        download_btn = box.addButton(self._t("about_update_download"), QtWidgets.QMessageBox.AcceptRole)
        box.addButton(self._t("th_cancel"), QtWidgets.QMessageBox.RejectRole)
        box.exec_()
        if box.clickedButton() == download_btn:
            QtGui.QDesktopServices.openUrl(QtCore.QUrl(setup_url))

    def _on_update_check_failed(self, message):
        self._finish_update_check()
        display = self._t("about_update_error").format(message)
        self._lbl_update_status.setText(display)
        QtWidgets.QMessageBox.warning(self, self._t("about_update_check"), display)

    # ------------------------------------------------------------------
    # HELPERS & SAVE
    # ------------------------------------------------------------------
    def _refresh_reg_btn(self):
        installed = is_context_menu_installed()
        if installed:
            self.btn_reg.setText(self._t("gen_ctx_rm"))
        else:
            self.btn_reg.setText(self._t("gen_ctx_add"))
        if hasattr(self, "chk_ctx_menu"):
            self.chk_ctx_menu.blockSignals(True)
            self.chk_ctx_menu.setChecked(installed)
            self.chk_ctx_menu.blockSignals(False)
        if hasattr(self, "_lbl_ctx_note"):
            self._lbl_ctx_note.setText(
                self._t("gen_ctx_on") if installed else self._t("gen_ctx_off")
            )

    def _toggle_reg(self):
        try:
            if is_context_menu_installed():
                uninstall_context_menu()
            else:
                install_context_menu()
            self._refresh_reg_btn()
        except Exception as e:
            QtWidgets.QMessageBox.warning(self, "Registry", str(e))

    def _export_reg(self):
        try:
            in_reg, _ = export_portable_reg_files()
            QtWidgets.QMessageBox.information(self, self._t("gen_export_reg"), self._t("msg_reg_ok") + in_reg)
        except Exception as e:
            QtWidgets.QMessageBox.warning(self, self._t("gen_export_reg"), str(e))

    def _open_filee_connect(self):
        from .tools_ui import FileeConnectDialog
        files, _ = QtWidgets.QFileDialog.getOpenFileNames(
            self, self._t("dlg_qr_pick")
        )
        if files:
            dlg = FileeConnectDialog(files, self)
            dlg.exec_()

    def _open_preset_editor(self):
        from .tools_ui import PresetEditorDialog
        dlg = PresetEditorDialog(preset_actions_for_language(self._lang), self.cfg.get("disabled_actions", []), self)
        if dlg.exec_() == QtWidgets.QDialog.Accepted:
            self.cfg["disabled_actions"] = dlg.get_disabled_actions()
            self.settings_saved.emit(dict(self.cfg))
            self._show_saved_pill()

    def _add_excluded_app(self):
        nm = self.ed_excl_app.text().strip().lower()
        if not nm:
            return
        cur = [self.lst_excluded.item(i).text() for i in range(self.lst_excluded.count())]
        if nm not in cur:
            self.lst_excluded.addItem(nm)
        self.lst_excluded.setVisible(self.lst_excluded.count() > 0)
        self.ed_excl_app.clear()
        self._save_settings(silent=True)

    def _del_excluded_app(self):
        r = self.lst_excluded.currentRow()
        if r >= 0:
            self.lst_excluded.takeItem(r)
            self.lst_excluded.setVisible(self.lst_excluded.count() > 0)
            self._save_settings(silent=True)

    def _on_custom_hotkey_edited(self, new_hk):
        target = "ctrl" if new_hk.strip().lower() == "ctrl" else "custom"
        idx = self.cb_trigger.findData(target)
        if idx >= 0:
            self.cb_trigger.setCurrentIndex(idx)
        self._save_settings(silent=True)

    def closeEvent(self, event):
        if str(self.cfg.get("close_action", "tray")) == "exit":
            event.accept()
            app = QtWidgets.QApplication.instance()
            if app is not None:
                app.quit()
        else:
            event.ignore()
            self.hide()

    def _open_data_folder(self):
        os.makedirs(DATA_DIR, exist_ok=True)
        os.startfile(DATA_DIR)

    def _export_settings_json(self):
        p, _ = QtWidgets.QFileDialog.getSaveFileName(self, self._t("dlg_export_title"), os.path.join(DATA_DIR, "filee_settings_backup.json"), "JSON (*.json)")
        if not p:
            return
        try:
            with open(p, "w", encoding="utf-8") as f:
                json.dump(self.cfg, f, indent=2, ensure_ascii=False)
            QtWidgets.QMessageBox.information(self, "Filee Classic", self._t("msg_export_ok") + p)
        except Exception as e:
            QtWidgets.QMessageBox.warning(self, self._t("dlg_export_title"), str(e))

    def _import_settings_json(self):
        p, _ = QtWidgets.QFileDialog.getOpenFileName(self, self._t("dlg_import_title"), DATA_DIR, "JSON (*.json)")
        if not p:
            return
        try:
            with open(p, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if not isinstance(loaded, dict):
                QtWidgets.QMessageBox.warning(self, self._t("dlg_import_title"), self._t("msg_import_invalid"))
                return
            sanitized, warnings, ext_paths = validate_and_sanitize_config(loaded, base_cfg=self.cfg)
            if ext_paths:
                lines = "\n".join("• {0}: {1}".format(k, v) for k, v in sorted(ext_paths.items()))
                ans = QtWidgets.QMessageBox.question(
                    self,
                    self._t("dlg_import_title"),
                    self._t("msg_import_ext_q").format(lines),
                    QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No,
                    QtWidgets.QMessageBox.No,
                )
                if ans != QtWidgets.QMessageBox.Yes:
                    for k in ext_paths:
                        sanitized[k] = self.cfg.get(k, "")
            self.cfg = dict(sanitized)
            self.settings_saved.emit(dict(self.cfg))
            msg = self._t("msg_import_ok")
            if warnings:
                msg += self._t("msg_import_warn_note").format(len(warnings))
            QtWidgets.QMessageBox.information(self, "Filee Classic", msg)
        except Exception as e:
            QtWidgets.QMessageBox.warning(self, self._t("dlg_import_title"), str(e))

    def _reset_settings_default(self):
        ans = QtWidgets.QMessageBox.question(
            self, self._t("dlg_reset_title"), self._t("msg_reset_q"),
            QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No
        )
        if ans == QtWidgets.QMessageBox.Yes:
            from .win7_compat import DEFAULT_CONFIG
            self.cfg = dict(DEFAULT_CONFIG)
            self.settings_saved.emit(dict(self.cfg))
            QtWidgets.QMessageBox.information(self, "Filee Classic", self._t("msg_reset_ok"))

    def _save_settings(self, silent=False):
        if hasattr(self, "cb_lang"):
            self.cfg["language"] = self.cb_lang.currentData() or "id"
        if hasattr(self, "chk_show_tray"):
            self.cfg["show_tray_icon"] = self.chk_show_tray.isChecked()
        self.cfg["theme_file"] = self.cb_theme.currentText()
        self.cfg["theme_mode"] = self.cb_mode.currentText()
        self.cfg["custom_accent"] = self._custom_accent
        self.cfg["corner_radius"] = self.sp_corner_radius.value()
        self.cfg["progress_ring_style"] = self._progress_ring_style
        self.cfg["ui_scale"] = self._ui_scale
        self.cfg["nav_collapsed"] = self._nav_collapsed
        self.cfg["reduce_animations"] = self.chk_reduce_anim.isChecked()
        if hasattr(self, "_drag_mod_btns"):
            self.cfg["drag_modifiers"] = [nm for nm, b in self._drag_mod_btns.items() if b.isChecked()] or ["Ctrl"]
        if hasattr(self, "_cb_mouse1"):
            self.cfg["drag_mouse_button"] = self._cb_mouse1.currentData() or "left"
        self.cfg["close_action"] = self.cb_close_action.currentData() or "tray"
        self.cfg["keep_file_dates"] = self.chk_keep_dates.isChecked()
        self.cfg["no_history"] = self.chk_no_history.isChecked()
        self.cfg["history_limit"] = self.sp_history_limit.value()
        self.cfg["trigger_modifier"] = self.cb_trigger.currentData() or "ctrl"
        is_hold_mode = hasattr(self, "_cb_gest1") and self._cb_gest1.currentData() == "hold"
        card2_on = self.chk_ctrl.isChecked()
        self.cfg["ctrl_drag_enabled"] = card2_on and (not is_hold_mode)
        self.cfg["ctrl_hold_enabled"] = card2_on and is_hold_mode
        if hasattr(self, "_cb_act_pt"):
            self.cfg["chord_scope"] = self._cb_act_pt.currentData() or "explorer"
        if hasattr(self, "_cb_face_pt"):
            self.cfg["chord_open_face"] = self._cb_face_pt.currentData() or "front"
        if hasattr(self, "_cb_act_d"):
            self.cfg["drag_scope"] = self._cb_act_d.currentData() or "explorer"
        if hasattr(self, "_cb_face1"):
            self.cfg["drag_open_face"] = self._cb_face1.currentData() or "front"
        self.cfg["allow_late_modifier"] = self.chk_late_modifier.isChecked()
        self.cfg["flip_with_wheel"] = self.chk_flip_wheel.isChecked()
        if hasattr(self, "_flip_key"):
            self.cfg["flip_key"] = self._flip_key
        self.cfg["excluded_apps"] = [self.lst_excluded.item(i).text() for i in range(self.lst_excluded.count())]
        self.cfg["ctrl_hold_ms"] = self.sp_hold_ms.value()
        self.cfg["key_chord_enabled"] = self.chk_chord.isChecked()
        hk_str = self.ed_hotkey.hotkey_text().strip()
        self.cfg["custom_hotkey"] = hk_str or "Ctrl"
        self.cfg["show_floating_badge"] = self.chk_badge.isChecked()
        self.cfg["donut_outer_radius"] = self.sp_donut_size.value()
        self.cfg["donut_hole_ratio"] = self.sp_donut_hole.value()
        self.cfg["donut_slice_opacity"] = self.sp_donut_opacity.value()
        self.cfg["donut_show_captions"] = self.chk_donut_captions.isChecked()
        self.cfg["preserve_quality"] = self.chk_lossless.isChecked()
        self.cfg["pdf_dpi"] = self.sp_pdf_dpi.value()
        self.cfg["jpeg_quality"] = self.sp_jpg_q.value()
        self.cfg["jpeg_subsampling_444"] = self.chk_sub444.isChecked()
        self.cfg["video_crf"] = self.sp_crf.value()
        self.cfg["output_mode"] = self.cb_outmode.currentData() or self.cb_outmode.currentText()
        self.cfg["custom_output_dir"] = self.ed_outdir.text().strip()
        self.cfg["overwrite_existing"] = self.chk_over.isChecked()
        self.cfg["open_folder_after"] = self.chk_open.isChecked()
        self.cfg["ffmpeg_path"] = self.ed_ffmpeg.text().strip()
        self.cfg["soffice_path"] = self.ed_soffice.text().strip()
        self.cfg["sevenzip_path"] = self.ed_7z.text().strip()
        self.cfg["rar_path"] = self.ed_rar.text().strip()
        auto_en = self.chk_autostart.isChecked()
        self.cfg["auto_start"] = auto_en
        set_autostart_enabled(auto_en)
        self._update_shortcut_pill()
        self.settings_saved.emit(dict(self.cfg))
        self._show_saved_pill()
        if not silent:
            QtWidgets.QMessageBox.information(self, "Filee Classic", self._t("msg_saved_ok"))
