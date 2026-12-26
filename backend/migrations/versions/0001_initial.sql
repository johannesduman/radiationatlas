-- 0001_initial.sql — Initiales Schema fuer RadiationAtlas
-- Alle 6 Tabellen.
-- Ausfuehrung: psql -d radiationatlas -f 0001_initial.sql
--
-- Entscheidung: qualitaetsflag und duplicate_links.typ als VARCHAR mit
-- CHECK-Constraint statt native PG ENUM, weil:
--   1. ENUMs in PostgreSQL sind schwer zu aendern (keine REMOVE VALUE).
--   2. VARCHAR + CHECK erlaubt einfuegen neuer Werte ohne Migration.
--   3. SQLAlchemy-Unterstützung fuer PG ENUM ist umständlich.
--   Die CHECK-Constraints erzwingen die erlaubten Werte trotzdem.

-- 0. PostGIS aktivieren
CREATE EXTENSION IF NOT EXISTS postgis;

-- 1. sources
CREATE TABLE sources (
    id              VARCHAR(64) PRIMARY KEY,
    name            VARCHAR(256) NOT NULL,
    land            VARCHAR(16) NOT NULL,
    betreiber       VARCHAR(256),
    typ             VARCHAR(32) NOT NULL,
    endpoint        TEXT NOT NULL,
    endpoint_timeseries TEXT,
    format          VARCHAR(64) NOT NULL,
    einheit         VARCHAR(32) NOT NULL,
    messgroesse     VARCHAR(128),
    intervall       VARCHAR(32),
    stationen_ca    INTEGER,
    lizenz          VARCHAR(256),
    lizenz_url      TEXT,
    attribution     VARCHAR(512),
    status          VARCHAR(16) NOT NULL DEFAULT 'ungeprueft',
    letzter_prueftermin DATE,
    anfrage         TEXT,
    kategorie       VARCHAR(32)
);
CREATE INDEX idx_sources_status ON sources (status);
CREATE INDEX idx_sources_land ON sources (land);

-- 2. stations
CREATE TABLE stations (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source_id       VARCHAR(64) NOT NULL REFERENCES sources(id),
    name            VARCHAR(256) NOT NULL,
    lat             DOUBLE PRECISION NOT NULL CHECK (lat BETWEEN -90 AND 90),
    lon             DOUBLE PRECISION NOT NULL CHECK (lon BETWEEN -180 AND 180),
    geo             GEOGRAPHY(POINT, 4326) NOT NULL,
    hoehe           REAL,
    aktiv           BOOLEAN NOT NULL DEFAULT true,
    erste_messung   TIMESTAMPTZ,
    letzte_messung  TIMESTAMPTZ,
    CONSTRAINT uq_stations_source_name UNIQUE (source_id, name)
);
CREATE INDEX idx_stations_source_id ON stations (source_id);
CREATE INDEX idx_stations_geo ON stations USING GIST (geo);
CREATE INDEX idx_stations_aktiv ON stations (aktiv);

-- 3. ingest_runs
CREATE TABLE ingest_runs (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source_id       VARCHAR(64) NOT NULL REFERENCES sources(id),
    gestartet_am    TIMESTAMPTZ NOT NULL,
    beendet_am      TIMESTAMPTZ,
    status          VARCHAR(16) NOT NULL DEFAULT 'laufend',
    anzahl_neu      INTEGER DEFAULT 0,
    anzahl_aktualisiert INTEGER DEFAULT 0,
    fehler          TEXT,
    timeout         BOOLEAN DEFAULT false,
    http_status     SMALLINT
);
CREATE INDEX idx_ingest_source_status ON ingest_runs (source_id, status);
CREATE INDEX idx_ingest_gestartet ON ingest_runs (gestartet_am DESC);

-- 4. measurements
CREATE TABLE measurements (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    station_id      BIGINT NOT NULL REFERENCES stations(id),
    zeitstempel     TIMESTAMPTZ NOT NULL,
    rohwert         DOUBLE PRECISION NOT NULL,
    roheinheit      VARCHAR(16) NOT NULL,
    wert_usvh       DOUBLE PRECISION,
    einheit_usvh    VARCHAR(16) DEFAULT 'µSv/h',
    qualitaetsflag  VARCHAR(32) CHECK (qualitaetsflag IN (
        'raw_ok',
        'converted_from_nSvh',
        'converted_from_nGyh',
        'cpm_relative',
        'rejected_negative',
        'rejected_zero_coord',
        'rejected_future_ts',
        'rejected_outlier',
        'stale'
    )),
    messgroesse     VARCHAR(64),
    source_id       VARCHAR(64) NOT NULL REFERENCES sources(id),
    ingest_run_id   BIGINT REFERENCES ingest_runs(id)
);
CREATE INDEX idx_measurements_station_zeit ON measurements (station_id, zeitstempel DESC);
CREATE INDEX idx_measurements_zeitstempel ON measurements (zeitstempel);
CREATE INDEX idx_measurements_source_id ON measurements (source_id);
CREATE INDEX idx_measurements_ingest_run ON measurements (ingest_run_id);

-- 5. station_baselines
CREATE TABLE station_baselines (
    station_id      BIGINT PRIMARY KEY REFERENCES stations(id),
    median_30d      DOUBLE PRECISION,
    mad_30d         DOUBLE PRECISION,
    berechnet_am    TIMESTAMPTZ NOT NULL,
    n_werte         INTEGER NOT NULL
);
CREATE INDEX idx_baselines_berechnet_am ON station_baselines (berechnet_am);

-- 6. duplicate_links
CREATE TABLE duplicate_links (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    station_a       BIGINT NOT NULL REFERENCES stations(id),
    station_b       BIGINT NOT NULL REFERENCES stations(id),
    typ             VARCHAR(64) CHECK (typ IN (
        'gleicher_ort',
        'werte_ueberlappend',
        'koordinaten_nah'
    )),
    distanz_m       REAL,
    schwellen_konfig JSONB,
    erstellt_am     TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX idx_dupes_a_b_typ ON duplicate_links (station_a, station_b, typ);
CREATE INDEX idx_dupes_station_b ON duplicate_links (station_b);
