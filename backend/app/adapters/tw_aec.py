"""
TW AEC adapter for the gamma monitor of Taiwan's Atomic Energy Council (NUSC).

Source: Atomic Energy Council, Taiwan (NUSC)
Endpoint: https://www.nusc.gov.tw/open/gammamonitor_u.csv
Format: CSV, UTF-8 with BOM (utf-8-sig)
Unit: µSv/h — no conversion needed.
License: Open Government Data License 1.0 (≈ CC BY 4.0)

CSV columns (Chinese headers):
  監測站 (name), 監測站(英文) (name_en), 監測值(微西弗/時) (wert µSv/h),
  時間 (time), GPS經度 (lon), GPS緯度 (lat)

station_key = name_en (English name, stable and unique).

Note on the timestamp: The CSV provides local time UTC+8 in the format
"2026-12-04 20:55". The adapter converts it correctly to UTC
("2026-12-04T12:55:00Z") so that validate() does not wrongly reject the
timestamp as future (UTC+8 time with a Z suffix would be +8h in the future).
"""

import csv
import io
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List

from app.adapters.base import BaseAdapter
from app.schemas.measurement import MeasurementCreate
from app.schemas.station import StationCreate


class TwAecAdapter(BaseAdapter):
    """Adapter for the TW AEC/NUSC gamma monitor CSV."""

    source_id: str = "tw_aec_gammamonitor"
    endpoint: str = "https://www.nusc.gov.tw/open/gammamonitor_u.csv"

    # fetch() is inherited from BaseAdapter.

    def parse(self, raw: Any) -> List[Dict[str, str]]:
        """
        Parses CSV text (UTF-8 with BOM) into a list of dicts.

        Uses csv.DictReader. The BOM is reliably removed by utf-8-sig
        before the text is passed to the CSV parser.
        """
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8-sig")
        else:
            # For str: strip the BOM if present
            raw = raw.lstrip("﻿")

        reader = csv.DictReader(io.StringIO(raw))
        return list(reader)

    def extract_stations(self, parsed: List[Dict[str, str]]) -> List[StationCreate]:
        """
        Extracts unique stations from the parsed CSV rows.

        station_key = name_en (English name, stable).
        name = name_en (English, because stable for display).
        lat/lon as float from GPS緯度 / GPS經度.
        Deduplicates by station_key.
        Skips rows with invalid coordinates.
        """
        seen: set = set()
        stations: List[StationCreate] = []

        for row in parsed:
            name_en = row.get("監測站(英文)", "").strip()
            if not name_en:
                continue

            if name_en in seen:
                continue

            try:
                lon = float(row.get("GPS經度", ""))
                lat = float(row.get("GPS緯度", ""))
            except (TypeError, ValueError):
                # Coordinate error → skip the station
                continue

            seen.add(name_en)
            stations.append(
                StationCreate(
                    source_id=self.source_id,
                    name=name_en,
                    lat=lat,
                    lon=lon,
                    hoehe=None,
                    station_key=name_en,
                )
            )

        return stations

    def normalize(self, row: Dict[str, str]) -> MeasurementCreate:
        """
        Normalizes a CSV row to MeasurementCreate.

        - rohwert = float(監測值), roheinheit = "µSv/h"
        - wert_usvh = rohwert (no conversion needed)
        - qualitaetsflag = "raw_ok", on float errors "stale"
        - zeitstempel: "2026-12-04 20:55" (UTC+8) → "2026-12-04T12:55:00Z" (UTC)
        - station_key = name_en
        """
        name_en = row.get("監測站(英文)", "").strip()

        # Guard the float conversion
        try:
            rohwert = float(row.get("監測值(微西弗/時)", ""))
            qualitaetsflag = "raw_ok"
            wert_usvh = rohwert
        except (TypeError, ValueError):
            rohwert = 0.0
            qualitaetsflag = "stale"
            wert_usvh = None

        # Timestamp: "2026-12-04 20:55" (UTC+8) → "2026-12-04T12:55:00Z" (UTC)
        zeit_raw = row.get("時間", "").strip()
        zeitstempel = _format_timestamp(zeit_raw)

        return MeasurementCreate(
            station_key=name_en,
            zeitstempel=zeitstempel,
            rohwert=rohwert,
            roheinheit="µSv/h",
            wert_usvh=wert_usvh,
            qualitaetsflag=qualitaetsflag,
            messgroesse="Gamma-Ortsdosisleistung (Echtzeit)",
            source_id=self.source_id,
        )


# Taiwan time zone UTC+8.
_TAIWAN_TZ = timezone(timedelta(hours=8))


def _format_timestamp(raw: str) -> str:
    """
    Converts the CSV timestamp "2026-12-04 20:55" (local time UTC+8) to
    ISO-8601 UTC "2026-12-04T12:55:00Z".

    Without real TZ conversion, a UTC+8 value marked with "Z" would be
    +8h in the future → validate() would wrongly reject current measurements
    as rejected_future_ts. On failure (empty/unparseable)
    the raw value is returned; validate() then sets 'stale' if applicable.
    """
    if not raw:
        return ""
    try:
        dt = datetime.strptime(raw, "%Y-%m-%d %H:%M")
        dt = dt.replace(tzinfo=_TAIWAN_TZ)
        dt_utc = dt.astimezone(timezone.utc)
        return dt_utc.strftime("%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return raw
