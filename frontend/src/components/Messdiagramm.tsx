/**
 * Messdiagramm — 30-Tage-Verlauf als reines SVG (Plan D2, keine Chart-Lib).
 *
 * Elemente:
 *  - Linie über die Tagesmediane. Tage ohne Wert unterbrechen sie.
 *  - Normalband: Rechteck Median ± MAD (Farbe --normalband).
 *  - Median-Linie gestrichelt (--diagramm-linie, halbtransparent).
 *  - Aktueller Wert als ◆ (Diamant) an seinem Messtag.
 *  - role="img" + <title>/<desc> für Screenreader.
 *  - Zeitbereich-Buttons 7T/30T mit aria-pressed.
 *
 * Alle Werte stehen in derselben Einheit: µSv/h oder CPM (modus "roh").
 */
import { useMemo, useState } from "react";
import type { Baseline } from "../api/types";
import { useI18n } from "../i18n";

interface MessdiagrammProps {
  /** Tagesmediane, ältester Tag zuerst, null = kein Wert (GET /map/history). */
  reihe: (number | null)[];
  /** Erster Tag der Reihe, YYYY-MM-DD (UTC). */
  start: string;
  aktuell: { wert: number; zeitstempel: string };
  baseline: Baseline;
  modus: "usvh" | "roh";
}

type Bereich = 7 | 30;

const BEREICHE: Bereich[] = [7, 30];

// Format eines Y-Werts für die Achsenbeschriftung.
function formatY(w: number, modus: "usvh" | "roh"): string {
  if (modus === "usvh") return `${w.toFixed(3)}`;
  return `${Math.round(w)}`;
}

// Layout-Konstanten (viewBox 0 0 600 250, responsive via width=100%).
const W = 600;
const H = 250;
const padLinks = 48;
const padRechts = 12;
const padOben = 12;
const padUnten = 28;
const plotW = W - padLinks - padRechts;
const plotH = H - padOben - padUnten;

export function Messdiagramm({ reihe, start, aktuell, baseline, modus }: MessdiagrammProps) {
  const [bereich, setBereich] = useState<Bereich>(30);
  const { t, locale } = useI18n();

  const punkte = useMemo(() => reihe.slice(-bereich), [reihe, bereich]);
  const ersterTag = Date.parse(`${start}T00:00:00Z`) + (reihe.length - punkte.length) * 864e5;

  const { pfad, einzeln, diamantX, diamantY, bandY1, bandY2, medianY, minLabel, maxLabel, medianLabel } = useMemo(() => {
    const werte = punkte.filter((w): w is number => w !== null);
    const median = baseline.median_30d ?? null;
    const mad = baseline.mad_30d ?? null;
    const tagAktuell = Math.floor((Date.parse(aktuell.zeitstempel) - ersterTag) / 864e5);
    const zeigeAktuell = tagAktuell >= 0 && tagAktuell < punkte.length;

    // Y-Bereich: Daten, aktueller Wert und Normalband; mindestens kleines Padding.
    const alle = [...werte];
    if (zeigeAktuell || alle.length === 0) alle.push(aktuell.wert);
    if (median !== null) alle.push(median - (mad ?? 0), median + (mad ?? 0));
    let minY = Math.min(...alle);
    let maxY = Math.max(...alle);
    if (minY === maxY) {
      minY -= Math.abs(minY) * 0.1 || 1;
      maxY += Math.abs(maxY) * 0.1 || 1;
    }

    // Skalierung: x über den Tag, y linear.
    const x = (i: number) => padLinks + (i / (punkte.length - 1 || 1)) * plotW;
    const y = (v: number) => padOben + plotH - ((v - minY) / (maxY - minY)) * plotH;
    const fehlt = (i: number) => (punkte[i] ?? null) === null;

    return {
      pfad: punkte
        .map((w, i) => (w === null ? "" : `${fehlt(i - 1) ? "M" : "L"}${x(i).toFixed(1)} ${y(w).toFixed(1)}`))
        .join(""),
      // Einzelne Tage zwischen Lücken ergeben keine Linie, deshalb als Punkt.
      einzeln: punkte.flatMap((w, i) => (w !== null && fehlt(i - 1) && fehlt(i + 1) ? [{ x: x(i), y: y(w) }] : [])),
      diamantX: zeigeAktuell ? x(tagAktuell) : null,
      diamantY: y(aktuell.wert),
      bandY1: median !== null && mad !== null ? y(median + mad) : 0,
      bandY2: median !== null && mad !== null ? y(median - mad) : 0,
      medianY: median !== null ? y(median) : null,
      minLabel: formatY(minY, modus),
      maxLabel: formatY(maxY, modus),
      medianLabel: median !== null ? formatY(median, modus) : "",
    };
  }, [punkte, ersterTag, aktuell, baseline, modus]);

  if (reihe.every((w) => w === null)) {
    return (
      <div className="card" role="note">
        <p style={{ color: "var(--text-mute)" }}>
          {t("diagramm.leer")}
        </p>
      </div>
    );
  }

  const einheitLabel = modus === "usvh" ? t("diagramm.einheit.usvh") : t("diagramm.einheit.roh");
  const datum = (ms: number) =>
    new Intl.DateTimeFormat(locale === "en" ? "en-GB" : "de-DE", { day: "numeric", month: "short", timeZone: "UTC" }).format(ms);
  const title = t("diagramm.title", { n: punkte.length, wert: formatY(aktuell.wert, modus), einheit: einheitLabel });
  const desc =
    baseline.median_30d !== null && baseline.mad_30d !== null
      ? t("diagramm.desc.normal", { median: medianLabel, einheit: einheitLabel, mad: formatY(baseline.mad_30d, modus), n: baseline.n_werte })
      : t("diagramm.desc.kein", { n: baseline.n_werte });

  // Diamant (◆) als Pfad um den aktuellen Wert.
  const d = 6;
  const diamantPath =
    diamantX === null
      ? null
      : `M ${diamantX} ${diamantY - d} L ${diamantX + d} ${diamantY} L ${diamantX} ${diamantY + d} L ${diamantX - d} ${diamantY} Z`;

  return (
    <div className="messdiagramm">
      <div className="messdiagramm-bereiche" role="group" aria-label={t("diagramm.zeit.aria")}>
        {BEREICHE.map((b) => (
          <button
            key={b}
            type="button"
            onClick={() => setBereich(b)}
            aria-pressed={bereich === b}
            className={bereich === b ? "bereich-btn aktiv" : "bereich-btn"}
          >
            {b}{t("diagramm.tage_kurz")}
          </button>
        ))}
      </div>

      <svg
        viewBox={`0 0 ${W} ${H}`}
        width="100%"
        style={{ height: 250, display: "block" }}
        role="img"
        aria-label={title}
        preserveAspectRatio="xMidYMid meet"
      >
        <title>{title}</title>
        <desc>{desc}</desc>

        {/* Normalband Median ± MAD */}
        {bandY1 !== bandY2 && (
          <rect
            x={padLinks}
            y={Math.min(bandY1, bandY2)}
            width={plotW}
            height={Math.abs(bandY2 - bandY1)}
            fill="var(--normalband)"
            aria-hidden="true"
          />
        )}

        {/* Median-Linie gestrichelt */}
        {medianY !== null && (
          <line
            x1={padLinks}
            y1={medianY}
            x2={W - padRechts}
            y2={medianY}
            stroke="var(--diagramm-linie)"
            strokeWidth={1}
            strokeDasharray="5 4"
            opacity={0.6}
            aria-hidden="true"
          />
        )}

        {/* Y-Achsen-Beschriftung (min/max) */}
        <text x={padLinks - 6} y={padOben + 4} textAnchor="end" fontSize={11} fill="var(--text-mute)" aria-hidden="true">
          {maxLabel}
        </text>
        <text x={padLinks - 6} y={padOben + plotH + 0} textAnchor="end" fontSize={11} fill="var(--text-mute)" aria-hidden="true">
          {minLabel}
        </text>
        <text x={padLinks - 6} y={medianY ?? -99} textAnchor="end" fontSize={10} fill="var(--text-mute)" aria-hidden="true">
          {/* Nah am Rand würde das Median-Label die Min/Max-Zahl überdecken. */}
          {medianY !== null && medianY > padOben + 18 && medianY < padOben + plotH - 14 ? `↦ ${medianLabel}` : ""}
        </text>

        {/* Tagesmediane */}
        <path
          d={pfad}
          fill="none"
          stroke="var(--diagramm-linie)"
          strokeWidth={2}
          strokeLinejoin="round"
          strokeLinecap="round"
          aria-hidden="true"
        />
        {einzeln.map((p) => (
          <circle key={p.x} cx={p.x} cy={p.y} r={3} fill="var(--diagramm-linie)" aria-hidden="true" />
        ))}

        {/* X-Achsen-Beschriftung (erster und letzter Tag) */}
        <text x={padLinks} y={H - 8} fontSize={11} fill="var(--text-mute)" aria-hidden="true">
          {datum(ersterTag)}
        </text>
        <text x={W - padRechts} y={H - 8} textAnchor="end" fontSize={11} fill="var(--text-mute)" aria-hidden="true">
          {datum(ersterTag + (punkte.length - 1) * 864e5)}
        </text>

        {/* Achsen */}
        <line x1={padLinks} y1={padOben} x2={padLinks} y2={padOben + plotH} stroke="var(--rand)" strokeWidth={1} aria-hidden="true" />
        <line x1={padLinks} y1={padOben + plotH} x2={W - padRechts} y2={padOben + plotH} stroke="var(--rand)" strokeWidth={1} aria-hidden="true" />

        {/* Aktueller Wert ◆ */}
        {diamantPath && <path d={diamantPath} fill="var(--text)" stroke="var(--bg)" strokeWidth={1} aria-hidden="true" />}
      </svg>

      <p className="messdiagramm-legende" style={{ fontSize: "0.85rem", color: "var(--text-mute)", margin: "0.25rem 0 0" }}>
        <span aria-hidden="true">━</span> {t("diagramm.legende.tage")} ·{" "}
        <span aria-hidden="true">◆</span> {t("diagramm.legende.aktuell")} ·{" "}
        <span aria-hidden="true">▮</span> {t("diagramm.legende.normal")} ·{" "}
        <span aria-hidden="true">┄</span> {t("diagramm.legende.median")} · {t("diagramm.legende.einheit", { einheit: einheitLabel })}
      </p>
    </div>
  );
}
