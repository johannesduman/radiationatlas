/**
 * Startbild: Das Lade-Sechseck läuft als Messwelle nach außen. Wo sie eine Zelle
 * der Karte erreicht, erscheint deren Sechseck. Ziele berechnen und Bild zeichnen.
 */
import type { FarbModus } from "../einstufung";
import type { KartenStation } from "./daten";
import { PUNKTE_AB_ZOOM, RADIUS_PX, sechsecke } from "./sechsecke";
import { skalaFarbe, type Ansicht } from "./skala";

/** Zoomstufe und Umrechnung in Bildschirmpunkte; null = dort ist die Karte nicht zu sehen. */
export interface Projektion {
  zoom: number;
  punkt: (lon: number, lat: number) => [number, number] | null;
}

export interface Ziel {
  x: number;
  y: number;
  /** Radius in Pixeln. */
  r: number;
  /** null = kein vergleichbarer Wert, hohl wie auf der Karte. */
  farbe: string | null;
}

/** So lange läuft die Welle nach außen. */
const LAUFZEIT = 1400;
/** So lange braucht eine erreichte Zelle, um sich zu setzen. */
const SETZEN = 300;
export const WELLENDAUER = LAUFZEIT + SETZEN + 100;

export function wellenziele(stationen: KartenStation[], ansicht: Ansicht, modus: FarbModus, p: Projektion): Ziel[] {
  const stufe = Math.max(0, Math.floor(p.zoom));
  if (stufe >= PUNKTE_AB_ZOOM) return [];
  const r = RADIUS_PX * 2 ** (p.zoom - stufe);
  return sechsecke(stationen, ansicht).features.flatMap((f): Ziel[] => {
    if (f.properties.stufe !== stufe) return [];
    // Der Ring ist geschlossen: die ersten sechs Ecken ergeben die Mitte.
    const ecken = f.geometry.coordinates[0].slice(0, 6);
    const lon = ecken.reduce((s, e) => s + e[0], 0) / 6;
    const lat = ecken.reduce((s, e) => s + e[1], 0) / 6;
    const xy = p.punkt(lon, lat);
    return xy ? [{ x: xy[0], y: xy[1], r, farbe: skalaFarbe(ansicht, f.properties.v ?? null, modus) }] : [];
  });
}

/** Eckenradius des Sechsecks (Spitze oben) um (0, 0), auf dessen Rand der Punkt liegt. */
export function sechseckAbstand(x: number, y: number): number {
  const w = Math.sqrt(3) / 2;
  return Math.max(Math.abs(x), Math.abs(x / 2 + y * w), Math.abs(x / 2 - y * w)) / w;
}

function sechseck(c: CanvasRenderingContext2D, x: number, y: number, r: number): void {
  c.beginPath();
  for (let k = 0; k < 6; k++) {
    const w = (Math.PI / 180) * (60 * k - 30);
    c.lineTo(x + r * Math.cos(w), y + r * Math.sin(w));
  }
  c.closePath();
}

export interface Welle {
  /** Mitte und Größe des Lade-Sechsecks, dort beginnt die Welle. */
  mitte: [number, number];
  radius: number;
  grau: string;
  akzent: string;
}

/** Zeichnet den Stand `zeit` (ms seit Beginn) auf die Zeichenfläche. */
export function wellenZeichnen(c: CanvasRenderingContext2D, ziele: Ziel[], welle: Welle, zeit: number): void {
  const { mitte: [mx, my], radius: start, grau, akzent } = welle;
  c.clearRect(0, 0, c.canvas.width, c.canvas.height);
  const abstaende = ziele.map((z) => sechseckAbstand(z.x - mx, z.y - my));
  const ende = Math.max(start, ...abstaende) + 60;

  ziele.forEach((z, i) => {
    const erreicht = (LAUFZEIT * Math.max(0, abstaende[i] - start)) / (ende - start);
    const t = Math.min(1, (zeit - erreicht) / SETZEN);
    if (t <= 0) return;
    c.globalAlpha = t;
    sechseck(c, z.x, z.y, z.r * (1 + 0.7 * (1 - t) ** 2));
    c.fillStyle = z.farbe ?? grau;
    c.fill();
  });

  const lauf = Math.min(1, zeit / LAUFZEIT);
  c.globalAlpha = 1 - lauf ** 2;
  if (c.globalAlpha) {
    sechseck(c, mx, my, start + (ende - start) * lauf);
    c.strokeStyle = akzent;
    c.lineWidth = 3;
    c.lineJoin = "round";
    c.stroke();
  }
  c.globalAlpha = 1;
}
