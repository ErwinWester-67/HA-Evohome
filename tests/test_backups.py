"""Tests for backups.py and the diff helpers in schedule.py."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "evohome_planner"))

from planner import backups, schedule  # noqa: E402

TZ = timezone(timedelta(hours=1))
WEEK = {
    day: [{"time": "01:00", "temperature": 15.0}, {"time": "23:00", "temperature": 15.0}]
    for day in schedule.DAYS
}


def make(now: datetime) -> dict:
    return backups.make(
        {"id": "1", "name": "Home"},
        [{"id": 7, "name": "Kitchen", "dhw": False, "schedule": WEEK, "device": object()}],
        now,
    )


class BackupsTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.folder = Path(self._tmp.name) / "backups"

    def tearDown(self):
        self._tmp.cleanup()

    def test_make_keeps_only_data(self):
        backup = make(datetime(2026, 12, 6, 21, 30, tzinfo=TZ))
        self.assertEqual(backup["created"], "2026-12-06T21:30:00+01:00")
        self.assertEqual(
            backup["zones"], [{"id": "7", "name": "Kitchen", "dhw": False, "schedule": WEEK}]
        )
        json.dumps(backup)  # serialisable, no device objects

    def test_save_and_load(self):
        path = backups.save(self.folder, make(datetime(2026, 12, 6, 21, 30, tzinfo=TZ)))
        self.assertEqual(path.name, "20261206-213000.json")
        self.assertEqual(backups.load(path)["zones"][0]["schedule"], WEEK)

    def test_same_second_gets_new_name(self):
        now = datetime(2026, 12, 6, 21, 30, tzinfo=TZ)
        first = backups.save(self.folder, make(now))
        second = backups.save(self.folder, make(now))
        self.assertNotEqual(first, second)
        self.assertTrue(first.exists() and second.exists())

    def test_keeps_newest(self):
        start = datetime(2026, 12, 6, 12, 0, tzinfo=TZ)
        for minute in range(5):
            backups.save(self.folder, make(start + timedelta(minutes=minute)), keep=3)
        names = [p.name for p in backups.list_files(self.folder)]
        self.assertEqual(
            names, ["20261206-120400.json", "20261206-120300.json", "20261206-120200.json"]
        )

    def test_load_rejects_bad_files(self):
        self.folder.mkdir()
        cases = {
            "garbage.json": "not json",
            "version.json": json.dumps({"version": 99, "zones": []}),
            "week.json": json.dumps(
                {"version": 1, "zones": [
                    {"id": "1", "name": "X", "dhw": False, "schedule": {"monday": []}}]}
            ),
        }
        for name, text in cases.items():
            path = self.folder / name
            path.write_text(text, encoding="utf-8")
            with self.subTest(name), self.assertRaises(backups.BackupError):
                backups.load(path)


class DiffTest(unittest.TestCase):
    def test_no_changes(self):
        self.assertEqual(schedule.diff(WEEK, WEEK), {})

    def test_changed_days_in_week_order(self):
        after = {**WEEK, "sunday": [{"time": "08:00", "temperature": 20.0}],
                 "monday": [{"time": "06:00", "temperature": 19.5}]}
        changes = schedule.diff(WEEK, after)
        self.assertEqual(list(changes), ["monday", "sunday"])
        self.assertEqual(changes["sunday"], (WEEK["sunday"], after["sunday"]))

    def test_describe(self):
        self.assertEqual(
            schedule.describe_points(WEEK["monday"]), "01:00 15,0° · 23:00 15,0°"
        )
        self.assertEqual(schedule.describe_points([]), "(geen)")


if __name__ == "__main__":
    unittest.main()
