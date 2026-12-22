# -*- coding: utf-8 -*-
"""
Modern Fluent Toast Notification Card for Filee Classic.
- Matches Filee Classic Dark/Light theme, custom accent, and corner radius.
- Never steals window focus (Qt.WindowDoesNotAcceptFocus).
- Pauses auto-dismiss on mouse hover; includes quick Open File / Open Folder buttons.
- 100% Windows 7 SP1 Aero & Classic Theme safe.
Strictly Python 3.8 compatible.
"""

import os
from PyQt5 import QtCore, QtGui, QtWidgets
from PyQt5.QtCore import Qt

from .win7_compat import is_dwm_aero_enabled, IS_WINDOWS
from .icons import get_svg_pixmap, get_svg_icon
from .i18n import ui_text


class FileeToastCard(QtWidgets.QWidget):
    """Sleek bottom-right toast notification matching Filee Classic aesthetics."""

    def __init__(self, palette, parent=None):
        super(FileeToastCard, self).__init__(parent)
        self.palette = dict(palette or {})
        self._radius = 14
        self._reduce_anim = False
        self._lang = "id"
        self._kind = "info"
        self._target_file = ""
        self._target_dir = ""
        self._anim_pos = None
        self._anim_op = None
        self._fading_out = False

        self.setFixedWidth(312)
        self.setWindowFlags(
            Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.Tool
            | Qt.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)

        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(6, 6, 6, 6)

        self.card = QtWidgets.QFrame()
        self.card.setObjectName("ToastCard")
        cl = QtWidgets.QHBoxLayout(self.card)
        cl.setContentsMargins(9, 9, 11, 9)
        cl.setSpacing(10)

        # Floating rounded status accent pill inside card
        self.accent_bar = QtWidgets.QFrame()
        self.accent_bar.setFixedWidth(3)
        cl.addWidget(self.accent_bar)

        body = QtWidgets.QVBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(4)

        top = QtWidgets.QHBoxLayout()
        top.setSpacing(7)
        self.lbl_icon = QtWidgets.QLabel()
        self.lbl_icon.setFixedSize(22, 22)
        self.lbl_icon.setAlignment(Qt.AlignCenter)
        top.addWidget(self.lbl_icon, 0, Qt.AlignVCenter)

        self.lbl_title = QtWidgets.QLabel("Filee Classic")
        self.lbl_title.setFont(QtGui.QFont("Segoe UI", 9, QtGui.QFont.Bold))
        top.addWidget(self.lbl_title, 1)

        self.btn_close = QtWidgets.QPushButton()
        self.btn_close.setFixedSize(20, 20)
        self.btn_close.setCursor(Qt.PointingHandCursor)
        self.btn_close.clicked.connect(self.dismiss_now)
        top.addWidget(self.btn_close, 0, Qt.AlignTop)
        body.addLayout(top)

        self.lbl_msg = QtWidgets.QLabel("")
        self.lbl_msg.setWordWrap(True)
        self.lbl_msg.setFont(QtGui.QFont("Segoe UI", 8.5))
        body.addWidget(self.lbl_msg)

        self.btn_row_wrap = QtWidgets.QWidget()
        self.btn_row_wrap.setStyleSheet("background: transparent;")
        brow = QtWidgets.QHBoxLayout(self.btn_row_wrap)
        brow.setContentsMargins(0, 2, 0, 0)
        brow.setSpacing(6)
        self.btn_open_file = QtWidgets.QPushButton("Buka File")
        self.btn_open_file.setCursor(Qt.PointingHandCursor)
        self.btn_open_file.clicked.connect(self._open_file)
        self.btn_open_dir = QtWidgets.QPushButton("Buka Folder")
        self.btn_open_dir.setCursor(Qt.PointingHandCursor)
        self.btn_open_dir.clicked.connect(self._open_dir)
        brow.addWidget(self.btn_open_file)
        brow.addWidget(self.btn_open_dir)
        brow.addStretch()
        self.btn_row_wrap.setVisible(False)
        body.addWidget(self.btn_row_wrap)

        cl.addLayout(body, 1)
        outer.addWidget(self.card)

        self._hide_timer = QtCore.QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self._fade_out)

        self._apply_transparency_mode()
        self._apply_styles()

    def _apply_transparency_mode(self):
        if is_dwm_aero_enabled():
            self.setAttribute(Qt.WA_TranslucentBackground, True)
            self.clearMask()
        else:
            self.setAttribute(Qt.WA_TranslucentBackground, False)

    def update_config(self, palette, cfg):
        self.palette = dict(palette or {})
        self._radius = max(4, min(22, int(cfg.get("corner_radius", 14))))
        self._reduce_anim = bool(cfg.get("reduce_animations", False))
        self._lang = str(cfg.get("language", "id") or "id")
        self._apply_styles()

    def _status_color(self):
        if self._kind == "success":
            return self.palette.get("success", "#2ECC71")
        if self._kind == "error":
            return self.palette.get("danger", "#EF4444")
        return self.palette.get("accent", "#7F77DD")

    def _status_icon_name(self):
        if self._kind == "success":
            return "check"
        if self._kind == "error":
            return "alert"
        return "info"

    def _apply_styles(self):
        pal = self.palette
        surf = pal.get("surface", "#262624")
        surf_alt = pal.get("surfaceAlt", "#31312E")
        border = pal.get("border", "#454542")
        text = pal.get("text", "#F1EFE8")
        muted = pal.get("textSecondary", "#AEACA4")
        accent = pal.get("accent", "#7F77DD")
        on_acc = pal.get("onAccent", "#FFFFFF")
        st_col = self._status_color()
        r = self._radius

        self.card.setStyleSheet(
            "QFrame#ToastCard {{ background-color: {surf}; border: 1px solid {bd}; "
            "border-radius: {r}px; }}".format(surf=surf, bd=border, r=r)
        )
        self.accent_bar.setStyleSheet(
            "background-color: {c}; border-radius: 1px;".format(c=st_col)
        )
        self.lbl_icon.setStyleSheet(
            "background-color: {bg}; border-radius: 11px;".format(bg=surf_alt)
        )
        self.lbl_icon.setPixmap(get_svg_pixmap(self._status_icon_name(), st_col, 13))
        self.lbl_title.setStyleSheet("background: transparent; color: {0};".format(text))
        self.lbl_msg.setStyleSheet("background: transparent; color: {0};".format(muted))
        self.btn_close.setIcon(get_svg_icon("close", muted, 11))
        self.btn_close.setStyleSheet(
            "QPushButton {{ background: transparent; border: none; border-radius: 5px; padding: 0; }}"
            "QPushButton:hover {{ background-color: {0}; }}".format(surf_alt)
        )
        self.btn_open_file.setText("Open File" if self._lang == "en" else "Buka File")
        self.btn_open_dir.setText("Open Folder" if self._lang == "en" else "Buka Folder")
        self.btn_open_file.setStyleSheet(
            "QPushButton {{ background-color: {acc}; color: {oa}; border: none; border-radius: 6px; "
            "padding: 3px 10px; font-weight: bold; font-size: 8pt; }}"
            "QPushButton:hover {{ background-color: {st}; }}".format(
                acc=accent, oa=on_acc, st=pal.get("accentStrong", accent)
            )
        )
        self.btn_open_dir.setStyleSheet(
            "QPushButton {{ background-color: {sa}; color: {t}; border: 1px solid {bd}; border-radius: 6px; "
            "padding: 3px 10px; font-weight: 500; font-size: 8pt; }}"
            "QPushButton:hover {{ border-color: {acc}; }}".format(
                sa=surf_alt, t=text, bd=border, acc=accent
            )
        )

    def show_toast(self, title, message, kind="info", duration_ms=2600, target_file="", target_dir=""):
        self._hide_timer.stop()
        self._stop_anims()
        self._fading_out = False
        self._kind = kind
        self._target_file = target_file if (target_file and os.path.exists(target_file)) else ""
        if target_dir and os.path.isdir(target_dir):
            self._target_dir = target_dir
        elif self._target_file:
            self._target_dir = os.path.dirname(self._target_file)
        else:
            self._target_dir = ""

        short_msg = (message or "").strip()
        if len(short_msg) > 84:
            short_msg = short_msg[:81].rstrip() + "..."
        self.lbl_title.setText(ui_text(title or "Filee Classic", self._lang))
        self.lbl_msg.setText(ui_text(short_msg, self._lang))
        self.lbl_msg.setVisible(bool(short_msg))
        has_file = bool(self._target_file and os.path.isfile(self._target_file))
        has_dir = bool(self._target_dir and os.path.isdir(self._target_dir))
        self.btn_open_file.setVisible(has_file)
        self.btn_open_dir.setVisible(has_dir)
        self.btn_row_wrap.setVisible(has_file or has_dir)

        self._apply_styles()
        self.adjustSize()

        screen = QtWidgets.QApplication.desktop().availableGeometry()
        end_x = screen.right() - self.width() - 16
        end_y = screen.bottom() - self.height() - 16

        if not is_dwm_aero_enabled():
            path = QtGui.QPainterPath()
            path.addRoundedRect(QtCore.QRectF(6, 6, self.width() - 12, self.height() - 12), self._radius, self._radius)
            self.setMask(QtGui.QRegion(path.toFillPolygon().toPolygon()))

        if self._reduce_anim:
            self.setWindowOpacity(1.0)
            self.move(end_x, end_y)
            self.show()
            self.raise_()
        else:
            self.setWindowOpacity(0.0)
            self.move(end_x, end_y + 14)
            self.show()
            self.raise_()

            ap = QtCore.QPropertyAnimation(self, b"pos", self)
            ap.setDuration(165)
            ap.setStartValue(QtCore.QPoint(end_x, end_y + 14))
            ap.setEndValue(QtCore.QPoint(end_x, end_y))
            ap.setEasingCurve(QtCore.QEasingCurve.OutCubic)

            ao = QtCore.QPropertyAnimation(self, b"windowOpacity", self)
            ao.setDuration(155)
            ao.setStartValue(0.0)
            ao.setEndValue(1.0)
            ao.setEasingCurve(QtCore.QEasingCurve.OutCubic)

            self._anim_pos = ap
            self._anim_op = ao
            ap.start()
            ao.start()

        self._hide_timer.start(max(1400, int(duration_ms)))

    def _stop_anims(self):
        for a in (self._anim_pos, self._anim_op):
            if a is not None:
                try:
                    a.stop()
                except Exception:
                    pass
        self._anim_pos = None
        self._anim_op = None

    def enterEvent(self, event):
        self._hide_timer.stop()
        if self._fading_out:
            self._stop_anims()
            self._fading_out = False
            self.setWindowOpacity(1.0)
        super(FileeToastCard, self).enterEvent(event)

    def leaveEvent(self, event):
        if self.isVisible():
            self._hide_timer.start(1300)
        super(FileeToastCard, self).leaveEvent(event)

    def _fade_out(self):
        if self._reduce_anim:
            self.hide()
            return
        self._fading_out = True
        ao = QtCore.QPropertyAnimation(self, b"windowOpacity", self)
        ao.setDuration(150)
        ao.setStartValue(self.windowOpacity())
        ao.setEndValue(0.0)
        ao.setEasingCurve(QtCore.QEasingCurve.InCubic)
        ao.finished.connect(self._on_fade_done)
        self._anim_op = ao
        ao.start()

    def _on_fade_done(self):
        if self._fading_out:
            self._fading_out = False
            self.hide()
            self.setWindowOpacity(1.0)

    def dismiss_now(self):
        self._hide_timer.stop()
        self._stop_anims()
        self._fading_out = False
        self.hide()

    def _open_file(self):
        if self._target_file and os.path.exists(self._target_file) and IS_WINDOWS:
            try:
                os.startfile(self._target_file)
            except Exception:
                pass
        self.dismiss_now()

    def _open_dir(self):
        if self._target_dir and os.path.isdir(self._target_dir) and IS_WINDOWS:
            try:
                os.startfile(self._target_dir)
            except Exception:
                pass
        self.dismiss_now()


class JobProgressDialog(QtWidgets.QDialog):
    """Persistent progress and completion view for jobs started by the user."""

    def __init__(self, palette, language="id", cancel_callback=None, parent=None):
        super(JobProgressDialog, self).__init__(parent)
        self.palette = dict(palette or {})
        self.language = "en" if str(language).lower() == "en" else "id"
        self.cancel_callback = cancel_callback
        self._out_dir = ""
        self._cancel_requested = False
        en = self.language == "en"

        self.setWindowTitle("Filee Classic")
        self.setWindowFlags(Qt.Window | Qt.WindowStaysOnTopHint)
        self.setWindowModality(Qt.NonModal)
        self.setMinimumWidth(430)
        self.resize(470, 188)

        surface = self.palette.get("surface", "#262624")
        alt = self.palette.get("surfaceAlt", "#31312E")
        border = self.palette.get("border", "#454542")
        text = self.palette.get("text", "#F1EFE8")
        muted = self.palette.get("textSecondary", "#AEACA4")
        accent = self.palette.get("accent", "#7F77DD")
        on_accent = self.palette.get("onAccent", "#FFFFFF")
        self.setStyleSheet(
            "QDialog {{ background: {surface}; color: {text}; }}"
            "QLabel {{ background: transparent; color: {text}; }}"
            "QProgressBar {{ min-height: 18px; border: 1px solid {border}; border-radius: 8px;"
            " background: {alt}; color: {text}; text-align: center; }}"
            "QProgressBar::chunk {{ background: {accent}; border-radius: 7px; }}"
            "QPushButton {{ background: {alt}; color: {text}; border: 1px solid {border};"
            " border-radius: 6px; padding: 6px 12px; }}"
            "QPushButton:hover {{ border-color: {accent}; }}"
            "QPushButton#PrimaryButton {{ background: {accent}; color: {on_accent}; border: none; }}"
            "QPushButton#PrimaryButton:hover {{ background: {accent}; }}".format(
                surface=surface, text=text, border=border, alt=alt, accent=accent,
                on_accent=on_accent,
            )
        )

        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 16)
        layout.setSpacing(10)
        self.title_label = QtWidgets.QLabel("Memproses" if not en else "Processing")
        self.title_label.setFont(QtGui.QFont("Segoe UI", 12, QtGui.QFont.Bold))
        layout.addWidget(self.title_label)

        self.detail_label = QtWidgets.QLabel("")
        self.detail_label.setWordWrap(True)
        self.detail_label.setStyleSheet("color: {0};".format(muted))
        layout.addWidget(self.detail_label)

        self.progress_bar = QtWidgets.QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setAccessibleName("Progres file" if not en else "File progress")
        layout.addWidget(self.progress_bar)

        buttons = QtWidgets.QHBoxLayout()
        buttons.addStretch(1)
        self.cancel_button = QtWidgets.QPushButton("Batal" if not en else "Cancel")
        self.cancel_button.clicked.connect(self._request_cancel)
        buttons.addWidget(self.cancel_button)
        self.open_folder_button = QtWidgets.QPushButton("Buka Folder" if not en else "Open Folder")
        self.open_folder_button.setObjectName("PrimaryButton")
        self.open_folder_button.clicked.connect(self._open_folder)
        self.open_folder_button.hide()
        buttons.addWidget(self.open_folder_button)
        self.close_button = QtWidgets.QPushButton("Tutup" if not en else "Close")
        self.close_button.clicked.connect(self.close)
        self.close_button.hide()
        buttons.addWidget(self.close_button)
        layout.addLayout(buttons)

    def begin(self, file_count=1, first_name="", language=None):
        if language is not None:
            self.language = "en" if str(language).lower() == "en" else "id"
        en = self.language == "en"
        count = max(1, int(file_count or 1))
        self._out_dir = ""
        self._cancel_requested = False
        self.title_label.setText("Memproses" if not en else "Processing")
        if en:
            detail = "Processing {0} file(s)...".format(count)
            if first_name:
                detail += "\n" + os.path.basename(str(first_name))
        else:
            detail = "Memproses {0} file...".format(count)
            if first_name:
                detail += "\n" + os.path.basename(str(first_name))
        self.detail_label.setText(detail)
        self.progress_bar.setFormat("%p%")
        self.progress_bar.setValue(0)
        self.cancel_button.setText("Cancel" if en else "Batal")
        self.cancel_button.setEnabled(True)
        self.cancel_button.show()
        self.open_folder_button.hide()
        self.close_button.hide()
        self.show()
        self.raise_()

    def update_progress(self, percent, message=""):
        self.progress_bar.setValue(max(0, min(100, int(percent))))
        if message:
            self.detail_label.setText(str(message))

    def _request_cancel(self):
        if self._cancel_requested:
            return
        self._cancel_requested = True
        self.cancel_button.setEnabled(False)
        self.cancel_button.setText("Membatalkan..." if self.language == "id" else "Cancelling...")
        if callable(self.cancel_callback):
            self.cancel_callback()

    def finish(self, success, heading, summary, out_dir="", cancelled=False):
        self.title_label.setText(str(heading or ("Selesai" if success else "Gagal")))
        self.detail_label.setText(str(summary or ""))
        if success:
            self.progress_bar.setValue(100)
        elif cancelled:
            self.progress_bar.setFormat("Dibatalkan" if self.language == "id" else "Cancelled")
        else:
            self.progress_bar.setFormat("Gagal" if self.language == "id" else "Failed")
        self.cancel_button.hide()
        self._out_dir = str(out_dir or "")
        self.open_folder_button.setVisible(bool(self._out_dir and os.path.isdir(self._out_dir)))
        self.close_button.show()
        if self.isVisible():
            self.raise_()

    def _open_folder(self):
        if self._out_dir and os.path.isdir(self._out_dir):
            try:
                if IS_WINDOWS:
                    os.startfile(self._out_dir)
                else:
                    QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(self._out_dir))
            except Exception:
                pass
