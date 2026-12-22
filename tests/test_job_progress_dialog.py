# -*- coding: utf-8 -*-
import tempfile
import unittest
import os
import sys

from PyQt5 import QtWidgets

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from filee_core.toast import JobProgressDialog


class JobProgressDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def test_shows_progress_and_success_actions(self):
        with tempfile.TemporaryDirectory() as output_dir:
            dialog = JobProgressDialog({}, language="id")
            dialog.begin(2, "foto.jpg")
            self.assertTrue(dialog.isVisible())
            self.assertIn("2 file", dialog.detail_label.text())

            dialog.update_progress(61, "foto.jpg")
            self.assertEqual(dialog.progress_bar.value(), 61)
            self.assertEqual(dialog.detail_label.text(), "foto.jpg")

            dialog.finish(True, "Selesai", "2 file disimpan", output_dir)
            self.assertEqual(dialog.progress_bar.value(), 100)
            self.assertEqual(dialog.title_label.text(), "Selesai")
            self.assertEqual(dialog.detail_label.text(), "2 file disimpan")
            self.assertTrue(dialog.open_folder_button.isVisible())
            self.assertTrue(dialog.close_button.isVisible())
            self.assertFalse(dialog.cancel_button.isVisible())
            dialog.close()

    def test_cancel_calls_worker_callback_once(self):
        calls = []
        dialog = JobProgressDialog({}, language="en", cancel_callback=lambda: calls.append(True))
        dialog.begin(1, "photo.png")
        dialog._request_cancel()
        dialog._request_cancel()
        self.assertEqual(calls, [True])
        self.assertFalse(dialog.cancel_button.isEnabled())
        dialog.close()

    def test_failure_does_not_offer_output_folder_when_absent(self):
        dialog = JobProgressDialog({}, language="id")
        dialog.begin(1)
        dialog.finish(False, "Gagal", "File tidak dapat diproses", "")
        self.assertEqual(dialog.title_label.text(), "Gagal")
        self.assertFalse(dialog.open_folder_button.isVisible())
        self.assertTrue(dialog.close_button.isVisible())
        dialog.begin(1, language="en")
        self.assertEqual(dialog.progress_bar.format(), "%p%")
        self.assertEqual(dialog.cancel_button.text(), "Cancel")
        dialog.close()


if __name__ == "__main__":
    unittest.main()
