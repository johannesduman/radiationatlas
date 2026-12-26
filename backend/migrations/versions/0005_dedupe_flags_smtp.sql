-- 0005_dedupe_flags_smtp.sql — Datenqualitäts-Fixes 2026-12-24
--
-- Befunde:
-- 1. BfS-Dubletten: 2.444 doppelte (station_id, zeitstempel)-Paare, weil der
--    Persister-Dedup unter autoflush=False Batch-Interne nicht sah.
--    Code-Fix: persister.py nutzt INSERT ... ON CONFLICT DO UPDATE — dieser
--    Index ist dessen Arbiter UND das Safety-Net gegen Rückschritte.
-- 2. Safecast-Fremdmessgrößen: 26 Zeilen mit roheinheit celcius/pm10 ug/m3
--    (Altlast vor dem Einheitenfilter des Adapters). Die latest-CTEs der API
--    filtern inzwischen auf gültige Flags; die Zeilen werden zusätzlich
--    gelöscht — es sind keine
--    Strahlungsmessungen.
-- 3. ingest_runs.anzahl_uebersprungen — Zähler für nicht
--    persistierbare Messungen (ohne station_id/Zeitstempel), sonst bleibt
--    z. B. ein EPA-Gesamtausfall als „erfolgreich" unsichtbar.
--
-- Ausführung: psql -d radiationatlas -f 0005_dedupe_flags_smtp.sql
-- Vorher: Backup empfohlen (docker exec ... pg_dump).
-- Alles in EINER Transaktion: alles oder nichts.

BEGIN;

-- Kontrolle Vorher
SELECT 'dubletten_vorher' AS kontrolle, count(*) FROM (
  SELECT station_id, zeitstempel, source_id
  FROM measurements GROUP BY 1,2,3 HAVING count(*) > 1) x;
SELECT 'fremdeinheiten_vorher' AS kontrolle, count(*)
FROM measurements
WHERE source_id = 'safecast' AND roheinheit NOT IN ('cpm', 'µSv/h');

-- 1. Dubletten aufräumen: Zeile mit neuestem ingest_run_id behalten
--    (gleicher Lauf → höhere id; ingest_run_id kann NULL sein → COALESCE).
DELETE FROM measurements a
USING measurements b
WHERE a.station_id = b.station_id
  AND a.zeitstempel = b.zeitstempel
  AND a.source_id = b.source_id
  AND (COALESCE(a.ingest_run_id, 0), a.id) < (COALESCE(b.ingest_run_id, 0), b.id);

-- 2. Safecast-Fremdmessgrößen löschen (celcius, pm10 ug/m3)
DELETE FROM measurements
WHERE source_id = 'safecast'
  AND roheinheit NOT IN ('cpm', 'µSv/h');

-- 3. Arbiter + Safety-Net für ON CONFLICT im Persister
CREATE UNIQUE INDEX uq_measurements_station_zeit_source
  ON measurements (station_id, zeitstempel, source_id);

-- 4. Zähler für übersprungene Messungen (Fix 4)
ALTER TABLE ingest_runs
  ADD COLUMN anzahl_uebersprungen integer NOT NULL DEFAULT 0;

-- Alles-oder-nichts: Index + Spalte erst committen, wenn Aufräumen klappte.
COMMIT;

-- Kontrolle Nachher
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
