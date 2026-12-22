# -*- coding: utf-8 -*-
"""Offline tests for release parsing and version comparison."""

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from filee_core.update_checker import APP_VERSION, GITHUB_REPOSITORY, compare_versions, is_valid_repository, parse_release


class UpdateCheckerTests(unittest.TestCase):
    def test_release_channel_is_pinned_to_the_requested_project(self):
        self.assertEqual(APP_VERSION, "1.0.2")
        self.assertEqual(GITHUB_REPOSITORY, "Baihq297/Filee-Classic")

    def test_version_comparison(self):
        self.assertEqual(compare_versions("v1.0.2", "1.0.2.0"), 0)
        self.assertGreater(compare_versions("1.0.3", "1.0.2"), 0)
        self.assertLess(compare_versions("1.0.1", "1.0.2"), 0)

    def test_repository_validation(self):
        self.assertTrue(is_valid_repository("owner/Filee-Classic"))
        self.assertFalse(is_valid_repository("https://github.com/owner/Filee-Classic"))
        self.assertFalse(is_valid_repository("owner"))

    def test_release_asset_is_selected_from_stable_release(self):
        release = parse_release({
            "tag_name": "v1.0.3",
            "html_url": "https://github.com/owner/Filee-Classic/releases/tag/v1.0.3",
            "assets": [{
                "name": "Filee_Classic_Setup.exe",
                "browser_download_url": "https://github.com/owner/Filee-Classic/releases/download/v1.0.3/Filee_Classic_Setup.exe",
            }],
        })
        self.assertEqual(release["version"], "1.0.3")
        self.assertTrue(release["setup_url"].endswith("Filee_Classic_Setup.exe"))

    def test_release_rejects_untrusted_urls_and_invalid_versions(self):
        with self.assertRaises(ValueError):
            parse_release({"tag_name": "v1.0.3", "html_url": "https://example.com/release"})
        with self.assertRaises(ValueError):
            parse_release({"tag_name": "latest", "html_url": "https://github.com/owner/repo/releases/latest"})


if __name__ == "__main__":
    unittest.main()
