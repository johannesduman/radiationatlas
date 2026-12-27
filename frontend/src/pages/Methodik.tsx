/**
 * Methodology (/radiation-levels-explained/methodology): how data is collected,
 * normalized and classified — in the same open docs layout as EinfachErklaert.
 */
import { useI18n } from "../i18n";
import { useAnker } from "../anker";
import { LernNav } from "../components/LernNav";
import "../lernen/lernen.css";

const ABSCHNITTE = [
  { id: "methodik", nr: "01", labelKey: "methodik.nav.methodik" },
  { id: "kartenfarben", nr: "02", labelKey: "methodik.nav.kartenfarben" },
] as const;

export function Methodik() {
  const { t } = useI18n();
  useAnker();

  return (
    <div className="seite">
      <div className="docs-layout">
        <aside className="docs-sidebar">
          <span className="docs-sidebar-titel">{t("seite.abschnitte")}</span>
          <nav aria-label={t("seite.abschnitte")}>
            <ul className="lern-anker">
              {ABSCHNITTE.map((a) => (
                <li key={a.id}>
                  <a href={`#${a.id}`}>
                    <span className="lern-anker-nr">{a.nr}</span>
                    <span>{t(a.labelKey)}</span>
                  </a>
                </li>
              ))}
            </ul>
          </nav>
        </aside>

        <div className="docs-inhalt">
          <LernNav />
          <h1>{t("methodik.titel")}</h1>
          <p className="ungeprueft">{t("seite.ungeprueft")}</p>

          {/* Methodology */}
          <section className="lern-karte" aria-labelledby="methodik-titel">
            <div id="methodik" className="lern-modul-kopf">
              <span className="nummer-badge">01</span>
              <h2 id="methodik-titel">{t("methodik.wie.titel")}</h2>
            </div>

            <h3>{t("methodik.datenerhebung.titel")}</h3>
            <ul>
              <li>{t("methodik.datenerhebung.1")}</li>
              <li>{t("methodik.datenerhebung.2")}</li>
              <li>{t("methodik.datenerhebung.3")}</li>
              <li>{t("methodik.datenerhebung.4")}</li>
            </ul>

            <h3>{t("methodik.normalisierung.titel")}</h3>
            <ul>
              <li>{t("methodik.normalisierung.1")}</li>
              <li>{t("methodik.normalisierung.2")}</li>
              <li>{t("methodik.normalisierung.4")}</li>
              <li>{t("methodik.normalisierung.5")}</li>
            </ul>

            <h3>{t("methodik.einstufung.titel")}</h3>
            <ul>
              <li>{t("methodik.einstufung.1")}</li>
              <li>{t("methodik.einstufung.2")}</li>
              <li>{t("methodik.einstufung.3")}</li>
              <li>{t("methodik.einstufung.4")}</li>
              <li>{t("methodik.einstufung.5")}</li>
              <li>{t("methodik.einstufung.6")}</li>
              <li>{t("methodik.einstufung.veraltet")}</li>
              <li>{t("methodik.einstufung.pruefung")}</li>
              <li>{t("methodik.einstufung.grenze")}</li>
            </ul>
            <p className="seite-meta" style={{ marginTop: "var(--space-3)" }}>
              {t("methodik.einstufung.note")}
            </p>

            <h3>{t("methodik.qs.titel")}</h3>
            <ul>
              <li>{t("methodik.qs.1")}</li>
            </ul>
          </section>

          {/* Map colors */}
          <section className="lern-karte" aria-labelledby="kartenfarben-titel">
            <div id="kartenfarben" className="lern-modul-kopf">
              <span className="nummer-badge">02</span>
              <h2 id="kartenfarben-titel">{t("methodik.farben.titel")}</h2>
            </div>
            <p>{t("methodik.farben.1")}</p>
            <p>{t("methodik.farben.2")}</p>
            <p>{t("methodik.farben.3")}</p>
            <p>{t("methodik.farben.4")}</p>
            <h3>{t("methodik.farben.sechseck.titel")}</h3>
            <p>{t("methodik.farben.sechseck")}</p>
            <h3>{t("methodik.farben.verlauf.titel")}</h3>
            <p>{t("methodik.farben.verlauf")}</p>
          </section>
        </div>
      </div>
    </div>
  );
}
