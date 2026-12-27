"""
FastAPI-Application.

Router-Mount unter /api/v1.
/health als Top-Level-Endpunkt.

Beim Startup wird der Ingest-Scheduler mit DbPersister gestartet
(ein Hintergrund-Task ruft periodisch tick() auf). Ohne RADAR_DB_DSN
laeuft die API weiter, nur ohne Live-Ingest.
"""

import asyncio
import logging

from fastapi import FastAPI
from contextlib import asynccontextmanager

from app.adapters.bfs import BfsAdapter
from app.adapters.epa_radnet import EpaRadNetAdapter
from app.adapters.health_canada import HealthCanadaAdapter
from app.adapters.safecast import SafecastAdapter
from app.adapters.stuk_fmi import StukFmiAdapter
from app.adapters.tw_aec import TwAecAdapter
from app.api.v1.chat_router import get_chat_service
from app.api.v1.router import router as v1_router
from app.chat.worker import ChatWorker
from app.config import settings
from app.db import get_session_local
from app.ingest.persister import DbPersister
from app.ingest.scheduler import IngestScheduler
from app.ingest.seeder import seed_sources
from app.security_headers import SecurityHeadersMiddleware

logger = logging.getLogger("app.main")

# Tick-Granularitaet: der Scheduler prueft pro Adapter das Intervall selbst;
# 60s sind fein genug fuer stuendliche Quellen.
INGEST_TICK_INTERVAL_SEC = 60

# Adapter, die beim Startup registriert werden (nur Implementierte).
_STARTUP_ADAPTERS = (
    BfsAdapter,
    StukFmiAdapter,
    SafecastAdapter,
    HealthCanadaAdapter,
    EpaRadNetAdapter,
    TwAecAdapter,
)

_scheduler_task: asyncio.Task | None = None
_scheduler: IngestScheduler | None = None
_chat_worker: ChatWorker | None = None


def _build_scheduler() -> IngestScheduler | None:
    """Baut den Scheduler mit Persister, falls DB konfiguriert ist."""
    session_local = get_session_local()
    if session_local is None:
        logger.warning("RADAR_DB_DSN nicht gesetzt — Ingest-Scheduler deaktiviert.")
        return None
    persister = DbPersister(session_factory=session_local)
    sched = IngestScheduler(persister=persister)
    for adapter_cls in _STARTUP_ADAPTERS:
        sched.register(adapter_cls())
    return sched


async def _ingest_loop(sched: IngestScheduler) -> None:
    """Periodischer tick()-Loop. Bricht bei Cancel sauber ab."""
    logger.info("Ingest-Loop gestartet (Tick alle %ds).", INGEST_TICK_INTERVAL_SEC)
    while True:
        try:
            await asyncio.sleep(INGEST_TICK_INTERVAL_SEC)
            runs = await sched.tick()
            for run in runs:
                logger.info(
                    "ingest_tick %s: status=%s neu=%d aktualisiert=%d",
                    run.source_id,
                    run.status,
                    run.anzahl_neu,
                    run.anzahl_aktualisiert,
                )
        except asyncio.CancelledError:
            logger.info("Ingest-Loop wird beendet.")
            break
        except Exception:  # noqa: BLE001
            logger.exception("Fehler im Ingest-Loop (weiter im naechsten Tick).")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup: Quellen seeden + Scheduler-Loop starten. Shutdown: stoppen."""
    global _scheduler_task, _scheduler, _chat_worker

    session_local = get_session_local()
    if session_local is not None:
        # Quellen beim Startup idempotent seeden.
        try:
            with session_local() as session:
                n = seed_sources(session)
                logger.info("sources: %d Quellen geupserted.", n)
        except Exception:  # noqa: BLE001
            logger.exception("Sources-Seeding fehlgeschlagen — Start fortgesetzt.")

    _scheduler = _build_scheduler()
    if _scheduler is not None:
        _scheduler_task = asyncio.create_task(_ingest_loop(_scheduler))

    _chat_worker = ChatWorker(get_chat_service())
    _chat_worker.start()

    yield

    if _chat_worker is not None:
        await _chat_worker.stop()
        _chat_worker = None

    if _scheduler_task is not None:
        _scheduler_task.cancel()
        try:
            await _scheduler_task
        except asyncio.CancelledError:
            pass


app = FastAPI(
    title="RadiationAtlas API",
    description=(
        "Backend-API fuer RadiationAtlas — weltweite Umweltradioaktivitaet "
        "auf einer Karte. FastAPI + PostGIS."
    ),
    version="0.1.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

# Defensive Header auf jede Antwort.
app.add_middleware(SecurityHeadersMiddleware)

app.include_router(v1_router, prefix="/api/v1")


@app.get("/health")
async def root_health():
    """Top-Level Gesundheitspruefung."""
    return {"status": "ok", "version": "0.1.0"}
