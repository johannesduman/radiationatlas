"""
Pydantic-Schemas fuer sources.
"""

from datetime import date
from typing import Optional

from pydantic import BaseModel


class SourceRead(BaseModel):
    id: str
    name: str
    land: str
    betreiber: Optional[str] = None
    typ: str
    endpoint: Optional[str] = None
    endpoint_timeseries: Optional[str] = None
    format: Optional[str] = None
    einheit: Optional[str] = None
    messgroesse: Optional[str] = None
    intervall: Optional[str] = None
    stationen_ca: Optional[int] = None
    lizenz: Optional[str] = None
    lizenz_url: Optional[str] = None
    attribution: Optional[str] = None
    status: str
    letzter_prueftermin: Optional[date] = None
    kategorie: Optional[str] = None
    quellentyp: str = "amtlich"

    model_config = {"from_attributes": True}
