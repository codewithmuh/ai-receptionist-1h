"""The only source of "now", so tests can freeze it."""

import os
from datetime import datetime
from zoneinfo import ZoneInfo


def tz() -> ZoneInfo:
    # CLINIC_TIMEZONE comes from .env (SPEC: "Times are in CLINIC_TIMEZONE")
    return ZoneInfo(os.environ.get("CLINIC_TIMEZONE", "UTC"))


def now() -> datetime:
    return datetime.now(tz())
