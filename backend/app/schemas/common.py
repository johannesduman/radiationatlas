"""
Gemeinsame Schemas: Health-Check.
"""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: str
    version: str = "0.1.0"


class QuellenStand(BaseModel):
    id: str
    letzte_messung: Optional[datetime] = None
    veraltet: bool


class StatusResponse(BaseModel):
    status: str  # "ok" oder "veraltet"
    quellen: list[QuellenStand]
