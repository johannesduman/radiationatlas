"""
MeasurementPersister — writes adapter results to the DB.

Per run, the scheduler creates an IngestRunRecord and a
List[MeasurementCreate]. The persister handles the DB write path in one
transaction:

  1. Create the IngestRun row (flush → ingest_run_id)
  2. preload all existing (station_id, zeitstempel) keys of the
     batch period once (one SELECT instead of N individual queries)
  3. per measurement: INSERT ... ON CONFLICT (station_id, zeitstempel,
     source_id) DO UPDATE — replaces the query-first logic since 2026-12-24.
     Back then, sessionmaker(autoflush=False) was the reason that
     the dedup lookup did not see inserts of the same batch that had not
     been flushed yet → 2,444 duplicate BfS rows.
     ON CONFLICT is race-safe and needs the prefetch only for the
     new/updated counters.
  4. Set IngestRun.anzahl_neu / anzahl_aktualisiert / anzahl_uebersprungen
  5. commit, then a mail alarm about NEW rejected_outlier rows if applicable
     (app/ingest/mailer.py; fire-and-forget, never fatal for the ingest).

Measurements without station_id (NOT NULL) or without a valid timestamp are
skipped and tracked in the counter anzahl_uebersprungen — previously, such a
run (e.g. EPA RadNet without station coordinates) was outwardly
"successful" with 0/0 and the total failure was invisible.

Prerequisite: UNIQUE index uq_measurements_station_zeit_source from
migration 0005 (otherwise ON CONFLICT raises at startup).

Transaction: persist() uses the session passed in and commits it.
The caller opens/closes the session and takes care of the rollback on errors
outside of persist() (e.g. if adapter.run() itself fails).

Synchronous: persist() is sync (SQLAlchemy sync). The scheduler calls it from the
async context — for hourly ingest with a few thousand
measurements the brief blocking is acceptable; a thread offload is a
later optimization.
"""

import logging
from typing import Any, Callable, Dict, List, Optional, Protocol, Tuple

from sqlalchemy.orm import Session

from app.schemas.ingest_run import IngestRunRecord
from app.schemas.measurement import MeasurementCreate

logger = logging.getLogger(__name__)

# Fields that are overwritten when an existing reading is updated
_UPDATE_FIELDS = (
    "rohwert",
    "roheinheit",
    "wert_usvh",
    "qualitaetsflag",
    "messgroesse",
    "devicetype_id",
)


class MeasurementPersister(Protocol):
    """Interface: writes run + measurements and fills in the real counters."""

    def persist(
        self,
        source_id: str,
        run: IngestRunRecord,
        measurements: List[MeasurementCreate],
        session: Session,
    ) -> IngestRunRecord:
        ...


class DbPersister:
    """Production persister against PostGIS (sync SQLAlchemy)."""

    def __init__(self, session_factory: Callable[[], Session]) -> None:
        self._session_factory = session_factory

    @property
    def session_factory(self) -> Callable[[], Session]:
        return self._session_factory

    def open_session(self) -> Session:
        """Opens a new session. The caller closes it."""
        return self._session_factory()

    def persist(
        self,
        source_id: str,
        run: IngestRunRecord,
        measurements: List[MeasurementCreate],
        session: Session,
    ) -> IngestRunRecord:
        from sqlalchemy.dialects.postgresql import insert

        from app.models.ingest_run import IngestRun
        from app.models.measurement import Measurement
        from app.models.station import Station
        from app.schemas.converters import zeitstempel_to_datetime

        orm_run = IngestRun(
            source_id=source_id,
            gestartet_am=run.gestartet_am,
            beendet_am=run.beendet_am,
            status=run.status,
            anzahl_neu=0,
            anzahl_aktualisiert=0,
            anzahl_uebersprungen=0,
            fehler=run.fehler,
            timeout=run.timeout,
            http_status=run.http_status,
        )
        session.add(orm_run)
        session.flush()  # makes orm_run.id available
        run_id = orm_run.id

        # Preparation: convert timestamps, count invalid ones as
        # skipped. Only measurements with station_id + valid ts go
        # into the batch.
        batch: List[Tuple[int, Any, MeasurementCreate]] = []
        uebersprungen = 0
        for m in measurements:
            if m.station_id is None:
                uebersprungen += 1
                continue
            ts = zeitstempel_to_datetime(m.zeitstempel)
            if ts is None:
                uebersprungen += 1
                continue
            batch.append((m.station_id, ts, m))

        # Preload existing keys once (for the counters).
        vorhanden: set = set()
        if batch:
            min_ts = min(ts for _, ts, _ in batch)
            rows = (
                session.query(Measurement.station_id, Measurement.zeitstempel)
                .filter(
                    Measurement.source_id == source_id,
                    Measurement.zeitstempel >= min_ts,
                )
                .all()
            )
            vorhanden = {(r.station_id, r.zeitstempel) for r in rows}

        neu = 0
        aktualisiert = 0
        neue_outlier: List[MeasurementCreate] = []
        seen: set = set()

        for station_id, ts, m in batch:
            key = (station_id, ts)
            ist_neu = key not in vorhanden and key not in seen
            if ist_neu:
                neu += 1
                seen.add(key)
                if m.qualitaetsflag == "rejected_outlier":
                    neue_outlier.append(m)
            else:
                aktualisiert += 1

            stmt = (
                insert(Measurement)
                .values(
                    station_id=station_id,
                    zeitstempel=ts,
                    rohwert=m.rohwert,
                    roheinheit=m.roheinheit,
                    wert_usvh=m.wert_usvh,
                    qualitaetsflag=m.qualitaetsflag,
                    messgroesse=m.messgroesse,
                    source_id=source_id,
                    ingest_run_id=run_id,
                    devicetype_id=m.devicetype_id,
                )
                .on_conflict_do_update(
                    index_elements=["station_id", "zeitstempel", "source_id"],
                    set_={
                        "rohwert": m.rohwert,
                        "roheinheit": m.roheinheit,
                        "wert_usvh": m.wert_usvh,
                        "qualitaetsflag": m.qualitaetsflag,
                        "messgroesse": m.messgroesse,
                        "devicetype_id": m.devicetype_id,
                        "ingest_run_id": run_id,
                    },
                )
            )
            session.execute(stmt)

        orm_run.anzahl_neu = neu
        orm_run.anzahl_aktualisiert = aktualisiert
        orm_run.anzahl_uebersprungen = uebersprungen
        session.commit()

        run.anzahl_neu = neu
        run.anzahl_aktualisiert = aktualisiert
        run.anzahl_uebersprungen = uebersprungen

        # Mail alarm about new rejected_outlier — after commit, never fatal.
        if neue_outlier:
            self._alarmiere_outlier(source_id, neue_outlier, session)

        return run

    def _alarmiere_outlier(
        self,
        source_id: str,
        outliers: List[MeasurementCreate],
        session: Session,
    ) -> None:
        """Sends one mail per run with all NEW rejected_outlier rows.

        Fire-and-forget: every error is logged, the ingest continues.
        Station names are fetched from the DB (best effort, otherwise station_id).
        """
        from app.ingest.mailer import sende_outlier_alarm

        station_ids = list({m.station_id for m in outliers if m.station_id})
        namen: Dict[int, str] = {}
        if station_ids:
            try:
                from app.models.station import Station

                rows = (
                    session.query(Station.id, Station.name)
                    .filter(Station.id.in_(station_ids))
                    .all()
                )
                namen = {r.id: r.name for r in rows}
            except Exception:  # noqa: BLE001
                logger.warning("Outlier-Alarm: Stationnamen nicht ladbar")

        eintraege = [
            {
                "station": namen.get(m.station_id) or f"station_id={m.station_id}",
                "zeitstempel": m.zeitstempel,
                "rohwert": m.rohwert,
                "roheinheit": m.roheinheit,
                "wert_usvh": m.wert_usvh,
            }
            for m in outliers
        ]
        try:
            sende_outlier_alarm(source_id, eintraege)
        except Exception:  # noqa: BLE001
            logger.warning(
                "Outlier-Alarm fuer %s konnte nicht gesendet werden",
                source_id,
                exc_info=True,
            )
