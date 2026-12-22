import { AbsoluteFill, Easing, interpolate, Sequence, spring, useCurrentFrame, useVideoConfig } from "remotion";
import type { CalculateMetadataFunction } from "remotion";
import { ms } from "./assets";
import { Captions } from "./Captions";
import { FONT } from "./fonts";
import { Kinetic } from "./Kinetic";
import { Picture } from "./Picture";
import { Sound } from "./Sound";
import type { Scene, ShortProps } from "./types";

export const FPS = 30;
const OVERLAP = 12; // frames in which two pictures of the b-roll style are seen together

export const calculateMetadata: CalculateMetadataFunction<ShortProps> = ({ props }) => ({
  durationInFrames: Math.max(1, Math.ceil((props.durationMs / 1000) * FPS)),
});

// Where the sound effects go: a whoosh on each cut, a pop on key words (kinetic) and emojis (captions), a soft click on key words (broll), a tick at the end
export const cues = (p: ShortProps, fps: number) => {
  const out: { at: number; file: string; volume: number }[] = [];
  p.scenes.forEach((s, i) => {
    if (i > 0) out.push({ at: Math.max(0, ms(s.startMs, fps) - (p.style === "broll" ? OVERLAP : 4)), file: "sfx/whoosh.wav", volume: p.style === "broll" ? 0.35 : 0.5 });
    if (s.closing) out.push({ at: ms(s.startMs, fps) + 6, file: "sfx/tick.wav", volume: 0.5 });
    let last = -1e9;
    for (const w of s.words) {
      const hit = p.style === "captions" ? w.emoji : w.accent;
      if (hit && !s.closing && w.startMs - last > 1500) {
        out.push(p.style === "broll" ? { at: ms(w.startMs, fps), file: "sfx/click.wav", volume: 0.3 } : { at: ms(w.startMs, fps), file: "sfx/pop.wav", volume: 0.45 });
        last = w.startMs;
      }
    }
  });
  return out;
};

const Tag = ({ company }: { company: string }) => (
  <div style={{ position: "absolute", top: 120, width: "100%", display: "flex", justifyContent: "center" }}>
    <div style={{ fontFamily: FONT, fontSize: 38, fontWeight: 700, color: "#FFFFFF", background: "rgba(0,0,0,0.38)", padding: "12px 28px", borderRadius: 999 }}>{company}</div>
  </div>
);

const Progress = ({ accent }: { accent: string }) => {
  const frame = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();
  return <div style={{ position: "absolute", top: 0, left: 0, height: 10, width: `${(frame / durationInFrames) * 100}%`, background: accent }} />;
};

// The company's own last line on its colour
const Closing = ({ scene, p }: { scene: Scene; p: ShortProps }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = scene.startMs + (frame / fps) * 1000;
  const card = spring({ frame, fps, config: { damping: 200 }, durationInFrames: 12 });
  return (
    <AbsoluteFill style={{ backgroundColor: p.brand.colour, justifyContent: "center", padding: "0 100px", fontFamily: FONT, clipPath: `circle(${interpolate(card, [0, 1], [0, 150])}% at 50% 50%)` }}>
      <div style={{ fontSize: 96, fontWeight: 800, lineHeight: 1.1, color: "#FFFFFF", textAlign: "center" }}>
        {scene.words.map((w, i) => {
          const pop = spring({ frame: frame - ms(w.startMs - scene.startMs, fps), fps, config: { damping: 15, stiffness: 170 } });
          const said = w.startMs <= t;
          return (
            <span key={i} style={{ display: "inline-block", marginRight: 24, opacity: interpolate(pop, [0, 1], [0.25, 1]), translate: `0 ${interpolate(pop, [0, 1], [30, 0])}px`, color: said && w.accent ? p.brand.accent : "#FFFFFF" }}>
              {w.text}
            </span>
          );
        })}
      </div>
      <div style={{ position: "absolute", bottom: 360, width: "100%", left: 0, textAlign: "center", fontSize: 44, fontWeight: 600, color: p.brand.accent, opacity: interpolate(frame, [10, 20], [0, 1], { extrapolateLeft: "clamp", extrapolateRight: "clamp" }) }}>
        {p.brand.company}
      </div>
    </AbsoluteFill>
  );
};

// A scene comes in: kinetic jumps in, captions slides up, b-roll fades over the last picture
const Enter = ({ children, style, first }: { children: React.ReactNode; style: ShortProps["style"]; first: boolean }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  if (first) return <AbsoluteFill>{children}</AbsoluteFill>;
  if (style === "broll") {
    return <AbsoluteFill style={{ opacity: interpolate(frame, [0, OVERLAP], [0, 1], { extrapolateRight: "clamp", easing: Easing.inOut(Easing.sin) }) }}>{children}</AbsoluteFill>;
  }
  const s = spring({ frame, fps, config: { damping: 200 }, durationInFrames: style === "kinetic" ? 7 : 10 });
  return (
    <AbsoluteFill
      style={
        style === "kinetic"
          ? { scale: String(interpolate(s, [0, 1], [1.25, 1])), opacity: interpolate(s, [0, 0.5], [0, 1], { extrapolateRight: "clamp" }) }
          : { translate: `0 ${interpolate(s, [0, 1], [1920, 0])}px` }
      }
    >
      {children}
    </AbsoluteFill>
  );
};

const Broll = ({ scene, n, p }: { scene: Scene; n: number; p: ShortProps }) => {
  const frame = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();
  const t = frame / durationInFrames;
  const side = n % 2 ? 1 : -1;
  return (
    <AbsoluteFill>
      {/* far layer: the same picture, blurred, moves one way */}
      <AbsoluteFill style={{ translate: `${side * interpolate(t, [0, 1], [40, -40])}px 0` }}>
        <Picture picture={scene.picture} colour={p.brand.colour} n={n} dim={0.35} blur={36} />
      </AbsoluteFill>
      {/* near layer: the sharp picture on a card, moves the other way and closer */}
      <div
        style={{
          position: "absolute",
          left: 70,
          right: 70,
          top: 260,
          bottom: 520,
          borderRadius: 40,
          overflow: "hidden",
          boxShadow: "0 40px 90px rgba(0,0,0,0.5)",
          translate: `${side * interpolate(t, [0, 1], [-24, 24])}px ${interpolate(t, [0, 1], [16, -16])}px`,
          scale: String(interpolate(t, [0, 1], [1, 1.04])),
        }}
      >
        <Picture picture={scene.picture} colour={p.brand.colour} n={n + 1} />
      </div>
      <Captions scene={scene} accent={p.brand.accent} small />
    </AbsoluteFill>
  );
};

export const Short = (p: ShortProps) => {
  const { fps } = useVideoConfig();
  const list = p.scenes;
  return (
    <AbsoluteFill style={{ backgroundColor: "#000" }}>
      {list.map((s, i) => {
        const from = ms(s.startMs, fps) - (i && p.style === "broll" ? OVERLAP : 0);
        const until = i + 1 < list.length ? ms(list[i + 1].startMs, fps) : ms(p.durationMs, fps);
        return (
          <Sequence key={i} name={s.closing ? "Closing" : `Scene ${i + 1}`} from={from} durationInFrames={Math.max(1, until - from)}>
            <Enter style={p.style} first={i === 0}>
              {s.closing ? (
                <Closing scene={s} p={p} />
              ) : p.style === "broll" ? (
                <Broll scene={s} n={i} p={p} />
              ) : (
                <>
                  <Picture picture={s.picture} colour={p.brand.colour} n={i} dim={p.style === "kinetic" ? 0.5 : 0} blur={p.style === "kinetic" ? 3 : 0} />
                  {p.style === "captions" ? <AbsoluteFill style={{ background: "linear-gradient(180deg, rgba(0,0,0,0.25) 0%, rgba(0,0,0,0) 22%, rgba(0,0,0,0) 50%, rgba(0,0,0,0.55) 100%)" }} /> : null}
                  {p.style === "kinetic" ? <Kinetic scene={s} accent={p.brand.accent} /> : <Captions scene={s} accent={p.brand.accent} />}
                </>
              )}
            </Enter>
          </Sequence>
        );
      })}
      {p.brand.company && !list.some((s) => s.closing && ms(s.startMs, fps) === 0) ? (
        <Sequence name="Company" durationInFrames={list.find((s) => s.closing) ? ms(list.find((s) => s.closing)!.startMs, fps) : undefined}>
          <Tag company={p.brand.company} />
        </Sequence>
      ) : null}
      <Progress accent={p.brand.accent} />
      <Sound p={p} cues={cues(p, fps)} />
    </AbsoluteFill>
  );
};
