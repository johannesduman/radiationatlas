"""
Table: sources
Metadata per data source. Direct mapping of sources/sources.yaml.
"""

from sqlalchemy import CheckConstraint, Column, Index, Integer, String, Text, Date
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Base class for all ORM models. Bound to the engine in db.py."""
    pass


class Source(Base):
    __tablename__ = "sources"

    id = Column(String(64), primary_key=True)
    name = Column(String(256), nullable=False)
    land = Column(String(16), nullable=False)
    betreiber = Column(String(256))
    typ = Column(String(32), nullable=False)
    endpoint = Column(Text)  # nullable (nur_link sources without an endpoint)
    endpoint_timeseries = Column(Text)
    format = Column(String(64))  # nullable (nur_link sources)
    einheit = Column(String(256))  # nullable (non-active sources)
    messgroesse = Column(String(128))
    intervall = Column(String(32))
    stationen_ca = Column(Integer)
    lizenz = Column(String(256))
    lizenz_url = Column(Text)
    attribution = Column(String(512))
    status = Column(String(16), nullable=False, server_default="ungeprueft")
    letzter_prueftermin = Column(Date)
    anfrage = Column(Text)
    kategorie = Column(String(32))
    # Source type distinguishes official (calibrated) stations
    # from citizen networks. Values: amtlich | Buergernetz | Forschung | Aggregator
    quellentyp = Column(String(32), nullable=False, server_default="amtlich")

    __table_args__ = (
        Index("idx_sources_status", "status"),
        Index("idx_sources_land", "land"),
        CheckConstraint(
            "quellentyp IN ('amtlich','Buergernetz','Forschung','Aggregator')",
            name="ck_sources_quellentyp",
        ),
    )
