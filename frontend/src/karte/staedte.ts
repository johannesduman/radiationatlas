/**
 * Lesbare Ortsnamen für Stationen mit rein technischen Kennungen
 * (Health Canada, STUK, Safecast) anhand von GeoNames (public/staedte.json).
 */
import { useEffect, useState } from "react";
import type { Locale } from "../i18n";
import { stationsName } from "./daten";
import { entfernung } from "./orte";

/** [en, de|0, lat, lon] — erzeugt von scripts/staedte.mjs */
export type StadtZeile = [string, string | 0, number, number];
export type StaedteIndex = Map<string, StadtZeile[]>;

const ZELLE_GRAD = 2;
const MAX_KM = 100;

const RE_CANADA = /^(\d+_\d+)_-?\d+\.\d+_-?\d+\.\d+$/;
const RE_STUK = /^STUK\s+-?\d+\.\d+,-?\d+\.\d+$/;
const RE_SAFECAST = /^Safecast device\s+(\d+)$/i;

export function istTechnischerName(name: string): boolean {
  return RE_CANADA.test(name) || RE_STUK.test(name) || RE_SAFECAST.test(name);
}

const zelleKey = (zLat: number, zLon: number) => `${zLat},${zLon}`;

export function baueStaedteIndex(zeilen: StadtZeile[]): StaedteIndex {
  const index: StaedteIndex = new Map();
  for (const z of zeilen) {
    const key = zelleKey(Math.floor(z[2] / ZELLE_GRAD), Math.floor(z[3] / ZELLE_GRAD));
    const liste = index.get(key);
    if (liste) liste.push(z);
    else index.set(key, [z]);
  }
  return index;
}

export function naechsteStadt(
  lat: number,
  lon: number,
  index: StaedteIndex,
  locale: Locale,
  maxKm = MAX_KM,
): string | null {
  const bLat = Math.floor(lat / ZELLE_GRAD);
  const bLon = Math.floor(lon / ZELLE_GRAD);
  // In hohen Breiten (z. B. Finnland) ist ein Längengrad schmaler → mehr Spalten prüfen.
  const lonSpan = Math.min(4, Math.max(1, Math.ceil(1 / Math.max(0.25, Math.cos((lat * Math.PI) / 180)))));
  const maxLonZellen = Math.round(360 / ZELLE_GRAD);

  let beste: { zeile: StadtZeile; km: number } | null = null;
  for (let dLat = -1; dLat <= 1; dLat++) {
    for (let dLon = -lonSpan; dLon <= lonSpan; dLon++) {
      // Längengrad-Umbruch bei ±180° berücksichtigen.
      let zLon = bLon + dLon;
      if (zLon < -maxLonZellen / 2) zLon += maxLonZellen;
      else if (zLon >= maxLonZellen / 2) zLon -= maxLonZellen;
      const gruppe = index.get(zelleKey(bLat + dLat, zLon));
      if (!gruppe) continue;
      for (const z of gruppe) {
        const km = entfernung({ lat, lon }, { lat: z[2], lon: z[3] });
        if (km <= maxKm && (!beste || km < beste.km)) beste = { zeile: z, km };
      }
    }
  }
  if (!beste) return null;
  return locale === "de" && beste.zeile[1] ? beste.zeile[1] : beste.zeile[0];
}

/**
 * Ergänzt technische Stationsnamen um die nächste Stadt. Echte Ortsnamen
 * (z. B. BfS, EPA, Taiwan) bleiben unverändert.
 */
export function anzeigeName(
  station: { name: string; lat: number; lon: number },
  index: StaedteIndex | null,
  locale: Locale,
): string {
  if (!index || !istTechnischerName(station.name)) return stationsName(station.name);
  const stadt = naechsteStadt(station.lat, station.lon, index, locale);
  if (!stadt) return stationsName(station.name);
  const canada = RE_CANADA.exec(station.name);
  if (canada) return `${stadt} (${canada[1].replace("_", "-")})`;
  const safecast = RE_SAFECAST.exec(station.name);
  if (safecast) return `${stadt} (#${safecast[1]})`;
  return stadt;
}

let geladen: Promise<StaedteIndex | null> | null = null;
let wert: StaedteIndex | null = null;

function ladeStaedte(): Promise<StaedteIndex | null> {
  if (!geladen) {
    geladen = fetch(`${import.meta.env.BASE_URL}staedte.json`)
      .then((r) => (r.ok ? (r.json() as Promise<StadtZeile[]>) : null))
      .then((zeilen) => {
        wert = zeilen ? baueStaedteIndex(zeilen) : null;
        return wert;
      })
      .catch(() => null);
  }
  return geladen;
}

/** Lädt den Städte-Index einmal im Hintergrund, ohne die erste Anzeige zu blockieren. */
export function useStaedte(): StaedteIndex | null {
  const [index, setIndex] = useState<StaedteIndex | null>(wert);
  useEffect(() => {
    if (wert) {
      setIndex(wert);
      return;
    }
    let aktiv = true;
    ladeStaedte().then((res) => {
      if (aktiv && res) setIndex(res);
    });
    return () => {
      aktiv = false;
    };
  }, []);
  return index;
}
