"""
Tabelle: duplicate_links
Verknuepfung von Duplikat-Stationen.
typ: gleicher_ort | werte_ueberlappend | koordinaten_nah
"""

from sqlalchemy import BigInteger, CheckConstraint, Column, DateTime, ForeignKey, Index, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB, REAL

from app.models.source import Base


class DuplicateLink(Base):
    __tablename__ = "duplicate_links"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    station_a = Column(
        BigInteger,
        ForeignKey("stations.id"),
        nullable=False,
        index=True,
    )
    station_b = Column(
        BigInteger,
        ForeignKey("stations.id"),
        nullable=False,
    )
    typ = Column(String(64))
    distanz_m = Column(REAL)
    schwellen_konfig = Column(JSONB)
    erstellt_am = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    __table_args__ = (
        CheckConstraint(
            "typ IN ('gleicher_ort','werte_ueberlappend','koordinaten_nah')",
            name="ck_duplicate_links_typ",
        ),
        UniqueConstraint("station_a", "station_b", "typ", name="uq_dupes_a_b_typ"),
        Index("idx_dupes_station_b", "station_b"),
    )
