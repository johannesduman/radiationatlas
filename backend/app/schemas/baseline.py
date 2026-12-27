"""
Pydantic schemas for station_baselines.

BaselineCreate: filled by the calculation (median + MAD of the last 30 days).
BaselineRead: returned by the API.
"""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel


class BaselineCreate(BaseModel):
    """Filled by calculate_baseline()."""

    station_id: int
    median_30d: Optional[float] = None
    mad_30d: Optional[float] = None
    berechnet_am: datetime
    n_werte: int


class BaselineRead(BaseModel):
    """Returned by the API."""

    station_id: int
    median_30d: Optional[float] = None
    mad_30d: Optional[float] = None
    berechnet_am: str
    n_werte: int

    model_config = {"from_attributes": True}
