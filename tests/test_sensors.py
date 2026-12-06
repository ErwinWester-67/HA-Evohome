"""Tests for planner.sensors (sensors for dashboards)."""

from __future__ import annotations

import asyncio
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "evohome_planner"))

try:
    from planner import guard, sensors
    from planner.store import Store
except ImportError:  # aiohttp not installed
    sensors = None

NOW = datetime(2026, 12, 7, 12, 0, tzinfo=timezone.utc)
MONDAY = date(2026, 12, 7)


def day(*points):
    return [{"time": t, "temperature": v} for t, v in points]


DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
WEEK = {d: day(("06:30", 20.0), ("22:00", 15.0)) for d in DAYS}
WEEK["sunday"] = day(("08:00", 21.0), ("23:00", 16.0))


def zone(mode="FollowSchedule", until=None):
    return guard.ZoneState("1", "Kitchen", "climate.kitchen", mode, until, 21.0)


def build(z, action=guard.Action.FOLLOWS if sensors else None, minutes=120, own_until=None,
          dry_run=False, schedule=WEEK):
    return sensors.build(
        z, decision=guard.Decision(action), minutes=minutes, own_until=own_until,
        dry_run=dry_run, schedule=schedule, day=MONDAY, local=lambda t: t,
    )


@unittest.skipIf(sensors is None, "aiohttp not installed")
class BuildTest(unittest.TestCase):
    def test_entity_id(self):
        self.assertEqual(sensors.sensor_id("climate.kitchen"), "sensor.evohome_planner_kitchen")

    def test_follows_schedule(self):
        state, a = build(zone())
        self.assertEqual(state, "on")
        self.assertFalse(a["reverting"])
        self.assertIsNone(a["own_until"])
        self.assertEqual(a["guard_minutes"], 120)
        self.assertEqual(a["climate_entity"], "climate.kitchen")

    def test_today_carries_yesterday(self):
        # Monday starts with Sunday's last value (16°) until 06:30.
        _, a = build(zone())
        self.assertEqual(a["today"], [["00:00", 16.0], ["06:30", 20.0], ["22:00", 15.0]])

    def test_today_starting_at_midnight(self):
        week = dict(WEEK, monday=day(("00:00", 18.0), ("07:00", 20.0)))
        self.assertEqual(sensors.today_points(week, MONDAY), [["00:00", 18.0], ["07:00", 20.0]])

    def test_no_schedules(self):
        _, a = build(zone(), schedule=None)
        self.assertIsNone(a["today"])

    def test_own_override_is_reverting(self):
        until = NOW + timedelta(hours=2)
        _, a = build(zone("TemporaryOverride", until), guard.Action.OWN, own_until=until)
        self.assertTrue(a["reverting"])
        self.assertEqual(a["own_until"], until.isoformat())

    def test_permanent_being_corrected(self):
        _, a = build(zone("PermanentOverride"), guard.Action.SET)
        self.assertTrue(a["reverting"])

    def test_guard_off(self):
        state, a = build(zone("TemporaryOverride", NOW), guard.Action.OFF, minutes=None)
        self.assertEqual(state, "off")
        self.assertFalse(a["reverting"])
        self.assertIsNone(a["guard_minutes"])
        self.assertEqual(a["icon"], "mdi:shield-off-outline")

    def test_trial_mode_does_not_revert(self):
        _, a = build(zone("TemporaryOverride", NOW), guard.Action.SET, dry_run=True)
        self.assertFalse(a["reverting"])
        self.assertTrue(a["dry_run"])

    def test_limit_is_not_reverting(self):
        _, a = build(zone("TemporaryOverride", NOW), guard.Action.LIMIT)
        self.assertFalse(a["reverting"])


class FakeHA:
    def __init__(self):
        self.sent = []
        self.connected = asyncio.Event()

    def local(self, moment):
        return moment

    async def set_state(self, entity_id, state, attributes):
        self.sent.append((entity_id, state, attributes))


class FakeChild:
    schedule = WEEK


class FakeEvohome:
    children = {"1": FakeChild()}


@unittest.skipIf(sensors is None, "aiohttp not installed")
class PublishTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(Path(self.tmp.name) / "state.json", 120)
        self.store.set_dry_run(False)
        self.ha = FakeHA()
        self.guard = guard.Guard(self.ha, self.store)
        self.guard.zones["1"] = zone()
        self.guard.decisions["1"] = guard.Decision(guard.Action.FOLLOWS)
        self.sensors = sensors.Sensors(self.ha, self.store, self.guard, FakeEvohome())

    async def asyncTearDown(self):
        self.tmp.cleanup()

    async def test_only_changes_are_sent(self):
        self.assertEqual(await self.sensors.publish(), 1)
        self.assertEqual(self.ha.sent[0][:2], ("sensor.evohome_planner_kitchen", "on"))
        self.assertEqual(await self.sensors.publish(), 0)  # nothing changed
        self.store.set_zone_choice("1", "off")
        self.assertEqual(await self.sensors.publish(), 1)
        self.assertEqual(self.ha.sent[-1][1], "off")

    async def test_reconnect_sends_all_again(self):
        await self.sensors.publish()
        await self.sensors.reconnected()
        self.assertEqual(await self.sensors.publish(), 1)

    async def test_unavailable_when_stopping(self):
        await self.sensors.publish()
        await self.sensors.mark_unavailable()
        entity_id, state, attributes = self.ha.sent[-1]
        self.assertEqual((entity_id, state), ("sensor.evohome_planner_kitchen", "unavailable"))
        self.assertEqual(set(attributes), {"friendly_name", "icon"})


@unittest.skipIf(sensors is None, "aiohttp not installed")
class SetStateTest(unittest.IsolatedAsyncioTestCase):
    async def test_posts_to_the_rest_api(self):
        from unittest import mock
        from aiohttp import ClientSession, web
        from planner import ha as ha_module

        received = []

        async def handler(request):
            received.append((request.path, request.headers.get("Authorization"), await request.json()))
            return web.json_response({}, status=201 if len(received) == 1 else 400)

        app = web.Application()
        app.router.add_post("/api/states/{entity_id}", handler)
        runner = web.AppRunner(app)
        await runner.setup()
        site = web.TCPSite(runner, "127.0.0.1", 0)
        await site.start()
        port = site._server.sockets[0].getsockname()[1]
        try:
            async with ClientSession() as session:
                client = ha_module.HomeAssistant(session, token="abc")
                with mock.patch.object(ha_module, "REST_URL", f"http://127.0.0.1:{port}/api"):
                    await client.set_state("sensor.evohome_planner_kitchen", "on", {"reverting": True})
                    with self.assertRaises(ha_module.HaError):
                        await client.set_state("sensor.evohome_planner_kitchen", "on", {})
        finally:
            await runner.cleanup()
        self.assertEqual(received[0], ("/api/states/sensor.evohome_planner_kitchen", "Bearer abc",
                                       {"state": "on", "attributes": {"reverting": True}}))


if __name__ == "__main__":
    unittest.main()
