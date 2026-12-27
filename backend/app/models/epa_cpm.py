"""
Table: epa_cpm
Gamma count rates R02-R09 of the EPA RadNet monitors, one row per point in time.
Only comparable in relative terms, not a dose rate.
"""

from sqlalchemy import BigInteger, Column, DateTime, ForeignKey
from sqlalchemy.dialects.postgresql import REAL

from app.models.source import Base


class EpaCpm(Base):
    __tablename__ = "epa_cpm"

    station_id = Column(BigInteger, ForeignKey("stations.id"), primary_key=True)
    zeitstempel = Column(DateTime(timezone=True), primary_key=True)
    r02 = Column(REAL)
    r03 = Column(REAL)
    r04 = Column(REAL)
    r05 = Column(REAL)
    r06 = Column(REAL)
    r07 = Column(REAL)
    r08 = Column(REAL)
    r09 = Column(REAL)
