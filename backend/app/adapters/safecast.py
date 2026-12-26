"""
Safecast-Adapter fuer Buergermessdaten (Safecast AirVote / Geiger counter).

Quelle: Safecast (https://safecast.org)
Endpunkt: https://api.safecast.org/measurements.json
Format: REST JSON, Liste von Messungs-Objekten.
Einheit: CPM (Counts Per Minute) — Zaehlrate, NICHT µSv/h.
    Keine Umrechnung inwert_usvh (nur relativer Verlauf).
Lizenz: CC0 (Public Domain)

CORS-Hinweis: Die Safecast-API beschraenkt CORS auf safecast.org.
    Daher ist ein serverseitiger Abruf ueber dieses Backend noetig;
    ein direkter Browser-Zugriff ist nicht moeglich.
    Fuer Tests wird fetch() ueberschrieben (kein Netzwerk).

Mobile vs. fixed: Safecast enthaelt auch Fahrt-Messungen (Moving).
    Stationen werden ueber device_id gebildet
    (station_key = str(device_id)). Einzelmessungen ohne device_id
    oder ohne lat/lon erhalten station_key=None — der Resolver
    ueberspringt sie, station_id bleibt None. Das ist dokumentiert
    als "Buergermessung ohne feste Station". Eine Clustering-Heuristik
    zur Trennung von mobilen und festen Stationen erfolgt ueber devicetype_id.
"""

import json
from datetime import datetime, timedelta, timezone
from typing import Any, List

import httpx

from app.adapters.base import BaseAdapter
from app.schemas.measurement import MeasurementCreate
from app.schemas.station import StationCreate


# Abruffenster: etwas groesser als das Abrufintervall (1 h).
FENSTER = timedelta(minutes=75)
# Die API liefert auch Temperatur u. a.; nur Strahlungseinheiten speichern.
STRAHLUNGS_EINHEITEN = ("cpm", "usv", "µsv/h", "usvh", "µsv", "µsievert/h")

# Vermutlich ein Platzhalter der Geraete, von Safecast nicht bestaetigt: exakt
# 9,99 µSv/h kam bis 2026-12-25 nur in Zeilen mit falschem Datum (2027) vor.
FEHLWERT_USVH = 9.99


def ohne_nutzernummer(daten: Any) -> Any:
    """Kopie ohne den Schluessel ``user_id``, auch in verschachtelten Daten."""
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
    """Adapter fuer Safecast CPM-Messungen (JSON-REST)."""

    source_id: str = "safecast"
    endpoint: str = "https://api.safecast.org/measurements.json"

    async def fetch(self) -> Any:
        """
        Holt nur aktuelle Messungen. Ohne ``captured_after`` liefert die API
        25 beliebige Altdaten (Test 2026-12-24: neueste von 2021).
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
        """Entfernt die Nutzernummer. Nicht lesbare Antworten werden nicht archiviert."""
        try:
            return json.dumps(ohne_nutzernummer(json.loads(raw)), ensure_ascii=False)
        except (TypeError, ValueError):
            return None

    def parse(self, raw: Any) -> List[dict]:
        """
        Parst Safecast-JSON in eine Liste von Messungs-Dicts.

        Erwarte entweder eine direkte Liste oder ein Dict mit Schluesseln
        wie 'measurements', dessen Wert die Liste ist. Leerer oder
        kaputter Body liefert eine leere Liste.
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
            # Falls die API ein Dict mit Messungs-Liste zurueckgibt.
            for key in ("measurements", "results", "data"):
                if key in data and isinstance(data[key], list):
                    return _nur_strahlung(data[key])
        return []

    def extract_stations(self, parsed: List[dict]) -> List[StationCreate]:
        """
        Extrahiert eindeutige Stationen aus Safecast-Messungen.

        Nur Messungen mit device_id UND gueltigen lat/lon werden als
        Station beruecksichtigt. station_key = str(device_id).
        Deduplizierung nach station_key.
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

            # Hoehe (height) ist optional; float-Konvertierung absichern.
            height_raw = m.get("height")
            try:
                hoehe = float(height_raw) if height_raw is not None else None
            except (TypeError, ValueError):
                hoehe = None

            # station_typ basierend auf devicetype_id setzen.
            # devicetype_id vorhanden → feste Station (Pointcast/Solarcast).
            # devicetype_id fehlt → mobiles bGeigie-Gerät.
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
                    bestaetigt=False,  # Bürgernetz, nicht amtlich
                )
            )
        return stations

    def normalize(self, measurement: dict) -> MeasurementCreate:
        """
        Normalisiert eine Safecast-Rohmessung zu MeasurementCreate.

        Einheiten-spezifisch (Safecast liefert cpm, usv und status):
        - unit='cpm': Zählrate → qualitaetsflag='cpm_relative', wert_usvh=None
          (CPM nicht in µSv/h umrechenbar, nur relativer Verlauf).
        - unit='usv' (µSv/h): → qualitaetsflag='raw_ok', wert_usvh=rohwert.
        - unit='status' (Geraetestatus, keine Strahlungsmessung):
          → qualitaetsflag='stale', wert_usvh=None.
        - unbekannte Einheit: → 'stale'.

        Bei float-Fehler (KeyError/TypeError/ValueError) → 'stale'.

        - station_key: str(device_id) falls vorhanden, sonst None.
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
            # 'status' und alle unbekannten Einheiten: keine Strahlungsmessung.
            qualitaetsflag = "stale"
            wert_usvh = None
            roheinheit = unit or "unbekannt"
            messgroesse = "Safecast (keine Strahlungsmessung)"

        # Zeitstempel: captured_at ist ISO mit Z → direkt verwenden.
        zeitstempel = measurement.get("captured_at", "")

        # station_key: str(device_id) falls device_id vorhanden.
        device_id = measurement.get("device_id")
        station_key = str(device_id) if device_id is not None else None

        # devicetype_id extrahieren (fest vs. mobil).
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
