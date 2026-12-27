"""
Pydantic schemas for the compact map datasets.

The map needs only a few fields per station. Rows instead of objects save
the field names in each of the ~2000 stations; `felder` states the order.
"""

from pydantic import BaseModel

# Order of the values in each station row (contract with the frontend:
# frontend/src/karte/daten.ts).
KARTE_FELDER = [
    "id",
    "lon",
    "lat",
    "name",
    "source_id",
    "zeit",          # Measurement time, Unix seconds (UTC)
    "wert",          # µSv/h, or the count rate if cpm=1; also set when status=2 (> 50 µSv/h)
    "cpm",           # 1 = CPM, 0 = µSv/h
    "bestaetigt",    # 1 = official/confirmed, 0 = citizen reading
    "median_30d",
    "n_werte",
    "einstufung",
    "status",        # 0 = current, 1 = outdated, 2 = unusual value (> 50 µSv/h, check manually)
]

KarteZeile = tuple[
    int, float, float, str, str, int, float | None, int, int, float | None, int, str, int
]


class KarteStationen(BaseModel):
    """All stations with a valid or to-be-checked value from the last 30 days."""

    felder: list[str] = KARTE_FELDER
    stationen: list[KarteZeile]


class KarteVerlauf(BaseModel):
    """Daily medians of the last 30 UTC days. Days without a measurement are null."""

    start: str  # first day, YYYY-MM-DD (UTC)
    tage: int
    werte: dict[int, list[float | None]]
