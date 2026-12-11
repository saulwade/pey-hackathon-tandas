import { AbsoluteFill } from "remotion";
import type { TransitionPresentation, TransitionPresentationComponentProps } from "@remotion/transitions";
import { FakeQR, SuccessCheck } from "./Bits";
import { AppHeader, Phone } from "./Phone";
import { C, FONT, io, pop } from "../theme";

/** Número de paso en círculo guinda + etiqueta. */
export const Step: React.FC<{ n: number; label: string; frame: number; start?: number }> = ({ n, label, frame, start = 0 }) => {
  const p = pop(frame, start, 16);
  return (
    <div style={{ display: "flex", alignItems: "center", gap: 18, fontFamily: FONT, opacity: Math.min(1, p * 1.5) }}>
      <div style={{ width: 62, height: 62, borderRadius: 20, background: C.brand, color: "#fff", display: "grid", placeItems: "center", fontSize: 34, fontWeight: 900, scale: String(0.5 + 0.5 * p), rotate: `${(1 - p) * -25}deg`, boxShadow: "0 10px 24px rgba(176,23,79,.28)" }}>{n}</div>
      <div style={{ fontSize: 30, fontWeight: 800, letterSpacing: 5, color: C.brand, translate: `${(1 - p) * -30}px 0` }}>{label}</div>
    </div>
  );
};

/** Avatar redondo con inicial. */
export const Avatar: React.FC<{ name: string; size?: number; color?: string; style?: React.CSSProperties }> = ({ name, size = 84, color = C.brand, style }) => (
  <div style={{ width: size, height: size, borderRadius: "50%", background: color, color: "#fff", display: "grid", placeItems: "center", fontFamily: FONT, fontWeight: 900, fontSize: size * 0.42, boxShadow: "0 12px 28px rgba(30,27,24,.16)", border: "4px solid #fff", ...style }}>
    {name[0]}
  </div>
);

/** Celular chico que pasa de QR a "pagado". */
export const MiniPay: React.FC<{ frame: number; paidAt: number; name: string; amount: string }> = ({ frame, paidAt, name, amount }) => {
  const paid = frame >= paidAt;
  const qr = io(frame, [paidAt - 4, paidAt + 6], [1, 0]);
  const scan = io(frame, [paidAt - 26, paidAt - 4], [0, 1], (x) => x);
  return (
    <Phone>
      <AppHeader />
      <div style={{ margin: "26px 22px 0", background: C.surface, borderRadius: 26, padding: "24px 20px", textAlign: "center", boxShadow: "0 6px 18px rgba(30,27,24,.06)" }}>
        <div style={{ fontSize: 17, fontWeight: 800, letterSpacing: 3, color: C.brand }}>CUOTA DE {name.toUpperCase()}</div>
        <div style={{ fontSize: 66, fontWeight: 900, letterSpacing: -1.5, color: paid ? C.jade : C.ink }}>{amount}</div>
        <div style={{ position: "relative", height: 300, display: "grid", placeItems: "center" }}>
          <div style={{ position: "absolute", padding: 16, borderRadius: 20, border: `2px solid ${C.line}`, background: "#fff", opacity: qr, scale: String(0.4 + 0.6 * qr) }}>
            <FakeQR size={230} />
            <div style={{ position: "absolute", left: 8, right: 8, top: 16 + scan * 230, height: 4, borderRadius: 4, background: C.brand, boxShadow: `0 0 16px ${C.brand}`, opacity: scan > 0 && scan < 1 ? 0.85 : 0 }} />
          </div>
          {paid && <SuccessCheck frame={frame} start={paidAt} size={180} />}
        </div>
        <div style={{ marginTop: 14, height: 58, borderRadius: 16, display: "grid", placeItems: "center", fontSize: 23, fontWeight: 800, background: paid ? C.jadeSoft : C.amberSoft, color: paid ? C.jade : C.amber }}>
          {paid ? "¡Pagada!" : "Esperando pago…"}
        </div>
      </div>
    </Phone>
  );
};

/** Tarjeta blanca redondeada. */
export const Card: React.FC<{ children: React.ReactNode; style?: React.CSSProperties }> = ({ children, style }) => (
  <div style={{ background: C.surface, borderRadius: 32, boxShadow: "0 24px 60px rgba(30,27,24,.10), 0 4px 12px rgba(30,27,24,.05)", fontFamily: FONT, color: C.ink, ...style }}>{children}</div>
);

/** Transición: la escena nueva se abre en un círculo desde el centro. */
const CircleReveal: React.FC<TransitionPresentationComponentProps<Record<string, never>>> = ({ children, presentationDirection, presentationProgress }) => {
  if (presentationDirection === "exiting") return <AbsoluteFill>{children}</AbsoluteFill>;
  return <AbsoluteFill style={{ clipPath: `circle(${presentationProgress * 75}% at 50% 52%)` }}>{children}</AbsoluteFill>;
};
export const circleReveal = (): TransitionPresentation<Record<string, never>> => ({ component: CircleReveal, props: {} });

/** Transición: empuje con zoom (la saliente se aleja y se desvanece, la entrante llega desde abajo). */
const ZoomPush: React.FC<TransitionPresentationComponentProps<Record<string, never>>> = ({ children, presentationDirection, presentationProgress: p }) => {
  if (presentationDirection === "exiting")
    return <AbsoluteFill style={{ scale: String(1 - 0.12 * p), opacity: 1 - p, filter: `blur(${p * 8}px)` }}>{children}</AbsoluteFill>;
  return <AbsoluteFill style={{ scale: String(1.12 - 0.12 * p), opacity: p, translate: `0 ${(1 - p) * 80}px` }}>{children}</AbsoluteFill>;
};
export const zoomPush = (): TransitionPresentation<Record<string, never>> => ({ component: ZoomPush, props: {} });
