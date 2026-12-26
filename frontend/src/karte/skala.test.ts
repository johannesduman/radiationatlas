import { describe, expect, it } from "vitest";
import { SKALEN, skalaAusdruck, skalaFarbe, skalaPosition, skalaVerlauf, type Ansicht } from "./skala";

const ANSICHTEN: Ansicht[] = ["veraenderung", "messwert"];
const MODI = ["hell", "dunkel"] as const;
const rgb = (hex: string) => `rgb(${[1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16)).join(", ")})`;

describe("Farbskalen", () => {
  it.each(ANSICHTEN)("%s: Marken steigen, je Marke eine Farbe", (a) => {
    const { marken, farben } = SKALEN[a];
    expect([...marken].sort((x, y) => x - y)).toEqual(marken);
    for (const m of MODI) expect(farben[m]).toHaveLength(marken.length);
  });

  it.each(ANSICHTEN)("%s: an jeder Marke gilt genau ihre Farbe", (a) => {
    for (const m of MODI) {
      SKALEN[a].marken.forEach((w, i) => expect(skalaFarbe(a, w, m)).toBe(rgb(SKALEN[a].farben[m][i])));
    }
  });

  it("Position: Marken gleich weit entfernt, dazwischen linear", () => {
    expect(skalaPosition("veraenderung", 0)).toBeCloseTo(0.4);
    expect(skalaPosition("veraenderung", 5)).toBeCloseTo(0.5);
    expect(skalaPosition("messwert", 0.1)).toBeCloseTo(0.25);
    expect(skalaPosition("messwert", 0.15)).toBeCloseTo(0.375);
  });

  it("außerhalb der Marken gilt die Randfarbe", () => {
    expect(skalaPosition("veraenderung", -99)).toBe(0);
    expect(skalaPosition("veraenderung", 563)).toBe(1);
    expect(skalaFarbe("messwert", 0, "hell")).toBe(rgb(SKALEN.messwert.farben.hell[0]));
    expect(skalaFarbe("messwert", 9, "hell")).toBe(rgb(SKALEN.messwert.farben.hell[4]));
  });

  it("kein Wert ergibt keine Farbe", () => {
    expect(skalaFarbe("veraenderung", null, "hell")).toBeNull();
  });

  it.each(ANSICHTEN)("%s: Karte und Legende benutzen dieselben Stützpunkte", (a) => {
    for (const m of MODI) {
      const { marken, farben } = SKALEN[a];
      const ausdruck = skalaAusdruck(a, m, "leer") as unknown as [string, unknown, unknown[], string];
      expect(ausdruck[2].slice(3)).toEqual(marken.flatMap((w, i) => [w, farben[m][i]]));
      expect(ausdruck[3]).toBe("leer");
      expect(skalaVerlauf(a, m)).toBe(`linear-gradient(to right, ${farben[m].join(", ")})`);
    }
  });
});
