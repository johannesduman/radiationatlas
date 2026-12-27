"""
StationResolver — maps adapter stations to DB IDs.

Interface point between adapter and DB (adapters return station_id=None).
Within a source, a station is unique by (source_id, name) (UniqueConstraint
uq_stations_source_name). The resolver upserts stations and returns a
station_key -> id map, which BaseAdapter.run() writes into the measurements.

Pattern: interface (Protocol) + in-memory implementation for tests +
DbStationResolver (real PostGIS upsert). Cross-source dedup
(duplicate_links) lives in duplicate.py.
"""

from typing import Dict, List, Optional, Protocol, Tuple

import logging
from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.models.station import Station
from app.schemas.station import StationCreate

logger = logging.getLogger(__name__)


def _koordinaten_gueltig(lat: float, lon: float) -> bool:
    """True if lat/lon are within the WGS84 range (conforms to the PostGIS CHECK)."""
    return -90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0


class StationResolver(Protocol):
    """
    Interface for upserting stations per source.

    upsert_all returns a map station_key -> int ID. Adapters use it to fill
    MeasurementCreate.station_id.
    """

    def upsert_all(
        self, source_id: str, stations: List[StationCreate]
    ) -> Dict[str, int]:
        """
        Upserts all stations of a source.

        Existing stations (same source_id + station_key) keep their
        ID; new ones get a fresh ID. Returns station_key -> id.
        """
        ...


class InMemoryStationResolver:
    """
    Test implementation without a DB. Holds (source_id, station_key) -> id.

    IDs are sequential starting at 1. The same station keeps its ID on
    repeated upsert_all calls (idempotent).
    """

    def __init__(self) -> None:
        self._next_id: int = 1
        self._cache: Dict[Tuple[str, str], int] = {}

    def upsert_all(
        self, source_id: str, stations: List[StationCreate]
    ) -> Dict[str, int]:
        key2id: Dict[str, int] = {}
        for st in stations:
            key = st.station_key or st.name
            cache_key = (source_id, key)
            if cache_key not in self._cache:
                self._cache[cache_key] = self._next_id
                self._next_id += 1
            key2id[key] = self._cache[cache_key]
        return key2id


class DbStationResolver:
    """
    Real implementation against PostGIS.

    Upserts stations via ON CONFLICT on the UniqueConstraint
    uq_stations_source_name (source_id, name) and loads the real ID via
    RETURNING. The geo column is set from lat/lon as
    ``ST_GeogFromText('SRID=4326;POINT(lon lat)')``.

    Transaction behavior: upsert_all does not perform any commits of its own —
    the stations are created/updated in the session passed in
    and the IDs are immediately available (postgres RETURNING) for subsequent
    measurements in the same transaction. The caller
    (scheduler/persister) commits the transaction at the end of the run.

    Dedup: like InMemoryStationResolver, entries are deduplicated by
    station_key (fallback: name) before writing, so that repeated stations
    in one run do not lead to duplicate rows.
    """

    def __init__(self, session: Session) -> None:
        self._session = session

    def upsert_all(
        self, source_id: str, stations: List[StationCreate]
    ) -> Dict[str, int]:
        # Empty input → DB is not touched (safe even without PostGIS).
        if not stations:
            return {}

        # Deduplicate by station_key (fallback name) — first occurrence
        # wins, analogous to InMemoryStationResolver.
        seen: Dict[str, StationCreate] = {}
        for st in stations:
            key = st.station_key or st.name
            if key not in seen:
                seen[key] = st

        key2id: Dict[str, int] = {}
        for key, st in seen.items():
            # Guard: skip stations with coordinates outside the WGS84 range
            # (some sources occasionally deliver projected or
            # faulty values). They are not persisted; their measurements
            # get no station_id and are skipped by the persister.
            # This way one broken station does not abort the entire run.
            if not _koordinaten_gueltig(st.lat, st.lon):
                logger.warning(
                    "Station %r (%s): Koordinaten ausserhalb WGS84 "
                    "(lat=%s lon=%s) — uebersprungen.",
                    st.name, source_id, st.lat, st.lon,
                )
                continue
            # Geography from lon/lat: POINT(lon lat) — order X=lon, Y=lat.
            geo_expr = func.ST_GeogFromText(
                f"SRID=4326;POINT({st.lon} {st.lat})"
            )
            stmt = (
                pg_insert(Station)
                .values(
                    source_id=source_id,
                    name=st.name,
                    lat=st.lat,
                    lon=st.lon,
                    geo=geo_expr,
                    hoehe=st.hoehe,
                    station_typ=st.station_typ,
                    bestaetigt=st.bestaetigt,
                )
                .on_conflict_do_update(
                    constraint="uq_stations_source_name",
                    set_={
                        "lat": st.lat,
                        "lon": st.lon,
                        "geo": geo_expr,
                        "hoehe": st.hoehe,
                        "station_typ": st.station_typ,
                        "bestaetigt": st.bestaetigt,
                    },
                )
                .returning(Station.id)
            )
            result = self._session.execute(stmt)
            row = result.first()
            if row is not None:
                key2id[key] = int(row[0])
        return key2id
