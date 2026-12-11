import { AbsoluteFill, useCurrentFrame } from "remotion";
import { AppHeader, Phone } from "../components/Phone";
import { Confetti, Words } from "../components/Bits";
import { C, FONT, io, pop } from "../theme";

export const LEDGER = { rows: [15, 30, 45], complete: 60, toast: 45 };
const PEOPLE = ["Ana G.", "Beto R.", "Caro M."];

/** Escena 2: el libro de la ronda se va llenando en vivo hasta "¡Ronda completa!". */
export const LedgerScene: React.FC = () => {
  const f = useCurrentFrame();
  const paidCount = LEDGER.rows.filter((s) => f >= s).length;
  const fill = io(f, [LEDGER.rows[0], LEDGER.rows[2] + 8], [0, 1]);
  const done = f >= LEDGER.complete;
  const toastIn = pop(f, LEDGER.toast, 14) * io(f, [LEDGER.toast + 40, LEDGER.toast + 50], [1, 0]);
  const camera = io(f, [0, 115], [1.04, 1], (x) => x);
  return (
    <AbsoluteFill style={{ scale: String(camera) }}>
      <Phone style={{ left: 250, top: 98, transform: `perspective(2200px) rotateY(${io(f, [0, 128], [26, 8])}deg) rotateX(${io(f, [0, 128], [8, 2])}deg)` }}>
        <AppHeader />
        <div style={{ margin: "24px 22px 0", background: C.surface, borderRadius: 26, padding: "22px 20px", boxShadow: "0 6px 18px rgba(30,27,24,.06)" }}>
          <div style={{ fontSize: 26, fontWeight: 900, letterSpacing: -0.4 }}>Cuotas de la ronda 1</div>
          <div style={{ marginTop: 14, height: 14, borderRadius: 10, background: C.bg2, overflow: "hidden" }}>
            <div style={{ width: `${fill * 100}%`, height: "100%", borderRadius: 10, background: done ? "#C9A227" : C.jade }} />
          </div>
          <div style={{ display: "flex", justifyContent: "space-between", marginTop: 10, fontSize: 17, fontWeight: 700, color: C.ink2 }}>
            <span>${paidCount}.00 de $3.00</span>
            <span>{paidCount} de 3 pagaron</span>
          </div>
          {PEOPLE.map((name, i) => {
            const on = f >= LEDGER.rows[i];
            const p = pop(f, LEDGER.rows[i], 14);
            return (
              <div key={name} style={{ display: "flex", alignItems: "center", gap: 14, padding: "16px 6px", borderTop: i ? `1px solid ${C.line}` : "none", marginTop: i ? 0 : 14, background: on ? `rgba(219,242,232,${0.9 * io(f, [LEDGER.rows[i], LEDGER.rows[i] + 10], [0, 1])})` : "transparent", borderRadius: 14 }}>
                <div style={{ width: 44, height: 44, borderRadius: 14, display: "grid", placeItems: "center", fontWeight: 900, fontSize: 20, background: on ? C.jade : C.bg2, color: on ? "#fff" : C.ink2, scale: String(on ? 0.85 + 0.15 * p : 1) }}>
                  {on ? "✓" : i + 2}
                </div>
                <div style={{ flex: 1 }}>
                  <div style={{ fontSize: 21, fontWeight: 800 }}>{name}</div>
                  <div style={{ fontSize: 15, color: on ? C.jade : C.ink3, fontWeight: 700 }}>{on ? "Pagó · rastreo ✓" : "Pendiente"}</div>
                </div>
                <div style={{ fontSize: 15, fontWeight: 800, padding: "6px 12px", borderRadius: 20, background: on ? C.jadeSoft : C.amberSoft, color: on ? C.jade : C.amber }}>{on ? "Pagada" : "Pendiente"}</div>
              </div>
            );
          })}
        </div>
        <div style={{ margin: "20px 22px", height: 64, borderRadius: 20, display: "grid", placeItems: "center", fontSize: 23, fontWeight: 900, background: done ? C.goldSoft : C.bg2, color: done ? C.gold : C.ink3, scale: String(done ? 0.92 + 0.08 * pop(f, LEDGER.complete, 16) : 1), border: done ? "2px solid #E9C84A" : "2px solid transparent" }}>
          {done ? "🎉 ¡Ronda completa!" : "Juntando cuotas…"}
        </div>
        {/* aviso que llega a todos los celulares */}
        <div style={{ position: "absolute", left: 16, right: 16, top: 56, padding: "14px 16px", borderRadius: 20, background: "rgba(30,27,24,.92)", color: "#fff", fontSize: 17, fontWeight: 700, display: "flex", gap: 12, alignItems: "center", translate: `0 ${(toastIn - 1) * 120}px`, opacity: toastIn }}>
          <span style={{ width: 34, height: 34, borderRadius: 10, background: C.jade, display: "grid", placeItems: "center" }}>✓</span>
          Caro M. pagó su cuota
        </div>
        <Confetti frame={f} start={LEDGER.complete} x={195} y={600} />
      </Phone>

      <div style={{ position: "absolute", left: 870, top: 360, width: 900 }}>
        <Words text="Todos ven quién ya pagó," frame={f} start={6} size={92} />
        <Words text="en vivo." frame={f} start={14} size={92} highlight={["vivo."]} />
        <div style={{ marginTop: 34, fontFamily: FONT, fontWeight: 700, fontSize: 38, color: C.ink2, opacity: io(f, [30, 42], [0, 1]), translate: `0 ${io(f, [30, 44], [24, 0])}px` }}>
          Sin teléfonos ni CLABEs a la vista.
        </div>
      </div>
    </AbsoluteFill>
  );
};
