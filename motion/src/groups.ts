import type { Word } from "./types";

// Words that are on the screen together. A new group starts after a comma or full stop, or when the line is full.
export const groups = (words: Word[], most: number, chars: number): Word[][] => {
  const out: Word[][] = [[]];
  for (const w of words) {
    const now = out[out.length - 1];
    const line = now.map((x) => x.text).join(" ");
    if (line && (now.length >= most || line.length + w.text.length > chars || /[.,!?;:]$/.test(line))) {
      out.push([]);
    }
    out[out.length - 1].push(w);
  }
  return out.filter((g) => g.length);
};

// The group that is on the screen at this time, and when it ends
export const current = (sets: Word[][], t: number, sceneEnd: number) => {
  let i = 0;
  while (i + 1 < sets.length && sets[i + 1][0].startMs <= t) i++;
  const end = i + 1 < sets.length ? sets[i + 1][0].startMs : sceneEnd;
  return { index: i, words: sets[i], end };
};
