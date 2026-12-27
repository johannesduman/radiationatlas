"""
Pydantic schema for the classification.
"""

from typing import Optional

from pydantic import BaseModel


class ClassificationRead(BaseModel):
    """Classification of a reading relative to the station baseline."""

    station_id: int
    messung_id: Optional[int] = None
    einstufung: str  # normal | leicht_erhoeht | deutlich_erhoeht | stark_erhoeht | keine_aussage
    median_30d: Optional[float] = None
    mad_30d: Optional[float] = None
    n_werte: int = 0

    model_config = {"from_attributes": True}
