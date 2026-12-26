/**
 * Einheitliche Zustands-Bausteine (Loading, Success, Info, Warning, Error).
 * Alle Farben, Schriftgrößen, Abstände und Radien stammen aus styles/tokens.css.
 */
import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { useI18n } from "../i18n";
import { pfad } from "../seiten";

export type StatusTyp = "success" | "info" | "warning" | "error";

interface LadezustandProps {
  text?: string;
  zeilen?: number;
}

/** Ruhiger, barrierefreier Ladezustand mit feinen Skeleton-Linien. */
export function Ladezustand({ text, zeilen = 3 }: LadezustandProps) {
  const { t } = useI18n();
  return (
    <div className="zustand-laden" role="status" aria-live="polite">
      <p className="zustand-laden-text">{text ?? t("layout.laden")}</p>
      <div className="skeleton-stapel" aria-hidden="true">
        {Array.from({ length: zeilen }, (_, i) => (
          <span key={i} className={`skeleton-zeile skeleton-zeile--${i % 3}`} />
        ))}
      </div>
    </div>
  );
}

interface StatusHinweisProps {
  typ: StatusTyp;
  titel?: string;
  children: ReactNode;
  rolle?: "status" | "alert";
}

/** Schlanker Status-Hinweis mit 2px-Seitenlinie statt schwerer Box. */
export function StatusHinweis({ typ, titel, children, rolle }: StatusHinweisProps) {
  const role = rolle ?? (typ === "error" ? "alert" : "status");
  return (
    <div className={`status-hinweis status-hinweis--${typ}`} role={role}>
      {titel && <strong className="status-hinweis-titel">{titel}</strong>}
      <div className="status-hinweis-inhalt">{children}</div>
    </div>
  );
}

interface FehlerzustandProps {
  titel: string;
  text: string;
  code?: string;
  onErneut?: () => void;
  mitKarteLink?: boolean;
}

/** Einheitliche Fehleransicht für fehlgeschlagene Abrufe oder nicht verfügbare Einträge. */
export function Fehlerzustand({
  titel,
  text,
  code,
  onErneut,
  mitKarteLink = true,
}: FehlerzustandProps) {
  const { t, locale } = useI18n();
  return (
    <section className="fehler-ansicht" role="alert">
      {code && <span className="nummer-badge">{code}</span>}
      <h1>{titel}</h1>
      <p className="fehler-ansicht-text">{text}</p>
      <div className="fehler-aktionen">
        {onErneut && (
          <button type="button" className="aktion-btn aktion-btn--primaer" onClick={onErneut}>
            {t("zustand.erneut")}
          </button>
        )}
        {mitKarteLink && (
          <Link
            to={pfad("karte", locale)}
            className={onErneut ? "aktion-btn" : "aktion-btn aktion-btn--primaer"}
          >
            {t("nichtgefunden.link")}
          </Link>
        )}
      </div>
    </section>
  );
}
