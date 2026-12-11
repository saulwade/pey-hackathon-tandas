import { Composition } from "remotion";
import { STYLE_TEST_FRAMES, StyleTest } from "./StyleTest";
import { MAIN_FRAMES, Main } from "./Main";

export const RemotionRoot: React.FC = () => {
  return (
    <>
      <Composition id="Motion" component={Main} durationInFrames={MAIN_FRAMES} fps={30} width={1920} height={1080} />
      <Composition id="StyleTest" component={StyleTest} durationInFrames={STYLE_TEST_FRAMES} fps={30} width={1920} height={1080} />
    </>
  );
};
