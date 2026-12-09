"""Settings and own overrides, kept in /data/state.json (survives restarts).

Layout::

    {
        "settings": {
            "dry_run": true,
            "default_minutes": null,          # null: use the app option
            "zones": {"1000001": 60, "1000002": "off"}   # missing: default
        },
        "overrides": {
            "1000001": {"until": "2026-12-06T15:40:00+00:00", "minutes": 180,
                        "set_at": "2026-12-06T12:40:00+00:00", "target": 21.0}
        }
    }
"""

from __future__ import annotations

from datetime import datetime
import json
import logging
import os
from pathlib import Path
from typing import Any

_LOGGER = logging.getLogger(__name__)

OFF = "off"
DEFAULT = "default"
ZONE_CHOICES = (DEFAULT, 30, 60, 120, 180, 240, OFF)
DEFAULT_CHOICES = (30, 60, 120, 180, 240)


class Store:
    """Small JSON store; every change is written at once (atomically)."""

    def __init__(self, path: Path, option_minutes: int) -> None:
        self._path = path
        self._option_minutes = option_minutes
        self._data: dict[str, Any] = {"settings": {}, "overrides": {}}
        self._load()

    def _load(self) -> None:
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return
        except (OSError, ValueError) as err:
            _LOGGER.warning("state.json onleesbaar, begin opnieuw: %s", err)
            return
        if isinstance(data, dict):
            self._data["settings"] = data.get("settings") or {}
            self._data["overrides"] = data.get("overrides") or {}

    def _save(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self._path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self._data, indent=2), encoding="utf-8")
        os.replace(tmp, self._path)

    # --- settings -----------------------------------------------------

    @property
    def dry_run(self) -> bool:
        return bool(self._data["settings"].get("dry_run", True))

    def set_dry_run(self, value: bool) -> None:
        self._data["settings"]["dry_run"] = bool(value)
        self._save()

    @property
    def default_minutes(self) -> int:
        value = self._data["settings"].get("default_minutes")
        return value if value in DEFAULT_CHOICES else self._option_minutes

    @property
    def default_from_option(self) -> bool:
        return self._data["settings"].get("default_minutes") not in DEFAULT_CHOICES

    def set_default_minutes(self, minutes: int | None) -> None:
        if minutes is not None and minutes not in DEFAULT_CHOICES:
            raise ValueError(f"ongeldige duur: {minutes}")
        self._data["settings"]["default_minutes"] = minutes
        self._save()

    def zone_choice(self, zone_id: str) -> int | str:
        value = self._data["settings"].get("zones", {}).get(zone_id, DEFAULT)
        return value if value in ZONE_CHOICES else DEFAULT

    def set_zone_choice(self, zone_id: str, choice: int | str) -> None:
        if choice not in ZONE_CHOICES:
            raise ValueError(f"ongeldige keuze: {choice}")
        zones = self._data["settings"].setdefault("zones", {})
        if choice == DEFAULT:
            zones.pop(zone_id, None)
        else:
            zones[zone_id] = choice
        self._save()

    def zone_minutes(self, zone_id: str) -> int | None:
        """Duration for new overrides in this zone; None when the zone is off."""
        choice = self.zone_choice(zone_id)
        if choice == OFF:
            return None
        if choice == DEFAULT:
            return self.default_minutes
        return int(choice)

    # --- own overrides ------------------------------------------------

    def own_override(self, zone_id: str) -> dict[str, Any] | None:
        return self._data["overrides"].get(zone_id)

    def own_until(self, zone_id: str) -> datetime | None:
        item = self.own_override(zone_id)
        try:
            return datetime.fromisoformat(item["until"]) if item else None
        except (KeyError, TypeError, ValueError):
            return None

    def own_target(self, zone_id: str) -> float | None:
        """The temperature of our own override; None for one stored before 0.8.2."""
        item = self.own_override(zone_id)
        try:
            return float(item["target"]) if item and item.get("target") is not None else None
        except (TypeError, ValueError):
            return None

    def set_own_override(
        self, zone_id: str, until: datetime, minutes: int, set_at: datetime, target: float | None = None
    ) -> None:
        self._data["overrides"][zone_id] = {
            "until": until.isoformat(timespec="seconds"),
            "minutes": minutes,
            "set_at": set_at.isoformat(timespec="seconds"),
            "target": target,
        }
        self._save()

    def clear_own_override(self, zone_id: str) -> None:
        if self._data["overrides"].pop(zone_id, None) is not None:
            self._save()
