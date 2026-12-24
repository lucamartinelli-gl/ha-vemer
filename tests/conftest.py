"""API Vemer simulata."""

import re

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import (
    AiohttpClientMockResponse,
)

# Va importato prima che la libreria di test aggiunga la sua cartella omonima.
import custom_components  # noqa: F401

USER = "test@example.com"
PASSWORD = "test-password"

STATUS = {
    "StatusCode": 0,
    "cdStatoMithos": 1,
    "cdStatoUser": 1,
    "defrmwVersion": "1.0",
    "flCaldaiaON": True,
    "flRefrigeratoreON": False,
    "flFunzionamentoLocaleMithos": False,
    "flRitardoComunicazione": False,
    "flSummerMithos": False,
    "flSummerUser": False,
    "idProgramma": 5,
    "idUltimoProgrammaSummer": 8,
    "idUltimoProgrammaWinter": 7,
    "vlTInterna": 19.4,
    "vlTManualeMithos": 18.0,
    "vlTManualeUser": 21.0,
    "vlTSetPointMithos": 20.0,
    "vlTSetPointUser": 20.0,
}


class FakeVemer:
    def __init__(self):
        self.calls = []
        self.logins = 0
        self.login_code = 0
        self.http_status = 200
        self.errors = {}
        self.statuses = {1: dict(STATUS)}

    @property
    def token(self):
        return f"token-{self.logins}"

    def expire(self):
        self.logins += 1

    def sent(self, name):
        return [data for call, data in self.calls if call == name]

    async def handle(self, method, url, data):
        name = url.path.rsplit("/", 1)[-1]
        self.calls.append((name, data))
        return AiohttpClientMockResponse(
            method, url, status=self.http_status, json=self.reply(name, data)
        )

    def reply(self, name, data):
        if name == "Login":
            if self.login_code or data["Password"] != PASSWORD:
                return {"StatusCode": self.login_code or 1, "tokenGUID": None}
            self.logins += 1
            return {"StatusCode": 0, "idUtente": 42, "tokenGUID": self.token}
        if data["tokenGUID"] != self.token:
            return {"StatusCode": 11}
        if name == "GetMithosListV3":
            devices = [{"Id": i, "deDescrizione": f"Casa {i}"} for i in self.statuses]
            return {"StatusCode": 0, "List": [{"Id": 0, "List": devices}]}
        if code := self.errors.get((name, data["idMithos"])):
            return {"StatusCode": code}
        if name == "GetStatus":
            return self.statuses[data["idMithos"]]
        return {"StatusCode": 0}


@pytest.fixture(autouse=True)
def _custom_integrations(enable_custom_integrations):
    """Carica custom_components."""


@pytest.fixture
def vemer(aioclient_mock):
    fake = FakeVemer()
    aioclient_mock.post(re.compile(r"^https://ws\.vemer\.it/"), side_effect=fake.handle)
    return fake


@pytest.fixture
def entry(hass):
    entry = MockConfigEntry(
        domain="vemer",
        unique_id="42",
        title=USER,
        data={"username": USER, "password": PASSWORD},
    )
    entry.add_to_hass(hass)
    return entry
