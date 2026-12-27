/**
 * Attribution notices per source and the official authority of the
 * country. Links as [Text](Adresse).
 */
import type { Locale } from "../i18n";

const BFS = "https://www.imis.bfs.de/ogc/opendata/ows?service=WFS&version=1.1.0&request=GetCapabilities";
const DL = "[dl-de/by-2-0](https://www.govdata.de/dl-de/by-2-0)";
const CCBY = "[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)";
const OGL = "[Open Government Licence – Canada](https://open.canada.ca/en/open-government-licence-canada)";
const HC = "https://open.canada.ca/data/en/dataset/f0d1c3a9-cf78-4b07-af55-9e8d4303449e";
// Mandatory sentences for Taiwan: original wording in both languages. Adjust the year annually.
const TW = "Radiation Monitoring Center, Nuclear Safety Commission 2026, [Environmental Radiation Monitoring](https://data.gov.tw/dataset/119233). The Open Data is made available to the public under the Open Government Data License, User can make use of it when complying to the condition and obligation of its terms. Open Government Data License: [https://data.gov.tw/license](https://data.gov.tw/license).";

export const VERMERK: Record<string, Record<Locale, string>> = {
  bfs_odl: {
    de: `Datenquelle: Bundesamt für Strahlenschutz, [ODL-Messdaten](${BFS}), ${DL}. Daten geändert: Vergleich und Einstufung ergänzt.`,
    en: `Data source: Bundesamt für Strahlenschutz (German Federal Office for Radiation Protection), [ambient dose rate data](${BFS}), ${DL}. Data modified: comparison and classification added.`,
  },
  stuk_fmi: {
    de: `Quelle: Strahlenschutzbehörde STUK und Finnisches Meteorologisches Institut, [FMI Open Data](https://en.ilmatieteenlaitos.fi/open-data), ${CCBY}. Bearbeitet: Vergleich und Einstufung ergänzt.`,
    en: `Source: Radiation and Nuclear Safety Authority (STUK) and Finnish Meteorological Institute, [FMI open data](https://en.ilmatieteenlaitos.fi/open-data), ${CCBY}. Modified: comparison and classification added.`,
  },
  health_canada_fps: {
    de: `Enthält Informationen, die unter der ${OGL} lizenziert sind. Quelle: Government of Canada, Health Canada, Radiation Surveillance Division, [Datensatz](${HC}). In µSv/h umgerechnet, Vergleich ergänzt.`,
    en: `Contains information licensed under the ${OGL}. Source: Government of Canada, Health Canada, Radiation Surveillance Division, [dataset](${HC}). Converted to µSv/h, comparison added.`,
  },
  epa_radnet: {
    de: "Quelle: U.S. Environmental Protection Agency, [RadNet](https://www.epa.gov/radnet). Werk der US-Bundesregierung, in den USA [gemeinfrei](https://www.usa.gov/government-copyright). In µSv/h umgerechnet, Vergleich ergänzt. Lage: Ortsmittelpunkt, nicht der Sensorstandort.",
    en: "Source: U.S. Environmental Protection Agency, [RadNet](https://www.epa.gov/radnet). U.S. Government work, [public domain in the United States](https://www.usa.gov/government-copyright). Converted to µSv/h, comparison added. Location: town centre, not the sensor site.",
  },
  safecast: {
    de: "Daten: [Safecast](https://safecast.org/data/) und Freiwillige, freigegeben unter [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/). Auswahl und Vergleich von uns. Standort gerundet.",
    en: "Data: [Safecast](https://safecast.org/data/) and volunteers, released under [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/). Selection and comparison by us. Location rounded.",
  },
  tw_aec_gammamonitor: {
    de: `${TW} Von uns ergänzt: Vergleich und Einstufung.`,
    en: `${TW} Added by us: comparison and classification.`,
  },
};

/** Short name of the license for the station card. */
export const LIZENZ_KURZ: Record<string, string> = {
  bfs_odl: "dl-de/by-2-0",
  stuk_fmi: "CC BY 4.0",
  health_canada_fps: "Open Government Licence – Canada",
  epa_radnet: "Public Domain (US)",
  safecast: "CC0 1.0",
  tw_aec_gammamonitor: "Open Government Data License 1.0",
};

interface QuelleText {
  name?: string;
  betreiber?: string;
  einheit?: string;
  lizenz?: string;
}

/**
 * Language-dependent display names for register fields from sources.yaml, so that
 * no German remnants and no internal notes appear on the English page.
 */
export const QUELLE_TEXT: Record<string, Record<Locale, QuelleText>> = {
  bfs_odl: {
    de: {
      name: "BfS ODL — ODL-Messnetz",
      betreiber: "Bundesamt für Strahlenschutz (BfS)",
      einheit: "µSv/h",
      lizenz: "Datenlizenz Deutschland – Namensnennung 2.0 (dl-de/by-2-0)",
    },
    en: {
      name: "BfS ODL — German Ambient Dose Rate Network",
      betreiber: "Federal Office for Radiation Protection (BfS)",
      einheit: "µSv/h",
      lizenz: "Data Licence Germany – Attribution 2.0 (dl-de/by-2-0)",
    },
  },
  stuk_fmi: {
    de: {
      name: "STUK External Radiation — FMI Open Data",
      betreiber: "Säteilyturvakeskus (STUK) / Finnisches Meteorologisches Institut (FMI)",
      einheit: "µSv/h (Ortsdosisleistung)",
      lizenz: "CC BY 4.0 (Creative Commons Namensnennung 4.0)",
    },
    en: {
      name: "STUK External Radiation — FMI Open Data",
      betreiber: "Radiation and Nuclear Safety Authority (STUK) / Finnish Meteorological Institute (FMI)",
      einheit: "µSv/h (ambient dose rate)",
      lizenz: "CC BY 4.0 (Creative Commons Attribution 4.0 International)",
    },
  },
  safecast: {
    de: {
      name: "Safecast",
      betreiber: "Safecast (Bürgerwissenschafts-Organisation)",
      einheit: "CPM (Zählrate, nicht µSv/h)",
      lizenz: "CC0 1.0 (Public Domain) für Daten",
    },
    en: {
      name: "Safecast",
      betreiber: "Safecast (citizen science organisation)",
      einheit: "CPM (count rate, not µSv/h)",
      lizenz: "CC0 1.0 (Public Domain) for data",
    },
  },
  health_canada_fps: {
    de: {
      name: "Health Canada Fixed Point Surveillance",
      betreiber: "Health Canada, Radiation Surveillance Division",
      einheit: "nSv/h",
      lizenz: "Open Government Licence – Canada",
    },
    en: {
      name: "Health Canada Fixed Point Surveillance",
      betreiber: "Health Canada, Radiation Surveillance Division",
      einheit: "nSv/h",
      lizenz: "Open Government Licence – Canada",
    },
  },
  epa_radnet: {
    de: {
      name: "EPA RadNet Fixed Air Monitoring",
      betreiber: "U.S. Environmental Protection Agency (EPA)",
      einheit: "nSv/h + CPM",
      lizenz: "Public Domain (Werk der US-Bundesregierung)",
    },
    en: {
      name: "EPA RadNet Fixed Air Monitoring",
      betreiber: "U.S. Environmental Protection Agency (EPA)",
      einheit: "nSv/h + CPM",
      lizenz: "Public Domain (U.S. Federal Government work)",
    },
  },
  tw_aec_gammamonitor: {
    de: {
      name: "Taiwan Nuclear Safety Commission (NUSC)",
      betreiber: "Nuclear Safety Commission (NUSC, ehem. AEC)",
      einheit: "µSv/h",
      lizenz: "Open Government Data License 1.0",
    },
    en: {
      name: "Taiwan Nuclear Safety Commission (NUSC)",
      betreiber: "Nuclear Safety Commission (NUSC, formerly AEC)",
      einheit: "µSv/h",
      lizenz: "Open Government Data License 1.0",
    },
  },
  az_eco: {
    de: { name: "Aserbaidschan — Ministerium für Ökologie", betreiber: "Ekologiya və Təbii Sərvətlər Nazirliyi" },
    en: { name: "Azerbaijan — Ministry of Ecology", betreiber: "Ministry of Ecology and Natural Resources" },
  },
  mn_nema: {
    de: { name: "Mongolei — NEMA", betreiber: "NEMA (National Emergency Management Agency)" },
    en: { name: "Mongolia — NEMA", betreiber: "National Emergency Management Agency (NEMA)" },
  },
  nz_radiation: {
    de: { name: "Neuseeland — Radiation Monitoring", betreiber: "Ministry for the Environment / GNS Science" },
    en: { name: "New Zealand — Radiation Monitoring", betreiber: "Ministry for the Environment / GNS Science" },
  },
};

export function quelleFeld(
  source: { id: string; name: string; betreiber?: string | null; einheit?: string | null; lizenz?: string | null },
  feld: keyof QuelleText,
  locale: Locale,
): string | null {
  return QUELLE_TEXT[source.id]?.[locale]?.[feld] ?? (source[feld] ?? null);
}

/** Official authority of the country. Citizen networks have none: then the overview page. */
export const AMT: Record<string, Record<Locale, { name: string; url: string }>> = {
  bfs_odl: {
    de: { name: "BfS ODL-Info", url: "https://odlinfo.bfs.de/ODL/DE/home/home_node.html" },
    en: { name: "BfS ODL-Info", url: "https://odlinfo.bfs.de/ODL/EN/home/home_node.html" },
  },
  stuk_fmi: {
    de: { name: "STUK", url: "https://stuk.fi/en/radiation-today" },
    en: { name: "STUK", url: "https://stuk.fi/en/radiation-today" },
  },
  health_canada_fps: {
    de: { name: "Health Canada", url: HC },
    en: { name: "Health Canada", url: HC },
  },
  epa_radnet: {
    de: { name: "EPA RadNet", url: "https://www.epa.gov/radnet" },
    en: { name: "EPA RadNet", url: "https://www.epa.gov/radnet" },
  },
  tw_aec_gammamonitor: {
    de: { name: "Nuclear Safety Commission", url: "https://www.nusc.gov.tw/english/" },
    en: { name: "Nuclear Safety Commission", url: "https://www.nusc.gov.tw/english/" },
  },
};

/** Text with [Text](Adresse) as elements. */
export function mitLinks(text: string) {
  return text.split(/(\[[^\]]+\]\([^)]+\))/).map((teil, i) => {
    const m = /^\[([^\]]+)\]\(([^)]+)\)$/.exec(teil);
    return m ? <a key={i} href={m[2]} target="_blank" rel="noopener noreferrer">{m[1]}</a> : teil;
  });
}
