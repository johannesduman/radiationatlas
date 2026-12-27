-- 0005_dedupe_flags_smtp.sql — Data quality fixes 2026-12-24
--
-- Findings:
-- 1. BfS duplicates: 2,444 duplicate (station_id, zeitstempel) pairs, because the
--    persister dedup did not see batch-internal ones under autoflush=False.
--    Code fix: persister.py uses INSERT ... ON CONFLICT DO UPDATE — this
--    index is its arbiter AND the safety net against regressions.
-- 2. Safecast foreign quantities: 26 rows with roheinheit celcius/pm10 ug/m3
--    (legacy from before the unit filter of the adapter). The latest CTEs of the API
--    now filter on valid flags; the rows are additionally
--    deleted — they are not
--    radiation measurements.
-- 3. ingest_runs.anzahl_uebersprungen — counter for non-persistable
--    measurements (without station_id/timestamp), otherwise
--    e.g. a total EPA failure stays invisible as "erfolgreich".
--
-- Usage: psql -d radiationatlas -f 0005_dedupe_flags_smtp.sql
-- Beforehand: backup recommended (docker exec ... pg_dump).
-- Everything in ONE transaction: all or nothing.

BEGIN;

-- Check before
SELECT 'dubletten_vorher' AS kontrolle, count(*) FROM (
  SELECT station_id, zeitstempel, source_id
  FROM measurements GROUP BY 1,2,3 HAVING count(*) > 1) x;
SELECT 'fremdeinheiten_vorher' AS kontrolle, count(*)
FROM measurements
WHERE source_id = 'safecast' AND roheinheit NOT IN ('cpm', 'µSv/h');

-- 1. Clean up duplicates: keep the row with the newest ingest_run_id
--    (same run → higher id; ingest_run_id can be NULL → COALESCE).
DELETE FROM measurements a
USING measurements b
WHERE a.station_id = b.station_id
  AND a.zeitstempel = b.zeitstempel
  AND a.source_id = b.source_id
  AND (COALESCE(a.ingest_run_id, 0), a.id) < (COALESCE(b.ingest_run_id, 0), b.id);

-- 2. Delete Safecast foreign quantities (celcius, pm10 ug/m3)
DELETE FROM measurements
WHERE source_id = 'safecast'
  AND roheinheit NOT IN ('cpm', 'µSv/h');

-- 3. Arbiter + safety net for ON CONFLICT in the persister
CREATE UNIQUE INDEX uq_measurements_station_zeit_source
  ON measurements (station_id, zeitstempel, source_id);

-- 4. Counter for skipped measurements (Fix 4)
ALTER TABLE ingest_runs
  ADD COLUMN anzahl_uebersprungen integer NOT NULL DEFAULT 0;

-- All or nothing: commit index + column only once the cleanup has succeeded.
COMMIT;

-- Check after
SELECT 'dubletten_nachher' AS kontrolle, count(*) FROM (
  SELECT station_id, zeitstempel, source_id
  FROM measurements GROUP BY 1,2,3 HAVING count(*) > 1) x;
SELECT 'fremdeinheiten_nachher' AS kontrolle, count(*)
FROM measurements
WHERE source_id = 'safecast' AND roheinheit NOT IN ('cpm', 'µSv/h');
SELECT 'idx_vorhanden' AS kontrolle, indexname
FROM pg_indexes
WHERE indexname = 'uq_measurements_station_zeit_source';
SELECT 'spalte_vorhanden' AS kontrolle, column_name, data_type, column_default
FROM information_schema.columns
WHERE table_name = 'ingest_runs' AND column_name = 'anzahl_uebersprungen';
