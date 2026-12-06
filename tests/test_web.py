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

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "evohome_planner"))

try:
    from aiohttp.test_utils import TestClient, TestServer

    from planner import guard as guard_mod, web as web_mod
    from planner.evohome import Child, Evohome
    from planner.ha import HomeAssistant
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
        state = json.loads((FIXTURES / "ha_climate_keuken_temporary.json").read_text(encoding="utf-8"))

        ha = HomeAssistant(None, token="x")
        ha.connected.set()
        ha.language = "nl"  # default language of the requests below

        async def get_states():
            return [state]

        ha.get_states = get_states
        store = Store(data / "state.json", 180)
        guard = guard_mod.Guard(ha, store)
        await guard.check_all()

        evohome = Evohome(None, "", "", data)
        evohome.configured, evohome.error, evohome._set_up = True, None, True
        evohome._client = object()
        evohome.location = {"id": "1", "name": "Thuis"}
        self.device = FakeDevice(raw)
        evohome.children["7850499"] = Child("7850499", "Keuken", False, 5.0, 35.0, self.device)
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
        self.assertEqual(body["zones"][0]["name"], "Keuken")
        self.assertTrue(body["settings"]["dry_run"])
        self.assertEqual(body["language"], "nl")
        self.assertEqual(body["zones"][0]["note"]["text"], "zou 3 uur zetten")
        body = await (await self.client.get("/api/state", headers={"X-Planner-Lang": "en"})).json()
        self.assertEqual(body["language"], "en")
        self.assertEqual(body["zones"][0]["note"]["text"], "would set 3 h")

    async def test_settings(self):
        r = await self.client.post("/api/settings", json={"zone_id": "7850499", "choice": "off"})
        self.assertEqual(r.status, 200)
        body = await (await self.client.get("/api/state")).json()
        self.assertEqual(body["zones"][0]["choice"], "off")
        r = await self.client.post("/api/settings", json={"zone_id": "999", "choice": 60})
        self.assertEqual(r.status, 400)

    async def test_propose_apply_restore(self):
        schedule = await self.schedule()
        new = {**schedule, "monday": [{"time": "06:00", "temperature": 20}]}
        r = await self.client.post("/api/proposals", json={"changes": [{"zone_id": "7850499", "schedule": new}]})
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

    async def test_conflict_is_not_written(self):
        schedule = await self.schedule()
        new = {**schedule, "monday": [{"time": "06:00", "temperature": 20}]}
        proposal = await (await self.client.post(
            "/api/proposals", json={"changes": [{"zone_id": "7850499", "schedule": new}]})).json()
        self.device.days[1]["switchpoints"][0]["heat_setpoint"] = 18.0  # changed elsewhere
        result = await (await self.client.post(f"/api/proposals/{proposal['id']}/apply")).json()
        self.assertFalse(result["ok"])
        self.assertIn("intussen gewijzigd", result["problems"][0])
        self.assertEqual(self.device.writes, 0)

    async def test_invalid_schedule_message_in_dutch(self):
        r = await self.client.post("/api/proposals", json={"changes": [
            {"zone_id": "7850499", "schedule": {"monday": [{"time": "06:05", "temperature": 20}]}}]})
        self.assertEqual(r.status, 400)
        body = await r.json()
        self.assertEqual(body["error"], "maandag: ongeldige tijd 06:05 (stappen van 10 minuten).")
        self.assertEqual(body["code"], "invalid_time")
        r = await self.client.post("/api/proposals?lang=en", json={"changes": [
            {"zone_id": "7850499", "schedule": {"monday": [{"time": "06:05", "temperature": 20}]}}]})
        self.assertEqual((await r.json())["error"], "Monday: invalid time 06:05 (steps of 10 minutes).")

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


if __name__ == "__main__":
    unittest.main()
