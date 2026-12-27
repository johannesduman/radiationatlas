"""
Sources seeder — loads sources/sources.yaml into the sources table.

Before adapters can run, the sources must exist
in the DB (Measurement.station_id → stations.source_id → sources.id
is an FK). The seeder upserts the YAML register idempotently: existing
sources are updated, new ones inserted, deleted YAML entries
remain untouched (no deletion — data reference safety).

Structure:
    load_sources_yaml(path) -> List[dict]   # pure function, testable without DB
    source_dict_to_orm(d) -> Source         # dict → ORM object, testable
    seed_sources(session, sources) -> int   # upsert via session.merge

Mapping note typ/quellentyp: the YAML field ``typ`` carries the values
amtlich | Buergernetz | Forschung | Aggregator. The ORM table has both
``typ`` (NOT NULL, without CHECK) and ``quellentyp`` (NOT NULL, with CHECK).
Both columns receive the same YAML value — this is the
existing redundancy.
"""

from datetime import date
from pathlib import Path
from typing import List, Optional, Union

import yaml
from sqlalchemy.orm import Session

from app.config import settings
from app.models.source import Source

# Project root: backend/app/ingest/seeder.py → three levels up.
PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_YAML_PATH = PROJECT_ROOT / "sources" / "sources.yaml"


def _default_yaml_path() -> Path:
    """Path to sources.yaml — env-controlled (container) or heuristic."""
    env_path = settings.sources_yaml_path
    if env_path:
        return Path(env_path)
    return DEFAULT_YAML_PATH


# ---------------------------------------------------------------------------
# YAML loading — pure function (no DB, no session involved)
# ---------------------------------------------------------------------------

def load_sources_yaml(path: Optional[Union[str, Path]] = None) -> List[dict]:
    """Reads sources.yaml and returns the list of source dicts.

    Expects a top-level key ``sources`` with a list. Raises ValueError
    if the file is missing or the structure is wrong — the seeder must not
    run through silently and leave an empty DB behind.
    """
    p = Path(path) if path is not None else _default_yaml_path()
    if not p.exists():
        raise FileNotFoundError(f"sources.yaml nicht gefunden: {p}")
    with open(p, encoding="utf-8") as f:
        data = yaml.safe_load(f)
    if not isinstance(data, dict) or "sources" not in data:
        raise ValueError(f"sources.yaml: Top-Level-Key 'sources' fehlt ({p})")
    sources = data["sources"]
    if not isinstance(sources, list):
        raise ValueError(f"sources.yaml: 'sources' ist keine Liste ({p})")
    return sources


# ---------------------------------------------------------------------------
# dict → ORM — testable without a session
# ---------------------------------------------------------------------------

# Fields that are converted directly from the YAML dict into the ORM columns.
# ``typ`` and ``quellentyp`` are both set from the YAML field ``typ``
# (see the module docstring on the redundancy).
_DIRECT_FIELDS = (
    "id",
    "name",
    "land",
    "betreiber",
    "endpoint",
    "endpoint_timeseries",
    "format",
    "einheit",
    "messgroesse",
    "intervall",
    "stationen_ca",
    "lizenz",
    "lizenz_url",
    "attribution",
    "status",
    "anfrage",
    "kategorie",
)


def _parse_prueftermin(val: object) -> Optional[date]:
    """Converts '2026-12-04' (str) → date. None/empty → None."""
    if val is None:
        return None
    if isinstance(val, date):
        return val
    if isinstance(val, str):
        s = val.strip()
        if not s:
            return None
        try:
            return date.fromisoformat(s)
        except ValueError:
            return None
    return None


def source_dict_to_orm(d: dict) -> Source:
    """Maps a YAML source dict to a Source ORM object (without a session).

    Optional columns not contained in the YAML remain None / server default.
    Raises KeyError if ``id`` or ``typ`` is missing (minimum fields).
    """
    if "id" not in d:
        raise KeyError("Quelle ohne 'id'")
    if "typ" not in d:
        raise KeyError(f"Quelle {d.get('id')!r} ohne 'typ'")

    kwargs: dict = {}
    for field in _DIRECT_FIELDS:
        if field in d:
            kwargs[field] = d[field]

    # typ and quellentyp from the same YAML field (redundancy, see docstring).
    typ_val = d["typ"]
    kwargs["typ"] = typ_val
    kwargs["quellentyp"] = typ_val

    kwargs["letzter_prueftermin"] = _parse_prueftermin(d.get("letzter_prueftermin"))

    return Source(**kwargs)


# ---------------------------------------------------------------------------
# Upsert into the DB
# ---------------------------------------------------------------------------

def seed_sources(
    session: Session,
    sources: Optional[List[dict]] = None,
) -> int:
    """Upserts all sources from sources.yaml into the sources table.

    Uses session.merge (PK-based: id exists → UPDATE, otherwise INSERT).
    Idempotent — a repeated call only updates values and creates no
    duplicates. The commit happens here. Returns the number of sources
    processed.

    ``sources`` can be passed in preloaded (convenient for
    tests or CLI); if omitted, sources.yaml is loaded.
    """
    if sources is None:
        sources = load_sources_yaml()

    count = 0
    for d in sources:
        orm = source_dict_to_orm(d)
        session.merge(orm)
        count += 1

    session.commit()
    return count
