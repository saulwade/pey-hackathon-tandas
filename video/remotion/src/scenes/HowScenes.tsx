import { AbsoluteFill, useCurrentFrame } from "remotion";
import { FakeQR, SuccessCheck, Words } from "../components/Bits";
import { Avatar, Card, MiniPay, Step } from "../components/More";
import { AppHeader, Phone } from "../components/Phone";
import { INVITE, InviteFriends } from "./StoryScenes";
import { C, FONT, io, pop } from "../theme";

const type = (text: string, f: number, start: number, cps = 1.2) => text.slice(0, Math.max(0, Math.floor((f - start) * cps)));

/* ───────── 1. Crea y comparte ───────── */
export const CREATE = { fields: [8, 15, 22, 30], ...INVITE };
export const CreateScene: React.FC = () => {
  const f = useCurrentFrame();
  const created = f >= CREATE.tap + 4;
  const press = f >= CREATE.tap && f < CREATE.tap + 6 ? 0.94 : 1;
  const fields: [string, string][] = [
    ["Nombre", type("Tanda de la oficina", f, CREATE.fields[0])],
    ["Cuota", f >= CREATE.fields[1] ? "$500" : ""],
    ["Lugares", f >= CREATE.fields[2] ? "5" : ""],
    ["Frecuencia", f >= CREATE.fields[3] ? "Quincenal" : ""],
  ];
  return (
    <AbsoluteFill>
      <div style={{ position: "absolute", left: 120, top: 330, width: 680 }}>
        <Step n={1} label="CREA Y COMPARTE" frame={f} start={0} />
        <div style={{ marginTop: 30 }}>
          <Words text="Armas la tanda" frame={f} start={4} size={92} />
          <Words text="en un minuto." frame={f} start={10} size={92} highlight={["minuto."]} />
        </div>
        <div style={{ marginTop: 26, fontFamily: FONT, fontSize: 36, fontWeight: 700, color: C.ink2, opacity: io(f, [CREATE.fly, CREATE.fly + 12], [0, 1]) }}>
          Y mandas la liga por WhatsApp.
        </div>
      </div>
      <Phone style={{ left: 820, top: 98, transform: `perspective(2200px) rotateY(${io(f, [0, 128], [-24, -4])}deg) rotateX(${io(f, [0, 128], [8, 2])}deg)` }}>
        <AppHeader />
        <div style={{ margin: "24px 22px 0", background: C.surface, borderRadius: 26, padding: "24px 22px", boxShadow: "0 6px 18px rgba(30,27,24,.06)" }}>
          <div style={{ fontSize: 28, fontWeight: 900, letterSpacing: -0.5, marginBottom: 14 }}>{created ? "¡Tanda creada! 🎉" : "Nueva tanda"}</div>
          {fields.map(([k, v], i) => (
            <div key={k} style={{ marginTop: 12 }}>
              <div style={{ fontSize: 15, fontWeight: 800, color: C.ink3, letterSpacing: 1 }}>{k.toUpperCase()}</div>
              <div style={{ marginTop: 4, height: 52, borderRadius: 14, border: `2px solid ${f >= CREATE.fields[i] && f < (CREATE.fields[i + 1] ?? CREATE.tap) ? C.brand : C.line}`, display: "flex", alignItems: "center", padding: "0 16px", fontSize: 22, fontWeight: 700 }}>
                {v}
                {f >= CREATE.fields[i] && f < (CREATE.fields[i + 1] ?? CREATE.tap) && Math.floor(f / 6) % 2 === 0 && <span style={{ width: 2, height: 26, background: C.brand, marginLeft: 2 }} />}
              </div>
            </div>
          ))}
          <div style={{ marginTop: 22, height: 62, borderRadius: 18, display: "grid", placeItems: "center", fontSize: 23, fontWeight: 900, color: "#fff", background: created ? C.jade : C.brand, scale: String(press) }}>
            {created ? "Invitar por WhatsApp" : "Crear tanda"}
          </div>
        </div>
      </Phone>
      <InviteFriends f={f} />
    </AbsoluteFill>
  );
};

/* ───────── 2. Cada quien paga ───────── */
export const PAYMANY = { paid: [30, 45, 60] };
export const PayManyScene: React.FC = () => {
  const f = useCurrentFrame();
  const people = ["Ana", "Beto", "Caro"];
  return (
    <AbsoluteFill>
      <div style={{ position: "absolute", left: 120, top: 110 }}>
        <Step n={2} label="CADA QUIEN PAGA" frame={f} />
        <div style={{ marginTop: 22, display: "flex", gap: 24, alignItems: "baseline" }}>
          <Words text="Con CoDi, desde su banco." frame={f} start={4} size={80} highlight={["CoDi,"]} />
        </div>
      </div>
      {people.map((n, i) => {
        const p = pop(f, 6 + i * 5, 18);
        const cx = 1000 + (i - 1) * 420;
        return (
          <div key={n} style={{ position: "absolute", width: 430, height: 884, left: cx - 215, top: 700 - 442, scale: String(0.7 * (0.85 + 0.15 * p)), opacity: Math.min(1, p * 1.5), translate: `0 ${(1 - p) * 140 + (i === 1 ? -20 : 20)}px` }}>
            <MiniPay frame={f} paidAt={PAYMANY.paid[i]} name={n} amount="$500" />
          </div>
        );
      })}
    </AbsoluteFill>
  );
};

/* ───────── 3. Directo a quien recibe ───────── */
export const FLOW = { draw: 6, coins: [30, 45, 60], arrive: [60, 75, 90], line2: 100 };
export const FlowScene: React.FC = () => {
  const f = useCurrentFrame();
  const from = [
    { n: "Ana", y: 330, c: C.jade },
    { n: "Beto", y: 560, c: "#1F4FB8" },
    { n: "Caro", y: 790, c: "#C9711C" },
  ];
  const to = { x: 1390, y: 560 };
  const received = FLOW.arrive.filter((a) => f >= a).length;
  const bump = Math.max(...FLOW.arrive.map((a) => (f >= a && f < a + 8 ? 1 - (f - a) / 8 : 0)));
  const path = (y0: number) => {
    const x0 = 470, cx = 900;
    return { d: `M${x0} ${y0} Q ${cx} ${y0} ${to.x - 20} ${to.y}`, x0, y0, cx };
  };
  return (
    <AbsoluteFill>
      <div style={{ position: "absolute", left: 120, top: 100 }}>
        <Step n={3} label="RECIBE DIRECTO" frame={f} />
        <div style={{ marginTop: 22 }}>
          <Words text="Directo a la cuenta de quien recibe." frame={f} start={4} size={76} highlight={["Directo"]} />
        </div>
      </div>
      <svg width={1920} height={1080} style={{ position: "absolute", inset: 0 }}>
        {from.map((m, i) => {
          const p = path(m.y);
          const len = 1100;
          return <path key={i} d={p.d} fill="none" stroke={C.line} strokeWidth={8} strokeLinecap="round" strokeDasharray={len} strokeDashoffset={len * (1 - io(f, [FLOW.draw + i * 4, FLOW.draw + 20 + i * 4], [0, 1]))} />;
        })}
      </svg>
      {from.map((m, i) => {
        const p = pop(f, 2 + i * 4, 16);
        return (
          <div key={m.n} style={{ position: "absolute", left: 300, top: m.y - 52, display: "flex", alignItems: "center", gap: 18, opacity: p, scale: String(0.7 + 0.3 * p) }}>
            <div style={{ fontFamily: FONT, fontSize: 30, fontWeight: 900, color: C.ink, width: 80, textAlign: "right", marginLeft: -100 }}>{m.n}</div>
            <Avatar name={m.n} color={m.c} size={104} />
          </div>
        );
      })}
      {/* monedas viajando */}
      {from.map((m, i) => {
        const t = io(f, [FLOW.coins[i], FLOW.arrive[i]], [0, 1], (x) => 1 - (1 - x) ** 2);
        if (t <= 0 || t >= 1) return null;
        const p = path(m.y);
        const x = (1 - t) ** 2 * p.x0 + 2 * (1 - t) * t * p.cx + t * t * (to.x - 20);
        const y = (1 - t) ** 2 * p.y0 + 2 * (1 - t) * t * p.y0 + t * t * to.y;
        return (
          <div key={i} style={{ position: "absolute", left: x - 34, top: y - 34, width: 68, height: 68, borderRadius: "50%", background: "#E9B308", border: "5px solid #F7D65A", display: "grid", placeItems: "center", fontFamily: FONT, fontSize: 34, fontWeight: 900, color: "#6F5400", boxShadow: "0 8px 20px rgba(111,84,0,.3)" }}>$</div>
        );
      })}
      {/* etiqueta en el carril */}
      <div style={{ position: "absolute", left: 760, top: 470, padding: "12px 22px", borderRadius: 30, background: C.ink, color: "#fff", fontFamily: FONT, fontSize: 24, fontWeight: 800, opacity: io(f, [FLOW.draw + 10, FLOW.draw + 22], [0, 1]) }}>
        CoDi · SPEI vía Pey
      </div>
      {/* quien recibe */}
      <Card style={{ position: "absolute", left: to.x, top: to.y - 170, width: 420, padding: "30px 32px", scale: String((0.8 + 0.2 * pop(f, 6, 18)) * (1 + bump * 0.05)), opacity: pop(f, 6, 18), border: received === 3 ? `3px solid ${C.jade}` : "3px solid transparent" }}>
        <div style={{ display: "flex", alignItems: "center", gap: 16 }}>
          <Avatar name="Saul" size={76} />
          <div>
            <div style={{ fontSize: 30, fontWeight: 900 }}>Saul</div>
            <div style={{ fontSize: 19, fontWeight: 700, color: C.ink3 }}>Le toca recibir</div>
          </div>
        </div>
        <div style={{ marginTop: 22, fontSize: 18, fontWeight: 800, letterSpacing: 2, color: C.ink3 }}>🏦 SU CUENTA · CLABE ••••</div>
        <div style={{ fontSize: 76, fontWeight: 900, letterSpacing: -2, color: received ? C.jade : C.ink }}>${(received * 500).toLocaleString("es-MX")}</div>
      </Card>
      <div style={{ position: "absolute", left: 0, right: 0, top: 930, textAlign: "center", fontFamily: FONT, fontSize: 40, fontWeight: 800, color: C.ink, opacity: io(f, [FLOW.line2, FLOW.line2 + 12], [0, 1]), translate: `0 ${io(f, [FLOW.line2, FLOW.line2 + 16], [20, 0])}px` }}>
        🔒 Tanda Clara <span style={{ color: C.brand }}>nunca toca el dinero.</span>
      </div>
    </AbsoluteFill>
  );
};

/* ───────── Tiendas ───────── */
export const STORES = { cards: [8, 15], paid: [45, 60] };
export const StoresScene: React.FC = () => {
  const f = useCurrentFrame();
  const shops = [
    { name: "Shopify", order: "Pedido #1001" },
    { name: "WooCommerce", order: "Pedido de prueba" },
  ];
  return (
    <AbsoluteFill>
      <div style={{ position: "absolute", left: 0, right: 0, top: 120, display: "flex", flexDirection: "column", alignItems: "center" }}>
        <Words text="Y el mismo motor cobra en tiendas." frame={f} start={2} size={84} highlight={["tiendas."]} />
      </div>
      <div style={{ position: "absolute", left: 0, right: 0, top: 330, display: "flex", justifyContent: "center", gap: 80 }}>
        {shops.map((s, i) => {
          const p = pop(f, STORES.cards[i], 18);
          const paid = f >= STORES.paid[i];
          const qr = io(f, [STORES.paid[i] - 4, STORES.paid[i] + 6], [1, 0]);
          return (
            <Card key={s.name} style={{ width: 600, padding: "34px 40px", opacity: Math.min(1, p * 1.5), scale: String(0.8 + 0.2 * p), translate: `0 ${(1 - p) * 80}px`, rotate: `${(i ? 1 : -1) * 1.5 * (1 - p)}deg` }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                <div style={{ fontSize: 40, fontWeight: 900 }}>{s.name}</div>
                <div style={{ fontSize: 20, fontWeight: 800, padding: "8px 16px", borderRadius: 20, background: paid ? C.jadeSoft : C.amberSoft, color: paid ? C.jade : C.amber }}>{paid ? "Pagado" : "Pendiente"}</div>
              </div>
              <div style={{ fontSize: 22, fontWeight: 700, color: C.ink3, marginTop: 6 }}>{s.order} · Pago CoDi (QR)</div>
              <div style={{ position: "relative", height: 300, display: "grid", placeItems: "center", marginTop: 16 }}>
                <div style={{ position: "absolute", opacity: qr, scale: String(0.4 + 0.6 * qr) }}>
                  <FakeQR size={260} />
                </div>
                {paid && <SuccessCheck frame={f} start={STORES.paid[i]} size={180} />}
              </div>
            </Card>
          );
        })}
      </div>
      <div style={{ position: "absolute", left: 0, right: 0, top: 920, textAlign: "center", fontFamily: FONT, fontSize: 34, fontWeight: 700, color: C.ink2, opacity: io(f, [70, 82], [0, 1]) }}>
        App para Shopify · Plugin para WooCommerce
      </div>
    </AbsoluteFill>
  );
};
