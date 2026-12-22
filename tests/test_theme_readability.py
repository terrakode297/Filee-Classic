# -*- coding: utf-8 -*-
"""Theme contrast and active-theme regression checks."""
import os
import sys
import unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PyQt5 import QtCore, QtGui, QtTest, QtWidgets
from filee_core import win7_compat as wc
from filee_core import main_window as mw
from filee_core import tools_ui as ui
from filee_core.i18n import STRINGS, ui_text, translate_qt_tree
from filee_core.profiles import ALL_PRESET_ACTIONS, classify_files_chapters, preset_actions_for_language
from filee_core.rename_rules import RENAME_RECIPES, RENAME_STEP_KINDS
from filee_core.donut_menu import DonutMenuWidget
from filee_core.output_naming import MultiFileOutputNamingWidget

app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
THEMES = ('filee_soft.json', 'catppuccin.json', 'nord.json', 'dracula.json', 'monokai.json')

class ThemeTests(unittest.TestCase):
    def test_english_localization_covers_tool_widgets_and_donut(self):
        self.assertEqual(set(STRINGS['id']), set(STRINGS['en']))
        self.assertEqual(ui_text('Target Maksimal:', 'en'), 'Maximum size:')
        self.assertEqual(ui_text('Target Maksimal:', 'id'), 'Target Maksimal:')
        self.assertEqual(ui_text('Berhasil memproses 3 item (Kualitas Penuh)!', 'en'),
                         'Processed 3 item(s) at full quality.')
        self.assertEqual(ui_text('Selesai 2 item, gagal 1:\nphoto.jpg: Gagal menyimpan gambar.', 'en'),
                         'Completed 2 item(s); 1 failed:\nphoto.jpg: Gagal menyimpan gambar.')
        dialog = QtWidgets.QDialog()
        dialog.setWindowTitle('Filee Classic — Kompres Target Ukuran')
        label = QtWidgets.QLabel('Kualitas Minimum:', dialog)
        button = QtWidgets.QPushButton('Simpan Proyek', dialog)
        combo = QtWidgets.QComboBox(dialog)
        combo.addItem('Prioritas Kualitas', 'quality')
        combo.addItem('Prioritas Ukuran', 'size')
        translate_qt_tree(dialog, 'en')
        self.assertEqual(dialog.windowTitle(), 'Filee Classic — Compress to Target Size')
        self.assertEqual(label.text(), 'Minimum quality:')
        self.assertEqual(button.text(), 'Save project')
        self.assertEqual(combo.itemText(0), 'Quality first')
        self.assertEqual(combo.itemData(0), 'quality')
        dialog.close()

        actions = dict((action_id, label) for action_id, label, _ in preset_actions_for_language('en'))
        self.assertEqual(actions['tool_crop'], 'Crop Image')
        category, chapters = classify_files_chapters(['sample.jpg'], assume_exists=True, language='en')
        self.assertEqual(category, 'Images')
        self.assertTrue(chapters)

    def test_ui_copy_stays_short_and_consistent(self):
        for language, strings in STRINGS.items():
            for key, value in strings.items():
                if key.endswith("_sub"):
                    self.assertLessEqual(len(value.split()), 12, (language, key, value))

        for action_id, label, category in ALL_PRESET_ACTIONS:
            self.assertLessEqual(len(label.split()), 3, (action_id, label))
            self.assertLessEqual(len(category.split()), 3, (action_id, category))

        for extension in ("jpg", "pdf", "docx", "xlsx", "pptx", "mp4", "zip", "txt"):
            category, chapters = classify_files_chapters(["sample." + extension], assume_exists=True)
            self.assertLessEqual(len(category.split()), 3, (extension, category))
            for chapter in chapters:
                self.assertLessEqual(len(chapter["label"].split()), 3, (extension, chapter))
                self.assertLessEqual(len(chapter.get("sub", "").split()), 12, (extension, chapter))
                for action in chapter.get("children", []):
                    self.assertLessEqual(len(action["label"].split()), 3, (extension, action))

        for _, label in RENAME_STEP_KINDS:
            self.assertLessEqual(len(label.split()), 3, label)
        for recipe in RENAME_RECIPES:
            self.assertLessEqual(len(recipe["title"].split()), 3, recipe["title"])

    def test_text_contrast_for_all_modes(self):
        for theme in THEMES:
            for mode in ('light', 'dark'):
                pal = wc.load_theme_palette(theme, mode)
                for bg in ('page', 'surface', 'surfaceAlt'):
                    for fg in ('text', 'textSecondary', 'success', 'warning', 'error'):
                        self.assertGreaterEqual(wc.contrast_ratio(pal[fg], pal[bg]), 4.5,
                                                (theme, mode, fg, bg))
                self.assertGreaterEqual(wc.contrast_ratio(pal['onAccent'], pal['accent']), 4.5)

    def test_table_header_colors_for_naming_and_reports(self):
        for theme in THEMES:
            for mode in ('light', 'dark'):
                pal = wc.load_theme_palette(theme, mode)
                app.setStyleSheet(mw.build_app_stylesheet(pal))
                naming = MultiFileOutputNamingWidget(['example.jpg'], lambda path: '.jpg', {})
                report = ui.CompressionReportDialog([{'out': 'example.jpg', 'orig_bytes': 5000,
                    'target_bytes': 1000, 'actual_bytes': 2000, 'target_met': False}])
                for widget in (naming, report):
                    widget.show()
                    app.processEvents()
                    header = widget.tbl.horizontalHeader()
                    foreground = header.palette().color(QtGui.QPalette.ButtonText).name()
                    background = header.palette().color(QtGui.QPalette.Button).name()
                    self.assertEqual(foreground, pal['text'].lower(), (theme, mode))
                    self.assertEqual(background, pal['surfaceAlt'].lower(), (theme, mode))
                    self.assertGreaterEqual(wc.contrast_ratio(foreground, background), 4.5)
                    widget.close()

    def test_all_alternating_table_rows_use_theme_surface(self):
        for theme in THEMES:
            for mode in ('light', 'dark'):
                pal = wc.load_theme_palette(theme, mode)
                stylesheet = mw.build_app_stylesheet(pal)
                self.assertIn('alternate-background-color: {0};'.format(pal['surfaceAlt']), stylesheet,
                              (theme, mode, 'alternating table rows'))
                self.assertGreaterEqual(wc.contrast_ratio(pal['text'], pal['surfaceAlt']), 4.5,
                                        (theme, mode, 'table row contrast'))

    def test_donut_can_open_category_and_action_by_keyboard(self):
        widget = DonutMenuWidget(wc.load_theme_palette('filee_soft.json', 'dark'))
        widget.chapters = [
            {'id': 'sample', 'label': 'Sample', 'is_chapter': True,
             'children': [{'id': 'img_jpg', 'label': 'JPG'}]}
        ]
        widget.files = ['image.png']
        actions = []
        widget.action_selected.connect(lambda files, action: actions.append((files, action)))
        QtTest.QTest.keyClick(widget, QtCore.Qt.Key_Right)
        QtTest.QTest.keyClick(widget, QtCore.Qt.Key_Return)
        self.assertTrue(widget.in_sub_bab)
        QtTest.QTest.keyClick(widget, QtCore.Qt.Key_Down)
        QtTest.QTest.keyClick(widget, QtCore.Qt.Key_Return)
        self.assertEqual(actions, [(['image.png'], 'img_jpg')])
        widget.close()

    def test_copy_report_path_uses_selected_row(self):
        paths = [os.path.abspath('first.jpg'), os.path.abspath('selected.jpg')]
        dialog = ui.CompressionReportDialog([{'out': path, 'target_met': True} for path in paths])
        dialog.tbl.selectRow(1)
        button = next(b for b in dialog.findChildren(QtWidgets.QPushButton) if b.text() == 'Salin Lokasi')
        button.click()
        self.assertEqual(app.clipboard().text(), paths[1])
        dialog.close()

    def test_dialog_follows_active_theme(self):
        for mode in ('light', 'dark'):
            pal = wc.load_theme_palette('nord.json', mode)
            app.setStyleSheet(mw.build_app_stylesheet(pal))
            self.assertEqual(ui._active_theme_palette()['page'], pal['page'])
            d = ui.CompressionReportDialog([{'out': 'image.jpg', 'orig_bytes': 5000, 'target_bytes': 1000,
                                             'actual_bytes': 2000, 'target_met': False}])
            color = d.tbl.item(0, 4).foreground().color().name().lower()
            self.assertEqual(color, pal['error'].lower())
            d.close()

if __name__ == '__main__':
    unittest.main()
