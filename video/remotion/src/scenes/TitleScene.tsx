import { AbsoluteFill, useCurrentFrame } from "remotion";
import { Logo } from "../components/Phone";
import { Words } from "../components/Bits";
import { C, FONT, io, pop } from "../theme";

export const TITLE = { line1: 6, underline: 18, line2: 28, logo: 64 };

/** Escena 3: promesa + logotipo. */
export const TitleScene: React.FC = () => {
  const f = useCurrentFrame();
  const under = io(f, [TITLE.underline, TITLE.underline + 16], [0, 1]);
  const logoIn = pop(f, TITLE.logo, 18);
  const wave = io(f, [TITLE.logo - 6, TITLE.logo + 14], [0, 1]);
  const textUp = io(f, [TITLE.logo - 8, TITLE.logo + 10], [0, -120]);
  return (
    <AbsoluteFill style={{ alignItems: "center", justifyContent: "center" }}>
      <div style={{ textAlign: "center", translate: `0 ${textUp}px`, display: "flex", flexDirection: "column", alignItems: "center" }}>
        <div style={{ position: "relative" }}>
          <Words text="Tu tanda, clara." frame={f} start={TITLE.line1} size={150} highlight={["clara."]} />
          <div style={{ position: "absolute", right: 6, bottom: 4, width: 392 * under, height: 14, borderRadius: 10, background: C.brand, opacity: 0.9 }} />
        </div>
        <div style={{ marginTop: 26 }}>
          <Words text="Directo a la cuenta de quien recibe." frame={f} start={TITLE.line2} size={56} weight={700} color={C.ink2} stagger={2} />
        </div>
      </div>

      <div style={{ position: "absolute", top: 640, display: "flex", alignItems: "center", gap: 22, opacity: logoIn, scale: String(0.8 + 0.2 * logoIn) }}>
        <div style={{ width: 96, height: 96, borderRadius: 28, background: C.brand, display: "grid", placeItems: "center", boxShadow: "0 18px 40px rgba(176,23,79,.3)" }}>
          <Logo size={64} color="#fff" progress={io(f, [TITLE.logo, TITLE.logo + 22], [0, 1])} />
        </div>
        <div style={{ fontFamily: FONT, textAlign: "left" }}>
          <div style={{ fontSize: 66, fontWeight: 700, letterSpacing: -1.5, color: C.ink }}>
            Tanda <span style={{ fontWeight: 900, color: C.brand }}>Clara</span>
          </div>
          <div style={{ fontSize: 24, fontWeight: 800, letterSpacing: 5, color: C.ink3 }}>CODI · SIN CUSTODIA</div>
          <div style={{ fontSize: 24, fontWeight: 700, color: C.ink2, marginTop: 6, opacity: io(f, [TITLE.logo + 16, TITLE.logo + 28], [0, 1]) }}>Pruébala: d2zs3p9aqz129r.cloudfront.net</div>
        </div>
      </div>

      {/* ondas guinda que suben desde abajo (motivo de la app) */}
      <div style={{ position: "absolute", left: 0, right: 0, bottom: 0, height: 90 * wave, background: C.brand }}>
        <div style={{ position: "absolute", top: -22, left: 0, right: 0, height: 44, backgroundImage: `radial-gradient(circle at 22px 44px, ${C.brand} 22px, transparent 22.5px)`, backgroundSize: "44px 44px", backgroundPosition: `${f * 1.2}px 0` }} />
      </div>
    </AbsoluteFill>
  );
};
