import { describe, expect, it } from "vitest";
import {
  einstufungToFarbe,
  einstufungToLabel,
  einstufungToSatz,
  formatWert,
  istSchraffiert,
} from "./einstufung";
import type { Einstufung, Measurement, Station } from "./api/types";

describe("einstufungToFarbe", () => {
  it("liefert für jede Einstufung eine Farbe im Hellmodus", () => {
    const alle: Einstufung[] = [
      "normal",
      "leicht_erhoeht",
      "deutlich_erhoeht",
      "stark_erhoeht",
      "keine_aussage",
    ];
    for (const e of alle) {
      expect(einstufungToFarbe(e, "hell")).toMatch(/^#[0-9a-f]{6}$/i);
    }
  });

  it("unterscheidet Hell- und Dunkelmodus", () => {
    expect(einstufungToFarbe("normal", "hell")).not.toBe(
      einstufungToFarbe("normal", "dunkel"),
    );
  });

  it("stark_erhoeht ist rot (#c0392b hell)", () => {
    expect(einstufungToFarbe("stark_erhoeht", "hell")).toBe("#c0392b");
  });
});

describe("einstufungToLabel", () => {
  it("liefert deutschen Klartext", () => {
    expect(einstufungToLabel("normal")).toBe("Normal");
    expect(einstufungToLabel("stark_erhoeht")).toBe("Stark erhöht");
    expect(einstufungToLabel("keine_aussage")).toBe("Keine Aussage");
  });
});

describe("einstufungToSatz", () => {
  it("enthält keine Warnsprache (kein 'Gefahr', 'Evakuierung')", () => {
    const alle: Einstufung[] = [
      "normal",
      "leicht_erhoeht",
      "deutlich_erhoeht",
      "stark_erhoeht",
      "keine_aussage",
    ];
    for (const e of alle) {
      const satz = einstufungToSatz(e);
      expect(satz).not.toMatch(/gefahr|evakuierung|warnung/i);
    }
  });

  it("normal-Satz nennt den Wert üblich", () => {
    expect(einstufungToSatz("normal")).toContain("üblich");
  });
});

describe("istSchraffiert", () => {
  it("markiert CPM-Messungen (Safecast)", () => {
    const m = { qualitaetsflag: "cpm_relative" } as Pick<Measurement, "qualitaetsflag">;
    expect(istSchraffiert(m, null)).toBe(true);
  });

  it("markiert unbestätigte Bürgerwerte", () => {
    const s = { bestaetigt: false } as Pick<Station, "bestaetigt">;
    expect(istSchraffiert(null, s)).toBe(true);
  });

  it("markiert amtliche µSv/h-Werte NICHT", () => {
    const m = { qualitaetsflag: "raw_ok" } as Pick<Measurement, "qualitaetsflag">;
    const s = { bestaetigt: true } as Pick<Station, "bestaetigt">;
    expect(istSchraffiert(m, s)).toBe(false);
  });

  it("markiert CPM zusätzlich als unbestätigt ebenfalls (ODER-Logik)", () => {
    const m = { qualitaetsflag: "cpm_relative" } as Pick<Measurement, "qualitaetsflag">;
    const s = { bestaetigt: false } as Pick<Station, "bestaetigt">;
    expect(istSchraffiert(m, s)).toBe(true);
  });
});

describe("formatWert", () => {
  it("formatiert µSv/h mit 3 Nachkommastellen", () => {
    expect(formatWert(115, "nSv/h", 0.115)).toBe("0.115 µSv/h");
  });

  it("formatiert CPM ohne Kommastellen", () => {
    expect(formatWert(42.7, "cpm", null)).toBe("43 CPM");
  });

  it("fällt auf rohwert+einheit zurück wenn kein µSv/h", () => {
    expect(formatWert(12.34, "nGy/h", null)).toBe("12.34 nGy/h");
  });
});
