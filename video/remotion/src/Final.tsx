import { AbsoluteFill, Sequence, interpolate, staticFile, useCurrentFrame } from "remotion";
import { Audio, Video } from "@remotion/media";
import { TransitionSeries, springTiming } from "@remotion/transitions";
import { Background } from "./components/Background";
import { zoomPush } from "./components/More";
import { Logo } from "./components/Phone";
import { Words } from "./components/Bits";
import { C, FONT, io, pop } from "./theme";
import { MAIN_FRAMES, Main } from "./Main";
import cap from "./demoCaptions.json";

const FPS = 30;
const SPEED = 1.12;
export const BRIDGE = 96; // 3.2 s
const TRF = 14;
export const DEMO = cap.durationInFrames;
export const END = 150;
export const CREDITS = 135;
export const FINAL_FRAMES = MAIN_FRAMES + BRIDGE + DEMO + END + CREDITS - 4 * TRF;

/** Puente: "Ahora, en vivo." para que se entienda que sigue la demo real. */
const Bridge: React.FC = () => {
  const f = useCurrentFrame();
  const rec = pop(f, 4, 12);
  const blink = Math.round(f / 12) % 2 ? 1 : 0.35;
  return (
    <AbsoluteFill style={{ alignItems: "center", justifyContent: "center" }}>
      <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 34 }}>
        <div style={{ opacity: rec, scale: String(0.8 + 0.2 * rec), display: "flex", alignItems: "center", gap: 14, padding: "12px 26px", borderRadius: 999, background: C.surface, boxShadow: "0 10px 30px rgba(30,27,24,.08)", fontFamily: FONT, fontWeight: 900, fontSize: 28, letterSpacing: 4, color: C.brand }}>
          <span style={{ width: 18, height: 18, borderRadius: 9, background: C.brand, opacity: blink }} /> DEMO REAL
        </div>
        <Words text="Ahora, en vivo." frame={f} start={12} size={150} highlight={["vivo."]} />
        <div style={{ opacity: io(f, [34, 48], [0, 1]), translate: `0 ${io(f, [34, 48], [16, 0])}px` }}>
          <Words text="Una tanda real · $1 por CoDi · sin cortes de mentira" frame={f} start={34} size={40} weight={700} color={C.ink2} stagger={2} />
        </div>
      </div>
    </AbsoluteFill>
  );
};

const STEPS = [
  { at: 0, n: 1, label: "Crea la tanda" },
  { at: 17.6, n: 2, label: "Únete con tu CLABE" },
  { at: 33.4, n: 3, label: "Invita por WhatsApp" },
  { at: 62.4, n: 4, label: "Paga con CoDi" },
  { at: 85.0, n: 5, label: "El libro se pone verde" },
];

const BLURS = cap.pieces.filter((p) => p.blur).map((p) => ({ from: p.at * FPS, to: (p.at + (p.b - p.a) / SPEED) * FPS }));

const DemoScene: React.FC = () => {
  const f = useCurrentFrame();
  const t = f / FPS;
  const step = [...STEPS].reverse().find((s) => t >= s.at)!;
  const stepIn = io(f, [step.at * FPS, step.at * FPS + 12], [0, 1]);
  const cue = cap.cues.find((c) => f >= c.from && f < c.to);
  const inBlur = BLURS.some((b) => f >= b.from && f < b.to);
  const enter = io(f, [0, 20], [0.92, 1]);
  return (
    <AbsoluteFill style={{ alignItems: "center", justifyContent: "center" }}>
      {/* video en marco redondeado */}
      <div style={{ width: 1720, height: 968, borderRadius: 36, overflow: "hidden", boxShadow: "0 30px 80px rgba(30,27,24,.28)", scale: String(enter), background: "#000", position: "relative" }}>
        <Video src={staticFile("demo/cut.mp4")} style={{ width: "100%", height: "100%", objectFit: "cover" }} />
        {inBlur && (
          <div style={{ position: "absolute", top: 32, right: 32, padding: "10px 20px", borderRadius: 999, background: "rgba(30,27,24,.72)", color: "#fff", fontFamily: FONT, fontWeight: 800, fontSize: 24 }}>
            🔒 Datos privados ocultos
          </div>
        )}
        {/* paso actual */}
        <div style={{ position: "absolute", top: 32, left: 32, display: "flex", alignItems: "center", gap: 14, padding: "10px 24px 10px 10px", borderRadius: 999, background: "rgba(255,255,255,.94)", boxShadow: "0 8px 24px rgba(0,0,0,.25)", fontFamily: FONT, opacity: stepIn, translate: `${interpolate(stepIn, [0, 1], [-20, 0])}px 0` }}>
          <span style={{ width: 48, height: 48, borderRadius: 24, background: C.brand, color: "#fff", display: "grid", placeItems: "center", fontWeight: 900, fontSize: 26 }}>{step.n}</span>
          <span style={{ fontWeight: 800, fontSize: 30, color: C.ink }}>{step.label}</span>
        </div>
        {/* subtítulos */}
        {cue && (
          <div style={{ position: "absolute", left: 0, right: 0, bottom: 44, display: "flex", justifyContent: "center" }}>
            <div style={{ maxWidth: 1400, padding: "14px 30px", borderRadius: 18, background: "rgba(20,17,15,.78)", color: "#fff", fontFamily: FONT, fontWeight: 800, fontSize: 46, lineHeight: 1.2, textAlign: "center", letterSpacing: -0.3 }}>
              {cue.text}
            </div>
          </div>
        )}
      </div>
    </AbsoluteFill>
  );
};

/** Cierre: logotipo + liga + lo que lo hace distinto. */
const EndCard: React.FC = () => {
  const f = useCurrentFrame();
  const l = pop(f, 6, 18);
  return (
    <AbsoluteFill style={{ alignItems: "center", justifyContent: "center" }}>
      <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 30 }}>
        <div style={{ display: "flex", alignItems: "center", gap: 26, opacity: l, scale: String(0.85 + 0.15 * l) }}>
          <div style={{ width: 130, height: 130, borderRadius: 38, background: C.brand, display: "grid", placeItems: "center", boxShadow: "0 18px 40px rgba(176,23,79,.3)" }}>
            <Logo size={88} color="#fff" progress={io(f, [6, 30], [0, 1])} />
          </div>
          <div style={{ fontFamily: FONT, fontSize: 96, fontWeight: 700, letterSpacing: -2, color: C.ink }}>
            Tanda <span style={{ fontWeight: 900, color: C.brand }}>Clara</span>
          </div>
        </div>
        <Words text="Nadie guarda el dinero. Todos ven quién pagó." frame={f} start={22} size={52} weight={800} color={C.ink2} stagger={2} highlight={["Todos"]} />
        <div style={{ opacity: io(f, [44, 58], [0, 1]), marginTop: 10, padding: "16px 34px", borderRadius: 999, background: C.surface, boxShadow: "0 10px 30px rgba(30,27,24,.08)", fontFamily: FONT, fontWeight: 800, fontSize: 38, color: C.brand }}>
          d2zs3p9aqz129r.cloudfront.net
        </div>
        <div style={{ opacity: io(f, [56, 70], [0, 1]), fontFamily: FONT, fontWeight: 800, fontSize: 24, letterSpacing: 5, color: C.ink3 }}>
          HACKATÓN MÉXICO 2026 · PEY · CODI
        </div>
      </div>
    </AbsoluteFill>
  );
};


/** Créditos: quién lo hizo. */
const Credits: React.FC = () => {
  const f = useCurrentFrame();
  const row = (i: number, k: string, v: string) => {
    const a = io(f, [26 + i * 6, 40 + i * 6], [0, 1]);
    return (
      <div key={k} style={{ display: "flex", alignItems: "center", gap: 18, opacity: a, translate: `0 ${(1 - a) * 14}px` }}>
        <span style={{ width: 150, textAlign: "right", fontSize: 26, fontWeight: 800, letterSpacing: 3, color: C.ink3 }}>{k}</span>
        <span style={{ fontSize: 40, fontWeight: 800, color: C.ink }}>{v}</span>
      </div>
    );
  };
  return (
    <AbsoluteFill style={{ alignItems: "center", justifyContent: "center", fontFamily: FONT }}>
      <div style={{ display: "flex", flexDirection: "column", alignItems: "center", gap: 22 }}>
        <div style={{ opacity: io(f, [2, 14], [0, 1]), fontSize: 28, fontWeight: 900, letterSpacing: 6, color: C.brand }}>HECHO POR</div>
        <Words text="Saul Wade" frame={f} start={6} size={130} highlight={["Wade"]} />
        <div style={{ marginTop: 26, display: "flex", flexDirection: "column", gap: 16, padding: "30px 48px", borderRadius: 28, background: C.surface, boxShadow: "0 14px 40px rgba(30,27,24,.08)" }}>
          {row(0, "GITHUB", "github.com/saulwade")}
          {row(1, "LINKEDIN", "Saul Wade")}
          {row(2, "CÓDIGO", "github.com/saulwade/pey-hackathon-tandas")}
        </div>
      </div>
    </AbsoluteFill>
  );
};

const T = springTiming({ config: { damping: 200 }, durationInFrames: TRF });
const BRIDGE_AT = MAIN_FRAMES - TRF;
const DEMO_AT = BRIDGE_AT + BRIDGE - TRF;
const END_AT = DEMO_AT + DEMO - TRF;

export const Final: React.FC = () => (
  <AbsoluteFill>
    <Background />
    <TransitionSeries>
      <TransitionSeries.Sequence durationInFrames={MAIN_FRAMES} name="Motion">
        <Main />
      </TransitionSeries.Sequence>
      <TransitionSeries.Transition presentation={zoomPush()} timing={T} />
      <TransitionSeries.Sequence durationInFrames={BRIDGE} name="Puente">
        <Bridge />
      </TransitionSeries.Sequence>
      <TransitionSeries.Transition presentation={zoomPush()} timing={T} />
      <TransitionSeries.Sequence durationInFrames={DEMO} name="Demo">
        <DemoScene />
      </TransitionSeries.Sequence>
      <TransitionSeries.Transition presentation={zoomPush()} timing={T} />
      <TransitionSeries.Sequence durationInFrames={END} name="Cierre">
        <EndCard />
      </TransitionSeries.Sequence>
      <TransitionSeries.Transition presentation={zoomPush()} timing={T} />
      <TransitionSeries.Sequence durationInFrames={CREDITS} name="Créditos">
        <Credits />
      </TransitionSeries.Sequence>
    </TransitionSeries>
    {/* sonido del puente */}
    <Sequence from={BRIDGE_AT - 10} layout="none"><Audio src={staticFile("sfx/whoosh.wav")} volume={0.45} /></Sequence>
    <Sequence from={BRIDGE_AT + 6} layout="none"><Audio src={staticFile("sfx/notify.wav")} volume={0.3} /></Sequence>
    <Sequence from={DEMO_AT - 8} layout="none"><Audio src={staticFile("sfx/whoosh-short.wav")} volume={0.35} /></Sequence>
    {/* cama musical suave bajo la voz y en el cierre */}
    <Sequence from={BRIDGE_AT} durationInFrames={FINAL_FRAMES - BRIDGE_AT} layout="none">
      <Audio
        src={staticFile("music/demo-bed.wav")}
        volume={(fr) => {
          const g = fr + BRIDGE_AT;
          return interpolate(g, [BRIDGE_AT, BRIDGE_AT + 20, DEMO_AT, DEMO_AT + 30, END_AT, END_AT + 20, FINAL_FRAMES - 30, FINAL_FRAMES], [0, 0.5, 0.5, 0.09, 0.09, 0.5, 0.5, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
        }}
      />
    </Sequence>
    <Sequence from={END_AT + 6} layout="none"><Audio src={staticFile("sfx/sparkle.wav")} volume={0.35} /></Sequence>
  </AbsoluteFill>
);
