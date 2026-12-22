"""Settings from environment variables. See .env.example."""

import os
import pathlib


def env(name: str, default: str = "") -> str:
    return os.environ.get(name, "").strip() or default


ROOT = pathlib.Path(__file__).parent
DATA = pathlib.Path(env("DATA_DIR", "/data"))  # finished videos and the spending of today
OWN_CLIPS = pathlib.Path(env("OWN_CLIPS_DIR", "/clips"))  # photos and clips of the company, used before any stock picture
PORT = int(env("PORT", "8000"))
TOKEN = env("STUDIO_TOKEN")  # n8n sends it with every request

# Writing
MODEL = env("MODEL", "claude-haiku-5-5")
PRICE = {"claude-haiku-5-5": (0.10, 0.50), "claude-sonnet-5-5": (2, 10), "claude-opus-5-5": (4, 20)}  # dollars per million tokens, December 2026
DAILY_BUDGET_USD = float(env("DAILY_BUDGET_USD", "1"))

# Voice: Kokoro, an open model that runs on the server itself. English only.
VOICE_MODEL = env("VOICE_MODEL", "/models/kokoro.onnx")
VOICES = env("VOICES", "/models/voices.bin")

# Pictures
PEXELS_KEY = env("PEXELS_KEY")
PEXELS_API = env("PEXELS_API", "https://api.pexels.com")
OPENVERSE_API = env("OPENVERSE_API", "https://api.openverse.org")
PLAIN_WEB = env("PLAIN_WEB") == "1"  # only for tests: allows links to this computer

# Video
WIDTH = int(env("WIDTH", "1080"))
HEIGHT = WIDTH * 16 // 9
FFMPEG = env("FFMPEG", "ffmpeg")
PRESET = env("X264_PRESET", "veryfast")
KEEP_DAYS = int(env("KEEP_DAYS", "60"))
MAKER = env("VIDEO_MAKER", "remotion")  # remotion: moving text, effects and music. ffmpeg: the older, plainer and faster way
MOTION = pathlib.Path(env("MOTION_DIR", str(ROOT.parent / "motion")))
NODE = env("NODE", "node")
NPX = env("NPX", "npx.cmd" if os.name == "nt" else "npx")
MOTION_CONCURRENCY = env("MOTION_CONCURRENCY", "1")  # browser tabs that draw frames at the same time. Each needs about 300 MB of memory
REMOTION_LICENSE = env("REMOTION_LICENSE_KEY")  # only for companies with more than 3 people, see README

# Public demo
DEMO = env("DEMO") == "1"
DEMO_PER_HOUR = int(env("DEMO_PER_HOUR", "4"))
DEMO_ARTICLES = pathlib.Path(env("DEMO_ARTICLES", "/demo/articles.json"))
DEMO_ORIGINS = env("DEMO_ORIGINS", "https://aarseniev.github.io").split()
