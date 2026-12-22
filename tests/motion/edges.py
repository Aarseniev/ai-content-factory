"""Checks that no text is cut at the edges of the video, in every style, with the longest words we can think of.
The test video has black pictures and no company name, so any bright pixel near an edge must be text.
Run: python tests/motion/edges.py  (needs Node and the motion/ project with its packages)"""

import json
import os
import pathlib
import subprocess
import sys
import tempfile
import wave

import numpy as np
from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from studio import motion  # noqa: E402

LINES = [
    "Strawberries, raspberries and gooseberries need approximately 25 millimetres every week.",
    "WWWWWWWWWW mmmmmmmmmm! Thistlecombe's overwintering, unquestionably straightforward recommendations.",
    "Water deeply, slowly, at the base: 5 litres, 2 or 3 times a week, in the morning.",
]
MARGIN, FPS = 40, 30


def words(text: str, start: float) -> tuple[list[dict], float]:
    out, t = [], start
    for w in text.split():
        out.append({"text": w, "startMs": round(t * 1000), "endMs": round((t + 0.38) * 1000), "accent": len(w) > 9, "fit": motion.fit(w), "emoji": motion.emoji(w)})
        t += 0.4
    return out, t + 0.3


def main() -> int:
    work = pathlib.Path(tempfile.mkdtemp())
    scenes, t = [], 0.0
    for line in LINES:
        ws, end = words(line, t + 0.2)
        scenes.append({"startMs": round(t * 1000), "endMs": round(end * 1000), "words": ws, "picture": None})
        t = end
    with wave.open(str(work / "silence.wav"), "wb") as f:
        f.setnchannels(1), f.setsampwidth(2), f.setframerate(24000), f.writeframes(np.zeros(int(24000 * t), "<i2").tobytes())
    bad = 0
    for style in motion.STYLES:
        props = {"style": style, "durationMs": round(t * 1000), "voice": "", "music": None, "musicVolume": 0, "sounds": False,
                 "brand": {"company": "", "colour": "#000000", "accent": "#FFD166"}, "scenes": scenes}
        server, base = motion.serve(work)
        props["voice"] = base + "silence.wav"
        (work / "props.json").write_text(json.dumps(props), "utf-8")
        out = work / f"{style}.mp4"
        npx = "npx.cmd" if os.name == "nt" else "npx"
        r = subprocess.run([npx, "--no-install", "remotion", "render", "src/index.ts", "Short", str(out), f"--props={work / 'props.json'}", f"--concurrency={os.environ.get('MOTION_CONCURRENCY', '4')}", "--log=error"], cwd=ROOT / "motion", capture_output=True, text=True)
        server.shutdown()
        if r.returncode:
            print(style, "render failed", r.stderr[-800:])
            return 1
        ff = os.environ.get("FFMPEG") or "ffmpeg"
        raw = subprocess.run([ff, "-loglevel", "error", "-i", str(out), "-vf", "fps=10,format=gray", "-f", "rawvideo", "-"], capture_output=True).stdout
        before = bad
        frames = np.frombuffer(raw, np.uint8).reshape(-1, 1920, 1080)
        for i, fr in enumerate(frames):
            edge = np.concatenate([fr[16:, :MARGIN].ravel(), fr[16:, -MARGIN:].ravel(), fr[-MARGIN:, :].ravel()])
            if (edge > 90).sum() > 20:
                bad += 1
                Image.fromarray(fr).save(work / f"{style}-cut-{i}.png")
        print(style, len(frames), "frames checked, text near an edge in", bad - before, "of them")
    print("ALL PASSED" if not bad else f"FAILED, see {work}")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
