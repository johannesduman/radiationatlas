/**
 * Alle Seiten mit Pfad, Titel und Beschreibung: einzige Quelle für Routen,
 * Kopfdaten, Vorab-HTML und Sitemap. Die Sprache steckt in der Adresse.
 */
export type Locale = "de" | "en";
export type SeitenId =
  | "karte"
  | "einfach"
  | "quellen"
  | "methodik"
  | "ueber"
  | "amtlich"
  | "impressum"
  | "datenschutz"
  | "barrierefreiheit";

interface Fassung {
  pfad: string;
  titel: string;
  beschreibung: string;
}

/** Die Karte hat zusätzlich eine sichtbare Überschrift und Einleitung. */
interface KartenFassung extends Fassung {
  h1: string;
  intro: string;
}

export interface Seite {
  en: Fassung;
  de: Fassung;
  /** Gehört in Suchmaschinen und in die Sitemap. */
  index: boolean;
  /** Beim Bauen: ganze Seite oder nur Überschrift und Text. */
  vorab: "voll" | "kopf";
}

export const SEITEN: Record<SeitenId, Seite> & { karte: { en: KartenFassung; de: KartenFassung } } = {
  karte: {
    en: {
      pfad: "/",
      titel: "RadiationAtlas: live environmental radiation map",
      beschreibung:
        "See current radiation readings from public monitoring networks and how far each station is from its own 30-day normal. Educational, not a warning service.",
      h1: "Live environmental radiation map",
      intro:
        "Readings from public monitoring networks, fetched every hour (USA: every six hours). Colours show how far each station is from its own 30-day median, because natural radiation differs from place to place.",
    },
    de: {
      pfad: "/de/",
      titel: "RadiationAtlas: Strahlungskarte mit aktuellen Messwerten",
      beschreibung:
        "Aktuelle Strahlungswerte aus öffentlichen Messnetzen und wie stark jede Station von ihrem eigenen 30-Tage-Normalwert abweicht. Kein Warndienst.",
      h1: "Aktuelle Karte der Umweltstrahlung",
      intro:
        "Werte aus öffentlichen Messnetzen, stündlich abgerufen (USA: alle sechs Stunden). Die Farben zeigen, wie weit jede Station von ihrem eigenen 30-Tage-Median abweicht, denn die natürliche Strahlung ist von Ort zu Ort verschieden.",
    },
    index: true,
    vorab: "kopf",
  },
  einfach: {
    en: {
      pfad: "/radiation-levels-explained",
      titel: "What is a normal radiation level in µSv/h? | RadiationAtlas",
      beschreibung: "What µSv/h means, which readings are typical outdoors and how authorities set their colour levels. With sources.",
    },
    de: {
      pfad: "/de/strahlungswerte-erklaert",
      titel: "Mikrosievert pro Stunde: Welche Werte sind normal? | RadiationAtlas",
      beschreibung: "Was µSv/h bedeutet, welche Werte im Freien üblich sind und wie Behörden ihre Farbstufen festlegen. Mit Quellen.",
    },
    index: true,
    vorab: "voll",
  },
  quellen: {
    en: {
      pfad: "/sources",
      titel: "Data sources and licences | RadiationAtlas",
      beschreibung: "Which public networks supply the readings, under which licence, and which countries are still missing.",
    },
    de: {
      pfad: "/de/quellen",
      titel: "Datenquellen und Lizenzen | RadiationAtlas",
      beschreibung: "Welche öffentlichen Messnetze die Werte liefern, unter welcher Lizenz, und welche Länder noch fehlen.",
    },
    index: true,
    vorab: "voll",
  },
  methodik: {
    en: {
      pfad: "/radiation-levels-explained/methodology",
      titel: "How we compare radiation readings | RadiationAtlas",
      beschreibung: "How the 30-day median, the levels and the map colours are calculated, and what the map cannot tell you.",
    },
    de: {
      pfad: "/de/strahlungswerte-erklaert/methodik",
      titel: "So vergleichen wir Strahlungswerte | RadiationAtlas",
      beschreibung: "Wie 30-Tage-Median, Stufen und Kartenfarben berechnet werden und was die Karte nicht aussagen kann.",
    },
    index: true,
    vorab: "voll",
  },
  ueber: {
    en: { pfad: "/about", titel: "About the project | RadiationAtlas", beschreibung: "Who runs this map, why it exists and how to report an error." },
    de: { pfad: "/de/ueber", titel: "Über das Projekt | RadiationAtlas", beschreibung: "Wer diese Karte betreibt, warum es sie gibt und wie du Fehler meldest." },
    index: true,
    vorab: "voll",
  },
  amtlich: {
    en: { pfad: "/official-sources", titel: "Official sources | RadiationAtlas", beschreibung: "Authorities that publish radiation readings and public warnings." },
    de: { pfad: "/de/amtliche-stellen", titel: "Amtliche Stellen | RadiationAtlas", beschreibung: "Behörden, die Strahlungsmesswerte und Warnungen veröffentlichen." },
    index: true,
    vorab: "voll",
  },
  impressum: {
    en: { pfad: "/legal-notice", titel: "Legal notice | RadiationAtlas", beschreibung: "Legal notice of RadiationAtlas." },
    de: { pfad: "/de/impressum", titel: "Impressum | RadiationAtlas", beschreibung: "Impressum von RadiationAtlas." },
    index: false,
    vorab: "voll",
  },
  datenschutz: {
    en: { pfad: "/privacy", titel: "Privacy | RadiationAtlas", beschreibung: "Privacy policy of RadiationAtlas." },
    de: { pfad: "/de/datenschutz", titel: "Datenschutz | RadiationAtlas", beschreibung: "Datenschutzerklärung von RadiationAtlas." },
    index: false,
    vorab: "voll",
  },
  barrierefreiheit: {
    en: { pfad: "/accessibility", titel: "Accessibility | RadiationAtlas", beschreibung: "Accessibility of RadiationAtlas." },
    de: { pfad: "/de/barrierefreiheit", titel: "Barrierefreiheit | RadiationAtlas", beschreibung: "Barrierefreiheit von RadiationAtlas." },
    index: false,
    vorab: "voll",
  },
};

export const SEITEN_IDS = Object.keys(SEITEN) as SeitenId[];

export const pfad = (id: SeitenId, locale: Locale): string => SEITEN[id][locale].pfad;
export const stationPfad = (id: number | string, locale: Locale): string =>
  `${locale === "de" ? "/de" : ""}/station/${id}`;

export const spracheVon = (pathname: string): Locale => (/^\/de(\/|$)/.test(pathname) ? "de" : "en");

const ohneSchraegstrich = (p: string) => p.replace(/(.)\/$/, "$1");

export const seiteZu = (pathname: string): SeitenId | null =>
  SEITEN_IDS.find((id) => ohneSchraegstrich(pfad(id, spracheVon(pathname))) === ohneSchraegstrich(pathname)) ?? null;

/** Dieselbe Seite in der anderen Sprache. */
export function andereFassung(pathname: string): string {
  const neu: Locale = spracheVon(pathname) === "de" ? "en" : "de";
  const id = seiteZu(pathname);
  if (id) return pfad(id, neu);
  return neu === "de" ? `/de${pathname}` : pathname.replace(/^\/de/, "") || "/";
}
