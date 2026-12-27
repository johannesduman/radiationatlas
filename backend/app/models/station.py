"""
Table: stations
Measuring stations with GEOGRAPHY(POINT, 4326) for PostGIS.
"""

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    Double,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import REAL
from geoalchemy2 import Geography

from app.models.source import Base


class Station(Base):
    __tablename__ = "stations"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    source_id = Column(
        String(64),
        ForeignKey("sources.id"),
        nullable=False,
        index=True,
    )
    name = Column(String(256), nullable=False)
    lat = Column(Double, nullable=False)
    lon = Column(Double, nullable=False)
    geo = Column(
        Geography(geometry_type="POINT", srid=4326, spatial_index=False),
        nullable=False,
    )
    hoehe = Column(REAL)
    aktiv = Column(Boolean, nullable=False, server_default="true")
    erste_messung = Column(DateTime(timezone=True))
    letzte_messung = Column(DateTime(timezone=True))
    # Station type (fest/mobile/unbekannt) and confirmation status.
    # bestaetigt=true for official stations, false for citizen networks.
    station_typ = Column(String(32), server_default="unbekannt")
    bestaetigt = Column(Boolean, nullable=False, server_default="true")

    __table_args__ = (
        UniqueConstraint("source_id", "name", name="uq_stations_source_name"),
        CheckConstraint("lat BETWEEN -90 AND 90", name="ck_stations_lat"),
        CheckConstraint("lon BETWEEN -180 AND 180", name="ck_stations_lon"),
        CheckConstraint(
            "station_typ IN ('fest','mobile','unbekannt')",
            name="ck_stations_station_typ",
        ),
        Index("idx_stations_geo", "geo", postgresql_using="gist"),
        Index("idx_stations_aktiv", "aktiv"),
    )
