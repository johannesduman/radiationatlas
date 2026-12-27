/**
 * Accessibility tests with axe-core.
 *
 * Checks the key components for WCAG violations: legend (color swatches
 * aria-hidden, distinction by shape, aria-label) and the layout chrome
 * (header/nav/footer, language and theme toggle with aria-pressed/label).
 *
 * Limit in jsdom: axe cannot compute real layouts/CSS boxes, so rules such as
 * color-contrast (needs computed styles) do not apply. We disable these
 * rules explicitly and document them as to be checked manually
 * (Lighthouse/browser audit, as soon as a real render is running).
 * Structural a11y (ARIA roles, label association, key roles,
 * heading order, aria-hidden, duplicate-id) is checked reliably by axe here.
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

// Fixed language so that the check does not depend on the default.
beforeEach(() => {
  localStorage.setItem("ra-theme", "hell");
});

// axe rules that give no reliable result in jsdom (they need real
// CSS layout/browser rendering). Manual audit remains open.
const JSDOM_DISABLED_RULES = [
  "color-contrast", // needs computed styles / real rendering
  "region", // needs real layout wrapping
] as const;

async function expectKeineVerletzungen(container: HTMLElement) {
  const ergebnis = await axe.run(container, {
    rules: Object.fromEntries(
      JSDOM_DISABLED_RULES.map((r) => [r, { enabled: false }]),
    ),
    // Only WCAG 2.1 AA + best-practice (hide experimental/regional).
    runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "best-practice"] },
  });
  if (ergebnis.violations.length > 0) {
    // Readable message on failure: which rule, which nodes.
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
