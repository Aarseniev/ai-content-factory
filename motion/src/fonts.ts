import { loadFont } from "@remotion/fonts";
import { staticFile } from "remotion";

export const FONT = "Figtree";

loadFont({ family: FONT, url: staticFile("fonts/Figtree.ttf"), weight: "300 900", format: "truetype" });
