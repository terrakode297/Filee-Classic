# -*- coding: utf-8 -*-
"""Offscreen resize and clipping checks for Filee file-management dialogs."""

import os
import sys
import tempfile

if os.name == "nt":
    os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"))

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from PyQt5 import QtCore, QtWidgets
from PIL import Image
import fitz

from filee_core import main_window, tools_ui, win7_compat


QT_WARNINGS = []


def _qt_message_handler(kind, context, message):
    if kind == QtCore.QtWarningMsg:
        QT_WARNINGS.append(str(message))


def _dialogs(temp_dir, cfg):
    image_path = os.path.join(temp_dir, "gambar_uji.png")
    Image.new("RGB", (640, 420), (40, 100, 180)).save(image_path)
    pdf_path = os.path.join(temp_dir, "dokumen_uji.pdf")
    doc = fitz.open()
    for index in range(12):
        page = doc.new_page()
        page.insert_text((40, 40), "Halaman uji {0}".format(index + 1))
    doc.save(pdf_path)
    doc.close()

    files = []
    for index in range(24):
        name = "Nama file panjang {0:02d} ".format(index) + ("x" * 34) + ".txt"
        path = os.path.join(temp_dir, name)
        with open(path, "wb") as stream:
            stream.write(b"geometry fixture")
        files.append(path)

    reports = [
        {
            "src": path,
            "out": path,
            "orig_bytes": 900000,
            "target_bytes": 200000,
            "actual_bytes": 350000,
            "target_met": False,
            "rasterized": False,
        }
        for path in files
    ]
    return [
        ("BatchRename", lambda: tools_ui.BatchRenameDialog(files)),
        ("BatchPreview", lambda: tools_ui.BatchPreviewDialog(files, "file_sha256", cfg)),
        ("MultiFileNaming", lambda: tools_ui.MultiFileNamingDialog(
            files, "Atur nama hasil", "Pratinjau nama file dengan path dan teks panjang untuk uji resize.",
            lambda _path: ".sha256", cfg)),
        ("SingleOutput", lambda: tools_ui.SingleOutputDialog(
            files[:3], "Simpan hasil", "Pilih folder dan nama keluaran", ".zip", cfg)),
        ("Archive", lambda: tools_ui.ArchiveDialog(files[:3], fmt="zip", cfg=cfg)),
        ("ArchivePassword", lambda: tools_ui.ArchivePasswordDialog(files[0])),
        ("CompressionReport", lambda: tools_ui.CompressionReportDialog(reports)),
        ("ImageEdit", lambda: tools_ui.ImageEditDialog(image_path, cfg)),
        ("PdfPageEditor", lambda: tools_ui.PdfPageEditorDialog(pdf_path, cfg)),
        ("PdfSplit", lambda: tools_ui.PdfSplitDialog(pdf_path)),
        ("RenameTool", lambda: tools_ui.RenameToolDialog(
            sample_files=[os.path.basename(path) for path in files])),
    ]


def _visible_widgets(dialog):
    return [widget for widget in dialog.findChildren(QtWidgets.QWidget) if widget.isVisible()]


def _check_dialog(name, dialog, app):
    issues = []
    if dialog.minimumWidth() >= dialog.maximumWidth() or dialog.minimumHeight() >= dialog.maximumHeight():
        issues.append("fixed-size dialog")
    if not dialog.isSizeGripEnabled():
        issues.append("resize grip disabled")
    if not (dialog.windowFlags() & QtCore.Qt.WindowMaximizeButtonHint):
        issues.append("maximize button hint missing")

    default_size = (dialog.width(), dialog.height())
    min_request = (max(360, dialog.minimumWidth()), max(300, dialog.minimumHeight()))
    measured = []
    scale_factor = float(os.environ.get("QT_SCALE_FACTOR", "1"))
    screen_targets = tuple(
        ("screen-{0}x{1}".format(width, height),
         (max(360, int(width / scale_factor)), max(300, int(height / scale_factor))))
        for width, height in ((1280, 720), (1366, 768))
    )
    cases = (("default", default_size), ("minimum", min_request)) + screen_targets + (("wide", (1400, 860)),)
    for label, target in cases:
        dialog.resize(*target)
        app.processEvents()
        measured.append((label, dialog.width(), dialog.height()))
        for widget in _visible_widgets(dialog):
            geometry = widget.geometry()
            if geometry.width() + 2 < widget.minimumWidth() or geometry.height() + 2 < widget.minimumHeight():
                issues.append("{0}: child below minimum size {1}".format(widget.metaObject().className(), widget.objectName()))
                continue
            if isinstance(widget, QtWidgets.QPushButton) and widget.text().strip():
                hint = widget.sizeHint()
                if geometry.width() + 10 < hint.width() or geometry.height() + 4 < hint.height():
                    issues.append("button clipped: {0} ({1}x{2} < hint {3}x{4})".format(
                        widget.text(), geometry.width(), geometry.height(), hint.width(), hint.height()))
            if isinstance(widget, QtWidgets.QCheckBox) and widget.text().strip():
                hint = widget.sizeHint()
                if geometry.width() + 10 < hint.width():
                    issues.append("checkbox clipped: {0} ({1} < hint {2})".format(
                        widget.text(), geometry.width(), hint.width()))
            if isinstance(widget, QtWidgets.QLabel) and widget.text().strip() and not widget.wordWrap():
                content_width = max(0, geometry.width() - widget.contentsMargins().left() - widget.contentsMargins().right())
                text_width = widget.fontMetrics().horizontalAdvance(widget.text().replace("\n", " "))
                if text_width > content_width + 10:
                    issues.append("label clipped: {0} ({1} < text {2})".format(
                        widget.text()[:42], content_width, text_width))

        # Test visible direct siblings. Scroll area internals intentionally overlap
        # their viewport and are not application layout siblings.
        widgets = _visible_widgets(dialog)
        for index, first in enumerate(widgets):
            parent = first.parentWidget()
            if parent is None or isinstance(parent, QtWidgets.QAbstractScrollArea):
                continue
            for second in widgets[index + 1:]:
                if second.parentWidget() is not parent:
                    continue
                intersection = first.geometry().intersected(second.geometry())
                if intersection.width() > 8 and intersection.height() > 8:
                    first_text = getattr(first, "text", lambda: "")()
                    second_text = getattr(second, "text", lambda: "")()
                    issues.append("overlap: {0} '{1}' {2} / {3} '{4}' {5}".format(
                        first.metaObject().className(), first_text[:24], first.geometry().getRect(),
                        second.metaObject().className(), second_text[:24], second.geometry().getRect()))

    dialog.resize(*default_size)
    app.processEvents()
    return measured, sorted(set(issues))


def main():
    QtCore.qInstallMessageHandler(_qt_message_handler)
    QtWidgets.QApplication.setAttribute(QtCore.Qt.AA_EnableHighDpiScaling, True)
    QtWidgets.QApplication.setAttribute(QtCore.Qt.AA_UseHighDpiPixmaps, True)
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv)
    cfg = dict(win7_compat.DEFAULT_CONFIG)
    palette = win7_compat.load_theme_palette(cfg["theme_file"], cfg["theme_mode"])
    app.setStyleSheet(main_window.build_app_stylesheet(
        palette, scale_pct=int(cfg.get("ui_scale_pct", 100))))
    failures = []
    with tempfile.TemporaryDirectory(prefix="filee_ui_geometry_") as temp_dir:
        for name, factory in _dialogs(temp_dir, cfg):
            dialog = factory()
            dialog.show()
            app.processEvents()
            sizes, issues = _check_dialog(name, dialog, app)
            print("{0}: {1}; issues={2}".format(name, sizes, len(issues)))
            for issue in issues:
                print("  FAIL: " + issue)
                failures.append("{0}: {1}".format(name, issue))
            dialog.close()
            app.processEvents()

    print("QT_SCREEN_DPI={0}".format(app.primaryScreen().logicalDotsPerInch()))
    print("QT_WARNING_COUNT={0}".format(len(QT_WARNINGS)))
    for warning in QT_WARNINGS:
        print("QT_WARNING: " + warning)
    known_offscreen_messages = (
        "This plugin does not support propagateSizeHints()",
        "Warning: QT_DEVICE_PIXEL_RATIO is deprecated. Instead use:",
    )
    known_offscreen = [warning for warning in QT_WARNINGS
                       if any(warning.startswith(message) for message in known_offscreen_messages)]
    unexpected_warnings = [warning for warning in QT_WARNINGS if warning not in known_offscreen]
    print("QT_OFFSCREEN_KNOWN_WARNING_COUNT={0}".format(len(known_offscreen)))
    for warning in unexpected_warnings:
        print("QT_UNEXPECTED_WARNING: " + warning)
    if failures or unexpected_warnings:
        print("UI_GEOMETRY_FAILED={0}".format(len(failures)))
        return 1
    print("UI_GEOMETRY_PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
