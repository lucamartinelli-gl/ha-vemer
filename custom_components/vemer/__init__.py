"""Integrazione dei cronotermostati Vemer."""

from homeassistant.const import CONF_PASSWORD, CONF_USERNAME, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import VemerClient
from .coordinator import VemerConfigEntry, VemerCoordinator

PLATFORMS = [Platform.CLIMATE]


async def async_setup_entry(hass: HomeAssistant, entry: VemerConfigEntry) -> bool:
    """Avvia l'integrazione per un account."""
    client = VemerClient(
        async_get_clientsession(hass),
        entry.data[CONF_USERNAME],
        entry.data[CONF_PASSWORD],
    )
    coordinator = VemerCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: VemerConfigEntry) -> bool:
    """Ferma l'integrazione."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
