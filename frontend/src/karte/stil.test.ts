import { describe, expect, it } from "vitest";
import { station } from "../test/station";
import { PUNKTE_AB_ZOOM } from "./sechsecke";
import { kartenStil, punkte, rauteBild, SECHSECK_LAYER } from "./stil";

const BASIS = "https://eigene.seite/";
const stil = (modus: "hell" | "dunkel", locale: "de" | "en") =>
  kartenStil({ modus, locale, ansicht: "veraenderung", auswahl: null, basis: BASIS });

// Dateiliste über Vite statt node:fs: das Projekt hat keine Node-Typen.
const SCHRIFTEN = Object.keys(import.meta.glob("/public/schriften/**/0-255.pbf", { query: "?url" }));

describe("kartenStil", () => {
  it.each([["hell", "en"], ["dunkel", "de"]] as const)("%s/%s: keine fremden Adressen", (modus, locale) => {
    const s = stil(modus, locale);
    for (const q of Object.values(s.sources)) delete (q as { attribution?: string }).attribution; // nur Links zum Anklicken
    const adressen = JSON.stringify(s).match(/[a-z]+:\/\/[^"]*/g) ?? [];
    expect(adressen.length).toBeGreaterThan(0);
    for (const a of adressen) expect(a.startsWith(BASIS) || a.startsWith("pmtiles:///")).toBe(true);
    expect(s.sprite).toBeUndefined();
  });

  it("alle benutzten Schriften liegen in public/schriften", () => {
    const text = JSON.stringify(stil("hell", "en").layers);
    const schriften = new Set([...text.matchAll(/"(Noto Sans[^"]*)"/g)].map((m) => m[1]));
    expect(schriften.size).toBeGreaterThan(0);
    for (const s of schriften) expect(SCHRIFTEN).toContain(`/public/schriften/${s}/0-255.pbf`);
  });

  it("Ortsnamen folgen der Sprache", () => {
    const ort = (l: "de" | "en") => stil("hell", l).layers.find((x) => x.id === "places_locality");
    expect(JSON.stringify(ort("de")?.layout)).toContain("name:de");
    expect(JSON.stringify(ort("en")?.layout)).not.toContain("name:de");
  });

  it("Layer-Namen eindeutig; Sechsecke decken Zoom 0 bis zum Beginn der Punkte lückenlos ab", () => {
    const { layers } = stil("hell", "en");
    expect(new Set(layers.map((l) => l.id)).size).toBe(layers.length);
    SECHSECK_LAYER.forEach((id, z) => {
      const l = layers.find((x) => x.id === id)!;
      expect(l.minzoom ?? 0).toBe(z);
      expect(l.maxzoom).toBe(z + 1);
    });
    expect(SECHSECK_LAYER).toHaveLength(PUNKTE_AB_ZOOM);
    expect(layers.find((l) => l.id === "stationen-kreis")?.minzoom).toBe(PUNKTE_AB_ZOOM);
  });
});

describe("punkte", () => {
  it("CPM und unbestätigte Werte werden Rauten, fehlende Vergleiche haben kein v", () => {
    const fc = punkte(
      [station({ id: 1, wert: 0.12 }), station({ id: 2, cpm: true, wert: 33 }), station({ id: 3, bestaetigt: false, median: null })],
      "veraenderung",
      "en",
    );
    expect(fc.features.map((f) => f.properties.raute)).toEqual([false, true, true]);
    expect(fc.features[0].properties.text).toBe("+20%");
    expect(fc.features[2].properties).not.toHaveProperty("v");
    // In der Ansicht µSv/h werden CPM-Stationen ausgeblendet.
    expect(punkte([station({ cpm: true, wert: 33 })], "messwert", "en").features).toEqual([]);
    expect(punkte([station({ wert: 0.12 })], "messwert", "en").features[0].properties).toMatchObject({ text: "0.120" });
  });
  it("Sechsecke haben keinen Rand-Layer mehr; Standard für Einzelstationen ist Sechseck mit Rückweg auf Kreis", () => {
    const { layers } = stil("hell", "en");
    expect(layers.some((l) => l.id.endsWith("-rand"))).toBe(false);
    expect(layers.find((l) => l.id === "stationen-kreis")?.type).toBe("symbol");
    const punktStil = kartenStil({ modus: "hell", locale: "en", ansicht: "messwert", auswahl: null, basis: BASIS, punktForm: "punkt" });
    expect(punktStil.layers.find((l) => l.id === "stationen-kreis")?.type).toBe("circle");
  });
  it("Raute: innen über, außen unter dem Kantenwert 191", () => {
    const { width, data } = rauteBild();
    const alpha = (x: number, y: number) => data[(y * width + x) * 4 + 3];
    expect(alpha(22, 22)).toBeGreaterThan(191);
    expect(alpha(0, 0)).toBeLessThan(191);
  });
});
