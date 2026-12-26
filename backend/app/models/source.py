"""
Tabelle: sources
Metadaten je Datenquelle. Direktes Abbild von sources/sources.yaml.
"""

from sqlalchemy import CheckConstraint, Column, Index, Integer, String, Text, Date
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Basis-Klasse fuer alle ORM-Modelle. Wird in db.py an Engine gebunden."""
    pass


class Source(Base):
    __tablename__ = "sources"

    id = Column(String(64), primary_key=True)
    name = Column(String(256), nullable=False)
    land = Column(String(16), nullable=False)
    betreiber = Column(String(256))
    typ = Column(String(32), nullable=False)
    endpoint = Column(Text)  # nullable (nur_link-Quellen ohne Endpunkt)
    endpoint_timeseries = Column(Text)
    format = Column(String(64))  # nullable (nur_link-Quellen)
    einheit = Column(String(256))  # nullable (nicht-aktive Quellen)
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
    # Quellentyp unterscheidet amtliche (kalibrierte) Stationen
    # von Buergermessnetzen. Werte: amtlich | Buergernetz | Forschung | Aggregator
    quellentyp = Column(String(32), nullable=False, server_default="amtlich")

    __table_args__ = (
        Index("idx_sources_status", "status"),
        Index("idx_sources_land", "land"),
        CheckConstraint(
            "quellentyp IN ('amtlich','Buergernetz','Forschung','Aggregator')",
            name="ck_sources_quellentyp",
        ),
    )
