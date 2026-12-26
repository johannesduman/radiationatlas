"""
EPA-RadNet-Adapter fuer RadiationAtlas.

Quelle: U.S. Environmental Protection Agency (EPA), RadNet Fixed Air Monitoring.
Endpunkt: REST CSV pro Station und Jahr
    https://radnet.epa.gov/cdx-radnet-rest/api/rest/csv/<JAHR>/fixed/<STATE>/<CITY>
Einheiten: nSv/h (DOSE EQUIVALENT RATE) + CPM (GAMMA COUNT RATE R02-R09).
Lizenz: Public Domain (Werk der US-Bundesregierung), status: aktiv.

Stationen: sources/epa_stations.csv (erzeugt von
scripts/build_epa_stations.py). EPA veroeffentlicht keine Sensorstandorte;
die Koordinaten sind Ortsmittelpunkte.

Speicherung:
    - Dosisleistung -> measurements (ueber den Persister).
    - CPM-Kanaele R02-R09 -> Tabelle epa_cpm (eine Zeile je Zeitpunkt).
      In measurements haetten sie denselben Schluessel wie die
      Dosisleistung und wuerden sie ueberschreiben.

Ein Lauf holt alle Stationen und behaelt nur das Zeitfenster seit dem letzten
gespeicherten Wert (minus UEBERLAPPUNG, hoechstens MAX_FENSTER zurueck).
Aeltere Daten und groessere Luecken: python -m app.ingest.epa_backfill
"""

import asyncio
import csv
import io
import logging
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import httpx
from sqlalchemy import func

from app.adapters.base import BaseAdapter
from app.config import settings
from app.schemas.measurement import MeasurementCreate
from app.schemas.station import StationCreate

logger = logging.getLogger(__name__)

API = "https://radnet.epa.gov/cdx-radnet-rest/api/rest/csv"
REGISTER_NAME = "epa_stations.csv"

COL_LOCATION = "LOCATION_NAME"
COL_TIME = "SAMPLE COLLECTION TIME"
COL_DOSE = "DOSE EQUIVALENT RATE (nSv/h)"
CPM_CHANNELS = ("R02", "R03", "R04", "R05", "R06", "R07", "R08", "R09")

UEBERLAPPUNG = timedelta(hours=72)  # erfasst nachgereichte/korrigierte Werte
MAX_FENSTER = timedelta(days=14)


def register_pfad() -> Path:
    """epa_stations.csv liegt neben sources.yaml."""
    if settings.sources_yaml_path:
        return Path(settings.sources_yaml_path).with_name(REGISTER_NAME)
    return Path(__file__).resolve().parents[3] / "sources" / REGISTER_NAME


def lade_register(pfad: Optional[Path] = None) -> List[Dict[str, str]]:
    with open(pfad or register_pfad(), encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def url_fuer(jahr: int, pfad: str) -> str:
    return f"{API}/{jahr}/fixed/{pfad}"


def _zahl(text: Optional[str]) -> Optional[float]:
    try:
        return float((text or "").strip())
    except ValueError:
        return None


class EpaRadNetAdapter(BaseAdapter):
    """Adapter fuer EPA RadNet CSV, alle Stationen aus dem Register."""

    source_id: str = "epa_radnet"
    endpoint: str = API
    # EPA liefert nur ganze Jahresdateien (ca. 800 KB je Station) — seltener abrufen.
    intervall_sec: int = 6 * 3600
    timeout_sec: int = 60
    retry: int = 1  # Wiederholung je Station passiert in hole_csv()
    versuche_je_datei: int = 3
    pause_sec: float = 0.5

    async def hole_csv(self, client: httpx.AsyncClient, url: str) -> str:
        for versuch in range(1, self.versuche_je_datei + 1):
            try:
                antwort = await client.get(url)
                antwort.raise_for_status()
                if not antwort.text.lstrip("\ufeff").startswith(COL_LOCATION):
                    raise ValueError(f"keine RadNet-CSV: {url}")
                return antwort.text
            except (httpx.HTTPError, ValueError):
                if versuch == self.versuche_je_datei:
                    raise
                await asyncio.sleep(self.pause_sec * 4 * versuch)
        raise AssertionError("unerreichbar")

    def parse(self, raw: Any) -> List[Dict[str, str]]:
        if not raw or not raw.strip():
            return []
        return list(csv.DictReader(io.StringIO(raw.lstrip("\ufeff"))))

    def _im_fenster(self, raw: str, ab: datetime) -> List[Dict[str, str]]:
        """CSV zeilenweise lesen, nur Zeilen ab dem Zeitpunkt behalten."""
        grenze = ab.strftime("%Y-%m-%dT%H:%M:%SZ")
        leser = csv.DictReader(io.StringIO(raw.lstrip("\ufeff")))
        # Unlesbare Zeiten fallen weg; zeilen_auswerten ueberspringt sie ohnehin.
        return [
            r for r in leser
            if "T" in (t := self._parse_time((r.get(COL_TIME) or "").strip()))
            and t >= grenze
        ]

    def extract_stations(self, parsed: List[Dict[str, str]]) -> List[StationCreate]:
        """Stationen aus dem Register (parsed = Registerzeilen)."""
        return [
            StationCreate(
                source_id=self.source_id,
                name=z["location_name"],
                station_key=z["location_name"],
                lat=float(z["lat"]),
                lon=float(z["lon"]),
                station_typ="fest",
                bestaetigt=True,
            )
            for z in parsed
        ]

    def normalize(self, row: Dict[str, str]) -> Optional[MeasurementCreate]:
        """Dosisleistung nSv/h -> µSv/h. None, wenn die Zeile keinen Wert hat."""
        rohwert = _zahl(row.get(COL_DOSE))
        if rohwert is None:
            return None
        # Exakt 0 kann eine Umgebungsmessung nicht sein -> nie anzeigen/mitrechnen.
        flag = "stale" if rohwert == 0 else "converted_from_nSvh"
        return MeasurementCreate(
            station_key=(row.get(COL_LOCATION) or "").strip() or None,
            zeitstempel=self._parse_time((row.get(COL_TIME) or "").strip()),
            rohwert=rohwert,
            roheinheit="nSv/h",
            wert_usvh=rohwert / 1000.0,
            einheit_usvh="µSv/h",
            qualitaetsflag=flag,
            messgroesse="Gamma-Dosisleistung (DOSE EQUIVALENT RATE)",
            source_id=self.source_id,
        )

    def zeilen_auswerten(
        self,
        rows: List[Dict[str, str]],
        station_id: Optional[int],
        station_key: str,
        seit: Optional[datetime] = None,
    ) -> Tuple[List[MeasurementCreate], List[Dict[str, Any]]]:
        """CSV-Zeilen -> (Dosis-Messungen, CPM-Zeilen), je Zeitpunkt eine."""
        dosis: Dict[datetime, MeasurementCreate] = {}
        cpm: Dict[datetime, Dict[str, Any]] = {}
        grenze = datetime.now(timezone.utc) + timedelta(minutes=5)
        for row in rows:
            try:
                ts = datetime.strptime(
                    (row.get(COL_TIME) or "").strip(), "%m/%d/%Y %H:%M:%S"
                ).replace(tzinfo=timezone.utc)
            except ValueError:
                continue
            if (seit is not None and ts < seit) or ts > grenze:
                continue
            m = self.normalize(row)
            if m is not None:
                m.station_id = station_id
                m.station_key = station_key
                dosis[ts] = self.validate(m)
            kanaele = {
                k.lower(): _zahl(row.get(f"GAMMA COUNT RATE {k} (CPM)"))
                for k in CPM_CHANNELS
            }
            if any(v is not None for v in kanaele.values()):
                cpm[ts] = {"station_id": station_id, "zeitstempel": ts, **kanaele}
        return list(dosis.values()), list(cpm.values())

    @staticmethod
    def schreibe_cpm(session: Any, zeilen: List[Dict[str, Any]]) -> None:
        """Gebuendeltes Upsert in epa_cpm (kein commit)."""
        from sqlalchemy.dialects.postgresql import insert

        from app.models.epa_cpm import EpaCpm

        if not zeilen:
            return
        stmt = insert(EpaCpm)
        stmt = stmt.on_conflict_do_update(
            index_elements=["station_id", "zeitstempel"],
            set_={k.lower(): stmt.excluded[k.lower()] for k in CPM_CHANNELS},
        )
        session.execute(stmt, zeilen)

    def _seit_je_station(self, session: Any, jetzt: datetime) -> Dict[str, datetime]:
        from app.models.measurement import Measurement
        from app.models.station import Station

        rows = (
            session.query(Station.name, func.max(Measurement.zeitstempel))
            .join(Measurement, Measurement.station_id == Station.id)
            .filter(
                Measurement.source_id == self.source_id,
                Measurement.zeitstempel >= jetzt - MAX_FENSTER,
            )
            .group_by(Station.name)
            .all()
        )
        return {name: letzte - UEBERLAPPUNG for name, letzte in rows}

    async def run(self) -> List[MeasurementCreate]:
        """Alle Stationen abrufen. Ein Stationsfehler stoppt nicht den Rest."""
        register = lade_register()
        # DbStationResolver teilt seine Session mit dem Persister (ein commit).
        session = getattr(self.resolver, "_session", None)
        jetzt = datetime.now(timezone.utc)
        seit = self._seit_je_station(session, jetzt) if session is not None else {}

        abrufe: List[Tuple[str, datetime, List[Dict[str, str]]]] = []
        fehler: Dict[str, Exception] = {}
        async with httpx.AsyncClient(timeout=self.timeout_sec) as client:
            for z in register:
                name = z["location_name"]
                ab = max(seit.get(name, jetzt - MAX_FENSTER), jetzt - MAX_FENSTER)
                try:
                    rows: List[Dict[str, str]] = []
                    for jahr in range(ab.year, jetzt.year + 1):
                        raw = await self.hole_csv(client, url_fuer(jahr, z["pfad"]))
                        # Sofort auf das Fenster kuerzen: 140 ganze Jahresdateien
                        # im Speicher legten den Server (2 GB) lahm.
                        rows += self._im_fenster(raw, ab)
                    abrufe.append((name, ab, rows))
                except (httpx.HTTPError, ValueError) as exc:
                    fehler[name] = exc
                await asyncio.sleep(self.pause_sec)

        if fehler:
            logger.warning(
                "EPA: %d/%d Stationen nicht abrufbar: %s",
                len(fehler), len(register), ", ".join(sorted(fehler)),
            )
        if not abrufe:
            raise next(iter(fehler.values()), RuntimeError("EPA: leeres Register"))

        key2id: Dict[str, int] = {}
        if self.resolver is not None:
            key2id = self.resolver.upsert_all(
                self.source_id, self.extract_stations(register)
            )

        dosis: List[MeasurementCreate] = []
        cpm: List[Dict[str, Any]] = []
        neu: List[Dict[str, str]] = []
        ohne_daten: List[str] = []
        for name, ab, rows in abrufe:
            d, c = self.zeilen_auswerten(rows, key2id.get(name), name, ab)
            if not d:
                ohne_daten.append(name)
                continue
            dosis += d
            cpm += c
            zeitpunkte = {m.zeitstempel for m in d}
            neu += [
                r for r in rows
                if self._parse_time((r.get(COL_TIME) or "").strip()) in zeitpunkte
            ]
        if ohne_daten:
            logger.warning(
                "EPA: %d Stationen ohne aktuelle Werte: %s",
                len(ohne_daten), ", ".join(sorted(ohne_daten)),
            )
        if not dosis:
            raise RuntimeError("EPA: 0 aktuelle Werte von allen Stationen")

        # Nur das Zeitfenster archivieren, nicht 100 MB Jahresdateien je Lauf.
        if self.archiver is not None:
            puffer = io.StringIO()
            w = csv.DictWriter(puffer, fieldnames=list(neu[0]), extrasaction="ignore")
            w.writeheader()
            w.writerows(neu)
            self.archiver.archive(self.source_id, puffer.getvalue(), "text/csv")

        if session is not None:
            self.schreibe_cpm(session, [z for z in cpm if z["station_id"] is not None])
        return dosis

    @staticmethod
    def _parse_time(raw_time: str) -> str:
        """EPA "MM/DD/YYYY HH:MM:SS" (UTC) -> ISO-8601; sonst unveraendert."""
        if not raw_time:
            return ""
        try:
            dt = datetime.strptime(raw_time, "%m/%d/%Y %H:%M:%S")
        except ValueError:
            return raw_time
        return dt.strftime("%Y-%m-%dT%H:%M:%SZ")
