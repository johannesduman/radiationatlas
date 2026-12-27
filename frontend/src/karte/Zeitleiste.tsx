/** History of the last 30 days: play, pause, slider. */
import { useEffect, useState } from "react";
import { useI18n } from "../i18n";
import type { KarteVerlauf } from "./daten";

const TAG_MS = 700;

interface Props {
  verlauf: KarteVerlauf;
  tag: number;
  /** Stations with a value on this day; 0 = gap. */
  anzahl: number;
  onTag: (tag: number) => void;
  onEnde: () => void;
}

export function tagDatum(verlauf: KarteVerlauf, tag: number, locale: string): string {
  return new Intl.DateTimeFormat(locale, { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" }).format(
    Date.parse(`${verlauf.start}T00:00:00Z`) + tag * 864e5,
  );
}

export function Zeitleiste({ verlauf, tag, anzahl, onTag, onEnde }: Props) {
  const { t, locale } = useI18n();
  // "Reduced motion": only the slider, nothing runs by itself.
  const [ruhig] = useState(() => window.matchMedia("(prefers-reduced-motion: reduce)").matches);
  const [laeuft, setLaeuft] = useState(!ruhig);
  const letzter = verlauf.tage - 1;

  useEffect(() => {
    if (!laeuft) return;
    if (tag >= letzter) {
      setLaeuft(false);
      return;
    }
    const timer = window.setTimeout(() => onTag(tag + 1), TAG_MS);
    return () => window.clearTimeout(timer);
  }, [laeuft, tag, letzter, onTag]);

  const datum = tagDatum(verlauf, tag, locale);
  return (
    <section className="zeitleiste" aria-label={t("zeit.aria")}>
      <div className="zeitleiste-kopf">
        <strong>{datum}</strong>
        <span>{anzahl ? t("zeit.stationen", { n: anzahl.toLocaleString(locale) }) : t("zeit.luecke")}</span>
      </div>
      <div className="zeitleiste-regler">
        {!ruhig && (
          <button
            type="button"
            className="knopf"
            onClick={() => {
              if (!laeuft && tag >= letzter) onTag(0);
              setLaeuft(!laeuft);
            }}
          >
            {t(laeuft ? "zeit.pause" : "zeit.abspielen")}
          </button>
        )}
        <input
          type="range"
          min={0}
          max={letzter}
          value={tag}
          aria-label={t("zeit.regler")}
          aria-valuetext={datum}
          onChange={(e) => {
            setLaeuft(false);
            onTag(Number(e.target.value));
          }}
        />
      </div>
      <button type="button" className="knopf" onClick={onEnde}>
        {t("zeit.ende")}
      </button>
    </section>
  );
}
