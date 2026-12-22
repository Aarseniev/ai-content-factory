"""The two jobs of the studio: write a script, make a video."""

import json
import logging
import pathlib
import re
import secrets
import shutil
import threading
import time
from collections.abc import Callable
from typing import Any

from . import config, footage, motion, render, sources, voice, writer
from .sources import Unusable

log = logging.getLogger("studio")
one_video = threading.Lock()  # a small server makes one video at a time, the others wait


def script(order: dict[str, Any]) -> dict[str, Any]:
    links = [str(x).strip() for x in order.get("links") or [] if str(x).strip()][:5]
    found = [sources.read(x) for x in links]
    if text := sources.tidy(str(order.get("text") or "")):
        found.append({"url": "", "title": str(order.get("topic") or "Text of the owner")[:200], "text": text})
    if not found:
        raise Unusable("There is no source. Please give a link to a page with the facts.")
    began = time.perf_counter()
    r = writer.write(str(order.get("topic") or "")[:300], found, order.get("brand") or {}, str(order.get("wish") or ""), order.get("before"), footage.names())
    log.info("script: %s scenes, %s tries, %s problems, %.1f s, $%.5f", len(r["scenes"]), r["tries"], len(r["problems"]), time.perf_counter() - began, r["usd"])
    return {**r, "sources": [{"url": s["url"], "title": s["title"]} for s in found]}


def tidy_up() -> None:
    for d in config.DATA.glob("videos/*"):
        if d.is_dir() and d.stat().st_mtime < time.time() - config.KEEP_DAYS * 86400:
            shutil.rmtree(d, ignore_errors=True)


def video(number: str, text: dict[str, Any], brand: dict[str, str], say: Callable[[str], None] = lambda _: None) -> dict[str, Any]:
    """Asked twice for the same number, it returns the same video and does not make it again."""
    if not re.fullmatch(r"[\w-]{1,60}", number):
        raise Unusable("The number of the video is not valid.")
    scenes = text.get("scenes") or []
    if not 1 <= len(scenes) <= 12 or any(not str(s.get("say", "")).strip() or len(str(s["say"])) > 400 for s in scenes):
        raise Unusable("This script can not be spoken. It needs 1 to 12 scenes with one or two sentences each.")
    with one_video:
        home = config.DATA / "videos" / number
        if (home / "done.json").exists():
            return json.loads((home / "done.json").read_text("utf-8"))
        tidy_up()
        shutil.rmtree(home, ignore_errors=True)
        work = home / "work"
        work.mkdir(parents=True)
        began = time.perf_counter()
        try:
            return make(home, work.resolve(), number, text, scenes, brand, say, began)
        finally:
            shutil.rmtree(work, ignore_errors=True)


def make(home: pathlib.Path, work: pathlib.Path, number: str, text: dict[str, Any], scenes: list[dict[str, Any]], brand: dict[str, str], say: Callable[[str], None], began: float) -> dict[str, Any]:
    say("pictures")
    pictures, usd = footage.find(scenes, work)
    say("voice")
    closing = str(brand.get("closing") or "").strip()[:200]
    track = render.speech([s["say"] for s in scenes] + ([closing] if closing else []), brand)
    voice.rest()
    say("video")
    r = (motion if config.MAKER == "remotion" else render).build(track, pictures, brand, text.get("title", ""), work, bool(closing))
    key = secrets.token_hex(12)  # the address of the file can not be guessed
    names = {"video": f"{number}.{key}.mp4", "cover": f"{number}.{key}.jpg"}
    (work / "video.mp4").replace(home / names["video"])
    (work / "cover.jpg").replace(home / names["cover"])
    used = [None if not p or p.get("failed") else {k: p.get(k) for k in ("credit", "page", "from", "again")} for p in pictures]
    done = {**names, **r, "bytes": (home / names["video"]).stat().st_size, "pictures": used, "without_picture": used.count(None), "usd": round(usd, 6), "took": round(time.perf_counter() - began, 1)}
    (home / "done.json").write_text(json.dumps(done, ensure_ascii=False), "utf-8")
    log.info("video %s: %s s long, made in %s s, %s scenes without a picture", number, r["seconds"], done["took"], done["without_picture"])
    return done


def file(name: str) -> pathlib.Path | None:
    m = re.fullmatch(r"([\w-]{1,60})\.[0-9a-f]{24}\.(mp4|jpg)", name)
    f = config.DATA / "videos" / m[1] / name if m else None
    return f if f and f.is_file() else None
