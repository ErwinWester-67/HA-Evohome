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


def zone(mode="TemporaryOverride", until=NOW + timedelta(hours=10), target=21.0, available=True,
         schedule_target=None, schedule_next=None):
    return guard.ZoneState("1", "Kitchen", "climate.kitchen", mode, until, target, available,
                           schedule_target=schedule_target, schedule_next=schedule_next)


def decide(z, own_until=None, pending=None, minutes=180, recent=0, own_target=None):
    return guard.decide(
        z, own_until=own_until, pending=pending, minutes=minutes,
        recent_corrections=recent, now=NOW, own_target=own_target,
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
        self.assertIs(decide(zone(), recent=4).action, guard.Action.LIMIT)
        self.assertIs(decide(zone(), recent=3).action, guard.Action.SET)

    # --- temperature changed during our own override (0.8.2) ---------

    def test_own_override_with_same_temperature(self):
        own = NOW + timedelta(hours=2)
        self.assertIs(decide(zone(until=own, target=20.0), own_until=own, own_target=20.0).action,
                      guard.Action.OWN)

    def test_other_temperature_during_own_override_is_a_new_change(self):
        own = NOW + timedelta(hours=2)
        d = decide(zone(until=own, target=18.0), own_until=own, own_target=20.0)
        self.assertEqual((d.action, d.minutes), (guard.Action.SET, 180))

    def test_old_store_without_target_stays_own(self):
        own = NOW + timedelta(hours=2)
        self.assertIs(decide(zone(until=own, target=18.0), own_until=own).action, guard.Action.OWN)

    def test_schedule_temperature_goes_back_to_schedule(self):
        # The case of 2026-12-09: 20 °C set, guard set 2 h, then 15 °C = schedule.
        own = NOW + timedelta(hours=2)
        z = zone(until=own, target=15.0, schedule_target=15.0, schedule_next=NOW + timedelta(hours=9))
        self.assertIs(decide(z, own_until=own, own_target=20.0).action, guard.Action.RESET)

    def test_schedule_temperature_on_new_or_permanent_change(self):
        z = zone(target=15.0, schedule_target=15.0)
        self.assertIs(decide(z).action, guard.Action.RESET)
        z = zone("PermanentOverride", None, target=15.0, schedule_target=15.0)
        self.assertIs(decide(z).action, guard.Action.RESET)

    def test_stale_schedule_temperature_is_not_used(self):
        z = zone(target=15.0, schedule_target=15.0, schedule_next=NOW - timedelta(minutes=1))
        self.assertIs(decide(z).action, guard.Action.SET)

    def test_reset_respects_off_and_limit(self):
        z = zone(target=15.0, schedule_target=15.0)
        self.assertIs(decide(z, minutes=None).action, guard.Action.OFF)
        self.assertIs(decide(z, recent=4).action, guard.Action.LIMIT)

    # --- end time passed but still reported (0.8.2) -------------------

    def test_expired_own_override(self):
        own = NOW - timedelta(hours=8)
        z = zone(until=own, target=15.0)
        self.assertIs(decide(z, own_until=own, own_target=15.0).action, guard.Action.EXPIRED)

    def test_expired_needs_ten_minutes_grace(self):
        own = NOW - timedelta(minutes=9)
        self.assertIs(decide(zone(until=own), own_until=own).action, guard.Action.OWN)
        own = NOW - timedelta(minutes=11)
        self.assertIs(decide(zone(until=own), own_until=own).action, guard.Action.EXPIRED)

    def test_expired_respects_off_pending_and_limit(self):
        z = zone(until=NOW - timedelta(hours=1))
        self.assertIs(decide(z, minutes=None).action, guard.Action.OFF)
        self.assertIs(decide(z, recent=4).action, guard.Action.LIMIT)
        pending = guard.Pending(NOW - timedelta(seconds=30), None)
        self.assertIs(decide(z, pending=pending).action, guard.Action.WAIT)

    # --- the fuse: quick corrections in a run (0.10.4) ------------------

    def _run(self, gaps_minutes):
        """Corrections at the given gaps; returns the run count before each one."""
        g = guard.Guard(ha=None, store=None)
        t, counts = NOW, []
        for gap in gaps_minutes:
            t += timedelta(minutes=gap)
            counts.append(g._recent("1", t))
            g._corrections["1"].append(t)
        return g, t, counts

    def test_knob_now_and_then_never_blows_the_fuse(self):
        # Ten corrections in an afternoon, each after more than 15 quiet minutes.
        _, _, counts = self._run([0] + [16] * 9)
        self.assertEqual(max(counts), 0)

    def test_quick_corrections_blow_the_fuse(self):
        # A fight: every 5 minutes. Before the 5th correction the run is 4.
        _, _, counts = self._run([0, 5, 5, 5, 5])
        self.assertEqual(counts, [0, 1, 2, 3, 4])
        self.assertGreaterEqual(counts[-1], guard.MAX_CORRECTIONS)

    def test_quiet_quarter_starts_a_new_run(self):
        g, t, _ = self._run([0, 5, 5])
        self.assertEqual(g._recent("1", t + timedelta(minutes=15)), 3)
        self.assertEqual(g._recent("1", t + timedelta(minutes=16)), 0)

    def test_blown_fuse_waits_an_hour(self):
        g, t, _ = self._run([0, 5, 5, 5])
        self.assertEqual(g._recent("1", t + timedelta(minutes=30)), 4)
        self.assertEqual(g._recent("1", t + timedelta(minutes=59)), 4)
        self.assertEqual(g._recent("1", t + timedelta(minutes=61)), 0)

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
        self.assertEqual(z.schedule_target, 15.0)
        self.assertEqual(z.schedule_next, datetime(2026, 12, 6, 21, 0, tzinfo=timezone.utc))

    def test_follow_schedule_without_until(self):
        state = json.loads(FIXTURE.read_text(encoding="utf-8"))
        state["attributes"]["status"]["setpoint_status"] = {
            "target_heat_temperature": 15, "setpoint_mode": "FollowSchedule"}
        z = guard.zone_state(state)
        self.assertEqual((z.mode, z.until), ("FollowSchedule", None))


class FakeHa:
    def __init__(self):
        self.calls = []

    async def command(self, payload):
        self.calls.append(payload)

    @staticmethod
    def local(value):
        return value


@unittest.skipIf(guard is None, "aiohttp not installed")
class GuardResetTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        import tempfile
        from planner.store import Store
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.tmp.name) / "state.json", 120)
        self.store.set_dry_run(False)
        self.ha = FakeHa()
        self.guard = guard.Guard(self.ha, self.store)
        self.guard.now = lambda: NOW

    def tearDown(self):
        self.tmp.cleanup()

    async def test_schedule_temperature_resets_and_logs(self):
        own = NOW + timedelta(hours=2)
        self.store.set_own_override("1", own, 120, NOW, 20.0)
        await self.guard.evaluate(zone(until=own, target=15.0, schedule_target=15.0))
        self.assertEqual(self.ha.calls[0]["service"], "set_preset_mode")
        self.assertEqual(self.ha.calls[0]["service_data"], {"preset_mode": "none"})
        self.assertIsNone(self.store.own_override("1"))
        self.assertEqual(self.guard.activity[0].text.key, "act_reset_schedule")
        # Home Assistant still shows the old state: wait, do not call again.
        await self.guard.evaluate(zone(until=own, target=15.0, schedule_target=15.0))
        self.assertEqual(len(self.ha.calls), 1)

    async def test_expired_override_is_reset(self):
        until = NOW - timedelta(hours=8)
        self.store.set_own_override("1", until, 120, NOW - timedelta(hours=10), 15.0)
        await self.guard.evaluate(zone(until=until, target=15.0))
        self.assertEqual(self.ha.calls[0]["service"], "set_preset_mode")
        self.assertEqual(self.guard.activity[0].text.key, "act_expired")

    async def test_set_remembers_target(self):
        await self.guard.evaluate(zone(target=19.5))
        self.assertEqual(self.ha.calls[0]["service"], "set_zone_override")
        self.assertEqual(self.store.own_target("1"), 19.5)

    async def test_dry_run_only_logs(self):
        self.store.set_dry_run(True)
        await self.guard.evaluate(zone(target=15.0, schedule_target=15.0))
        self.assertEqual(self.ha.calls, [])
        self.assertEqual(self.guard.activity[0].text.key, "act_dry_reset_schedule")


if __name__ == "__main__":
    unittest.main()
