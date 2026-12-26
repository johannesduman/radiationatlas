/**
 * Farbskalen der Karte.
 *
 * „veraenderung": Abweichung vom 30-Tage-Median in Prozent (zwei Farbrichtungen,
 * neutrales Grau bei 0). „messwert": µSv/h, jede Marke verdoppelt die vorige.
 *
 * Zwischen den Marken verläuft die Farbe linear. Karte, Legende und Liste
 * benutzen dieselben Stützpunkte, damit die Farben überall übereinstimmen.
 */
import type { ExpressionSpecification } from "maplibre-gl";
import type { FarbModus } from "../einstufung";

export type Ansicht = "veraenderung" | "messwert";

interface Skala {
  marken: number[];
  farben: Record<FarbModus, string[]>;
}

export const SKALEN: Record<Ansicht, Skala> = {
  veraenderung: {
    // Live-Daten 2026-12-24 (657.143 Werte): 98 % liegen zwischen −8 und +21 %.
    // Die Marken liegen deshalb um 0 enger als außen.
    marken: [-30, -10, 0, 10, 30, 100],
    farben: {
      hell: ["#1b5aa6", "#6fa8dc", "#c9cdd1", "#f2ab66", "#d4650f", "#6e2c02"],
      dunkel: ["#8cc8ff", "#4a8fd0", "#59606a", "#b8783a", "#f59a45", "#ffe0b8"],
    },
  },
  messwert: {
    marken: [0.05, 0.1, 0.2, 0.4, 0.8],
    farben: {
      // Marken-Petrol als Stützfarbe (hell #0f5c5c, dunkel #4fc3bd), streng
      // monotone Helligkeit für Farbsehschwächen und guten Kontrast zur Grundkarte.
      hell: ["#a7dad7", "#5fb0ad", "#278483", "#0f5c5c", "#052c2e"],
      dunkel: ["#1a4d50", "#277274", "#379c99", "#4fc3bd", "#c8f7f3"],
    },
  },
};

const rgb = (hex: string) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));

/** Position eines Werts auf der Legende, 0 bis 1 (Marken gleich weit entfernt). */
export function skalaPosition(ansicht: Ansicht, wert: number): number {
  const m = SKALEN[ansicht].marken;
  if (wert <= m[0]) return 0;
  for (let i = 1; i < m.length; i++) {
    if (wert <= m[i]) return (i - 1 + (wert - m[i - 1]) / (m[i] - m[i - 1])) / (m.length - 1);
  }
  return 1;
}

/** Farbe eines Werts; null = kein vergleichbarer Wert. */
export function skalaFarbe(ansicht: Ansicht, wert: number | null, modus: FarbModus): string | null {
  if (wert === null) return null;
  const f = SKALEN[ansicht].farben[modus];
  const p = skalaPosition(ansicht, wert) * (f.length - 1);
  const i = Math.min(Math.floor(p), f.length - 2);
  const [a, b] = [rgb(f[i]), rgb(f[i + 1])];
  return `rgb(${a.map((x, k) => Math.round(x + (b[k] - x) * (p - i))).join(", ")})`;
}

export function skalaVerlauf(ansicht: Ansicht, modus: FarbModus): string {
  return `linear-gradient(to right, ${SKALEN[ansicht].farben[modus].join(", ")})`;
}

/** Gleiche Skala als MapLibre-Ausdruck auf der Eigenschaft `v`; fehlt sie, gilt `leer`. */
export function skalaAusdruck(ansicht: Ansicht, modus: FarbModus, leer: string): ExpressionSpecification {
  const { marken, farben } = SKALEN[ansicht];
  return [
    "case",
    ["==", ["typeof", ["get", "v"]], "number"],
    ["interpolate", ["linear"], ["to-number", ["get", "v"]], ...marken.flatMap((m, i) => [m, farben[modus][i]])],
    leer,
  ] as unknown as ExpressionSpecification;
}
