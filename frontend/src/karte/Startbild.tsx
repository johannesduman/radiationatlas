/**
 * Start image on the first visit to the map: logo and name, a hexagon runs around
 * once as a loading bar. Then it runs outward as a measurement wave, the cells
 * of the map appear and the start image fades out.
 */
import { useEffect, useRef, useState } from "react";
import { Logo } from "../components/Logo";
import { WELLENDAUER, wellenZeichnen, type Ziel } from "./welle";

/** At least this long, otherwise the start image just flashes when loading is fast. */
const MINDESTENS = 600;
/** After this the start image gives way even if the map is still loading. */
const HOECHSTENS = 8000;
/** Time to close the hexagon (0.6 s in the CSS) and let it stand briefly. */
const AUSKLANG = 800;

/** Only once per page load, not on "Zurück zur Karte". */
let gezeigt = false;

/** false once the start image has already run in this page load. */
export const startbildSteht = () => !gezeigt;

interface Props {
  /** For each loading step, whether it is finished. */
  geladen: boolean[];
  /** Cells of the map that the wave reveals. */
  ziele: () => Ziel[];
  /** The wave has passed: the map may show its own hexagons. */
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
  // In between, the line moves slowly toward the next step without reaching it.
  const anteil = voll ? 1 : gestartet ? Math.min((fertig + 0.9) / (geladen.length + 0.2), 0.92) : 0;

  useEffect(() => {
    gezeigt = true;
    // Only set after the first paint, otherwise there is no transition.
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
      // The path in the SVG has radius 47 of 100.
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
    // Fixed timer: requestAnimationFrame stands still in background tabs.
    const t = setTimeout(landen, WELLENDAUER);
    return () => {
      cancelAnimationFrame(bild);
      clearTimeout(t);
    };
  }, [phase]);

  // Fixed timer instead of transitionend: the event is missing e.g. in background tabs.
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
