"""
Classification of readings.

A reading is classified relative to the station baseline (median + MAD),
NOT via absolute thresholds. Natural background radiation
varies strongly by region (geology, elevation, soil composition).

Thresholds (binding):
- Normal:             value <= median + 3 × MAD
- Slightly elevated:  value <= median + 5 × MAD
- Clearly elevated:   value <= median + 10 × MAD
- Strongly elevated:  value >  median + 10 × MAD
- No statement:       no baseline (median/mad None or n_werte < 7)

Minimum spread: at least 10 % of the median counts as MAD. Otherwise, very quiet
stations (MAD 0.003 at median 0.109) were already marked as
"strongly elevated" at +28 %. With the lower bound, at least the following applies:
normal up to +30 %, slightly up to +50 %, clearly up to +100 %, strongly above that.

CPM stations: same logic, but the reference value is rohwert (CPM),
not wert_usvh.

The classification is NOT a warning service — it marks anomalies for
manual review, not for alarms.
"""

from datetime import datetime, timezone
from typing import Optional

from app.schemas.baseline import BaselineCreate
from app.schemas.classification import ClassificationRead
from app.schemas.measurement import MeasurementCreate

# Binding thresholds (× MAD above median).
SCHWELL_FAKTOREN = {
    "normal": 3,
    "leicht_erhoeht": 5,
    "deutlich_erhoeht": 10,
}

# Lower bound of the spread, relative to the median.
MIN_MAD_ANTEIL = 0.10

# Classification values as a set (for validation).
EINSTUFUNG_VALUES = frozenset(
    {"normal", "leicht_erhoeht", "deutlich_erhoeht", "stark_erhoeht", "keine_aussage"}
)


def classify(
    measurement: MeasurementCreate,
    baseline: BaselineCreate,
) -> ClassificationRead:
    """
    Classifies a reading relative to the baseline.

    Parameters:
        measurement: The measurement to check.
        baseline: The baseline of the station (median + MAD, 30 days).

    Returns: ClassificationRead with einstufung and baseline data.

    Special cases:
    - No baseline (median_30d=None or mad_30d=None or n_werte<7):
      → "keine_aussage"
    - MAD=0 and median=0 (otherwise the minimum spread applies):
      → "normal" if wert==median, otherwise "stark_erhoeht" (any deviation
        is significant at 0 spread). However: to avoid false alarms with
        rounded values, for MAD=0 and wert<=median
        → "normal", wert>median → "stark_erhoeht" (conservative).
    - wert_usvh=None (CPM): use rohwert as the reference value.
    """
    station_id = measurement.station_id or 0

    # No valid baseline → no statement.
    if (
        baseline.median_30d is None
        or baseline.mad_30d is None
        or baseline.n_werte < 7
    ):
        return ClassificationRead(
            station_id=station_id,
            einstufung="keine_aussage",
            median_30d=baseline.median_30d,
            mad_30d=baseline.mad_30d,
            n_werte=baseline.n_werte,
        )

    # Extract the reference value (µSv/h or CPM rohwert).
    wert = measurement.wert_usvh if measurement.wert_usvh is not None else measurement.rohwert

    median = baseline.median_30d
    mad = max(baseline.mad_30d, MIN_MAD_ANTEIL * median)

    # MAD=0 only remains possible with median 0 (all values 0).
    if mad == 0:
        if wert <= median:
            einstufung = "normal"
        else:
            einstufung = "stark_erhoeht"
        return ClassificationRead(
            station_id=station_id,
            einstufung=einstufung,
            median_30d=median,
            mad_30d=baseline.mad_30d,
            n_werte=baseline.n_werte,
        )

    # Calculate thresholds (excess above median).
    delta = wert - median
    if delta <= 0:
        # Value below or equal to median → normal.
        einstufung = "normal"
    elif delta <= SCHWELL_FAKTOREN["normal"] * mad:
        einstufung = "normal"
    elif delta <= SCHWELL_FAKTOREN["leicht_erhoeht"] * mad:
        einstufung = "leicht_erhoeht"
    elif delta <= SCHWELL_FAKTOREN["deutlich_erhoeht"] * mad:
        einstufung = "deutlich_erhoeht"
    else:
        einstufung = "stark_erhoeht"

    return ClassificationRead(
        station_id=station_id,
        einstufung=einstufung,
        median_30d=median,
        mad_30d=baseline.mad_30d,
        n_werte=baseline.n_werte,
    )


def classify_value(
    wert: Optional[float],
    median: Optional[float],
    mad: Optional[float],
    n_werte: int,
    station_id: int = 0,
) -> ClassificationRead:
    """
    Helper function: classification without a MeasurementCreate object.

    Uses classify() with dummy objects. Handy for tests and
    API endpoints that only have values.
    """
    dummy_meas = MeasurementCreate(
        station_id=station_id,
        zeitstempel="2026-12-05T00:00:00Z",
        rohwert=wert if wert is not None else 0.0,
        roheinheit="µSv/h",
        wert_usvh=wert,
        qualitaetsflag="raw_ok",
        source_id="dummy",
    )
    dummy_bl = BaselineCreate(
        station_id=station_id,
        median_30d=median,
        mad_30d=mad,
        berechnet_am=datetime.now(timezone.utc),
        n_werte=n_werte,
    )
    return classify(dummy_meas, dummy_bl)
