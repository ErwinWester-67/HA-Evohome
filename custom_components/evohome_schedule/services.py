"""Actions: read, change, back up and restore schedules."""

from __future__ import annotations

import json
from pathlib import Path
import re
from typing import TYPE_CHECKING, Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv, entity_registry as er
from homeassistant.util import dt as dt_util

from .api import ApiError, AuthError, Child, RateLimitError, WriteError
from .const import (
    ATTR_FILE,
    ATTR_SCHEDULE,
    ATTR_VALIDATE_ONLY,
    ATTR_ZONE,
    BACKUP_FOLDER,
    DOMAIN,
    EVOHOME_DOMAIN,
    SERVICE_BACKUP,
    SERVICE_GET,
    SERVICE_RESTORE,
    SERVICE_SET,
)
from .schedule import Schedule, ScheduleError, validate

if TYPE_CHECKING:
    from . import EvohomeScheduleConfigEntry

BACKUP_VERSION = 1
_BACKUP_NAME = re.compile(r"^backup-[0-9T-]+(-[a-z0-9_]+)?\.json$")

SCHEMA_GET = vol.Schema({vol.Required(ATTR_ZONE): cv.string})
SCHEMA_SET = vol.Schema(
    {
        vol.Required(ATTR_ZONE): cv.string,
        vol.Required(ATTR_SCHEDULE): dict,
        vol.Optional(ATTR_VALIDATE_ONLY, default=False): cv.boolean,
    }
)
SCHEMA_BACKUP = vol.Schema({})
SCHEMA_RESTORE = vol.Schema(
    {
        vol.Required(ATTR_FILE): cv.string,
        vol.Optional(ATTR_ZONE): cv.string,
        vol.Optional(ATTR_VALIDATE_ONLY, default=False): cv.boolean,
    }
)


# --- helpers ---------------------------------------------------------------


def _error(key: str, **placeholders: str) -> HomeAssistantError:
    return HomeAssistantError(
        translation_domain=DOMAIN,
        translation_key=key,
        translation_placeholders=placeholders or None,
    )


def _invalid(key: str, **placeholders: str) -> ServiceValidationError:
    return ServiceValidationError(
        translation_domain=DOMAIN,
        translation_key=key,
        translation_placeholders=placeholders or None,
    )


def _api_error(err: ApiError) -> HomeAssistantError:
    if isinstance(err, AuthError):
        return _error("auth_failed")
    if isinstance(err, RateLimitError):
        return _error("rate_limited")
    if isinstance(err, WriteError):
        return _error("write_failed", reason=str(err))
    return _error("cloud_error", reason=str(err))


def _loaded_entries(hass: HomeAssistant) -> list[EvohomeScheduleConfigEntry]:
    entries = [
        entry
        for entry in hass.config_entries.async_entries(DOMAIN)
        if entry.state is ConfigEntryState.LOADED
    ]
    if not entries:
        raise _invalid("not_loaded")
    return entries


def _find(
    hass: HomeAssistant, zone: str
) -> tuple[EvohomeScheduleConfigEntry, Child]:
    """Find a zone by entity ID of the built-in evohome integration, by name or by
    zone ID."""
    wanted = zone.strip()
    ids = {wanted}

    if "." in wanted:  # an entity ID such as climate.woonkamer
        entity = er.async_get(hass).async_get(wanted)
        if entity is None or entity.platform != EVOHOME_DOMAIN:
            raise _invalid("not_evohome_entity", zone=wanted)
        # The built-in integration adds a 'z' when a zone shares the system's ID.
        ids = {entity.unique_id, entity.unique_id.removesuffix("z")}

    for entry in _loaded_entries(hass):
        for child in entry.runtime_data.children:
            if child.id in ids or child.name.casefold() == wanted.casefold():
                return entry, child
    raise _invalid("zone_not_found", zone=wanted)


def _check(schedule: Any, child: Child, current: Schedule | None) -> Schedule:
    try:
        return validate(
            schedule,
            dhw=child.dhw,
            min_temp=child.min_temp,
            max_temp=child.max_temp,
            current=current,
        )
    except ScheduleError as err:
        raise _invalid(err.key, **err.placeholders) from err


def _describe(child: Child) -> dict[str, Any]:
    return {
        "zone_id": child.id,
        "name": child.name,
        "type": "hot_water" if child.dhw else "zone",
    }


def _folder(hass: HomeAssistant) -> Path:
    return Path(hass.config.path(BACKUP_FOLDER))


def _write_backup_file(folder: Path, name: str, content: dict[str, Any]) -> None:
    folder.mkdir(exist_ok=True)
    path = folder / name
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(content, indent=2, ensure_ascii=False), "utf-8")
    tmp.replace(path)


def _read_backup_file(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text("utf-8"))


async def _save_backup(
    hass: HomeAssistant,
    entries: dict[str, EvohomeScheduleConfigEntry],
    items: list[tuple[Child, Schedule]],
    label: str,
) -> str:
    """Write a backup file and return its name."""
    now = dt_util.now()
    name = f"backup-{now.strftime('%Y-%m-%dT%H-%M-%S')}"
    if label:
        name += f"-{label}"
    name += ".json"
    content = {
        "version": BACKUP_VERSION,
        "created": now.isoformat(timespec="seconds"),
        "locations": sorted(
            {entry.runtime_data.location_name for entry in entries.values()}
        ),
        "zones": [
            {**_describe(child), "schedule": schedule} for child, schedule in items
        ],
    }
    try:
        await hass.async_add_executor_job(
            _write_backup_file, _folder(hass), name, content
        )
    except OSError as err:
        raise _error("backup_failed", reason=type(err).__name__) from err
    return name


# --- actions ---------------------------------------------------------------


async def _get_schedule(call: ServiceCall) -> ServiceResponse:
    entry, child = _find(call.hass, call.data[ATTR_ZONE])
    try:
        schedule = await entry.runtime_data.api.async_get_schedule(child)
    except ApiError as err:
        raise _api_error(err) from err
    return {**_describe(child), "schedule": schedule}


async def _set_schedule(call: ServiceCall) -> ServiceResponse:
    hass = call.hass
    entry, child = _find(hass, call.data[ATTR_ZONE])
    api = entry.runtime_data.api
    try:
        current = await api.async_get_schedule(child)
    except ApiError as err:
        raise _api_error(err) from err

    schedule = _check(call.data[ATTR_SCHEDULE], child, current)
    changed = schedule != current
    response: dict[str, Any] = {
        **_describe(child),
        "changed": changed,
        "written": False,
        "schedule": schedule,
    }
    if call.data[ATTR_VALIDATE_ONLY] or not changed:
        return response

    backup = await _save_backup(
        hass, {entry.entry_id: entry}, [(child, current)], "before_change"
    )
    response["backup"] = backup
    try:
        await api.async_set_schedule(child, schedule)
    except ApiError as err:
        raise _api_error(err) from err
    response["written"] = True
    return response


async def _read_all(
    hass: HomeAssistant,
) -> tuple[dict[str, EvohomeScheduleConfigEntry], list[tuple[Child, Schedule]]]:
    entries: dict[str, EvohomeScheduleConfigEntry] = {}
    items: list[tuple[Child, Schedule]] = []
    for entry in _loaded_entries(hass):
        entries[entry.entry_id] = entry
        for child in entry.runtime_data.children:
            try:
                schedule = await entry.runtime_data.api.async_get_schedule(child)
            except ApiError as err:
                raise _api_error(err) from err
            items.append((child, schedule))
    return entries, items


async def _backup_schedules(call: ServiceCall) -> ServiceResponse:
    entries, items = await _read_all(call.hass)
    name = await _save_backup(call.hass, entries, items, "")
    return {"file": name, "folder": BACKUP_FOLDER, "zones": len(items)}


async def _restore_schedules(call: ServiceCall) -> ServiceResponse:
    hass = call.hass
    name = Path(call.data[ATTR_FILE].strip()).name
    if not _BACKUP_NAME.match(name):
        raise _invalid("invalid_file", file=name)
    try:
        backup = await hass.async_add_executor_job(
            _read_backup_file, _folder(hass) / name
        )
    except FileNotFoundError as err:
        raise _invalid("file_not_found", file=name) from err
    except (OSError, ValueError) as err:
        raise _invalid("invalid_file", file=name) from err
    if not isinstance(backup, dict) or not isinstance(backup.get("zones"), list):
        raise _invalid("invalid_file", file=name)

    only: Child | None = None
    if ATTR_ZONE in call.data:
        _, only = _find(hass, call.data[ATTR_ZONE])

    # Match by zone ID, and check every schedule before writing anything.
    plan: list[tuple[EvohomeScheduleConfigEntry, Child, Schedule]] = []
    skipped: list[str] = []
    for item in backup["zones"]:
        if not isinstance(item, dict):
            raise _invalid("invalid_file", file=name)
        zone_id = str(item.get("zone_id", ""))
        if only is not None and zone_id != only.id:
            continue
        try:
            entry, child = _find(hass, zone_id)
        except ServiceValidationError:
            skipped.append(str(item.get("name") or zone_id))
            continue
        plan.append((entry, child, _check(item.get("schedule"), child, None)))
    if only is not None and not plan:
        raise _invalid("zone_not_in_backup", zone=only.name, file=name)

    entries: dict[str, EvohomeScheduleConfigEntry] = {}
    before: list[tuple[Child, Schedule]] = []
    to_write: list[tuple[EvohomeScheduleConfigEntry, Child, Schedule]] = []
    unchanged: list[str] = []
    for entry, child, schedule in plan:
        try:
            current = await entry.runtime_data.api.async_get_schedule(child)
        except ApiError as err:
            raise _api_error(err) from err
        if current == schedule:
            unchanged.append(child.name)
            continue
        entries[entry.entry_id] = entry
        before.append((child, current))
        to_write.append((entry, child, schedule))

    response: dict[str, Any] = {
        "file": name,
        "to_restore": [child.name for _, child, _ in to_write],
        "unchanged": unchanged,
        "skipped": skipped,
        "restored": [],
    }
    if call.data[ATTR_VALIDATE_ONLY] or not to_write:
        return response

    response["backup"] = await _save_backup(hass, entries, before, "before_restore")
    for entry, child, schedule in to_write:
        try:
            await entry.runtime_data.api.async_set_schedule(child, schedule)
        except ApiError as err:
            raise _api_error(err) from err
        response["restored"].append(child.name)
    return response


@callback
def async_register_services(hass: HomeAssistant) -> None:
    """Register the actions of this integration."""
    hass.services.async_register(
        DOMAIN,
        SERVICE_GET,
        _get_schedule,
        schema=SCHEMA_GET,
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_SET,
        _set_schedule,
        schema=SCHEMA_SET,
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_BACKUP,
        _backup_schedules,
        schema=SCHEMA_BACKUP,
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_RESTORE,
        _restore_schedules,
        schema=SCHEMA_RESTORE,
        supports_response=SupportsResponse.OPTIONAL,
    )
