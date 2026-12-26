import { render } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { I18nProvider, useI18n } from ".";
import { andereFassung, pfad, SEITEN, SEITEN_IDS, seiteZu, spracheVon } from "../seiten";
import { de } from "./locales/de";
import { en } from "./locales/en";

function Probe() {
  const { t } = useI18n();
  return <p>{t("nav.karte")}</p>;
}

afterEach(() => vi.restoreAllMocks());

it("ohne Angabe Englisch, auch mit deutschem Browser", () => {
  vi.spyOn(navigator, "language", "get").mockReturnValue("de-DE");
  expect(render(<I18nProvider><Probe /></I18nProvider>).container).toHaveTextContent("Map");
  expect(document.documentElement.lang).toBe("en");
});

it("setzt Deutsch und lang", () => {
  expect(render(<I18nProvider locale="de"><Probe /></I18nProvider>).container).toHaveTextContent("Karte");
  expect(document.documentElement.lang).toBe("de");
});

it("die Adresse bestimmt die Sprache, der Wechsel führt zur selben Seite", () => {
  expect([spracheVon("/"), spracheVon("/de"), spracheVon("/de/quellen"), spracheVon("/demo")]).toEqual(["en", "de", "de", "en"]);
  for (const id of SEITEN_IDS) {
    expect(seiteZu(pfad(id, "de"))).toBe(id);
    expect(andereFassung(pfad(id, "en"))).toBe(pfad(id, "de"));
    expect(andereFassung(pfad(id, "de"))).toBe(pfad(id, "en"));
  }
  expect(andereFassung("/station/5")).toBe("/de/station/5");
  expect(andereFassung("/de/station/5")).toBe("/station/5");
});

it("jede Seite hat eigene Titel", () => {
  const titel = SEITEN_IDS.flatMap((id) => [SEITEN[id].en.titel, SEITEN[id].de.titel]);
  expect(new Set(titel).size).toBe(titel.length);
});

it("beide Sprachen haben dieselben Schlüssel und Platzhalter, kein Text ist leer", () => {
  expect(Object.keys(en).sort()).toEqual(Object.keys(de).sort());
  const platzhalter = (s: string) => [...new Set(s.match(/\{\w+\}/g) ?? [])].sort();
  for (const k of Object.keys(de) as (keyof typeof de)[]) {
    expect(en[k], k).toBeTruthy();
    expect(de[k], k).toBeTruthy();
    expect(platzhalter(en[k]), k).toEqual(platzhalter(de[k]));
  }
});
