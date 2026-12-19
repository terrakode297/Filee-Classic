# -*- coding: utf-8 -*-
"""
Hierarchical Bab -> Sub-Bab Donut Menu Profiles + Backward-Compatible Two-Sided Mapper.
Each file category groups actions into clean Chapters ("Bab"), and clicking a Bab
opens its Sub-actions ("Sub-Bab") cleanly.
Strictly Python 3.8 compatible.
"""

import os

STD_IMAGE_EXTS = {
    ".jpg", ".jpeg", ".png", ".webp", ".bmp", ".ico", ".tif", ".tiff",
    ".gif", ".tga", ".ppm", ".pgm", ".pbm", ".pcx", ".dds", ".qoi", ".avif", ".icns",
}
HEIC_EXTS = {".heic", ".heif"}
PSD_EXTS = {".psd", ".psb"}
SVG_EXTS = {".svg", ".svgz"}
PDF_EXTS = {".pdf"}

DOC_EXTS = {".docx", ".doc", ".docm", ".dotx", ".rtf", ".odt", ".fodt", ".ott", ".wps", ".wpd", ".pages", ".cwk"}
SHEET_EXTS = {".xlsx", ".xls", ".xlsm", ".xlt", ".ods", ".fods", ".csv", ".tsv", ".numbers", ".et"}
PRES_EXTS = {".pptx", ".ppt", ".pptm", ".potx", ".ppsx", ".odp", ".otp", ".key", ".dps"}
OFFICE_EXTS = DOC_EXTS | SHEET_EXTS | PRES_EXTS

TEXT_EXTS = {
    ".txt", ".md", ".markdown", ".html", ".htm", ".log", ".ini", ".cfg", ".conf",
    ".py", ".js", ".ts", ".cs", ".c", ".cpp", ".h", ".java", ".go", ".rs",
    ".bat", ".cmd", ".ps1", ".sh", ".css", ".sql", ".rst", ".tex",
}
DATA_EXTS = {".json", ".jsonl", ".yaml", ".yml", ".xml", ".toml"}
SUBTITLE_EXTS = {".srt", ".vtt", ".ass", ".ssa", ".lrc", ".smi"}

VIDEO_EXTS = {
    ".mp4", ".mkv", ".avi", ".mov", ".wmv", ".flv", ".webm", ".m4v",
    ".mpg", ".mpeg", ".ts", ".m2ts", ".3gp", ".ogv", ".vob", ".dat",
}
AUDIO_EXTS = {
    ".mp3", ".wav", ".ogg", ".opus", ".m4a", ".flac", ".aac", ".wma",
    ".aiff", ".aif", ".amr", ".ac3", ".dts", ".mka", ".caf", ".m4r",
}
ARCHIVE_EXTS = {
    ".zip", ".7z", ".rar", ".tar", ".gz", ".tgz", ".bz2", ".tbz2",
    ".xz", ".txz", ".cbz", ".dmg", ".iso", ".001", ".z01", ".r00",
}

ALL_IMAGE_EXTS = STD_IMAGE_EXTS | HEIC_EXTS | PSD_EXTS


def _chap(cid, label, color, children, sub=None, icon=None):
    if icon is None:
        if "pdf" in cid:
            icon = "pdf"
        elif "edit" in cid:
            icon = "edit"
        elif "compress" in cid or "archive" in cid or "extract" in cid:
            icon = "archive"
        elif "tools" in cid:
            icon = "sliders"
        else:
            icon = "zap"
    return {
        "id": cid,
        "label": label,
        "sub": sub if sub is not None else "{0} Menu".format(len(children)),
        "color": color,
        "icon": icon,
        "is_chapter": True,
        "children": children,
    }


def _archive_chapter(include_tar=False):
    kids = [
        {"id": "zip_pack", "label": "Kompres ZIP", "sub": "Max ZIP", "color": "#F9E2AF"},
        {"id": "sevenz_pack", "label": "Kompres 7Z", "sub": "Ultra 7Z", "color": "#89B4FA"},
        {"id": "rar_pack", "label": "RAR", "sub": "WinRAR", "color": "#CBA6F7"},
    ]
    if include_tar:
        kids.append({"id": "tar_gz_pack", "label": "TAR.GZ", "sub": "Archive", "color": "#A6E3A1"})
        kids.append({"id": "tar_pack", "label": "TAR", "sub": "Store", "color": "#94E2D5"})
    kids.append({"id": "filee_connect", "label": "Kirim QR", "sub": "Wi-Fi LAN", "color": "#74C7EC"})
    return _chap("chap_archive", "Arsip & Kirim", "#F9E2AF", kids, icon="archive")


ALL_PRESET_ACTIONS = [
    # PDF
    ("pdf_to_png", "PDF -> PNG (300 DPI)", "PDF"),
    ("pdf_to_jpg", "PDF -> JPG (HQ 98%)", "PDF"),
    ("pdf_to_webp", "PDF -> WEBP", "PDF"),
    ("pdf_to_tiff", "PDF -> TIFF", "PDF"),
    ("pdf_to_docx", "PDF -> DOCX (Word)", "PDF"),
    ("pdf_to_xlsx", "PDF -> XLSX (Excel)", "PDF"),
    ("pdf_to_pptx", "PDF -> PPTX (Slides)", "PDF"),
    ("pdf_to_html", "PDF -> HTML", "PDF"),
    ("pdf_to_md", "PDF -> Markdown", "PDF"),
    ("pdf_to_txt", "PDF -> TXT", "PDF"),
    ("pdf_to_cbz", "PDF -> CBZ", "PDF"),
    ("pdf_long_image", "PDF -> Long PNG", "PDF"),
    ("tool_pdf_pages", "PDF Page Editor", "PDF Tools"),
    ("pdf_split", "Split PDF", "PDF Tools"),
    ("pdf_merge_order", "Merge PDF", "PDF Tools"),
    ("pdf_rotate_left", "Rotate PDF -90°", "PDF Tools"),
    ("pdf_rotate_right", "Rotate PDF +90°", "PDF Tools"),
    ("pdf_protect", "Kunci PDF (Password AES-256)", "PDF Tools"),
    ("pdf_unlock", "Buka Password PDF (Unlock)", "PDF Tools"),
    ("pdf_watermark", "Watermark Teks PDF (Vektor)", "PDF Tools"),
    ("pdf_page_numbers", "Beri Nomor Halaman PDF", "PDF Tools"),
    ("tool_pdf_crop", "Crop Margin PDF (Visual Lossless)", "PDF Tools"),
    ("pdf_repair", "Repair / Perbaiki Struktur PDF", "Kompres"),
    ("pdf_compress", "Compress PDF (Lossless)", "Kompres"),
    ("pdf_compress_strong", "Kompres PDF Kuat", "Kompres"),
    ("pdf_compress_custom", "Kompres PDF Custom KB", "Kompres"),
    # Gambar & Vektor
    ("img_png", "Gambar -> PNG", "Gambar"),
    ("img_jpg", "Gambar -> JPG", "Gambar"),
    ("img_webp", "Gambar -> WEBP", "Gambar"),
    ("img_gif", "Gambar -> GIF", "Gambar"),
    ("img_tiff", "Gambar -> TIFF", "Gambar"),
    ("img_bmp", "Gambar -> BMP", "Gambar"),
    ("img_ico", "Gambar -> ICO", "Gambar"),
    ("img_icns", "Gambar -> ICNS", "Gambar"),
    ("img_pdf", "Gambar -> PDF", "Gambar"),
    ("img_trace_svg", "Gambar -> Trace SVG", "Gambar"),
    ("img_merge_pdf_order", "Merge Gambar -> PDF", "Gambar"),
    ("img_merge_jpg", "Merge Gambar -> JPG", "Gambar"),
    ("img_merge_vertical", "Gabung Gambar Vertikal", "Gambar"),
    ("svg_png", "SVG -> PNG (4x AA)", "Gambar"),
    ("svg_jpg", "SVG -> JPG", "Gambar"),
    ("svg_webp", "SVG -> WEBP", "Gambar"),
    ("svg_pdf", "SVG -> PDF Vektor", "Gambar"),
    ("svg_ico", "SVG -> ICO", "Gambar"),
    ("svg_icns", "SVG -> ICNS", "Gambar"),
    ("svg_tiff", "SVG -> TIFF", "Gambar"),
    ("svg_bmp", "SVG -> BMP", "Gambar"),
    ("tool_crop", "Crop Gambar", "Edit Gambar"),
    ("img_annotate", "Annotate / Coret Gambar", "Edit Gambar"),
    ("tool_image_edit", "Edit Gambar (Resize/Filter)", "Edit Gambar"),
    ("tool_hide", "Hide / Blur Area Sensitif", "Edit Gambar"),
    ("img_watermark", "Watermark Teks Gambar (HQ)", "Edit Gambar"),
    ("img_grayscale", "Grayscale (Hitam Putih)", "Edit Gambar"),
    ("img_half_size", "Perkecil 50%", "Edit Gambar"),
    ("img_upscale_2x", "Upscale 2x HD", "Edit Gambar"),
    ("img_upscale_4x", "Upscale 4x HD", "Edit Gambar"),
    ("img_jpg_comp", "Kompres JPG Ringan", "Kompres"),
    ("img_compress_smart", "Kompres Gambar Smart", "Kompres"),
    ("img_compress_custom", "Kompres Gambar Custom KB", "Kompres"),
    ("strip_metadata", "Hapus Metadata (EXIF/PDF)", "Kompres"),
    # Dokumen, Spreadsheet, Teks & Data
    ("office_pdf", "Office -> PDF", "Dokumen"),
    ("office_docx", "Dokumen -> DOCX", "Dokumen"),
    ("office_odt", "Dokumen -> ODT", "Dokumen"),
    ("office_rtf", "Dokumen -> RTF", "Dokumen"),
    ("office_html", "Dokumen -> HTML", "Dokumen"),
    ("office_md", "Dokumen -> Markdown", "Dokumen"),
    ("office_txt", "Dokumen -> TXT", "Dokumen"),
    ("office_png", "Dokumen -> PNG", "Dokumen"),
    ("office_jpg", "Dokumen -> JPG", "Dokumen"),
    ("office_pptx", "Presentasi -> PPTX", "Dokumen"),
    ("office_odp", "Presentasi -> ODP", "Dokumen"),
    ("office_ods", "Spreadsheet -> ODS", "Dokumen"),
    ("sheet_xlsx", "Spreadsheet -> XLSX", "Dokumen"),
    ("sheet_csv", "Spreadsheet -> CSV", "Dokumen"),
    ("sheet_tsv", "Spreadsheet -> TSV", "Dokumen"),
    ("sheet_json", "Spreadsheet -> JSON", "Dokumen"),
    ("sheet_md", "Spreadsheet -> Markdown", "Dokumen"),
    ("sheet_html", "Spreadsheet -> HTML", "Dokumen"),
    ("text_to_pdf", "Teks -> PDF", "Dokumen"),
    ("text_to_html", "Teks -> HTML", "Dokumen"),
    ("text_to_md", "Teks -> Markdown", "Dokumen"),
    ("text_to_utf8", "Teks -> UTF-8 Bersih", "Dokumen"),
    ("data_json", "Data -> JSON", "Dokumen"),
    ("data_json_min", "Data -> JSON Minify", "Dokumen"),
    ("data_yaml", "Data -> YAML", "Dokumen"),
    ("data_xml", "Data -> XML", "Dokumen"),
    ("data_csv", "Data -> CSV", "Dokumen"),
    ("data_html", "Data -> HTML Tabel", "Dokumen"),
    # Video, Audio & Subtitle
    ("media_mp4", "Video -> MP4", "Media"),
    ("media_mp4_720", "Video -> MP4 720p", "Media"),
    ("media_remux_mp4", "Remux -> MP4 (Lossless)", "Media"),
    ("media_mkv", "Video -> MKV", "Media"),
    ("media_mov", "Video -> MOV", "Media"),
    ("media_gif", "Video -> GIF", "Media"),
    ("media_comp", "Kompres Video", "Media"),
    ("media_mute", "Bisukan Audio Video", "Media"),
    ("media_frames_png", "Ekstrak Frame PNG", "Media"),
    ("tool_clip", "Potong Klip Video/Audio", "Media"),
    ("media_mp3", "Audio -> MP3 (320k)", "Media"),
    ("media_mp3_128", "Audio -> MP3 (128k)", "Media"),
    ("media_wav", "Audio -> WAV", "Media"),
    ("media_flac", "Audio -> FLAC", "Media"),
    ("media_m4a", "Audio -> M4A", "Media"),
    ("media_ogg", "Audio -> OGG", "Media"),
    ("media_opus", "Audio -> OPUS", "Media"),
    ("media_audio_copy", "Ekstrak Audio Asli", "Media"),
    ("media_strip_meta", "Hapus Metadata Media", "Media"),
    ("sub_srt", "Subtitle -> SRT", "Media"),
    ("sub_vtt", "Subtitle -> WebVTT", "Media"),
    ("sub_ass", "Subtitle -> ASS", "Media"),
    ("sub_lrc", "Subtitle -> LRC", "Media"),
    ("sub_txt", "Subtitle -> TXT", "Media"),
    # Arsip & Kirim
    ("archive_extract", "Ekstrak Arsip / ISO", "Arsip"),
    ("zip_pack", "Kompres ZIP", "Arsip"),
    ("sevenz_pack", "Kompres 7Z", "Arsip"),
    ("rar_pack", "Kompres RAR", "Arsip"),
    ("tar_gz_pack", "Kompres TAR.GZ", "Arsip"),
    ("tar_pack", "Kompres TAR", "Arsip"),
    ("filee_connect", "Filee Connect (Kirim QR Wi-Fi)", "Arsip"),
]


def _filter_chapters(cat, chapters, disabled_actions):
    if not disabled_actions:
        return (cat, chapters)
    dis = set(disabled_actions)
    out = []
    for ch in chapters:
        kids = [c for c in ch.get("children", []) if c.get("id") not in dis]
        if kids:
            nc = dict(ch)
            nc["children"] = kids
            nc["sub"] = "{0} Menu".format(len(kids))
            out.append(nc)
    return (cat, out)


def classify_files_chapters(paths, disabled_actions=None, assume_exists=False):
    cat, chapters = _classify_files_chapters_raw(paths, assume_exists=assume_exists)
    return _filter_chapters(cat, chapters, disabled_actions)


def _classify_files_chapters_raw(paths, assume_exists=False):
    """
    Returns (category_label, chapters) where each chapter has 'children' (Sub-Bab actions).
    Clean, spacious Bab -> Sub-Bab navigation.
    """
    if assume_exists:
        valid_dirs = [p for p in paths if p.endswith("/") or p.endswith("\\")]
        valid_files = [p for p in paths if p not in valid_dirs]
    else:
        valid_files = [p for p in paths if os.path.isfile(p)]
        valid_dirs = [p for p in paths if os.path.isdir(p)]
    if not valid_files and not valid_dirs:
        return ("Empty", [])

    # Folders
    if valid_dirs and not valid_files:
        return ("Folders", [
            _chap("chap_compress", "Kompres & Arsip", "#F9E2AF", [
                {"id": "zip_pack", "label": "Kompres ZIP", "sub": "Max ZIP", "color": "#F9E2AF"},
                {"id": "sevenz_pack", "label": "Kompres 7Z", "sub": "Ultra 7Z", "color": "#89B4FA"},
                {"id": "rar_pack", "label": "RAR", "sub": "WinRAR", "color": "#CBA6F7"},
                {"id": "tar_gz_pack", "label": "TAR.GZ", "sub": "Archive", "color": "#A6E3A1"},
                {"id": "tar_pack", "label": "TAR", "sub": "Store", "color": "#94E2D5"},
            ]),
            _chap("chap_tools", "Tools", "#CBA6F7", [
                {"id": "filee_connect", "label": "Kirim QR", "sub": "Wi-Fi LAN", "color": "#74C7EC"},
            ]),
        ])

    if valid_dirs:
        return ("Mixed", [
            _chap("chap_compress", "Kompres & Arsip", "#F9E2AF", [
                {"id": "zip_pack", "label": "Kompres ZIP", "sub": "Max ZIP", "color": "#F9E2AF"},
                {"id": "sevenz_pack", "label": "Kompres 7Z", "sub": "Ultra 7Z", "color": "#89B4FA"},
                {"id": "rar_pack", "label": "RAR", "sub": "WinRAR", "color": "#CBA6F7"},
                {"id": "tar_gz_pack", "label": "TAR.GZ", "sub": "Archive", "color": "#A6E3A1"},
            ]),
            _chap("chap_tools", "Tools", "#CBA6F7", [
                {"id": "filee_connect", "label": "Kirim QR", "sub": "Wi-Fi LAN", "color": "#74C7EC"},
            ]),
        ])

    exts = set(os.path.splitext(p)[1].lower() for p in valid_files)
    count = len(valid_files)

    # 1. PDF
    if exts.issubset(PDF_EXTS):
        pdf_tools = [
            {"id": "tool_pdf_pages", "label": "PDF Edit", "sub": "Pages", "color": "#CBA6F7"},
            {"id": "pdf_split", "label": "Split", "sub": "Pages", "color": "#FAB387"},
            {"id": "pdf_rotate_left", "label": "Rot -90°", "sub": "Lossless", "color": "#89B4FA"},
            {"id": "pdf_rotate_right", "label": "Rot +90°", "sub": "Lossless", "color": "#74C7EC"},
            {"id": "pdf_protect", "label": "Kunci PDF", "sub": "Password", "color": "#F38BA8"},
            {"id": "pdf_unlock", "label": "Buka PDF", "sub": "Unlock", "color": "#A6E3A1"},
            {"id": "pdf_watermark", "label": "Watermark", "sub": "Teks", "color": "#F9E2AF"},
            {"id": "pdf_page_numbers", "label": "Nomor Hal", "sub": "Page #", "color": "#89B4FA"},
            {"id": "tool_pdf_crop", "label": "Crop PDF", "sub": "Visual", "color": "#CBA6F7"},
            {"id": "pdf_long_image", "label": "Long PNG", "sub": "Vertical", "color": "#94E2D5"},
        ]
        if count > 1:
            pdf_tools.insert(0, {"id": "pdf_merge_order", "label": "Merge", "sub": "1 PDF", "color": "#A6E3A1"})

        chapters = [
            _chap("chap_convert", "Convert", "#89B4FA", [
                {"id": "pdf_to_png", "label": "PNG", "sub": "300 DPI", "color": "#A6E3A1"},
                {"id": "pdf_to_jpg", "label": "JPG", "sub": "HQ 98%", "color": "#89B4FA"},
                {"id": "pdf_to_webp", "label": "WEBP", "sub": "300 DPI", "color": "#94E2D5"},
                {"id": "pdf_to_tiff", "label": "TIFF", "sub": "300 DPI", "color": "#74C7EC"},
                {"id": "pdf_to_docx", "label": "DOCX", "sub": "Word HQ", "color": "#74C7EC"},
                {"id": "pdf_to_xlsx", "label": "XLSX", "sub": "Excel", "color": "#A6E3A1"},
                {"id": "pdf_to_pptx", "label": "PPTX", "sub": "Slides", "color": "#FAB387"},
                {"id": "pdf_to_html", "label": "HTML", "sub": "Web", "color": "#94E2D5"},
                {"id": "pdf_to_md", "label": "Markdown", "sub": ".md", "color": "#CBA6F7"},
                {"id": "pdf_to_txt", "label": "TXT", "sub": "Extract", "color": "#F9E2AF"},
                {"id": "pdf_to_cbz", "label": "CBZ", "sub": "Comic", "color": "#FAB387"},
            ]),
            _chap("chap_pdf_tools", "PDF Tools", "#CBA6F7", pdf_tools),
            _chap("chap_compress", "Kompres & Clean", "#F38BA8", [
                {"id": "pdf_compress", "label": "Compress", "sub": "Lossless", "color": "#A6E3A1"},
                {"id": "pdf_compress_custom", "label": "Kompres KB", "sub": "Custom", "color": "#F38BA8"},
                {"id": "pdf_compress_strong", "label": "Kompres+", "sub": "Kecilkan", "color": "#FAB387"},
                {"id": "pdf_repair", "label": "Repair PDF", "sub": "Perbaiki", "color": "#74C7EC"},
                {"id": "strip_metadata", "label": "No Meta", "sub": "Clean", "color": "#94E2D5"},
            ]),
            _archive_chapter(),
        ]
        return ("PDF", chapters)

    # 2. Images (Standard + HEIC + PSD)
    if exts.issubset(ALL_IMAGE_EXTS):
        chapters = [
            _chap("chap_convert", "Convert", "#A6E3A1", [
                {"id": "img_png", "label": "PNG", "sub": "Lossless", "color": "#A6E3A1"},
                {"id": "img_jpg", "label": "JPG", "sub": "HQ 98%", "color": "#89B4FA"},
                {"id": "img_webp", "label": "WEBP", "sub": "HQ 95%", "color": "#94E2D5"},
                {"id": "img_gif", "label": "GIF", "sub": "Image", "color": "#F38BA8"},
                {"id": "img_tiff", "label": "TIFF", "sub": "Lossless", "color": "#74C7EC"},
                {"id": "img_bmp", "label": "BMP", "sub": "Raw", "color": "#F9E2AF"},
                {"id": "img_ico", "label": "ICO", "sub": "Multi-Res", "color": "#FAB387"},
                {"id": "img_icns", "label": "ICNS", "sub": "Mac Icon", "color": "#89B4FA"},
                {"id": "img_trace_svg", "label": "Trace", "sub": "SVG", "color": "#74C7EC"},
            ]),
            _chap("chap_pdf_merge", "PDF & Gabung", "#CBA6F7", [
                {"id": "img_pdf", "label": "Ke PDF", "sub": "Full Res", "color": "#CBA6F7"},
                {"id": "img_merge_pdf_order", "label": "Merge PDF", "sub": "Atur Urutan", "color": "#FAB387"},
                {"id": "img_merge_vertical", "label": "Merge PNG", "sub": "Vertical", "color": "#94E2D5"},
                {"id": "img_merge_jpg", "label": "Merge JPG", "sub": "Vertical", "color": "#89B4FA"},
            ]),
            _chap("chap_edit", "Edit & Sensor", "#89B4FA", [
                {"id": "img_annotate", "label": "Annotate", "sub": "Coret/Teks", "color": "#F9E2AF"},
                {"id": "img_watermark", "label": "Watermark", "sub": "Teks HQ", "color": "#F9E2AF"},
                {"id": "tool_crop", "label": "Crop", "sub": "Visual", "color": "#CBA6F7"},
                {"id": "tool_image_edit", "label": "Edit", "sub": "Resize/Rot", "color": "#89B4FA"},
                {"id": "tool_hide", "label": "Hide/Blur", "sub": "Censor", "color": "#F38BA8"},
                {"id": "img_upscale_2x", "label": "Upscale 2x", "sub": "HD Lanczos", "color": "#A6E3A1"},
                {"id": "img_upscale_4x", "label": "Upscale 4x", "sub": "4K Lanczos", "color": "#94E2D5"},
                {"id": "img_half_size", "label": "50% Size", "sub": "Resize", "color": "#74C7EC"},
                {"id": "img_grayscale", "label": "Gray", "sub": "B&W", "color": "#A6E3A1"},
            ]),
            _chap("chap_compress", "Kompres & Arsip", "#F38BA8", [
                {"id": "img_compress_custom", "label": "Kompres KB", "sub": "Custom", "color": "#F38BA8"},
                {"id": "img_compress_smart", "label": "Kompres", "sub": "Kecilkan", "color": "#FAB387"},
                {"id": "img_jpg_comp", "label": "JPG 70%", "sub": "Compact", "color": "#F9E2AF"},
                {"id": "strip_metadata", "label": "No EXIF", "sub": "Clean", "color": "#94E2D5"},
                {"id": "filee_connect", "label": "Kirim QR", "sub": "Wi-Fi LAN", "color": "#74C7EC"},
                {"id": "zip_pack", "label": "Kompres ZIP", "sub": "Max ZIP", "color": "#F9E2AF"},
                {"id": "sevenz_pack", "label": "Kompres 7Z", "sub": "Ultra 7Z", "color": "#89B4FA"},
                {"id": "rar_pack", "label": "RAR", "sub": "WinRAR", "color": "#CBA6F7"},
            ]),
        ]
        return ("Images", chapters)

    # 3. Vector SVG
    if exts.issubset(SVG_EXTS):
        return ("Vector", [
            _chap("chap_convert", "Convert", "#A6E3A1", [
                {"id": "svg_png", "label": "PNG 4x", "sub": "Ultra AA", "color": "#A6E3A1"},
                {"id": "svg_pdf", "label": "PDF", "sub": "Vector", "color": "#CBA6F7"},
                {"id": "svg_jpg", "label": "JPG 4x", "sub": "HQ 98%", "color": "#89B4FA"},
                {"id": "svg_webp", "label": "WEBP", "sub": "HQ 95%", "color": "#94E2D5"},
                {"id": "svg_ico", "label": "ICO", "sub": "Multi-Res", "color": "#F9E2AF"},
                {"id": "svg_tiff", "label": "TIFF", "sub": "Lossless", "color": "#74C7EC"},
                {"id": "svg_bmp", "label": "BMP", "sub": "Raw", "color": "#FAB387"},
                {"id": "svg_icns", "label": "ICNS", "sub": "Mac Icon", "color": "#89B4FA"},
            ]),
            _archive_chapter(),
        ])

    # 4. Spreadsheets
    if exts.issubset(SHEET_EXTS):
        return ("Spreadsheets", [
            _chap("chap_convert", "Convert", "#A6E3A1", [
                {"id": "office_pdf", "label": "PDF", "sub": "Full HQ", "color": "#F38BA8"},
                {"id": "sheet_xlsx", "label": "XLSX", "sub": "Excel", "color": "#A6E3A1"},
                {"id": "sheet_csv", "label": "CSV", "sub": "UTF-8", "color": "#89B4FA"},
                {"id": "sheet_tsv", "label": "TSV", "sub": "Tab", "color": "#74C7EC"},
                {"id": "sheet_json", "label": "JSON", "sub": "Data", "color": "#94E2D5"},
                {"id": "sheet_html", "label": "HTML", "sub": "Table", "color": "#FAB387"},
                {"id": "sheet_md", "label": "Markdown", "sub": "Table", "color": "#CBA6F7"},
                {"id": "office_ods", "label": "ODS", "sub": "LibreOff", "color": "#A6E3A1"},
            ]),
            _archive_chapter(),
        ])

    # 5. Presentations
    if exts.issubset(PRES_EXTS):
        return ("Presentations", [
            _chap("chap_convert", "Convert", "#FAB387", [
                {"id": "office_pdf", "label": "PDF", "sub": "Full HQ", "color": "#F38BA8"},
                {"id": "office_png", "label": "PNG", "sub": "Slides", "color": "#A6E3A1"},
                {"id": "office_jpg", "label": "JPG", "sub": "Slides", "color": "#89B4FA"},
                {"id": "office_pptx", "label": "PPTX", "sub": "Slides", "color": "#FAB387"},
                {"id": "office_txt", "label": "TXT", "sub": "Extract", "color": "#F9E2AF"},
                {"id": "office_odp", "label": "ODP", "sub": "LibreOff", "color": "#94E2D5"},
            ]),
            _archive_chapter(),
        ])

    # 6. Office Documents
    if exts.issubset(DOC_EXTS):
        return ("Documents", [
            _chap("chap_convert", "Convert", "#89B4FA", [
                {"id": "office_pdf", "label": "PDF", "sub": "Full HQ", "color": "#F38BA8"},
                {"id": "office_docx", "label": "DOCX", "sub": "Word", "color": "#89B4FA"},
                {"id": "office_txt", "label": "TXT", "sub": "UTF-8", "color": "#F9E2AF"},
                {"id": "office_html", "label": "HTML", "sub": "Web", "color": "#94E2D5"},
                {"id": "office_png", "label": "PNG", "sub": "Pages", "color": "#A6E3A1"},
                {"id": "office_md", "label": "Markdown", "sub": ".md", "color": "#CBA6F7"},
                {"id": "office_odt", "label": "ODT", "sub": "LibreOff", "color": "#74C7EC"},
                {"id": "office_rtf", "label": "RTF", "sub": "RichText", "color": "#FAB387"},
            ]),
            _archive_chapter(),
        ])

    # 7. Data
    if exts.issubset(DATA_EXTS):
        return ("Data", [
            _chap("chap_convert", "Convert", "#89B4FA", [
                {"id": "data_json", "label": "JSON", "sub": "Pretty", "color": "#89B4FA"},
                {"id": "data_json_min", "label": "Minify", "sub": "JSON", "color": "#74C7EC"},
                {"id": "data_yaml", "label": "YAML", "sub": ".yaml", "color": "#A6E3A1"},
                {"id": "data_xml", "label": "XML", "sub": "Tree", "color": "#FAB387"},
                {"id": "data_csv", "label": "CSV", "sub": "Table", "color": "#94E2D5"},
                {"id": "data_html", "label": "HTML", "sub": "Table", "color": "#CBA6F7"},
                {"id": "text_to_pdf", "label": "PDF", "sub": "Document", "color": "#F38BA8"},
            ]),
            _archive_chapter(),
        ])

    # 8. Subtitles
    if exts.issubset(SUBTITLE_EXTS):
        return ("Subtitles", [
            _chap("chap_convert", "Convert", "#89B4FA", [
                {"id": "sub_srt", "label": "SRT", "sub": "UTF-8", "color": "#89B4FA"},
                {"id": "sub_vtt", "label": "WebVTT", "sub": ".vtt", "color": "#A6E3A1"},
                {"id": "sub_ass", "label": "ASS", "sub": "Styled", "color": "#CBA6F7"},
                {"id": "sub_txt", "label": "TXT", "sub": "Script", "color": "#F9E2AF"},
                {"id": "sub_lrc", "label": "LRC", "sub": "Lyrics", "color": "#94E2D5"},
            ]),
            _archive_chapter(),
        ])

    # 9. Text & Code
    if exts.issubset(TEXT_EXTS):
        conv_kids = [
            {"id": "text_to_pdf", "label": "PDF", "sub": "Vector", "color": "#F38BA8"},
            {"id": "text_to_html", "label": "HTML", "sub": "Styled", "color": "#94E2D5"},
            {"id": "text_to_utf8", "label": "UTF-8", "sub": "TXT", "color": "#89B4FA"},
            {"id": "text_to_md", "label": "Markdown", "sub": ".md", "color": "#A6E3A1"},
            {"id": "office_docx", "label": "DOCX", "sub": "Word", "color": "#74C7EC"},
        ]
        if count > 1:
            conv_kids.append({"id": "text_merge", "label": "Merge TXT", "sub": "Combine", "color": "#CBA6F7"})
        return ("Text", [
            _chap("chap_convert", "Convert", "#94E2D5", conv_kids),
            _archive_chapter(),
        ])

    # 10. Video
    if exts.issubset(VIDEO_EXTS):
        edit_kids = [
            {"id": "tool_clip", "label": "Cut Clip", "sub": "Trim", "color": "#CBA6F7"},
            {"id": "media_mp4_720", "label": "MP4 720p", "sub": "Resize", "color": "#89B4FA"},
            {"id": "media_comp", "label": "Compress", "sub": "CRF 28", "color": "#FAB387"},
            {"id": "media_mute", "label": "Mute", "sub": "No Audio", "color": "#F38BA8"},
            {"id": "media_strip_meta", "label": "No Meta", "sub": "Clean", "color": "#74C7EC"},
        ]
        if count > 1:
            edit_kids.insert(3, {"id": "media_merge_video", "label": "Merge Vid", "sub": "Concat", "color": "#94E2D5"})
        return ("Video", [
            _chap("chap_convert", "Convert", "#89B4FA", [
                {"id": "media_mp4", "label": "MP4", "sub": "HQ CRF18", "color": "#89B4FA"},
                {"id": "media_remux_mp4", "label": "Remux MP4", "sub": "Lossless", "color": "#74C7EC"},
                {"id": "media_mov", "label": "MOV", "sub": "HQ", "color": "#CBA6F7"},
                {"id": "media_mkv", "label": "MKV", "sub": "Lossless", "color": "#94E2D5"},
                {"id": "media_gif", "label": "GIF", "sub": "PaletteHQ", "color": "#F38BA8"},
                {"id": "media_mp3", "label": "MP3", "sub": "320k", "color": "#A6E3A1"},
                {"id": "media_audio_copy", "label": "Audio Copy", "sub": "Lossless", "color": "#F9E2AF"},
                {"id": "media_frames_png", "label": "Frames", "sub": "PNG", "color": "#A6E3A1"},
            ]),
            _chap("chap_edit", "Edit & Kompres", "#CBA6F7", edit_kids),
            _archive_chapter(),
        ])

    # 11. Audio
    if exts.issubset(AUDIO_EXTS):
        edit_kids = [
            {"id": "tool_clip", "label": "Cut Audio", "sub": "Trim", "color": "#CBA6F7"},
            {"id": "media_mp3_128", "label": "MP3 128k", "sub": "Compact", "color": "#FAB387"},
            {"id": "media_strip_meta", "label": "No Meta", "sub": "Clean", "color": "#F38BA8"},
        ]
        if count > 1:
            edit_kids.insert(2, {"id": "media_merge_audio", "label": "Merge", "sub": "Concat", "color": "#94E2D5"})
        return ("Audio", [
            _chap("chap_convert", "Convert", "#A6E3A1", [
                {"id": "media_mp3", "label": "MP3", "sub": "320k HQ", "color": "#A6E3A1"},
                {"id": "media_wav", "label": "WAV", "sub": "Lossless", "color": "#89B4FA"},
                {"id": "media_flac", "label": "FLAC", "sub": "Lossless", "color": "#94E2D5"},
                {"id": "media_m4a", "label": "M4A", "sub": "320k AAC", "color": "#74C7EC"},
                {"id": "media_ogg", "label": "OGG", "sub": "Vorbis HQ", "color": "#CBA6F7"},
                {"id": "media_opus", "label": "OPUS", "sub": "192k", "color": "#FAB387"},
            ]),
            _chap("chap_edit", "Edit & Kompres", "#CBA6F7", edit_kids),
            _archive_chapter(),
        ])

    # 12. Archives
    if exts.issubset(ARCHIVE_EXTS):
        return ("Archives", [
            _chap("chap_extract", "Ekstrak & Arsip", "#A6E3A1", [
                {"id": "archive_extract", "label": "Extract", "sub": "Unpack", "color": "#A6E3A1"},
                {"id": "zip_pack", "label": "Kompres ZIP", "sub": "Max ZIP", "color": "#F9E2AF"},
                {"id": "sevenz_pack", "label": "Kompres 7Z", "sub": "Ultra 7Z", "color": "#89B4FA"},
                {"id": "rar_pack", "label": "RAR", "sub": "WinRAR", "color": "#CBA6F7"},
                {"id": "tar_gz_pack", "label": "TAR.GZ", "sub": "Archive", "color": "#94E2D5"},
            ]),
            _chap("chap_tools", "Tools", "#CBA6F7", [
                {"id": "filee_connect", "label": "Kirim QR", "sub": "Wi-Fi LAN", "color": "#74C7EC"},
            ]),
        ])

    # 13. Mixed files (including PDF + JPG/PNG combinations)
    chapters = []
    if exts.issubset(ALL_IMAGE_EXTS | SVG_EXTS | PDF_EXTS):
        chapters.append(_chap("chap_combine", "Combine PDF", "#CBA6F7", [
            {"id": "img_merge_pdf_order", "label": "Combine PDF", "sub": "Atur Urutan", "color": "#CBA6F7"},
            {"id": "img_pdf", "label": "Quick PDF", "sub": "Full Res", "color": "#74C7EC"},
        ]))
    chapters.append(_chap("chap_compress", "Kompres & Arsip", "#F9E2AF", [
        {"id": "zip_pack", "label": "Kompres ZIP", "sub": "Max ZIP", "color": "#F9E2AF"},
        {"id": "sevenz_pack", "label": "Kompres 7Z", "sub": "Ultra 7Z", "color": "#89B4FA"},
        {"id": "rar_pack", "label": "RAR", "sub": "WinRAR", "color": "#CBA6F7"},
        {"id": "tar_gz_pack", "label": "TAR.GZ", "sub": "Archive", "color": "#A6E3A1"},
    ]))
    chapters.append(_chap("chap_tools", "Tools", "#74C7EC", [
        {"id": "filee_connect", "label": "Kirim QR", "sub": "Wi-Fi LAN", "color": "#74C7EC"},
    ]))
    return ("Mixed", chapters)


def classify_files_two_sided(paths):
    """
    Backward-compatible adapter returning (category_label, front_actions, back_actions).
    """
    cat, chapters = classify_files_chapters(paths)
    if not chapters:
        return (cat, [], [])
    front = list(chapters[0].get("children", []))
    back = []
    for ch in chapters[1:]:
        back.extend(ch.get("children", []))
    return (cat, front, back)
