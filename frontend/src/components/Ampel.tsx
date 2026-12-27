/**
 * Ampel (traffic light) — color circle + plain-text label for a classification.
 *
 * WCAG: never convey information by color alone. The color circle is therefore
 * `aria-hidden` (purely decorative) and the plain-text label carries the
 * message. Color + text together.
 */
import { einstufungToFarbe, einstufungToLabel } from "../einstufung";
import { useTheme, type FarbModus } from "../theme";
import type { Einstufung } from "../api/types";

interface AmpelProps {
  einstufung: Einstufung;
  /** Visual size of the circle in px (default 28). */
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
