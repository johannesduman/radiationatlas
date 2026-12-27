"""
Safecast adapter for citizen measurement data (Safecast AirVote / Geiger counter).

Source: Safecast (https://safecast.org)
Endpoint: https://api.safecast.org/measurements.json
Format: REST JSON, list of measurement objects.
Unit: mostly CPM (Counts Per Minute) — count rate, NOT µSv/h.
    CPM is not converted to wert_usvh (relative trend only).
    Values reported in µSv/h are stored as such.
License: CC0 (Public Domain)

CORS note: The Safecast API restricts CORS to safecast.org.
    A server-side fetch via this backend is therefore necessary;
    direct browser access is not possible.
    For tests, fetch() is overridden (no network).

Mobile vs. fixed: Safecast also contains measurements taken on the move (Moving).
    Stations are formed via device_id
    (station_key = str(device_id)). Individual measurements without device_id
    or without lat/lon get station_key=None — the resolver
    skips them, station_id stays None. This is documented
    as "citizen measurement without a fixed station". A clustering heuristic
    for separating mobile and fixed stations is based on devicetype_id.
"""

import json
from datetime import datetime, timedelta, timezone
from typing import Any, List

import httpx

from app.adapters.base import BaseAdapter
from app.schemas.measurement import MeasurementCreate
from app.schemas.station import StationCreate


# Fetch window: slightly larger than the fetch interval (1 h).
FENSTER = timedelta(minutes=75)
# The API also returns temperature etc.; store only radiation units.
STRAHLUNGS_EINHEITEN = ("cpm", "usv", "µsv/h", "usvh", "µsv", "µsievert/h")

# Presumably a placeholder used by the devices, not confirmed by Safecast: exactly
# 9.99 µSv/h occurred up to 2026-12-25 only in rows with a wrong date (2027).
FEHLWERT_USVH = 9.99


def ohne_nutzernummer(daten: Any) -> Any:
    """Copy without the key ``user_id``, including in nested data."""
    if isinstance(daten, dict):
        return {k: ohne_nutzernummer(v) for k, v in daten.items() if k != "user_id"}
    if isinstance(daten, list):
        return [ohne_nutzernummer(v) for v in daten]
    return daten


def _nur_strahlung(messungen: List[dict]) -> List[dict]:
    return [
        m for m in messungen
        if (m.get("unit") or "").strip().lower() in STRAHLUNGS_EINHEITEN
    ]


class SafecastAdapter(BaseAdapter):
    """Adapter for Safecast CPM measurements (JSON REST)."""

    source_id: str = "safecast"
    endpoint: str = "https://api.safecast.org/measurements.json"

    async def fetch(self) -> Any:
        """
        Fetches only current measurements. Without ``captured_after`` the API returns
        25 arbitrary old records (test 2026-12-24: newest from 2021).
        """
        seit = datetime.now(timezone.utc) - FENSTER
        async with httpx.AsyncClient(timeout=self.timeout_sec) as client:
            response = await client.get(
                self.endpoint,
                params={
                    "captured_after": seit.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "per_page": 1000,
                },
            )
            response.raise_for_status()
            return response.text

    def fuer_archiv(self, raw: Any) -> Any:
        """Removes the user number. Unreadable responses are not archived."""
        try:
            return json.dumps(ohne_nutzernummer(json.loads(raw)), ensure_ascii=False)
        except (TypeError, ValueError):
            return None

    def parse(self, raw: Any) -> List[dict]:
        """
        Parses Safecast JSON into a list of measurement dicts.

        Expects either a direct list or a dict with keys
        such as 'measurements' whose value is the list. An empty or
        broken body yields an empty list.
        """
        if not raw:
            return []
        try:
            data = json.loads(raw) if isinstance(raw, str) else raw
        except (json.JSONDecodeError, TypeError, ValueError):
            return []

        if isinstance(data, list):
            return _nur_strahlung(data)
        if isinstance(data, dict):
            # In case the API returns a dict with a list of measurements.
            for key in ("measurements", "results", "data"):
                if key in data and isinstance(data[key], list):
                    return _nur_strahlung(data[key])
        return []

    def extract_stations(self, parsed: List[dict]) -> List[StationCreate]:
        """
        Extracts unique stations from Safecast measurements.

        Only measurements with device_id AND valid lat/lon are
        considered as a station. station_key = str(device_id).
        Deduplication by station_key.
        """
        seen: set = set()
        stations: List[StationCreate] = []
        for m in parsed:
            device_id = m.get("device_id")
            if device_id is None:
                continue
            lat = m.get("latitude")
            lon = m.get("longitude")
            if lat is None or lon is None:
                continue
            try:
                lat_f = float(lat)
                lon_f = float(lon)
            except (TypeError, ValueError):
                continue
            key = str(device_id)
            if key in seen:
                continue
            seen.add(key)

            # Elevation (height) is optional; guard the float conversion.
            height_raw = m.get("height")
            try:
                hoehe = float(height_raw) if height_raw is not None else None
            except (TypeError, ValueError):
                hoehe = None

            # Set station_typ based on devicetype_id.
            # devicetype_id present → fixed station (Pointcast/Solarcast).
            # devicetype_id missing → mobile bGeigie device.
            raw_devicetype = m.get("devicetype_id")
            if raw_devicetype is not None and str(raw_devicetype).strip() != "":
                station_typ = "fest"
            else:
                station_typ = "mobile"

            stations.append(
                StationCreate(
                    source_id=self.source_id,
                    name=f"Safecast device {key}",
                    lat=lat_f,
                    lon=lon_f,
                    hoehe=hoehe,
                    station_key=key,
                    station_typ=station_typ,
                    bestaetigt=False,  # Citizen network, not official
                )
            )
        return stations

    def normalize(self, measurement: dict) -> MeasurementCreate:
        """
        Normalizes a raw Safecast measurement to MeasurementCreate.

        Unit-specific (Safecast provides cpm, usv and status):
        - unit='cpm': count rate → qualitaetsflag='cpm_relative', wert_usvh=None
          (CPM cannot be converted to µSv/h, relative trend only).
        - unit='usv' (µSv/h): → qualitaetsflag='raw_ok', wert_usvh=rohwert.
        - unit='status' (device status, not a radiation measurement):
          → qualitaetsflag='stale', wert_usvh=None.
        - unknown unit: → 'stale'.

        On float errors (KeyError/TypeError/ValueError) → 'stale'.

        - station_key: str(device_id) if present, otherwise None.
        """
        unit = (measurement.get("unit") or "").strip().lower()
        try:
            rohwert = float(measurement["value"])
            value_ok = True
        except (KeyError, TypeError, ValueError):
            rohwert = 0.0
            value_ok = False
        fehlwert = value_ok and unit != "cpm" and rohwert == FEHLWERT_USVH

        if not value_ok:
            qualitaetsflag = "stale"
            wert_usvh = None
            roheinheit = unit or "cpm"
            messgroesse = "Safecast (ungueltiger Wert)"
        elif fehlwert:
            qualitaetsflag = "stale"
            wert_usvh = None
            roheinheit = "µSv/h"
            messgroesse = "Safecast (Fehlwert 9,99)"
        elif unit == "cpm":
            qualitaetsflag = "cpm_relative"
            wert_usvh = None
            roheinheit = "cpm"
            messgroesse = "Gamma-Zählrate (Geiger-Müller, CPM)"
        elif unit in ("usv", "µsv/h", "usvh", "µsv", "µsievert/h"):
            qualitaetsflag = "raw_ok"
            wert_usvh = rohwert
            roheinheit = "µSv/h"
            messgroesse = "Gamma-Dosisleistung (µSv/h)"
        else:
            # 'status' and all unknown units: not a radiation measurement.
            qualitaetsflag = "stale"
            wert_usvh = None
            roheinheit = unit or "unbekannt"
            messgroesse = "Safecast (keine Strahlungsmessung)"

        # Timestamp: captured_at is ISO with Z → use directly.
        zeitstempel = measurement.get("captured_at", "")

        # station_key: str(device_id) if device_id is present.
        device_id = measurement.get("device_id")
        station_key = str(device_id) if device_id is not None else None

        # Extract devicetype_id (fixed vs. mobile).
        devicetype_id = measurement.get("devicetype_id")

        return MeasurementCreate(
            station_key=station_key,
            zeitstempel=zeitstempel,
            rohwert=rohwert,
            roheinheit=roheinheit,
            wert_usvh=wert_usvh,
            qualitaetsflag=qualitaetsflag,
            messgroesse=messgroesse,
            source_id=self.source_id,
            devicetype_id=devicetype_id,
        )
