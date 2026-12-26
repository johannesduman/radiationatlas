/**
 * Accessibility-Tests mit axe-core.
 *
 * Prüft die Schlüssel-Komponenten auf WCAG-Verletzungen: Legende (Farbfelder
 * aria-hidden, Form-Unterscheidung, aria-label) und das Layout-Chrome
 * (Header/Nav/Footer, Sprach- und Theme-Toggle mit aria-pressed/label).
 *
 * Grenze in jsdom: axe kann keine echten Layouts/CSS-Boxen berechnen, also
 * fallen Regeln wie color-contrast (benötigt computed styles) weg. Diese
 * Regeln disablen wir explizit und dokumentieren sie als manuell zu prüfen
 * (Lighthouse/Browser-Audit, sobald ein echter Render läuft).
 * Strukturelle A11y (ARIA-Rollen, Label-Assoziation, Tastenrollen,
 * Heading-Reihenfolge, aria-hidden, duplicate-id) prüft axe hier verlässlich.
 */
import { render } from "@testing-library/react";
import { describe, expect, it, beforeEach, vi } from "vitest";
import { MemoryRouter, Routes, Route } from "react-router-dom";
import axe from "axe-core";

import { Legende } from "./karte/Legende";
import { Layout } from "./components/Layout";
import { I18nProvider } from "./i18n";
import { Stationsliste } from "./karte/Stationsliste";
import { station } from "./test/station";

// Feste Sprache, damit die Prüfung nicht vom Standard abhängt.
beforeEach(() => {
  localStorage.setItem("ra-theme", "hell");
});

// axe-Regeln, die in jsdom keine zuverlässige Aussage treffen (brauchen echtes
// CSS-Layout/Browser-Rendering). Manuelles Audit bleibt offen.
const JSDOM_DISABLED_RULES = [
  "color-contrast", // braucht computed styles / echtes Rendering
  "region", // braucht echtes Layout-Wrapping
] as const;

async function expectKeineVerletzungen(container: HTMLElement) {
  const ergebnis = await axe.run(container, {
    rules: Object.fromEntries(
      JSDOM_DISABLED_RULES.map((r) => [r, { enabled: false }]),
    ),
    // Nur WCAG 2.1 AA + best-practice (experimental/regional ausblenden).
    runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "best-practice"] },
  });
  if (ergebnis.violations.length > 0) {
    // Lesbare Meldung beim Fehlschlag: welche Regel, welche Knoten.
    const zusammenfassung = ergebnis.violations
      .map(
        (v) =>
          `• ${v.id} (${v.help}): ${v.nodes.map((n) => n.target).join(", ")}`,
      )
      .join("\n");
    throw new Error(`axe-Verletzungen:\n${zusammenfassung}`);
  }
  expect(ergebnis.violations).toHaveLength(0);
}

describe("Accessibility (axe-core)", () => {
  it("Legende hat keine WCAG-Verletzungen (strukturell)", async () => {
    const { container } = render(
      <I18nProvider locale="de">
        <Legende ansicht="veraenderung" modus="hell" />
      </I18nProvider>,
    );
    await expectKeineVerletzungen(container);
  });

  it("Legende im Dunkelmodus ist ebenfalls zugänglich", async () => {
    const { container } = render(
      <I18nProvider locale="de">
        <Legende ansicht="messwert" modus="dunkel" />
      </I18nProvider>,
    );
    await expectKeineVerletzungen(container);
  });

  it("Stationsliste ist zugänglich", async () => {
    vi.stubGlobal("ResizeObserver", class { observe() {} disconnect() {} unobserve() {} });
    const { container } = render(
      <I18nProvider locale="de">
        <Stationsliste
          stationen={[station(), station({ id: 2, cpm: true, einstufung: "stark_erhoeht" })]}
          ansicht="veraenderung"
          modus="hell"
          auswahl={2}
          quelleKurz={(q) => q}
          onAuswahl={() => {}}
        />
      </I18nProvider>,
    );
    await expectKeineVerletzungen(container);
    vi.unstubAllGlobals();
  });

  it("Layout-Chrome (Header/Nav/Toggle/Footer) ist zugänglich", async () => {
    const { container } = render(
      <I18nProvider locale="de">
        <MemoryRouter initialEntries={["/"]}>
          <Routes>
            <Route path="/" element={<Layout />}>
              <Route index element={<p>Testseite</p>} />
            </Route>
          </Routes>
        </MemoryRouter>
      </I18nProvider>,
    );
    await expectKeineVerletzungen(container);
  });
});
