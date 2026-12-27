"""
Tests for the baseline calculation (app/ingest/baseline.py).

Tests median/MAD calculation, filtering by qualitaetsflag, time window,
CPM vs. µSv/h, and the < 7 values rule.
"""

from datetime import datetime, timedelta, timezone

from app.ingest.baseline import (
    BASELINE_WINDOW_DAYS,
    MIN_WERTE_FOR_BASELINE,
    calculate_baseline,
    calculate_mad,
    calculate_median,
)
from app.schemas.measurement import MeasurementCreate


NOW = datetime(2026, 12, 5, 12, 0, 0, tzinfo=timezone.utc)


def _make_meas(
    wert_usvh,
    flag="raw_ok",
    rohwert=None,
    roheinheit="µSv/h",
    source_id="bfs_odl",
    days_ago=0,
):
    """Helper function: create a MeasurementCreate."""
    ts = NOW - timedelta(days=days_ago)
    if rohwert is None:
        rohwert = wert_usvh if wert_usvh is not None else 0.0
    return MeasurementCreate(
        zeitstempel=ts.strftime("%Y-%m-%dT%H:%M:%SZ"),
        rohwert=rohwert,
        roheinheit=roheinheit,
        wert_usvh=wert_usvh,
        qualitaetsflag=flag,
        source_id=source_id,
    )


# --- calculate_median / calculate_mad ---


def test_median_simple():
    assert calculate_median([1.0, 2.0, 3.0]) == 2.0


def test_median_empty():
    assert calculate_median([]) is None


def test_mad_simple():
    """MAD of [1,2,3]: median=2, deviations=[1,0,1], median=1."""
    assert calculate_mad([1.0, 2.0, 3.0], 2.0) == 1.0


def test_mad_empty():
    assert calculate_mad([], 2.0) is None


def test_mad_none_median():
    assert calculate_mad([1.0, 2.0], None) is None


# --- calculate_baseline ---


def test_baseline_normal():
    """10 measurements around 0.1 µSv/h → median≈0.1, n_werte=10."""
    meas = [_make_meas(0.1 + 0.01 * i, days_ago=i) for i in range(10)]
    bl = calculate_baseline(1, meas, now=NOW)
    assert bl.n_werte == 10
    assert bl.median_30d is not None
    assert abs(bl.median_30d - 0.145) < 0.01


def test_baseline_too_few_values():
    """Only 5 measurements → no baseline (n_werte < 7)."""
    meas = [_make_meas(0.1, days_ago=i) for i in range(5)]
    bl = calculate_baseline(1, meas, now=NOW)
    assert bl.n_werte == 5
    assert bl.median_30d is None
    assert bl.mad_30d is None


def test_baseline_exactly_7_values():
    """Exactly 7 measurements → baseline is calculated."""
    meas = [_make_meas(0.1, days_ago=i) for i in range(7)]
    bl = calculate_baseline(1, meas, now=NOW)
    assert bl.n_werte == 7
    assert bl.median_30d == 0.1


def test_baseline_filters_rejected_flags():
    """rejected_negative and stale are NOT included."""
    meas = [
        _make_meas(0.1, flag="raw_ok", days_ago=0),
        _make_meas(0.1, flag="raw_ok", days_ago=1),
        _make_meas(0.1, flag="raw_ok", days_ago=2),
        _make_meas(-5.0, flag="rejected_negative", days_ago=3),
        _make_meas(0.1, flag="stale", days_ago=4),
        _make_meas(0.1, flag="raw_ok", days_ago=5),
        _make_meas(0.1, flag="raw_ok", days_ago=6),
        _make_meas(0.1, flag="converted_from_nSvh", days_ago=7),
    ]
    bl = calculate_baseline(1, meas, now=NOW)
    # Only 6 valid ones (raw_ok + converted) → < 7 → no baseline
    assert bl.n_werte == 6
    assert bl.median_30d is None


def test_baseline_filters_old_measurements():
    """Measurements older than 30 days are excluded."""
    meas = [_make_meas(0.1, days_ago=i) for i in range(10)]
    # All 10 within 30 days
    bl = calculate_baseline(1, meas, now=NOW)
    assert bl.n_werte == 10
    # Now with 5 measurements older than 30 days
    old_meas = [_make_meas(0.1, days_ago=40 + i) for i in range(5)]
    bl2 = calculate_baseline(1, meas + old_meas, now=NOW)
    # The old ones are filtered out → only 10
    assert bl2.n_werte == 10


def test_baseline_cpm_uses_rohwert():
    """CPM measurements (wert_usvh=None) use rohwert as the reference value."""
    meas = [
        _make_meas(None, flag="cpm_relative", rohwert=50.0 + i, roheinheit="cpm", days_ago=i)
        for i in range(10)
    ]
    bl = calculate_baseline(1, meas, now=NOW)
    assert bl.n_werte == 10
    assert bl.median_30d is not None
    assert abs(bl.median_30d - 54.5) < 0.01  # median of 50..59


def test_baseline_mad_robust_to_outlier():
    """MAD is robust against outliers — one extreme value does not distort it."""
    meas = [_make_meas(0.1, days_ago=i) for i in range(10)]
    # Mix in one outlier (accepted as raw_ok, but MAD is robust)
    meas.append(_make_meas(500.0, flag="raw_ok", days_ago=5))
    bl = calculate_baseline(1, meas, now=NOW)
    assert bl.n_werte == 11
    # Median stays ~0.1, MAD stays small (robust)
    assert abs(bl.median_30d - 0.1) < 0.01
    assert bl.mad_30d is not None
    assert bl.mad_30d < 0.05  # small, despite the 500 outlier


def test_baseline_window_default_30_days():
    """Default time window is 30 days."""
    assert BASELINE_WINDOW_DAYS == 30


def test_baseline_min_werte_is_7():
    """Minimum number of values is 7."""
    assert MIN_WERTE_FOR_BASELINE == 7


def test_baseline_filters_negative_values():
    """Negative values (even with the raw_ok flag) are excluded."""
    meas = [_make_meas(0.1, days_ago=i) for i in range(7)]
    # Negative values are filtered out (not physical)
    meas.append(_make_meas(-1.0, flag="raw_ok", days_ago=3))
    bl = calculate_baseline(1, meas, now=NOW)
    # 8 measurements, but 1 negative → 7 valid
    assert bl.n_werte == 7
    assert bl.median_30d == 0.1


def test_baseline_mixed_units_separate():
    """
    µSv/h and CPM in the same station: both are included, but on
    different scales. In practice a station should have only one
    unit. Here we test that both are accepted.
    """
    meas = [
        _make_meas(0.1, flag="raw_ok", days_ago=i) for i in range(7)
    ] + [
        _make_meas(None, flag="cpm_relative", rohwert=50.0, roheinheit="cpm", days_ago=i)
        for i in range(7)
    ]
    bl = calculate_baseline(1, meas, now=NOW)
    assert bl.n_werte == 14
    # Median is mixed — the main thing is that it does not crash and n_werte is right.
