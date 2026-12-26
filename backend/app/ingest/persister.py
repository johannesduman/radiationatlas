"""
MeasurementPersister — schreibt Adapter-Ergebnisse in die DB.

Der Scheduler erzeugt je Lauf ein IngestRunRecord und eine
List[MeasurementCreate]. Der Persister uebernimmt den DB-Schreibpfad in einer
Transaktion:

  1. IngestRun-Zeile anlegen (flush → ingest_run_id)
  2. einmalig alle vorhandenen (station_id, zeitstempel)-Schluessel des
     Batch-Zeitraums vorladen (ein SELECT statt N Einzelqueries)
  3. je Measurement: INSERT ... ON CONFLICT (station_id, zeitstempel,
     source_id) DO UPDATE — ersetzt seit 2026-12-24 die Query-first-Logik.
     Damals war sessionmaker(autoflush=False) dafuer verantwortlich, dass
     der Dedup-Lookup noch nicht geflushte Inserts desselben Batches nicht
     sah → 2.444 doppelte BfS-Zeilen.
     ON CONFLICT ist race-sicher und braucht den Prefetch nur fuer die
     neu/aktualisiert-Zaehler.
  4. IngestRun.anzahl_neu / anzahl_aktualisiert / anzahl_uebersprungen setzen
  5. commit, danach ggf. Mail-Alarm ueber NEUE rejected_outlier-Zeilen
     (app/ingest/mailer.py; fire-and-forget, nie fatal fuer den Ingest).

Messungen ohne station_id (NOT NULL) oder ohne gueltigen Zeitstempel werden
uebersprungen und im Zaehler anzahl_uebersprungen gefuehrt — vorher war ein
solcher Lauf (z. B. EPA RadNet ohne Stationskoordinaten) aeusserlich
„erfolgreich" mit 0/0 und der Totalausfall unsichtbar.

Voraussetzung: UNIQUE-Index uq_measurements_station_zeit_source aus
Migration 0005 (sonst wirft ON CONFLICT beim Start).

Transaktion: persist() nutzt die uebergebene Session und committed sie.
Der Aufrufer oeffnet/schliesst die Session und sorgt fuer rollback bei Fehlern
ausserhalb von persist() (z. B. wenn adapter.run() selbst scheitert).

Synchron: persist() ist sync (SQLAlchemy sync). Der Scheduler ruft es aus dem
async-Kontext heraus auf — fuer stuendlichen Ingest mit wenigen Tausend
Messungen ist das kurze Blockieren akzeptabel; ein Thread-Offload ist eine
spaetere Optimierung.
"""

import logging
from typing import Any, Callable, Dict, List, Optional, Protocol, Tuple

from sqlalchemy.orm import Session

from app.schemas.ingest_run import IngestRunRecord
from app.schemas.measurement import MeasurementCreate

logger = logging.getLogger(__name__)

# Felder, die bei einem Update eines vorhandenen Messwerts ueberschrieben werden
_UPDATE_FIELDS = (
    "rohwert",
    "roheinheit",
    "wert_usvh",
    "qualitaetsflag",
    "messgroesse",
    "devicetype_id",
)


class MeasurementPersister(Protocol):
    """Schnittstelle: schreibt Lauf + Messungen und fuellt die echten Zaehler."""

    def persist(
        self,
        source_id: str,
        run: IngestRunRecord,
        measurements: List[MeasurementCreate],
        session: Session,
    ) -> IngestRunRecord:
        ...


class DbPersister:
    """Produktions-Persister gegen PostGIS (sync SQLAlchemy)."""

    def __init__(self, session_factory: Callable[[], Session]) -> None:
        self._session_factory = session_factory

    @property
    def session_factory(self) -> Callable[[], Session]:
        return self._session_factory

    def open_session(self) -> Session:
        """Oeffnet eine neue Session. Aufrufer schliesst sie."""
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
        session.flush()  # sorgt fuer orm_run.id
        run_id = orm_run.id

        # Vorbereitung: Zeitstempel konvertieren, ungueltige zaehlen als
        # uebersprungen. Nur Messungen mit station_id + gueltigem ts kommen
        # in den Batch.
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

        # Einmalig vorhandene Schluessel vorladen (fuer die Zaehler).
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

        # Mail-Alarm ueber neue rejected_outlier — nach commit, nie fatal.
        if neue_outlier:
            self._alarmiere_outlier(source_id, neue_outlier, session)

        return run

    def _alarmiere_outlier(
        self,
        source_id: str,
        outliers: List[MeasurementCreate],
        session: Session,
    ) -> None:
        """Sendet eine Mail je Lauf mit allen NEUEN rejected_outlier-Zeilen.

        Fire-and-forget: jeder Fehler wird geloggt, der Ingest laeuft weiter.
        Stationnamen werden aus der DB geholt (Best-Effort, sonst station_id).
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
