-- 0003_welle3_einheit.sql
--
-- Problem: sources.einheit is VARCHAR(32), the YAML field `einheit` partly
-- contains descriptive text (e.g. STUK/FMI: "µSv/h (Dosisleistung, aus
-- FMI-Doku: 'dose rate of external radiation'; Wert 0.108 …)", 116 characters).
-- Seeding from sources.yaml causes StringDataRightTruncation.
--
-- Solution: widen the column to VARCHAR(256). According to the data model
-- the unit is primarily µSv/h / cpm / nSv/h; the YAML additionally carries
-- explanations, which are preserved (separating unit vs. description
-- is a later cleanup step).
--
-- Usage: psql -d radiationatlas -f 0003_welle3_einheit.sql

ALTER TABLE sources
    ALTER COLUMN einheit TYPE VARCHAR(256);

-- Check
SELECT column_name, data_type, character_maximum_length
FROM information_schema.columns
WHERE table_name = 'sources' AND column_name = 'einheit';
