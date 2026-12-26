"""
Sources-Seeder — laedt sources/sources.yaml in die sources-Tabelle.

Bevor Adapter laufen koennen, muessen die Quellen
in der DB stehen (Measurement.station_id → stations.source_id → sources.id
ist FK). Der Seeder upsertet das YAML-Register idempotent: vorhandene
Quellen werden aktualisiert, neue eingefuegt, geloeschte YAML-Eintraege
bleiben unberuehrt (kein Loeschen — Datenverweis-Sicherheit).

Aufbau:
    load_sources_yaml(path) -> List[dict]   # pure Funktion, testbar ohne DB
    source_dict_to_orm(d) -> Source         # dict → ORM-Objekt, testbar
    seed_sources(session, sources) -> int   # upsert via session.merge

Mapping-Hinweis typ/quellentyp: das YAML-Feld ``typ`` traegt die Werte
amtlich | Buergernetz | Forschung | Aggregator. Die ORM-Tabelle hat sowohl
``typ`` (NOT NULL, ohne CHECK) als auch ``quellentyp`` (NOT NULL, mit CHECK). Beide Spalten bekommen denselben YAML-Wert — das ist die
bestehende Redundanz.
"""

from datetime import date
from pathlib import Path
from typing import List, Optional, Union

import yaml
from sqlalchemy.orm import Session

from app.config import settings
from app.models.source import Source

# Projekt-Root: backend/app/ingest/seeder.py → drei Ebenen hoch.
PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_YAML_PATH = PROJECT_ROOT / "sources" / "sources.yaml"


def _default_yaml_path() -> Path:
    """Pfad zu sources.yaml — env-gesteuert (Container) oder Heuristik."""
    env_path = settings.sources_yaml_path
    if env_path:
        return Path(env_path)
    return DEFAULT_YAML_PATH


# ---------------------------------------------------------------------------
# YAML-Laden — pure Funktion (keine DB, kein Session-Bezug)
# ---------------------------------------------------------------------------

def load_sources_yaml(path: Optional[Union[str, Path]] = None) -> List[dict]:
    """Liest sources.yaml und gibt die Liste der Quell-Dicts zurueck.

    Erwartet ein Top-Level-Key ``sources`` mit einer Liste. Wirft ValueError
    bei fehlender Datei oder falschem Aufbau — der Seeder darf nicht
    stumm durchlaufen und eine leere DB hinterlassen.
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
# dict → ORM — testbar ohne Session
# ---------------------------------------------------------------------------

# Felder, die direkt aus dem YAML-Dict in die ORM-Spalten wandeln.
# ``typ`` und ``quellentyp`` werden beide aus dem YAML-Feld ``typ`` gesetzt
# (siehe Modul-Docstring zur Redundanz).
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
    """Wandelt '2026-12-04' (str) → date. None/leer → None."""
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
    """Mappt ein YAML-Quell-Dict auf ein Source-ORM-Objekt (ohne Session).

    Nicht im YAML enthaltene optionale Spalten bleiben None / Server-Default.
    Wirft KeyError wenn ``id`` oder ``typ`` fehlen (Mindestfelder).
    """
    if "id" not in d:
        raise KeyError("Quelle ohne 'id'")
    if "typ" not in d:
        raise KeyError(f"Quelle {d.get('id')!r} ohne 'typ'")

    kwargs: dict = {}
    for field in _DIRECT_FIELDS:
        if field in d:
            kwargs[field] = d[field]

    # typ und quellentyp aus demselben YAML-Feld (Redundanz, siehe Docstring).
    typ_val = d["typ"]
    kwargs["typ"] = typ_val
    kwargs["quellentyp"] = typ_val

    kwargs["letzter_prueftermin"] = _parse_prueftermin(d.get("letzter_prueftermin"))

    return Source(**kwargs)


# ---------------------------------------------------------------------------
# Upsert in die DB
# ---------------------------------------------------------------------------

def seed_sources(
    session: Session,
    sources: Optional[List[dict]] = None,
) -> int:
    """Upsertet alle Quellen aus sources.yaml in die sources-Tabelle.

    Nutzt session.merge (PK-basiert: id vorhanden → UPDATE, sonst INSERT).
    Idempotent — wiederholter Aufruf aktualisiert nur Werte, legt nichts
    doppelt an. commit erfolgt hier. Gibt die Anzahl verarbeiteter Quellen
    zurueck.

    ``sources`` kann vorab geladen uebergeben werden (zweckmaessig fuer
    Tests oder CLI); ohne Angabe wird sources.yaml geladen.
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
