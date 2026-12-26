"""
EPA-RadNet-Historie nachladen (einmalig oder zum Schliessen von Luecken).

    python -m app.ingest.epa_backfill                # 2000 bis heute
    python -m app.ingest.epa_backfill --from 2025

Idempotent (Upsert), commit je Station und Jahr; nach Abbruch neu starten.
"""

import argparse
import asyncio
import logging
import sys
from datetime import datetime, timezone
from typing import List

import httpx

from app.adapters.epa_radnet import EpaRadNetAdapter, lade_register, url_fuer
from app.db import get_session_local
from app.ingest.seeder import seed_sources
from app.ingest.station_resolver import DbStationResolver
from app.schemas.converters import zeitstempel_to_datetime

logger = logging.getLogger("ingest.epa_backfill")


def schreibe_dosis(session, messungen) -> None:
    """Gebuendeltes Upsert in measurements (braucht Index aus Migration 0005)."""
    from sqlalchemy.dialects.postgresql import insert

    from app.models.measurement import Measurement

    if not messungen:
        return
    felder = ("rohwert", "roheinheit", "wert_usvh", "qualitaetsflag", "messgroesse")
    zeilen = [
        {
            "station_id": m.station_id,
            "zeitstempel": zeitstempel_to_datetime(m.zeitstempel),
            "source_id": m.source_id,
            **{f: getattr(m, f) for f in felder},
        }
        for m in messungen
    ]
    stmt = insert(Measurement)
    stmt = stmt.on_conflict_do_update(
        index_elements=["station_id", "zeitstempel", "source_id"],
        set_={f: stmt.excluded[f] for f in felder},
    )
    session.execute(stmt, zeilen)


async def backfill(session_factory, von: int, adapter: EpaRadNetAdapter) -> List[str]:
    """Laedt alle Stationen ab Jahr `von`. Gibt fehlgeschlagene Abrufe zurueck."""
    register = lade_register()
    with session_factory() as session:
        seed_sources(session)
        key2id = DbStationResolver(session).upsert_all(
            adapter.source_id, adapter.extract_stations(register)
        )
        session.commit()

    fehler: List[str] = []
    bis = datetime.now(timezone.utc).year
    async with httpx.AsyncClient(timeout=adapter.timeout_sec) as client:
        for nr, z in enumerate(register, 1):
            name = z["location_name"]
            summe = 0
            for jahr in range(von, bis + 1):
                try:
                    text = await adapter.hole_csv(client, url_fuer(jahr, z["pfad"]))
                except (httpx.HTTPError, ValueError) as exc:
                    logger.warning("%s %d: %s", name, jahr, exc)
                    fehler.append(f"{name} {jahr}")
                    continue
                dosis, cpm = adapter.zeilen_auswerten(
                    adapter.parse(text), key2id[name], name
                )
                if dosis and adapter.archiver is not None:
                    adapter.archiver.archive(adapter.source_id, text, "text/csv")
                with session_factory() as session:
                    schreibe_dosis(session, dosis)
                    adapter.schreibe_cpm(session, cpm)
                    session.commit()
                summe += len(dosis)
                await asyncio.sleep(adapter.pause_sec)
            logger.info("%d/%d %s: %d Werte", nr, len(register), name, summe)
    return fehler


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    p = argparse.ArgumentParser(description="EPA-RadNet-Historie nachladen")
    p.add_argument("--from", dest="von", type=int, default=2000)
    args = p.parse_args()

    session_factory = get_session_local()
    if session_factory is None:
        sys.exit("FEHLER: RADAR_DB_DSN nicht gesetzt.")
    fehler = asyncio.run(backfill(session_factory, args.von, EpaRadNetAdapter()))
    if fehler:
        sys.exit(f"{len(fehler)} Abrufe fehlgeschlagen: {', '.join(fehler)}")


if __name__ == "__main__":
    main()
