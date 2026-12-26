/** Ortssuche gegen die echten Dateien in public/orte. */
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { I18nProvider } from "../i18n";
import { station } from "../test/station";
import { datei, entfernung, falten, naechsteStation, ortSuchen, zoomFuer } from "./orte";
import { Suche } from "./Suche";

// Dateien über Vite statt node:fs: das Projekt hat keine Node-Typen.
const DATEIEN = import.meta.glob("/public/orte/*.json", { query: "?raw", import: "default" });

beforeEach(() => {
  vi.stubGlobal("fetch", async (url: string) => {
    const json = (await DATEIEN[`/public${url}`]()) as string;
    return { ok: true, status: 200, json: async () => JSON.parse(json) };
  });
});
afterEach(() => vi.unstubAllGlobals());

const namen = async (q: string, l: "de" | "en" = "de") => (await ortSuchen(q, l)).map((o) => o.name);

describe("ortSuchen", () => {
  it("findet Orte in jeder Schreibweise und zeigt sie in der Seitensprache", async () => {
    for (const q of ["München", "munchen", "Muenchen", "Munich", "MÜNCHEN, Marienplatz"]) {
      expect((await namen(q))[0], q).toBe("München");
    }
    expect((await namen("München", "en"))[0]).toBe("Munich");
    expect((await ortSuchen("Köln", "de"))[0].zusatz).toBe("Nordrhein-Westfalen, Deutschland");
    expect(await namen("Oehringen")).toContain("Öhringen");
  });
  it("findet Namen in anderen Schriften (Dateiname wie im Python-Skript)", async () => {
    expect((await namen("東京都"))[0]).toBe("Tokio");
    expect((await namen("Москва"))[0]).toBe("Moskau");
  });
  it("zeigt kleine Orte mit genau passendem Namen trotz großer Städte", async () => {
    const treffer = await namen("Au");
    expect(treffer.length).toBeLessThanOrEqual(7);
    expect(treffer).toContain("Au");
  });
  it("nimmt Koordinaten, lehnt zu kurze Eingaben ab", async () => {
    expect(await ortSuchen("52.52, 13.405", "en")).toEqual([{ name: "52.52, 13.405", zusatz: "", lat: 52.52, lon: 13.405 }]);
    expect(await ortSuchen("M", "en")).toEqual([]);
    expect(await ortSuchen(" ,", "en")).toEqual([]);
  });
  it("hat für jeden Wortanfang eine Datei", () => {
    const da = new Set(Object.keys(DATEIEN).map((d) => d.split("/").pop()));
    for (const q of ["qz", "東京", "7x", "éa", "אב"]) expect(da, q).toContain(`${datei(falten(q))}.json`);
    expect(da.size).toBe(26 * 26 + 64 + 1);
  });
});

describe("nächste Station", () => {
  it("rechnet über die Datumsgrenze", () => {
    expect(entfernung({ lat: 0, lon: 179.5 }, { lat: 0, lon: -179.5 })).toBeCloseTo(111.2, 0);
    const n = naechsteStation({ lat: 0, lon: 179.9 }, [station({ id: 1, lat: 0, lon: 170 }), station({ id: 2, lat: 0, lon: -179.9 })]);
    expect(n?.station.id).toBe(2);
    expect(naechsteStation({ lat: 0, lon: 0 }, [])).toBeNull();
  });
  it("zoomt bei weiter Entfernung heraus", () => {
    expect(zoomFuer(3)).toBe(10);
    expect(zoomFuer(500)).toBeLessThan(6);
    expect(zoomFuer(15000)).toBe(3);
  });
});

describe("Suche", () => {
  it("ist per Tastatur bedienbar und meldet fehlende Treffer", async () => {
    const onOrt = vi.fn();
    render(<I18nProvider><Suche onOrt={onOrt} /></I18nProvider>);
    const feld = screen.getByRole("combobox");
    fireEvent.change(feld, { target: { value: "Berl" } });
    const optionen = await screen.findAllByRole("option");
    expect(optionen[0]).toHaveTextContent("Berlin");
    fireEvent.keyDown(feld, { key: "ArrowDown" });
    expect(optionen[1]).toHaveAttribute("aria-selected", "true");
    expect(feld).toHaveAttribute("aria-activedescendant", optionen[1].id);
    fireEvent.keyDown(feld, { key: "ArrowUp" });
    fireEvent.keyDown(feld, { key: "Enter" });
    expect(onOrt).toHaveBeenCalledWith(expect.objectContaining({ name: "Berlin", lat: 52.524 }));
    expect(feld).toHaveAttribute("aria-expanded", "false");
    fireEvent.change(feld, { target: { value: "Xyzzyqq" } });
    await waitFor(() => expect(screen.getByRole("status")).toHaveTextContent("No place found"));
  });
});
