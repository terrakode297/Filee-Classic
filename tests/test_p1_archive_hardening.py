# -*- coding: utf-8 -*-
"""
Phase 2 (P1) Archive Hardening Regression Suite (T1 - T11).
Covers:
  T1  Cancellation during split archive creation -> zero partial volumes or work dirs left
  T2  Verification failure (verify_after=True) -> zero corrupt volumes committed
  T3  Overwrite=True with shrinking volume count (4 -> 2) -> excess old volumes deleted cleanly
  T4  Overwrite=True commit failure mid-transfer -> partial new volumes removed & old set restored
  T5  Overwrite=True single archive -> clean replacement (no append of old archive entries)
  T6  Overwrite=False orphan/padded volume collision + TOCTOU pre-commit shift
  T7  7za.exe full password matrix (create, test, list, extract) for ZIP AES-256 & 7z (-mhe=on)
      with special passwords ('-', spaces, quotes, special chars) + zero password in argv
  T8  Separate RAR engine contract check (Rar.exe CLI vs WinRAR.exe GUI vs absent)
  T9  Secret redaction in stdout/stderr/error, DEVNULL anti-hang, single-write stdin, callback strip
  T10 5-status archive inspection (ok / encrypted / corrupt / missing_volumes / unsupported_or_timeout)
      + ArchivePasswordDialog cancel safety + ZIP AES-256 note in ArchiveDialog
  T11 Subprocess & archive inspection timeout handling
"""

import os
import sys
import time
import shutil
import zipfile
import tempfile
import threading
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from PyQt5 import QtWidgets

from filee_core import win7_compat as wc
from filee_core import output_naming as onm
from filee_core import converters as conv
from filee_core import tools_ui as tui
import filee_win7 as appmod


def assert_true(cond, msg):
    if not cond:
        raise AssertionError("FAIL: " + msg)
    print("  [OK]", msg)


def _run_worker(worker):
    res = []
    worker.finished_batch.connect(lambda ok, msg, odir, cr: res.append((ok, msg, odir, cr)))
    worker.run()
    assert_true(len(res) == 1, "Worker emitted exactly one finished_batch signal")
    return res[0]


def test_t1_cancel_mid_split(tmp):
    print("\n=== [T1] Split-Volume Cancellation Leaves Zero Partial Files ===")
    out_dir = os.path.join(tmp, "t1_out")
    os.makedirs(out_dir, exist_ok=True)
    # Create ~2 MB random payload so 7za split takes long enough for mid-run cancellation
    payload = os.path.join(tmp, "t1_big.bin")
    with open(payload, "wb") as f:
        f.write(os.urandom(2 * 1024 * 1024))

    cfg = dict(wc.DEFAULT_CONFIG)
    w = conv.ConversionWorker(
        [payload],
        "zip_pack",
        cfg,
        extra_params={
            "archive_mode": "combined",
            "output_stem": "CancelSplit",
            "output_dir": out_dir,
            "split_bytes": 200_000,
            "compression_level": 9,
            "verify_after": True,
        },
    )

    orig_run_sub = w._run_subprocess_hidden

    def _cancel_while_running(cmd, **kwargs):
        # Cancel shortly after subprocess launches
        t = threading.Thread(target=lambda: (time.sleep(0.05), w.cancel()), daemon=True)
        t.start()
        return orig_run_sub(cmd, **kwargs)

    w._run_subprocess_hidden = _cancel_while_running
    ok, msg, _od, created = _run_worker(w)
    assert_true(ok is False and created == [], f"Cancelled split reported failure & empty created_files ({msg})")
    leftovers = os.listdir(out_dir)
    assert_true(leftovers == [], f"Zero partial volumes or .fw_ work dirs left in out_dir (found: {leftovers})")


def test_t2_verify_failure_cleanup(tmp):
    print("\n=== [T2] Verification Failure Leaves Zero Corrupt Volumes ===")
    out_dir = os.path.join(tmp, "t2_out")
    os.makedirs(out_dir, exist_ok=True)
    src = os.path.join(tmp, "t2_data.bin")
    with open(src, "wb") as f:
        f.write(os.urandom(250_000))

    w = conv.ConversionWorker(
        [src],
        "zip_pack",
        dict(wc.DEFAULT_CONFIG),
        extra_params={
            "output_stem": "BadVerify",
            "output_dir": out_dir,
            "split_bytes": 100_000,
            "verify_after": True,
        },
    )
    orig_sub = w._run_subprocess_hidden

    def _fail_on_verify(cmd, **kwargs):
        if len(cmd) >= 2 and cmd[1] == "t":
            raise RuntimeError("Simulated CRC integrity failure")
        return orig_sub(cmd, **kwargs)

    w._run_subprocess_hidden = _fail_on_verify
    ok, msg, _od, created = _run_worker(w)
    assert_true(ok is False and created == [], "Failed verify reports failure & empty created_files")
    assert_true(os.listdir(out_dir) == [], f"Zero files committed to out_dir on verify fail (found: {os.listdir(out_dir)})")


def test_t3_t4_t5_overwrite_and_recovery(tmp):
    print("\n=== [T3, T4, T5] Overwrite Volume Shrink, Commit-Fail Recovery & Single No-Append ===")
    out_dir = os.path.join(tmp, "t345_out")
    os.makedirs(out_dir, exist_ok=True)

    cfg_ow = dict(wc.DEFAULT_CONFIG)
    cfg_ow["overwrite_existing"] = True

    # T3: Create 4 volumes first (~350 KB split by 100 KB), then overwrite with smaller ~150 KB (2 volumes)
    big_p = os.path.join(tmp, "big4.bin")
    with open(big_p, "wb") as f:
        f.write(os.urandom(360_000))
    w_first = conv.ConversionWorker(
        [big_p], "zip_pack", cfg_ow,
        extra_params={"output_stem": "ShrinkSet", "output_dir": out_dir, "split_bytes": 100_000, "compression_level": 0, "verify_after": True},
    )
    ok1, _m1, _d1, cr1 = _run_worker(w_first)
    assert_true(ok1 and len(cr1) == 4, f"Initial split created 4 volumes: {[os.path.basename(p) for p in cr1]}")

    # Record original bytes of all 4 volumes for T4 recovery verification
    old_snapshots = {p: open(p, "rb").read() for p in cr1}

    # T4: Simulate commit failure on moving the 2nd new volume -> MUST restore all 4 old volumes intact!
    small_p = os.path.join(tmp, "small2.bin")
    with open(small_p, "wb") as f:
        f.write(os.urandom(150_000))
    w_fail_commit = conv.ConversionWorker(
        [small_p], "zip_pack", cfg_ow,
        extra_params={"output_stem": "ShrinkSet", "output_dir": out_dir, "split_bytes": 100_000, "compression_level": 0, "verify_after": True},
    )
    move_calls = {"new_moves": 0}
    orig_move = w_fail_commit._move_volume_file

    def _flaky_move(s, d):
        # Let backup moves (.fb_) succeed; fail on the 2nd new volume move into out_dir
        if ".fw_" in s:
            move_calls["new_moves"] += 1
            if move_calls["new_moves"] == 2:
                raise OSError("Simulated WinError 32 / disk full on volume 2")
        return orig_move(s, d)

    w_fail_commit._move_volume_file = _flaky_move
    ok_fc, _m_fc, _d_fc, _cr_fc = _run_worker(w_fail_commit)
    assert_true(ok_fc is False, "Simulated commit failure reported failure")
    for p, expected_bytes in old_snapshots.items():
        assert_true(os.path.isfile(p) and open(p, "rb").read() == expected_bytes, f"Old volume restored intact: {os.path.basename(p)}")
    temp_dirs = [n for n in os.listdir(out_dir) if n.startswith(".fw_") or n.startswith(".fb_")]
    assert_true(temp_dirs == [], f"No temp work/backup dirs left after recovery (found: {temp_dirs})")

    # Now actually run T3 overwrite shrink (4 -> 2 volumes) cleanly
    w_shrink = conv.ConversionWorker(
        [small_p], "zip_pack", cfg_ow,
        extra_params={"output_stem": "ShrinkSet", "output_dir": out_dir, "split_bytes": 100_000, "compression_level": 0, "verify_after": True},
    )
    ok_sh, _m_sh, _d_sh, cr_sh = _run_worker(w_shrink)
    assert_true(ok_sh and len(cr_sh) == 2, f"Overwrite shrink produced exactly 2 volumes: {[os.path.basename(p) for p in cr_sh]}")
    remaining_shrink = sorted(n for n in os.listdir(out_dir) if n.startswith("ShrinkSet"))
    assert_true(remaining_shrink == ["ShrinkSet.zip.001", "ShrinkSet.zip.002"], f"Old .003/.004 deleted cleanly: {remaining_shrink}")

    # T5: Single archive overwrite must NOT append old entries
    f_old = os.path.join(tmp, "lama.txt")
    f_new = os.path.join(tmp, "baru.txt")
    open(f_old, "w").write("OLD_DATA")
    open(f_new, "w").write("NEW_DATA")
    w_s1 = conv.ConversionWorker([f_old], "zip_pack", cfg_ow, extra_params={"output_stem": "Solo", "output_dir": out_dir, "verify_after": True})
    assert_true(_run_worker(w_s1)[0] is True, "Initial Solo.zip created")
    w_s2 = conv.ConversionWorker([f_new], "zip_pack", cfg_ow, extra_params={"output_stem": "Solo", "output_dir": out_dir, "verify_after": True})
    assert_true(_run_worker(w_s2)[0] is True, "Overwritten Solo.zip created")
    with zipfile.ZipFile(os.path.join(out_dir, "Solo.zip"), "r") as zf:
        names = zf.namelist()
    assert_true(names == ["baru.txt"], f"Overwritten Solo.zip contains ONLY baru.txt (no append): {names}")


def test_t6_orphan_padding_and_toctou(tmp):
    print("\n=== [T6] Orphan/Padded Volume Detection & Pre-Commit TOCTOU Guard ===")
    out_dir = os.path.join(tmp, "t6_out")
    os.makedirs(out_dir, exist_ok=True)

    # Plant orphan .002, padded .part01.rar, and single Arsip_2.zip
    open(os.path.join(out_dir, "Arsip.zip.002"), "wb").write(b"orphan")
    open(os.path.join(out_dir, "Arsip_1.zip"), "wb").write(b"existing1")
    open(os.path.join(out_dir, "RarFam.part01.rar"), "wb").write(b"rar_pad")

    fam_zip = onm.find_existing_archive_family(out_dir, "Arsip", ".zip")
    assert_true(len(fam_zip) == 1 and fam_zip[0].endswith("Arsip.zip.002"), "Orphan .002 detected by find_existing_archive_family")
    fam_rar = onm.find_existing_archive_family(out_dir, "RarFam", ".rar")
    assert_true(len(fam_rar) == 1 and fam_rar[0].endswith("RarFam.part01.rar"), "Padded .part01.rar detected by find_existing_archive_family")

    safe_s = onm.find_safe_archive_stem(out_dir, "Arsip", ".zip")
    assert_true(safe_s == "Arsip_2", f"find_safe_archive_stem skips orphan .002 & Arsip_1.zip -> {safe_s}")

    # Simulate TOCTOU: Arsip_2.zip appears in out_dir WHILE packing is running (right before commit!)
    src = os.path.join(tmp, "t6_src.txt")
    open(src, "w").write("TOCTOU_PAYLOAD")
    cfg_no_ow = dict(wc.DEFAULT_CONFIG)
    cfg_no_ow["overwrite_existing"] = False
    w = conv.ConversionWorker([src], "zip_pack", cfg_no_ow, extra_params={"output_stem": "Arsip", "output_dir": out_dir, "verify_after": True})
    orig_sub = w._run_subprocess_hidden

    def _inject_racy_file(cmd, **kwargs):
        out = orig_sub(cmd, **kwargs)
        # Right after archive is created inside work_dir, drop a racing Arsip_2.zip into out_dir!
        if len(cmd) >= 2 and cmd[1] == "a":
            with open(os.path.join(out_dir, "Arsip_2.zip"), "wb") as rf:
                rf.write(b"RACING_USER_FILE")
        return out

    w._run_subprocess_hidden = _inject_racy_file
    ok, _m, _d, created = _run_worker(w)
    assert_true(ok and len(created) == 1 and os.path.basename(created[0]) == "Arsip_3.zip", f"TOCTOU pre-commit shifted cleanly to Arsip_3.zip (got {created})")
    assert_true(open(os.path.join(out_dir, "Arsip_2.zip"), "rb").read() == b"RACING_USER_FILE", "Racing file Arsip_2.zip was NOT overwritten")
    assert_true(open(os.path.join(out_dir, "Arsip.zip.002"), "rb").read() == b"orphan", "Orphan .002 untouched")


def test_t7_t8_t9_password_matrix_and_redaction(tmp):
    print("\n=== [T7, T8, T9] Password Matrix (7za + RAR Contract), Zero Argv Exposure & Redaction ===")
    out_dir = os.path.join(tmp, "t7_out")
    ext_dir = os.path.join(tmp, "t7_ext")
    os.makedirs(out_dir, exist_ok=True)
    os.makedirs(ext_dir, exist_ok=True)

    src = os.path.join(tmp, "secret_doc.txt")
    payload_bytes = b"TOP_SECRET_DOCUMENT_BYTES_998877"
    with open(src, "wb") as f:
        f.write(payload_bytes)

    special_passwords = ["-", "pass with space", 'q"uote_pw', "!@#%^&*()"]
    cfg = dict(wc.DEFAULT_CONFIG)

    # Intercept subprocess.Popen to verify NO password ever appears in cmd argv for 7za!
    seen_cmds = []
    real_popen = subprocess.Popen

    def _spy_popen(cmd, *args, **kwargs):
        seen_cmds.append(list(cmd))
        return real_popen(cmd, *args, **kwargs)

    subprocess.Popen = _spy_popen
    try:
        for fmt, action_id in [("zip", "zip_pack"), ("7z", "sevenz_pack")]:
            for idx, pw in enumerate(special_passwords):
                seen_cmds.clear()
                stem = f"enc_{fmt}_{idx}"
                w_pack = conv.ConversionWorker(
                    [src], action_id, cfg,
                    extra_params={"output_stem": stem, "output_dir": out_dir, "password": pw, "verify_after": True},
                )
                ok_p, msg_p, _od, cr_p = _run_worker(w_pack)
                assert_true(ok_p and len(cr_p) == 1, f"7za {fmt} create+verify succeeded for pw={pw!r} ({msg_p})")
                arc_p = cr_p[0]

                # 1. Verify password NEVER appeared in any subprocess argv!
                for c in seen_cmds:
                    assert_true(
                        not any(str(arg).startswith("-p") and len(str(arg)) > 2 for arg in c),
                        f"No inline -p<secret> in argv for {fmt} pw={pw!r}: {c[:4]}",
                    )
                    if pw != "-":
                        assert_true(all(pw not in str(arg) for arg in c), f"Strict argv check: {pw!r} absent from all args")

                # 2. Verify archive is genuinely encrypted
                st = conv.inspect_archive_status(arc_p, cfg, timeout_sec=5.0)
                assert_true(st["status"] == "encrypted", f"Archive genuinely encrypted ({fmt}, pw={pw!r}) -> {st}")

                # 3. Wrong password MUST fail quickly without hanging
                t0 = time.time()
                w_bad = conv.ConversionWorker([arc_p], "archive_extract", cfg, extra_params={"output_dir": ext_dir, "password": "DEFINITELY_WRONG_999"})
                ok_b, msg_b, _od_b, cr_b = _run_worker(w_bad)
                assert_true(ok_b is False and cr_b == [] and (time.time() - t0) < 4.0, f"Wrong pw failed fast for {fmt} pw={pw!r}")
                assert_true("DEFINITELY_WRONG_999" not in msg_b, "Wrong password redacted from error message")

                # 4. Empty password MUST fail fast via DEVNULL (anti-hang)
                t1 = time.time()
                w_empty = conv.ConversionWorker([arc_p], "archive_extract", cfg, extra_params={"output_dir": ext_dir, "password": ""})
                ok_e, _msg_e, _od_e, cr_e = _run_worker(w_empty)
                assert_true(ok_e is False and cr_e == [] and (time.time() - t1) < 4.0, f"Empty pw failed fast (DEVNULL anti-hang) for {fmt}")

                # 5. Correct password extracts exact bytes (and never appears in argv)
                seen_cmds.clear()
                w_ok = conv.ConversionWorker([arc_p], "archive_extract", cfg, extra_params={"output_dir": ext_dir, "password": pw})
                ok_x, msg_x, _od_x, cr_x = _run_worker(w_ok)
                assert_true(ok_x and len(cr_x) == 1, f"Correct pw extracted {fmt} pw={pw!r} ({msg_x})")
                if pw != "-":
                    for c in seen_cmds:
                        assert_true(all(pw not in str(arg) for arg in c), f"Extract argv clean of pw={pw!r}")
                restored = os.path.join(cr_x[0], "secret_doc.txt")
                assert_true(os.path.isfile(restored) and open(restored, "rb").read() == payload_bytes, f"Restored bytes match for {fmt} pw={pw!r}")

                # 6. Worker cleared extra['password'] in finally
                assert_true("password" not in w_pack.extra and "password" not in w_ok.extra, "Worker popped password from self.extra in finally")
    finally:
        subprocess.Popen = real_popen

    # T9: Direct redaction unit test on stdout/stderr/error
    w_red = conv.ConversionWorker([src], "zip_pack", cfg)
    sec = "MyUltraSecretToken99"
    out_r = w_red._run_subprocess_hidden(
        [sys.executable, "-c", f"print('leaked={sec}')"],
        redact_secrets=[sec],
    )
    assert_true(sec.encode("utf-8") not in out_r and b"***" in out_r, "stdout redacted secret value")
    err_caught = ""
    try:
        w_red._run_subprocess_hidden(
            [sys.executable, "-c", f"import sys; sys.stderr.write('err={sec}'); sys.exit(1)"],
            redact_secrets=[sec],
        )
    except RuntimeError as exc:
        err_caught = str(exc)
    assert_true(sec not in err_caught and "***" in err_caught, "stderr/RuntimeError redacted secret value")

    # T8: Separate RAR engine matrix (tested independently from 7za.exe!)
    rar_bin = wc.find_rar(cfg)
    if rar_bin and os.path.basename(rar_bin).lower() == "rar.exe":
        print(f"  [INFO] Console Rar.exe found on host: {rar_bin} — running full live RAR password matrix")
        seen_rar_cmds = []
        real_popen2 = subprocess.Popen

        def _spy_rar(cmd, *args, **kwargs):
            seen_rar_cmds.append(list(cmd))
            return real_popen2(cmd, *args, **kwargs)

        subprocess.Popen = _spy_rar
        try:
            for idx, pw in enumerate(special_passwords):
                seen_rar_cmds.clear()
                w_rar = conv.ConversionWorker(
                    [src], "rar_pack", cfg,
                    extra_params={"output_stem": f"RarEnc_{idx}", "output_dir": out_dir, "password": pw, "verify_after": True},
                )
                ok_r, msg_r, _dr, cr_r = _run_worker(w_rar)
                assert_true(ok_r and len(cr_r) == 1, f"Rar.exe create+verify succeeded for pw={pw!r} ({msg_r})")
                rar_p = cr_r[0]
                for c in seen_rar_cmds:
                    assert_true(
                        not any((str(arg).startswith("-hp") and len(str(arg)) > 3) or (str(arg).startswith("-p") and len(str(arg)) > 2) for arg in c),
                        f"No inline password in Rar.exe argv for pw={pw!r}: {c[:5]}",
                    )
                    if pw != "-":
                        assert_true(all(pw not in str(arg) for arg in c), f"Strict Rar.exe argv check clean of {pw!r}")
                st_r = conv.inspect_archive_status(rar_p, cfg, timeout_sec=5.0)
                assert_true(st_r["status"] == "encrypted", f"RAR archive genuinely encrypted (pw={pw!r}) -> {st_r}")

                # Wrong password fails cleanly
                w_rbad = conv.ConversionWorker([rar_p], "archive_extract", cfg, extra_params={"output_dir": ext_dir, "password": "WRONG_RAR_PW"})
                ok_rb, _mrb, _drb, cr_rb = _run_worker(w_rbad)
                assert_true(ok_rb is False and cr_rb == [], f"Rar.exe wrong password failed for pw={pw!r}")

                # Correct password extracts exact bytes (zero password in argv)
                seen_rar_cmds.clear()
                w_rok = conv.ConversionWorker([rar_p], "archive_extract", cfg, extra_params={"output_dir": ext_dir, "password": pw})
                ok_rx, msg_rx, _drx, cr_rx = _run_worker(w_rok)
                assert_true(ok_rx and len(cr_rx) == 1, f"Rar.exe correct password extracted pw={pw!r} ({msg_rx})")
                if pw != "-":
                    for c in seen_rar_cmds:
                        assert_true(all(pw not in str(arg) for arg in c), f"Rar.exe extract argv clean of {pw!r}")
                restored_r = os.path.join(cr_rx[0], "secret_doc.txt")
                assert_true(os.path.isfile(restored_r) and open(restored_r, "rb").read() == payload_bytes, f"Rar.exe restored exact bytes for pw={pw!r}")
        finally:
            subprocess.Popen = real_popen2
    elif rar_bin:
        print(f"  [INFO] GUI WinRAR found ({rar_bin}); console Rar.exe absent")
    else:
        w_norar = conv.ConversionWorker([src], "rar_pack", cfg, extra_params={"output_stem": "NoRar", "output_dir": out_dir})
        ok_nr, msg_nr, _dnr, cr_nr = _run_worker(w_norar)
        assert_true(ok_nr is False and "WinRAR" in msg_nr and "7-Zip" in msg_nr, "Missing RAR engine explains limitation clearly without faking via 7za")


def test_t10_t11_inspection_dialog_and_timeout(tmp):
    print("\n=== [T10 & T11] 5-Status Archive Detection, Password Dialog & Timeout ===")
    cfg = dict(wc.DEFAULT_CONFIG)

    # 1. Normal ZIP -> 'ok'
    ok_zip = os.path.join(tmp, "normal.zip")
    with zipfile.ZipFile(ok_zip, "w") as zf:
        zf.writestr("hi.txt", "hello")
    assert_true(conv.inspect_archive_status(ok_zip, cfg)["status"] == "ok", "Normal ZIP -> status 'ok'")

    # 2. Corrupt file -> 'corrupt' (MUST NOT be 'encrypted'!)
    bad_zip = os.path.join(tmp, "broken.zip")
    with open(bad_zip, "wb") as f:
        f.write(b"NOT_A_VALID_ZIP_HEADER_GARBAGE_12345")
    st_bad = conv.inspect_archive_status(bad_zip, cfg)
    assert_true(st_bad["status"] == "corrupt", f"Corrupt ZIP -> status 'corrupt' (got {st_bad})")

    # 3. Missing multipart volume -> 'missing_volumes' (MUST NOT prompt password!)
    mp1 = os.path.join(tmp, "split_gap.zip.001")
    mp3 = os.path.join(tmp, "split_gap.zip.003")
    open(mp1, "wb").write(b"part1")
    open(mp3, "wb").write(b"part3")
    st_mp = conv.inspect_archive_status(mp1, cfg)
    assert_true(st_mp["status"] == "missing_volumes" and "split_gap.zip.002" in st_mp["detail"], f"Missing .002 -> 'missing_volumes' ({st_mp})")

    # 4. Unsupported extension -> 'unsupported_or_timeout'
    unk = os.path.join(tmp, "weird.xyzabc")
    open(unk, "wb").write(b"123")
    assert_true(conv.inspect_archive_status(unk, cfg)["status"] == "unsupported_or_timeout", "Unknown format -> 'unsupported_or_timeout'")

    # 5. ArchiveDialog has explicit ZIP AES-256 Explorer compatibility note
    adlg = tui.ArchiveDialog([ok_zip], fmt="zip", cfg=cfg)
    assert_true(hasattr(adlg, "lbl_pw_compat") and "Windows Explorer" in adlg.lbl_pw_compat.text(), "ArchiveDialog displays ZIP AES-256 Windows Explorer note")

    # 6. ArchivePasswordDialog instantiation & clean reject
    pdlg = tui.ArchivePasswordDialog(ok_zip)
    pdlg.ed_pw.setText("test123")
    assert_true(pdlg.get_password() == "test123", "ArchivePasswordDialog returns entered password")
    pdlg.reject()

    # 7. T11: Subprocess timeout enforcement
    w_to = conv.ConversionWorker([ok_zip], "zip_pack", cfg)
    t0 = time.time()
    timed_out = False
    try:
        w_to._run_subprocess_hidden([sys.executable, "-c", "import time; time.sleep(10)"], timeout_sec=0.4)
    except TimeoutError:
        timed_out = True
    elapsed = time.time() - t0
    assert_true(timed_out and elapsed < 2.5, f"Subprocess timeout terminated cleanly in {elapsed:.2f}s")


def main():
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv)
    tmp = tempfile.mkdtemp(prefix="filee_p1_hardening_")
    try:
        test_t1_cancel_mid_split(tmp)
        test_t2_verify_failure_cleanup(tmp)
        test_t3_t4_t5_overwrite_and_recovery(tmp)
        test_t6_orphan_padding_and_toctou(tmp)
        test_t7_t8_t9_password_matrix_and_redaction(tmp)
        test_t10_t11_inspection_dialog_and_timeout(tmp)
        print("\nALL_P1_ARCHIVE_HARDENING_TESTS_PASSED!")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
