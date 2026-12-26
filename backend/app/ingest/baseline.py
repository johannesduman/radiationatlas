"""
Basislinien-Berechnung.

Median + MAD (Median Absolute Deviation) der letzten 30 Tage je Station.

- Median: robuster Zentralwert (unempfindlich gegen Ausreißer).
- MAD: robustes Streuungsmass = median(|xi - median(x)|).
- Nur Messungen mit qualitaetsflag in (raw_ok, converted_from_nSvh,
  converted_from_nGyh, cpm_relative) werden einbezogen — abgelehnte/stale
  Werte nicht.
- CPM-Stationen: Median/MAD in CPM (wert_usvh ist None, also rohwert nutzen).
- Mindestens 7 Tage / 7 Werte fuer eine gueltige Basislinie, sonst None.

Die Berechnung arbeitet auf MeasurementCreate-Listen (InMemory, Tests) oder
spaeter auf DB-Abfragen.
"""

import statistics
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from app.schemas.baseline import BaselineCreate
from app.schemas.measurement import MeasurementCreate

# Erlaubte Flags fuer die Basislinien-Berechnung (gueltige Messwerte).
VALID_FLAGS_FOR_BASELINE = frozenset(
    {
        "raw_ok",
        "converted_from_nSvh",
        "converted_from_nGyh",
        "cpm_relative",
    }
)

# Mindestanzahl Werte fuer eine gueltige Basislinie.
MIN_WERTE_FOR_BASELINE = 7

# Fenster: letzte 30 Tage.
BASELINE_WINDOW_DAYS = 30


def calculate_median(values: List[float]) -> Optional[float]:
    """Median einer Werteliste. None bei leerer Liste."""
    if not values:
        return None
    return statistics.median(values)


def calculate_mad(values: List[float], median: Optional[float]) -> Optional[float]:
    """
    MAD (Median Absolute Deviation) = median(|xi - median(x)|).
    None bei leerer Liste oder None-Median.
    """
    if not values or median is None:
        return None
    deviations = [abs(v - median) for v in values]
    return statistics.median(deviations)


def _extract_value(m: MeasurementCreate) -> Optional[float]:
    """
    Extrahiert den Vergleichswert aus einer Messung.

    µSv/h-Messungen: wert_usvh (normalisiert).
    CPM-Messungen (wert_usvh=None): rohwert (CPM-Zählrate).
    """
    if m.wert_usvh is not None:
        return m.wert_usvh
    # CPM oder andere: rohwert nutzen (nur relativ vergleichbar).
    return m.rohwert


def calculate_baseline(
    station_id: int,
    measurements: List[MeasurementCreate],
    now: Optional[datetime] = None,
    window_days: int = BASELINE_WINDOW_DAYS,
) -> BaselineCreate:
    """
    Berechnet die Basislinie (Median + MAD) einer Station.

    Filtert die Messungen:
    - nur gueltige qualitaetsflags (siehe VALID_FLAGS_FOR_BASELINE)
    - nur Messungen der letzten `window_days` Tage (ab `now`)
    - nur Messungen mit nicht-negativem Wert

    Wenn nach Filterung < MIN_WERTE_FOR_BASELINE Werte uebrig sind,
    werden median_30d und mad_30d auf None gesetzt (Einstufung "keine_aussage").

    Parameter:
        station_id: ID der Station.
        measurements: Alle Messungen der Station (jeder Zeitraum).
        now: Referenzzeitpunkt (Default: datetime.now(utc)). Fuer Tests
             injizierbar.
        window_days: Zeitfenster in Tagen (Default 30).

    Rueckgabe: BaselineCreate mit median_30d, mad_30d, berechnet_am, n_werte.
    """
    if now is None:
        now = datetime.now(timezone.utc)

    window_start = now - timedelta(days=window_days)

    values: List[float] = []
    for m in measurements:
        # Nur gueltige Flags.
        if m.qualitaetsflag not in VALID_FLAGS_FOR_BASELINE:
            continue
        # Nur Messungen im Zeitfenster (zeitstempel ist ISO-String).
        try:
            ts = datetime.fromisoformat(m.zeitstempel.replace("Z", "+00:00"))
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)
        except (ValueError, AttributeError, TypeError):
            continue
        if ts < window_start or ts > now:
            continue
        # Wert extrahieren.
        val = _extract_value(m)
        if val is None or val < 0:
            continue
        values.append(val)

    n_werte = len(values)

    if n_werte < MIN_WERTE_FOR_BASELINE:
        return BaselineCreate(
            station_id=station_id,
            median_30d=None,
            mad_30d=None,
            berechnet_am=now,
            n_werte=n_werte,
        )

    median = calculate_median(values)
    mad = calculate_mad(values, median)

    return BaselineCreate(
        station_id=station_id,
        median_30d=median,
        mad_30d=mad,
        berechnet_am=now,
        n_werte=n_werte,
    )
