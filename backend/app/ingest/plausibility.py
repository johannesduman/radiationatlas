"""
Plausibility filters for readings.

Centralized helper functions that can be used by adapters or the
pipeline. The simple filters (negative, future timestamp)
are already integrated in BaseAdapter.validate(). This module offers
additional functions for:

- Outlier detection against a baseline (median + MAD)
- 0/0 coordinate check (for stations)
- Threshold validation

The classification (normal/elevated/strong) is in app.ingest.classification.
"""

from typing import Optional

# absolute threshold: values > 50 µSv/h are very likely
# measurement errors or device sentinels (natural background radiation < 1 µSv/h,
# the BfS color class ends at 0.60 µSv/h; 50 µSv/h ≈ 50× background).
# Real nuclear incidents can produce high values — these are flagged
# (rejected_outlier), excluded from the baseline, shown on the map with
# a warning ("unusual value, verify manually") and reported by mail
# (ingest/mailer.py).
# Since 2026-12-24 (previously 1000); display with
# warning since 2026-12-26. The faulty Safecast value 9.99 µSv/h is below this;
# it is caught by adapters/safecast.py.
ABSOLUTE_OUTLIER_THRESHOLD_USVH = 50.0


def is_absolute_outlier(wert_usvh: Optional[float]) -> bool:
    """
    Checks whether a µSv/h value exceeds the absolute outlier threshold.

    CPM values (wert_usvh=None) are NOT flagged as outliers — they have
    a different scale and are handled separately.
    """
    if wert_usvh is None:
        return False
    return wert_usvh > ABSOLUTE_OUTLIER_THRESHOLD_USVH


def is_zero_coord(lat: Optional[float], lon: Optional[float]) -> bool:
    """
    Checks whether coordinates hit the Null Island point (0, 0) in the Gulf of
    Guinea. This typically happens when missing coordinates are replaced
    by 0.

    Only exactly (0, 0) counts as Null Island — individual stations on the
    equator or prime meridian are legitimate and are not rejected.
    """
    if lat is None or lon is None:
        return False
    return lat == 0.0 and lon == 0.0


def is_outlier_vs_baseline(
    wert: Optional[float],
    median: Optional[float],
    mad: Optional[float],
    factor: float = 100.0,
) -> bool:
    """
    Checks whether a value is > factor × MAD above the median.

    Default factor=100: A value that is more than 100× MAD above the median
    is an extreme outlier (e.g. sensor defect). The
    classification thresholds (3/5/10 × MAD) are less strict and are located
    in classification.py.

    If median/mad are None (no baseline), False is returned
    — without a baseline no relative outlier can be determined.
    """
    if wert is None or median is None or mad is None:
        return False
    if mad <= 0:
        return False
    return wert > median + factor * mad
