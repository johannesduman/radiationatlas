/**
 * Sources & licenses (/sources, /de/quellen) — open structure with 1px dividers,
 * KPI band, loading/error states and a single petrol action button.
 */
import { useCallback, useEffect, useState } from "react";
import { getSources } from "../api/client";
import { BETREIBER } from "../betreiber";
import { useI18n } from "../i18n";
import { mitLinks, quelleFeld, VERMERK } from "../content/quellen";
import { useAnker } from "../anker";
import { Ladezustand, StatusHinweis } from "../components/Zustand";
import type { Source } from "../api/types";

export function Quellen() {
  const { t, locale } = useI18n();
  const [sources, setSources] = useState<Source[]>([]);
  const [laden, setLaden] = useState(true);
  const [fehler, setFehler] = useState<string | null>(null);
  const [versuch, setVersuch] = useState(0);
  useAnker();

  const erneut = useCallback(() => setVersuch((v) => v + 1), []);

  useEffect(() => {
    let aktiv = true;
    setLaden(true);
    setFehler(null);
    (async () => {
      try {
        const srcs = await getSources();
        if (!aktiv) return;
        setSources(srcs);
      } catch (e) {
        if (aktiv) setFehler(e instanceof Error ? e.message : t("common.unbekannt"));
      } finally {
        if (aktiv) setLaden(false);
      }
    })();
    return () => {
      aktiv = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [versuch]);

  const alle = sources;
  const aktive = alle.filter((s) => s.status === "aktiv");
  const ungeprueft = alle.filter((s) => s.status === "ungeprueft");

  const letztePruefung = alle
    .map((s) => s.letzter_prueftermin)
    .filter((x): x is string => x !== null && x !== "")
    .sort()
    .at(-1);

  const fest = (
    <>
      <section className="seite-band">
        <div className="mitmachen-zeile">
          <div>
            <h2 style={{ marginTop: 0 }}>{t("quellen.mitmachen.titel")}</h2>
            <p>{t("quellen.mitmachen.text")}</p>
          </div>
          <a href={`mailto:${BETREIBER.email}`} className="aktion-btn aktion-btn--primaer">
            {t("quellen.mitmachen.mail")}
          </a>
        </div>
      </section>

      <section className="seite-band" id="bearbeitung">
        <h2>{t("quellen.bearbeitung.titel")}</h2>
        <p>{t("quellen.bearbeitung.intro")}</p>
        <ul>
          {[1, 2, 3, 4, 5].map((n) => <li key={n}>{t(`quellen.bearbeitung.${n}`)}</li>)}
        </ul>
        <p>{t("quellen.bearbeitung.vorlaeufig")}</p>
      </section>

      <section className="seite-band">
        <div className="daten-spalten">
          <div className="daten-spalte">
            <h2 style={{ marginTop: 0 }}>{t("quellen.orte.titel")}</h2>
            <p>
              {t("quellen.orte.text")}{" "}
              <a href="https://www.geonames.org/" target="_blank" rel="noopener noreferrer">GeoNames</a>,{" "}
              <a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noopener noreferrer">CC BY 4.0</a>
            </p>
          </div>
          <div className="daten-spalte">
            <h2 style={{ marginTop: 0 }}>{t("quellen.karte.titel")}</h2>
            <p>
              {t("quellen.karte.text")}{" "}
              <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener noreferrer">© OpenStreetMap contributors</a> (ODbL),{" "}
              {t("quellen.karte.kacheln")} <a href="https://protomaps.com" target="_blank" rel="noopener noreferrer">Protomaps</a>
            </p>
            <p style={{ marginBottom: 0 }}>
              <a href="/third-party-notices.txt">{t("quellen.karte.lizenzen")}</a>
            </p>
          </div>
        </div>
      </section>
    </>
  );

  if (laden || fehler) {
    return (
      <div className="seite">
        <div className="seite-band">
          <h1>{t("quellen.titel")}</h1>
          <p className="seite-intro">{t("quellen.intro")}</p>
          {fehler ? (
            <StatusHinweis typ="error">
              <p>{t("quellen.fehler", { fehler })}</p>
              <button type="button" className="aktion-btn" onClick={erneut}>
                {t("zustand.erneut")}
              </button>
            </StatusHinweis>
          ) : (
            <Ladezustand text={t("quellen.laden")} zeilen={4} />
          )}
        </div>
        {fest}
      </div>
    );
  }

  return (
    <div className="seite">
      <div className="seite-band">
        <h1>{t("quellen.titel")}</h1>
        <p className="seite-intro">{t("quellen.intro")}</p>
      </div>

      {/* Open key figure band */}
      <div className="kpi-streifen">
        <div className="kpi-zelle">
          <span className="kpi-label">{t("quellen.kpi.aktiv")}</span>
          <p className="kpi-wert">{aktive.length}</p>
        </div>
        <div className="kpi-zelle">
          <span className="kpi-label">{t("quellen.kpi.ungeprueft")}</span>
          <p className="kpi-wert">{ungeprueft.length}</p>
        </div>
        <div className="kpi-zelle">
          <span className="kpi-label">{t("quellen.kpi.abruf")}</span>
          <p className="kpi-wert kpi-wert--kompakt">{t("quellen.kpi.abruf.wert")}</p>
        </div>
      </div>

      {/* Active sources */}
      <section className="seite-band">
        <h2>{t("quellen.aktive.titel", { n: aktive.length })}</h2>
        <div className="tabelle-scroll" role="region" tabIndex={0} aria-label={t("quellen.aktive.aria")}>
          <table className="quellen-tabelle" aria-label={t("quellen.aktive.aria")}>
            <thead>
              <tr>
                <th scope="col">{t("quellen.spalte.land")}</th>
                <th scope="col">{t("quellen.spalte.quelle")}</th>
                <th scope="col">{t("quellen.spalte.betreiber")}</th>
                <th scope="col">{t("quellen.spalte.einheit")}</th>
                <th scope="col">{t("quellen.spalte.lizenz")}</th>
                <th scope="col">{t("quellen.spalte.attribution")}</th>
              </tr>
            </thead>
            <tbody>
              {aktive.map((src) => {
                const name = quelleFeld(src, "name", locale) ?? src.name.split(" (")[0];
                const betreiber = quelleFeld(src, "betreiber", locale) ?? "—";
                const einheit = quelleFeld(src, "einheit", locale) ?? "—";
                const lizenz = quelleFeld(src, "lizenz", locale);
                return (
                  <tr key={src.id}>
                    <th scope="row">{src.land === "weltweit" ? t("quellen.land.weltweit") : src.land}</th>
                    <td data-label={t("quellen.spalte.quelle")}>{name}</td>
                    <td data-label={t("quellen.spalte.betreiber")}>{betreiber}</td>
                    <td data-label={t("quellen.spalte.einheit")} className="zahl einheit">{einheit}</td>
                    <td data-label={t("quellen.spalte.lizenz")}>
                      {src.lizenz_url ? (
                        <a
                          href={src.lizenz_url}
                          target="_blank"
                          rel="noopener noreferrer"
                          aria-label={t("quellen.lizenz.aria", { name, lizenz: lizenz ?? t("quellen.lizenz.unbekannt") })}
                        >
                          {lizenz ?? "—"}
                        </a>
                      ) : (
                        lizenz ?? "—"
                      )}
                    </td>
                    <td data-label={t("quellen.spalte.attribution")}>{VERMERK[src.id] ? mitLinks(VERMERK[src.id][locale]) : (src.attribution ?? "—")}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        {aktive.some((s) => (s.einheit ?? "").toUpperCase().includes("CPM")) && (
          <StatusHinweis typ="warning" rolle="status">
            <p>
              <strong aria-label={t("quellen.cpm.aria")}>{t("quellen.cpm.label")}</strong>{" "}
              {t("quellen.cpm.text")}
            </p>
          </StatusHinweis>
        )}
      </section>

      {/* Unverified */}
      {ungeprueft.length > 0 && (
        <section className="seite-band">
          <h2>{t("quellen.ungeprueft.titel", { n: ungeprueft.length })}</h2>
          <p className="seite-meta" style={{ marginBottom: "var(--space-4)" }}>
            {t("quellen.ungeprueft.text")}
          </p>
          <div className="tabelle-scroll" role="region" tabIndex={0} aria-label={t("quellen.ungeprueft.aria")}>
            <table aria-label={t("quellen.ungeprueft.aria")}>
              <thead>
                <tr>
                  <th scope="col">{t("quellen.spalte.land")}</th>
                  <th scope="col">{t("quellen.spalte.quelle")}</th>
                  <th scope="col">{t("quellen.spalte.betreiber")}</th>
                </tr>
              </thead>
              <tbody>
                {ungeprueft.map((q) => (
                  <tr key={q.id}>
                    <th scope="row">{q.land === "weltweit" ? t("quellen.land.weltweit") : q.land}</th>
                    <td>{quelleFeld(q, "name", locale) ?? q.name}</td>
                    <td>{quelleFeld(q, "betreiber", locale) ?? "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {fest}

      <p className="seite-meta" style={{ marginTop: "var(--space-4)" }}>
        {t("quellen.pruefung")}{" "}
        {letztePruefung
          ? new Date(letztePruefung).toLocaleDateString(locale === "en" ? "en-GB" : "de-DE", {
              day: "2-digit",
              month: "2-digit",
              year: "numeric",
            })
          : "—"}
      </p>
    </div>
  );
}
