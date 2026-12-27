"""
Tests for the duplicate detection (app/ingest/duplicate.py).

Tests the 3 cases (gleicher_ort, werte_ueberlappend, koordinaten_nah),
Haversine distance, configurable thresholds and deduplication.
"""

import math

import pytest

from app.ingest.duplicate import (
    SCHWELL_GLEICHER_ORT_M,
    SCHWELL_KOORDINATEN_NAH_M,
    SCHWELL_WERTE_UEBERLAPPUNG_PCT,
    find_duplicates,
    find_gleicher_ort,
    find_koordinaten_nah,
    find_werte_ueberlappend,
    haversine_m,
)
from app.schemas.station import StationCreate


def _st(lat, lon, source_id="bfs_odl", name="Test"):
    return StationCreate(
        source_id=source_id,
        name=name,
        lat=lat,
        lon=lon,
        station_key=f"{lat},{lon}",
    )


# --- haversine_m ---


def test_haversine_zero_distance():
    """Same coordinates → 0 m."""
    assert haversine_m(50.0, 10.0, 50.0, 10.0) == pytest.approx(0.0, abs=0.1)


def test_haversine_known_distance():
    """Berlin (52.52, 13.405) → Munich (48.137, 11.575) ≈ 504 km."""
    dist = haversine_m(52.52, 13.405, 48.137, 11.575)
    # approx. 504 km, tolerance ±5 km
    assert 499_000 < dist < 510_000


def test_haversine_antipode():
    """Antipode (diametrically opposite point) ≈ half the Earth's circumference."""
    dist = haversine_m(0.0, 0.0, 0.0, 180.0)
    # Half the Earth's circumference ≈ π × 6,371,000 ≈ 20,015,086 m
    assert abs(dist - math.pi * 6_371_000) < 100_000


# --- Case 1: gleicher_ort ---


def test_gleicher_ort_finds_close_pair():
    """Two stations < 100 m → gleicher_ort."""
    # ~50 m apart (same latitude, slightly shifted longitude)
    stations = [_st(50.0, 10.0, name="A"), _st(50.0, 10.0005, name="B")]
    results = find_gleicher_ort(stations, station_ids=[1, 2])
    assert len(results) == 1
    assert results[0].typ == "gleicher_ort"
    assert results[0].station_a == 1
    assert results[0].station_b == 2
    assert results[0].distanz_m < 100


def test_gleicher_ort_no_close_pair():
    """Two stations > 100 m → not a duplicate."""
    stations = [_st(50.0, 10.0, name="A"), _st(50.0, 11.0, name="B")]
    results = find_gleicher_ort(stations, station_ids=[1, 2])
    assert len(results) == 0


def test_gleicher_ort_configurable_threshold():
    """Threshold configurable: 500 m finds more."""
    stations = [_st(50.0, 10.0, name="A"), _st(50.0, 10.001, name="B")]
    # ~70 m → below the 100 m default
    results_default = find_gleicher_ort(stations, station_ids=[1, 2])
    assert len(results_default) == 1
    # With a 10 m threshold → not a duplicate
    results_strict = find_gleicher_ort(stations, station_ids=[1, 2], schwelle_m=10.0)
    assert len(results_strict) == 0


def test_gleicher_ort_pair_ordering():
    """Smaller ID first (station_a < station_b)."""
    stations = [_st(50.0, 10.0, name="A"), _st(50.0, 10.0005, name="B")]
    results = find_gleicher_ort(stations, station_ids=[5, 3])
    assert results[0].station_a == 3
    assert results[0].station_b == 5


# --- Case 2: werte_ueberlappend ---


def test_werte_ueberlappend_high_correlation():
    """Two strongly correlated time series → werte_ueberlappend."""
    a = [0.1, 0.12, 0.11, 0.13, 0.1, 0.14, 0.12]
    b = [0.11, 0.13, 0.12, 0.14, 0.11, 0.15, 0.13]
    result = find_werte_ueberlappend(1, 2, a, b)
    assert result is not None
    assert result.typ == "werte_ueberlappend"
    assert result.schwellen_konfig["korrelation_gemessen"] > 0.8


def test_werte_ueberlappend_low_correlation():
    """Low correlation → not a duplicate."""
    a = [0.1, 0.2, 0.05, 0.3, 0.15]
    b = [0.5, 0.01, 0.4, 0.02, 0.45]
    result = find_werte_ueberlappend(1, 2, a, b)
    assert result is None


def test_werte_ueberlappend_too_few_values():
    """< 2 values → None."""
    result = find_werte_ueberlappend(1, 2, [0.1], [0.1])
    assert result is None


def test_werte_ueberlappend_zero_variance():
    """Identical constant lists → perfect correlation (1.0) → duplicate."""
    result = find_werte_ueberlappend(1, 2, [0.1, 0.1, 0.1], [0.1, 0.1, 0.1])
    # Two identical constant time series overlap perfectly.
    assert result is not None
    assert result.typ == "werte_ueberlappend"
    assert result.schwellen_konfig["korrelation_gemessen"] >= 0.99


# --- Case 3: koordinaten_nah ---


def test_koordinaten_nah_finds_near_pair():
    """Two stations < 25 km → koordinaten_nah (without measurements, distance only)."""
    # ~5 km apart
    stations = [_st(50.0, 10.0, name="A"), _st(50.0, 10.05, name="B")]
    results = find_koordinaten_nah(stations, station_ids=[1, 2])
    assert len(results) == 1
    assert results[0].typ == "koordinaten_nah"
    assert results[0].distanz_m < 25000


def test_koordinaten_nah_no_far_pair():
    """Stations > 25 km → no koordinaten_nah."""
    stations = [_st(50.0, 10.0, name="A"), _st(51.0, 11.0, name="B")]
    results = find_koordinaten_nah(stations, station_ids=[1, 2])
    assert len(results) == 0


def test_koordinaten_nah_with_correlation():
    """With measurements and correlation > 60% → link created."""
    stations = [_st(50.0, 10.0, name="A"), _st(50.0, 10.05, name="B")]
    a = [0.1, 0.12, 0.11, 0.13, 0.1, 0.14, 0.12]
    b = [0.11, 0.13, 0.12, 0.14, 0.11, 0.15, 0.13]
    results = find_koordinaten_nah(
        stations, station_ids=[1, 2], messungen_a=a, messungen_b=b
    )
    assert len(results) == 1
    assert "korrelation_gemessen" in results[0].schwellen_konfig


def test_koordinaten_nah_low_correlation_skipped():
    """With measurements but correlation < 60% → no link."""
    stations = [_st(50.0, 10.0, name="A"), _st(50.0, 10.05, name="B")]
    a = [0.1, 0.2, 0.05, 0.3, 0.15]
    b = [0.5, 0.01, 0.4, 0.02, 0.45]
    results = find_koordinaten_nah(
        stations, station_ids=[1, 2], messungen_a=a, messungen_b=b
    )
    assert len(results) == 0


# --- find_duplicates (combined) ---


def test_find_duplicates_gleicher_and_nah():
    """3 stations: 2 very close (< 100 m), 1 farther away (< 25 km)."""
    stations = [
        _st(50.0, 10.0, name="A"),
        _st(50.0, 10.0005, name="B"),  # ~40 m from A → gleicher_ort
        _st(50.0, 10.05, name="C"),    # ~3.5 km from A → koordinaten_nah
    ]
    results = find_duplicates(stations, station_ids=[1, 2, 3])
    types = [(r.station_a, r.station_b, r.typ) for r in results]
    # A-B gleicher_ort, A-C koordinaten_nah, B-C koordinaten_nah
    assert ("gleicher_ort" in [t[2] for t in types])
    assert ("koordinaten_nah" in [t[2] for t in types])


def test_find_duplicates_no_duplicates():
    """3 stations far apart → no duplicates."""
    stations = [
        _st(50.0, 10.0, name="Berlin"),
        _st(48.1, 11.5, name="München"),
        _st(53.5, 10.0, name="Hamburg"),
    ]
    results = find_duplicates(stations, station_ids=[1, 2, 3])
    assert len(results) == 0


def test_find_duplicates_gleicher_not_duplicated_as_nah():
    """A gleicher_ort pair is not additionally reported as koordinaten_nah."""
    stations = [_st(50.0, 10.0, name="A"), _st(50.0, 10.0005, name="B")]
    results = find_duplicates(stations, station_ids=[1, 2])
    # Only one link (gleicher_ort), not additionally koordinaten_nah
    assert len(results) == 1
    assert results[0].typ == "gleicher_ort"


# --- Threshold values ---


def test_schwellen_defaults():
    """Default thresholds."""
    assert SCHWELL_GLEICHER_ORT_M == 100.0
    assert SCHWELL_KOORDINATEN_NAH_M == 25000.0
    assert SCHWELL_WERTE_UEBERLAPPUNG_PCT == 0.8
