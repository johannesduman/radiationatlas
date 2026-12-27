/** Tests for the three comprehension games and the learning page (incl. axe-core). */
import { fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";
import axe from "axe-core";
import { I18nProvider } from "../i18n";
import { EinfachErklaert } from "../pages/EinfachErklaert";
import { AbschirmungsLabor, DosisSortierer, StrahlungsDetektiv } from "./Spiele";

const zeigen = (ui: React.ReactNode, locale: "en" | "de" = "en") =>
  render(
    <I18nProvider locale={locale}>
      <MemoryRouter>{ui}</MemoryRouter>
    </I18nProvider>,
  );

describe("AbschirmungsLabor", () => {
  it("wechselt zwischen Alpha/Beta/Gamma und Barrieren und erklärt das Ergebnis", () => {
    zeigen(<AbschirmungsLabor />);
    expect(screen.getByRole("status")).toHaveTextContent(/Stopped: heavy alpha/i);
    fireEvent.click(screen.getByRole("button", { name: "Gamma (γ)" }));
    expect(screen.getByRole("status")).toHaveTextContent(/Passes through almost unhindered/i);
    fireEvent.click(screen.getByRole("button", { name: "Thick concrete / lead" }));
    expect(screen.getByRole("status")).toHaveTextContent(/Strongly reduced/i);
  });
});

describe("DosisSortierer", () => {
  it("sortiert von stärkster zu niedrigster Dosis und markiert richtige Positionen grün", () => {
    const { container } = zeigen(<DosisSortierer />);
    expect(container.querySelectorAll(".sort-zeile--richtig")).toHaveLength(0);
    fireEvent.click(screen.getByRole("button", { name: "Check order" }));
    expect(screen.getByRole("status")).toHaveTextContent(/Not quite yet/i);

    // Start: [ny(2), bauch(0), rom(3), jahr(1)] -> goal: [bauch(0), jahr(1), ny(2), rom(3)]
    fireEvent.click(screen.getByRole("button", { name: /Move CT scan of the abdomen.*up/i }));
    // Now: [bauch, ny, rom, jahr] -> bauch is already in the right place (1 green)
    expect(container.querySelectorAll(".sort-zeile--richtig")).toHaveLength(1);

    fireEvent.click(screen.getByRole("button", { name: /Move One year of natural radiation.*up/i }));
    fireEvent.click(screen.getByRole("button", { name: /Move One year of natural radiation.*up/i }));
    // Now: [bauch, jahr, ny, rom] -> all 4 in the right position
    expect(container.querySelectorAll(".sort-zeile--richtig")).toHaveLength(4);

    fireEvent.click(screen.getByRole("button", { name: "Check order" }));
    expect(screen.getByRole("status")).toHaveTextContent(/Spot on/i);
  });
});

describe("StrahlungsDetektiv", () => {
  it("führt durch alle 4 Fälle und zählt richtige Antworten", () => {
    zeigen(<StrahlungsDetektiv />);
    const richtig = [
      /Rain shower washing/i,
      /Snow cover shielding/i,
      /Permanently higher natural background/i,
      /Unusual single reading/i,
    ];
    richtig.forEach((muster, i) => {
      fireEvent.click(screen.getByRole("button", { name: muster }));
      expect(screen.getByRole("status")).toHaveTextContent(/Correct!/i);
      fireEvent.click(screen.getByRole("button", { name: i < 3 ? "Next case" : "Show summary" }));
    });
    expect(screen.getByRole("status")).toHaveTextContent("You identified 4 of 4 cases.");
  });
});

describe("EinfachErklaert (Gesamtseite)", () => {
  it("rendert alle 8 Module und Spiele ohne strukturelle axe-Verletzungen", async () => {
    const { container } = zeigen(<EinfachErklaert />);
    expect(within(container).getByRole("heading", { level: 1 })).toHaveTextContent("Understanding radiation");
    const ergebnis = await axe.run(container, {
      rules: { "color-contrast": { enabled: false }, region: { enabled: false } },
      runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "best-practice"] },
    });
    expect(ergebnis.violations).toEqual([]);
  });
});
