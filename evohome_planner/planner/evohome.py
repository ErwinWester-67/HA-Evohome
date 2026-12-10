"""Schedules from the Honeywell / Resideo TCC cloud, via evohome-async.

Rules from the spec (Honeywell limits requests):
- One client and session; the token is kept in /data/token.json, so a restart
  does not need a new login.
- Schedules are read at start, after our own write, and at most once an hour
  to check; otherwise the cache is used. Zone states come from Home Assistant.
- On HTTP 429 (or a login limit): wait with exponential backoff and log it.

Response bodies and credentials are never logged.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import json
import logging
import os
from pathlib import Path
from typing import Any

import aiohttp
import evohomeasync2 as evo
from evohomeasync2.auth import AbstractTokenManager

from . import backups
from .messages import Msg, msg
from .schedule import DEFAULT_MAX_TEMP, DEFAULT_MIN_TEMP, Schedule, from_api, to_api

_LOGGER = logging.getLogger(__name__)

REFRESH_INTERVAL = timedelta(hours=1)
WRITE_TIMEOUT = 60
BACKOFF_START = 60  # seconds
BACKOFF_MAX = 30 * 60


class EvohomeUnavailable(Exception):
    """No account, wrong password, or waiting after a rate limit."""

    def __init__(self, message: Msg) -> None:
        super().__init__(str(message))
        self.msg = message


class WriteError(Exception):
    """The schedule was not written, or reads back differently."""


class FileTokens(AbstractTokenManager):
    """Keep the token in a private file in /data."""

    def __init__(self, username: str, password: str, session: aiohttp.ClientSession, path: Path) -> None:
        super().__init__(username, password, session)
        self._path = path
        self._loaded = False

    async def get_access_token(self) -> str:
        if not self._loaded:
            self._loaded = True
            try:
                cache = json.loads(self._path.read_text(encoding="utf-8"))
                if cache.get("username") == self._client_id:
                    self._import_access_token(cache)
            except FileNotFoundError:
                pass
            except (OSError, ValueError, KeyError, TypeError):
                self.clear_access_token()
        return await super().get_access_token()

    def forget(self) -> None:
        """Drop both tokens (also the file): the next login uses the password.

        The library only falls back to the password when Honeywell rejects
        the refresh token with HTTP 400; on another status it would keep
        trying the same refresh token, also after a restart."""
        self.clear_access_token()
        self._refresh_token = ""
        try:
            self._path.unlink(missing_ok=True)
        except OSError as err:
            _LOGGER.warning("token.json niet verwijderd: %s", err)

    async def save_access_token(self) -> None:
        data = {"username": self._client_id, **self._export_access_token()}
        tmp = self._path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data), encoding="utf-8")
        os.chmod(tmp, 0o600)
        os.replace(tmp, self._path)


@dataclass
class Child:
    """A zone (or hot water) with its cached schedule."""

    id: str
    name: str
    dhw: bool
    min_temp: float = DEFAULT_MIN_TEMP
    max_temp: float = DEFAULT_MAX_TEMP
    device: Any = field(default=None, repr=False)
    schedule: Schedule | None = None
    fetched_at: datetime | None = None


class Evohome:
    """Account, zones and schedule cache."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        username: str,
        password: str,
        data_dir: Path,
        on_change: Callable[[], Awaitable[None]] | None = None,
    ) -> None:
        self.configured = bool(username and password)
        self._tokens = FileTokens(username, password, session, data_dir / "token.json") if self.configured else None
        self._client = evo.EvohomeClient(self._tokens) if self._tokens else None
        self.backup_dir = data_dir / "backups"
        self.children: dict[str, Child] = {}
        self.location: dict[str, str] = {}
        self.error: Msg | None = None if self.configured else msg("no_account")
        self.blocked_until: datetime | None = None
        self._backoff = BACKOFF_START
        self._lock = asyncio.Lock()  # one request sequence at a time
        self._on_change = on_change
        self._set_up = False

    # --- helpers ------------------------------------------------------

    @staticmethod
    def now() -> datetime:
        return datetime.now(timezone.utc)

    async def _changed(self) -> None:
        if self._on_change:
            await self._on_change()

    async def _call(self, request: Awaitable[Any]) -> Any:
        """Run one request; map errors and handle the rate limit."""
        if self.blocked_until and self.now() < self.blocked_until:
            raise EvohomeUnavailable(self.error or msg("please_wait"))
        try:
            result = await request
        except evo.ApiRateLimitExceededError as err:
            self.blocked_until = self.now() + timedelta(seconds=self._backoff)
            self.error = msg("rate_limited", time=f"{self.blocked_until.astimezone():%H:%M}")
            _LOGGER.warning("Rate limit (%s); wacht %s s", type(err).__name__, self._backoff)
            self._backoff = min(self._backoff * 2, BACKOFF_MAX)
            raise EvohomeUnavailable(self.error) from err
        except evo.BadUserCredentialsError as err:
            self.error = msg("bad_credentials")
            # Do not try again soon: Honeywell may lock the account.
            self.blocked_until = self.now() + timedelta(seconds=BACKOFF_MAX)
            _LOGGER.error("%s", self.error)
            raise EvohomeUnavailable(self.error) from err
        except evo.AuthenticationFailedError as err:
            # Another login error (e.g. the stored refresh token is refused with
            # 401/403): forget the tokens, so the next try logs in with the
            # password; wait longer each time, so a Honeywell outage does not
            # lead to many logins.
            if self._tokens:
                self._tokens.forget()
            status = getattr(err, "status", None)
            self.error = msg("unreachable", error=f"{type(err).__name__}, HTTP {status}" if status else type(err).__name__)
            self.blocked_until = self.now() + timedelta(seconds=self._backoff)
            _LOGGER.warning("%s Tokens vergeten, opnieuw over %s s.", self.error, self._backoff)
            self._backoff = min(self._backoff * 2, BACKOFF_MAX)
            raise EvohomeUnavailable(self.error) from err
        except (evo.EvohomeError, aiohttp.ClientError, TimeoutError) as err:
            self.error = msg("unreachable", error=type(err).__name__)
            _LOGGER.warning("%s", self.error)
            raise EvohomeUnavailable(self.error) from err
        self._backoff = BACKOFF_START
        self.blocked_until = None
        self.error = None
        return result

    async def _setup(self) -> None:
        if self._client is None:
            raise EvohomeUnavailable(self.error or msg("no_account"))
        if self._set_up:
            return
        await self._call(self._client.setup())
        location = self._client.locations[0]
        self.location = {"id": str(location.id), "name": location.name}
        children: dict[str, Child] = {}
        for gateway in location.gateways:
            for system in gateway.systems:
                for zone in system.zones:
                    children[str(zone.id)] = Child(
                        str(zone.id), zone.name, False,
                        float(zone.min_heat_setpoint), float(zone.max_heat_setpoint), zone,
                    )
                if system.hotwater is not None:
                    hw = system.hotwater
                    children[str(hw.id)] = Child(str(hw.id), "Warm water", True, device=hw)
        self.children = children
        self._set_up = True
        _LOGGER.info("Evohome: %s zones gevonden", len(children))

    async def _read(self, child: Child) -> Schedule:
        days = await self._call(child.device.get_schedule())
        child.schedule = from_api(days or [], dhw=child.dhw)
        child.fetched_at = self.now()
        return child.schedule

    # --- public -------------------------------------------------------

    async def refresh(self, *, force: bool = False) -> None:
        """Read the schedules that are missing or older than an hour."""
        async with self._lock:
            await self._setup()
            for child in self.children.values():
                if force or child.fetched_at is None or self.now() - child.fetched_at > REFRESH_INTERVAL:
                    await self._read(child)
        await self._changed()

    async def run(self) -> None:
        """Read at start, then check every hour."""
        if not self.configured:
            return
        while True:
            try:
                await self.refresh()
            except EvohomeUnavailable:
                await self._changed()
            wait = REFRESH_INTERVAL.total_seconds()
            if self.blocked_until:
                wait = max(30, (self.blocked_until - self.now()).total_seconds() + 1)
            elif self.error:
                wait = 300
            await asyncio.sleep(wait)

    def child(self, zone_id: str) -> Child:
        child = self.children.get(zone_id)
        if child is None:
            raise KeyError(zone_id)
        return child

    async def backup_all(self) -> Path:
        """Read all schedules fresh and save a backup (newest 50 are kept)."""
        await self._setup()
        zones = []
        for child in self.children.values():
            schedule = await self._read(child)
            zones.append({"id": child.id, "name": child.name, "dhw": child.dhw, "schedule": schedule})
        backup = backups.make(self.location, zones, datetime.now().astimezone())
        return await asyncio.to_thread(backups.save, self.backup_dir, backup)

    async def write(
        self, changes: list[tuple[str, Schedule, Schedule]]
    ) -> tuple[Path, list[Msg]]:
        """Write schedules: (zone id, expected current, new).

        First a fresh backup of all zones; a zone whose schedule changed in the
        meantime is not written. Returns the backup and a list of problems.
        """
        problems: list[Msg] = []
        async with self._lock:
            path = await self.backup_all()  # also refreshes the cache
            for zone_id, before, after in changes:
                child = self.child(zone_id)
                if child.schedule != before:
                    problems.append(msg("changed_meanwhile", zone=child.name))
                    continue
                try:
                    task = await self._call(child.device.set_schedule(to_api(after, dhw=child.dhw)))
                    if hasattr(task, "wait"):
                        async with asyncio.timeout(WRITE_TIMEOUT):
                            await self._call(task.wait())
                    stored = await self._read(child)
                except EvohomeUnavailable as err:
                    problems.append(msg("write_failed", zone=child.name, error=err.msg))
                    continue
                except TimeoutError:
                    problems.append(msg("write_failed", zone=child.name, error=msg("timeout")))
                    continue
                if stored != after:
                    problems.append(msg("readback_differs", zone=child.name))
                else:
                    _LOGGER.info("Schema van %s geschreven", child.name)
        await self._changed()
        return path, problems
