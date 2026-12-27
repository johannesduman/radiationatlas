/** Station page: current value, history with gaps and time range selection. */
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { Measurement } from "../api/types";
import { I18nProvider } from "../i18n";
import { station } from "../test/station";
import { Stationsdetail } from "./Stationsdetail";

const { getMeasurements, getKarteVerlauf, getKarteStation } = vi.hoisted(() => ({
  getMeasurements: vi.fn(), getKarteVerlauf: vi.fn(), getKarteStation: vi.fn(),
}));
vi.mock("../api/client", () => ({
  ApiError: class extends Error {},
  getStation: async () => ({ id: 5, source_id: "bfs_odl", name: "Teststadt", lat: 50, lon: 10, hoehe: null, aktiv: true, station_typ: null, bestaetigt: true }),
  getStationBaseline: async () => ({ station_id: 5, median_30d: 0.1, mad_30d: 0.01, n_werte: 50, berechnet_am: "2026-12-24T10:00:00Z" }),
  getStationClassification: async () => ({ station_id: 5, messung_id: 0, einstufung: "normal", median_30d: 0.1, mad_30d: 0.01, n_werte: 50 }),
  getMeasurements,
  getSources: async () => [],
  getKarteVerlauf,
  getKarteStation,
}));

const messung = (zeitstempel: string, wert: number, qualitaetsflag: Measurement["qualitaetsflag"] = "raw_ok"): Measurement => ({
  id: 1, station_id: 5, zeitstempel, rohwert: wert, roheinheit: "µSv/h", wert_usvh: wert, einheit_usvh: "µSv/h",
  qualitaetsflag, messgroesse: null, source_id: "bfs_odl", ingest_run_id: null, devicetype_id: null,
});
// Like the real API: newest measurement first.
const ABSTEIGEND = [
  messung("2026-12-24T10:00:00Z", 0.222),
  messung("2026-12-23T10:00:00Z", 0.111),
  messung("2026-12-20T10:00:00Z", 0.099),
];

beforeEach(() => {
  getMeasurements.mockResolvedValue(ABSTEIGEND);
  getKarteStation.mockResolvedValue(station({ id: 5 }));
  getKarteVerlauf.mockResolvedValue({ start: "2026-11-25", tage: 30, werte: { 5: Array.from({ length: 30 }, (_, i) => (i < 27 || i === 28 ? null : 0.1)) } });
});

async function seite() {
  render(
    <I18nProvider>
      <MemoryRouter initialEntries={["/station/5"]}>
        <Routes>
          <Route path="/station/:id" element={<Stationsdetail />} />
        </Routes>
      </MemoryRouter>
    </I18nProvider>,
  );
  await screen.findByRole("heading", { level: 1, name: "Teststadt" });
  return screen.getByText("Current measurement").closest(".card")!;
}

describe("aktueller Wert", () => {
  it("ist die neueste Messung einer absteigenden Antwort", async () => {
    expect(await seite()).toHaveTextContent(/0[.,]222/);
  });

  it("hängt nicht von der Reihenfolge ab", async () => {
    getMeasurements.mockResolvedValue([...ABSTEIGEND].reverse());
    expect(await seite()).toHaveTextContent(/0[.,]222/);
  });

  it("überspringt verworfene Zeilen und Zeitstempel in der Zukunft", async () => {
    getMeasurements.mockResolvedValue([
      messung("2031-01-01T00:00:00Z", 0.9, "rejected_future_ts"),
      messung("2026-12-24T11:00:00Z", 0.8, "stale"),
      ...ABSTEIGEND,
    ]);
    const karte = await seite();
    expect(karte).toHaveTextContent(/0[.,]222/);
    expect(karte).not.toHaveTextContent("2031");
  });
});

describe("Status", () => {
  it("zeigt einen Extremwert (> 50 µSv/h) mit Warnhinweis statt des alten Werts", async () => {
    getKarteStation.mockResolvedValue(station({ id: 5, wert: 60, status: "pruefung" }));
    const karte = await seite();
    expect(karte).toHaveTextContent("60.000 µSv/h");
    expect(karte).toHaveTextContent("Unusual value, verify manually");
    expect(karte).not.toHaveTextContent(/0[.,]222/);
  });

  it("stuft veraltete Werte nicht ein, auch ohne Kartenzeile", async () => {
    for (const k of [station({ id: 5, status: "veraltet" }), null]) {
      getKarteStation.mockResolvedValue(k);
      expect(await seite()).toHaveTextContent(/0[.,]222/);
      expect(screen.getByText(/^Outdated:/)).toBeInTheDocument();
      cleanup();
    }
  });
});

describe("Verlauf", () => {
  it("lässt fehlende Tage als Lücke und bietet 7 und 30 Tage", async () => {
    await seite();
    const bild = screen.getByRole("img", { name: /last 30 days/ });
    // Values on days 27 and 29, day 28 is missing: no connecting line.
    expect(bild.querySelector('path[fill="none"]')!.getAttribute("d")).not.toContain("L");
    expect(bild.querySelectorAll("circle")).toHaveLength(2);
    fireEvent.click(screen.getByRole("button", { name: "7d" }));
    expect(screen.getByRole("img", { name: /last 7 days/ })).toBeInTheDocument();
  });

  it("Seite bleibt nutzbar, wenn der Verlauf nicht lädt", async () => {
    getKarteVerlauf.mockRejectedValue(new Error("500"));
    expect(await seite()).toHaveTextContent(/0[.,]222/);
    expect(screen.queryByRole("alert")).toBeNull();
  });
});
