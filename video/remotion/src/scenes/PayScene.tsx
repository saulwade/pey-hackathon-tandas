import { AbsoluteFill, useCurrentFrame } from "remotion";
import { AppHeader, Phone } from "../components/Phone";
import { FakeQR, SuccessCheck, Words } from "../components/Bits";
import { C, FONT, io, pop } from "../theme";

export const PAY = { scanStart: 30, scanEnd: 56, paid: 60 };

/** Escena 1 (gancho): la cuota se paga con CoDi y la pantalla se pone verde. */
export const PayScene: React.FC = () => {
  const f = useCurrentFrame();
  const enter = pop(f, 0, 22);
  const paid = f >= PAY.paid;
  const qrOut = io(f, [PAY.paid - 4, PAY.paid + 6], [1, 0]);
  const scanY = io(f, [PAY.scanStart, PAY.scanEnd], [0, 1], (x) => x);
  const camera = io(f, [0, 105], [1, 1.06], (x) => x);
  return (
    <AbsoluteFill style={{ scale: String(camera) }}>
      {/* texto */}
      <div style={{ position: "absolute", left: 170, top: 330, width: 820 }}>
        <div style={{ fontFamily: FONT, fontWeight: 800, fontSize: 30, letterSpacing: 6, color: C.brand, opacity: io(f, [4, 14], [0, 1]), marginBottom: 22 }}>
          TU CUOTA DE LA TANDA
        </div>
        <Words text="Pagas tu cuota" frame={f} start={8} size={112} />
        <Words text="con CoDi." frame={f} start={14} size={112} highlight={["CoDi."]} />
        <div style={{ marginTop: 34, fontFamily: FONT, fontWeight: 700, fontSize: 40, color: C.jade, opacity: io(f, [PAY.paid + 8, PAY.paid + 20], [0, 1]), translate: `0 ${io(f, [PAY.paid + 8, PAY.paid + 22], [24, 0])}px` }}>
          ✓ Llega en segundos. Sin capturas.
        </div>
      </div>

      {/* celular */}
      <Phone style={{ left: 1240, top: 98, translate: `0 ${(1 - enter) * 140}px`, opacity: enter, transform: `perspective(2200px) rotateY(${io(f, [0, 120], [-32, -6])}deg) rotateX(${io(f, [0, 120], [10, 2])}deg)` }}>
        <AppHeader />
        <div style={{ margin: "26px 22px 0", background: C.surface, borderRadius: 26, padding: "26px 22px", boxShadow: "0 6px 18px rgba(30,27,24,.06)", textAlign: "center" }}>
          <div style={{ fontSize: 15, fontWeight: 800, letterSpacing: 3, color: C.brand }}>TU CUOTA CODI</div>
          <div style={{ fontSize: 60, fontWeight: 900, letterSpacing: -1.5, color: paid ? C.jade : C.ink, marginTop: 4 }}>$1.00</div>
          <div style={{ fontSize: 17, color: C.ink2, fontWeight: 600 }}>Ronda 1 · para <b>Saul W.</b></div>

          <div style={{ position: "relative", height: 300, marginTop: 18, display: "grid", placeItems: "center" }}>
            <div style={{ position: "absolute", padding: 18, background: "#fff", borderRadius: 22, border: `2px solid ${C.line}`, scale: String(0.4 + qrOut * 0.6), opacity: qrOut }}>
              <FakeQR size={236} />
              <div style={{ position: "absolute", left: 10, right: 10, top: 18 + scanY * 236, height: 4, borderRadius: 4, background: C.brand, boxShadow: `0 0 18px ${C.brand}`, opacity: f >= PAY.scanStart && f <= PAY.scanEnd ? 0.85 : 0 }} />
            </div>
            {paid && <SuccessCheck frame={f} start={PAY.paid} size={170} />}
          </div>

          <div style={{ marginTop: 18, height: 54, borderRadius: 16, display: "grid", placeItems: "center", fontSize: 21, fontWeight: 800, background: paid ? C.jadeSoft : C.amberSoft, color: paid ? C.jade : C.amber }}>
            {paid ? "¡Listo! Tu pago llegó" : `Esperando tu pago${".".repeat(1 + (Math.floor(f / 8) % 3))}`}
          </div>
        </div>
        <div style={{ margin: "18px 30px", fontSize: 15, color: C.ink3, fontWeight: 600, textAlign: "center" }}>
          🔒 Tu dinero va directo a la cuenta de quien recibe.
        </div>
      </Phone>
    </AbsoluteFill>
  );
};
