# -*- coding: utf-8 -*-
"""
Comprehensive Fase 1 (P0) Hardening Verification Suite.
Tests:
  P0.1 Watch Folder: temp-ext skip, 2-tick stability & readability, paused rule,
       extension filter, anti-loop (_watch_ignored), bounded retries.
  P0.2 Security: Filee Connect session token, 403 without/wrong token, optional PIN,
       rotate_token() invalidation, default LAN bind scope; Zip-Slip blocking on ZIP & py7zr helper.
  P0.3 Storage & Config & Installer consistency: dual-mode storage (installed vs portable.flag),
       read-only portable warning with NO silent fallback, atomic JSON write (no .tmp leftover),
       config schema whitelist + external exe path flagging, save_history(limit), installer checks.
  P0.4 Safe Cancellation & Shutdown: ConversionWorker.cancel() mid-batch and subprocess kill,
       .filee_part cleanup, empty created_files on cancel.
"""

import os
import sys
import json
import time
import shutil
import zipfile
import tempfile
import urllib.request
import urllib.error

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from PyQt5 import QtWidgets, QtCore
from PIL import Image

from filee_core import win7_compat as wc
from filee_core import converters as conv
from filee_core import tools_ui as tui
import filee_win7 as appmod


def assert_true(cond, msg):
    if not cond:
        raise AssertionError("FAIL: " + msg)
    print("  [OK]", msg)


def test_p0_3_storage_and_config(tmp):
    print("\n=== [P0.3] Dual-Mode Storage, Atomic JSON, Config Validation & History Limit ===")

    # 1. Installed mode (no portable.flag)
    inst_dir = os.path.join(tmp, "app_installed")
    os.makedirs(inst_dir, exist_ok=True)
    mode, data_dir, writable, warn = wc.resolve_storage_dir(inst_dir)
    assert_true(mode == "installed", "No portable.flag -> installed mode")
    assert_true(data_dir.lower().endswith(os.path.join("filee")), "Installed mode uses AppData\\Filee")
    assert_true(writable is True and warn == "", "Installed mode writable with no warning")

    # 2. Portable mode (with portable.flag)
    port_dir = os.path.join(tmp, "app_portable")
    os.makedirs(port_dir, exist_ok=True)
    with open(os.path.join(port_dir, wc.PORTABLE_FLAG_NAME), "w") as f:
        f.write("")
    mode2, data_dir2, writable2, warn2 = wc.resolve_storage_dir(port_dir)
    assert_true(mode2 == "portable", "portable.flag present -> portable mode")
    assert_true(
        os.path.normcase(data_dir2) == os.path.normcase(os.path.join(port_dir, "filee_data")),
        "Portable mode resolves to filee_data next to EXE",
    )
    assert_true(writable2 is True and warn2 == "", "Writable portable folder succeeds without warning")

    # 3. Portable mode UNWRITABLE (simulate by placing a regular file where filee_data dir must be)
    ro_dir = os.path.join(tmp, "app_portable_ro")
    os.makedirs(ro_dir, exist_ok=True)
    with open(os.path.join(ro_dir, wc.PORTABLE_FLAG_NAME), "w") as f:
        f.write("")
    # Block directory creation by creating a file named 'filee_data'
    with open(os.path.join(ro_dir, "filee_data"), "w") as f:
        f.write("blocker")
    mode3, data_dir3, writable3, warn3 = wc.resolve_storage_dir(ro_dir)
    assert_true(mode3 == "portable", "Unwritable portable still reports portable mode")
    assert_true(writable3 is False and len(warn3) > 10, "Unwritable portable sets writable=False and explicit warning")
    assert_true(
        os.path.normcase(data_dir3) == os.path.normcase(os.path.join(ro_dir, "filee_data")),
        "Unwritable portable does NOT silently fall back to AppData/Temp",
    )

    # 4. Atomic JSON write leaves no .tmp files
    jpath = os.path.join(tmp, "atomic_test.json")
    wc._atomic_write_json(jpath, {"hello": "world", "n": 42})
    with open(jpath, "r", encoding="utf-8") as f:
        loaded = json.load(f)
    assert_true(loaded == {"hello": "world", "n": 42}, "Atomic JSON write reads back cleanly")
    leftovers = [n for n in os.listdir(tmp) if n.endswith(".tmp")]
    assert_true(len(leftovers) == 0, "Atomic JSON write leaves zero .tmp files")

    # 5. Config validation & sanitization
    dirty_cfg = {
        "language": "invalid_lang",
        "jpeg_quality": 9999,
        "pdf_dpi": 5,
        "history_limit": 99999,
        "evil_unknown_key": "injected",
        "ffmpeg_path": r"C:\evil\fake_ffmpeg.exe",
        "watch_folders": [
            {"folder": tmp, "action": "img_png", "enabled": False, "extensions": "*.jpg;*.png"},
            {"folder": "", "action": "img_png"},
            "garbage",
        ],
    }
    clean_cfg, warns, ext_paths = wc.validate_and_sanitize_config(dirty_cfg)
    assert_true("evil_unknown_key" not in clean_cfg, "Unknown keys dropped by whitelist")
    assert_true(clean_cfg["language"] == wc.DEFAULT_CONFIG["language"], "Invalid language rejected")
    assert_true(clean_cfg["jpeg_quality"] == 100, "jpeg_quality clamped to max 100")
    assert_true(clean_cfg["pdf_dpi"] == 72, "pdf_dpi clamped to min 72")
    assert_true(clean_cfg["history_limit"] == 2000, "history_limit clamped to max 2000")
    assert_true("ffmpeg_path" in ext_paths, "External exe path flagged for user confirmation")
    assert_true(len(clean_cfg["watch_folders"]) == 1, "Invalid watch_folders entries filtered")
    assert_true(clean_cfg["watch_folders"][0]["enabled"] is False, "Watch rule enabled flag preserved")
    assert_true(clean_cfg["watch_folders"][0]["extensions"] == "*.jpg;*.png", "Watch rule extensions preserved")

    # 6. save_history honors limit parameter
    old_hist_file = wc.HISTORY_PATH
    old_writable = wc.STORAGE_WRITABLE
    try:
        wc.HISTORY_PATH = os.path.join(tmp, "hist_test.json")
        wc.STORAGE_WRITABLE = True
        big_hist = [{"time": "10:00:00", "action": "img_png", "output": f"f{i}.png"} for i in range(120)]
        ok_save = wc.save_history(big_hist, limit=60)
        assert_true(ok_save is True, "save_history returned True")
        reloaded = wc.load_history()
        assert_true(len(reloaded) == 60, f"save_history respected limit=60 (got {len(reloaded)})")
    finally:
        wc.HISTORY_PATH = old_hist_file
        wc.STORAGE_WRITABLE = old_writable

    # 7. Installer & build & README checks
    with open(os.path.join(ROOT, "installer", "Filee_Win7_Setup.iss"), "r", encoding="utf-8") as f:
        iss = f.read()
    assert_true("users-modify" not in iss, "Inno Setup no longer grants users-modify on {app}")
    assert_true("{userappdata}\\Filee" not in iss, "Inno Setup no longer wipes {userappdata}\\Filee unconditionally")
    with open(os.path.join(ROOT, "installer", "SetupWizard.cs"), "r", encoding="utf-8") as f:
        cs = f.read()
    assert_true("deleteSettingsOnUninstall = false;" in cs, "SetupWizard.cs defaults deleteSettingsOnUninstall to false")
    assert_true("cbDelSettings.Checked = false;" in cs, "SetupWizard.cs unchecks delete-settings box by default")
    assert_true("cbStartup.Checked = true;" in cs, "Native installer enables background startup by default")
    assert_true('Process.Start(installedExe, "--tray")' in cs, "Native installer starts Filee hidden in tray mode")
    assert_true('rk.DeleteValue(Program.RunValueName, false);' in cs, "Native installer clears prior Filee startup when disabled")
    py_setup = open(os.path.join(ROOT, "installer", "setup_wizard.py"), encoding="utf-8").read()
    assert_true("cb_launch.setChecked(True)" in py_setup and 'installed_exe, "--tray"' in py_setup,
                "Python installer starts Filee hidden in tray mode after setup")
    assert_true("RegDeleteValue(HKCU, 'Software\\Microsoft\\Windows\\CurrentVersion\\Run', 'FileeWin7Portable');" in iss,
                "Inno installer clears prior Filee startup when task is disabled")
    assert_true('Parameters: "--tray"' in iss, "Inno installer starts Filee in tray mode after setup")
    with open(os.path.join(ROOT, "build_exe.bat"), "r", encoding="utf-8") as f:
        bat = f.read()
    assert_true(r"dist\Filee_Win7\Filee_Win7.exe" in bat, "build_exe.bat prints accurate --onedir output path")


def test_p0_2_security(tmp, qt_app):
    print("\n=== [P0.2] Filee Connect Auth/PIN/Token & Zip-Slip Protection ===")

    # 1. Zip-Slip validation helper & ZIP extraction attack
    extract_root = os.path.join(tmp, "ext_root")
    os.makedirs(extract_root, exist_ok=True)
    for bad_name in ("../../evil.txt", "../outside.txt", "/etc/passwd", "\\\\server\\share\\x", "C:\\Windows\\evil.dll", "a/../../b"):
        threw = False
        try:
            conv.validate_safe_extract_member(extract_root, bad_name)
        except RuntimeError:
            threw = True
        assert_true(threw, f"validate_safe_extract_member blocks {bad_name!r}")

    evil_zip = os.path.join(tmp, "evil_slip.zip")
    with zipfile.ZipFile(evil_zip, "w") as zf:
        zf.writestr("../../pwned_slip.txt", "BAD")
    w_slip = conv.ConversionWorker([evil_zip], "zip_extract", dict(wc.DEFAULT_CONFIG))
    slip_res = []
    w_slip.finished_batch.connect(lambda ok, msg, odir, cr: slip_res.append((ok, msg, cr)))
    w_slip.run()
    assert_true(len(slip_res) == 1 and slip_res[0][0] is False, "Zip-Slip .zip extraction fails cleanly")
    assert_true("Zip-Slip" in slip_res[0][1], "Zip-Slip error explicitly mentions Zip-Slip")
    assert_true(not os.path.exists(os.path.join(tmp, "pwned_slip.txt")), "Zip-Slip wrote nothing outside target dir")

    # 2. Filee Connect security (token, 403, PIN, rotate_token, bind scope)
    sample_f = os.path.join(tmp, "share_me.txt")
    with open(sample_f, "w", encoding="utf-8") as f:
        f.write("SECRET_PAYLOAD_OK")

    dlg = tui.FileeConnectDialog([sample_f])
    try:
        assert_true(dlg.cb_bind.currentData() is False, "Filee Connect defaults to LAN IP bind scope (not 0.0.0.0)")
        port = dlg.server.server_address[1]
        host = dlg._lan_ip or "127.0.0.1"
        base = f"http://{host}:{port}"
        tok1 = dlg._session_token
        assert_true(len(tok1) >= 16, "Session token is cryptographically long")

        def _http_status(url, headers=None):
            req = urllib.request.Request(url, headers=headers or {})
            try:
                with urllib.request.urlopen(req, timeout=3) as resp:
                    return resp.status, resp.read()
            except urllib.error.HTTPError as e:
                return e.code, e.read()

        # Root '/' must be 403
        st_root, _ = _http_status(base + "/")
        assert_true(st_root == 403, "Root '/' without token returns 403 Forbidden")

        # Invalid token must be 403
        st_bad, _ = _http_status(base + "/s/wrongtoken12345/")
        assert_true(st_bad == 403, "Invalid session token returns 403 Forbidden")

        # Valid token returns 200 and downloads file
        st_ok, body_ok = _http_status(base + f"/s/{tok1}/")
        assert_true(st_ok == 200 and b"share_me.txt" in body_ok, "Valid session token returns 200 listing")
        st_dl, body_dl = _http_status(base + f"/s/{tok1}/dl/0")
        assert_true(st_dl == 200 and body_dl == b"SECRET_PAYLOAD_OK", "Valid session token downloads file")

        # Optional PIN enforcement
        dlg.ed_pin.setText("2580")
        st_nopin, _ = _http_status(base + f"/s/{tok1}/dl/0")
        assert_true(st_nopin == 403, "Download without PIN returns 403 when PIN is set")
        st_badpin, _ = _http_status(base + f"/s/{tok1}/dl/0?pin=9999")
        assert_true(st_badpin == 403, "Download with wrong PIN returns 403")
        st_okpin, body_pin = _http_status(base + f"/s/{tok1}/dl/0?pin=2580")
        assert_true(st_okpin == 200 and body_pin == b"SECRET_PAYLOAD_OK", "Download with correct PIN returns 200")
        st_hdrpin, _ = _http_status(base + f"/s/{tok1}/dl/0", headers={"X-Filee-Pin": "2580"})
        assert_true(st_hdrpin == 200, "Download with X-Filee-Pin header returns 200")

        # Token rotation invalidates previous token
        dlg.rotate_token()
        tok2 = dlg._session_token
        assert_true(tok2 != tok1, "rotate_token() generates a new token")
        st_old, _ = _http_status(base + f"/s/{tok1}/dl/0?pin=2580")
        assert_true(st_old == 403, "Old token returns 403 after rotate_token()")
        st_new, _ = _http_status(base + f"/s/{tok2}/dl/0?pin=2580")
        assert_true(st_new == 200, "New rotated token returns 200")
    finally:
        dlg.close()


def test_p0_1_watch_folder(tmp):
    print("\n=== [P0.1] Watch Folder Anti-Loop, 2-Tick Stability, Filters & Bounded Retries ===")

    wf_dir = os.path.join(tmp, "watch_in")
    os.makedirs(wf_dir, exist_ok=True)

    # Lightweight controller harness without starting real threads/tray
    ctrl = appmod.FileeApplicationController.__new__(appmod.FileeApplicationController)
    ctrl.worker = None
    ctrl._act_cancel_job = None
    ctrl._watch_seen = {}
    ctrl._watch_ignored = {}
    ctrl._watch_pending = {}
    ctrl._watch_retries = {}
    ctrl._watch_active_inputs = []
    dispatched = []

    def _fake_start(files, action, extra=None):
        dispatched.append((list(files), action, dict(extra or {})))
        ctrl._watch_active_inputs = list(files)

    ctrl._start_conversion = _fake_start
    ctrl.cfg = {
        "watch_folders": [
            {"folder": wf_dir, "action": "img_png", "enabled": True, "extensions": "*.jpg; *.jpeg"}
        ],
        "show_floating_badge": False,
        "no_history": True,
        "language": "en",
    }
    ctrl.badge = type("B", (), {"set_progress": lambda *a: None, "hide": lambda *a: None})()
    ctrl._notify = lambda *a, **k: None
    ctrl._init_watch_snapshots()

    # 1. Temp files (.crdownload / .part / .filee_part) must be ignored
    for tname in ("dl.crdownload", "dl.part", "out.jpg.filee_part", "notes.txt"):
        with open(os.path.join(wf_dir, tname), "wb") as f:
            f.write(b"data")
    ctrl._poll_watch_folders()
    ctrl._poll_watch_folders()
    assert_true(len(dispatched) == 0, "Temp files & non-matching extensions (.txt) are ignored")

    # 2. New valid JPG requires 2 stable ticks (NOT dispatched on tick 1)
    jpg_p = os.path.join(wf_dir, "photo.jpg")
    Image.new("RGB", (64, 64), (200, 50, 50)).save(jpg_p, "JPEG")
    ctrl._poll_watch_folders()
    assert_true(len(dispatched) == 0, "New file waits on tick 1 for stability")
    ctrl._poll_watch_folders()
    assert_true(len(dispatched) == 1 and dispatched[0][0] == [jpg_p], "File dispatched after 2 consecutive stable ticks")

    # 3. Anti-loop: output created in SAME watched folder is NEVER reprocessed
    out_jpg_same_folder = os.path.join(wf_dir, "photo_converted.jpg")
    Image.new("RGB", (64, 64), (50, 200, 50)).save(out_jpg_same_folder, "JPEG")
    ctrl._on_conversion_finished(
        "img_png", True, "Done", wf_dir, [out_jpg_same_folder], {"watch_rule": ctrl.cfg["watch_folders"][0]}
    )
    ctrl._poll_watch_folders()
    ctrl._poll_watch_folders()
    ctrl._poll_watch_folders()
    assert_true(len(dispatched) == 1, "Filee output in same_folder is NEVER re-triggered (anti-loop verified)")

    # 4. Paused rule (enabled=False) does not trigger
    ctrl.cfg["watch_folders"][0]["enabled"] = False
    jpg2 = os.path.join(wf_dir, "paused_test.jpg")
    Image.new("RGB", (32, 32), (10, 10, 200)).save(jpg2, "JPEG")
    ctrl._poll_watch_folders()
    ctrl._poll_watch_folders()
    assert_true(len(dispatched) == 1, "Paused Watch Folder rule does not dispatch")

    # 5. Bounded retry: failing file retries up to WATCH_MAX_RETRIES (2) and then stops
    ctrl.cfg["watch_folders"][0]["enabled"] = True
    bad_jpg = os.path.join(wf_dir, "broken.jpg")
    with open(bad_jpg, "wb") as f:
        f.write(b"not a real jpeg")
    # Wait for paused_test + broken to be dispatched, fail broken twice
    dispatched.clear()
    ctrl._watch_seen[wf_dir].add("paused_test.jpg")
    for attempt in range(4):
        ctrl._poll_watch_folders()
        ctrl._poll_watch_folders()
        if dispatched and dispatched[-1][0] == [bad_jpg]:
            ctrl._on_conversion_finished(
                "img_png", False, "Corrupt JPEG", wf_dir, [], {"watch_rule": ctrl.cfg["watch_folders"][0]}
            )
    bad_runs = [d for d in dispatched if d[0] == [bad_jpg]]
    assert_true(len(bad_runs) == appmod.WATCH_MAX_RETRIES, f"Failing watch file stops after {appmod.WATCH_MAX_RETRIES} retries (ran {len(bad_runs)}x)")

    os.unlink(bad_jpg)
    ctrl._poll_watch_folders()
    Image.new("RGB", (32, 32), "green").save(bad_jpg, "JPEG")
    ctrl._poll_watch_folders()
    ctrl._poll_watch_folders()
    assert_true(len([d for d in dispatched if d[0] == [bad_jpg]]) == len(bad_runs) + 1,
                "A previously failed file can be replaced by a new file with the same name")


def test_p0_4_cancellation(tmp):
    print("\n=== [P0.4] Safe Cancellation, Subprocess Kill & .filee_part Cleanup ===")

    # 1. Mid-batch cancellation removes .filee_part and returns empty created_files
    src_imgs = []
    for i in range(6):
        p = os.path.join(tmp, f"cancel_img_{i}.png")
        Image.new("RGB", (400, 400), (i * 30, 100, 150)).save(p, "PNG")
        src_imgs.append(p)

    cfg = dict(wc.DEFAULT_CONFIG)
    cfg["output_mode"] = "custom_folder"
    out_dir = os.path.join(tmp, "cancel_out")
    os.makedirs(out_dir, exist_ok=True)
    cfg["custom_output_dir"] = out_dir

    worker = conv.ConversionWorker(src_imgs, "zip_pack", cfg)
    results = []
    worker.finished_batch.connect(lambda ok, msg, odir, cr: results.append((ok, msg, odir, cr)))
    # Cancel immediately before run completes (after first progress emit)
    worker.progress_changed.connect(lambda pct, _m: worker.cancel())
    worker.run()
    assert_true(len(results) == 1 and results[0][0] is False, "Cancelled zip_pack reports success=False")
    assert_true(results[0][3] == [], "Cancelled job reports empty created_files (no false success)")
    leftover_parts = [f for f in os.listdir(out_dir) if f.endswith(".filee_part") or f.endswith(".zip")]
    assert_true(len(leftover_parts) == 0, f"Cancelled zip_pack leaves zero .filee_part/.zip artifacts (found {leftover_parts})")

    # 2. Active subprocess termination via cancel()
    sub_worker = conv.ConversionWorker([src_imgs[0]], "zip_pack", cfg)
    t0 = time.time()

    def _cancel_soon():
        time.sleep(0.35)
        sub_worker.cancel()

    import threading
    t_canc = threading.Thread(target=_cancel_soon, daemon=True)
    t_canc.start()
    cancelled_caught = False
    try:
        sub_worker._run_subprocess_hidden([sys.executable, "-c", "import time; time.sleep(10)"])
    except conv._ConversionCancelled:
        cancelled_caught = True
    elapsed = time.time() - t0
    t_canc.join(timeout=2)
    assert_true(cancelled_caught, "Active subprocess raised _ConversionCancelled when cancel() called")
    assert_true(elapsed < 3.0, f"Subprocess terminated promptly ({elapsed:.2f}s < 3.0s)")


def main():
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv)
    tmp = tempfile.mkdtemp(prefix="filee_p0_test_")
    try:
        test_p0_3_storage_and_config(tmp)
        test_p0_2_security(tmp, app)
        test_p0_1_watch_folder(tmp)
        test_p0_4_cancellation(tmp)
        print("\nALL_P0_HARDENING_TESTS_PASSED!")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
