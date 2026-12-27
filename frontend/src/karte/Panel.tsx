/**
 * Frame for list and filter. Desktop: column on the left. Tablet: area below the
 * map. Phone: sheet at the bottom edge, draggable; every level also via button. The layout
 * is done by CSS; only the dragging lives here.
 */
import { useEffect, useRef, useState, type PointerEvent, type ReactNode } from "react";
import { useI18n } from "../i18n";

type Stufe = "zu" | "halb" | "voll";
const ANTEIL: Record<Stufe, number> = { zu: 0, halb: 0.5, voll: 1 };

interface Props {
  titel: string;
  /** Fixed heading of the page, on phones only for screen readers. */
  einleitung: ReactNode;
  kopf: ReactNode;
  /** When a station is selected, the sheet makes room for the map on phones. */
  auswahl: number | null;
  children: ReactNode;
}

export function Panel({ titel, einleitung, kopf, auswahl, children }: Props) {
  const { t } = useI18n();
  const [stufe, setStufe] = useState<Stufe>("zu");
  const el = useRef<HTMLElement>(null);
  const zug = useRef<{ y: number; hoehe: number; zuletzt: number; tempo: number; zeit: number } | null>(null);

  useEffect(() => {
    if (auswahl !== null) setStufe("zu");
  }, [auswahl]);

  const start = (e: PointerEvent) => {
    if ((e.target as HTMLElement).closest("button, select, input, a")) return;
    // Outside the phone view the header is just a heading.
    if (!window.matchMedia("(max-width: 599px)").matches) return;
    e.currentTarget.setPointerCapture(e.pointerId);
    zug.current = { y: e.clientY, hoehe: el.current!.offsetHeight, zuletzt: e.clientY, tempo: 0, zeit: e.timeStamp };
  };
  const ziehen = (e: PointerEvent) => {
    const z = zug.current;
    if (!z) return;
    // Smoothed so that a single jitter on release does not decide.
    z.tempo = 0.3 * z.tempo + (0.7 * (e.clientY - z.zuletzt)) / Math.max(1, e.timeStamp - z.zeit);
    z.zuletzt = e.clientY;
    z.zeit = e.timeStamp;
    el.current!.style.transition = "none";
    el.current!.style.height = `${z.hoehe + z.y - e.clientY}px`;
  };
  const ende = () => {
    const z = zug.current;
    if (!z) return;
    zug.current = null;
    const p = el.current!;
    const anteil = p.offsetHeight / p.parentElement!.offsetHeight;
    p.style.transition = "";
    p.style.height = "";
    const reihe: Stufe[] = ["zu", "halb", "voll"];
    const nah = reihe.reduce((a, b) => (Math.abs(ANTEIL[b] - anteil) < Math.abs(ANTEIL[a] - anteil) ? b : a));
    // Fast swipe: one level in the swipe direction instead of to the nearest position.
    const i = reihe.indexOf(stufe);
    setStufe(Math.abs(z.tempo) > 0.4 ? reihe[Math.max(0, Math.min(2, i + (z.tempo < 0 ? 1 : -1)))] : nah);
  };

  return (
    <section ref={el} className="panel" data-stufe={stufe} aria-label={titel}>
      {einleitung}
      <div className="panel-kopf" onPointerDown={start} onPointerMove={ziehen} onPointerUp={ende} onPointerCancel={ende}>
        <span className="panel-griff" aria-hidden="true" />
        <h2>{titel}</h2>
        <button
          type="button"
          className="knopf-rund panel-halb"
          aria-pressed={stufe === "halb"}
          aria-label={t("panel.halb")}
          title={t("panel.halb")}
          onClick={() => setStufe(stufe === "halb" ? "zu" : "halb")}
        >
          <svg viewBox="0 0 20 20" aria-hidden="true">
            <rect x="3.5" y="3.5" width="13" height="13" rx="2" fill="none" stroke="currentColor" strokeWidth="1.6" />
            <path d="M4 10h12v5a1 1 0 01-1 1H5a1 1 0 01-1-1z" fill="currentColor" />
          </svg>
        </button>
        <button
          type="button"
          className="knopf panel-umschalter"
          aria-expanded={stufe !== "zu"}
          onClick={() => setStufe(stufe === "zu" ? "voll" : "zu")}
        >
          {t(stufe === "zu" ? "panel.liste" : "panel.karte")}
        </button>
      </div>
      <div className="panel-inhalt">
        {kopf}
        {children}
      </div>
    </section>
  );
}
