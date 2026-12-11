"""Override guard: manual changes fall back to the schedule after a set time.

Home Assistant tells us the state of every zone (no polling at Honeywell).
For each zone:

- FollowSchedule: nothing to do; forget our own override.
- A temporary override whose ``until`` passed more than 10 minutes ago:
  Honeywell sometimes keeps reporting it although the controller follows the
  schedule again. Set the zone back to the schedule (preset ``none``).
- An override whose ``until`` matches the one we set (±2 min) and whose
  temperature is the one we set: ours, leave it.
- Any other override (other or no ``until``, or another temperature during
  our override): a person changed it.
  - Is the new temperature the one the schedule wants now: set the zone back
    to the schedule.
  - Otherwise: set an override with the same target temperature that ends
    after the zone's duration, and remember its end and temperature.

Loop protection: right after our own call, wait up to 2 minutes for Home
Assistant to show it, and accept an ``until`` within ±10 minutes of the
expected end as ours (in case the cloud rounds). A fuse against a fight with
something else that keeps setting a temperature: corrections of a zone that
follow each other within 15 minutes form a run; after 4 in a run the guard
leaves the zone alone for an hour. A person who turns the knob now and then
never reaches it: after 15 quiet minutes a new run starts.

``decide`` holds the rules and has no side effects, so it can be tested.
"""

from __future__ import annotations

import asyncio
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum
import json
import logging
import os
from pathlib import Path
from typing import Any

from .ha import HaError, HomeAssistant, evohome_zone
from .messages import Msg, msg, msg_from_json, msg_to_json
from .store import Store

_LOGGER = logging.getLogger(__name__)

FOLLOW = "FollowSchedule"
TEMPORARY = "TemporaryOverride"
PERMANENT = "PermanentOverride"

OWN_TOLERANCE = timedelta(minutes=2)
PENDING_WINDOW = timedelta(minutes=2)
ADOPT_TOLERANCE = timedelta(minutes=10)
EXPIRED_GRACE = timedelta(minutes=10)
TEMP_TOLERANCE = 0.05
MAX_CORRECTIONS = 4  # corrections in a run before the fuse blows
QUICK_GAP = timedelta(minutes=15)  # a correction within this of the previous one continues the run
LIMIT_WAIT = timedelta(hours=1)  # how long the guard waits once the fuse has blown
CHECK_INTERVAL = 300  # seconds; re-check all zones in case an event was missed


class Action(Enum):
    NONE = "none"  # unknown state; do nothing
    FOLLOWS = "follows"  # follows the schedule
    OWN = "own"  # our own override
    ADOPT = "adopt"  # first sight of our own call: remember its until
    WAIT = "wait"  # our call is on its way
    OFF = "off"  # zone is not guarded
    LIMIT = "limit"  # too many corrections
    SET = "set"  # set an override for `minutes`
    RESET = "reset"  # a person chose the schedule's temperature: back to the schedule
    EXPIRED = "expired"  # the end time passed but the override is still reported


@dataclass(frozen=True)
class ZoneState:
    zone_id: str
    name: str
    entity_id: str
    mode: str | None
    until: datetime | None
    target: float | None
    available: bool = True
    current: float | None = None  # measured temperature (display only)
    schedule_target: float | None = None  # what the schedule wants now (per Home Assistant)
    schedule_next: datetime | None = None  # until when schedule_target applies


@dataclass(frozen=True)
class Pending:
    called_at: datetime
    expected_until: datetime | None  # None: we asked for the schedule


@dataclass(frozen=True)
class Decision:
    action: Action
    minutes: int | None = None


def _parse_time(value: Any) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _float(value: Any) -> float | None:
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def zone_state(state: dict[str, Any]) -> ZoneState | None:
    """Read what the guard needs from a Home Assistant state (see DOCS.md)."""
    zone = evohome_zone(state)
    if zone is None:
        return None
    attributes = zone.attributes
    status = attributes.get("status") if isinstance(attributes.get("status"), dict) else attributes
    setpoint = status.get("setpoint_status") or {}
    setpoints = status.get("setpoints") if isinstance(status.get("setpoints"), dict) else {}
    target = attributes.get("temperature", setpoint.get("target_heat_temperature"))
    target = _float(target)
    return ZoneState(
        zone_id=zone.zone_id,
        name=zone.name,
        entity_id=zone.entity_id,
        mode=setpoint.get("setpoint_mode"),
        until=_parse_time(setpoint.get("until")),
        target=target,
        available=state.get("state") not in ("unavailable", "unknown", None),
        current=_float(attributes.get("current_temperature")),
        schedule_target=_float(setpoints.get("this_sp_temp")),
        schedule_next=_parse_time(setpoints.get("next_sp_from")),
    )


def _close(a: datetime | None, b: datetime | None, tolerance: timedelta) -> bool:
    return a is not None and b is not None and abs(a - b) <= tolerance


def _same_temp(a: float | None, b: float | None) -> bool:
    return a is not None and b is not None and abs(a - b) <= TEMP_TOLERANCE


def schedule_wants(zone: ZoneState, now: datetime) -> float | None:
    """The schedule's temperature now, if Home Assistant's value is still current."""
    if zone.schedule_next is not None and now >= zone.schedule_next:
        return None
    return zone.schedule_target


def decide(
    zone: ZoneState,
    *,
    own_until: datetime | None,
    pending: Pending | None,
    minutes: int | None,
    recent_corrections: int,
    now: datetime,
    own_target: float | None = None,
) -> Decision:
    """What to do with one zone. No side effects."""
    if not zone.available or zone.mode not in (FOLLOW, TEMPORARY, PERMANENT):
        return Decision(Action.NONE)
    if zone.mode == FOLLOW:
        return Decision(Action.FOLLOWS)
    expired = zone.mode == TEMPORARY and zone.until is not None and now - zone.until > EXPIRED_GRACE
    # own_target None: an override set before the guard kept the temperature.
    if (not expired and _close(zone.until, own_until, OWN_TOLERANCE)
            and (own_target is None or _same_temp(zone.target, own_target))):
        return Decision(Action.OWN)
    if pending is not None and now - pending.called_at <= PENDING_WINDOW:
        if _close(zone.until, pending.expected_until, ADOPT_TOLERANCE):
            return Decision(Action.ADOPT)
        return Decision(Action.WAIT)
    if minutes is None:
        return Decision(Action.OFF)
    if zone.target is None:
        return Decision(Action.NONE)
    if recent_corrections >= MAX_CORRECTIONS:
        return Decision(Action.LIMIT)
    if expired:
        return Decision(Action.EXPIRED)
    if _same_temp(zone.target, schedule_wants(zone, now)):
        return Decision(Action.RESET)
    return Decision(Action.SET, minutes)


@dataclass
class Activity:
    time: datetime
    zone: str
    text: Msg
    level: str = "info"


@dataclass
class Guard:
    """Applies ``decide`` to the zones Home Assistant reports."""

    ha: HomeAssistant
    store: Store
    zones: dict[str, ZoneState] = field(default_factory=dict)
    decisions: dict[str, Decision] = field(default_factory=dict)
    activity: deque[Activity] = field(default_factory=lambda: deque(maxlen=100))
    _pending: dict[str, Pending] = field(default_factory=dict)
    _corrections: dict[str, deque[datetime]] = field(default_factory=dict)
    _last_key: dict[str, tuple] = field(default_factory=dict)
    _lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    on_change: Callable[[], None] | None = None  # e.g. push to open pages
    activity_path: Path | None = None  # e.g. /data/activity.json; None: memory only

    def __post_init__(self) -> None:
        self._load_activity()

    @staticmethod
    def now() -> datetime:
        return datetime.now(timezone.utc)

    def _log(self, zone: ZoneState, text: Msg, level: str = "info") -> None:
        self._add(zone.name, text, level)

    def note(self, zone: str, text: Msg, level: str = "info") -> None:
        """Add a line from outside the guard (e.g. a schedule change)."""
        self._add(zone, text, level)
        self.changed()

    def _add(self, zone: str, text: Msg, level: str) -> None:
        self.activity.appendleft(Activity(self.now(), zone, text, level))
        getattr(_LOGGER, "warning" if level == "warning" else "info")("%s: %s", zone, text)
        self._save_activity()

    # --- activity file: the log survives a restart of the app ---------

    def _load_activity(self) -> None:
        if self.activity_path is None:
            return
        try:
            items = json.loads(self.activity_path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return
        except (OSError, ValueError) as err:
            _LOGGER.warning("activity.json onleesbaar, begin opnieuw: %s", err)
            return
        for item in reversed(items if isinstance(items, list) else []):
            try:
                self.activity.appendleft(Activity(
                    datetime.fromisoformat(item["time"]), str(item["zone"]),
                    msg_from_json(item), str(item.get("level", "info"))))
            except (KeyError, TypeError, ValueError):
                continue

    def _save_activity(self) -> None:
        if self.activity_path is None:
            return
        items = [{"time": a.time.isoformat(timespec="seconds"), "zone": a.zone, "level": a.level,
                  **msg_to_json(a.text)} for a in self.activity]
        try:
            self.activity_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.activity_path.with_suffix(".tmp")
            tmp.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
            os.replace(tmp, self.activity_path)
        except OSError as err:
            _LOGGER.warning("activity.json niet bewaard: %s", err)

    def _recent(self, zone_id: str, now: datetime) -> int:
        """Corrections in the zone's current run (see the fuse above)."""
        times = self._corrections.setdefault(zone_id, deque())
        if times:
            quiet = now - times[-1]
            if quiet > (LIMIT_WAIT if len(times) >= MAX_CORRECTIONS else QUICK_GAP):
                times.clear()
        return len(times)

    async def handle_state_changed(self, data: dict[str, Any]) -> None:
        state = data.get("new_state")
        if isinstance(state, dict) and state.get("entity_id", "").startswith("climate."):
            zone = zone_state(state)
            if zone is not None:
                await self.evaluate(zone)

    async def check_all(self) -> None:
        for state in await self.ha.get_states():
            zone = zone_state(state)
            if zone is not None:
                await self.evaluate(zone)

    async def run_periodic(self) -> None:
        while True:
            await asyncio.sleep(CHECK_INTERVAL)
            if self.ha.connected.is_set():
                try:
                    await self.check_all()
                except (HaError, TimeoutError) as err:
                    _LOGGER.warning("Controle van alle zones mislukt: %s", err)

    async def evaluate(self, zone: ZoneState) -> None:
        async with self._lock:
            before = (self.zones.get(zone.zone_id), self.decisions.get(zone.zone_id), len(self.activity),
                      self.activity[0] if self.activity else None)
            await self._evaluate(zone)
            after = (self.zones.get(zone.zone_id), self.decisions.get(zone.zone_id), len(self.activity),
                     self.activity[0] if self.activity else None)
        if before != after:
            self.changed()

    def changed(self) -> None:
        if self.on_change:
            self.on_change()

    async def _evaluate(self, zone: ZoneState) -> None:
        now = self.now()
        self.zones[zone.zone_id] = zone
        pending = self._pending.get(zone.zone_id)
        if pending and now - pending.called_at > PENDING_WINDOW:
            self._pending.pop(zone.zone_id, None)
            pending = None

        decision = decide(
            zone,
            own_until=self.store.own_until(zone.zone_id),
            own_target=self.store.own_target(zone.zone_id),
            pending=pending,
            minutes=self.store.zone_minutes(zone.zone_id),
            recent_corrections=self._recent(zone.zone_id, now),
            now=now,
        )
        self.decisions[zone.zone_id] = decision
        # Log a situation once, not on every re-check.
        key = (decision.action, zone.mode, zone.until, zone.target, self.store.dry_run)
        first_time = self._last_key.get(zone.zone_id) != key
        self._last_key[zone.zone_id] = key

        if decision.action is Action.FOLLOWS:
            if self.store.own_override(zone.zone_id):
                self.store.clear_own_override(zone.zone_id)
                self._log(zone, msg("act_follows_again"))
            self._pending.pop(zone.zone_id, None)
        elif decision.action is Action.ADOPT:
            self._pending.pop(zone.zone_id, None)
            item = self.store.own_override(zone.zone_id) or {}
            self.store.set_own_override(
                zone.zone_id, zone.until, item.get("minutes", 0), pending.called_at, item.get("target")
            )
            _LOGGER.debug("%s: eigen override bevestigd tot %s", zone.name, zone.until)
        elif decision.action is Action.LIMIT and first_time:
            self._log(zone, msg("act_limit", max=MAX_CORRECTIONS), "warning")
        elif decision.action is Action.SET:
            await self._set(zone, decision.minutes, now, first_time)
        elif decision.action in (Action.RESET, Action.EXPIRED):
            await self._reset(zone, decision.action, now, first_time)

    def _reset_text(self, zone: ZoneState, action: Action, dry: bool) -> Msg:
        prefix = "act_dry_" if dry else "act_"
        if action is Action.EXPIRED:
            until = f"{self.ha.local(zone.until):%H:%M}" if zone.until else "?"
            return msg(prefix + "expired", time=until)
        return msg(prefix + "reset_schedule", temp=zone.target)

    async def _reset(self, zone: ZoneState, action: Action, now: datetime, first_time: bool) -> None:
        """Back to the schedule: preset "none" is FollowSchedule for an evohome zone."""
        if self.store.dry_run:
            if first_time:
                self._log(zone, self._reset_text(zone, action, dry=True))
            return
        try:
            await self.ha.command(
                {
                    "type": "call_service",
                    "domain": "climate",
                    "service": "set_preset_mode",
                    "service_data": {"preset_mode": "none"},
                    "target": {"entity_id": zone.entity_id},
                }
            )
        except (HaError, TimeoutError) as err:
            self._log(zone, msg("act_reset_failed", error=str(err)), "warning")
            return
        self._corrections.setdefault(zone.zone_id, deque()).append(now)
        self._pending[zone.zone_id] = Pending(now, None)  # wait for FollowSchedule
        self.store.clear_own_override(zone.zone_id)
        self._log(zone, self._reset_text(zone, action, dry=False))

    async def _set(self, zone: ZoneState, minutes: int, now: datetime, first_time: bool) -> None:
        until = now + timedelta(minutes=minutes)
        kind = "permanent" if zone.mode == PERMANENT else "manual"
        if self.store.dry_run:
            if first_time:
                self._log(zone, msg(f"act_dry_{kind}", temp=zone.target, minutes=minutes,
                                    time=f"{self.ha.local(until):%H:%M}"))
            return
        try:
            await self.ha.command(
                {
                    "type": "call_service",
                    "domain": "evohome",
                    "service": "set_zone_override",
                    "service_data": {
                        "setpoint": zone.target,
                        "duration": f"{minutes // 60:02d}:{minutes % 60:02d}:00",
                    },
                    "target": {"entity_id": zone.entity_id},
                }
            )
        except (HaError, TimeoutError) as err:
            self._log(zone, msg("act_set_failed", error=str(err)), "warning")
            return
        self._corrections.setdefault(zone.zone_id, deque()).append(now)
        self._pending[zone.zone_id] = Pending(now, until)
        self.store.set_own_override(zone.zone_id, until, minutes, now, zone.target)
        self._log(zone, msg(f"act_set_{kind}", temp=zone.target, minutes=minutes))
