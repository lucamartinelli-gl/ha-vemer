#!/usr/bin/env python3
"""Legge lo stato dei termostati Vemer. Non invia nessun comando.

Uso: python3 tools/leggi_stato.py
"""

import getpass
import json
import urllib.request

BASE_URL = "https://ws.vemer.it"
INVALID_SESSION = 11
# Solo questi campi vengono stampati: token, nomi e identificativi restano nascosti.
SAFE_FIELDS = {
    "StatusCode",
    "DeviceType",
    "appOnlyControl",
    "cdStatoMithos",
    "cdStatoMithosPrecedente",
    "cdStatoPrecedenteUser",
    "cdStatoUser",
    "defrmwVersion",
    "dtScadenzaManuale",
    "flCaldaiaON",
    "flFunzionamentoLocale",
    "flFunzionamentoLocaleMithos",
    "flFunzionamentoLocaleUser",
    "flOnline",
    "flRefrigeratoreON",
    "flRitardoComunicazione",
    "flSummer",
    "flSummerMithos",
    "flSummerUser",
    "idProgramma",
    "idUltimoProgrammaSummer",
    "idUltimoProgrammaWinter",
    "isLocalMode",
    "vlMaxRitardoComunicazione",
    "vlMinScadenzaManuale",
    "vlMinutiManuale",
    "vlRitardoComunicazione",
    "vlTInterna",
    "vlTManualeMithos",
    "vlTManualeUser",
    "vlTSetPoint",
    "vlTSetPointMithos",
    "vlTSetPointUser",
    "vlUltimaTManuale",
}
STEPS = (
    "così com'è adesso",
    "in AUTOMATICO (programma), impostato dall'app",
    "in MANUALE senza scadenza, impostato dall'app",
    "SPENTO, impostato dall'app",
    "con la temperatura cambiata dal PANNELLO del termostato",
)


def post(path, payload):
    request = urllib.request.Request(
        f"{BASE_URL}/{path}",
        json.dumps(payload).encode(),
        {"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def safe(reply):
    return {key: value for key, value in reply.items() if key in SAFE_FIELDS}


class Session:
    """Sessione Vemer, ricreata quando un altro login la invalida."""

    def __init__(self, user, password):
        self._credentials = {"User": user, "Password": password}
        self._login()

    def _login(self):
        reply = post("User/Login", self._credentials)
        if reply.get("StatusCode") != 0 or not reply.get("tokenGUID"):
            raise SystemExit(f"Login rifiutato: codice {reply.get('StatusCode')}")
        self._auth = {key: reply[key] for key in ("idUtente", "tokenGUID")}

    def read(self, operation, **params):
        reply = post(f"Mithos/{operation}", {**self._auth, **params})
        if reply.get("StatusCode") == INVALID_SESSION:
            print("Sessione persa: rifaccio il login (l'app verrà scollegata).")
            self._login()
            reply = post(f"Mithos/{operation}", {**self._auth, **params})
        return reply


def show(session, devices):
    for number, device in enumerate(devices, 1):
        for operation in ("GetStatus", "GetMithosSettings"):
            reply = session.read(operation, idMithos=device["Id"])
            print(f"Termostato {number}, {operation}:")
            print(json.dumps(safe(reply), indent=2, sort_keys=True))


def main():
    user = input("Email Vemer: ").strip()
    session = Session(user, getpass.getpass())
    groups = session.read("GetMithosListV3").get("List") or []
    devices = [device for group in groups for device in group.get("List") or []]
    print(f"Termostati trovati: {len(devices)}")
    for device in devices:
        print(json.dumps(safe(device), sort_keys=True))

    for step in STEPS:
        answer = input(f"\nMetti il termostato {step}. Invio = leggi, s = salta: ")
        if answer.strip().lower() == "s":
            continue
        print(f"=== {step} ===")
        show(session, devices)
    print("\nFatto.")


if __name__ == "__main__":
    main()
