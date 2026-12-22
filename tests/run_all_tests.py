# -*- coding: utf-8 -*-
"""Unified test runner for all Filee Classic regression suites in tests/."""

import os
import sys
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SUITES = [
    "tests/test_foundation_hardening.py",
    "tests/test_p0_hardening.py",
    "tests/test_p1_features.py",
    "tests/test_p1_archive_hardening.py",
    "tests/test_image_and_ui_ready.py",
    "tests/test_image_workflows.py",
    "tests/test_theme_readability.py",
    "tests/test_update_checker.py",
    "tests/test_job_progress_dialog.py",
]


def main():
    env = dict(os.environ)
    env["QT_QPA_PLATFORM"] = "offscreen"
    for rel in SUITES:
        path = os.path.join(ROOT, rel.replace("/", os.sep))
        print("\n" + "=" * 72)
        print("RUNNING:", rel)
        print("=" * 72)
        r = subprocess.run([sys.executable, path], cwd=ROOT, env=env)
        if r.returncode != 0:
            print("\nFAILED SUITE:", rel, "exit code:", r.returncode)
            sys.exit(r.returncode)
    print("\n" + "=" * 72)
    print("ALL_REPO_TEST_SUITES_PASSED!")
    print("=" * 72)


if __name__ == "__main__":
    main()
