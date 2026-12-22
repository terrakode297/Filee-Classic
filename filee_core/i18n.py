# -*- coding: utf-8 -*-
"""
Bilingual UI localization for Filee Classic (Bahasa Indonesia & English).
Strictly Python 3.8 compatible.
"""

STRINGS = {
    "id": {
        "tagline": "Seret, lepas, selesai.",
        "nav_home": "Beranda",
        "nav_general": "Umum",
        "nav_triggers": "Pemicu",
        "nav_toolbar": "Menu Donut",
        "nav_watch": "Folder Pantau",
        "nav_theme": "Tema",
        "nav_engines": "Mesin",
        "nav_about": "Tentang",
        "collapse_tip": "Ciutkan atau Perluas Menu",
        # Home
        "home_drop_title": "Seret file ke sini",
        "home_drop_sub": "Tahan Ctrl saat seret dari Explorer untuk membuka Menu Donut.",
        "home_recent": "Konversi Terkini",
        "home_clear": "Bersihkan",
        "home_empty": "Hasil konversi muncul di sini.",
        "home_no_match": "Tidak ada hasil yang cocok.",
        "home_search": "Cari riwayat konversi...",
        "open_file": "Buka File",
        "open_folder": "Buka Folder",
        # General
        "gen_lang": "Bahasa",
        "gen_autostart": "Jalankan saat Windows dimulai",
        "gen_tray": "Tampilkan di tray sistem",
        "gen_close": "Saat saya menutup jendela",
        "gen_close_tray": "Sembunyikan ke tray",
        "gen_close_exit": "Keluar dari aplikasi",
        "gen_ctx": 'Tampilkan "Convert with Filee" saat klik kanan',
        "gen_ctx_on": '"Convert with Filee" aktif di menu klik kanan.',
        "gen_ctx_off": '"Convert with Filee" belum dipasang.',
        "gen_ctx_rm": "Hapus Menu Klik Kanan",
        "gen_ctx_add": "Pasang Menu Klik Kanan",
        "gen_export_reg": "Ekspor REG",
        "gen_save_loc": "Lokasi simpan bawaan",
        "gen_save_loc_sub": "Hasil disimpan di sini, kecuali Anda memilih folder lain.",
        "gen_same_dir": "Folder sumber",
        "gen_custom_dir": "Folder khusus...",
        "gen_browse": "Pilih...",
        "gen_keep_dates": "Pertahankan tanggal file",
        "gen_keep_dates_sub": "Tanggal file sumber tetap dipertahankan.",
        "gen_overwrite": "Timpa nama yang sama",
        "gen_overwrite_sub": "Aktif: timpa file. Mati: tambah nomor.",
        "gen_open_after": "Buka folder hasil",
        "gen_open_after_sub": "Buka folder setelah konversi selesai.",
        "gen_hist_title": "Riwayat",
        "gen_no_hist": "Jangan simpan riwayat",
        "gen_hist_limit": "Batas riwayat",
        "gen_clear_hist": "Hapus Riwayat",
        "gen_hist_count": "{0} hasil tersimpan",
        "gen_lib_title": "Preset & Pengaturan",
        "gen_export": "Ekspor...",
        "gen_export_sub": "Cadangkan pengaturan dan preset ke JSON.",
        "gen_import": "Impor...",
        "gen_import_sub": "Pulihkan pengaturan dan preset dari JSON.",
        "gen_reset": "Atur Ulang",
        "gen_reset_sub": "Pulihkan pengaturan dan preset bawaan.",
        "gen_folder_title": "Folder pengaturan",
        "gen_folder_sub": "Buka untuk mencadangkan pengaturan atau melihat log.",
        "gen_open": "Buka",
        # Shortcuts
        "trig_sub": "Atur pintasan dan gestur untuk membuka Menu Donut.",
        "trig_add": "Tambah Gestur",
        "trig_status": "Siap",
        "trig_retry": "Muat Ulang",
        "trig_gesture": "Mode gestur",
        "trig_active_in": "Aktif di",
        "trig_mod_keys": "Tombol modifier",
        "trig_mouse_btn": "Tombol mouse",
        "trig_opens_on": "Terbuka di",
        "trig_late_title": "Picu saat seret",
        "trig_late_sub": "Buka Menu Donut saat tombol pengubah ditekan ketika seret.",
        "trig_hold_dur": "Durasi tahan",
        "trig_key": "Tombol",
        "trig_record": "● Rekam",
        "trig_clear": "Hapus",
        "trig_flip_title": "Balik Menu Donut",
        "trig_flip_sub": "Balik sisi atau ganti bab saat menu terbuka.",
        "trig_use_tab": "Gunakan Tab",
        "trig_wheel_flip": "Balik dengan roda mouse",
        "trig_excl_title": "Aplikasi Dikecualikan",
        "trig_excl_ph": "Nama aplikasi, misalnya photoshop.exe",
        "trig_excl_add": "Tambah Aplikasi",
        "trig_excl_del": "Hapus Pilihan",
        "trig_excl_sub": "Pintasan mati saat aplikasi terpilih aktif.",
        "trig_act_title": "Pintasan Buka",
        "trig_act_sub": "Buka Menu Donut untuk file terpilih.",
        "trig_rec_title": "Rekam Pintasan",
        "trig_rec_sub": "Tekan tombol atau kombinasi pintasan.",
        "trig_rec_mod_title": "Rekam Tombol",
        "trig_rec_mod_sub": "Tekan Ctrl, Alt, Shift, atau Win.",
        "trig_drag_opt": "Tombol + seret file",
        "trig_hold_opt": "Tahan tombol pengubah",
        "trig_scope_exp": "File Explorer & Desktop",
        "trig_scope_any": "Di mana saja",
        "trig_face_front": "Sisi Depan",
        "trig_face_back": "Sisi Belakang",
        "trig_drag_hint": "Pakai tombol berbeda untuk tiap sisi.",
        "trig_kb_hint": "Tekan pintasan saat file dipilih di Explorer atau Desktop.",
        "trig_reset_tip": "Atur ulang (Ctrl)",
        "saved_pill": "Perubahan disimpan",
        "th_preview_anim": "Animasi pratinjau",
        "trig_drag_title": "Gestur Seret",
        "trig_drag_sub": "Buka Menu Donut saat seret atau tahan file.",
        "trig_flip_key_lbl": "Tombol pembalik:",
        "trig_conflict_warn": "Pintasan sama dengan tombol seret. Ubah salah satunya.",
        # Toolbar Donut dialog & categories
        "tb_dlg_title": "Tampilan Menu Donut",
        "tb_dlg_look": "Ukuran & Tampilan",
        "tb_dlg_radius": "Ukuran Donut (Radius Luar):",
        "tb_dlg_hole": "Ukuran Lubang Tengah:",
        "tb_dlg_opacity": "Opasitas Irisan Donut:",
        "tb_dlg_captions": "Tampilkan keterangan kecil di bawah nama aksi",
        "tb_dlg_badge": "Tampilkan ikon proses",
        "tb_dlg_badge_sub": "Nonaktif: ikon hanya tampil saat proses berjalan.",
        "tb_dlg_qual": "Kualitas Konversi",
        "tb_dlg_lossless": "Jaga kualitas asli",
        "tb_dlg_dpi": "Resolusi Render PDF -> Gambar:",
        "tb_dlg_jpgq": "Kualitas JPG Standar:",
        "tb_dlg_crf": "FFmpeg Video CRF:",
        "tb_dlg_sub444": "Chroma Subsampling 4:4:4",
        "tb_dlg_done": "Selesai",
        "tb_preset_tip": "{0} ({1}) — Klik untuk tampilkan atau sembunyikan.",
        "cat_all": "Semua",
        "cat_img": "Gambar",
        "cat_pdf": "PDF",
        "cat_doc": "Dokumen",
        "cat_media": "Media",
        "cat_arc": "Arsip",
        "prof_img": "Gambar",
        "prof_pdf": "PDF",
        "prof_doc": "Dokumen",
        "prof_sheet": "Spreadsheet",
        "prof_pres": "Presentasi",
        "prof_text": "Teks & Markdown",
        "prof_data": "Data",
        "prof_video": "Video",
        "prof_audio": "Audio",
        "prof_sub": "Subtitle",
        "prof_svg": "Vektor SVG",
        "prof_arc": "Arsip",
        "wf_action_prefix": "Aksi: ",
        "wf_add_title": "Tambah Folder",
        "wf_action_lbl": "Aksi Otomatis:",
        "gen_outdir_ph": "Contoh: D:\\Hasil_Filee",
        "msg_file_missing": "File hasil tidak ditemukan. Periksa foldernya.",
        "msg_reg_ok": "File .REG berhasil dibuat di:\n",
        "msg_preset_ok": "Preset Menu Donut disimpan.",
        "msg_export_ok": "Pengaturan berhasil diekspor ke:\n",
        "msg_import_ok": "Pengaturan diimpor.",
        "msg_reset_q": "Pulihkan semua pengaturan bawaan?",
        "msg_reset_ok": "Pengaturan dipulihkan.",
        "msg_saved_ok": "Pengaturan disimpan dan aktif.",
        "dlg_export_title": "Ekspor Pengaturan",
        "dlg_import_title": "Impor Pengaturan",
        "dlg_reset_title": "Reset Pengaturan",
        "dlg_qr_pick": "Pilih File untuk QR",
        # Toolbar Donut
        "tb_col1": "1. Pilih profil",
        "tb_col2": "2. Atur preset",
        "tb_col3": "Preset tersedia",
        "tb_search_prof": "Cari profil...",
        "tb_search_preset": "Cari preset...",
        "tb_front": "Depan",
        "tb_back": "Belakang",
        "tb_flip_hint": "Balik menu: Tab atau roda mouse",
        "tb_edit_size": "Edit Tampilan",
        "tb_name": "Nama",
        "tb_exts": "Ekstensi File",
        "tb_btn_preset": "Atur Preset",
        "tb_btn_qr": "Kirim via QR",
        # Watch Folders
        "wf_sub": "File baru di folder ini diproses otomatis saat Filee berjalan.",
        "wf_add": "Tambah Folder",
        "wf_empty": "Belum ada folder pantau.",
        "wf_remove": "Hapus",
        "wf_ext_lbl": "Filter Format (opsional):",
        "wf_ext_ph": "Contoh: *.jpg; *.png; *.pdf",
        "wf_ext_prefix": "Filter: ",
        "wf_ext_all": "Semua format",
        "wf_paused": "Dijeda",
        "wf_active": "Aktif",
        "msg_import_invalid": "File pengaturan tidak valid. Pilih file JSON lain.",
        "msg_import_ext_q": "File ini berisi lokasi mesin eksternal:\n\n{0}\n\nPercayai dan gunakan lokasi ini?",
        "msg_import_warn_note": "\n\n{0} pengaturan tidak dikenal atau di luar batas dilewati.",
        "storage_warn_title": "Folder Portabel Terkunci",
        # Theme
        "th_style": "Gaya tema",
        "th_appearance": "Mode tampilan",
        "th_light": "Terang",
        "th_dark": "Gelap",
        "th_accent": "Warna aksen",
        "th_vibrant": "Warna cerah",
        "th_custom": "Kustom",
        "th_pastel": "Preset pastel",
        "th_softness": "Kelembutan sudut",
        "th_opacity": "Opasitas toolbar donut",
        "th_ring": "Cincin progres",
        "th_ring_sub": "Atur animasi progres saat konversi berjalan.",
        "th_preview": "Pratinjau",
        "th_save": "Simpan",
        "th_cancel": "Batal",
        "th_display": "Tampilan",
        "th_reduce_anim": "Kurangi animasi",
        "th_reduce_anim_sub": "Kurangi gerak halaman, menu, dan panel.",
        "th_win_size": "Ukuran tampilan",
        "th_win_size_sub": "Ubah skala teks dan tombol aplikasi.",
        "th_reset": "Reset",
        # Engines
        "eng_title": "Mesin Konversi",
        "eng_sub": "Filee memilih mesin lokal sesuai format.",
        "eng_recheck": "Periksa ulang",
        "eng_opt_title": "Mesin opsional",
        "eng_opt_sub": "Pasang mesin lokal untuk format tambahan.",
        "eng_all_title": "Mesin Bawaan",
        "eng_all_sub": "Mesin yang sudah tersedia di Filee.",
        "eng_ready": "Siap",
        "eng_not_inst": "Belum Ada",
        "eng_use_copy": "Pilih lokasi...",
        # About
        "about_title": "Tentang Filee Classic",
        "about_tagline": "Seret, lepas, selesai. Konversi file secara lokal.",
        "about_desc": "Konversi PDF, dokumen, gambar, media, dan arsip.\nMenu Donut dua sisi, folder pantau, dan berbagi via QR.",
        "about_info": "Info Aplikasi",
        "about_target_k": "Target Sistem:",
        "about_target_v": "Windows 7 SP1 (64-bit) & Windows Modern",
        "about_mode_k": "Mode Kerja:",
        "about_mode_v": "Lokal • Kualitas Asli",
        "about_feat_k": "Fitur Utama:",
        "about_feat_v": "Menu Donut, PDF, dokumen, gambar, media, arsip, folder pantau, QR",
        "about_update_check": "Periksa Pembaruan",
        "about_update_checking": "Memeriksa...",
        "about_update_ready": "Versi terbaru: {0}",
        "about_update_current": "Filee sudah versi terbaru.",
        "about_update_error": "Pembaruan gagal diperiksa: {0}",
        "about_update_repo_title": "Repo Pembaruan",
        "about_update_repo_prompt": "Masukkan repo GitHub rilis Filee (format pemilik/nama-repo).",
        "about_update_available_title": "Pembaruan Tersedia",
        "about_update_available": "Versi {0} tersedia. Buka unduhan setup sekarang?",
        "about_update_download": "Unduh",
        "about_update_no_asset": "Versi {0} tersedia, tetapi file setup belum dipasang di GitHub Releases.",
    },
    "en": {
        "tagline": "Drag, drop, converted.",
        "nav_home": "Home",
        "nav_general": "General",
        "nav_triggers": "Shortcuts",
        "nav_toolbar": "Donut menu",
        "nav_watch": "Watch folders",
        "nav_theme": "Theme",
        "nav_engines": "Engines",
        "nav_about": "About",
        "collapse_tip": "Collapse / Expand Menu",
        # Home
        "home_drop_title": "Drop files here",
        "home_drop_sub": "Hold Ctrl while dragging from Explorer to open the Donut Menu.",
        "home_recent": "Recent conversions",
        "home_clear": "Clear",
        "home_empty": "Converted files appear here.",
        "home_no_match": "No matching conversions.",
        "home_search": "Search recent conversions...",
        "open_file": "Open file",
        "open_folder": "Open folder",
        # General
        "gen_lang": "Language",
        "gen_autostart": "Start with Windows",
        "gen_tray": "Show in system tray",
        "gen_close": "When I close the window",
        "gen_close_tray": "Minimize to tray",
        "gen_close_exit": "Exit application",
        "gen_ctx": 'Show "Convert with Filee" on right-click',
        "gen_ctx_on": '"Convert with Filee" is active on right-click.',
        "gen_ctx_off": '"Convert with Filee" is not installed.',
        "gen_ctx_rm": "Remove Right-Click Menu",
        "gen_ctx_add": "Add Right-Click Menu",
        "gen_export_reg": "Export REG",
        "gen_save_loc": "Default save location",
        "gen_save_loc_sub": "Results save here unless you choose another folder.",
        "gen_same_dir": "Source folder",
        "gen_custom_dir": "Custom folder...",
        "gen_browse": "Browse...",
        "gen_keep_dates": "Keep file dates",
        "gen_keep_dates_sub": "Keep the source file dates.",
        "gen_overwrite": "Overwrite same name",
        "gen_overwrite_sub": "On: overwrite. Off: add a number.",
        "gen_open_after": "Open output folder",
        "gen_open_after_sub": "Open the folder when conversion finishes.",
        "gen_hist_title": "History",
        "gen_no_hist": "Don't save history",
        "gen_hist_limit": "History limit",
        "gen_clear_hist": "Clear History",
        "gen_hist_count": "{0} saved",
        "gen_lib_title": "Presets & Settings",
        "gen_export": "Export...",
        "gen_export_sub": "Back up presets and settings to JSON.",
        "gen_import": "Import...",
        "gen_import_sub": "Restore presets and settings from JSON.",
        "gen_reset": "Reset",
        "gen_reset_sub": "Restore built-in settings and presets.",
        "gen_folder_title": "Settings folder",
        "gen_folder_sub": "Open to back up settings or view logs.",
        "gen_open": "Open",
        # Shortcuts
        "trig_sub": "Set shortcuts and gestures for the Donut Menu.",
        "trig_add": "Add Gesture",
        "trig_status": "Ready",
        "trig_retry": "Reload",
        "trig_gesture": "Gesture mode",
        "trig_active_in": "Active in",
        "trig_mod_keys": "Modifier keys",
        "trig_mouse_btn": "Mouse button",
        "trig_opens_on": "Opens on",
        "trig_late_title": "Trigger while dragging",
        "trig_late_sub": "Open the Donut Menu when a modifier is pressed during a drag.",
        "trig_hold_dur": "Hold duration",
        "trig_key": "Key",
        "trig_record": "● Record",
        "trig_clear": "Clear",
        "trig_flip_title": "Flip Donut Menu",
        "trig_flip_sub": "Flip faces or change chapters while the menu is open.",
        "trig_use_tab": "Use Tab",
        "trig_wheel_flip": "Flip with mouse wheel",
        "trig_excl_title": "Excluded Apps",
        "trig_excl_ph": "App name, e.g. photoshop.exe",
        "trig_excl_add": "Add App",
        "trig_excl_del": "Remove Selection",
        "trig_excl_sub": "Shortcuts pause while a listed app is active.",
        "trig_act_title": "Open Shortcut",
        "trig_act_sub": "Open the Donut Menu for selected files.",
        "trig_rec_title": "Record Shortcut",
        "trig_rec_sub": "Press a key or key combination.",
        "trig_rec_mod_title": "Record Keys",
        "trig_rec_mod_sub": "Press Ctrl, Alt, Shift, or Win.",
        "trig_drag_opt": "Key + drag files",
        "trig_hold_opt": "Hold modifier",
        "trig_scope_exp": "File Explorer & Desktop",
        "trig_scope_any": "Anywhere",
        "trig_face_front": "Front Face",
        "trig_face_back": "Back Face",
        "trig_drag_hint": "Use a different key for each face.",
        "trig_kb_hint": "Press the shortcut while files are selected.",
        "trig_reset_tip": "Reset (Ctrl)",
        "saved_pill": "Changes saved",
        "th_preview_anim": "Preview animation",
        "trig_drag_title": "Drag Gesture",
        "trig_drag_sub": "Open the Donut Menu while dragging or holding files.",
        "trig_flip_key_lbl": "Flip key:",
        "trig_conflict_warn": "Shortcut matches the drag key. Change one of them.",
        # Toolbar Donut dialog & categories
        "tb_dlg_title": "Donut Menu Appearance",
        "tb_dlg_look": "Size & Appearance",
        "tb_dlg_radius": "Donut Size (Outer Radius):",
        "tb_dlg_hole": "Center Hole Size:",
        "tb_dlg_opacity": "Donut Slice Opacity:",
        "tb_dlg_captions": "Show short caption under each action",
        "tb_dlg_badge": "Show progress icon",
        "tb_dlg_badge_sub": "Off: show the icon only while processing.",
        "tb_dlg_qual": "Conversion Quality",
        "tb_dlg_lossless": "Keep original quality",
        "tb_dlg_dpi": "PDF -> Image Render Resolution:",
        "tb_dlg_jpgq": "Default JPG Quality:",
        "tb_dlg_crf": "FFmpeg Video CRF:",
        "tb_dlg_sub444": "Chroma Subsampling 4:4:4",
        "tb_dlg_done": "Done",
        "tb_preset_tip": "{0} ({1}) — Click to show or hide.",
        "cat_all": "All",
        "cat_img": "Images",
        "cat_pdf": "PDF",
        "cat_doc": "Documents",
        "cat_media": "Media",
        "cat_arc": "Archives",
        "prof_img": "Images",
        "prof_pdf": "PDF",
        "prof_doc": "Documents",
        "prof_sheet": "Spreadsheets",
        "prof_pres": "Presentations",
        "prof_text": "Text & Markdown",
        "prof_data": "Data",
        "prof_video": "Video",
        "prof_audio": "Audio",
        "prof_sub": "Subtitles",
        "prof_svg": "Vector SVG",
        "prof_arc": "Archives",
        "wf_action_prefix": "Action: ",
        "wf_add_title": "Add Folder",
        "wf_action_lbl": "Auto-convert action:",
        "gen_outdir_ph": "Example: D:\\Filee_Output",
        "msg_file_missing": "Output file not found. Check its folder.",
        "msg_reg_ok": ".REG file created at:\n",
        "msg_preset_ok": "Donut Menu presets saved.",
        "msg_export_ok": "Settings exported to:\n",
        "msg_import_ok": "Settings imported.",
        "msg_reset_q": "Restore all default settings?",
        "msg_reset_ok": "Settings restored.",
        "msg_saved_ok": "Settings saved and applied.",
        "dlg_export_title": "Export Settings",
        "dlg_import_title": "Import Settings",
        "dlg_reset_title": "Reset Settings",
        "dlg_qr_pick": "Select Files for QR",
        # Toolbar Donut
        "tb_col1": "1. Choose a profile",
        "tb_col2": "2. Arrange presets",
        "tb_col3": "Available presets",
        "tb_search_prof": "Search profiles...",
        "tb_search_preset": "Search presets...",
        "tb_front": "Front",
        "tb_back": "Back",
        "tb_flip_hint": "Flip menu: Tab or mouse wheel",
        "tb_edit_size": "Edit Appearance",
        "tb_name": "Name",
        "tb_exts": "File Extensions",
        "tb_btn_preset": "Presets",
        "tb_btn_qr": "Share via QR",
        # Watch Folders
        "wf_sub": "New files in these folders are processed while Filee is running.",
        "wf_add": "Add Folder",
        "wf_empty": "No watched folders.",
        "wf_remove": "Remove",
        "wf_ext_lbl": "Format Filter (optional):",
        "wf_ext_ph": "Example: *.jpg; *.png; *.pdf",
        "wf_ext_prefix": "Filter: ",
        "wf_ext_all": "All formats",
        "wf_paused": "Paused",
        "wf_active": "Active",
        "msg_import_invalid": "Invalid settings file. Choose another JSON file.",
        "msg_import_ext_q": "This file contains external engine paths:\n\n{0}\n\nTrust and use these paths?",
        "msg_import_warn_note": "\n\nSkipped {0} unknown or out-of-range setting(s).",
        "storage_warn_title": "Portable Folder Locked",
        # Theme
        "th_style": "Theme style",
        "th_appearance": "Appearance",
        "th_light": "Light",
        "th_dark": "Dark",
        "th_accent": "Accent colour",
        "th_vibrant": "Vibrant swatches",
        "th_custom": "Custom",
        "th_pastel": "Pastel presets",
        "th_softness": "Softness",
        "th_opacity": "Donut toolbar opacity",
        "th_ring": "Progress ring",
        "th_ring_sub": "Set the progress animation during conversion.",
        "th_preview": "Preview",
        "th_save": "Save",
        "th_cancel": "Cancel",
        "th_display": "Display",
        "th_reduce_anim": "Reduce animations",
        "th_reduce_anim_sub": "Reduce motion in pages, menu, and sidebar.",
        "th_win_size": "Window size",
        "th_win_size_sub": "Resize text and controls across the app.",
        "th_reset": "Reset",
        # Engines
        "eng_title": "Conversion engines",
        "eng_sub": "Filee selects a local engine for each format.",
        "eng_recheck": "Check again",
        "eng_opt_title": "Optional engines",
        "eng_opt_sub": "Add local tools for more file formats.",
        "eng_all_title": "Built-in Engines",
        "eng_all_sub": "Engines included with Filee.",
        "eng_ready": "Ready",
        "eng_not_inst": "Unavailable",
        "eng_use_copy": "Use my copy...",
        # About
        "about_title": "About Filee Classic",
        "about_tagline": "Drag, drop, done. Convert files locally.",
        "about_desc": "Convert PDFs, documents, images, media, and archives.\nTwo-sided Donut Menu, watched folders, and QR sharing.",
        "about_info": "App Info",
        "about_target_k": "Target System:",
        "about_target_v": "Windows 7 SP1 (64-bit) & Modern Windows",
        "about_mode_k": "Mode:",
        "about_mode_v": "Local • Original Quality",
        "about_feat_k": "Core Features:",
        "about_feat_v": "Donut Menu, PDF, documents, images, media, archives, watched folders, QR",
        "about_update_check": "Check for Updates",
        "about_update_checking": "Checking...",
        "about_update_ready": "Latest version: {0}",
        "about_update_current": "Filee is up to date.",
        "about_update_error": "Update check failed: {0}",
        "about_update_repo_title": "Update Repository",
        "about_update_repo_prompt": "Enter Filee's GitHub release repository (owner/repository).",
        "about_update_available_title": "Update Available",
        "about_update_available": "Version {0} is available. Open the setup download now?",
        "about_update_download": "Download",
        "about_update_no_asset": "Version {0} is available, but no setup file is attached to GitHub Releases.",
    },
}

# English labels used by tool dialogs and status widgets that predate the
# keyed application strings above. Keep this table UI-only: file formats,
# codec names, paths and user-entered values are intentionally left untouched.
UI_EN = {
    "Gambar": "Images", "Dokumen": "Documents", "Spreadsheet": "Spreadsheets", "Presentasi": "Presentations", "Teks & Markdown": "Text & Markdown", "Data": "Data", "Video": "Video", "Audio": "Audio", "Subtitle": "Subtitles", "Vektor SVG": "SVG Vector", "Arsip": "Archive", "PDF Tools": "PDF Tools", "Edit Gambar": "Image Editing", "Kompres": "Compression", "Office": "Office", "Berbagi": "Sharing", "Tools": "Tools", "Kelola File": "File Tools",
    "Gambar ke PNG": "Image to PNG", "Gambar ke JPG": "Image to JPG", "Gambar ke WEBP": "Image to WEBP", "Gambar ke GIF": "Image to GIF", "Gambar ke TIFF": "Image to TIFF", "Gambar ke BMP": "Image to BMP", "Gambar ke ICO": "Image to ICO", "Gambar ke ICNS": "Image to ICNS", "Gambar ke PDF": "Image to PDF", "PDF ke PNG": "PDF to PNG", "PDF ke JPG": "PDF to JPG", "PDF ke WEBP": "PDF to WEBP", "PDF ke TIFF": "PDF to TIFF", "PDF ke DOCX": "PDF to DOCX", "PDF ke XLSX": "PDF to XLSX", "PDF ke PPTX": "PDF to PPTX", "PDF ke HTML": "PDF to HTML", "PDF ke Markdown": "PDF to Markdown", "PDF ke TXT": "PDF to TXT", "PDF ke CBZ": "PDF to CBZ", "Ekstrak Gambar": "Extract Images", "Gambar Panjang": "Long Image", "Edit Halaman": "Edit Pages", "Pisah PDF": "Split PDF", "Gabung PDF": "Merge PDF", "Putar Kiri": "Rotate Left", "Putar Kanan": "Rotate Right", "Kunci PDF": "Protect PDF", "Buka PDF": "Unlock PDF", "Tanda Air": "Watermark", "Nomor Halaman": "Page Numbers", "Potong PDF": "Crop PDF", "Perbaiki PDF": "Repair PDF", "Kompres PDF": "Compress PDF", "Kompres Kecil": "Small PDF", "Target PDF": "PDF Size Target", "Potong Gambar": "Crop Image", "Anotasi": "Annotate", "Edit Gambar": "Edit Image", "Sensor Gambar": "Redact Image", "Hitam Putih": "Grayscale", "Ukuran 50%": "Half Size", "Perbesar 2x": "Upscale 2x", "Perbesar 4x": "Upscale 4x", "Kompres JPG": "Compress JPG", "Kompres Gambar": "Compress Image", "Target Gambar": "Image Size Target", "Hapus Metadata": "Remove Metadata", "Bersihkan UTF-8": "Clean UTF-8", "Kompres Video": "Compress Video", "Bisukan Video": "Mute Video", "Ekstrak Frame": "Extract Frames", "Potong Klip": "Trim Clip", "Ekstrak Audio": "Extract Audio", "Ekstrak Arsip": "Extract Archive", "Kompres ZIP": "Create ZIP", "Kompres 7Z": "Create 7Z", "Kompres RAR": "Create RAR", "Cek Integritas": "Check Integrity", "Ganti Nama": "Rename Files", "Teks ke PDF": "Text to PDF", "Teks ke HTML": "Text to HTML", "Teks ke Markdown": "Text to Markdown", "JSON Ringkas": "Minify JSON", "Salin Audio": "Copy Audio", "Kirim via QR": "Share via QR", "Ukuran Penuh": "Full Size", "Kualitas Tinggi": "High Quality", "Pratinjau": "Preview", "Asli": "Original", "Cek File": "Check Files", "SHA-256": "SHA-256", "Batch + Pratinjau": "Batch Preview", "Audio ke MP3": "Audio to MP3", "Audio ke WAV": "Audio to WAV", "Audio ke FLAC": "Audio to FLAC", "Audio ke M4A": "Audio to M4A", "Audio ke OGG": "Audio to OGG", "Audio ke OPUS": "Audio to OPUS", "Subtitle ke SRT": "Subtitle to SRT", "Subtitle ke VTT": "Subtitle to VTT", "Subtitle ke ASS": "Subtitle to ASS", "Subtitle ke LRC": "Subtitle to LRC", "Subtitle ke TXT": "Subtitle to TXT",
    "Mode:": "Mode:", "Rasio:": "Aspect ratio:", "Ukuran kustom:": "Custom size:",
    "Crop Gambar": "Crop Image", "Edit Gambar": "Edit Image", "Hide / Blur Area Sensitif": "Hide / Blur Sensitive Area", "Atur & Edit Halaman PDF (Lossless)": "Edit PDF Pages (Lossless)", "Split / Pisah Halaman PDF": "Split PDF Pages", "Atur Urutan & Nama Hasil Penggabungan": "Arrange Merge Order and Output Names", "Potong Klip (Cut Clip)": "Trim Clip", "Ganti Nama": "Rename Files", "Kompres Target Ukuran": "Compress to Target Size", "Laporan Kompresi": "Compression Report", "Arsip Dilindungi Password": "Password-Protected Archive", "Pratinjau Batch": "Batch Preview", "Annotate — Coret & Tandai Gambar": "Annotate Image", "Filee Connect (QR Wi-Fi Lokal)": "Filee Connect (Local Wi-Fi QR)", "Preset Editor Donut Menu": "Donut Menu Presets", "Tambah Watermark Teks": "Add Text Watermark", "Beri Nomor Halaman PDF": "Add PDF Page Numbers", "Crop / Potong Margin PDF (Lossless)": "Crop PDF Margins (Lossless)", "Kunci PDF dengan Password": "Protect PDF with Password", "Buka Password PDF (Unlock)": "Unlock PDF",
    "Terapkan ukuran": "Apply size", "Terapkan ukuran kustom. Pada mode perspektif, ukuran ini berlaku untuk hasil lurus.": "Apply the custom size to the straightened result in perspective mode.",
    "Atur ulang": "Reset", "Tarik kotak untuk memilih area.": "Drag a box to select an area.",
    "Bandingkan": "Compare", "Bandingkan sebelum dan sesudah": "Compare before and after", "Tampilkan gambar asli dan hasil edit berdampingan.": "Show the original and edited images side by side.",
    "Perkecil pratinjau (Ctrl+scroll ke bawah)": "Zoom out (Ctrl+mouse wheel down)", "Zoom pratinjau 25%–400%; tidak mengubah ukuran ekspor": "Preview zoom 25%–400%; export size is unchanged", "Perbesar pratinjau (Ctrl+scroll ke atas)": "Zoom in (Ctrl+mouse wheel up)", "Pas ke area pratinjau": "Fit preview",
    "Skala:": "Scale:", "Rotasi:": "Rotation:", "Balik horizontal": "Flip horizontal", "Balik vertikal": "Flip vertical", "Kecerahan:": "Brightness:", "Kontras:": "Contrast:", "Saturasi:": "Saturation:", "Ketajaman:": "Sharpness:", "Hitam putih": "Grayscale", "Trim transparan": "Trim transparency", "Pangkas tepi gambar yang sepenuhnya transparan.": "Trim fully transparent image edges.",
    "Urungkan": "Undo", "Ulangi": "Redo", "Batalkan perubahan edit terakhir (Ctrl+Z)": "Undo the last edit (Ctrl+Z)", "Ulangi perubahan edit terakhir (Ctrl+Y)": "Redo the last edit (Ctrl+Y)", "Mode Sensor:": "Redaction mode:", "Urungkan area": "Undo area",
    "Pratinjau Halaman": "Page preview", "Rentang Halaman Dipilih": "Selected page range", "Contoh: 1-3, 5, 8-10 (kosong = semua)": "Example: 1-3, 5, 8-10 (blank = all)", "Mode Pemisahan": "Split mode", "Kelompok halaman (pisahkan dengan ;)": "Page groups (separate with ;)", "Contoh: 1-3;4-6;7-akhir": "Example: 1-3;4-6;7-end", "Ukuran kelompok": "Group size", "Tingkat bookmark awal bab": "Starting bookmark level", "Naik": "Move up", "Turun": "Move down", "Urutkan A-Z": "Sort A–Z",
    "Salin stream tanpa ubah kualitas": "Copy stream without quality loss", "Mulai (HH:MM:SS):": "Start (HH:MM:SS):", "Selesai (HH:MM:SS):": "End (HH:MM:SS):", "Tambah Nomor Urut": "Add numbering", "Tambahkan _001, _002, dan seterusnya.": "Add _001, _002, and so on.", "Awalan:": "Prefix:", "Akhiran:": "Suffix:", "Cari Teks:": "Find text:", "Ganti Dengan:": "Replace with:", "Pilih file atau folder.": "Select files or a folder.", "Menyiapkan...": "Preparing...", "Batalkan": "Cancel", "Membatalkan dan memulihkan nama...": "Cancelling and restoring names...",
    "Target Maksimal:": "Maximum size:", "Preset Cepat:": "Quick presets:", "Prioritas Kualitas": "Quality first", "Prioritas Ukuran": "Smallest size", "Strategi:": "Strategy:", "Preset strategi dan kualitas minimum; masih bisa disesuaikan manual.": "Choose a strategy and minimum quality. Adjust them as needed.", "Profil:": "Profile:", "Kualitas Minimum:": "Minimum quality:", "Izinkan halaman PDF diubah menjadi gambar": "Allow PDF pages to be converted to images", "PDF bisa menjadi gambar; teks hasil tidak bisa dicari atau dipilih.": "PDF pages may become images; their text will not be searchable or selectable.", "PDF diubah menjadi gambar; teks hasil tidak dapat dicari atau dipilih.": "PDF pages were converted to images; their text is not searchable or selectable.", "Buka Hasil": "Open result", "Salin Lokasi": "Copy location", "Salin path lengkap file hasil yang dipilih.": "Copy the full path of the selected output file.", "Kompres Lagi": "Compress again", "Kualitas atau resolusi dapat turun.": "Quality or resolution may decrease.", "Selesai": "Done",
    "RAR perlu WinRAR. Pilih Rar.exe di menu Mesin atau gunakan ZIP/7z.": "RAR requires WinRAR. Select Rar.exe under Engines, or use ZIP/7z.", "Satu Arsip": "Single archive", "Arsip Terpisah": "Separate archives", "▸  Opsi Lanjutan": "▸ Advanced options", "Atur volume, password, level, dan uji arsip.": "Set volumes, password, compression level, and archive test.", "Pecah Volume (Split):": "Split volume:", "Ukuran Kustom:": "Custom size:", "Kosong = tanpa password (AES-256)": "Blank = no password (AES-256)", "Konfirmasi password": "Confirm password", "Lihat": "Show", "Password (AES-256):": "Password (AES-256):", "Explorer tidak mendukung ZIP AES-256. Gunakan Filee, 7-Zip, atau WinRAR.": "Explorer does not support AES-256 ZIP. Use Filee, 7-Zip, or WinRAR.", "WinRAR GUI tidak mendukung password otomatis. Pilih Rar.exe di menu Mesin.": "WinRAR GUI does not support automatic passwords. Select Rar.exe under Engines.", "Level Kompresi:": "Compression level:", "Pertahankan struktur folder (anti-benturan otomatis)": "Keep folder structure (automatic collision handling)", "Ratakan semua file ke root arsip": "Place all files in the archive root", "Struktur Folder:": "Folder structure:", "Uji integritas arsip secara otomatis setelah selesai dibuat": "Test archive integrity after creation", "Catatan: 7za.exe / 7z.exe tidak ditemukan; split volume dan AES-256 tidak tersedia.": "Note: 7za.exe / 7z.exe not found; volume splitting and AES-256 are unavailable.", "Masukkan password arsip...": "Enter archive password...", "Password:": "Password:", "Tampilkan karakter password": "Show password", "Saya setuju file hasil yang sudah ada dapat diganti.": "I agree that existing output files may be replaced.", "Perbarui": "Update", "Sumber berubah. Pratinjau diperbarui.": "Source changed. Preview updated.",
    "Warna:": "Color:", "Ubah ukuran teks atau garis objek.": "Change the text or line size.", "Ukuran:": "Size:", "Edit teks": "Edit text", "Hapus": "Delete", "Buka Proyek": "Open project", "Simpan Proyek": "Save project", "Salin Link": "Copy link", "Token Baru": "New token", "Buat token sesi acak baru (link lama langsung tidak berlaku)": "Create a new session token. The old link will stop working.", "PIN Opsional:": "Optional PIN:", "Kosong = tanpa PIN (4-6 digit)": "Blank = no PIN (4–6 digits)", "IP LAN Saja": "Local network only", "Semua Antarmuka": "All network interfaces", "Tutup Server": "Stop server", "Server berhenti setelah 15 menit tidak aktif.": "The server stops after 15 minutes of inactivity.", "Tutup dialog atau pilih jaringan untuk mulai lagi.": "Close this dialog or choose a network to start again.",
    "Centang Semua": "Select all", "Ulangi password...": "Re-enter password...", "Konfirmasi:": "Confirm:", "Izinkan Cetak": "Allow printing", "Izinkan Salin": "Allow copying", "Teks Watermark:": "Watermark text:", "Posisi:": "Position:", "Warna Teks:": "Text color:", "Transparansi:": "Opacity:", "Ukuran Huruf:": "Font size:", "Format Nomor:": "Number format:", "Mulai di Halaman ke-:": "Start on page:", "Nomor Awal:": "Starting number:", "← Sebelumnya": "← Previous", "Berikutnya →": "Next →", "Terapkan crop ke semua halaman": "Apply crop to all pages",
    "Atur Penamaan File Hasil (Watch Folder)": "Set output names (Watch Folder)", "Atur Penamaan File Hasil": "Set output names", "Atur pola nama dan langkah otomatis untuk folder pantau.": "Set naming rules and automatic steps for watched folders.", "Resep Siap Pakai (Klik 2x / + untuk tambah)": "Ready-made rules (double-click or + to add)", "Tambahkan resep ini": "Add this rule", "Pola Nama Dasar (Opsional, kosong = nama file asli)": "Base name pattern (optional; blank keeps the original name)", "Contoh: {name}_{date} atau kosongkan untuk nama asli": "Example: {name}_{date}; leave blank to keep the original name", "Langkah Aturan (Diterapkan Berurutan)": "Rule steps (applied in order)", "+ Tambah Langkah": "+ Add step", "Pratinjau Sebelum -> Sesudah": "Preview before → after", "Belum ada langkah. Pilih resep atau tambah langkah.": "No steps yet. Choose a rule or add a step.", "Cari...": "Find...", "Ganti / Teks...": "Replace / text...", "Naikkan urutan": "Move up", "Hapus langkah": "Remove step",
    "Nama Hasil:": "Output name:", "Lokasi Simpan:": "Save location:", "Folder Hasil:": "Output folder:", "Kosong = folder sumber": "Blank = source folder", "Atur Ulang": "Reset", "Pulihkan nama sesuai awalan dan akhiran.": "Restore the name using the prefix and suffix.", "Awalan dari folder": "Use folder as prefix", "Klik dua kali untuk mengubah nama.": "Double-click to rename.", "Pilih...": "Browse...", "Folder:": "Folder:", "Bahasa Indonesia": "Indonesian",
    "Siap": "Ready", "Proses": "Processing", "Gagal": "Failed", "Benturan": "Conflict", "Tetap": "Skipped", "Invalid": "Invalid", "Tidak Valid": "Invalid",
}

UI_EN.update({
    "Batal": "Cancel", "Terapkan": "Apply", "Simpan": "Save", "Simpan Hasil": "Save output", "Tutup": "Close", "Proses": "Process", "Mulai": "Start", "Pilih": "Select", "Pilih...": "Browse...", "Kembali": "Back", "Lanjut": "Next", "Sebelumnya": "Previous", "Berikutnya": "Next", "Tambah": "Add", "Hapus Pilihan": "Remove selected", "Lihat": "Show", "Sembunyikan": "Hide", "Salin": "Copy", "Buka": "Open", "Cari...": "Search...", "Tidak": "No", "Ya": "Yes", "Siap": "Ready", "Selesai": "Done", "Gagal": "Failed", "Diproses": "Processed", "Dijeda": "Paused", "Aktif": "Active", "Nonaktif": "Off",
    "Pola nama": "Name pattern", "Masukkan password PDF...": "Enter PDF password...", "Contoh: RAHASIA, DRAFT, © Nama Anda...": "Example: CONFIDENTIAL, DRAFT, © Your name...", "Awalan (opsional)": "Prefix (optional)", "Akhiran (opsional)": "Suffix (optional)", "Progres File": "File progress", "Pratinjau Halaman 1": "Page 1 preview", "Pas": "Fit", "A/B": "A/B",
    "Dibatalkan oleh pengguna.": "Cancelled by user.", "Kualitas Penuh": "Full quality", "Integritas OK": "Integrity OK", "Selesai": "Done", "Sebagian file gagal": "Some files failed", "Dibatalkan": "Cancelled",
    "Nama file hasil...": "Output file name...", "Folder tujuan penyimpanan...": "Output folder...",
    "Nama Hasil": "Output name", "Nama hasil akan disesuaikan.": "The output name will be adjusted.",
    "Nama file tidak boleh kosong.": "Enter an output file name.", "Nama tidak boleh diakhiri titik atau spasi.": "Names cannot end with a period or space.",
    "Mengandung karakter tidak valid: <>:\"/\\|?*": "Contains invalid characters: <>:\"/\\|?*", "Nama duplikat di dalam daftar!": "Duplicate name in the list.",
    "Pilih Folder Tujuan": "Choose output folder", "Folder tujuan tidak ditemukan. Pilih folder lain.": "Output folder not found. Choose another folder.",
    "Akan ditimpa.": "Will be overwritten.", "File/volume sudah ada (akan diganti bersih)": "File/volume exists (will be replaced)",
    "File/volume sudah ada (otomatis tambah akhiran unik)": "File/volume exists (a unique suffix will be added)",
    "Sumber": "Source", "Hasil": "Output", "Hasil:": "Output:", "File sumber": "Source file", "File Hasil": "Output file",
    "Belum Tercapai": "Not reached", "Belum diketahui": "Unknown", "Aktual": "Actual", "Awal": "Start", "Abu-abu": "Gray",
    "Atas Kanan": "Top right", "Atas Kiri": "Top left", "Atas Tengah": "Top center", "Bawah Kanan": "Bottom right", "Bawah Kiri": "Bottom left", "Bawah Tengah": "Bottom center",
    "Bebas (Free)": "Free", "1 : 1 (Persegi)": "1:1 (Square)", "90° Kanan": "90° right", "90° Kiri": "90° left",
    "Crop": "Crop", "Crop PDF": "Crop PDF", "Crop Perspektif": "Perspective crop", "Edit Teks": "Edit text", "Coret": "Draw", "Ekspor Gambar": "Export image",
    "Buka Kunci PDF": "Unlock PDF", "Ekstrak Sekarang": "Extract now", "Gabungkan Sekarang": "Merge now", "File hasil tidak dapat dibuka.": "Cannot open the output file.",
    "Gagal menyimpan gambar.": "Could not save the image.", "Gagal menyimpan gambar. Periksa folder tujuan.": "Could not save the image. Check the output folder.",
    "Format proyek anotasi tidak didukung.": "Unsupported annotation project format.", "Data proyek anotasi tidak valid.": "Invalid annotation project data.",
    "Cari preset (mis. PDF, PNG, MP4, Compress)...": "Search presets (for example PDF, PNG, MP4, Compress)...",
    "Centang aksi yang ingin ditampilkan pada Donut Menu. Gunakan kotak pencarian untuk memfilter cepat.": "Select actions to show in the Donut Menu. Use search to filter.",
    "Berbagi file ke HP / PC lain di Wi-Fi lokal menggunakan QR Code dengan token sesi & PIN opsional.": "Share files over local Wi-Fi using a QR code, session token, and optional PIN.",
    "Atur pola, periksa pratinjau, lalu terapkan dengan pemulihan otomatis.": "Set a pattern, review the preview, then apply with automatic recovery.",
    "Buat minimal satu area sensor terlebih dahulu.": "Add at least one redaction area first.", "Beri nomor halaman vektor secara otomatis pada PDF.": "Add vector page numbers to the PDF.",
    "Salin stream tanpa ubah kualitas": "Copy stream without quality loss", "Pilih Folder...": "Choose folder...",
})


def ui_text(text, lang="id"):
    """Translate exact UI copy while preserving technical/user supplied text."""
    value = str(text)
    if str(lang or "id").lower().startswith("en"):
        for prefix in ("Filee Classic — ", "Filee — ", "Filee - "):
            if value.startswith(prefix):
                return "Filee Classic — " + ui_text(value[len(prefix):], lang)
        translated = UI_EN.get(value)
        if translated is not None:
            return translated
        # Preserve runtime counts, timings and filenames in short status lines.
        for source, target in (("Berhasil mengganti nama ", "Renamed "),
                               ("Diperbaiki: ", "Fixed: "),
                               ("Siap: ", "Ready: "),
                               ("Tidak Valid: ", "Invalid: "),
                               ("Bookmark tersedia: tingkat ", "Bookmarks available: level ")):
            if value.startswith(source):
                suffix = value[len(source):]
                if source.startswith("Bookmark") and suffix.endswith("."):
                    return target + suffix
                return target + suffix
        if value.startswith("Auto-stop dalam "):
            return "Auto-stop in " + value[len("Auto-stop dalam "):]
        if value.startswith("Berhasil memproses ") and value.endswith(" item (Kualitas Penuh)!"):
            count = value[len("Berhasil memproses "):-len(" item (Kualitas Penuh)!")]
            return "Processed {0} item(s) at full quality.".format(count)
        if value.startswith("Selesai ") and ", gagal " in value:
            head, details = value.split(":\n", 1) if ":\n" in value else (value, "")
            counts = head[len("Selesai "):].split(", gagal ", 1)
            if len(counts) == 2:
                head = "Completed {0} item(s); {1} failed".format(counts[0].replace(" item", ""), counts[1])
            return head + ((":\n" + details) if details else "")
        if value.endswith(" bagian/arsip disimpan"):
            return value[:-len(" bagian/arsip disimpan")] + " archive part(s) saved"
        if value.endswith(" file disimpan"):
            return value[:-len(" file disimpan")] + " file(s) saved"
        return value
    return value


def translate_qt_tree(root, lang="id"):
    """Translate known labels in an existing PyQt widget tree in place."""
    if not str(lang or "id").lower().startswith("en"):
        return
    try:
        from PyQt5 import QtWidgets
    except Exception:
        return
    widgets = [root] + list(root.findChildren(QtWidgets.QWidget))
    for widget in widgets:
        for getter, setter in ((widget.windowTitle, widget.setWindowTitle),
                               (widget.toolTip, widget.setToolTip),
                               (widget.statusTip, widget.setStatusTip),
                               (widget.accessibleName, widget.setAccessibleName),
                               (widget.accessibleDescription, widget.setAccessibleDescription)):
            try:
                value = getter()
                translated = ui_text(value, lang)
                if translated != value:
                    setter(translated)
            except Exception:
                pass
        if isinstance(widget, (QtWidgets.QLabel, QtWidgets.QAbstractButton, QtWidgets.QGroupBox, QtWidgets.QLineEdit)):
            try:
                value = widget.text() if not isinstance(widget, QtWidgets.QLineEdit) else widget.placeholderText()
                translated = ui_text(value, lang)
                if translated != value:
                    if isinstance(widget, QtWidgets.QLineEdit):
                        widget.setPlaceholderText(translated)
                    else:
                        widget.setText(translated)
            except Exception:
                pass
        if isinstance(widget, QtWidgets.QComboBox):
            for index in range(widget.count()):
                value = widget.itemText(index)
                translated = ui_text(value, lang)
                if translated != value:
                    widget.setItemText(index, translated)
        if isinstance(widget, QtWidgets.QTabWidget):
            for index in range(widget.count()):
                value = widget.tabText(index)
                translated = ui_text(value, lang)
                if translated != value:
                    widget.setTabText(index, translated)
        if isinstance(widget, QtWidgets.QTableWidget):
            for row in range(widget.rowCount()):
                for col in range(widget.columnCount()):
                    item = widget.item(row, col)
                    if item is not None:
                        item.setText(ui_text(item.text(), lang))
            for col in range(widget.columnCount()):
                item = widget.horizontalHeaderItem(col)
                if item is not None:
                    item.setText(ui_text(item.text(), lang))
            for row in range(widget.rowCount()):
                item = widget.verticalHeaderItem(row)
                if item is not None:
                    item.setText(ui_text(item.text(), lang))
        for action in widget.actions():
            action.setText(ui_text(action.text(), lang))
            action.setToolTip(ui_text(action.toolTip(), lang))


def tr(key, lang="id"):
    table = STRINGS.get(lang, STRINGS["id"])
    return table.get(key, STRINGS["id"].get(key, key))
