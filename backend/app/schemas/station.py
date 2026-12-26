"""
Pydantic-Schemas fuer Stationen.

- StationCreate: vom Adapter gefuellt (extract_stations), an StationResolver
  uebergeben.
- StationRead: von der API zurueckgegeben (aus ORM-Station).

Persistenz (geo-Spalte, DB-Write) liegt in ``app.schemas.converters``.
"""

from typing import Optional

from pydantic import BaseModel


class StationCreate(BaseModel):
    """
    Eine Station, wie ein Adapter sie aus der Quelldaten extrahiert.

    Attribute:
        source_id: Kuerzel der Quelle (z. B. 'bfs_odl').
        name: Anzeigename der Station.
        lat: Breitengrad (WGS84, EPSG:4326).
        lon: Laengengrad (WGS84, EPSG:4326).
        hoehe: Hoehe ueber NN in Metern (optional).
        station_key: Matching-Schluessel fuer den Resolver. Default ist
            ``name``. Bei fehlendem Namen (z. B. STUK nur mit Koordinaten)
            kann ein Koordinaten-String verwendet werden.
    """

    source_id: str
    name: str
    lat: float
    lon: float
    hoehe: Optional[float] = None
    station_key: Optional[str] = None
    # Stationstyp und Bestätigungsstatus.
    station_typ: str = "unbekannt"
    bestaetigt: bool = True


class StationRead(BaseModel):
    id: int
    source_id: str
    name: str
    lat: float
    lon: float
    hoehe: Optional[float] = None
    aktiv: bool
    erste_messung: Optional[str] = None
    letzte_messung: Optional[str] = None
    station_typ: Optional[str] = None
    bestaetigt: Optional[bool] = None

    model_config = {"from_attributes": True}
