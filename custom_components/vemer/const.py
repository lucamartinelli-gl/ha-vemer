"""Costanti dell'integrazione Vemer."""

from datetime import timedelta
from enum import IntEnum

DOMAIN = "vemer"
BASE_URL = "https://ws.vemer.it"
REQUEST_TIMEOUT = 30
SCAN_INTERVAL = timedelta(seconds=60)
APP_PAUSE = timedelta(minutes=15)

STATUS_OK = 0
STATUS_INVALID_SESSION = 11


class Mode(IntEnum):
    """Valori di cdStato*."""

    PROGRAM = 1
    MANUAL = 2
    OFF = 3
