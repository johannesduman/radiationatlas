import { describe, expect, it } from "vitest";
import type { Source } from "../api/types";
import { station } from "../test/station";
import {
  abweichung, anzahlFilter, entpacken, ersterTagMitDaten, farbwert, FILTER_LEER, filtern, formatAlter, formatMesswert,
  formatProzent, imAusschnitt, istAuffaellig, sortieren, standAmTag, stationsName, type KarteVerlauf,
} from "./daten";

const ids = (l: { id: number }[]) => l.map((s) => s.id);

describe("entpacken", () => {
  it("richtet sich nach den Feldnamen, nicht nach der Reihenfolge", () => {
    const [s] = entpacken({
      felder: ["einstufung", "n_werte", "median_30d", "bestaetigt", "cpm", "wert", "zeit", "source_id", "name", "lat", "lon", "id"],
      stationen: [["normal", 9, null, 0, 1, 33, 5, "safecast", "X", 2, 3, 4]],
    });
    expect(s).toEqual({
      id: 4, lon: 3, lat: 2, name: "X", source_id: "safecast", zeit: 5, wert: 33, cpm: true, bestaetigt: false,
      median: null, nWerte: 9, einstufung: "normal", status: "aktuell",
    });
  });
  it("übersetzt den Status und behält den Wert bei Extremwerten (> 50 µSv/h)", () => {
    const [s] = entpacken({ felder: ["id", "wert", "status"], stationen: [[1, 60, 2]] });
    expect([s.wert, s.status]).toEqual([60, "pruefung"]);
  });
});

describe("abweichung und farbwert", () => {
  it("rechnet Prozent gegenüber dem Median", () => {
    expect(abweichung(station({ wert: 0.12 }))).toBeCloseTo(20);
    expect(abweichung(station({ wert: 0.05 }))).toBeCloseTo(-50);
  });
  it("ohne belastbaren Vergleich null", () => {
    expect(abweichung(station({ nWerte: 6 }))).toBeNull();
    expect(abweichung(station({ nWerte: 7 }))).not.toBeNull();
    expect(abweichung(station({ median: null }))).toBeNull();
    expect(abweichung(station({ median: 0 }))).toBeNull();
  });
  it("CPM hat eine Abweichung, aber keinen Messwert in µSv/h", () => {
    const s = station({ cpm: true, wert: 40, median: 20 });
    expect(farbwert(s, "veraenderung")).toBeCloseTo(100);
    expect(farbwert(s, "messwert")).toBeNull();
    expect(farbwert(station(), "messwert")).toBe(0.1);
  });
  it("auffällig erst ab deutlich erhöht", () => {
    expect(istAuffaellig(station({ einstufung: "leicht_erhoeht" }))).toBe(false);
    expect(istAuffaellig(station({ einstufung: "deutlich_erhoeht" }))).toBe(true);
    expect(istAuffaellig(station({ einstufung: "stark_erhoeht" }))).toBe(true);
  });
});

describe("filtern", () => {
  const jetzt = 1_798_000_000_000;
  const tag = 86400;
  const quellen = [{ id: "bfs_odl", land: "DE" }, { id: "safecast", land: "weltweit" }] as Source[];
  const alle = [
    station({ id: 1 }),
    station({ id: 2, zeit: jetzt / 1000 - 2 * tag }),
    station({ id: 3, zeit: jetzt / 1000 - 10 * tag, source_id: "safecast", cpm: true }),
    station({ id: 4, zeit: jetzt / 1000 - 31 * tag }),
  ];
  const f = (teil: object) => ids(filtern(alle, quellen, { ...FILTER_LEER, ...teil }, jetzt));

  it("nach Zeit", () => {
    expect(f({})).toEqual([1, 2, 3]);
    expect(f({ zeit: "7t" })).toEqual([1, 2]);
    expect(f({ zeit: "24h" })).toEqual([1]);
  });
  it("nach Quelle, Land und Einheit, auch kombiniert", () => {
    expect(f({ quelle: "safecast" })).toEqual([3]);
    expect(f({ land: "DE" })).toEqual([1, 2]);
    expect(f({ einheit: "cpm" })).toEqual([3]);
    expect(f({ einheit: "usvh" })).toEqual([1, 2]);
    expect(f({ land: "DE", einheit: "cpm" })).toEqual([]);
  });
  it("zählt gesetzte Filter", () => {
    expect(anzahlFilter(FILTER_LEER)).toBe(0);
    expect(anzahlFilter({ ...FILTER_LEER, land: "DE", zeit: "7t" })).toBe(2);
  });
});

describe("imAusschnitt", () => {
  it("prüft Länge und Breite", () => {
    expect(imAusschnitt({ lon: 10, lat: 50 }, [5, 45, 15, 55])).toBe(true);
    expect(imAusschnitt({ lon: 10, lat: 60 }, [5, 45, 15, 55])).toBe(false);
    expect(imAusschnitt({ lon: 20, lat: 50 }, [5, 45, 15, 55])).toBe(false);
  });
  it("funktioniert über 180° in beide Richtungen", () => {
    expect(imAusschnitt({ lon: -175, lat: 0 }, [170, -10, 190, 10])).toBe(true);
    expect(imAusschnitt({ lon: 175, lat: 0 }, [-190, -10, -170, 10])).toBe(true);
    expect(imAusschnitt({ lon: 0, lat: 0 }, [170, -10, 190, 10])).toBe(false);
  });
});

describe("sortieren", () => {
  const liste = [
    station({ id: 1, name: "Zeven", wert: 0.1 }),
    station({ id: 2, name: "Aachen", wert: 0.2 }),
    station({ id: 3, name: "Mainz", wert: 40, cpm: true, median: 10 }),
    station({ id: 4, name: "Bonn", wert: 0.3, median: null }),
  ];
  it("nach Abweichung, ohne Vergleich ans Ende", () => {
    expect(ids(sortieren(liste, "abweichung"))).toEqual([3, 2, 1, 4]);
  });
  it("nach Messwert, CPM hinter µSv/h", () => {
    expect(ids(sortieren(liste, "wert"))).toEqual([4, 2, 1, 3]);
  });
  it("nach Name, ohne die Eingabe zu ändern", () => {
    expect(ids(sortieren(liste, "name"))).toEqual([2, 4, 3, 1]);
    expect(ids(liste)).toEqual([1, 2, 3, 4]);
  });
});

describe("30-Tage-Verlauf", () => {
  const verlauf: KarteVerlauf = { start: "2026-11-25", tage: 3, werte: { 1: [null, 0.11, 0.12], 2: [null, null, 0.2] } };
  it("Stationen ohne Tageswert fehlen, nichts wird aufgefüllt", () => {
    const liste = [station({ id: 1, einstufung: "stark_erhoeht" }), station({ id: 2 }), station({ id: 3 })];
    expect(standAmTag(liste, verlauf, 0)).toEqual([]);
    const tag1 = standAmTag(liste, verlauf, 1);
    expect(ids(tag1)).toEqual([1]);
    expect(tag1[0].wert).toBe(0.11);
    expect(tag1[0].einstufung).toBe("keine_aussage");
    expect(new Date(tag1[0].zeit * 1000).toISOString()).toBe("2026-11-26T12:00:00.000Z");
    expect(ids(standAmTag(liste, verlauf, 2))).toEqual([1, 2]);
  });
  it("überspringt Tage mit unter einem Zehntel der Stationen", () => {
    const werte = Object.fromEntries(Array.from({ length: 20 }, (_, i) => [i, [i === 0 ? 1 : null, i < 2 ? 1 : null, 1]]));
    expect(ersterTagMitDaten({ start: "2026-11-25", tage: 3, werte })).toBe(1);
    expect(ersterTagMitDaten(verlauf)).toBe(1);
    expect(ersterTagMitDaten({ start: "2026-11-25", tage: 2, werte: { 1: [null, null] } })).toBe(0);
  });
});

describe("Anzeige", () => {
  it("ersetzt nur technische Stationsnamen durch Koordinaten", () => {
    expect(stationsName("1000_10_43.8173_-79.0614")).toBe("43.817° N, 79.061° W");
    expect(stationsName("LINYUAN")).toBe("LINYUAN");
  });
  it("formatiert Prozent mit Vorzeichen und Messwerte mit Einheit", () => {
    expect(formatProzent(null, "en")).toBe("–");
    expect(formatProzent(12.4, "en")).toBe("+12%");
    expect(formatProzent(0.2, "en")).toBe("0%");
    expect(formatMesswert({ wert: 0.1, cpm: false }, "de")).toBe("0,100 µSv/h");
    expect(formatMesswert({ wert: 33.4, cpm: true }, "en")).toBe("33 CPM");
  });
});

describe("Status", () => {
  const pruefung = station({ id: 2, wert: 60, status: "pruefung" });
  const veraltet = station({ id: 3, wert: 0.9, status: "veraltet" });
  it("ohne aktuellen Wert keine Farbe und keine Abweichung", () => {
    for (const s of [pruefung, veraltet]) {
      expect(abweichung(s)).toBeNull();
      expect(farbwert(s, "messwert")).toBeNull();
      expect(farbwert(s, "veraenderung")).toBeNull();
    }
  });
  it("bei ungewöhnlichem Wert erscheint die Zahl, die Station steht am Ende der Liste", () => {
    expect(formatMesswert(pruefung, "de")).toBe("60,000 µSv/h");
    expect(ids(sortieren([pruefung, station({ id: 1 })], "wert"))).toEqual([1, 2]);
  });
  it("im Verlauf gilt der Tageswert", () => {
    const verlauf: KarteVerlauf = { start: "2026-12-01", tage: 1, werte: { 2: [0.1] } };
    expect(standAmTag([pruefung], verlauf, 0)[0]).toMatchObject({ wert: 0.1, status: "aktuell" });
  });
  it("nennt das Alter in Minuten, Stunden oder Tagen", () => {
    const vor = (h: number) => formatAlter(1000 * 3600 - h * 3600, 1000 * 3600 * 1000, "en");
    expect([vor(0.5), vor(3), vor(47), vor(72)]).toEqual(["30 minutes ago", "3 hours ago", "47 hours ago", "3 days ago"]);
  });
});
