"""
Duplicate detection for stations.

Three cases:
  1. gleicher_ort:        Stations at the same location (< 100 m).
  2. werte_ueberlappend:  Time series correlate > 80% over 7 days.
  3. koordinaten_nah:     Stations < 25 km apart AND correlation > 60%
                          over 7 days.

The distance calculation uses the haversine formula (great circle, WGS84),
so that duplicate detection also works without PostGIS.

The thresholds are configurable.

Note: This implementation works on StationCreate lists (in-memory).
The DB variant will later use PostGIS ST_Distance + ST_DWithin.
"""

import math
from typing import List, Optional, Tuple

from app.schemas.duplicate import DuplicateLinkCreate
from app.schemas.station import StationCreate

# Default thresholds
SCHWELL_GLEICHER_ORT_M = 100.0       # Case 1: < 100 m
SCHWELL_KOORDINATEN_NAH_M = 25000.0  # Case 3: < 25 km
SCHWELL_WERTE_UEBERLAPPUNG_PCT = 0.8  # Case 2: > 80% correlation
SCHWELL_KOORDINATEN_NAH_PCT = 0.6     # Case 3: > 60% correlation
SCHWELL_ZEITFENSTER_TAGE = 7          # Case 2/3: 7 days

EARTH_RADIUS_M = 6_371_000.0  # WGS84 mean radius in meters


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """
    Great-circle distance between two WGS84 coordinates in meters.

    Haversine formula:
        a = sin²(Δlat/2) + cos(lat1)·cos(lat2)·sin²(Δlon/2)
        c = 2·atan2(√a, √(1−a))
        d = R·c
    """
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlam = math.radians(lon2 - lon1)

    a = (
        math.sin(dphi / 2) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2) ** 2
    )
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return EARTH_RADIUS_M * c


def _station_pair_id(a: int, b: int) -> Tuple[int, int]:
    """Sorts a pair of stations (smaller ID first, for the unique constraint)."""
    return (a, b) if a <= b else (b, a)


def find_gleicher_ort(
    stations: List[StationCreate],
    station_ids: Optional[List[int]] = None,
    schwelle_m: float = SCHWELL_GLEICHER_ORT_M,
) -> List[DuplicateLinkCreate]:
    """
    Case 1: Stations at the same location (< schwelle_m, default 100 m).

    Compares all stations pairwise (O(n²)). Acceptable for tests;
    for > 10,000 stations a spatial index (PostGIS) later.

    Parameters:
        stations: List of all stations.
        station_ids: IDs of the stations (parallel to stations). If None,
                     1-based indices are used.
        schwelle_m: Distance threshold in meters (default 100).
    """
    ids = station_ids if station_ids is not None else list(range(1, len(stations) + 1))
    results: List[DuplicateLinkCreate] = []
    n = len(stations)

    for i in range(n):
        for j in range(i + 1, n):
            s_a, s_b = stations[i], stations[j]
            dist = haversine_m(s_a.lat, s_a.lon, s_b.lat, s_b.lon)
            if dist < schwelle_m:
                a_id, b_id = _station_pair_id(ids[i], ids[j])
                results.append(
                    DuplicateLinkCreate(
                        station_a=a_id,
                        station_b=b_id,
                        typ="gleicher_ort",
                        distanz_m=round(dist, 1),
                        schwellen_konfig={"distanz_schwelle_m": schwelle_m},
                    )
                )
    return results


def find_koordinaten_nah(
    stations: List[StationCreate],
    station_ids: Optional[List[int]] = None,
    schwelle_m: float = SCHWELL_KOORDINATEN_NAH_M,
    korrelation_pct: float = SCHWELL_KOORDINATEN_NAH_PCT,
    messungen_a=None,
    messungen_b=None,
) -> List[DuplicateLinkCreate]:
    """
    Case 3: Stations < schwelle_m apart (default 25 km).

    The correlation part (> 60% over 7 days) requires measurement time series.
    Without measurements (messungen_a/b=None), only the distance is checked and
    marked as provisional (schwellen_konfig without korrelation_gemessen).
    With measurements: calculate the Pearson correlation; the link is
    only created if > korrelation_pct.

    Note: The correlation is simplified (Pearson over paired
    timestamps). This can be refined in SQL.
    """
    ids = station_ids if station_ids is not None else list(range(1, len(stations) + 1))
    results: List[DuplicateLinkCreate] = []
    n = len(stations)

    for i in range(n):
        for j in range(i + 1, n):
            s_a, s_b = stations[i], stations[j]
            dist = haversine_m(s_a.lat, s_a.lon, s_b.lat, s_b.lon)
            if dist < schwelle_m:
                # Correlation only if measurements are present
                korr = None
                if messungen_a is not None and messungen_b is not None:
                    korr = _pearson_correlation(messungen_a, messungen_b)

                if korr is not None and korr < korrelation_pct:
                    continue  # Distance ok, but correlation too low

                a_id, b_id = _station_pair_id(ids[i], ids[j])
                config = {
                    "distanz_schwelle_m": schwelle_m,
                    "korrelation_schwelle_pct": korrelation_pct,
                }
                if korr is not None:
                    config["korrelation_gemessen"] = round(korr, 3)
                results.append(
                    DuplicateLinkCreate(
                        station_a=a_id,
                        station_b=b_id,
                        typ="koordinaten_nah",
                        distanz_m=round(dist, 1),
                        schwellen_konfig=config,
                    )
                )
    return results


def _pearson_correlation(x: List[float], y: List[float]) -> Optional[float]:
    """
    Pearson correlation coefficient between two lists of values.

    Requires lists of equal length. None for < 2 pairs or 0 variance.
    """
    n = min(len(x), len(y))
    if n < 2:
        return None
    x = x[:n]
    y = y[:n]
    mean_x = sum(x) / n
    mean_y = sum(y) / n
    cov = sum((xi - mean_x) * (yi - mean_y) for xi, yi in zip(x, y))
    var_x = sum((xi - mean_x) ** 2 for xi in x)
    var_y = sum((yi - mean_y) ** 2 for yi in y)
    if var_x == 0 or var_y == 0:
        return None
    return cov / math.sqrt(var_x * var_y)


def find_werte_ueberlappend(
    station_id_a: int,
    station_id_b: int,
    werte_a: List[float],
    werte_b: List[float],
    korrelation_pct: float = SCHWELL_WERTE_UEBERLAPPUNG_PCT,
) -> Optional[DuplicateLinkCreate]:
    """
    Case 2: Time series correlate > 80% (default).

    Expects two lists of values (paired by timestamp).
    Returns: DuplicateLinkCreate if correlation > threshold, otherwise None.
    """
    korr = _pearson_correlation(werte_a, werte_b)
    if korr is None or korr < korrelation_pct:
        return None
    a_id, b_id = _station_pair_id(station_id_a, station_id_b)
    return DuplicateLinkCreate(
        station_a=a_id,
        station_b=b_id,
        typ="werte_ueberlappend",
        distanz_m=None,
        schwellen_konfig={
            "korrelation_schwelle_pct": korrelation_pct,
            "korrelation_gemessen": round(korr, 3),
        },
    )


def find_duplicates(
    stations: List[StationCreate],
    station_ids: Optional[List[int]] = None,
    schwelle_gleicher_ort_m: float = SCHWELL_GLEICHER_ORT_M,
    schwelle_koordinaten_nah_m: float = SCHWELL_KOORDINATEN_NAH_M,
) -> List[DuplicateLinkCreate]:
    """
    Finds all duplicates (case 1 + case 3 without correlation).

    Case 2 (werte_ueberlappend) requires measurement time series and is called
    separately (find_werte_ueberlappend). This function covers case 1
    (gleicher_ort) and case 3 (koordinaten_nah, distance only).

    Deduplicated: each pair appears at most once per type.
    """
    results: List[DuplicateLinkCreate] = []
    results.extend(
        find_gleicher_ort(stations, station_ids, schwelle_gleicher_ort_m)
    )
    # Case 3 only for pairs that are NOT already gleicher_ort
    # (otherwise nearby stations would be reported twice).
    nah = find_koordinaten_nah(stations, station_ids, schwelle_koordinaten_nah_m)
    gleicher_pairs = {
        (r.station_a, r.station_b) for r in results if r.typ == "gleicher_ort"
    }
    for link in nah:
        pair = (link.station_a, link.station_b)
        if pair not in gleicher_pairs:
            results.append(link)
    return results
