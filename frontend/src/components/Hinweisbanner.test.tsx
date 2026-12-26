import { render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { I18nProvider } from "../i18n";
import { Hinweisbanner, lesen } from "./Hinweisbanner";

const HINWEIS = {
  aktiv: true, stand: "2027-01-15T14:30:00Z", de: "Deutscher Text", en: "<b>English text</b>",
  link: "https://www.bfs.de/", linktext: { de: "Zur Behörde", en: "Go to the authority" },
};
const antwort = (status: number, body: string) =>
  vi.stubGlobal("fetch", vi.fn(async () => new Response(body, { status })));
const zeigen = () => render(<I18nProvider><Hinweisbanner /></I18nProvider>);

afterEach(() => vi.unstubAllGlobals());

describe("lesen", () => {
  it("lehnt Abgeschaltetes und Unvollständiges ab", () => {
    for (const teil of [{ aktiv: false }, { aktiv: "true" }, { en: "" }, { stand: "gestern" }]) {
      expect(lesen({ ...HINWEIS, ...teil })).toBeNull();
    }
    expect(lesen(null)).toBeNull();
  });
  it("lässt unsichere Links weg", () => {
    expect(lesen({ ...HINWEIS, link: "javascript:alert(1)" })).not.toHaveProperty("link");
  });
});

describe("Hinweisbanner", () => {
  it("zeigt Text ohne HTML, Link und Stand", async () => {
    antwort(200, JSON.stringify(HINWEIS));
    zeigen();
    const banner = await screen.findByRole("status");
    expect(banner).toHaveTextContent("<b>English text</b>");
    expect(banner.querySelector("b")).toBeNull();
    expect(screen.getByRole("link")).toHaveAttribute("href", "https://www.bfs.de/");
    expect(banner).toHaveTextContent(/15 Jan 2027|Jan 15, 2027/);
  });
  it.each([[404, "not found"], [200, "<!DOCTYPE html>"]])("zeigt nichts bei %i %s", async (status, body) => {
    antwort(status, body);
    zeigen();
    await waitFor(() => expect(fetch).toHaveBeenCalledWith("/hinweis.json", { cache: "no-store" }));
    await new Promise((r) => setTimeout(r));
    expect(screen.queryByRole("status")).toBeNull();
  });
});
