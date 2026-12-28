"""The milon care integration (training data from milonME NEXT)."""
from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import MilonCareClient, async_logout
from .const import CONF_REFRESH_TOKEN, DOMAIN
from .coordinator import MilonCoordinator

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

PLATFORMS: list[Platform] = [Platform.BINARY_SENSOR, Platform.SENSOR]

type MilonConfigEntry = ConfigEntry[MilonCoordinator]


async def async_setup_entry(hass: HomeAssistant, entry: MilonConfigEntry) -> bool:
    """Set up milon care from a config entry."""
    session = async_get_clientsession(hass)

    def _store_refresh_token(token: str) -> None:
        hass.config_entries.async_update_entry(
            entry, data={**entry.data, CONF_REFRESH_TOKEN: token}
        )

    client = MilonCareClient(
        session, entry.data[CONF_REFRESH_TOKEN], on_refresh_token=_store_refresh_token
    )
    coordinator = MilonCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


async def _async_update_listener(hass: HomeAssistant, entry: MilonConfigEntry) -> None:
    """Reload when options (poll interval) change.

    The listener also fires when a rotated refresh token is stored in the entry
    data. That must not reload the integration.
    """
    if dict(entry.options) != entry.runtime_data.options:
        await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: MilonConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """End the offline session at milon when the integration is removed."""
    token = entry.data.get(CONF_REFRESH_TOKEN)
    if token:
        await async_logout(async_get_clientsession(hass), token)
