import { random } from "remotion";
import { C, FONT, io, pop } from "../theme";

/** QR ilustrativo (patrón determinista con marcas de posición; no es un cobro real). */
export const FakeQR: React.FC<{ size: number }> = ({ size }) => {
  const n = 25;
  const cell = size / n;
  const finder = (r: number, c: number) => {
    const inBox = (r0: number, c0: number) => r >= r0 && r < r0 + 7 && c >= c0 && c < c0 + 7;
    for (const [r0, c0] of [[0, 0], [0, n - 7], [n - 7, 0]]) {
      if (inBox(r0, c0)) {
        const rr = r - r0, cc = c - c0;
        const ring = rr === 0 || rr === 6 || cc === 0 || cc === 6;
        const core = rr >= 2 && rr <= 4 && cc >= 2 && cc <= 4;
        return ring || core ? 1 : 0;
      }
    }
    return -1;
  };
  const rects: React.ReactNode[] = [];
  for (let r = 0; r < n; r++)
    for (let c = 0; c < n; c++) {
      const fnd = finder(r, c);
      const on = fnd === -1 ? random(`qr-${r}-${c}`) > 0.52 : fnd === 1;
      if (on) rects.push(<rect key={`${r}-${c}`} x={c * cell} y={r * cell} width={cell + 0.4} height={cell + 0.4} rx={cell * 0.18} />);
    }
  return (
    <svg width={size} height={size} fill={C.ink}>
      {rects}
    </svg>
  );
};

/** Palomita en círculo verde con anillos que se expanden. */
export const SuccessCheck: React.FC<{ frame: number; start: number; size: number }> = ({ frame, start, size }) => {
  const s = pop(frame, start, 16);
  const draw = io(frame, [start + 6, start + 18], [0, 1]);
  return (
    <div style={{ position: "relative", width: size, height: size }}>
      {[0, 1].map((k) => {
        const p = io(frame, [start + k * 5, start + 26 + k * 5], [0, 1]);
        return (
          <div
            key={k}
            style={{
              position: "absolute",
              inset: 0,
              borderRadius: "50%",
              border: `${6 - k * 2}px solid ${C.jade}`,
              scale: String(0.6 + p * (0.9 + k * 0.4)),
              opacity: (1 - p) * 0.7,
            }}
          />
        );
      })}
      <div
        style={{
          position: "absolute",
          inset: 0,
          borderRadius: "50%",
          background: C.jade,
          scale: String(s),
          boxShadow: "0 20px 50px rgba(11,114,87,.35)",
          display: "grid",
          placeItems: "center",
        }}
      >
        <svg width={size * 0.5} height={size * 0.5} viewBox="0 0 24 24">
          <path d="M5 12.5l4.5 4.5L19 7.5" stroke="#fff" strokeWidth={3} strokeLinecap="round" strokeLinejoin="round" fill="none" strokeDasharray={22} strokeDashoffset={22 * (1 - draw)} />
        </svg>
      </div>
    </div>
  );
};

/** Confeti determinista (colores de marca). */
export const Confetti: React.FC<{ frame: number; start: number; x: number; y: number; count?: number }> = ({ frame, start, x, y, count = 70 }) => {
  const t = frame - start;
  if (t < 0 || t > 70) return null;
  const colors = [C.brand, C.jade, "#E9B308", C.brandSoft, "#1F4FB8"];
  return (
    <>
      {Array.from({ length: count }).map((_, i) => {
        const a = random(`a${i}`) * Math.PI * 2;
        const v = 9 + random(`v${i}`) * 16;
        const px = x + Math.cos(a) * v * t * 1.1;
        const py = y + Math.sin(a) * v * t * 0.9 + 0.45 * t * t;
        const rot = random(`r${i}`) * 360 + t * 14;
        const w = 10 + random(`w${i}`) * 10;
        return (
          <div
            key={i}
            style={{
              position: "absolute",
              left: px,
              top: py,
              width: w,
              height: w * 0.45,
              borderRadius: 3,
              background: colors[i % colors.length],
              rotate: `${rot}deg`,
              opacity: io(t, [45, 70], [1, 0]),
            }}
          />
        );
      })}
    </>
  );
};

/** Texto cinético: cada palabra sube y aparece escalonada (~0.08 s). */
export const Words: React.FC<{
  text: string;
  frame: number;
  start: number;
  size: number;
  color?: string;
  weight?: number;
  stagger?: number;
  highlight?: string[];
}> = ({ text, frame, start, size, color = C.ink, weight = 800, stagger = 3, highlight = [] }) => (
  <div style={{ fontFamily: FONT, fontSize: size, fontWeight: weight, color, letterSpacing: -size * 0.025, lineHeight: 1.04, display: "flex", flexWrap: "wrap", gap: `0 ${size * 0.26}px` }}>
    {text.split(" ").map((w, i) => {
      const s0 = start + i * stagger;
      return (
        <span key={i} style={{ display: "inline-block", paddingBottom: size * 0.08 }}>
          <span
            style={{
              display: "inline-block",
              translate: `0 ${io(frame, [s0, s0 + 14], [size * 0.7, 0])}px`,
              filter: `blur(${io(frame, [s0, s0 + 12], [size * 0.12, 0])}px)`,
              opacity: io(frame, [s0, s0 + 8], [0, 1]),
              color: highlight.includes(w) ? C.brand : undefined,
            }}
          >
            {w}
          </span>
        </span>
      );
    })}
  </div>
);
