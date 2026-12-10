"""Tests for planner.period (periods for the API and Assist)."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "evohome_planner"))

from planner import period  # noqa: E402
from planner.period import (  # noqa: E402
    PeriodError, apply_period, heat_minutes, parse_days, parse_points, parse_time, set_points,
)
from planner.schedule import DAYS, validate  # noqa: E402


def day(*points):
    return [{"time": t, "temperature": v} for t, v in points]


# 06:30 20°, 22:00 15° every day (like a living room).
WEEK = {d: day(("06:30", 20.0), ("22:00", 15.0)) for d in DAYS}


class ParseTest(unittest.TestCase):
    def test_days(self):
        self.assertEqual(parse_days("mon-fri"), list(DAYS[:5]))
        self.assertEqual(parse_days("sat,sun"), list(DAYS[5:]))
        self.assertEqual(parse_days("all"), list(DAYS))
        self.assertEqual(parse_days("weekend"), list(DAYS[5:]))
        self.assertEqual(parse_days("Weekdays"), list(DAYS[:5]))
        self.assertEqual(parse_days("monday-wednesday"), list(DAYS[:3]))
        self.assertEqual(parse_days("tue, thu"), ["tuesday", "thursday"])
        self.assertEqual(parse_days("fri-mon"), ["monday", "friday", "saturday", "sunday"])
        self.assertEqual(parse_days(["Saturday", "sun"]), list(DAYS[5:]))
        # English only: other words are refused with a clear message.
        for bad in ("", "tomorrow", "mon-xx", "ma-vr", "alle", "za,zo"):
            with self.assertRaises(PeriodError):
                parse_days(bad)

    def test_times(self):
        self.assertEqual(parse_time("7"), 420)
        self.assertEqual(parse_time("7:30"), 450)
        self.assertEqual(parse_time("24:00"), 1440)
        for bad in ("7:05", "25:00", "x", "7:60", None, "07.30", "7u"):
            with self.assertRaises(PeriodError):
                parse_time(bad)


class ApplyTest(unittest.TestCase):
    def test_period_inside_the_day(self):
        new = apply_period(WEEK, ["monday"], parse_time("13:00"), parse_time("15:00"), 18)
        self.assertEqual(new["monday"], day(("06:30", 20.0), ("13:00", 18.0), ("15:00", 20.0), ("22:00", 15.0)))
        self.assertEqual(new["tuesday"], WEEK["tuesday"])
        validate(new, dhw=False)

    def test_period_replaces_points_inside(self):
        new = apply_period(WEEK, ["saturday"], parse_time("6"), parse_time("9"), 21)
        # 06:30 lies inside the period; at 09:00 the old value (20) comes back.
        self.assertEqual(new["saturday"], day(("06:00", 21.0), ("09:00", 20.0), ("22:00", 15.0)))

    def test_no_redundant_points(self):
        new = apply_period(WEEK, ["monday"], parse_time("8"), parse_time("10"), 20)
        self.assertEqual(new["monday"], WEEK["monday"])
        new = apply_period(WEEK, ["monday"], parse_time("20"), parse_time("22"), 18)
        self.assertEqual(new["monday"], day(("06:30", 20.0), ("20:00", 18.0), ("22:00", 15.0)))

    def test_until_midnight_keeps_next_morning(self):
        new = apply_period(WEEK, ["friday"], parse_time("21"), parse_time("24:00"), 21)
        self.assertEqual(new["friday"], day(("06:30", 20.0), ("21:00", 21.0)))
        # Saturday 00:00-06:30 was 15° (carried from Friday) and stays 15°.
        self.assertEqual(new["saturday"], day(("00:00", 15.0), ("06:30", 20.0), ("22:00", 15.0)))
        validate(new, dhw=False)

    def test_errors(self):
        with self.assertRaises(PeriodError) as ctx:
            apply_period(WEEK, ["monday"], parse_time("9"), parse_time("7"), 20)
        self.assertEqual(ctx.exception.key, "period_order")
        busy = {d: day(("01:00", 15), ("04:00", 16), ("08:00", 17), ("12:00", 18), ("16:00", 19), ("20:00", 20)) for d in DAYS}
        new = apply_period(busy, ["monday"], parse_time("13"), parse_time("14"), 22)
        with self.assertRaises(Exception):  # 8 switchpoints: validate refuses
            validate(new, dhw=False)

    def test_original_is_not_changed(self):
        before = {d: [dict(p) for p in WEEK[d]] for d in DAYS}
        apply_period(WEEK, list(DAYS), parse_time("13"), parse_time("15"), 18)
        self.assertEqual(WEEK, before)


class SetPointsTest(unittest.TestCase):
    def test_days_get_exactly_these_points(self):
        points = parse_points([{"time": "22:00", "temperature": 15}, {"time": "6:30", "temperature": "21"}])
        self.assertEqual(points, day(("06:30", 21.0), ("22:00", 15.0)))
        new = set_points(WEEK, ["tuesday", "wednesday"], points)
        self.assertEqual(new["tuesday"], points)
        self.assertEqual(new["wednesday"], points)
        self.assertEqual(new["monday"], WEEK["monday"])
        validate(new, dhw=False)

    def test_removing_points(self):
        busy = dict(WEEK, tuesday=day(("06:30", 20.0), ("07:00", 18.0), ("09:00", 20.0), ("22:00", 15.0)))
        new = set_points(busy, ["tuesday"], parse_points([{"time": "06:30", "temperature": 20},
                                                         {"time": "22:00", "temperature": 15}]))
        self.assertEqual(new["tuesday"], WEEK["tuesday"])

    def test_next_morning_kept_when_last_point_changes(self):
        new = set_points(WEEK, ["friday"], parse_points([{"time": "06:30", "temperature": 20}]))
        # Friday now ends at 20°; Saturday 00:00-06:30 was 15° and stays 15°.
        self.assertEqual(new["saturday"], day(("00:00", 15.0), ("06:30", 20.0), ("22:00", 15.0)))
        # A chosen day is not given an extra point: it gets exactly the points.
        new = set_points(WEEK, ["friday", "saturday"], parse_points([{"time": "06:30", "temperature": 20}]))
        self.assertEqual(new["saturday"], day(("06:30", 20.0)))

    def test_bad_points(self):
        for bad in (None, [], "06:00 20", [{"time": "06:05", "temperature": 20}],
                    [{"time": "24:00", "temperature": 20}], [{"time": "06:00", "temperature": "warm"}], ["x"]):
            with self.assertRaises(PeriodError, msg=repr(bad)):
                parse_points(bad)


class HeatMinutesTest(unittest.TestCase):
    def test_day_and_night(self):
        # 06:30-22:00 at 20°, else 15°: 15.5 hours a day above the lowest.
        self.assertEqual(heat_minutes(WEEK), 7 * 930)

    def test_flat_schedule(self):
        self.assertEqual(heat_minutes({d: day(("00:00", 15.0)) for d in DAYS}), 0)

    def test_over_midnight(self):
        # Monday 22:00 at 20° runs on into Tuesday until 02:00.
        week = {d: [] for d in DAYS}
        week["monday"] = day(("22:00", 20.0))
        week["tuesday"] = day(("02:00", 15.0))
        self.assertEqual(heat_minutes(week), 240)

    def test_unknown(self):
        self.assertIsNone(heat_minutes(None))
        self.assertIsNone(heat_minutes({d: [] for d in DAYS}))
        hot_water = {d: [{"time": "06:00", "state": "on"}] for d in DAYS}
        self.assertIsNone(heat_minutes(hot_water))


if __name__ == "__main__":
    unittest.main()
