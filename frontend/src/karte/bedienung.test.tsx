/** Bedienung von Liste, Filter, Stationskarte, Legende und Zeitleiste. */
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { act, useState, type ReactNode } from "react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { I18nProvider } from "../i18n";
import { station } from "../test/station";
import type { KarteVerlauf } from "./daten";
import { Legende } from "./Legende";
import { parseKoordinaten } from "./orte";
import { SKALEN } from "./skala";
import { Stationskarte } from "./Stationskarte";
import { Stationsliste, ZEILE_PX } from "./Stationsliste";
import { Zeitleiste } from "./Zeitleiste";

const verlauf: KarteVerlauf = {
  start: "2026-11-25",
  tage: 4,
  werte: { 1: [null, 0.1, null, 0.12] },
};
const { getKarteVerlauf } = vi.hoisted(() => ({ getKarteVerlauf: vi.fn() }));
vi.mock("../api/client", () => ({ getKarteVerlauf }));

const zeigen = (ui: ReactNode) => render(<I18nProvider><MemoryRouter>{ui}</MemoryRouter></I18nProvider>);
const bewegung = (reduziert: boolean) =>
  vi.stubGlobal("matchMedia", (q: string) => ({
    matches: reduziert && q.includes("reduced-motion"), addEventListener() {}, removeEventListener() {},
  }));

beforeEach(() => {
  vi.stubGlobal("ResizeObserver", class { observe() {} disconnect() {} unobserve() {} });
  bewegung(false);
  getKarteVerlauf.mockResolvedValue(verlauf);
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("parseKoordinaten", () => {
  it("nimmt Komma, Semikolon und Leerzeichen", () => {
    for (const t of ["52.52, 13.405", "52.52;13.405", " 52.52 13.405 "]) {
      expect(parseKoordinaten(t)).toEqual({ lat: 52.52, lon: 13.405 });
    }
    expect(parseKoordinaten("-33.9,-70")).toEqual({ lat: -33.9, lon: -70 });
  });
  it("lehnt Text und Werte außerhalb der Erde ab", () => {
    for (const t of ["", "Berlin", "52.52", "91, 0", "0, 181"]) expect(parseKoordinaten(t)).toBeNull();
  });
});

describe("Stationsliste", () => {
  const viele = Array.from({ length: 2000 }, (_, i) => station({ id: i + 1, name: `S${i + 1}` }));
  const liste = (onAuswahl = vi.fn(), stationen = viele) => {
    zeigen(
      <Stationsliste stationen={stationen} ansicht="veraenderung" modus="hell" auswahl={null} quelleKurz={(q) => q} onAuswahl={onAuswahl} />,
    );
    return onAuswahl;
  };

  it("rendert nur sichtbare Zeilen, nennt aber die volle Anzahl", () => {
    liste();
    const zeilen = screen.getAllByRole("listitem");
    expect(zeilen.length).toBeLessThan(40);
    expect(zeilen[0]).toHaveAttribute("aria-setsize", "2000");
    expect(screen.getByRole("list")).toHaveStyle({ height: `${2000 * ZEILE_PX}px` });
  });

  it("ein Tab-Stopp; Pfeile, Pos1 und Ende bewegen den Fokus", () => {
    liste();
    const stopps = () => screen.getAllByRole("button").filter((b) => b.tabIndex === 0);
    expect(stopps()).toHaveLength(1);
    act(() => stopps()[0].focus());
    fireEvent.keyDown(document.activeElement!, { key: "ArrowDown" });
    expect(document.activeElement).toHaveTextContent("S2");
    fireEvent.keyDown(document.activeElement!, { key: "End" });
    expect(document.activeElement).toHaveTextContent("S2000");
    expect(stopps()).toHaveLength(1);
    fireEvent.keyDown(document.activeElement!, { key: "Home" });
    expect(document.activeElement).toHaveTextContent("S1");
    fireEvent.keyDown(document.activeElement!, { key: "ArrowUp" });
    expect(document.activeElement).toHaveTextContent("S1");
  });

  it("Auswahl meldet die Station", () => {
    const f = liste();
    fireEvent.click(screen.getByText("S3"));
    expect(f).toHaveBeenCalledWith(3);
  });
  it("leere Liste zeigt einen Hinweis statt einer leeren Fläche", () => {
    liste(vi.fn(), []);
    expect(screen.queryByRole("list")).toBeNull();
    expect(document.querySelector(".liste-leer")?.textContent).toBeTruthy();
  });
});

describe("Stationskarte", () => {
  it("zeigt Wert, Abweichung, Verlauf mit Lücken und den Link; Escape schließt", async () => {
    const schliessen = vi.fn();
    zeigen(<Stationskarte station={station({ wert: 0.12 })} quelle={undefined} modus="hell" tag={2} onSchliessen={schliessen} />);
    const dialog = screen.getByRole("dialog", { name: "Teststation" });
    expect(within(dialog).getByText("0.120 µSv/h")).toBeInTheDocument();
    expect(within(dialog).getByText("+20%")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Teststation" })).toHaveFocus();
    const bild = await screen.findByRole("img");
    // Zwei Tage mit Lücke dazwischen: zwei Teilstücke, keine verbindende Linie.
    const pfad = bild.querySelector("path")!.getAttribute("d")!;
    expect(pfad.match(/M/g)).toHaveLength(2);
    expect(pfad).not.toContain("L");
    expect(getKarteVerlauf).toHaveBeenCalledWith(1);
    expect(within(dialog).getAllByRole("link").map((l) => l.getAttribute("href"))).toContain("/station/1");
    // Tageswerte auch ohne Zeiger: Regler mit ausgesprochenem Datum und Wert.
    const regler = within(dialog).getByRole("slider", { name: "Choose a day in the history" });
    fireEvent.change(regler, { target: { value: "1" } });
    expect(regler).toHaveAttribute("aria-valuetext", expect.stringContaining("0.100 µSv/h"));
    fireEvent.change(regler, { target: { value: "2" } });
    expect(regler).toHaveAttribute("aria-valuetext", expect.stringContaining("no value"));
    fireEvent.keyDown(dialog, { key: "Escape" });
    expect(schliessen).toHaveBeenCalled();
  });

  it("ohne belastbaren Vergleich keine Prozentzahl; Ladefehler wird gemeldet", async () => {
    getKarteVerlauf.mockRejectedValue(new Error("500"));
    zeigen(<Stationskarte station={station({ nWerte: 3 })} quelle={undefined} modus="hell" tag={null} onSchliessen={() => {}} />);
    expect(screen.getByRole("dialog")).not.toHaveTextContent("%");
    await waitFor(() => expect(screen.getByRole("alert")).toBeInTheDocument());
  });

  it("ungewöhnlicher Wert (> 50 µSv/h): Zahl mit Warnhinweis ohne Vergleich; veraltet: Zahl ohne Vergleich", () => {
    const { unmount } = zeigen(
      <Stationskarte station={station({ wert: 60, status: "pruefung" })} quelle={undefined} modus="hell" tag={null} onSchliessen={() => {}} />,
    );
    expect(screen.getByRole("dialog")).toHaveTextContent("60.000 µSv/h");
    expect(screen.getByRole("dialog")).toHaveTextContent("Unusual value, verify manually");
    expect(screen.getByRole("dialog")).not.toHaveTextContent(/%/);
    unmount();
    zeigen(<Stationskarte station={station({ status: "veraltet" })} quelle={undefined} modus="hell" tag={null} onSchliessen={() => {}} />);
    expect(screen.getByRole("dialog")).toHaveTextContent("0.100 µSv/h");
    expect(screen.getByRole("dialog")).toHaveTextContent(/Outdated.*ago/);
    expect(screen.getByRole("dialog")).not.toHaveTextContent("%");
  });
});

describe("Legende", () => {
  it.each(["veraenderung", "messwert"] as const)("%s: zeigt jede Marke und den Hinweis", (ansicht) => {
    zeigen(<Legende ansicht={ansicht} modus="hell" />);
    const marken = document.querySelectorAll(".legende-marken li");
    expect(marken).toHaveLength(SKALEN[ansicht].marken.length);
    expect(document.querySelector(".legende-hinweis")?.textContent).toMatch(/not a safety limit/i);
  });
});

describe("Zeitleiste", () => {
  function Rahmen({ start = 0 }: { start?: number }) {
    const [tag, setTag] = useState(start);
    return <Zeitleiste verlauf={verlauf} tag={tag} anzahl={tag === 0 ? 0 : 5} onTag={setTag} onEnde={() => {}} />;
  }
  const regler = () => screen.getByRole("slider");
  const vor = async (ms: number) => act(async () => { await vi.advanceTimersByTimeAsync(ms); });

  it("läuft bis zum letzten Tag und hält dort an", async () => {
    vi.useFakeTimers();
    zeigen(<Rahmen />);
    for (let i = 0; i < 8; i++) await vor(800);
    expect(regler()).toHaveValue("3");
    expect(regler()).toHaveAttribute("aria-valuetext", expect.stringContaining("28"));
  });

  it("Schieberegler hält das Abspielen an", async () => {
    vi.useFakeTimers();
    zeigen(<Rahmen />);
    fireEvent.change(regler(), { target: { value: "1" } });
    await vor(5000);
    expect(regler()).toHaveValue("1");
  });

  it("bei reduzierter Bewegung läuft nichts von selbst", async () => {
    bewegung(true);
    vi.useFakeTimers();
    zeigen(<Rahmen />);
    await vor(5000);
    expect(regler()).toHaveValue("0");
    expect(screen.getAllByRole("button")).toHaveLength(1); // nur „Beenden"
  });
});
