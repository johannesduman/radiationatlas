/**
 * Measurement chart — 30-day history as pure SVG (plan D2, no chart library).
 *
 * Elements:
 *  - Line through the daily medians. Days without a value interrupt it.
 *  - Normal band: rectangle median ± MAD (color --normalband).
 *  - Median line dashed (--diagramm-linie, semi-transparent).
 *  - Current value as ◆ (diamond) at its measurement day.
 *  - role="img" + <title>/<desc> for screen readers.
 *  - Time range buttons 7T/30T with aria-pressed.
 *
 * All values are in the same unit: µSv/h or CPM (modus "roh").
 */
import { useMemo, useState } from "react";
import type { Baseline } from "../api/types";
import { useI18n } from "../i18n";

interface MessdiagrammProps {
  /** Daily medians, oldest day first, null = no value (GET /map/history). */
  reihe: (number | null)[];
  /** First day of the series, YYYY-MM-DD (UTC). */
  start: string;
  aktuell: { wert: number; zeitstempel: string };
  baseline: Baseline;
  modus: "usvh" | "roh";
}

type Bereich = 7 | 30;

const BEREICHE: Bereich[] = [7, 30];

// Format of a Y value for the axis labels.
function formatY(w: number, modus: "usvh" | "roh"): string {
  if (modus === "usvh") return `${w.toFixed(3)}`;
  return `${Math.round(w)}`;
}

// Layout constants (viewBox 0 0 600 250, responsive via width=100%).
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

    // Y range: data, current value and normal band; at least a small padding.
    const alle = [...werte];
    if (zeigeAktuell || alle.length === 0) alle.push(aktuell.wert);
    if (median !== null) alle.push(median - (mad ?? 0), median + (mad ?? 0));
    let minY = Math.min(...alle);
    let maxY = Math.max(...alle);
    if (minY === maxY) {
      minY -= Math.abs(minY) * 0.1 || 1;
      maxY += Math.abs(maxY) * 0.1 || 1;
    }

    // Scaling: x by day, y linear.
    const x = (i: number) => padLinks + (i / (punkte.length - 1 || 1)) * plotW;
    const y = (v: number) => padOben + plotH - ((v - minY) / (maxY - minY)) * plotH;
    const fehlt = (i: number) => (punkte[i] ?? null) === null;

    return {
      pfad: punkte
        .map((w, i) => (w === null ? "" : `${fehlt(i - 1) ? "M" : "L"}${x(i).toFixed(1)} ${y(w).toFixed(1)}`))
        .join(""),
      // Single days between gaps do not form a line, so they are drawn as a point.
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

  // Diamond (◆) as a path around the current value.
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

        {/* Normal band median ± MAD */}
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

        {/* Median line dashed */}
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

        {/* Y axis labels (min/max) */}
        <text x={padLinks - 6} y={padOben + 4} textAnchor="end" fontSize={11} fill="var(--text-mute)" aria-hidden="true">
          {maxLabel}
        </text>
        <text x={padLinks - 6} y={padOben + plotH + 0} textAnchor="end" fontSize={11} fill="var(--text-mute)" aria-hidden="true">
          {minLabel}
        </text>
        <text x={padLinks - 6} y={medianY ?? -99} textAnchor="end" fontSize={10} fill="var(--text-mute)" aria-hidden="true">
          {/* Close to the edge, the median label would cover the min/max number. */}
          {medianY !== null && medianY > padOben + 18 && medianY < padOben + plotH - 14 ? `↦ ${medianLabel}` : ""}
        </text>

        {/* Daily medians */}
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

        {/* X axis labels (first and last day) */}
        <text x={padLinks} y={H - 8} fontSize={11} fill="var(--text-mute)" aria-hidden="true">
          {datum(ersterTag)}
        </text>
        <text x={W - padRechts} y={H - 8} textAnchor="end" fontSize={11} fill="var(--text-mute)" aria-hidden="true">
          {datum(ersterTag + (punkte.length - 1) * 864e5)}
        </text>

        {/* Axes */}
        <line x1={padLinks} y1={padOben} x2={padLinks} y2={padOben + plotH} stroke="var(--rand)" strokeWidth={1} aria-hidden="true" />
        <line x1={padLinks} y1={padOben + plotH} x2={W - padRechts} y2={padOben + plotH} stroke="var(--rand)" strokeWidth={1} aria-hidden="true" />

        {/* Current value ◆ */}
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
