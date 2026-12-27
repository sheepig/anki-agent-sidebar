"""Tests for Anki add-on manifest validation and .ankiaddon packaging."""

from __future__ import annotations

import importlib.util
import tempfile
import unittest
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
ADDON_SRC = REPO_ROOT / "src" / "anki_agent_sidebar"
SCRIPT_PATH = REPO_ROOT / "scripts" / "package_addon.py"

_spec = importlib.util.spec_from_file_location("package_addon", SCRIPT_PATH)
assert _spec is not None and _spec.loader is not None
package_addon = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(package_addon)


class TestPackaging(unittest.TestCase):
    def test_manifest_and_config_valid(self) -> None:
        manifest = package_addon.validate_addon_dir(ADDON_SRC)
        self.assertEqual(manifest["package"], "anki_agent_sidebar")

    def test_build_ankiaddon_archive_contents(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "test.ankiaddon"
            package_addon.build_ankiaddon(ADDON_SRC, out)
            self.assertTrue(out.is_file())
            with zipfile.ZipFile(out, "r") as zf:
                names = set(zf.namelist())
            self.assertIn("__init__.py", names)
            self.assertIn("manifest.json", names)
            self.assertIn("config.json", names)
            self.assertIn("web/sidebar.js", names)
            from anki_agent_sidebar.i18n import SUPPORTED_LANGUAGES

            for lang in SUPPORTED_LANGUAGES:
                self.assertIn(f"locales/{lang}.json", names)
            self.assertFalse(any("__pycache__" in n for n in names))
            self.assertFalse(any(n.startswith("user_files/") for n in names))
            self.assertFalse("meta.json" in names)


if __name__ == "__main__":
    unittest.main()
