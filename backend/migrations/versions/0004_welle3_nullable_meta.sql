-- 0004_welle3_nullable_meta.sql
--
-- Problem: sources.endpoint / sources.format / sources.einheit are NOT NULL,
-- but the YAML register contains sources without a live endpoint (nur_link,
-- anfrage_offen) or without a unit specified yet. Seeding from
-- sources.yaml causes NotNullViolation.
--
-- Solution: make the three columns nullable. This is the honest representation
-- of the register: non-active sources have no endpoint / no unit
-- (yet). Active sources (status=aktiv) have all three set — that remains
-- untouched. Adapters read endpoint/unit from their own class, not
-- from this table; the columns here are purely for holding metadata.
--
-- Usage: psql -d radiationatlas -f 0004_welle3_nullable_meta.sql

ALTER TABLE sources ALTER COLUMN endpoint DROP NOT NULL;
ALTER TABLE sources ALTER COLUMN format  DROP NOT NULL;
ALTER TABLE sources ALTER COLUMN einheit DROP NOT NULL;

-- Check
SELECT column_name, is_nullable
FROM information_schema.columns
WHERE table_name = 'sources' AND column_name IN ('endpoint','format','einheit')
ORDER BY column_name;
