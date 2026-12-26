-- 0003_welle3_einheit.sql
--
-- Problem: sources.einheit ist VARCHAR(32), das YAML-Feld `einheit` enthaelt
-- teils beschreibenden Text (z. B. STUK/FMI: "µSv/h (Dosisleistung, aus
-- FMI-Doku: 'dose rate of external radiation'; Wert 0.108 …)", 116 Zeichen).
-- Beim Seeden aus sources.yaml kommt es zu StringDataRightTruncation.
--
-- Loesung: Spalte auf VARCHAR(256) verbreitern. Die Einheit ist laut
-- Datenmodell primär µSv/h / cpm / nSv/h; das YAML fuehrt zusaetzlich
-- Erlaeuterungen, die konserviert werden (Trennung Einheit vs. Beschreibung
-- ist ein spaeterer Aufräum-Schritt).
--
-- Ausfuehrung: psql -d radiationatlas -f 0003_welle3_einheit.sql

ALTER TABLE sources
    ALTER COLUMN einheit TYPE VARCHAR(256);

-- Kontrolle
SELECT column_name, data_type, character_maximum_length
FROM information_schema.columns
WHERE table_name = 'sources' AND column_name = 'einheit';
