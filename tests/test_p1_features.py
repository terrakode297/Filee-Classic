# -*- coding: utf-8 -*-
"""
Comprehensive Fase 2 (P1) Verification Suite:
  P1.1 Unified Output Naming & Validation (single + multi-file, parent prefix, edit per item, conflict check)
  P1.2 Honest Compression (Priority Quality vs Size, PDF raster warning & lossless text check, Target vs Actual report)
  P1.3 Archive Dialog + Bundled Official 7-Zip CLI (split presets/units/notes, AES-256, anti-collision, separate mode, verify)
  P1.4 Multipart Extraction & Missing-Part Detection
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
from filee_core import output_naming as onm
from filee_core import converters as conv
from filee_core import tools_ui as tui


def assert_true(cond, msg):
    if not cond:
        raise AssertionError("FAIL: " + msg)
    print("  [OK]", msg)


def test_p1_1_output_naming(tmp):
    print("\n=== [P1.1] Unified Output Naming, Parent-Folder Prefix & Conflict Detection ===")

    folder = os.path.join(tmp, "Laporan_Q4")
    os.makedirs(folder, exist_ok=True)
    f1 = os.path.join(folder, "dok_a.pdf")
    f2 = os.path.join(folder, "dok_b.pdf")
    for p in (f1, f2):
        doc = fitz.open()
        pg = doc.new_page()
        pg.insert_text((72, 72), "Sample PDF " + os.path.basename(p))
        doc.save(p)
        doc.close()

    # Auto-suggest from parent folder when multiple files share a folder
    sugg_multi = onm.suggest_output_stem([f1, f2], default_suffix="_merged")
    assert_true(sugg_multi == "Laporan_Q4_merged", f"Multi-file auto-suggest uses parent folder: {sugg_multi}")
    sugg_single = onm.suggest_output_stem([f1])
    assert_true(sugg_single == "dok_a", f"Single-file auto-suggest uses file stem: {sugg_single}")

    # Validation helper
    assert_true(onm.validate_filename_stem("Laporan_2026")[0] is True, "Valid stem passes")
    assert_true(onm.validate_filename_stem("bad:name")[0] is False, "Illegal ':' rejected")
    assert_true(onm.validate_filename_stem("CON")[0] is False, "Reserved Windows name CON rejected")
    assert_true(onm.validate_filename_stem("   ")[0] is False, "Empty stem rejected")

    # MultiFileOutputNamingWidget interactive behavior
    w = onm.MultiFileOutputNamingWidget([f1, f2], lambda _p: ".pdf", dict(wc.DEFAULT_CONFIG), default_suffix="")
    assert_true(w.is_valid(), "Initial multi-file names valid without conflict")

    # Toggle parent folder prefix
    w.chk_parent_prefix.setChecked(True)
    w.ed_prefix.setText("v2_")
    w.ed_suffix.setText("_final")
    smap = w.get_stem_map()
    assert_true(smap[os.path.abspath(f1)] == "Laporan_Q4_v2_dok_a_final", f"Parent+prefix+suffix applied: {smap[os.path.abspath(f1)]}")

    # Individual per-file edit (no forced 001!)
    w.tbl.item(0, 1).setText("Surat_Utama")
    assert_true(w.get_stem_map()[os.path.abspath(f1)] == "Surat_Utama", "Individual cell edit overrides stem directly")
    assert_true(w.is_valid(), "Unique custom name valid")

    # Duplicate detection blocks validity
    w.tbl.item(1, 1).setText("surat_utama")  # Case-insensitive duplicate on Windows!
    assert_true(w.is_valid() is False, "Case-insensitive duplicate output name detected and blocks OK")

    # Fix duplicate -> valid again
    w.tbl.item(1, 1).setText("Lampiran_Utama")
    assert_true(w.is_valid() is True, "Resolving duplicate restores validity")

    # MergeOrderDialog output stem & destination honored by ConversionWorker
    out_dir = os.path.join(tmp, "merged_dest")
    os.makedirs(out_dir, exist_ok=True)
    mdlg = tui.MergeOrderDialog([f1, f2], cfg=dict(wc.DEFAULT_CONFIG), out_ext=".pdf")
    mdlg.out_ctrl.ed_name.setText("Gabungan_Resmi")
    mdlg.out_ctrl.ed_dir.setText(out_dir)
    mparams = mdlg.get_params()
    assert_true(mparams["output_stem"] == "Gabungan_Resmi", "MergeOrderDialog returns edited output stem")

    worker = conv.ConversionWorker([f1, f2], "pdf_merge", dict(wc.DEFAULT_CONFIG), extra_params=mparams)
    res = []
    worker.finished_batch.connect(lambda ok, msg, odir, cr: res.append((ok, msg, cr)))
    worker.run()
    expected_pdf = os.path.join(out_dir, "Gabungan_Resmi.pdf")
    assert_true(res and res[0][0] is True and os.path.isfile(expected_pdf), "pdf_merge created exact custom filename in custom folder")


def test_p1_2_honest_compression(tmp):
    print("\n=== [P1.2] Honest Compression: Priority, PDF Raster Transparency & Target vs Actual ===")

    out_dir = os.path.join(tmp, "comp_out")
    os.makedirs(out_dir, exist_ok=True)

    # Create a text+image PDF (~180 KB)
    pdf_p = os.path.join(tmp, "report_text.pdf")
    img_tmp = os.path.join(tmp, "noise.png")
    Image.frombytes("RGB", (600, 600), os.urandom(600 * 600 * 3)).save(img_tmp, "PNG")
    doc = fitz.open()
    pg = doc.new_page()
    pg.insert_text((50, 50), "HALO_TEKS_SELEKSI_FILEE_CLASSIC")
    pg.insert_image(fitz.Rect(50, 80, 450, 480), filename=img_tmp)
    doc.save(pdf_p)
    doc.close()

    # 1. CustomCompressDialog exposes priority, PDF warning, and output naming
    cdlg = tui.CustomCompressDialog([pdf_p], is_pdf=True, cfg=dict(wc.DEFAULT_CONFIG))
    assert_true(cdlg.rb_quality.isChecked() and not cdlg.rb_size.isChecked(), "CustomCompressDialog defaults to Prioritas Kualitas")
    assert_true("tidak bisa dicari atau dipilih" in cdlg.lbl_pdf_warn.text().lower(), "PDF dialog warns about losing selectable text on rasterization")
    assert_true(not cdlg.chk_allow_raster.isChecked(), "PDF rasterization remains opt-in")

    # 2. Lossless-only PDF mode (allow_pdf_raster=False) with tiny impossible target (2 KB):
    #    MUST preserve selectable text AND honestly report target_met=False!
    w1 = conv.ConversionWorker(
        [pdf_p],
        "pdf_compress_custom",
        dict(wc.DEFAULT_CONFIG),
        extra_params={
            "target_bytes": 2048,
            "priority": "quality",
            "allow_pdf_raster": False,
            "output_dir": out_dir,
            "stem_map": {os.path.abspath(pdf_p): "report_lossless_only"},
        },
    )
    w1.run()
    rep1 = w1.last_report.get("compression", [])
    assert_true(len(rep1) == 1, "Compression report recorded for lossless PDF")
    assert_true(rep1[0]["rasterized"] is False, "allow_pdf_raster=False did NOT rasterize PDF")
    assert_true(rep1[0]["target_met"] is False, "Honest report: target_met=False when actual > target")
    out_doc1 = fitz.open(rep1[0]["out"])
    txt1 = out_doc1[0].get_text()
    out_doc1.close()
    assert_true("HALO_TEKS_SELEKSI_FILEE_CLASSIC" in txt1, "Lossless PDF preserved selectable text 100%")

    # 3. Raster-allowed PDF mode with small target: sets rasterized=True and accurate target_met
    w2 = conv.ConversionWorker(
        [pdf_p],
        "pdf_compress_custom",
        dict(wc.DEFAULT_CONFIG),
        extra_params={
            "target_bytes": 60 * 1024,
            "priority": "size",
            "allow_pdf_raster": True,
            "output_dir": out_dir,
            "stem_map": {os.path.abspath(pdf_p): "report_size_prio"},
        },
    )
    w2.run()
    rep2 = w2.last_report.get("compression", [])
    assert_true(len(rep2) == 1 and rep2[0]["rasterized"] is True, "Rasterized PDF transparently sets rasterized=True")
    assert_true(
        rep2[0]["target_met"] == (rep2[0]["actual_bytes"] <= rep2[0]["target_bytes"]),
        f"target_met matches actual ({rep2[0]['actual_bytes']}) <= target ({rep2[0]['target_bytes']})",
    )

    # 4. CompressionReportDialog honestly flags unmet vs met
    rdlg = tui.CompressionReportDialog(rep1)
    assert_true(len(rdlg.unmet_items) == 1, "CompressionReportDialog tracks unmet items")
    assert_true("Belum Tercapai" in rdlg.tbl.item(0, 4).text(), "Unmet item explicitly labeled 'Belum Tercapai'")


def test_p1_3_and_4_archive_and_multipart(tmp):
    print("\n=== [P1.3 & P1.4] Official 7-Zip CLI, Archive Dialog, Split, AES-256, Anti-Collision & Multipart ===")

    # 1. Verify bundled official 7za.exe + License.txt + VERSION_CHECKSUM.txt
    sz = wc.find_7zip(dict(wc.DEFAULT_CONFIG))
    assert_true(sz and os.path.isfile(sz) and "7zip" in sz.lower(), f"Bundled official 7-Zip CLI discovered: {sz}")
    assert_true(os.path.isfile(os.path.join(ROOT, "engines", "7zip", "License.txt")), "7-Zip License.txt bundled")
    assert_true(os.path.isfile(os.path.join(ROOT, "engines", "7zip", "VERSION_CHECKSUM.txt")), "7-Zip VERSION_CHECKSUM.txt recorded")

    # 2. Verify exact Split Volume presets & unit math
    assert_true(onm.compute_split_bytes("10mb") == 10_000_000, "10 MB == 10,000,000 B")
    assert_true(onm.compute_split_bytes("17mib") == 17 * 1024 * 1024, "17 MiB == 17,825,792 B")
    assert_true(onm.compute_split_bytes("100mb") == 100_000_000, "100 MB == 100,000,000 B")
    assert_true(onm.compute_split_bytes("700mb") == 700_000_000, "700 MB == 700,000,000 B")
    assert_true(onm.compute_split_bytes("1_9gb") == 1_900_000_000, "1.9 GB == 1,900,000,000 B (WhatsApp < 2 GB)")
    assert_true(onm.compute_split_bytes("3_8gib") == int(3.8 * 1024**3), "3.8 GiB == 4,080,218,931 B (FAT32 < 4 GiB)")
    assert_true(onm.compute_split_bytes("custom", 2.0, "MiB") == 2 * 1024 * 1024, "Custom 2 MiB math exact")
    assert_true("2 GB" in onm.SPLIT_LIMIT_NOTE and "25 MB" in onm.SPLIT_LIMIT_NOTE, "Split note explains WhatsApp 2 GB & Gmail 25 MB limits")

    # 3. ArchiveDialog UX invariants
    sample = os.path.join(tmp, "payload.bin")
    with open(sample, "wb") as f:
        f.write(os.urandom(260_000))
    adlg = tui.ArchiveDialog([sample], fmt="zip", cfg=dict(wc.DEFAULT_CONFIG))
    assert_true(adlg.adv_card.isVisible() is False, "ArchiveDialog advanced options collapsed by default")
    assert_true(adlg._btn_ok.isDefault() is True, "ArchiveDialog Enter key triggers default primary button")
    assert_true(adlg.cb_split.count() == len(onm.SPLIT_VOLUME_PRESETS), "ArchiveDialog contains all locked split presets")

    # RAR without WinRAR disables OK cleanly
    cfg_norar = dict(wc.DEFAULT_CONFIG)
    if not wc.find_rar(cfg_norar):
        rdlg_rar = tui.ArchiveDialog([sample], fmt="rar", cfg=cfg_norar)
        assert_true(rdlg_rar._btn_ok.isEnabled() is False, "RAR ArchiveDialog disables Execute when WinRAR is missing")

    # 4. Split ZIP + AES-256 + Integrity Verification + Multipart Extraction + Missing Volume Detection
    arc_out = os.path.join(tmp, "arc_out")
    os.makedirs(arc_out, exist_ok=True)
    w_split = conv.ConversionWorker(
        [sample],
        "zip_pack",
        dict(wc.DEFAULT_CONFIG),
        extra_params={
            "archive_mode": "combined",
            "output_stem": "Paket_Besar",
            "output_dir": arc_out,
            "split_bytes": 100_000,
            "password": "PassWord!2026",
            "compression_level": 1,
            "folder_structure": "keep",
            "verify_after": True,
        },
    )
    s_res = []
    w_split.finished_batch.connect(lambda ok, msg, odir, cr: s_res.append((ok, msg, cr)))
    w_split.run()
    assert_true(s_res and s_res[0][0] is True, f"Split AES-256 ZIP created cleanly: {s_res}")
    vols = s_res[0][2]
    assert_true(len(vols) >= 3 and vols[0].endswith(".zip.001"), f"Multipart volumes produced: {[os.path.basename(v) for v in vols]}")
    arc_rep = w_split.last_report.get("archive", [{}])[0]
    assert_true(arc_rep.get("verified") is True and arc_rep.get("encrypted") is True, "Split AES-256 ZIP passed `7za t` integrity verification")

    # Extract multipart AES-256 ZIP starting from .002 (should auto-find .001 and extract!)
    ext_out = os.path.join(tmp, "ext_out")
    os.makedirs(ext_out, exist_ok=True)
    w_ext = conv.ConversionWorker(
        [vols[1]],  # intentionally pass .002
        "archive_extract",
        dict(wc.DEFAULT_CONFIG),
        extra_params={"output_dir": ext_out, "password": "PassWord!2026"},
    )
    e_res = []
    w_ext.finished_batch.connect(lambda ok, msg, odir, cr: e_res.append((ok, msg, cr)))
    w_ext.run()
    assert_true(e_res and e_res[0][0] is True, f"Multipart AES-256 ZIP extracted cleanly: {e_res}")
    restored = os.path.join(e_res[0][2][0], "payload.bin")
    assert_true(os.path.isfile(restored) and os.path.getsize(restored) == 260_000, "Extracted multipart payload matches exact byte size")

    # Delete middle part (.002) -> extraction MUST detect missing part clearly!
    os.remove(vols[1])
    w_miss = conv.ConversionWorker([vols[0]], "archive_extract", dict(wc.DEFAULT_CONFIG), extra_params={"output_dir": ext_out})
    m_res = []
    w_miss.finished_batch.connect(lambda ok, msg, odir, cr: m_res.append((ok, msg, cr)))
    w_miss.run()
    assert_true(m_res and m_res[0][0] is False and ".zip.002" in m_res[0][1], f"Missing volume .zip.002 clearly reported: {m_res[0][1]}")

    # 5. Anti-collision: two files named 'same.txt' from different folders into one .7z (AES-256 + -mhe=on)
    dir_a = os.path.join(tmp, "FolderA")
    dir_b = os.path.join(tmp, "FolderB")
    os.makedirs(dir_a, exist_ok=True)
    os.makedirs(dir_b, exist_ok=True)
    fa = os.path.join(dir_a, "same.txt")
    fb = os.path.join(dir_b, "same.txt")
    with open(fa, "w", encoding="utf-8") as f:
        f.write("CONTENT_FROM_A")
    with open(fb, "w", encoding="utf-8") as f:
        f.write("CONTENT_FROM_B")

    w_col = conv.ConversionWorker(
        [fa, fb],
        "sevenz_pack",
        dict(wc.DEFAULT_CONFIG),
        extra_params={
            "archive_mode": "combined",
            "output_stem": "NoCollision",
            "output_dir": arc_out,
            "password": "7zSecret",
            "compression_level": 5,
            "folder_structure": "keep",
            "verify_after": True,
        },
    )
    c_res = []
    w_col.finished_batch.connect(lambda ok, msg, odir, cr: c_res.append((ok, msg, cr)))
    w_col.run()
    assert_true(c_res and c_res[0][0] is True, f"Collision-safe encrypted 7z created: {c_res}")
    arc_7z = c_res[0][2][0]

    w_ext7z = conv.ConversionWorker([arc_7z], "archive_extract", dict(wc.DEFAULT_CONFIG), extra_params={"output_dir": ext_out, "password": "7zSecret"})
    e7_res = []
    w_ext7z.finished_batch.connect(lambda ok, msg, odir, cr: e7_res.append((ok, msg, cr)))
    w_ext7z.run()
    assert_true(e7_res and e7_res[0][0] is True, "Encrypted 7z extracted cleanly")
    root_7z = e7_res[0][2][0]
    found_contents = []
    for r, _ds, fs in os.walk(root_7z):
        for fn in fs:
            with open(os.path.join(r, fn), "r", encoding="utf-8") as fh:
                found_contents.append(fh.read())
    assert_true("CONTENT_FROM_A" in found_contents and "CONTENT_FROM_B" in found_contents, f"Both colliding files survived intact: {found_contents}")

    # 6. Separate archive per item mode with custom stem_map
    sep_out = os.path.join(tmp, "sep_out")
    os.makedirs(sep_out, exist_ok=True)
    w_sep = conv.ConversionWorker(
        [fa, fb],
        "zip_pack",
        dict(wc.DEFAULT_CONFIG),
        extra_params={
            "archive_mode": "separate",
            "output_dir": sep_out,
            "stem_map": {os.path.abspath(fa): "Arsip_Satu", os.path.abspath(fb): "Arsip_Dua"},
            "verify_after": True,
        },
    )
    sep_res = []
    w_sep.finished_batch.connect(lambda ok, msg, odir, cr: sep_res.append((ok, msg, cr)))
    w_sep.run()
    assert_true(sep_res and sep_res[0][0] is True and len(sep_res[0][2]) == 2, "Separate mode created 2 individual archives")
    assert_true(os.path.isfile(os.path.join(sep_out, "Arsip_Satu.zip")) and os.path.isfile(os.path.join(sep_out, "Arsip_Dua.zip")), "Separate archives used custom per-item names")


def main():
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv)
    tmp = tempfile.mkdtemp(prefix="filee_p1_test_")
    try:
        test_p1_1_output_naming(tmp)
        test_p1_2_honest_compression(tmp)
        test_p1_3_and_4_archive_and_multipart(tmp)
        print("\nALL_P1_FEATURE_TESTS_PASSED!")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
