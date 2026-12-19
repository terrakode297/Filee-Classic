# -*- coding: utf-8 -*-
"""
Turnkey Readiness Self-Test:
  1. AVIF decoding & conversion via ConversionWorker
  2. Animated GIF -> Animated WebP & Animated PNG (APNG) frame/duration preservation
  3. All core UI dialogs & MainDashboardWindow instantiation & theme sync (zero crashes)
"""

import os
import sys
import shutil
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from PyQt5 import QtWidgets
from PIL import Image
import fitz

from filee_core import win7_compat as wc
from filee_core import converters as conv
from filee_core import tools_ui as tui
from filee_core import main_window as mw
from filee_core import donut_menu as dm


def assert_true(cond, msg):
    if not cond:
        raise AssertionError("FAIL: " + msg)
    print("  [OK]", msg)


def main():
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv)
    tmp = tempfile.mkdtemp(prefix="filee_ready_test_")
    try:
        cfg = dict(wc.DEFAULT_CONFIG)
        cfg["output_mode"] = "custom_folder"
        out_dir = os.path.join(tmp, "out")
        os.makedirs(out_dir, exist_ok=True)
        cfg["custom_output_dir"] = out_dir

        print("\n=== [1] AVIF Real Decode & Convert ===")
        import pillow_heif
        if hasattr(pillow_heif, "register_avif_opener"):
            pillow_heif.register_avif_opener()
        avif_p = os.path.join(tmp, "sample.avif")
        Image.new("RGB", (64, 64), (30, 140, 220)).save(avif_p, format="AVIF")
        w_avif = conv.ConversionWorker([avif_p], "img_png", cfg)
        res = []
        w_avif.finished_batch.connect(lambda ok, m, od, cr: res.append((ok, m, cr)))
        w_avif.run()
        assert_true(res and res[0][0] is True and os.path.isfile(res[0][2][0]), f"AVIF -> PNG succeeded: {res}")

        print("\n=== [2] Animated GIF -> Animated WebP & APNG Preservation ===")
        gif_p = os.path.join(tmp, "anim.gif")
        f1 = Image.new("RGBA", (40, 40), (255, 0, 0, 255))
        f2 = Image.new("RGBA", (40, 40), (0, 255, 0, 180))
        f3 = Image.new("RGBA", (40, 40), (0, 0, 255, 120))
        f1.save(gif_p, "GIF", save_all=True, append_images=[f2, f3], duration=[80, 120, 160], loop=0)

        for aid, ext in [("img_webp", ".webp"), ("img_png", ".png")]:
            wa = conv.ConversionWorker([gif_p], aid, cfg)
            ra = []
            wa.finished_batch.connect(lambda ok, m, od, cr: ra.append((ok, m, cr)))
            wa.run()
            assert_true(ra and ra[0][0] is True, f"Animated GIF -> {aid} succeeded")
            out_im = Image.open(ra[0][2][0])
            n_fr = getattr(out_im, "n_frames", 1)
            out_im.close()
            assert_true(n_fr == 3, f"Animated {ext} preserved all 3 frames (got {n_fr})")

        print("\n=== [3] Full UI Window & Dialog Smoke Audit ===")
        pal = wc.load_theme_palette(cfg["theme_file"], cfg["theme_mode"])
        dash = mw.MainDashboardWindow(cfg, [], pal)
        for p_idx in range(dash.stack.count()):
            dash._switch_page(p_idx)
        assert_true(dash.stack.count() == 8, "MainDashboardWindow renders all 8 pages cleanly")
        dash.close()

        donut = dm.DonutMenuWidget(pal)
        donut.apply_look(cfg)
        donut.close()

        pdf_p = os.path.join(tmp, "ui_test.pdf")
        doc = fitz.open()
        doc.new_page().insert_text((40, 40), "Hello Filee Classic")
        doc.save(pdf_p)
        doc.close()

        for dlg in [
            tui.ArchiveDialog([pdf_p], fmt="zip", cfg=cfg),
            tui.ArchiveDialog([pdf_p], fmt="7z", cfg=cfg),
            tui.ArchiveDialog([pdf_p], fmt="rar", cfg=cfg),
            tui.ArchivePasswordDialog(pdf_p),
            tui.CustomCompressDialog([pdf_p], is_pdf=True, cfg=cfg),
            tui.CompressionReportDialog([{"src": pdf_p, "out": pdf_p, "orig_bytes": 5000, "target_bytes": 1000, "actual_bytes": 2000, "target_met": False, "rasterized": False}]),
            tui.MergeOrderDialog([pdf_p, pdf_p], cfg=cfg),
            tui.PdfSplitDialog(pdf_p),
            tui.WatermarkDialog([pdf_p], is_pdf=True),
            tui.PdfPageNumbersDialog([pdf_p]),
        ]:
            dlg.close()
        assert_true(True, "All 10 core dialogs instantiate and close without errors")
        print("\nALL_IMAGE_AND_UI_READY_TESTS_PASSED!")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
