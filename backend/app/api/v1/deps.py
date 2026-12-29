"""
Dependency injection for API v1.

Defines a repository interface, a concrete DbRepository implementation
( SQLAlchemy ) and an InMemoryRepository implementation for tests.

The FastAPI dependency `get_repository` returns DbRepository in production
and can be replaced in tests via `app.dependency_overrides`.
"""

import threading
import time
from abc import ABC, abstractmethod
from datetime import datetime, timedelta, timezone
from statistics import median
from typing import Callable, Optional

from fastapi import Depends
from sqlalchemy.orm import Session

from app.db import get_db
from app.schemas.source import SourceRead
from app.schemas.station import StationRead, StationCreate
from app.schemas.measurement import MeasurementRead, MeasurementCreate
from app.schemas.baseline import BaselineRead
from app.schemas.classification import ClassificationRead
from app.schemas.duplicate import DuplicateLinkRead
from app.schemas.karte import KarteStationen, KarteVerlauf

# Only these flags mark usable radiation values. "stale" stays
# out: it includes, among others, Safecast rows with temperature or particulate matter.
KARTE_FLAGS = ("raw_ok", "converted_from_nSvh", "converted_from_nGyh", "cpm_relative")
KARTE_TAGE = 30
# Status of a station on the map (field "status" in schemas/karte.py).
KARTE_AKTUELL, KARTE_VERALTET, KARTE_IN_PRUEFUNG = 0, 1, 2
# Extreme values (> 50 µSv/h) appear with value and warning, but without baseline/color.
KARTE_PRUEF_FLAG = "rejected_outlier"


# Valid quality flags for "latest reading per station" and the
# baseline calculation (median/MAD). Everything else (stale, rejected_*)
# is never a display value: rejected_future_ts was missing before, stale let
# unrelated quantities (temperature/PM10) through as the "latest value"
# (fix 2026-12-24). Raw data endpoints (list_measurements)
# deliberately filter only rejected_future_ts and show all flags.
GUELTIGE_LEZTE_FLAGS = (
    "raw_ok",
    "converted_from_nSvh",
    "converted_from_nGyh",
    "cpm_relative",
)
# SQL literal of the same tuple (for the raw SQL CTEs).
GUELTIGE_LEZTE_FLAGS_SQL = "('" + "','".join(GUELTIGE_LEZTE_FLAGS) + "')"


def _latest_sql(station_ref: str, spalten: str) -> str:
    """Latest valid measurement of a station, for CROSS JOIN LATERAL.

    Reads only the start of idx_measurements_station_zeit per station.
    DISTINCT ON over the whole table took ~3 s with the EPA history.
    """
    return (
        f"SELECT {spalten} FROM measurements m "
        f"WHERE m.station_id = {station_ref} "
        f"AND m.qualitaetsflag IN {GUELTIGE_LEZTE_FLAGS_SQL} "
        "ORDER BY m.zeitstempel DESC, m.id DESC LIMIT 1"
    )


# ── Interface ────────────────────────────────────────────────────────────────

class Repository(ABC):
    """Abstract repository interface. Methods return Pydantic schemas."""

    @abstractmethod
    def list_sources(self) -> list[SourceRead]:
        ...

    @abstractmethod
    def list_stations(
        self,
        source_id: Optional[str] = None,
        aktiv: Optional[bool] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[StationRead]:
        ...

    @abstractmethod
    def get_station(self, station_id: int) -> Optional[StationRead]:
        ...

    @abstractmethod
    def list_measurements(
        self,
        station_id: Optional[int] = None,
        source_id: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[MeasurementRead]:
        ...

    @abstractmethod
    def get_baseline(self, station_id: int) -> BaselineRead:
        """Baseline (median + MAD, 30 days) of a station.

        Returns a BaselineRead with median_30d=None/n_werte=0 if there are not
        enough readings. The existence of the station itself is checked by
        the endpoint (get_station).
        """
        ...

    @abstractmethod
    def get_classification(self, station_id: int) -> ClassificationRead:
        """Classification of the most recent reading relative to the station baseline."""
        ...

    @abstractmethod
    def get_duplicates(self, station_id: int) -> list[DuplicateLinkRead]:
        """Duplicate links of a station (case 1 + 3, see ingest.duplicate)."""
        ...

    @abstractmethod
    def karte_stationen(self) -> KarteStationen:
        """Compact map dataset: latest value, median, classification per station.

        Contains stations with a valid radiation value from the last 30 days and
        those whose newest value is still under review.
        """
        ...

    @abstractmethod
    def karte_verlauf(self, station_id: Optional[int] = None) -> KarteVerlauf:
        """Daily medians of the last 30 UTC days, for all stations or one station."""
        ...


# ── DbRepository (production) ────────────────────────────────────────────────

def _dt_to_str(val) -> Optional[str]:
    """datetime → ISO string or None."""
    if val is None:
        return None
    if isinstance(val, str):
        return val
    return val.isoformat()


# Safecast devices are often located at private homes: output them only to
# about 1 km accuracy. The database keeps the exact position (duplicates, assignment).
GRUNDSTELLEN = 4
STELLEN_JE_QUELLE = {"safecast": 2}


def _koordinate(source_id: str, grad: float) -> float:
    return round(grad, STELLEN_JE_QUELLE.get(source_id, GRUNDSTELLEN))


def _station_ausgeben(s: StationRead) -> StationRead:
    """Station with rounded position, as exposed by the API."""
    return s.model_copy(
        update={"lat": _koordinate(s.source_id, s.lat), "lon": _koordinate(s.source_id, s.lon)}
    )


def _orm_source_to_read(s) -> SourceRead:
    """ORM Source → SourceRead via model_validate (from_attributes=True)."""
    return SourceRead.model_validate(s)


def _orm_station_to_read(s) -> StationRead:
    """ORM Station → StationRead. Date/time as ISO string."""
    return StationRead(
        id=s.id,
        source_id=s.source_id,
        name=s.name,
        lat=_koordinate(s.source_id, s.lat),
        lon=_koordinate(s.source_id, s.lon),
        hoehe=s.hoehe,
        aktiv=s.aktiv,
        erste_messung=_dt_to_str(s.erste_messung),
        letzte_messung=_dt_to_str(s.letzte_messung),
        station_typ=s.station_typ,
        bestaetigt=s.bestaetigt,
    )


def _orm_measurement_to_read(m) -> MeasurementRead:
    """ORM Measurement → MeasurementRead. zeitstempel (datetime) → ISO string."""
    return MeasurementRead(
        id=m.id,
        station_id=m.station_id,
        zeitstempel=_dt_to_str(m.zeitstempel),
        rohwert=m.rohwert,
        roheinheit=m.roheinheit,
        wert_usvh=m.wert_usvh,
        einheit_usvh=m.einheit_usvh,
        qualitaetsflag=m.qualitaetsflag,
        messgroesse=m.messgroesse,
        source_id=m.source_id,
        ingest_run_id=m.ingest_run_id,
        devicetype_id=m.devicetype_id,
    )


# ── Conversion helpers Read → Create (for calculations) ─────────────

def _measurement_read_to_create(m: MeasurementRead) -> MeasurementCreate:
    """MeasurementRead → MeasurementCreate (for calculate_baseline / classify).

    qualitaetsflag=None is normalized to 'raw_ok'; calculate_baseline
    filters out invalid flags anyway.
    """
    return MeasurementCreate(
        station_id=m.station_id,
        zeitstempel=m.zeitstempel,
        rohwert=m.rohwert,
        roheinheit=m.roheinheit,
        wert_usvh=m.wert_usvh,
        einheit_usvh=m.einheit_usvh or "µSv/h",
        qualitaetsflag=m.qualitaetsflag or "raw_ok",
        source_id=m.source_id,
    )


def _station_read_to_create(s: StationRead) -> StationCreate:
    """StationRead → StationCreate (for find_duplicates)."""
    return StationCreate(
        source_id=s.source_id,
        name=s.name,
        lat=s.lat,
        lon=s.lon,
        hoehe=s.hoehe,
        station_typ=s.station_typ or "unbekannt",
        bestaetigt=s.bestaetigt if s.bestaetigt is not None else True,
    )


def _baseline_create_to_read(b) -> BaselineRead:
    """BaselineCreate → BaselineRead (berechnet_am as ISO string)."""
    return BaselineRead(
        station_id=b.station_id,
        median_30d=b.median_30d,
        mad_30d=b.mad_30d,
        berechnet_am=_dt_to_str(b.berechnet_am),
        n_werte=b.n_werte,
    )


def _karte_runden(wert: float) -> float:
    """Four valid decimal places are enough for µSv/h (display: three)."""
    return round(float(wert), 4)


def _karte_zeile(
    id_, lon, lat, name, source_id, bestaetigt, zeit: Optional[datetime], cpm, wert,
    median_val, mad_val, n_werte, pruefung: Optional[tuple[datetime, bool, float]],
):
    """Station row in the order of KARTE_FELDER, incl. classification.

    ``pruefung`` is ``(zeit, cpm, wert)`` of the most recent extreme value (> 50 µSv/h).
    If it is newer than the last valid value, this value is shown with status
    ``KARTE_IN_PRUEFUNG`` (warning), but it is not classified and not
    included in the baseline.
    """
    from app.ingest.aktualitaet import ist_veraltet
    from app.ingest.classification import classify_value

    status = KARTE_AKTUELL
    if pruefung is not None and (zeit is None or pruefung[0] > zeit):
        status = KARTE_IN_PRUEFUNG
        zeit, cpm, wert = pruefung
    elif ist_veraltet(source_id, zeit, datetime.now(timezone.utc)):
        status = KARTE_VERALTET

    return (
        id_,
        _koordinate(source_id, lon),
        _koordinate(source_id, lat),
        name,
        source_id,
        int(zeit.timestamp()),
        None if wert is None else _karte_runden(wert),
        int(bool(cpm)),
        int(bestaetigt is not False),
        None if median_val is None else _karte_runden(median_val),
        n_werte or 0,
        classify_value(wert, median_val, mad_val, n_werte, id_).einstufung
        if status == KARTE_AKTUELL
        else "keine_aussage",
        status,
    )


def _verlauf_start() -> datetime:
    """Start of the first of the last 30 UTC days (today included)."""
    heute = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    return heute - timedelta(days=KARTE_TAGE - 1)


class DbRepository(Repository):
    """
    Production repository: uses the SQLAlchemy session and ORM models.

    Note: DbRepository requires PostGIS. Unit tests use
    InMemoryRepository.
    """

    def __init__(self, db: Session):
        self.db = db

    def list_sources(self) -> list[SourceRead]:
        from app.models.source import Source

        rows = self.db.query(Source).order_by(Source.id).all()
        return [_orm_source_to_read(r) for r in rows]

    def list_stations(
        self,
        source_id: Optional[str] = None,
        aktiv: Optional[bool] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[StationRead]:
        from app.models.station import Station

        q = self.db.query(Station)
        if source_id is not None:
            q = q.filter(Station.source_id == source_id)
        if aktiv is not None:
            q = q.filter(Station.aktiv == aktiv)
        rows = q.order_by(Station.id.asc()).offset(offset).limit(limit).all()
        return [_orm_station_to_read(r) for r in rows]

    def get_station(self, station_id: int) -> Optional[StationRead]:
        from app.models.station import Station

        row = self.db.query(Station).filter(Station.id == station_id).first()
        if row is None:
            return None
        return _orm_station_to_read(row)

    def list_measurements(
        self,
        station_id: Optional[int] = None,
        source_id: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[MeasurementRead]:
        from app.models.measurement import Measurement

        q = self.db.query(Measurement)
        if station_id is not None:
            q = q.filter(Measurement.station_id == station_id)
        if source_id is not None:
            q = q.filter(Measurement.source_id == source_id)
        rows = q.filter(
            Measurement.qualitaetsflag.is_distinct_from("rejected_future_ts")
        ).order_by(Measurement.zeitstempel.desc()).offset(offset).limit(limit).all()
        return [_orm_measurement_to_read(r) for r in rows]

    def get_baseline(self, station_id: int) -> BaselineRead:
        """Load the persisted baseline or calculate it live.

        First tries the stored station_baselines row. If it is missing,
        the baseline is calculated live from the station's measurements
        (calculate_baseline). This keeps the endpoint usable even without
        precalculated baselines.
        """
        from app.models.baseline import StationBaseline

        row = (
            self.db.query(StationBaseline)
            .filter(StationBaseline.station_id == station_id)
            .first()
        )
        if row is not None:
            return BaselineRead(
                station_id=row.station_id,
                median_30d=row.median_30d,
                mad_30d=row.mad_30d,
                berechnet_am=_dt_to_str(row.berechnet_am),
                n_werte=row.n_werte,
            )

        # Live calculation from measurements (fallback until the scheduler is active).
        from app.ingest.baseline import calculate_baseline

        reads = self.list_measurements(station_id=station_id, limit=1000)
        creates = [_measurement_read_to_create(m) for m in reads]
        bl = calculate_baseline(station_id, creates)
        return _baseline_create_to_read(bl)

    def get_classification(self, station_id: int) -> ClassificationRead:
        """Classification of the most recent reading against the station baseline."""
        from app.ingest.classification import classify

        reads = [
            m for m in self.list_measurements(station_id=station_id, limit=1000)
            if m.qualitaetsflag in GUELTIGE_LEZTE_FLAGS
        ]
        if not reads:
            bl = self.get_baseline(station_id)
            return ClassificationRead(
                station_id=station_id,
                einstufung="keine_aussage",
                median_30d=bl.median_30d,
                mad_30d=bl.mad_30d,
                n_werte=bl.n_werte,
            )
        # Latest measurement (list_measurements sorts by zeitstempel desc).
        latest = reads[0]
        bl = self.get_baseline(station_id)
        return classify(_measurement_read_to_create(latest), bl)

    def get_duplicates(self, station_id: int) -> list[DuplicateLinkRead]:
        """Persisted duplicate_links of the station ( both directions )."""
        from app.models.duplicate import DuplicateLink

        rows = (
            self.db.query(DuplicateLink)
            .filter(
                (DuplicateLink.station_a == station_id)
                | (DuplicateLink.station_b == station_id)
            )
            .order_by(DuplicateLink.id.asc())
            .all()
        )
        return [
            DuplicateLinkRead(
                id=r.id,
                station_a=r.station_a,
                station_b=r.station_b,
                typ=r.typ,
                distanz_m=r.distanz_m,
                schwellen_konfig=r.schwellen_konfig,
                erstellt_am=_dt_to_str(r.erstellt_am),
            )
            for r in rows
        ]

    # Both map queries read all measurements of the last 30 days. The data
    # changes at most every few minutes, so all requests share
    # the result; the lock prevents parallel recalculation.
    _KARTE_TTL_SEC = 300
    _karte_cache: dict[str, tuple[float, object]] = {}
    _karte_lock = threading.Lock()

    @classmethod
    def karte_cache_leeren(cls) -> None:
        cls._karte_cache.clear()

    def _karte_gecacht(self, key: str, laden: Callable[[], object]):
        with self._karte_lock:
            treffer = self._karte_cache.get(key)
            if treffer and treffer[0] > time.monotonic():
                return treffer[1]
            daten = laden()
            self._karte_cache[key] = (time.monotonic() + self._KARTE_TTL_SEC, daten)
            return daten

    def karte_stationen(self) -> KarteStationen:
        return self._karte_gecacht("stationen", self._karte_stationen_laden)

    def _karte_stationen_laden(self) -> KarteStationen:
        from sqlalchemy import text

        sql = """
        WITH fenster AS MATERIALIZED (
            SELECT m.id, m.station_id, m.zeitstempel,
                   (m.wert_usvh IS NULL) AS cpm,
                   COALESCE(m.wert_usvh, m.rohwert) AS wert,
                   (m.qualitaetsflag = :pruef_flag) AS in_pruefung
            FROM measurements m
            WHERE (m.qualitaetsflag = ANY(:flags) OR m.qualitaetsflag = :pruef_flag)
              AND m.zeitstempel >= now() - make_interval(days => :tage)
              AND m.zeitstempel <= now()
              AND COALESCE(m.wert_usvh, m.rohwert) >= 0
        ),
        letzte AS MATERIALIZED (
            SELECT DISTINCT ON (station_id) station_id, zeitstempel, cpm, wert
            FROM fenster
            WHERE NOT in_pruefung
            ORDER BY station_id, zeitstempel DESC, id DESC
        ),
        pruefung AS MATERIALIZED (
            SELECT DISTINCT ON (station_id) station_id, zeitstempel AS zeit, cpm, wert
            FROM fenster WHERE in_pruefung
            ORDER BY station_id, zeitstempel DESC, id DESC
        ),
        -- Eine Station kann CPM und µSv/h liefern. Verglichen wird nur mit
        -- Werten derselben Einheit wie der letzte Wert.
        passend AS MATERIALIZED (
            SELECT f.station_id, f.wert
            FROM fenster f JOIN letzte l USING (station_id, cpm)
            WHERE NOT f.in_pruefung
        ),
        mediane AS MATERIALIZED (
            SELECT station_id, count(*) AS n_werte,
                   percentile_cont(0.5) WITHIN GROUP (ORDER BY wert) AS median_val
            FROM passend GROUP BY station_id
        ),
        streuung AS MATERIALIZED (
            SELECT p.station_id,
                   percentile_cont(0.5) WITHIN GROUP
                       (ORDER BY abs(p.wert - md.median_val)) AS mad_val
            FROM passend p JOIN mediane md USING (station_id)
            GROUP BY p.station_id
        )
        SELECT s.id, s.lon, s.lat, s.name, s.source_id, s.bestaetigt,
               l.zeitstempel, l.cpm, l.wert,
               md.median_val, md.n_werte, st.mad_val,
               p.zeit AS pruefung, p.cpm AS pruefung_cpm, p.wert AS pruefung_wert
        FROM stations s
        LEFT JOIN letzte l ON l.station_id = s.id
        LEFT JOIN mediane md ON md.station_id = s.id
        LEFT JOIN streuung st ON st.station_id = s.id
        LEFT JOIN pruefung p ON p.station_id = s.id
        WHERE l.station_id IS NOT NULL OR p.station_id IS NOT NULL
        ORDER BY s.id
        """
        self.db.execute(text("SET LOCAL enable_nestloop = off"))
        rows = self.db.execute(
            text(sql),
            {"flags": list(KARTE_FLAGS), "tage": KARTE_TAGE, "pruef_flag": KARTE_PRUEF_FLAG},
        ).all()
        return KarteStationen(
            stationen=[
                _karte_zeile(
                    r.id, r.lon, r.lat, r.name, r.source_id, r.bestaetigt,
                    r.zeitstempel, r.cpm, r.wert, r.median_val, r.mad_val, r.n_werte,
                    None if r.pruefung is None else (r.pruefung, r.pruefung_cpm, r.pruefung_wert),
                )
                for r in rows
            ]
        )

    def karte_verlauf(self, station_id: Optional[int] = None) -> KarteVerlauf:
        if station_id is not None:
            return self._karte_verlauf_laden(station_id)
        return self._karte_gecacht("verlauf", lambda: self._karte_verlauf_laden(None))

    def _karte_verlauf_laden(self, station_id: Optional[int]) -> KarteVerlauf:
        from sqlalchemy import text

        start = _verlauf_start()
        params: dict = {"flags": list(KARTE_FLAGS), "start": start}
        station_filter = ""
        if station_id is not None:
            station_filter = "AND m.station_id = :station_id"
            params["station_id"] = station_id
        sql = """
        WITH fenster AS MATERIALIZED (
            SELECT m.id, m.station_id, m.zeitstempel,
                   (m.wert_usvh IS NULL) AS cpm,
                   COALESCE(m.wert_usvh, m.rohwert) AS wert
            FROM measurements m
            WHERE m.qualitaetsflag = ANY(:flags)
              AND m.zeitstempel >= :start AND m.zeitstempel <= now()
              AND COALESCE(m.wert_usvh, m.rohwert) >= 0
              {station_filter}
        ),
        letzte AS MATERIALIZED (
            SELECT DISTINCT ON (station_id) station_id, cpm
            FROM fenster ORDER BY station_id, zeitstempel DESC, id DESC
        )
        SELECT f.station_id,
               (f.zeitstempel AT TIME ZONE 'UTC')::date AS tag,
               percentile_cont(0.5) WITHIN GROUP (ORDER BY f.wert) AS wert
        FROM fenster f JOIN letzte l USING (station_id, cpm)
        GROUP BY f.station_id, tag
        """.format(station_filter=station_filter)
        werte: dict[int, list[Optional[float]]] = {}
        for r in self.db.execute(text(sql), params).all():
            reihe = werte.setdefault(r.station_id, [None] * KARTE_TAGE)
            reihe[(r.tag - start.date()).days] = _karte_runden(r.wert)
        return KarteVerlauf(start=start.date().isoformat(), tage=KARTE_TAGE, werte=werte)



# ── InMemoryRepository (tests) ───────────────────────────────────────────────

class InMemoryRepository(Repository):
    """
    Stub repository with fixed data. For tests without DB.

    Sorting identical to DbRepository:
    - stations: by id ascending
    - measurements: by zeitstempel descending
    This way tests uncover sorting errors.
    """

    def __init__(
        self,
        sources: Optional[list[SourceRead]] = None,
        stations: Optional[list[StationRead]] = None,
        measurements: Optional[list[MeasurementRead]] = None,
    ):
        self._sources = sources or []
        self._stations = stations or []
        self._measurements = measurements or []

    def list_sources(self) -> list[SourceRead]:
        return sorted(self._sources, key=lambda s: s.id)

    def list_stations(
        self,
        source_id: Optional[str] = None,
        aktiv: Optional[bool] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[StationRead]:
        result = self._stations
        if source_id is not None:
            result = [s for s in result if s.source_id == source_id]
        if aktiv is not None:
            result = [s for s in result if s.aktiv == aktiv]
        # Sorting: by id ascending (identical to DbRepository).
        result = sorted(result, key=lambda s: s.id)
        return [_station_ausgeben(s) for s in result[offset : offset + limit]]

    def get_station(self, station_id: int) -> Optional[StationRead]:
        for s in self._stations:
            if s.id == station_id:
                return _station_ausgeben(s)
        return None

    def list_measurements(
        self,
        station_id: Optional[int] = None,
        source_id: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[MeasurementRead]:
        result = [
            m for m in self._measurements
            if m.qualitaetsflag != "rejected_future_ts"
        ]
        if station_id is not None:
            result = [m for m in result if m.station_id == station_id]
        if source_id is not None:
            result = [m for m in result if m.source_id == source_id]
        # Sorting: by zeitstempel descending (identical to DbRepository).
        result = sorted(result, key=lambda m: m.zeitstempel or "", reverse=True)
        return result[offset : offset + limit]

    def get_baseline(self, station_id: int) -> BaselineRead:
        """Baseline calculated live from the station's in-memory measurements."""
        from app.ingest.baseline import calculate_baseline

        reads = [m for m in self._measurements if m.station_id == station_id]
        creates = [_measurement_read_to_create(m) for m in reads]
        bl = calculate_baseline(station_id, creates)
        return _baseline_create_to_read(bl)

    def get_classification(self, station_id: int) -> ClassificationRead:
        """Classification of the latest measurement against the station baseline."""
        from app.ingest.classification import classify

        reads = sorted(
            [
                m for m in self._measurements
                if m.station_id == station_id
                and m.qualitaetsflag in GUELTIGE_LEZTE_FLAGS
            ],
            key=lambda m: m.zeitstempel or "",
            reverse=True,
        )
        bl = self.get_baseline(station_id)
        if not reads:
            return ClassificationRead(
                station_id=station_id,
                einstufung="keine_aussage",
                median_30d=bl.median_30d,
                mad_30d=bl.mad_30d,
                n_werte=bl.n_werte,
            )
        return classify(_measurement_read_to_create(reads[0]), bl)

    def get_duplicates(self, station_id: int) -> list[DuplicateLinkRead]:
        """Duplicates calculated live (case 1 + 3) for the station.

        Uses find_duplicates on all in-memory stations and filters by
        the requested station_id. IDs/erstellt_am are generated, since the
        in-memory variant does not persist.
        """
        from app.ingest.duplicate import find_duplicates

        stations_create = [_station_read_to_create(s) for s in self._stations]
        station_ids = [s.id for s in self._stations]
        links = find_duplicates(stations_create, station_ids)

        result: list[DuplicateLinkRead] = []
        for idx, link in enumerate(links, start=1):
            if link.station_a != station_id and link.station_b != station_id:
                continue
            result.append(
                DuplicateLinkRead(
                    id=idx,
                    station_a=link.station_a,
                    station_b=link.station_b,
                    typ=link.typ,
                    distanz_m=link.distanz_m,
                    schwellen_konfig=link.schwellen_konfig,
                    erstellt_am=None,
                )
            )
        return result

    def _karte_werte(self, seit: datetime) -> dict[int, list[tuple[datetime, bool, float]]]:
        """Valid values per station (sorted by time, unit of the last value)."""
        jetzt = datetime.now(timezone.utc)
        je_station: dict[int, list[tuple[datetime, bool, float]]] = {}
        for m in sorted(self._measurements, key=lambda m: m.id or 0):
            if m.qualitaetsflag not in KARTE_FLAGS or not m.zeitstempel:
                continue
            zeit = datetime.fromisoformat(m.zeitstempel.replace("Z", "+00:00"))
            wert = m.wert_usvh if m.wert_usvh is not None else m.rohwert
            if wert < 0 or not seit <= zeit <= jetzt:
                continue
            je_station.setdefault(m.station_id, []).append((zeit, m.wert_usvh is None, wert))
        for sid, werte in je_station.items():
            werte.sort(key=lambda w: w[0])
            je_station[sid] = [w for w in werte if w[1] == werte[-1][1]]
        return je_station

    def _karte_pruefung(self) -> dict[int, tuple[datetime, bool, float]]:
        """Most recent extreme value (> 50 µSv/h) per station (30 days): (zeit, cpm, wert)."""
        jetzt = datetime.now(timezone.utc)
        ergebnis: dict[int, tuple[datetime, int, bool, float]] = {}
        for m in self._measurements:
            if m.qualitaetsflag != KARTE_PRUEF_FLAG or not m.zeitstempel:
                continue
            zeit = datetime.fromisoformat(m.zeitstempel.replace("Z", "+00:00"))
            wert = m.wert_usvh if m.wert_usvh is not None else m.rohwert
            if wert < 0 or not (jetzt - timedelta(days=KARTE_TAGE) <= zeit <= jetzt):
                continue
            mid = m.id or 0
            bisher = ergebnis.get(m.station_id)
            if bisher is None or (zeit, mid) > (bisher[0], bisher[1]):
                ergebnis[m.station_id] = (zeit, mid, m.wert_usvh is None, wert)
        return {sid: (z, cpm, w) for sid, (z, _, cpm, w) in ergebnis.items()}

    def karte_stationen(self) -> KarteStationen:
        werte = self._karte_werte(datetime.now(timezone.utc) - timedelta(days=KARTE_TAGE))
        pruefung = self._karte_pruefung()
        zeilen = []
        for s in sorted(self._stations, key=lambda s: s.id):
            if s.id not in werte and s.id not in pruefung:
                continue
            zeit = cpm = letzter = med = mad = None
            zahlen = [w[2] for w in werte.get(s.id, [])]
            if zahlen:
                zeit, cpm, letzter = werte[s.id][-1]
                med = median(zahlen)
                mad = median(abs(z - med) for z in zahlen)
            zeilen.append(
                _karte_zeile(
                    s.id, s.lon, s.lat, s.name, s.source_id, s.bestaetigt,
                    zeit, cpm, letzter, med, mad, len(zahlen),
                    pruefung.get(s.id),
                )
            )
        return KarteStationen(stationen=zeilen)

    def karte_verlauf(self, station_id: Optional[int] = None) -> KarteVerlauf:
        start = _verlauf_start()
        ergebnis: dict[int, list[Optional[float]]] = {}
        for sid, werte in self._karte_werte(start).items():
            if station_id is not None and sid != station_id:
                continue
            tage: dict[int, list[float]] = {}
            for zeit, _, wert in werte:
                tage.setdefault((zeit.astimezone(timezone.utc) - start).days, []).append(wert)
            ergebnis[sid] = [
                _karte_runden(median(tage[i])) if i in tage else None
                for i in range(KARTE_TAGE)
            ]
        return KarteVerlauf(start=start.date().isoformat(), tage=KARTE_TAGE, werte=ergebnis)



# ── FastAPI dependency ───────────────────────────────────────────────────────

def get_repository(db: Session = Depends(get_db, scope="function")) -> Repository:
    """Returns DbRepository with the current session. Can be overridden in tests."""
    return DbRepository(db)
