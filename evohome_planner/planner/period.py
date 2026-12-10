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

``set_points`` instead gives the chosen days exactly the given switchpoints
(the day editor of the dashboard card); other days keep their early morning.
The result is checked by schedule.validate (at most 6 switchpoints, steps).
"""

from __future__ import annotations

import re
from typing import Any

from .schedule import DAYS, STEP_MINUTES, Schedule

# Input is English only, like most APIs (the caller translates, e.g. Assist).
DAY_WORDS = {
    "monday": ("mon", "monday"),
    "tuesday": ("tue", "tues", "tuesday"),
    "wednesday": ("wed", "wednesday"),
    "thursday": ("thu", "thur", "thurs", "thursday"),
    "friday": ("fri", "friday"),
    "saturday": ("sat", "saturday"),
    "sunday": ("sun", "sunday"),
}
_DAY_BY_WORD = {word: day for day, words in DAY_WORDS.items() for word in words}
GROUPS = {"all": DAYS, "weekdays": DAYS[:5], "weekend": DAYS[5:]}
_SPLIT = re.compile(r"\s*,\s*")
_TIME = re.compile(r"^(\d{1,2})(?::(\d{2}))?$")


class PeriodError(ValueError):
    """Invalid input. ``key`` and ``params`` make the message (see messages.py)."""

    def __init__(self, key: str, **params: Any) -> None:
        super().__init__(key)
        self.key = key
        self.params = params


def _day(word: str) -> str | None:
    word = word.strip().lower()
    return _DAY_BY_WORD.get(word)


def parse_days(text: Any) -> list[str]:
    """ "mon-fri", "sat,sun", "weekdays", "weekend", "all", "monday",
    or a list of those (any case). Returns the days in week order."""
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
        for item in _SPLIT.split(part):
            item = item.strip()
            if not item:
                continue
            if item in GROUPS:
                found.update(GROUPS[item])
                continue
            ends = [end.strip() for end in item.split("-")]
            if len(ends) == 2 and _day(ends[0]) and _day(ends[1]):
                a, b = DAYS.index(_day(ends[0])), DAYS.index(_day(ends[1]))
                if a > b:  # e.g. fri-mon: over the weekend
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
    """ "7", "7:30", "07:30", "24:00" -> minutes after midnight."""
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

    _keep_mornings(carry_before, result, ())
    return result


def _keep_mornings(carry_before: dict, result: Schedule, skip) -> None:
    """Keep the early morning of every day (not in ``skip``) as it was, if
    the carry from the previous day changed."""
    for day in DAYS:
        if day in skip:
            continue
        old, new = carry_before[day], _carry(result, day)
        points = result[day]
        if old is not None and new != old and not any(_minutes(p["time"]) == 0 for p in points):
            first = points[0]["temperature"] if points else None
            if first != old or _minutes(points[0]["time"]) > 0:
                points.insert(0, {"time": "00:00", "temperature": old})


def parse_points(items: Any) -> list[dict]:
    """[{"time": "06:30", "temperature": 21}, ...] -> checked, sorted points."""
    if not isinstance(items, list) or not items:
        raise PeriodError("bad_points")
    points = []
    for item in items:
        if not isinstance(item, dict):
            raise PeriodError("bad_points")
        minute = parse_time(item.get("time"))
        if minute >= 24 * 60:
            raise PeriodError("bad_time", time=str(item.get("time")))
        try:
            temperature = float(item.get("temperature"))
        except (TypeError, ValueError):
            raise PeriodError("bad_points") from None
        points.append({"time": _time(minute), "temperature": temperature})
    return sorted(points, key=lambda p: p["time"])


def set_points(schedule: Schedule, days: list[str], points: list[dict]) -> Schedule:
    """A new schedule where the given days have exactly these switchpoints."""
    result: Schedule = {day: [dict(p) for p in schedule[day]] for day in DAYS}
    carry_before = {day: _carry(schedule, day) for day in DAYS}
    for day in days:
        result[day] = [dict(p) for p in points]
    _keep_mornings(carry_before, result, days)
    return result


def heat_minutes(schedule: Any) -> int | None:
    """Minutes per week above the lowest temperature of the schedule: how long
    the zone is heated (used to put the most used rooms first). None when the
    schedule is unknown or has no temperatures (e.g. hot water)."""
    if not isinstance(schedule, dict):
        return None
    try:
        days = [
            sorted((_minutes(p["time"]), float(p["temperature"])) for p in schedule.get(day) or [])
            for day in DAYS
        ]
    except (KeyError, TypeError, ValueError, AttributeError):
        return None
    temps = [temp for points in days for _, temp in points]
    if not temps:
        return None
    low = min(temps)
    total = 0
    for i, points in enumerate(days):
        # Before the first switchpoint: the last temperature of the day(s) before.
        value = next((days[(i - back) % 7][-1][1] for back in range(1, 8) if days[(i - back) % 7]), low)
        start = 0
        for minute, temp in points:
            if value > low:
                total += minute - start
            value, start = temp, minute
        if value > low:
            total += 1440 - start
    return total
