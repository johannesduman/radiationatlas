"""
Pydantic schema for IngestRunRecord.

Mirrors the fields from app/models/ingest_run.py (ORM) so that the scheduler
can create run records without a direct DB dependency and pass them to a
recorder.
"""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel


class IngestRunRecord(BaseModel):
    """
    A single adapter run — logs start, end, status and result.

    Corresponds to the columns of the table ingest_runs (app/models/ingest_run.py).
    """

    source_id: str
    gestartet_am: datetime
    beendet_am: Optional[datetime] = None
    status: str = "laufend"  # laufend | erfolgreich | fehlgeschlagen | timeout | paused
    anzahl_neu: int = 0
    anzahl_aktualisiert: int = 0
    # Measurements without station_id/timestamp — not persistable.
    anzahl_uebersprungen: int = 0
    fehler: Optional[str] = None
    timeout: bool = False
    http_status: Optional[int] = None

    model_config = {"extra": "forbid"}
