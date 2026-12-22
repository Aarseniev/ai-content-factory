import { Composition } from "remotion";
import "./fonts";
import { calculateMetadata, FPS, Short } from "./Short";

// One composition for every video. The studio passes the real content as props (see src/types.ts).
// The default props show a small sample in Remotion Studio: npm run dev
export const RemotionRoot: React.FC = () => {
  return (
    <Composition
      id="Short"
      component={Short}
      durationInFrames={150}
      fps={FPS}
      width={1080}
      height={1920}
      calculateMetadata={calculateMetadata}
      defaultProps={{
        style: "captions" as const,
        durationMs: 5000,
        brand: { company: "Thistlecombe Garden Centre", colour: "#1F4D3A", accent: "#FFD166" },
        voice: "sample/voice.wav",
        music: "music/ukulele.mp3",
        musicVolume: 0.22,
        sounds: true,
        scenes: [
          {
            startMs: 0,
            endMs: 5000,
            picture: { src: "sample/photo.jpg", kind: "photo" as const },
            words: [
              { text: "Tomatoes", startMs: 300, endMs: 900, accent: true, emoji: "🍅" },
              { text: "need", startMs: 900, endMs: 1200 },
              { text: "steady", startMs: 1200, endMs: 1700, accent: true },
              { text: "water,", startMs: 1700, endMs: 2300, emoji: "💧" },
              { text: "not", startMs: 2600, endMs: 2900 },
              { text: "a", startMs: 2900, endMs: 3000 },
              { text: "sudden", startMs: 3000, endMs: 3500 },
              { text: "soak.", startMs: 3500, endMs: 4200 },
            ],
          },
        ],
      }}
    />
  );
};
