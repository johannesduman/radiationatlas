"""
STUK/FMI adapter for RadiationAtlas.

Source: Säteilyturvakeskus (STUK) / Ilmatieteen laitos (FMI), Finland.
Endpoint: WFS 2.0.0 — storedquery stuk::observations::external-radiation::latest::simple

Unit derivation (from sources.yaml, field ``hinweis``):
    The XML contains *no* explicit unit field. The unit µSv/h is
    derived from the FMI documentation title "dose rate of external radiation" and
    the range of the values (typically 0.05–0.30, matching the Finnish background).
    See sources.yaml id:stuk_fmi, fields ``einheit``
    and ``hinweis``.

CRS note:
    STUK/FMI provides coordinates in EPSG:4258 (ETRS89). The database column
    uses EPSG:4326 (WGS84). In Europe the two reference systems are
    practically identical (deviation < 1 m). No explicit
    conversion takes place.

License: CC BY 4.0 (https://en.ilmatieteenlaitos.fi/open-data-licence)
"""

from typing import Any, Dict, List

from defusedxml import ElementTree as ET

from app.adapters.base import BaseAdapter
from app.schemas.measurement import MeasurementCreate
from app.schemas.station import StationCreate

# WFS 2.0 and GML 3.2 namespaces
NS = {
    "wfs": "http://www.opengis.net/wfs/2.0",
    "gml": "http://www.opengis.net/gml/3.2",
    "BsWfs": "http://xml.fmi.fi/schema/wfs/2.0",
}

# Default endpoint from sources.yaml (id: stuk_fmi)
DEFAULT_ENDPOINT = (
    "https://opendata.fmi.fi/wfs?service=WFS&version=2.0.0"
    "&request=GetFeature"
    "&storedquery_id=stuk::observations::external-radiation::latest::simple"
)


DOSIS_PARAMETER = "DR_PT10M_avg"


class StukFmiAdapter(BaseAdapter):
    """
    Adapter for STUK/FMI WFS data (Finland, external radiation).

    Parses WFS 2.0 GML XML into raw measurements and normalizes them to
    MeasurementCreate. The values are already in µSv/h.
    """

    source_id: str = "stuk_fmi"
    endpoint: str = DEFAULT_ENDPOINT

    # fetch() is inherited from BaseAdapter — no redundant override needed.

    def parse(self, raw: Any) -> List[Dict[str, Any]]:
        """
        Parses WFS 2.0 GML XML into a list of raw measurements.

        Each ``wfs:member`` contains a ``BsWfs:BsWfsElement`` with:
        - ``BsWfs:Location`` / ``gml:Point`` / ``gml:pos`` (lat lon, EPSG:4258)
        - ``BsWfs:Time`` (ISO-8601)
        - ``BsWfs:ParameterName`` (e.g. DR_PT10M_avg)
        - ``BsWfs:ParameterValue`` (float, e.g. 0.108)

        Returns one dict per feature.
        """
        if isinstance(raw, str):
            raw_bytes = raw.encode("utf-8")
        else:
            raw_bytes = raw

        # Empty body — no XML to parse, consistent with BfS behavior.
        if not raw_bytes or not raw_bytes.strip():
            return []

        try:
            root = ET.fromstring(raw_bytes)
        except ET.ParseError:
            # Defusedxml raises a ParseError on invalid XML.
            # Empty list instead of a crash — consistent with the BfS adapter.
            return []

        results: List[Dict[str, Any]] = []

        for member in root.findall("wfs:member", NS):
            element = member.find("BsWfs:BsWfsElement", NS)
            if element is None:
                continue

            # Coordinates from gml:pos
            location = element.find("BsWfs:Location", NS)
            lat: float | None = None
            lon: float | None = None
            if location is not None:
                point = location.find("gml:Point", NS)
                if point is not None:
                    pos = point.find("gml:pos", NS)
                    if pos is not None and pos.text:
                        parts = pos.text.strip().split()
                        if len(parts) >= 2:
                            lat = float(parts[0])
                            lon = float(parts[1])

            # Time
            time_el = element.find("BsWfs:Time", NS)
            zeitstempel = time_el.text.strip() if time_el is not None and time_el.text else ""

            # Parameter
            param_name_el = element.find("BsWfs:ParameterName", NS)
            parameter_name = (
                param_name_el.text.strip()
                if param_name_el is not None and param_name_el.text
                else ""
            )

            param_value_el = element.find("BsWfs:ParameterValue", NS)
            parameter_value_str = (
                param_value_el.text.strip()
                if param_value_el is not None and param_value_el.text
                else ""
            )

            # Missing or empty ParameterValue: skip the feature.
            # A default of "0" would fake a non-existent measurement.
            # Without a reading there is nothing to normalize.
            if not parameter_value_str:
                continue

            # Only take the dose rate. According to the FMI metadata, DRS1_PT10M_avg is
            # "Relative uncertainty", not a measurement — if stored,
            # it would overwrite the reading of the same station/time.
            if parameter_name != DOSIS_PARAMETER:
                continue

            results.append(
                {
                    "latitude": lat,
                    "longitude": lon,
                    "time": zeitstempel,
                    "parameter_name": parameter_name,
                    "parameter_value": parameter_value_str,
                }
            )

        return results

    def extract_stations(self, parsed: List[Dict[str, Any]]) -> List[StationCreate]:
        """
        Extracts unique stations from raw STUK measurements.

        In the simple format, STUK/FMI provides no station ID and no name,
        only coordinates (lat/lon, EPSG:4258). Station_key = formatted
        coordinate string. Multiple measurements per station (different
        times/parameters) are deduplicated via the key.
        """
        seen = set()
        stations: List[StationCreate] = []
        for rm in parsed:
            lat = rm.get("latitude")
            lon = rm.get("longitude")
            if lat is None or lon is None:
                continue
            key = f"{lat:.4f},{lon:.4f}"
            if key in seen:
                continue
            seen.add(key)
            stations.append(
                StationCreate(
                    source_id=self.source_id,
                    name=f"STUK {key}",
                    lat=lat,
                    lon=lon,
                    station_key=key,
                )
            )
        return stations

    def normalize(self, raw_measurement: Any) -> MeasurementCreate:
        """
        Normalizes a raw measurement to MeasurementCreate.

        - rohwert = float(ParameterValue)
        - roheinheit = "µSv/h" (derived from the FMI docs, not in the XML)
        - wert_usvh = rohwert (already µSv/h, factor 1:1)
        - qualitaetsflag = "raw_ok"
        - messgroesse = "Dosisleistung externer Strahlung (<parameter_name> = 10-Min-Mittel)"
          The parameter name is inserted dynamically (DR_PT10M_avg or
          DRS1_PT10M_avg) so that the measured quantity matches the actual parameter.
        - source_id = "stuk_fmi"
        - station_key = coordinate string (no station ID in the simple format);
          the resolver fills in station_id.
        """
        rohwert = float(raw_measurement["parameter_value"])
        zeitstempel = raw_measurement["time"]
        parameter_name = raw_measurement.get("parameter_name", "DR_PT10M_avg")
        lat = raw_measurement.get("latitude")
        lon = raw_measurement.get("longitude")
        station_key = (
            f"{lat:.4f},{lon:.4f}" if lat is not None and lon is not None else None
        )

        return MeasurementCreate(
            station_key=station_key,
            zeitstempel=zeitstempel,
            rohwert=rohwert,
            roheinheit="µSv/h",
            wert_usvh=rohwert,
            einheit_usvh="µSv/h",
            qualitaetsflag="raw_ok",
            messgroesse=f"Dosisleistung externer Strahlung ({parameter_name} = 10-Min-Mittel)",
            source_id="stuk_fmi",
        )
