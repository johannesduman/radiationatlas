/** Tests für einheitliche Zustände (Loading, Success, Warning, Error) & 404-Seite. */
import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { I18nProvider } from "../i18n";
import { Fehlerzustand, Ladezustand, StatusHinweis } from "./Zustand";
import { NichtGefunden } from "../pages/NichtGefunden";

const zeigen = (ui: React.ReactNode, locale: "en" | "de" = "en") =>
  render(
    <I18nProvider locale={locale}>
      <MemoryRouter>{ui}</MemoryRouter>
    </I18nProvider>,
  );

describe("Zustands-Komponenten", () => {
  it("rendert Ladezustand barrierefrei als status", () => {
    zeigen(<Ladezustand text="Loading station …" zeilen={3} />);
    expect(screen.getByRole("status")).toHaveTextContent("Loading station …");
  });

  it("unterscheidet Success-, Warning- und Error-Hinweise korrekt", () => {
    zeigen(
      <>
        <StatusHinweis typ="success" titel="Saved">All readings loaded.</StatusHinweis>
        <StatusHinweis typ="warning" titel="Check">Unusual value.</StatusHinweis>
        <StatusHinweis typ="error" titel="Failed">Server unreachable.</StatusHinweis>
      </>,
    );
    expect(screen.getAllByRole("status")).toHaveLength(2);
    expect(screen.getByRole("alert")).toHaveTextContent("Server unreachable.");
  });

  it("bietet im Fehlerzustand Retry und Rückweg zur Karte", () => {
    const onErneut = vi.fn();
    zeigen(
      <Fehlerzustand
        code="503"
        titel="Service unavailable"
        text="Please try again later."
        onErneut={onErneut}
      />,
    );
    expect(screen.getByRole("alert")).toHaveTextContent("503");
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(onErneut).toHaveBeenCalledOnce();
    expect(screen.getByRole("link", { name: "Go to the map" })).toHaveAttribute("href", "/");
  });

  it("zeigt die kurze 404-Fehlerseite mit invertierter 404-Marke und Links", () => {
    zeigen(<NichtGefunden />, "de");
    expect(screen.getByText("404")).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Diese Seite gibt es nicht");
    expect(screen.getByRole("link", { name: "Zur Karte" })).toHaveAttribute("href", "/de/");
    expect(screen.getByRole("link", { name: "Amtliche Stellen" })).toHaveAttribute("href", "/de/amtliche-stellen");
  });
});
