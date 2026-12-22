import { Audio } from "@remotion/media";
import { Sequence, interpolate, useVideoConfig } from "remotion";
import { ms, src } from "./assets";
import type { ShortProps } from "./types";

// The voice, the music that gets quiet while someone speaks, and short effects
export const Sound = ({ p, cues }: { p: ShortProps; cues: { at: number; file: string; volume: number }[] }) => {
  const { fps, durationInFrames } = useVideoConfig();
  // when the voice speaks: from the first to the last word of each scene
  const talk = p.scenes.filter((s) => s.words.length).map((s) => [ms(s.words[0].startMs, fps), ms(s.words[s.words.length - 1].endMs, fps)]);
  const loud = p.musicVolume;
  const quiet = loud * 0.35;
  const musicAt = (f: number) => {
    let v = loud;
    for (const [a, b] of talk) {
      // 8 frames to get quiet before the voice, 12 to come back after it
      const w = Math.min(interpolate(f, [a - 8, a], [1, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" }) + interpolate(f, [b, b + 12], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" }), 1);
      v = Math.min(v, quiet + (loud - quiet) * w);
    }
    const fade = interpolate(f, [0, 10, durationInFrames - 30, durationInFrames], [0, 1, 1, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
    return v * fade;
  };
  return (
    <>
      <Audio name="Voice" src={src(p.voice)} />
      {p.music ? <Audio name="Music" src={src(p.music)} volume={musicAt} /> : null}
      {p.sounds
        ? cues.map((c, i) => (
            <Sequence key={i} from={c.at} durationInFrames={Math.round(fps * 0.8)} layout="none" name={c.file}>
              <Audio src={src(c.file)} volume={c.volume} />
            </Sequence>
          ))
        : null}
    </>
  );
};
