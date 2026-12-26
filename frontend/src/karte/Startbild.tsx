/**
 * Startbild beim ersten Aufruf der Karte: Logo und Name, ein Sechseck läuft als
 * Ladebalken einmal herum. Dann läuft es als Messwelle nach außen, die Zellen
 * der Karte erscheinen und das Startbild blendet aus.
 */
import { useEffect, useRef, useState } from "react";
import { Logo } from "../components/Logo";
import { WELLENDAUER, wellenZeichnen, type Ziel } from "./welle";

/** So lange mindestens, sonst blitzt das Startbild bei schnellem Laden nur auf. */
const MINDESTENS = 600;
/** Danach weicht das Startbild auch, wenn die Karte noch lädt. */
const HOECHSTENS = 8000;
/** Zeit, um das Sechseck zu schließen (0,6 s im CSS) und kurz stehen zu lassen. */
const AUSKLANG = 800;

/** Nur einmal je Seitenaufruf, nicht bei „Zurück zur Karte". */
let gezeigt = false;

/** false, sobald das Startbild in diesem Seitenaufruf schon einmal lief. */
export const startbildSteht = () => !gezeigt;

interface Props {
  /** Je Ladeschritt, ob er fertig ist. */
  geladen: boolean[];
  /** Zellen der Karte, die die Welle freilegt. */
  ziele: () => Ziel[];
  /** Die Welle ist durch: die Karte darf ihre eigenen Sechsecke zeigen. */
  onGelandet: () => void;
}

export function Startbild({ geladen, ziele, onGelandet }: Props) {
  const [sichtbar, setSichtbar] = useState(!gezeigt);
  const [gestartet, setGestartet] = useState(false);
  const [mindestens, setMindestens] = useState(false);
  const [zuLange, setZuLange] = useState(false);
  const [phase, setPhase] = useState<"laden" | "welle" | "weg">("laden");
  const zeichen = useRef<HTMLDivElement>(null);
  const flaeche = useRef<HTMLCanvasElement>(null);
  const aktuell = useRef({ ziele, onGelandet });
  aktuell.current = { ziele, onGelandet };

  const fertig = geladen.filter(Boolean).length;
  const voll = mindestens && (fertig === geladen.length || zuLange);
  // Unterwegs läuft der Strich langsam auf den nächsten Schritt zu, ohne ihn zu erreichen.
  const anteil = voll ? 1 : gestartet ? Math.min((fertig + 0.9) / (geladen.length + 0.2), 0.92) : 0;

  useEffect(() => {
    gezeigt = true;
    // Erst nach dem ersten Zeichnen setzen, sonst gibt es keinen Übergang.
    const timer = [
      setTimeout(() => setGestartet(true), 30),
      setTimeout(() => setMindestens(true), MINDESTENS),
      setTimeout(() => setZuLange(true), HOECHSTENS),
    ];
    return () => timer.forEach(clearTimeout);
  }, []);

  useEffect(() => {
    if (!voll) return;
    const t = setTimeout(() => setPhase("welle"), AUSKLANG);
    return () => clearTimeout(t);
  }, [voll]);

  useEffect(() => {
    if (phase !== "welle") return;
    const landen = () => {
      aktuell.current.onGelandet();
      setPhase("weg");
    };
    const canvas = flaeche.current;
    const c = canvas?.getContext("2d");
    const ruhig = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const plaetze = c && !ruhig ? aktuell.current.ziele() : [];
    if (!canvas || !c || !plaetze.length || !zeichen.current) return landen();

    const dichte = window.devicePixelRatio || 1;
    canvas.width = window.innerWidth * dichte;
    canvas.height = window.innerHeight * dichte;
    c.scale(dichte, dichte);
    const rand = zeichen.current.getBoundingClientRect();
    const stil = getComputedStyle(canvas);
    const welle = {
      mitte: [rand.x + rand.width / 2, rand.y + rand.height / 2] as [number, number],
      // Der Pfad im SVG hat Radius 47 von 100.
      radius: rand.width * 0.47,
      grau: stil.getPropertyValue("--logo-grau"),
      akzent: stil.getPropertyValue("--logo-akzent"),
    };

    let beginn: number | null = null;
    let bild = requestAnimationFrame(function zeichnen(jetzt) {
      beginn ??= jetzt;
      wellenZeichnen(c, plaetze, welle, jetzt - beginn);
      if (jetzt - beginn < WELLENDAUER) bild = requestAnimationFrame(zeichnen);
    });
    // Fester Timer: In Hintergrund-Tabs steht requestAnimationFrame still.
    const t = setTimeout(landen, WELLENDAUER);
    return () => {
      cancelAnimationFrame(bild);
      clearTimeout(t);
    };
  }, [phase]);

  // Fester Timer statt transitionend: Das Ereignis fehlt z. B. in Hintergrund-Tabs.
  useEffect(() => {
    if (phase !== "weg") return;
    const t = setTimeout(() => setSichtbar(false), 500);
    return () => clearTimeout(t);
  }, [phase]);

  if (!sichtbar) return null;
  return (
    <div className={`startbild startbild--${phase}`} aria-hidden="true">
      <div className="startbild-grund">
        <div className="startbild-zeichen" ref={zeichen}>
          <svg className={voll ? "startbild-sechseck startbild-sechseck--voll" : "startbild-sechseck"} viewBox="0 0 100 100">
            <path d="M50 3L90.7 26.5V73.5L50 97L9.3 73.5V26.5Z" pathLength="1" style={{ strokeDashoffset: 1 - anteil }} />
          </svg>
          <Logo />
        </div>
        <p>RadiationAtlas</p>
      </div>
      <canvas className="startbild-welle" ref={flaeche} />
    </div>
  );
}
