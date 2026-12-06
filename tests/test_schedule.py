"""Tests for schedule.py. Standard library only:

    python -m unittest discover -s tests -v
"""

from __future__ import annotations

import json
from pathlib import Path
import sys
import unittest

# The app's code lives in evohome_planner/planner.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "evohome_planner"))

from planner import schedule  # noqa: E402

DAYS = schedule.DAYS
ScheduleError = schedule.ScheduleError


def week(points):
    return {day: [dict(p) for p in points] for day in DAYS}


ZONE_WEEK = week(
    [{"time": "06:30", "temperature": 20.0}, {"time": "22:30", "temperature": 15.0}]
)


class FromApiTest(unittest.TestCase):
    def test_zone_snake_case_lowercase_days(self):
        days = [
            {
                "day_of_week": "monday",
                "switchpoints": [
                    {"heat_setpoint": 15.0, "time_of_day": "22:30:00"},
                    {"heat_setpoint": 20.0, "time_of_day": "06:30:00"},
                ],
            }
        ]
        result = schedule.from_api(days, dhw=False)
        self.assertEqual(
            result["monday"],
            [
                {"time": "06:30", "temperature": 20.0},
                {"time": "22:30", "temperature": 15.0},
            ],
        )
        self.assertEqual(result["sunday"], [])

    def test_zone_camel_case_vendor_days(self):
        days = [
            {
                "dayOfWeek": "Tuesday",
                "switchpoints": [{"heatSetpoint": 19.5, "timeOfDay": "07:00:00"}],
            }
        ]
        result = schedule.from_api(days, dhw=False)
        self.assertEqual(result["tuesday"], [{"time": "07:00", "temperature": 19.5}])

    def test_dhw(self):
        days = [
            {
                "day_of_week": "Sunday",
                "switchpoints": [
                    {"dhw_state": "On", "time_of_day": "06:00:00"},
                    {"dhw_state": "off", "time_of_day": "08:00:00"},
                ],
            }
        ]
        result = schedule.from_api(days, dhw=True)
        self.assertEqual(
            result["sunday"],
            [{"time": "06:00", "state": "on"}, {"time": "08:00", "state": "off"}],
        )


class ToApiTest(unittest.TestCase):
    def test_zone(self):
        days = schedule.to_api(ZONE_WEEK, dhw=False)
        self.assertEqual(len(days), 7)
        self.assertEqual(
            days[0],
            {
                "day_of_week": "Monday",
                "switchpoints": [
                    {"time_of_day": "06:30:00", "heat_setpoint": 20.0},
                    {"time_of_day": "22:30:00", "heat_setpoint": 15.0},
                ],
            },
        )

    def test_dhw(self):
        days = schedule.to_api(week([{"time": "06:00", "state": "on"}]), dhw=True)
        self.assertEqual(
            days[6],
            {
                "day_of_week": "Sunday",
                "switchpoints": [{"time_of_day": "06:00:00", "dhw_state": "On"}],
            },
        )

    def test_round_trip(self):
        self.assertEqual(
            schedule.from_api(schedule.to_api(ZONE_WEEK, dhw=False), dhw=False),
            ZONE_WEEK,
        )


class ValidateTest(unittest.TestCase):
    def assertError(self, key, value, **kwargs):
        kwargs.setdefault("dhw", False)
        with self.assertRaises(ScheduleError) as ctx:
            schedule.validate(value, **kwargs)
        self.assertEqual(ctx.exception.key, key)
        return ctx.exception

    def test_full_week_is_normalised(self):
        raw = week([{"time": "6:30", "temperature": 20}, {"time": "22:30:00", "temperature": "15.5"}])
        result = schedule.validate(raw, dhw=False)
        self.assertEqual(
            result["friday"],
            [
                {"time": "06:30", "temperature": 20.0},
                {"time": "22:30", "temperature": 15.5},
            ],
        )

    def test_day_names_any_case(self):
        raw = {day.upper(): points for day, points in ZONE_WEEK.items()}
        self.assertEqual(schedule.validate(raw, dhw=False), ZONE_WEEK)

    def test_missing_days_taken_from_current(self):
        new_monday = [{"time": "07:00", "temperature": 21}]
        result = schedule.validate(
            {"monday": new_monday}, dhw=False, current=ZONE_WEEK
        )
        self.assertEqual(result["monday"], [{"time": "07:00", "temperature": 21.0}])
        self.assertEqual(result["tuesday"], ZONE_WEEK["tuesday"])

    def test_missing_day_without_current(self):
        self.assertError("missing_day", {"monday": ZONE_WEEK["monday"]})

    def test_not_a_schedule(self):
        self.assertError("not_a_schedule", [])
        self.assertError("not_a_schedule", {})
        self.assertError("not_a_schedule", "monday")

    def test_unknown_day(self):
        err = self.assertError(
            "unknown_day", {"maandag": ZONE_WEEK["monday"]}, current=ZONE_WEEK
        )
        self.assertEqual(err.placeholders, {"day": "maandag"})

    def test_no_switchpoints(self):
        self.assertError("no_switchpoints", {"monday": []}, current=ZONE_WEEK)

    def test_too_many_switchpoints(self):
        points = [{"time": f"{h:02d}:00", "temperature": 18} for h in range(7)]
        self.assertError("too_many_switchpoints", {"monday": points}, current=ZONE_WEEK)

    def test_invalid_time(self):
        for time in ("06:35", "24:00", "6.30", "06:30:15", 630, ""):
            with self.subTest(time=time):
                self.assertError(
                    "invalid_time",
                    {"monday": [{"time": time, "temperature": 20}]},
                    current=ZONE_WEEK,
                )

    def test_times_not_ascending(self):
        for points in (
            [{"time": "22:00", "temperature": 15}, {"time": "06:00", "temperature": 20}],
            [{"time": "06:00", "temperature": 15}, {"time": "06:00", "temperature": 20}],
        ):
            with self.subTest(points=points):
                self.assertError(
                    "times_not_ascending", {"monday": points}, current=ZONE_WEEK
                )

    def test_invalid_temperature(self):
        for temp in (4.5, 35.5, 20.3, "warm", True, None):
            with self.subTest(temp=temp):
                self.assertError(
                    "invalid_temperature",
                    {"monday": [{"time": "06:00", "temperature": temp}]},
                    current=ZONE_WEEK,
                )

    def test_zone_limits(self):
        self.assertError(
            "invalid_temperature",
            {"monday": [{"time": "06:00", "temperature": 26}]},
            current=ZONE_WEEK,
            max_temp=25.0,
        )

    def test_invalid_switchpoint(self):
        for point in ({"temperature": 20}, {"time": "06:00"}, "06:00"):
            with self.subTest(point=point):
                self.assertError(
                    "invalid_switchpoint", {"monday": [point]}, current=ZONE_WEEK
                )

    def test_dhw_states(self):
        raw = week(
            [
                {"time": "06:00", "state": True},
                {"time": "08:00", "state": "OFF"},
                {"time": "17:00", "state": "on"},
                {"time": "19:00", "state": False},
            ]
        )
        result = schedule.validate(raw, dhw=True)
        self.assertEqual(
            [p["state"] for p in result["monday"]], ["on", "off", "on", "off"]
        )

    def test_dhw_invalid_state(self):
        dhw_week = week([{"time": "06:00", "state": "on"}])
        self.assertError(
            "invalid_state",
            {"monday": [{"time": "06:00", "state": "auto"}]},
            dhw=True,
            current=dhw_week,
        )
        self.assertError(
            "invalid_switchpoint",
            {"monday": [{"time": "06:00", "temperature": 20}]},
            dhw=True,
            current=dhw_week,
        )

    def test_output_of_get_can_be_written_back(self):
        self.assertEqual(
            schedule.validate(ZONE_WEEK, dhw=False, current=ZONE_WEEK), ZONE_WEEK
        )


class RealFormatTest(unittest.TestCase):
    """The format evohome-async 3.1.0 returned for a real zone (2026-12-06)."""

    def setUp(self):
        path = Path(__file__).resolve().parent / "fixtures" / "evohome_schedule_raw.json"
        self.raw = json.loads(path.read_text(encoding="utf-8"))

    def test_read(self):
        readable = schedule.from_api(self.raw, dhw=False)
        self.assertEqual(
            readable["monday"],
            [{"time": "01:00", "temperature": 15.0}, {"time": "23:00", "temperature": 15.0}],
        )
        self.assertEqual(list(readable), list(DAYS))

    def test_read_validate_write_round_trip(self):
        readable = schedule.from_api(self.raw, dhw=False)
        checked = schedule.validate(readable, dhw=False)
        written = schedule.to_api(checked, dhw=False)
        # evohome-async accepts "Monday" and "monday" alike (both become "Monday").
        self.assertEqual(
            [{**day, "day_of_week": day["day_of_week"].lower()} for day in written],
            self.raw,
        )


if __name__ == "__main__":
    unittest.main()
