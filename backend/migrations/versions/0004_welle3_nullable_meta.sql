-- 0004_welle3_nullable_meta.sql
--
-- Problem: sources.endpoint / sources.format / sources.einheit sind NOT NULL,
-- aber das YAML-Register enthaelt Quellen ohne Live-Endpunkt (nur_link,
-- anfrage_offen) bzw. ohne bereits spezifizierte Einheit. Beim Seeden aus
-- sources.yaml kommt es zu NotNullViolation.
--
-- Loesung: die drei Spalten nullable machen. Das ist die ehrliche Abbildung
-- des Registers: nicht-aktive Quellen haben (noch) keinen Endpunkt / keine
-- Einheit. Aktive Quellen (status=aktiv) haben alle drei gesetzt — das bleibt
-- unberuehrt. Adapter lesen Endpunkt/Einheit aus der eigenen Klasse, nicht
-- aus dieser Tabelle; die Spalten hier sind rein metadaten-fuehrend.
--
-- Ausfuehrung: psql -d radiationatlas -f 0004_welle3_nullable_meta.sql

ALTER TABLE sources ALTER COLUMN endpoint DROP NOT NULL;
ALTER TABLE sources ALTER COLUMN format  DROP NOT NULL;
ALTER TABLE sources ALTER COLUMN einheit DROP NOT NULL;

-- Kontrolle
SELECT column_name, is_nullable
FROM information_schema.columns
WHERE table_name = 'sources' AND column_name IN ('endpoint','format','einheit')
ORDER BY column_name;
