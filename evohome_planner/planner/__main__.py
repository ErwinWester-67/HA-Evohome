"""Start the app: read options, connect to Home Assistant, serve the web page."""

from __future__ import annotations

import asyncio
import contextlib
import logging

import aiohttp
from aiohttp import web

from . import options as options_module
from .ha import HomeAssistant
from .web import PORT, create_app

VERSION = "0.1.0"


async def main() -> None:
    options = options_module.load()
    logging.basicConfig(
        level=options.log_level.upper(),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    log = logging.getLogger("planner")
    log.info("Evohome Planner %s start (%r)", VERSION, options)

    async with aiohttp.ClientSession() as session:
        ha = HomeAssistant(session)
        ha_task = asyncio.create_task(ha.run())

        runner = web.AppRunner(create_app(ha, options, VERSION))
        await runner.setup()
        await web.TCPSite(runner, "0.0.0.0", PORT).start()
        log.info("Webpagina luistert op poort %s", PORT)

        try:
            await asyncio.Event().wait()  # until the container stops
        finally:
            ha_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await ha_task
            await runner.cleanup()


def run() -> None:
    import signal

    loop = asyncio.new_event_loop()
    task = loop.create_task(main())
    for sig in (signal.SIGTERM, signal.SIGINT):
        with contextlib.suppress(NotImplementedError):  # Windows
            loop.add_signal_handler(sig, task.cancel)
    with contextlib.suppress(asyncio.CancelledError, KeyboardInterrupt):
        loop.run_until_complete(task)
    loop.close()


if __name__ == "__main__":
    run()
