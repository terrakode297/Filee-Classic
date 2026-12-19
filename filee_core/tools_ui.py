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

from .converters import get_unique_output_path, resolve_out_dir
from .win7_compat import get_resource_path, load_config, load_theme_palette, find_7zip, find_rar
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


def _active_theme_palette():
    try:
        cfg = load_config()
        return load_theme_palette(
            cfg.get("theme_file", "filee_soft.json"),
            cfg.get("theme_mode", "dark"),
            cfg.get("custom_accent", ""),
        )
    except Exception:
        return {"page": "#1B1B19", "surface": "#262624", "surfaceAlt": "#31312E", "accent": "#7F77DD", "border": "#454542"}


def _setup_filee_dialog(dlg, win_title, heading, subtext=""):
    """Applies unified Filee Classic chrome (icon, margins, header) to all Donut tool dialogs."""
    dlg.setWindowTitle(win_title)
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
        lbl_s.setWordWrap(True)
        hdr.addWidget(lbl_s)
    root.addLayout(hdr)
    return root


def _make_card_frame(margins=(14, 12, 14, 12), spacing=10):
    card = QtWidgets.QFrame()
    card.setObjectName("Card")
    lay = QtWidgets.QVBoxLayout(card)
    lay.setContentsMargins(*margins)
    lay.setSpacing(spacing)
    return card, lay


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


def _save_pil_preserve_quality(pil_img, src_path, out_path, cfg):
    ext = os.path.splitext(out_path)[1].lower()
    if ext in (".jpg", ".jpeg"):
        rgb = pil_img.convert("RGB")
        kw = {"quality": int(cfg.get("jpeg_quality", 98)), "optimize": True}
        if cfg.get("jpeg_subsampling_444", True):
            kw["subsampling"] = 0
        rgb.save(out_path, "JPEG", **kw)
    elif ext == ".webp":
        pil_img.save(out_path, "WEBP", quality=int(cfg.get("webp_quality", 95)), method=4)
    elif ext in (".tif", ".tiff"):
        pil_img.save(out_path, "TIFF", compression="tiff_deflate")
    else:
        pil_img.save(out_path, "PNG", compress_level=3)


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
        if event.button() == Qt.LeftButton:
            self.dragging = True
            self.start_pt = event.pos()
            self.end_pt = event.pos()
            self.sel_rect = QRect(self.start_pt, self.end_pt)
            self.update()

    def mouseMoveEvent(self, event):
        if self.dragging:
            pt = event.pos()
            if self.aspect_ratio > 0:
                dx = pt.x() - self.start_pt.x()
                dy = int(abs(dx) / self.aspect_ratio) * (1 if pt.y() >= self.start_pt.y() else -1)
                pt = QPoint(self.start_pt.x() + dx, self.start_pt.y() + dy)
            self.end_pt = pt
            self.sel_rect = QRect(self.start_pt, self.end_pt).normalized()
            self.update()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.dragging = False
            self.update()

    def get_image_crop_box(self):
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
        right = int((inter.right() - disp.left()) * sx)
        bottom = int((inter.bottom() - disp.top()) * sy)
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
        if not self.sel_rect.isEmpty():
            inter = self.sel_rect.intersected(disp)
            acc = QColor(pal.get("accent", "#7F77DD"))
            p.setPen(QPen(acc, 2, Qt.SolidLine))
            fill_c = QColor(acc)
            fill_c.setAlpha(55)
            p.setBrush(fill_c)
            p.drawRect(inter)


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
            "Tarik kotak pada gambar untuk memotong dengan kualitas penuh (lossless).",
        )
        card_top, ct_lay = _make_card_frame((14, 10, 14, 10), 8)
        top_bar = QtWidgets.QHBoxLayout()
        top_bar.setSpacing(10)
        top_bar.addWidget(QtWidgets.QLabel("Rasio Aspek:"))
        self.cb_ratio = QtWidgets.QComboBox()
        self.cb_ratio.setFixedWidth(180)
        self.cb_ratio.addItems(["Bebas (Free)", "1 : 1 (Persegi)", "16 : 9", "4 : 3", "3 : 2"])
        self.cb_ratio.currentIndexChanged.connect(self._on_ratio)
        top_bar.addWidget(self.cb_ratio)
        top_bar.addStretch()
        lbl_dim = QtWidgets.QLabel("{0} × {1} px".format(self.pil_img.width, self.pil_img.height))
        lbl_dim.setObjectName("MutedText")
        top_bar.addWidget(lbl_dim)
        ct_lay.addLayout(top_bar)
        layout.addWidget(card_top)

        card_cv, cv_lay = _make_card_frame((8, 8, 8, 8), 0)
        self.canvas = _CropCanvas(_pil_to_qpixmap(self.pil_img))
        cv_lay.addWidget(self.canvas, 1)
        layout.addWidget(card_cv, 1)

        layout.addLayout(_make_footer_buttons(self, "Simpan Hasil Crop", self._save))

    def _on_ratio(self, idx):
        ratios = [0.0, 1.0, 16.0 / 9.0, 4.0 / 3.0, 3.0 / 2.0]
        self.canvas.set_aspect_ratio(ratios[idx])

    def _save(self):
        box = self.canvas.get_image_crop_box()
        if not box:
            QtWidgets.QMessageBox.warning(self, "Crop", "Tarik area kotak terlebih dahulu pada gambar.")
            return
        cropped = self.pil_img.crop(box)
        out_dir = resolve_out_dir(self.image_path, self.cfg)
        stem, ext = os.path.splitext(os.path.basename(self.image_path))
        if ext.lower() not in (".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tiff"):
            ext = ".png"
        out_p = get_unique_output_path(out_dir, stem + "_cropped", ext, bool(self.cfg.get("overwrite_existing", False)))
        _save_pil_preserve_quality(cropped, self.image_path, out_p, self.cfg)
        self.output_path = out_p
        self.accept()


# ---------------------------------------------------------------------------
# 2. IMAGE EDIT TOOL DIALOG
# ---------------------------------------------------------------------------
class ImageEditDialog(QtWidgets.QDialog):
    def __init__(self, image_path, cfg, parent=None):
        super(ImageEditDialog, self).__init__(parent)
        self.image_path = image_path
        self.cfg = cfg
        self.output_path = None
        self.resize(840, 580)

        self.orig_img = _open_image_safe(image_path)
        try:
            self.orig_img = ImageOps.exif_transpose(self.orig_img)
        except Exception:
            pass
        self.orig_img = self.orig_img.convert("RGBA")
        # Pre-compute thumbnail once so sliders/filters stay instant on low-spec CPUs
        self._preview_base = self.orig_img.copy()
        self._preview_base.thumbnail((480, 480), Image.LANCZOS)
        self._preview_timer = QtCore.QTimer(self)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.setInterval(30)
        self._preview_timer.timeout.connect(self._render_preview_now)

        root = _setup_filee_dialog(
            self,
            "Filee Classic — Edit Gambar " + os.path.basename(image_path),
            "Edit Gambar",
            os.path.basename(image_path) + "  •  {0} × {1} px".format(self.orig_img.width, self.orig_img.height),
        )
        main = QtWidgets.QHBoxLayout()
        main.setSpacing(14)

        card_pv, pv_lay = _make_card_frame((10, 10, 10, 10), 0)
        self.lbl_preview = QtWidgets.QLabel()
        self.lbl_preview.setAlignment(Qt.AlignCenter)
        self.lbl_preview.setMinimumSize(430, 420)
        self.lbl_preview.setStyleSheet(
            "background-color: {0}; border-radius: 10px;".format(_active_theme_palette().get("page", "#1B1B19"))
        )
        pv_lay.addWidget(self.lbl_preview, 1)
        main.addWidget(card_pv, 1)

        card_ctrl, ctrl = _make_card_frame((18, 16, 18, 16), 10)
        card_ctrl.setFixedWidth(290)
        form = QtWidgets.QFormLayout()
        form.setSpacing(10)

        self.sp_scale = QtWidgets.QSpinBox()
        self.sp_scale.setRange(5, 400)
        self.sp_scale.setValue(100)
        self.sp_scale.setSuffix(" %")
        self.sp_scale.valueChanged.connect(self._update_preview)
        form.addRow("Skala Ukuran:", self.sp_scale)

        self.cb_rot = QtWidgets.QComboBox()
        self.cb_rot.addItems(["0°", "90° Kanan", "180°", "90° Kiri"])
        self.cb_rot.currentIndexChanged.connect(self._update_preview)
        form.addRow("Rotasi:", self.cb_rot)

        self.chk_fliph = QtWidgets.QCheckBox("Flip Horizontal")
        self.chk_fliph.toggled.connect(self._update_preview)
        self.chk_flipv = QtWidgets.QCheckBox("Flip Vertikal")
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

        self.chk_gray = QtWidgets.QCheckBox("Hitam Putih (Grayscale)")
        self.chk_gray.toggled.connect(self._update_preview)
        form.addRow(self.chk_gray)

        self.chk_trim = QtWidgets.QCheckBox("Auto-Trim Transparan")
        self.chk_trim.toggled.connect(self._update_preview)
        form.addRow(self.chk_trim)

        ctrl.addLayout(form)
        ctrl.addStretch()
        main.addWidget(card_ctrl)
        root.addLayout(main, 1)
        root.addLayout(_make_footer_buttons(self, "Simpan (HQ)", self._save))

        self._render_preview_now()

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
            bbox = res.getbbox()
            if bbox:
                res = res.crop(bbox)
        sc = self.sp_scale.value()
        if sc != 100 and (not is_preview or sc < 100):
            nw = max(1, int(res.width * sc / 100.0))
            nh = max(1, int(res.height * sc / 100.0))
            res = res.resize((nw, nh), Image.LANCZOS)
        b = self.sl_bright.value() / 100.0
        c = self.sl_contrast.value() / 100.0
        if abs(b - 1.0) > 0.01:
            res = ImageEnhance.Brightness(res).enhance(b)
        if abs(c - 1.0) > 0.01:
            res = ImageEnhance.Contrast(res).enhance(c)
        if self.chk_gray.isChecked():
            res = ImageOps.grayscale(res).convert("RGBA")
        return res

    def _update_preview(self):
        self._preview_timer.start()

    def _render_preview_now(self):
        edited = self._apply_edits(self._preview_base, is_preview=True)
        pix = _pil_to_qpixmap(edited)
        self.lbl_preview.setPixmap(pix.scaled(self.lbl_preview.size() - QSize(12, 12), Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def _save(self):
        edited = self._apply_edits(self.orig_img)
        out_dir = resolve_out_dir(self.image_path, self.cfg)
        stem, ext = os.path.splitext(os.path.basename(self.image_path))
        if ext.lower() not in (".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tiff"):
            ext = ".png"
        out_p = get_unique_output_path(out_dir, stem + "_edited", ext, bool(self.cfg.get("overwrite_existing", False)))
        _save_pil_preserve_quality(edited, self.image_path, out_p, self.cfg)
        self.output_path = out_p
        self.accept()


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
        if event.button() == Qt.LeftButton:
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
            inter = self.cur_rect.intersected(disp)
            if inter.width() > 4 and inter.height() > 4:
                sx = self.orig_pixmap.width() / float(disp.width())
                sy = self.orig_pixmap.height() / float(disp.height())
                box = (
                    int((inter.left() - disp.left()) * sx),
                    int((inter.top() - disp.top()) * sy),
                    int((inter.right() - disp.left()) * sx),
                    int((inter.bottom() - disp.top()) * sy),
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
        btn_undo = QtWidgets.QPushButton("Undo Area")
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

        out_dir = resolve_out_dir(self.image_path, self.cfg)
        stem, ext = os.path.splitext(os.path.basename(self.image_path))
        if ext.lower() not in (".jpg", ".jpeg", ".png", ".webp"):
            ext = ".png"
        out_p = get_unique_output_path(out_dir, stem + "_hidden", ext, bool(self.cfg.get("overwrite_existing", False)))
        _save_pil_preserve_quality(res, self.image_path, out_p, self.cfg)
        self.output_path = out_p
        self.accept()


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

        tools = QtWidgets.QHBoxLayout()
        tools.setSpacing(6)
        for label, slot, is_danger in [
            ("← Mundur", self._move_up, False),
            ("Maju →", self._move_down, False),
            ("Putar -90°", lambda: self._rot(-90), False),
            ("Putar +90°", lambda: self._rot(90), False),
            ("Hapus", self._delete_page, True),
        ]:
            b = QtWidgets.QPushButton(label)
            if is_danger:
                b.setObjectName("GhostDangerBtn")
            b.clicked.connect(slot)
            tools.addWidget(b)
        tools.addStretch()
        cl_lay.addLayout(tools)
        body.addWidget(card_l, 3)

        # Right pane: large live page viewer
        card_r, cr_lay = _make_card_frame((14, 14, 14, 14), 8)
        card_r.setFixedWidth(310)
        self.lbl_pv_title = QtWidgets.QLabel("Pratinjau Halaman")
        self.lbl_pv_title.setFont(QtGui.QFont("Segoe UI", 9.5, QtGui.QFont.Bold))
        cr_lay.addWidget(self.lbl_pv_title)
        self.lbl_big_pv = QtWidgets.QLabel()
        self.lbl_big_pv.setAlignment(Qt.AlignCenter)
        self.lbl_big_pv.setMinimumSize(270, 360)
        self.lbl_big_pv.setStyleSheet(
            "background-color: {0}; border-radius: 10px;".format(_active_theme_palette().get("page", "#1B1B19"))
        )
        cr_lay.addWidget(self.lbl_big_pv, 1)
        self.lbl_pv_meta = QtWidgets.QLabel("")
        self.lbl_pv_meta.setObjectName("MutedText")
        self.lbl_pv_meta.setAlignment(Qt.AlignCenter)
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
        qrow = QtWidgets.QHBoxLayout()
        qrow.setSpacing(6)
        for lbl, mode in [
            ("Pilih Semua", "all"),
            ("Kosongkan", "none"),
            ("Ganjil", "odd"),
            ("Genap", "even"),
        ]:
            b = QtWidgets.QPushButton(lbl)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _c=False, m=mode: self._quick_select(m))
            qrow.addWidget(b)
        qrow.addStretch()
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
        card_pv.setFixedWidth(330)
        self.lbl_pv_hdr = QtWidgets.QLabel("Pratinjau Halaman 1")
        self.lbl_pv_hdr.setFont(QtGui.QFont("Segoe UI", 9.5, QtGui.QFont.Bold))
        pv_lay.addWidget(self.lbl_pv_hdr)
        self.lbl_big_preview = QtWidgets.QLabel()
        self.lbl_big_preview.setAlignment(Qt.AlignCenter)
        self.lbl_big_preview.setMinimumSize(295, 290)
        self.lbl_big_preview.setStyleSheet(
            "background-color: {0}; border-radius: 10px;".format(_active_theme_palette().get("page", "#1B1B19"))
        )
        pv_lay.addWidget(self.lbl_big_preview, 1)
        right_col.addWidget(card_pv, 1)

        card_opt, co_lay = _make_card_frame((14, 12, 14, 12), 8)
        card_opt.setFixedWidth(330)
        lbl_r = QtWidgets.QLabel("Rentang Halaman Dipilih")
        lbl_r.setObjectName("MutedText")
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
        ])
        co_lay.addWidget(lbl_m)
        co_lay.addWidget(self.cb_mode)
        right_col.addWidget(card_opt)

        body.addLayout(right_col)
        layout.addLayout(body, 1)
        layout.addLayout(_make_footer_buttons(self, "Split / Pisah PDF", self.accept))

        if self.total_pages > 0:
            self.lst_thumbs.setCurrentRow(0)
            self._on_page_focused(0)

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
            "split_mode": "separate" if self.cb_mode.currentIndex() == 0 else "extract_one",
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
        self.chk_lossless = QtWidgets.QCheckBox("Stream Copy Lossless (Tanpa Re-Encode / 100% Kualitas Asli)")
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
class BatchRenameDialog(QtWidgets.QDialog):
    def __init__(self, files, parent=None):
        super(BatchRenameDialog, self).__init__(parent)
        self.files = list(files)
        self.renamed_count = 0
        self.setWindowTitle("Filee Batch Rename")
        self.resize(620, 440)

        layout = QtWidgets.QVBoxLayout(self)
        form = QtWidgets.QFormLayout()
        self.ed_prefix = QtWidgets.QLineEdit()
        self.ed_suffix = QtWidgets.QLineEdit()
        self.ed_find = QtWidgets.QLineEdit()
        self.ed_replace = QtWidgets.QLineEdit()
        self.chk_num = QtWidgets.QCheckBox("Tambahkan Nomor Urut (_001, _002, ...)")

        for w in (self.ed_prefix, self.ed_suffix, self.ed_find, self.ed_replace):
            w.textChanged.connect(self._update_preview)
        self.chk_num.toggled.connect(self._update_preview)

        form.addRow("Prefix (Awalan):", self.ed_prefix)
        form.addRow("Suffix (Akhiran):", self.ed_suffix)
        form.addRow("Cari Teks:", self.ed_find)
        form.addRow("Ganti Dengan:", self.ed_replace)
        form.addRow(self.chk_num)
        layout.addLayout(form)

        self.tbl = QtWidgets.QTableWidget(len(self.files), 2)
        self.tbl.setHorizontalHeaderLabels(["Nama Lama", "Nama Baru (Pratinjau)"])
        self.tbl.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.tbl, 1)

        btns = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
        btns.accepted.connect(self._apply)
        btns.rejected.connect(self.reject)
        layout.addWidget(btns)
        self._update_preview()

    def _compute_new_name(self, path, idx):
        bname = os.path.basename(path)
        stem, ext = os.path.splitext(bname)
        if os.path.isdir(path):
            stem, ext = bname, ""
        find_t = self.ed_find.text()
        if find_t:
            stem = stem.replace(find_t, self.ed_replace.text())
        new_stem = self.ed_prefix.text() + stem + self.ed_suffix.text()
        if self.chk_num.isChecked():
            new_stem += "_{0:03d}".format(idx)
        safe = "".join(ch for ch in (new_stem + ext) if ch not in '\\/:*?"<>|')
        return safe or bname

    def _update_preview(self):
        for i, p in enumerate(self.files):
            old_n = os.path.basename(p)
            new_n = self._compute_new_name(p, i + 1)
            self.tbl.setItem(i, 0, QtWidgets.QTableWidgetItem(old_n))
            self.tbl.setItem(i, 1, QtWidgets.QTableWidgetItem(new_n))

    def _apply(self):
        cnt = 0
        for i, p in enumerate(self.files):
            new_n = self._compute_new_name(p, i + 1)
            dst = os.path.join(os.path.dirname(os.path.abspath(p)), new_n)
            if dst != os.path.abspath(p) and not os.path.exists(dst):
                try:
                    os.rename(p, dst)
                    cnt += 1
                except Exception:
                    pass
        self.renamed_count = cnt
        self.accept()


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
            info_txt += " (+{0} file lainnya)".format(len(self.files) - 1)

        layout = _setup_filee_dialog(
            self,
            "Filee Classic — Kompres Target Ukuran",
            "Kompres Target Ukuran",
            info_txt + "  •  Hasil aktual dibandingkan jujur terhadap target setelah selesai.",
        )

        # Target & Strategy Card
        card, c_lay = _make_card_frame((16, 12, 16, 12), 10)
        form = QtWidgets.QFormLayout()
        form.setSpacing(8)
        target_row = QtWidgets.QHBoxLayout()
        self.sp_target = QtWidgets.QSpinBox()
        self.sp_target.setRange(20, 500000)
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
        self.rb_quality = QtWidgets.QRadioButton("Prioritas Kualitas — Jaga ketajaman gambar/teks (tidak memaksa turun di bawah batas aman)")
        self.rb_size = QtWidgets.QRadioButton("Prioritas Ukuran — Kejar target ukuran lebih agresif (kualitas/resolusi dapat menurun)")
        self.rb_quality.setChecked(True)
        prio_box.addWidget(self.rb_quality)
        prio_box.addWidget(self.rb_size)
        form.addRow("Strategi:", prio_box)

        # Keep chk_safe alias for backward compatibility with existing tests
        self.chk_safe = self.rb_quality

        self.sp_min_q = QtWidgets.QSpinBox()
        self.sp_min_q.setRange(55, 95)
        self.sp_min_q.setValue(80)
        self.sp_min_q.setSuffix(" %")
        form.addRow("Kualitas Minimum:", self.sp_min_q)
        self.rb_quality.toggled.connect(self._on_priority_changed)

        c_lay.addLayout(form)

        # Explicit PDF rasterization transparency warning
        self.chk_allow_raster = QtWidgets.QCheckBox(
            "Izinkan rasterisasi halaman PDF jika optimasi lossless masih melebihi target"
        )
        self.chk_allow_raster.setChecked(True)
        self.lbl_pdf_warn = QtWidgets.QLabel(
            "Peringatan PDF: Optimasi lossless dijalankan terlebih dahulu agar teks tetap vektor. "
            "Jika ukuran masih melebihi target dan rasterisasi aktif, halaman PDF akan diubah menjadi gambar "
            "sehingga teks tidak lagi dapat diseleksi atau dicari."
        )
        self.lbl_pdf_warn.setWordWrap(True)
        self.lbl_pdf_warn.setStyleSheet(
            "color: #F59E0B; background-color: rgba(245, 158, 11, 0.12); "
            "border: 1px solid rgba(245, 158, 11, 0.45); border-radius: 8px; padding: 8px; font-size: 8.6pt;"
        )
        if self.is_pdf:
            c_lay.addWidget(self.chk_allow_raster)
            c_lay.addWidget(self.lbl_pdf_warn)
        layout.addWidget(card)

        # Output Naming & Destination Card (P1.1)
        out_card, oc_lay = _make_card_frame((14, 12, 14, 12), 8)
        def _ext_for(p):
            if self.is_pdf:
                return ".pdf"
            e = os.path.splitext(p)[1].lower()
            return e if e in (".jpg", ".jpeg", ".png", ".webp") else ".jpg"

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
        layout.addWidget(out_card, 1 if len(self.files) > 1 else 0)

        foot = _make_footer_buttons(self, "Mulai Kompres", self._on_accept)
        self._btn_ok = foot.itemAt(foot.count() - 1).widget()
        active_ctrl = self.naming_multi if self.naming_multi is not None else self.naming_single
        active_ctrl.validity_changed.connect(lambda ok, _m: self._btn_ok.setEnabled(bool(ok)))
        self._btn_ok.setEnabled(active_ctrl.is_valid())
        layout.addLayout(foot)

    def _on_priority_changed(self, is_quality):
        self.sp_min_q.setEnabled(bool(is_quality))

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
            "target_bytes": max(20 * 1024, val * mult),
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
    - Offers 'Keep Best Result' or 'Compress Harder (Quality Warning)' when unmet.
    """
    def __init__(self, reports, parent=None):
        super(CompressionReportDialog, self).__init__(parent)
        self.reports = list(reports or [])
        self.retry_harder = False
        self.unmet_items = [r for r in self.reports if not r.get("target_met", False)]
        self.resize(650, 390)

        met_cnt = len(self.reports) - len(self.unmet_items)
        all_met = (len(self.unmet_items) == 0 and len(self.reports) > 0)
        title_t = "Target Kompresi Tercapai" if all_met else "Laporan Kompresi — Target Belum Sepenuhnya Tercapai"
        sub_t = (
            "{0} dari {1} file berhasil memenuhi target ukuran.".format(met_cnt, len(self.reports))
            if all_met else
            "{0} dari {1} file masih melebihi target agar kualitas tidak langsung rusak. Pilih simpan hasil terbaik atau kompres lebih jauh.".format(
                len(self.unmet_items), len(self.reports)
            )
        )
        lay = _setup_filee_dialog(self, "Filee Classic — Laporan Kompresi", title_t, sub_t)

        card, c_lay = _make_card_frame((12, 12, 12, 12), 8)
        self.tbl = QtWidgets.QTableWidget(len(self.reports), 5)
        self.tbl.setHorizontalHeaderLabels(["File Hasil", "Ukuran Awal", "Target", "Ukuran Aktual", "Status"])
        self.tbl.verticalHeader().setVisible(False)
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
            status_s = "Tercapai" if met else ("Belum Tercapai (+{0})".format(format_bytes_human(diff_b)))

            vals = [fname, orig_s, targ_s, act_s, status_s]
            for c_i, val in enumerate(vals):
                it = QtWidgets.QTableWidgetItem(val)
                it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                if c_i == 4:
                    it.setForeground(QtGui.QColor("#2ECC71" if met else "#EF4444"))
                self.tbl.setItem(row_i, c_i, it)

        c_lay.addWidget(self.tbl, 1)

        if any_raster:
            lbl_r = QtWidgets.QLabel(
                "Catatan PDF: Halaman PDF dirasterisasi menjadi gambar untuk mengejar target ukuran, "
                "sehingga teks di dalam hasil PDF ini tidak lagi dapat diseleksi atau dicari."
            )
            lbl_r.setWordWrap(True)
            lbl_r.setStyleSheet("color: #F59E0B; font-size: 8.6pt;")
            c_lay.addWidget(lbl_r)
        lay.addWidget(card, 1)

        btn_row = QtWidgets.QHBoxLayout()
        btn_row.setSpacing(8)
        if self.unmet_items:
            btn_harder = QtWidgets.QPushButton("Kompres Lebih Jauh (Peringatan: Kualitas Menurun)")
            btn_harder.setCursor(Qt.PointingHandCursor)
            btn_harder.clicked.connect(self._choose_harder)
            btn_row.addWidget(btn_harder)
        btn_row.addStretch()
        btn_keep = QtWidgets.QPushButton("Simpan Hasil Terbaik" if self.unmet_items else "Selesai")
        btn_keep.setObjectName("PrimaryBtn")
        btn_keep.setDefault(True)
        btn_keep.setCursor(Qt.PointingHandCursor)
        btn_keep.clicked.connect(self.accept)
        btn_row.addWidget(btn_keep)
        lay.addLayout(btn_row)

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

        if self._rar_missing:
            warn_rar = QtWidgets.QLabel(
                "Pembuatan arsip RAR tidak tersedia: WinRAR (Rar.exe / WinRAR.exe) tidak ditemukan di PC ini.\n"
                "7-Zip hanya mendukung pembuatan ZIP dan 7z (tidak bisa membuat RAR). "
                "Pasang WinRAR atau atur lokasinya di menu Mesin, atau pilih format ZIP / 7z."
            )
            warn_rar.setWordWrap(True)
            warn_rar.setStyleSheet(
                "color: #EF4444; background-color: rgba(239, 68, 68, 0.14); "
                "border: 1px solid #EF4444; border-radius: 10px; padding: 10px; font-weight: bold;"
            )
            lay.addWidget(warn_rar)

        # Primary compact card: Mode + Output Naming
        main_card, mc_lay = _make_card_frame((14, 12, 14, 12), 10)

        self.rb_combined = QtWidgets.QRadioButton("Gabung semua ke satu arsip")
        self.rb_separate = QtWidgets.QRadioButton("Buat arsip terpisah untuk tiap file/folder")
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

        lay.addWidget(main_card)

        # Collapsible Advanced Options toggle button
        self.btn_adv = QtWidgets.QPushButton("▸  Opsi Lanjutan (Split Volume, Password AES-256, Level, Integritas)")
        self.btn_adv.setCheckable(True)
        self.btn_adv.setChecked(False)
        self.btn_adv.setCursor(Qt.PointingHandCursor)
        self.btn_adv.setStyleSheet("text-align: left; padding: 8px 12px; font-weight: bold;")
        self.btn_adv.toggled.connect(self._toggle_advanced)
        lay.addWidget(self.btn_adv)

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
                "Catatan: ZIP terenkripsi AES-256 tidak dapat dibuka oleh Windows Explorer bawaan; "
                "gunakan Filee Classic, 7-Zip, atau WinRAR untuk mengekstraknya."
            )
            self.lbl_pw_compat.setObjectName("MutedText")
            self.lbl_pw_compat.setWordWrap(True)
            self.lbl_pw_compat.setStyleSheet("font-size: 8.3pt;")
            aform.addRow("", self.lbl_pw_compat)
        elif self.fmt == "rar":
            rar_bin = find_rar(self.cfg)
            if rar_bin and os.path.basename(rar_bin).lower() == "winrar.exe":
                lbl_wr = QtWidgets.QLabel(
                    "Catatan WinRAR GUI: Hanya WinRAR.exe yang terdeteksi (bukan Rar.exe konsol). "
                    "WinRAR GUI tidak membaca password via stdin; pasang/pilih Rar.exe untuk penyaluran password via stdin."
                )
                lbl_wr.setStyleSheet("color: #F59E0B; font-size: 8.3pt;")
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
            lbl_7z.setStyleSheet("color: #F59E0B; font-size: 8.5pt;")
            lbl_7z.setWordWrap(True)
            aform.addRow("", lbl_7z)

        adv_lay.addLayout(aform)
        lay.addWidget(self.adv_card)
        lay.addStretch()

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

    def undo(self):
        if self.shapes:
            self.shapes.pop()
            self.update()

    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton:
            return
        pt = self._to_img_pt(event.pos())
        if self.tool == "text":
            txt, ok = QtWidgets.QInputDialog.getText(self, "Tambah Teks", "Masukkan teks anotasi:")
            if ok and txt.strip():
                self.shapes.append({
                    "type": "text",
                    "p1": pt,
                    "p2": pt,
                    "color": QtGui.QColor(self.color),
                    "width": self.pen_width,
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
            "width": self.pen_width,
        }

    def mouseMoveEvent(self, event):
        if self.current_shape is None:
            return
        pt = self._to_img_pt(event.pos())
        self.current_shape["p2"] = pt
        if self.current_shape["type"] == "pen":
            self.current_shape["pts"].append(pt)
        self.update()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.current_shape is not None:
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
                self._draw_shape(p, s, 1.0 / max(0.2, sx))
            if self.current_shape is not None:
                self._draw_shape(p, self.current_shape, 1.0 / max(0.2, sx))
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
        self.output_path = ""
        self.resize(860, 640)

        lay = _setup_filee_dialog(
            self,
            "Filee Classic — Annotate " + os.path.basename(image_path),
            "Annotate — Coret & Tandai Gambar",
            "Tambahkan panah, kotak, lingkaran, coretan, atau teks secara cepat tanpa mengubah file asli.",
        )
        card_bar, cb_lay = _make_card_frame((12, 10, 12, 10), 8)
        bar = QtWidgets.QHBoxLayout()
        bar.setSpacing(6)
        self.tool_group = QtWidgets.QButtonGroup(self)
        tools = [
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
            if idx == 0:
                b.setChecked(True)
            b.clicked.connect(lambda _c=False, k=key: setattr(self.canvas, "tool", k))
            self.tool_group.addButton(b)
            bar.addWidget(b)

        bar.addSpacing(8)
        for cname, hexcol in [("Merah", "#EF4444"), ("Ungu", "#7F77DD"), ("Kuning", "#F59E0B"), ("Hijau", "#10B981")]:
            cb = QtWidgets.QPushButton("")
            cb.setFixedSize(26, 26)
            cb.setToolTip(cname)
            cb.setCursor(Qt.PointingHandCursor)
            cb.setStyleSheet(
                "background-color: {0}; border: 1.5px solid rgba(255,255,255,0.45); border-radius: 13px; padding: 0;".format(hexcol)
            )
            cb.clicked.connect(lambda _c=False, h=hexcol: setattr(self.canvas, "color", QtGui.QColor(h)))
            bar.addWidget(cb)

        btn_undo = QtWidgets.QPushButton("Undo")
        bar.addStretch()
        bar.addWidget(btn_undo)
        cb_lay.addLayout(bar)
        lay.addWidget(card_bar)

        card_cv, cv_lay = _make_card_frame((8, 8, 8, 8), 0)
        pm = QtGui.QPixmap(image_path)
        self.canvas = _AnnotateCanvas(pm)
        btn_undo.clicked.connect(self.canvas.undo)
        cv_lay.addWidget(self.canvas, 1)
        lay.addWidget(card_cv, 1)

        lay.addLayout(_make_footer_buttons(self, "Simpan Hasil", self._save_and_accept))

    def _save_and_accept(self):
        stem, ext = os.path.splitext(self.image_path)
        out_ext = ext if ext.lower() in (".png", ".jpg", ".jpeg") else ".png"
        out_p = get_unique_output_path(os.path.dirname(self.image_path), os.path.basename(stem) + "_annotated", out_ext, False)
        final_pm = self.canvas.render_final_pixmap()
        final_pm.save(out_p)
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
            self.lbl_timer.setText("Server otomatis dihentikan karena tidak aktif (timeout 15 menit).")
            self.lbl_info.setText("Tutup dialog atau pilih antarmuka untuk memulai ulang.")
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
                return bool(got_pin) and hmac.compare_digest(got_pin, req_pin)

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
                    try:
                        idx = int(sub.split("/dl/")[1])
                        fpath = shared[idx]
                    except Exception:
                        self.send_error(404)
                        return
                    fname = os.path.basename(fpath)
                    self.send_response(200)
                    self.send_header("Content-Type", "application/octet-stream")
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Content-Disposition", 'attachment; filename="{0}"'.format(fname.replace('"', "")))
                    self.send_header("Content-Length", str(os.path.getsize(fpath)))
                    self.end_headers()
                    with open(fpath, "rb") as fp:
                        while True:
                            chunk = fp.read(65536)
                            if not chunk:
                                break
                            self.wfile.write(chunk)
                    return

                pin_qs = ("?pin=" + urllib.parse.quote(req_pin)) if req_pin else ""
                rows = []
                for i, p in enumerate(shared):
                    nm = _html.escape(os.path.basename(p))
                    sz = os.path.getsize(p) / 1024.0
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
                ).format("".join(rows))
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
            self.chk_allow_print = QtWidgets.QCheckBox("Izinkan mencetak dokumen (Print)")
            self.chk_allow_print.setChecked(True)
            self.chk_allow_copy = QtWidgets.QCheckBox("Izinkan menyalin teks && gambar (Copy)")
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
        self.lbl_pg.setFont(QtGui.QFont("Segoe UI", 9.5, QtGui.QFont.Bold))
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

        target_indices = range(len(self.doc)) if self.chk_all.isChecked() else [self.cur_page]
        for pno in target_indices:
            pg = self.doc.load_page(pno)
            r = pg.rect
            new_rect = fitz.Rect(
                r.x0 + rx1 * r.width,
                r.y0 + ry1 * r.height,
                r.x0 + rx2 * r.width,
                r.y0 + ry2 * r.height,
            )
            if new_rect.width > 10 and new_rect.height > 10:
                pg.set_cropbox(new_rect)

        out_dir = resolve_out_dir(self.pdf_path, self.cfg)
        stem = os.path.splitext(os.path.basename(self.pdf_path))[0]
        out_p = get_unique_output_path(out_dir, stem + "_cropped", ".pdf", bool(self.cfg.get("overwrite_existing", False)))
        self.doc.save(out_p, deflate=True)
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
            "Tambahkan pola nama dasar dan langkah penggantian otomatis untuk setiap file hasil Watch Folder."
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
        lbl_rec.setFont(QtGui.QFont("Segoe UI", 9.5, QtGui.QFont.Bold))
        left_col.addWidget(lbl_rec)

        rec_scroll = QtWidgets.QScrollArea()
        rec_scroll.setWidgetResizable(True)
        rec_scroll.setFixedWidth(300)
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
            btn_add_r.setFixedSize(28, 28)
            btn_add_r.setToolTip("Tambahkan resep ini")
            btn_add_r.clicked.connect(lambda _c=False, st=rec["step"]: self._add_step(dict(st)))
            rl.addWidget(btn_add_r, 0, Qt.AlignVCenter)
            rec_lay.addWidget(card)
        rec_lay.addStretch()
        rec_scroll.setWidget(rec_box)
        left_col.addWidget(rec_scroll, 1)
        cols.addLayout(left_col)

        # Right column: Base Name + Steps + Live Preview
        right_scroll = QtWidgets.QScrollArea()
        right_scroll.setWidgetResizable(True)
        right_box = QtWidgets.QWidget()
        rlay = QtWidgets.QVBoxLayout(right_box)
        rlay.setContentsMargins(2, 2, 6, 6)
        rlay.setSpacing(14)

        # 1. Name Pattern + Tokens
        lbl_pat = QtWidgets.QLabel("Pola Nama Dasar (Opsional, kosong = nama file asli)")
        lbl_pat.setFont(QtGui.QFont("Segoe UI", 9.5, QtGui.QFont.Bold))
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
        lbl_st.setFont(QtGui.QFont("Segoe UI", 9.5, QtGui.QFont.Bold))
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
        lbl_pv.setFont(QtGui.QFont("Segoe UI", 9.5, QtGui.QFont.Bold))
        pl.addWidget(lbl_pv)

        self.lbl_previews = QtWidgets.QLabel("")
        self.lbl_previews.setWordWrap(True)
        pl.addWidget(self.lbl_previews)

        try_row = QtWidgets.QHBoxLayout()
        self.ed_try = QtWidgets.QLineEdit("Contoh File Saya (1).pdf")
        self.ed_try.textChanged.connect(self._update_preview)
        self.lbl_try_out = QtWidgets.QLabel("")
        self.lbl_try_out.setFont(QtGui.QFont("Segoe UI", 9.5, QtGui.QFont.Bold))
        self.lbl_try_out.setWordWrap(True)
        try_row.addWidget(self.ed_try, 1)
        try_row.addWidget(QtWidgets.QLabel("  ->  "))
        try_row.addWidget(self.lbl_try_out, 1)
        pl.addLayout(try_row)
        rlay.addWidget(prev_card)
        rlay.addStretch()

        right_scroll.setWidget(right_box)
        cols.addWidget(right_scroll, 1)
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
            empty = QtWidgets.QLabel("Belum ada langkah aturan. Pilih dari Resep di kiri atau klik '+ Tambah Langkah'.")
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

            btn_up = QtWidgets.QPushButton("^")
            btn_up.setFixedWidth(28)
            btn_up.setToolTip("Naikkan urutan")
            btn_up.clicked.connect(lambda _c=False, i=idx: self._move_step_up(i))
            btn_del = QtWidgets.QPushButton("X")
            btn_del.setFixedWidth(28)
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
