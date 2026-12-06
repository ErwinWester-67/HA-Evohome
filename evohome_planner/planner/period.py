"""Put a period ("weekdays 07:00 to 09:00 at 20 °C") into a weekly schedule.

Used by the API for Home Assistant scripts (and later Assist). Standard
library only, no side effects.

Rules:
- Switchpoints inside [from, to) are removed.
- A switchpoint at ``from`` gets the new temperature.
- A switchpoint at ``to`` gets the temperature that applied there before, so
  the rest of the day stays as it was. ``to`` = 24:00 means: until midnight.
- Before the first switchpoint of a day, the last temperature of the previous
  day applies. If the period changes that (a period until 24:00), the next day
  gets a switchpoint at 00:00 with its old temperature.
- No switchpoint is added where the temperature would not change.
- ``to`` must be after ``from`` (no periods over midnight).
The result is checked by schedule.validate (at most 6 switchpoints, steps).
"""

from __future__ import annotations

import re
from typing import Any

from .schedule import DAYS, STEP_MINUTES, Schedule

DAY_WORDS = {
    "monday": ("ma", "maa", "maan", "maandag", "mo", "mon", "monday"),
    "tuesday": ("di", "din", "dins", "dinsdag", "tu", "tue", "tues", "tuesday"),
    "wednesday": ("wo", "woe", "woens", "woensdag", "we", "wed", "wednesday"),
    "thursday": ("do", "don", "dond", "donderdag", "th", "thu", "thur", "thurs", "thursday"),
    "friday": ("vr", "vrij", "vrijdag", "fr", "fri", "friday"),
    "saturday": ("za", "zat", "zaterdag", "sa", "sat", "saturday"),
    "sunday": ("zo", "zon", "zondag", "su", "sun", "sunday"),
}
_DAY_BY_WORD = {word: day for day, words in DAY_WORDS.items() for word in words}
GROUPS = {
    "alle": DAYS, "all": DAYS, "elke dag": DAYS, "iedere dag": DAYS, "every day": DAYS,
    "dagelijks": DAYS, "daily": DAYS, "week": DAYS, "hele week": DAYS, "whole week": DAYS,
    "werkdagen": DAYS[:5], "doordeweeks": DAYS[:5], "weekdays": DAYS[:5], "workdays": DAYS[:5],
    "weekend": DAYS[5:], "weekenddagen": DAYS[5:],
}
_RANGE = re.compile(r"\s*(?:-|–|t/m|tot en met|tm|to|through|until|till)\s*")
_SPLIT = re.compile(r"\s*(?:,|;|/|\ben\b|\band\b|&|\+)\s*")
_TIME = re.compile(r"^(\d{1,2})(?:[:.h](\d{2}))?(?:\s*(?:uur|u|h))?$")


class PeriodError(ValueError):
    """Invalid input. ``key`` and ``params`` make the message (see messages.py)."""

    def __init__(self, key: str, **params: Any) -> None:
        super().__init__(key)
        self.key = key
        self.params = params


def _day(word: str) -> str | None:
    word = word.strip().lower().rstrip(".")
    return _DAY_BY_WORD.get(word)


def parse_days(text: Any) -> list[str]:
    """ "ma-vr", "za,zo", "alle", "weekend", "mon-fri", "maandag t/m vrijdag",
    or a list of those. Returns the days in week order."""
    if isinstance(text, (list, tuple)):
        parts = [str(item) for item in text]
    else:
        parts = [str(text or "")]
    found: set[str] = set()
    for part in parts:
        part = part.strip().lower()
        if part in GROUPS:
            found.update(GROUPS[part])
            continue
        part = re.sub(r"\s*(?:t/m|tot en met)\s*", "-", part)  # before splitting on "/"
        for item in _SPLIT.split(part):
            item = item.strip()
            if not item:
                continue
            if item in GROUPS:
                found.update(GROUPS[item])
                continue
            ends = _RANGE.split(item)
            if len(ends) == 2 and _day(ends[0]) and _day(ends[1]):
                a, b = DAYS.index(_day(ends[0])), DAYS.index(_day(ends[1]))
                if a > b:  # e.g. vr-ma: over the weekend
                    found.update(DAYS[a:] + DAYS[: b + 1])
                else:
                    found.update(DAYS[a : b + 1])
            elif len(ends) == 1 and _day(item):
                found.add(_day(item))
            else:
                raise PeriodError("bad_days", days=text if isinstance(text, str) else ", ".join(parts))
    if not found:
        raise PeriodError("bad_days", days=str(text or ""))
    return [day for day in DAYS if day in found]


def parse_time(text: Any) -> int:
    """ "7", "7:30", "07.30", "7u", "24:00" -> minutes after midnight."""
    match = _TIME.match(str(text if text is not None else "").strip().lower())
    if not match:
        raise PeriodError("bad_time", time=str(text))
    hours, minutes = int(match.group(1)), int(match.group(2) or 0)
    total = hours * 60 + minutes
    if minutes > 59 or total > 24 * 60 or total % STEP_MINUTES:
        raise PeriodError("bad_time", time=str(text))
    return total


def _minutes(time: str) -> int:
    hours, minutes = time.split(":")[:2]
    return int(hours) * 60 + int(minutes)


def _time(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def _carry(schedule: Schedule, day: str) -> float | None:
    """The temperature at 00:00 before the first switchpoint: the previous day's last."""
    previous = schedule[DAYS[(DAYS.index(day) + 6) % 7]]
    if previous:
        return previous[-1]["temperature"]
    own = schedule[day]
    return own[-1]["temperature"] if own else None


def _value_at(points: list[dict], minute: int, carry: float | None) -> float | None:
    value = carry
    for point in points:
        if _minutes(point["time"]) <= minute:
            value = point["temperature"]
    return value


def apply_period(schedule: Schedule, days: list[str], start: int, end: int, temperature: float) -> Schedule:
    """A new schedule with the period set on the given days (heating zones)."""
    if end <= start:
        raise PeriodError("period_order", start=_time(start), end=_time(end % 1440 if end < 1440 else end))
    if start >= 1440:
        raise PeriodError("bad_time", time=_time(start))
    temperature = float(temperature)
    result: Schedule = {day: [dict(p) for p in schedule[day]] for day in DAYS}
    carry_before = {day: _carry(schedule, day) for day in DAYS}

    for day in days:
        points = result[day]
        carry = carry_before[day]
        before_start = _value_at([p for p in points if _minutes(p["time"]) < start], start, carry)
        at_end = _value_at(points, end, carry) if end < 1440 else None
        has_end_point = any(_minutes(p["time"]) == end for p in points)
        kept = [p for p in points if not start <= _minutes(p["time"]) < end]
        if before_start != temperature:
            kept.append({"time": _time(start), "temperature": temperature})
        if end < 1440 and not has_end_point and at_end is not None and at_end != temperature:
            kept.append({"time": _time(end), "temperature": at_end})
        kept.sort(key=lambda p: _minutes(p["time"]))
        result[day] = kept

    # Keep the early morning of every day as it was, if the carry changed.
    for day in DAYS:
        old, new = carry_before[day], _carry(result, day)
        points = result[day]
        if old is not None and new != old and not any(_minutes(p["time"]) == 0 for p in points):
            first = points[0]["temperature"] if points else None
            if first != old or _minutes(points[0]["time"]) > 0:
                points.insert(0, {"time": "00:00", "temperature": old})
    return result
