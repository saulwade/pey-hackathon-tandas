import { AbsoluteFill, Sequence, staticFile } from "remotion";
import { Audio } from "@remotion/media";
import { TransitionSeries, springTiming } from "@remotion/transitions";
import type { TransitionPresentation } from "@remotion/transitions";
import { Background } from "./components/Background";
import { circleReveal, zoomPush } from "./components/More";
import { PAY, PayScene } from "./scenes/PayScene";
import { PROOF, ProofScene, REVEAL, RevealScene } from "./scenes/StoryScenes";
import { CREATE, CreateScene, FLOW, FlowScene, PAYMANY, PayManyScene, STORES, StoresScene } from "./scenes/HowScenes";
import { LEDGER, LedgerScene } from "./scenes/LedgerScene";
import { TITLE, TitleScene } from "./scenes/TitleScene";
import { BEAT, IntroScene, SinScene, SIN_ITEMS } from "./scenes/Kinetic";

type Sfx = { at: number; file: string; vol: number };
// eslint-disable-next-line @typescript-eslint/no-explicit-any
type Scene = { name: string; C: React.FC; bars: number; sfx: Sfx[]; tr?: TransitionPresentation<any> };

const s = (at: number, file: string, vol = 0.5): Sfx => ({ at, file, vol });
const BAR = 4 * BEAT; // 60 frames = 2 s
const TR = 8;

/**
 * Motion v2: todo vive en la rejilla de la música (120 BPM, 15 frames por beat).
 * Cada escena dura compases exactos, así que cada corte cae en un tiempo fuerte.
 * La música (scripts/music_v2.py) usa este mismo mapa de compases.
 */
const SCENES: Scene[] = [
  { name: "Intro: el chat de la tanda", C: IntroScene, bars: 5, sfx: [0, 3, 6, 9].map((b) => s(b * BEAT, "notify", 0.28)) },
  { name: "Marca (drop)", C: RevealScene, bars: 2, tr: circleReveal(), sfx: [s(REVEAL.logo + 1, "sparkle", 0.4)] },
  { name: "Héroe: pago CoDi", C: PayScene, bars: 2, tr: zoomPush(), sfx: [s(PAY.scanStart, "tick", 0.25), s(PAY.scanStart + 15, "tick", 0.25), s(PAY.paid, "chime", 0.5), s(PAY.paid + 2, "sparkle", 0.3)] },
  { name: "1 Crea y comparte", C: CreateScene, bars: 2, tr: zoomPush(), sfx: [...CREATE.fields.map((x) => s(x, "tick", 0.2)), s(CREATE.tap, "tap", 0.45), ...CREATE.land.map((x) => s(x, "pop-hi", 0.3))] },
  { name: "2 Cada quien paga", C: PayManyScene, bars: 2, tr: zoomPush(), sfx: PAYMANY.paid.map((x) => s(x, "chime", 0.3)) },
  { name: "3 Directo a quien recibe", C: FlowScene, bars: 2, tr: zoomPush(), sfx: FLOW.arrive.map((x) => s(x, "pop-hi", 0.4)) },
  { name: "Libro en vivo", C: LedgerScene, bars: 2, tr: zoomPush(), sfx: [...LEDGER.rows.map((r) => s(r, "pop-hi", 0.35)), s(LEDGER.complete, "chime", 0.45), s(LEDGER.complete + 1, "sparkle", 0.35)] },
  { name: "Sin… (ruptura)", C: SinScene, bars: 2, tr: zoomPush(), sfx: SIN_ITEMS.map((it) => s(it.b * BEAT, "tap", 0.3)) },
  { name: "Evidencia", C: ProofScene, bars: 2, tr: zoomPush(), sfx: PROOF.cards.map((x) => s(x, "pop", 0.3)) },
  { name: "Tiendas", C: StoresScene, bars: 2, tr: zoomPush(), sfx: STORES.paid.map((x) => s(x, "chime", 0.3)) },
  { name: "Cierre", C: TitleScene, bars: 3, tr: zoomPush(), sfx: [s(TITLE.logo + 2, "sparkle", 0.35)] },
];

const starts: number[] = [];
SCENES.forEach((sc, i) => starts.push(i === 0 ? 0 : starts[i - 1] + SCENES[i - 1].bars * BAR));
const durOf = (i: number) => SCENES[i].bars * BAR + (i < SCENES.length - 1 ? TR : 0);
export const MAIN_FRAMES = starts[starts.length - 1] + durOf(SCENES.length - 1);
export const MAIN_BARS = SCENES.reduce((a, sc) => a + sc.bars, 0);

const ALL_SFX: Sfx[] = SCENES.flatMap((sc, i) => [
  ...(i > 1 ? [s(starts[i] - 5, "whoosh-short", 0.32)] : []),
  ...sc.sfx.map((x) => ({ ...x, at: starts[i] + x.at })),
]).filter((x) => x.at >= 0 && x.at < MAIN_FRAMES);

const T = springTiming({ config: { damping: 200 }, durationInFrames: TR });

export const Main: React.FC = () => (
  <AbsoluteFill>
    <Background />
    <TransitionSeries>
      {SCENES.flatMap((sc, i) => [
        ...(i > 0 ? [<TransitionSeries.Transition key={`t${i}`} presentation={sc.tr!} timing={T} />] : []),
        <TransitionSeries.Sequence key={sc.name} name={sc.name} durationInFrames={durOf(i)}>
          <sc.C />
        </TransitionSeries.Sequence>,
      ])}
    </TransitionSeries>
    <Audio src={staticFile("music/v2.wav")} volume={0.5} />
    {ALL_SFX.map((x, i) => (
      <Sequence key={i} from={x.at} name={`sfx ${x.file}`} layout="none">
        <Audio src={staticFile(`sfx/${x.file}.wav`)} volume={x.vol} />
      </Sequence>
    ))}
  </AbsoluteFill>
);
