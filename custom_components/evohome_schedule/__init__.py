"""Evohome Schedule (unofficial): read and change evohome schedules."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .api import ApiError, AuthError, Child, EvohomeScheduleApi
from .const import CONF_LOCATION_ID, DOMAIN
from .services import async_register_services

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


@dataclass
class RuntimeData:
    """What a loaded entry keeps."""

    api: EvohomeScheduleApi
    children: list[Child]
    location_name: str


type EvohomeScheduleConfigEntry = ConfigEntry[RuntimeData]


def storage_key(username: str) -> str:
    """Storage file for the token, without the email address in its name."""
    digest = hashlib.sha256(username.strip().lower().encode()).hexdigest()[:12]
    return f"{DOMAIN}.{digest}"


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the actions once."""
    async_register_services(hass)
    return True


async def async_setup_entry(
    hass: HomeAssistant, entry: EvohomeScheduleConfigEntry
) -> bool:
    """Log in and look up the zones. Schedules are only read when asked."""
    username = entry.data[CONF_USERNAME]
    api = EvohomeScheduleApi(
        hass, username, entry.data[CONF_PASSWORD], storage_key(username)
    )
    location_id = entry.data[CONF_LOCATION_ID]
    try:
        locations = await api.async_locations()
        children = await api.async_children(location_id)
    except AuthError as err:
        raise ConfigEntryAuthFailed("invalid_auth") from err
    except ApiError as err:
        raise ConfigEntryNotReady(str(err)) from err

    entry.runtime_data = RuntimeData(
        api=api,
        children=children,
        location_name=locations.get(location_id, entry.title),
    )
    return True


async def async_unload_entry(
    hass: HomeAssistant, entry: EvohomeScheduleConfigEntry
) -> bool:
    """Nothing to unload: there are no entities."""
    return True


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Delete the stored token when the integration is removed."""
    others = [
        other
        for other in hass.config_entries.async_entries(DOMAIN)
        if other.entry_id != entry.entry_id
        and other.data[CONF_USERNAME].lower() == entry.data[CONF_USERNAME].lower()
    ]
    if not others:
        api = EvohomeScheduleApi(
            hass, entry.data[CONF_USERNAME], "", storage_key(entry.data[CONF_USERNAME])
        )
        await api.tokens.async_remove()
