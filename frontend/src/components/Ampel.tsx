/**
 * Ampel — Farbkreis + Klartext-Label für eine Einstufung.
 *
 * WCAG: Informationen nie nur durch Farbe. Der Farbkreis ist daher
 * `aria-hidden` (rein dekorativ) und das Klartext-Label trägt die
 * Aussage. Farbe + Text zusammen.
 */
import { einstufungToFarbe, einstufungToLabel } from "../einstufung";
import { useTheme, type FarbModus } from "../theme";
import type { Einstufung } from "../api/types";

interface AmpelProps {
  einstufung: Einstufung;
  /** Visuelle Größe des Kreises in px (Default 28). */
  groesse?: number;
}

export function Ampel({ einstufung, groesse = 28 }: AmpelProps) {
  const { modus } = useTheme();
  const farbe = einstufungToFarbe(einstufung, modus as FarbModus);
  const label = einstufungToLabel(einstufung);

  return (
    <span className="ampel">
      <span
        className="ampel-kreis"
        aria-hidden="true"
        style={{
          display: "inline-block",
          width: groesse,
          height: groesse,
          borderRadius: "50%",
          background: farbe,
          border: "2px solid var(--rand)",
          verticalAlign: "middle",
          flexShrink: 0,
        }}
      />
      <span className="ampel-label">{label}</span>
    </span>
  );
}
