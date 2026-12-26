import { afterEach, describe, expect, it, vi } from "vitest";
import de from "./content/datenschutz.de.html?raw";
import en from "./content/datenschutz.en.html?raw";
import { betreiberEinsetzen } from "./betreiber";

afterEach(() => {
  vi.unstubAllEnvs();
  vi.resetModules();
});

describe("betreiber", () => {
  it("zeigt fehlende Angaben sichtbar an", async () => {
    vi.stubEnv("VITE_OPERATOR_NAME", "");
    vi.resetModules();
    const { BETREIBER } = await import("./betreiber");
    expect(BETREIBER.name).toBe("[VITE_OPERATOR_NAME]");
  });

  it("ersetzt alle Platzhalter der Datenschutztexte", () => {
    for (const text of [de, en]) {
      expect(text).toContain("{{name}}");
      expect(betreiberEinsetzen(text)).not.toContain("{{");
    }
  });
});
