/**
 * Operator details for the legal notice and privacy policy. They are not in the
 * repo but come from environment variables at build time (see .env.example).
 * If a detail is missing, the page visibly shows the name of the variable.
 */
const env = import.meta.env;
const oder = (wert: string | undefined, name: string) => wert?.trim() || `[${name}]`;

export const BETREIBER = {
  name: oder(env.VITE_OPERATOR_NAME, "VITE_OPERATOR_NAME"),
  /** Separate lines in the variable with |. */
  anschrift: oder(env.VITE_OPERATOR_ADDRESS, "VITE_OPERATOR_ADDRESS")
    .split("|")
    .map((z) => z.trim())
    .join("\n"),
  email: oder(env.VITE_OPERATOR_EMAIL, "VITE_OPERATOR_EMAIL"),
  /** Second contact channel (form), optional. */
  formular: env.VITE_OPERATOR_CONTACT_FORM_URL?.trim() || null,
  hoster: oder(env.VITE_HOSTING_PROVIDER, "VITE_HOSTING_PROVIDER"),
  aufsicht: oder(env.VITE_SUPERVISORY_AUTHORITY, "VITE_SUPERVISORY_AUTHORITY"),
};

const html = (s: string) =>
  s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/\n/g, "<br>");

/** Replaces {{name}}, {{anschrift}} … in the HTML legal texts. */
export function betreiberEinsetzen(text: string): string {
  return text.replace(/\{\{(\w+)\}\}/g, (alles, feld: string) => {
    const wert = BETREIBER[feld as keyof typeof BETREIBER];
    return wert ? html(wert) : alles;
  });
}
