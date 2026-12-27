"""
API-v1-Router: Endpunkte mit Repository-Dependency.

Alle Endpunkte holen Daten ueber ein Repository (Interface).
Im Produktivbetrieb liefert `get_repository` ein DbRepository mit SQLAlchemy-Session.
In Tests wird via `app.dependency_overrides` ein InMemoryRepository eingesetzt.

Endpunkte:
- GET /health          → HealthResponse
- GET /status          → StatusResponse (503, sobald eine aktive Quelle veraltet ist)
- GET /sources         → list[SourceRead]
- GET /stations        → list[StationRead]  (Filter: source_id, aktiv; Pagination: limit, offset)
- GET /stations/{id}   → StationRead (404 falls nicht gefunden)
- GET /measurements    → list[MeasurementRead] (Filter: station_id, source_id; Pagination)
- GET /map/stations    → KarteStationen (kompakter Kartendatensatz)
- GET /map/history     → KarteVerlauf (Tagesmediane, 30 Tage; Filter: station_id)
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


@router.get("/health", response_model=HealthResponse)
async def health():
    """Gesundheitspruefung."""
    return HealthResponse(status="ok", version="0.1.0")


# Fuer die Pruefung von aussen: Der HTTP-Code allein genuegt dem Pruefdienst.
@router.get("/status", response_model=StatusResponse)
def status(antwort: Response, repo: Repository = Depends(get_repository)):
    """Juengste Messzeit je aktiver Quelle. 503, wenn eine Quelle veraltet ist."""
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


@router.get("/sources", response_model=list[SourceRead])
async def list_sources(repo: Repository = Depends(get_repository)):
    """Alle Quellen aus DB."""
    return repo.list_sources()


@router.get("/stations", response_model=list[StationRead])
async def list_stations(
    source_id: Optional[str] = None,
    aktiv: Optional[bool] = None,
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    repo: Repository = Depends(get_repository),
):
    """Messstationen, optional gefiltert nach Quelle und Aktiv-Status."""
    return repo.list_stations(source_id=source_id, aktiv=aktiv, limit=limit, offset=offset)


@router.get("/stations/{station_id}", response_model=StationRead)
async def get_station(station_id: int, repo: Repository = Depends(get_repository)):
    """Einzelne Station nach ID. 404 falls nicht gefunden."""
    result = repo.get_station(station_id)
    if result is None:
        raise HTTPException(status_code=404, detail=f"Station {station_id} nicht gefunden")
    return result


@router.get("/measurements", response_model=list[MeasurementRead])
async def list_measurements(
    station_id: Optional[int] = None,
    source_id: Optional[str] = None,
    limit: int = Query(100, ge=1, le=1000),
    offset: int = Query(0, ge=0),
    repo: Repository = Depends(get_repository),
):
    """Messwerte, optional gefiltert nach Station oder Quelle."""
    return repo.list_measurements(
        station_id=station_id, source_id=source_id, limit=limit, offset=offset
    )


@router.get("/stations/{station_id}/baseline", response_model=BaselineRead)
async def get_station_baseline(station_id: int, repo: Repository = Depends(get_repository)):
    """Basislinie (Median + MAD, 30 Tage) einer Station. 404 falls Station nicht existiert."""
    if repo.get_station(station_id) is None:
        raise HTTPException(status_code=404, detail=f"Station {station_id} nicht gefunden")
    return repo.get_baseline(station_id)


@router.get("/stations/{station_id}/classification", response_model=ClassificationRead)
async def get_station_classification(
    station_id: int, repo: Repository = Depends(get_repository)
):
    """Einstufung des aktuellsten Messwerts relativ zur Stations-Basislinie."""
    if repo.get_station(station_id) is None:
        raise HTTPException(status_code=404, detail=f"Station {station_id} nicht gefunden")
    return repo.get_classification(station_id)


@router.get("/stations/{station_id}/duplicates", response_model=list[DuplicateLinkRead])
async def get_station_duplicates(
    station_id: int, repo: Repository = Depends(get_repository)
):
    """Duplikat-Links einer Station (Fall 1 gleicher_ort + Fall 3 koordinaten_nah)."""
    if repo.get_station(station_id) is None:
        raise HTTPException(status_code=404, detail=f"Station {station_id} nicht gefunden")
    return repo.get_duplicates(station_id)


# Bewusst `def` statt `async def`: FastAPI fuehrt sie im Threadpool aus, damit
# die laengeren Abfragen den Event-Loop nicht blockieren.
@router.get("/map/stations", response_model=KarteStationen)
def karte_stationen(
    station_id: Optional[int] = None, repo: Repository = Depends(get_repository)
):
    """Kompakter Kartendatensatz: alle Stationen in einem Request oder nur eine."""
    daten = repo.karte_stationen()
    if station_id is None:
        return daten
    return KarteStationen(stationen=[z for z in daten.stationen if z[0] == station_id])


@router.get("/map/history", response_model=KarteVerlauf)
def karte_verlauf(
    station_id: Optional[int] = None, repo: Repository = Depends(get_repository)
):
    """Tagesmediane der letzten 30 UTC-Tage, fuer alle oder eine Station."""
    return repo.karte_verlauf(station_id=station_id)
