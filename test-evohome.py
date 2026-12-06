"""Read-only check of an evohome account.

Logs in to the Resideo cloud (Total Connect Comfort) once, lists the locations,
zones and hot water with their IDs, and shows the current weekly schedules.
It changes nothing and stores nothing; the password is asked for and only kept
in memory. Messages are in Dutch.

Needs: pip install "evohome-async>=3.1.0" aiohttp

    python test-evohome.py
"""

from __future__ import annotations

import asyncio
import getpass
import importlib.util
from pathlib import Path
import sys

import aiohttp
import evohomeasync2 as evo
from evohomeasync2.auth import AbstractTokenManager

# Use the same conversion as the integration.
_PATH = Path(__file__).resolve().parent / "custom_components/evohome_schedule/schedule.py"
_SPEC = importlib.util.spec_from_file_location("evohome_schedule_schedule", _PATH)
schedule = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = schedule
_SPEC.loader.exec_module(schedule)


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
                        show(schedule.from_api(days or [], dhw=dhw), dhw)
    print("\nKlaar. Er is niets gewijzigd of opgeslagen.")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
