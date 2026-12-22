// What the studio sends for one video. Times are in milliseconds from the start of the video.
export type Word = {
  text: string;
  startMs: number;
  endMs: number;
  accent?: boolean; // a key word: shown in the accent colour
  emoji?: string; // shown with the word in the captions style
  fit?: number; // the largest font size in pixels at which the word fits on one line
};

export type Picture = { src: string; kind: "photo" | "clip" };

export type Scene = {
  startMs: number;
  endMs: number;
  words: Word[];
  picture: Picture | null;
  closing?: boolean; // the company's own last line, shown on its colour
};

export type Style = "kinetic" | "captions" | "broll";

export type ShortProps = {
  style: Style;
  durationMs: number;
  brand: { company: string; colour: string; accent: string };
  voice: string;
  music: string | null; // null: no music
  musicVolume: number; // 0 to 1, while nobody speaks
  sounds: boolean; // short effects on cuts and key words
  scenes: Scene[];
};
