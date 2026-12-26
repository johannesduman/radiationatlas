"""
Pydantic-Schema fuer duplicate_links.
"""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel


class DuplicateLinkCreate(BaseModel):
    """Von der Duplikat-Erkennung erzeugt."""

    station_a: int
    station_b: int
    typ: str  # gleicher_ort | werte_ueberlappend | koordinaten_nah
    distanz_m: Optional[float] = None
    schwellen_konfig: Optional[dict] = None


class DuplicateLinkRead(BaseModel):
    """Von der API zurueckgegeben."""

    id: int
    station_a: int
    station_b: int
    typ: str
    distanz_m: Optional[float] = None
    schwellen_konfig: Optional[dict] = None
    erstellt_am: Optional[str] = None

    model_config = {"from_attributes": True}
