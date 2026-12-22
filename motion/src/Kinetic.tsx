import { AbsoluteFill, Easing, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { ms } from "./assets";
import { FONT } from "./fonts";
import { current, groups } from "./groups";
import type { Scene } from "./types";

// Big words that fly in one by one while they are spoken. Key words are larger and in the accent colour.
export const Kinetic = ({ scene, accent }: { scene: Scene; accent: string }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = scene.startMs + (frame / fps) * 1000; // time in the whole video
  const sets = groups(scene.words, 3, 16);
  const g = current(sets, t, scene.endMs);
  // the group fades only after its last word is spoken; when the next one follows at once, it simply replaces it
  const said = g.words[g.words.length - 1].endMs;
  const out = spring({ frame: frame - ms(said - scene.startMs, fps), fps, config: { damping: 200 }, durationInFrames: 5 });
  return (
    <AbsoluteFill style={{ justifyContent: "center", padding: "0 90px", fontFamily: FONT }}>
      <div key={g.index} style={{ display: "flex", flexDirection: "column", gap: 6, opacity: 1 - out, scale: String(1 - out * 0.08) }}>
        {g.words.map((w, i) => {
          const at = ms(w.startMs - scene.startMs, fps);
          const pop = spring({ frame: frame - at, fps, config: { damping: 14, stiffness: 180, mass: 0.7 } });
          const size = w.accent ? 200 : 160;
          // a long word gets smaller so it fits between the safe margins
          const fit = Math.min(size, w.fit ?? 880 / Math.max(1, w.text.length * 0.7));
          return (
            <div
              key={i}
              style={{
                fontSize: fit,
                lineHeight: 1.02,
                fontWeight: w.accent ? 900 : 800,
                letterSpacing: "-0.02em",
                color: w.accent ? accent : "#FFFFFF",
                textShadow: "0 6px 30px rgba(0,0,0,0.45)",
                opacity: interpolate(frame - at, [0, 3], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" }),
                translate: `${interpolate(pop, [0, 1], [i % 2 ? 60 : -40, 0])}px ${interpolate(pop, [0, 1], [60, 0])}px`,
                scale: String(interpolate(pop, [0, 1], [0.35, 1], { extrapolateRight: "clamp" })),
                rotate: `${interpolate(pop, [0, 1], [i % 2 ? 6 : -6, 0], { easing: Easing.out(Easing.quad) })}deg`,
                transformOrigin: "left center",
                whiteSpace: "nowrap",
              }}
            >
              {w.text}
            </div>
          );
        })}
      </div>
    </AbsoluteFill>
  );
};
