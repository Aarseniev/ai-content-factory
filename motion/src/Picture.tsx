import { Video } from "@remotion/media";
import { AbsoluteFill, Easing, Img, interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { src } from "./assets";
import type { Picture as P } from "./types";

type Props = {
  picture: P | null;
  colour: string;
  n: number; // number of the scene: the direction of the slow move changes from scene to scene
  dim?: number; // 0: as it is, 1: black
  blur?: number;
};

// One photo or clip that fills the frame and moves slowly
export const Picture = ({ picture, colour, n, dim = 0, blur = 0 }: Props) => {
  const frame = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();
  const t = interpolate(frame, [0, durationInFrames], [0, 1], { extrapolateRight: "clamp" });
  const side = n % 2 ? 1 : -1;
  const look: React.CSSProperties = {
    width: "100%",
    height: "100%",
    objectFit: "cover",
    scale: String(interpolate(t, [0, 1], [1.06, 1.16], { easing: Easing.inOut(Easing.sin) })),
    translate: `${side * interpolate(t, [0, 1], [-18, 18])}px ${interpolate(t, [0, 1], [10, -10])}px`,
    filter: blur ? `blur(${blur}px)` : undefined,
  };
  return (
    <AbsoluteFill style={{ backgroundColor: colour, overflow: "hidden" }}>
      {picture?.kind === "clip" ? (
        <Video src={src(picture.src)} muted loop style={look} />
      ) : picture ? (
        <Img src={src(picture.src)} style={look} />
      ) : null}
      {dim ? <AbsoluteFill style={{ backgroundColor: `rgba(0,0,0,${dim})` }} /> : null}
    </AbsoluteFill>
  );
};
