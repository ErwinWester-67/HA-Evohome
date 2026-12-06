"""Backup files with the schedules of all zones.

Standard library only. One file per backup::

    {
        "version": 1,
        "created": "2026-12-06T21:30:00+01:00",
        "location": {"id": "6112699", "name": "Stadseiland"},
        "zones": [
            {"id": "1000001", "name": "Kitchen", "dhw": false,
             "schedule": {"monday": [{"time": "01:00", "temperature": 15.0}, ...]}},
            ...
        ]
    }
"""

from __future__ import annotations

from datetime import datetime
import json
import os
from pathlib import Path
from typing import Any

from .schedule import DAYS

VERSION = 1
KEEP = 50


class BackupError(ValueError):
    """The file is not a valid backup."""


def make(location: dict[str, str], zones: list[dict[str, Any]], now: datetime) -> dict:
    """Build a backup from zones with id, name, dhw and schedule."""
    return {
        "version": VERSION,
        "created": now.isoformat(timespec="seconds"),
        "location": dict(location),
        "zones": [
            {
                "id": str(zone["id"]),
                "name": zone["name"],
                "dhw": bool(zone["dhw"]),
                "schedule": zone["schedule"],
            }
            for zone in zones
        ],
    }


def save(folder: Path, backup: dict, *, keep: int = KEEP) -> Path:
    """Write a backup atomically and keep only the newest ``keep`` files."""
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.fromisoformat(backup["created"]).strftime("%Y%m%d-%H%M%S")
    path = folder / f"{stamp}.json"
    counter = 1
    while path.exists():
        counter += 1
        path = folder / f"{stamp}-{counter}.json"
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(backup, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)
    for old in list_files(folder)[keep:]:
        old.unlink()
    return path


def list_files(folder: Path) -> list[Path]:
    """Backup files, newest first."""
    if not folder.is_dir():
        return []
    return sorted(folder.glob("*.json"), key=lambda p: p.name, reverse=True)


def load(path: Path) -> dict:
    """Read and check a backup file."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as err:
        raise BackupError(f"cannot read {path.name}: {err}") from err
    if not isinstance(data, dict) or data.get("version") != VERSION:
        raise BackupError(f"{path.name}: unknown format")
    zones = data.get("zones")
    if not isinstance(zones, list):
        raise BackupError(f"{path.name}: no zones")
    for zone in zones:
        if not isinstance(zone, dict) or not {"id", "name", "dhw", "schedule"} <= set(zone):
            raise BackupError(f"{path.name}: invalid zone")
        if not isinstance(zone["schedule"], dict) or set(zone["schedule"]) != set(DAYS):
            raise BackupError(f"{path.name}: zone {zone['name']} has no full week")
    return data
