/**
 * Karten-Seite (/): Karte bis zum Rand, daneben die Stationen im Ausschnitt.
 *
 * Alle Stationen kommen in einem Abruf (/map/stations). Filtern, Zusammenfassen
 * und Sortieren passiert danach im Browser. Der 30-Tage-Verlauf wird erst
 * geladen, wenn man ihn startet.
 */
import { lazy, Suspense, useCallback, useDeferredValue, useEffect, useId, useMemo, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { getKarteStationen, getKarteVerlauf, getSources, karteJetzt } from "../api/client";
import type { Source } from "../api/types";
import { quelleFeld } from "../content/quellen";
import { pfad, SEITEN } from "../seiten";
import { useI18n } from "../i18n";
import {
  anzahlFilter,
  ersterTagMitDaten,
  FILTER_LEER,
  filtern,
  imAusschnitt,
  stationsName,
  sortieren,
  standAmTag,
  type Ausschnitt,
  type KartenFilter,
  type KartenStation,
  type KarteVerlauf,
  type Sortierung,
} from "../karte/daten";
import { Filter } from "../karte/Filter";
import type { KarteSteuerung } from "../karte/Karte";
import { Legende } from "../karte/Legende";
import { naechsteStation, zoomFuer, type Ort } from "../karte/orte";
import { Panel } from "../karte/Panel";
import { Startbild, startbildSteht } from "../karte/Startbild";
import type { Ansicht } from "../karte/skala";
import { anzeigeName, useStaedte } from "../karte/staedte";
import { DEFAULT_PUNKT_FORM, type PunktForm } from "../karte/stil";
import { Stationskarte } from "../karte/Stationskarte";
import { Stationsliste } from "../karte/Stationsliste";
import { Suche } from "../karte/Suche";
import { wellenziele } from "../karte/welle";
import { Zeitleiste } from "../karte/Zeitleiste";
import { useTheme } from "../theme";
import "../karte/karte.css";

// MapLibre ist groß. Getrennt geladen erscheinen Legende, Liste und Bedienung
// sofort; der Abruf startet schon hier und nicht erst beim Rendern.
const karteModul = import("../karte/Karte");
const Karte = lazy(() => karteModul.then((m) => ({ default: m.Karte })));

const ANSICHTEN: Ansicht[] = ["veraenderung", "messwert"];
const SORTIERUNGEN: Sortierung[] = ["abweichung", "wert", "name"];
const LEER: KartenStation[] = [];

export function KartenSeite() {
  const { modus } = useTheme();
  const { t, locale } = useI18n();
  const [suchParameter] = useSearchParams();
  const formParam = suchParameter.get("form");
  const punktForm: PunktForm = formParam === "punkt" ? "punkt" : formParam === "sechseck" ? "sechseck" : DEFAULT_PUNKT_FORM;
  const staedte = useStaedte();
  const filterId = useId();
  const steuerung = useRef<KarteSteuerung>(null);

  const [stationen, setStationen] = useState<KartenStation[] | null>(null);
  const [quellen, setQuellen] = useState<Source[]>([]);
  const [fehler, setFehler] = useState<"daten" | "webgl" | null>(null);
  const [ansicht, setAnsicht] = useState<Ansicht>("veraenderung");
  const [filter, setFilter] = useState<KartenFilter>(FILTER_LEER);
  const [filterOffen, setFilterOffen] = useState(false);
  const [sortierung, setSortierung] = useState<Sortierung>("name");
  const [auswahl, setAuswahl] = useState<number | null>(null);
  const [ausschnitt, setAusschnitt] = useState<Ausschnitt | null>(null);
  const [verlauf, setVerlauf] = useState<KarteVerlauf | null>(null);
  const [tag, setTag] = useState<number | null>(null);
  const [meldung, setMeldung] = useState<{ text: string; stationId?: number } | null>(null);
  // Solange das Startbild steht, bleibt die Karte leer: die Welle deckt die Sechsecke erst auf.
  const [gelandet, setGelandet] = useState(() => !startbildSteht());

  const laden = useCallback(() => {
    setFehler(null);
    getKarteStationen().then(setStationen, () => setFehler("daten"));
    // Ohne Quellenliste fehlen nur Namen und Länderfilter.
    getSources().then(setQuellen, () => {});
  }, []);
  useEffect(laden, [laden]);

  const benannt = useMemo(() => {
    if (!stationen) return null;
    if (!staedte) return stationen;
    return stationen.map((s) => {
      const name = anzeigeName(s, staedte, locale);
      return name === s.name ? s : { ...s, name };
    });
  }, [stationen, staedte, locale]);

  const filterSetzen = (neu: KartenFilter) => {
    setFilter(neu);
    // CPM gibt es nicht in der µSv/h-Ansicht: bei CPM-Filter auf Veränderung wechseln.
    if (neu.einheit === "cpm" && ansicht === "messwert") setAnsicht("veraenderung");
  };

  const gefiltert = useMemo(() => {
    if (!benannt) return LEER;
    const basis =
      tag === null || !verlauf
        ? filtern(benannt, quellen, filter, karteJetzt(benannt))
        : standAmTag(filtern(benannt, quellen, { ...filter, zeit: "30t" }, karteJetzt(benannt)), verlauf, tag);
    // In der Ansicht µSv/h werden reine CPM-Stationen (z. B. Safecast) ausgeblendet.
    return ansicht === "messwert" ? basis.filter((s) => !s.cpm) : basis;
  }, [benannt, quellen, filter, verlauf, tag, ansicht]);

  // Die Liste darf der Karte einen Moment hinterherlaufen.
  const listenDaten = useDeferredValue(gefiltert);
  const listenAusschnitt = useDeferredValue(ausschnitt);
  const imBlick = useMemo(
    () => sortieren(listenAusschnitt ? listenDaten.filter((s) => imAusschnitt(s, listenAusschnitt)) : listenDaten, sortierung),
    [listenDaten, listenAusschnitt, sortierung],
  );

  const vorhanden = useMemo(() => {
    const ids = new Set(stationen?.map((s) => s.source_id));
    return quellen.filter((q) => ids.has(q.id));
  }, [stationen, quellen]);
  const quelleKurz = useCallback(
    (id: string) => {
      const q = quellen.find((x) => x.id === id);
      return ((q ? (quelleFeld(q, "name", locale) ?? q.name) : id)).split(" — ")[0];
    },
    [quellen, locale],
  );
  const gewaehlt = useMemo(() => benannt?.find((s) => s.id === auswahl), [benannt, auswahl]);

  const ausListe = (id: number) => {
    setAuswahl(id);
    const s = benannt?.find((x) => x.id === id);
    if (s) steuerung.current?.zeige(s.lon, s.lat, 8);
  };

  const verlaufStarten = () => {
    setMeldung({ text: t("zeit.laden") });
    getKarteVerlauf().then(
      (v) => {
        setVerlauf(v);
        setTag(ersterTagMitDaten(v));
        setMeldung(null);
      },
      () => setMeldung({ text: t("zeit.fehler") }),
    );
  };

  /** Zum Ort springen und sagen, wie weit die nächste Station entfernt ist. */
  const ortZeigen = ({ lat, lon }: Pick<Ort, "lat" | "lon">) => {
    const n = naechsteStation({ lat, lon }, gefiltert);
    setAuswahl(null);
    steuerung.current?.standort(lon, lat, zoomFuer(n?.km));
    setMeldung(
      n
        ? {
            text: t("suche.naechste", {
              name: stationsName(n.station.name),
              km: n.km < 1 ? "< 1" : Math.round(n.km).toLocaleString(locale),
            }),
            stationId: n.station.id,
          }
        : null,
    );
  };

  const standort = () => {
    if (!navigator.geolocation) return setMeldung({ text: t("standort.nicht_verfuegbar") });
    setMeldung({ text: t("standort.sucht") });
    navigator.geolocation.getCurrentPosition(
      (p) => {
        ortZeigen({ lat: p.coords.latitude, lon: p.coords.longitude });
      },
      (e) => setMeldung({ text: t(e.code === e.PERMISSION_DENIED ? "standort.verweigert" : "standort.fehler") }),
      { timeout: 10000, maximumAge: 60000 },
    );
  };

  const nFilter = anzahlFilter(filter);
  const zahl = imBlick.length.toLocaleString(locale);

  return (
    <div className="kartenseite">
      {/* ausschnitt kommt mit dem load-Ereignis der Karte: dann ist sie gezeichnet. */}
      <Startbild
        geladen={fehler ? [true, true] : [stationen !== null, ausschnitt !== null]}
        ziele={() => {
          const p = steuerung.current?.projektion();
          return p ? wellenziele(gefiltert, ansicht, modus, p) : [];
        }}
        onGelandet={() => setGelandet(true)}
      />
      <div className="karte-flaeche">
        <Suspense fallback={null}>
          <Karte
            ref={steuerung}
            stationen={gelandet ? gefiltert : LEER}
            ansicht={ansicht}
            modus={modus}
            punktForm={punktForm}
            auswahl={auswahl}
            onAuswahl={setAuswahl}
            onAusschnitt={setAusschnitt}
            onFehler={() => setFehler("webgl")}
          />
        </Suspense>

        <div className="karte-oben">
          <Suche onOrt={ortZeigen} />
          <div className="ansicht-wahl" role="group" aria-label={t("ansicht.aria")}>
            {ANSICHTEN.map((a) => (
              <button key={a} type="button" aria-pressed={ansicht === a} onClick={() => setAnsicht(a)}>
                {t(`ansicht.${a}`)}
              </button>
            ))}
          </div>
        </div>

        <div className="karte-knoepfe">
          <button type="button" className="knopf-rund karte-zoom" onClick={() => steuerung.current?.zoomen(1)} aria-label={t("karte.zoom.rein")}>
            <svg viewBox="0 0 20 20" aria-hidden="true"><path d="M10 4v12M4 10h12" stroke="currentColor" strokeWidth="2" strokeLinecap="round" /></svg>
          </button>
          <button type="button" className="knopf-rund karte-zoom" onClick={() => steuerung.current?.zoomen(-1)} aria-label={t("karte.zoom.raus")}>
            <svg viewBox="0 0 20 20" aria-hidden="true"><path d="M4 10h12" stroke="currentColor" strokeWidth="2" strokeLinecap="round" /></svg>
          </button>
          <button type="button" className="knopf-rund" onClick={standort} aria-label={t("standort.knopf")} title={t("standort.knopf")}>
            <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
              <circle cx="10" cy="10" r="5" /><circle cx="10" cy="10" r="1.4" fill="currentColor" />
              <path d="M10 1.5V5M10 15v3.5M1.5 10H5M15 10h3.5" strokeLinecap="round" />
            </svg>
          </button>
        </div>

        <div className="karte-fuss">
          <Legende ansicht={ansicht} modus={modus} />
          {verlauf && tag !== null ? (
            <Zeitleiste verlauf={verlauf} tag={tag} anzahl={gefiltert.length} onTag={setTag} onEnde={() => setTag(null)} />
          ) : (
            <button type="button" className="knopf" onClick={verlaufStarten} disabled={!stationen}>
              <svg viewBox="0 0 20 20" aria-hidden="true"><path d="M6 4l10 6-10 6z" fill="currentColor" /></svg>
              {t("zeit.start")}
            </button>
          )}
        </div>

        <div className="karte-meldung" role="status">
          {!stationen && !fehler && <p>{t("karte.laden")}</p>}
          {meldung && (
            <p>
              {meldung.stationId !== undefined ? (
                <button
                  type="button"
                  className="meldung-link"
                  onClick={() => {
                    ausListe(meldung.stationId!);
                    setMeldung(null);
                  }}
                >
                  {meldung.text}
                </button>
              ) : (
                meldung.text
              )}{" "}
              <button type="button" className="knopf" onClick={() => setMeldung(null)}>{t("karte.meldung.ok")}</button>
            </p>
          )}
        </div>
        {fehler && (
          <div className="karte-fehler" role="alert">
            <p>{t(fehler === "webgl" ? "karte.fehler.webgl" : "karte.fehler")}</p>
            {fehler === "daten" && <button type="button" className="knopf" onClick={laden}>{t("karte.fehler.nochmal")}</button>}
          </div>
        )}

        {gewaehlt && (
          <Stationskarte
            station={gewaehlt}
            quelle={quellen.find((q) => q.id === gewaehlt.source_id)}
            modus={modus}
            tag={tag}
            onSchliessen={() => setAuswahl(null)}
          />
        )}
      </div>

      <Panel
        auswahl={auswahl}
        einleitung={
          <div className="karte-intro">
            <h1>{SEITEN.karte[locale].h1}</h1>
            <p>
              {SEITEN.karte[locale].intro} <Link to={pfad("einfach", locale)}>{t("karte.normal")}</Link>
            </p>
          </div>
        }
        titel={t(imBlick.length === 1 ? "panel.titel.eine" : "panel.titel", { n: zahl })}
        kopf={
          <>
            <div className="panel-zeile">
              <label>
                <span>{t("liste.sortieren")}</span>
                <select value={sortierung} onChange={(e) => setSortierung(e.target.value as Sortierung)}>
                  {SORTIERUNGEN.map((s) => <option key={s} value={s}>{t(`liste.sortieren.${s}`)}</option>)}
                </select>
              </label>
              <button type="button" className="knopf" aria-expanded={filterOffen} aria-controls={filterId} onClick={() => setFilterOffen(!filterOffen)}>
                {nFilter ? t("filter.knopf.aktiv", { n: nFilter }) : t("filter.knopf")}
              </button>
            </div>
            {filterOffen && (
              <Filter
                id={filterId}
                quellen={vorhanden}
                filter={filter}
                onFilter={filterSetzen}
              />
            )}
          </>
        }
      >
        <Stationsliste
          stationen={imBlick}
          ansicht={ansicht}
          modus={modus}
          auswahl={auswahl}
          quelleKurz={quelleKurz}
          onAuswahl={ausListe}
        />
        <p className="panel-fuss">
          {t("karte.kein_warndienst")}{" "}
          <span className="panel-fuss-links">
            <Link to={`${pfad("methodik", locale)}#kartenfarben`}>{t("karte.farben")}</Link>
          </span>
        </p>
      </Panel>
    </div>
  );
}
