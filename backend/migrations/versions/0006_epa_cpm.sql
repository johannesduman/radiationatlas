-- 0006_epa_cpm.sql — CPM-Kanaele der EPA-RadNet-Monitore in eigener Tabelle.
-- Ausfuehrung: psql -d radiationatlas -f 0006_epa_cpm.sql (nach 0005).

CREATE TABLE IF NOT EXISTS epa_cpm (
    station_id  bigint      NOT NULL REFERENCES stations (id),
    zeitstempel timestamptz NOT NULL,
    r02 real, r03 real, r04 real, r05 real,
    r06 real, r07 real, r08 real, r09 real,
    PRIMARY KEY (station_id, zeitstempel)
);
