"""Entità clima dei cronotermostati Vemer."""

from collections.abc import Awaitable, Callable
from typing import Any

from homeassistant.components.climate import ClimateEntity
from homeassistant.components.climate.const import (
    ATTR_HVAC_MODE,
    ClimateEntityFeature,
    HVACAction,
    HVACMode,
)
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api import Json
from .const import DOMAIN, Mode
from .coordinator import VemerConfigEntry, VemerCoordinator

# I comandi passano già uno alla volta dal client.
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: VemerConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Crea un'entità per termostato."""
    coordinator = entry.runtime_data
    async_add_entities(
        VemerClimate(coordinator, device_id, name)
        for device_id, name in coordinator.devices.items()
    )


class VemerClimate(CoordinatorEntity[VemerCoordinator], ClimateEntity):
    """Un cronotermostato."""

    _attr_has_entity_name = True
    _attr_name = None
    _attr_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_target_temperature_step = 0.5
    _attr_min_temp = 5
    _attr_max_temp = 35
    _attr_supported_features = (
        ClimateEntityFeature.TARGET_TEMPERATURE
        | ClimateEntityFeature.TURN_ON
        | ClimateEntityFeature.TURN_OFF
    )

    def __init__(
        self, coordinator: VemerCoordinator, device_id: int, name: str
    ) -> None:
        """Associa l'entità al termostato."""
        super().__init__(coordinator)
        self._device_id = device_id
        self._attr_unique_id = str(device_id)
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, str(device_id))}, manufacturer="Vemer", name=name
        )

    @property
    def _status(self) -> Json:
        return self.coordinator.data.get(self._device_id, {})

    @property
    def _manual_mode(self) -> HVACMode:
        return HVACMode.COOL if self._status.get("flSummerUser") else HVACMode.HEAT

    @property
    def available(self) -> bool:
        """Falso se il cloud non risponde o non sente il termostato."""
        return (
            super().available
            and bool(self._status)
            and not self._status.get("flRitardoComunicazione")
        )

    @property
    def hvac_modes(self) -> list[HVACMode]:
        """Il manuale segue la stagione impostata sul termostato."""
        return [HVACMode.OFF, HVACMode.AUTO, self._manual_mode]

    @property
    def hvac_mode(self) -> HVACMode | None:
        """Modalità attuale; None se il codice non è noto."""
        match self._status.get("cdStatoUser"):
            case Mode.PROGRAM:
                return HVACMode.AUTO
            case Mode.MANUAL:
                return self._manual_mode
            case Mode.OFF:
                return HVACMode.OFF
            case _:
                return None

    @property
    def hvac_action(self) -> HVACAction:
        """Cosa sta facendo l'impianto."""
        if self._status.get("flCaldaiaON"):
            return HVACAction.HEATING
        if self._status.get("flRefrigeratoreON"):
            return HVACAction.COOLING
        return HVACAction.OFF if self.hvac_mode == HVACMode.OFF else HVACAction.IDLE

    @property
    def current_temperature(self) -> float | None:
        """Temperatura ambiente."""
        return self._status.get("vlTInterna")

    @property
    def target_temperature(self) -> float | None:
        """Temperatura richiesta, o quella che il programma sta applicando."""
        status = self._status
        running_program = (
            status.get("cdStatoUser") == status.get("cdStatoMithos") == Mode.PROGRAM
        )
        setpoint: float | None = status.get(
            "vlTSetPointMithos" if running_program else "vlTSetPointUser"
        )
        return setpoint

    @property
    def _manual_temperature(self) -> float | None:
        temperature: float | None = self._status.get("vlTManualeUser")
        return temperature

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        """Cambia modalità."""
        client = self.coordinator.client
        if hvac_mode == HVACMode.OFF:
            await self._send(client.turn_off)
        elif hvac_mode == HVACMode.AUTO:
            await self._send(client.set_program, self._last_program())
        else:
            if self._manual_temperature is None:
                raise HomeAssistantError("Temperatura manuale non disponibile")
            await self._send(client.set_manual, self._manual_temperature)

    async def async_set_temperature(self, **kwargs: Any) -> None:
        """Passa in manuale alla temperatura richiesta."""
        hvac_mode = kwargs.get(ATTR_HVAC_MODE)
        if hvac_mode in (HVACMode.OFF, HVACMode.AUTO):
            # Spento e programma non accettano una temperatura.
            await self.async_set_hvac_mode(hvac_mode)
            return
        await self._send(self.coordinator.client.set_manual, kwargs[ATTR_TEMPERATURE])

    async def async_turn_on(self) -> None:
        """Riaccende seguendo il programma."""
        await self.async_set_hvac_mode(HVACMode.AUTO)

    async def async_turn_off(self) -> None:
        """Spegne."""
        await self.async_set_hvac_mode(HVACMode.OFF)

    async def _send(self, command: Callable[..., Awaitable[None]], *args: Any) -> None:
        # Dopo una modifica dal pannello il termostato ignora il cloud finché bloccato.
        # Rilegge lo stato: quello in memoria può essere vecchio di 15 minuti.
        client = self.coordinator.client
        status = await client.get_status(self._device_id)
        self.coordinator.resume()
        if status.get("flFunzionamentoLocaleUser"):
            await client.unlock(self._device_id)
        await command(self._device_id, *args)
        await self.coordinator.async_request_refresh()

    def _last_program(self) -> int:
        season = "Summer" if self._status.get("flSummerUser") else "Winter"
        program = self._status.get(f"idUltimoProgramma{season}")
        if not program:
            raise HomeAssistantError(
                "Nessun programma per questa stagione: sceglilo prima dall'app Vemer"
            )
        return int(program)
