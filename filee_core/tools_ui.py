# -*- coding: utf-8 -*-
"""
Interactive Tools UI matching KnifeLemon/Filee:
- Visual Image Cropper (Free, 1:1, 16:9, 4:3, 3:2)
- Image Edit Tool (Resize, Rotate, Flip, Brightness, Contrast, Grayscale, Auto-Trim)
- Hide / Blur / Pixelate Tool (Draw redaction boxes over images)
- PDF Page Editor (Reorder, Rotate, Delete pages — 100% lossless via PyMuPDF)
- PDF Split / Page Range Dialog
- Merge Order Dialog (Reorder files before merging PDF / Images)
- Media Cut Clip Dialog (Start/End time, Lossless stream copy)
- Batch Rename Dialog (Prefix, Suffix, Find/Replace, Numbering with live preview)
Strictly Python 3.8 compatible.
"""

import os
import io
import base64
import json
import math
import tempfile
import threading

from PyQt5 import QtCore, QtGui, QtWidgets
from PyQt5.QtCore import Qt, QRect, QPoint, QSize
from PyQt5.QtGui import QPainter, QPen, QColor, QPixmap, QImage

try:
    from PIL import Image, ImageOps, ImageEnhance, ImageFilter
    HAS_PIL = True
except Exception:
    HAS_PIL = False

try:
    import fitz
    HAS_FITZ = True
except Exception:
    HAS_FITZ = False

try:
    import pillow_heif
    pillow_heif.register_heif_opener()
except Exception:
    pass

try:
    from psd_tools import PSDImage
    HAS_PSD = True
except Exception:
    HAS_PSD = False

from .converters import batch_preview, get_unique_output_path, resolve_out_dir, image_compression_extension
from .win7_compat import get_resource_path, load_config, load_theme_palette, active_theme_palette, find_7zip, find_rar
from .icons import get_svg_icon
from .output_naming import (
    SPLIT_VOLUME_PRESETS,
    SPLIT_UNITS,
    SPLIT_LIMIT_NOTE,
    compute_split_bytes,
    format_bytes_human,
    SingleOutputControlWidget,
    MultiFileOutputNamingWidget,
)
from .file_ops import BatchRenameError, BatchRenameCancelled, plan_batch_rename, apply_batch_rename
from .i18n import translate_qt_tree


def _active_theme_palette():
    try:
        return active_theme_palette()
    except Exception:
        return {"page": "#1B1B19", "surface": "#262624", "surfaceAlt": "#31312E", "accent": "#7F77DD", "border": "#454542", "warning": "#EF9F27", "success": "#5DCAA5", "error": "#F09595"}


def _setup_filee_dialog(dlg, win_title, heading, subtext=""):
    """Applies unified Filee Classic chrome (icon, margins, header) to all Donut tool dialogs."""
    dlg.setWindowTitle(win_title)
    dlg.setWindowFlag(Qt.WindowMaximizeButtonHint, True)
    dlg.setSizeGripEnabled(True)
    icon_p = get_resource_path(os.path.join("assets", "filee.ico"))
    if os.path.exists(icon_p):
        dlg.setWindowIcon(QtGui.QIcon(icon_p))
    root = QtWidgets.QVBoxLayout(dlg)
    root.setContentsMargins(20, 18, 20, 18)
    root.setSpacing(12)
    hdr = QtWidgets.QVBoxLayout()
    hdr.setSpacing(2)
    lbl_h = QtWidgets.QLabel(heading)
    lbl_h.setObjectName("SectionTitle")
    hdr.addWidget(lbl_h)
    if subtext:
        lbl_s = QtWidgets.QLabel(subtext)
        lbl_s.setObjectName("MutedText")
        lbl_s.setTextFormat(Qt.PlainText)
        lbl_s.setWordWrap(True)
        lbl_s.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Preferred)
        hdr.addWidget(lbl_s)
    root.addLayout(hdr)
    # Respect the active display at normal and elevated DPI. Run once more after
    # the constructor has added its content, because sizeHint can grow then.
    def clamp_initial_size():
        if not dlg or dlg.isHidden():
            return
        screen = dlg.screen()
        if screen is None:
            return
        available = screen.availableGeometry()
        max_width = max(420, available.width() - 32)
        max_height = max(320, available.height() - 48)
        dlg.resize(min(dlg.width(), max_width), min(dlg.height(), max_height))
    QtCore.QTimer.singleShot(0, clamp_initial_size)
    # Tool dialogs contain older, literal labels. Translate after construction
    # and keep a light watcher while open so status/preview labels are covered.
    lang = str(load_config().get("language", "id") or "id")
    if lang == "en":
        timer = QtCore.QTimer(dlg)
        timer.setInterval(450)
        was_visible = [False]
        def translate_visible_dialog():
            if dlg.isVisible():
                was_visible[0] = True
                translate_qt_tree(dlg, lang)
            elif was_visible[0]:
                timer.stop()
        timer.timeout.connect(translate_visible_dialog)
        timer.start()
    return root


def _make_card_frame(margins=(14, 12, 14, 12), spacing=10):
    card = QtWidgets.QFrame()
    card.setObjectName("Card")
    lay = QtWidgets.QVBoxLayout(card)
    lay.setContentsMargins(*margins)
    lay.setSpacing(spacing)
    return card, lay


def _scroll_dialog_body(dialog, root):
    """Keep the primary buttons visible when long forms exceed the screen."""
    scroll = QtWidgets.QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setMinimumHeight(120)
    content = QtWidgets.QWidget()
    body = QtWidgets.QVBoxLayout(content)
    body.setContentsMargins(0, 0, 4, 0)
    body.setSpacing(root.spacing())
    scroll.setWidget(content)
    root.addWidget(scroll, 1)
    screen = dialog.screen().availableGeometry()
    dialog.resize(min(dialog.width(), screen.width() - 32),
                  min(dialog.height(), screen.height() - 64))
    return body


def _make_footer_buttons(dlg, ok_text, ok_slot, cancel_text="Batal", extra_left=None):
    row = QtWidgets.QHBoxLayout()
    row.setSpacing(8)
    if extra_left:
        for w in extra_left:
            row.addWidget(w)
    row.addStretch()
    btn_c = QtWidgets.QPushButton(cancel_text)
    btn_c.setCursor(Qt.PointingHandCursor)
    btn_c.clicked.connect(dlg.reject)
    btn_ok = QtWidgets.QPushButton(ok_text)
    btn_ok.setObjectName("PrimaryBtn")
    btn_ok.setCursor(Qt.PointingHandCursor)
    btn_ok.setDefault(True)
    btn_ok.clicked.connect(ok_slot)
    row.addWidget(btn_c)
    row.addWidget(btn_ok)
    return row


def _open_image_safe(path):
    ext = os.path.splitext(path)[1].lower()
    if ext in (".psd", ".psb") and HAS_PSD:
        return PSDImage.open(path).composite()
    return Image.open(path)


def _pil_to_qpixmap(pil_img):
    rgba = pil_img.convert("RGBA")
    data = rgba.tobytes("raw", "RGBA")
    qimg = QImage(data, rgba.width, rgba.height, QImage.Format_RGBA8888)
    return QPixmap.fromImage(qimg.copy())


def _save_pil_preserve_quality(pil_img, out_path, cfg):
    ext = os.path.splitext(out_path)[1].lower()
    dpi = cfg.get("crop_output_dpi")
    metadata = {"dpi": (dpi, dpi)} if dpi else {}
    if ext in (".jpg", ".jpeg"):
        rgb = pil_img.convert("RGB")
        kw = {"quality": int(cfg.get("jpeg_quality", 98)), "optimize": True}
        if cfg.get("jpeg_subsampling_444", True):
            kw["subsampling"] = 0
        rgb.save(out_path, "JPEG", **kw, **metadata)
    elif ext == ".webp":
        if dpi:
            from PIL.TiffImagePlugin import IFDRational
            exif = Image.Exif()
            exif[282] = exif[283] = IFDRational(dpi)
            exif[296] = 2
            metadata = {"exif": exif.tobytes()}
        pil_img.save(out_path, "WEBP", quality=int(cfg.get("webp_quality", 95)), method=4, **metadata)
    elif ext == ".bmp":
        pil_img.convert("RGB").save(out_path, "BMP", **metadata)
    elif ext in (".tif", ".tiff"):
        pil_img.save(out_path, "TIFF", compression="tiff_deflate", **metadata)
    else:
        pil_img.save(out_path, "PNG", compress_level=3, **metadata)


def _save_image_output(dialog, image, source_path, suffix, dpi=None):
    out_dir = resolve_out_dir(source_path, dialog.cfg)
    stem, ext = os.path.splitext(os.path.basename(source_path))
    if ext.lower() not in (".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"):
        ext = ".png"
    overwrite = bool(dialog.cfg.get("overwrite_existing", False))
    destination = get_unique_output_path(out_dir, stem + suffix, ext, overwrite)
    pending = None
    try:
        with tempfile.NamedTemporaryFile(dir=out_dir, suffix=ext, prefix=".filee_", delete=False) as tmp:
            pending = tmp.name
        cfg = dict(dialog.cfg, crop_output_dpi=dpi) if dpi else dialog.cfg
        _save_pil_preserve_quality(image, pending, cfg)
        if overwrite:
            os.replace(pending, destination)
        else:
            # Windows rename fails if another process has created the destination.
            os.rename(pending, destination)
    except (OSError, ValueError) as exc:
        QtWidgets.QMessageBox.warning(dialog, "Simpan Gambar", "Gagal menyimpan gambar.\n" + str(exc))
        return
    finally:
        if pending and os.path.exists(pending):
            try:
                os.unlink(pending)
            except OSError:
                pass
    dialog.output_path = destination
    dialog.accept()


# ---------------------------------------------------------------------------
# 1. VISUAL IMAGE CROP DIALOG
# ---------------------------------------------------------------------------
class _CropCanvas(QtWidgets.QWidget):
    def __init__(self, pixmap, parent=None):
        super(_CropCanvas, self).__init__(parent)
        self.orig_pixmap = pixmap
        self.aspect_ratio = 0.0  # 0 = free
        self.dragging = False
        self.start_pt = QPoint()
        self.end_pt = QPoint()
        self.sel_rect = QRect()
        self.custom_box = None
        self.setMinimumSize(420, 320)

    def set_aspect_ratio(self, ratio):
        self.aspect_ratio = ratio
        self.update()

    def _display_rect(self):
        if self.orig_pixmap.isNull():
            return QRect()
        scaled = self.orig_pixmap.size()
        scaled.scale(self.size() - QSize(16, 16), Qt.KeepAspectRatio)
        x = (self.width() - scaled.width()) // 2
        y = (self.height() - scaled.height()) // 2
        return QRect(x, y, scaled.width(), scaled.height())

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self._display_rect().contains(event.pos()):
            self.custom_box = None
            self.dragging = True
            self.start_pt = event.pos()
            self.end_pt = event.pos()
            self.sel_rect = QRect(self.start_pt, self.end_pt)
            self.update()

    def _update_drag(self, point):
        display = self._display_rect()
        x = max(display.left(), min(point.x(), display.right()))
        y = max(display.top(), min(point.y(), display.bottom()))
        if self.aspect_ratio > 0:
            dx, dy = x - self.start_pt.x(), y - self.start_pt.y()
            scale_ratio = (display.width() * self.orig_pixmap.height()
                           / float(display.height() * self.orig_pixmap.width()))
            ratio = self.aspect_ratio * scale_ratio
            width = min(abs(dx) + 1, (abs(dy) + 1) * ratio)
            height = width / ratio
            x = self.start_pt.x() + (round(width) - 1) * (1 if dx >= 0 else -1)
            y = self.start_pt.y() + (round(height) - 1) * (1 if dy >= 0 else -1)
        self.end_pt = QPoint(x, y)
        self.sel_rect = QRect(self.start_pt, self.end_pt).normalized()
        self.update()

    def mouseMoveEvent(self, event):
        if self.dragging:
            self._update_drag(event.pos())

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.dragging:
            self._update_drag(event.pos())
            self.custom_box = self.get_image_crop_box()
            self.sel_rect = QRect()
            self.dragging = False
            self.update()

    def get_image_crop_box(self):
        if self.custom_box is not None:
            return self.custom_box
        disp = self._display_rect()
        if disp.isEmpty() or self.sel_rect.isEmpty():
            return None
        inter = self.sel_rect.intersected(disp)
        if inter.width() < 4 or inter.height() < 4:
            return None
        sx = self.orig_pixmap.width() / float(disp.width())
        sy = self.orig_pixmap.height() / float(disp.height())
        left = int((inter.left() - disp.left()) * sx)
        top = int((inter.top() - disp.top()) * sy)
        right = int((inter.right() + 1 - disp.left()) * sx)
        bottom = int((inter.bottom() + 1 - disp.top()) * sy)
        left = max(0, min(left, self.orig_pixmap.width() - 1))
        top = max(0, min(top, self.orig_pixmap.height() - 1))
        right = max(left + 1, min(right, self.orig_pixmap.width()))
        bottom = max(top + 1, min(bottom, self.orig_pixmap.height()))
        return (left, top, right, bottom)

    def paintEvent(self, event):
        pal = _active_theme_palette()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.fillRect(self.rect(), QColor(pal.get("page", "#1B1B19")))
        disp = self._display_rect()
        if not disp.isEmpty():
            p.drawPixmap(disp, self.orig_pixmap)
        selection = self.sel_rect
        if self.custom_box is not None and not disp.isEmpty():
            left, top, right, bottom = self.custom_box
            sx = disp.width() / float(self.orig_pixmap.width())
            sy = disp.height() / float(self.orig_pixmap.height())
            selection = QRect(disp.x() + int(left * sx), disp.y() + int(top * sy),
                              max(1, int((right - left) * sx)), max(1, int((bottom - top) * sy)))
        if not selection.isEmpty():
            inter = selection.intersected(disp)
            acc = QColor(pal.get("accent", "#7F77DD"))
            p.setPen(QPen(acc, 2, Qt.SolidLine))
            # Darken only the part that will be removed, like a crop shield.
            shield = QColor(0, 0, 0, 150)
            p.save()
            p.setClipRegion(QtGui.QRegion(disp).subtracted(QtGui.QRegion(inter)))
            p.fillRect(disp, shield)
            p.restore()
            p.setBrush(Qt.NoBrush)
            p.drawRect(inter)


class _ImageCropCanvas(_CropCanvas):
    selection_changed = QtCore.pyqtSignal()

    def __init__(self, pixmap):
        super().__init__(pixmap)
        self.quad = []
        self.perspective = False
        self.fixed_size = False
        self._handle = None
        self._drag_shape = None
        self._origin = None
        self.setMouseTracking(True)

    def set_perspective(self, enabled):
        self.perspective = enabled
        if enabled and not self.quad:
            w, h = self.orig_pixmap.width(), self.orig_pixmap.height()
            box = self.custom_box or (w * .08, h * .08, w * .92, h * .92)
            self.quad = self._corners(box)
        self._changed()

    @staticmethod
    def _corners(box):
        l, t, r, b = box
        return [QtCore.QPointF(x, y) for x, y in ((l, t), (r, t), (r, b), (l, b))]

    def _changed(self):
        self.update()
        self.selection_changed.emit()

    def _image_point(self, pos):
        d = self._display_rect()
        w, h = self.orig_pixmap.width(), self.orig_pixmap.height()
        return QtCore.QPointF(
            max(0, min(w, (pos.x() - d.x()) * w / d.width())),
            max(0, min(h, (pos.y() - d.y()) * h / d.height())))

    def _view_points(self, points):
        d = self._display_rect()
        sx = d.width() / self.orig_pixmap.width()
        sy = d.height() / self.orig_pixmap.height()
        return [QtCore.QPointF(d.x() + pt.x() * sx, d.y() + pt.y() * sy) for pt in points]

    def _points(self):
        if self.perspective:
            return self.quad
        box = self.get_image_crop_box()
        return self._corners(box) if box else []

    @staticmethod
    def _convex(points):
        for i in range(4):
            a, b, c = (points[(i + j) % 4] for j in range(3))
            cross = (b.x() - a.x()) * (c.y() - b.y()) - (b.y() - a.y()) * (c.x() - b.x())
            if cross <= 0.5:
                return False
        return True

    def _hit_handle(self, pos, points):
        if self.fixed_size and not self.perspective:
            return None
        for i, point in enumerate(self._view_points(points)):
            if QtCore.QLineF(point, QtCore.QPointF(pos)).length() <= 10:
                return i
        return None

    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton or self._display_rect().isEmpty():
            return
        points = self._points()
        pt = self._image_point(event.pos())
        self._handle = self._hit_handle(event.pos(), points)
        if self._handle is not None or (points and QtGui.QPolygonF(points).containsPoint(pt, Qt.OddEvenFill)
                                        and self._display_rect().contains(event.pos())):
            self._origin, self._drag_shape = pt, points
        elif not self.perspective and not self.fixed_size:
            super().mousePressEvent(event)

    def _edit_selection(self, location):
        pt = self._image_point(location)
        points = list(self._drag_shape)
        w, h = self.orig_pixmap.width(), self.orig_pixmap.height()
        if self._handle is None:
            dx = max(-min(p.x() for p in points),
                     min(w - max(p.x() for p in points), round(pt.x() - self._origin.x())))
            dy = max(-min(p.y() for p in points),
                     min(h - max(p.y() for p in points), round(pt.y() - self._origin.y())))
            points = [p + QtCore.QPointF(dx, dy) for p in points]
        elif self.perspective:
            points[self._handle] = pt
            if not self._convex(points):
                return
        else:
            opposite = points[(self._handle + 2) % 4]
            sx = -1 if self._handle in (0, 3) else 1
            sy = -1 if self._handle in (0, 1) else 1
            width = max(1, (pt.x() - opposite.x()) * sx)
            height = max(1, (pt.y() - opposite.y()) * sy)
            if self.aspect_ratio:
                width = min(width, height * self.aspect_ratio)
                height = width / self.aspect_ratio
            corner = opposite + QtCore.QPointF(sx * width, sy * height)
            rect = QtCore.QRectF(opposite, corner).normalized()
            points = self._corners((rect.left(), rect.top(), rect.right(), rect.bottom()))
        if self.perspective:
            self.quad = points
        else:
            left = max(0, min(w - 1, round(points[0].x())))
            top = max(0, min(h - 1, round(points[0].y())))
            right = max(left + 1, min(w, round(points[2].x())))
            bottom = max(top + 1, min(h, round(points[2].y())))
            self.custom_box = (left, top, right, bottom)
        self._changed()

    def mouseMoveEvent(self, event):
        if self._drag_shape is not None:
            self._edit_selection(event.pos())
        elif self.dragging:
            super().mouseMoveEvent(event)
            self.selection_changed.emit()
        else:
            points = self._points()
            index = self._hit_handle(event.pos(), points)
            if index is not None:
                self.setCursor(Qt.SizeFDiagCursor if index % 2 == 0 else Qt.SizeBDiagCursor)
            elif points and not self._display_rect().isEmpty() and QtGui.QPolygonF(points).containsPoint(
                    self._image_point(event.pos()), Qt.OddEvenFill):
                self.setCursor(Qt.SizeAllCursor)
            else:
                self.setCursor(Qt.CrossCursor)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self._drag_shape is not None:
            self._edit_selection(event.pos())
            self._drag_shape = self._origin = self._handle = None
        else:
            super().mouseReleaseEvent(event)
            self.selection_changed.emit()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        p.fillRect(self.rect(), QColor(_active_theme_palette()["page"]))
        d = self._display_rect()
        if d.isEmpty():
            return
        p.drawPixmap(d, self.orig_pixmap)
        points = self._view_points(self._points())
        if not points:
            return
        mask = QtGui.QPainterPath()
        mask.setFillRule(Qt.OddEvenFill)
        mask.addRect(QtCore.QRectF(d))
        mask.addPolygon(QtGui.QPolygonF(points))
        mask.closeSubpath()
        p.fillPath(mask, QColor(0, 0, 0, 155))
        a, b, c, e = points
        p.setPen(QPen(QColor(255, 255, 255, 120), 1))
        for t in (1 / 3.0, 2 / 3.0):
            p.drawLine(a + (b - a) * t, e + (c - e) * t)
            p.drawLine(a + (e - a) * t, b + (c - b) * t)
        p.setPen(QPen(QColor("#ffffff"), 1.5))
        p.setBrush(Qt.NoBrush)
        p.drawPolygon(QtGui.QPolygonF(points))
        p.setBrush(QColor("#ffffff"))
        p.setPen(QPen(QColor(_active_theme_palette()["accent"]), 1.5))
        for pt in points:
            if self.fixed_size and not self.perspective:
                p.setBrush(QColor(_active_theme_palette()["accent"]))
            p.drawRect(QtCore.QRectF(pt.x() - 4, pt.y() - 4, 8, 8))

    def perspective_size(self):
        a, b, c, d = self.quad
        return (max(1, round(max(QtCore.QLineF(a, b).length(), QtCore.QLineF(d, c).length()))),
                max(1, round(max(QtCore.QLineF(a, d).length(), QtCore.QLineF(b, c).length()))))

    def straighten(self, image, size):
        destination = self._corners((0, 0, size[0], size[1]))
        transform = QtGui.QTransform()
        if not self._convex(self.quad) or not QtGui.QTransform.quadToQuad(
                QtGui.QPolygonF(destination), QtGui.QPolygonF(self.quad), transform):
            raise ValueError("Geser sudut hingga membentuk bidang yang valid.")
        k = transform.m33()
        if not k:
            raise ValueError("Sudut crop tidak dapat diluruskan.")
        coeffs = tuple(n / k for n in (transform.m11(), transform.m21(), transform.dx(),
                                       transform.m12(), transform.m22(), transform.dy(),
                                       transform.m13(), transform.m23()))
        if image.mode in ("P", "1"):
            image = image.convert("RGBA")
        return image.transform(size, Image.Transform.PERSPECTIVE, coeffs, Image.Resampling.BICUBIC)


class CropToolDialog(QtWidgets.QDialog):
    def __init__(self, image_path, cfg, parent=None):
        super(CropToolDialog, self).__init__(parent)
        self.image_path = image_path
        self.cfg = cfg
        self.output_path = None
        self.resize(800, 600)

        self.pil_img = _open_image_safe(image_path)
        try:
            self.pil_img = ImageOps.exif_transpose(self.pil_img)
        except Exception:
            pass

        layout = _setup_filee_dialog(
            self,
            "Filee Classic — Crop " + os.path.basename(image_path),
            "Crop Gambar",
            "Tarik pilihan atau geser pegangannya. Bagian yang gelap akan dibuang.",
        )
        card_top, ct_lay = _make_card_frame((14, 10, 14, 10), 8)
        top_bar = QtWidgets.QHBoxLayout()
        top_bar.setSpacing(10)
        self.cb_mode = QtWidgets.QComboBox()
        self.cb_mode.addItems(["Persegi panjang", "Perspektif · 4 sudut"])
        top_bar.addWidget(QtWidgets.QLabel("Mode:"))
        top_bar.addWidget(self.cb_mode)
        top_bar.addWidget(QtWidgets.QLabel("Rasio:"))
        self.cb_ratio = QtWidgets.QComboBox()
        self.cb_ratio.setMinimumWidth(128)
        self.cb_ratio.addItems(["Bebas (Free)", "1 : 1 (Persegi)", "16 : 9", "4 : 3", "3 : 2"])
        self.cb_ratio.currentIndexChanged.connect(self._on_ratio)
        top_bar.addWidget(self.cb_ratio)
        top_bar.addStretch()
        lbl_dim = QtWidgets.QLabel("{0} × {1} px".format(self.pil_img.width, self.pil_img.height))
        lbl_dim.setObjectName("MutedText")
        top_bar.addWidget(lbl_dim)
        ct_lay.addLayout(top_bar)
        size_row = QtWidgets.QHBoxLayout()
        size_row.addWidget(QtWidgets.QLabel("Ukuran kustom:"))
        self.sp_crop_w = QtWidgets.QSpinBox()
        self.sp_crop_w.setRange(1, self.pil_img.width)
        self.sp_crop_w.setValue(self.pil_img.width)
        self.sp_crop_h = QtWidgets.QSpinBox()
        self.sp_crop_h.setRange(1, self.pil_img.height)
        self.sp_crop_h.setValue(self.pil_img.height)
        self.size_fields = QtWidgets.QStackedWidget()
        px_fields = QtWidgets.QWidget()
        px_row = QtWidgets.QHBoxLayout(px_fields)
        px_row.setContentsMargins(0, 0, 0, 0)
        px_row.addWidget(self.sp_crop_w)
        px_row.addWidget(QtWidgets.QLabel("×"))
        px_row.addWidget(self.sp_crop_h)
        self.size_fields.addWidget(px_fields)

        cm_fields = QtWidgets.QWidget()
        cm_row = QtWidgets.QHBoxLayout(cm_fields)
        cm_row.setContentsMargins(0, 0, 0, 0)
        self.sp_cm_w = QtWidgets.QDoubleSpinBox()
        self.sp_cm_h = QtWidgets.QDoubleSpinBox()
        for field, value in ((self.sp_cm_w, 3), (self.sp_cm_h, 4)):
            field.setRange(0.01, 200)
            field.setValue(value)
        self.sp_dpi = QtWidgets.QSpinBox()
        self.sp_dpi.setRange(72, 600)
        self.sp_dpi.setValue(300)
        self.sp_dpi.setSuffix(" DPI")
        self.sp_dpi.setMinimumWidth(108)
        cm_row.addWidget(self.sp_cm_w)
        cm_row.addWidget(QtWidgets.QLabel("×"))
        cm_row.addWidget(self.sp_cm_h)
        cm_row.addWidget(self.sp_dpi)
        self.size_fields.addWidget(cm_fields)
        self.cb_units = QtWidgets.QComboBox()
        self.cb_units.addItems(["px", "cm", "mm"])
        self.cb_units.currentIndexChanged.connect(self._on_size_unit_changed)
        size_row.addWidget(self.size_fields)
        size_row.addWidget(self.cb_units)
        btn_size = QtWidgets.QPushButton("Terapkan ukuran")
        btn_size.setToolTip("Terapkan ukuran kustom. Pada mode perspektif, ukuran ini berlaku untuk hasil lurus.")
        btn_size.clicked.connect(self._apply_custom_size)
        size_row.addWidget(btn_size)
        reset = QtWidgets.QPushButton("Atur ulang")
        reset.clicked.connect(self._reset_crop)
        size_row.addWidget(reset)
        size_row.addStretch()
        ct_lay.addLayout(size_row)
        layout.addWidget(card_top)

        card_cv, cv_lay = _make_card_frame((8, 8, 8, 8), 0)
        self.canvas = _ImageCropCanvas(_pil_to_qpixmap(self.pil_img))
        self.perspective_size_override = None
        self.rect_dpi = self.perspective_dpi = None
        self.lbl_selection = QtWidgets.QLabel()
        self.lbl_selection.setObjectName("MutedText")
        self.lbl_selection.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Preferred)
        self.cb_mode.currentIndexChanged.connect(self._change_mode)
        self.canvas.selection_changed.connect(self._sync_selection)
        cv_lay.addWidget(self.canvas, 1)
        layout.addWidget(card_cv, 1)

        footer = _make_footer_buttons(self, "Simpan Hasil Crop", self._save, extra_left=[self.lbl_selection])
        self.btn_save = footer.itemAt(footer.count() - 1).widget()
        layout.addLayout(footer)
        self._sync_selection()

    def _apply_custom_size(self):
        # Retain exact image-space coordinates, independent of preview scaling.
        dpi = None
        if self.cb_units.currentIndex() in (1, 2):
            dpi = self.sp_dpi.value()
            unit_in_cm = 1.0 if self.cb_units.currentIndex() == 1 else 0.1
            w = max(1, round(self.sp_cm_w.value() * unit_in_cm * dpi / 2.54))
            h = max(1, round(self.sp_cm_h.value() * unit_in_cm * dpi / 2.54))
        else:
            w, h = self.sp_crop_w.value(), self.sp_crop_h.value()
        if w > self.pil_img.width or h > self.pil_img.height:
            QtWidgets.QMessageBox.warning(self, "Ukuran Crop", "Ukuran yang diminta melebihi gambar asli. Coba ukuran atau DPI yang lebih kecil.")
            return
        if self.canvas.perspective:
            self.perspective_dpi = dpi
            self.perspective_size_override = (w, h)
            self._sync_selection()
            return
        self.cb_ratio.setCurrentIndex(0)
        self.rect_dpi = dpi
        self.canvas.fixed_size = True
        left = (self.pil_img.width - w) // 2
        top = (self.pil_img.height - h) // 2
        self.canvas.custom_box = (left, top, left + w, top + h)
        self.canvas._changed()

    def _on_size_unit_changed(self, index):
        self.size_fields.setCurrentIndex(0 if index == 0 else 1)
        if index in (1, 2):
            unit = "cm" if index == 1 else "mm"
            self.sp_cm_w.setSuffix(" " + unit)
            self.sp_cm_h.setSuffix(" " + unit)
            self.sp_cm_w.setRange(0.01 if index == 1 else 0.1, 200 if index == 1 else 2000)
            self.sp_cm_h.setRange(0.01 if index == 1 else 0.1, 200 if index == 1 else 2000)

    def _change_mode(self, index):
        self.cb_ratio.setEnabled(index == 0)
        self.canvas.set_perspective(index == 1)

    def _reset_crop(self):
        self.canvas.fixed_size = False
        self.canvas.custom_box = None
        self.canvas.quad = []
        self.perspective_size_override = None
        self.rect_dpi = self.perspective_dpi = None
        self.cb_ratio.setCurrentIndex(0)
        self.canvas.set_perspective(self.cb_mode.currentIndex() == 1)

    def _sync_selection(self):
        box = self.canvas.get_image_crop_box()
        if self.canvas.perspective:
            size = self.perspective_size_override or self.canvas.perspective_size()
            suffix = " · {0} DPI".format(self.perspective_dpi) if self.perspective_dpi else ""
            self.lbl_selection.setText("Hasil: {0} × {1} px{2} · Geser empat sudut".format(*size, suffix))
        elif box:
            suffix = " · Ukuran terkunci" if self.canvas.fixed_size else ""
            if self.rect_dpi:
                suffix += " · {0} DPI".format(self.rect_dpi)
            self.lbl_selection.setText("Hasil: {0} × {1} px{2}".format(box[2] - box[0], box[3] - box[1], suffix))
        else:
            self.lbl_selection.setText("Tarik kotak untuk memilih area.")
        self.btn_save.setEnabled(self.canvas.perspective or bool(box))

    def _on_ratio(self, idx):
        ratios = [0.0, 1.0, 16.0 / 9.0, 4.0 / 3.0, 3.0 / 2.0]
        self.canvas.fixed_size = False
        self.rect_dpi = None
        if idx:
            self.canvas.custom_box = None
        self.canvas.set_aspect_ratio(ratios[idx])
        self._sync_selection()

    def _save(self):
        if self.canvas.perspective:
            size = self.perspective_size_override or self.canvas.perspective_size()
            try:
                cropped = self.canvas.straighten(self.pil_img, size)
            except ValueError as exc:
                QtWidgets.QMessageBox.warning(self, "Crop Perspektif", str(exc))
                return
            _save_image_output(self, cropped, self.image_path, "_cropped", self.perspective_dpi)
            return
        box = self.canvas.get_image_crop_box()
        if not box:
            QtWidgets.QMessageBox.warning(self, "Crop", "Tarik area kotak terlebih dahulu pada gambar.")
            return
        cropped = self.pil_img.crop(box)
        _save_image_output(self, cropped, self.image_path, "_cropped", self.rect_dpi)


# ---------------------------------------------------------------------------
# 2. IMAGE EDIT TOOL DIALOG
# ---------------------------------------------------------------------------
class _PreviewScrollArea(QtWidgets.QScrollArea):
    zoom_requested = QtCore.pyqtSignal(int)

    def wheelEvent(self, event):
        if event.modifiers() & Qt.ControlModifier:
            self.zoom_requested.emit(25 if event.angleDelta().y() > 0 else -25)
            event.accept()
            return
        super(_PreviewScrollArea, self).wheelEvent(event)


class ImageEditDialog(QtWidgets.QDialog):
    def __init__(self, image_path, cfg, parent=None):
        super(ImageEditDialog, self).__init__(parent)
        self.image_path = image_path
        self.cfg = cfg
        self.output_path = None
        self.resize(840, 580)

        with _open_image_safe(image_path) as source:
            self.orig_img = ImageOps.exif_transpose(source).convert("RGBA")
        self._trim_size = None
        # Pre-compute thumbnail once so sliders/filters stay instant on low-spec CPUs
        self._preview_base = self.orig_img.copy()
        self._preview_base.thumbnail((480, 480), Image.LANCZOS)
        self._preview_timer = QtCore.QTimer(self)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.setInterval(30)
        self._preview_timer.timeout.connect(self._render_preview_now)
        self._preview_zoom = 100

        root = _setup_filee_dialog(
            self,
            "Filee Classic — Edit Gambar " + os.path.basename(image_path),
            "Edit Gambar",
            os.path.basename(image_path) + "  •  {0} × {1} px".format(self.orig_img.width, self.orig_img.height),
        )
        main = QtWidgets.QHBoxLayout()
        main.setSpacing(14)

        card_pv, pv_lay = _make_card_frame((10, 10, 10, 10), 8)
        compare_row = QtWidgets.QHBoxLayout()
        compare_row.addStretch()
        self.btn_compare = QtWidgets.QPushButton("Bandingkan")
        self.btn_compare.setText("A/B")
        self.btn_compare.setAccessibleName("Bandingkan sebelum dan sesudah")
        self.btn_compare.setCheckable(True)
        self.btn_compare.setProperty("compact", True)
        self.btn_compare.setToolTip("Tampilkan gambar asli dan hasil edit berdampingan.")
        self.btn_compare.toggled.connect(self._toggle_comparison)
        compare_row.addWidget(self.btn_compare)
        self.btn_zoom_out = QtWidgets.QPushButton("−")
        self.btn_zoom_out.setProperty("compact", True)
        self.btn_zoom_out.setMinimumWidth(38)
        self.btn_zoom_out.setToolTip("Perkecil pratinjau (Ctrl+scroll ke bawah)")
        self.btn_zoom_out.clicked.connect(lambda: self.sl_preview_zoom.setValue(self.sl_preview_zoom.value() - 25))
        compare_row.addWidget(self.btn_zoom_out)
        self.sl_preview_zoom = QtWidgets.QSlider(Qt.Horizontal)
        self.sl_preview_zoom.setRange(25, 400)
        self.sl_preview_zoom.setSingleStep(25)
        self.sl_preview_zoom.setPageStep(50)
        self.sl_preview_zoom.setValue(100)
        self.sl_preview_zoom.setMinimumWidth(72)
        self.sl_preview_zoom.setMaximumWidth(150)
        self.sl_preview_zoom.setToolTip("Zoom pratinjau 25%–400%; tidak mengubah ukuran ekspor")
        self.sl_preview_zoom.valueChanged.connect(self._set_preview_zoom)
        compare_row.addWidget(self.sl_preview_zoom)
        self.lbl_preview_zoom = QtWidgets.QLabel("100%")
        self.lbl_preview_zoom.setMinimumWidth(58)
        self.lbl_preview_zoom.setAlignment(Qt.AlignCenter)
        self.lbl_preview_zoom.setObjectName("MutedText")
        compare_row.addWidget(self.lbl_preview_zoom)
        self.btn_zoom_in = QtWidgets.QPushButton("+")
        self.btn_zoom_in.setProperty("compact", True)
        self.btn_zoom_in.setMinimumWidth(38)
        self.btn_zoom_in.setToolTip("Perbesar pratinjau (Ctrl+scroll ke atas)")
        self.btn_zoom_in.clicked.connect(lambda: self.sl_preview_zoom.setValue(self.sl_preview_zoom.value() + 25))
        compare_row.addWidget(self.btn_zoom_in)
        self.btn_zoom_fit = QtWidgets.QPushButton("Pas")
        self.btn_zoom_fit.setProperty("compact", True)
        self.btn_zoom_fit.setToolTip("Pas ke area pratinjau")
        self.btn_zoom_fit.clicked.connect(lambda: self.sl_preview_zoom.setValue(100))
        compare_row.addWidget(self.btn_zoom_fit)
        pv_lay.addLayout(compare_row)

        self.preview_splitter = QtWidgets.QSplitter(Qt.Horizontal)
        self.preview_splitter.setChildrenCollapsible(False)
        self.preview_splitter.setMinimumSize(300, 220)
        self.preview_splitter.splitterMoved.connect(self._update_preview)

        def preview_pane(title):
            panel = QtWidgets.QWidget()
            panel.setMinimumWidth(100)
            layout = QtWidgets.QVBoxLayout(panel)
            layout.setContentsMargins(0, 0, 0, 0)
            heading = QtWidgets.QLabel(title)
            heading.setObjectName("MutedText")
            layout.addWidget(heading)
            scroll = _PreviewScrollArea()
            scroll.setWidgetResizable(False)
            scroll.setAlignment(Qt.AlignCenter)
            scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
            scroll.setStyleSheet("QScrollArea {{ background: {0}; border: 0; border-radius: 10px; }}".format(
                _active_theme_palette()["page"]))
            preview = QtWidgets.QLabel()
            preview.setAlignment(Qt.AlignCenter)
            preview.setSizePolicy(QtWidgets.QSizePolicy.Fixed, QtWidgets.QSizePolicy.Fixed)
            scroll.setWidget(preview)
            scroll.zoom_requested.connect(
                lambda delta: self.sl_preview_zoom.setValue(self.sl_preview_zoom.value() + delta))
            layout.addWidget(scroll, 1)
            self.preview_splitter.addWidget(panel)
            return panel, heading, preview, scroll

        self.original_pane, self.lbl_original, self.original_preview, self.original_scroll = preview_pane("Sebelum · Asli")
        _, self.lbl_view, self.lbl_preview, self.preview_scroll = preview_pane("Sesudah · Hasil edit")
        self.original_pane.hide()
        pv_lay.addWidget(self.preview_splitter, 1)
        main.addWidget(card_pv, 1)

        card_ctrl, ctrl = _make_card_frame((18, 16, 18, 16), 10)
        card_ctrl.setMinimumWidth(320)
        form = QtWidgets.QFormLayout()
        form.setSpacing(10)

        self.sp_scale = QtWidgets.QSpinBox()
        self.sp_scale.setRange(5, 400)
        self.sp_scale.setValue(100)
        self.sp_scale.setSuffix(" %")
        self.sp_scale.valueChanged.connect(self._update_preview)
        form.addRow("Skala:", self.sp_scale)

        self.cb_rot = QtWidgets.QComboBox()
        self.cb_rot.addItems(["0°", "90° Kanan", "180°", "90° Kiri"])
        self.cb_rot.currentIndexChanged.connect(self._update_preview)
        form.addRow("Rotasi:", self.cb_rot)

        self.chk_fliph = QtWidgets.QCheckBox("Balik horizontal")
        self.chk_fliph.toggled.connect(self._update_preview)
        self.chk_flipv = QtWidgets.QCheckBox("Balik vertikal")
        self.chk_flipv.toggled.connect(self._update_preview)
        form.addRow(self.chk_fliph)
        form.addRow(self.chk_flipv)

        self.sl_bright = QtWidgets.QSlider(Qt.Horizontal)
        self.sl_bright.setRange(30, 200)
        self.sl_bright.setValue(100)
        self.sl_bright.valueChanged.connect(self._update_preview)
        form.addRow("Kecerahan:", self.sl_bright)

        self.sl_contrast = QtWidgets.QSlider(Qt.Horizontal)
        self.sl_contrast.setRange(30, 200)
        self.sl_contrast.setValue(100)
        self.sl_contrast.valueChanged.connect(self._update_preview)
        form.addRow("Kontras:", self.sl_contrast)

        self.sl_saturation = QtWidgets.QSlider(Qt.Horizontal)
        self.sl_saturation.setRange(0, 200)
        self.sl_saturation.setValue(100)
        self.sl_saturation.valueChanged.connect(self._update_preview)
        form.addRow("Saturasi:", self.sl_saturation)

        self.sl_sharpness = QtWidgets.QSlider(Qt.Horizontal)
        self.sl_sharpness.setRange(0, 200)
        self.sl_sharpness.setValue(100)
        self.sl_sharpness.valueChanged.connect(self._update_preview)
        form.addRow("Ketajaman:", self.sl_sharpness)

        self.chk_gray = QtWidgets.QCheckBox("Hitam putih")
        self.chk_gray.toggled.connect(self._update_preview)
        form.addRow(self.chk_gray)

        self.chk_trim = QtWidgets.QCheckBox("Trim transparan")
        self.chk_trim.setToolTip("Pangkas tepi gambar yang sepenuhnya transparan.")
        self.chk_trim.toggled.connect(self._update_preview)
        form.addRow(self.chk_trim)

        ctrl.addLayout(form)
        self._edit_history = []
        self._edit_history_index = -1
        self._restoring_edit_state = False
        self.btn_undo_edit = QtWidgets.QPushButton("Urungkan")
        self.btn_redo_edit = QtWidgets.QPushButton("Ulangi")
        self.btn_undo_edit.setToolTip("Batalkan perubahan edit terakhir (Ctrl+Z)")
        self.btn_redo_edit.setToolTip("Ulangi perubahan edit terakhir (Ctrl+Y)")
        self.btn_undo_edit.clicked.connect(lambda: self._navigate_edit_history(-1))
        self.btn_redo_edit.clicked.connect(lambda: self._navigate_edit_history(1))
        edit_history_row = QtWidgets.QHBoxLayout()
        edit_history_row.addWidget(self.btn_undo_edit)
        edit_history_row.addWidget(self.btn_redo_edit)
        ctrl.addLayout(edit_history_row)
        btn_reset = QtWidgets.QPushButton("Atur ulang")
        btn_reset.setIcon(get_svg_icon("undo", _active_theme_palette().get("text", "#FFFFFF"), 16))
        btn_reset.clicked.connect(self._reset_edits)
        ctrl.addWidget(btn_reset)
        ctrl.addStretch()
        controls_scroll = QtWidgets.QScrollArea()
        controls_scroll.setObjectName("EditControlsScroll")
        controls_scroll.setWidgetResizable(True)
        controls_scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
        controls_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        controls_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        controls_scroll.setMinimumWidth(330)
        controls_scroll.setMaximumWidth(390)
        controls_scroll.setMinimumHeight(220)
        controls_scroll.setWidget(card_ctrl)
        main.addWidget(controls_scroll, 0)
        root.addLayout(main, 1)
        self.lbl_output_size = QtWidgets.QLabel()
        self.lbl_output_size.setObjectName("MutedText")
        root.addLayout(_make_footer_buttons(self, "Simpan Hasil", self._save, extra_left=[self.lbl_output_size]))

        edit_widgets = (self.sp_scale, self.cb_rot, self.chk_fliph, self.chk_flipv,
                        self.sl_bright, self.sl_contrast, self.sl_saturation,
                        self.sl_sharpness, self.chk_gray, self.chk_trim)
        for widget in edit_widgets:
            signal = (widget.currentIndexChanged if isinstance(widget, QtWidgets.QComboBox)
                      else widget.valueChanged if hasattr(widget, "valueChanged") else widget.toggled)
            signal.connect(self._record_edit_state)
        self._record_edit_state()
        QtWidgets.QShortcut(QtGui.QKeySequence("Ctrl+Z"), self).activated.connect(
            lambda: self._navigate_edit_history(-1))
        QtWidgets.QShortcut(QtGui.QKeySequence("Ctrl+Y"), self).activated.connect(
            lambda: self._navigate_edit_history(1))

        self._render_preview_now()

    def _edit_state(self):
        return (
            self.sp_scale.value(), self.cb_rot.currentIndex(), self.chk_fliph.isChecked(),
            self.chk_flipv.isChecked(), self.sl_bright.value(), self.sl_contrast.value(),
            self.sl_saturation.value(), self.sl_sharpness.value(), self.chk_gray.isChecked(),
            self.chk_trim.isChecked(),
        )

    def _record_edit_state(self):
        if self._restoring_edit_state:
            return
        state = self._edit_state()
        if self._edit_history and self._edit_history[self._edit_history_index] == state:
            return
        self._edit_history = self._edit_history[:self._edit_history_index + 1]
        self._edit_history.append(state)
        self._edit_history_index = len(self._edit_history) - 1
        self._update_edit_history_buttons()

    def _update_edit_history_buttons(self):
        self.btn_undo_edit.setEnabled(self._edit_history_index > 0)
        self.btn_redo_edit.setEnabled(self._edit_history_index >= 0 and
                                      self._edit_history_index < len(self._edit_history) - 1)

    def _navigate_edit_history(self, delta):
        target = self._edit_history_index + int(delta)
        if target < 0 or target >= len(self._edit_history):
            return
        state = self._edit_history[target]
        self._restoring_edit_state = True
        try:
            self.sp_scale.setValue(state[0])
            self.cb_rot.setCurrentIndex(state[1])
            for widget, value in ((self.chk_fliph, state[2]), (self.chk_flipv, state[3]),
                                  (self.chk_gray, state[8]), (self.chk_trim, state[9])):
                widget.setChecked(value)
            for widget, value in ((self.sl_bright, state[4]), (self.sl_contrast, state[5]),
                                  (self.sl_saturation, state[6]), (self.sl_sharpness, state[7])):
                widget.setValue(value)
        finally:
            self._restoring_edit_state = False
        self._edit_history_index = target
        self._update_edit_history_buttons()
        self._update_preview()

    def _reset_edits(self):
        self.btn_compare.setChecked(False)
        self.sp_scale.setValue(100)
        self.cb_rot.setCurrentIndex(0)
        for check in (self.chk_fliph, self.chk_flipv, self.chk_gray, self.chk_trim):
            check.setChecked(False)
        for slider in (self.sl_bright, self.sl_contrast, self.sl_saturation, self.sl_sharpness):
            slider.setValue(100)
        self._record_edit_state()
        self._update_preview()

    def _apply_edits(self, img, is_preview=False):
        res = img.copy()
        rot_map = {1: -90, 2: 180, 3: 90}
        if self.cb_rot.currentIndex() in rot_map:
            res = res.rotate(rot_map[self.cb_rot.currentIndex()], expand=True)
        if self.chk_fliph.isChecked():
            res = ImageOps.mirror(res)
        if self.chk_flipv.isChecked():
            res = ImageOps.flip(res)
        if self.chk_trim.isChecked():
            bbox = res.getchannel("A").getbbox()
            if bbox:
                res = res.crop(bbox)
        sc = self.sp_scale.value()
        if sc != 100 and (not is_preview or sc < 100):
            nw = max(1, res.width * sc // 100)
            nh = max(1, res.height * sc // 100)
            res = res.resize((nw, nh), Image.LANCZOS)
        b = self.sl_bright.value() / 100.0
        c = self.sl_contrast.value() / 100.0
        if b != 1.0:
            res = ImageEnhance.Brightness(res).enhance(b)
        if c != 1.0:
            res = ImageEnhance.Contrast(res).enhance(c)
        saturation = self.sl_saturation.value() / 100.0
        sharpness = self.sl_sharpness.value() / 100.0
        if saturation != 1.0:
            res = ImageEnhance.Color(res).enhance(saturation)
        if sharpness != 1.0:
            res = ImageEnhance.Sharpness(res).enhance(sharpness)
        if self.chk_gray.isChecked():
            alpha = res.getchannel("A")
            res = ImageOps.grayscale(res).convert("RGBA")
            res.putalpha(alpha)
        return res

    def _update_preview(self):
        self._preview_timer.start()

    def _set_preview_zoom(self, value):
        self._preview_zoom = max(25, min(400, int(value)))
        self.lbl_preview_zoom.setText("{0}%".format(self._preview_zoom))
        self._update_preview()

    def _output_size(self):
        width, height = self.orig_img.size
        if self.chk_trim.isChecked():
            if self._trim_size is None:
                box = self.orig_img.getchannel("A").getbbox()
                self._trim_size = (box[2] - box[0], box[3] - box[1]) if box else self.orig_img.size
            width, height = self._trim_size
        if self.cb_rot.currentIndex() in (1, 3):
            width, height = height, width
        scale = self.sp_scale.value()
        return max(1, width * scale // 100), max(1, height * scale // 100)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "lbl_output_size"):
            self._update_preview()

    def _toggle_comparison(self, enabled):
        self.original_pane.setVisible(enabled)
        if enabled:
            self.preview_splitter.setSizes([self.preview_splitter.width() // 2] * 2)
        self._update_preview()

    def _show_preview(self, label, image, scroll_area):
        viewport = scroll_area.viewport().size() - QSize(12, 12)
        if viewport.isEmpty() or image.width <= 0 or image.height <= 0:
            return
        fit_scale = min(1.0, viewport.width() / float(image.width),
                        viewport.height() / float(image.height))
        scale = fit_scale * (self._preview_zoom / 100.0)
        target = QSize(max(1, int(image.width * scale)), max(1, int(image.height * scale)))
        pixmap = _pil_to_qpixmap(image).scaled(target, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        label.setPixmap(pixmap)
        label.resize(pixmap.size())

    def _render_preview_now(self):
        self.lbl_output_size.setText("Ukuran hasil: {0} × {1} px".format(*self._output_size()))
        if self.btn_compare.isChecked():
            self._show_preview(self.original_preview, self._preview_base, self.original_scroll)
        edited = self._apply_edits(self._preview_base, is_preview=True)
        self._show_preview(self.lbl_preview, edited, self.preview_scroll)

    def _save(self):
        edited = self._apply_edits(self.orig_img)
        _save_image_output(self, edited, self.image_path, "_edited")


# ---------------------------------------------------------------------------
# 3. HIDE / BLUR / PIXELATE CENSOR DIALOG
# ---------------------------------------------------------------------------
class _HideCanvas(QtWidgets.QWidget):
    def __init__(self, pixmap, parent=None):
        super(_HideCanvas, self).__init__(parent)
        self.orig_pixmap = pixmap
        self.boxes = []  # list of image-space (x1, y1, x2, y2)
        self.dragging = False
        self.start_pt = QPoint()
        self.cur_rect = QRect()
        self.setMinimumSize(420, 320)

    def _display_rect(self):
        scaled = self.orig_pixmap.size()
        scaled.scale(self.size() - QSize(16, 16), Qt.KeepAspectRatio)
        x = (self.width() - scaled.width()) // 2
        y = (self.height() - scaled.height()) // 2
        return QRect(x, y, scaled.width(), scaled.height())

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self._display_rect().contains(event.pos()):
            self.dragging = True
            self.start_pt = event.pos()
            self.cur_rect = QRect(self.start_pt, self.start_pt)
            self.update()

    def mouseMoveEvent(self, event):
        if self.dragging:
            self.cur_rect = QRect(self.start_pt, event.pos()).normalized()
            self.update()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.dragging:
            self.dragging = False
            disp = self._display_rect()
            inter = QRect(self.start_pt, event.pos()).normalized().intersected(disp)
            if inter.width() > 4 and inter.height() > 4:
                sx = self.orig_pixmap.width() / float(disp.width())
                sy = self.orig_pixmap.height() / float(disp.height())
                box = (
                    int((inter.left() - disp.left()) * sx),
                    int((inter.top() - disp.top()) * sy),
                    int((inter.right() + 1 - disp.left()) * sx),
                    int((inter.bottom() + 1 - disp.top()) * sy),
                )
                self.boxes.append(box)
            self.cur_rect = QRect()
            self.update()

    def undo(self):
        if self.boxes:
            self.boxes.pop()
            self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.fillRect(self.rect(), QColor(_active_theme_palette().get("page", "#1B1B19")))
        disp = self._display_rect()
        p.drawPixmap(disp, self.orig_pixmap)
        sx = disp.width() / float(max(1, self.orig_pixmap.width()))
        sy = disp.height() / float(max(1, self.orig_pixmap.height()))
        p.setPen(QPen(QColor("#EF4444"), 2))
        p.setBrush(QColor(239, 68, 68, 80))
        for (x1, y1, x2, y2) in self.boxes:
            r = QRect(disp.left() + int(x1 * sx), disp.top() + int(y1 * sy), int((x2 - x1) * sx), int((y2 - y1) * sy))
            p.drawRect(r)
        if not self.cur_rect.isEmpty():
            p.drawRect(self.cur_rect)


class HideToolDialog(QtWidgets.QDialog):
    def __init__(self, image_path, cfg, parent=None):
        super(HideToolDialog, self).__init__(parent)
        self.image_path = image_path
        self.cfg = cfg
        self.output_path = None
        self.resize(800, 600)

        self.pil_img = _open_image_safe(image_path)
        try:
            self.pil_img = ImageOps.exif_transpose(self.pil_img)
        except Exception:
            pass
        self.pil_img = self.pil_img.convert("RGB")

        layout = _setup_filee_dialog(
            self,
            "Filee Classic — Hide / Sensor " + os.path.basename(image_path),
            "Hide / Blur Area Sensitif",
            "Tarik kotak pada bagian gambar yang ingin disensor atau diburamkan.",
        )
        card_top, ct_lay = _make_card_frame((14, 10, 14, 10), 8)
        top = QtWidgets.QHBoxLayout()
        top.setSpacing(10)
        top.addWidget(QtWidgets.QLabel("Mode Sensor:"))
        self.cb_mode = QtWidgets.QComboBox()
        self.cb_mode.setFixedWidth(190)
        self.cb_mode.addItems(["Pixelate (Mozaik)", "Gaussian Blur", "Kotak Hitam (Solid)"])
        top.addWidget(self.cb_mode)
        btn_undo = QtWidgets.QPushButton("Urungkan area")
        top.addWidget(btn_undo)
        top.addStretch()
        ct_lay.addLayout(top)
        layout.addWidget(card_top)

        card_cv, cv_lay = _make_card_frame((8, 8, 8, 8), 0)
        self.canvas = _HideCanvas(_pil_to_qpixmap(self.pil_img))
        btn_undo.clicked.connect(self.canvas.undo)
        cv_lay.addWidget(self.canvas, 1)
        layout.addWidget(card_cv, 1)

        layout.addLayout(_make_footer_buttons(self, "Simpan Gambar Tersensor", self._save))

    def _save(self):
        if not self.canvas.boxes:
            QtWidgets.QMessageBox.warning(self, "Hide/Blur", "Buat minimal satu area sensor terlebih dahulu.")
            return
        res = self.pil_img.copy()
        mode = self.cb_mode.currentIndex()
        for (x1, y1, x2, y2) in self.canvas.boxes:
            x1, y1 = max(0, x1), max(0, y1)
            x2, y2 = min(res.width, x2), min(res.height, y2)
            if x2 <= x1 or y2 <= y1:
                continue
            region = res.crop((x1, y1, x2, y2))
            if mode == 0:  # Pixelate
                pw = max(1, (x2 - x1) // 16)
                ph = max(1, (y2 - y1) // 16)
                region = region.resize((pw, ph), Image.NEAREST).resize((x2 - x1, y2 - y1), Image.NEAREST)
            elif mode == 1:  # Blur
                region = region.filter(ImageFilter.GaussianBlur(radius=14))
            else:  # Solid Black
                region = Image.new("RGB", (x2 - x1, y2 - y1), (0, 0, 0))
            res.paste(region, (x1, y1))

        _save_image_output(self, res, self.image_path, "_hidden")


def _render_pdf_page_pixmap(doc, page_idx, max_w=130, max_h=170, extra_rot=0):
    """Renders a crisp lightweight QPixmap preview of a PDF page using PyMuPDF."""
    if not HAS_FITZ or doc is None or not (0 <= page_idx < len(doc)):
        return QPixmap()
    try:
        pg = doc.load_page(page_idx)
        r = pg.rect
        scale = min(max_w / max(1.0, r.width), max_h / max(1.0, r.height))
        scale = max(0.15, min(2.0, scale))
        mat = fitz.Matrix(scale, scale)
        if extra_rot % 360:
            mat = mat.prerotate(extra_rot % 360)
        pix = pg.get_pixmap(matrix=mat, alpha=False)
        qimg = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format_RGB888)
        return QPixmap.fromImage(qimg.copy())
    except Exception:
        return QPixmap()


def _pages_to_range_str(page_nums):
    """Converts sorted 1-based page numbers [1,2,3,5] into compact '1-3, 5'."""
    nums = sorted(set(int(x) for x in page_nums if int(x) >= 1))
    if not nums:
        return ""
    ranges = []
    start = prev = nums[0]
    for n in nums[1:]:
        if n == prev + 1:
            prev = n
        else:
            ranges.append(str(start) if start == prev else "{0}-{1}".format(start, prev))
            start = prev = n
    ranges.append(str(start) if start == prev else "{0}-{1}".format(start, prev))
    return ", ".join(ranges)


# ---------------------------------------------------------------------------
# 4. PDF PAGE EDITOR (LOSSLESS REORDER / ROTATE / DELETE WITH VISUAL PREVIEW)
# ---------------------------------------------------------------------------
class PdfPageEditorDialog(QtWidgets.QDialog):
    def __init__(self, pdf_path, cfg, parent=None):
        super(PdfPageEditorDialog, self).__init__(parent)
        self.pdf_path = pdf_path
        self.cfg = cfg
        self.output_path = None
        self.resize(900, 620)

        self.doc = fitz.open(pdf_path)
        self.pages = [{"idx": i, "rot": 0} for i in range(len(self.doc))]
        self._thumb_cache = {}

        layout = _setup_filee_dialog(
            self,
            "Filee Classic — PDF Page Editor " + os.path.basename(pdf_path),
            "Atur & Edit Halaman PDF (Lossless)",
            "Klik halaman untuk melihat pratinjau di samping, lalu atur urutan, putar, duplikat, atau hapus halaman.",
        )

        body = QtWidgets.QHBoxLayout()
        body.setSpacing(14)

        # Left pane: thumbnail icon grid + tools
        card_l, cl_lay = _make_card_frame((14, 14, 14, 14), 10)
        self.lst = QtWidgets.QListWidget()
        self.lst.setViewMode(QtWidgets.QListView.IconMode)
        self.lst.setIconSize(QSize(96, 128))
        self.lst.setGridSize(QSize(124, 162))
        self.lst.setResizeMode(QtWidgets.QListView.Adjust)
        self.lst.setMovement(QtWidgets.QListView.Static)
        self.lst.setSpacing(8)
        self.lst.currentRowChanged.connect(self._update_big_preview)
        cl_lay.addWidget(self.lst, 1)

        tools_grid = QtWidgets.QGridLayout()
        tools_grid.setHorizontalSpacing(6)
        tools_grid.setVerticalSpacing(6)
        for col, (label, slot, is_danger) in enumerate([
            ("← Mundur", self._move_up, False), ("Maju →", self._move_down, False),
            ("Putar -90°", lambda: self._rot(-90), False),
            ("Putar +90°", lambda: self._rot(90), False), ("Hapus", self._delete_page, True),
        ]):
            b = QtWidgets.QPushButton(label)
            b.setProperty("compact", True)
            b.setToolTip(label)
            if is_danger:
                b.setObjectName("GhostDangerBtn")
            b.clicked.connect(slot)
            tools_grid.addWidget(b, col // 3, col % 3)
        cl_lay.addLayout(tools_grid)
        body.addWidget(card_l, 3)

        # Right pane: large live page viewer
        card_r, cr_lay = _make_card_frame((14, 14, 14, 14), 8)
        card_r.setMinimumWidth(300)
        self.lbl_pv_title = QtWidgets.QLabel("Pratinjau Halaman")
        self.lbl_pv_title.setFont(QtGui.QFont("Segoe UI", 10, QtGui.QFont.Bold))
        self.lbl_pv_title.setWordWrap(True)
        self.lbl_pv_title.setWordWrap(True)
        cr_lay.addWidget(self.lbl_pv_title)
        self.lbl_big_pv = QtWidgets.QLabel()
        self.lbl_big_pv.setAlignment(Qt.AlignCenter)
        self.lbl_big_pv.setMinimumSize(230, 240)
        self.lbl_big_pv.setStyleSheet(
            "background-color: {0}; border-radius: 10px;".format(_active_theme_palette().get("page", "#1B1B19"))
        )
        preview_scroll = QtWidgets.QScrollArea()
        preview_scroll.setWidgetResizable(False)
        preview_scroll.setAlignment(Qt.AlignCenter)
        preview_scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
        preview_scroll.setMinimumSize(240, 240)
        preview_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        preview_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        preview_scroll.setWidget(self.lbl_big_pv)
        cr_lay.addWidget(preview_scroll, 1)
        self.lbl_pv_meta = QtWidgets.QLabel("")
        self.lbl_pv_meta.setObjectName("MutedText")
        self.lbl_pv_meta.setAlignment(Qt.AlignCenter)
        self.lbl_pv_meta.setWordWrap(True)
        cr_lay.addWidget(self.lbl_pv_meta)
        body.addWidget(card_r)

        layout.addLayout(body, 1)
        layout.addLayout(_make_footer_buttons(self, "Simpan PDF (Lossless)", self._save))
        self._refresh_list(0)

    def _get_thumb(self, orig_idx, rot):
        key = (orig_idx, rot % 360)
        if key not in self._thumb_cache:
            self._thumb_cache[key] = _render_pdf_page_pixmap(self.doc, orig_idx, 96, 128, rot)
        return self._thumb_cache[key]

    def _refresh_list(self, sel_row=0):
        self.lst.blockSignals(True)
        self.lst.clear()
        for pos, info in enumerate(self.pages, 1):
            rot_tag = " ({0}°)".format(info["rot"]) if info["rot"] else ""
            it = QtWidgets.QListWidgetItem("Hal {0}{1}".format(pos, rot_tag))
            it.setTextAlignment(Qt.AlignCenter)
            pm = self._get_thumb(info["idx"], info["rot"])
            if not pm.isNull():
                it.setIcon(QtGui.QIcon(pm))
            self.lst.addItem(it)
        self.lst.blockSignals(False)
        if 0 <= sel_row < self.lst.count():
            self.lst.setCurrentRow(sel_row)
        self._update_big_preview(self.lst.currentRow())

    def _update_big_preview(self, row):
        if not (0 <= row < len(self.pages)):
            self.lbl_big_pv.clear()
            return
        info = self.pages[row]
        pm = _render_pdf_page_pixmap(self.doc, info["idx"], 268, 380, info["rot"])
        if not pm.isNull():
            self.lbl_big_pv.setPixmap(pm)
        self.lbl_pv_title.setText("Urutan #{0} (Asli Hal {1})".format(row + 1, info["idx"] + 1))
        self.lbl_pv_meta.setText("Rotasi: {0}°  •  Total: {1} halaman".format(info["rot"], len(self.pages)))

    def _move_up(self):
        r = self.lst.currentRow()
        if r > 0:
            self.pages[r - 1], self.pages[r] = self.pages[r], self.pages[r - 1]
            self._refresh_list(r - 1)

    def _move_down(self):
        r = self.lst.currentRow()
        if 0 <= r < len(self.pages) - 1:
            self.pages[r + 1], self.pages[r] = self.pages[r], self.pages[r + 1]
            self._refresh_list(r + 1)

    def _rot(self, delta):
        r = self.lst.currentRow()
        if 0 <= r < len(self.pages):
            self.pages[r]["rot"] = (self.pages[r]["rot"] + delta) % 360
            self._refresh_list(r)

    def _delete_page(self):
        r = self.lst.currentRow()
        if 0 <= r < len(self.pages) and len(self.pages) > 1:
            self.pages.pop(r)
            self._refresh_list(min(r, len(self.pages) - 1))

    def _save(self):
        new_doc = fitz.open()
        for info in self.pages:
            new_doc.insert_pdf(self.doc, from_page=info["idx"], to_page=info["idx"])
            if info["rot"] != 0:
                p = new_doc.load_page(len(new_doc) - 1)
                p.set_rotation((p.rotation + info["rot"]) % 360)
        out_dir = resolve_out_dir(self.pdf_path, self.cfg)
        stem = os.path.splitext(os.path.basename(self.pdf_path))[0]
        out_p = get_unique_output_path(out_dir, stem + "_edited", ".pdf", bool(self.cfg.get("overwrite_existing", False)))
        new_doc.save(out_p, deflate=True)
        new_doc.close()
        self.doc.close()
        self.doc = None
        self.output_path = out_p
        self.accept()

    def done(self, r):
        try:
            if getattr(self, "doc", None) is not None:
                self.doc.close()
                self.doc = None
        except Exception:
            pass
        super(PdfPageEditorDialog, self).done(r)


# ---------------------------------------------------------------------------
# 5. PDF SPLIT / EXTRACT DIALOG WITH LIVE VISUAL PAGE THUMBNAILS & VIEWER
# ---------------------------------------------------------------------------
class PdfSplitDialog(QtWidgets.QDialog):
    def __init__(self, pdf_path, parent=None):
        super(PdfSplitDialog, self).__init__(parent)
        self.pdf_path = pdf_path
        self.doc = None
        self.total_pages = 0
        if HAS_FITZ and os.path.isfile(pdf_path):
            try:
                self.doc = fitz.open(pdf_path)
                self.total_pages = len(self.doc)
            except Exception:
                self.doc = None
                self.total_pages = 0

        self.resize(920, 640)
        layout = _setup_filee_dialog(
            self,
            "Filee Classic — Split / Pisah Halaman PDF",
            "Split / Pisah Halaman PDF",
            "{0}  •  {1} halaman  •  Centang halaman yang ingin dipisah/ekstrak dan lihat pratinjaunya di samping.".format(
                os.path.basename(pdf_path), self.total_pages
            ),
        )

        body = QtWidgets.QHBoxLayout()
        body.setSpacing(14)

        # Left pane: Visual thumbnail grid with checkboxes
        card_l, cl_lay = _make_card_frame((14, 14, 14, 14), 10)
        qrow = QtWidgets.QGridLayout()
        qrow.setHorizontalSpacing(6)
        qrow.setVerticalSpacing(6)
        for idx, (lbl, mode) in enumerate([
            ("Pilih Semua", "all"),
            ("Kosongkan", "none"),
            ("Ganjil", "odd"),
            ("Genap", "even"),
        ]):
            b = QtWidgets.QPushButton(lbl)
            b.setProperty("compact", True)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _c=False, m=mode: self._quick_select(m))
            qrow.addWidget(b, idx // 2, idx % 2)
        qrow.setColumnStretch(0, 1)
        qrow.setColumnStretch(1, 1)
        cl_lay.addLayout(qrow)

        self.lst_thumbs = QtWidgets.QListWidget()
        self.lst_thumbs.setViewMode(QtWidgets.QListView.IconMode)
        self.lst_thumbs.setIconSize(QSize(92, 122))
        self.lst_thumbs.setGridSize(QSize(124, 160))
        self.lst_thumbs.setResizeMode(QtWidgets.QListView.Adjust)
        self.lst_thumbs.setMovement(QtWidgets.QListView.Static)
        self.lst_thumbs.setSpacing(8)
        for i in range(self.total_pages):
            it = QtWidgets.QListWidgetItem("Halaman {0}".format(i + 1))
            it.setData(Qt.UserRole, i + 1)
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked)
            it.setTextAlignment(Qt.AlignCenter)
            if self.doc is not None and i < 60:
                pm = _render_pdf_page_pixmap(self.doc, i, 92, 122)
                if not pm.isNull():
                    it.setIcon(QtGui.QIcon(pm))
            self.lst_thumbs.addItem(it)
        self.lst_thumbs.currentRowChanged.connect(self._on_page_focused)
        self.lst_thumbs.itemChanged.connect(self._sync_range_from_checks)
        cl_lay.addWidget(self.lst_thumbs, 1)
        body.addWidget(card_l, 3)

        # Right pane: Large Page Preview + Split Options
        right_col = QtWidgets.QVBoxLayout()
        right_col.setSpacing(12)

        card_pv, pv_lay = _make_card_frame((14, 12, 14, 12), 8)
        card_pv.setMinimumWidth(280)
        self.lbl_pv_hdr = QtWidgets.QLabel("Pratinjau Halaman 1")
        self.lbl_pv_hdr.setFont(QtGui.QFont("Segoe UI", 10, QtGui.QFont.Bold))
        self.lbl_pv_hdr.setWordWrap(True)
        pv_lay.addWidget(self.lbl_pv_hdr)
        self.lbl_big_preview = QtWidgets.QLabel()
        self.lbl_big_preview.setAlignment(Qt.AlignCenter)
        self.lbl_big_preview.setMinimumSize(180, 150)
        self.lbl_big_preview.setStyleSheet(
            "background-color: {0}; border-radius: 10px;".format(_active_theme_palette().get("page", "#1B1B19"))
        )
        preview_scroll = QtWidgets.QScrollArea()
        preview_scroll.setWidgetResizable(False)
        preview_scroll.setAlignment(Qt.AlignCenter)
        preview_scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
        preview_scroll.setMinimumSize(200, 130)
        preview_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        preview_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        preview_scroll.setWidget(self.lbl_big_preview)
        pv_lay.addWidget(preview_scroll, 1)
        right_col.addWidget(card_pv, 1)

        card_opt, co_lay = _make_card_frame((14, 12, 14, 12), 8)
        card_opt.setMinimumWidth(280)
        lbl_r = QtWidgets.QLabel("Rentang Halaman Dipilih")
        lbl_r.setObjectName("MutedText")
        lbl_r.setWordWrap(True)
        self.ed_range = QtWidgets.QLineEdit("1-{0}".format(max(1, self.total_pages)))
        self.ed_range.setPlaceholderText("Contoh: 1-3, 5, 8-10 (kosong = semua)")
        co_lay.addWidget(lbl_r)
        co_lay.addWidget(self.ed_range)

        lbl_m = QtWidgets.QLabel("Mode Pemisahan")
        lbl_m.setObjectName("MutedText")
        self.cb_mode = QtWidgets.QComboBox()
        self.cb_mode.addItems([
            "Pisah jadi 1 PDF per halaman",
            "Ekstrak halaman terpilih jadi 1 PDF baru",
            "Pisah menjadi beberapa kelompok",
            "Pisah setiap N halaman",
            "Pisah berdasarkan bookmark / bab",
        ])
        self.cb_mode.setMinimumContentsLength(16)
        self.cb_mode.setSizeAdjustPolicy(QtWidgets.QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.cb_mode.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Fixed)
        co_lay.addWidget(lbl_m)
        co_lay.addWidget(self.cb_mode)
        self.lbl_groups = QtWidgets.QLabel("Kelompok halaman (pisahkan dengan ;)")
        self.lbl_groups.setObjectName("MutedText")
        self.ed_groups = QtWidgets.QLineEdit()
        self.ed_groups.setPlaceholderText("Contoh: 1-3;4-6;7-akhir")
        co_lay.addWidget(self.lbl_groups)
        co_lay.addWidget(self.ed_groups)
        self.lbl_chunk = QtWidgets.QLabel("Ukuran kelompok")
        self.lbl_chunk.setObjectName("MutedText")
        self.sp_chunk = QtWidgets.QSpinBox()
        self.sp_chunk.setRange(1, max(1, self.total_pages))
        self.sp_chunk.setValue(2)
        self.sp_chunk.setSuffix(" halaman per file")
        co_lay.addWidget(self.lbl_chunk)
        co_lay.addWidget(self.sp_chunk)

        self.lbl_bookmark = QtWidgets.QLabel("Tingkat bookmark awal bab")
        self.lbl_bookmark.setObjectName("MutedText")
        self.sp_bookmark = QtWidgets.QSpinBox()
        self.sp_bookmark.setRange(1, 10)
        self.sp_bookmark.setValue(1)
        self.lbl_bookmark_info = QtWidgets.QLabel()
        self.lbl_bookmark_info.setWordWrap(True)
        self.lbl_bookmark_info.setObjectName("MutedText")
        toc = self.doc.get_toc() if self.doc is not None else []
        self._bookmark_levels = sorted(set(int(row[0]) for row in toc if len(row) >= 3 and int(row[1]) > 0))
        self.lbl_bookmark_info.setText(
            "Bookmark tersedia: tingkat {0}.".format(", ".join(str(x) for x in self._bookmark_levels))
            if self._bookmark_levels else "PDF ini belum memiliki bookmark untuk dijadikan batas bab."
        )
        self.sp_bookmark.setEnabled(bool(self._bookmark_levels))
        bookmark_mode_item = self.cb_mode.model().item(4)
        if bookmark_mode_item is not None:
            bookmark_mode_item.setEnabled(bool(self._bookmark_levels))
        co_lay.addWidget(self.lbl_bookmark)
        co_lay.addWidget(self.sp_bookmark)
        co_lay.addWidget(self.lbl_bookmark_info)
        self.cb_mode.currentIndexChanged.connect(self._sync_split_mode_controls)
        options_scroll = QtWidgets.QScrollArea()
        options_scroll.setObjectName("PdfSplitOptionsScroll")
        options_scroll.setWidgetResizable(True)
        options_scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
        options_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        options_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        options_scroll.setMinimumWidth(280)
        options_scroll.setMinimumHeight(120)
        options_scroll.setWidget(card_opt)
        right_col.addWidget(options_scroll, 1)

        body.addLayout(right_col)
        layout.addLayout(body, 1)
        layout.addLayout(_make_footer_buttons(self, "Split / Pisah PDF", self.accept))

        if self.total_pages > 0:
            self.lst_thumbs.setCurrentRow(0)
            self._on_page_focused(0)
        self._sync_split_mode_controls()

    def _sync_split_mode_controls(self):
        mode = self.cb_mode.currentIndex()
        self.lbl_groups.setVisible(mode == 2)
        self.ed_groups.setVisible(mode == 2)
        self.lbl_chunk.setVisible(mode == 3)
        self.sp_chunk.setVisible(mode == 3)
        self.lbl_bookmark.setVisible(mode == 4)
        self.sp_bookmark.setVisible(mode == 4)
        self.lbl_bookmark_info.setVisible(mode == 4)

    def _quick_select(self, mode):
        self.lst_thumbs.blockSignals(True)
        for i in range(self.lst_thumbs.count()):
            it = self.lst_thumbs.item(i)
            pno = i + 1
            if mode == "all":
                chk = True
            elif mode == "none":
                chk = False
            elif mode == "odd":
                chk = (pno % 2 == 1)
            else:
                chk = (pno % 2 == 0)
            it.setCheckState(Qt.Checked if chk else Qt.Unchecked)
        self.lst_thumbs.blockSignals(False)
        self._sync_range_from_checks()

    def _sync_range_from_checks(self, _item=None):
        picked = []
        for i in range(self.lst_thumbs.count()):
            it = self.lst_thumbs.item(i)
            if it.checkState() == Qt.Checked:
                picked.append(int(it.data(Qt.UserRole)))
        self.ed_range.setText(_pages_to_range_str(picked))

    def _on_page_focused(self, row):
        if self.doc is None or not (0 <= row < self.total_pages):
            return
        self.lbl_pv_hdr.setText("Pratinjau Halaman {0} dari {1}".format(row + 1, self.total_pages))
        pm = _render_pdf_page_pixmap(self.doc, row, 290, 310)
        if not pm.isNull():
            self.lbl_big_preview.setPixmap(pm)

    def done(self, r):
        try:
            if getattr(self, "doc", None) is not None:
                self.doc.close()
                self.doc = None
        except Exception:
            pass
        super(PdfSplitDialog, self).done(r)

    def get_params(self):
        return {
            "page_range": self.ed_range.text().strip(),
            "split_mode": ("separate" if self.cb_mode.currentIndex() == 0 else
                           "extract_one" if self.cb_mode.currentIndex() == 1 else
                           "groups" if self.cb_mode.currentIndex() == 2 else
                           "chunks" if self.cb_mode.currentIndex() == 3 else "bookmarks"),
            "page_groups": self.ed_groups.text().strip(),
            "chunk_size": self.sp_chunk.value(),
            "bookmark_level": self.sp_bookmark.value(),
        }


# ---------------------------------------------------------------------------
# 6. MERGE ORDER DIALOG (WITH UNIFIED OUTPUT NAME & DESTINATION CONTROL)
# ---------------------------------------------------------------------------
class MergeOrderDialog(QtWidgets.QDialog):
    def __init__(self, files, cfg=None, out_ext=".pdf", default_suffix="_merged", parent=None):
        super(MergeOrderDialog, self).__init__(parent)
        self.files = list(files)
        self.cfg = dict(cfg or load_config())
        self.resize(580, 520)

        layout = _setup_filee_dialog(
            self,
            "Filee Classic — Atur Urutan Merge",
            "Atur Urutan & Nama Hasil Penggabungan",
            "Susun urutan file, lalu sesuaikan nama hasil (otomatis disarankan dari nama folder) sebelum digabung.",
        )
        card, c_lay = _make_card_frame((14, 14, 14, 14), 10)
        self.lst = QtWidgets.QListWidget()
        self._refresh()
        c_lay.addWidget(self.lst, 1)

        row = QtWidgets.QHBoxLayout()
        row.setSpacing(6)
        b_up = QtWidgets.QPushButton("Naik")
        b_up.clicked.connect(self._up)
        b_dn = QtWidgets.QPushButton("Turun")
        b_dn.clicked.connect(self._down)
        b_sort = QtWidgets.QPushButton("Urutkan A-Z")
        b_sort.clicked.connect(self._sort_az)
        row.addWidget(b_up)
        row.addWidget(b_dn)
        row.addWidget(b_sort)
        row.addStretch()
        c_lay.addLayout(row)
        layout.addWidget(card, 1)

        out_card, oc_lay = _make_card_frame((14, 12, 14, 12), 8)
        self.out_ctrl = SingleOutputControlWidget(self.files, out_ext, self.cfg, default_suffix=default_suffix, parent=self)
        oc_lay.addWidget(self.out_ctrl)
        layout.addWidget(out_card)

        foot = _make_footer_buttons(self, "Gabungkan Sekarang", self._on_accept)
        self._btn_ok = foot.itemAt(foot.count() - 1).widget()
        self.out_ctrl.validity_changed.connect(lambda ok, _m: self._btn_ok.setEnabled(bool(ok)))
        self._btn_ok.setEnabled(self.out_ctrl.is_valid())
        layout.addLayout(foot)

    def _on_accept(self):
        if self.out_ctrl.is_valid():
            self.accept()

    def get_params(self):
        return {
            "output_stem": self.out_ctrl.get_output_stem(),
            "output_dir": self.out_ctrl.get_output_dir(),
        }

    def _refresh(self, sel=0):
        self.lst.clear()
        for idx, p in enumerate(self.files, 1):
            self.lst.addItem("{0}. {1}".format(idx, os.path.basename(p)))
        if 0 <= sel < self.lst.count():
            self.lst.setCurrentRow(sel)

    def _up(self):
        r = self.lst.currentRow()
        if r > 0:
            self.files[r - 1], self.files[r] = self.files[r], self.files[r - 1]
            self._refresh(r - 1)

    def _down(self):
        r = self.lst.currentRow()
        if 0 <= r < len(self.files) - 1:
            self.files[r + 1], self.files[r] = self.files[r], self.files[r + 1]
            self._refresh(r + 1)

    def _sort_az(self):
        self.files.sort(key=lambda p: os.path.basename(p).lower())
        self._refresh(0)


# ---------------------------------------------------------------------------
# 7. VIDEO / AUDIO CUT CLIP DIALOG
# ---------------------------------------------------------------------------
class ClipCutDialog(QtWidgets.QDialog):
    def __init__(self, media_path, parent=None):
        super(ClipCutDialog, self).__init__(parent)
        self.resize(440, 250)
        layout = _setup_filee_dialog(
            self,
            "Filee Classic — Potong Klip " + os.path.basename(media_path),
            "Potong Klip (Cut Clip)",
            os.path.basename(media_path),
        )
        card, c_lay = _make_card_frame((16, 14, 16, 14), 10)
        form = QtWidgets.QFormLayout()
        form.setSpacing(10)
        self.ed_start = QtWidgets.QLineEdit("00:00:00")
        self.ed_end = QtWidgets.QLineEdit("00:00:30")
        self.chk_lossless = QtWidgets.QCheckBox("Salin stream tanpa ubah kualitas")
        self.chk_lossless.setChecked(True)
        form.addRow("Mulai (HH:MM:SS):", self.ed_start)
        form.addRow("Selesai (HH:MM:SS):", self.ed_end)
        c_lay.addLayout(form)
        c_lay.addWidget(self.chk_lossless)
        layout.addWidget(card)
        layout.addStretch()
        layout.addLayout(_make_footer_buttons(self, "Potong Klip", self.accept))

    def get_params(self):
        return {
            "start": self.ed_start.text().strip() or "00:00:00",
            "end": self.ed_end.text().strip(),
            "lossless": self.chk_lossless.isChecked(),
        }


# ---------------------------------------------------------------------------
# 8. BATCH RENAME DIALOG
# ---------------------------------------------------------------------------
class BatchRenameWorker(QtCore.QThread):
    progress_changed = QtCore.pyqtSignal(int, str)

    def __init__(self, rename_plan, parent=None):
        super(BatchRenameWorker, self).__init__(parent)
        self.rename_plan = list(rename_plan or [])
        self._cancel_event = threading.Event()
        self.success = False
        self.cancelled = False
        self.message = ""
        self.renamed = []

    def run(self):
        try:
            self.renamed = apply_batch_rename(
                self.rename_plan,
                cancel_check=self._cancel_event.is_set,
                progress_callback=self.progress_changed.emit,
            )
            self.success = True
            self.message = "Berhasil mengganti nama {0} file.".format(len(self.renamed))
        except BatchRenameCancelled as exc:
            self.cancelled = True
            self.message = str(exc)
        except BatchRenameError as exc:
            self.message = str(exc)
        except Exception as exc:
            self.message = "Rename gagal karena error sistem: " + str(exc)

    def cancel(self):
        self._cancel_event.set()


class BatchRenameDialog(QtWidgets.QDialog):
    def __init__(self, files, parent=None):
        super(BatchRenameDialog, self).__init__(parent)
        self.files = [os.path.abspath(path) for path in files]
        self.renamed_count = 0
        self.renamed_paths = []
        self.setMinimumSize(620, 390)
        self.resize(760, 520)
        self._rename_worker = None
        layout = _setup_filee_dialog(
            self, "Filee — Ganti Nama", "Ganti Nama",
            "Atur pola, periksa pratinjau, lalu terapkan dengan pemulihan otomatis.",
        )
        body_scroll = QtWidgets.QScrollArea()
        body_scroll.setObjectName("DialogBodyScroll")
        body_scroll.setWidgetResizable(True)
        body_scroll.setFrameShape(QtWidgets.QFrame.NoFrame)
        body_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        body_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        body = QtWidgets.QWidget()
        body_layout = QtWidgets.QVBoxLayout(body)
        body_layout.setContentsMargins(0, 0, 4, 0)
        body_layout.setSpacing(10)
        body_scroll.setWidget(body)
        layout.addWidget(body_scroll, 1)
        pattern_box = QtWidgets.QGroupBox("Pola nama")
        form = QtWidgets.QFormLayout()
        form.setContentsMargins(12, 12, 12, 12)
        form.setHorizontalSpacing(12)
        form.setVerticalSpacing(8)
        self.ed_prefix = QtWidgets.QLineEdit()
        self.ed_suffix = QtWidgets.QLineEdit()
        self.ed_find = QtWidgets.QLineEdit()
        self.ed_replace = QtWidgets.QLineEdit()
        self.chk_num = QtWidgets.QCheckBox("Tambah Nomor Urut")
        self.chk_num.setToolTip("Tambahkan _001, _002, dan seterusnya.")

        for w in (self.ed_prefix, self.ed_suffix, self.ed_find, self.ed_replace):
            w.textChanged.connect(self._update_preview)
        self.chk_num.toggled.connect(self._update_preview)

        form.addRow("Awalan:", self.ed_prefix)
        form.addRow("Akhiran:", self.ed_suffix)
        form.addRow("Cari Teks:", self.ed_find)
        form.addRow("Ganti Dengan:", self.ed_replace)
        form.addRow(self.chk_num)
        pattern_box.setLayout(form)
        body_layout.addWidget(pattern_box)
        self.tbl = QtWidgets.QTableWidget(len(self.files), 3)
        self.tbl.setHorizontalHeaderLabels(["Nama Lama", "Nama Baru (Pratinjau)", "Status"])
        self.tbl.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.tbl.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        self.tbl.setAlternatingRowColors(True)
        self.tbl.verticalHeader().setVisible(False)
        self.tbl.setWordWrap(False)
        self.tbl.setHorizontalScrollMode(QtWidgets.QAbstractItemView.ScrollPerPixel)
        self.tbl.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.tbl.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        header = self.tbl.horizontalHeader()
        header.setSectionResizeMode(0, QtWidgets.QHeaderView.Interactive)
        header.setSectionResizeMode(1, QtWidgets.QHeaderView.Interactive)
        header.setSectionResizeMode(2, QtWidgets.QHeaderView.Stretch)
        self.tbl.setColumnWidth(0, 190)
        self.tbl.setColumnWidth(1, 220)
        row_height = max(32, self.tbl.fontMetrics().height() + 14)
        self.tbl.verticalHeader().setSectionResizeMode(QtWidgets.QHeaderView.Fixed)
        self.tbl.verticalHeader().setDefaultSectionSize(row_height)
        self.tbl.setMinimumHeight(150)
        body_layout.addWidget(self.tbl, 1)

        self.lbl_status = QtWidgets.QLabel()
        self.lbl_status.setObjectName("MutedText")
        self.lbl_status.setWordWrap(True)
        self.lbl_status.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Preferred)
        body_layout.addWidget(self.lbl_status)

        self.progress_bar = QtWidgets.QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(True)
        self.progress_bar.hide()
        body_layout.addWidget(self.progress_bar)

        btns = QtWidgets.QHBoxLayout()
        btns.addStretch()
        self.btn_cancel = QtWidgets.QPushButton("Batal")
        self.btn_cancel.clicked.connect(self._cancel_or_close)
        self.btn_apply = QtWidgets.QPushButton("Terapkan")
        self.btn_apply.setObjectName("PrimaryBtn")
        self.btn_apply.setDefault(True)
        self.btn_apply.clicked.connect(self._apply)
        btns.addWidget(self.btn_cancel)
        btns.addWidget(self.btn_apply)
        layout.addLayout(btns)
        self._update_preview()

    def _update_preview(self):
        self._rename_plan = plan_batch_rename(
            self.files, self.ed_prefix.text(), self.ed_suffix.text(),
            self.ed_find.text(), self.ed_replace.text(), self.chk_num.isChecked(),
        )
        blocked = 0
        changed = 0
        for i, row in enumerate(self._rename_plan):
            source_item = QtWidgets.QTableWidgetItem(row["old_name"])
            source_item.setToolTip(row["source"])
            destination_item = QtWidgets.QTableWidgetItem(row["new_name"])
            destination_item.setToolTip(row["destination"])
            self.tbl.setItem(i, 0, source_item)
            self.tbl.setItem(i, 1, destination_item)
            status_item = QtWidgets.QTableWidgetItem(row["detail"])
            status_item.setToolTip(row["detail"])
            if row["status"] == "blocked":
                status_item.setForeground(QColor(_active_theme_palette().get("error", "#F09595")))
                blocked += 1
            elif row["status"] in ("unchanged", "adjusted"):
                status_item.setForeground(QColor(_active_theme_palette().get("warning", "#EF9F27")))
                if row["status"] == "adjusted":
                    changed += 1
            else:
                status_item.setForeground(QColor(_active_theme_palette().get("success", "#5DCAA5")))
                changed += 1
            self.tbl.setItem(i, 2, status_item)
        unchanged = sum(row["status"] == "unchanged" for row in self._rename_plan)
        if not self.files:
            self.lbl_status.setText("Pilih file atau folder.")
        else:
            self.lbl_status.setText("{0} siap · {1} benturan/masalah · {2} tidak berubah".format(
                changed, blocked, unchanged))
        self.btn_apply.setEnabled(bool(changed) and blocked == 0)

    def _apply(self):
        if self._rename_worker is not None and self._rename_worker.isRunning():
            return
        self._rename_worker = BatchRenameWorker(self._rename_plan, self)
        self._rename_worker.progress_changed.connect(self._on_rename_progress)
        self._rename_worker.finished.connect(self._on_rename_finished)
        self.progress_bar.setValue(0)
        self.progress_bar.show()
        self.lbl_status.setText("Menyiapkan...")
        for widget in (self.ed_prefix, self.ed_suffix, self.ed_find, self.ed_replace,
                       self.chk_num, self.tbl, self.btn_apply):
            widget.setEnabled(False)
        self.btn_cancel.setText("Batalkan")
        self._rename_worker.start()

    def _on_rename_progress(self, progress, message):
        self.progress_bar.setValue(max(0, min(100, int(progress))))
        self.lbl_status.setText(message)

    def _cancel_or_close(self):
        worker = self._rename_worker
        if worker is not None and worker.isRunning():
            worker.cancel()
            self.btn_cancel.setEnabled(False)
            self.lbl_status.setText("Membatalkan dan memulihkan nama...")
            return
        super(BatchRenameDialog, self).reject()

    def reject(self):
        worker = self._rename_worker
        if worker is not None and worker.isRunning():
            self._cancel_or_close()
            return
        super(BatchRenameDialog, self).reject()

    def closeEvent(self, event):
        worker = self._rename_worker
        if worker is not None and worker.isRunning():
            self._cancel_or_close()
            event.ignore()
            return
        super(BatchRenameDialog, self).closeEvent(event)

    def _on_rename_finished(self):
        worker = self._rename_worker
        if worker is None:
            return
        self._rename_worker = None
        worker.deleteLater()
        self.progress_bar.hide()
        self.btn_cancel.setEnabled(True)
        self.btn_cancel.setText("Tutup" if worker.success else "Batal")
        if worker.success:
            self.renamed_paths = [destination for _source, destination in worker.renamed]
            self.renamed_count = len(worker.renamed)
            self.accept()
            return
        for widget in (self.ed_prefix, self.ed_suffix, self.ed_find, self.ed_replace,
                       self.chk_num, self.tbl):
            widget.setEnabled(True)
        self._update_preview()
        self.lbl_status.setText(worker.message)
        if not worker.cancelled:
            QtWidgets.QMessageBox.warning(self, "Ganti Nama Batch", worker.message)


# ---------------------------------------------------------------------------
# 9. CUSTOM TARGET-SIZE COMPRESS DIALOG (HONEST TARGET + PRIORITY + NAMING)
# ---------------------------------------------------------------------------
class CustomCompressDialog(QtWidgets.QDialog):
    def __init__(self, files, is_pdf=False, cfg=None, parent=None):
        super(CustomCompressDialog, self).__init__(parent)
        self.files = list(files or [])
        self.is_pdf = bool(is_pdf)
        self.cfg = dict(cfg or load_config())
        self.resize(620 if len(self.files) > 1 else 540, 620 if len(self.files) > 1 else 510)

        first_size_kb = 0.0
        try:
            if self.files and os.path.isfile(self.files[0]):
                first_size_kb = os.path.getsize(self.files[0]) / 1024.0
        except Exception:
            pass

        info_txt = "{0} ({1:.1f} KB)".format(os.path.basename(self.files[0]), first_size_kb) if self.files else ""
        if len(self.files) > 1:
            info_txt = "{0} file dipilih".format(len(self.files))

        layout = _setup_filee_dialog(
            self,
            "Filee Classic — Kompres Target Ukuran",
            "Kompres Target Ukuran",
            info_txt,
        )

        body = _scroll_dialog_body(self, layout)

        # Target & Strategy Card
        card, c_lay = _make_card_frame((16, 12, 16, 12), 10)
        form = QtWidgets.QFormLayout()
        form.setSpacing(8)
        target_row = QtWidgets.QHBoxLayout()
        self.sp_target = QtWidgets.QSpinBox()
        self.sp_target.setRange(1, 500000)
        default_kb = 500 if is_pdf else 300
        if first_size_kb > 40:
            default_kb = max(30, min(default_kb, int(first_size_kb * 0.6)))
        self.sp_target.setValue(default_kb)
        self.cb_unit = QtWidgets.QComboBox()
        self.cb_unit.addItems(["KB", "MB"])
        target_row.addWidget(self.sp_target, 1)
        target_row.addWidget(self.cb_unit)
        form.addRow("Target Maksimal:", target_row)

        preset_row = QtWidgets.QHBoxLayout()
        preset_row.setSpacing(6)
        for label, val, unit_idx in [("200 KB", 200, 0), ("500 KB", 500, 0), ("1 MB", 1, 1), ("2 MB", 2, 1)]:
            b = QtWidgets.QPushButton(label)
            b.clicked.connect(lambda _chk=False, v=val, u=unit_idx: (self.cb_unit.setCurrentIndex(u), self.sp_target.setValue(v)))
            preset_row.addWidget(b)
        form.addRow("Preset Cepat:", preset_row)

        # Honest Strategy Choice: Quality Priority vs Size Priority
        prio_box = QtWidgets.QVBoxLayout()
        prio_box.setSpacing(4)
        self.rb_quality = QtWidgets.QRadioButton("Prioritas Kualitas")
        self.rb_size = QtWidgets.QRadioButton("Prioritas Ukuran")
        # Preserve detail first, and resize only when compression alone cannot reach target.
        self.rb_quality.setChecked(True)
        prio_box.addWidget(self.rb_quality)
        prio_box.addWidget(self.rb_size)
        self.lbl_strategy = QtWidgets.QLabel()
        self.lbl_strategy.setObjectName("MutedText")
        self.lbl_strategy.setWordWrap(True)
        prio_box.addWidget(self.lbl_strategy)
        form.addRow("Strategi:", prio_box)

        self.cb_profile = QtWidgets.QComboBox()
        self.cb_profile.addItems(["Kualitas Tinggi", "Seimbang", "Ukuran Kecil"])
        self.cb_profile.setToolTip("Preset strategi dan kualitas minimum; masih bisa disesuaikan manual.")
        self.cb_profile.currentIndexChanged.connect(self._apply_compression_profile)
        form.addRow("Profil:", self.cb_profile)

        # Keep chk_safe alias for backward compatibility with existing tests
        self.chk_safe = self.rb_quality

        self.sp_min_q = QtWidgets.QSpinBox()
        self.sp_min_q.setRange(55, 95)
        self.sp_min_q.setValue(80)
        self.sp_min_q.setSuffix(" %")
        form.addRow("Kualitas Minimum:", self.sp_min_q)
        self.rb_quality.toggled.connect(self._on_priority_changed)
        self._on_priority_changed(True)

        c_lay.addLayout(form)

        # Explicit PDF rasterization transparency warning
        self.chk_allow_raster = QtWidgets.QCheckBox(
            "Izinkan halaman PDF diubah menjadi gambar"
        )
        self.chk_allow_raster.setChecked(False)
        self.lbl_pdf_warn = QtWidgets.QLabel(
            "PDF bisa menjadi gambar; teks hasil tidak bisa dicari atau dipilih."
        )
        self.lbl_pdf_warn.setWordWrap(True)
        self.lbl_pdf_warn.setStyleSheet(
            ("color: {0}; background-color: rgba(245, 158, 11, 0.12); "
             "border: 1px solid rgba(245, 158, 11, 0.45); border-radius: 8px; padding: 8px; font-size: 8.6pt;").format(_active_theme_palette()["warning"])
        )
        if self.is_pdf:
            c_lay.addWidget(self.chk_allow_raster)
            c_lay.addWidget(self.lbl_pdf_warn)
        body.addWidget(card)

        # Output Naming & Destination Card (P1.1)
        out_card, oc_lay = _make_card_frame((14, 12, 14, 12), 8)
        def _ext_for(p):
            if self.is_pdf:
                return ".pdf"
            return image_compression_extension(p)

        if len(self.files) <= 1:
            self.naming_single = SingleOutputControlWidget(
                self.files, _ext_for(self.files[0]) if self.files else ".pdf", self.cfg, default_suffix="_custom", parent=self
            )
            self.naming_multi = None
            oc_lay.addWidget(self.naming_single)
        else:
            self.naming_single = None
            self.naming_multi = MultiFileOutputNamingWidget(
                self.files, _ext_for, self.cfg, default_suffix="_custom", parent=self
            )
            oc_lay.addWidget(self.naming_multi)
        body.addWidget(out_card)
        body.addStretch()

        foot = _make_footer_buttons(self, "Mulai Kompres", self._on_accept)
        self._btn_ok = foot.itemAt(foot.count() - 1).widget()
        active_ctrl = self.naming_multi if self.naming_multi is not None else self.naming_single
        active_ctrl.validity_changed.connect(lambda ok, _m: self._btn_ok.setEnabled(bool(ok)))
        self._btn_ok.setEnabled(active_ctrl.is_valid())
        layout.addLayout(foot)

    def _apply_compression_profile(self, index):
        profiles = ((True, 88), (True, 75), (False, 55))
        quality_first, min_quality = profiles[max(0, min(2, int(index)))]
        self.rb_quality.setChecked(quality_first)
        self.rb_size.setChecked(not quality_first)
        self.sp_min_q.setValue(min_quality)

    def _on_priority_changed(self, is_quality):
        self.sp_min_q.setEnabled(bool(is_quality))
        if is_quality:
            description = ("Optimalkan PDF dengan pengaturan kualitas lebih tinggi."
                           if self.is_pdf else
                           "Pertahankan resolusi asli. Hasil bisa melebihi target.")
        else:
            description = "Kualitas dan resolusi dapat turun untuk mengejar target."
        self.lbl_strategy.setText(description)

    def _on_accept(self):
        active_ctrl = self.naming_multi if self.naming_multi is not None else self.naming_single
        if active_ctrl.is_valid():
            self.accept()

    def get_params(self):
        val = self.sp_target.value()
        mult = 1024 * 1024 if self.cb_unit.currentText() == "MB" else 1024
        is_quality = self.rb_quality.isChecked()
        if self.naming_multi is not None:
            out_dir = self.naming_multi.get_output_dir()
            stem_map = self.naming_multi.get_stem_map()
        else:
            out_dir = self.naming_single.get_output_dir()
            stem_map = {os.path.abspath(self.files[0]): self.naming_single.get_output_stem()} if self.files else {}
        return {
            "target_bytes": val * mult,
            "priority": "quality" if is_quality else "size",
            "anti_pecah": is_quality,
            "min_quality": self.sp_min_q.value() if is_quality else 55,
            "allow_pdf_raster": self.chk_allow_raster.isChecked() if self.is_pdf else False,
            "output_dir": out_dir,
            "stem_map": stem_map,
        }


class CompressionReportDialog(QtWidgets.QDialog):
    """
    Honest post-compression report dialog:
    - Shows Target vs Actual size for every file.
    - NEVER claims target was met when actual_bytes > target_bytes.
    - Offers a new compression pass when a file exceeds its target.
    """
    def __init__(self, reports, parent=None):
        super(CompressionReportDialog, self).__init__(parent)
        self.reports = list(reports or [])
        self.retry_harder = False
        self.unmet_items = [r for r in self.reports if not r.get("target_met", False)]
        self.retry_items = [
            item for item in self.unmet_items
            if item.get("priority") != "size_harder"
            and (not item.get("is_pdf") or item.get("allow_pdf_raster", True))
        ]
        self.resize(650, 390)

        met_cnt = len(self.reports) - len(self.unmet_items)
        all_met = (len(self.unmet_items) == 0 and len(self.reports) > 0)
        title_t = "Target Kompresi Tercapai" if all_met else "Laporan Kompresi — Target Belum Sepenuhnya Tercapai"
        sub_t = (
            "{0} dari {1} file berhasil memenuhi target ukuran.".format(met_cnt, len(self.reports))
            if all_met else
            "{0} dari {1} file masih melebihi target. Hasil sudah tersimpan. Kompresi lanjutan dapat menurunkan kualitas atau resolusi.".format(
                len(self.unmet_items), len(self.reports)
            )
        )
        lay = _setup_filee_dialog(self, "Filee Classic — Laporan Kompresi", title_t, sub_t)

        card, c_lay = _make_card_frame((12, 12, 12, 12), 8)
        self.tbl = QtWidgets.QTableWidget(len(self.reports), 5)
        self.tbl.setObjectName("CompressionResults")
        self.tbl.setHorizontalHeaderLabels(["File Hasil", "Awal", "Target", "Aktual", "Status"])
        self.tbl.verticalHeader().setVisible(False)
        self.tbl.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        self.tbl.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
        hdr = self.tbl.horizontalHeader()
        hdr.setSectionResizeMode(0, QtWidgets.QHeaderView.Stretch)
        for col_i in (1, 2, 3, 4):
            hdr.setSectionResizeMode(col_i, QtWidgets.QHeaderView.ResizeToContents)

        any_raster = False
        for row_i, rep in enumerate(self.reports):
            fname = os.path.basename(rep.get("out", ""))
            orig_s = format_bytes_human(rep.get("orig_bytes", 0))
            targ_s = format_bytes_human(rep.get("target_bytes", 0))
            act_s = format_bytes_human(rep.get("actual_bytes", 0))
            met = bool(rep.get("target_met", False))
            if rep.get("rasterized"):
                any_raster = True
            diff_b = max(0, int(rep.get("actual_bytes", 0)) - int(rep.get("target_bytes", 0)))
            status_s = "Tercapai" if met else "Belum Tercapai"

            vals = [fname, orig_s, targ_s, act_s, status_s]
            for c_i, val in enumerate(vals):
                it = QtWidgets.QTableWidgetItem(val)
                it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                if c_i == 0:
                    it.setToolTip(rep.get("out", "") or fname)
                if c_i == 4:
                    palette = _active_theme_palette()
                    tone = palette["success" if met else "error"]
                    it.setForeground(QtGui.QColor(tone))
                    it.setIcon(get_svg_icon("check" if met else "alert", tone, 14))
                    if not met:
                        it.setToolTip("Melebihi target sebesar {0}.".format(format_bytes_human(diff_b)))
                self.tbl.setItem(row_i, c_i, it)

        c_lay.addWidget(self.tbl, 1)

        if any_raster:
            lbl_r = QtWidgets.QLabel(
                "PDF diubah menjadi gambar; teks hasil tidak dapat dicari atau dipilih."
            )
            lbl_r.setWordWrap(True)
            lbl_r.setStyleSheet("color: {0}; font-size: 8.6pt;".format(_active_theme_palette()["warning"]))
            c_lay.addWidget(lbl_r)
        lay.addWidget(card, 1)

        btn_row = QtWidgets.QHBoxLayout()
        btn_row.setSpacing(8)
        btn_open = QtWidgets.QPushButton("Buka Hasil")
        btn_open.setIcon(get_svg_icon("file", _active_theme_palette().get("text", "#FFFFFF"), 16))
        btn_open.clicked.connect(self._open_result)
        self.tbl.itemDoubleClicked.connect(lambda _item: self._open_result())
        if self.reports:
            self.tbl.selectRow(0)
        btn_open.setEnabled(bool(self.reports))
        btn_row.addWidget(btn_open)
        btn_copy = QtWidgets.QPushButton("Salin Lokasi")
        btn_copy.setIcon(get_svg_icon("copy", _active_theme_palette().get("text", "#FFFFFF"), 16))
        btn_copy.setToolTip("Salin path lengkap file hasil yang dipilih.")
        btn_copy.setEnabled(bool(self.reports))
        btn_copy.clicked.connect(self._copy_result_path)
        btn_row.addWidget(btn_copy)
        copy_shortcut = QtWidgets.QShortcut(QtGui.QKeySequence.Copy, self.tbl)
        copy_shortcut.setContext(Qt.WidgetWithChildrenShortcut)
        copy_shortcut.activated.connect(self._copy_result_path)
        if self.retry_items:
            btn_harder = QtWidgets.QPushButton("Kompres Lagi")
            btn_harder.setToolTip("Kualitas atau resolusi dapat turun.")
            btn_harder.setCursor(Qt.PointingHandCursor)
            btn_harder.clicked.connect(self._choose_harder)
            btn_row.addWidget(btn_harder)
        btn_row.addStretch()
        btn_keep = QtWidgets.QPushButton("Selesai")
        btn_keep.setObjectName("PrimaryBtn")
        btn_keep.setDefault(True)
        btn_keep.setCursor(Qt.PointingHandCursor)
        btn_keep.clicked.connect(self.accept)
        btn_row.addWidget(btn_keep)
        lay.addLayout(btn_row)

    def _selected_result_path(self):
        row = self.tbl.currentRow()
        path = self.reports[row].get("out", "") if 0 <= row < len(self.reports) else ""
        return os.path.abspath(path) if path else ""

    def _copy_result_path(self):
        path = self._selected_result_path()
        if path:
            QtWidgets.QApplication.clipboard().setText(path)
            QtWidgets.QToolTip.showText(QtGui.QCursor.pos(), "Lokasi disalin", self)

    def _open_result(self):
        path = self._selected_result_path()
        if not path:
            return
        if not os.path.isfile(path) or not QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(os.path.abspath(path))):
            QtWidgets.QMessageBox.warning(self, "Buka Hasil", "File hasil tidak dapat dibuka.")

    def _choose_harder(self):
        self.retry_harder = True
        self.accept()


# ---------------------------------------------------------------------------
# 9B. ARCHIVE DIALOG (CONCISE + ENTER DEFAULT + COLLAPSIBLE ADVANCED)
# ---------------------------------------------------------------------------
class ArchiveDialog(QtWidgets.QDialog):
    """
    Concise Archive creation dialog opened for ZIP / 7z / RAR:
    - Auto-suggested output name (from folder/file) & destination folder.
    - Enter key immediately runs with defaults.
    - Supports Combined vs Separate-per-item mode (with multi-file naming preview).
    - Collapsible Advanced options: Split Volume (with exact presets & WhatsApp/Gmail/FAT32 notes),
      AES-256 Password, Compression Level, Folder Structure, and Post-Creation Integrity Check.
    """
    def __init__(self, files, fmt="zip", cfg=None, parent=None):
        super(ArchiveDialog, self).__init__(parent)
        self.files = list(files or [])
        self.fmt = str(fmt or "zip").lower()
        self.cfg = dict(cfg or load_config())
        self.ext = ".zip" if self.fmt == "zip" else (".7z" if self.fmt == "7z" else ".rar")
        self.resize(560, 340)

        has_rar = bool(find_rar(self.cfg))
        has_7z = bool(find_7zip(self.cfg))
        self._rar_missing = (self.fmt == "rar" and not has_rar)

        cnt_txt = "{0} item dipilih".format(len(self.files))
        if len(self.files) == 1:
            cnt_txt = os.path.basename(os.path.normpath(self.files[0]))
        lay = _setup_filee_dialog(
            self,
            "Filee Classic — Buat Arsip " + self.fmt.upper(),
            "Buat Arsip " + self.fmt.upper(),
            cnt_txt + "  •  Tekan Enter untuk langsung menjalankan dengan nilai bawaan.",
        )

        body = _scroll_dialog_body(self, lay)

        if self._rar_missing:
            warn_rar = QtWidgets.QLabel(
                "RAR perlu WinRAR. Pilih Rar.exe di menu Mesin atau gunakan ZIP/7z."
            )
            warn_rar.setWordWrap(True)
            warn_rar.setStyleSheet(
                ("color: {0}; background-color: rgba(239, 68, 68, 0.14); "
                 "border: 1px solid #EF4444; border-radius: 10px; padding: 10px; font-weight: bold;").format(_active_theme_palette()["error"])
            )
            body.addWidget(warn_rar)

        # Primary compact card: Mode + Output Naming
        main_card, mc_lay = _make_card_frame((14, 12, 14, 12), 10)

        self.rb_combined = QtWidgets.QRadioButton("Satu Arsip")
        self.rb_separate = QtWidgets.QRadioButton("Arsip Terpisah")
        self.rb_combined.setChecked(True)
        if len(self.files) > 1:
            mode_row = QtWidgets.QHBoxLayout()
            mode_row.setSpacing(12)
            mode_row.addWidget(self.rb_combined)
            mode_row.addWidget(self.rb_separate)
            mode_row.addStretch()
            mc_lay.addLayout(mode_row)
            self.rb_combined.toggled.connect(self._on_mode_changed)

        self.naming_single = SingleOutputControlWidget(self.files, self.ext, self.cfg, default_suffix="", parent=self)
        mc_lay.addWidget(self.naming_single)

        self.naming_multi = None
        if len(self.files) > 1:
            self.naming_multi = MultiFileOutputNamingWidget(
                self.files, lambda _p: self.ext, self.cfg, default_suffix="", parent=self
            )
            self.naming_multi.setVisible(False)
            mc_lay.addWidget(self.naming_multi)

        body.addWidget(main_card)

        # Collapsible Advanced Options toggle button
        self.btn_adv = QtWidgets.QPushButton("▸  Opsi Lanjutan")
        self.btn_adv.setToolTip("Atur volume, password, level, dan uji arsip.")
        self.btn_adv.setCheckable(True)
        self.btn_adv.setChecked(False)
        self.btn_adv.setCursor(Qt.PointingHandCursor)
        self.btn_adv.setStyleSheet("text-align: left; padding: 8px 12px; font-weight: bold;")
        self.btn_adv.toggled.connect(self._toggle_advanced)
        body.addWidget(self.btn_adv)

        # Collapsible Advanced Container (hidden by default)
        self.adv_card, adv_lay = _make_card_frame((14, 12, 14, 12), 8)
        self.adv_card.setVisible(False)
        aform = QtWidgets.QFormLayout()
        aform.setSpacing(8)

        # Split Volume selector + custom row + accurate platform limit note
        self.cb_split = QtWidgets.QComboBox()
        for key, lbl, _b in SPLIT_VOLUME_PRESETS:
            self.cb_split.addItem(lbl, key)
        self.cb_split.currentIndexChanged.connect(self._on_split_changed)
        aform.addRow("Pecah Volume (Split):", self.cb_split)

        self.custom_split_w = QtWidgets.QWidget()
        cs_row = QtWidgets.QHBoxLayout(self.custom_split_w)
        cs_row.setContentsMargins(0, 0, 0, 0)
        cs_row.setSpacing(6)
        self.sp_split_val = QtWidgets.QDoubleSpinBox()
        self.sp_split_val.setRange(1.0, 100000.0)
        self.sp_split_val.setDecimals(1)
        self.sp_split_val.setValue(50.0)
        self.cb_split_unit = QtWidgets.QComboBox()
        for u_lbl, _m in SPLIT_UNITS:
            self.cb_split_unit.addItem(u_lbl)
        cs_row.addWidget(self.sp_split_val, 1)
        cs_row.addWidget(self.cb_split_unit)
        self.custom_split_w.setVisible(False)
        aform.addRow("Ukuran Kustom:", self.custom_split_w)

        self.lbl_split_note = QtWidgets.QLabel(SPLIT_LIMIT_NOTE)
        self.lbl_split_note.setObjectName("MutedText")
        self.lbl_split_note.setWordWrap(True)
        self.lbl_split_note.setStyleSheet("font-size: 8.4pt;")
        aform.addRow("", self.lbl_split_note)

        # Password / AES-256 encryption
        pw_row = QtWidgets.QHBoxLayout()
        pw_row.setSpacing(6)
        self.ed_pw = QtWidgets.QLineEdit()
        self.ed_pw.setEchoMode(QtWidgets.QLineEdit.Password)
        self.ed_pw.setPlaceholderText("Kosong = tanpa password (AES-256)")
        self.ed_pw2 = QtWidgets.QLineEdit()
        self.ed_pw2.setEchoMode(QtWidgets.QLineEdit.Password)
        self.ed_pw2.setPlaceholderText("Konfirmasi password")
        self.chk_show_pw = QtWidgets.QCheckBox("Lihat")
        self.chk_show_pw.toggled.connect(self._toggle_pw_vis)
        pw_row.addWidget(self.ed_pw, 1)
        pw_row.addWidget(self.ed_pw2, 1)
        pw_row.addWidget(self.chk_show_pw)
        aform.addRow("Password (AES-256):", pw_row)

        if self.fmt == "zip":
            self.lbl_pw_compat = QtWidgets.QLabel(
                "Explorer tidak mendukung ZIP AES-256. Gunakan Filee, 7-Zip, atau WinRAR."
            )
            self.lbl_pw_compat.setObjectName("MutedText")
            self.lbl_pw_compat.setWordWrap(True)
            self.lbl_pw_compat.setStyleSheet("font-size: 8.3pt;")
            aform.addRow("", self.lbl_pw_compat)
        elif self.fmt == "rar":
            rar_bin = find_rar(self.cfg)
            if rar_bin and os.path.basename(rar_bin).lower() == "winrar.exe":
                lbl_wr = QtWidgets.QLabel(
                    "WinRAR GUI tidak mendukung password otomatis. Pilih Rar.exe di menu Mesin."
                )
                lbl_wr.setStyleSheet("color: {0}; font-size: 8.3pt;".format(_active_theme_palette()["warning"]))
                lbl_wr.setWordWrap(True)
                aform.addRow("", lbl_wr)

        # Compression Level
        self.cb_level = QtWidgets.QComboBox()
        for lvl_val, lvl_lbl in [
            (0, "Store — Tanpa kompresi (Tercepat)"),
            (1, "Cepat (Level 1)"),
            (5, "Normal (Level 5 — Direkomendasikan)"),
            (7, "Maksimal (Level 7)"),
            (9, "Ultra (Level 9 — Paling kecil, lebih lambat)"),
        ]:
            self.cb_level.addItem(lvl_lbl, lvl_val)
        self.cb_level.setCurrentIndex(2)
        aform.addRow("Level Kompresi:", self.cb_level)

        # Folder Structure
        self.cb_struct = QtWidgets.QComboBox()
        self.cb_struct.addItem("Pertahankan struktur folder (anti-benturan otomatis)", "keep")
        self.cb_struct.addItem("Ratakan semua file ke root arsip", "flatten")
        aform.addRow("Struktur Folder:", self.cb_struct)

        # Integrity verification after create
        self.chk_verify = QtWidgets.QCheckBox("Uji integritas arsip secara otomatis setelah selesai dibuat")
        self.chk_verify.setChecked(True)
        aform.addRow("", self.chk_verify)

        if self.fmt in ("zip", "7z") and not has_7z:
            lbl_7z = QtWidgets.QLabel("Catatan: 7za.exe / 7z.exe tidak ditemukan; split volume dan AES-256 tidak tersedia.")
            lbl_7z.setStyleSheet("color: {0}; font-size: 8.5pt;".format(_active_theme_palette()["warning"]))
            lbl_7z.setWordWrap(True)
            aform.addRow("", lbl_7z)

        adv_lay.addLayout(aform)
        body.addWidget(self.adv_card)
        body.addStretch()

        foot = _make_footer_buttons(self, "Buat Arsip " + self.fmt.upper(), self._on_accept)
        self._btn_ok = foot.itemAt(foot.count() - 1).widget()
        self.naming_single.validity_changed.connect(self._sync_ok_enabled)
        if self.naming_multi is not None:
            self.naming_multi.validity_changed.connect(self._sync_ok_enabled)
        self._sync_ok_enabled()
        lay.addLayout(foot)

    def _on_mode_changed(self, is_combined):
        self.naming_single.setVisible(bool(is_combined))
        if self.naming_multi is not None:
            self.naming_multi.setVisible(not bool(is_combined))
        self._sync_ok_enabled()
        self.adjustSize()

    def _toggle_advanced(self, checked):
        self.btn_adv.setText(
            ("▾  " if checked else "▸  ")
            + "Opsi Lanjutan (Split Volume, Password AES-256, Level, Integritas)"
        )
        self.adv_card.setVisible(bool(checked))
        self.adjustSize()

    def _on_split_changed(self, _idx):
        self.custom_split_w.setVisible(self.cb_split.currentData() == "custom")

    def _toggle_pw_vis(self, show):
        mode = QtWidgets.QLineEdit.Normal if show else QtWidgets.QLineEdit.Password
        self.ed_pw.setEchoMode(mode)
        self.ed_pw2.setEchoMode(mode)

    def _sync_ok_enabled(self, *_args):
        if self._rar_missing:
            self._btn_ok.setEnabled(False)
            return
        if self.rb_separate.isChecked() and self.naming_multi is not None:
            self._btn_ok.setEnabled(self.naming_multi.is_valid())
        else:
            self._btn_ok.setEnabled(self.naming_single.is_valid())

    def _on_accept(self):
        if self._rar_missing:
            return
        pw = self.ed_pw.text()
        pw2 = self.ed_pw2.text()
        if pw and pw != pw2:
            QtWidgets.QMessageBox.warning(self, "Password Tidak Cocok", "Konfirmasi password arsip tidak sama.")
            return
        if self.rb_separate.isChecked() and self.naming_multi is not None:
            if not self.naming_multi.is_valid():
                return
        elif not self.naming_single.is_valid():
            return
        self.accept()

    def get_params(self):
        is_sep = self.rb_separate.isChecked() and self.naming_multi is not None
        split_key = self.cb_split.currentData()
        split_bytes = compute_split_bytes(split_key, self.sp_split_val.value(), self.cb_split_unit.currentText())
        if is_sep:
            out_dir = self.naming_multi.get_output_dir()
            stem_map = self.naming_multi.get_stem_map()
            out_stem = ""
        else:
            out_dir = self.naming_single.get_output_dir()
            out_stem = self.naming_single.get_output_stem()
            stem_map = {}
        return {
            "archive_mode": "separate" if is_sep else "combined",
            "output_stem": out_stem,
            "output_dir": out_dir,
            "stem_map": stem_map,
            "split_bytes": split_bytes,
            "password": self.ed_pw.text(),
            "compression_level": int(self.cb_level.currentData()),
            "folder_structure": str(self.cb_struct.currentData() or "keep"),
            "verify_after": self.chk_verify.isChecked(),
        }


class ArchivePasswordDialog(QtWidgets.QDialog):
    """Prompt password ringkas saat mengekstrak arsip terenkripsi (batal bersih tanpa membuat folder)."""
    def __init__(self, archive_path, parent=None):
        super(ArchivePasswordDialog, self).__init__(parent)
        self.archive_path = archive_path
        self.resize(450, 220)
        lay = _setup_filee_dialog(
            self,
            "Filee Classic — Password Arsip",
            "Arsip Dilindungi Password",
            os.path.basename(archive_path) + "  •  Masukkan password untuk melanjutkan ekstraksi.",
        )
        card, c_lay = _make_card_frame((16, 14, 16, 14), 10)
        form = QtWidgets.QFormLayout()
        form.setSpacing(8)
        self.ed_pw = QtWidgets.QLineEdit()
        self.ed_pw.setEchoMode(QtWidgets.QLineEdit.Password)
        self.ed_pw.setPlaceholderText("Masukkan password arsip...")
        form.addRow("Password:", self.ed_pw)
        self.chk_show = QtWidgets.QCheckBox("Tampilkan karakter password")
        self.chk_show.toggled.connect(
            lambda s: self.ed_pw.setEchoMode(QtWidgets.QLineEdit.Normal if s else QtWidgets.QLineEdit.Password)
        )
        form.addRow("", self.chk_show)
        c_lay.addLayout(form)
        lay.addWidget(card)
        lay.addStretch()
        foot = _make_footer_buttons(self, "Ekstrak Sekarang", self._on_accept)
        self._btn_ok = foot.itemAt(foot.count() - 1).widget()
        lay.addLayout(foot)
        self.ed_pw.setFocus()

    def _on_accept(self):
        if not self.ed_pw.text():
            QtWidgets.QMessageBox.warning(self, "Password Kosong", "Masukkan password arsip atau klik Batal.")
            return
        self.accept()

    def get_password(self):
        return self.ed_pw.text()


class BatchPreviewDialog(QtWidgets.QDialog):
    """Read-only decision screen before a user starts a multi-file conversion."""

    def __init__(self, files, action, cfg, extra=None, parent=None):
        super().__init__(parent)
        self.files = list(files)
        self.action = action
        self.cfg = dict(cfg)
        self.extra = dict(extra or {})
        self.rows = []
        self.resize(840, 460)
        root = _setup_filee_dialog(self, "Filee Classic — Pratinjau Batch", "Pratinjau Batch",
                                   "Periksa sumber, lokasi hasil, dan benturan nama sebelum mulai.")
        card, content = _make_card_frame()
        self.table = QtWidgets.QTableWidget(0, 4)
        self.table.setObjectName("BatchPreview")
        self.table.setHorizontalHeaderLabels(["File sumber", "Nama hasil", "Folder tujuan", "Status"])
        self.table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        self.table.setAlternatingRowColors(True)
        self.table.setTextElideMode(Qt.ElideMiddle)
        self.table.verticalHeader().hide()
        header = self.table.horizontalHeader()
        for col in range(3):
            header.setSectionResizeMode(col, QtWidgets.QHeaderView.Stretch)
        header.setSectionResizeMode(3, QtWidgets.QHeaderView.ResizeToContents)
        content.addWidget(self.table, 1)
        self.summary = QtWidgets.QLabel()
        self.summary.setObjectName("MutedText")
        self.summary.setWordWrap(True)
        content.addWidget(self.summary)
        root.addWidget(card, 1)

        self.confirm_replace = QtWidgets.QCheckBox("Saya setuju file hasil yang sudah ada dapat diganti.")
        self.confirm_replace.toggled.connect(self._sync_confirmation)
        root.addWidget(self.confirm_replace)
        refresh = QtWidgets.QPushButton("Perbarui")
        refresh.setIcon(get_svg_icon("refresh", _active_theme_palette().get("text", "#FFFFFF"), 16))
        refresh.setAutoDefault(False)
        refresh.clicked.connect(self.refresh)
        footer = _make_footer_buttons(self, "Jalankan Batch", self._run, extra_left=[refresh])
        self.run_button = footer.itemAt(footer.count() - 1).widget()
        root.addLayout(footer)
        self.refresh()

    def refresh(self):
        self.rows = batch_preview(self.files, self.action, self.cfg, self.extra)
        self.table.setUpdatesEnabled(False)
        try:
            visible_rows = [(row, source) for row in self.rows
                            for source in (row["source"] if isinstance(row["source"], tuple) else [row["source"]])]
            self.table.setRowCount(len(visible_rows))
            palette = _active_theme_palette()
            distinct = {}
            for source in self.files:
                base = os.path.basename(os.path.normpath(source))
                distinct.setdefault(os.path.normcase(base), set()).add(os.path.abspath(source))
            for index, (row, source) in enumerate(visible_rows):
                status = row["status"]
                dest = row["destination"]
                dst_name = ("Belum diketahui" if status == "dynamic" else os.path.basename(dest)) if dest else "—"
                folder = dest if status == "dynamic" else (os.path.dirname(dest) if dest else "")
                detail = row["detail"]
                if isinstance(row["source"], tuple):
                    detail = "Digabung · " + detail
                status_tip = detail
                if row["requested"] and row["requested"] != dest:
                    status_tip += "\nNama awal: " + os.path.basename(row["requested"])
                base = os.path.basename(os.path.normpath(source))
                if len(distinct.get(os.path.normcase(base), ())) > 1:
                    base = os.path.join(os.path.basename(os.path.dirname(source)), base)
                folder_label = os.path.basename(os.path.normpath(folder)) or folder if folder else "—"
                values = (base, dst_name, folder_label, detail)
                tooltips = (source, dest, folder, status_tip)
                for col, value in enumerate(values):
                    item = QtWidgets.QTableWidgetItem(value)
                    item.setToolTip(tooltips[col] or value)
                    if col == 3:
                        tone = ("error" if status == "blocked" else "warning" if status != "ready" else "success")
                        item.setForeground(QColor(palette[tone]))
                        if status in ("blocked", "replace", "renamed"):
                            item.setIcon(get_svg_icon("alert", palette[tone], 14))
                    self.table.setItem(index, col, item)
        finally:
            self.table.setUpdatesEnabled(True)
        blocked = sum(row["status"] == "blocked" for row in self.rows)
        renamed = sum(row["status"] == "renamed" for row in self.rows)
        replaced = sum(row["status"] == "replace" for row in self.rows)
        dynamic = sum(row["status"] == "dynamic" for row in self.rows)
        counts = ["{0} sumber".format(len(self.files))]
        if renamed:
            counts.append("{0} nama otomatis disesuaikan".format(renamed))
        if replaced:
            counts.append("{0} hasil lama akan diganti".format(replaced))
        if blocked:
            counts.append("{0} sumber tidak tersedia".format(blocked))
        if dynamic:
            counts.append("{0} nama belum bisa diperiksa".format(dynamic))
        self.summary.setText(" · ".join(counts))
        self._needs_confirmation = bool(replaced or (dynamic and self.cfg.get("overwrite_existing")))
        self.confirm_replace.setVisible(self._needs_confirmation)
        self.confirm_replace.setChecked(False)
        self._sync_confirmation()

    def _sync_confirmation(self):
        allowed = (bool(self.rows) and not any(row["status"] == "blocked" for row in self.rows)
                   and (not self._needs_confirmation or self.confirm_replace.isChecked()))
        self.run_button.setEnabled(allowed)

    def _run(self):
        if batch_preview(self.files, self.action, self.cfg, self.extra) != self.rows:
            self.refresh()
            self.summary.setText("Sumber berubah. Pratinjau diperbarui.")
            return
        if self.run_button.isEnabled():
            self.accept()


class MultiFileNamingDialog(QtWidgets.QDialog):
    """Concise multi-file output naming & destination dialog for batch compress actions."""
    def __init__(self, files, title, subtitle, ext_resolver, cfg=None, default_suffix="", parent=None):
        super(MultiFileNamingDialog, self).__init__(parent)
        self.files = list(files or [])
        self.cfg = dict(cfg or load_config())
        self.resize(620, 440)
        lay = _setup_filee_dialog(self, "Filee Classic — " + title, title, subtitle)
        card, c_lay = _make_card_frame((14, 12, 14, 12), 8)
        self.naming = MultiFileOutputNamingWidget(self.files, ext_resolver, self.cfg, default_suffix=default_suffix, parent=self)
        c_lay.addWidget(self.naming)
        lay.addWidget(card, 1)
        foot = _make_footer_buttons(self, "Jalankan Sekarang", self._on_accept)
        self._btn_ok = foot.itemAt(foot.count() - 1).widget()
        self.naming.validity_changed.connect(lambda ok, _m: self._btn_ok.setEnabled(bool(ok)))
        self._btn_ok.setEnabled(self.naming.is_valid())
        lay.addLayout(foot)

    def _on_accept(self):
        if self.naming.is_valid():
            self.accept()

    def get_params(self):
        return {
            "output_dir": self.naming.get_output_dir(),
            "stem_map": self.naming.get_stem_map(),
        }


class SingleOutputDialog(QtWidgets.QDialog):
    """Concise single-output name & destination dialog for merge/combine actions."""
    def __init__(self, files, title, subtitle, out_ext, cfg=None, default_suffix="", parent=None):
        super(SingleOutputDialog, self).__init__(parent)
        self.files = list(files or [])
        self.cfg = dict(cfg or load_config())
        self.resize(520, 260)
        lay = _setup_filee_dialog(self, "Filee Classic — " + title, title, subtitle)
        card, c_lay = _make_card_frame((14, 12, 14, 12), 8)
        self.out_ctrl = SingleOutputControlWidget(self.files, out_ext, self.cfg, default_suffix=default_suffix, parent=self)
        c_lay.addWidget(self.out_ctrl)
        lay.addWidget(card)
        lay.addStretch()
        foot = _make_footer_buttons(self, "Jalankan Sekarang", self._on_accept)
        self._btn_ok = foot.itemAt(foot.count() - 1).widget()
        self.out_ctrl.validity_changed.connect(lambda ok, _m: self._btn_ok.setEnabled(bool(ok)))
        self._btn_ok.setEnabled(self.out_ctrl.is_valid())
        lay.addLayout(foot)

    def _on_accept(self):
        if self.out_ctrl.is_valid():
            self.accept()

    def get_params(self):
        return {
            "output_stem": self.out_ctrl.get_output_stem(),
            "output_dir": self.out_ctrl.get_output_dir(),
        }


# ---------------------------------------------------------------------------
# 10. ANNOTATE TOOL DIALOG (PURE QPAINTER — ZERO GPU / INSTANT ON WIN7)
# ---------------------------------------------------------------------------
class _AnnotateCanvas(QtWidgets.QWidget):
    def __init__(self, pixmap, parent=None):
        super(_AnnotateCanvas, self).__init__(parent)
        self.orig_pm = pixmap
        self.shapes = []
        self.current_shape = None
        self.tool = "arrow"
        self.color = QtGui.QColor("#ef4444")
        self.pen_width = 4
        self.selected_index = None
        self._move_start = None
        self._undo_stack = []
        self._move_recorded = False
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMinimumSize(520, 360)

    def _fit_rect(self):
        pw, ph = self.orig_pm.width(), self.orig_pm.height()
        if pw <= 0 or ph <= 0:
            return QtCore.QRect(0, 0, self.width(), self.height())
        scale = min(self.width() / float(pw), self.height() / float(ph))
        nw, nh = int(pw * scale), int(ph * scale)
        ox = (self.width() - nw) // 2
        oy = (self.height() - nh) // 2
        return QtCore.QRect(ox, oy, nw, nh)

    def _to_img_pt(self, pos):
        r = self._fit_rect()
        if r.width() <= 0 or r.height() <= 0:
            return QtCore.QPointF(0, 0)
        x = (pos.x() - r.x()) * (self.orig_pm.width() / float(r.width()))
        y = (pos.y() - r.y()) * (self.orig_pm.height() / float(r.height()))
        return QtCore.QPointF(
            max(0.0, min(float(self.orig_pm.width()), x)),
            max(0.0, min(float(self.orig_pm.height()), y)),
        )

    def _remember(self):
        self._undo_stack.append([dict(shape) for shape in self.shapes])
        if len(self._undo_stack) > 30:
            self._undo_stack.pop(0)

    def undo(self):
        if self._undo_stack:
            self.shapes = self._undo_stack.pop()
            self.selected_index = None
            self._move_start = None
            self.update()

    def _selected_shape(self):
        if self.selected_index is not None and 0 <= self.selected_index < len(self.shapes):
            return self.shapes[self.selected_index]
        return None

    def set_color(self, color):
        self.color = QtGui.QColor(color)
        shape = self._selected_shape()
        if self.tool == "select" and shape:
            self._remember()
            shape["color"] = QtGui.QColor(color)
            self.update()

    def set_pen_width(self, width):
        self.pen_width = width
        shape = self._selected_shape()
        if self.tool == "select" and shape:
            self._remember()
            scale = self._fit_rect().width() / float(max(1, self.orig_pm.width()))
            shape["width"] = width / max(0.001, scale)
            self.update()

    def _shape_rect(self, shape):
        if shape["type"] == "text":
            return self._text_rect(shape)
        points = shape.get("pts", []) if shape["type"] == "pen" else []
        return QtGui.QPolygonF(points + [shape["p1"], shape["p2"]]).boundingRect()

    def _text_rect(self, shape):
        font = QtGui.QFont("Segoe UI", max(10, int(shape["width"] * 4.5)), QtGui.QFont.Bold)
        metrics = QtGui.QFontMetricsF(font, self.orig_pm)
        bounds = QtCore.QRectF(0, -metrics.ascent(),
                               metrics.horizontalAdvance(shape.get("text", "")), metrics.height())
        return bounds.translated(shape["p1"])

    def delete_selected(self):
        if self.selected_index is not None and self.selected_index < len(self.shapes):
            self._remember()
            self.shapes.pop(self.selected_index)
            self.selected_index = None
            self.update()

    def edit_selected(self):
        if self.selected_index is None or self.selected_index >= len(self.shapes):
            return
        shape = self.shapes[self.selected_index]
        if shape["type"] != "text":
            return
        text, ok = QtWidgets.QInputDialog.getText(self, "Edit Teks", "Isi teks:", text=shape.get("text", ""))
        if ok and text.strip():
            self._remember()
            shape["text"] = text.strip()
            self.update()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Delete, Qt.Key_Backspace):
            self.delete_selected()
        else:
            super(_AnnotateCanvas, self).keyPressEvent(event)

    def mouseDoubleClickEvent(self, event):
        if self.tool == "select":
            self.edit_selected()

    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton:
            return
        if not self._fit_rect().contains(event.pos()):
            return
        self.setFocus()
        pt = self._to_img_pt(event.pos())
        if self.tool == "select":
            self.selected_index = None
            self._move_start = None
            self._move_recorded = False
            for i in range(len(self.shapes) - 1, -1, -1):
                shape = self.shapes[i]
                if self._shape_rect(shape).adjusted(-8, -8, 8, 8).contains(pt):
                    self.selected_index = i
                    self._move_start = pt
                    break
            self.update()
            return
        self.selected_index = None
        scale = self._fit_rect().width() / float(max(1, self.orig_pm.width()))
        image_width = self.pen_width / max(0.001, scale)
        if self.tool == "text":
            txt, ok = QtWidgets.QInputDialog.getText(self, "Tambah Teks", "Masukkan teks anotasi:")
            if ok and txt.strip():
                self._remember()
                self.shapes.append({
                    "type": "text",
                    "p1": pt,
                    "p2": pt,
                    "color": QtGui.QColor(self.color),
                    "width": image_width,
                    "text": txt.strip(),
                })
                self.update()
            return
        self.current_shape = {
            "type": self.tool,
            "p1": pt,
            "p2": pt,
            "pts": [pt],
            "color": QtGui.QColor(self.color),
            "width": image_width,
        }

    def mouseMoveEvent(self, event):
        if self._move_start is not None and self.selected_index is not None:
            pt = self._to_img_pt(event.pos())
            delta = pt - self._move_start
            shape = self.shapes[self.selected_index]
            if not delta.isNull() and not self._move_recorded:
                self._remember()
                self._move_recorded = True
            shape["p1"] = shape["p1"] + delta
            shape["p2"] = shape["p2"] + delta
            if shape["type"] == "pen":
                shape["pts"] = [point + delta for point in shape["pts"]]
            self._move_start = pt
            self.update()
            return
        if self.current_shape is None:
            return
        pt = self._to_img_pt(event.pos())
        self.current_shape["p2"] = pt
        if self.current_shape["type"] == "pen":
            self.current_shape["pts"].append(pt)
        self.update()

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.LeftButton:
            return
        if self._move_start is not None or self.current_shape is not None:
            self.mouseMoveEvent(event)
        self._move_start = None
        if self.current_shape is not None:
            self._remember()
            self.shapes.append(self.current_shape)
            self.current_shape = None
            self.update()

    def _draw_shape(self, painter, s, scale_factor=1.0):
        col = QtGui.QColor(s["color"])
        w = max(1.0, s["width"] * scale_factor)
        pen = QtGui.QPen(col, w, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        t = s["type"]
        p1, p2 = s["p1"], s["p2"]
        if t == "rect":
            painter.drawRect(QtCore.QRectF(p1, p2).normalized())
        elif t == "ellipse":
            painter.drawEllipse(QtCore.QRectF(p1, p2).normalized())
        elif t == "pen":
            pts = s.get("pts", [])
            for i in range(1, len(pts)):
                painter.drawLine(pts[i - 1], pts[i])
        elif t == "arrow":
            painter.drawLine(p1, p2)
            import math
            dx = p2.x() - p1.x()
            dy = p2.y() - p1.y()
            ang = math.atan2(dy, dx)
            head = max(10.0, w * 3.5)
            a1 = ang + math.pi * 0.82
            a2 = ang - math.pi * 0.82
            painter.drawLine(p2, QtCore.QPointF(p2.x() + head * math.cos(a1), p2.y() + head * math.sin(a1)))
            painter.drawLine(p2, QtCore.QPointF(p2.x() + head * math.cos(a2), p2.y() + head * math.sin(a2)))
        elif t == "text":
            font = QtGui.QFont("Segoe UI", max(10, int(w * 4.5)), QtGui.QFont.Bold)
            painter.setFont(font)
            painter.drawText(p1, s.get("text", ""))

    def paintEvent(self, event):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing, True)
        p.fillRect(self.rect(), QtGui.QColor(_active_theme_palette().get("page", "#1B1B19")))
        r = self._fit_rect()
        p.drawPixmap(r, self.orig_pm)
        if self.orig_pm.width() > 0:
            sx = r.width() / float(self.orig_pm.width())
            sy = r.height() / float(self.orig_pm.height())
            p.save()
            p.translate(r.x(), r.y())
            p.scale(sx, sy)
            for s in self.shapes:
                self._draw_shape(p, s, 1.0)
            if self.current_shape is not None:
                self._draw_shape(p, self.current_shape, 1.0)
            if self.selected_index is not None and self.selected_index < len(self.shapes):
                selected = self.shapes[self.selected_index]
                p.setPen(QPen(QColor("#ffffff"), max(1.0, 1.0 / max(0.001, sx)), Qt.DashLine))
                p.setBrush(Qt.NoBrush)
                p.drawRect(self._shape_rect(selected).adjusted(-4, -4, 4, 4))
            p.restore()

    def render_final_pixmap(self):
        out = QtGui.QPixmap(self.orig_pm)
        p = QtGui.QPainter(out)
        p.setRenderHint(QtGui.QPainter.Antialiasing, True)
        for s in self.shapes:
            self._draw_shape(p, s, 1.0)
        p.end()
        return out


class AnnotateToolDialog(QtWidgets.QDialog):
    """Editor anotasi gambar ringan (Panah, Kotak, Lingkaran, Coret, Teks)."""
    def __init__(self, image_path, parent=None):
        super(AnnotateToolDialog, self).__init__(parent)
        self.image_path = image_path
        project = image_path.lower().endswith(".filee-anotasi")
        self.output_path = ""
        self.resize(860, 640)

        lay = _setup_filee_dialog(
            self,
            "Filee Classic — Annotate " + os.path.basename(image_path),
            "Annotate — Coret & Tandai Gambar",
            "Pilih objek untuk memindahkannya, atau klik dua kali pada teks untuk mengedit. Simpan proyek agar bisa dilanjutkan nanti.",
        )
        card_bar, cb_lay = _make_card_frame((12, 10, 12, 10), 8)
        bar = QtWidgets.QHBoxLayout()
        bar.setSpacing(6)
        self.tool_group = QtWidgets.QButtonGroup(self)
        tools = [
            ("Pilih objek", "select"),
            ("Panah", "arrow"),
            ("Kotak", "rect"),
            ("Lingkaran", "ellipse"),
            ("Coret", "pen"),
            ("Teks", "text"),
        ]
        for idx, (lbl, key) in enumerate(tools):
            b = QtWidgets.QPushButton(lbl)
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            if key == "arrow":
                b.setChecked(True)
            b.clicked.connect(lambda _c=False, k=key: setattr(self.canvas, "tool", k))
            self.tool_group.addButton(b)
            bar.addWidget(b)

        bar.addStretch()
        cb_lay.addLayout(bar)
        actions = QtWidgets.QHBoxLayout()
        actions.setSpacing(6)
        actions.addWidget(QtWidgets.QLabel("Warna:"))
        for cname, hexcol in [("Merah", "#EF4444"), ("Ungu", "#7F77DD"), ("Kuning", "#F59E0B"), ("Hijau", "#10B981")]:
            cb = QtWidgets.QPushButton("")
            cb.setFixedSize(26, 26)
            cb.setToolTip(cname)
            cb.setCursor(Qt.PointingHandCursor)
            cb.setStyleSheet(
                "background-color: {0}; border: 1.5px solid rgba(255,255,255,0.45); border-radius: 13px; padding: 0;".format(hexcol)
            )
            cb.setAccessibleName(cname)
            cb.clicked.connect(lambda _c=False, h=hexcol: self.canvas.set_color(h))
            actions.addWidget(cb)

        size = QtWidgets.QSpinBox()
        size.setRange(1, 30)
        size.setValue(4)
        size.setToolTip("Ubah ukuran teks atau garis objek.")
        actions.addWidget(QtWidgets.QLabel("Ukuran:"))
        actions.addWidget(size)
        btn_undo = QtWidgets.QPushButton("Urungkan")
        btn_edit = QtWidgets.QPushButton("Edit teks")
        btn_delete = QtWidgets.QPushButton("Hapus")
        actions.addStretch()
        actions.addWidget(btn_edit)
        actions.addWidget(btn_delete)
        actions.addWidget(btn_undo)
        cb_lay.addLayout(actions)
        lay.addWidget(card_bar)

        card_cv, cv_lay = _make_card_frame((8, 8, 8, 8), 0)
        pm = QPixmap()
        if not project:
            with _open_image_safe(image_path) as source:
                pm = _pil_to_qpixmap(ImageOps.exif_transpose(source))
        self.canvas = _AnnotateCanvas(pm)
        size.valueChanged.connect(self.canvas.set_pen_width)
        btn_undo.clicked.connect(self.canvas.undo)
        btn_edit.clicked.connect(self.canvas.edit_selected)
        btn_delete.clicked.connect(self.canvas.delete_selected)
        cv_lay.addWidget(self.canvas, 1)
        lay.addWidget(card_cv, 1)

        btn_open = QtWidgets.QPushButton("Buka Proyek")
        btn_open.clicked.connect(self._open_project)
        btn_save = QtWidgets.QPushButton("Simpan Proyek")
        btn_save.clicked.connect(self._save_project)
        lay.addLayout(_make_footer_buttons(self, "Ekspor Gambar", self._save_and_accept,
                                           extra_left=[btn_open, btn_save]))
        if project:
            self.load_project(image_path)

    def save_project(self, path):
        if self.canvas.orig_pm.width() * self.canvas.orig_pm.height() > 64_000_000:
            raise ValueError("Gambar proyek melebihi batas 64 megapiksel.")
        image_data = QtCore.QByteArray()
        buffer = QtCore.QBuffer(image_data)
        buffer.open(QtCore.QIODevice.WriteOnly)
        if not self.canvas.orig_pm.save(buffer, "PNG"):
            raise ValueError("Gambar dasar tidak dapat disimpan.")
        buffer.close()
        shapes = []
        for shape in self.canvas.shapes:
            entry = dict(shape, color=shape["color"].name(QtGui.QColor.HexArgb))
            for key in ("p1", "p2"):
                entry[key] = [shape[key].x(), shape[key].y()]
            if "pts" in shape:
                entry["pts"] = [[point.x(), point.y()] for point in shape["pts"]]
            shapes.append(entry)
        payload = {"filee_annotation": 1, "image": base64.b64encode(bytes(image_data)).decode("ascii"),
                   "name": os.path.basename(self.image_path), "shapes": shapes}
        encoded = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        if len(encoded) > 128 * 1024 * 1024:
            raise ValueError("Proyek melebihi batas 128 MB.")
        output = QtCore.QSaveFile(path)
        if (not output.open(QtCore.QIODevice.WriteOnly) or output.write(encoded) != len(encoded)
                or not output.commit()):
            raise OSError(output.errorString())

    def load_project(self, path):
        try:
            self._load_project(path)
        except (KeyError, TypeError, OverflowError, AttributeError) as exc:
            raise ValueError("Data proyek anotasi tidak valid.") from exc

    def _load_project(self, path):
        if os.path.getsize(path) > 128 * 1024 * 1024:
            raise ValueError("Proyek melebihi batas 128 MB.")
        with open(path, encoding="utf-8") as stream:
            payload = json.load(stream)
        if not isinstance(payload, dict) or payload.get("filee_annotation") != 1:
            raise ValueError("Format proyek anotasi tidak didukung.")
        raw_image = QtCore.QByteArray(base64.b64decode(payload["image"], validate=True))
        buffer = QtCore.QBuffer(raw_image)
        buffer.open(QtCore.QIODevice.ReadOnly)
        reader = QtGui.QImageReader(buffer, b"PNG")
        size = reader.size()
        if not size.isValid() or size.width() * size.height() > 64_000_000:
            raise ValueError("Ukuran gambar proyek tidak didukung.")
        base = reader.read()
        if base.isNull():
            raise ValueError("Gambar dasar proyek rusak.")

        def point(pair):
            if (not isinstance(pair, list) or len(pair) != 2
                    or any(not isinstance(n, (int, float)) or not math.isfinite(n)
                           or abs(n) > 1_000_000 for n in pair)):
                raise ValueError("Koordinat anotasi tidak valid.")
            return QtCore.QPointF(*pair)

        shapes = []
        for entry in payload["shapes"]:
            kind = entry["type"]
            color = QtGui.QColor(entry["color"])
            width = float(entry["width"])
            if kind not in ("text", "arrow", "rect", "ellipse", "pen") or not color.isValid() or not 0 < width <= 1_000_000:
                raise ValueError("Objek anotasi tidak valid.")
            shape = dict(type=kind, color=color, width=width, p1=point(entry["p1"]), p2=point(entry["p2"]))
            if kind == "text":
                shape["text"] = str(entry["text"])
            if kind == "pen":
                shape["pts"] = [point(pair) for pair in entry["pts"]]
            shapes.append(shape)

        self.canvas.orig_pm = QPixmap.fromImage(base)
        self.canvas.shapes = shapes
        self.canvas.current_shape = None
        self.canvas.selected_index = None
        self.canvas._move_start = None
        self.canvas._undo_stack.clear()
        self.canvas.update()
        name = os.path.basename(str(payload.get("name", ""))) or "Anotasi.png"
        self.image_path = os.path.join(os.path.dirname(path), name)
        self.setWindowTitle("Filee Classic — Anotasi " + name)

    def _save_project(self):
        default = os.path.splitext(self.image_path)[0] + ".filee-anotasi"
        path, _ = QtWidgets.QFileDialog.getSaveFileName(
            self, "Simpan Proyek Anotasi", default, "Proyek Anotasi Filee (*.filee-anotasi)")
        if path:
            if not path.lower().endswith(".filee-anotasi"):
                path += ".filee-anotasi"
            try:
                self.save_project(path)
            except (OSError, ValueError) as exc:
                QtWidgets.QMessageBox.warning(self, "Simpan Proyek", str(exc))
            else:
                QtWidgets.QMessageBox.information(self, "Simpan Proyek", "Proyek tersimpan dan bisa dibuka kembali.")

    def _open_project(self):
        path, _ = QtWidgets.QFileDialog.getOpenFileName(
            self, "Buka Proyek Anotasi", os.path.dirname(self.image_path), "Proyek Anotasi Filee (*.filee-anotasi)")
        if not path:
            return
        if self.canvas.shapes and QtWidgets.QMessageBox.question(
                self, "Ganti Proyek", "Ganti isi editor dengan proyek yang dipilih?",
                QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.Cancel,
                QtWidgets.QMessageBox.Cancel) != QtWidgets.QMessageBox.Yes:
            return
        try:
            self.load_project(path)
        except (OSError, ValueError, TypeError, KeyError, OverflowError) as exc:
            QtWidgets.QMessageBox.warning(self, "Buka Proyek", "Proyek tidak dapat dibuka.\n" + str(exc))

    def _save_and_accept(self):
        stem, ext = os.path.splitext(self.image_path)
        out_ext = ext if ext.lower() in (".png", ".jpg", ".jpeg") else ".png"
        out_p = get_unique_output_path(os.path.dirname(self.image_path), os.path.basename(stem) + "_annotated", out_ext, False)
        final_pm = self.canvas.render_final_pixmap()
        if not final_pm.save(out_p):
            QtWidgets.QMessageBox.warning(self, "Simpan Anotasi", "Gagal menyimpan gambar. Periksa folder tujuan.")
            return
        self.output_path = out_p
        self.accept()


# ---------------------------------------------------------------------------
# 11. FILEE CONNECT DIALOG (QR TRANSFER WI-FI LOKAL — SECURED SESSION TOKEN)
# ---------------------------------------------------------------------------
class FileeConnectDialog(QtWidgets.QDialog):
    """Berbagi file ke HP / PC lain di Wi-Fi lokal menggunakan QR Code dengan token sesi & PIN opsional."""
    AUTO_TIMEOUT_SEC = 900  # 15 minutes idle auto-stop

    def __init__(self, files, parent=None):
        super(FileeConnectDialog, self).__init__(parent)
        self.files = [os.path.abspath(f) for f in (files or []) if os.path.isfile(f)]
        self.server = None
        self._session_token = ""
        self._pin_code = ""
        self._last_activity = 0.0
        self._bind_all = False
        self.setMinimumWidth(480)

        lay = _setup_filee_dialog(
            self,
            "Filee Classic — Filee Connect QR",
            "Filee Connect (QR Wi-Fi Lokal)",
            "Dilindungi token sesi acak & auto-stop 15 menit. Scan QR dari perangkat di jaringan Wi-Fi yang sama.",
        )
        card_qr, qr_lay = _make_card_frame((18, 16, 18, 16), 10)
        self.lbl_qr = QtWidgets.QLabel()
        self.lbl_qr.setAlignment(Qt.AlignCenter)
        self.lbl_qr.setFixedSize(236, 236)
        self.lbl_qr.setStyleSheet("background-color: #FFFFFF; border-radius: 12px; padding: 8px;")
        qr_lay.addWidget(self.lbl_qr, 0, Qt.AlignCenter)

        self.ed_url = QtWidgets.QLineEdit()
        self.ed_url.setReadOnly(True)
        row_u = QtWidgets.QHBoxLayout()
        row_u.setSpacing(6)
        row_u.addWidget(self.ed_url, 1)
        btn_copy = QtWidgets.QPushButton("Salin Link")
        btn_copy.clicked.connect(lambda: QtWidgets.QApplication.clipboard().setText(self.ed_url.text()))
        btn_rot = QtWidgets.QPushButton("Token Baru")
        btn_rot.setToolTip("Buat token sesi acak baru (link lama langsung tidak berlaku)")
        btn_rot.clicked.connect(self.rotate_token)
        row_u.addWidget(btn_copy)
        row_u.addWidget(btn_rot)
        qr_lay.addLayout(row_u)

        # Optional PIN & Bind Interface security controls
        sec_row = QtWidgets.QHBoxLayout()
        sec_row.setSpacing(8)
        sec_row.addWidget(QtWidgets.QLabel("PIN Opsional:"))
        self.ed_pin = QtWidgets.QLineEdit()
        self.ed_pin.setPlaceholderText("Kosong = tanpa PIN (4-6 digit)")
        self.ed_pin.setMaxLength(8)
        self.ed_pin.textChanged.connect(self._on_pin_changed)
        sec_row.addWidget(self.ed_pin, 1)
        self.cb_bind = QtWidgets.QComboBox()
        self.cb_bind.addItem("IP LAN Saja", False)
        self.cb_bind.addItem("Semua Antarmuka", True)
        self.cb_bind.currentIndexChanged.connect(self._on_bind_changed)
        sec_row.addWidget(self.cb_bind)
        qr_lay.addLayout(sec_row)

        self.lbl_info = QtWidgets.QLabel("")
        self.lbl_info.setObjectName("MutedText")
        self.lbl_info.setWordWrap(True)
        self.lbl_info.setAlignment(Qt.AlignCenter)
        qr_lay.addWidget(self.lbl_info)

        self.lbl_timer = QtWidgets.QLabel("")
        self.lbl_timer.setObjectName("MutedText")
        self.lbl_timer.setAlignment(Qt.AlignCenter)
        qr_lay.addWidget(self.lbl_timer)
        lay.addWidget(card_qr)

        btn_close = QtWidgets.QPushButton("Tutup Server")
        btn_close.setObjectName("PrimaryBtn")
        btn_close.clicked.connect(self.accept)
        lay.addWidget(btn_close, 0, Qt.AlignRight)

        self._idle_timer = QtCore.QTimer(self)
        self._idle_timer.setInterval(1000)
        self._idle_timer.timeout.connect(self._tick_idle_timeout)

        self._start_server()

    def _get_lan_ip(self):
        import socket
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
        except Exception:
            return "127.0.0.1"
        finally:
            s.close()

    def _on_pin_changed(self, text):
        self._pin_code = str(text or "").strip()

    def _on_bind_changed(self, _idx):
        want_all = bool(self.cb_bind.currentData())
        if want_all != self._bind_all:
            self._bind_all = want_all
            self._stop_server()
            self._start_server()

    def rotate_token(self):
        import secrets
        import time
        self._session_token = secrets.token_urlsafe(16)
        self._last_activity = time.time()
        self._refresh_url_and_qr()

    def _refresh_url_and_qr(self):
        if self.server is None:
            return
        port = self.server.server_address[1]
        ip = self._lan_ip
        url = "http://{0}:{1}/s/{2}/".format(ip, port, self._session_token)
        self.ed_url.setText(url)
        self.lbl_info.setText("Menyiapkan {0} file (token sesi aktif) di {1}:{2}".format(len(self.files), ip, port))
        try:
            import qrcode
            qr = qrcode.QRCode(border=2, box_size=8)
            qr.add_data(url)
            qr.make(fit=True)
            mat = qr.get_matrix()
            n = len(mat)
            cell = max(4, 212 // max(1, n))
            pm = QtGui.QPixmap(n * cell, n * cell)
            pm.fill(Qt.white)
            p = QtGui.QPainter(pm)
            p.setBrush(Qt.black)
            p.setPen(Qt.NoPen)
            for r_idx, row in enumerate(mat):
                for c_idx, val in enumerate(row):
                    if val:
                        p.drawRect(c_idx * cell, r_idx * cell, cell, cell)
            p.end()
            self.lbl_qr.setPixmap(pm)
        except Exception as e:
            self.lbl_qr.setText("QR gagal dibuat: " + str(e))

    def _tick_idle_timeout(self):
        import time
        if self.server is None:
            self._idle_timer.stop()
            return
        rem = int(self.AUTO_TIMEOUT_SEC - (time.time() - self._last_activity))
        if rem <= 0:
            self._stop_server()
            self.lbl_timer.setText("Server berhenti setelah 15 menit tidak aktif.")
            self.lbl_info.setText("Tutup dialog atau pilih jaringan untuk mulai lagi.")
            return
        mins, secs = divmod(rem, 60)
        self.lbl_timer.setText("Auto-stop dalam {0:02d}:{1:02d}".format(mins, secs))

    def _start_server(self):
        import hmac
        import html as _html
        import secrets
        import threading
        import time
        import urllib.parse
        from http.server import BaseHTTPRequestHandler, HTTPServer

        dlg_ref = self
        shared = list(self.files)
        self._session_token = secrets.token_urlsafe(16)
        self._last_activity = time.time()
        self._lan_ip = self._get_lan_ip()
        bind_host = "0.0.0.0" if self._bind_all else self._lan_ip

        class _Handler(BaseHTTPRequestHandler):
            def log_message(self, format, *args):
                return

            def _send_html(self, code, body_str):
                raw = body_str.encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def _check_token(self, path_str):
                tok = dlg_ref._session_token
                prefix = "/s/" + tok
                if not tok or not path_str.startswith(prefix):
                    return None
                rest = path_str[len(prefix):]
                if rest == "" or rest.startswith("/"):
                    return rest or "/"
                return None

            def _check_pin(self, query_dict):
                req_pin = dlg_ref._pin_code
                if not req_pin:
                    return True
                got_pin = (query_dict.get("pin", [""])[0] or "").strip()
                if not got_pin:
                    got_pin = str(self.headers.get("X-Filee-Pin", "") or "").strip()
                return bool(got_pin) and hmac.compare_digest(got_pin.encode("utf-8"), req_pin.encode("utf-8"))

            def do_GET(self):
                parsed = urllib.parse.urlparse(self.path)
                sub = self._check_token(parsed.path)
                if sub is None:
                    self._send_html(
                        403,
                        "<!doctype html><html><body style='font-family:Segoe UI,sans-serif;padding:24px;background:#1B1B19;color:#F1EFE8'>"
                        "<h3>403 — Akses Ditolak</h3><p>Token sesi tidak valid atau sudah diperbarui.</p></body></html>",
                    )
                    return

                qdict = urllib.parse.parse_qs(parsed.query)
                req_pin = dlg_ref._pin_code
                if req_pin and not self._check_pin(qdict):
                    if sub.startswith("/dl/"):
                        self._send_html(
                            403,
                            "<!doctype html><html><body style='font-family:Segoe UI,sans-serif;padding:24px;background:#1B1B19;color:#F1EFE8'>"
                            "<h3>403 — PIN Diperlukan</h3><p>Masukkan PIN yang benar untuk mengunduh file.</p></body></html>",
                        )
                        return
                    pin_err = "<p style='color:#F09595'>PIN salah, coba lagi.</p>" if "pin" in qdict else ""
                    form_action = "/s/{0}/".format(_html.escape(dlg_ref._session_token))
                    self._send_html(
                        403 if "pin" in qdict else 200,
                        "<!doctype html><html><head><meta name='viewport' content='width=device-width,initial-scale=1'>"
                        "<title>Filee Connect — PIN</title></head>"
                        "<body style='font-family:Segoe UI,sans-serif;padding:24px;background:#1B1B19;color:#F1EFE8'>"
                        "<h2>Filee Classic — Masukkan PIN</h2>{err}"
                        "<form method='GET' action='{act}'>"
                        "<input name='pin' type='password' placeholder='Masukkan PIN' autofocus "
                        "style='padding:10px;border-radius:8px;border:1px solid #454542;background:#262624;color:#F1EFE8'>"
                        "<button type='submit' style='margin-left:8px;padding:10px 16px;border:none;border-radius:8px;"
                        "background:#7F77DD;color:#fff;font-weight:bold'>Buka</button></form></body></html>".format(
                            err=pin_err, act=form_action
                        ),
                    )
                    return

                dlg_ref._last_activity = time.time()
                if sub.startswith("/dl/"):
                    index = sub[len("/dl/"):]
                    if not index.isascii() or not index.isdecimal() or len(index) > 10:
                        self.send_error(404)
                        return
                    idx = int(index)
                    if not 0 <= idx < len(shared):
                        self.send_error(404)
                        return
                    fpath = shared[idx]
                    try:
                        stream = open(fpath, "rb")
                    except OSError:
                        self.send_error(404, "File no longer available")
                        return
                    with stream:
                        size = os.fstat(stream.fileno()).st_size
                        fname = os.path.basename(fpath)
                        ascii_name = "".join(
                            ch if ch.isascii() and (ch.isalnum() or ch in "-_. ") else "_"
                            for ch in fname
                        )
                        disposition = "attachment; filename=\"{0}\"; filename*=UTF-8''{1}".format(
                            ascii_name, urllib.parse.quote(fname, safe=""))
                        self.send_response(200)
                        self.send_header("Content-Type", "application/octet-stream")
                        self.send_header("Cache-Control", "no-store")
                        self.send_header("Content-Disposition", disposition)
                        self.send_header("Content-Length", str(size))
                        self.end_headers()
                        try:
                            remaining = size
                            while remaining > 0:
                                chunk = stream.read(min(65536, remaining))
                                if not chunk:
                                    break
                                self.wfile.write(chunk)
                                remaining -= len(chunk)
                        except OSError:
                            # The client may disconnect while a file is in flight.
                            self.close_connection = True
                    return

                if sub != "/":
                    self.send_error(404)
                    return

                pin_qs = ("?pin=" + urllib.parse.quote(req_pin)) if req_pin else ""
                rows = []
                for i, p in enumerate(shared):
                    nm = _html.escape(os.path.basename(p))
                    try:
                        sz = os.path.getsize(p) / 1024.0
                    except OSError:
                        continue
                    dl_url = "/s/{0}/dl/{1}{2}".format(_html.escape(dlg_ref._session_token), i, pin_qs)
                    rows.append(
                        '<li style="margin:10px 0"><a href="{0}" style="display:block;padding:13px 16px;'
                        'background:#7F77DD;color:#fff;text-decoration:none;border-radius:10px;font-weight:bold">'
                        'Unduh {1} ({2:.1f} KB)</a></li>'.format(dl_url, nm, sz)
                    )
                page = (
                    "<!doctype html><html><head><meta name='viewport' content='width=device-width,initial-scale=1'>"
                    "<title>Filee Connect</title></head><body style='font-family:Segoe UI,sans-serif;padding:24px;background:#1B1B19;color:#F1EFE8'>"
                    "<h2>Filee Classic — Connect</h2><ul style='list-style:none;padding:0'>{0}</ul></body></html>"
                ).format("".join(rows) if rows else "<li>Tidak ada file yang masih tersedia.</li>")
                self._send_html(200, page)

        try:
            self.server = HTTPServer((bind_host, 0), _Handler)
        except Exception:
            self.server = HTTPServer(("127.0.0.1", 0), _Handler)
            self._lan_ip = "127.0.0.1"

        self._refresh_url_and_qr()
        self._tick_idle_timeout()
        self._idle_timer.start()

        t = threading.Thread(target=self.server.serve_forever, daemon=True)
        t.start()

    def closeEvent(self, event):
        self._stop_server()
        super(FileeConnectDialog, self).closeEvent(event)

    def accept(self):
        self._stop_server()
        super(FileeConnectDialog, self).accept()

    def reject(self):
        self._stop_server()
        super(FileeConnectDialog, self).reject()

    def _stop_server(self):
        if hasattr(self, "_idle_timer") and self._idle_timer.isActive():
            self._idle_timer.stop()
        if self.server is not None:
            try:
                self.server.shutdown()
                self.server.server_close()
            except Exception:
                pass
            self.server = None


# ---------------------------------------------------------------------------
# 12. PRESET EDITOR DIALOG (KUSTOMISASI AKSI DONUT MENU)
# ---------------------------------------------------------------------------
class PresetEditorDialog(QtWidgets.QDialog):
    """Mengatur aksi mana saja yang tampil di Donut Menu."""
    def __init__(self, all_actions, disabled_actions, parent=None):
        super(PresetEditorDialog, self).__init__(parent)
        self.resize(520, 560)
        disabled = set(disabled_actions or [])

        lay = _setup_filee_dialog(
            self,
            "Filee Classic — Preset Editor",
            "Preset Editor Donut Menu",
            "Centang aksi yang ingin ditampilkan pada Donut Menu. Gunakan kotak pencarian untuk memfilter cepat.",
        )
        self._ed_filter = QtWidgets.QLineEdit()
        self._ed_filter.setPlaceholderText("Cari preset (mis. PDF, PNG, MP4, Compress)...")
        self._ed_filter.textChanged.connect(self._filter_items)
        lay.addWidget(self._ed_filter)

        card, c_lay = _make_card_frame((10, 10, 10, 10), 8)
        self.list_w = QtWidgets.QListWidget()
        for aid, title, cat in all_actions:
            item = QtWidgets.QListWidgetItem("[{0}]  {1}".format(cat, title))
            item.setData(Qt.UserRole, aid)
            item.setFlags(item.flags() | Qt.ItemIsUserCheckable)
            item.setCheckState(Qt.Unchecked if aid in disabled else Qt.Checked)
            self.list_w.addItem(item)
        c_lay.addWidget(self.list_w, 1)
        lay.addWidget(card, 1)

        btn_all = QtWidgets.QPushButton("Centang Semua")
        btn_all.clicked.connect(self._check_all)
        lay.addLayout(_make_footer_buttons(self, "Simpan Preset", self.accept, extra_left=[btn_all]))

    def _filter_items(self, text):
        q = (text or "").strip().lower()
        for i in range(self.list_w.count()):
            it = self.list_w.item(i)
            it.setHidden(bool(q) and q not in it.text().lower())

    def _check_all(self):
        for i in range(self.list_w.count()):
            self.list_w.item(i).setCheckState(Qt.Checked)

    def get_disabled_actions(self):
        out = []
        for i in range(self.list_w.count()):
            it = self.list_w.item(i)
            if it.checkState() != Qt.Checked:
                out.append(it.data(Qt.UserRole))
        return out


# ---------------------------------------------------------------------------
# 14. PDF PASSWORD (PROTECT / UNLOCK) DIALOG — 100% OFFLINE LOSSLESS
# ---------------------------------------------------------------------------
class PdfPasswordDialog(QtWidgets.QDialog):
    """Kunci PDF dengan enkripsi AES-256 atau buka password PDF secara offline & lossless."""
    def __init__(self, files, mode="protect", parent=None):
        super(PdfPasswordDialog, self).__init__(parent)
        self.files = list(files or [])
        self.mode = "unlock" if str(mode).lower() == "unlock" else "protect"
        self.resize(470, 310 if self.mode == "protect" else 230)

        f0 = os.path.basename(self.files[0]) if self.files else "dokumen.pdf"
        info = f0 + (" (+{0} file lainnya)".format(len(self.files) - 1) if len(self.files) > 1 else "")

        if self.mode == "protect":
            lay = _setup_filee_dialog(
                self,
                "Filee Classic — Kunci PDF (AES-256)",
                "Kunci PDF dengan Password",
                info + "  •  Enkripsi AES-256 Lossless tanpa menurunkan kualitas.",
            )
        else:
            lay = _setup_filee_dialog(
                self,
                "Filee Classic — Buka Password PDF",
                "Buka Password PDF (Unlock)",
                info + "  •  Masukkan password untuk menyimpan salinan PDF tanpa kunci.",
            )

        card, c_lay = _make_card_frame((18, 16, 18, 16), 10)
        form = QtWidgets.QFormLayout()
        form.setSpacing(10)

        self.ed_pw = QtWidgets.QLineEdit()
        self.ed_pw.setEchoMode(QtWidgets.QLineEdit.Password)
        self.ed_pw.setPlaceholderText("Masukkan password PDF...")
        form.addRow("Password:", self.ed_pw)

        self.ed_pw2 = None
        self.chk_allow_print = None
        self.chk_allow_copy = None
        if self.mode == "protect":
            self.ed_pw2 = QtWidgets.QLineEdit()
            self.ed_pw2.setEchoMode(QtWidgets.QLineEdit.Password)
            self.ed_pw2.setPlaceholderText("Ulangi password...")
            form.addRow("Konfirmasi:", self.ed_pw2)

        self.chk_show_pw = QtWidgets.QCheckBox("Tampilkan karakter password")
        self.chk_show_pw.toggled.connect(self._toggle_pw_vis)
        form.addRow(self.chk_show_pw)

        if self.mode == "protect":
            self.chk_allow_print = QtWidgets.QCheckBox("Izinkan Cetak")
            self.chk_allow_print.setChecked(True)
            self.chk_allow_copy = QtWidgets.QCheckBox("Izinkan Salin")
            self.chk_allow_copy.setChecked(True)
            form.addRow(self.chk_allow_print)
            form.addRow(self.chk_allow_copy)

        c_lay.addLayout(form)
        lay.addWidget(card)
        lay.addStretch()
        ok_lbl = "Kunci PDF Sekarang" if self.mode == "protect" else "Buka Kunci PDF"
        lay.addLayout(_make_footer_buttons(self, ok_lbl, self._validate_and_accept))

    def _toggle_pw_vis(self, checked):
        m = QtWidgets.QLineEdit.Normal if checked else QtWidgets.QLineEdit.Password
        self.ed_pw.setEchoMode(m)
        if self.ed_pw2 is not None:
            self.ed_pw2.setEchoMode(m)

    def _validate_and_accept(self):
        pw = self.ed_pw.text()
        if not pw:
            QtWidgets.QMessageBox.warning(self, "Password PDF", "Password tidak boleh kosong.")
            return
        if self.mode == "protect" and self.ed_pw2 is not None:
            if pw != self.ed_pw2.text():
                QtWidgets.QMessageBox.warning(self, "Password PDF", "Konfirmasi password tidak cocok.")
                return
        self.accept()

    def get_params(self):
        return {
            "password": self.ed_pw.text(),
            "allow_print": self.chk_allow_print.isChecked() if self.chk_allow_print else True,
            "allow_copy": self.chk_allow_copy.isChecked() if self.chk_allow_copy else True,
        }


# ---------------------------------------------------------------------------
# 15. WATERMARK DIALOG (PDF VEKTOR & GAMBAR HQ — 100% OFFLINE)
# ---------------------------------------------------------------------------
class WatermarkDialog(QtWidgets.QDialog):
    """Tambah watermark teks rapi ke dokumen PDF (vektor) atau Gambar (HQ)."""
    def __init__(self, files, is_pdf=False, parent=None):
        super(WatermarkDialog, self).__init__(parent)
        self.files = list(files or [])
        self.is_pdf = bool(is_pdf)
        self._color_hex = "#808080"
        self.resize(500, 380)

        f0 = os.path.basename(self.files[0]) if self.files else ("dokumen.pdf" if is_pdf else "gambar.png")
        info = f0 + (" (+{0} file lainnya)".format(len(self.files) - 1) if len(self.files) > 1 else "")
        kind_lbl = "PDF (Vektor)" if is_pdf else "Gambar (Kualitas Asli)"

        lay = _setup_filee_dialog(
            self,
            "Filee Classic — Watermark " + kind_lbl,
            "Tambah Watermark Teks",
            info + "  •  Mode " + kind_lbl,
        )

        card, c_lay = _make_card_frame((18, 16, 18, 16), 12)
        form = QtWidgets.QFormLayout()
        form.setSpacing(10)

        self.ed_text = QtWidgets.QLineEdit("RAHASIA")
        self.ed_text.setPlaceholderText("Contoh: RAHASIA, DRAFT, © Nama Anda...")
        form.addRow("Teks Watermark:", self.ed_text)

        self.cb_pos = QtWidgets.QComboBox()
        for lbl, key in [
            ("Tengah (Diagonal 45°)", "center_diag"),
            ("Tengah (Datar)", "center_flat"),
            ("Pojok Kanan Bawah", "bottom_right"),
            ("Pojok Kiri Bawah", "bottom_left"),
            ("Atas Tengah", "top_center"),
            ("Ubin Berulang (Tiled)", "tiled"),
        ]:
            self.cb_pos.addItem(lbl, key)
        form.addRow("Posisi:", self.cb_pos)

        # Color quick swatches
        col_row = QtWidgets.QHBoxLayout()
        col_row.setSpacing(8)
        self._wm_col_btns = {}
        for cname, chex in [
            ("Abu-abu", "#808080"),
            ("Merah", "#EF4444"),
            ("Ungu Filee", "#7F77DD"),
            ("Hitam", "#111111"),
            ("Putih", "#FFFFFF"),
        ]:
            b = QtWidgets.QPushButton("")
            b.setFixedSize(26, 26)
            b.setToolTip(cname)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _c=False, hx=chex: self._set_color(hx))
            self._wm_col_btns[chex] = b
            col_row.addWidget(b)
        col_row.addStretch()
        form.addRow("Warna Teks:", col_row)

        op_row = QtWidgets.QHBoxLayout()
        self.sl_opacity = QtWidgets.QSlider(Qt.Horizontal)
        self.sl_opacity.setRange(10, 85)
        self.sl_opacity.setValue(30)
        self._lbl_op = QtWidgets.QLabel("30%")
        self._lbl_op.setMinimumWidth(36)
        self.sl_opacity.valueChanged.connect(lambda v: self._lbl_op.setText("{0}%".format(v)))
        op_row.addWidget(self.sl_opacity, 1)
        op_row.addWidget(self._lbl_op)
        form.addRow("Transparansi:", op_row)

        self.sp_size = QtWidgets.QSpinBox()
        self.sp_size.setRange(14, 140)
        self.sp_size.setValue(48 if is_pdf else 42)
        self.sp_size.setSuffix(" pt")
        form.addRow("Ukuran Huruf:", self.sp_size)

        c_lay.addLayout(form)
        lay.addWidget(card)
        lay.addStretch()
        lay.addLayout(_make_footer_buttons(self, "Terapkan Watermark", self._validate_and_accept))
        self._set_color("#808080")

    def _set_color(self, hex_col):
        self._color_hex = hex_col
        for hx, btn in self._wm_col_btns.items():
            acc_hex = _active_theme_palette().get("accent", "#7F77DD")
            bd = "2px solid " + acc_hex if hx == hex_col else "1px solid rgba(128,128,128,0.5)"
            btn.setStyleSheet(
                "QPushButton {{ background-color: {0}; border: {1}; border-radius: 13px; min-width: 0px; min-height: 0px; padding: 0px; }}".format(hx, bd)
            )

    def _validate_and_accept(self):
        if not self.ed_text.text().strip():
            QtWidgets.QMessageBox.warning(self, "Watermark", "Teks watermark tidak boleh kosong.")
            return
        self.accept()

    def get_params(self):
        return {
            "text": self.ed_text.text().strip(),
            "position": self.cb_pos.currentData() or "center_diag",
            "color": self._color_hex,
            "opacity": self.sl_opacity.value() / 100.0,
            "font_size": self.sp_size.value(),
        }


# ---------------------------------------------------------------------------
# 16. PDF PAGE NUMBERS DIALOG (iLovePDF PAGE NUMBERS — 100% VECTOR OFFLINE)
# ---------------------------------------------------------------------------
class PdfPageNumbersDialog(QtWidgets.QDialog):
    """Beri nomor halaman vektor secara otomatis pada PDF."""
    def __init__(self, files, parent=None):
        super(PdfPageNumbersDialog, self).__init__(parent)
        self.files = list(files or [])
        self.resize(480, 340)
        f0 = os.path.basename(self.files[0]) if self.files else "dokumen.pdf"
        info = f0 + (" (+{0} file lainnya)".format(len(self.files) - 1) if len(self.files) > 1 else "")

        lay = _setup_filee_dialog(
            self,
            "Filee Classic — Nomor Halaman PDF",
            "Beri Nomor Halaman PDF",
            info + "  •  Nomor halaman vektor rapi tanpa menurunkan kualitas PDF.",
        )
        card, c_lay = _make_card_frame((18, 16, 18, 16), 10)
        form = QtWidgets.QFormLayout()
        form.setSpacing(10)

        self.cb_fmt = QtWidgets.QComboBox()
        for lbl, fmt in [
            ("1, 2, 3", "{n}"),
            ("1 / 10", "{n} / {total}"),
            ("Halaman 1", "Halaman {n}"),
            ("Halaman 1 dari 10", "Halaman {n} dari {total}"),
            ("Page 1 of 10", "Page {n} of {total}"),
        ]:
            self.cb_fmt.addItem(lbl, fmt)
        form.addRow("Format Nomor:", self.cb_fmt)

        self.cb_pos = QtWidgets.QComboBox()
        for lbl, key in [
            ("Bawah Tengah", "bottom_center"),
            ("Bawah Kanan", "bottom_right"),
            ("Bawah Kiri", "bottom_left"),
            ("Atas Tengah", "top_center"),
            ("Atas Kanan", "top_right"),
            ("Atas Kiri", "top_left"),
        ]:
            self.cb_pos.addItem(lbl, key)
        form.addRow("Posisi:", self.cb_pos)

        self.sp_start_page = QtWidgets.QSpinBox()
        self.sp_start_page.setRange(1, 9999)
        self.sp_start_page.setValue(1)
        form.addRow("Mulai di Halaman ke-:", self.sp_start_page)

        self.sp_first_num = QtWidgets.QSpinBox()
        self.sp_first_num.setRange(1, 9999)
        self.sp_first_num.setValue(1)
        form.addRow("Nomor Awal:", self.sp_first_num)

        self.sp_size = QtWidgets.QSpinBox()
        self.sp_size.setRange(8, 28)
        self.sp_size.setValue(11)
        self.sp_size.setSuffix(" pt")
        form.addRow("Ukuran Huruf:", self.sp_size)

        c_lay.addLayout(form)
        lay.addWidget(card)
        lay.addStretch()
        lay.addLayout(_make_footer_buttons(self, "Tambahkan Nomor Halaman", self.accept))

    def get_params(self):
        return {
            "fmt": self.cb_fmt.currentData() or "{n}",
            "position": self.cb_pos.currentData() or "bottom_center",
            "start_page": self.sp_start_page.value(),
            "first_num": self.sp_first_num.value(),
            "font_size": self.sp_size.value(),
        }


# ---------------------------------------------------------------------------
# 17. PDF VISUAL CROP DIALOG (iLovePDF CROP PDF — LOSSLESS CROPBOX)
# ---------------------------------------------------------------------------
class PdfCropDialog(QtWidgets.QDialog):
    """Potong margin halaman PDF secara visual (100% lossless via CropBox)."""
    def __init__(self, pdf_path, cfg, parent=None):
        super(PdfCropDialog, self).__init__(parent)
        self.pdf_path = pdf_path
        self.cfg = cfg
        self.output_path = None
        self.doc = fitz.open(pdf_path)
        self.cur_page = 0
        self.resize(840, 640)

        lay = _setup_filee_dialog(
            self,
            "Filee Classic — Crop PDF " + os.path.basename(pdf_path),
            "Crop / Potong Margin PDF (Lossless)",
            "Tarik kotak pada pratinjau halaman PDF untuk menentukan area yang dipertahankan.",
        )

        card_bar, cb_lay = _make_card_frame((14, 10, 14, 10), 8)
        bar = QtWidgets.QHBoxLayout()
        bar.setSpacing(10)
        btn_prev = QtWidgets.QPushButton("← Sebelumnya")
        btn_prev.clicked.connect(lambda: self._go_page(self.cur_page - 1))
        self.lbl_pg = QtWidgets.QLabel("")
        self.lbl_pg.setFont(QtGui.QFont("Segoe UI", 10, QtGui.QFont.Bold))
        btn_next = QtWidgets.QPushButton("Berikutnya →")
        btn_next.clicked.connect(lambda: self._go_page(self.cur_page + 1))
        self.chk_all = QtWidgets.QCheckBox("Terapkan crop ke semua halaman")
        self.chk_all.setChecked(True)
        bar.addWidget(btn_prev)
        bar.addWidget(self.lbl_pg)
        bar.addWidget(btn_next)
        bar.addStretch()
        bar.addWidget(self.chk_all)
        cb_lay.addLayout(bar)
        lay.addWidget(card_bar)

        card_cv, cv_lay = _make_card_frame((8, 8, 8, 8), 0)
        pm0 = _render_pdf_page_pixmap(self.doc, 0, 760, 520)
        self.canvas = _CropCanvas(pm0)
        cv_lay.addWidget(self.canvas, 1)
        lay.addWidget(card_cv, 1)

        lay.addLayout(_make_footer_buttons(self, "Simpan PDF Terpotong", self._save))
        self._go_page(0)

    def _go_page(self, idx):
        if not self.doc or not (0 <= idx < len(self.doc)):
            return
        self.cur_page = idx
        self.lbl_pg.setText("Halaman {0} / {1}".format(idx + 1, len(self.doc)))
        pm = _render_pdf_page_pixmap(self.doc, idx, 760, 520)
        self.canvas.orig_pixmap = pm
        self.canvas.custom_box = None
        self.canvas.sel_rect = QRect()
        self.canvas.update()

    def _save(self):
        box = self.canvas.get_image_crop_box()
        if not box:
            QtWidgets.QMessageBox.warning(self, "Crop PDF", "Tarik kotak area crop terlebih dahulu pada halaman PDF.")
            return
        pm_w = max(1.0, float(self.canvas.orig_pixmap.width()))
        pm_h = max(1.0, float(self.canvas.orig_pixmap.height()))
        rx1, ry1, rx2, ry2 = box[0] / pm_w, box[1] / pm_h, box[2] / pm_w, box[3] / pm_h

        out_dir = resolve_out_dir(self.pdf_path, self.cfg)
        stem = os.path.splitext(os.path.basename(self.pdf_path))[0]
        out_p = get_unique_output_path(out_dir, stem + "_cropped", ".pdf", bool(self.cfg.get("overwrite_existing", False)))
        try:
            # Use a separate document so a failed export leaves the preview
            # and its coordinates intact for the next attempt.
            with fitz.open(self.pdf_path) as result:
                indices = range(len(result)) if self.chk_all.isChecked() else [self.cur_page]
                for pno in indices:
                    page = result.load_page(pno)
                    r = page.rect
                    selection = fitz.Rect(rx1 * r.width, ry1 * r.height,
                                          rx2 * r.width, ry2 * r.height)
                    box = selection * page.derotation_matrix
                    origin = page.cropbox.tl
                    box += (origin.x, origin.y, origin.x, origin.y)
                    page.set_cropbox(box & page.cropbox)
                result.save(out_p, deflate=True)
        except (OSError, RuntimeError, ValueError) as exc:
            QtWidgets.QMessageBox.warning(self, "Simpan Crop PDF", str(exc))
            return
        self.doc.close()
        self.doc = None
        self.output_path = out_p
        self.accept()

    def done(self, r):
        try:
            if getattr(self, "doc", None) is not None:
                self.doc.close()
                self.doc = None
        except Exception:
            pass
        super(PdfCropDialog, self).done(r)


# ---------------------------------------------------------------------------
# 13. WATCH FOLDER RENAME RULES DIALOG (MATCHES Filee-main RenameToolWindow)
# ---------------------------------------------------------------------------
class RenameToolDialog(QtWidgets.QDialog):
    """Editor pola penamaan & langkah rename otomatis (Watch Folders), mirip RenameToolWindow."""
    def __init__(self, name_pattern="", steps=None, sample_files=None, parent=None):
        super(RenameToolDialog, self).__init__(parent)
        self.setWindowTitle("Atur Penamaan File Hasil (Watch Folder)")
        self.resize(860, 600)
        self.setMinimumSize(640, 440)
        self.setWindowFlag(Qt.WindowMaximizeButtonHint, True)
        self.setSizeGripEnabled(True)
        self._steps = [dict(s) for s in (steps or [])]
        self._samples = list(sample_files or ["Dokumen Laporan (1).pdf", "Foto Liburan 2026.png"])

        from .rename_rules import (
            RENAME_STEP_KINDS,
            RENAME_TOKENS,
            RENAME_RECIPES,
            apply_rename_rules,
        )
        self._kinds = RENAME_STEP_KINDS
        self._apply_fn = apply_rename_rules

        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(12)

        lbl_h = QtWidgets.QLabel("Atur Penamaan File Hasil")
        lbl_h.setFont(QtGui.QFont("Segoe UI", 13, QtGui.QFont.Bold))
        lbl_sub = QtWidgets.QLabel(
            "Atur pola nama dan langkah otomatis untuk folder pantau."
        )
        lbl_sub.setWordWrap(True)
        root.addWidget(lbl_h)
        root.addWidget(lbl_sub)

        cols = QtWidgets.QHBoxLayout()
        cols.setSpacing(16)

        # Left column: Ready-made Recipes
        left_col = QtWidgets.QVBoxLayout()
        left_col.setSpacing(6)
        lbl_rec = QtWidgets.QLabel("Resep Siap Pakai (Klik 2x / + untuk tambah)")
        lbl_rec.setFont(QtGui.QFont("Segoe UI", 10, QtGui.QFont.Bold))
        lbl_rec.setWordWrap(True)
        left_col.addWidget(lbl_rec)

        rec_scroll = QtWidgets.QScrollArea()
        rec_scroll.setWidgetResizable(True)
        rec_scroll.setMinimumWidth(240)
        rec_scroll.setMaximumWidth(360)
        rec_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        rec_box = QtWidgets.QWidget()
        rec_lay = QtWidgets.QVBoxLayout(rec_box)
        rec_lay.setContentsMargins(2, 2, 4, 2)
        rec_lay.setSpacing(6)
        for rec in RENAME_RECIPES:
            card = QtWidgets.QFrame()
            card.setObjectName("Card")
            rl = QtWidgets.QHBoxLayout(card)
            rl.setContentsMargins(10, 8, 10, 8)
            rl.setSpacing(8)
            tc = QtWidgets.QVBoxLayout()
            tc.setSpacing(2)
            t1 = QtWidgets.QLabel(rec["title"])
            t1.setFont(QtGui.QFont("Segoe UI", 9, QtGui.QFont.Bold))
            t1.setWordWrap(True)
            t2 = QtWidgets.QLabel(rec["example"])
            t2.setObjectName("MutedText")
            t2.setWordWrap(True)
            tc.addWidget(t1)
            tc.addWidget(t2)
            rl.addLayout(tc, 1)
            btn_add_r = QtWidgets.QPushButton("+")
            btn_add_r.setProperty("compact", True)
            btn_add_r.setAccessibleName("Tambahkan resep ini")
            btn_add_r.setToolTip("Tambahkan resep ini")
            btn_add_r.clicked.connect(lambda _c=False, st=rec["step"]: self._add_step(dict(st)))
            rl.addWidget(btn_add_r, 0, Qt.AlignVCenter)
            rec_lay.addWidget(card)
        rec_lay.addStretch()
        rec_scroll.setWidget(rec_box)
        left_col.addWidget(rec_scroll, 1)
        cols.addLayout(left_col, 1)

        # Right column: Base Name + Steps + Live Preview
        right_scroll = QtWidgets.QScrollArea()
        right_scroll.setWidgetResizable(True)
        right_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        right_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        right_box = QtWidgets.QWidget()
        rlay = QtWidgets.QVBoxLayout(right_box)
        rlay.setContentsMargins(2, 2, 6, 6)
        rlay.setSpacing(14)

        # 1. Name Pattern + Tokens
        lbl_pat = QtWidgets.QLabel("Pola Nama Dasar (Opsional, kosong = nama file asli)")
        lbl_pat.setFont(QtGui.QFont("Segoe UI", 10, QtGui.QFont.Bold))
        rlay.addWidget(lbl_pat)
        self.ed_pattern = QtWidgets.QLineEdit(name_pattern or "")
        self.ed_pattern.setPlaceholderText("Contoh: {name}_{date} atau kosongkan untuk nama asli")
        self.ed_pattern.textChanged.connect(self._update_preview)
        rlay.addWidget(self.ed_pattern)

        tok_row = QtWidgets.QHBoxLayout()
        tok_row.setSpacing(6)
        for tok, desc in RENAME_TOKENS:
            tb = QtWidgets.QPushButton("+ " + tok)
            tb.setToolTip(desc)
            tb.clicked.connect(lambda _c=False, t=tok: self._insert_token(t))
            tok_row.addWidget(tb)
        tok_row.addStretch()
        rlay.addLayout(tok_row)

        # 2. Sequential Steps
        lbl_st = QtWidgets.QLabel("Langkah Aturan (Diterapkan Berurutan)")
        lbl_st.setFont(QtGui.QFont("Segoe UI", 10, QtGui.QFont.Bold))
        rlay.addWidget(lbl_st)

        self.steps_lay = QtWidgets.QVBoxLayout()
        self.steps_lay.setSpacing(6)
        rlay.addLayout(self.steps_lay)

        btn_add_step = QtWidgets.QPushButton("+ Tambah Langkah")
        btn_add_step.clicked.connect(lambda: self._add_step({"kind": "replace", "find": "", "replace": ""}))
        rlay.addWidget(btn_add_step, 0, Qt.AlignLeft)

        # 3. Preview Before -> After
        prev_card = QtWidgets.QFrame()
        prev_card.setObjectName("Card")
        pl = QtWidgets.QVBoxLayout(prev_card)
        pl.setContentsMargins(12, 10, 12, 10)
        pl.setSpacing(6)
        lbl_pv = QtWidgets.QLabel("Pratinjau Sebelum -> Sesudah")
        lbl_pv.setFont(QtGui.QFont("Segoe UI", 10, QtGui.QFont.Bold))
        pl.addWidget(lbl_pv)

        self.lbl_previews = QtWidgets.QLabel("")
        self.lbl_previews.setWordWrap(True)
        pl.addWidget(self.lbl_previews)

        try_row = QtWidgets.QHBoxLayout()
        self.ed_try = QtWidgets.QLineEdit("Contoh File Saya (1).pdf")
        self.ed_try.textChanged.connect(self._update_preview)
        self.lbl_try_out = QtWidgets.QLabel("")
        self.lbl_try_out.setFont(QtGui.QFont("Segoe UI", 10, QtGui.QFont.Bold))
        self.lbl_try_out.setWordWrap(True)
        try_row.addWidget(self.ed_try, 1)
        try_row.addWidget(QtWidgets.QLabel("  ->  "))
        try_row.addWidget(self.lbl_try_out, 1)
        pl.addLayout(try_row)
        rlay.addWidget(prev_card)
        rlay.addStretch()

        right_scroll.setWidget(right_box)
        cols.addWidget(right_scroll, 2)
        root.addLayout(cols, 1)

        btns = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Save | QtWidgets.QDialogButtonBox.Cancel)
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        root.addWidget(btns)

        self._rebuild_step_rows()
        self._update_preview()

    def _insert_token(self, tok):
        cur = self.ed_pattern.text()
        pos = self.ed_pattern.cursorPosition()
        self.ed_pattern.setText(cur[:pos] + tok + cur[pos:])
        self.ed_pattern.setFocus()

    def _add_step(self, step):
        self._steps.append(dict(step))
        self._rebuild_step_rows()
        self._update_preview()

    def _move_step_up(self, idx):
        if idx > 0:
            self._steps[idx - 1], self._steps[idx] = self._steps[idx], self._steps[idx - 1]
            self._rebuild_step_rows()
            self._update_preview()

    def _remove_step(self, idx):
        if 0 <= idx < len(self._steps):
            self._steps.pop(idx)
            self._rebuild_step_rows()
            self._update_preview()

    def _rebuild_step_rows(self):
        while self.steps_lay.count():
            it = self.steps_lay.takeAt(0)
            w = it.widget()
            if w is not None:
                w.deleteLater()

        if not self._steps:
            empty = QtWidgets.QLabel("Belum ada langkah. Pilih resep atau tambah langkah.")
            empty.setObjectName("MutedText")
            empty.setWordWrap(True)
            self.steps_lay.addWidget(empty)
            return

        for idx, st in enumerate(self._steps):
            row_w = QtWidgets.QFrame()
            row_w.setObjectName("Card")
            rl = QtWidgets.QHBoxLayout(row_w)
            rl.setContentsMargins(8, 6, 8, 6)
            rl.setSpacing(6)

            cb = QtWidgets.QComboBox()
            for k_id, k_lbl in self._kinds:
                cb.addItem(k_lbl, k_id)
            ki = cb.findData(st.get("kind", "replace"))
            if ki >= 0:
                cb.setCurrentIndex(ki)

            ed_find = QtWidgets.QLineEdit(st.get("find", ""))
            ed_find.setPlaceholderText("Cari...")
            ed_repl = QtWidgets.QLineEdit(st.get("replace", ""))
            ed_repl.setPlaceholderText("Ganti / Teks...")

            def _sync_fields(_val=None, i=idx, combo=cb, ef=ed_find, er=ed_repl):
                kd = combo.currentData()
                self._steps[i]["kind"] = kd
                self._steps[i]["find"] = ef.text()
                self._steps[i]["replace"] = er.text()
                ef.setVisible(kd in ("replace", "remove", "regex"))
                er.setVisible(kd in ("replace", "prefix", "suffix", "regex"))
                self._update_preview()

            cb.currentIndexChanged.connect(_sync_fields)
            ed_find.textChanged.connect(_sync_fields)
            ed_repl.textChanged.connect(_sync_fields)
            kd0 = cb.currentData()
            ed_find.setVisible(kd0 in ("replace", "remove", "regex"))
            ed_repl.setVisible(kd0 in ("replace", "prefix", "suffix", "regex"))

            btn_up = QtWidgets.QPushButton("↑")
            btn_up.setProperty("compact", True)
            btn_up.setAccessibleName("Naikkan urutan")
            btn_up.setToolTip("Naikkan urutan")
            btn_up.clicked.connect(lambda _c=False, i=idx: self._move_step_up(i))
            btn_del = QtWidgets.QPushButton("×")
            btn_del.setProperty("compact", True)
            btn_del.setAccessibleName("Hapus langkah")
            btn_del.setToolTip("Hapus langkah")
            btn_del.clicked.connect(lambda _c=False, i=idx: self._remove_step(i))

            rl.addWidget(cb)
            rl.addWidget(ed_find, 1)
            rl.addWidget(ed_repl, 1)
            rl.addWidget(btn_up)
            rl.addWidget(btn_del)
            self.steps_lay.addWidget(row_w)

    def _update_preview(self):
        pat = self.ed_pattern.text()
        lines = []
        for idx, s in enumerate(self._samples, start=1):
            stem, ext = os.path.splitext(s)
            new_stem = self._apply_fn(stem, pat, self._steps, ext, idx)
            lines.append("{0}   ->   {1}{2}".format(s, new_stem, ext))
        self.lbl_previews.setText("\n".join(lines))

        ts = self.ed_try.text().strip()
        if ts:
            t_stem, t_ext = os.path.splitext(ts)
            t_new = self._apply_fn(t_stem, pat, self._steps, t_ext, 1)
            self.lbl_try_out.setText(t_new + t_ext)
        else:
            self.lbl_try_out.setText("")

    def get_result(self):
        return (self.ed_pattern.text().strip(), [dict(s) for s in self._steps])
