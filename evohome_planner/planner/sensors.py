"""Sensors in Home Assistant for dashboards: one per evohome zone.

``sensor.evohome_planner_<object id of the climate entity>``, for example
``sensor.evohome_planner_kitchen`` for ``climate.kitchen``.

- state: ``on`` when the guard watches the zone, ``off`` when it does not.
- attributes:
  - ``guard_minutes``: duration of a manual temperature (None when off);
  - ``reverting``: a manual temperature runs and the guard ends it
    (False in trial mode);
  - ``own_until``: when that manual temperature ends (local time, ISO);
  - ``today``: today's schedule as ``[["00:00", 15.0], ["06:30", 20.0], ...]``,
    starting with the value carried over from yesterday (None without schedules);
  - ``dry_run``, ``zone_id``, ``climate_entity``.

Home Assistant does not keep states set by an app after a restart; they are
set again after every reconnect. When the app stops they become
``unavailable``. Cards must work without these sensors.

``build`` and ``today_points`` have no side effects, so they can be tested.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import date, datetime, timedelta, timezone
import json
import logging
from typing import Any

import aiohttp

from .guard import PERMANENT, TEMPORARY, Action, Decision, Guard, ZoneState
from .ha import HaError, HomeAssistant
from .schedule import DAYS, Schedule
from .store import Store

_LOGGER = logging.getLogger(__name__)

PREFIX = "sensor.evohome_planner_"
REFRESH_SECONDS = 900  # safety net; changes are sent at once
BUNDLE_SECONDS = 1.0
REVERTING = (Action.OWN, Action.ADOPT, Action.WAIT, Action.SET, Action.RESET, Action.EXPIRED)


def sensor_id(climate_entity: str) -> str:
    return PREFIX + climate_entity.split(".", 1)[1]


def today_points(schedule: Schedule | None, day: date) -> list[list[Any]] | None:
    """Today's switchpoints, with yesterday's last value from 00:00."""
    if not schedule:
        return None
    index = day.weekday()
    points = schedule.get(DAYS[index]) or []
    before = schedule.get(DAYS[(index + 6) % 7]) or []
    carry = (before or points or [None])[-1]
    result = [[p["time"], float(p["temperature"])] for p in points]
    if carry is not None and not (result and result[0][0] == "00:00"):
        result.insert(0, ["00:00", float(carry["temperature"])])
    return result


def build(
    zone: ZoneState,
    *,
    decision: Decision | None,
    minutes: int | None,
    own_until: datetime | None,
    dry_run: bool,
    schedule: Schedule | None,
    day: date,
    local: Callable[[datetime], datetime],
) -> tuple[str, dict[str, Any]]:
    """State and attributes of the sensor for one zone."""
    reverting = (
        not dry_run
        and minutes is not None
        and zone.mode in (TEMPORARY, PERMANENT)
        and decision is not None
        and decision.action in REVERTING
    )
    attributes = {
        "friendly_name": f"Evohome Planner {zone.name}",
        "icon": "mdi:shield-home" if minutes is not None else "mdi:shield-off-outline",
        "guard_minutes": minutes,
        "reverting": reverting,
        "own_until": local(own_until).isoformat() if reverting and own_until else None,
        "today": today_points(schedule, day),
        "dry_run": dry_run,
        "zone_id": zone.zone_id,
        "climate_entity": zone.entity_id,
    }
    return ("on" if minutes is not None else "off"), attributes


class Sensors:
    """Keeps the sensors in Home Assistant up to date."""

    def __init__(self, ha: HomeAssistant, store: Store, guard: Guard, evohome: Any) -> None:
        self.ha = ha
        self.store = store
        self.guard = guard
        self.evohome = evohome
        self._wake = asyncio.Event()
        self._sent: dict[str, tuple[str, str]] = {}

    @staticmethod
    def now() -> datetime:
        return datetime.now(timezone.utc)

    def request(self) -> None:
        """Something changed: send the sensors soon."""
        self._wake.set()

    async def reconnected(self) -> None:
        """Home Assistant (re)started: it forgot our states, so send all."""
        self._sent.clear()
        self.request()

    def _seconds_to_wait(self) -> float:
        local = self.ha.local(self.now())
        midnight = (local + timedelta(days=1)).replace(hour=0, minute=0, second=5, microsecond=0)
        return max(1.0, min(REFRESH_SECONDS, (midnight - local).total_seconds()))

    async def run(self) -> None:
        while True:
            try:
                await asyncio.wait_for(self._wake.wait(), timeout=self._seconds_to_wait())
            except TimeoutError:
                pass
            await asyncio.sleep(BUNDLE_SECONDS)  # bundle changes that come together
            self._wake.clear()
            if not self.ha.connected.is_set():
                continue
            try:
                await self.publish()
            except (aiohttp.ClientError, HaError, TimeoutError) as err:
                _LOGGER.warning("Sensoren bijwerken mislukt: %s", err)
                asyncio.get_running_loop().call_later(30, self.request)  # try again soon

    async def publish(self) -> int:
        """Send the sensors that changed; returns how many were sent."""
        now = self.now()
        day = self.ha.local(now).date()
        children = getattr(self.evohome, "children", {}) or {}
        sent = 0
        for zone in list(self.guard.zones.values()):
            child = children.get(zone.zone_id)
            state, attributes = build(
                zone,
                decision=self.guard.decisions.get(zone.zone_id),
                minutes=self.store.zone_minutes(zone.zone_id),
                own_until=self.store.own_until(zone.zone_id),
                dry_run=self.store.dry_run,
                schedule=child.schedule if child is not None else None,
                day=day,
                local=self.ha.local,
            )
            entity_id = sensor_id(zone.entity_id)
            payload = (state, json.dumps(attributes, sort_keys=True))
            if self._sent.get(entity_id) == payload:
                continue
            await self.ha.set_state(entity_id, state, attributes)
            self._sent[entity_id] = payload
            sent += 1
        return sent

    async def mark_unavailable(self) -> None:
        """The app stops: cards should not show old information."""
        for entity_id, (_, attributes) in list(self._sent.items()):
            keep = {k: v for k, v in json.loads(attributes).items() if k in ("friendly_name", "icon")}
            try:
                await self.ha.set_state(entity_id, "unavailable", keep)
            except (aiohttp.ClientError, HaError, TimeoutError):
                return
