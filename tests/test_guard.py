"""Tests for the override guard's rules (planner.guard.decide)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "evohome_planner"))

try:
    from planner import guard
except ImportError:  # aiohttp not installed
    guard = None

NOW = datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc)
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "ha_climate_kitchen_temporary.json"


def zone(mode="TemporaryOverride", until=NOW + timedelta(hours=10), target=21.0, available=True):
    return guard.ZoneState("1", "Kitchen", "climate.kitchen", mode, until, target, available)


def decide(z, own_until=None, pending=None, minutes=180, recent=0):
    return guard.decide(
        z, own_until=own_until, pending=pending, minutes=minutes,
        recent_corrections=recent, now=NOW,
    )


@unittest.skipIf(guard is None, "aiohttp not installed")
class DecideTest(unittest.TestCase):
    def test_follow_schedule(self):
        self.assertIs(decide(zone("FollowSchedule", None)).action, guard.Action.FOLLOWS)

    def test_human_temporary_override(self):
        d = decide(zone())
        self.assertEqual((d.action, d.minutes), (guard.Action.SET, 180))

    def test_permanent_override_is_also_corrected(self):
        self.assertIs(decide(zone("PermanentOverride", None)).action, guard.Action.SET)

    def test_own_override_within_two_minutes(self):
        own = NOW + timedelta(hours=3)
        for delta in (timedelta(0), timedelta(seconds=119), -timedelta(minutes=2)):
            with self.subTest(delta):
                z = zone(until=own + delta)
                self.assertIs(decide(z, own_until=own).action, guard.Action.OWN)

    def test_other_until_than_own_is_a_new_change(self):
        own = NOW + timedelta(hours=3)
        z = zone(until=own + timedelta(minutes=5))
        self.assertIs(decide(z, own_until=own).action, guard.Action.SET)

    def test_pending_adopts_rounded_until(self):
        pending = guard.Pending(NOW - timedelta(seconds=30), NOW + timedelta(hours=3))
        z = zone(until=NOW + timedelta(hours=3, minutes=8))
        self.assertIs(decide(z, pending=pending).action, guard.Action.ADOPT)

    def test_pending_waits_for_stale_state(self):
        pending = guard.Pending(NOW - timedelta(seconds=30), NOW + timedelta(hours=3))
        self.assertIs(decide(zone(), pending=pending).action, guard.Action.WAIT)

    def test_old_pending_no_longer_waits(self):
        pending = guard.Pending(NOW - timedelta(minutes=3), NOW + timedelta(hours=3))
        self.assertIs(decide(zone(), pending=pending).action, guard.Action.SET)

    def test_zone_off(self):
        self.assertIs(decide(zone(), minutes=None).action, guard.Action.OFF)

    def test_limit(self):
        self.assertIs(decide(zone(), recent=3).action, guard.Action.LIMIT)
        self.assertIs(decide(zone(), recent=2).action, guard.Action.SET)

    def test_unknown_or_unavailable(self):
        self.assertIs(decide(zone(mode=None)).action, guard.Action.NONE)
        self.assertIs(decide(zone(available=False)).action, guard.Action.NONE)
        self.assertIs(decide(zone(target=None)).action, guard.Action.NONE)


@unittest.skipIf(guard is None, "aiohttp not installed")
class ZoneStateTest(unittest.TestCase):
    def test_real_state(self):
        state = json.loads(FIXTURE.read_text(encoding="utf-8"))
        z = guard.zone_state(state)
        self.assertEqual((z.zone_id, z.mode, z.target), ("1000001", "TemporaryOverride", 21.0))
        self.assertEqual(z.until, datetime(2026, 12, 6, 21, 0, tzinfo=timezone.utc))
        self.assertTrue(z.available)

    def test_follow_schedule_without_until(self):
        state = json.loads(FIXTURE.read_text(encoding="utf-8"))
        state["attributes"]["status"]["setpoint_status"] = {
            "target_heat_temperature": 15, "setpoint_mode": "FollowSchedule"}
        z = guard.zone_state(state)
        self.assertEqual((z.mode, z.until), ("FollowSchedule", None))


if __name__ == "__main__":
    unittest.main()
