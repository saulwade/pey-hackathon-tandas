import { AbsoluteFill, Sequence, staticFile } from "remotion";
import { Audio } from "@remotion/media";
import { TransitionSeries, springTiming } from "@remotion/transitions";
import { slide } from "@remotion/transitions/slide";
import { Background } from "./components/Background";
import { PAY, PayScene } from "./scenes/PayScene";
import { LEDGER, LedgerScene } from "./scenes/LedgerScene";
import { TITLE, TitleScene } from "./scenes/TitleScene";

// Duraciones (frames a 30 fps). Las transiciones de 12 frames se traslapan con la escena anterior.
export const D = { pay: 105, ledger: 115, title: 104, tr: 12 };
const B0 = D.pay - D.tr; // inicio global de la escena 2
const C0 = B0 + D.ledger - D.tr; // inicio global de la escena 3
export const STYLE_TEST_FRAMES = C0 + D.title; // 300 = 10 s

const T = springTiming({ config: { damping: 200 }, durationInFrames: D.tr });

/** Cada efecto en el frame exacto de su evento (el whoosh entra ~5 frames antes del corte). */
const SFX: { at: number; file: string; vol: number }[] = [
  { at: 0, file: "whoosh-short", vol: 0.45 },
  { at: PAY.scanStart + 2, file: "tick", vol: 0.35 },
  { at: PAY.scanStart + 14, file: "tick", vol: 0.35 },
  { at: PAY.scanStart + 26, file: "tick", vol: 0.35 },
  { at: PAY.paid, file: "pop", vol: 0.7 },
  { at: PAY.paid + 1, file: "chime", vol: 0.55 },
  { at: PAY.paid + 3, file: "sparkle", vol: 0.3 },
  { at: B0 - 5, file: "whoosh", vol: 0.5 },
  ...LEDGER.rows.map((r) => ({ at: B0 + r, file: "pop-hi", vol: 0.55 })),
  { at: B0 + LEDGER.toast + 2, file: "notify", vol: 0.45 },
  { at: B0 + LEDGER.complete, file: "chime", vol: 0.6 },
  { at: B0 + LEDGER.complete + 1, file: "sparkle", vol: 0.4 },
  { at: C0 - 5, file: "whoosh", vol: 0.5 },
  { at: C0 + TITLE.line1, file: "tap", vol: 0.35 },
  { at: C0 + TITLE.logo - 30, file: "riser", vol: 0.35 },
  { at: C0 + TITLE.logo, file: "impact", vol: 0.6 },
  { at: C0 + TITLE.logo + 2, file: "sparkle", vol: 0.35 },
];

export const StyleTest: React.FC = () => (
  <AbsoluteFill>
    <Background />
    <TransitionSeries>
      <TransitionSeries.Sequence name="Pago" durationInFrames={D.pay}>
        <PayScene />
      </TransitionSeries.Sequence>
      <TransitionSeries.Transition presentation={slide({ direction: "from-right" })} timing={T} />
      <TransitionSeries.Sequence name="Libro" durationInFrames={D.ledger}>
        <LedgerScene />
      </TransitionSeries.Sequence>
      <TransitionSeries.Transition presentation={slide({ direction: "from-bottom" })} timing={T} />
      <TransitionSeries.Sequence name="Cierre" durationInFrames={D.title}>
        <TitleScene />
      </TransitionSeries.Sequence>
    </TransitionSeries>

    <Audio src={staticFile("music/bed.wav")} volume={0.32} />
    {SFX.map((s, i) => (
      <Sequence key={i} from={s.at} name={`sfx ${s.file}`} layout="none">
        <Audio src={staticFile(`sfx/${s.file}.wav`)} volume={s.vol} />
      </Sequence>
    ))}
  </AbsoluteFill>
);
