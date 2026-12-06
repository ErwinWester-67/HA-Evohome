"""Tests for planner.proposals."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "evohome_planner"))

from planner import proposals  # noqa: E402
from planner.schedule import DAYS  # noqa: E402

WEEK = {d: [{"time": "01:00", "temperature": 15.0}] for d in DAYS}
WARM = {**WEEK, "monday": [{"time": "06:00", "temperature": 20.0}]}


class ProposalsTest(unittest.TestCase):
    def test_only_real_changes_are_kept(self):
        store = proposals.Proposals()
        p = store.add([
            proposals.Change("1", "Kitchen", WEEK, WARM),
            proposals.Change("2", "Hal", WEEK, WEEK),
        ])
        self.assertEqual([c.zone_id for c in p.changes], ["1"])
        self.assertEqual(list(p.changes[0].days), ["monday"])
        self.assertIs(store.get(p.id), p)

    def test_summary_and_dict(self):
        p = proposals.Proposals().add([proposals.Change("1", "Kitchen", WEEK, WARM)])
        self.assertEqual(p.summary("nl"), "Kitchen:\n  maandag: 01:00 15,0° → 06:00 20,0°")
        self.assertEqual(p.summary("en"), "Kitchen:\n  Monday: 01:00 15.0° → 06:00 20.0°")
        d = p.as_dict()
        self.assertEqual(d["changes"][0]["days"]["monday"]["after"], WARM["monday"])

    def test_no_changes(self):
        p = proposals.Proposals().add([proposals.Change("1", "Kitchen", WEEK, WEEK)])
        self.assertEqual(p.summary("nl"), "Geen wijzigingen.")
        self.assertEqual(p.summary("en"), "No changes.")

    def test_expire_and_remove(self):
        store = proposals.Proposals()
        p = store.add([proposals.Change("1", "Kitchen", WEEK, WARM)])
        p.created -= proposals.LIFETIME + timedelta(seconds=1)
        self.assertIsNone(store.get(p.id))
        q = store.add([proposals.Change("1", "Kitchen", WEEK, WARM)])
        store.remove(q.id)
        self.assertIsNone(store.get(q.id))


if __name__ == "__main__":
    unittest.main()
