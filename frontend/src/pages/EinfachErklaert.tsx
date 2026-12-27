/**
 * Learning section (/radiation-levels-explained, /de/strahlungswerte-erklaert).
 *
 * Eight factual topic modules with their own SVG illustrations and three
 * accessible comprehension games. All numbers and statements are based on
 * linked primary sources (BfS, ODLinfo, UNSCEAR 2024 Vol. II, STUK, StrlSchG).
 * Not a warning service, no scaremongering.
 */
import { useState } from "react";
import { Link } from "react-router-dom";
import { LernNav } from "../components/LernNav";
import { pfad } from "../seiten";
import { useI18n } from "../i18n";
import {
  EinheitenKetteGrafik,
  JahresdosisGrafik,
  SondeGrafik,
  SpektrumGrafik,
  WetterGrafik,
} from "../lernen/Grafiken";
import { AbschirmungsLabor, DosisSortierer, StrahlungsDetektiv } from "../lernen/Spiele";
import "../lernen/lernen.css";

const ABSCHNITTE = [
  { id: "strahlung", labelKey: "einfach.nav.strahlung" },
  { id: "arten", labelKey: "einfach.nav.arten" },
  { id: "einheiten", labelKey: "einfach.nav.einheiten" },
  { id: "jahresdosis", labelKey: "einfach.nav.jahresdosis" },
  { id: "wetter", labelKey: "einfach.nav.wetter" },
  { id: "vergleiche", labelKey: "einfach.nav.vergleiche" },
  { id: "stufen", labelKey: "einfach.nav.stufen" },
  { id: "sonden", labelKey: "einfach.nav.sonden" },
  { id: "detektiv", labelKey: "einfach.nav.detektiv" },
  { id: "faq", labelKey: "einfach.nav.faq" },
  { id: "glossar", labelKey: "einfach.nav.glossar" },
] as const;

// References retrieved on 2026-12-24.
const SKALEN_ANDERER = [
  { nameKey: "einfach.stufen.bfs", stufen: [0.08, 0.11, 0.14, 0.17, 0.2, 0.4, 0.6], url: "https://odlinfo.bfs.de/ODL/DE/home/home_node.html" },
  { nameKey: "einfach.stufen.stuk", stufen: [0.1, 0.2, 0.3, 0.4], url: "https://stuk.fi/en/radiation-today" },
  { nameKey: "einfach.stufen.saveecobot", stufen: [0.1, 0.2, 0.3, 0.5, 2], url: "https://www.saveecobot.com/" },
  { nameKey: "einfach.stufen.japan", stufen: [0.05, 0.1, 0.2, 0.4, 0.8, 1.6, 3.2, 6.4], url: "https://jciv.iidj.net/map/" },
];

const REGELN = [
  { key: "einfach.stufen.regel.de", linkKey: "einfach.stufen.regel.de.link", url: "https://www.gesetze-im-internet.de/strlschg/__80.html" },
  { key: "einfach.stufen.regel.jp", linkKey: "einfach.stufen.regel.jp.link", url: "https://josen.env.go.jp/en/decontamination/" },
  { key: "einfach.stufen.regel.bfs", linkKey: "einfach.stufen.regel.bfs.link", url: "https://odlinfo.bfs.de/ODL/DE/themen/was-ist-odl/was-ist-odl_node.html" },
];

// All primary source URLs verified by HTTP fetch on 2026-12-26.
const BFS_EINFUEHRUNG_DE = "https://www.bfs.de/DE/themen/ion/einfuehrung/einfuehrung_node.html";
const BFS_EINFUEHRUNG_EN = "https://www.bfs.de/EN/topics/ion/introduction/introduction_node.html";
const BFS_UMWELT = "https://www.bfs.de/DE/themen/ion/umwelt/einfuehrung/einfuehrung_node.html";
const BFS_RADON = "https://www.bfs.de/DE/themen/ion/umwelt/radon/einfuehrung/einfuehrung_node.html";
const BFS_FLUG = "https://www.bfs.de/DE/themen/ion/umwelt/luft/flug/flug_node.html";
const BFS_CT = "https://www.bfs.de/DE/themen/ion/anwendung-medizin/diagnostik/roentgen/roentgenpass.html";
const BFS_DOSIS = "https://odlinfo.bfs.de/ODL/DE/themen/was-ist-odl/strahlung-dosis/strahlung-dosis_node.html";
const BFS_INTERPRETATION = "https://odlinfo.bfs.de/ODL/DE/themen/wie-wird-gemessen/interpretation/interpretation_node.html";
const BFS_EINFLUSS = "https://odlinfo.bfs.de/ODL/DE/themen/was-ist-odl/einflussfaktoren/einflussfaktoren_node.html";
const BFS_BERECHNUNG = "https://odlinfo.bfs.de/ODL/DE/themen/wie-wird-gemessen/berechnung/berechnung_node.html";
const BFS_SONDE = "https://odlinfo.bfs.de/ODL/DE/themen/wie-wird-gemessen/odl-sonde/odl-sonde_node.html";
const UNSCEAR_2024 = "https://www.unscear.org/unscear/en/publications/2024_2.html";

const VERGLEICHE = [
  { id: "tag", url: BFS_DOSIS },
  { id: "rom", url: BFS_FLUG },
  { id: "ny", url: BFS_FLUG },
  { id: "kopf", url: BFS_CT },
  { id: "jahr", url: BFS_UMWELT },
  { id: "bauch", url: BFS_CT },
];

const Quelle = ({ url, children }: { url: string; children: React.ReactNode }) => (
  <a href={url} target="_blank" rel="noopener noreferrer">{children}</a>
);

const GLOSSAR = [
  { begriff: "µSv/h", key: "einfach.glossar.usvh" },
  { begriff: "Bq (Becquerel)", key: "einfach.glossar.bq" },
  { begriff: "Gy (Gray)", key: "einfach.glossar.gy" },
  { begriff: "Sv (Sievert)", key: "einfach.glossar.sv" },
  { begriff: "CPM", key: "einfach.glossar.cpm" },
  { begriff: "einfach.glossar.odl.begriff", key: "einfach.glossar.odl" },
  { begriff: "einfach.glossar.radon.begriff", key: "einfach.glossar.radon" },
  { begriff: "einfach.glossar.basislinie.begriff", key: "einfach.glossar.basislinie" },
  { begriff: "einfach.glossar.hintergrund.begriff", key: "einfach.glossar.hintergrund" },
] as const;

export function EinfachErklaert() {
  const [offen, setOffen] = useState<number | null>(0);
  const { t, locale } = useI18n();
  const bfsIntro = locale === "en" ? BFS_EINFUEHRUNG_EN : BFS_EINFUEHRUNG_DE;

  return (
    <div className="seite">
      <div className="docs-layout">
        <aside className="docs-sidebar">
          <span className="docs-sidebar-titel">{t("seite.abschnitte")}</span>
          <nav aria-label={t("seite.abschnitte")}>
            <ul className="lern-anker">
              {ABSCHNITTE.map((a, idx) => (
                <li key={a.id}>
                  <a href={`#${a.id}`}>
                    <span className="lern-anker-nr">{String(idx + 1).padStart(2, "0")}</span>
                    <span>{t(a.labelKey)}</span>
                  </a>
                </li>
              ))}
            </ul>
          </nav>
        </aside>

        <div className="docs-inhalt">
          <LernNav />
          <h1>{t("einfach.titel")}</h1>
          <p className="seite-intro">{t("einfach.intro")}</p>
          <p className="ungeprueft">{t("seite.ungeprueft")}</p>

          {/* Module 1: What is ionizing radiation? */}
          <section className="lern-karte" aria-labelledby="strahlung-titel">
            <div id="strahlung" className="lern-modul-kopf">
              <span className="nummer-badge">01</span>
              <h2 id="strahlung-titel">{t("einfach.strahlung.titel")}</h2>
            </div>
        <p>{t("einfach.strahlung.intro")}</p>
        <ul>
          <li>{t("einfach.strahlung.licht")}</li>
          <li>{t("einfach.strahlung.radio")}</li>
          <li>{t("einfach.strahlung.strahlung")}</li>
        </ul>
        <p>{t("einfach.strahlung.ionisierend")}</p>
        <SpektrumGrafik />
        <p>
          {t("einfach.strahlung.text")} <Quelle url={bfsIntro}>BfS</Quelle> ·{" "}
          <Quelle url={BFS_DOSIS}>ODLinfo</Quelle>
        </p>
      </section>

      {/* Module 2: Alpha, beta, gamma & shielding */}
      <section className="lern-karte" aria-labelledby="arten-titel">
        <div id="arten" className="lern-modul-kopf">
          <span className="nummer-badge">02</span>
          <h2 id="arten-titel">{t("einfach.arten.titel")}</h2>
        </div>
        <p>{t("einfach.arten.intro")}</p>
        <ul>
          <li><strong>{t("einfach.arten.alpha.titel")}</strong> — {t("einfach.arten.alpha.text")}</li>
          <li><strong>{t("einfach.arten.beta.titel")}</strong> — {t("einfach.arten.beta.text")}</li>
          <li><strong>{t("einfach.arten.gamma.titel")}</strong> — {t("einfach.arten.gamma.text")}</li>
        </ul>
        <p className="lern-hinweis">
          {t("einfach.arten.innen_aussen")} <Quelle url={bfsIntro}>BfS</Quelle>
        </p>
      </section>

      {/* Module 3: Units untangled: Bq, Gy, Sv and CPM */}
      <section className="lern-karte" aria-labelledby="einheiten-titel">
        <div id="einheiten" className="lern-modul-kopf">
          <span className="nummer-badge">03</span>
          <h2 id="einheiten-titel">{t("einfach.einheiten.titel")}</h2>
        </div>
        <p>
          <strong>{t("einfach.usvh.stark")}</strong> — {t("einfach.usvh.text")}
        </p>
        <EinheitenKetteGrafik />
        <ul>
          <li><strong>Becquerel (Bq):</strong> {t("einfach.einheiten.bq")}</li>
          <li><strong>Gray (Gy):</strong> {t("einfach.einheiten.gy")}</li>
          <li><strong>Sievert (Sv / µSv):</strong> {t("einfach.einheiten.sv")}</li>
          <li><strong>CPM:</strong> {t("einfach.einheiten.cpm")}</li>
        </ul>
        <p>
          {t("einfach.usvh.typisch")}{" "}
          <Quelle url="https://odlinfo.bfs.de/ODL/DE/home/home_node.html">{t("einfach.usvh.typisch.link")}</Quelle>.{" "}
          {t("einfach.usvh.bfs2025")} <Quelle url={BFS_BERECHNUNG}>BfS</Quelle> ·{" "}
          <Quelle url={BFS_DOSIS}>ODLinfo</Quelle>
        </p>
      </section>

      {/* Module 4: Where does the natural annual dose come from? */}
      <section className="lern-karte" aria-labelledby="jahresdosis-titel">
        <div id="jahresdosis" className="lern-modul-kopf">
          <span className="nummer-badge">04</span>
          <h2 id="jahresdosis-titel">{t("einfach.jahresdosis.titel")}</h2>
        </div>
        <p>{t("einfach.jahresdosis.intro")}</p>
        <JahresdosisGrafik />
        <ul>
          <li>{t("einfach.jahresdosis.radon")} <Quelle url={BFS_RADON}>BfS Radon</Quelle></li>
          <li>{t("einfach.jahresdosis.boden")}</li>
          <li>{t("einfach.jahresdosis.kosmos")} <Quelle url={BFS_FLUG}>BfS</Quelle></li>
          <li>{t("einfach.jahresdosis.nahrung")}</li>
        </ul>
        <p>
          {t("einfach.jahresdosis.vergleich")}{" "}
          <Quelle url={BFS_UMWELT}>BfS</Quelle> ·{" "}
          <Quelle url={UNSCEAR_2024}>UNSCEAR 2024 Vol. II</Quelle>
        </p>
      </section>

      {/* Module 5: Why do readings fluctuate at one location? */}
      <section className="lern-karte" aria-labelledby="wetter-titel">
        <div id="wetter" className="lern-modul-kopf">
          <span className="nummer-badge">05</span>
          <h2 id="wetter-titel">{t("einfach.wetter.titel")}</h2>
        </div>
        <WetterGrafik />
        <p>{t("einfach.wetter.1")}</p>
        <p>{t("einfach.wetter.2")}</p>
        <p>{t("einfach.wetter.geologie")}</p>
        <p>
          <Quelle url={BFS_EINFLUSS}>{t("einfach.wetter.link")}</Quelle> ·{" "}
          <Quelle url={BFS_INTERPRETATION}>{t("einfach.wetter.interpretation.link")}</Quelle> ·{" "}
          <Quelle url={BFS_FLUG}>{t("einfach.wetter.flug.link")}</Quelle>
        </p>
      </section>

      {/* Module 6: Dose rate vs. total dose & everyday comparisons */}
      <section className="lern-karte" aria-labelledby="vergleiche-titel">
        <div id="vergleiche" className="lern-modul-kopf">
          <span className="nummer-badge">06</span>
          <h2 id="vergleiche-titel">{t("einfach.vergleiche.titel")}</h2>
        </div>
        <p className="lern-hinweis" style={{ marginTop: 0, marginBottom: "0.85rem" }}>
          <strong>{t("einfach.tacho.titel")}</strong> {t("einfach.tacho.text")}
        </p>
        <p>{t("einfach.vergleiche.intro")}</p>
        <div className="tabelle-scroll" role="region" tabIndex={0} aria-label={t("einfach.vergleiche.intro")}>
          <table className="lern-tabelle">
            <thead>
              <tr>
                <th scope="col">{t("einfach.vergleiche.spalte.was")}</th>
                <th scope="col">{t("einfach.vergleiche.spalte.dosis")}</th>
                <th scope="col">{t("einfach.vergleiche.spalte.quelle")}</th>
              </tr>
            </thead>
            <tbody>
              {VERGLEICHE.map((v) => (
                <tr key={v.id}>
                  <td>{t(`einfach.vergleich.${v.id}` as never)}</td>
                  <td>{t(`einfach.vergleich.${v.id}.wert` as never)}</td>
                  <td><Quelle url={v.url}>BfS</Quelle></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p>{t("einfach.vergleiche.hinweis")}</p>
        <p>
          {t("einfach.vergleiche.text")} <Quelle url={BFS_INTERPRETATION}>BfS</Quelle>
        </p>
      </section>

      {/* Module 7: Color scales & authority levels */}
      <section className="lern-karte" aria-labelledby="stufen-titel">
        <div id="stufen" className="lern-modul-kopf">
          <span className="nummer-badge">07</span>
          <h2 id="stufen-titel">{t("einfach.stufen.titel")}</h2>
        </div>
        <p>{t("einfach.stufen.intro")}</p>
        <div className="tabelle-scroll" role="region" tabIndex={0} aria-label={t("einfach.stufen.intro")}>
          <table className="lern-tabelle">
            <thead>
              <tr>
                <th scope="col">{t("einfach.stufen.spalte.karte")}</th>
                <th scope="col">{t("einfach.stufen.spalte.grenzen")}</th>
              </tr>
            </thead>
            <tbody>
              {SKALEN_ANDERER.map((s) => (
                <tr key={s.nameKey}>
                  <td><Quelle url={s.url}>{t(s.nameKey as never)}</Quelle></td>
                  <td>{s.stufen.map((x) => x.toLocaleString(locale)).join(" · ")}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <h3>{t("einfach.stufen.regeln.titel")}</h3>
        <ul>
          {REGELN.map((r) => (
            <li key={r.key}>
              {t(r.key as never)} <Quelle url={r.url}>{t(r.linkKey as never)}</Quelle>
            </li>
          ))}
        </ul>
        <p>{t("einfach.stufen.regeln.text")}</p>
        <h3>{t("einfach.stufen.wir.titel")}</h3>
        <p>{t("einfach.stufen.wir.1")}</p>
        <p>{t("einfach.stufen.wir.2")}</p>
        <p>
          {t("einfach.stufen.wir.3")}{" "}
          <Link to={`${pfad("methodik", locale)}#kartenfarben`}>{t("karte.farben")}</Link>
        </p>
      </section>

      {/* Module 8: How do the probes outside measure? */}
      <section className="lern-karte" aria-labelledby="sonden-titel">
        <div id="sonden" className="lern-modul-kopf">
          <span className="nummer-badge">08</span>
          <h2 id="sonden-titel">{t("einfach.sonden.titel")}</h2>
        </div>
        <p>{t("einfach.sonden.intro")}</p>
        <SondeGrafik />
        <ul>
          <li>{t("einfach.sonden.1")}</li>
          <li>{t("einfach.sonden.2")}</li>
          <li>{t("einfach.sonden.3")}</li>
        </ul>
        <p>
          <Quelle url={BFS_SONDE}>{t("einfach.sonden.link")}</Quelle> ·{" "}
          <Quelle url={BFS_EINFLUSS}>{t("einfach.wetter.link")}</Quelle>
        </p>
      </section>

      {/* Test your knowledge: all three interactive comprehension games together */}
      <section className="lern-karte" aria-labelledby="detektiv-bereich-titel">
        <div id="detektiv" className="lern-modul-kopf">
          <span className="nummer-badge">09</span>
          <h2 id="detektiv-bereich-titel">{t("einfach.detektiv.titel")}</h2>
        </div>
        <p>{t("einfach.detektiv.intro")}</p>
        <AbschirmungsLabor />
        <DosisSortierer />
        <StrahlungsDetektiv />
      </section>

      {/* FAQ */}
      <section className="lern-karte" aria-labelledby="faq-titel">
        <div id="faq" className="lern-modul-kopf">
          <span className="nummer-badge">10</span>
          <h2 id="faq-titel">{t("einfach.faq.titel")}</h2>
        </div>
        <ul style={{ listStyle: "none", padding: 0, margin: 0 }}>
          <li style={{ borderBottom: "1px solid var(--rand)" }}>
            <h3 style={{ margin: 0, fontSize: "1rem" }}>
              <button
                id="faq-button-0"
                type="button"
                aria-expanded={offen === 0}
                aria-controls="faq-panel-0"
                onClick={() => setOffen(offen === 0 ? null : 0)}
                style={{
                  width: "100%",
                  textAlign: "left",
                  background: "none",
                  border: "none",
                  padding: "0.75rem 0",
                  cursor: "pointer",
                  color: "var(--text)",
                  font: "inherit",
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                }}
              >
                <span>{t("einfach.faq.1.frage")}</span>
                <span aria-hidden="true">{offen === 0 ? "▾" : "▸"}</span>
              </button>
            </h3>
            <div hidden={offen !== 0} id="faq-panel-0" role="region" aria-labelledby="faq-button-0" style={{ padding: "0.5rem 0 0.75rem" }}>
              {t("einfach.faq.1.antwort")}
            </div>
          </li>
          <li style={{ borderBottom: "1px solid var(--rand)" }}>
            <h3 style={{ margin: 0, fontSize: "1rem" }}>
              <button
                id="faq-button-1"
                type="button"
                aria-expanded={offen === 1}
                aria-controls="faq-panel-1"
                onClick={() => setOffen(offen === 1 ? null : 1)}
                style={{
                  width: "100%",
                  textAlign: "left",
                  background: "none",
                  border: "none",
                  padding: "0.75rem 0",
                  cursor: "pointer",
                  color: "var(--text)",
                  font: "inherit",
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                }}
              >
                <span>{t("einfach.faq.2.frage")}</span>
                <span aria-hidden="true">{offen === 1 ? "▾" : "▸"}</span>
              </button>
            </h3>
            <div hidden={offen !== 1} id="faq-panel-1" role="region" aria-labelledby="faq-button-1" style={{ padding: "0.5rem 0 0.75rem" }}>
              {t("einfach.faq.2.pre")}
              <Link to={pfad("quellen", locale)}>{t("einfach.faq.2.link")}</Link>.
            </div>
          </li>
          <li style={{ borderBottom: "1px solid var(--rand)" }}>
            <h3 style={{ margin: 0, fontSize: "1rem" }}>
              <button
                id="faq-button-2"
                type="button"
                aria-expanded={offen === 2}
                aria-controls="faq-panel-2"
                onClick={() => setOffen(offen === 2 ? null : 2)}
                style={{
                  width: "100%",
                  textAlign: "left",
                  background: "none",
                  border: "none",
                  padding: "0.75rem 0",
                  cursor: "pointer",
                  color: "var(--text)",
                  font: "inherit",
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                }}
              >
                <span>{t("einfach.faq.3.frage")}</span>
                <span aria-hidden="true">{offen === 2 ? "▾" : "▸"}</span>
              </button>
            </h3>
            <div hidden={offen !== 2} id="faq-panel-2" role="region" aria-labelledby="faq-button-2" style={{ padding: "0.5rem 0 0.75rem" }}>
              {t("einfach.faq.3.pre")}
              <strong>{t("einfach.faq.3.kreis")}</strong>
              {t("einfach.faq.3.mitte")}
              <strong>{t("einfach.faq.3.raute")}</strong>
              {t("einfach.faq.3.post")}
              <Link to={pfad("karte", locale)}>{t("einfach.faq.3.link")}</Link>.
            </div>
          </li>
          <li style={{ borderBottom: "1px solid var(--rand)" }}>
            <h3 style={{ margin: 0, fontSize: "1rem" }}>
              <button
                id="faq-button-3"
                type="button"
                aria-expanded={offen === 3}
                aria-controls="faq-panel-3"
                onClick={() => setOffen(offen === 3 ? null : 3)}
                style={{
                  width: "100%",
                  textAlign: "left",
                  background: "none",
                  border: "none",
                  padding: "0.75rem 0",
                  cursor: "pointer",
                  color: "var(--text)",
                  font: "inherit",
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                }}
              >
                <span>{t("einfach.faq.4.frage")}</span>
                <span aria-hidden="true">{offen === 3 ? "▾" : "▸"}</span>
              </button>
            </h3>
            <div hidden={offen !== 3} id="faq-panel-3" role="region" aria-labelledby="faq-button-3" style={{ padding: "0.5rem 0 0.75rem" }}>
              {t("einfach.faq.4.pre")}
              <Link to={pfad("methodik", locale)}>{t("einfach.faq.4.link")}</Link>.
            </div>
          </li>
        </ul>
      </section>

      {/* Glossary */}
      <section className="lern-karte" aria-labelledby="glossar-titel">
        <div id="glossar" className="lern-modul-kopf">
          <span className="nummer-badge">11</span>
          <h2 id="glossar-titel">{t("einfach.glossar.titel")}</h2>
        </div>
        <dl className="daten-liste">
          {GLOSSAR.map((g) => (
            <div key={g.begriff} style={{ padding: "var(--space-2) 0", borderBottom: "1px solid var(--color-line)" }}>
              <dt style={{ marginTop: 0, textTransform: "none", letterSpacing: 0, color: "var(--color-ink)", fontFamily: "var(--font-sans)", fontWeight: 500 }}>
                {g.begriff.startsWith("einfach.") ? t(g.begriff as never) : g.begriff}
              </dt>
              <dd style={{ margin: "var(--space-1) 0 0", color: "var(--color-ink-muted)" }}>{t(g.key)}</dd>
            </div>
          ))}
        </dl>
      </section>
        </div>
      </div>
    </div>
  );
}
