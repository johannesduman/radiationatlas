"""
StationResolver — ordnet Adapter-Stationen DB-IDs zu.

Schnittpunkt zwischen Adapter und DB (Adapter liefern station_id=None). Pro Quelle ist
eine Station ueber (source_id, name) eindeutig (UniqueConstraint
uq_stations_source_name). Der Resolver upserted Stationen und gibt eine
station_key -> id Map zurueck, die BaseAdapter.run() in die Messungen traegt.

Pattern: Interface (Protocol) + InMemory-Implementierung fuer Tests +
DbStationResolver (echtes PostGIS-Upsert). Cross-Quelle-Dedup
(duplicate_links) liegt in duplicate.py.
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
    """True wenn lat/lon im WGS84-Bereich liegen (PostGIS-CHECK-konform)."""
    return -90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0


class StationResolver(Protocol):
    """
    Interface zum Upserten von Stationen pro Quelle.

    upsert_all liefert eine Map station_key -> int-ID. Adapter fuellen damit
    MeasurementCreate.station_id.
    """

    def upsert_all(
        self, source_id: str, stations: List[StationCreate]
    ) -> Dict[str, int]:
        """
        Upserted alle Stationen einer Quelle.

        Vorhandene Stationen (gleicher source_id + station_key) behalten ihre
        ID; neue bekommen eine frische ID. Gibt station_key -> id zurueck.
        """
        ...


class InMemoryStationResolver:
    """
    Test-Implementierung ohne DB. Haelt (source_id, station_key) -> id vor.

    IDs sind fortlaufend ab 1. Gleiche Station bei wiederholtem upsert_all
    behaltet ihre ID (idempotent).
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
    Echt-Implementierung gegen PostGIS.

    Upsertet Stationen via ON CONFLICT auf den UniqueConstraint
    uq_stations_source_name (source_id, name) und laedt die echte ID per
    RETURNING. Die geo-Spalte wird aus lat/lon als
    ``ST_GeogFromText('SRID=4326;POINT(lon lat)')`` gesetzt.

    Transaktionsverhalten: upsert_all fuehrt keine eigenen commits aus —
    die Stationen werden in der uebergebenen Session angelegt/aktualisiert
    und die IDs stehen sofort (postgres RETURNING) fuer nachfolgende
    Messungen in derselben Transaktion zur Verfuegung. Der Aufrufer
    (Scheduler/Persister) committed die Transaktion am Ende des Laufs.

    Dedup: wie InMemoryStationResolver wird vor dem Schreiben pro
    station_key (Fallback: name) dedupliziert, damit wiederholte Stationen
    in einem Lauf nicht zu doppelten Zeilen fuehren.
    """

    def __init__(self, session: Session) -> None:
        self._session = session

    def upsert_all(
        self, source_id: str, stations: List[StationCreate]
    ) -> Dict[str, int]:
        # Leerer Eingang → keine DB-Beruehrung (auch ohne PostGIS sicher).
        if not stations:
            return {}

        # Nach station_key (Fallback name) deduplizieren — erste Vorkunft
        # gewinnt, analog zu InMemoryStationResolver.
        seen: Dict[str, StationCreate] = {}
        for st in stations:
            key = st.station_key or st.name
            if key not in seen:
                seen[key] = st

        key2id: Dict[str, int] = {}
        for key, st in seen.items():
            # Guard: Stationen mit Koordinaten ausserhalb des WGS84-Bereichs
            # ueberspringen (einzelne Quellen liefern z.T. projizierte oder
            # fehlerhafte Werte). Sie werden nicht persistiert; ihre Messungen
            # bekommen keine station_id und werden vom Persister uebersprungen.
            # So bricht eine kaputte Station nicht den gesamten Lauf.
            if not _koordinaten_gueltig(st.lat, st.lon):
                logger.warning(
                    "Station %r (%s): Koordinaten ausserhalb WGS84 "
                    "(lat=%s lon=%s) — uebersprungen.",
                    st.name, source_id, st.lat, st.lon,
                )
                continue
            # Geographie aus lon/lat: POINT(lon lat) — Reihenfolge X=lon, Y=lat.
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
