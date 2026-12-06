"""Tests for planner.store (settings and own overrides in state.json)."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "evohome_planner"))

from planner.store import DEFAULT, OFF, Store  # noqa: E402


class StoreTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name) / "state.json"

    def tearDown(self):
        self._tmp.cleanup()

    def test_defaults(self):
        store = Store(self.path, 180)
        self.assertTrue(store.dry_run)
        self.assertEqual(store.default_minutes, 180)
        self.assertTrue(store.default_from_option)
        self.assertEqual(store.zone_choice("1"), DEFAULT)
        self.assertEqual(store.zone_minutes("1"), 180)
        self.assertFalse(self.path.exists())  # nothing written yet

    def test_settings_survive_restart(self):
        store = Store(self.path, 180)
        store.set_dry_run(False)
        store.set_default_minutes(120)
        store.set_zone_choice("1", 60)
        store.set_zone_choice("2", OFF)
        again = Store(self.path, 240)
        self.assertFalse(again.dry_run)
        self.assertEqual(again.default_minutes, 120)
        self.assertEqual(again.zone_minutes("1"), 60)
        self.assertIsNone(again.zone_minutes("2"))
        self.assertEqual(again.zone_minutes("3"), 120)

    def test_option_used_until_set_here(self):
        store = Store(self.path, 60)
        store.set_default_minutes(None)
        self.assertEqual(Store(self.path, 240).default_minutes, 240)

    def test_back_to_default(self):
        store = Store(self.path, 180)
        store.set_zone_choice("1", 30)
        store.set_zone_choice("1", DEFAULT)
        self.assertEqual(store.zone_choice("1"), DEFAULT)

    def test_invalid_values(self):
        store = Store(self.path, 180)
        with self.assertRaises(ValueError):
            store.set_zone_choice("1", 45)
        with self.assertRaises(ValueError):
            store.set_default_minutes(7)

    def test_own_override(self):
        store = Store(self.path, 180)
        until = datetime(2026, 12, 6, 15, 0, tzinfo=timezone.utc)
        store.set_own_override("1", until, 180, datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc))
        self.assertEqual(Store(self.path, 180).own_until("1"), until)
        store.clear_own_override("1")
        self.assertIsNone(Store(self.path, 180).own_until("1"))

    def test_corrupt_file(self):
        self.path.write_text("{broken", encoding="utf-8")
        self.assertTrue(Store(self.path, 180).dry_run)


if __name__ == "__main__":
    unittest.main()
