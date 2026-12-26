/**
 * Angaben zum Betreiber für Impressum und Datenschutzerklärung. Sie stehen nicht
 * im Repo, sondern kommen beim Bauen aus Umgebungsvariablen (siehe .env.example).
 * Fehlt eine Angabe, zeigt die Seite sichtbar den Namen der Variable.
 */
const env = import.meta.env;
const oder = (wert: string | undefined, name: string) => wert?.trim() || `[${name}]`;

export const BETREIBER = {
  name: oder(env.VITE_OPERATOR_NAME, "VITE_OPERATOR_NAME"),
  /** Zeilen in der Variable mit | trennen. */
  anschrift: oder(env.VITE_OPERATOR_ADDRESS, "VITE_OPERATOR_ADDRESS")
    .split("|")
    .map((z) => z.trim())
    .join("\n"),
  email: oder(env.VITE_OPERATOR_EMAIL, "VITE_OPERATOR_EMAIL"),
  /** Zweiter Kontaktweg (Formular), freiwillig. */
  formular: env.VITE_OPERATOR_CONTACT_FORM_URL?.trim() || null,
  hoster: oder(env.VITE_HOSTING_PROVIDER, "VITE_HOSTING_PROVIDER"),
  aufsicht: oder(env.VITE_SUPERVISORY_AUTHORITY, "VITE_SUPERVISORY_AUTHORITY"),
};

const html = (s: string) =>
  s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/\n/g, "<br>");

/** Ersetzt {{name}}, {{anschrift}} … in den HTML-Rechtstexten. */
export function betreiberEinsetzen(text: string): string {
  return text.replace(/\{\{(\w+)\}\}/g, (alles, feld: string) => {
    const wert = BETREIBER[feld as keyof typeof BETREIBER];
    return wert ? html(wert) : alles;
  });
}
