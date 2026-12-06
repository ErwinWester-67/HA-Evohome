"""Convert and check evohome schedules.

This module has no Home Assistant or evohome-async imports, so it can be tested
on its own.

Readable format (used by the actions and the backup files)::

    {
        "monday": [{"time": "06:30", "temperature": 20.0}, ...],
        ...
        "sunday": [...],
    }

For hot water, each switchpoint has ``"state": "on"`` or ``"off"`` instead of
``"temperature"``.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

DAYS = (
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
)
MAX_SWITCHPOINTS = 6
STEP_MINUTES = 10
TEMPERATURE_STEP = 0.5
DEFAULT_MIN_TEMP = 5.0
DEFAULT_MAX_TEMP = 35.0

_TIME = re.compile(r"^(\d{1,2}):(\d{2})(?::00)?$")

Schedule = dict[str, list[dict[str, Any]]]


class ScheduleError(ValueError):
    """The schedule is not valid.

    ``key`` is a translation key, ``placeholders`` fill in the message.
    """

    def __init__(self, key: str, **placeholders: Any) -> None:
        self.key = key
        self.placeholders = {name: str(value) for name, value in placeholders.items()}
        details = ", ".join(f"{k}={v}" for k, v in self.placeholders.items())
        super().__init__(f"{key} ({details})" if details else key)


def _get(item: Mapping[str, Any], snake: str, camel: str) -> Any:
    """Read a key in either snake_case or camelCase."""
    return item[snake] if snake in item else item.get(camel)


def from_api(days: list[Mapping[str, Any]], *, dhw: bool) -> Schedule:
    """Convert the schedule from evohome-async to the readable format.

    Day names and hot water states may arrive as enums or strings, in any case.
    """
    result: Schedule = {day: [] for day in DAYS}
    for day in days:
        name = str(_get(day, "day_of_week", "dayOfWeek")).strip().lower()
        if name not in result:
            continue
        points: list[dict[str, Any]] = []
        for point in day.get("switchpoints") or []:
            time = str(_get(point, "time_of_day", "timeOfDay"))[:5]
            if dhw:
                state = str(_get(point, "dhw_state", "dhwState")).strip().lower()
                points.append({"time": time, "state": state})
            else:
                temp = float(_get(point, "heat_setpoint", "heatSetpoint"))
                points.append({"time": time, "temperature": temp})
        result[name] = sorted(points, key=lambda p: p["time"])
    return result


def to_api(schedule: Schedule, *, dhw: bool) -> list[dict[str, Any]]:
    """Convert a checked schedule to the format evohome-async sends.

    Keys are snake_case; evohome-async converts them to camelCase. Values are
    in the vendor's format ("Monday", "06:30:00", "On").
    """
    days = []
    for day in DAYS:
        points = []
        for point in schedule[day]:
            item: dict[str, Any] = {"time_of_day": f"{point['time']}:00"}
            if dhw:
                item["dhw_state"] = point["state"].capitalize()
            else:
                item["heat_setpoint"] = float(point["temperature"])
            points.append(item)
        days.append({"day_of_week": day.capitalize(), "switchpoints": points})
    return days


def _check_time(value: Any, day: str) -> str:
    match = _TIME.match(str(value).strip()) if isinstance(value, str) else None
    if match is None:
        raise ScheduleError("invalid_time", day=day, time=value)
    hours, minutes = int(match.group(1)), int(match.group(2))
    if hours > 23 or minutes > 59 or minutes % STEP_MINUTES:
        raise ScheduleError("invalid_time", day=day, time=value)
    return f"{hours:02d}:{minutes:02d}"


def _check_temperature(
    value: Any, day: str, time: str, min_temp: float, max_temp: float
) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise ScheduleError(
            "invalid_temperature", day=day, time=time, min=min_temp, max=max_temp
        )
    try:
        temp = float(value)
    except ValueError as err:
        raise ScheduleError(
            "invalid_temperature", day=day, time=time, min=min_temp, max=max_temp
        ) from err
    steps = temp / TEMPERATURE_STEP
    if not min_temp <= temp <= max_temp or abs(steps - round(steps)) > 1e-9:
        raise ScheduleError(
            "invalid_temperature", day=day, time=time, min=min_temp, max=max_temp
        )
    return round(steps) * TEMPERATURE_STEP


def _check_state(value: Any, day: str, time: str) -> str:
    # In YAML, an unquoted on/off becomes true/false.
    if isinstance(value, bool):
        return "on" if value else "off"
    state = str(value).strip().lower()
    if state not in ("on", "off"):
        raise ScheduleError("invalid_state", day=day, time=time)
    return state


def validate(
    schedule: Any,
    *,
    dhw: bool,
    min_temp: float = DEFAULT_MIN_TEMP,
    max_temp: float = DEFAULT_MAX_TEMP,
    current: Schedule | None = None,
) -> Schedule:
    """Check a schedule and return it in normalised form.

    Days that are left out are taken from ``current``. Without ``current``,
    all seven days are required.
    """
    if not isinstance(schedule, Mapping) or not schedule:
        raise ScheduleError("not_a_schedule")

    given: dict[str, Any] = {}
    for key, value in schedule.items():
        day = str(key).strip().lower()
        if day not in DAYS:
            raise ScheduleError("unknown_day", day=key)
        given[day] = value

    result: Schedule = {}
    for day in DAYS:
        if day not in given:
            if current is None or day not in current:
                raise ScheduleError("missing_day", day=day)
            result[day] = [dict(point) for point in current[day]]
            continue

        points = given[day]
        if not isinstance(points, list) or not points:
            raise ScheduleError("no_switchpoints", day=day)
        if len(points) > MAX_SWITCHPOINTS:
            raise ScheduleError(
                "too_many_switchpoints", day=day, max=MAX_SWITCHPOINTS
            )

        checked: list[dict[str, Any]] = []
        for point in points:
            if not isinstance(point, Mapping) or "time" not in point:
                raise ScheduleError("invalid_switchpoint", day=day)
            time = _check_time(point["time"], day)
            if dhw:
                if "state" not in point:
                    raise ScheduleError("invalid_switchpoint", day=day)
                checked.append(
                    {"time": time, "state": _check_state(point["state"], day, time)}
                )
            else:
                if "temperature" not in point:
                    raise ScheduleError("invalid_switchpoint", day=day)
                temp = _check_temperature(
                    point["temperature"], day, time, min_temp, max_temp
                )
                checked.append({"time": time, "temperature": temp})

        times = [point["time"] for point in checked]
        if times != sorted(set(times)):
            raise ScheduleError("times_not_ascending", day=day)
        result[day] = checked

    return result


DAY_NAMES_NL = {
    "monday": "maandag",
    "tuesday": "dinsdag",
    "wednesday": "woensdag",
    "thursday": "donderdag",
    "friday": "vrijdag",
    "saturday": "zaterdag",
    "sunday": "zondag",
}


def describe_points(points: list[dict[str, Any]]) -> str:
    """Short Dutch text for one day, e.g. "06:00 20,0° · 22:00 15,0°"."""
    if not points:
        return "(geen)"
    parts = []
    for point in points:
        if "temperature" in point:
            value = f"{float(point['temperature']):.1f}°".replace(".", ",")
        else:
            value = str(point.get("state", "?"))
        parts.append(f"{point['time']} {value}")
    return " · ".join(parts)


def diff(before: Schedule, after: Schedule) -> dict[str, tuple[list, list]]:
    """Days that differ: day -> (points before, points after), in week order."""
    return {
        day: (before.get(day, []), after.get(day, []))
        for day in DAYS
        if before.get(day, []) != after.get(day, [])
    }
