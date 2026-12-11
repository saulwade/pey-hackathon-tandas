import { AbsoluteFill, random, useCurrentFrame } from "remotion";
import { C, FONT, io } from "../theme";

export const BEAT = 15; // 120 BPM a 30 fps

type Item = { b: number; text: string; accent?: string[]; size?: number; color?: string };

/** Frase centrada que entra enfocándose (blur → nítido), palabra por palabra; la anterior sale desenfocándose. */
const Phrase: React.FC<{ it: Item; f: number; end: number }> = ({ it, f, end }) => {
  const s0 = it.b * BEAT;
  const size = it.size ?? 120;
  const out = io(f, [end - 3, end + 4], [0, 1]);
  return (
    <div style={{ position: "absolute", inset: 0, display: "flex", alignItems: "center", justifyContent: "center", flexWrap: "wrap", alignContent: "center", gap: `0 ${size * 0.26}px`, padding: "0 200px", fontFamily: FONT, fontSize: size, fontWeight: 800, letterSpacing: -size * 0.03, color: C.ink, textAlign: "center", opacity: 1 - out, filter: `blur(${out * 14}px)`, scale: String(1 + out * 0.06) }}>
      {it.text.split(" ").map((w, i) => {
        const w0 = s0 - 2 + i * 3;
        return (
          <span key={i} style={{ display: "inline-block", opacity: io(f, [w0, w0 + 7], [0, 1]), filter: `blur(${io(f, [w0, w0 + 10], [18, 0])}px)`, scale: String(io(f, [w0, w0 + 14], [1.25, 1])), color: it.accent?.includes(w) ? (it.color ?? C.brand) : undefined }}>
            {w}
          </span>
        );
      })}
    </div>
  );
};

export const Kinetic: React.FC<{ items: Item[]; children?: React.ReactNode }> = ({ items, children }) => {
  const f = useCurrentFrame();
  const idx = items.reduce((acc, it, i) => (f >= it.b * BEAT ? i : acc), -1);
  return (
    <AbsoluteFill>
      {children}
      {items.map((it, i) => {
        const end = i + 1 < items.length ? items[i + 1].b * BEAT : 99999;
        if (i !== idx && !(i === idx - 1 && f < items[idx].b * BEAT + 5)) return null;
        return <Phrase key={i} it={it} f={f} end={end} />;
      })}
    </AbsoluteFill>
  );
};

/* ───────── Intro: preguntas del chat de la tanda, burbujas flotando en profundidad ───────── */
const BUBBLES = [
  "¿Ya pagaste? 👀", "Te mando captura 🙏", "¿Quién falta?", "¿A qué cuenta era?", "Yo ya deposité… creo",
  "¿Me confirmas?", "Mañana sin falta 😅", "¿Ya llegó?", "¿Cuánto era?", "No me aparece 🤔", "¿Quién recibe hoy?", "Ya te transferí",
];
export const INTRO_ITEMS: Item[] = [
  { b: 0, text: "¿Ya pagaste?", accent: ["pagaste?"] },
  { b: 3, text: "¿Quién falta?", accent: ["falta?"] },
  { b: 6, text: "Te mando captura…", accent: ["captura…"] },
  { b: 9, text: "¿A qué cuenta era?", accent: ["cuenta"] },
  { b: 12, text: "En una tanda, alguien guarda tu dinero.", size: 96, accent: ["guarda"] },
  { b: 16, text: "Y tú solo confías.", size: 120, accent: ["confías."] },
];
export const IntroScene: React.FC = () => {
  const f = useCurrentFrame();
  const fadeAll = io(f, [12 * BEAT - 4, 12 * BEAT + 8], [1, 0.3]);
  return (
    <Kinetic items={INTRO_ITEMS}>
      {BUBBLES.map((t, i) => {
        const appear = Math.floor(i * 1.05) * BEAT + 4;
        const z = random(`z${i}`); // 0 = lejos, 1 = cerca
        const ang = (i / BUBBLES.length) * Math.PI * 2 + random(`a${i}`) * 0.5;
        const rx = 560 + z * 160, ry = 330 + z * 80;
        const x = 960 + Math.cos(ang) * rx + (f - appear) * (random(`dx${i}`) - 0.5) * 0.8;
        const y = 540 + Math.sin(ang) * ry - (f - appear) * (0.3 + z * 0.4);
        const p = io(f, [appear, appear + 12], [0, 1]);
        if (f < appear) return null;
        return (
          <div key={i} style={{ position: "absolute", left: x, top: y, translate: "-50% -50%", padding: `${14 + z * 8}px ${22 + z * 10}px`, borderRadius: 26, background: i % 4 === 3 ? C.brandSoft : "#fff", boxShadow: "0 14px 34px rgba(30,27,24,.10)", fontFamily: FONT, fontWeight: 700, fontSize: 22 + z * 14, color: C.ink, whiteSpace: "nowrap", opacity: p * (0.35 + z * 0.55) * fadeAll, scale: String((0.6 + 0.4 * p) * (0.75 + z * 0.4)), filter: `blur(${(1 - z) * 4}px)` }}>
            {t}
          </div>
        );
      })}
    </Kinetic>
  );
};

/* ───────── Ruptura: "Sin…" un golpe por cada 2 beats ───────── */
export const SIN_ITEMS: Item[] = [
  { b: 0, text: "Sin capturas.", accent: ["capturas."] },
  { b: 2, text: "Sin dudas.", accent: ["dudas."] },
  { b: 4, text: "Sin intermediarios.", accent: ["intermediarios."] },
  { b: 6, text: "Con evidencia.", accent: ["evidencia."], color: C.jade },
];
export const SinScene: React.FC = () => <Kinetic items={SIN_ITEMS} />;
