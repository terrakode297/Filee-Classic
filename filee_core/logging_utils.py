# -*- coding: utf-8 -*-
"""
Structured Rotating Crash & Activity Logger for Filee Classic.
- Writes UTF-8 rotating logs to DATA_DIR/filee.log (2 MB x 3 backups) ONLY when STORAGE_WRITABLE is True.
- Installs sys.excepthook and threading.excepthook to capture unhandled crashes automatically.
- Redacts sensitive patterns (passwords, Filee Connect tokens/PINs) before writing to disk.
Strictly Python 3.8 compatible.
"""

import os
import re
import sys
import logging
import threading
import traceback
from logging.handlers import RotatingFileHandler

from . import win7_compat as _wc


_LOGGER_NAME = "filee_classic"
_INITIALIZED = False
_SECRET_PATTERNS = [
    (re.compile(r"(/s/)[A-Za-z0-9_\-]{8,}(/)"), r"\1***\2"),
    (re.compile(r"([?&]pin=)[^&\s\"']+"), r"\1***"),
    (re.compile(r"(X-Filee-Pin\s*:\s*)[^\r\n]+", re.IGNORECASE), r"\1***"),
    (re.compile(r"(-h?p)(?!-)[^\s\"']+"), r"\1***"),
]


class _SecretRedactingFilter(logging.Filter):
    """Prevents accidental leakage of tokens, PINs, or CLI password switches into filee.log."""
    def filter(self, record):
        try:
            msg = record.getMessage()
            redacted = msg
            for pat, repl in _SECRET_PATTERNS:
                redacted = pat.sub(repl, redacted)
            if redacted != msg:
                record.msg = redacted
                record.args = ()
        except Exception:
            pass
        return True


def get_log_path():
    return os.path.join(_wc.DATA_DIR, "filee.log")


def init_logging(force_reinit=False):
    """
    Initializes rotating file logging to DATA_DIR/filee.log when storage is writable.
    Safe in read-only portable mode: attaches a NullHandler instead of failing or falling back.
    """
    global _INITIALIZED
    logger = logging.getLogger(_LOGGER_NAME)
    if _INITIALIZED and not force_reinit:
        return logger

    # Clear previous handlers when re-initializing (e.g. in tests)
    for h in list(logger.handlers):
        try:
            h.close()
        except Exception:
            pass
        logger.removeHandler(h)

    logger.setLevel(logging.INFO)
    logger.propagate = False

    if _wc.STORAGE_WRITABLE:
        try:
            log_path = get_log_path()
            os.makedirs(os.path.dirname(os.path.abspath(log_path)), exist_ok=True)
            handler = RotatingFileHandler(
                log_path,
                maxBytes=2 * 1024 * 1024,
                backupCount=3,
                encoding="utf-8",
            )
            handler.setFormatter(logging.Formatter(
                "%(asctime)s [%(levelname)s] [%(threadName)s] %(message)s",
                datefmt="%Y-%m-%d %H:%M:%S",
            ))
            handler.addFilter(_SecretRedactingFilter())
            logger.addHandler(handler)
        except Exception:
            logger.addHandler(logging.NullHandler())
    else:
        logger.addHandler(logging.NullHandler())

    if not _INITIALIZED:
        _install_crash_hooks(logger)
    _INITIALIZED = True
    return logger


def _install_crash_hooks(logger):
    prev_sys_hook = sys.excepthook

    def _sys_excepthook(exc_type, exc_value, exc_tb):
        try:
            tb_txt = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
            logger.critical("Unhandled main-thread exception:\n%s", tb_txt.strip())
        except Exception:
            pass
        if callable(prev_sys_hook):
            prev_sys_hook(exc_type, exc_value, exc_tb)

    sys.excepthook = _sys_excepthook

    if hasattr(threading, "excepthook"):
        prev_thr_hook = threading.excepthook

        def _thr_excepthook(args):
            try:
                tb_txt = "".join(traceback.format_exception(args.exc_type, args.exc_value, args.exc_traceback))
                tname = getattr(args.thread, "name", "unknown")
                logger.critical("Unhandled worker-thread exception (%s):\n%s", tname, tb_txt.strip())
            except Exception:
                pass
            if callable(prev_thr_hook):
                prev_thr_hook(args)

        threading.excepthook = _thr_excepthook


def get_logger():
    if not _INITIALIZED:
        return init_logging()
    return logging.getLogger(_LOGGER_NAME)
