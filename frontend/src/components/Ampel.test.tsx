/**
 * Tests für die Ampel-Komponente.
 *
 * WCAG-Kernforderung: Information nie nur durch Farbe. Der Farbkreis ist
 * dekorativ (aria-hidden), das Klartext-Label trägt die Aussage.
 */
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { Ampel } from "./Ampel";
import { einstufungToFarbe, einstufungToLabel } from "../einstufung";
import type { Einstufung } from "../api/types";

// jsdom normalisiert Inline-`background: "#23713f"` zu `rgb(35, 113, 63)`.
// Daher hex→rgb wandeln, bevor wir den style-String prüfen.
function hexToRgb(hex: string): string {
  const h = hex.replace("#", "");
  const r = parseInt(h.slice(0, 2), 16);
  const g = parseInt(h.slice(2, 4), 16);
  const b = parseInt(h.slice(4, 6), 16);
  return `rgb(${r}, ${g}, ${b})`;
}

const ALLE: Einstufung[] = [
  "normal",
  "leicht_erhoeht",
  "deutlich_erhoeht",
  "stark_erhoeht",
  "keine_aussage",
];

describe("Ampel", () => {
  it("zeigt das Klartext-Label für jede Einstufung", () => {
    for (const e of ALLE) {
      const { unmount } = render(<Ampel einstufung={e} />);
      expect(screen.getByText(einstufungToLabel(e))).toBeInTheDocument();
      unmount();
    }
  });

  it('zeigt „Normal" für einstufung=normal', () => {
    render(<Ampel einstufung="normal" />);
    expect(screen.getByText("Normal")).toBeInTheDocument();
  });

  it("Farbkreis ist aria-hidden (dekorativ)", () => {
    const { container } = render(<Ampel einstufung="normal" />);
    const kreis = container.querySelector(".ampel-kreis");
    expect(kreis).not.toBeNull();
    expect(kreis).toHaveAttribute("aria-hidden", "true");
  });

  it("Farbkreis trägt die Farbe der Einstufung im Hellmodus (default)", () => {
    // useTheme default im jsdom: kein gespeicherter Wert, matchMedia→false → hell.
    for (const e of ALLE) {
      const { container, unmount } = render(<Ampel einstufung={e} />);
      const kreis = container.querySelector(".ampel-kreis");
      // Farbe als inline-style background — jsdom gibt sie als rgb() zurück.
      const styleAttr = kreis?.getAttribute("style") ?? "";
      expect(styleAttr).toContain(hexToRgb(einstufungToFarbe(e, "hell")));
      unmount();
    }
  });

  it("Label ist nicht aria-hidden (für Screenreader sichtbar)", () => {
    const { container } = render(<Ampel einstufung="stark_erhoeht" />);
    const label = container.querySelector(".ampel-label");
    expect(label).not.toBeNull();
    expect(label).not.toHaveAttribute("aria-hidden");
  });

  it("unterscheidet Farbe normal (#23713f) von stark_erhoeht (#c0392b)", () => {
    const { container: c1 } = render(<Ampel einstufung="normal" />);
    const k1 = c1.querySelector(".ampel-kreis")?.getAttribute("style") ?? "";
    const { container: c2 } = render(<Ampel einstufung="stark_erhoeht" />);
    const k2 = c2.querySelector(".ampel-kreis")?.getAttribute("style") ?? "";
    expect(k1).toContain(hexToRgb("#23713f"));
    expect(k2).toContain(hexToRgb("#c0392b"));
  });
});
