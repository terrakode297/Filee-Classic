# -*- coding: utf-8 -*-
"""
Foundation Hardening Test Suite:
  1. Rotating filee.log creation, secret redaction filter, read-only portable safety, crash hook
  2. Multi-job FIFO Queue: enqueue while busy, auto-dequeue order, clear queue + password strip
  3. Modular archive_ops re-export & backward compatibility with converters.py
"""

import os
import sys
import shutil
import tempfile
import logging

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from PyQt5 import QtWidgets, QtCore

from filee_core import win7_compat as wc
from filee_core import logging_utils as lu
from filee_core import archive_ops as aops
from filee_core import converters as conv
import filee_win7 as appmod


def assert_true(cond, msg):
    if not cond:
        raise AssertionError("FAIL: " + msg)
    print("  [OK]", msg)


def test_logging_and_redaction(tmp):
    print("\n=== [1] Rotating Crash Logger, Redaction & Read-Only Portable Safety ===")
    old_data = wc.DATA_DIR
    old_wr = wc.STORAGE_WRITABLE
    try:
        # 1. Writable storage -> creates filee.log and redacts secrets
        wc.DATA_DIR = os.path.join(tmp, "log_data")
        wc.STORAGE_WRITABLE = True
        logger = lu.init_logging(force_reinit=True)
        logger.info("Connect URL http://192.168.1.5:9000/s/SuperSecretTok123456/ ?pin=7788 -pMyPass99")
        for h in logger.handlers:
            h.flush()
        log_p = lu.get_log_path()
        assert_true(os.path.isfile(log_p), "filee.log created inside DATA_DIR")
        txt = open(log_p, "r", encoding="utf-8").read()
        assert_true("SuperSecretTok123456" not in txt, "Filee Connect session token redacted in filee.log")
        assert_true("7788" not in txt, "PIN query param redacted in filee.log")
        assert_true("MyPass99" not in txt, "CLI -p password switch redacted in filee.log")
        assert_true("***" in txt, "Redaction markers present in filee.log")

        # 2. Read-only portable mode -> NullHandler, no crash, no file created
        ro_dir = os.path.join(tmp, "ro_data")
        wc.DATA_DIR = ro_dir
        wc.STORAGE_WRITABLE = False
        ro_logger = lu.init_logging(force_reinit=True)
        ro_logger.info("Should not write to disk")
        assert_true(not os.path.exists(ro_dir), "Read-only storage attaches NullHandler without writing outside portable dir")
    finally:
        wc.DATA_DIR = old_data
        wc.STORAGE_WRITABLE = old_wr
        lu.init_logging(force_reinit=True)


def test_multi_job_fifo_queue(tmp):
    print("\n=== [2] Multi-Job FIFO Queue & Clear Queue Safety ===")
    ctrl = appmod.FileeApplicationController.__new__(appmod.FileeApplicationController)
    ctrl.cfg = dict(wc.DEFAULT_CONFIG)
    ctrl.cfg["no_history"] = True
    ctrl.cfg["show_floating_badge"] = False
    ctrl._job_queue = []
    ctrl._watch_seen = {}
    ctrl._watch_ignored = {}
    ctrl._watch_pending = {}
    ctrl._watch_retries = {}
    ctrl._watch_active_inputs = []
    ctrl._act_cancel_job = None
    ctrl._act_clear_queue = None
    ctrl._logger = None
    ctrl.badge = type("B", (), {
        "isVisible": lambda self: True,
        "show": lambda self: None,
        "hide": lambda self: None,
        "set_progress": lambda self, *a: None,
    })()
    toasts = []
    ctrl._notify = lambda title, msg, **kw: toasts.append((title, msg))

    # Fake running worker for job 1
    class _FakeWorker:
        def __init__(self):
            self._running = True
            self.cancelled = False
            self.last_report = {}
        def isRunning(self):
            return self._running
        def cancel(self):
            self.cancelled = True
            self._running = False

    fake_w1 = _FakeWorker()
    ctrl.worker = fake_w1

    # Enqueue job 2 & job 3 while job 1 is running
    ctrl._start_conversion(["f2.png"], "img_jpg", {"password": "SecretInQueue"})
    ctrl._start_conversion(["f3.png"], "img_webp", {})
    assert_true(len(ctrl._job_queue) == 2, f"Two jobs queued cleanly while worker busy (got {len(ctrl._job_queue)})")
    assert_true(any("#1" in m for _t, m in toasts) and any("#2" in m for _t, m in toasts), f"Queue position toasts shown: {toasts}")

    # Test clear queue strips password and cancels active worker
    queued_ex_ref = ctrl._job_queue[0][2]
    ctrl._clear_job_queue()
    assert_true(len(ctrl._job_queue) == 0, "Clear queue emptied pending jobs")
    assert_true("password" not in queued_ex_ref, "Clear queue stripped password from queued extra dict")
    assert_true(fake_w1.cancelled is True, "Clear queue cancelled active worker")

    # Test auto-dequeue FIFO order when job 1 finishes
    fake_w2 = _FakeWorker()
    ctrl.worker = fake_w2
    ctrl._start_conversion(["alpha.png"], "img_jpg", {})
    ctrl._start_conversion(["beta.png"], "img_webp", {})
    dequeued = []
    orig_start = ctrl._start_conversion
    ctrl._start_conversion = lambda fs, aid, ex=None: dequeued.append((fs, aid))
    fake_w2._running = False
    ctrl._report_open = True
    orig_start(["new-during-report.png"], "img_png", {})
    ctrl._report_open = False
    assert_true(ctrl._job_queue[-1][0] == ["new-during-report.png"], "New job waits while a report is open")
    ctrl._on_conversion_finished("img_png", True, "OK", tmp, [], {})
    # Process single-shot timer
    QtCore.QCoreApplication.processEvents()
    import time
    time.sleep(0.12)
    QtCore.QCoreApplication.processEvents()
    assert_true(len(dequeued) == 1 and dequeued[0] == (["alpha.png"], "img_jpg"), f"FIFO dequeued first pending job automatically: {dequeued}")
    assert_true(len(ctrl._job_queue) == 2 and ctrl._job_queue[0][0] == ["beta.png"], "Second pending job remains next in queue")


def test_portable_instance_isolation(tmp):
    first = os.path.join(tmp, "portable-a")
    second = os.path.join(tmp, "portable-b")
    for path in (first, second):
        os.makedirs(path)
        with open(os.path.join(path, "portable.flag"), "wb"):
            pass
    name = appmod._instance_server_name(first)
    assert_true(name == appmod._instance_server_name(os.path.join(first, ".")), "Same portable folder reuses its instance")
    assert_true(name != appmod._instance_server_name(second), "Portable folders use separate instances")
    assert_true(name != appmod._instance_server_name(tmp), "Installed and portable copies use separate instances")


def test_archive_ops_modularity():
    print("\n=== [3] Modular archive_ops Re-Exports ===")
    assert_true(conv.validate_safe_extract_member is aops.validate_safe_extract_member, "converters re-exports validate_safe_extract_member")
    assert_true(conv.inspect_archive_status is aops.inspect_archive_status, "converters re-exports inspect_archive_status")
    assert_true(conv.redact_secrets_text is aops.redact_secrets_text, "converters re-exports redact_secrets_text")
    assert_true(conv.redact_secrets_bytes is aops.redact_secrets_bytes, "converters re-exports redact_secrets_bytes")


def main():
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication(sys.argv)
    tmp = tempfile.mkdtemp(prefix="filee_foundation_test_")
    try:
        test_logging_and_redaction(tmp)
        test_multi_job_fifo_queue(tmp)
        test_archive_ops_modularity()
        test_portable_instance_isolation(tmp)
        print("\nALL_FOUNDATION_HARDENING_TESTS_PASSED!")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
