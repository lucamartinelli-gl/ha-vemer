"""Client dell'API cloud Vemer."""

import asyncio
from typing import Any

from aiohttp import ClientError, ClientSession, ClientTimeout
from homeassistant.exceptions import HomeAssistantError

from .const import (
    BASE_URL,
    REQUEST_TIMEOUT,
    STATUS_INVALID_SESSION,
    STATUS_OK,
    Mode,
)

type Json = dict[str, Any]


class VemerError(HomeAssistantError):
    """L'API ha rifiutato la richiesta."""


class VemerAuthError(VemerError):
    """Credenziali rifiutate."""


class VemerSessionLostError(VemerError):
    """Un altro login, di solito l'app, ha chiuso la sessione."""


class VemerConnectionError(VemerError):
    """API non raggiungibile o risposta illeggibile."""


class VemerClient:
    """Sessione autenticata verso l'API Vemer."""

    def __init__(self, session: ClientSession, username: str, password: str) -> None:
        """Prepara il client senza contattare il server."""
        self._session = session
        self._credentials = {"User": username, "Password": password}
        self._auth: Json = {}
        # Un login può invalidare il token precedente: una richiesta alla volta.
        self._lock = asyncio.Lock()

    async def login(self) -> int:
        """Apre la sessione e restituisce l'id dell'utente."""
        async with self._lock:
            return await self._login()

    async def get_devices(self) -> dict[int, str]:
        """Restituisce i termostati dell'account: id -> nome."""
        reply = await self._call("GetMithosListV3")
        return {
            device["Id"]: device.get("deDescrizione") or f"Vemer {device['Id']}"
            for group in reply.get("List") or []
            for device in group.get("List") or []
        }

    async def get_status(self, device_id: int, *, relogin: bool = True) -> Json:
        """Legge lo stato di un termostato."""
        return await self._call("GetStatus", relogin=relogin, idMithos=device_id)

    async def unlock(self, device_id: int) -> None:
        """Annulla la modifica fatta dal pannello."""
        await self._call("Unlock", idMithos=device_id)

    async def turn_off(self, device_id: int) -> None:
        """Spegne il termostato."""
        await self._call("SetMithosOff", idMithos=device_id)

    async def set_program(self, device_id: int, program_id: int) -> None:
        """Avvia un programma settimanale."""
        await self._call(
            "SetMode",
            idMithos=device_id,
            cdStatoMithos=Mode.PROGRAM,
            idProgramma=program_id,
        )

    async def set_manual(self, device_id: int, temperature: float) -> None:
        """Imposta una temperatura manuale senza scadenza."""
        await self._call(
            "SetMode",
            idMithos=device_id,
            cdStatoMithos=Mode.MANUAL,
            vlTManuale=temperature,
        )

    async def _login(self) -> int:
        reply = await self._post("User/Login", self._credentials)
        # shortcut: ogni codice diverso da 0 vale "credenziali rifiutate",
        # da distinguere quando si conoscono i codici di User/Login.
        if reply.get("StatusCode") != STATUS_OK or not reply.get("tokenGUID"):
            raise VemerAuthError(f"Login rifiutato: codice {reply.get('StatusCode')}")
        self._auth = {"idUtente": reply["idUtente"], "tokenGUID": reply["tokenGUID"]}
        return int(reply["idUtente"])

    async def _call(
        self, operation: str, *, relogin: bool = True, **params: Any
    ) -> Json:
        path = f"Mithos/{operation}"
        async with self._lock:
            if not self._auth:
                await self._login()
            reply = await self._post(path, self._auth | params)
            if reply.get("StatusCode") == STATUS_INVALID_SESSION:
                if not relogin:
                    raise VemerSessionLostError("Sessione chiusa da un altro login")
                await self._login()
                reply = await self._post(path, self._auth | params)
        if reply.get("StatusCode") != STATUS_OK:
            raise VemerError(f"{operation} rifiutato: codice {reply.get('StatusCode')}")
        return reply

    async def _post(self, path: str, payload: Json) -> Json:
        try:
            async with self._session.post(
                f"{BASE_URL}/{path}",
                json=payload,
                timeout=ClientTimeout(total=REQUEST_TIMEOUT),
            ) as response:
                response.raise_for_status()
                reply = await response.json(content_type=None)
        except (ClientError, TimeoutError, ValueError) as err:
            raise VemerConnectionError(f"{path} non raggiungibile: {err}") from err
        if not isinstance(reply, dict):
            raise VemerConnectionError(f"{path}: risposta inattesa")
        return reply
