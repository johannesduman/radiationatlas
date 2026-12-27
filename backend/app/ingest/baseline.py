"""
Baseline calculation.

Median + MAD (Median Absolute Deviation) of the last 30 days per station.

- Median: robust central value (insensitive to outliers).
- MAD: robust measure of spread = median(|xi - median(x)|).
- Only measurements with qualitaetsflag in (raw_ok, converted_from_nSvh,
  converted_from_nGyh, cpm_relative) are included — rejected/stale
  values are not.
- CPM stations: median/MAD in CPM (wert_usvh is None, so use rohwert).
- At least 7 values for a valid baseline, otherwise None.

The calculation works on MeasurementCreate lists (in-memory, tests) or
later on DB queries.
"""

import statistics
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from app.schemas.baseline import BaselineCreate
from app.schemas.measurement import MeasurementCreate

# Allowed flags for the baseline calculation (valid readings).
VALID_FLAGS_FOR_BASELINE = frozenset(
    {
        "raw_ok",
        "converted_from_nSvh",
        "converted_from_nGyh",
        "cpm_relative",
    }
)

# Minimum number of values for a valid baseline.
MIN_WERTE_FOR_BASELINE = 7

# Window: last 30 days.
BASELINE_WINDOW_DAYS = 30


def calculate_median(values: List[float]) -> Optional[float]:
    """Median of a list of values. None for an empty list."""
    if not values:
        return None
    return statistics.median(values)


def calculate_mad(values: List[float], median: Optional[float]) -> Optional[float]:
    """
    MAD (Median Absolute Deviation) = median(|xi - median(x)|).
    None for an empty list or a None median.
    """
    if not values or median is None:
        return None
    deviations = [abs(v - median) for v in values]
    return statistics.median(deviations)


def _extract_value(m: MeasurementCreate) -> Optional[float]:
    """
    Extracts the reference value from a measurement.

    µSv/h measurements: wert_usvh (normalized).
    CPM measurements (wert_usvh=None): rohwert (CPM count rate).
    """
    if m.wert_usvh is not None:
        return m.wert_usvh
    # CPM or others: use rohwert (only comparable in relative terms).
    return m.rohwert


def calculate_baseline(
    station_id: int,
    measurements: List[MeasurementCreate],
    now: Optional[datetime] = None,
    window_days: int = BASELINE_WINDOW_DAYS,
) -> BaselineCreate:
    """
    Calculates the baseline (median + MAD) of a station.

    Filters the measurements:
    - only valid qualitaetsflags (see VALID_FLAGS_FOR_BASELINE)
    - only measurements of the last `window_days` days (from `now`)
    - only measurements with a non-negative value

    If < MIN_WERTE_FOR_BASELINE values remain after filtering,
    median_30d and mad_30d are set to None (classification "keine_aussage").

    Parameters:
        station_id: ID of the station.
        measurements: All measurements of the station (any period).
        now: Reference time (default: datetime.now(utc)). Injectable
             for tests.
        window_days: Time window in days (default 30).

    Returns: BaselineCreate with median_30d, mad_30d, berechnet_am, n_werte.
    """
    if now is None:
        now = datetime.now(timezone.utc)

    window_start = now - timedelta(days=window_days)

    values: List[float] = []
    for m in measurements:
        # Only valid flags.
        if m.qualitaetsflag not in VALID_FLAGS_FOR_BASELINE:
            continue
        # Only measurements within the time window (zeitstempel is an ISO string).
        try:
            ts = datetime.fromisoformat(m.zeitstempel.replace("Z", "+00:00"))
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)
        except (ValueError, AttributeError, TypeError):
            continue
        if ts < window_start or ts > now:
            continue
        # Extract the value.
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
