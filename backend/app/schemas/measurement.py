"""
Pydantic-Schemas fuer measurements.
MeasurementCreate wird vom Adapter befuellt.

Konvertierungshilfe ``zeitstempel_to_datetime`` fuer die Persistenzgrenze
liegt in ``app.schemas.converters``.
"""

from typing import Literal, Optional

from pydantic import BaseModel

# Die 9 erlaubten Werte — identisch zum CHECK-Constraint in
# migrations/versions/0001_initial.sql.
QUALITAETSFLAG_VALUES = (
    "raw_ok",
    "converted_from_nSvh",
    "converted_from_nGyh",
    "cpm_relative",
    "rejected_negative",
    "rejected_zero_coord",
    "rejected_future_ts",
    "rejected_outlier",
    "stale",
)
Qualitaetsflag = Literal[QUALITAETSFLAG_VALUES]  # type: ignore[valid-type]


class MeasurementCreate(BaseModel):
    """Wird vom Adapter befuellt (normalize → validate → persist)."""
    station_id: Optional[int] = None
    station_key: Optional[str] = None
    zeitstempel: str
    rohwert: float
    roheinheit: str
    wert_usvh: Optional[float] = None
    einheit_usvh: str = "µSv/h"
    qualitaetsflag: Qualitaetsflag
    messgroesse: Optional[str] = None
    source_id: str
    ingest_run_id: Optional[int] = None
    # Safecast devicetype_id (None = mobile, "Pointcast V1" = fixed)
    devicetype_id: Optional[str] = None


class MeasurementRead(BaseModel):
    id: int
    station_id: int
    zeitstempel: str
    rohwert: float
    roheinheit: str
    wert_usvh: Optional[float] = None
    einheit_usvh: Optional[str] = None
    qualitaetsflag: Optional[str] = None
    messgroesse: Optional[str] = None
    source_id: str
    ingest_run_id: Optional[int] = None
    devicetype_id: Optional[str] = None

    model_config = {"from_attributes": True}
