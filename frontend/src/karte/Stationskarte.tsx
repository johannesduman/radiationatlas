/** Kurzinfo zur gewählten Station, direkt auf der Karte. */
import { useEffect, useId, useRef, useState, type PointerEvent } from "react";
import { Link } from "react-router-dom";
import { getKarteVerlauf } from "../api/client";
import { Amtlich } from "../components/Amtlich";
import { LIZENZ_KURZ, quelleFeld } from "../content/quellen";
import type { Source } from "../api/types";
import { einstufungToLabel, type FarbModus } from "../einstufung";
import { pfad, stationPfad } from "../seiten";
import { useI18n } from "../i18n";
import {
  abweichung,
  formatAlter,
  formatMesswert,
  formatProzent,
  istAuffaellig,
  stationsName,
  type KartenStation,
  type KarteVerlauf,
} from "./daten";
import { skalaFarbe } from "./skala";
import { tagDatum } from "./Zeitleiste";

interface Props {
  /** Immer der aktuelle Stand, auch während der Verlauf abgespielt wird. */
  station: KartenStation;
  quelle: Source | undefined;
  modus: FarbModus;
  /** Tag der Zeitleiste, zur Markierung im Verlauf. */
  tag: number | null;
  onSchliessen: () => void;
}

export function Stationskarte({ station: s, quelle, modus, tag, onSchliessen }: Props) {
  const { t, locale } = useI18n();
  const titelId = useId();
  const titel = useRef<HTMLHeadingElement>(null);
  const [verlauf, setVerlauf] = useState<KarteVerlauf | "fehler" | null>(null);

  // Fokus in die Karte und beim Schließen zurück zum Auslöser.
  useEffect(() => {
    const vorher = document.activeElement as HTMLElement | null;
    return () => {
      if (vorher?.isConnected) vorher.focus({ preventScroll: true });
      // Am Handy ist die Liste dann zugeklappt und nicht fokussierbar.
      if (document.activeElement !== vorher) document.querySelector<HTMLElement>(".panel-umschalter")?.focus();
    };
  }, []);
  useEffect(() => {
    titel.current?.focus({ preventScroll: true });
    let aktiv = true;
    setVerlauf(null);
    getKarteVerlauf(s.id).then(
      (v) => aktiv && setVerlauf(v),
      () => aktiv && setVerlauf("fehler"),
    );
    return () => {
      aktiv = false;
    };
  }, [s.id]);

  const p = abweichung(s);
  const reihe = verlauf && verlauf !== "fehler" ? verlauf.werte[s.id] : undefined;
  return (
    <section
      className="stationskarte"
      role="dialog"
      aria-labelledby={titelId}
      onKeyDown={(e) => e.key === "Escape" && onSchliessen()}
    >
      <header>
        <h2 id={titelId} ref={titel} tabIndex={-1}>
          {stationsName(s.name)}
        </h2>
        <button type="button" className="knopf-rund" onClick={onSchliessen} aria-label={t("station.schliessen")}>
          <svg viewBox="0 0 20 20" aria-hidden="true">
            <path d="M5 5l10 10M15 5L5 15" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
          </svg>
        </button>
      </header>

      <div className="stationskarte-zahlen">
        {s.wert !== null && <p className="stationskarte-wert">{formatMesswert(s, locale)}</p>}
        {s.status === "pruefung" ? (
          <p className="stationskarte-warnung">
            <strong>{t("station.pruefung")}</strong>
            <br />
            {t("station.pruefung.text")}
          </p>
        ) : s.status === "veraltet" ? (
          <p>{t("station.veraltet")}</p>
        ) : p === null ? (
          <p>{t("station.kein_vergleich")}</p>
        ) : (
          <p>
            <span
              className="stationskarte-farbe"
              style={{ background: skalaFarbe("veraenderung", p, modus) ?? undefined }}
              aria-hidden="true"
            />
            <strong>{formatProzent(p, locale)}</strong> {t("station.gegenueber")}
            {istAuffaellig(s) && <> · {einstufungToLabel(s.einstufung)}</>}
          </p>
        )}
      </div>

      <div className="stationskarte-verlauf">
        {verlauf === "fehler" ? (
          <p role="alert">{t("station.verlauf.fehler")}</p>
        ) : !verlauf ? (
          <p role="status">{t("station.verlauf.laden")}</p>
        ) : !reihe ? (
          <p>{t("station.verlauf.leer")}</p>
        ) : (
          <Verlauf verlauf={verlauf} reihe={reihe} station={s} tag={tag} />
        )}
      </div>

      <p className="stationskarte-text">
        {t("station.gemessen", {
          zeit: new Intl.DateTimeFormat(locale, { dateStyle: "medium", timeStyle: "short" }).format(s.zeit * 1000),
        })}{" "}
        ({formatAlter(s.zeit, Date.now(), locale)}) · {t("station.vorlaeufig")}
        <br />
        {t("station.quelle")} <Link to={pfad("quellen", locale)}>{quelle ? (quelleFeld(quelle, "betreiber", locale) ?? quelleFeld(quelle, "name", locale) ?? quelle.name) : s.source_id}</Link>
        {LIZENZ_KURZ[s.source_id] && <> · {LIZENZ_KURZ[s.source_id]}</>} · {t("station.bearbeitet")} ·{" "}
        <Link to={`${pfad("quellen", locale)}#bearbeitung`}>{t("station.bearbeitung")}</Link>
      </p>
      <p className="stationskarte-text">{t(s.cpm ? "station.cpm" : "station.regen")}</p>
      {!s.bestaetigt && !s.cpm && <p className="stationskarte-text">{t("station.unbestaetigt")}</p>}
      {s.source_id === "health_canada_fps" && <p className="stationskarte-text">{t("station.kanada")}</p>}
      <p className="stationskarte-text"><Amtlich quelle={s.source_id} /></p>
      <Link className="knopf" to={stationPfad(s.id, locale)}>
        {t("station.details")}
      </Link>
    </section>
  );
}

const B = 300;
const H = 84;

/** Tagesmediane als Linie. Fehlende Tage unterbrechen sie. */
function Verlauf({ verlauf, reihe, station, tag }: { verlauf: KarteVerlauf; reihe: (number | null)[]; station: KartenStation; tag: number | null }) {
  const { t, locale } = useI18n();
  const [zeiger, setZeiger] = useState<number | null>(null);
  const werte = reihe.filter((w): w is number => w !== null);
  const mitte = station.median ?? werte[0];
  // Mindestens ±25 % um den Median: kleines Rauschen soll klein aussehen.
  const min = Math.min(...werte, mitte * 0.75);
  const max = Math.max(...werte, mitte * 1.25);
  const x = (i: number) => 4 + (i / (reihe.length - 1)) * (B - 8);
  const y = (w: number) => 4 + (1 - (w - min) / (max - min || 1)) * (H - 8);
  const pfad = reihe
    .map((w, i) => (w === null ? "" : `${i === 0 || reihe[i - 1] === null ? "M" : "L"}${x(i).toFixed(1)} ${y(w).toFixed(1)}`))
    .join("");
  const einzeln = reihe.flatMap((w, i) => (w !== null && (reihe[i - 1] ?? null) === null && (reihe[i + 1] ?? null) === null ? [i] : []));
  const markiert = zeiger ?? tag;
  const text = (w: number) => formatMesswert({ wert: w, cpm: station.cpm }, locale);
  const tagText = (i: number) =>
    `${tagDatum(verlauf, i, locale)}: ${reihe[i] === null ? t("station.verlauf.kein_wert") : text(reihe[i]!)}`;
  const bewegen = (e: PointerEvent<SVGSVGElement>) => {
    const r = e.currentTarget.getBoundingClientRect();
    setZeiger(Math.max(0, Math.min(reihe.length - 1, Math.round(((e.clientX - r.left) / r.width) * (reihe.length - 1)))));
  };
  return (
    <figure>
      <figcaption>
        <span>{t("station.verlauf.titel")}</span>
        <span>
          {markiert === null ? "" : tagText(markiert)}
        </span>
      </figcaption>
      <svg
        viewBox={`0 0 ${B} ${H}`}
        role="img"
        aria-label={t("station.verlauf.aria", { n: werte.length, min: text(Math.min(...werte)), max: text(Math.max(...werte)) })}
        onPointerMove={bewegen}
        onPointerDown={bewegen}
        onPointerLeave={() => setZeiger(null)}
      >
        {station.median !== null && <line className="median" x1={0} x2={B} y1={y(station.median)} y2={y(station.median)} />}
        <path d={pfad} />
        {einzeln.map((i) => (
          <circle key={i} cx={x(i)} cy={y(reihe[i]!)} r={2.5} />
        ))}
        {markiert !== null && <line className="zeiger" x1={x(markiert)} x2={x(markiert)} y1={0} y2={H} />}
        {markiert !== null && reihe[markiert] !== null && <circle cx={x(markiert)} cy={y(reihe[markiert]!)} r={4.5} />}
      </svg>
      {/* Unsichtbar über dem Bild: Tageswerte per Tastatur und Screenreader. */}
      <input
        type="range"
        min={0}
        max={reihe.length - 1}
        value={markiert ?? reihe.length - 1}
        aria-label={t("station.verlauf.regler")}
        aria-valuetext={tagText(markiert ?? reihe.length - 1)}
        onChange={(e) => setZeiger(Number(e.target.value))}
        onFocus={() => setZeiger(markiert ?? reihe.length - 1)}
        onBlur={() => setZeiger(null)}
      />
      <p className="verlauf-achse">
        <span>{tagDatum(verlauf, 0, locale)}</span>
        <span>{station.median !== null && t("station.verlauf.median", { wert: text(station.median) })}</span>
        <span>{t("station.verlauf.heute")}</span>
      </p>
    </figure>
  );
}
