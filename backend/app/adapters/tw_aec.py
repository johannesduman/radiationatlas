"""
TW-AEC-Adapter fuer Taiwan's Atomic Energy Council (NUSC) Gamma-Monitor.

Quelle: Atomic Energy Council, Taiwan (NUSC)
Endpunkt: https://www.nusc.gov.tw/open/gammamonitor_u.csv
Format: CSV, UTF-8 mit BOM (utf-8-sig)
Einheit: µSv/h — keine Umrechnung noetig.
Lizenz: Open Government Data License 1.0 (≈ CC BY 4.0)

CSV-Spalten (chinesische Header):
  監測站 (name), 監測站(英文) (name_en), 監測值(微西弗/時) (wert µSv/h),
  時間 (time), GPS經度 (lon), GPS緯度 (lat)

station_key = name_en (englischer Name, stabil und eindeutig).

Hinweis zum Zeitstempel: Das CSV liefert Lokalzeit UTC+8 im Format
"2026-12-04 20:55". Der Adapter wandelt sie korrekt nach UTC um
("2026-12-04T12:55:00Z"), damit validate() den Zeitstempel nicht fälschlich
als Zukunft verwirft (UTC+8-Zeit mit Z-Suffix waere +8h in der Zukunft).
"""

import csv
import io
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List

from app.adapters.base import BaseAdapter
from app.schemas.measurement import MeasurementCreate
from app.schemas.station import StationCreate


class TwAecAdapter(BaseAdapter):
    """Adapter fuer TW AEC/NUSC Gamma-Monitor CSV."""

    source_id: str = "tw_aec_gammamonitor"
    endpoint: str = "https://www.nusc.gov.tw/open/gammamonitor_u.csv"

    # fetch() wird von BaseAdapter geerbt.

    def parse(self, raw: Any) -> List[Dict[str, str]]:
        """
        Parst CSV-Text (UTF-8 mit BOM) in eine Liste von Dicts.

        Verwendet csv.DictReader. Der BOM wird durch utf-8-sig sicher
        entfernt, bevor der Text an den CSV-Parser uebergeben wird.
        """
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8-sig")
        else:
            # Bei str: BOM strippen falls vorhanden
            raw = raw.lstrip("﻿")

        reader = csv.DictReader(io.StringIO(raw))
        return list(reader)

    def extract_stations(self, parsed: List[Dict[str, str]]) -> List[StationCreate]:
        """
        Extrahiert eindeutige Stationen aus den geparsten CSV-Zeilen.

        station_key = name_en (englischer Name, stabil).
        name = name_en (englisch, da stabil fuer Anzeige).
        lat/lon als float aus GPS緯度 / GPS經度.
        Dedupliziert nach station_key.
        Ueberspringt Zeilen mit ungueltigen Koordinaten.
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
                # Koordinaten-Fehler → Station ueberspringen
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
        Normalisiert eine CSV-Zeile zu MeasurementCreate.

        - rohwert = float(監測值), roheinheit = "µSv/h"
        - wert_usvh = rohwert (keine Umrechnung noetig)
        - qualitaetsflag = "raw_ok", bei float-Fehler "stale"
        - zeitstempel: "2026-12-04 20:55" (UTC+8) → "2026-12-04T12:55:00Z" (UTC)
        - station_key = name_en
        """
        name_en = row.get("監測站(英文)", "").strip()

        # float-Konvertierung absichern
        try:
            rohwert = float(row.get("監測值(微西弗/時)", ""))
            qualitaetsflag = "raw_ok"
            wert_usvh = rohwert
        except (TypeError, ValueError):
            rohwert = 0.0
            qualitaetsflag = "stale"
            wert_usvh = None

        # Zeitstempel: "2026-12-04 20:55" (UTC+8) → "2026-12-04T12:55:00Z" (UTC)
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


# Taiwan-Zeitzone UTC+8.
_TAIWAN_TZ = timezone(timedelta(hours=8))


def _format_timestamp(raw: str) -> str:
    """
    Wandelt CSV-Zeitstempel "2026-12-04 20:55" (Lokalzeit UTC+8) in
    ISO-8601 UTC "2026-12-04T12:55:00Z".

    Ohne echte TZ-Konvertierung waere ein mit "Z" markierter UTC+8-Wert
    +8h in der Zukunft → validate() wuerde aktuelle Messungen fälschlich
    als rejected_future_ts verwerfen. Bei Fehlschlag (leer/unparseierbar)
    wird der Rohwert zurueckgegeben; validate() setzt dann ggf. 'stale'.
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
