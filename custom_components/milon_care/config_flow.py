"""Config flow for milon care."""
from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.core import callback
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import MilonAuthError, MilonCareClient, MilonError, async_login
from .const import (
    CONF_AUID,
    CONF_REFRESH_TOKEN,
    CONF_SCAN_INTERVAL,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    MIN_SCAN_INTERVAL,
)

_LOGGER = logging.getLogger(__name__)

PASSWORD_SELECTOR = selector.TextSelector(
    selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)
)

USER_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_EMAIL): str,
        vol.Required(CONF_PASSWORD): PASSWORD_SELECTOR,
    }
)
REAUTH_SCHEMA = vol.Schema({vol.Required(CONF_PASSWORD): PASSWORD_SELECTOR})


class MilonCareConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for milon care."""

    VERSION = 1

    async def _async_authenticate(
        self, email: str, password: str
    ) -> tuple[dict[str, Any] | None, dict[str, str]]:
        """Log in and read the profile. Returns (entry data, errors)."""
        session = async_get_clientsession(self.hass)
        try:
            tokens = await async_login(session, email, password)
            client = MilonCareClient(session, tokens["refresh_token"])
            profile = await client.async_get("profile")
        except MilonAuthError:
            return None, {"base": "invalid_auth"}
        except MilonError as err:
            _LOGGER.warning("milon care login failed: %s", err)
            return None, {"base": "cannot_connect"}
        except Exception:  # noqa: BLE001
            _LOGGER.exception("Unexpected error during milon care login")
            return None, {"base": "unknown"}

        auid = profile.get("auid") if isinstance(profile, dict) else None
        if auid is None:
            return None, {"base": "unknown"}
        return {
            CONF_EMAIL: email,
            CONF_AUID: int(auid),
            # The client may have rotated the token while reading the profile.
            CONF_REFRESH_TOKEN: client.refresh_token,
            "name": " ".join(
                p for p in (profile.get("firstname"), profile.get("lastname")) if p
            ),
        }, {}

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            data, errors = await self._async_authenticate(
                user_input[CONF_EMAIL].strip(), user_input[CONF_PASSWORD]
            )
            if data:
                await self.async_set_unique_id(str(data[CONF_AUID]))
                self._abort_if_unique_id_configured()
                name = data.pop("name") or data[CONF_EMAIL]
                return self.async_create_entry(title=f"milon ({name})", data=data)

        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(USER_SCHEMA, user_input),
            errors=errors,
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            data, errors = await self._async_authenticate(
                entry.data[CONF_EMAIL], user_input[CONF_PASSWORD]
            )
            if data:
                if data[CONF_AUID] != entry.data[CONF_AUID]:
                    return self.async_abort(reason="wrong_account")
                data.pop("name", None)
                return self.async_update_reload_and_abort(entry, data=data)

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=REAUTH_SCHEMA,
            description_placeholders={"email": entry.data[CONF_EMAIL]},
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return MilonCareOptionsFlow()


class MilonCareOptionsFlow(OptionsFlowWithReload):
    """Poll interval option. A changed value reloads the integration."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)

        current = self.config_entry.options.get(
            CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL
        )
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_SCAN_INTERVAL, default=current): vol.All(
                        vol.Coerce(int), vol.Range(min=MIN_SCAN_INTERVAL, max=86400)
                    )
                }
            ),
        )
