"""Tests for recognising evohome zones in Home Assistant states."""

from __future__ import annotations

import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "evohome_planner"))

try:
    from planner.ha import evohome_zone
except ImportError:  # aiohttp not installed
    evohome_zone = None

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "ha_climate_kitchen_temporary.json"


@unittest.skipIf(evohome_zone is None, "aiohttp not installed")
class EvohomeZoneTest(unittest.TestCase):
    def test_real_zone(self):
        state = json.loads(FIXTURE.read_text(encoding="utf-8"))
        zone = evohome_zone(state)
        self.assertEqual(
            (zone.entity_id, zone.zone_id, zone.name), ("climate.kitchen", "1000001", "Kitchen")
        )

    def test_flat_zone_id(self):
        zone = evohome_zone({"entity_id": "climate.a", "attributes": {"zone_id": 5}})
        self.assertEqual(zone.zone_id, "5")

    def test_not_a_zone(self):
        for state in (
            {"entity_id": "climate.stadseiland", "attributes": {"status": {"system_id": "1"}}},
            {"entity_id": "climate.other", "attributes": {"temperature": 20}},
            {"entity_id": "sensor.x", "attributes": {"status": {"zone_id": "1"}}},
        ):
            with self.subTest(state["entity_id"]):
                self.assertIsNone(evohome_zone(state))


if __name__ == "__main__":
    unittest.main()
