"""The version on the web page is the version of the app (config.yaml)."""

from __future__ import annotations

from pathlib import Path
import re
import unittest

APP = Path(__file__).resolve().parent.parent / "evohome_planner"


def _find(pattern: str, path: Path) -> str | None:
    match = re.search(pattern, path.read_text(encoding="utf-8"), re.MULTILINE)
    return match.group(1) if match else None


class VersionTest(unittest.TestCase):
    def test_same_version(self):
        config = _find(r'^version:\s*"([^"]+)"', APP / "config.yaml")
        code = _find(r'^VERSION = "([^"]+)"', APP / "planner" / "__main__.py")
        self.assertIsNotNone(config)
        self.assertEqual(code, config)

    def test_in_changelog(self):
        config = _find(r'^version:\s*"([^"]+)"', APP / "config.yaml")
        self.assertEqual(_find(r"^## (\S+)", APP / "CHANGELOG.md"), config)


if __name__ == "__main__":
    unittest.main()
