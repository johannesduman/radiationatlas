"""
Time limit after which the last reading of a station counts as outdated.

Measured on 2026-12-25 (3 days of operation, median per source): shortly before
the next fetch, values from hourly sources are at most 3.2 hours old.
Six hours leave room for one missed fetch. The EPA is only
fetched every six hours and gets three times that.
"""

from datetime import datetime, timedelta

FRIST_STANDARD = timedelta(hours=6)
FRIST_JE_QUELLE = {"epa_radnet": timedelta(hours=18)}


def frist(source_id: str) -> timedelta:
    return FRIST_JE_QUELLE.get(source_id, FRIST_STANDARD)


def ist_veraltet(source_id: str, zeit: datetime, jetzt: datetime) -> bool:
    return jetzt - zeit > frist(source_id)
