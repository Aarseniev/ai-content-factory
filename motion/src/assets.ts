import { staticFile } from "remotion";

// A file of the studio comes as a full address, a file of this project by its name in public/
export const src = (name: string) => (/^https?:\/\//.test(name) ? name : staticFile(name));

export const ms = (t: number, fps: number) => Math.round((t / 1000) * fps);
