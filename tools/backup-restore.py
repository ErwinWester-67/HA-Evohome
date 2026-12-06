"""Back up the evohome schedules of all zones, or restore a backup.

Messages are in Dutch. The password is asked for and only kept in memory.

    python tools/backup-restore.py
        Read all schedules and save them to backups/<date-time>.json.
        Changes nothing in evohome.

    python tools/backup-restore.py --restore backups/<file>.json [--zone NAME] [--force]
        Show per zone what would change. Only after typing "ja": first a fresh
        backup, then write, then read back to check.
        --zone   only this zone (name or id)
        --force  also write zones whose schedule is unchanged (to test writing)

Needs: pip install "evohome-async==3.1.0" aiohttp
"""

from __future__ import annotations

import argparse
import asyncio
from datetime import datetime
import getpass
from pathlib import Path
import sys

import aiohttp
import evohomeasync2 as evo
from evohomeasync2.auth import AbstractTokenManager

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "evohome_planner"))
from planner import backups, schedule  # noqa: E402

BACKUP_DIR = ROOT / "backups"
WRITE_TIMEOUT = 60


class MemoryTokens(AbstractTokenManager):
    """Keep the token in memory only."""

    async def save_access_token(self) -> None:
        """Store nothing."""


def children(client: evo.EvohomeClient):
    """(location, zone or hot water, is_dhw) for the whole account."""
    for location in client.locations:
        for gateway in location.gateways:
            for system in gateway.systems:
                for zone in system.zones:
                    yield location, zone, False
                if system.hotwater is not None:
                    yield location, system.hotwater, True


async def read_all(client: evo.EvohomeClient) -> dict:
    """Read the schedules of all zones and build a backup."""
    location = client.locations[0]
    zones = []
    for _, child, dhw in children(client):
        days = await child.get_schedule()
        zones.append(
            {
                "id": child.id,
                "name": "Warm water" if dhw else child.name,
                "dhw": dhw,
                "schedule": schedule.from_api(days or [], dhw=dhw),
                "device": child,
            }
        )
    backup = backups.make(
        {"id": location.id, "name": location.name},
        zones,
        datetime.now().astimezone(),
    )
    return backup, {zone["id"]: zone for zone in zones}


async def write(child, readable: dict, dhw: bool) -> None:
    """Write one checked schedule and wait until the gateway has it."""
    task = await child.set_schedule(schedule.to_api(readable, dhw=dhw))
    if hasattr(task, "wait"):
        async with asyncio.timeout(WRITE_TIMEOUT):
            await task.wait()


async def backup_only(client: evo.EvohomeClient) -> int:
    backup, _ = await read_all(client)
    path = backups.save(BACKUP_DIR, backup)
    print(f"\nBack-up van {len(backup['zones'])} zones opgeslagen: {path}")
    print("Er is niets gewijzigd in evohome.")
    return 0


def matches(zone: dict, zone_filter: str | None) -> bool:
    return not zone_filter or zone_filter.lower() in (zone["name"].lower(), zone["id"])


def check_file(file: Path, zone_filter: str | None) -> dict | None:
    """Load the backup and check the zone filter, before logging in.

    Resideo limits logins, so a typo should not cost one.
    """
    if not file.is_file():
        print(f"Bestand niet gevonden: {file}")
        found = backups.list_files(BACKUP_DIR)
        if found:
            print("Beschikbare back-ups (nieuwste eerst):")
            for path in found[:10]:
                print(f"  {path.relative_to(ROOT)}")
        return None
    try:
        wanted = backups.load(file)
    except backups.BackupError as err:
        print(f"Back-up niet bruikbaar: {err}")
        return None
    if not any(matches(zone, zone_filter) for zone in wanted["zones"]):
        names = ", ".join(zone["name"] for zone in wanted["zones"])
        print(f"Zone '{zone_filter}' staat niet in de back-up. Zones: {names}")
        return None
    return wanted


async def restore(client: evo.EvohomeClient, wanted: dict, zone_filter: str | None, force: bool) -> int:
    current, live = await read_all(client)
    current_by_id = {zone["id"]: zone for zone in current["zones"]}

    plan = []
    for zone in wanted["zones"]:
        if not matches(zone, zone_filter):
            continue
        if zone["id"] not in live:
            print(f"- {zone['name']}: zone bestaat niet meer, wordt overgeslagen")
            continue
        target = live[zone["id"]]
        try:
            checked = schedule.validate(
                zone["schedule"],
                dhw=zone["dhw"],
                min_temp=getattr(target["device"], "min_heat_setpoint", schedule.DEFAULT_MIN_TEMP),
                max_temp=getattr(target["device"], "max_heat_setpoint", schedule.DEFAULT_MAX_TEMP),
            )
        except schedule.ScheduleError as err:
            print(f"- {zone['name']}: schema in back-up ongeldig ({err}), wordt overgeslagen")
            continue
        changes = schedule.diff(current_by_id[zone["id"]]["schedule"], checked)
        if not changes and not force:
            print(f"- {target['name']}: ongewijzigd")
            continue
        print(f"- {target['name']}: " + ("ongewijzigd, wordt toch geschreven (--force)" if not changes else "wijzigt:"))
        for day, (before, after) in changes.items():
            print(f"    {schedule.DAY_NAMES_NL[day]:<9} {schedule.describe_points(before)}")
            print(f"    {'':<9} -> {schedule.describe_points(after)}")
        plan.append((target, checked))

    if not plan:
        print("\nNiets te schrijven.")
        return 0
    if input(f"\n{len(plan)} zone(s) schrijven naar evohome? Typ 'ja' om door te gaan: ").strip().lower() != "ja":
        print("Afgebroken. Er is niets gewijzigd.")
        return 0

    path = backups.save(BACKUP_DIR, current)
    print(f"Eerst back-up van de huidige stand: {path}")

    failed = 0
    for target, checked in plan:
        try:
            await write(target["device"], checked, target["dhw"])
            stored = schedule.from_api(await target["device"].get_schedule() or [], dhw=target["dhw"])
        except (evo.EvohomeError, aiohttp.ClientError, TimeoutError) as err:
            print(f"  {target['name']}: schrijven mislukt ({type(err).__name__})")
            failed += 1
            continue
        if stored == checked:
            print(f"  {target['name']}: geschreven en gecontroleerd")
        else:
            print(f"  {target['name']}: geschreven, maar teruglezen geeft iets anders:")
            for day, (want, got) in schedule.diff(checked, stored).items():
                print(f"    {schedule.DAY_NAMES_NL[day]:<9} gevraagd {schedule.describe_points(want)}")
                print(f"    {'':<9} gelezen  {schedule.describe_points(got)}")
            failed += 1
    return 1 if failed else 0


async def main() -> int:
    parser = argparse.ArgumentParser(description="Back-up of terugzetten van evohome-schema's")
    parser.add_argument("--restore", type=Path, help="back-upbestand om terug te zetten")
    parser.add_argument("--zone", help="alleen deze zone (naam of id)")
    parser.add_argument("--force", action="store_true", help="ook ongewijzigde zones schrijven")
    args = parser.parse_args()
    sys.stdout.reconfigure(errors="replace")  # old Windows consoles
    if (args.zone or args.force) and not args.restore:
        parser.error("--zone en --force horen bij --restore")
    wanted = None
    if args.restore:
        wanted = check_file(args.restore, args.zone)
        if wanted is None:
            return 1

    username = input("E-mailadres van Total Connect Comfort: ").strip()
    password = getpass.getpass("Wachtwoord (wordt niet getoond): ")

    async with aiohttp.ClientSession() as session:
        client = evo.EvohomeClient(MemoryTokens(username, password, session))
        try:
            await client.setup()
            if wanted is not None:
                return await restore(client, wanted, args.zone, args.force)
            return await backup_only(client)
        except evo.BadUserCredentialsError:
            print("E-mailadres of wachtwoord klopt niet.")
        except evo.ApiRateLimitExceededError:
            print("Te veel verzoeken bij Resideo. Wacht een half uur en probeer het opnieuw.")
        except (evo.EvohomeError, aiohttp.ClientError) as err:
            print(f"Mislukt: {type(err).__name__}")
        return 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
