/**
 * Dev fixtures — schema-compliant sample data for UI development.
 *
 * WHY: Without a live DB the backend provides no data. But to develop
 * the map and station detail we need data that covers all schema
 * cases (classifications, CPM hatching, unconfirmed citizen values,
 * duplicates). These fixtures are modeled on realistic background radiation values.
 *
 * NO made-up sources/licenses — the 6 sources are the real active
 * sources (sources.yaml). Values are demo values, clearly marked.
 *
 * Activation: src/api/client.ts uses import.meta.env.DEV.
 */

import type {
  Baseline,
  Classification,
  Measurement,
  Source,
  Station,
} from "./types";

// --- 6 real sources (source_id + license from sources.yaml) ---

export const fixtureSources: Source[] = [
  {
    id: "bfs_odl",
    name: "BfS ODL (Deutschland)",
    land: "DE",
    betreiber: "Bundesamt für Strahlenschutz",
    typ: "amtlich",
    endpoint: "https://odlinfo.bfs.de/wfs",
    endpoint_timeseries: null,
    format: "WFS GeoJSON",
    einheit: "µSv/h",
    messgroesse: "Ortsdosisleistung",
    intervall: "stündlich",
    stationen_ca: 1700,
    lizenz: "dl-de/by-2-0",
    lizenz_url: "https://www.govdata.de/dl-de/by-2-0",
    attribution: "© BfS",
    status: "aktiv",
    letzter_prueftermin: "2026-12-04",
    kategorie: "amtlich",
    quellentyp: "amtlich",
  },
  {
    id: "stuk_fmi",
    name: "STUK/FMI (Finnland)",
    land: "FI",
    betreiber: "Strålsäkerhetscentral / Ilmatieteen laitos",
    typ: "amtlich",
    endpoint: "https://inspire.fmi.fi/wfs",
    endpoint_timeseries: null,
    format: "WFS XML",
    einheit: "µSv/h",
    messgroesse: "Ortsdosisleistung",
    intervall: "stündlich",
    stationen_ca: 258,
    lizenz: "CC BY 4.0",
    lizenz_url: "https://creativecommons.org/licenses/by/4.0/",
    attribution: "© STUK/FMI",
    status: "aktiv",
    letzter_prueftermin: "2026-12-04",
    kategorie: "amtlich",
    quellentyp: "amtlich",
  },
  {
    id: "health_canada",
    name: "Health Canada FPS",
    land: "CA",
    betreiber: "Health Canada",
    typ: "amtlich",
    endpoint: "https://open.canada.ca",
    endpoint_timeseries: null,
    format: "ESRI REST",
    einheit: "nSv/h",
    messgroesse: "Ortsdosisleistung",
    intervall: "stündlich",
    stationen_ca: 91,
    lizenz: "Open Government Licence – Canada",
    lizenz_url: "https://open.canada.ca/en/open-government-licence-canada",
    attribution: "© Health Canada",
    status: "aktiv",
    letzter_prueftermin: "2026-12-04",
    kategorie: "amtlich",
    quellentyp: "amtlich",
  },
  {
    id: "epa_radnet",
    name: "EPA RadNet (USA)",
    land: "US",
    betreiber: "US Environmental Protection Agency",
    typ: "amtlich",
    endpoint: "https://www.epa.gov/radnet",
    endpoint_timeseries: null,
    format: "CSV",
    einheit: "nSv/h + CPM",
    messgroesse: "Gamma-Ortsdosisleistung",
    intervall: "stündlich",
    stationen_ca: 200,
    lizenz: "Public Domain",
    lizenz_url: "https://www.epa.gov",
    attribution: "© EPA (Public Domain)",
    status: "aktiv",
    letzter_prueftermin: "2026-12-04",
    kategorie: "amtlich",
    quellentyp: "amtlich",
  },
  {
    id: "safecast",
    name: "Safecast (weltweit)",
    land: "weltweit",
    betreiber: "Safecast",
    typ: "Buergernetz",
    endpoint: "https://api.safecast.org",
    endpoint_timeseries: null,
    format: "JSON",
    einheit: "CPM",
    messgroesse: "Gamma-Zählrate (Geiger-Müller)",
    intervall: "stündlich",
    stationen_ca: 5000,
    lizenz: "CC0",
    lizenz_url: "https://creativecommons.org/publicdomain/zero/1.0/",
    attribution: "© Safecast (CC0)",
    status: "aktiv",
    letzter_prueftermin: "2026-12-04",
    kategorie: "Buergernetz",
    quellentyp: "Buergernetz",
  },
  {
    id: "tw_aec",
    name: "AEC/NUSC (Taiwan)",
    land: "TW",
    betreiber: "Atomic Energy Council / National Radiation Monitoring Center",
    typ: "amtlich",
    endpoint: "https://www.aec.gov.tw",
    endpoint_timeseries: null,
    format: "CSV",
    einheit: "µSv/h",
    messgroesse: "Ortsdosisleistung",
    intervall: "stündlich",
    stationen_ca: 300,
    lizenz: "Open Government Data License 1.0",
    lizenz_url: "https://data.gov.tw/license",
    attribution: "© AEC/NUSC Taiwan",
    status: "aktiv",
    letzter_prueftermin: "2026-12-04",
    kategorie: "amtlich",
    quellentyp: "amtlich",
  },
];

// --- Stations (sample coordinates, spread across the 6 sources) ---

export const fixtureStations: Station[] = [
  { id: 1, source_id: "bfs_odl", name: "Berlin-Mitte", lat: 52.52, lon: 13.405, hoehe: 34, aktiv: true, erste_messung: "2026-11-06T00:00:00Z", letzte_messung: "2026-12-06T09:00:00Z", station_typ: "fest", bestaetigt: true },
  { id: 2, source_id: "bfs_odl", name: "München-Nord", lat: 48.137, lon: 11.575, hoehe: 519, aktiv: true, erste_messung: "2026-11-06T00:00:00Z", letzte_messung: "2026-12-06T09:00:00Z", station_typ: "fest", bestaetigt: true },
  { id: 3, source_id: "bfs_odl", name: "Hamburg-Mitte", lat: 53.551, lon: 9.993, hoehe: 6, aktiv: true, erste_messung: "2026-11-06T00:00:00Z", letzte_messung: "2026-12-06T09:00:00Z", station_typ: "fest", bestaetigt: true },
  { id: 4, source_id: "stuk_fmi", name: "Helsinki-Kumpula", lat: 60.197, lon: 24.956, hoehe: 26, aktiv: true, erste_messung: "2026-11-06T00:00:00Z", letzte_messung: "2026-12-06T08:00:00Z", station_typ: "fest", bestaetigt: true },
  { id: 5, source_id: "stuk_fmi", name: "Rovaniemi", lat: 66.504, lon: 25.729, hoehe: 195, aktiv: true, erste_messung: "2026-11-06T00:00:00Z", letzte_messung: "2026-12-06T08:00:00Z", station_typ: "fest", bestaetigt: true },
  { id: 6, source_id: "health_canada", name: "Toronto", lat: 43.653, lon: -79.383, hoehe: 76, aktiv: true, erste_messung: "2026-11-06T00:00:00Z", letzte_messung: "2026-12-06T08:00:00Z", station_typ: "fest", bestaetigt: true },
  { id: 7, source_id: "health_canada", name: "Vancouver", lat: 49.282, lon: -123.12, hoehe: 4, aktiv: true, erste_messung: "2026-11-06T00:00:00Z", letzte_messung: "2026-12-06T08:00:00Z", station_typ: "fest", bestaetigt: true },
  { id: 8, source_id: "epa_radnet", name: "New York City", lat: 40.713, lon: -74.006, hoehe: 10, aktiv: true, erste_messung: "2026-11-06T00:00:00Z", letzte_messung: "2026-12-06T08:00:00Z", station_typ: "fest", bestaetigt: true },
  { id: 9, source_id: "epa_radnet", name: "Chicago", lat: 41.878, lon: -87.63, hoehe: 181, aktiv: true, erste_messung: "2026-11-06T00:00:00Z", letzte_messung: "2026-12-06T08:00:00Z", station_typ: "fest", bestaetigt: true },
  { id: 10, source_id: "safecast", name: "Tokyo (Pointcast)", lat: 35.676, lon: 139.65, hoehe: 40, aktiv: true, erste_messung: "2026-11-06T00:00:00Z", letzte_messung: "2026-12-06T09:00:00Z", station_typ: "fest", bestaetigt: false },
  { id: 11, source_id: "safecast", name: "Fukushima (bGeigie)", lat: 37.76, lon: 140.47, hoehe: 60, aktiv: true, erste_messung: "2026-11-06T00:00:00Z", letzte_messung: "2026-12-06T09:00:00Z", station_typ: "mobile", bestaetigt: false },
  { id: 12, source_id: "tw_aec", name: "Taipei", lat: 25.033, lon: 121.565, hoehe: 9, aktiv: true, erste_messung: "2026-11-06T00:00:00Z", letzte_messung: "2026-12-06T09:00:00Z", station_typ: "fest", bestaetigt: true },
];

// --- Measurements (current values, various flags/classifications) ---
// Berlin 0.115 µSv/h = sample value. Normal background radiation 0.05-0.20.

export const fixtureMeasurements: Measurement[] = [
  { id: 101, station_id: 1, zeitstempel: "2026-12-06T09:00:00Z", rohwert: 0.115, roheinheit: "µSv/h", wert_usvh: 0.115, einheit_usvh: "µSv/h", qualitaetsflag: "raw_ok", messgroesse: "Ortsdosisleistung", source_id: "bfs_odl", ingest_run_id: null, devicetype_id: null },
  { id: 102, station_id: 2, zeitstempel: "2026-12-06T09:00:00Z", rohwert: 0.18, roheinheit: "µSv/h", wert_usvh: 0.18, einheit_usvh: "µSv/h", qualitaetsflag: "raw_ok", messgroesse: "Ortsdosisleistung", source_id: "bfs_odl", ingest_run_id: null, devicetype_id: null },
  { id: 103, station_id: 3, zeitstempel: "2026-12-06T09:00:00Z", rohwert: 0.09, roheinheit: "µSv/h", wert_usvh: 0.09, einheit_usvh: "µSv/h", qualitaetsflag: "raw_ok", messgroesse: "Ortsdosisleistung", source_id: "bfs_odl", ingest_run_id: null, devicetype_id: null },
  { id: 104, station_id: 4, zeitstempel: "2026-12-06T08:00:00Z", rohwert: 0.12, roheinheit: "µSv/h", wert_usvh: 0.12, einheit_usvh: "µSv/h", qualitaetsflag: "raw_ok", messgroesse: "Ortsdosisleistung", source_id: "stuk_fmi", ingest_run_id: null, devicetype_id: null },
  { id: 105, station_id: 5, zeitstempel: "2026-12-06T08:00:00Z", rohwert: 0.11, roheinheit: "µSv/h", wert_usvh: 0.11, einheit_usvh: "µSv/h", qualitaetsflag: "raw_ok", messgroesse: "Ortsdosisleistung", source_id: "stuk_fmi", ingest_run_id: null, devicetype_id: null },
  { id: 106, station_id: 6, zeitstempel: "2026-12-06T08:00:00Z", rohwert: 75, roheinheit: "nSv/h", wert_usvh: 0.075, einheit_usvh: "µSv/h", qualitaetsflag: "converted_from_nSvh", messgroesse: "Ortsdosisleistung", source_id: "health_canada", ingest_run_id: null, devicetype_id: null },
  { id: 107, station_id: 7, zeitstempel: "2026-12-06T08:00:00Z", rohwert: 60, roheinheit: "nSv/h", wert_usvh: 0.06, einheit_usvh: "µSv/h", qualitaetsflag: "converted_from_nSvh", messgroesse: "Ortsdosisleistung", source_id: "health_canada", ingest_run_id: null, devicetype_id: null },
  { id: 108, station_id: 8, zeitstempel: "2026-12-06T08:00:00Z", rohwert: 90, roheinheit: "nSv/h", wert_usvh: 0.09, einheit_usvh: "µSv/h", qualitaetsflag: "converted_from_nSvh", messgroesse: "Ortsdosisleistung", source_id: "epa_radnet", ingest_run_id: null, devicetype_id: null },
  { id: 109, station_id: 9, zeitstempel: "2026-12-06T08:00:00Z", rohwert: 85, roheinheit: "nSv/h", wert_usvh: 0.085, einheit_usvh: "µSv/h", qualitaetsflag: "converted_from_nSvh", messgroesse: "Ortsdosisleistung", source_id: "epa_radnet", ingest_run_id: null, devicetype_id: null },
  { id: 110, station_id: 10, zeitstempel: "2026-12-06T09:00:00Z", rohwert: 38, roheinheit: "cpm", wert_usvh: null, einheit_usvh: null, qualitaetsflag: "cpm_relative", messgroesse: "Gamma-Zählrate (Geiger-Müller, CPM)", source_id: "safecast", ingest_run_id: null, devicetype_id: "Pointcast V1" },
  { id: 111, station_id: 11, zeitstempel: "2026-12-06T09:00:00Z", rohwert: 52, roheinheit: "cpm", wert_usvh: null, einheit_usvh: null, qualitaetsflag: "cpm_relative", messgroesse: "Gamma-Zählrate (Geiger-Müller, CPM)", source_id: "safecast", ingest_run_id: null, devicetype_id: null },
  { id: 112, station_id: 12, zeitstempel: "2026-12-06T09:00:00Z", rohwert: 0.072, roheinheit: "µSv/h", wert_usvh: 0.072, einheit_usvh: "µSv/h", qualitaetsflag: "raw_ok", messgroesse: "Ortsdosisleistung", source_id: "tw_aec", ingest_run_id: null, devicetype_id: null },
];

// --- Baselines (median + MAD 30d, for stations with ≥7 values) ---

export const fixtureBaselines: Baseline[] = [
  { station_id: 1, median_30d: 0.108, mad_30d: 0.012, berechnet_am: "2026-12-06T09:00:00Z", n_werte: 30 },
  { station_id: 2, median_30d: 0.155, mad_30d: 0.015, berechnet_am: "2026-12-06T09:00:00Z", n_werte: 30 },
  { station_id: 10, median_30d: 35, mad_30d: 5, berechnet_am: "2026-12-06T09:00:00Z", n_werte: 28 },
  { station_id: 12, median_30d: 0.07, mad_30d: 0.008, berechnet_am: "2026-12-06T09:00:00Z", n_werte: 30 },
];

// --- Classifications (classification of the most recent value) ---
// Berlin 0.115 vs median 0.108, MAD 0.012 → delta 0.007 < 3×MAD → normal.
// München is set to deutlich_erhoeht by hand so that the level shows up in the sample data
// (delta 0.025 is only about 1.7×MAD).

export const fixtureClassifications: Classification[] = [
  { station_id: 1, messung_id: 101, einstufung: "normal", median_30d: 0.108, mad_30d: 0.012, n_werte: 30 },
  { station_id: 2, messung_id: 102, einstufung: "deutlich_erhoeht", median_30d: 0.155, mad_30d: 0.015, n_werte: 30 },
  { station_id: 3, messung_id: 103, einstufung: "normal", median_30d: 0.09, mad_30d: 0.01, n_werte: 30 },
  { station_id: 4, messung_id: 104, einstufung: "normal", median_30d: 0.115, mad_30d: 0.013, n_werte: 30 },
  { station_id: 10, messung_id: 110, einstufung: "normal", median_30d: 35, mad_30d: 5, n_werte: 28 },
  { station_id: 11, messung_id: 111, einstufung: "leicht_erhoeht", median_30d: 40, mad_30d: 6, n_werte: 25 },
  { station_id: 12, messung_id: 112, einstufung: "normal", median_30d: 0.07, mad_30d: 0.008, n_werte: 30 },
];

// --- Duplicates (one gleicher_ort pair, one koordinaten_nah pair) ---


// --- Summary ---


/**
 * Generates a 30-day measurement series for the station detail chart.
 * Starting from the median with realistic daily fluctuations.
 */
export function fixtureMessreihe(stationId: number, tage = 30): Measurement[] {
  const bl = fixtureBaselines.find((b) => b.station_id === stationId);
  const latest = fixtureMeasurements.find((m) => m.station_id === stationId);
  if (!latest || !bl || bl.median_30d === null) return latest ? [latest] : [];
  const median = bl.median_30d;
  const reihe: Measurement[] = [];
  for (let i = tage - 1; i >= 0; i--) {
    const d = new Date("2026-12-06T09:00:00Z");
    d.setUTCDate(d.getUTCDate() - i);
    // Deterministic fluctuation around the median (no randomness → reproducible).
    const delta = Math.sin(i * 0.7) * (bl.mad_30d ?? median * 0.1);
    const wert = Math.max(0, median + delta);
    reihe.push({
      ...latest,
      id: latest.id + i + 1000,
      zeitstempel: d.toISOString(),
      rohwert: latest.roheinheit === "cpm" ? Math.round(wert) : Number(wert.toFixed(3)),
      wert_usvh: latest.wert_usvh !== null ? Number(wert.toFixed(3)) : null,
    });
  }
  // Last point = real current value.
  reihe[reihe.length - 1] = latest;
  return reihe;
}
