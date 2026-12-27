"""
Ingest CLI — one-shot run of a source against the live DB.

Usage (backend container or host with RADAR_DB_DSN)::

    python -m app.ingest.cli bfs_odl
    python -m app.ingest.cli --all          # all active adapters
    python -m app.ingest.cli --seed-only    # only sources.yaml → DB

Steps:
  1. Seed sources.yaml into the sources table (seed_sources)
  2. Set up DbPersister + IngestScheduler
  3. Register adapters, execute run_once
  4. Print IngestRunRecord to stdout

Without RADAR_DB_DSN the script aborts (live PostgreSQL is a prerequisite).
"""

import argparse
import asyncio
import logging
import sys
from typing import Dict, Type

from app.adapters.base import BaseAdapter
from app.adapters.bfs import BfsAdapter
from app.adapters.epa_radnet import EpaRadNetAdapter
from app.adapters.health_canada import HealthCanadaAdapter
from app.adapters.safecast import SafecastAdapter
from app.adapters.stuk_fmi import StukFmiAdapter
from app.adapters.tw_aec import TwAecAdapter
from app.config import settings
from app.db import get_session_local
from app.ingest.persister import DbPersister
from app.ingest.scheduler import IngestScheduler
from app.ingest.seeder import seed_sources

logger = logging.getLogger("ingest.cli")

# Available adapters by source_id. Only these have an implementation.
ADAPTERS: Dict[str, Type[BaseAdapter]] = {
    "bfs_odl": BfsAdapter,
    "stuk_fmi": StukFmiAdapter,
    "safecast": SafecastAdapter,
    "health_canada_fps": HealthCanadaAdapter,
    "epa_radnet": EpaRadNetAdapter,
    "tw_aec_gammamonitor": TwAecAdapter,
}


def _ensure_db():
    session_local = get_session_local()
    if session_local is None:
        print(
            "FEHLER: RADAR_DB_DSN nicht gesetzt — Live-PostgreSQL noetig.",
            file=sys.stderr,
        )
        sys.exit(2)
    return session_local


async def _run(source_ids: list[str]) -> int:
    session_local = _ensure_db()

    # 1. Seed sources (idempotent)
    with session_local() as session:
        n = seed_sources(session)
        print(f"sources: {n} Quellen geupserted.")

    # 2. Scheduler with persister
    persister = DbPersister(session_factory=session_local)
    sched = IngestScheduler(persister=persister)

    # 3. Register adapters
    unknown = [s for s in source_ids if s not in ADAPTERS]
    if unknown:
        print(f"FEHLER: unbekannte source_id(s): {unknown}", file=sys.stderr)
        print(f"verfuegbar: {sorted(ADAPTERS)}", file=sys.stderr)
        return 3

    for sid in source_ids:
        adapter_cls = ADAPTERS[sid]
        sched.register(adapter_cls())

    # 4. Execute runs
    exit_code = 0
    for sid in source_ids:
        adapter = sched.adapters[sid]
        run = await sched.run_once(adapter)
        print(
            f"{sid}: status={run.status} neu={run.anzahl_neu} "
            f"aktualisiert={run.anzahl_aktualisiert} fehler={run.fehler}"
        )
        if run.status not in ("erfolgreich", "paused"):
            exit_code = 1
    return exit_code


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(name)s %(levelname)s %(message)s",
    )
    p = argparse.ArgumentParser(description="RadiationAtlas Ingest One-Shot")
    p.add_argument(
        "source",
        nargs="?",
        default=None,
        help="source_id (z.B. bfs_odl)",
    )
    p.add_argument("--all", action="store_true", help="alle verfuegbaren Adapter")
    p.add_argument("--seed-only", action="store_true", help="nur sources.yaml seeden")
    args = p.parse_args()

    if args.seed_only:
        session_local = _ensure_db()
        with session_local() as session:
            n = seed_sources(session)
            print(f"sources: {n} Quellen geupserted.")
        return

    if args.all:
        ids = sorted(ADAPTERS)
    elif args.source:
        ids = [args.source]
    else:
        p.error("entweder source_id, --all oder --seed-only angeben")

    code = asyncio.run(_run(ids))
    sys.exit(code)


if __name__ == "__main__":
    main()
