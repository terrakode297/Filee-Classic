# -*- coding: utf-8 -*-
"""Regression checks for image editing workflows."""
import os
import hashlib
import random
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import urlopen

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PyQt5 import QtCore, QtGui, QtWidgets, QtTest
from PIL import Image
import fitz
from filee_core import tools_ui as ui
from filee_core import win7_compat as wc
from filee_core import converters
from filee_core import file_ops
from filee_core import profiles

app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])


def read_bytes(path):
    with open(path, 'rb') as stream:
        return stream.read()

class ImageWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.temp.name, 'image.png')
        Image.new('RGBA', (200, 120), (100, 30, 20, 80)).save(self.path)
        self.cfg = dict(wc.DEFAULT_CONFIG)

    def tearDown(self):
        self.temp.cleanup()

    def test_text_reader_respects_bom_and_does_not_guess_utf16_for_legacy_files(self):
        text_file = os.path.join(self.temp.name, 'sample.txt')
        for text, encoding in (('café', 'cp1252'), ('Teks UTF-16', 'utf-16'),
                               ('Teks UTF-32', 'utf-32'), ('Café UTF-8', 'utf-8-sig')):
            with open(text_file, 'wb') as stream:
                stream.write(text.encode(encoding))
            self.assertEqual(converters.read_text_smart(text_file), text)

    def test_filee_connect_unicode_filename_and_missing_source(self):
        source = os.path.join(self.temp.name, 'Jadwal 日本語.txt')
        with open(source, 'wb') as stream:
            stream.write(b'valid shared file')
        with patch.object(ui.FileeConnectDialog, '_get_lan_ip', return_value='127.0.0.1'):
            dialog = ui.FileeConnectDialog([source])
        try:
            base = 'http://127.0.0.1:{0}/s/{1}/'.format(
                dialog.server.server_port, dialog._session_token)
            with urlopen(base + 'dl/0', timeout=3) as response:
                self.assertEqual(response.read(), b'valid shared file')
                from urllib.parse import unquote
                encoded = response.headers["Content-Disposition"].split("filename*=UTF-8''", 1)[1]
                self.assertEqual(unquote(encoded), os.path.basename(source))
            os.unlink(source)
            with self.assertRaises(HTTPError) as error:
                urlopen(base + 'dl/0', timeout=3)
            self.assertEqual(error.exception.code, 404)
            error.exception.close()
            with urlopen(base, timeout=3) as response:
                self.assertIn(b'Tidak ada file', response.read())
        finally:
            dialog.close()

    def test_batch_dispatch_waits_for_preview_confirmation(self):
        from filee_win7 import FileeApplicationController
        controller = FileeApplicationController.__new__(FileeApplicationController)
        controller.cfg = self.cfg
        controller.dashboard = None
        controller._start_conversion = start = unittest.mock.Mock()
        files = [self.path, os.path.join(self.temp.name, "other.png")]
        with patch.object(ui, "BatchPreviewDialog") as preview:
            preview.return_value.exec_.return_value = QtWidgets.QDialog.Rejected
            controller._review_and_start_batch(files, "img_jpg", {})
            start.assert_not_called()
            preview.return_value.exec_.return_value = QtWidgets.QDialog.Accepted
            preview.return_value.rows = [{"status": "ready"}]
            controller._review_and_start_batch(files, "img_jpg", {})
            start.assert_called_once_with(files, "img_jpg", {"batch_review": [{"status": "ready"}]})

    def test_extract_batch_never_merges_into_existing_folder(self):
        import zipfile
        from pathlib import Path
        root = Path(self.temp.name)
        archive = root / "arsip.zip"
        with zipfile.ZipFile(archive, "w") as stream:
            stream.writestr("report.txt", "new content")
        prior = root / "arsip"
        prior.mkdir()
        (prior / "report.txt").write_text("old content", encoding="utf-8")
        cfg = dict(self.cfg, overwrite_existing=True)
        plan = converters.batch_preview([str(archive)], "zip_extract", cfg)
        self.assertEqual(plan[0]["status"], "renamed")
        self.assertEqual(Path(plan[0]["destination"]).name, "arsip_1")
        worker = converters.ConversionWorker([str(archive)], "zip_extract", cfg,
                                             extra_params={"batch_review": plan})
        worker.run()
        self.assertEqual((prior / "report.txt").read_text(encoding="utf-8"), "old content")
        self.assertEqual((root / "arsip_1" / "report.txt").read_text(encoding="utf-8"), "new content")

    def test_batch_preview_matches_real_files_for_collisions(self):
        from pathlib import Path
        root = Path(self.temp.name)
        output = root / 'output'
        output.mkdir()
        sources = []
        for folder in ('first', 'second'):
            dest = root / folder / 'foto.png'
            dest.parent.mkdir()
            Image.new('RGB', (20, 20), 'green').save(dest)
            sources.append(str(dest))
        existing = output / 'foto.jpg'
        existing.write_bytes(b'existing')
        extra = {'output_dir': str(output)}
        cfg = dict(self.cfg, overwrite_existing=False)
        dialog = ui.BatchPreviewDialog(sources, 'img_jpg', cfg, extra)
        self.assertEqual([row['status'] for row in dialog.rows], ['renamed', 'renamed'])
        self.assertEqual([os.path.basename(row['destination']) for row in dialog.rows], ['foto_1.jpg', 'foto_2.jpg'])
        self.assertTrue(dialog.run_button.isEnabled())
        self.assertEqual(len(list(output.iterdir())), 1)
        extra['batch_review'] = dialog.rows
        worker = converters.ConversionWorker(sources, 'img_jpg', cfg, extra_params=extra)
        results = []
        worker.finished_batch.connect(lambda ok, msg, out, files: results.append((ok, msg, files)))
        worker.run()
        self.assertTrue(results[0][0], results)
        self.assertEqual(results[0][2], [row['destination'] for row in dialog.rows])
        self.assertEqual(existing.read_bytes(), b'existing')

    def test_batch_preview_requires_overwrite_approval_and_rejects_stale_plan(self):
        from pathlib import Path
        root = Path(self.temp.name)
        second = root / 'second.png'
        Image.new('RGB', (15, 15), 'red').save(second)
        existing = root / 'image.jpg'
        existing.write_bytes(b'prior data')
        cfg = dict(self.cfg, overwrite_existing=True)
        files = [self.path, str(second)]
        dialog = ui.BatchPreviewDialog(files, 'img_jpg', cfg)
        self.assertFalse(dialog.run_button.isEnabled())
        dialog.confirm_replace.setChecked(True)
        self.assertTrue(dialog.run_button.isEnabled())
        old_plan = dialog.rows
        existing.write_bytes(b'replaced by another app')
        worker = converters.ConversionWorker(files, 'img_jpg', cfg, extra_params={'batch_review': old_plan})
        result = []
        worker.finished_batch.connect(lambda ok, msg, out, paths: result.append((ok, msg, paths)))
        worker.run()
        self.assertFalse(result[0][0])
        self.assertIn('Pratinjau batch berubah', result[0][1])
        self.assertEqual(existing.read_bytes(), b'replaced by another app')
        self.assertFalse((root / 'second.jpg').exists())
        self.assertEqual(result[0][2], [])

    def test_batch_preview_shows_grouped_result_and_pdf_page_names(self):
        from pathlib import Path
        root = Path(self.temp.name)
        paths = []
        for filename in ('satu.pdf', 'dua.pdf'):
            path = str(root / filename)
            with fitz.open() as doc:
                doc.new_page()
                doc.new_page()
                doc.save(path)
            paths.append(path)
        rows = converters.batch_preview(paths, 'pdf_to_png', self.cfg)
        self.assertEqual([os.path.basename(row['destination']) for row in rows],
                         ['satu_page_001.png', 'satu_page_002.png', 'dua_page_001.png', 'dua_page_002.png'])
        combined = converters.batch_preview(paths, 'pdf_merge', self.cfg, {'output_stem': 'gabungan'})
        self.assertEqual(len(combined), 1)
        self.assertEqual(combined[0]['source'], tuple(paths))
        self.assertEqual(os.path.basename(combined[0]['destination']), 'gabungan.pdf')

    def test_compress_presets(self):
        d = ui.CustomCompressDialog([self.path], cfg=self.cfg)
        d.cb_unit.setCurrentIndex(1)
        d.sp_target.setValue(1)
        self.assertEqual(d.get_params()['target_bytes'], 1024 * 1024)
        d.sp_target.setValue(2)
        self.assertEqual(d.get_params()['target_bytes'], 2 * 1024 * 1024)
        d.close()

    def test_compression_profiles_set_quality_strategy(self):
        d = ui.CustomCompressDialog([self.path], cfg=self.cfg)
        d.cb_profile.setCurrentIndex(1)
        d.cb_profile.setCurrentIndex(0)
        self.assertTrue(d.rb_quality.isChecked())
        self.assertEqual(d.sp_min_q.value(), 88)
        d.cb_profile.setCurrentIndex(2)
        self.assertTrue(d.rb_size.isChecked())
        self.assertEqual(d.sp_min_q.value(), 55)
        d.close()

    def test_custom_crop_exact_pixels(self):
        d = ui.CropToolDialog(self.path, self.cfg)
        d.sp_crop_w.setValue(73)
        d.sp_crop_h.setValue(49)
        d._apply_custom_size()
        box = d.canvas.get_image_crop_box()
        self.assertEqual((box[2] - box[0], box[3] - box[1]), (73, 49))
        d._save()
        with Image.open(d.output_path) as result:
            self.assertEqual(result.size, (73, 49))
        d.close()

    def test_crop_3_by_4_cm_exports_exact_pixels_and_density(self):
        Image.new('RGB', (600, 650), 'red').save(self.path)
        dialog = ui.CropToolDialog(self.path, self.cfg)
        dialog.cb_units.setCurrentIndex(1)
        dialog._apply_custom_size()
        canvas = dialog.canvas
        canvas.resize(600, 400)
        before = canvas.get_image_crop_box()
        position = canvas._view_points([QtCore.QPointF((before[0] + before[2]) / 2,
                                                        (before[1] + before[3]) / 2)])[0].toPoint()
        QtTest.QTest.mousePress(canvas, QtCore.Qt.LeftButton, pos=position)
        QtTest.QTest.mouseRelease(canvas, QtCore.Qt.LeftButton,
                                  pos=position + QtCore.QPoint(20, 10))
        self.assertNotEqual(canvas.get_image_crop_box(), before)
        dialog._save()
        with Image.open(dialog.output_path) as result:
            self.assertEqual(result.size, (354, 472))
            self.assertAlmostEqual(result.info['dpi'][0], 300, delta=0.1)

    def test_perspective_corner_is_draggable_and_exports_ordered_corners(self):
        image = Image.new('RGB', (200, 120))
        image.paste('red', (0, 0, 100, 60))
        image.paste('green', (100, 0, 200, 60))
        image.paste('blue', (0, 60, 100, 120))
        image.paste('yellow', (100, 60, 200, 120))
        image.save(self.path)
        dialog = ui.CropToolDialog(self.path, self.cfg)
        dialog.cb_mode.setCurrentIndex(1)
        canvas = dialog.canvas
        canvas.resize(500, 350)
        before = list(canvas.quad)
        corner = canvas._view_points(before)[0].toPoint()
        QtTest.QTest.mousePress(canvas, QtCore.Qt.LeftButton, pos=corner)
        QtTest.QTest.mouseRelease(canvas, QtCore.Qt.LeftButton, pos=corner + QtCore.QPoint(28, 20))
        self.assertNotEqual(canvas.quad[0], before[0])
        self.assertEqual(canvas.quad[1:], before[1:])
        dialog.sp_crop_w.setValue(100)
        dialog.sp_crop_h.setValue(80)
        dialog._apply_custom_size()
        dialog._save()
        with Image.open(dialog.output_path) as result:
            self.assertEqual(result.size, (100, 80))
            self.assertEqual([result.getpixel(pos) for pos in ((4, 4), (95, 4), (4, 75), (95, 75))],
                             [(255, 0, 0), (0, 128, 0), (0, 0, 255), (255, 255, 0)])

    def test_drawn_crop_keeps_coordinates_after_resize(self):
        canvas = ui._CropCanvas(QtGui.QPixmap(self.path))
        canvas.resize(440, 340)
        display = canvas._display_rect()
        start = display.topLeft() + QtCore.QPoint(20, 20)
        end = display.center()
        QtTest.QTest.mousePress(canvas, QtCore.Qt.LeftButton, pos=start)
        QtTest.QTest.mouseRelease(canvas, QtCore.Qt.LeftButton, pos=end)
        box = canvas.get_image_crop_box()
        self.assertIsNotNone(box)
        canvas.resize(700, 500)
        self.assertEqual(canvas.get_image_crop_box(), box)

    def test_image_edit_preserves_bmp_encoding(self):
        source = os.path.join(self.temp.name, 'image.bmp')
        Image.new('RGB', (40, 30), 'red').save(source)
        dialog = ui.ImageEditDialog(source, self.cfg)
        dialog._save()
        with Image.open(dialog.output_path) as result:
            self.assertEqual(result.format, 'BMP')

    def test_image_save_error_does_not_report_success_or_leave_partial_file(self):
        dialog = ui.ImageEditDialog(self.path, self.cfg)
        with patch.object(ui, '_save_pil_preserve_quality', side_effect=OSError('disk full')):
            with patch.object(QtWidgets.QMessageBox, 'warning') as warning:
                dialog._save()
                warning.assert_called_once()
        self.assertIsNone(dialog.output_path)
        self.assertEqual(os.listdir(self.temp.name), ['image.png'])
        dialog.close()

    def test_custom_crop_millimetres_convert_using_selected_dpi(self):
        Image.new('RGB', (600, 650), 'red').save(self.path)
        dialog = ui.CropToolDialog(self.path, self.cfg)
        dialog.cb_units.setCurrentIndex(2)
        dialog.sp_cm_w.setValue(30)
        dialog.sp_cm_h.setValue(40)
        dialog.sp_dpi.setValue(300)
        dialog._apply_custom_size()
        box = dialog.canvas.get_image_crop_box()
        self.assertEqual((box[2] - box[0], box[3] - box[1]), (354, 472))
        dialog._save()
        with Image.open(dialog.output_path) as result:
            self.assertEqual(result.size, (354, 472))
            self.assertAlmostEqual(result.info['dpi'][0], 300, delta=0.1)
        dialog.close()

    def test_pdf_crop_uses_display_coordinates_on_rotated_page(self):
        source = os.path.join(self.temp.name, 'rotated.pdf')
        with fitz.open() as doc:
            page = doc.new_page(width=300, height=200)
            page.set_cropbox(fitz.Rect(20, 30, 280, 180))
            page.set_rotation(90)
            doc.save(source)
        dialog = ui.PdfCropDialog(source, self.cfg)
        pixmap = dialog.canvas.orig_pixmap
        dialog.canvas.custom_box = (0, 0, pixmap.width() // 2, pixmap.height() // 2)
        dialog._save()
        with fitz.open(dialog.output_path) as result:
            page = result[0]
            self.assertAlmostEqual(page.rect.width, 75, delta=1)
            self.assertAlmostEqual(page.rect.height, 130, delta=1)
            self.assertAlmostEqual(page.cropbox.x0, 20, delta=1)
            self.assertAlmostEqual(page.cropbox.y1, 180, delta=1)

    def test_pdf_split_groups_and_chunks_preserve_page_order(self):
        source = os.path.join(self.temp.name, 'split.pdf')
        with fitz.open() as doc:
            for i in range(7):
                page = doc.new_page()
                page.insert_text((40, 40), 'PAGE_{0}'.format(i + 1))
            doc.save(source)
        for mode, extra, expected in (
            ('groups', {'page_groups': '1-2;4-5;7'}, [2, 2, 1]),
            ('chunks', {'page_range': '1-7', 'chunk_size': 3}, [3, 3, 1]),
        ):
            out_dir = os.path.join(self.temp.name, mode)
            worker = converters.ConversionWorker([source], 'pdf_split', self.cfg,
                extra_params=dict(extra, split_mode=mode, output_dir=out_dir))
            result = []
            worker.finished_batch.connect(lambda ok, msg, folder, files: result.append((ok, files)))
            worker.run()
            self.assertTrue(result and result[0][0])
            created = result[0][1]
            self.assertEqual(len(created), len(expected))
            for path, count in zip(created, expected):
                with fitz.open(path) as part:
                    self.assertEqual(len(part), count)

    def test_pdf_extract_images_deduplicates_reused_xref_and_preserves_embedded_bytes(self):
        image = Image.new('RGB', (12, 8), (20, 90, 170))
        image_bytes = tempfile.SpooledTemporaryFile()
        image.save(image_bytes, 'PNG')
        image_bytes.seek(0)
        embedded_bytes = image_bytes.read()
        pdf_path = os.path.join(self.temp.name, 'images.pdf')
        with fitz.open() as doc:
            for _ in range(2):
                page = doc.new_page(width=200, height=200)
                page.insert_image(fitz.Rect(10, 10, 70, 50), stream=embedded_bytes)
            doc.save(pdf_path)
        image_bytes.close()

        worker = converters.ConversionWorker([pdf_path], 'pdf_extract_images', self.cfg)
        results = []
        worker.finished_batch.connect(lambda ok, msg, out, files: results.append((ok, msg, files)))
        worker.run()
        self.assertEqual(len(results), 1)
        self.assertTrue(results[0][0], results[0][1])
        self.assertEqual(len(results[0][2]), 1, 'same image resource should be extracted once')
        with Image.open(results[0][2][0]) as extracted:
            self.assertEqual(extracted.size, (12, 8))
            self.assertEqual(extracted.convert('RGB').getpixel((0, 0)), (20, 90, 170))

    def test_batch_rename_is_exposed_for_file_categories_and_applies_preview(self):
        paths = []
        for name, content in (('one.txt', b'one'), ('two.txt', b'two')):
            path = os.path.join(self.temp.name, name)
            with open(path, 'wb') as stream:
                stream.write(content)
            paths.append(path)

        _category, chapters = profiles.classify_files_chapters([paths[0]])
        self.assertTrue(any(child['id'] == 'batch_rename' for chapter in chapters for child in chapter['children']))
        dialog = ui.BatchRenameDialog(paths)
        dialog.ed_prefix.setText('renamed_')
        dialog.chk_num.setChecked(True)
        self.assertEqual(dialog.tbl.columnCount(), 3)
        self.assertTrue(dialog.btn_apply.isEnabled())
        dialog._apply()
        worker = dialog._rename_worker
        self.assertIsNotNone(worker)
        self.assertTrue(worker.wait(5000))
        app.processEvents()
        self.assertEqual(dialog.renamed_count, 2)
        self.assertEqual([os.path.basename(path) for path in dialog.renamed_paths],
                         ['renamed_one_001.txt', 'renamed_two_002.txt'])
        self.assertEqual([read_bytes(path) for path in dialog.renamed_paths], [b'one', b'two'])

    def test_batch_rename_blocks_existing_destination_without_touching_sources(self):
        source = os.path.join(self.temp.name, 'source.txt')
        destination = os.path.join(self.temp.name, 'taken_source.txt')
        with open(source, 'wb') as stream:
            stream.write(b'source')
        with open(destination, 'wb') as stream:
            stream.write(b'taken')
        plan = file_ops.plan_batch_rename([source], prefix='taken_')
        self.assertEqual(plan[0]['status'], 'blocked')
        with self.assertRaises(file_ops.BatchRenameError):
            file_ops.apply_batch_rename(plan)
        self.assertEqual(read_bytes(source), b'source')
        self.assertEqual(read_bytes(destination), b'taken')

    def test_batch_rename_rechecks_destination_after_preview(self):
        source = os.path.join(self.temp.name, 'source.txt')
        destination = os.path.join(self.temp.name, 'new_source.txt')
        with open(source, 'wb') as stream:
            stream.write(b'source')
        plan = file_ops.plan_batch_rename([source], prefix='new_')
        with open(destination, 'wb') as stream:
            stream.write(b'created after preview')
        with self.assertRaises(file_ops.BatchRenameError):
            file_ops.apply_batch_rename(plan)
        self.assertEqual(read_bytes(source), b'source')
        self.assertEqual(read_bytes(destination), b'created after preview')

    def test_batch_rename_permission_denied_preserves_source_and_reports_names(self):
        source = os.path.join(self.temp.name, 'locked.txt')
        with open(source, 'wb') as stream:
            stream.write(b'keep')
        plan = file_ops.plan_batch_rename([source], prefix='new_')
        with patch('filee_core.file_ops.os.rename', side_effect=PermissionError('simulated sharing violation')):
            with self.assertRaises(file_ops.BatchRenameError) as caught:
                file_ops.apply_batch_rename(plan)
        self.assertIn('locked.txt -> new_locked.txt', str(caught.exception))
        self.assertEqual(read_bytes(source), b'keep')
        self.assertFalse(any(name.startswith('.filee_rename_') for name in os.listdir(self.temp.name)))

    def test_batch_rename_blocks_windows_7_long_destination_path(self):
        source = os.path.join(self.temp.name, 'short.txt')
        with open(source, 'wb') as stream:
            stream.write(b'keep')
        plan = file_ops.plan_batch_rename([source], prefix='x' * 260)
        if os.name == 'nt':
            self.assertEqual(plan[0]['status'], 'blocked')
            self.assertIn('terlalu panjang', plan[0]['detail'].lower())
        else:
            self.skipTest('MAX_PATH behavior only applies to Windows')

    def test_batch_rename_handles_case_only_and_detects_ntfs_target_collision(self):
        source = os.path.join(self.temp.name, 'Foto.jpg')
        with open(source, 'wb') as stream:
            stream.write(b'photo')
        plan = file_ops.plan_batch_rename([source], find_text='Foto', replace_text='foto')
        self.assertEqual(plan[0]['status'], 'ready')
        moved = file_ops.apply_batch_rename(plan)
        self.assertEqual(os.path.basename(moved[0][1]), 'foto.jpg')
        self.assertIn('foto.jpg', os.listdir(self.temp.name))

        collision_sources = []
        for name in ('a-a.txt', 'aa-.txt'):
            path = os.path.join(self.temp.name, name)
            with open(path, 'wb') as stream:
                stream.write(name.encode('ascii'))
            collision_sources.append(path)
        collision = file_ops.plan_batch_rename(collision_sources, find_text='-', replace_text='')
        self.assertEqual([row['status'] for row in collision], ['blocked', 'blocked'])
        self.assertTrue(all('bentrok' in row['detail'].lower() for row in collision))

    def test_batch_rename_sanitizes_invalid_reserved_names_and_preserves_double_extension(self):
        source = os.path.join(self.temp.name, 'source.tar.gz')
        with open(source, 'wb') as stream:
            stream.write(b'archive')
        prefixed = file_ops.plan_batch_rename([source], prefix='new_')
        self.assertEqual(prefixed[0]['new_name'], 'new_source.tar.gz')
        reserved = file_ops.plan_batch_rename([source], find_text='source.tar', replace_text='CON')
        self.assertEqual(reserved[0]['status'], 'adjusted')
        self.assertEqual(reserved[0]['new_name'], 'CON_file.gz')
        self.assertIn('diperbaiki', reserved[0]['detail'].lower())
        invalid = file_ops.plan_batch_rename([source], prefix='bad/:*? ')
        self.assertEqual(invalid[0]['status'], 'adjusted')
        self.assertEqual(invalid[0]['new_name'], 'bad____ source.tar.gz')

    def test_batch_rename_cancel_rolls_back_staged_names(self):
        paths = []
        for name in ('first.txt', 'second.txt'):
            path = os.path.join(self.temp.name, name)
            with open(path, 'wb') as stream:
                stream.write(name.encode('ascii'))
            paths.append(path)
        calls = []

        def cancel_after_first_stage():
            calls.append(1)
            return len(calls) > 2

        plan = file_ops.plan_batch_rename(paths, prefix='new_')
        with self.assertRaises(file_ops.BatchRenameCancelled):
            file_ops.apply_batch_rename(plan, cancel_check=cancel_after_first_stage)
        self.assertEqual([read_bytes(path) for path in paths], [b'first.txt', b'second.txt'])
        self.assertFalse(any(name.startswith('.filee_rename_') for name in os.listdir(self.temp.name)))

    def test_batch_rename_reports_rollback_failure_with_old_and_new_names(self):
        source_a = os.path.join(self.temp.name, 'a.txt')
        source_b = os.path.join(self.temp.name, 'b.txt')
        with open(source_a, 'wb') as stream:
            stream.write(b'a')
        with open(source_b, 'wb') as stream:
            stream.write(b'b')
        plan = [
            dict(source=source_a, destination=source_b, old_name='a.txt', new_name='b.txt', status='ready'),
            dict(source=source_b, destination=source_a, old_name='b.txt', new_name='a.txt', status='ready'),
        ]
        real_rename = os.rename
        calls = []

        def fail_commit_and_first_rollback(source, destination):
            calls.append((source, destination))
            if len(calls) in (4, 5):
                raise OSError('simulated locked destination')
            return real_rename(source, destination)

        with patch('filee_core.file_ops.os.rename', side_effect=fail_commit_and_first_rollback):
            with self.assertRaises(file_ops.BatchRenameError) as caught:
                file_ops.apply_batch_rename(plan)
        self.assertIn('a.txt -> b.txt', str(caught.exception))
        self.assertIn('lokasi sementara', str(caught.exception).lower())

    def test_batch_rename_worker_cancel_keeps_dialog_responsive(self):
        source = os.path.join(self.temp.name, 'worker.txt')
        with open(source, 'wb') as stream:
            stream.write(b'content')
        dialog = ui.BatchRenameDialog([source])
        dialog.ed_prefix.setText('new_')

        def wait_for_cancel(rename_plan, cancel_check=None, progress_callback=None):
            for index in range(100):
                if cancel_check():
                    raise file_ops.BatchRenameCancelled('Dibatalkan oleh pengguna.')
                progress_callback(index, 'Menyiapkan pengujian')
                time.sleep(0.005)
            raise AssertionError('Cancel request was not delivered')

        with patch('filee_core.tools_ui.apply_batch_rename', side_effect=wait_for_cancel):
            dialog._apply()
            worker = dialog._rename_worker
            self.assertIsNotNone(worker)
            app.processEvents()
            self.assertFalse(dialog.btn_apply.isEnabled())
            dialog._cancel_or_close()
            self.assertTrue(worker.wait(5000))
            app.processEvents()
        self.assertEqual(dialog.renamed_count, 0)
        self.assertIn('Dibatalkan', dialog.lbl_status.text())
        self.assertTrue(os.path.exists(source))

    def test_batch_rename_rollback_restores_every_source_after_commit_failure(self):
        paths = []
        for name, content in (('first.txt', b'first'), ('second.txt', b'second')):
            path = os.path.join(self.temp.name, name)
            with open(path, 'wb') as stream:
                stream.write(content)
            paths.append(path)
        plan = file_ops.plan_batch_rename(paths, prefix='new_')
        real_rename = os.rename
        calls = []

        def fail_fourth_rename(source, destination):
            calls.append((source, destination))
            if len(calls) == 4:
                raise OSError('simulated commit failure')
            return real_rename(source, destination)

        with patch('filee_core.file_ops.os.rename', side_effect=fail_fourth_rename):
            with self.assertRaises(file_ops.BatchRenameError):
                file_ops.apply_batch_rename(plan)
        self.assertEqual([read_bytes(path) for path in paths], [b'first', b'second'])
        self.assertFalse(any(name.startswith('.filee_rename_') for name in os.listdir(self.temp.name)))

    def test_sha256_tool_creates_standard_checksum_and_is_listed_for_files(self):
        source = os.path.join(self.temp.name, 'integrity-😀.bin')
        payload = b'Filee checksum validation\x00\xff'
        with open(source, 'wb') as stream:
            stream.write(payload)
        worker = converters.ConversionWorker([source], 'file_sha256', self.cfg)
        results = []
        worker.finished_batch.connect(lambda ok, msg, out, files: results.append((ok, msg, files)))
        worker.run()
        self.assertEqual(len(results), 1)
        self.assertTrue(results[0][0], results[0][1])
        expected = hashlib.sha256(payload).hexdigest()
        sidecar = read_bytes(results[0][2][0]).decode('utf-8')
        self.assertEqual(os.path.basename(results[0][2][0]), 'integrity-😀.bin.sha256')
        self.assertEqual(sidecar, '{0} *integrity-😀.bin\n'.format(expected))
        _category, chapters = profiles.classify_files_chapters([source])
        actions = [child['id'] for chapter in chapters for child in chapter['children']]
        self.assertIn('file_sha256', actions)

    def test_sha256_batch_preview_detects_sidecar_conflict(self):
        source = os.path.join(self.temp.name, 'integrity.bin')
        sidecar = os.path.join(self.temp.name, 'integrity.bin.sha256')
        with open(source, 'wb') as stream:
            stream.write(b'payload')
        with open(sidecar, 'wb') as stream:
            stream.write(b'keep existing')
        plan = converters.batch_preview([source], 'file_sha256', self.cfg)
        self.assertEqual(plan[0]['status'], 'renamed')
        self.assertNotEqual(plan[0]['destination'], sidecar)

    def test_sha256_zero_byte_file_matches_standard_digest(self):
        source = os.path.join(self.temp.name, 'empty.dat')
        open(source, 'wb').close()
        worker = converters.ConversionWorker([source], 'file_sha256', self.cfg)
        results = []
        worker.finished_batch.connect(lambda ok, msg, out, files: results.append((ok, msg, files)))
        worker.run()
        self.assertTrue(results[0][0], results[0][1])
        self.assertEqual(read_bytes(results[0][2][0]).decode('utf-8'),
                         '{0} *empty.dat\n'.format(hashlib.sha256(b'').hexdigest()))

    def test_sha256_cancel_leaves_no_partial_sidecar(self):
        source = os.path.join(self.temp.name, 'large.bin')
        with open(source, 'wb') as stream:
            stream.write(b'x' * (4 * 1024 * 1024))
        cfg = dict(self.cfg)
        cfg['output_mode'] = 'custom_folder'
        cfg['custom_output_dir'] = os.path.join(self.temp.name, 'checksums')
        os.mkdir(cfg['custom_output_dir'])
        worker = converters.ConversionWorker([source], 'file_sha256', cfg)
        results = []
        worker.finished_batch.connect(lambda ok, msg, out, files: results.append((ok, msg, files)))
        worker.progress_changed.connect(lambda pct, message: worker.cancel() if message.startswith('SHA-256:') else None)
        worker.run()
        self.assertEqual(len(results), 1)
        self.assertFalse(results[0][0])
        self.assertTrue(worker.last_report.get('cancelled'))
        self.assertEqual(os.listdir(cfg['custom_output_dir']), [])

    def test_sha256_write_failure_preserves_existing_sidecar(self):
        source = os.path.join(self.temp.name, 'stable.bin')
        with open(source, 'wb') as stream:
            stream.write(b'new source bytes')
        sidecar = source + '.sha256'
        with open(sidecar, 'wb') as stream:
            stream.write(b'old verified checksum\n')
        cfg = dict(self.cfg)
        cfg['overwrite_existing'] = True
        worker = converters.ConversionWorker([source], 'file_sha256', cfg)
        results = []
        worker.finished_batch.connect(lambda ok, msg, out, files: results.append((ok, msg, files)))
        with patch('filee_core.converters.os.fsync', side_effect=OSError('simulated disk write failure')):
            worker.run()
        self.assertEqual(read_bytes(sidecar), b'old verified checksum\n')
        self.assertFalse(any(name.startswith('.filee_sha256_') for name in os.listdir(self.temp.name)))
        self.assertEqual(len(results), 1)
        self.assertFalse(results[0][0])

    def test_sha256_fails_if_source_changes_during_read(self):
        source = os.path.join(self.temp.name, 'changing.bin')
        with open(source, 'wb') as stream:
            stream.write(b'file payload')
        stat = os.stat(source)
        changed_stat = type('StatView', (), {
            'st_size': stat.st_size + 1,
            'st_mtime_ns': getattr(stat, 'st_mtime_ns', int(stat.st_mtime * 1000000000)),
            'st_ino': getattr(stat, 'st_ino', 0),
            'st_dev': getattr(stat, 'st_dev', 0),
        })()
        worker = converters.ConversionWorker([source], 'file_sha256', self.cfg)
        results = []
        worker.finished_batch.connect(lambda ok, msg, out, files: results.append((ok, msg, files)))
        with patch('filee_core.converters.os.fstat', side_effect=[stat, changed_stat]):
            worker.run()
        self.assertFalse(results[0][0])
        self.assertIn('berubah saat SHA-256 dihitung', results[0][1])
        self.assertFalse(os.path.exists(os.path.join(self.temp.name, 'changing.bin.sha256')))

    def test_sha256_permission_denied_does_not_create_sidecar(self):
        source = os.path.join(self.temp.name, 'private.bin')
        with open(source, 'wb') as stream:
            stream.write(b'private')
        worker = converters.ConversionWorker([source], 'file_sha256', self.cfg)
        results = []
        worker.finished_batch.connect(lambda ok, msg, out, files: results.append((ok, msg, files)))
        with patch('builtins.open', side_effect=PermissionError('simulated read permission denied')):
            worker.run()
        self.assertEqual(len(results), 1)
        self.assertFalse(results[0][0])
        self.assertIn('permission denied', results[0][1].lower())
        self.assertFalse(os.path.exists(source + '.sha256'))

    def test_sha256_output_permission_denied_does_not_create_partial_sidecar(self):
        source = os.path.join(self.temp.name, 'no-output.bin')
        with open(source, 'wb') as stream:
            stream.write(b'payload')
        worker = converters.ConversionWorker([source], 'file_sha256', self.cfg)
        results = []
        worker.finished_batch.connect(lambda ok, msg, out, files: results.append((ok, msg, files)))
        with patch('filee_core.converters.tempfile.mkstemp', side_effect=PermissionError('simulated output permission denied')):
            worker.run()
        self.assertEqual(len(results), 1)
        self.assertFalse(results[0][0])
        self.assertFalse(os.path.exists(source + '.sha256'))
        self.assertFalse(any(name.startswith('.filee_sha256_') for name in os.listdir(self.temp.name)))

    def test_quality_png_retains_pixels(self):
        worker = converters.ConversionWorker([self.path], 'img_compress_custom', self.cfg,
            extra_params={'target_bytes': 1024 * 1024, 'priority': 'quality', 'min_quality': 80})
        results = []
        worker.finished_batch.connect(lambda ok, msg, out, files: results.append((ok, files)))
        worker.run()
        self.assertTrue(results[0][0])
        with Image.open(results[0][1][0]) as result:
            self.assertEqual(result.convert('RGBA').getpixel((0, 0)), (100, 30, 20, 80))

    def test_quality_priority_preserves_resolution_until_quality_floor_then_reaches_target(self):
        rng = random.Random(42)
        pixels = bytes(bytearray(rng.randrange(256) for _ in range(640 * 480 * 3)))
        image = Image.frombytes('RGB', (640, 480), pixels)
        for ext, fmt in (('jpg', 'JPEG'), ('png', 'PNG'), ('webp', 'WEBP')):
            source = os.path.join(self.temp.name, 'noise.' + ext)
            image.save(source, fmt)
            worker = converters.ConversionWorker([source], 'img_compress_custom', self.cfg,
                extra_params={'target_bytes': 12 * 1024, 'priority': 'quality', 'min_quality': 95})
            results = []
            worker.finished_batch.connect(lambda ok, msg, out, files: results.append((ok, files)))
            worker.run()
            self.assertTrue(results[0][0], ext)
            with Image.open(results[0][1][0]) as result:
                self.assertLessEqual(result.width * result.height, 640 * 480, ext)
            report = worker.last_report['compression'][0]
            self.assertTrue(report['target_met'], ext)
            self.assertLessEqual(report['actual_bytes'], report['target_bytes'], ext)

    def test_quality_priority_keeps_original_dimensions_when_quality_alone_fits(self):
        source = os.path.join(self.temp.name, 'quality-first.jpg')
        Image.effect_noise((640, 480), 30).save(source, quality=98)
        worker = converters.ConversionWorker([source], 'img_compress_custom', self.cfg,
            extra_params={'target_bytes': 200 * 1024, 'priority': 'quality', 'min_quality': 80})
        worker.run()
        report = worker.last_report['compression'][0]
        self.assertTrue(report['target_met'])
        with Image.open(report['out']) as result:
            self.assertEqual(result.size, (640, 480))

    def test_size_priority_reaches_target_below_old_resize_floor(self):
        rng = random.Random(43)
        pixels = bytes(bytearray(rng.randrange(256) for _ in range(640 * 480 * 3)))
        source = os.path.join(self.temp.name, 'noise-size.jpg')
        Image.frombytes('RGB', (640, 480), pixels).save(source, 'JPEG', quality=98)
        worker = converters.ConversionWorker([source], 'img_compress_custom', self.cfg,
            extra_params={'target_bytes': 3 * 1024, 'priority': 'size', 'min_quality': 55})
        worker.run()
        report = worker.last_report['compression'][0]
        self.assertTrue(report['target_met'], report)
        self.assertLessEqual(report['actual_bytes'], 3 * 1024)
        with Image.open(report['out']) as result:
            self.assertLess(max(result.size), 240)

    def test_compression_does_not_expand_existing_jpeg(self):
        source = os.path.join(self.temp.name, 'small.jpg')
        Image.effect_noise((320, 240), 40).save(source, quality=20, optimize=True)
        worker = converters.ConversionWorker([source], 'img_compress_custom', self.cfg,
            extra_params={'target_bytes': 1024 * 1024, 'priority': 'quality', 'min_quality': 95})
        worker.run()
        report = worker.last_report['compression'][0]
        self.assertEqual(report['actual_bytes'], os.path.getsize(source))
        self.assertTrue(report['target_met'])

    def test_tiny_pdf_keeps_selectable_text_if_raster_would_be_larger(self):
        source = os.path.join(self.temp.name, 'text.pdf')
        with fitz.open() as document:
            document.new_page().insert_text((50, 50), 'Selectable text')
            document.save(source)
        worker = converters.ConversionWorker([source], 'pdf_compress_custom', self.cfg,
            extra_params={'target_bytes': 100, 'priority': 'size', 'allow_pdf_raster': True})
        worker.run()
        report = worker.last_report['compression'][0]
        self.assertFalse(report['rasterized'])
        self.assertLessEqual(report['actual_bytes'], report['orig_bytes'])
        self.assertFalse(report['target_met'])
        with fitz.open(report['out']) as output:
            self.assertIn('Selectable text', output[0].get_text())

    def test_overwrite_option_never_replaces_a_selected_source(self):
        other = os.path.join(self.temp.name, 'other.png')
        Image.new('RGB', (30, 20), 'green').save(other)
        paths = [self.path, other]
        before = {}
        for path in paths:
            with open(path, 'rb') as source:
                before[path] = source.read()
        cfg = dict(self.cfg, overwrite_existing=True)
        worker = converters.ConversionWorker(paths, 'img_png', cfg, extra_params={
            'stem_map': {self.path: 'other', other: 'other'}})
        results = []
        worker.finished_batch.connect(lambda ok, msg, out, files: results.append((ok, files)))
        worker.run()
        self.assertTrue(results[0][0])
        self.assertEqual(len(set(results[0][1])), 2)
        for path in paths:
            with open(path, 'rb') as source:
                self.assertEqual(source.read(), before[path])

    def test_cancel_reports_files_completed_before_cancel(self):
        other = os.path.join(self.temp.name, 'second.png')
        Image.new('RGB', (30, 20), 'green').save(other)
        worker = converters.ConversionWorker([self.path, other], 'img_jpg', self.cfg)
        worker.progress_changed.connect(lambda _pct, name: worker.cancel() if name == 'second.png' else None)
        results = []
        worker.finished_batch.connect(lambda ok, _msg, _dir, files: results.append((ok, files)))
        worker.run()
        self.assertFalse(results[0][0])
        self.assertTrue(worker.last_report['cancelled'])
        self.assertEqual(results[0][1], [os.path.join(self.temp.name, 'image.jpg')])
        self.assertTrue(os.path.isfile(results[0][1][0]))
        self.assertFalse(os.path.exists(os.path.join(self.temp.name, 'second.jpg')))

    def test_batch_report_identifies_failed_files_after_partial_success(self):
        invalid = os.path.join(self.temp.name, 'invalid.png')
        with open(invalid, 'wb') as stream:
            stream.write(b'not an image')
        worker = converters.ConversionWorker([self.path, invalid], 'img_jpg', self.cfg)
        results = []
        worker.finished_batch.connect(lambda ok, msg, out, files: results.append((ok, files)))
        worker.run()
        self.assertTrue(results[0][0])
        self.assertEqual(len(results[0][1]), 1)
        self.assertEqual(worker.last_report['failed_inputs'], [invalid])

    def test_report_offers_only_available_retries(self):
        common = {'out': 'file.pdf', 'orig_bytes': 5000, 'target_bytes': 1000,
                  'actual_bytes': 2000, 'target_met': False}
        no_raster = dict(common, is_pdf=True, allow_pdf_raster=False)
        already_retried = dict(common, priority='size_harder')
        available = dict(common, priority='quality')
        dialog = ui.CompressionReportDialog([no_raster, already_retried, available])
        self.assertEqual(dialog.retry_items, [available])
        dialog.close()

    def test_size_priority_can_reduce_dimensions(self):
        rng = random.Random(42)
        pixels = bytes(bytearray(rng.randrange(256) for _ in range(640 * 480 * 3)))
        source = os.path.join(self.temp.name, 'noise.jpg')
        Image.frombytes('RGB', (640, 480), pixels).save(source, 'JPEG')
        worker = converters.ConversionWorker([source], 'img_compress_custom', self.cfg,
            extra_params={'target_bytes': 1024, 'priority': 'size', 'min_quality': 55})
        results = []
        worker.finished_batch.connect(lambda ok, msg, out, files: results.append((ok, files)))
        worker.run()
        self.assertTrue(results[0][0])
        with Image.open(results[0][1][0]) as result:
            self.assertLess(result.width, 640)

    def test_target_and_smart_compression_preserve_animation_timing(self):
        def signature(path):
            with Image.open(path) as animation:
                default_image = bool(animation.info.get('default_image'))
                loop = animation.info.get('loop')
                durations = []
                for index in range(animation.n_frames):
                    animation.seek(index)
                    animation.load()
                    durations.append(animation.info.get('duration'))
                return animation.format, default_image, loop, durations

        for ext, fmt in (('gif', 'GIF'), ('png', 'PNG'), ('webp', 'WEBP')):
            with self.subTest(format=fmt):
                source = os.path.join(self.temp.name, 'anim.' + ext)
                noise = Image.effect_noise((320, 240), 40).convert('RGB')
                frames = [noise, noise.transpose(Image.Transpose.FLIP_LEFT_RIGHT),
                          noise.transpose(Image.Transpose.FLIP_TOP_BOTTOM)]
                options = {'compress_level': 0, 'default_image': True} if fmt == 'PNG' else {}
                if fmt == 'WEBP':
                    options['lossless'] = True
                if fmt == 'GIF':
                    options['optimize'] = False
                times = [70, 210] if fmt == 'PNG' else [70, 210, 130]
                frames[0].save(source, fmt, save_all=True, append_images=frames[1:],
                               duration=times, loop=3, **options)
                for action in ('img_compress_smart', 'img_compress_custom'):
                    worker = converters.ConversionWorker([source], action, self.cfg,
                        extra_params={'target_bytes': 500 * 1024, 'priority': 'quality',
                                      'min_quality': 80})
                    outputs = []
                    worker.finished_batch.connect(lambda ok, msg, out, files: outputs.append((ok, files)))
                    worker.run()
                    self.assertTrue(outputs[0][0], action)
                    path = outputs[0][1][0]
                    self.assertEqual(signature(path), signature(source), action)
                    self.assertLessEqual(os.path.getsize(path), os.path.getsize(source))
                    if fmt != 'GIF':
                        self.assertLess(os.path.getsize(path), os.path.getsize(source), action)

    def test_size_priority_uses_the_available_jpeg_budget(self):
        source = os.path.join(self.temp.name, 'photo.jpg')
        Image.effect_noise((1400, 1000), 60).convert('RGB').save(source, quality=100)
        target = 500 * 1024
        worker = converters.ConversionWorker([source], 'img_compress_custom', self.cfg,
            extra_params={'target_bytes': target, 'priority': 'size', 'min_quality': 55})
        worker.run()
        report = worker.last_report['compression'][0]
        self.assertTrue(report['target_met'])
        self.assertGreater(report['actual_bytes'], 0.9 * target)
        self.assertLessEqual(report['actual_bytes'], target)

    def test_image_edit_compare_does_not_change_export_dimensions(self):
        image = Image.new('RGBA', (200, 120))
        image.paste((50, 170, 200, 255), (20, 18, 120, 74))
        image.save(self.path)
        editor = ui.ImageEditDialog(self.path, self.cfg)
        editor.chk_trim.setChecked(True)
        editor.cb_rot.setCurrentIndex(1)
        editor.sp_scale.setValue(150)
        editor.show()
        editor.btn_compare.setChecked(True)
        app.processEvents()
        editor._render_preview_now()
        self.assertTrue(editor.original_pane.isVisible())
        self.assertLess(editor.original_pane.mapTo(editor.preview_splitter, QtCore.QPoint(0, 0)).x(),
                        editor.lbl_preview.mapTo(editor.preview_splitter, QtCore.QPoint(0, 0)).x())
        self.assertFalse(editor.original_preview.pixmap().isNull())
        self.assertFalse(editor.lbl_preview.pixmap().isNull())
        editor.btn_compare.setChecked(False)
        self.assertTrue(editor.original_pane.isHidden())
        self.assertIn('84 × 150 px', editor.lbl_output_size.text())
        editor._save()
        with Image.open(editor.output_path) as result:
            self.assertEqual(result.size, (84, 150))
        editor.close()

    def test_image_edit_preview_zoom_changes_preview_only(self):
        dialog = ui.ImageEditDialog(self.path, self.cfg)
        dialog.show()
        app.processEvents()
        dialog._render_preview_now()
        before_preview = dialog.lbl_preview.pixmap().size()
        before_output = dialog._output_size()
        dialog.sl_preview_zoom.setValue(200)
        dialog._preview_timer.stop()
        dialog._render_preview_now()
        zoomed_preview = dialog.lbl_preview.pixmap().size()
        self.assertGreater(zoomed_preview.width(), before_preview.width())
        self.assertEqual(dialog._output_size(), before_output)
        dialog.btn_zoom_fit.click()
        self.assertEqual(dialog.sl_preview_zoom.value(), 100)
        dialog.close()

    def test_image_edit_undo_redo_restores_edit_controls(self):
        dialog = ui.ImageEditDialog(self.path, self.cfg)
        dialog.sp_scale.setValue(75)
        dialog.sl_bright.setValue(140)
        dialog.btn_undo_edit.click()
        self.assertEqual(dialog.sl_bright.value(), 100)
        dialog.btn_undo_edit.click()
        self.assertEqual(dialog.sp_scale.value(), 100)
        dialog.btn_redo_edit.click()
        self.assertEqual(dialog.sp_scale.value(), 75)
        dialog.close()

    def test_annotation_project_reopens_without_original_and_keeps_undo(self):
        dialog = ui.AnnotateToolDialog(self.path)
        pt = QtCore.QPointF(25, 40)
        dialog.canvas.shapes.append({'type': 'text', 'p1': pt, 'p2': pt,
                                    'text': 'Draf', 'color': QtGui.QColor('red'), 'width': 4})
        path = os.path.join(self.temp.name, 'draf.filee-anotasi')
        dialog.save_project(path)
        dialog.close()
        os.unlink(self.path)
        reopened = ui.AnnotateToolDialog(path)
        self.assertEqual(reopened.canvas.orig_pm.size(), QtCore.QSize(200, 120))
        self.assertEqual(reopened.canvas.shapes[0]['text'], 'Draf')
        reopened.canvas.selected_index = 0
        with patch.object(QtWidgets.QInputDialog, 'getText', return_value=('Revisi', True)):
            reopened.canvas.edit_selected()
        self.assertEqual(reopened.canvas.shapes[0]['text'], 'Revisi')
        reopened.canvas.delete_selected()
        self.assertEqual(reopened.canvas.shapes, [])
        reopened.canvas.undo()
        self.assertEqual(reopened.canvas.shapes[0]['text'], 'Revisi')
        reopened.canvas.undo()
        self.assertEqual(reopened.canvas.shapes[0]['text'], 'Draf')
        reopened._save_and_accept()
        self.assertTrue(os.path.isfile(reopened.output_path))

    def test_annotation_dialog_buttons_connected(self):
        d = ui.AnnotateToolDialog(self.path)
        d.canvas.shapes.append({'type': 'text', 'p1': QtCore.QPointF(30, 60), 'p2': QtCore.QPointF(30, 60), 'color': QtGui.QColor('red'), 'width': 4, 'text': 'Hello'})
        d.canvas.selected_index = 0
        next(b for b in d.findChildren(QtWidgets.QPushButton) if b.text() == 'Hapus').click()
        self.assertEqual(d.canvas.shapes, [])
        d.close()

    def test_grayscale_preserves_alpha_and_reset(self):
        d = ui.ImageEditDialog(self.path, self.cfg)
        d.chk_gray.setChecked(True)
        self.assertEqual(d._apply_edits(d.orig_img).getpixel((0, 0))[3], 80)
        d.sl_saturation.setValue(20)
        d.sl_sharpness.setValue(150)
        d._reset_edits()
        self.assertEqual((d.sl_saturation.value(), d.sl_sharpness.value()), (100, 100))
        d.close()

    def test_select_move_delete_text(self):
        c = ui._AnnotateCanvas(QtGui.QPixmap(self.path))
        c.resize(600, 360)
        c.show()
        app.processEvents()
        c.shapes.append({'type': 'text', 'p1': QtCore.QPointF(30, 60), 'p2': QtCore.QPointF(30, 60), 'color': QtGui.QColor('red'), 'width': 4, 'text': 'Hello'})
        c.tool = 'select'
        rect = c._text_rect(c.shapes[0])
        fit = c._fit_rect()
        pt = QtCore.QPoint(int(fit.x() + rect.center().x() * fit.width() / 200), int(fit.y() + rect.center().y() * fit.height() / 120))
        QtTest.QTest.mousePress(c, QtCore.Qt.LeftButton, pos=pt)
        self.assertEqual(c.selected_index, 0)
        end = pt + QtCore.QPoint(30, 0)
        move = QtGui.QMouseEvent(QtCore.QEvent.MouseMove, QtCore.QPointF(end), QtCore.Qt.NoButton, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier)
        QtWidgets.QApplication.sendEvent(c, move)
        QtTest.QTest.mouseRelease(c, QtCore.Qt.LeftButton, pos=end)
        self.assertGreater(c.shapes[0]['p1'].x(), 30)
        c.delete_selected()
        self.assertEqual(c.shapes, [])
        c.close()

if __name__ == '__main__':
    unittest.main()
