"""Makes the video with Remotion (the project in motion/): moving text, highlighted words, sound effects and music.
The studio prepares the voice and the pictures, writes them with the timing of every word into props.json,
and calls `npx remotion render`. Remotion reads the files over a small web server that only this computer can reach."""

import functools
import http.server
import json
import logging
import pathlib
import re
import subprocess
import threading
from typing import Any

from PIL import Image, ImageFont, ImageOps

from . import config, render

log = logging.getLogger("studio")
STYLES = ("kinetic", "captions", "broll")
MUSIC = {"kinetic": "music/motions.mp3", "captions": "music/ukulele.mp3", "broll": "music/inspiration.mp3"}
QUIET = {"a", "an", "the", "and", "or", "but", "if", "of", "to", "in", "on", "at", "for", "from", "with", "is", "it", "its", "it's", "are", "was", "be", "can", "may", "will",
         "this", "that", "these", "those", "your", "you", "they", "them", "their", "we", "our", "not", "no", "so", "as", "by", "than", "then", "there", "here", "what", "when",
         "much", "more", "most", "very", "just", "only", "also", "every", "each", "some", "many", "about", "into", "after", "before", "other", "which", "would", "should", "could"}
# A small picture for a word in the captions style. The key is the start of the word.
EMOJI = {"water": "💧", "rain": "🌧️", "sun": "☀️", "hot": "🔥", "heat": "🔥", "tomato": "🍅", "bee": "🐝", "flower": "🌸", "rose": "🌹", "plant": "🌱", "seed": "🌱",
         "leaf": "🍃", "leav": "🍃", "tree": "🌳", "lawn": "🌿", "grass": "🌿", "pot": "🪴", "soil": "🟫", "compost": "♻️", "mulch": "🍂", "frost": "❄️", "cold": "❄️", "winter": "❄️",
         "spring": "🌷", "bulb": "🌷", "summer": "☀️", "morning": "🌅", "evening": "🌙", "night": "🌙", "week": "📅", "day": "📅", "time": "⏰", "money": "💷", "price": "💷",
         "free": "🎁", "safe": "✅", "never": "🚫", "wrong": "❌", "disease": "🦠", "finger": "👉", "warm": "🌡️", "fruit": "🍎", "apple": "🍎", "vegetable": "🥕", "carrot": "🥕"}


@functools.cache
def font() -> ImageFont.FreeTypeFont:
    f = ImageFont.truetype(str(config.MOTION / "public" / "fonts" / "Figtree.ttf"), 100)
    f.set_variation_by_axes([900])  # the heaviest weight is the widest
    return f


def fit(word: str, width: int = 860) -> int:
    """The largest font size in pixels at which the word still fits between the safe margins."""
    try:
        wide = font().getlength(word)
    except OSError:  # without the font file, assume wide letters
        wide = 70.0 * len(word)
    return int(width * 100 / max(1.0, wide))


def bare(word: str) -> str:
    return re.sub(r"[^\w'’%£$€°-]", "", word).lower()


def accents(words: list[str], title: str) -> set[int]:
    """Key words: numbers first, then words of the title, then long words. About one in four."""
    topic = {bare(w)[:5] for w in title.split() if len(bare(w)) >= 4 and bare(w) not in QUIET}
    score = {}
    for i, w in enumerate(words):
        b = bare(w)
        if not b or b in QUIET:
            continue
        s = 3 if re.search(r"\d", b) else 2 if b[:5] in topic else 1 if len(b) >= 7 else 0
        if s:
            score[i] = s
    best = sorted(score, key=lambda i: (-score[i], i))[: max(1, len(words) // 4)]
    return set(best)


def emoji(word: str) -> str | None:
    b = bare(word)
    return next((e for k, e in EMOJI.items() if b.startswith(k)), None)


def props(track: render.Track, files: list[str | None], kinds: list[str], brand: dict[str, str], title: str, closing: bool, style: str, music: str | None) -> dict[str, Any]:
    _, timed, starts, ends = track
    scenes = []
    for n, words in enumerate(timed):
        last = closing and n == len(timed) - 1
        key = accents([w[0] for w in words], title if not last else brand.get("company", ""))
        used: set[str] = set()
        out = []
        for i, (text, a, b) in enumerate(words):
            w: dict[str, Any] = {"text": text, "startMs": round((starts[n] + a) * 1000), "endMs": round((starts[n] + b) * 1000), "accent": i in key, "fit": fit(text)}
            e = emoji(text)
            if e and e not in used and not last:
                w["emoji"] = e
                used.add(e)
            out.append(w)
        scenes.append({"startMs": round(starts[n] * 1000), "endMs": round(ends[n] * 1000), "words": out, "closing": last,
                       "picture": {"src": files[n], "kind": kinds[n]} if files[n] and not last else None})
    return {"style": style, "durationMs": round(ends[-1] * 1000), "voice": "voice.wav", "music": music, "musicVolume": 0.3, "sounds": True, "scenes": scenes,
            "brand": {"company": brand.get("company", ""), "colour": render.colour(brand.get("colour", ""), "#1F4D3A"), "accent": render.colour(brand.get("accent", ""), "#FFD166")}}


def prepare(scene: int, found: dict[str, Any] | None, folder: pathlib.Path) -> tuple[str | None, str]:
    """A photo is made smaller than its 1080 by 1920 frame needs, a clip is cut to that size. A broken file leaves the scene on the company colour."""
    if not found:
        return None, "photo"
    try:
        if found["kind"] == "clip":
            render.ffmpeg("-i", found["path"], "-t", "30", "-an", "-vf", f"scale={render.W}:{render.H}:force_original_aspect_ratio=increase,crop={render.W}:{render.H},fps={render.FPS}",
                          "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-threads", render.THREADS, f"clip{scene}.mp4", where=folder)
            return f"clip{scene}.mp4", "clip"
        photo = ImageOps.exif_transpose(Image.open(found["path"])).convert("RGB")
        ImageOps.fit(photo, (round(render.W * 1.2), round(render.H * 1.2)), Image.Resampling.LANCZOS, centering=(0.5, 0.45)).save(folder / f"photo{scene}.jpg", quality=88)
        return f"photo{scene}.jpg", "photo"
    except (OSError, ValueError, RuntimeError, Image.DecompressionBombError) as e:
        log.warning("The picture of scene %s can not be used: %s", scene + 1, e)
        found["failed"] = True
        return None, "photo"


class Files(http.server.SimpleHTTPRequestHandler):
    def end_headers(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        super().end_headers()

    def log_message(self, *_: Any) -> None:
        pass


def serve(folder: pathlib.Path) -> tuple[http.server.ThreadingHTTPServer, str]:
    s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Files, directory=str(folder)))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s, f"http://127.0.0.1:{s.server_port}/"


def remotion(folder: pathlib.Path, title: str) -> None:
    where = config.MOTION
    entry = str(where / "build") if (where / "build" / "index.html").exists() else "src/index.ts"  # the image has it bundled once, so each video starts at once
    cli = where / "node_modules" / "@remotion" / "cli" / "remotion-cli.js"
    cmd = ([config.NODE, str(cli)] if cli.exists() else [config.NPX, "--no-install", "remotion"]) + ["render", entry, "Short", str(folder / "video.mp4"), f"--props={folder / 'props.json'}",
           f"--concurrency={config.MOTION_CONCURRENCY}", "--codec=h264", "--crf=21", "--x264-preset=veryfast", "--audio-bitrate=128k", "--log=error"]
    if config.REMOTION_LICENSE:
        cmd.append(f"--license-key={config.REMOTION_LICENSE}")
    r = subprocess.run(cmd, cwd=where, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1500, check=False)
    if r.returncode or not (folder / "video.mp4").exists():
        log.error("Remotion: %s", (r.stderr or r.stdout)[-2000:])
        raise RuntimeError("The video could not be put together.")
    render.ffmpeg("-i", "video.mp4", "-c", "copy", "-metadata", f"title={title}", "-movflags", "+faststart", "final.mp4", where=folder)
    (folder / "final.mp4").replace(folder / "video.mp4")


def build(track: render.Track, pictures: list[dict[str, Any] | None], brand: dict[str, str], title: str, folder: pathlib.Path, closing: bool) -> dict[str, Any]:
    """Like render.build, but with Remotion. Writes video.mp4 and cover.jpg into the folder."""
    sound, timed, starts, ends = track
    style = brand.get("style") if brand.get("style") in STYLES else "captions"
    music = None if str(brand.get("music", "")).lower() in ("none", "off", "no") else MUSIC[style]
    render.save_wave(sound, folder / "raw.wav")
    render.ffmpeg("-i", "raw.wav", "-af", "loudnorm=I=-15:TP=-1.5:LRA=11,aresample=48000", "voice.wav", where=folder)
    got = [prepare(i, None if closing and i == len(timed) - 1 else pictures[i], folder) for i in range(len(timed))]
    p = props(track, [g[0] for g in got], [g[1] for g in got], brand, title, closing, style, music)
    server, base = serve(folder)
    try:
        p["voice"] = base + "voice.wav"
        for s in p["scenes"]:
            if s["picture"]:
                s["picture"]["src"] = base + s["picture"]["src"]
        (folder / "props.json").write_text(json.dumps(p, ensure_ascii=False), "utf-8")
        remotion(folder, title)
    finally:
        server.shutdown()
    render.ffmpeg("-ss", f"{min(1.0, ends[0] / 2):.2f}", "-i", "video.mp4", "-frames:v", "1", "-q:v", "3", "cover.jpg", where=folder)
    return {"seconds": round(ends[-1], 1), "starts": [round(s, 2) for s in starts], "style": style}


