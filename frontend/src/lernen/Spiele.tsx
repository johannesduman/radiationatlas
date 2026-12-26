/**
 * Drei kleine, barrierefreie Verständnisspiele für den Lernbereich:
 *  - AbschirmungsLabor (Alpha / Beta / Gamma gegen Papier / Aluminium / Blei-Beton)
 *  - DosisSortierer (4 belegte BfS-Vergleichswerte der Größe nach ordnen)
 *  - StrahlungsDetektiv (4 realistische Messkurven richtig einordnen)
 *
 * Deterministischer Startzustand (kein Math.random) für fehlerfreie SSR-Hydrierung.
 */
import { useState } from "react";
import { useI18n } from "../i18n";

type StrahlArt = "alpha" | "beta" | "gamma";
type Barriere = "papier" | "alu" | "blei";

/** Ergebnis: "gestoppt" | "abgeschwaecht" | "durch" */
function durchdringung(art: StrahlArt, barriere: Barriere): "gestoppt" | "abgeschwaecht" | "durch" {
  if (art === "alpha") return "gestoppt";
  if (art === "beta") return barriere === "papier" ? "durch" : "gestoppt";
  return barriere === "blei" ? "abgeschwaecht" : "durch";
}

export function AbschirmungsLabor() {
  const { t } = useI18n();
  const [art, setArt] = useState<StrahlArt>("alpha");
  const [barriere, setBarriere] = useState<Barriere>("papier");

  const status = durchdringung(art, barriere);
  const endeX = status === "gestoppt" ? 295 : 540;
  const barriereBreite = barriere === "papier" ? 10 : barriere === "alu" ? 24 : 52;
  const barriereFarbe = barriere === "papier" ? "#d6d9dc" : barriere === "alu" ? "#98a4b0" : "#525d68";

  return (
    <div className="spiel-box" aria-labelledby="labor-titel">
      <h3 id="labor-titel">{t("spiel.labor.titel")}</h3>
      <p className="spiel-intro">{t("spiel.labor.intro")}</p>

      <p className="spiel-label">{t("spiel.labor.art")}</p>
      <div className="spiel-gruppe" role="group" aria-label={t("spiel.labor.art")}>
        {(["alpha", "beta", "gamma"] as const).map((a) => (
          <button
            key={a}
            type="button"
            className="spiel-knopf"
            aria-pressed={art === a}
            onClick={() => setArt(a)}
          >
            {t(`spiel.labor.art.${a}`)}
          </button>
        ))}
      </div>

      <p className="spiel-label">{t("spiel.labor.barriere")}</p>
      <div className="spiel-gruppe" role="group" aria-label={t("spiel.labor.barriere")}>
        {(["papier", "alu", "blei"] as const).map((b) => (
          <button
            key={b}
            type="button"
            className="spiel-knopf"
            aria-pressed={barriere === b}
            onClick={() => setBarriere(b)}
          >
            {t(`spiel.labor.barriere.${b}`)}
          </button>
        ))}
      </div>

      <figure className="lern-grafik" style={{ marginBottom: 0 }}>
        <svg viewBox="0 0 600 110" role="img" aria-label={t(`spiel.labor.ergebnis.${art}.${barriere}` as never)}>
          {/* Quelle links */}
          <circle cx="48" cy="55" r="22" fill="var(--logo-akzent)" fillOpacity="0.18" stroke="var(--logo-akzent)" strokeWidth="2" />
          <text x="48" y="60" textAnchor="middle" fill="var(--text)" fontSize="15" fontWeight="700">
            {art === "alpha" ? "α" : art === "beta" ? "β" : "γ"}
          </text>
          {/* Strahl vor der Barriere */}
          <line x1="74" y1="55" x2={Math.min(endeX, 300)} y2="55" stroke="var(--logo-akzent)" strokeWidth={art === "alpha" ? 5 : 3} strokeDasharray={art === "gamma" ? "6 4" : undefined} />
          {/* Strahl nach der Barriere (falls durch oder abgeschwächt) */}
          {status !== "gestoppt" && (
            <line
              x1={300 + barriereBreite}
              y1="55"
              x2="540"
              y2="55"
              stroke="var(--logo-akzent)"
              strokeWidth={status === "abgeschwaecht" ? 1.5 : 3}
              strokeOpacity={status === "abgeschwaecht" ? 0.45 : 0.95}
              strokeDasharray={art === "gamma" ? "6 4" : undefined}
            />
          )}
          {/* Barriere */}
          <rect x="300" y="16" width={barriereBreite} height="78" rx="4" fill={barriereFarbe} stroke="var(--text-mute)" />
          <text x={300 + barriereBreite / 2} y="106" textAnchor="middle" fill="var(--text-mute)" fontSize="11">
            {t(`spiel.labor.barriere.${barriere}`)}
          </text>
          {/* Stopp-Marke oder Pfeilspitze */}
          {status === "gestoppt" ? (
            <text x="292" y="42" textAnchor="end" fill="var(--farbe-normal)" fontSize="12" fontWeight="700">
              {t("spiel.labor.status.gestoppt")}
            </text>
          ) : (
            <>
              <polygon points="550,55 538,49 538,61" fill="var(--logo-akzent)" fillOpacity={status === "abgeschwaecht" ? 0.45 : 0.95} />
              <text x="550" y="40" textAnchor="end" fill="var(--text-mute)" fontSize="11.5" fontWeight="600">
                {t(status === "abgeschwaecht" ? "spiel.labor.status.abgeschwaecht" : "spiel.labor.status.durch")}
              </text>
            </>
          )}
        </svg>
      </figure>

      <div
        className={`spiel-ergebnis ${status === "gestoppt" ? "spiel-ergebnis--ok" : "spiel-ergebnis--hinweis"}`}
        role="status"
      >
        <p style={{ margin: 0 }}>{t(`spiel.labor.ergebnis.${art}.${barriere}` as never)}</p>
      </div>
    </div>
  );
}

interface SortEintrag {
  id: string;
  rang: number; // 0 = stärkste, 3 = niedrigste Dosis
  labelKey: string;
  wertKey: string;
}

// Vier eindeutig getrennte BfS-Vergleichswerte (Faktor 5–30 dazwischen),
// deterministisch gemischt (keiner startet auf seiner Zielposition) für
// identisches SSR- und Client-Rendering. Ziel: stärkste (1.) → niedrigste (4.).
const SORT_START: SortEintrag[] = [
  { id: "ny", rang: 2, labelKey: "einfach.vergleich.ny", wertKey: "einfach.vergleich.ny.wert" },
  { id: "bauch", rang: 0, labelKey: "einfach.vergleich.bauch", wertKey: "einfach.vergleich.bauch.wert" },
  { id: "rom", rang: 3, labelKey: "einfach.vergleich.rom", wertKey: "einfach.vergleich.rom.wert" },
  { id: "jahr", rang: 1, labelKey: "einfach.vergleich.jahr", wertKey: "einfach.vergleich.jahr.wert" },
];

export function DosisSortierer() {
  const { t } = useI18n();
  const [liste, setListe] = useState<SortEintrag[]>(SORT_START);
  const [geprueft, setGeprueft] = useState(false);

  const bewegen = (index: number, richtung: -1 | 1) => {
    const ziel = index + richtung;
    if (ziel < 0 || ziel >= liste.length) return;
    const neu = [...liste];
    [neu[index], neu[ziel]] = [neu[ziel], neu[index]];
    setListe(neu);
    setGeprueft(false);
  };

  const korrekt = liste.every((item, i) => item.rang === i);

  return (
    <div className="spiel-box" aria-labelledby="sort-titel">
      <h3 id="sort-titel">{t("spiel.sort.titel")}</h3>
      <p className="spiel-intro">{t("spiel.sort.intro")}</p>

      <ol className="sort-liste" aria-label={t("spiel.sort.titel")}>
        {liste.map((item, i) => {
          const richtigPositioniert = item.rang === i;
          return (
            <li
              key={item.id}
              className={`sort-zeile${richtigPositioniert ? " sort-zeile--richtig" : ""}`}
              data-richtig={richtigPositioniert ? "true" : undefined}
            >
              <span className="sort-text">
                <strong>{i + 1}.</strong> {t(item.labelKey as never)}
                {richtigPositioniert && (
                  <span className="sort-ok" aria-label={t("spiel.sort.position_ok")}>
                    {" "}✓
                  </span>
                )}
                {geprueft && <small>{t(item.wertKey as never)}</small>}
              </span>
              <span className="sort-aktionen">
                <button
                  type="button"
                  className="spiel-knopf"
                  disabled={i === 0}
                  aria-label={t("spiel.sort.hoch", { name: t(item.labelKey as never) })}
                  onClick={() => bewegen(i, -1)}
                >
                  ↑
                </button>
                <button
                  type="button"
                  className="spiel-knopf"
                  disabled={i === liste.length - 1}
                  aria-label={t("spiel.sort.runter", { name: t(item.labelKey as never) })}
                  onClick={() => bewegen(i, 1)}
                >
                  ↓
                </button>
              </span>
            </li>
          );
        })}
      </ol>

      <div className="spiel-gruppe" style={{ marginBottom: 0 }}>
        <button type="button" className="spiel-knopf spiel-knopf--aktiv" onClick={() => setGeprueft(true)}>
          {t("spiel.sort.pruefen")}
        </button>
        <button
          type="button"
          className="spiel-knopf"
          onClick={() => {
            setListe(SORT_START);
            setGeprueft(false);
          }}
        >
          {t("spiel.zuruecksetzen")}
        </button>
      </div>

      {geprueft && (
        <div
          className={`spiel-ergebnis ${korrekt ? "spiel-ergebnis--ok" : "spiel-ergebnis--hinweis"}`}
          role="status"
        >
          <p style={{ margin: 0 }}>{t(korrekt ? "spiel.sort.richtig" : "spiel.sort.falsch")}</p>
        </div>
      )}
    </div>
  );
}

interface Fall {
  id: string;
  richtig: number;
  pfad: string;
  basisY: number;
  yOben: number;
  yUnten: number;
  stellen: number;
}

const FAELLE: Fall[] = [
  {
    id: "regen",
    richtig: 0,
    pfad: "M42 74 L95 73 L122 28 L152 38 L195 68 L250 73 L320 74",
    basisY: 74,
    yOben: 0.22,
    yUnten: 0.1,
    stellen: 2,
  },
  {
    id: "schnee",
    richtig: 1,
    pfad: "M42 48 L96 49 L124 72 L248 73 L276 50 L320 48",
    basisY: 48,
    yOben: 0.11,
    yUnten: 0.08,
    stellen: 2,
  },
  {
    id: "granit",
    richtig: 2,
    pfad: "M42 36 L320 36",
    basisY: 72,
    yOben: 0.16,
    yUnten: 0.08,
    stellen: 2,
  },
  {
    id: "ausreisser",
    richtig: 3,
    pfad: "M42 76 L230 75 L252 16 L274 75 L320 76",
    basisY: 76,
    yOben: 85,
    yUnten: 0.1,
    stellen: 0,
  },
];

export function StrahlungsDetektiv() {
  const { t, locale } = useI18n();
  const fmtAchse = (w: number, stellen: number) =>
    `${w.toLocaleString(locale, { minimumFractionDigits: stellen, maximumFractionDigits: stellen })} µSv/h`;
  const [index, setIndex] = useState(0);
  const [wahl, setWahl] = useState<number | null>(null);
  const [punkte, setPunkte] = useState(0);
  const [fertig, setFertig] = useState(false);

  const fall = FAELLE[index];
  const gewaehlt = wahl !== null;
  const treffer = wahl === fall.richtig;

  const antworten = (opt: number) => {
    if (gewaehlt) return;
    setWahl(opt);
    if (opt === fall.richtig) setPunkte((p) => p + 1);
  };

  const weiter = () => {
    if (index + 1 < FAELLE.length) {
      setIndex(index + 1);
      setWahl(null);
    } else {
      setFertig(true);
    }
  };

  const neuStarten = () => {
    setIndex(0);
    setWahl(null);
    setPunkte(0);
    setFertig(false);
  };

  return (
    <div className="spiel-box" aria-labelledby="detektiv-titel">
      <div className="detektiv-kopf">
        <h3 id="detektiv-titel" style={{ margin: 0 }}>{t("spiel.detektiv.titel")}</h3>
        <span>
          {fertig
            ? t("spiel.detektiv.punkte", { n: punkte, gesamt: FAELLE.length })
            : t("spiel.detektiv.fortschritt", { aktuell: index + 1, gesamt: FAELLE.length })}
        </span>
      </div>

      {fertig ? (
        <div className="spiel-ergebnis spiel-ergebnis--ok" role="status">
          <p style={{ margin: "0 0 0.7rem" }}>
            <strong>{t("spiel.detektiv.fertig", { n: punkte, gesamt: FAELLE.length })}</strong>{" "}
            {t("spiel.detektiv.fazit")}
          </p>
          <button type="button" className="spiel-knopf" onClick={neuStarten}>
            {t("spiel.detektiv.nochmal")}
          </button>
        </div>
      ) : (
        <>
          <p className="spiel-intro">{t(`spiel.detektiv.${fall.id}.frage` as never)}</p>
          <figure className="lern-grafik" style={{ marginBottom: 0 }}>
            <svg viewBox="0 0 360 102" role="img" aria-label={t(`spiel.detektiv.${fall.id}.aria` as never)}>
              <line x1="42" y1={fall.basisY} x2="320" y2={fall.basisY} stroke="var(--text-mute)" strokeDasharray="4 4" strokeWidth="1.2" />
              <path d={fall.pfad} fill="none" stroke="var(--logo-akzent)" strokeWidth="2.8" strokeLinecap="round" strokeLinejoin="round" />
              <text x="6" y="22" fill="var(--text-mute)" fontSize="10">{fmtAchse(fall.yOben, fall.stellen)}</text>
              <text x="6" y="80" fill="var(--text-mute)" fontSize="10">{fmtAchse(fall.yUnten, 2)}</text>
              <text x="320" y="95" textAnchor="end" fill="var(--text-mute)" fontSize="10">
                {t("spiel.detektiv.achse")}
              </text>
            </svg>
          </figure>

          <div className="detektiv-optionen">
            {[0, 1, 2, 3].map((opt) => (
              <button
                key={opt}
                type="button"
                className={`spiel-knopf detektiv-option${wahl === opt ? " spiel-knopf--aktiv" : ""}`}
                disabled={gewaehlt && wahl !== opt}
                onClick={() => antworten(opt)}
              >
                {t(`spiel.detektiv.opt.${opt}` as never)}
              </button>
            ))}
          </div>

          {gewaehlt && (
            <div
              className={`spiel-ergebnis ${treffer ? "spiel-ergebnis--ok" : "spiel-ergebnis--hinweis"}`}
              role="status"
            >
              <p style={{ margin: "0 0 0.65rem" }}>
                <strong>{t(treffer ? "spiel.detektiv.richtig" : "spiel.detektiv.falsch")}</strong>{" "}
                {t(`spiel.detektiv.${fall.id}.erklaerung` as never)}
              </p>
              <button type="button" className="spiel-knopf spiel-knopf--aktiv" onClick={weiter}>
                {t(index + 1 < FAELLE.length ? "spiel.detektiv.weiter" : "spiel.detektiv.auswertung")}
              </button>
            </div>
          )}
        </>
      )}
    </div>
  );
}
