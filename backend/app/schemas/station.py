"""
Pydantic schemas for stations.

- StationCreate: filled by the adapter (extract_stations), passed to
  StationResolver.
- StationRead: returned by the API (from the ORM Station).

Persistence (geo column, DB write) lives in ``app.ingest.station_resolver``.
"""

from typing import Optional

from pydantic import BaseModel


class StationCreate(BaseModel):
    """
    A station as extracted from the source data by an adapter.

    Attributes:
        source_id: Short code of the source (e.g. 'bfs_odl').
        name: Display name of the station.
        lat: Latitude (WGS84, EPSG:4326).
        lon: Longitude (WGS84, EPSG:4326).
        hoehe: Elevation above sea level in meters (optional).
        station_key: Matching key for the resolver. Default is
            ``name``. If the name is missing (e.g. STUK with coordinates only),
            a coordinate string can be used.
    """

    source_id: str
    name: str
    lat: float
    lon: float
    hoehe: Optional[float] = None
    station_key: Optional[str] = None
    # Station type and confirmation status.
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
