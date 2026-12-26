"""
Pydantic-Schemas fuer station_baselines.

BaselineCreate: von der Berechnung gefuellt (Median + MAD der letzten 30 Tage).
BaselineRead: von der API zurueckgegeben.
"""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel


class BaselineCreate(BaseModel):
    """Wird von calculate_baseline() befuellt."""

    station_id: int
    median_30d: Optional[float] = None
    mad_30d: Optional[float] = None
    berechnet_am: datetime
    n_werte: int


class BaselineRead(BaseModel):
    """Von der API zurueckgegeben."""

    station_id: int
    median_30d: Optional[float] = None
    mad_30d: Optional[float] = None
    berechnet_am: str
    n_werte: int

    model_config = {"from_attributes": True}
