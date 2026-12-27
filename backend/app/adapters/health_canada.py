"""
Health Canada adapter for the Fixed Point Surveillance Network (FPSN).

Source: Health Canada (Canadian Radiation Protection Bureau)
Endpoint: ESRI MapServer REST JSON (Layer 1)
Unit: nSv/h → conversion to µSv/h (÷1000).
License: Open Government Licence Canada
status: aktiv

Special case: The ESRI geometry (x/y) is in the projected CRS EPSG:3978
(Lambert Conformal Conic, meters) and is NOT used for lat/lon.
Instead, the field ``location_name`` contains the WGS84 coordinates directly
in the format ``1000_<id>_<lat>_<lon>``, e.g. ``1000_10_43.8173_-79.0614``.
These are extracted via regex.
"""

import json
import re
from datetime import datetime, timezone
from typing import Any, List

from app.adapters.base import BaseAdapter
from app.schemas.measurement import MeasurementCreate
from app.schemas.station import StationCreate

# Regex: the last two decimal numbers at the end of location_name are
# lat and lon (WGS84). Pattern: _<number>.<number>_<number>.<number>$
_LATLON_RE = re.compile(r"_(-?\d+\.\d+)_(-?\d+\.\d+)$")


class HealthCanadaAdapter(BaseAdapter):
    """Adapter for Health Canada FPSN (ESRI REST JSON)."""

    source_id: str = "health_canada_fps"
    endpoint: str = (
        "https://maps-cartes.services.geo.ca/server_serveur/rest/services/"
        "HC/fpsn_en/MapServer/1/query"
        "?where=1=1&outFields=*&returnGeometry=true&f=json"
    )

    # fetch() is inherited from BaseAdapter.

    def parse(self, raw: Any) -> List[dict]:
        """
        Parses ESRI REST JSON into a list of feature dicts.

        The response contains a ``features`` array at the top level.
        On error or an empty response, an empty list is returned.
        """
        try:
            data = json.loads(raw)
            return data.get("features", [])
        except (json.JSONDecodeError, TypeError, AttributeError):
            return []

    def extract_stations(self, parsed: List[dict]) -> List[StationCreate]:
        """
        Extracts unique stations from the parsed features.

        Lat/lon are parsed from ``location_name`` (WGS84, embedded directly
        in the name). The ESRI geometry (EPSG:3978, projected)
        is not used.

        location_name serves as station_key and as name.
        Invalid location_name values (no recognizable coordinates) are
        skipped. Deduplication by station_key.
        """
        stations: List[StationCreate] = []
        seen_keys: set[str] = set()

        for feature in parsed:
            attrs = feature.get("attributes", {})
            location_name = attrs.get("location_name", "")
            if not location_name:
                continue

            # Extract lat/lon from location_name
            match = _LATLON_RE.search(location_name)
            if not match:
                continue
            try:
                lat = float(match.group(1))
                lon = float(match.group(2))
            except (TypeError, ValueError):
                continue

            # Deduplication
            if location_name in seen_keys:
                continue
            seen_keys.add(location_name)

            stations.append(
                StationCreate(
                    source_id=self.source_id,
                    name=location_name,
                    lat=lat,
                    lon=lon,
                    station_key=location_name,
                )
            )
        return stations

    def normalize(self, feature: dict) -> MeasurementCreate:
        """
        Normalizes an ESRI feature to MeasurementCreate.

        - rohwert = latest_value_nSvHr (int, in nSv/h)
        - Conversion: wert_usvh = rohwert / 1000
        - qualitaetsflag = "converted_from_nSvh"
        - Timestamp: epoch ms → ISO UTC with Z suffix
        - station_key = location_name (complete, unique)
        - messgroesse = "Gamma-Dosisleistung (Terrestrial Gamma)"

        If latest_value_nSvHr is missing or invalid:
        rohwert=0.0, wert_usvh=None, qualitaetsflag="stale".
        """
        attrs = feature.get("attributes", {})

        # Guard the float conversion: KeyError (field missing), TypeError
        # (None), ValueError (non-numeric). On failure
        # rohwert=0.0 and qualitaetsflag='stale'.
        try:
            rohwert = float(attrs["latest_value_nSvHr"])
            qualitaetsflag = "converted_from_nSvh"
            wert_usvh = rohwert / 1000
        except (KeyError, TypeError, ValueError):
            rohwert = 0.0
            qualitaetsflag = "stale"
            wert_usvh = None

        roheinheit = "nSv/h"

        # Timestamp: epoch ms to ISO UTC with Z suffix
        zeitstempel = ""
        raw_time = attrs.get("time")
        if raw_time is not None:
            try:
                dt = datetime.fromtimestamp(raw_time / 1000, tz=timezone.utc)
                zeitstempel = dt.isoformat().replace("+00:00", "Z")
            except (TypeError, ValueError, OSError, OverflowError):
                zeitstempel = ""

        # station_key = location_name
        station_key = attrs.get("location_name", "")

        return MeasurementCreate(
            station_key=station_key,
            zeitstempel=zeitstempel,
            rohwert=rohwert,
            roheinheit=roheinheit,
            wert_usvh=wert_usvh,
            qualitaetsflag=qualitaetsflag,
            messgroesse="Gamma-Dosisleistung (Terrestrial Gamma)",
            source_id=self.source_id,
        )
