-- 0002_phase4_extensions.sql — Schemaerweiterungen
--
-- Erweitert das Schema aus 0001_initial.sql um:
--   1. sources.quellentyp       — amtlich | Buergernetz | Forschung | Aggregator
--   2. stations.station_typ     — fest | mobile | unbekannt
--   3. stations.bestaetigt      — true (amtlich) / false (Buergernetz)
--   4. measurements.devicetype_id — Safecast-Geraetetyp (None=mobile, "Pointcast V1"=fixed)
--
-- Ausfuehrung: psql -d radiationatlas -f 0002_phase4_extensions.sql

-- 1. sources: quellentyp ergaenzen
ALTER TABLE sources
    ADD COLUMN IF NOT EXISTS quellentyp VARCHAR(32) NOT NULL DEFAULT 'amtlich';

ALTER TABLE sources
    DROP CONSTRAINT IF EXISTS ck_sources_quellentyp;

ALTER TABLE sources
    ADD CONSTRAINT ck_sources_quellentyp
    CHECK (quellentyp IN ('amtlich','Buergernetz','Forschung','Aggregator'));

-- 2. stations: station_typ und bestaetigt ergaenzen
ALTER TABLE stations
    ADD COLUMN IF NOT EXISTS station_typ VARCHAR(32) DEFAULT 'unbekannt';

ALTER TABLE stations
    ADD COLUMN IF NOT EXISTS bestaetigt BOOLEAN NOT NULL DEFAULT true;

ALTER TABLE stations
    DROP CONSTRAINT IF EXISTS ck_stations_station_typ;

ALTER TABLE stations
    ADD CONSTRAINT ck_stations_station_typ
    CHECK (station_typ IN ('fest','mobile','unbekannt'));

-- 3. measurements: devicetype_id ergaenzen (Safecast, optional)
ALTER TABLE measurements
    ADD COLUMN IF NOT EXISTS devicetype_id VARCHAR(64);
