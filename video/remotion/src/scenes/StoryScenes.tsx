import { AbsoluteFill, useCurrentFrame } from "remotion";
import { Words } from "../components/Bits";
import { Avatar, Card } from "../components/More";
import { Logo } from "../components/Phone";
import { C, FONT, io, pop } from "../theme";

/* ───────── Problema: el chat de la tanda ───────── */
export const PROBLEM = { msgs: [16, 34, 52, 70, 88], doubt: 104, line2: 118 };
const CHAT = [
  { who: "Ana", text: "¿Ya pagaste la tanda? 👀", me: false },
  { who: "Beto", text: "Ahorita te mando captura 🙏", me: false },
  { who: "Caro", text: "¿Quién falta?", me: false },
  { who: "Tú", text: "Yo ya deposité… creo", me: true },
  { who: "Ana", text: "¿A qué cuenta era? 😅", me: false },
];
export const ProblemScene: React.FC = () => {
  const f = useCurrentFrame();
  const shake = f >= PROBLEM.doubt && f < PROBLEM.doubt + 12 ? Math.sin(f * 2.2) * 6 * (1 - (f - PROBLEM.doubt) / 12) : 0;
  return (
    <AbsoluteFill>
      <div style={{ position: "absolute", left: 170, top: 330, width: 820 }}>
        <Words text="En una tanda," frame={f} start={4} size={104} />
        <Words text="alguien guarda tu dinero." frame={f} start={10} size={104} />
        <div style={{ marginTop: 30 }}>
          <Words text="Y tú solo confías." frame={f} start={PROBLEM.line2} size={64} weight={800} color={C.brand} />
        </div>
      </div>
      <Card style={{ position: "absolute", left: 1110, top: 170, width: 640, height: 740, padding: "30px 28px", background: "#F3EEE6", translate: `${shake}px 0`, overflow: "hidden" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 14, paddingBottom: 18, borderBottom: `2px solid ${C.line}` }}>
          <div style={{ width: 54, height: 54, borderRadius: 18, background: C.amberSoft, display: "grid", placeItems: "center", fontSize: 30 }}>💸</div>
          <div>
            <div style={{ fontSize: 26, fontWeight: 900 }}>Tanda de la oficina</div>
            <div style={{ fontSize: 18, color: C.ink3, fontWeight: 700 }}>5 integrantes</div>
          </div>
        </div>
        <div style={{ display: "flex", flexDirection: "column", gap: 16, marginTop: 24 }}>
          {CHAT.map((m, i) => {
            const p = pop(f, PROBLEM.msgs[i], 14);
            return (
              <div key={i} style={{ alignSelf: m.me ? "flex-end" : "flex-start", maxWidth: 460, opacity: Math.min(1, p * 2), scale: String(0.6 + 0.4 * p), transformOrigin: m.me ? "right bottom" : "left bottom", translate: `0 ${(1 - p) * 30}px` }}>
                {!m.me && <div style={{ fontSize: 17, fontWeight: 800, color: C.brand, margin: "0 0 4px 12px" }}>{m.who}</div>}
                <div style={{ padding: "16px 22px", borderRadius: 24, borderBottomLeftRadius: m.me ? 24 : 6, borderBottomRightRadius: m.me ? 6 : 24, background: m.me ? C.brandSoft : "#fff", fontSize: 27, fontWeight: 700, boxShadow: "0 4px 12px rgba(30,27,24,.06)" }}>{m.text}</div>
              </div>
            );
          })}
        </div>
      </Card>
      {/* signos de duda */}
      {["?", "?", "?"].map((q, i) => {
        const p = pop(f, PROBLEM.doubt + i * 4, 14);
        const pos = [[1060, 150], [1760, 260], [1700, 860]][i];
        return <div key={i} style={{ position: "absolute", left: pos[0], top: pos[1], fontFamily: FONT, fontSize: 120, fontWeight: 900, color: C.brand, opacity: p, scale: String(p), rotate: `${(i - 1) * 14}deg` }}>{q}</div>;
      })}
    </AbsoluteFill>
  );
};

/* ───────── Dato: 1 de cada 5 ───────── */
export const STAT = { people: 8, highlight: 34, text: 44 };
const Person: React.FC<{ color: string; size: number }> = ({ color, size }) => (
  <svg width={size} height={size * 1.25} viewBox="0 0 40 50">
    <circle cx="20" cy="12" r="10" fill={color} />
    <path d="M2 50c0-12 8-21 18-21s18 9 18 21z" fill={color} />
  </svg>
);
export const StatScene: React.FC = () => {
  const f = useCurrentFrame();
  const hl = pop(f, STAT.highlight, 18);
  return (
    <AbsoluteFill style={{ alignItems: "center", justifyContent: "center" }}>
      <div style={{ display: "flex", gap: 46, alignItems: "flex-end", marginTop: -120 }}>
        {[0, 1, 2, 3, 4].map((i) => {
          const p = pop(f, STAT.people + i * 4, 16);
          const isOne = i === 2;
          return (
            <div key={i} style={{ opacity: p, translate: `0 ${(1 - p) * 60}px`, scale: String(isOne ? 1 + 0.25 * hl : 1 - 0.08 * hl) }}>
              <Person color={isOne && f >= STAT.highlight ? C.brand : "#D9CBB6"} size={130} />
            </div>
          );
        })}
      </div>
      <div style={{ marginTop: 60, textAlign: "center", display: "flex", flexDirection: "column", alignItems: "center" }}>
        <Words text="1 de cada 5 adultos" frame={f} start={STAT.text} size={104} highlight={["1", "5"]} />
        <Words text="en México participa en tandas." frame={f} start={STAT.text + 8} size={64} weight={700} color={C.ink2} stagger={2} />
      </div>
      <div style={{ position: "absolute", bottom: 90, fontFamily: FONT, fontSize: 24, fontWeight: 700, color: C.ink3, opacity: io(f, [STAT.text + 20, STAT.text + 34], [0, 1]) }}>
        Fuente: Encuesta Nacional de Inclusión Financiera (ENIF) 2024, INEGI · CNBV
      </div>
    </AbsoluteFill>
  );
};

/* ───────── Revelación de marca ───────── */
export const REVEAL = { logo: 4, name: 22, tag: 38 };
export const RevealScene: React.FC = () => {
  const f = useCurrentFrame();
  const lp = pop(f, REVEAL.logo, 20);
  return (
    <AbsoluteFill style={{ background: C.brand, alignItems: "center", justifyContent: "center", overflow: "hidden" }}>
      {/* anillos suaves */}
      {[0, 1, 2].map((k) => (
        <div key={k} style={{ position: "absolute", width: 600 + k * 380, height: 600 + k * 380, borderRadius: "50%", border: "2px solid rgba(255,255,255,.10)", scale: String(io(f, [0, 40 + k * 10], [0.6, 1]) + f * 0.0015) }} />
      ))}
      <div style={{ width: 200, height: 200, borderRadius: 60, background: "#fff", display: "grid", placeItems: "center", scale: String(lp), rotate: `${(1 - lp) * -90}deg`, boxShadow: "0 30px 80px rgba(0,0,0,.25)" }}>
        <Logo size={140} color={C.brand} progress={io(f, [REVEAL.logo + 4, REVEAL.logo + 30], [0, 1])} />
      </div>
      <div style={{ marginTop: 44, fontFamily: FONT, fontSize: 130, fontWeight: 700, color: "#fff", letterSpacing: -3, opacity: io(f, [REVEAL.name, REVEAL.name + 10], [0, 1]), translate: `0 ${io(f, [REVEAL.name, REVEAL.name + 16], [40, 0])}px` }}>
        Tanda <span style={{ fontWeight: 900 }}>Clara</span>
      </div>
      <div style={{ marginTop: 10 }}>
        <Words text="Tandas con CoDi. Sin custodia." frame={f} start={REVEAL.tag} size={56} weight={700} color="rgba(255,255,255,.92)" stagger={3} />
      </div>
    </AbsoluteFill>
  );
};

/* ───────── Pruebas de confianza ───────── */
export const PROOF = { cards: [14, 22, 30, 38] };
const PROOFS = [
  { icon: "🔏", title: "Webhook firmado", sub: "Pey avisa; verificamos la firma y confirmamos con su API." },
  { icon: "🧾", title: "Clave de rastreo", sub: "Cada cuota pagada queda con su comprobante SPEI." },
  { icon: "🙈", title: "Datos protegidos", sub: "El libro público no muestra teléfonos ni CLABEs." },
  { icon: "✅", title: "620 pruebas", sub: "Automáticas, en verde, más casos de ataque." },
];
export const ProofScene: React.FC = () => {
  const f = useCurrentFrame();
  return (
    <AbsoluteFill>
      <div style={{ position: "absolute", left: 170, top: 130 }}>
        <Words text="Con evidencia," frame={f} start={2} size={96} />
        <Words text="no con capturas." frame={f} start={8} size={96} highlight={["evidencia,", "capturas."]} />
      </div>
      <div style={{ position: "absolute", left: 170, top: 420, display: "grid", gridTemplateColumns: "760px 760px", gap: 40 }}>
        {PROOFS.map((p, i) => {
          const s = pop(f, PROOF.cards[i], 16);
          const count = i === 3 ? Math.round(io(f, [PROOF.cards[i], PROOF.cards[i] + 30], [0, 620])) : null;
          return (
            <Card key={i} style={{ padding: "32px 36px", display: "flex", gap: 26, alignItems: "center", opacity: Math.min(1, s * 1.6), scale: String(0.85 + 0.15 * s), translate: `0 ${(1 - s) * 50}px` }}>
              <div style={{ width: 96, height: 96, borderRadius: 28, background: i === 3 ? C.jadeSoft : C.brandSoft, display: "grid", placeItems: "center", fontSize: 50, flexShrink: 0 }}>{p.icon}</div>
              <div>
                <div style={{ fontSize: 42, fontWeight: 900, letterSpacing: -0.8, color: i === 3 ? C.jade : C.ink }}>{count !== null ? `${count} pruebas` : p.title}</div>
                <div style={{ fontSize: 25, fontWeight: 600, color: C.ink2, marginTop: 4 }}>{p.sub}</div>
              </div>
            </Card>
          );
        })}
      </div>
    </AbsoluteFill>
  );
};

/* ───────── Invitar: la liga llega a los demás ───────── */
export const INVITE = { tap: 40, fly: 48, land: [70, 78, 86, 94] };
export const InviteFriends: React.FC<{ f: number }> = ({ f }) => {
  const names = ["Ana", "Beto", "Caro", "Dani"];
  const colors = [C.jade, "#1F4FB8", "#C9711C", "#6B3FA0"];
  return (
    <>
      {names.map((n, i) => {
        const p = pop(f, INVITE.land[i], 16);
        const y = 250 + i * 160;
        return (
          <div key={n} style={{ position: "absolute", left: 1480, top: y, display: "flex", alignItems: "center", gap: 20, opacity: Math.min(1, p * 2), translate: `${(1 - p) * 60}px 0` }}>
            <Avatar name={n} color={colors[i]} />
            <div style={{ fontFamily: FONT }}>
              <div style={{ fontSize: 32, fontWeight: 900, color: C.ink }}>{n}</div>
              <div style={{ fontSize: 22, fontWeight: 700, color: C.jade }}>✓ Se unió</div>
            </div>
          </div>
        );
      })}
      {/* la liga viaja del botón a los integrantes */}
      {names.map((_, i) => {
        const t = io(f, [INVITE.fly + i * 8, INVITE.land[i]], [0, 1]);
        if (t <= 0 || t >= 1) return null;
        const x0 = 1110, y0 = 860, x1 = 1480, y1 = 290 + i * 160;
        const cx = (x0 + x1) / 2 + 80, cy = Math.min(y0, y1) - 120;
        const x = (1 - t) ** 2 * x0 + 2 * (1 - t) * t * cx + t * t * x1;
        const y = (1 - t) ** 2 * y0 + 2 * (1 - t) * t * cy + t * t * y1;
        return <div key={i} style={{ position: "absolute", left: x - 34, top: y - 22, padding: "8px 16px", borderRadius: 22, background: C.ink, color: "#fff", fontFamily: FONT, fontSize: 22, fontWeight: 800 }}>🔗 liga</div>;
      })}
    </>
  );
};
