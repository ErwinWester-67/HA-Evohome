"""Login screen."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .api import ApiError, AuthError, EvohomeScheduleApi, RateLimitError
from .const import CONF_LOCATION_ID, DOMAIN

PASSWORD = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))
EMAIL = TextSelector(TextSelectorConfig(type=TextSelectorType.EMAIL))


class EvohomeScheduleConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle login and the choice of location."""

    VERSION = 1

    def __init__(self) -> None:
        self._username = ""
        self._password = ""
        self._locations: dict[str, str] = {}

    async def _login(self, username: str, password: str) -> str | None:
        """Log in and fetch the locations. Return an error key or None."""
        # No stored token here: the password itself must be checked.
        api = EvohomeScheduleApi(self.hass, username, password, None)
        try:
            self._locations = await api.async_locations()
        except AuthError:
            return "invalid_auth"
        except RateLimitError:
            return "rate_limited"
        except ApiError:
            return "cannot_connect"
        if not self._locations:
            return "no_locations"
        return None

    def _create(self, location_id: str) -> ConfigFlowResult:
        return self.async_create_entry(
            title=self._locations.get(location_id, "Evohome"),
            data={
                CONF_USERNAME: self._username,
                CONF_PASSWORD: self._password,
                CONF_LOCATION_ID: location_id,
            },
        )

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """First login."""
        errors: dict[str, str] = {}
        if user_input is not None:
            self._username = user_input[CONF_USERNAME].strip()
            self._password = user_input[CONF_PASSWORD]
            error = await self._login(self._username, self._password)
            if error is None:
                return await self.async_step_location()
            errors["base"] = error
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_USERNAME,
                        default=(user_input or {}).get(CONF_USERNAME, ""),
                    ): EMAIL,
                    vol.Required(CONF_PASSWORD): PASSWORD,
                }
            ),
            errors=errors,
        )

    async def async_step_location(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Choose the location when the account has more than one."""
        if user_input is None and len(self._locations) == 1:
            user_input = {CONF_LOCATION_ID: next(iter(self._locations))}
        if user_input is not None:
            location_id = user_input[CONF_LOCATION_ID]
            await self.async_set_unique_id(location_id)
            self._abort_if_unique_id_configured()
            return self._create(location_id)
        return self.async_show_form(
            step_id="location",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_LOCATION_ID): SelectSelector(
                        SelectSelectorConfig(
                            options=[
                                SelectOptionDict(value=loc_id, label=name)
                                for loc_id, name in self._locations.items()
                            ]
                        )
                    )
                }
            ),
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Password no longer works."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the new password."""
        errors: dict[str, str] = {}
        entry = self._get_reauth_entry()
        if user_input is not None:
            password = user_input[CONF_PASSWORD]
            error = await self._login(entry.data[CONF_USERNAME], password)
            if error is None and entry.data[CONF_LOCATION_ID] not in self._locations:
                error = "location_gone"
            if error is None:
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_PASSWORD: password}
                )
            errors["base"] = error
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_PASSWORD): PASSWORD}),
            errors=errors,
        )
