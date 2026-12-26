import { describe, expect, it } from "vitest";
import { anzeigeName, baueStaedteIndex, istTechnischerName, naechsteStadt, type StadtZeile } from "./staedte";

const STADT_BEISPIEL: StadtZeile[] = [
  ["Ajax", 0, 43.85, -79.02],
  ["Helsinki", 0, 60.17, 24.94],
  ["Munich", "München", 48.14, 11.58],
];

describe("lesbare Stationsnamen (staedte)", () => {
  const index = baueStaedteIndex(STADT_BEISPIEL);

  it("erkennt nur technische Kennungen", () => {
    expect(istTechnischerName("1000_10_43.8173_-79.0614")).toBe(true);
    expect(istTechnischerName("STUK 60.1721,24.9322")).toBe(true);
    expect(istTechnischerName("Safecast device 204")).toBe(true);
    expect(istTechnischerName("Himmelpforten")).toBe(false);
    expect(istTechnischerName("HWANGTAN")).toBe(false);
  });

  it("ordnet technische Stationen der nächsten Stadt zu und respektiert die Sprache", () => {
    expect(anzeigeName({ name: "1000_10_43.8173_-79.0614", lat: 43.8173, lon: -79.0614 }, index, "en")).toBe(
      "Ajax (1000-10)",
    );
    expect(anzeigeName({ name: "STUK 60.1721,24.9322", lat: 60.1721, lon: 24.9322 }, index, "en")).toBe("Helsinki");
    expect(anzeigeName({ name: "Safecast device 204", lat: 48.15, lon: 11.57 }, index, "de")).toBe("München (#204)");
    expect(anzeigeName({ name: "Safecast device 204", lat: 48.15, lon: 11.57 }, index, "en")).toBe("Munich (#204)");
  });

  it("lässt echte Namen unverändert und fällt außerhalb von 100 km auf Koordinaten/Original zurück", () => {
    expect(anzeigeName({ name: "Himmelpforten", lat: 48.14, lon: 11.58 }, index, "de")).toBe("Himmelpforten");
    expect(anzeigeName({ name: "1000_10_0.0000_0.0000", lat: 0, lon: 0 }, index, "en")).toBe("0.000° N, 0.000° E");
    expect(naechsteStadt(0, 0, index, "en")).toBeNull();
  });
});
