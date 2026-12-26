/**
 * Liste der Stationen im Kartenausschnitt.
 *
 * Gerendert werden nur sichtbare Zeilen (feste Zeilenhöhe), damit auch 2000
 * Stationen flüssig bleiben. Tastatur: ein Tab-Stopp, Pfeile/Pos1/Ende bewegen.
 */
import { useEffect, useLayoutEffect, useRef, useState, type KeyboardEvent } from "react";
import type { FarbModus } from "../einstufung";
import { useI18n } from "../i18n";
import {
  abweichung,
  farbwert,
  formatMesswert,
  formatProzent,
  istAuffaellig,
  stationsName,
  type KartenStation,
} from "./daten";
import { skalaFarbe, type Ansicht } from "./skala";

export const ZEILE_PX = 56;
const PUFFER = 6;

interface Props {
  stationen: KartenStation[];
  ansicht: Ansicht;
  modus: FarbModus;
  auswahl: number | null;
  quelleKurz: (id: string) => string;
  onAuswahl: (id: number) => void;
}

export function Stationsliste({ stationen, ansicht, modus, auswahl, quelleKurz, onAuswahl }: Props) {
  const { t, locale } = useI18n();
  const rahmen = useRef<HTMLDivElement>(null);
  const [scroll, setScroll] = useState(0);
  const [hoehe, setHoehe] = useState(600);
  const [aktiv, setAktiv] = useState(0);
  const fokussieren = useRef(false);

  useLayoutEffect(() => {
    const el = rahmen.current!;
    const messen = () => setHoehe(el.clientHeight || 600);
    messen();
    const beobachter = new ResizeObserver(messen);
    beobachter.observe(el);
    return () => beobachter.disconnect();
  }, []);

  // In der Karte gewählte Station in der Liste sichtbar machen.
  useEffect(() => {
    const i = stationen.findIndex((s) => s.id === auswahl);
    if (i >= 0) sichtbar(i);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [auswahl]);

  function sichtbar(i: number) {
    setAktiv(i);
    const el = rahmen.current!;
    if (i * ZEILE_PX < el.scrollTop) el.scrollTop = i * ZEILE_PX;
    else if ((i + 1) * ZEILE_PX > el.scrollTop + el.clientHeight) el.scrollTop = (i + 1) * ZEILE_PX - el.clientHeight;
    setScroll(el.scrollTop);
  }

  const n = stationen.length;
  const aktivSicher = Math.min(aktiv, Math.max(0, n - 1));
  const von = Math.max(0, Math.floor(scroll / ZEILE_PX) - PUFFER);
  const bis = Math.min(n, Math.ceil((scroll + hoehe) / ZEILE_PX) + PUFFER);
  const indizes = Array.from({ length: Math.max(0, bis - von) }, (_, i) => von + i);
  // Der Tab-Stopp bleibt im Dokument, auch wenn er weggescrollt ist.
  if (n && (aktivSicher < von || aktivSicher >= bis)) indizes.push(aktivSicher);

  useEffect(() => {
    if (!fokussieren.current) return;
    fokussieren.current = false;
    rahmen.current?.querySelector<HTMLButtonElement>(`[data-i="${aktivSicher}"]`)?.focus({ preventScroll: true });
  });

  const taste = (e: KeyboardEvent) => {
    const seite = Math.max(1, Math.floor(hoehe / ZEILE_PX) - 1);
    const ziel = {
      ArrowDown: aktivSicher + 1, ArrowUp: aktivSicher - 1, PageDown: aktivSicher + seite,
      PageUp: aktivSicher - seite, Home: 0, End: n - 1,
    }[e.key];
    if (ziel === undefined) return;
    e.preventDefault();
    fokussieren.current = true;
    sichtbar(Math.max(0, Math.min(n - 1, ziel)));
  };

  return (
    <div className="liste" ref={rahmen} onScroll={(e) => setScroll(e.currentTarget.scrollTop)}>
      {n === 0 ? (
        <p className="liste-leer">{t("liste.leer")}</p>
      ) : (
        <ul style={{ height: n * ZEILE_PX }} onKeyDown={taste} aria-label={t("liste.aria")}>
          {indizes.map((i) => {
            const s = stationen[i];
            const prozent = formatProzent(abweichung(s), locale);
            const wert = formatMesswert(s, locale);
            const farbe = skalaFarbe(ansicht, farbwert(s, ansicht), modus);
            return (
              <li key={s.id} style={{ top: i * ZEILE_PX, height: ZEILE_PX }} aria-setsize={n} aria-posinset={i + 1}>
                <button
                  type="button"
                  data-i={i}
                  tabIndex={i === aktivSicher ? 0 : -1}
                  aria-current={s.id === auswahl}
                  onFocus={() => setAktiv(i)}
                  onClick={() => onAuswahl(s.id)}
                >
                  <span
                    className={`liste-farbe${s.cpm || !s.bestaetigt ? " raute" : ""}${istAuffaellig(s) ? " auffaellig" : ""}`}
                    style={{ background: farbe ?? "transparent" }}
                    aria-hidden="true"
                  />
                  <span className="liste-name">
                    <span>{stationsName(s.name)}</span>
                    <small>
                      {quelleKurz(s.source_id)}
                      {istAuffaellig(s) && ` · ${t("liste.auffaellig")}`}
                      {s.status !== "aktuell" && ` · ${t(s.status === "veraltet" ? "liste.veraltet" : "station.pruefung")}`}
                    </small>
                  </span>
                  <span className="liste-wert">
                    <span>{ansicht === "veraenderung" ? prozent : wert}</span>
                    <small>{ansicht === "veraenderung" ? wert : prozent}</small>
                  </span>
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
