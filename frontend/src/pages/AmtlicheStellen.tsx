/**
 * Official authorities (/official-sources, /de/amtliche-stellen).
 * Only verified links, for the date see amtlich.geprueft.
 */
import { useI18n } from "../i18n";

interface Stelle {
  land: string;
  messen: { name: string; url: string }[];
  warnen: { name: string; url: string }[];
}

const STELLEN: Record<"de" | "en", Stelle[]> = {
  de: [{"land": "Deutschland", "messen": [{"name": "BfS ODL-Info", "url": "https://odlinfo.bfs.de/ODL/DE/home/home_node.html"}, {"name": "Was im Ereignisfall geschieht", "url": "https://odlinfo.bfs.de/ODL/DE/themen/was-ist-odl/ereignis/ereignis_node.html"}], "warnen": [{"name": "Warnungen des Bundes", "url": "https://warnung.bund.de/"}, {"name": "BBK: Warnung und Vorsorge", "url": "https://www.bbk.bund.de/DE/Warnung-Vorsorge/warnung-vorsorge_node.html"}]}, {"land": "Finnland", "messen": [{"name": "STUK: Radiation today", "url": "https://stuk.fi/en/radiation-today"}], "warnen": []}, {"land": "Kanada", "messen": [{"name": "Health Canada", "url": "https://open.canada.ca/data/en/dataset/f0d1c3a9-cf78-4b07-af55-9e8d4303449e"}], "warnen": [{"name": "Public Safety Canada", "url": "https://www.publicsafety.gc.ca/index-en.aspx"}]}, {"land": "Taiwan", "messen": [{"name": "Nuclear Safety Commission", "url": "https://www.nusc.gov.tw/english/"}, {"name": "Real-time information", "url": "https://www.nusc.gov.tw/english/category/Environmental-Radiation-Monitoring/Real-time-Information-45.html"}], "warnen": [{"name": "National Fire Agency", "url": "https://www.nfa.gov.tw/eng/"}]}, {"land": "USA", "messen": [{"name": "EPA RadNet", "url": "https://www.epa.gov/radnet"}, {"name": "Near-real-time data", "url": "https://www.epa.gov/radnet/radnet-near-real-time-air-data"}], "warnen": [{"name": "Ready.gov: Radiation", "url": "https://www.ready.gov/radiation"}]}],
  en: [{"land": "Germany", "messen": [{"name": "BfS ODL-Info", "url": "https://odlinfo.bfs.de/ODL/EN/home/home_node.html"}, {"name": "What happens in an incident", "url": "https://odlinfo.bfs.de/ODL/EN/topics/definition/incident/incident_node.html"}], "warnen": [{"name": "Federal warnings", "url": "https://warnung.bund.de/"}, {"name": "BBK: warning and preparedness (German)", "url": "https://www.bbk.bund.de/DE/Warnung-Vorsorge/warnung-vorsorge_node.html"}]}, {"land": "Finland", "messen": [{"name": "STUK: Radiation today", "url": "https://stuk.fi/en/radiation-today"}], "warnen": []}, {"land": "Canada", "messen": [{"name": "Health Canada", "url": "https://open.canada.ca/data/en/dataset/f0d1c3a9-cf78-4b07-af55-9e8d4303449e"}], "warnen": [{"name": "Public Safety Canada", "url": "https://www.publicsafety.gc.ca/index-en.aspx"}]}, {"land": "Taiwan", "messen": [{"name": "Nuclear Safety Commission", "url": "https://www.nusc.gov.tw/english/"}, {"name": "Real-time information", "url": "https://www.nusc.gov.tw/english/category/Environmental-Radiation-Monitoring/Real-time-Information-45.html"}], "warnen": [{"name": "National Fire Agency", "url": "https://www.nfa.gov.tw/eng/"}]}, {"land": "USA", "messen": [{"name": "EPA RadNet", "url": "https://www.epa.gov/radnet"}, {"name": "Near-real-time data", "url": "https://www.epa.gov/radnet/radnet-near-real-time-air-data"}], "warnen": [{"name": "Ready.gov: Radiation", "url": "https://www.ready.gov/radiation"}]}],
};

const liste = (links: Stelle["messen"]) =>
  links.map((l) => (
    <div key={l.url}>
      <a href={l.url} target="_blank" rel="noopener noreferrer">{l.name}</a>
    </div>
  ));

export function AmtlicheStellen() {
  const { t, locale } = useI18n();
  return (
    <div className="seite">
      <h1>{t("fuss.amtlich")}</h1>
      <p>{t("amtlich.intro")}</p>
      <div className="tabelle-scroll" role="region" tabIndex={0} aria-label={t("fuss.amtlich")}>
        <table>
          <thead>
            <tr>
              <th scope="col">{t("quellen.spalte.land")}</th>
              <th scope="col">{t("amtlich.messen")}</th>
              <th scope="col">{t("amtlich.warnen")}</th>
            </tr>
          </thead>
          <tbody>
            {STELLEN[locale].map((s) => (
              <tr key={s.land}>
                <th scope="row">{s.land}</th>
                <td>{liste(s.messen)}</td>
                <td>{liste(s.warnen)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p>{t("amtlich.fehlt")}</p>
      <p>{t("amtlich.geprueft")}</p>
    </div>
  );
}
