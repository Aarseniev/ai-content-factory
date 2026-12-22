"""Prepares the music and sound effects in public/. Run once: python tools/sounds.py <folder with the downloads> <ffmpeg>
Sources and licences are in public/CREDITS.md. The whoosh is made here from noise, so it has no outside source."""

import pathlib
import subprocess
import sys
import wave

import numpy as np

src, ff = pathlib.Path(sys.argv[1]), sys.argv[2]
pub = pathlib.Path(__file__).parent.parent / "public"
MUSIC = {"ukulele.mp3": "Ukulele Song.mp3", "motions.mp3": "Motions.mp3", "inspiration.mp3": "Inspiration.mp3"}
SFX = {"pop.wav": "kenney/pluck_001.wav", "click.wav": "kenney/click_002.wav", "tick.wav": "kenney/tick_002.wav"}


def run(*a: str) -> None:
    subprocess.run([ff, "-hide_banner", "-loglevel", "error", "-y", *a], check=True)


for out, name in MUSIC.items():  # 75 seconds are enough for a short, at an even loudness
    run("-i", str(src / name), "-t", "75", "-af", "loudnorm=I=-16:TP=-2:LRA=9,afade=t=out:st=72:d=3,aresample=44100", "-ac", "2", "-b:a", "128k", str(pub / "music" / out))
for out, name in SFX.items():
    run("-i", str(src / name), "-af", "loudnorm=I=-18:TP=-3,aresample=44100", "-ac", "1", str(pub / "sfx" / out))

# whoosh: noise through a band that sweeps up and down, with a soft rise and fall
rate, n = 44100, int(44100 * 0.55)
rng = np.random.default_rng(7)
noise = rng.standard_normal(n)
t = np.linspace(0, 1, n)
centre = 300 + 2600 * np.sin(np.pi * t) ** 2
spec = np.fft.rfft(noise)
freqs = np.fft.rfftfreq(n, 1 / rate)
out = np.zeros(n)
for i in range(0, n, 1024):  # short pieces, each with its own band
    seg = np.zeros(n)
    seg[i:i + 1024] = noise[i:i + 1024] * np.hanning(min(1024, n - i))
    s = np.fft.rfft(seg)
    s *= np.exp(-((freqs - centre[i]) / (0.6 * centre[i])) ** 2)
    out += np.fft.irfft(s, n)
out *= np.sin(np.pi * t) ** 1.5
out = out / np.abs(out).max() * 0.6
with wave.open(str(pub / "sfx" / "whoosh.wav"), "wb") as f:
    f.setnchannels(1)
    f.setsampwidth(2)
    f.setframerate(rate)
    f.writeframes((out * 32767).astype("<i2").tobytes())
print("ok")
