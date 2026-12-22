import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { ms } from "./assets";
import { FONT } from "./fonts";
import { current, groups } from "./groups";
import type { Scene } from "./types";

// Subtitles in the lower part. The word being spoken sits on a coloured block that jumps from word to word.
export const Captions = ({ scene, accent, small }: { scene: Scene; accent: string; small?: boolean }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = scene.startMs + (frame / fps) * 1000;
  const sets = groups(scene.words, small ? 5 : 3, small ? 26 : 18);
  const g = current(sets, t, scene.endMs);
  const start = ms(g.words[0].startMs - scene.startMs, fps);
  const enter = spring({ frame: frame - start, fps, config: { damping: 12, stiffness: 200, mass: 0.6 } });
  const emoji = g.words.find((w) => w.emoji && w.startMs <= t);
  const emojiAt = emoji ? ms(emoji.startMs - scene.startMs, fps) : 0;
  const pop = spring({ frame: frame - emojiAt, fps, config: { damping: 9, stiffness: 160 } });
  return (
    <AbsoluteFill style={{ fontFamily: FONT }}>
      {!small && emoji ? (
        <div style={{ position: "absolute", top: 1010, width: "100%", textAlign: "center", fontSize: 150, scale: String(pop), rotate: `${interpolate(pop, [0, 1], [-25, 0])}deg` }}>
          {emoji.emoji}
        </div>
      ) : null}
      <div
        key={g.index}
        style={{
          position: "absolute",
          top: small ? 1430 : 1200,
          left: 80,
          right: 80,
          display: "flex",
          flexWrap: "wrap",
          justifyContent: "center",
          gap: small ? "4px 14px" : "6px 18px",
          scale: String(interpolate(enter, [0, 1], [small ? 0.96 : 0.7, 1], { extrapolateRight: "clamp" })),
          opacity: interpolate(enter, [0, 0.4], [0, 1], { extrapolateRight: "clamp" }),
          ...(small ? { background: "rgba(10,14,12,0.62)", borderRadius: 26, padding: "22px 30px" } : {}),
        }}
      >
        {g.words.map((w, i) => {
          const on = w.startMs <= t && t < (g.words[i + 1]?.startMs ?? g.end);
          const hit = spring({ frame: frame - ms(w.startMs - scene.startMs, fps), fps, config: { damping: 11, stiffness: 260 } });
          const size = Math.min(small ? 62 : 104, Math.floor((w.fit ?? 999) * 0.9)); // room for the block around the word and its small jump
          return (
            <span
              key={i}
              style={{
                position: "relative",
                isolation: "isolate",
                fontSize: size,
                fontWeight: 800,
                lineHeight: 1.12,
                color: small ? (on ? accent : "#FFFFFF") : on ? "#141414" : w.accent ? accent : "#FFFFFF",
                padding: small ? 0 : "0 16px",
                textShadow: on || small ? "none" : "0 4px 0 rgba(0,0,0,0.55), 0 0 28px rgba(0,0,0,0.5)",
                scale: on && !small ? String(interpolate(hit, [0, 1], [0.86, 1], { extrapolateRight: "clamp" })) : "1",
              }}
            >
              {on && !small ? (
                <span style={{ position: "absolute", inset: "4px 0", background: accent, borderRadius: 18, zIndex: -1, scale: String(interpolate(hit, [0, 1], [0.5, 1], { extrapolateRight: "clamp" })) }} />
              ) : null}
              {w.text}
            </span>
          );
        })}
      </div>
    </AbsoluteFill>
  );
};
