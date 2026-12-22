# -*- coding: utf-8 -*-
"""
Filee — Windows 7 SP1 Portable Edition v2.1 (32-bit & 64-bit)
Matched to KnifeLemon/Filee feature set with:
- Two-Sided Donut Menu (Front & Back via Tab or Scroll Wheel)
- Zero Quality Loss default conversions (Lossless PDF/Image/SVG/Office/Media)
- Interactive Visual Tools (Crop, Image Edit, Hide/Blur, PDF Page Editor, Split, Merge Order, Cut Clip, Batch Rename)
- Home Dashboard + Conversion History + Watch Folders + CLI mode
- 100% Windows 7 Aero & Classic Theme Safe + Deep Freeze Portable Safe
Strictly Python 3.8 compatible.
"""

import os
import sys
import math
import time
import glob
import json
import datetime
import hashlib

from PyQt5 import QtCore, QtGui, QtWidgets
from PyQt5.QtCore import Qt, QTimer, QThread, pyqtSignal
from PyQt5.QtGui import QIcon, QCursor
from PyQt5.QtNetwork import QLocalServer, QLocalSocket

def get_desktop_selected_files():
    """Reads selected files/folders directly from Windows 7 Desktop (Progman / WorkerW SysListView32)."""
    if not IS_WINDOWS:
        return []
    selected = []
    try:
        import pythoncom
        import win32com.client
        pythoncom.CoInitialize()
        try:
            shell = win32com.client.Dispatch("Shell.Application")
            # Desktop folder view via HWND 0 / ShellWindows
            for i in range(shell.Windows().Count):
                try:
                    w = shell.Windows().Item(i)
                    if w is not None and str(w.LocationName).lower() == "desktop":
                        items = w.Document.SelectedItems()
                        for idx in range(items.Count):
                            p = getattr(items.Item(idx), "Path", "")
                            if p and os.path.exists(p):
                                selected.append(os.path.abspath(p))
                        break
                except Exception:
                    continue
        finally:
            pythoncom.CoUninitialize()
    except Exception:
        pass

    # Fallback: check Desktop folder for recently modified or matching names if COM didn't expose Desktop
    if not selected:
        desk_dir = os.path.join(os.path.expanduser("~"), "Desktop")
        if os.path.isdir(desk_dir):
            # Only return if user is on Desktop and exact selection isn't exposed
            pass
    return selected


def get_active_selection_files():
    _, cls = get_foreground_window_class()
    if cls in ("Progman", "WorkerW"):
        d_files = get_desktop_selected_files()
        if d_files:
            return d_files
    return get_explorer_selected_files()

from filee_core.win7_compat import (
    APP_DIR,
    DATA_DIR,
    IS_WINDOWS,
    VK_LBUTTON,
    VK_RBUTTON,
    VK_MBUTTON,
    VK_SHIFT,
    VK_CONTROL,
    VK_LCONTROL,
    VK_RCONTROL,
    VK_TAB,
    VK_ALT,
    VK_SPACE,
    is_key_down,
    parse_hotkey_to_vks,
    parse_hotkey_to_vks_ex,
    get_cursor_pos,
    get_foreground_window_class,
    get_foreground_process_name,
    get_explorer_selected_files,
    get_resource_path,
    load_config,
    save_config,
    load_history,
    save_history,
    load_theme_palette,
    get_storage_status,
)
from filee_core.donut_menu import DonutMenuWidget, FloatingBadgeWidget
from filee_core.toast import FileeToastCard, JobProgressDialog
from filee_core.converters import ConversionWorker, inspect_archive_status, image_compression_extension
from filee_core.logging_utils import init_logging, get_logger
from filee_core.main_window import MainDashboardWindow, build_app_stylesheet
from filee_core.i18n import ui_text

def _instance_server_name(app_dir):
    base = "Filee_Win7_Portable_SingleInstance_v2"
    if os.path.isfile(os.path.join(app_dir, "portable.flag")):
        # A compact path identifier keeps the portable copy separate from the installed app.
        location = os.path.normcase(os.path.realpath(os.path.abspath(app_dir)))
        base += "_" + hashlib.sha256(location.encode("utf-8")).hexdigest()[:24]
    return base


IPC_SERVER_NAME = _instance_server_name(APP_DIR)
WATCH_IGNORE_EXTS = frozenset([
    ".tmp", ".part", ".crdownload", ".opdownload",
    ".filee_part", ".download", ".partial",
])
WATCH_MAX_RETRIES = 2


def _norm_watch_path(path):
    return os.path.normcase(os.path.abspath(path))


def _parse_watch_extensions(ext_str):
    if not ext_str:
        return set()
    tokens = []
    for chunk in str(ext_str).replace(",", ";").split(";"):
        t = chunk.strip().lower()
        if not t:
            continue
        if t.startswith("*."):
            t = t[1:]
        elif t.startswith("*"):
            t = t.lstrip("*")
        if t and not t.startswith("."):
            t = "." + t
        if t and t != ".":
            tokens.append(t)
    return set(tokens)


def _matches_watch_extensions(filename, ext_set):
    if not ext_set:
        return True
    ext = os.path.splitext(filename)[1].lower()
    return ext in ext_set


# ---------------------------------------------------------------------------
# EXPLORER GESTURE MONITOR (MATCHES KNIFELEMON/FILEE GestureDetector.cs)
# Supports:
#   1. Ctrl + Drag (and Late-Modifier Drag: drag file first, then press Ctrl)
#   2. Hold Ctrl (~500ms) while file(s) selected in Explorer -> Donut at cursor
#   3. Ctrl + Alt + Space KeyChord -> Donut at cursor
#   4. Tab key while Donut is open -> Flip Front/Back face
# ---------------------------------------------------------------------------
class ExplorerCtrlDragMonitor(QThread):
    drag_started = pyqtSignal(list, int, int)
    drag_moved = pyqtSignal(int, int)
    drag_released = pyqtSignal(int, int)
    selection_triggered = pyqtSignal(list, int, int)
    tab_pressed = pyqtSignal()

    def __init__(self):
        super(ExplorerCtrlDragMonitor, self).__init__()
        self._running = True
        self.drag_enabled = True
        self.hold_enabled = False
        self.hold_ms = 500
        self.allow_late_modifier = True
        self.drag_modifiers = ["Ctrl"]
        self.drag_mouse_button = "left"
        self.drag_scope = "explorer"
        self.chord_scope = "explorer"
        self.excluded_apps = set()
        self.trigger_modifier = "ctrl"
        self.chord_enabled = True
        self.flip_key = "tab"
        self._custom_hotkey_vks = parse_hotkey_to_vks_ex("Ctrl")

    def set_excluded_apps(self, app_list):
        self.excluded_apps = set(str(x).strip().lower() for x in (app_list or []) if str(x).strip())

    def _is_excluded_foreground(self):
        if not self.excluded_apps:
            return False
        proc = get_foreground_process_name()
        if not proc:
            return False
        stem = os.path.splitext(proc)[0]
        return (proc in self.excluded_apps) or (stem in self.excluded_apps)

    def _is_drag_modifiers_down(self, ctrl, alt, shift):
        mods = set(str(m).strip().lower() for m in (self.drag_modifiers or ["ctrl"]))
        if not mods:
            mods = {"ctrl"}
        win_down = is_key_down(0x5B) or is_key_down(0x5C)
        return (
            ctrl == ("ctrl" in mods)
            and alt == ("alt" in mods)
            and shift == ("shift" in mods)
            and win_down == ("win" in mods)
        )

    def _is_drag_mouse_down(self):
        btn = str(self.drag_mouse_button or "left").lower()
        if btn == "middle":
            return is_key_down(VK_MBUTTON)
        if btn == "right":
            return is_key_down(VK_RBUTTON)
        return is_key_down(VK_LBUTTON)

    def set_custom_hotkey(self, hotkey_str):
        self._custom_hotkey_vks = parse_hotkey_to_vks_ex(hotkey_str)

    def _is_custom_hotkey_down(self, ctrl, alt, shift):
        parsed = self._custom_hotkey_vks
        if not parsed:
            return False
        req_ctrl, req_alt, req_shift, req_win, main_vk = parsed
        win_down = is_key_down(0x5B) or is_key_down(0x5C)
        if ctrl != req_ctrl or alt != req_alt or shift != req_shift or win_down != req_win:
            return False
        if main_vk == 0:
            return True
        return is_key_down(main_vk)

    def _is_trigger_modifier_down(self, ctrl, alt, shift):
        mode = self.trigger_modifier
        if mode == "custom":
            return self._is_custom_hotkey_down(ctrl, alt, shift)
        if mode == "alt":
            return alt and not ctrl and not shift
        if mode == "ctrl":
            return ctrl and not alt and not shift
        if mode == "shift_alt":
            return shift and alt and not ctrl
        if mode == "ctrl_shift":
            return ctrl and shift and not alt
        # Default: ctrl_alt
        return ctrl and alt and not shift

    def stop(self):
        self._running = False

    def _in_explorer(self):
        _, cls = get_foreground_window_class()
        return cls in ("CabinetWClass", "ExploreWClass", "Progman", "WorkerW")

    def _read_selected(self):
        return get_active_selection_files()

    def run(self):
        if not IS_WINDOWS:
            return
        lbtn_down_prev = False
        in_explorer_press = False
        mod_at_press = False
        drag_popup_open = False
        start_x, start_y = 0, 0
        tab_was_down = False

        # For Hold Ctrl detection
        ctrl_hold_start = 0.0
        ctrl_hold_fired = False
        chord_was_down = False

        while self._running:
            time.sleep(0.016 if drag_popup_open else 0.035)
            now = time.time()

            lbtn = self._is_drag_mouse_down()
            shift = is_key_down(VK_SHIFT)
            ctrl = is_key_down(VK_CONTROL) or is_key_down(VK_LCONTROL) or is_key_down(VK_RCONTROL)
            alt = is_key_down(VK_ALT)
            space = is_key_down(VK_SPACE)
            mod_down = self._is_trigger_modifier_down(ctrl, alt, shift)
            drag_mod_down = self._is_drag_modifiers_down(ctrl, alt, shift)

            # Flip key (Tab or Space) while drag donut is open
            if drag_popup_open:
                flip_vk = VK_SPACE if str(self.flip_key or "tab").lower() == "space" else VK_TAB
                tab_now = is_key_down(flip_vk)
                if tab_now and not tab_was_down:
                    self.tab_pressed.emit()
                tab_was_down = tab_now

            # 1. PowerToys Custom Activation Shortcut (instant tap if non-modifier main key, or hold if modifier-only)
            has_main_key = (self._custom_hotkey_vks is not None and self._custom_hotkey_vks[4] != 0)
            chord_now = (
                self.chord_enabled
                and has_main_key
                and self._is_custom_hotkey_down(ctrl, alt, shift)
            )
            if chord_now and not chord_was_down:
                in_scope = (self.chord_scope == "anywhere") or self._in_explorer()
                if in_scope and not self._is_excluded_foreground():
                    files = self._read_selected()
                    if files:
                        cx, cy = get_cursor_pos()
                        self.selection_triggered.emit(files, cx, cy)
                        ctrl_hold_fired = True
            chord_was_down = chord_now

            # 2. Mouse press / Drag + Late-Modifier (respects allow_late_modifier & excluded_apps)
            if lbtn and not lbtn_down_prev:
                in_d_scope = (self.drag_scope == "anywhere") or self._in_explorer()
                in_explorer_press = in_d_scope and not self._is_excluded_foreground()
                mod_at_press = drag_mod_down
                drag_popup_open = False
                start_x, start_y = get_cursor_pos()
            elif lbtn and lbtn_down_prev:
                if drag_popup_open:
                    cx, cy = get_cursor_pos()
                    self.drag_moved.emit(cx, cy)
                elif (
                    self.drag_enabled
                    and in_explorer_press
                    and not drag_popup_open
                    and drag_mod_down
                    and (mod_at_press or self.allow_late_modifier)
                ):
                    cx, cy = get_cursor_pos()
                    if math.hypot(cx - start_x, cy - start_y) >= 10:
                        files = self._read_selected()
                        if files:
                            drag_popup_open = True
                            ctrl_hold_fired = True
                            self.drag_started.emit(files, cx, cy)
            elif not lbtn and lbtn_down_prev:
                if drag_popup_open:
                    cx, cy = get_cursor_pos()
                    self.drag_released.emit(cx, cy)
                in_explorer_press = False
                mod_at_press = False
                drag_popup_open = False
                tab_was_down = False
            lbtn_down_prev = lbtn

            # 3. Hold Modifier (~hold_ms) while file(s) selected:
            #    Active ONLY when hold_enabled is True (uses drag_modifiers), OR when PowerToys shortcut is modifier-only!
            hold_mod_active = (
                (self.hold_enabled and drag_mod_down)
                or (self.chord_enabled and not has_main_key and self._is_custom_hotkey_down(ctrl, alt, shift))
            )
            if hold_mod_active and not space and not lbtn and not drag_popup_open:
                if ctrl_hold_start == 0.0:
                    ctrl_hold_start = now
                    ctrl_hold_fired = False
                elif not ctrl_hold_fired and (now - ctrl_hold_start) * 1000.0 >= self.hold_ms:
                    in_h_scope = (self.drag_scope == "anywhere") or self._in_explorer()
                    if in_h_scope and not self._is_excluded_foreground():
                        files = self._read_selected()
                        if files:
                            cx, cy = get_cursor_pos()
                            self.selection_triggered.emit(files, cx, cy)
                            ctrl_hold_fired = True
            else:
                ctrl_hold_start = 0.0
                if not hold_mod_active:
                    ctrl_hold_fired = False


class ArchiveInspectWorker(QThread):
    """Non-blocking worker thread that inspects archive encryption/integrity with timeout."""
    inspect_done = pyqtSignal(dict)

    def __init__(self, path, cfg, timeout_sec=6.0):
        super(ArchiveInspectWorker, self).__init__()
        self.path = path
        self.cfg = dict(cfg or {})
        self.timeout_sec = float(timeout_sec)

    def run(self):
        try:
            res = inspect_archive_status(self.path, self.cfg, timeout_sec=self.timeout_sec)
        except Exception as exc:
            res = {"status": "corrupt", "detail": str(exc), "first_part": self.path}
        self.inspect_done.emit(res)


# ---------------------------------------------------------------------------
# APPLICATION CONTROLLER
# ---------------------------------------------------------------------------
class FileeApplicationController(QtCore.QObject):
    def __init__(self, app):
        super(FileeApplicationController, self).__init__()
        self.app = app
        self.cfg = load_config()
        self.history = load_history()
        self.palette = load_theme_palette(
            self.cfg["theme_file"],
            self.cfg["theme_mode"],
            self.cfg.get("custom_accent", ""),
        )
        self.app.setStyleSheet(build_app_stylesheet(
            self.palette,
            radius=int(self.cfg.get("corner_radius", 14)),
            scale_pct=int(self.cfg.get("ui_scale", 100)),
        ))

        self.donut = DonutMenuWidget(self.palette)
        self.donut.disabled_actions = list(self.cfg.get("disabled_actions", []))
        self.donut.apply_look(self.cfg)
        self.donut.action_selected.connect(self._handle_action)

        self.badge = FloatingBadgeWidget(self.palette)
        self.badge.set_ring_style(self.cfg.get("progress_ring_style", "arc"))
        self.badge.files_dropped.connect(self.donut.popup_at)
        self.badge.open_home_requested.connect(self.open_dashboard)
        self.badge.position_changed.connect(self._save_badge_pos)
        self._position_badge()
        if self.cfg.get("show_floating_badge", False):
            self.badge.show()

        self.toast = FileeToastCard(self.palette)
        self.toast.update_config(self.palette, self.cfg)
        self._job_progress_dialog = None

        self.dashboard = None
        self.worker = None
        self._inspect_worker = None
        self._job_queue = []
        self._act_cancel_job = None
        self._act_clear_queue = None
        self._logger = init_logging()
        st_info = get_storage_status()
        self._logger.info(
            "Filee Classic started (mode=%s, writable=%s, data_dir=%s)",
            st_info.get("mode"), st_info.get("writable"), st_info.get("data_dir"),
        )

        # Tray Icon
        icon_p = get_resource_path(os.path.join("assets", "filee.ico"))
        self.app_icon = QIcon(icon_p) if os.path.exists(icon_p) else self.app.style().standardIcon(QtWidgets.QStyle.SP_ComputerIcon)
        self.tray = QtWidgets.QSystemTrayIcon(self.app_icon, self)
        self.tray.setToolTip("Filee — Konversi Offline")
        self._build_tray_menu()
        self.tray.activated.connect(self._on_tray_activated)
        if self.cfg.get("show_tray_icon", True):
            self.tray.show()

        # Single-Instance IPC Server (for Explorer multi-file right-click)
        self._ipc_pending = []
        self._ipc_timer = QTimer(self)
        self._ipc_timer.setSingleShot(True)
        self._ipc_timer.timeout.connect(self._flush_ipc_files)

        QLocalServer.removeServer(IPC_SERVER_NAME)
        self.server = QLocalServer(self)
        self.server.newConnection.connect(self._on_ipc_connection)
        self.server.listen(IPC_SERVER_NAME)

        # Explorer Ctrl+Drag Monitor
        self.monitor = ExplorerCtrlDragMonitor()
        self.monitor.drag_enabled = bool(self.cfg.get("ctrl_drag_enabled", True))
        self.monitor.hold_enabled = bool(self.cfg.get("ctrl_hold_enabled", False))
        self.monitor.hold_ms = int(self.cfg.get("ctrl_hold_ms", 500))
        self.monitor.allow_late_modifier = bool(self.cfg.get("allow_late_modifier", True))
        self.monitor.drag_modifiers = list(self.cfg.get("drag_modifiers", ["Ctrl"]))
        self.monitor.drag_mouse_button = str(self.cfg.get("drag_mouse_button", "left"))
        self.monitor.drag_scope = str(self.cfg.get("drag_scope", "explorer"))
        self.monitor.chord_scope = str(self.cfg.get("chord_scope", "explorer"))
        self.monitor.set_excluded_apps(self.cfg.get("excluded_apps", []))
        self.monitor.trigger_modifier = str(self.cfg.get("trigger_modifier", "ctrl"))
        self.monitor.chord_enabled = bool(self.cfg.get("key_chord_enabled", True))
        self.monitor.flip_key = str(self.cfg.get("flip_key", "tab"))
        self.monitor.set_custom_hotkey(str(self.cfg.get("custom_hotkey", "Ctrl")))
        self.monitor.drag_started.connect(lambda fs, x, y: self.donut.popup_at(fs, x, y, open_face=str(self.cfg.get("drag_open_face", "front"))))
        self.monitor.drag_moved.connect(self.donut.update_external_hover)
        self.monitor.drag_released.connect(self.donut.handle_external_release)
        self.monitor.selection_triggered.connect(lambda fs, x, y: self.donut.popup_at(fs, x, y, open_face=str(self.cfg.get("chord_open_face", "front"))))
        self.monitor.tab_pressed.connect(self.donut.flip_side)
        self.monitor.start()

        # Watch Folders polling timer (every 4 seconds, lightweight for Win7 CPU)
        self._watch_seen = {}
        self._watch_ignored = {}
        self._watch_pending = {}
        self._watch_retries = {}
        self._watch_active_inputs = []
        self._init_watch_snapshots()
        self.watch_timer = QTimer(self)
        self.watch_timer.timeout.connect(self._poll_watch_folders)
        self.watch_timer.start(4000)

        # Warn explicitly if portable.flag is present but portable folder is read-only
        storage_st = get_storage_status()
        if storage_st.get("warning"):
            QTimer.singleShot(600, lambda msg=storage_st["warning"]: self._notify(
                "Portable Storage Warning" if str(self.cfg.get("language", "id")) == "en" else "Peringatan Folder Portabel",
                msg,
                kind="error",
                duration_ms=6500,
            ))

    def _notify(self, title, message, kind="info", duration_ms=2600, target_file="", target_dir=""):
        try:
            self.toast.show_toast(
                title,
                message,
                kind=kind,
                duration_ms=duration_ms,
                target_file=target_file,
                target_dir=target_dir,
            )
        except Exception:
            self.tray.showMessage(title, message, self.app_icon, duration_ms)

    def _build_tray_menu(self):
        en = str(self.cfg.get("language", "id")) == "en"
        menu = QtWidgets.QMenu()
        a_home = menu.addAction("Open Home & Settings" if en else "Buka Beranda & Pengaturan")
        a_home.triggered.connect(self.open_dashboard)
        a_pick = menu.addAction("Choose Files to Convert..." if en else "Pilih File untuk Dikonversi...")
        a_pick.triggered.connect(self._browse_files_manual)
        a_project = menu.addAction("Open Annotation Project..." if en else "Buka Proyek Anotasi...")
        a_project.triggered.connect(self._browse_annotation_project)
        a_badge = menu.addAction("Show / Hide Floating Badge" if en else "Tampilkan / Sembunyikan Floating Badge")
        a_badge.triggered.connect(self._toggle_badge)
        self._act_cancel_job = menu.addAction("Cancel Active Job" if en else "Batalkan Proses Aktif")
        self._act_cancel_job.setEnabled(bool(self.worker is not None and self.worker.isRunning()))
        self._act_cancel_job.triggered.connect(self._cancel_active_job)
        self._act_clear_queue = menu.addAction("Clear Job Queue (0)" if en else "Bersihkan Antrean (0)")
        self._act_clear_queue.setEnabled(bool(self._job_queue))
        self._act_clear_queue.triggered.connect(self._clear_job_queue)
        menu.addSeparator()
        a_quit = menu.addAction("Exit Filee Classic" if en else "Keluar Filee Classic")
        a_quit.triggered.connect(self._quit_app)
        self.tray.setContextMenu(menu)

    def _browse_annotation_project(self):
        en = self.cfg.get("language") == "en"
        path, _ = QtWidgets.QFileDialog.getOpenFileName(
            self.dashboard, "Open Annotation Project" if en else "Buka Proyek Anotasi",
            "", "Filee Annotation Project (*.filee-anotasi)")
        if path:
            self._handle_action([path], "img_annotate")

    def _on_tray_activated(self, reason):
        if reason in (QtWidgets.QSystemTrayIcon.DoubleClick, QtWidgets.QSystemTrayIcon.Trigger):
            self.open_dashboard()

    def _position_badge(self):
        screen = QtWidgets.QApplication.desktop().availableGeometry()
        bx = int(self.cfg.get("badge_x", -1))
        by = int(self.cfg.get("badge_y", -1))
        if bx < 0 or by < 0 or bx > screen.right() - 40 or by > screen.bottom() - 40:
            bx = screen.right() - 84
            by = screen.bottom() - 84
        self.badge.move(bx, by)

    def _save_badge_pos(self, x, y):
        self.cfg["badge_x"] = x
        self.cfg["badge_y"] = y
        save_config(self.cfg)

    def _toggle_badge(self):
        vis = not self.badge.isVisible()
        self.badge.setVisible(vis)
        self.cfg["show_floating_badge"] = vis
        save_config(self.cfg)

    def open_dashboard(self):
        if self.dashboard is None:
            self.dashboard = MainDashboardWindow(self.cfg, self.history, self.palette)
            self.dashboard.files_submitted.connect(self._on_dashboard_files)
            self.dashboard.settings_saved.connect(self._apply_new_settings)
            self.dashboard.history_cleared.connect(self._on_history_cleared)
            self.dashboard.browse_requested.connect(self._browse_files_manual)
        self.dashboard.refresh_history(self.history)
        self.dashboard.show()
        self.dashboard.raise_()
        self.dashboard.activateWindow()

    def _on_history_cleared(self):
        self.history = []
        save_history([])

    def _on_dashboard_files(self, paths):
        pos = QCursor.pos()
        self.donut.popup_at(paths, pos.x(), pos.y())

    def _browse_files_manual(self):
        files, _ = QtWidgets.QFileDialog.getOpenFileNames(None, "Pilih File untuk Dikonversi", "", "Semua File (*.*)")
        if files:
            pos = QCursor.pos()
            self.donut.popup_at(files, pos.x(), pos.y())

    def enqueue_cli_files(self, paths):
        valid = [os.path.abspath(p) for p in paths if os.path.exists(p)]
        if valid:
            self._ipc_pending.extend(valid)
            self._ipc_timer.start(220)

    def _on_ipc_connection(self):
        sock = self.server.nextPendingConnection()
        if sock and sock.waitForReadyRead(400):
            raw = bytes(sock.readAll()).decode("utf-8", errors="ignore")
            open_home = False
            for line in raw.splitlines():
                p = line.strip()
                if p == "__OPEN_HOME__":
                    open_home = True
                elif p and os.path.exists(p):
                    self._ipc_pending.append(os.path.abspath(p))
            sock.disconnectFromServer()
            if self._ipc_pending:
                self._ipc_timer.start(220)
            elif open_home:
                self.open_dashboard()

    def _flush_ipc_files(self):
        if not self._ipc_pending:
            return
        seen = set()
        unique = []
        for p in self._ipc_pending:
            if p not in seen:
                seen.add(p)
                unique.append(p)
        self._ipc_pending = []
        pos = QCursor.pos()
        self.donut.popup_at(unique, pos.x(), pos.y())

    # --- INTERACTIVE TOOLS + CONVERSION DISPATCH ---
    def _open_visual_tool(self, factory, path, *args):
        try:
            return factory(path, *args)
        except (OSError, RuntimeError, ValueError):
            self._logger.exception("Cannot open file in %s", factory.__name__)
            english = self.cfg.get("language") == "en"
            title = "Cannot open file" if english else "File tidak dapat dibuka"
            message = "Check the file format and make sure it can be read." if english else "Periksa format dan pastikan file dapat dibaca."
            QtWidgets.QMessageBox.warning(None, title, os.path.basename(path) + "\n" + message)
            return None

    def _handle_action(self, files, action_id):
        if not files:
            return
        en = str(self.cfg.get("language", "id")) == "en"
        from filee_core import tools_ui as _tui

        # Interactive image tools process each selected file independently.
        image_tools = {
            "tool_crop": (_tui.CropToolDialog, "Crop" if en else "Crop Gambar", (self.cfg,)),
            "tool_image_edit": (_tui.ImageEditDialog, "Image Edit" if en else "Edit Gambar", (self.cfg,)),
            "tool_hide": (_tui.HideToolDialog, "Hide/Blur" if en else "Sensor Gambar", (self.cfg,)),
            "img_annotate": (_tui.AnnotateToolDialog, "Annotate" if en else "Anotasi", ()),
        }
        if action_id in image_tools:
            factory, title, args = image_tools[action_id]
            created = []
            for path in files:
                dialog = self._open_visual_tool(factory, path, *args)
                if dialog and dialog.exec_() == QtWidgets.QDialog.Accepted and dialog.output_path:
                    created.append(dialog.output_path)
            if created:
                self._record_history(action_id, created)
                message = ("{0} images saved" if en else "{0} gambar disimpan").format(len(created))
                self._notify(title, message, kind="success", target_file=created[0])
            return

        if action_id == "batch_rename":
            dlg = _tui.BatchRenameDialog(files)
            if dlg.exec_() == QtWidgets.QDialog.Accepted and dlg.renamed_paths:
                self._record_history(action_id, dlg.renamed_paths)
                message = ("Renamed {0} files" if en else "Berhasil mengganti nama {0} file").format(
                    dlg.renamed_count)
                self._notify("Batch Rename", message, kind="success", target_file=dlg.renamed_paths[0])
            return

        if action_id == "filee_connect":
            dlg = _tui.FileeConnectDialog(files)
            dlg.exec_()
            return

        if action_id == "tool_pdf_pages":
            dlg = self._open_visual_tool(_tui.PdfPageEditorDialog, files[0], self.cfg)
            if dlg is None:
                return
            if dlg.exec_() == QtWidgets.QDialog.Accepted and dlg.output_path:
                self._record_history(action_id, [dlg.output_path])
                self._notify("PDF Editor", os.path.basename(dlg.output_path), kind="success", target_file=dlg.output_path)
            return

        if action_id == "tool_pdf_crop":
            dlg = self._open_visual_tool(_tui.PdfCropDialog, files[0], self.cfg)
            if dlg is None:
                return
            if dlg.exec_() == QtWidgets.QDialog.Accepted and dlg.output_path:
                self._record_history(action_id, [dlg.output_path])
                self._notify("Crop PDF", os.path.basename(dlg.output_path), kind="success", target_file=dlg.output_path)
            return

        extra = {}
        if action_id == "pdf_split":
            dlg = self._open_visual_tool(_tui.PdfSplitDialog, files[0])
            if dlg is None:
                return
            if dlg.exec_() != QtWidgets.QDialog.Accepted:
                return
            extra = dlg.get_params()

        elif action_id in ("zip_pack", "sevenz_pack", "rar_pack"):
            fmt = "zip" if action_id == "zip_pack" else ("7z" if action_id == "sevenz_pack" else "rar")
            dlg = _tui.ArchiveDialog(files, fmt=fmt, cfg=self.cfg)
            if dlg.exec_() != QtWidgets.QDialog.Accepted:
                return
            extra = dlg.get_params()

        elif action_id in ("tar_gz_pack", "tar_pack"):
            ext_t = ".tar.gz" if action_id == "tar_gz_pack" else ".tar"
            dlg = _tui.SingleOutputDialog(
                files,
                "Buat Arsip " + ext_t.upper().lstrip("."),
                "Atur nama dan lokasi penyimpanan arsip (Enter untuk langsung jalan).",
                ext_t,
                cfg=self.cfg,
            )
            if dlg.exec_() != QtWidgets.QDialog.Accepted:
                return
            extra = dlg.get_params()

        elif action_id in ("pdf_merge_order", "img_merge_pdf_order", "img_merge_vertical", "img_merge_jpg", "pdf_merge", "img_pdf"):
            out_ext = ".jpg" if action_id == "img_merge_jpg" else (".png" if action_id == "img_merge_vertical" else ".pdf")
            def_suf = "_combined" if action_id in ("img_pdf", "img_merge_pdf_order") and len(files) > 1 else ("_merged" if len(files) > 1 else "")
            if len(files) > 1:
                dlg = _tui.MergeOrderDialog(files, cfg=self.cfg, out_ext=out_ext, default_suffix=def_suf)
                if dlg.exec_() != QtWidgets.QDialog.Accepted:
                    return
                files = dlg.files
                extra = dlg.get_params()
            elif action_id in ("pdf_merge", "img_pdf"):
                dlg = _tui.SingleOutputDialog(
                    files,
                    "Simpan ke PDF",
                    "Sesuaikan nama file dan lokasi hasil (Enter untuk langsung jalan).",
                    ".pdf",
                    cfg=self.cfg,
                )
                if dlg.exec_() != QtWidgets.QDialog.Accepted:
                    return
                extra = dlg.get_params()

        elif action_id == "text_merge" and len(files) > 1:
            dlg = _tui.SingleOutputDialog(
                files,
                "Gabung File Teks",
                "Sesuaikan nama file hasil gabungan teks.",
                ".txt",
                cfg=self.cfg,
                default_suffix="_merged",
            )
            if dlg.exec_() != QtWidgets.QDialog.Accepted:
                return
            extra = dlg.get_params()

        elif action_id == "tool_clip":
            dlg = _tui.ClipCutDialog(files[0])
            if dlg.exec_() != QtWidgets.QDialog.Accepted:
                return
            extra = dlg.get_params()
            action_id = "media_clip"

        elif action_id in ("img_compress_custom", "pdf_compress_custom"):
            dlg = _tui.CustomCompressDialog(files, is_pdf=(action_id == "pdf_compress_custom"), cfg=self.cfg)
            if dlg.exec_() != QtWidgets.QDialog.Accepted:
                return
            extra = dlg.get_params()

        elif action_id in ("pdf_compress", "pdf_compress_strong", "img_compress_smart", "img_jpg_comp") and len(files) > 1:
            def _comp_ext(p):
                if action_id.startswith("pdf_"):
                    return ".pdf"
                if action_id == "img_jpg_comp":
                    return ".jpg"
                return image_compression_extension(p, smart=True)

            def_suf = "_compact" if action_id == "pdf_compress_strong" else ("_70" if action_id == "img_jpg_comp" else "_compressed")
            dlg = _tui.MultiFileNamingDialog(
                files,
                "Atur Nama Hasil Kompresi",
                "Ubah nama tiap file hasil atau gunakan Prefix/Suffix agar folder tetap rapi.",
                _comp_ext,
                cfg=self.cfg,
                default_suffix=def_suf,
            )
            if dlg.exec_() != QtWidgets.QDialog.Accepted:
                return
            extra = dlg.get_params()

        elif action_id in ("pdf_protect", "pdf_unlock"):
            dlg = _tui.PdfPasswordDialog(files, mode="unlock" if action_id == "pdf_unlock" else "protect")
            if dlg.exec_() != QtWidgets.QDialog.Accepted:
                return
            extra = dlg.get_params()

        elif action_id in ("pdf_watermark", "img_watermark"):
            dlg = _tui.WatermarkDialog(files, is_pdf=(action_id == "pdf_watermark"))
            if dlg.exec_() != QtWidgets.QDialog.Accepted:
                return
            extra = dlg.get_params()

        elif action_id == "pdf_page_numbers":
            dlg = _tui.PdfPageNumbersDialog(files)
            if dlg.exec_() != QtWidgets.QDialog.Accepted:
                return
            extra = dlg.get_params()

        elif action_id in ("archive_extract", "zip_extract"):
            # Inspect archive in a background worker with timeout so UI never freezes
            if self._inspect_worker is not None and self._inspect_worker.isRunning():
                self._notify("Filee Classic", "Sedang memeriksa arsip..." if not en else "Inspecting archive...", kind="info", duration_ms=1800)
                return
            self._inspect_worker = ArchiveInspectWorker(files[0], self.cfg, timeout_sec=6.0)
            self._inspect_worker.inspect_done.connect(
                lambda info, fs=list(files), aid=action_id: self._on_archive_inspect_done(fs, aid, info)
            )
            self._inspect_worker.start()
            return

        self._review_and_start_batch(files, action_id, extra)

    def _on_archive_inspect_done(self, files, action_id, info):
        status = str((info or {}).get("status", "ok"))
        detail = str((info or {}).get("detail", "") or "")
        if status in ("missing_volumes", "corrupt", "unsupported_or_timeout"):
            self._notify("Ekstrak Arsip", detail or "Arsip tidak dapat dibuka.", kind="error", duration_ms=4200)
            return
        extra = {}
        if status == "encrypted":
            from filee_core import tools_ui as _tui
            dlg = _tui.ArchivePasswordDialog(files[0])
            if dlg.exec_() != QtWidgets.QDialog.Accepted:
                return
            extra["password"] = dlg.get_password()
        self._review_and_start_batch(files, action_id, extra)

    def _review_and_start_batch(self, files, action_id, extra):
        if len(files) > 1:
            from filee_core.tools_ui import BatchPreviewDialog
            dialog = BatchPreviewDialog(files, action_id, self.cfg, extra, parent=self.dashboard)
            if dialog.exec_() != QtWidgets.QDialog.Accepted:
                return
            extra = dict(extra, batch_review=dialog.rows)
        self._start_conversion(files, action_id, extra)

    def _update_queue_tray_action(self):
        act = self.__dict__.get("_act_clear_queue")
        if act is not None:
            en = str(self.cfg.get("language", "id")) == "en"
            q = self.__dict__.get("_job_queue") or []
            n = len(q)
            lbl = "Clear Job Queue ({0})".format(n) if en else "Bersihkan Antrean ({0})".format(n)
            act.setText(lbl)
            act.setEnabled(n > 0)

    def _clear_job_queue(self):
        en = str(self.cfg.get("language", "id")) == "en"
        q = self.__dict__.get("_job_queue")
        if q is None:
            q = []
            self._job_queue = q
        dropped = len(q)
        for _fs, _aid, ex in q:
            if isinstance(ex, dict):
                ex.pop("password", None)
        q.clear()
        self._update_queue_tray_action()
        if self.worker is not None and self.worker.isRunning():
            self.worker.cancel()
        logger = self.__dict__.get("_logger")
        if logger is not None:
            logger.info("Job queue cleared (%d pending jobs removed)", dropped)
        self._notify(
            "Filee Classic",
            "Queue cleared ({0} cancelled)".format(dropped) if en else "Antrean dibersihkan ({0} dibatalkan)".format(dropped),
            kind="info",
            duration_ms=2200,
        )

    def _cancel_active_job(self):
        en = str(self.cfg.get("language", "id")) == "en"
        if self.worker is not None and self.worker.isRunning():
            self.worker.cancel()
            logger = self.__dict__.get("_logger")
            if logger is not None:
                logger.info("Active conversion job cancellation requested by user")
            self._notify(
                "Filee Classic",
                "Cancelling active job..." if en else "Membatalkan proses aktif...",
                kind="info",
                duration_ms=2200,
            )

    def _start_conversion(self, files, action_id, extra=None):
        en = str(self.cfg.get("language", "id")) == "en"
        is_watch_job = bool(isinstance(extra, dict) and extra.get("watch_rule"))
        q = self.__dict__.get("_job_queue")
        if q is None:
            q = []
            self._job_queue = q
        if (self.__dict__.get("_report_open") or self.__dict__.get("_queue_scheduled")
                or (self.worker is not None and self.worker.isRunning())):
            q.append((list(files), action_id, dict(extra or {})))
            self._update_queue_tray_action()
            pos = len(q)
            logger = self.__dict__.get("_logger")
            if logger is not None:
                logger.info("Enqueued job #%d (action=%s, files=%d)", pos, action_id, len(files))
            self._notify(
                "Filee Classic",
                "Added to queue (#{0})".format(pos) if en else "Ditambahkan ke antrean (#{0})".format(pos),
                kind="info",
                duration_ms=2200,
            )
            return
        if not self.badge.isVisible():
            self.badge.show()
        self.badge.set_progress(True, 5)
        if not is_watch_job:
            if self._job_progress_dialog is None:
                self._job_progress_dialog = JobProgressDialog(
                    self.palette,
                    self.cfg.get("language", "id"),
                    cancel_callback=self._cancel_active_job,
                )
            self._job_progress_dialog.begin(
                len(files),
                os.path.basename(files[0]) if files else "",
                language=self.cfg.get("language", "id"),
            )
        self._watch_active_inputs = list(files) if (isinstance(extra, dict) and extra.get("watch_rule")) else []
        # Strip password from callback extra dict to minimize secret reference lifetime
        cb_extra = {k: v for k, v in (extra or {}).items() if k != "password"} if isinstance(extra, dict) else {}
        logger = self.__dict__.get("_logger")
        if logger is not None:
            logger.info("Starting job (action=%s, files=%d)", action_id, len(files))
        self.worker = ConversionWorker(files, action_id, self.cfg, extra_params=extra)
        self.worker.progress_changed.connect(lambda pct, _msg: self.badge.set_progress(True, pct))
        if not is_watch_job and self._job_progress_dialog is not None:
            self.worker.progress_changed.connect(self._job_progress_dialog.update_progress)
        self.worker.finished_batch.connect(lambda ok, msg, odir, created: self._on_conversion_finished(action_id, ok, msg, odir, created, cb_extra))
        if self._act_cancel_job is not None:
            self._act_cancel_job.setEnabled(True)
        self._update_queue_tray_action()
        self.worker.start()

    def _register_watch_ignored_paths(self, paths):
        """Records Filee-generated outputs so Watch Folders never re-process them."""
        for p in (paths or []):
            if not p:
                continue
            norm_p = _norm_watch_path(p)
            sig = None
            try:
                if os.path.isfile(p):
                    st = os.stat(p)
                    sig = (st.st_size, int(st.st_mtime))
            except OSError:
                pass
            self._watch_ignored[norm_p] = sig
            self._watch_pending.pop(norm_p, None)
            parent_dir = os.path.dirname(os.path.abspath(p))
            bname = os.path.basename(os.path.abspath(p))
            for wf_dir in list(self._watch_seen.keys()):
                if _norm_watch_path(wf_dir) == _norm_watch_path(parent_dir):
                    self._watch_seen[wf_dir].add(bname)

    def _on_conversion_finished(self, action_id, success, message, out_dir, created, extra=None):
        self.badge.set_progress(False, 0)
        if self._act_cancel_job is not None:
            self._act_cancel_job.setEnabled(False)
        if not self.cfg.get("show_floating_badge", False):
            self.badge.hide()

        # Anti-loop protection: register all generated outputs before polling resumes
        if created:
            self._register_watch_ignored_paths(created)

        report = dict(getattr(self.worker, "last_report", {}) or {}) if self.worker is not None else {}
        failed_inputs = {_norm_watch_path(path) for path in report.get("failed_inputs", [])}
        # Bounded retry handling for Watch Folder triggers
        cancelled = bool(report.get("cancelled"))
        if not cancelled and isinstance(extra, dict) and extra.get("watch_rule") and self._watch_active_inputs:
            wf_folder = extra["watch_rule"].get("folder", "")
            for inp in self._watch_active_inputs:
                norm_inp = _norm_watch_path(inp)
                if success and norm_inp not in failed_inputs:
                    self._watch_retries.pop(norm_inp, None)
                else:
                    tries = self._watch_retries.get(norm_inp, 0) + 1
                    self._watch_retries[norm_inp] = tries
                    if tries < WATCH_MAX_RETRIES and wf_folder in self._watch_seen:
                        # Allow retry on a future poll tick until WATCH_MAX_RETRIES is reached
                        self._watch_seen[wf_folder].discard(os.path.basename(inp))
        self._watch_active_inputs = []

        if created:
            self._record_history(action_id, created)
        first_f = created[0] if created else ""
        en = str(self.cfg.get("language", "id")) == "en"
        if cancelled:
            title_t = "Cancelled" if en else "Dibatalkan"
            short_m = message
        elif success and failed_inputs:
            title_t = "Some files failed" if en else "Sebagian file gagal"
            short_m = message if not en else "{0} saved, {1} failed.\n{2}".format(
                len(created), len(failed_inputs), message.split("\n", 1)[-1])
        elif success:
            title_t = "Done" if en else "Selesai"
            if report.get("archive"):
                arc_list = report["archive"]
                verified_all = all(r.get("verified") for r in arc_list)
                ver_tag = " (Integritas OK)" if verified_all else ""
                if len(created) == 1:
                    short_m = os.path.basename(created[0]) + ver_tag
                else:
                    short_m = "{0} bagian/arsip disimpan{1}".format(len(created), ver_tag)
            elif len(created) == 1:
                short_m = os.path.basename(created[0])
            elif len(created) > 1:
                short_m = "{0} files saved".format(len(created)) if en else "{0} file disimpan".format(len(created))
            else:
                short_m = message
        else:
            title_t = "Failed" if en else "Gagal"
            short_m = message
        if en:
            short_m = ui_text(short_m, "en")
        self._notify(
            title_t,
            short_m,
            kind="success" if success and not failed_inputs else "error",
            duration_ms=2800 if success and not failed_inputs else 5000,
            target_file=first_f,
            target_dir=out_dir if created else "",
        )
        if not (isinstance(extra, dict) and extra.get("watch_rule")):
            progress_dialog = self.__dict__.get("_job_progress_dialog")
            if progress_dialog is not None:
                progress_dialog.finish(
                    bool(success and not failed_inputs),
                    title_t,
                    short_m,
                    out_dir if created else "",
                    cancelled=cancelled,
                )

        # Honest post-compression report dialog (Target vs Actual + optional harder pass)
        comp_reports = report.get("compression") if success else None
        if comp_reports and not (isinstance(extra, dict) and extra.get("watch_rule")):
            from filee_core import tools_ui as _tui
            rdlg = _tui.CompressionReportDialog(comp_reports)
            self._report_open = True
            try:
                rdlg.exec_()
            finally:
                self._report_open = False
            if rdlg.retry_harder and rdlg.retry_items:
                unmet_srcs = [r["src"] for r in rdlg.retry_items if os.path.exists(r.get("src", ""))]
                if unmet_srcs:
                    retry_extra = dict(extra or {})
                    retry_extra["priority"] = "size_harder"
                    retry_extra["anti_pecah"] = False
                    retry_extra.pop("min_quality", None)
                    retry_extra.pop("batch_review", None)
                    # Reuse clean stem mapping so user keeps custom names
                    old_map = dict(retry_extra.get("stem_map", {}) or {})
                    retry_map = {}
                    for r in rdlg.retry_items:
                        s_abs = os.path.abspath(r["src"])
                        prior_stem = os.path.splitext(os.path.basename(r["out"]))[0]
                        retry_map[s_abs] = old_map.get(s_abs, prior_stem) + "_small"
                    retry_extra["stem_map"] = retry_map
                    self._job_queue.append((unmet_srcs, action_id, retry_extra))
                    self._update_queue_tray_action()

        logger = self.__dict__.get("_logger")
        if logger is not None:
            if success:
                logger.info("Job finished OK (action=%s, outputs=%d)", action_id, len(created or []))
            else:
                logger.warning("Job ended without success (action=%s): %s", action_id, message)

        if success and self.cfg.get("open_folder_after", False) and out_dir and os.path.isdir(out_dir) and IS_WINDOWS:
            try:
                os.startfile(out_dir)
            except Exception:
                pass

        if self.__dict__.get("_job_queue") and not self.__dict__.get("_queue_scheduled"):
            self._queue_scheduled = True
            QTimer.singleShot(80, lambda: self._run_next_queued_job())

    def _run_next_queued_job(self):
        q = self.__dict__.get("_job_queue")
        if not q:
            self._queue_scheduled = False
            return
        if self.worker is not None and self.worker.isRunning():
            QTimer.singleShot(30, lambda: self._run_next_queued_job())
            return
        self._queue_scheduled = False
        files, action, extra = q.pop(0)
        self._update_queue_tray_action()
        self._start_conversion(files, action, extra)

    def _record_history(self, action_id, created_paths):
        if self.cfg.get("no_history", False):
            return
        now_s = datetime.datetime.now().strftime("%H:%M:%S")
        for p in created_paths:
            self.history.insert(0, {"time": now_s, "action": action_id, "output": p})
        limit = max(50, int(self.cfg.get("history_limit", 100)))
        self.history = self.history[:limit]
        save_history(self.history, limit=limit)
        if self.dashboard is not None:
            self.dashboard.refresh_history(self.history)

    # --- WATCH FOLDERS ---
    def _init_watch_snapshots(self):
        self._watch_seen = {}
        self._watch_pending = {}
        for rule in self.cfg.get("watch_folders", []):
            folder = rule.get("folder", "")
            if os.path.isdir(folder):
                try:
                    self._watch_seen[folder] = set(os.listdir(folder))
                except OSError:
                    self._watch_seen[folder] = set()

    def _is_watch_file_stable_and_readable(self, full_path):
        """
        Requires identical (size, mtime) across 2 consecutive poll ticks AND
        a successful read-open check before dispatching (prevents half-copied files).
        """
        norm_p = _norm_watch_path(full_path)
        try:
            st = os.stat(full_path)
        except OSError:
            self._watch_pending.pop(norm_p, None)
            return False
        sig = (st.st_size, int(st.st_mtime))
        prev_entry = self._watch_pending.get(norm_p)
        if prev_entry is None or prev_entry[0] != sig:
            self._watch_pending[norm_p] = (sig, 1)
            return False
        count = prev_entry[1] + 1
        self._watch_pending[norm_p] = (sig, count)
        if count < 2:
            return False
        # Verify the file is readable and not exclusively locked by a writer
        try:
            with open(full_path, "rb") as fh:
                fh.read(1)
        except OSError:
            return False
        return True

    def _poll_watch_folders(self):
        if self.worker is not None and self.worker.isRunning():
            return
        for rule in self.cfg.get("watch_folders", []):
            if not rule.get("enabled", True):
                continue
            folder = rule.get("folder", "")
            action = rule.get("action", "")
            if not folder or not os.path.isdir(folder) or not action:
                continue
            prev = self._watch_seen.get(folder)
            if prev is None:
                try:
                    self._watch_seen[folder] = set(os.listdir(folder))
                except OSError:
                    self._watch_seen[folder] = set()
                continue
            try:
                cur = set(os.listdir(folder))
            except Exception:
                continue
            # Clean deleted files from seen/pending sets
            removed = prev - cur
            for rm_name in removed:
                prev.discard(rm_name)
                removed_path = _norm_watch_path(os.path.join(folder, rm_name))
                self._watch_pending.pop(removed_path, None)
                self._watch_retries.pop(removed_path, None)
                self._watch_ignored.pop(removed_path, None)

            ext_filter = _parse_watch_extensions(rule.get("extensions", ""))
            ready_paths = []
            for name in sorted(cur - prev):
                full_p = os.path.join(folder, name)
                if not os.path.isfile(full_p):
                    continue
                ext_low = os.path.splitext(name)[1].lower()
                if ext_low in WATCH_IGNORE_EXTS:
                    continue
                norm_p = _norm_watch_path(full_p)
                if norm_p in self._watch_ignored:
                    prev.add(name)
                    continue
                if self._watch_retries.get(norm_p, 0) >= WATCH_MAX_RETRIES:
                    prev.add(name)
                    continue
                if not _matches_watch_extensions(name, ext_filter):
                    prev.add(name)
                    continue
                if self._is_watch_file_stable_and_readable(full_p):
                    ready_paths.append(full_p)
                    prev.add(name)
                    self._watch_pending.pop(norm_p, None)

            self._watch_seen[folder] = prev
            if ready_paths:
                self._start_conversion(ready_paths, action, {"watch_rule": dict(rule)})
                break

    def _apply_new_settings(self, new_cfg):
        old_lang = str(self.cfg.get("language", "id"))
        old_visual = (
            self.cfg.get("theme_file"),
            self.cfg.get("theme_mode"),
            self.cfg.get("custom_accent", ""),
            int(self.cfg.get("corner_radius", 14)),
            int(self.cfg.get("ui_scale", 100)),
        )
        old_watch = list(self.cfg.get("watch_folders", []))
        self.cfg = dict(new_cfg)
        save_config(self.cfg)
        new_visual = (
            self.cfg.get("theme_file"),
            self.cfg.get("theme_mode"),
            self.cfg.get("custom_accent", ""),
            int(self.cfg.get("corner_radius", 14)),
            int(self.cfg.get("ui_scale", 100)),
        )
        visual_changed = (new_visual != old_visual)
        if visual_changed:
            self.palette = load_theme_palette(
                self.cfg["theme_file"],
                self.cfg["theme_mode"],
                self.cfg.get("custom_accent", ""),
            )
            self.donut.update_palette(self.palette)
            self.badge.update_palette(self.palette)
        self.donut.disabled_actions = list(self.cfg.get("disabled_actions", []))
        self.donut.apply_look(self.cfg)
        self.badge.set_ring_style(self.cfg.get("progress_ring_style", "arc"))
        self.badge.setVisible(bool(self.cfg.get("show_floating_badge", False)))
        self.toast.update_config(self.palette, self.cfg)
        self.tray.setVisible(bool(self.cfg.get("show_tray_icon", True)))
        self.monitor.drag_enabled = bool(self.cfg.get("ctrl_drag_enabled", True))
        self.monitor.hold_enabled = bool(self.cfg.get("ctrl_hold_enabled", False))
        self.monitor.hold_ms = int(self.cfg.get("ctrl_hold_ms", 500))
        self.monitor.allow_late_modifier = bool(self.cfg.get("allow_late_modifier", True))
        self.monitor.drag_modifiers = list(self.cfg.get("drag_modifiers", ["Ctrl"]))
        self.monitor.drag_mouse_button = str(self.cfg.get("drag_mouse_button", "left"))
        self.monitor.drag_scope = str(self.cfg.get("drag_scope", "explorer"))
        self.monitor.chord_scope = str(self.cfg.get("chord_scope", "explorer"))
        self.monitor.set_excluded_apps(self.cfg.get("excluded_apps", []))
        self.monitor.trigger_modifier = str(self.cfg.get("trigger_modifier", "ctrl"))
        self.monitor.chord_enabled = bool(self.cfg.get("key_chord_enabled", True))
        self.monitor.flip_key = str(self.cfg.get("flip_key", "tab"))
        self.monitor.set_custom_hotkey(str(self.cfg.get("custom_hotkey", "Ctrl")))
        if list(self.cfg.get("watch_folders", [])) != old_watch:
            self._init_watch_snapshots()
        new_lang = str(self.cfg.get("language", "id"))
        if self.dashboard is not None:
            if new_lang != old_lang:
                old_dash = self.dashboard
                cur_page = old_dash.stack.currentIndex()
                geo = old_dash.geometry()
                new_dash = MainDashboardWindow(self.cfg, self.history, self.palette)
                new_dash.files_submitted.connect(self._on_dashboard_files)
                new_dash.settings_saved.connect(self._apply_new_settings)
                new_dash.history_cleared.connect(self._on_history_cleared)
                new_dash.browse_requested.connect(self._browse_files_manual)
                new_dash.setGeometry(geo)
                new_dash._switch_page(cur_page)
                new_dash.show()
                old_dash.hide()
                old_dash.deleteLater()
                self.dashboard = new_dash
                self._build_tray_menu()
            elif visual_changed:
                self.dashboard.apply_palette(self.palette)
        elif visual_changed:
            self.app.setStyleSheet(build_app_stylesheet(
                self.palette,
                radius=int(self.cfg.get("corner_radius", 14)),
                scale_pct=int(self.cfg.get("ui_scale", 100)),
            ))

    def _quit_app(self):
        self.watch_timer.stop()
        q = self.__dict__.get("_job_queue")
        if q:
            for _fs, _aid, ex in q:
                if isinstance(ex, dict):
                    ex.pop("password", None)
            q.clear()
        if self.worker is not None and self.worker.isRunning():
            self.worker.cancel()
            self.worker.wait(3000)
        logger = self.__dict__.get("_logger")
        if logger is not None:
            logger.info("Filee Classic shutting down cleanly")
        self.monitor.stop()
        self.monitor.wait(800)
        self.tray.hide()
        self.app.quit()


# ---------------------------------------------------------------------------
# CLI MODE (Matches `filee convert input --to format`)
# ---------------------------------------------------------------------------
def run_cli_mode(argv):
    if "--help" in argv or "-h" in argv or len(argv) < 2:
        print("Filee Win7 CLI Usage:")
        print("  Filee_Win7.exe convert <files...> --to <png|jpg|webp|pdf|tiff|bmp|ico|mp4|mp3|wav|flac|zip>")
        return 0
    if argv[0].lower() == "convert":
        target = ""
        files = []
        i = 1
        while i < len(argv):
            if argv[i] in ("--to", "-t") and i + 1 < len(argv):
                target = argv[i + 1].lower().lstrip(".")
                i += 2
            else:
                matched = glob.glob(argv[i])
                files.extend(matched if matched else [argv[i]])
                i += 1
        action_map = {
            "png": "img_png", "jpg": "img_jpg", "jpeg": "img_jpg", "webp": "img_webp",
            "tiff": "img_tiff", "bmp": "img_bmp", "ico": "img_ico", "pdf": "img_pdf",
            "mp4": "media_mp4", "mp3": "media_mp3", "wav": "media_wav", "flac": "media_flac",
            "zip": "zip_pack", "rar": "rar_pack", "txt": "pdf_to_txt",
        }
        aid = action_map.get(target)
        if not aid or not files:
            print("[ERROR] Target format atau file tidak valid.")
            return 1
        # Smart override if input is PDF and target is PNG/JPG
        if all(f.lower().endswith(".pdf") for f in files):
            if target == "png":
                aid = "pdf_to_png"
            elif target in ("jpg", "jpeg"):
                aid = "pdf_to_jpg"
            elif target == "tiff":
                aid = "pdf_to_tiff"
            elif target == "pdf":
                aid = "pdf_merge"
        app = QtWidgets.QApplication(sys.argv)
        cfg = load_config()
        worker = ConversionWorker(files, aid, cfg)
        result = {"ok": False, "msg": ""}
        worker.finished_batch.connect(lambda ok, msg, _d, _c: result.update({"ok": ok, "msg": msg}))
        worker.run()
        print(ui_text(result["msg"], cfg.get("language", "id")))
        return 0 if result["ok"] else 1
    return 0


def send_to_running_instance(file_args):
    sock = QLocalSocket()
    sock.connectToServer(IPC_SERVER_NAME)
    if sock.waitForConnected(250):
        if file_args:
            payload = "\n".join(os.path.abspath(p) for p in file_args if os.path.exists(p))
        else:
            payload = "__OPEN_HOME__"
        if payload:
            sock.write(payload.encode("utf-8"))
            sock.flush()
            sock.waitForBytesWritten(300)
        sock.disconnectFromServer()
        return True
    return False


def main():
    args = sys.argv[1:]
    if args and args[0].lower() in ("convert", "--help", "-h"):
        sys.exit(run_cli_mode(args))

    file_args = [a for a in args if os.path.exists(a)]
    if send_to_running_instance(file_args):
        sys.exit(0)

    QtWidgets.QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QtWidgets.QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    app = QtWidgets.QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    ctrl = FileeApplicationController(app)
    tray_only = any(a.lower() in ("--tray", "--minimized", "-m") for a in args)
    if file_args:
        ctrl.enqueue_cli_files(file_args)
    else:
        if not tray_only:
            ctrl.open_dashboard()
        trig_mode = str(ctrl.cfg.get("trigger_modifier", "ctrl"))
        hk_lbl = str(ctrl.cfg.get("custom_hotkey", "Ctrl"))
        en = str(ctrl.cfg.get("language", "id")) == "en"
        if trig_mode == "custom":
            tray_hint = "Shortcut: {0}".format(hk_lbl) if en else "Pintasan: {0}".format(hk_lbl)
        else:
            tray_hint = "Ctrl + Drag in Explorer" if en else "Ctrl + Seret file di Explorer"
        if tray_only:
            ctrl._notify(
                "Filee Classic Ready" if en else "Filee Classic Aktif",
                tray_hint,
                kind="info",
                duration_ms=2200,
            )

    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
