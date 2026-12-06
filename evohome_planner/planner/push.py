"""Push to the browser: open pages get a short message when something changed.

The page keeps a WebSocket to the app (through ingress). On a message it
fetches the new data itself. Messages are bundled: at most one every 0.5 s.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
import logging

from aiohttp import web

_LOGGER = logging.getLogger(__name__)

BUNDLE_SECONDS = 0.5


class Push:
    def __init__(self) -> None:
        self._clients: set[web.WebSocketResponse] = set()
        self._topics: set[str] = set()
        self._scheduled = False
        # Called with the topics on every notify, also without open pages.
        self.listeners: list[Callable[[set[str]], None]] = []

    @property
    def clients(self) -> int:
        return len(self._clients)

    def notify(self, *topics: str) -> None:
        """Tell all open pages that these topics changed ("state", "schedules", ...)."""
        self._topics.update(topics)
        for listener in self.listeners:
            listener(set(topics))
        if not self._scheduled and self._clients:
            self._scheduled = True
            asyncio.get_running_loop().call_later(BUNDLE_SECONDS, self._flush_soon)

    def _flush_soon(self) -> None:
        asyncio.create_task(self._flush())

    async def _flush(self) -> None:
        self._scheduled = False
        topics, self._topics = sorted(self._topics), set()
        for ws in list(self._clients):
            try:
                await ws.send_json({"type": "changed", "topics": topics})
            except (ConnectionError, RuntimeError):
                self._clients.discard(ws)

    async def handler(self, request: web.Request) -> web.WebSocketResponse:
        ws = web.WebSocketResponse(heartbeat=30)
        await ws.prepare(request)
        self._clients.add(ws)
        _LOGGER.debug("Pagina verbonden (%s open)", len(self._clients))
        try:
            await ws.send_json({"type": "hello"})
            async for _ in ws:  # the page sends nothing; wait until it closes
                pass
        finally:
            self._clients.discard(ws)
        return ws
