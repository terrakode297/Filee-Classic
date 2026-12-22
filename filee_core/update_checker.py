# -*- coding: utf-8 -*-
"""Small GitHub Releases client used by the optional update check."""

from __future__ import absolute_import

import json
import re
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from PyQt5 import QtCore


APP_VERSION = "1.0.2"
GITHUB_REPOSITORY = "Baihq297/Filee-Classic"
SETUP_ASSET_NAMES = ("Filee_Classic_Setup.exe", "Filee_Win7_Setup.exe")


def _version_tuple(value):
    """Parse a dotted numeric version, including a leading v/V."""
    text = str(value or "").strip()
    if text[:1].lower() == "v":
        text = text[1:]
    if not re.match(r"^\d+(?:\.\d+){0,3}$", text):
        raise ValueError("Invalid release version")
    parts = [int(part) for part in text.split(".")]
    return tuple(parts + [0] * (4 - len(parts)))


def compare_versions(left, right):
    """Return -1, 0, or 1 when left is older, equal, or newer than right."""
    a, b = _version_tuple(left), _version_tuple(right)
    return (a > b) - (a < b)


def is_valid_repository(repository):
    return bool(re.match(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$", str(repository or "").strip()))


def parse_release(payload):
    """Validate a GitHub release response and select the Filee setup asset."""
    if not isinstance(payload, dict) or payload.get("draft") or payload.get("prerelease"):
        raise ValueError("No stable release found")
    version = str(payload.get("tag_name") or "").strip()
    _version_tuple(version)
    release_url = str(payload.get("html_url") or "").strip()
    if not release_url.startswith("https://github.com/"):
        raise ValueError("Invalid release URL")
    setup_url = ""
    for asset in payload.get("assets", []):
        if isinstance(asset, dict) and asset.get("name") in SETUP_ASSET_NAMES:
            candidate = str(asset.get("browser_download_url") or "").strip()
            if candidate.startswith("https://github.com/"):
                setup_url = candidate
                break
    return {
        "version": version.lstrip("vV"),
        "release_url": release_url,
        "setup_url": setup_url,
        "notes": str(payload.get("body") or "").strip(),
    }


def fetch_latest_release(repository, timeout=12):
    """Fetch the latest stable release from a public owner/repo."""
    repo = str(repository or "").strip()
    if not is_valid_repository(repo):
        raise ValueError("Update repository is not configured")
    url = "https://api.github.com/repos/{0}/releases/latest".format(repo)
    req = Request(url, headers={"Accept": "application/vnd.github+json", "User-Agent": "Filee-Classic-Updater"})
    try:
        with urlopen(req, timeout=timeout) as response:
            if response.getcode() != 200:
                raise ValueError("Release service returned an unexpected response")
            raw = response.read(1024 * 1024 + 1)
    except HTTPError as exc:
        if exc.code == 404:
            raise ValueError("No public stable release was found")
        raise ValueError("Could not reach the release service (HTTP {0})".format(exc.code))
    except (URLError, OSError) as exc:
        raise ValueError("Could not connect to the release service: {0}".format(exc))
    if len(raw) > 1024 * 1024:
        raise ValueError("Release information is too large")
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeError):
        raise ValueError("Release information is invalid")
    return parse_release(payload)


class UpdateCheckWorker(QtCore.QThread):
    completed = QtCore.pyqtSignal(object)
    failed = QtCore.pyqtSignal(str)

    def __init__(self, repository, parent=None):
        super(UpdateCheckWorker, self).__init__(parent)
        self.repository = repository

    def run(self):
        try:
            self.completed.emit(fetch_latest_release(self.repository))
        except Exception as exc:
            self.failed.emit(str(exc))
