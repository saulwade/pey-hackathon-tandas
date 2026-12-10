import { Composition } from "remotion";
import { STYLE_TEST_FRAMES, StyleTest } from "./StyleTest";

export const RemotionRoot: React.FC = () => {
  return (
    <>
      <Composition
        id="StyleTest"
        component={StyleTest}
        durationInFrames={STYLE_TEST_FRAMES}
        fps={30}
        width={1920}
        height={1080}
      />
    </>
  );
};
