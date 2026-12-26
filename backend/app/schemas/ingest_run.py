"""
Pydantic-Schema fuer IngestRunRecord.

Spiegelt die Felder aus app/models/ingest_run.py (ORM), damit der Scheduler
Lauf-Datensaetze ohne direkte DB-Abhaengigkeit erzeugen und an einen
Recorder uebergeben kann.
"""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel


class IngestRunRecord(BaseModel):
    """
    Ein einzelner Adapter-Lauf — protokolliert Start, Ende, Status und Ergebnis.

    Entspricht den Spalten der Tabelle ingest_runs (app/models/ingest_run.py).
    """

    source_id: str
    gestartet_am: datetime
    beendet_am: Optional[datetime] = None
    status: str = "laufend"  # laufend | erfolgreich | fehlgeschlagen | timeout | paused
    anzahl_neu: int = 0
    anzahl_aktualisiert: int = 0
    # Messungen ohne station_id/Zeitstempel — nicht persistierbar.
    anzahl_uebersprungen: int = 0
    fehler: Optional[str] = None
    timeout: bool = False
    http_status: Optional[int] = None

    model_config = {"extra": "forbid"}
