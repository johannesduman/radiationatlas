/**
 * Ortssuche ohne fremden Dienst.
 *
 * Die Ortsliste (GeoNames, CC BY 4.0) liegt in public/orte, je Wortanfang eine
 * Datei. Gesucht wird im Browser: Der Server sieht nur den Dateinamen, also
 * höchstens die ersten zwei Buchstaben. Erzeugt von orte_bauen.py; falten() und
 * datei() müssen zu diesem Skript passen.
 */
import type { Locale } from "../i18n";
import type { KartenStation } from "./daten";

/** [en, de|0, Landessprache|0, Land, Region, lat, lon, Einwohner] */
type Zeile = [string, string | 0, string | 0, string, string, number, number, number];

export interface Ort {
  name: string;
  zusatz: string;
  lat: number;
  lon: number;
}

const MAX_TREFFER = 7;

/** Kleinbuchstaben ohne Akzente, Leer- und Satzzeichen: „Bad Tölz" → „badtolz". */
export function falten(text: string): string {
  return text.toLowerCase().replaceAll("ß", "ss").normalize("NFKD").replace(/[^\p{L}\p{N}]/gu, "");
}

const umlaute = (s: string) => s.toLowerCase().replaceAll("ä", "ae").replaceAll("ö", "oe").replaceAll("ü", "ue");

export function datei(gefaltet: string): string {
  const [a, b] = [...gefaltet];
  if (/^[a-z]{2}$/.test(a + b)) return a + b;
  return `x${(a.codePointAt(0)! * 31 + b.codePointAt(0)!) % 64}`;
}

const geladen = new Map<string, Promise<unknown>>();
function laden<T>(name: string): Promise<T> {
  let p = geladen.get(name);
  if (!p) {
    p = fetch(`${import.meta.env.BASE_URL}orte/${name}.json`).then((r) => {
      if (!r.ok) throw new Error(`Ortsliste ${name}: HTTP ${r.status}`);
      return r.json();
    });
    // Fehler nicht merken, damit der nächste Versuch neu lädt.
    p.catch(() => geladen.delete(name));
    geladen.set(name, p);
  }
  return p as Promise<T>;
}

export function parseKoordinaten(text: string): { lat: number; lon: number } | null {
  const m = /^\s*(-?\d+(?:\.\d+)?)\s*[,;\s]\s*(-?\d+(?:\.\d+)?)\s*$/.exec(text);
  if (!m) return null;
  const [lat, lon] = [Number(m[1]), Number(m[2])];
  return Math.abs(lat) <= 90 && Math.abs(lon) <= 180 ? { lat, lon } : null;
}

/** Sucht nach Wortanfang, große Orte zuerst. Text nach einem Komma zählt nicht. */
export async function ortSuchen(text: string, locale: Locale): Promise<Ort[]> {
  const k = parseKoordinaten(text);
  if (k) return [{ name: `${k.lat}, ${k.lon}`, zusatz: "", ...k }];
  const frage = falten(text.split(",")[0]);
  if ([...frage].length < 2) return [];

  const [zeilen, regionen] = await Promise.all([
    laden<Zeile[]>(datei(frage)),
    laden<Record<string, [string, string]>>("regionen"),
  ]);
  const beginnt: Zeile[] = [];
  const genau: Zeile[] = [];
  for (const z of zeilen) {
    const namen = [z[0], z[1], z[2]].flatMap((n) => (n ? [falten(n), falten(umlaute(n))] : []));
    if (namen.includes(frage)) genau.push(z);
    if (namen.some((n) => n.startsWith(frage))) beginnt.push(z);
  }
  // Kleine Orte, die genau so heißen, sollen nicht hinter Städten verschwinden.
  const erste = beginnt.slice(0, MAX_TREFFER);
  const fehlend = genau.filter((z) => !erste.includes(z)).slice(0, 2);
  const auswahl = [...erste.slice(0, MAX_TREFFER - fehlend.length), ...fehlend];

  const land = new Intl.DisplayNames(locale, { type: "region" });
  return auswahl.map(([en, de, , cc, region, lat, lon]) => {
    const name = locale === "de" && de ? de : en;
    const r = regionen[region]?.[locale === "de" ? 1 : 0];
    return { name, zusatz: [r !== name && r, land.of(cc) ?? cc].filter(Boolean).join(", "), lat, lon };
  });
}

/** Entfernung in km auf der Erdkugel. */
export function entfernung(a: { lat: number; lon: number }, b: { lat: number; lon: number }): number {
  const g = Math.PI / 180;
  const h =
    Math.sin(((b.lat - a.lat) * g) / 2) ** 2 +
    Math.cos(a.lat * g) * Math.cos(b.lat * g) * Math.sin(((b.lon - a.lon) * g) / 2) ** 2;
  return 12742 * Math.asin(Math.sqrt(h));
}

export function naechsteStation(
  ort: { lat: number; lon: number },
  stationen: KartenStation[],
): { station: KartenStation; km: number } | null {
  let beste: { station: KartenStation; km: number } | null = null;
  for (const station of stationen) {
    const km = entfernung(ort, station);
    if (!beste || km < beste.km) beste = { station, km };
  }
  return beste;
}

/** Zoom, bei dem Ort und nächste Station meist zusammen zu sehen sind. */
export function zoomFuer(km: number | undefined): number {
  if (km === undefined) return 9;
  return Math.max(3, Math.min(10, Math.floor(Math.log2(12000 / Math.max(km, 1)))));
}
