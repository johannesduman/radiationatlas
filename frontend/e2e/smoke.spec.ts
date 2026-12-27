/**
 * E2E smoke test against the production build.
 *
 * The API is replaced in the browser by made-up sample data
 * (src/api/fixtures). This way the tests run without a backend and
 * still check which requests the page really makes.
 */
import { readFileSync } from "node:fs";
import { expect, test, type Page } from "@playwright/test";

const lesen = (name: string) => JSON.parse(readFileSync(`src/api/fixtures/${name}_beispiel.json`, "utf8"));
const karte = lesen("karte_stationen") as { felder: string[]; stationen: (string | number | null)[][] };
const verlauf = lesen("karte_verlauf") as { start: string; tage: number; werte: Record<string, (number | null)[]> };

// Shift measurement times to today, otherwise the 30-day filter kicks in later.
const spalte = (feld: string) => karte.felder.indexOf(feld);
const neueste = Math.max(...karte.stationen.map((z) => z[spalte("zeit")] as number));
const versatz = Math.floor(Date.now() / 1000) - neueste;
const stationen = karte.stationen.map((z) => z.map((w, i) => (i === spalte("zeit") ? (w as number) + versatz : w)));
const anzahl = (quelle: string) => stationen.filter((z) => z[spalte("source_id")] === quelle).length;

const QUELLEN = [
  ["bfs_odl", "BfS ODL", "DE"], ["stuk_fmi", "STUK", "FI"], ["health_canada_fps", "Health Canada", "CA"],
  ["tw_aec_gammamonitor", "Taiwan AEC", "TW"], ["safecast", "Safecast", "weltweit"],
].map(([id, name, land]) => ({
  id, name, land, betreiber: name, typ: "amtlich", endpoint: "https://example.org", endpoint_timeseries: null, format: "JSON",
  einheit: null, messgroesse: null, intervall: null, stationen_ca: null, lizenz: null, lizenz_url: null, attribution: null,
  status: "aktiv", letzter_prueftermin: null, kategorie: null, quellentyp: "amtlich",
}));

/** Replaces the API and returns the list of API requests made. */
async function apiErsetzen(page: Page): Promise<string[]> {
  const anfragen: string[] = [];
  await page.route("**/tiles/**", (r) => r.fulfill({ status: 404 }));
  await page.route("**/api/v1/**", (r) => {
    const url = new URL(r.request().url());
    const pfad = url.pathname.split("/api/v1")[1];
    anfragen.push(pfad + url.search);
    const id = url.searchParams.get("station_id");
    if (pfad === "/map/stations") return r.fulfill({ json: { felder: karte.felder, stationen } });
    if (pfad === "/map/history") {
      return r.fulfill({ json: id ? { ...verlauf, werte: { [id]: verlauf.werte[id] } } : verlauf });
    }
    if (pfad === "/sources") return r.fulfill({ json: QUELLEN });
    return r.fulfill({ status: 404, json: { detail: "im Test nicht vorhanden" } });
  });
  return anfragen;
}

const titel = (page: Page) => page.locator(".panel h2");
async function titelZahl(page: Page): Promise<number> {
  return Number((await titel(page).textContent())!.replace(/\D/g, ""));
}

async function oeffnen(page: Page): Promise<string[]> {
  const anfragen = await apiErsetzen(page);
  await page.goto("/");
  await expect(page.locator(".karte-map canvas")).toBeVisible({ timeout: 15_000 });
  await expect.poll(() => titelZahl(page), { timeout: 15_000 }).toBeGreaterThan(1000);
  return anfragen;
}

test("Karte lädt mit einem Datenabruf und ohne Fehlermeldung", async ({ page }) => {
  const fremd: string[] = [];
  page.on("request", (r) => {
    if (/^https?:/.test(r.url()) && new URL(r.url()).hostname !== "127.0.0.1") fremd.push(r.url());
  });
  const anfragen = await oeffnen(page);
  await expect(page.locator(".karte-fehler")).toHaveCount(0);
  // The map fills its area regardless of the order in which the CSS files load.
  const [karte, flaeche] = await Promise.all([".karte-map", ".karte-flaeche"].map((x) => page.locator(x).boundingBox()));
  expect(karte).toEqual(flaeche);
  // The chat widget fetches its availability once on page load.
  expect([...anfragen].sort()).toEqual(["/chat/status", "/map/stations", "/sources"]);
  expect(fremd).toEqual([]);
});

test("Ansicht wechseln ändert Legende, Liste und blendet CPM in µSv/h aus", async ({ page }) => {
  await oeffnen(page);
  await expect(page.locator(".legende")).toContainText("30-day median");
  const alleVorher = await titelZahl(page);
  await page.getByRole("button", { name: "Reading", exact: true }).click();
  await expect(page.getByRole("button", { name: "Reading", exact: true })).toHaveAttribute("aria-pressed", "true");
  await expect(page.locator(".legende")).toContainText("µSv/h");
  await expect(page.locator(".liste-wert > span").first()).toHaveText(/µSv\/h/);
  // Safecast (CPM) is hidden in the µSv/h view.
  await expect.poll(() => titelZahl(page)).toBeLessThan(alleVorher);
});

test("Filter wirkt schon in der Weltansicht", async ({ page }) => {
  await oeffnen(page);
  await page.getByRole("button", { name: "Filters" }).click();
  await page.getByRole("combobox", { name: "Source" }).selectOption("stuk_fmi");
  await expect.poll(() => titelZahl(page)).toBeLessThanOrEqual(anzahl("stuk_fmi"));
  expect(await titelZahl(page)).toBeGreaterThan(0);
  for (const q of await page.locator(".liste-name small").allTextContents()) expect(q).toContain("STUK");
  await page.getByRole("button", { name: "Reset filters" }).click();
  await expect.poll(() => titelZahl(page)).toBeGreaterThan(1000);
});

test("Station aus der Liste öffnet die Stationskarte, Escape schließt sie", async ({ page }) => {
  const anfragen = await oeffnen(page);
  const erste = page.locator(".liste button").first();
  await erste.click();
  const dialog = page.getByRole("dialog");
  await expect(dialog).toContainText(/µSv\/h|CPM/);
  await expect(dialog.locator("figure svg")).toBeVisible();
  await expect(dialog.getByRole("link", { name: "All details" })).toHaveAttribute("href", /\/station\/\d+$/);
  expect(anfragen.filter((a) => a.startsWith("/map/history"))).toHaveLength(1);
  await page.keyboard.press("Escape");
  await expect(dialog).toHaveCount(0);
});

test("Ortssuche führt zum Ort und nennt die nächste Station", async ({ page }) => {
  const anfragen = await oeffnen(page);
  const vorher = anfragen.length;
  const dateien: string[] = [];
  page.on("request", (r) => {
    if (r.url().includes("/orte/")) dateien.push(new URL(r.url()).pathname);
  });
  const feld = page.getByRole("combobox", { name: "Search for a place or coordinates" });
  await feld.fill("Münch");
  await expect(page.locator(".suche-liste li").first()).toContainText("Munich");
  await expect(page.locator(".suche-liste li").first()).toContainText("Bavaria, Germany");
  await feld.press("Enter");
  const meldung = page.locator(".karte-meldung");
  await expect(meldung).toContainText(/Nearest station: .+ km/);
  await expect(page.locator(".suche-liste")).toBeHidden();
  await expect.poll(() => titelZahl(page)).toBeLessThan(200);
  // No search text sent to the server: only the file for the beginning of the word.
  expect(dateien.sort()).toEqual(["/orte/mu.json", "/orte/regionen.json"]);
  expect(anfragen).toHaveLength(vorher);
  // The "Nearest station" message is clickable and opens the station.
  await meldung.locator(".meldung-link").click();
  await expect(page.getByRole("dialog")).toBeVisible();
});

test("Verschieben und Zoomen stellt keine API-Anfrage", async ({ page }) => {
  const anfragen = await oeffnen(page);
  const vorher = anfragen.length;
  const zahl = await titelZahl(page);
  const box = (await page.locator(".karte-map canvas").boundingBox())!;
  const [x, y] = [box.x + box.width * 0.55, box.y + box.height * 0.5];
  await page.mouse.move(x, y);
  for (let i = 0; i < 6; i++) await page.mouse.wheel(0, -300);
  await page.waitForTimeout(800);
  await page.mouse.down();
  await page.mouse.move(x - 200, y + 60, { steps: 8 });
  await page.mouse.up();
  // The list follows the viewport, so the map has really moved.
  await expect.poll(() => titelZahl(page)).not.toBe(zahl);
  await page.waitForTimeout(800);
  expect(anfragen).toHaveLength(vorher);
});

test("30-Tage-Verlauf lädt erst beim Start", async ({ page }) => {
  const anfragen = await oeffnen(page);
  expect(anfragen).not.toContain("/map/history");
  await page.getByRole("button", { name: "30-day history" }).click();
  await expect(page.getByRole("slider", { name: "Choose day" })).toBeVisible();
  expect(anfragen.filter((a) => a === "/map/history")).toHaveLength(1);
  await page.getByRole("button", { name: "Back to current" }).click();
  await expect(page.getByRole("slider")).toHaveCount(0);
});

test.describe("mit deutschem Browser", () => {
  test.use({ locale: "de-DE" });
  test("Sprache kommt aus der Adresse, nicht aus dem Browser", async ({ page }) => {
    await oeffnen(page);
    await expect(page.locator("html")).toHaveAttribute("lang", "en");
    await page.locator(".sprach-toggle").click();
    await expect(page).toHaveURL(/\/de\/$/);
    await expect(page.getByRole("link", { name: "Strahlung verstehen" })).toBeVisible();
    await page.reload();
    await expect(page.locator("html")).toHaveAttribute("lang", "de");
    await page.goto("/sources");
    await expect(page.locator("html")).toHaveAttribute("lang", "en");
  });
});

for (const adresse of ["/radiation-levels-explained", "/de/strahlungswerte-erklaert", "/sources", "/de/quellen", "/radiation-levels-explained/methodology", "/de/strahlungswerte-erklaert/methodik", "/about", "/de/ueber", "/official-sources", "/de/amtliche-stellen", "/legal-notice", "/de/impressum", "/privacy", "/accessibility"]) {
  test(`Vorab-HTML wird ohne Fehler übernommen: ${adresse}`, async ({ page }) => {
    const fehler: string[] = [];
    page.on("pageerror", (e) => fehler.push(e.message));
    page.on("console", (m) => {
      if (m.type() === "error" && !m.text().startsWith("Failed to load resource")) fehler.push(m.text());
    });
    await apiErsetzen(page);
    const roh = await (await page.request.get(adresse)).text();
    expect(roh).toContain("<h1");
    expect(roh).toContain(`data-vorab="${adresse}"`);
    await page.goto(adresse);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await page.locator(".theme-toggle").click(); // only possible once React is running
    await expect(page.locator("html")).toHaveAttribute("data-theme", "dunkel");
    expect(fehler).toEqual([]);
  });
}

test("Unbekannte Adresse zeigt die 404-Seite", async ({ page }) => {
  await apiErsetzen(page);
  await page.goto("/gibt-es-nicht");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("This page does not exist");
});

test("Handy: Liste öffnen und zurück zur Karte", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await oeffnen(page);
  await expect(page.locator(".liste button").first()).not.toBeInViewport();
  await page.getByRole("button", { name: "List", exact: true }).click();
  await expect(page.locator(".liste button").first()).toBeInViewport();
  await page.locator(".panel-umschalter").click();
  await expect(page.locator(".liste button").first()).not.toBeInViewport();
});

test("Handy: Blatt ohne Ziehen in allen Stufen, Verdecktes nicht fokussierbar", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  // With "reduced motion", visibility changes otherwise only take effect in the next frame.
  await page.emulateMedia({ reducedMotion: "reduce" });
  await oeffnen(page);
  const blatt = page.locator(".panel");
  const suche = page.getByRole("combobox", { name: "Search for a place or coordinates" });
  const verlaufKnopf = page.getByRole("button", { name: "30-day history" });
  const halb = page.getByRole("button", { name: "Half-height list" });

  await halb.focus();
  await page.keyboard.press("Enter");
  await expect(blatt).toHaveAttribute("data-stufe", "halb");
  await expect(verlaufKnopf).toBeHidden();
  await expect(suche).toBeVisible();

  await page.locator(".panel-umschalter").click(); // from halb to zu
  await page.locator(".panel-umschalter").click(); // from zu to voll
  await expect(blatt).toHaveAttribute("data-stufe", "voll");
  await expect(suche).toBeHidden();

  await page.locator(".liste button").first().click();
  await expect(page.getByRole("dialog").getByRole("heading")).toBeFocused();
  await expect(page.locator(".panel-umschalter")).toBeHidden();
  await expect(page.locator(".liste button").first()).toBeHidden();
  await page.keyboard.press("Escape");
  await expect(page.locator(".panel-umschalter")).toBeFocused();
});

test("Menü öffnen setzt den Fokus auf den ersten Eintrag, Escape zurück", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await oeffnen(page);
  const knopf = page.getByRole("button", { name: "Menu" });
  await knopf.focus();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("link", { name: "Map", exact: true })).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(knopf).toBeFocused();
});

test("Navigation zur Seite „Understanding radiation“ und Unterseite „Methodology“", async ({ page }) => {
  await oeffnen(page);
  await page.getByRole("link", { name: "Understanding radiation", exact: true }).click();
  await expect(page).toHaveURL(/radiation-levels-explained$/);
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await page.locator(".lern-nav").getByRole("link", { name: "Methodology" }).click();
  await expect(page).toHaveURL(/radiation-levels-explained\/methodology$/);
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
});

test("Sources-Seite zeigt nur aktive und ungeprüfte Quellen, ohne deutsche Reste", async ({ page }) => {
  await apiErsetzen(page);
  await page.goto("/sources");
  await expect(page.getByRole("heading", { name: /Active sources/ })).toBeVisible();
  await expect(page.getByRole("heading", { name: /Status legend|Request open|Link only/ })).toHaveCount(0);
  const text = await page.locator("main").innerText();
  expect(text).not.toMatch(/\b(aktiv|ungeprueft|anfrage_offen|nur_link|Namensnennung|Bürgerwissenschafts)\b/);
});

test("Hinweisbanner erscheint auf Karte und Unterseite", async ({ page }) => {
  await page.route("**/hinweis.json", (r) =>
    r.fulfill({ json: { aktiv: true, stand: "2027-01-15T14:30:00Z", de: "Testhinweis", en: "Test notice" } }),
  );
  await oeffnen(page);
  await expect(page.locator(".hinweisbanner")).toContainText("Test notice");
  await expect(page.locator(".karte-map canvas")).toBeInViewport();
  await page.goto("/sources");
  await expect(page.locator(".hinweisbanner")).toContainText("Test notice");
});

test("Impressum ist von der Karte in einem Schritt erreichbar, am Handy in zwei", async ({ page }) => {
  await oeffnen(page);
  await page.locator(".app-footer").getByRole("link", { name: "Legal notice (Impressum)" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Legal notice (Impressum)");

  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await expect(page.locator(".app-footer")).toBeHidden();
  await page.getByRole("button", { name: "Menu" }).click();
  await page.getByRole("link", { name: "Legal notice (Impressum)" }).click();
  await expect(page).toHaveURL(/legal-notice/);
});

test("Impressum öffnet den Chat", async ({ page }) => {
  await apiErsetzen(page);
  await page.goto("/de/impressum");
  await page.getByRole("button", { name: "Chat öffnen" }).click();
  await expect(page.getByRole("dialog", { name: "Chat mit dem Creator" })).toBeVisible();
});

test("Feste Überschrift auf der Kartenseite", async ({ page }) => {
  await oeffnen(page);
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Live environmental radiation map");
  await expect(page.getByRole("link", { name: "What is a normal level?" })).toBeVisible();
});
