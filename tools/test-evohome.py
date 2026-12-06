"""Read-only check of an evohome account.

Logs in to the Resideo cloud (Total Connect Comfort) once, lists the locations,
zones and hot water with their IDs, and shows the current weekly schedules.
It changes nothing and stores nothing; the password is asked for and only kept
in memory. Messages are in Dutch.

Needs: pip install "evohome-async>=3.1.0" aiohttp

    python tools/test-evohome.py
"""

from __future__ import annotations

import asyncio
import getpass
import json
from pathlib import Path
import sys

import aiohttp
import evohomeasync2 as evo
from evohomeasync2.auth import AbstractTokenManager

# Use the same conversion as the app.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "evohome_planner"))
from planner import schedule  # noqa: E402


class MemoryTokens(AbstractTokenManager):
    """Keep the token in memory only."""

    async def save_access_token(self) -> None:
        """Store nothing."""


def show(readable: dict, dhw: bool) -> None:
    for day in schedule.DAYS:
        points = readable[day]
        if dhw:
            text = ", ".join(f"{p['time']} {p['state']}" for p in points)
        else:
            text = ", ".join(f"{p['time']} {p['temperature']:.1f}" for p in points)
        print(f"      {day:<9} {text or '(geen)'}")


async def main() -> int:
    username = input("E-mailadres van Total Connect Comfort: ").strip()
    password = getpass.getpass("Wachtwoord (wordt niet getoond): ")
    with_schedules = input("Ook de programma's tonen? [J/n]: ").strip().lower() != "n"
    raw_shown = False
    odd_times: list[str] = []

    async with aiohttp.ClientSession() as session:
        client = evo.EvohomeClient(MemoryTokens(username, password, session))
        try:
            await client.setup()
        except evo.BadUserCredentialsError:
            print("E-mailadres of wachtwoord klopt niet.")
            return 1
        except evo.ApiRateLimitExceededError:
            print("Te veel verzoeken bij Resideo. Wacht een paar minuten.")
            return 1
        except (evo.EvohomeError, aiohttp.ClientError) as err:
            print(f"Ophalen mislukt: {type(err).__name__}")
            return 1

        for location in client.locations:
            print(f"\nLocatie: {location.name}  (id {location.id})")
            for gateway in location.gateways:
                for system in gateway.systems:
                    print(f"  Systeem (controller): id {system.id}")
                    children = list(system.zones)
                    if system.hotwater is not None:
                        children.append(system.hotwater)
                    for child in children:
                        dhw = child is system.hotwater
                        if dhw:
                            print(f"\n    Warm water  (id {child.id})")
                        else:
                            print(
                                f"\n    Zone: {child.name}  (id {child.id}, "
                                f"{child.min_heat_setpoint}–{child.max_heat_setpoint} °C)"
                            )
                        if not with_schedules:
                            continue
                        try:
                            days = await child.get_schedule()
                        except evo.EvohomeError as err:
                            print(f"      Programma ophalen mislukt: {type(err).__name__}")
                            continue
                        if not raw_shown and not dhw:
                            # Once: the schedule exactly as evohome-async returns
                            # it, to pin down the data format (keys, time format).
                            raw_shown = True
                            print("      Ruw formaat (evohome-async):")
                            print(json.dumps(days, indent=2, default=str))
                        readable = schedule.from_api(days or [], dhw=dhw)
                        show(readable, dhw)
                        odd_times += [
                            f"{child.name} {day} {p['time']}"
                            for day in schedule.DAYS
                            for p in readable[day]
                            if int(p["time"][3:5]) % schedule.STEP_MINUTES
                        ]
    if with_schedules:
        if odd_times:
            print("\nTijden die niet op 10 minuten vallen: " + "; ".join(odd_times))
        else:
            print("\nAlle tijden vallen op een veelvoud van 10 minuten.")
    print("\nKlaar. Er is niets gewijzigd of opgeslagen.")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
