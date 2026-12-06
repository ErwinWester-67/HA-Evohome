"""Connection to Home Assistant Core over the WebSocket API.

Inside the app the Supervisor proxies the API at ws://supervisor/core/websocket;
SUPERVISOR_TOKEN authenticates. The connection is kept open and restored after
a restart of Home Assistant.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime, tzinfo
import logging
import os
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import aiohttp

_LOGGER = logging.getLogger(__name__)

WS_URL = "ws://supervisor/core/websocket"
REST_URL = "http://supervisor/core/api"
RETRY_MAX = 60  # seconds between reconnect attempts, at most

EventHandler = Callable[[dict[str, Any]], Awaitable[None]]


class HaError(Exception):
    """Home Assistant refused a command or is not connected."""


@dataclass
class Zone:
    """An evohome zone as Home Assistant shows it (climate entity)."""

    entity_id: str
    name: str
    zone_id: str
    attributes: dict[str, Any]


def evohome_zone(state: dict[str, Any]) -> Zone | None:
    """Return the zone if this state belongs to an evohome zone.

    Evohome zones are climate entities with ``status.zone_id`` in their
    attributes (see DOCS.md). The controller and hot water have none.
    """
    entity_id = state.get("entity_id", "")
    if not entity_id.startswith("climate."):
        return None
    attributes = state.get("attributes") or {}
    status = attributes.get("status")
    zone_id = status.get("zone_id") if isinstance(status, dict) else None
    if zone_id is None:
        zone_id = attributes.get("zone_id")  # in case it is not nested
    if zone_id is None:
        return None
    return Zone(
        entity_id=entity_id,
        name=str(attributes.get("friendly_name") or entity_id),
        zone_id=str(zone_id),
        attributes=attributes,
    )


class HomeAssistant:
    """Keeps one WebSocket connection open and sends commands over it."""

    def __init__(self, session: aiohttp.ClientSession, token: str | None = None) -> None:
        self._session = session
        self._token = token if token is not None else os.environ.get("SUPERVISOR_TOKEN", "")
        self._ws: aiohttp.ClientWebSocketResponse | None = None
        self._next_id = 1
        self._pending: dict[int, asyncio.Future] = {}
        self._handlers: list[EventHandler] = []
        self._tasks: set[asyncio.Task] = set()
        self._on_connect: list[Callable[[], Awaitable[None]]] = []
        self.connected = asyncio.Event()
        self.version: str | None = None
        self.last_error: str | None = None
        self.time_zone: tzinfo | None = None
        self.language: str | None = None  # e.g. "nl"; default language of the app

    def local(self, moment: datetime) -> datetime:
        """A time in Home Assistant's time zone (for display)."""
        return moment.astimezone(self.time_zone) if self.time_zone else moment.astimezone()

    @property
    def configured(self) -> bool:
        return bool(self._token)

    def on_state_changed(self, handler: EventHandler) -> None:
        """Call ``handler(event_data)`` for every state_changed event."""
        self._handlers.append(handler)

    def on_connect(self, callback: Callable[[], Awaitable[None]]) -> None:
        """Call ``callback()`` after every (re)connect."""
        self._on_connect.append(callback)

    async def run(self) -> None:
        """Connect and stay connected until cancelled."""
        if not self.configured:
            self.last_error = "No SUPERVISOR_TOKEN: is the app running outside Home Assistant?"
            _LOGGER.warning(self.last_error)
            return
        delay = 1
        while True:
            try:
                await self._connect_and_listen()
                delay = 1
            except asyncio.CancelledError:
                raise
            except (aiohttp.ClientError, HaError, TimeoutError, OSError) as err:
                self.last_error = f"{type(err).__name__}: {err}"
                _LOGGER.warning("Verbinding met Home Assistant verbroken: %s", self.last_error)
            finally:
                self.connected.clear()
                self._ws = None
                for future in self._pending.values():
                    if not future.done():
                        future.set_exception(HaError("verbinding verbroken"))
                self._pending.clear()
            await asyncio.sleep(delay)
            delay = min(delay * 2, RETRY_MAX)

    async def _connect_and_listen(self) -> None:
        async with self._session.ws_connect(WS_URL, heartbeat=30, max_msg_size=0) as ws:
            message = await ws.receive_json(timeout=10)
            if message.get("type") != "auth_required":
                raise HaError(f"onverwacht antwoord: {message.get('type')}")
            await ws.send_json({"type": "auth", "access_token": self._token})
            message = await ws.receive_json(timeout=10)
            if message.get("type") != "auth_ok":
                raise HaError("inloggen bij Home Assistant geweigerd")
            self.version = message.get("ha_version")
            self._ws = ws
            self._next_id = 1
            self.last_error = None
            self.connected.set()
            _LOGGER.info("Verbonden met Home Assistant %s", self.version)

            listener = asyncio.create_task(self._listen(ws))
            try:
                await self._load_time_zone()
                if self._handlers:
                    await self.command({"type": "subscribe_events", "event_type": "state_changed"})
                for callback in self._on_connect:
                    await callback()
                await listener
            finally:
                listener.cancel()

    async def _load_time_zone(self) -> None:
        try:
            config = await self.command({"type": "get_config"})
            self.language = config.get("language")
            self.time_zone = ZoneInfo(config["time_zone"])
        except (HaError, TimeoutError, KeyError, TypeError, ZoneInfoNotFoundError) as err:
            _LOGGER.warning("Tijdzone van Home Assistant onbekend: %s", err)

    async def _listen(self, ws: aiohttp.ClientWebSocketResponse) -> None:
        async for msg in ws:
            if msg.type != aiohttp.WSMsgType.TEXT:
                break
            data = msg.json()
            for message in data if isinstance(data, list) else [data]:
                await self._dispatch(message)

    async def _dispatch(self, message: dict[str, Any]) -> None:
        kind = message.get("type")
        if kind == "result":
            future = self._pending.pop(message.get("id"), None)
            if future and not future.done():
                if message.get("success"):
                    future.set_result(message.get("result"))
                else:
                    error = message.get("error") or {}
                    future.set_exception(HaError(error.get("message") or "onbekende fout"))
        elif kind == "event":
            event = message.get("event") or {}
            if event.get("event_type") == "state_changed":
                # Run handlers in their own task: a handler may send a command,
                # and its result only arrives while this listener keeps reading.
                for handler in self._handlers:
                    task = asyncio.create_task(self._run_handler(handler, event.get("data") or {}))
                    self._tasks.add(task)
                    task.add_done_callback(self._tasks.discard)

    @staticmethod
    async def _run_handler(handler: EventHandler, data: dict[str, Any]) -> None:
        try:
            await handler(data)
        except Exception:  # one bad event must not stop the connection
            _LOGGER.exception("Fout bij verwerken van statuswijziging")

    async def command(self, payload: dict[str, Any], timeout: float = 30) -> Any:
        """Send a command and return its result."""
        if self._ws is None or self._ws.closed:
            raise HaError("niet verbonden met Home Assistant")
        message_id = self._next_id
        self._next_id += 1
        future = asyncio.get_running_loop().create_future()
        self._pending[message_id] = future
        await self._ws.send_json({"id": message_id, **payload})
        async with asyncio.timeout(timeout):
            return await future

    async def get_states(self) -> list[dict[str, Any]]:
        return await self.command({"type": "get_states"})

    async def evohome_zones(self) -> list[Zone]:
        zones = [zone for state in await self.get_states() if (zone := evohome_zone(state))]
        return sorted(zones, key=lambda zone: zone.name.lower())

    async def set_state(self, entity_id: str, state: str, attributes: dict[str, Any]) -> None:
        """Create or update an entity state (the WebSocket API cannot do this)."""
        if not self.configured:
            raise HaError("niet verbonden met Home Assistant")
        async with self._session.post(
            f"{REST_URL}/states/{entity_id}",
            json={"state": state, "attributes": attributes},
            headers={"Authorization": f"Bearer {self._token}"},
            timeout=aiohttp.ClientTimeout(total=15),
        ) as response:
            if response.status >= 400:
                raise HaError(f"{entity_id}: HTTP {response.status}")

    async def call_service(self, domain: str, service: str, data: dict[str, Any]) -> Any:
        return await self.command(
            {"type": "call_service", "domain": domain, "service": service, "service_data": data}
        )
