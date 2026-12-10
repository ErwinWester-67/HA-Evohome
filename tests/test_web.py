"""API tests for planner.web with a fake evohome and Home Assistant (needs aiohttp)."""

from __future__ import annotations

import asyncio
import copy
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "evohome_planner"))

try:
    from aiohttp.test_utils import TestClient, TestServer

    from planner import guard as guard_mod, web as web_mod
    from planner.evohome import Child, Evohome
    from planner.ha import HomeAssistant
    from planner.period import heat_minutes
    from planner.push import Push
    from planner.store import Store
except ImportError:  # aiohttp or evohome-async not installed
    TestClient = None

FIXTURES = Path(__file__).resolve().parent / "fixtures"


class FakeDevice:
    def __init__(self, days):
        self.days = copy.deepcopy(days)
        self.writes = 0

    async def get_schedule(self):
        return copy.deepcopy(self.days)

    async def set_schedule(self, days):
        self.writes += 1
        self.days = [{**d, "day_of_week": d["day_of_week"].lower()} for d in days]


@unittest.skipIf(TestClient is None, "aiohttp / evohome-async not installed")
class WebApiTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        os.environ["PLANNER_DEV"] = "1"
        self._tmp = tempfile.TemporaryDirectory()
        data = Path(self._tmp.name)
        raw = json.loads((FIXTURES / "evohome_schedule_raw.json").read_text(encoding="utf-8"))
        state = json.loads((FIXTURES / "ha_climate_kitchen_temporary.json").read_text(encoding="utf-8"))
        # The recorded end time lies in the past; an expired override is reset (0.8.2).
        state["attributes"]["status"]["setpoint_status"]["until"] = "2099-01-01T22:00:00+01:00"

        ha = HomeAssistant(None, token="x")
        ha.connected.set()
        ha.language = "en"  # default language of the requests below

        async def get_states():
            return [state]

        ha.get_states = get_states
        store = Store(data / "state.json", 180)
        guard = guard_mod.Guard(ha, store)
        await guard.check_all()

        evohome = Evohome(None, "", "", data)
        evohome.configured, evohome.error, evohome._set_up = True, None, True
        evohome._client = object()
        evohome.location = {"id": "1", "name": "Home"}
        self.device = FakeDevice(raw)
        evohome.children["1000001"] = Child("1000001", "Kitchen", False, 5.0, 35.0, self.device)
        await evohome.refresh(force=True)

        app = web_mod.create_app(ha, "test", store, guard, evohome, Push())
        self.client = TestClient(TestServer(app, host="127.0.0.1"))
        await self.client.start_server()
        self.data = data

    async def asyncTearDown(self):
        await self.client.close()
        self._tmp.cleanup()
        os.environ.pop("PLANNER_DEV", None)

    async def schedule(self):
        body = await (await self.client.get("/api/schedules")).json()
        return body["zones"][0]["schedule"]

    async def test_state(self):
        body = await (await self.client.get("/api/state")).json()
        self.assertEqual(body["zones"][0]["name"], "Kitchen")
        self.assertTrue(body["settings"]["dry_run"])
        self.assertEqual(body["language"], "en")
        self.assertEqual(body["zones"][0]["note"]["text"], "would set 3 h")
        self.assertTrue(body["api_address"].startswith("http://"))
        self.assertTrue(body["api_address"].endswith(":8099"))
        # The web page asks for its own language (here Dutch).
        body = await (await self.client.get("/api/state", headers={"X-Planner-Lang": "nl"})).json()
        self.assertEqual(body["language"], "nl")
        self.assertEqual(body["zones"][0]["note"]["text"], "zou 3 uur zetten")

    async def test_package_download(self):
        with mock.patch.dict(os.environ, {"PLANNER_HOSTNAME": "abc12345-evohome-planner"}):
            r = await self.client.get("/package/evohome_planner.yaml")
            text = await r.text()
        self.assertEqual(r.status, 200)
        self.assertIn("attachment", r.headers["Content-Disposition"])
        self.assertIn("http://abc12345-evohome-planner:8099/api/zones", text)
        self.assertNotIn("http://local-evohome-planner:8099", text)

    async def test_settings(self):
        r = await self.client.post("/api/settings", json={"zone_id": "1000001", "choice": "off"})
        self.assertEqual(r.status, 200)
        body = await (await self.client.get("/api/state")).json()
        self.assertEqual(body["zones"][0]["choice"], "off")
        r = await self.client.post("/api/settings", json={"zone_id": "999", "choice": 60})
        self.assertEqual(r.status, 400)

    async def test_propose_apply_restore(self):
        schedule = await self.schedule()
        new = {**schedule, "monday": [{"time": "06:00", "temperature": 20}]}
        r = await self.client.post("/api/proposals", json={"changes": [{"zone_id": "1000001", "schedule": new}]})
        proposal = await r.json()
        self.assertEqual(list(proposal["changes"][0]["days"]), ["monday"])
        self.assertEqual(self.device.writes, 0)  # nothing written yet

        r = await self.client.post(f"/api/proposals/{proposal['id']}/apply")
        result = await r.json()
        self.assertEqual((result["ok"], result["problems"]), (True, []))
        self.assertEqual(self.device.writes, 1)
        self.assertEqual((await self.schedule())["monday"], [{"time": "06:00", "temperature": 20.0}])

        # The same proposal cannot be applied twice.
        r = await self.client.post(f"/api/proposals/{proposal['id']}/apply")
        self.assertEqual(r.status, 404)

        # Restoring the backup made before the write brings the old schedule back.
        backups = (await (await self.client.get("/api/backups")).json())["backups"]
        self.assertEqual(len(backups), 1)
        r = await self.client.post(f"/api/backups/{backups[0]['name']}/restore")
        restore = await r.json()
        r = await self.client.post(f"/api/proposals/{restore['id']}/apply")
        self.assertTrue((await r.json())["ok"])
        self.assertEqual(await self.schedule(), schedule)

        # The log tells which backup was restored, the plain apply before it not.
        log = (await (await self.client.get("/api/activity")).json())["activity"]
        self.assertEqual([i["key"] for i in log[:2]], ["act_backup_restored", "act_schedule_changed"])
        self.assertEqual(log[0]["params"]["days"], "monday")
        self.assertRegex(log[0]["params"]["restored"], r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$")
        self.assertRegex(log[0]["text"], r"^backup of \d{4}-.* restored \(Monday\); backup before: \d{8}-\d{6}")

    async def test_conflict_is_not_written(self):
        schedule = await self.schedule()
        new = {**schedule, "monday": [{"time": "06:00", "temperature": 20}]}
        proposal = await (await self.client.post(
            "/api/proposals", json={"changes": [{"zone_id": "1000001", "schedule": new}]})).json()
        self.device.days[1]["switchpoints"][0]["heat_setpoint"] = 18.0  # changed elsewhere
        result = await (await self.client.post(f"/api/proposals/{proposal['id']}/apply")).json()
        self.assertFalse(result["ok"])
        self.assertIn("changed in the meantime", result["problems"][0])
        self.assertEqual(self.device.writes, 0)

    async def test_invalid_schedule_message(self):
        r = await self.client.post("/api/proposals", json={"changes": [
            {"zone_id": "1000001", "schedule": {"monday": [{"time": "06:05", "temperature": 20}]}}]})
        self.assertEqual(r.status, 400)
        body = await r.json()
        self.assertEqual(body["error"], "Monday: invalid time 06:05 (steps of 10 minutes).")
        self.assertEqual(body["code"], "invalid_time")
        # The web page in Dutch gets the Dutch translation.
        r = await self.client.post("/api/proposals?lang=nl", json={"changes": [
            {"zone_id": "1000001", "schedule": {"monday": [{"time": "06:05", "temperature": 20}]}}]})
        self.assertEqual((await r.json())["error"], "maandag: ongeldige tijd 06:05 (stappen van 10 minuten).")

    async def test_page_has_versioned_files(self):
        r = await self.client.get("/")
        html = await r.text()
        self.assertIn("static/app.js?v=test", html)
        self.assertNotIn("{{version}}", html)
        r = await self.client.get("/static/app.js")
        self.assertEqual(r.headers.get("Cache-Control"), "no-cache")
        for language in ("nl", "en"):
            r = await self.client.get(f"/static/i18n/{language}.json")
            self.assertEqual(r.status, 200)

    async def test_backup_name_is_checked(self):
        r = await self.client.get("/api/backups/..%2Fstate.json")
        self.assertEqual(r.status, 404)

    # --- API for Home Assistant scripts ---

    async def test_api_zones_heat_minutes(self):
        # How long the zone heats per week, from the schedule the app holds.
        body = await (await self.client.get("/api/zones")).json()
        minutes = body["zones"][0]["heat_minutes"]
        self.assertIsInstance(minutes, int)
        self.assertEqual(minutes, heat_minutes(await self.schedule()))

    async def test_api_zones_and_schedule(self):
        body = await (await self.client.get("/api/zones")).json()
        self.assertEqual(body["zones"][0]["entity_id"], "climate.kitchen")
        self.assertEqual(body["message"], "Kitchen")
        for name in ("Kitchen", "KITCHEN", "climate.kitchen", "kitchen", "1000001"):
            r = await self.client.get(f"/api/schedule/{name}")
            self.assertEqual(r.status, 200, name)
        body = await r.json()
        self.assertTrue(body["message"].startswith("Kitchen:\nMonday: 01:00 15.0°"))
        r = await self.client.get("/api/schedule/attic?lang=nl")  # always English
        self.assertEqual(r.status, 404)
        self.assertEqual((await r.json())["error"], 'Zone "attic" not found. Known zones: Kitchen.')

    async def test_api_activity(self):
        self.client.app[web_mod.GUARD_KEY].activity.appendleft(guard_mod.Activity(
            guard_mod.Guard.now(), "Kitchen",
            web_mod.msg("nothing_written", error=web_mod.msg("not_fetched")), "warning"))
        r = await self.client.get("/api/activity?lang=nl")  # always English
        self.assertEqual(r.status, 200)
        body = await r.json()
        item = body["activity"][0]
        self.assertEqual(item["zone"], "Kitchen")
        self.assertEqual(item["level"], "warning")
        self.assertEqual(item["text"], "Nothing written: The schedule of this zone has not been fetched yet.")
        self.assertEqual(item["key"], "nothing_written")
        self.assertEqual(item["params"], {"error": {"key": "not_fetched", "params": {}}})
        self.assertIn("Kitchen: Nothing written", body["message"])

    async def test_api_propose_and_apply(self):
        r = await self.client.post("/api/schedule/propose", json={
            "zone": "kitchen", "days": "mon", "from": "13:00", "to": "15:00", "temperature": 18.5})
        self.assertEqual(r.status, 200)
        proposal = await r.json()
        self.assertIn("Monday: 01:00 15.0° · 23:00 15.0° → 01:00 15.0° · 13:00 18.5° · 15:00 15.0° · 23:00 15.0°",
                      proposal["message"])
        self.assertIn("only a proposal", proposal["message"])
        self.assertEqual(self.device.writes, 0)
        r = await self.client.post(f"/api/schedule/apply/{proposal['id']}")
        body = await r.json()
        self.assertTrue(body["ok"], body)
        self.assertEqual(body["message"], "Applied and checked.")
        self.assertEqual(self.device.writes, 1)
        schedule = await self.schedule()
        self.assertEqual(schedule["monday"][1], {"time": "13:00", "temperature": 18.5})
        r = await self.client.post(f"/api/schedule/apply/{proposal['id']}")
        self.assertEqual(r.status, 404)

    async def test_apply_is_logged(self):
        r = await self.client.post("/api/schedule/propose", json={
            "zone": "kitchen", "days": "mon,tue", "from": "13:00", "to": "15:00", "temperature": 18.5})
        proposal = await r.json()
        await self.client.post(f"/api/schedule/apply/{proposal['id']}")
        body = await (await self.client.get("/api/activity")).json()
        item = body["activity"][0]
        self.assertEqual(item["zone"], "Kitchen")
        self.assertEqual(item["key"], "act_schedule_changed")
        self.assertEqual(item["params"]["days"], "monday,tuesday")
        self.assertTrue(item["text"].startswith("weekly schedule changed (Monday, Tuesday); backup "))

    async def test_api_propose_points(self):
        r = await self.client.post("/api/schedule/propose", json={
            "zone": "kitchen", "days": "tue,wed",
            "points": [{"time": "06:30", "temperature": 21}, {"time": "22:00", "temperature": 17}]})
        self.assertEqual(r.status, 200)
        proposal = await r.json()
        days = proposal["changes"][0]["days"]
        # Thursday keeps its night (Wednesday now ends at 17° instead of 15°).
        self.assertEqual(sorted(days), ["thursday", "tuesday", "wednesday"])
        self.assertEqual(days["thursday"]["after"][0], {"time": "00:00", "temperature": 15.0})
        self.assertEqual(days["tuesday"]["after"], [{"time": "06:30", "temperature": 21.0},
                                                    {"time": "22:00", "temperature": 17.0}])
        r = await self.client.post("/api/schedule/propose", json={
            "zone": "kitchen", "days": "tue", "points": [{"time": "06:05", "temperature": 21}]})
        self.assertEqual(r.status, 400)
        self.assertIn("Invalid time", (await r.json())["error"])
        r = await self.client.post("/api/schedule/propose", json={
            "zone": "kitchen", "days": "tue", "points": "06:30 21"})
        self.assertIn("Invalid switchpoints", (await r.json())["error"])

    async def add_children(self):
        """Two more zones with other schedules, and hot water."""
        evohome = self.client.app[web_mod.EVOHOME_KEY]
        flat = [{"day_of_week": d, "switchpoints": [{"time_of_day": "00:00:00", "heat_setpoint": 17.0}]}
                for d in ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")]
        self.hall, self.bedroom = FakeDevice(flat), FakeDevice(flat)
        evohome.children["1000002"] = Child("1000002", "Hall", False, 5.0, 35.0, self.hall)
        evohome.children["1000003"] = Child("1000003", "Bedroom", False, 5.0, 35.0, self.bedroom)
        evohome.children["1000009"] = Child("1000009", "Hot water", True, 30.0, 85.0, FakeDevice(flat))
        await evohome.refresh(force=True)
        return evohome

    async def test_api_copy(self):
        evohome = await self.add_children()
        r = await self.client.post("/api/schedule/copy", json={"zone": "kitchen", "to": "Hall, bedroom"})
        self.assertEqual(r.status, 200, await r.text())
        proposal = await r.json()
        self.assertEqual([c["name"] for c in proposal["changes"]], ["Hall", "Bedroom"])
        self.assertIn("only a proposal", proposal["message"])
        self.assertEqual(self.hall.writes + self.bedroom.writes, 0)
        r = await self.client.post(f"/api/schedule/apply/{proposal['id']}")
        body = await r.json()
        self.assertTrue(body["ok"], body)
        kitchen = evohome.children["1000001"].schedule
        self.assertEqual(evohome.children["1000002"].schedule, kitchen)
        self.assertEqual(evohome.children["1000003"].schedule, kitchen)
        # A list works too; a zone that already has the schedule gives no change.
        r = await self.client.post("/api/schedule/copy", json={"zone": "kitchen", "to": ["1000002"]})
        self.assertEqual((await r.json())["changes"], [])

    async def test_api_copy_errors(self):
        await self.add_children()
        cases = [
            ({"zone": "kitchen", "to": "kitchen"}, "cannot be copied to itself"),
            ({"zone": "kitchen", "to": "Hot water"}, "not possible for hot water"),
            ({"zone": "kitchen", "to": "Attic"}, 'Zone "Attic" not found'),
            ({"zone": "kitchen", "to": ""}, "Missing: to"),
            ({"zone": "kitchen", "to": " , "}, "Missing: to"),
            ({"zone": "Hot water", "to": "Hall"}, "not possible for hot water"),
        ]
        for body, text in cases:
            r = await self.client.post("/api/schedule/copy", json=body)
            self.assertIn(r.status, (400, 404), body)
            self.assertIn(text, (await r.json())["error"], body)

    async def test_api_propose_schedules(self):
        evohome = await self.add_children()
        kitchen = copy.deepcopy(evohome.children["1000001"].schedule)
        kitchen["monday"] = [{"time": "06:30", "temperature": 21}, {"time": "22:00", "temperature": 15}]
        hall = copy.deepcopy(evohome.children["1000002"].schedule)
        hall["sunday"] = [{"time": "00:00", "temperature": 17}, {"time": "09:00", "temperature": 19.5}]
        same = copy.deepcopy(evohome.children["1000003"].schedule)
        r = await self.client.post("/api/schedule/propose_schedules", json={"changes": [
            {"zone": "kitchen", "schedule": kitchen}, {"zone": "1000002", "schedule": hall},
            {"zone": "Bedroom", "schedule": same}]})
        self.assertEqual(r.status, 200, await r.text())
        proposal = await r.json()
        # Bedroom does not change and is left out.
        self.assertEqual([c["name"] for c in proposal["changes"]], ["Kitchen", "Hall"])
        self.assertEqual(sorted(proposal["changes"][1]["days"]), ["sunday"])
        self.assertEqual(self.device.writes + self.hall.writes, 0)
        body = await (await self.client.post(f"/api/schedule/apply/{proposal['id']}")).json()
        self.assertTrue(body["ok"], body)
        self.assertEqual(evohome.children["1000001"].schedule["monday"][0], {"time": "06:30", "temperature": 21.0})
        self.assertEqual(evohome.children["1000002"].schedule["sunday"][1], {"time": "09:00", "temperature": 19.5})

    async def test_api_propose_schedules_errors(self):
        evohome = await self.add_children()
        good = copy.deepcopy(evohome.children["1000001"].schedule)
        hot = copy.deepcopy(good)
        hot["monday"] = [{"time": "06:30", "temperature": 50}]
        cases = [
            ({}, "Missing: changes"),
            ({"changes": []}, "Missing: changes"),
            ({"changes": "kitchen"}, "Invalid input"),
            ({"changes": [{"zone": "kitchen"}]}, "Missing: schedule"),
            ({"changes": [{"zone": "Attic", "schedule": good}]}, 'Zone "Attic" not found'),
            ({"changes": [{"zone": "Hot water", "schedule": good}]}, "not possible for hot water"),
            ({"changes": [{"zone": "kitchen", "schedule": hot}]}, "temperature"),
            ({"changes": [{"zone": "kitchen", "schedule": "x"}]}, ""),
        ]
        for body, text in cases:
            r = await self.client.post("/api/schedule/propose_schedules", json=body)
            self.assertIn(r.status, (400, 404), body)
            self.assertIn(text, (await r.json())["error"], body)

    def test_activity_survives_a_restart(self):
        path = self.data / "activity.json"
        first = guard_mod.Guard(None, None, activity_path=path)
        first.note("Kitchen", web_mod.msg("act_schedule_changed", days="monday", backup="b.json"))
        first.note("Hall", web_mod.msg("act_schedule_not_written", error=web_mod.msg("timeout")), "warning")
        second = guard_mod.Guard(None, None, activity_path=path)
        self.assertEqual([a.zone for a in second.activity], ["Hall", "Kitchen"])
        self.assertEqual(second.activity[0].level, "warning")
        self.assertEqual(second.activity[0].text, first.activity[0].text)
        path.write_text("not json", encoding="utf-8")
        self.assertEqual(len(guard_mod.Guard(None, None, activity_path=path).activity), 0)

    async def test_api_propose_errors(self):
        cases = [
            ({"zone": "kitchen", "days": "mon", "from": "9", "to": "7", "temperature": 20}, "end time"),
            ({"zone": "kitchen", "days": "ma-vr", "from": "7", "to": "9", "temperature": 20}, "Unknown days: ma-vr"),
            ({"zone": "kitchen", "days": "mon", "from": "7:05", "to": "9", "temperature": 20}, "Invalid time"),
            ({"zone": "kitchen", "days": "mon", "from": "7", "to": "9", "temperature": 50}, "temperature must be between"),
            ({"zone": "kitchen", "days": "mon", "from": "7", "to": "9"}, "Missing: temperature"),
            ({"zone": "kitchen", "dagen": "mon", "van": "7", "tot": "9", "temperatuur": 20}, "Missing: days"),
        ]
        for body, text in cases:
            r = await self.client.post("/api/schedule/propose?lang=nl", json=body)  # still English
            self.assertEqual(r.status, 400, body)
            self.assertIn(text, (await r.json())["error"])

    async def test_api_duration(self):
        r = await self.client.post("/api/settings/duration", json={"zone": "Kitchen", "duration": "1h"})
        self.assertEqual((await r.json())["message"], "Kitchen: falls back after 1 h.")
        r = await self.client.post("/api/settings/duration", json={"zone": "Kitchen", "duration": "uit"})
        self.assertEqual(r.status, 400)  # English only
        r = await self.client.post("/api/settings/duration", json={"zone": "Kitchen", "duration": "off"})
        self.assertEqual((await r.json())["message"], "Kitchen: is not guarded.")
        body = await (await self.client.get("/api/zones")).json()
        self.assertEqual(body["zones"][0]["choice"], "off")
        r = await self.client.post("/api/settings/duration", json={"duration": "2h"})
        self.assertEqual((await r.json())["message"], "The default duration is now 2 h.")
        r = await self.client.post("/api/settings/duration", json={"duration": "5h"})
        self.assertEqual(r.status, 400)

    def test_ha_core_only_for_the_api(self):
        from unittest.mock import Mock
        async def handler(request):
            return web_mod.web.Response(text="ok")
        async def call(path):
            request = Mock(remote="172.30.32.1", path=path)
            return await web_mod.only_ingress(request, handler)
        import asyncio
        self.assertEqual(asyncio.run(call("/api/zones")).text, "ok")
        with self.assertRaises(web_mod.web.HTTPForbidden):
            asyncio.run(call("/"))


if __name__ == "__main__":
    unittest.main()
