"""
Tabelle: station_baselines
Basislinie je Station: Median und MAD der letzten 30 Tage.
"""

from sqlalchemy import BigInteger, Column, DateTime, Double, ForeignKey, Index, Integer

from app.models.source import Base


class StationBaseline(Base):
    __tablename__ = "station_baselines"

    station_id = Column(
        BigInteger,
        ForeignKey("stations.id"),
        primary_key=True,
    )
    median_30d = Column(Double)
    mad_30d = Column(Double)
    berechnet_am = Column(DateTime(timezone=True), nullable=False)
    n_werte = Column(Integer, nullable=False)

    __table_args__ = (
        Index("idx_baselines_berechnet_am", "berechnet_am"),
    )
