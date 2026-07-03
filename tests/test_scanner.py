from __future__ import annotations

import sys
import unittest
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from deb_app_uninstaller.scanner import _alias_forms, _exec_name  # noqa: E402


class ScannerTests(unittest.TestCase):
    def test_alias_forms_normalise_names(self) -> None:
        self.assertIn("visual-studio-code", _alias_forms("Visual Studio Code"))
        self.assertIn("visual_studio_code", _alias_forms("Visual Studio Code"))

    def test_alias_forms_ignore_noisy_words(self) -> None:
        self.assertEqual((), _alias_forms("app"))

    def test_exec_name_removes_desktop_placeholders(self) -> None:
        self.assertEqual("firefox", _exec_name("/usr/bin/firefox %u"))


if __name__ == "__main__":
    unittest.main()
