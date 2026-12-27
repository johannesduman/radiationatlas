"""
BfS adapter for the ODL-IMS (Integrated Measuring and Information System).

Source: Bundesamt fuer Strahlenschutz (BfS)
Endpoint: WFS 1.1.0 / GeoJSON (odlinfo_odl_1h_latest)
Unit: µSv/h — no conversion needed.
License: dl-de/by-2-0
"""

import json
from typing import Any, List

from app.adapters.base import BaseAdapter
from app.schemas.measurement import MeasurementCreate
from app.schemas.station import StationCreate


class BfsAdapter(BaseAdapter):
    """Adapter for the BfS ODL GeoJSON WFS."""

    source_id: str = "bfs_odl"
    endpoint: str = (
        "https://www.imis.bfs.de/ogc/opendata/ows"
        "?service=WFS&version=1.1.0&request=GetFeature"
        "&typeName=opendata:odlinfo_odl_1h_latest"
        "&outputFormat=application/json"
    )

    # fetch() is inherited from BaseAdapter — no redundant override needed.

    def parse(self, raw: Any) -> List[dict]:
        """Parses GeoJSON text into a list of feature dicts."""
        data = json.loads(raw)
        return data.get("features", [])

    def extract_stations(self, parsed: List[dict]) -> List[StationCreate]:
        """
        Extracts unique stations from GeoJSON features.

        BfS provides per feature: properties.name, properties.kenn (stable
        BfS identifier), geometry.coordinates [lon, lat], height_above_sea.
        station_key = kenn (stable, unique per BfS station).
        """
        seen = set()
        stations: List[StationCreate] = []
        for feature in parsed:
            props = feature.get("properties", {})
            geom = feature.get("geometry") or {}
            coords = geom.get("coordinates")
            if not coords or len(coords) < 2:
                continue
            try:
                lon = float(coords[0])
                lat = float(coords[1])
            except (TypeError, ValueError):
                continue
            name = props.get("name") or ""
            if not name:
                continue
            kenn = props.get("kenn") or name
            if kenn in seen:
                continue
            seen.add(kenn)
            hoehe = props.get("height_above_sea")
            try:
                hoehe = float(hoehe) if hoehe is not None else None
            except (TypeError, ValueError):
                hoehe = None
            stations.append(
                StationCreate(
                    source_id=self.source_id,
                    name=name,
                    lat=lat,
                    lon=lon,
                    hoehe=hoehe,
                    station_key=kenn,
                )
            )
        return stations

    def normalize(self, feature: dict) -> MeasurementCreate:
        """Normalizes a GeoJSON feature to MeasurementCreate."""
        props = feature.get("properties", {})

        # Guard the float conversion: KeyError (field missing), TypeError
        # (None), ValueError (non-numeric such as "n/a"). On failure
        # rohwert=0.0 and qualitaetsflag='stale' — no pipeline crash.
        try:
            rohwert = float(props["value"])
            qualitaetsflag = "raw_ok"
            wert_usvh = rohwert
        except (KeyError, TypeError, ValueError):
            rohwert = 0.0
            qualitaetsflag = "stale"
            wert_usvh = None

        roheinheit = props.get("unit", "µSv/h")

        # Timestamp: end_measure, fallback start_measure. .get(…, "")
        # returns None if the key exists with the value null — hence the
        # explicit ``or ""``, so that zeitstempel is always a string
        # (empty → validate() sets 'stale', persister skips it).
        zeitstempel = props.get("end_measure") or props.get("start_measure") or ""

        # station_key = kenn (stable BfS identifier); the resolver fills in station_id.
        station_key = props.get("kenn") or props.get("name")

        return MeasurementCreate(
            station_key=station_key,
            zeitstempel=zeitstempel,
            rohwert=rohwert,
            roheinheit=roheinheit,
            wert_usvh=wert_usvh,
            qualitaetsflag=qualitaetsflag,
            messgroesse="Gamma-Ortsdosisleistung (1h-Mittel)",
            source_id=self.source_id,
        )
