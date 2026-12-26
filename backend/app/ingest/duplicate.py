"""
Duplikat-Erkennung fuer Stationen.

Drei Faelle:
  1. gleicher_ort:        Stationen am selben Standort (< 100 m).
  2. werte_ueberlappend:  Zeitreihen korrelieren > 80% über 7 Tage.
  3. koordinaten_nah:     Stationen < 25 km entfernt UND Korrelation > 60%
                          über 7 Tage.

Die Distanzberechnung nutzt die Haversine-Formel (Great-Circle, WGS84),
damit Duplikat-Erkennung auch ohne PostGIS funktioniert.

Die Schwellen sind konfigurierbar.

Hinweis: Diese Implementierung arbeitet auf StationCreate-Listen (InMemory).
Die DB-Variante nutzt spaeter PostGIS ST_Distance + ST_DWithin.
"""

import math
from typing import List, Optional, Tuple

from app.schemas.duplicate import DuplicateLinkCreate
from app.schemas.station import StationCreate

# Default-Schwellen
SCHWELL_GLEICHER_ORT_M = 100.0       # Fall 1: < 100 m
SCHWELL_KOORDINATEN_NAH_M = 25000.0  # Fall 3: < 25 km
SCHWELL_WERTE_UEBERLAPPUNG_PCT = 0.8  # Fall 2: > 80% Korrelation
SCHWELL_KOORDINATEN_NAH_PCT = 0.6     # Fall 3: > 60% Korrelation
SCHWELL_ZEITFENSTER_TAGE = 7          # Fall 2/3: 7 Tage

EARTH_RADIUS_M = 6_371_000.0  # WGS84 mittlerer Radius in Metern


def haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """
    Great-Circle-Distanz zwischen zwei WGS84-Koordinaten in Metern.

    Haversine-Formel:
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
    """Sortiert ein Stationen-Paar (kleinere ID zuerst, fuer Unique-Constraint)."""
    return (a, b) if a <= b else (b, a)


def find_gleicher_ort(
    stations: List[StationCreate],
    station_ids: Optional[List[int]] = None,
    schwelle_m: float = SCHWELL_GLEICHER_ORT_M,
) -> List[DuplicateLinkCreate]:
    """
    Fall 1: Stationen am selben Standort (< schwelle_m, Default 100 m).

    Vergleicht alle Stationen paarweise (O(n²)). Fuer Tests akzeptabel;
    bei > 10.000 Stationen spaeter raeumlicher Index (PostGIS).

    Parameter:
        stations: Liste aller Stationen.
        station_ids: IDs der Stationen (parallel zu stations). Wenn None,
                     werden 1-basierte Indizes verwendet.
        schwelle_m: Distanzschwelle in Metern (Default 100).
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
    Fall 3: Stationen < schwelle_m entfernt (Default 25 km).

    Der Korrelations-Teil (> 60% über 7 Tage) erfordert Messzeitreihen.
    Ohne Messungen (messungen_a/b=None) wird nur die Distanz geprueft und
    als vorlaeufig markiert (schwellen_konfig ohne Korrelation).
    Mit Messungen: Pearson-Korrelation berechnen, nur bei > korrelation_pct
    wird der Link erzeugt.

    Hinweis: Die Korrelation ist vereinfacht (Pearson ueber gepaarte
    Zeitstempel). Das kann in SQL verfeinert werden.
    """
    ids = station_ids if station_ids is not None else list(range(1, len(stations) + 1))
    results: List[DuplicateLinkCreate] = []
    n = len(stations)

    for i in range(n):
        for j in range(i + 1, n):
            s_a, s_b = stations[i], stations[j]
            dist = haversine_m(s_a.lat, s_a.lon, s_b.lat, s_b.lon)
            if dist < schwelle_m:
                # Korrelation nur wenn Messungen vorhanden
                korr = None
                if messungen_a is not None and messungen_b is not None:
                    korr = _pearson_correlation(messungen_a, messungen_b)

                if korr is not None and korr < korrelation_pct:
                    continue  # Distanz ok, aber Korrelation zu niedrig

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
    Pearson-Korrelationskoeffizient zwischen zwei Wertelisten.

    Erfordert gleich lange Listen. None bei < 2 Paaren oder 0 Varianz.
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
    Fall 2: Zeitreihen korrelieren > 80% (Default).

    Erwartet zwei Wertelisten (gepaart nach Zeitstempel).
    Rueckgabe: DuplicateLinkCreate wenn Korrelation > Schwelle, sonst None.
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
    Findet alle Duplikate (Fall 1 + Fall 3 ohne Korrelation).

    Fall 2 (werte_ueberlappend) erfordert Messzeitreihen und wird separat
    aufgerufen (find_werte_ueberlappend). Diese Funktion deckt Fall 1
    (gleicher_ort) und Fall 3 (koordinaten_nah, nur Distanz) ab.

    Dedupliziert: Jedes Paar appears hoechstens einmal pro Typ.
    """
    results: List[DuplicateLinkCreate] = []
    results.extend(
        find_gleicher_ort(stations, station_ids, schwelle_gleicher_ort_m)
    )
    # Fall 3 nur fuer Paare, die NICHT bereits gleicher_ort sind
    # (sonst wuerden nahe Stationen doppelt gemeldet).
    nah = find_koordinaten_nah(stations, station_ids, schwelle_koordinaten_nah_m)
    gleicher_pairs = {
        (r.station_a, r.station_b) for r in results if r.typ == "gleicher_ort"
    }
    for link in nah:
        pair = (link.station_a, link.station_b)
        if pair not in gleicher_pairs:
            results.append(link)
    return results
