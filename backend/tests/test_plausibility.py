"""
Tests for the plausibility module (app/ingest/plausibility.py) and
the extended validate() method in BaseAdapter.
"""

from app.adapters.bfs import BfsAdapter
from app.ingest.plausibility import (
    ABSOLUTE_OUTLIER_THRESHOLD_USVH,
    is_absolute_outlier,
    is_outlier_vs_baseline,
    is_zero_coord,
)
from app.schemas.measurement import MeasurementCreate


# --- is_absolute_outlier ---


def test_is_absolute_outlier_above_threshold():
    """A value > 50 µSv/h is an outlier."""
    assert is_absolute_outlier(60.0) is True


def test_is_absolute_outlier_at_threshold():
    """A value of exactly 50 is NOT an outlier (strictly greater)."""
    assert is_absolute_outlier(50.0) is False


def test_is_absolute_outlier_normal_value():
    """A normal background value (0.1 µSv/h) is not an outlier."""
    assert is_absolute_outlier(0.1) is False


def test_is_absolute_outlier_none_value():
    """CPM values (wert_usvh=None) are not marked as outliers."""
    assert is_absolute_outlier(None) is False


def test_threshold_value():
    """Threshold is 50 µSv/h (lowered 2026-12-24, previously 1000)."""
    assert ABSOLUTE_OUTLIER_THRESHOLD_USVH == 50.0


# --- is_zero_coord ---


def test_is_zero_coord_exact_zero():
    """(0, 0) is Null Island."""
    assert is_zero_coord(0.0, 0.0) is True


def test_is_zero_coord_lat_only():
    """Only lat=0 is NOT Null Island (legitimate on the equator)."""
    assert is_zero_coord(0.0, 10.0) is False


def test_is_zero_coord_lon_only():
    """Only lon=0 is NOT Null Island (legitimate on the prime meridian)."""
    assert is_zero_coord(50.0, 0.0) is False


def test_is_zero_coord_normal():
    """Normal coordinates are not Null Island."""
    assert is_zero_coord(50.0, 10.0) is False


def test_is_zero_coord_none():
    """None coordinates are not Null Island."""
    assert is_zero_coord(None, None) is False


# --- is_outlier_vs_baseline ---


def test_outlier_vs_baseline_above():
    """A value > median + 100×MAD is an outlier."""
    # median=0.1, mad=0.02, 100×MAD=2.0, threshold=2.1
    assert is_outlier_vs_baseline(3.0, 0.1, 0.02) is True


def test_outlier_vs_baseline_below():
    """A value <= median + 100×MAD is not an outlier."""
    assert is_outlier_vs_baseline(1.0, 0.1, 0.02) is False


def test_outlier_vs_baseline_no_baseline():
    """Without a baseline (None), not an outlier."""
    assert is_outlier_vs_baseline(3.0, None, 0.02) is False
    assert is_outlier_vs_baseline(3.0, 0.1, None) is False


def test_outlier_vs_baseline_mad_zero():
    """MAD=0 (no spread) → not an outlier (avoids division/overflow)."""
    assert is_outlier_vs_baseline(3.0, 0.1, 0.0) is False


def test_outlier_vs_baseline_cpm_none():
    """wert=None (CPM) → not an outlier."""
    assert is_outlier_vs_baseline(None, 0.1, 0.02) is False


# --- validate() outlier integration (BfS as test adapter) ---


def _make_measurement(wert_usvh) -> MeasurementCreate:
    """Helper: MeasurementCreate with the given wert_usvh."""
    if wert_usvh is None:
        return MeasurementCreate(
            zeitstempel="2026-12-05T00:00:00Z",
            rohwert=46.0,
            roheinheit="cpm",
            qualitaetsflag="cpm_relative",
            source_id="safecast",
        )
    return MeasurementCreate(
        zeitstempel="2026-12-05T00:00:00Z",
        rohwert=wert_usvh,
        roheinheit="µSv/h",
        wert_usvh=wert_usvh,
        qualitaetsflag="raw_ok",
        source_id="bfs_odl",
    )


def test_validate_outlier_above_threshold():
    """validate() sets rejected_outlier for wert_usvh > 50."""
    adapter = BfsAdapter()
    m = _make_measurement(2000.0)
    result = adapter.validate(m)
    assert result.qualitaetsflag == "rejected_outlier"


def test_validate_outlier_sentinel_999():
    """A Safecast-like sentinel of 9.99 µSv/h stays raw_ok below the threshold
    (the threshold catches device errors > 50; 9.99 is unusually high but
    not physically impossible — in line with the decision of 2026-12-24:
    no rejection below 50, the MAD logic handles classification)."""
    adapter = BfsAdapter()
    m = _make_measurement(9.99)
    result = adapter.validate(m)
    assert result.qualitaetsflag == "raw_ok"


def test_validate_outlier_normal_value():
    """validate() leaves a normal value at raw_ok."""
    adapter = BfsAdapter()
    m = _make_measurement(0.15)
    result = adapter.validate(m)
    assert result.qualitaetsflag == "raw_ok"


def test_validate_cpm_not_checked_for_outlier():
    """validate() does not check CPM values (wert_usvh=None) for outliers."""
    adapter = BfsAdapter()
    m = _make_measurement(None)
    result = adapter.validate(m)
    # cpm_relative stays, does not become rejected_outlier
    assert result.qualitaetsflag == "cpm_relative"


def test_validate_outlier_at_threshold():
    """A value of exactly 50 is NOT marked as an outlier (strictly greater)."""
    adapter = BfsAdapter()
    m = _make_measurement(50.0)
    result = adapter.validate(m)
    assert result.qualitaetsflag == "raw_ok"
