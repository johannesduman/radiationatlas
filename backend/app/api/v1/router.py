"""
API v1 router: endpoints with repository dependency.

All endpoints get their data via a repository (interface).
In production, `get_repository` returns a DbRepository with an SQLAlchemy session.
In tests, an InMemoryRepository is injected via `app.dependency_overrides`.

Endpoints:
- GET /health          → HealthResponse
- GET /status          → StatusResponse (503 as soon as an active source is outdated)
- GET /sources         → list[SourceRead]
- GET /stations        → list[StationRead]  (filter: source_id, aktiv; pagination: limit, offset)
- GET /stations/{id}   → StationRead (404 if not found)
- GET /measurements    → list[MeasurementRead] (filter: station_id, source_id; pagination)
- GET /map/stations    → KarteStationen (compact map dataset)
- GET /map/history     → KarteVerlauf (daily medians, 30 days; filter: station_id)
"""

from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response

from app.api.v1.chat_router import router as chat_router
from app.api.v1.deps import Repository, get_repository
from app.ingest.aktualitaet import ist_veraltet
from app.schemas.common import HealthResponse, QuellenStand, StatusResponse
from app.schemas.source import SourceRead
from app.schemas.station import StationRead
from app.schemas.measurement import MeasurementRead
from app.schemas.karte import KarteStationen, KarteVerlauf
from app.schemas.baseline import BaselineRead
from app.schemas.classification import ClassificationRead
from app.schemas.duplicate import DuplicateLinkRead

router = APIRouter()
router.include_router(chat_router)


@router.api_route("/health", methods=["GET", "HEAD"], response_model=HealthResponse)
async def health():
    """Health check."""
    return HealthResponse(status="ok", version="0.2.0")


# HEAD: monitoring services such as UptimeRobot check with HEAD.
# For external monitoring: the HTTP code alone is enough for the monitoring service.
@router.api_route("/status", methods=["GET", "HEAD"], response_model=StatusResponse)
def status(antwort: Response, repo: Repository = Depends(get_repository)):
    """Most recent measurement time per active source. 503 if a source is outdated."""
    daten = repo.karte_stationen()
    quelle, zeit = daten.felder.index("source_id"), daten.felder.index("zeit")
    neueste: dict[str, int] = {}
    for zeile in daten.stationen:
        neueste[zeile[quelle]] = max(neueste.get(zeile[quelle], 0), zeile[zeit])

    jetzt = datetime.now(timezone.utc)
    staende = []
    for q in repo.list_sources():
        if q.status != "aktiv":
            continue
        letzte = (
            datetime.fromtimestamp(neueste[q.id], timezone.utc) if q.id in neueste else None
        )
        veraltet = letzte is None or ist_veraltet(q.id, letzte, jetzt)
        staende.append(QuellenStand(id=q.id, letzte_messung=letzte, veraltet=veraltet))

    alles_ok = bool(staende) and not any(s.veraltet for s in staende)
    if not alles_ok:
        antwort.status_code = 503
    return StatusResponse(status="ok" if alles_ok else "veraltet", quellen=staende)


# All routes with database access are deliberately `def`, not `async def`: the
# queries block, and FastAPI runs `def` routes in the thread pool. On the event
# loop, waiting for a free DB connection would stall the whole API.
@router.get("/sources", response_model=list[SourceRead])
def list_sources(repo: Repository = Depends(get_repository)):
    """All sources from the DB."""
    return repo.list_sources()


@router.get("/stations", response_model=list[StationRead])
def list_stations(
    source_id: Optional[str] = None,
    aktiv: Optional[bool] = None,
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    repo: Repository = Depends(get_repository),
):
    """Measuring stations, optionally filtered by source and active status."""
    return repo.list_stations(source_id=source_id, aktiv=aktiv, limit=limit, offset=offset)


@router.get("/stations/{station_id}", response_model=StationRead)
def get_station(station_id: int, repo: Repository = Depends(get_repository)):
    """Single station by ID. 404 if not found."""
    result = repo.get_station(station_id)
    if result is None:
        raise HTTPException(status_code=404, detail=f"Station {station_id} nicht gefunden")
    return result


@router.get("/measurements", response_model=list[MeasurementRead])
def list_measurements(
    station_id: Optional[int] = None,
    source_id: Optional[str] = None,
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    repo: Repository = Depends(get_repository),
):
    """Readings, optionally filtered by station or source."""
    return repo.list_measurements(
        station_id=station_id, source_id=source_id, limit=limit, offset=offset
    )


@router.get("/stations/{station_id}/baseline", response_model=BaselineRead)
def get_station_baseline(station_id: int, repo: Repository = Depends(get_repository)):
    """Baseline (median + MAD, 30 days) of a station. 404 if the station does not exist."""
    if repo.get_station(station_id) is None:
        raise HTTPException(status_code=404, detail=f"Station {station_id} nicht gefunden")
    return repo.get_baseline(station_id)


@router.get("/stations/{station_id}/classification", response_model=ClassificationRead)
def get_station_classification(
    station_id: int, repo: Repository = Depends(get_repository)
):
    """Classification of the most recent reading relative to the station baseline."""
    if repo.get_station(station_id) is None:
        raise HTTPException(status_code=404, detail=f"Station {station_id} nicht gefunden")
    return repo.get_classification(station_id)


@router.get("/stations/{station_id}/duplicates", response_model=list[DuplicateLinkRead])
def get_station_duplicates(
    station_id: int, repo: Repository = Depends(get_repository)
):
    """Duplicate links of a station (case 1 gleicher_ort + case 3 koordinaten_nah)."""
    if repo.get_station(station_id) is None:
        raise HTTPException(status_code=404, detail=f"Station {station_id} nicht gefunden")
    return repo.get_duplicates(station_id)


@router.get("/map/stations", response_model=KarteStationen)
def karte_stationen(
    station_id: Optional[int] = None, repo: Repository = Depends(get_repository)
):
    """Compact map dataset: all stations in one request or just one."""
    daten = repo.karte_stationen()
    if station_id is None:
        return daten
    return KarteStationen(stationen=[z for z in daten.stationen if z[0] == station_id])


@router.get("/map/history", response_model=KarteVerlauf)
def karte_verlauf(
    station_id: Optional[int] = None, repo: Repository = Depends(get_repository)
):
    """Daily medians of the last 30 UTC days, for all stations or one station."""
    return repo.karte_verlauf(station_id=station_id)
