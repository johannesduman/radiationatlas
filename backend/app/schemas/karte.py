"""
Pydantic-Schemas fuer die kompakten Kartendatensaetze.

Die Karte braucht je Station nur wenige Felder. Zeilen statt Objekte sparen
die Feldnamen in jeder der ~2000 Stationen; `felder` nennt die Reihenfolge.
"""

from pydantic import BaseModel

# Reihenfolge der Werte in jeder Stationszeile (Vertrag mit dem Frontend:
# frontend/src/karte/daten.ts).
KARTE_FELDER = [
    "id",
    "lon",
    "lat",
    "name",
    "source_id",
    "zeit",          # Messzeit, Unix-Sekunden (UTC)
    "wert",          # µSv/h, bei cpm=1 die Zaehlrate; auch bei status=2 gesetzt (> 50 µSv/h)
    "cpm",           # 1 = CPM, 0 = µSv/h
    "bestaetigt",    # 1 = amtlich/bestaetigt, 0 = Buergerwert
    "median_30d",
    "n_werte",
    "einstufung",
    "status",        # 0 = aktuell, 1 = veraltet, 2 = ungewoehnlicher Wert (> 50 µSv/h, manuell pruefen)
]

KarteZeile = tuple[
    int, float, float, str, str, int, float | None, int, int, float | None, int, str, int
]


class KarteStationen(BaseModel):
    """Alle Stationen mit gueltigem oder zu pruefendem Wert der letzten 30 Tage."""

    felder: list[str] = KARTE_FELDER
    stationen: list[KarteZeile]


class KarteVerlauf(BaseModel):
    """Tagesmediane der letzten 30 UTC-Tage. Tage ohne Messung sind null."""

    start: str  # erster Tag, YYYY-MM-DD (UTC)
    tage: int
    werte: dict[int, list[float | None]]
