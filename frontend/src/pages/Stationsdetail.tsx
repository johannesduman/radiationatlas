/**
 * Stationsdetail (/station/:id).
 *
 * Offene Seitenstruktur mit feinen 1px-Trennlinien statt verschachtelter Cards:
 * Kopfzeile → 4er-Kennzahlenband → 30-Tage-Verlauf → zweispaltige Quellen- & Lizenz-Sektion.
 * Deckt Loading, Success/Normal, Warning (> 50 µSv/h / Verlauf fehlt) und Error sauber ab.
 */
import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Ampel } from "../components/Ampel";
import { Messdiagramm } from "../components/Messdiagramm";
import { Amtlich } from "../components/Amtlich";
import { Fehlerzustand, Ladezustand, StatusHinweis } from "../components/Zustand";
import { mitLinks, quelleFeld, VERMERK } from "../content/quellen";
import {
  getKarteStation,
  getKarteVerlauf,
  getMeasurements,
  getSources,
  getStation,
  getStationBaseline,
  getStationClassification,
  ApiError,
} from "../api/client";
import {
  einstufungToSatz,
  formatWert,
  istSchraffiert,
} from "../einstufung";
import { pfad } from "../seiten";
import { useI18n } from "../i18n";
import { abweichung, formatAlter, formatMesswert, type KartenStation, type KarteVerlauf } from "../karte/daten";
import { anzeigeName, useStaedte } from "../karte/staedte";
import type {
  Baseline,
  Classification,
  Measurement,
  Source,
  Station,
} from "../api/types";

const GUELTIG = new Set<Measurement["qualitaetsflag"]>([
  "raw_ok",
  "converted_from_nSvh",
  "converted_from_nGyh",
  "cpm_relative",
]);

function neueste(messungen: Measurement[]): Measurement | null {
  return messungen
    .filter((m) => GUELTIG.has(m.qualitaetsflag))
    .reduce<Measurement | null>(
      (a, m) => (a === null || Date.parse(m.zeitstempel) > Date.parse(a.zeitstempel) ? m : a),
      null,
    );
}

interface DetailState {
  station: Station;
  baseline: Baseline;
  classification: Classification;
  aktuell: Measurement | null;
  karte: KartenStation | null;
  verlauf: KarteVerlauf | null;
  source: Source | null;
}

export function Stationsdetail() {
  const { id } = useParams();
  const { t, locale } = useI18n();
  const staedte = useStaedte();
  const stationId = Number(id);
  const gueltig = Number.isFinite(stationId) && stationId > 0;

  const [daten, setDaten] = useState<DetailState | null>(null);
  const [laden, setLaden] = useState(true);
  const [fehler, setFehler] = useState<{ text: string; code?: string } | null>(null);
  const [versuch, setVersuch] = useState(0);

  const erneut = useCallback(() => setVersuch((v) => v + 1), []);

  useEffect(() => {
    if (!gueltig) {
      setFehler({ text: t("detail.fehler.ungueltig", { id: id ?? "" }), code: "400" });
      setLaden(false);
      return;
    }
    let aktiv = true;
    setLaden(true);
    setFehler(null);

    Promise.all([
      getStation(stationId),
      getStationBaseline(stationId),
      getStationClassification(stationId),
      getMeasurements({ station_id: stationId }),
      getKarteVerlauf(stationId).catch(() => null),
      getSources(),
      getKarteStation(stationId),
    ])
      .then(([station, baseline, classification, messungen, verlauf, sources, karte]) => {
        if (!aktiv) return;
        const source = sources.find((s) => s.id === station.source_id) ?? null;
        setDaten({ station, baseline, classification, aktuell: neueste(messungen), karte, verlauf, source });
        setLaden(false);
      })
      .catch((err: unknown) => {
        if (!aktiv) return;
        if (err instanceof ApiError) {
          setFehler({
            text: err.status === 404 ? t("detail.fehler.nichtgefunden", { id: stationId }) : err.message,
            code: err.status ? String(err.status) : undefined,
          });
        } else {
          setFehler({ text: t("detail.fehler.laden") });
        }
        setLaden(false);
      });

    return () => {
      aktiv = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [gueltig, stationId, id, versuch]);

  if (laden) {
    return (
      <div className="seite">
        <Ladezustand text={t("detail.laden")} zeilen={4} />
      </div>
    );
  }

  if (fehler || !daten) {
    return (
      <div className="seite seite--schmal">
        <Fehlerzustand
          titel={t("detail.fehler.titel")}
          text={fehler?.text ?? t("detail.fehler.unbekannt")}
          code={fehler?.code}
          onErneut={gueltig ? erneut : undefined}
        />
      </div>
    );
  }

  const { station, baseline, classification, aktuell, karte, verlauf, source } = daten;
  const status = karte?.status ?? "veraltet";
  const einstufung = status === "aktuell" ? classification.einstufung : "keine_aussage";
  const satz =
    status === "pruefung"
      ? t("station.pruefung.text")
      : status === "veraltet" && aktuell
        ? t("station.veraltet")
        : einstufung === "normal" && karte && (abweichung(karte) ?? 0) < -30
          ? t("einstufung.satz.niedriger")
          : einstufungToSatz(einstufung);
  const schraffiert = istSchraffiert(aktuell, station);
  const diagrammModus = aktuell?.wert_usvh !== null && aktuell?.wert_usvh !== undefined ? "usvh" : "roh";
  const localeStr = locale === "en" ? "en-GB" : "de-DE";
  const zeit = status === "pruefung" ? karte!.zeit * 1000 : aktuell ? Date.parse(aktuell.zeitstempel) : null;

  const metaStuecke: string[] = [
    `${t("karte.popup.station")} #${station.id}`,
    `${t("detail.quelle.label")} ${station.source_id}`,
  ];
  if (station.station_typ) {
    const typKey =
      station.station_typ === "fest"
        ? "detail.typ.fest"
        : station.station_typ === "mobile"
          ? "detail.typ.mobil"
          : station.station_typ === "unbekannt"
            ? "detail.typ.unbekannt"
            : null;
    metaStuecke.push(typKey ? t(typKey) : station.station_typ);
  }
  if (station.bestaetigt === false) metaStuecke.push(t("detail.meta.unbestaetigt"));
  if (station.source_id === "epa_radnet") metaStuecke.push(t("detail.meta.ortsmittelpunkt"));
  metaStuecke.push(`${station.lat.toFixed(3)}, ${station.lon.toFixed(3)}`);
  if (station.hoehe !== null) metaStuecke.push(t("detail.meta.hoehe", { n: station.hoehe }));

  return (
    <div className="seite stationsdetail">
      <div className="seite-band">
        <p style={{ marginBottom: "var(--space-3)" }}>
          <Link to={pfad("karte", locale)}>{t("detail.zurueck")}</Link>
        </p>
        <h1>{anzeigeName(station, staedte, locale)}</h1>
        <p className="seite-meta">{metaStuecke.join(" · ")}</p>
      </div>

      {/* Offenes Kennzahlenband mit vertikalen 1px-Linien */}
      <div className="kpi-streifen">
        {/* .card bleibt für Kompatibilität mit Tests; optisch eine offene Zelle. */}
        <div className="kpi-zelle card">
          <span className="kpi-label">{t("detail.aktueller")}</span>
          <p className="kpi-wert einheit">
            {status === "pruefung" && karte && karte.wert !== null
              ? formatMesswert(karte, locale)
              : status === "pruefung"
                ? t("station.pruefung")
                : aktuell
                  ? formatWert(aktuell.rohwert, aktuell.roheinheit, aktuell.wert_usvh)
                  : "—"}
          </p>
          {status === "pruefung" && (
            <p className="detail-warnung kpi-sub">{t("station.pruefung")}</p>
          )}
          <p className="kpi-sub">
            {zeit === null
              ? t("detail.kein_wert")
              : `${t("detail.stand", { datum: new Date(zeit).toLocaleString(localeStr) })} (${formatAlter(zeit / 1000, Date.now(), locale)})`}
            {zeit === null ? "" : ` · ${t("station.vorlaeufig")}`}
            {schraffiert ? ` · ${t("detail.schraffiert")}` : ""}
          </p>
          {station.source_id === "health_canada_fps" && (
            <p className="kpi-sub">{t("station.kanada")}</p>
          )}
        </div>

        <div className="kpi-zelle">
          <span className="kpi-label">{t("detail.kpi.einordnung")}</span>
          <div style={{ display: "flex", alignItems: "center", gap: "var(--space-3)", marginTop: "var(--space-1)" }}>
            <Ampel einstufung={einstufung} groesse={32} />
            <span className="kpi-wert kpi-wert--kompakt">{satz}</span>
          </div>
        </div>

        <div className="kpi-zelle">
          <span className="kpi-label">{t("detail.kpi.amtlich")}</span>
          <p className="kpi-wert kpi-wert--kompakt" style={{ marginTop: "var(--space-1)" }}>
            <Amtlich quelle={station.source_id} />
          </p>
        </div>
      </div>

      {status === "pruefung" && (
        <StatusHinweis typ="warning" titel={t("station.pruefung")} rolle="status">
          <p>{t("station.pruefung.text")}</p>
        </StatusHinweis>
      )}

      {/* 30-Tage-Verlauf direkt auf der offenen Fläche */}
      {aktuell && (
        <section className="seite-band" aria-labelledby="verlauf-titel">
          <h2 id="verlauf-titel">{t("detail.diagramm.titel")}</h2>
          {verlauf ? (
            <Messdiagramm
              reihe={verlauf.werte[station.id] ?? []}
              start={verlauf.start}
              aktuell={{ wert: aktuell.wert_usvh ?? aktuell.rohwert, zeitstempel: aktuell.zeitstempel }}
              baseline={baseline}
              modus={diagrammModus}
            />
          ) : (
            <StatusHinweis typ="warning" rolle="status">
              <p>{t("station.verlauf.fehler")}</p>
            </StatusHinweis>
          )}
        </section>
      )}

      {/* Quelle / Lizenz / Attribution zweispaltig mit feiner Trennlinie */}
      <section className="seite-band" aria-labelledby="quelle-titel">
        <h2 id="quelle-titel">{t("detail.quelle.titel")}</h2>
        {source ? (
          <div className="daten-spalten">
            <div className="daten-spalte">
              <dl className="daten-liste">
                <dt>{t("detail.quelle.label")}</dt>
                <dd>{quelleFeld(source, "name", locale) ?? source.name}</dd>
                {(quelleFeld(source, "betreiber", locale) ?? source.betreiber) && (
                  <>
                    <dt>{t("detail.quelle.betreiber")}</dt>
                    <dd>{quelleFeld(source, "betreiber", locale) ?? source.betreiber}</dd>
                  </>
                )}
                {(quelleFeld(source, "lizenz", locale) ?? source.lizenz) && (
                  <>
                    <dt>{t("detail.quelle.lizenz")}</dt>
                    <dd>
                      {quelleFeld(source, "lizenz", locale) ?? source.lizenz}
                      {source.lizenz_url && (
                        <>
                          {" — "}
                          <a href={source.lizenz_url} target="_blank" rel="noopener noreferrer">
                            {t("detail.quelle.lizenztext")}
                          </a>
                        </>
                      )}
                    </dd>
                  </>
                )}
              </dl>
            </div>
            <div className="daten-spalte">
              <dl className="daten-liste">
                {(VERMERK[source.id] || source.attribution) && (
                  <>
                    <dt>{t("detail.quelle.attribution")}</dt>
                    <dd>
                      {VERMERK[source.id] ? mitLinks(VERMERK[source.id][locale]) : source.attribution}{" "}
                      <Link to={`${pfad("quellen", locale)}#bearbeitung`}>{t("station.bearbeitung")}</Link>
                    </dd>
                  </>
                )}
                <dt>{t("detail.quelle.original")}</dt>
                <dd>
                  <a href={source.endpoint} target="_blank" rel="noopener noreferrer">
                    {t("detail.quelle.endpoint")}
                  </a>
                  <p className="kpi-sub">{t("detail.quelle.endpoint.hinweis")}</p>
                </dd>
              </dl>
            </div>
          </div>
        ) : (
          <p className="seite-meta">{t("detail.quelle.keine", { id: station.source_id })}</p>
        )}
      </section>
    </div>
  );
}
