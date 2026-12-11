import { AbsoluteFill, Sequence, staticFile } from "remotion";
import { Audio } from "@remotion/media";
import { TransitionSeries, springTiming } from "@remotion/transitions";
import type { TransitionPresentation } from "@remotion/transitions";
import { slide } from "@remotion/transitions/slide";
import { wipe } from "@remotion/transitions/wipe";
import { Background } from "./components/Background";
import { circleReveal, zoomPush } from "./components/More";
import { PAY, PayScene } from "./scenes/PayScene";
import { PROBLEM, ProblemScene, PROOF, ProofScene, REVEAL, RevealScene, STAT, StatScene } from "./scenes/StoryScenes";
import { CREATE, CreateScene, FLOW, FlowScene, PAYMANY, PayManyScene, STORES, StoresScene } from "./scenes/HowScenes";
import { LEDGER, LedgerScene } from "./scenes/LedgerScene";
import { TITLE, TitleScene } from "./scenes/TitleScene";

type Sfx = { at: number; file: string; vol: number };
// eslint-disable-next-line @typescript-eslint/no-explicit-any
type Scene = { name: string; C: React.FC; dur: number; sfx: Sfx[]; tr?: TransitionPresentation<any> };

const s = (at: number, file: string, vol = 0.5): Sfx => ({ at, file, vol });
const TR = 14;

/** Guion del motion (≈ 55 s a 30 fps). Cada escena trae sus efectos en frames locales. */
const SCENES: Scene[] = [
  { name: "Gancho: pago CoDi", C: PayScene, dur: 120, sfx: [s(PAY.scanStart + 2, "tick", 0.3), s(PAY.scanStart + 14, "tick", 0.3), s(PAY.scanStart + 26, "tick", 0.3), s(PAY.paid, "pop", 0.7), s(PAY.paid + 1, "chime", 0.55), s(PAY.paid + 3, "sparkle", 0.3)] },
  { name: "Problema", C: ProblemScene, dur: 190, tr: zoomPush(), sfx: [...PROBLEM.msgs.map((m) => s(m, "notify", 0.32)), s(PROBLEM.doubt, "impact", 0.35)] },
  { name: "Dato ENIF", C: StatScene, dur: 140, tr: slide({ direction: "from-bottom" }), sfx: [...[0, 1, 2, 3, 4].map((i) => s(STAT.people + i * 4, "pop", 0.25)), s(STAT.highlight, "pop-hi", 0.6)] },
  { name: "Marca", C: RevealScene, dur: 110, tr: circleReveal(), sfx: [s(-14, "riser", 0.45), s(REVEAL.logo, "impact", 0.65), s(REVEAL.logo + 2, "sparkle", 0.4), s(REVEAL.tag, "tap", 0.3)] },
  { name: "1 Crea y comparte", C: CreateScene, dur: 165, tr: slide({ direction: "from-right" }), sfx: [...CREATE.fields.map((x) => s(x, "tick", 0.25)), s(CREATE.tap, "tap", 0.5), s(CREATE.tap + 4, "pop", 0.5), ...CREATE.land.map((x) => s(x, "pop-hi", 0.4))] },
  { name: "2 Cada quien paga", C: PayManyScene, dur: 120, tr: slide({ direction: "from-right" }), sfx: PAYMANY.paid.flatMap((x) => [s(x, "pop", 0.55), s(x + 1, "chime", 0.35)]) },
  { name: "3 Directo a quien recibe", C: FlowScene, dur: 180, tr: slide({ direction: "from-right" }), sfx: [...FLOW.coins.map((x) => s(x, "whoosh-short", 0.25)), ...FLOW.arrive.map((x) => s(x, "pop-hi", 0.5)), s(FLOW.arrive[2] + 1, "chime", 0.45)] },
  { name: "Libro en vivo", C: LedgerScene, dur: 125, tr: zoomPush(), sfx: [...LEDGER.rows.map((r) => s(r, "pop-hi", 0.5)), s(LEDGER.toast + 2, "notify", 0.4), s(LEDGER.complete, "chime", 0.55), s(LEDGER.complete + 1, "sparkle", 0.4)] },
  { name: "Evidencia", C: ProofScene, dur: 150, tr: wipe({ direction: "from-left" }), sfx: PROOF.cards.map((x) => s(x, "pop", 0.4)) },
  { name: "Tiendas", C: StoresScene, dur: 130, tr: slide({ direction: "from-bottom" }), sfx: [...STORES.cards.map((x) => s(x, "pop", 0.4)), ...STORES.paid.map((x) => s(x, "chime", 0.35))] },
  { name: "Cierre", C: TitleScene, dur: 165, tr: zoomPush(), sfx: [s(TITLE.line1, "tap", 0.35), s(TITLE.logo - 30, "riser", 0.35), s(TITLE.logo, "impact", 0.6), s(TITLE.logo + 2, "sparkle", 0.35)] },
];

const starts: number[] = [];
SCENES.forEach((sc, i) => starts.push(i === 0 ? 0 : starts[i - 1] + SCENES[i - 1].dur - TR));
export const MAIN_FRAMES = starts[starts.length - 1] + SCENES[SCENES.length - 1].dur;
export const MAIN_SCENE_STARTS = starts;

const ALL_SFX: Sfx[] = SCENES.flatMap((sc, i) => [
  ...(i > 0 ? [s(starts[i] - 4, i % 2 ? "whoosh" : "whoosh-short", 0.45)] : [s(0, "whoosh-short", 0.4)]),
  ...sc.sfx.map((x) => ({ ...x, at: starts[i] + x.at })),
]).filter((x) => x.at >= 0 && x.at < MAIN_FRAMES);

const T = springTiming({ config: { damping: 200 }, durationInFrames: TR });

export const Main: React.FC = () => (
  <AbsoluteFill>
    <Background />
    <TransitionSeries>
      {SCENES.flatMap((sc, i) => [
        ...(i > 0 ? [<TransitionSeries.Transition key={`t${i}`} presentation={sc.tr!} timing={T} />] : []),
        <TransitionSeries.Sequence key={sc.name} name={sc.name} durationInFrames={sc.dur}>
          <sc.C />
        </TransitionSeries.Sequence>,
      ])}
    </TransitionSeries>
    <Audio src={staticFile("music/main.wav")} volume={0.34} />
    {ALL_SFX.map((x, i) => (
      <Sequence key={i} from={x.at} name={`sfx ${x.file}`} layout="none">
        <Audio src={staticFile(`sfx/${x.file}.wav`)} volume={x.vol} />
      </Sequence>
    ))}
  </AbsoluteFill>
);
