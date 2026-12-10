"""Start the app: read options, connect to Home Assistant, serve the web page."""

from __future__ import annotations

import asyncio
import contextlib
import logging

import aiohttp
from aiohttp import web

from . import options as options_module
from .evohome import Evohome
from .guard import Guard
from .ha import HomeAssistant
from .push import Push
from .sensors import Sensors
from .store import Store
from .web import PORT, create_app

VERSION = "0.10.3"  # same as config.yaml (tests/test_version.py)


async def main() -> None:
    options = options_module.load()
    logging.basicConfig(
        level=options.log_level.upper(),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    log = logging.getLogger("planner")
    log.info("Evohome Planner %s start (%r)", VERSION, options)
    if not (options.username and options.password):
        log.warning(
            "Geen Honeywell-account: alleen het terugvallen werkt. Voor schema's: "
            "Configuration, 'Show unused optional configuration options' aanzetten, "
            "e-mailadres en wachtwoord invullen, Save, app herstarten."
        )

    async with aiohttp.ClientSession() as session:
        store = Store(options_module.data_dir() / "state.json", options.default_duration_minutes)
        ha = HomeAssistant(session)
        push = Push()
        guard = Guard(ha, store, on_change=lambda: push.notify("state"),
                      activity_path=options_module.data_dir() / "activity.json")

        async def schedules_changed() -> None:
            push.notify("schedules", "state")

        evohome = Evohome(
            session, options.username, options.password,
            options_module.data_dir(), on_change=schedules_changed,
        )
        sensors = Sensors(ha, store, guard, evohome)
        # Sensors for dashboards follow every change of state, settings or schedules.
        push.listeners.append(lambda topics: sensors.request() if topics & {"state", "schedules"} else None)
        ha.on_state_changed(guard.handle_state_changed)
        ha.on_connect(guard.check_all)  # judge all zones at start and after a reconnect
        ha.on_connect(sensors.reconnected)  # Home Assistant forgets them on a restart
        log.info("Bewaker: proefstand %s", "aan" if store.dry_run else "uit")
        tasks = [
            asyncio.create_task(ha.run()),
            asyncio.create_task(guard.run_periodic()),
            asyncio.create_task(evohome.run()),
            asyncio.create_task(sensors.run()),
        ]

        runner = web.AppRunner(create_app(ha, VERSION, store, guard, evohome, push))
        await runner.setup()
        await web.TCPSite(runner, "0.0.0.0", PORT).start()
        log.info("Webpagina luistert op poort %s", PORT)

        try:
            await asyncio.Event().wait()  # until the container stops
        finally:
            with contextlib.suppress(Exception):
                await asyncio.wait_for(asyncio.shield(sensors.mark_unavailable()), timeout=5)
            for task in tasks:
                task.cancel()
            for task in tasks:
                with contextlib.suppress(asyncio.CancelledError):
                    await task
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
