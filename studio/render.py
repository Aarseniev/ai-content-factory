"""Puts voice, pictures and captions together with FFmpeg. The result is a vertical MP4 that YouTube, Instagram and TikTok accept."""

import logging
import pathlib
import re
import subprocess
import wave
from typing import Any

import numpy as np
from PIL import Image, ImageOps

from . import config, voice

log = logging.getLogger("studio")
FPS = 30
THREADS = "2"  # more threads need more memory
PAUSE = 0.28  # seconds of silence between two scenes
W, H = config.WIDTH, config.HEIGHT
Track = tuple[np.ndarray, list[list[voice.Word]], list[float], list[float]]


def ffmpeg(*args: str, where: pathlib.Path) -> None:
    r = subprocess.run([config.FFMPEG, "-hide_banner", "-loglevel", "error", "-y", "-filter_threads", "1", *args], cwd=where, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900, check=False)
    if r.returncode:
        log.error("FFmpeg: %s", r.stderr[-1500:])
        raise RuntimeError("The video could not be put together.")


def colour(text: str, default: str) -> str:
    return text if re.fullmatch(r"#[0-9A-Fa-f]{6}", text or "") else default


def ass(c: str) -> str:
    return f"&H00{c[5:7]}{c[3:5]}{c[1:3]}".upper()


def stamp(t: float) -> str:
    cs = max(0, round(t * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02}:{cs // 100 % 60:02}.{cs % 100:02}"


def safe(t: str) -> str:
    return t.replace("\\", "").replace("{", "(").replace("}", ")").replace("\n", " ")


def groups(words: list[voice.Word]) -> list[list[voice.Word]]:
    """Up to four words at a time on the screen. A new group starts after a comma or a full stop."""
    out: list[list[voice.Word]] = [[]]
    for w in words:
        line = " ".join(x[0] for x in out[-1])
        if line and (len(out[-1]) == 4 or len(line) + len(w[0]) > 20 or line[-1] in ".,!?;:"):
            out.append([])
        out[-1].append(w)
    return [g for g in out if g]


def captions(scenes: list[list[voice.Word]], starts: list[float], ends: list[float], brand: dict[str, str], closing: bool) -> str:
    """The words light up while they are spoken."""
    accent, white = ass(colour(brand.get("accent", ""), "#FFD166")), "&H00FFFFFF"
    style = "Figtree Captions,{size},&H00FFFFFF,&H00FFFFFF,&H00101010,&H78000000,0,0,0,0,100,100,0,0,1,{line:.1f},{shadow:.1f},{place},{side},{side},{up},1"
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Say,{style.format(size=round(W * 0.1), line=W * 0.0065, shadow=W * 0.003, place=2, side=W // 12, up=round(H * 0.27))}
Style: End,{style.format(size=round(W * 0.115), line=0, shadow=0, place=5, side=W // 10, up=0)}
Style: Name,{style.format(size=round(W * 0.042), line=W * 0.003, shadow=0, place=8, side=40, up=round(H * 0.075))}

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = []
    if brand.get("company"):
        lines.append(f"Dialogue: 0,{stamp(0)},{stamp(starts[-1] if closing else ends[-1])},Name,,0,0,0,,{safe(brand['company'])}")
    for n, words in enumerate(scenes):
        if closing and n == len(scenes) - 1:
            lines.append(f"Dialogue: 1,{stamp(starts[n])},{stamp(ends[n])},End,,0,0,0,,{safe(' '.join(w[0] for w in words))}")
            continue
        sets = groups(words)
        for g, group in enumerate(sets):
            until = sets[g + 1][0][1] if g + 1 < len(sets) else ends[n] - starts[n]
            for i, (_, begin, _) in enumerate(group):
                stop = group[i + 1][1] if i + 1 < len(group) else until
                text = " ".join(f"{{\\c{accent}&}}{safe(w[0])}{{\\c{white}&}}" if j == i else safe(w[0]) for j, w in enumerate(group))
                if stamp(starts[n] + stop) != stamp(starts[n] + begin):
                    lines.append(f"Dialogue: 1,{stamp(starts[n] + begin)},{stamp(starts[n] + stop)},Say,,0,0,0,,{text}")
    return head + "\n".join(lines) + "\n"


def picture(scene: int, found: dict[str, Any] | None, frames: int, brand: dict[str, str], folder: pathlib.Path) -> str:
    """One silent piece of video for one scene. Photos move by exactly one pixel per frame, which looks smooth."""
    out, size = f"part{scene}.mp4", f"{W}:{H}"
    code = ["-an", "-r", str(FPS), "-frames:v", str(frames), "-c:v", "libx264", "-preset", "ultrafast", "-crf", "16", "-threads", THREADS, "-pix_fmt", "yuv420p", "-video_track_timescale", "15360", out]
    try:
        if found and found["kind"] == "clip":
            ffmpeg("-stream_loop", "-1", "-i", found["path"], "-vf", f"scale={size}:force_original_aspect_ratio=increase,crop={size},setsar=1,fps={FPS}", *code, where=folder)
            return out
        if found:
            way = frames + 2
            photo = ImageOps.exif_transpose(Image.open(found["path"])).convert("RGB")
            step = "n" if scene % 2 else f"{way}-n"
            wide = photo.width / photo.height > W / H * 1.15  # a wide photo moves along its side
            ImageOps.fit(photo, (W + way, H) if wide else (W, H + way), Image.Resampling.LANCZOS, centering=(0.5, 0.45)).save(folder / f"photo{scene}.png", compress_level=1)
            ffmpeg("-framerate", str(FPS), "-i", f"photo{scene}.png", "-vf", f"format=gbrp,loop=loop=-1:size=1,setpts=N/{FPS}/TB,crop={size}:x='{step if wide else 0}':y='{0 if wide else step}':exact=1,setsar=1", *code, where=folder)
            return out
    except (OSError, ValueError, RuntimeError, Image.DecompressionBombError) as e:
        log.warning("The picture of scene %s can not be used: %s", scene + 1, e)
        found["failed"] = True  # type: ignore[index]
    ffmpeg("-f", "lavfi", "-i", f"color=c=0x{colour(brand.get('colour', ''), '#1F4D3A')[1:]}:s={W}x{H}:r={FPS}", *code, where=folder)
    return out


def speech(lines: list[str], brand: dict[str, str]) -> Track:
    """The whole voice track. Scenes start exactly on a frame, so picture and sound stay together."""
    sound, timed, starts, ends, at = [], [], [], [], 0
    for text in lines:
        wav, words = voice.speak(text, brand.get("voice") or "bf_emma", brand.get("language") or "British English")
        frames = int(np.ceil((len(wav) / voice.RATE + PAUSE) * FPS))
        block = np.zeros(frames * voice.RATE // FPS, dtype=np.float32)
        block[:len(wav)] = wav
        sound.append(block)
        timed.append(words)
        starts.append(at / FPS)
        at += frames
        ends.append(at / FPS)
    return np.concatenate(sound), timed, starts, ends


def save_wave(sound: np.ndarray, file: pathlib.Path) -> None:
    with wave.open(str(file), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(voice.RATE)
        f.writeframes((np.clip(sound, -1, 1) * 32767).astype("<i2").tobytes())


def build(track: Track, pictures: list[dict[str, Any] | None], brand: dict[str, str], title: str, folder: pathlib.Path, closing: bool) -> dict[str, Any]:
    """closing: the last line is the company's own, shown large on its colour. Writes video.mp4 and cover.jpg into the folder."""
    sound, timed, starts, ends = track
    save_wave(sound, folder / "voice.wav")
    parts = [picture(i, None if closing and i == len(timed) - 1 else pictures[i], round((ends[i] - starts[i]) * FPS), brand, folder) for i in range(len(timed))]
    (folder / "parts.txt").write_text("".join(f"file {p}\n" for p in parts), encoding="utf-8")
    (folder / "words.ass").write_text(captions(timed, starts, ends, brand, closing), encoding="utf-8")
    (folder / "fonts").mkdir(exist_ok=True)
    (folder / "fonts" / "captions.ttf").write_bytes((config.ROOT / "fonts" / "captions.ttf").read_bytes())
    # Sound and picture in two steps: in one step FFmpeg needs twice the memory
    ffmpeg("-i", "voice.wav", "-af", "loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000", "-c:a", "aac", "-b:a", "128k", "-ac", "2", "voice.m4a", where=folder)
    ffmpeg("-f", "concat", "-i", "parts.txt", "-i", "voice.m4a", "-map", "0:v", "-map", "1:a", "-vf", "ass=words.ass:fontsdir=fonts",
           "-c:v", "libx264", "-preset", config.PRESET, "-crf", "21", "-threads", THREADS, "-rc-lookahead", "15", "-maxrate", "12M", "-bufsize", "24M", "-pix_fmt", "yuv420p",
           "-c:a", "copy", "-movflags", "+faststart", "-metadata", f"title={title}", "-shortest", "video.mp4", where=folder)
    ffmpeg("-ss", f"{min(1.0, ends[0] / 2):.2f}", "-i", "video.mp4", "-frames:v", "1", "-q:v", "3", "cover.jpg", where=folder)
    return {"seconds": round(ends[-1], 1), "starts": [round(s, 2) for s in starts]}
