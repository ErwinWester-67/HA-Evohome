"""Connection to the Resideo TCC cloud.

Uses evohome-async, the same library as the built-in evohome integration.
Response bodies and credentials are never logged here.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable
from dataclasses import dataclass, field
from typing import Any

import aiohttp
import evohomeasync2 as evo
from evohomeasync2.auth import AbstractTokenManager

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store

from .const import STORAGE_VERSION, WRITE_TIMEOUT
from .schedule import (
    DEFAULT_MAX_TEMP,
    DEFAULT_MIN_TEMP,
    Schedule,
    from_api,
    to_api,
)


class ApiError(Exception):
    """The cloud is unreachable or gave an unexpected answer."""


class AuthError(ApiError):
    """Email address or password is wrong."""


class RateLimitError(ApiError):
    """Too many requests; Resideo asks to wait."""


class WriteError(ApiError):
    """The schedule was not written, or reads back differently."""


@dataclass
class Child:
    """A zone or the hot water of a location."""

    id: str
    name: str
    dhw: bool
    min_temp: float = DEFAULT_MIN_TEMP
    max_temp: float = DEFAULT_MAX_TEMP
    device: Any = field(default=None, repr=False, compare=False)


class TokenManager(AbstractTokenManager):
    """Keeps the access token in Home Assistant storage, so a restart does not
    need a new login (Resideo limits logins).

    Without a storage key nothing is loaded or stored: the login screen uses
    that, so it always checks the password itself.
    """

    def __init__(
        self,
        hass: HomeAssistant,
        username: str,
        password: str,
        storage_key: str | None,
    ) -> None:
        super().__init__(username, password, async_get_clientsession(hass))
        self._store: Store[dict[str, str]] | None = (
            Store(hass, STORAGE_VERSION, storage_key, private=True)
            if storage_key
            else None
        )
        self._loaded = False

    async def get_access_token(self) -> str:
        """Load the stored token once, then let the library do the rest."""
        if not self._loaded and self._store is not None:
            self._loaded = True
            cache = await self._store.async_load() or {}
            if cache.get("username") == self._client_id:
                try:
                    self._import_access_token(cache)  # type: ignore[arg-type]
                except (KeyError, TypeError, ValueError):
                    self.clear_access_token()
        return await super().get_access_token()

    async def save_access_token(self) -> None:
        """Store the new token."""
        if self._store is not None:
            await self._store.async_save(
                {"username": self._client_id, **self._export_access_token()}
            )

    async def async_remove(self) -> None:
        """Delete the stored token."""
        if self._store is not None:
            await self._store.async_remove()


class EvohomeScheduleApi:
    """Read and write schedules for one account."""

    def __init__(
        self,
        hass: HomeAssistant,
        username: str,
        password: str,
        storage_key: str | None,
    ) -> None:
        self.tokens = TokenManager(hass, username, password, storage_key)
        self._client = evo.EvohomeClient(self.tokens)
        self._write_lock = asyncio.Lock()

    @staticmethod
    async def _call[T](request: Awaitable[T]) -> T:
        """Run a request and turn library errors into our own.

        Only the error type is kept, not its text: that may contain a response.
        """
        try:
            return await request
        except evo.ApiRateLimitExceededError as err:
            raise RateLimitError(type(err).__name__) from err
        except evo.BadUserCredentialsError as err:
            raise AuthError(type(err).__name__) from err
        except evo.EvohomeError as err:
            raise ApiError(type(err).__name__) from err
        except (aiohttp.ClientError, TimeoutError) as err:
            raise ApiError(type(err).__name__) from err

    async def async_locations(self) -> dict[str, str]:
        """Return the locations of the account: id -> name."""
        await self._call(self._client.setup())
        return {loc.id: loc.name for loc in self._client.locations}

    async def async_children(self, location_id: str) -> list[Child]:
        """Return the zones and hot water of a location."""
        await self._call(self._client.setup())
        location = self._client.location_by_id.get(location_id)
        if location is None:
            raise ApiError("location_not_found")

        children: list[Child] = []
        for gateway in location.gateways:
            for system in gateway.systems:
                for zone in system.zones:
                    children.append(
                        Child(
                            id=zone.id,
                            name=zone.name,
                            dhw=False,
                            min_temp=float(zone.min_heat_setpoint),
                            max_temp=float(zone.max_heat_setpoint),
                            device=zone,
                        )
                    )
                if system.hotwater is not None:
                    children.append(
                        Child(
                            id=system.hotwater.id,
                            name=system.hotwater.name,
                            dhw=True,
                            device=system.hotwater,
                        )
                    )
        return children

    async def async_get_schedule(self, child: Child) -> Schedule:
        """Read the schedule of a zone or the hot water."""
        days = await self._call(child.device.get_schedule())
        return from_api(days or [], dhw=child.dhw)

    async def async_set_schedule(self, child: Child, schedule: Schedule) -> None:
        """Write a checked schedule, wait until the gateway has it, read it back."""
        async with self._write_lock:
            task = await self._call(
                child.device.set_schedule(to_api(schedule, dhw=child.dhw))
            )
            # Older library versions return nothing; newer ones a task to await.
            if hasattr(task, "wait"):
                try:
                    async with asyncio.timeout(WRITE_TIMEOUT):
                        await self._call(task.wait())
                except TimeoutError as err:
                    raise WriteError("timeout") from err
                except ApiError as err:
                    raise WriteError(str(err)) from err

            stored = await self.async_get_schedule(child)
            if stored != schedule:
                raise WriteError("verify_failed")
