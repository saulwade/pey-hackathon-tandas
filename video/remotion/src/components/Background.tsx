import { AbsoluteFill, useCurrentFrame } from "remotion";
import { C } from "../theme";

/** Fondo fijo (vive fuera de las transiciones): crema con manchas suaves que derivan y retícula de puntos. */
export const Background: React.FC = () => {
  const f = useCurrentFrame();
  const drift = (speed: number, amp: number, phase = 0) => Math.sin(f / speed + phase) * amp;
  return (
    <AbsoluteFill style={{ backgroundColor: C.bg, overflow: "hidden" }}>
      <div
        style={{
          position: "absolute",
          width: 1100,
          height: 1100,
          left: -260 + drift(70, 40),
          top: -420 + drift(90, 30, 1),
          borderRadius: "50%",
          background: `radial-gradient(circle, ${C.brandSoft} 0%, rgba(251,227,236,0) 65%)`,
        }}
      />
      <div
        style={{
          position: "absolute",
          width: 1000,
          height: 1000,
          right: -300 + drift(80, 50, 2),
          bottom: -460 + drift(60, 30),
          borderRadius: "50%",
          background: `radial-gradient(circle, ${C.jadeSoft} 0%, rgba(219,242,232,0) 65%)`,
        }}
      />
      <AbsoluteFill
        style={{
          backgroundImage: `radial-gradient(${C.line} 1.6px, transparent 1.6px)`,
          backgroundSize: "36px 36px",
          backgroundPosition: `${f * 0.25}px ${f * 0.15}px`,
          opacity: 0.55,
        }}
      />
    </AbsoluteFill>
  );
};
