"""Lettura periodica dei termostati."""

import logging
from datetime import datetime

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import (
    Json,
    VemerAuthError,
    VemerClient,
    VemerConnectionError,
    VemerError,
    VemerSessionLostError,
)
from .const import APP_PAUSE, DOMAIN, SCAN_INTERVAL

_LOGGER = logging.getLogger(__name__)

type VemerConfigEntry = ConfigEntry[VemerCoordinator]


class VemerCoordinator(DataUpdateCoordinator[dict[int, Json]]):
    """Stato di tutti i termostati dell'account, per id."""

    config_entry: VemerConfigEntry

    def __init__(
        self, hass: HomeAssistant, entry: VemerConfigEntry, client: VemerClient
    ) -> None:
        """Collega il client all'aggiornamento periodico."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=SCAN_INTERVAL,
        )
        self.client = client
        self.devices: dict[int, str] = {}
        self._paused_until: datetime | None = None

    def resume(self) -> None:
        """Termina la pausa: un comando ha riaperto la sessione."""
        self._paused_until = None

    async def _async_setup(self) -> None:
        try:
            self.devices = await self.client.get_devices()
        except VemerAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except VemerError as err:
            raise UpdateFailed(str(err)) from err

    async def _async_update_data(self) -> dict[int, Json]:
        """Legge i termostati, lasciando la sessione all'app se è in uso."""
        now = dt_util.utcnow()
        if self._paused_until and now < self._paused_until:
            return self.data
        try:
            # Ogni login scollega l'app: rientra solo all'avvio o a pausa finita.
            relogin = self.data is None or self._paused_until is not None
            statuses = await self._read_all(relogin=relogin)
        except VemerSessionLostError:
            _LOGGER.info("App Vemer in uso: letture sospese per %s", APP_PAUSE)
            self._paused_until = now + APP_PAUSE
            return self.data
        self._paused_until = None
        return statuses

    async def _read_all(self, *, relogin: bool) -> dict[int, Json]:
        statuses: dict[int, Json] = {}
        for device_id in self.devices:
            try:
                statuses[device_id] = await self.client.get_status(
                    device_id, relogin=relogin
                )
            except VemerSessionLostError:
                raise
            except VemerAuthError as err:
                raise ConfigEntryAuthFailed(str(err)) from err
            except VemerConnectionError as err:
                raise UpdateFailed(str(err)) from err
            except VemerError as err:
                _LOGGER.warning("Termostato %s non leggibile: %s", device_id, err)
        return statuses
