# Backend

FastAPI service with one adapter per data source and a PostGIS database.

```sh
python3.13 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m pytest tests -q
```

The tests use the invented fixtures in `../fixtures/` and need no network or
database. PostGIS tests only run if `RADAR_DB_DSN_TEST` points to an empty
throwaway database.

Run against a database:

```sh
RADAR_DB_DSN=postgresql+psycopg://ra:PASSWORD@localhost:5432/radiationatlas \
  uvicorn app.main:app --reload
```

All settings are in `app/config.py` (environment prefix `RADAR_`). The schema is
in `migrations/versions/*.sql`; apply the files in order.

| Folder | Content |
|---|---|
| `app/adapters/` | Fetch and parse each source |
| `app/ingest/` | Scheduler, plausibility checks, baseline, classification, storage |
| `app/api/v1/` | HTTP endpoints |
| `app/chat/` | Creator chat bridge: storage, Telegram long-polling/Topics, quiet hours & email fallback |
| `app/models/`, `app/schemas/` | Database models and API schemas |
