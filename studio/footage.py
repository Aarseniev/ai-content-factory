"""Finds one picture or clip for each scene: the company's own files first, then Pexels (with a key), then free photos from Openverse.
Only pictures without conditions are used: CC0, public domain, and the Pexels licence. Claude looks at the choices and picks."""

import base64
import contextlib
import io
import logging
import pathlib
import re
from typing import Any
from urllib.parse import urlsplit

import httpx2
from PIL import Image, ImageDraw, ImageFont, ImageOps

from . import config
from .claude import ask, obj, words
from .sources import AGENT, Later, Unusable, download

log = logging.getLogger("studio")
PHOTOS, CLIPS = {".jpg", ".jpeg", ".png", ".webp"}, {".mp4", ".mov", ".m4v", ".webm"}
CHOICES = 5
Image.MAX_IMAGE_PIXELS = 80_000_000


def root(word: str) -> str:
    return word.removesuffix("s").removesuffix("e")  # tomatoes and tomato are the same


def names() -> list[str]:
    """What the company's own files show, for the writer."""
    found = (f for f in config.OWN_CLIPS.rglob("*") if f.suffix.lower() in PHOTOS | CLIPS) if config.OWN_CLIPS.is_dir() else ()
    return sorted({name(f) for f in found})[:300]


def name(file: pathlib.Path) -> str:
    return " ".join(re.findall(r"[^\W\d_]+", file.stem))


def own(what: str) -> list[dict[str, Any]]:
    """Own files are found by their names: tomato-leaves.jpg fits "tomato leaves"."""
    want = {root(w) for w in re.findall(r"\w+", what.lower())}
    out = []
    for f in sorted(config.OWN_CLIPS.rglob("*")) if config.OWN_CLIPS.is_dir() else []:
        hits = len(want & {root(w) for w in re.findall(r"[^\W_]+", f.stem.lower())})
        if hits and f.suffix.lower() in PHOTOS | CLIPS:
            out.append((hits, {"kind": "clip" if f.suffix.lower() in CLIPS else "photo", "file": str(f), "from": "own files", "credit": f.name}))
    return [x for _, x in sorted(out, key=lambda p: -p[0])][:CHOICES]


def get(url: str, params: dict[str, Any], headers: dict[str, str] | None = None) -> dict[str, Any]:
    try:
        r = httpx2.get(url, params=params, headers=AGENT | (headers or {}), timeout=20, follow_redirects=True)
        if r.status_code == 200:
            return r.json()
    except (httpx2.HTTPError, ValueError) as e:
        raise Later(f"The picture search did not answer: {urlsplit(url).hostname}") from e
    raise Later(f"The picture search answered with error {r.status_code}: {urlsplit(url).hostname}")


def pexels(q: str) -> list[dict[str, Any]]:
    if not config.PEXELS_KEY:
        return []
    out = []
    for v in get(config.PEXELS_API + "/videos/search", {"query": q, "orientation": "portrait", "per_page": CHOICES}, {"Authorization": config.PEXELS_KEY}).get("videos", []):
        files = sorted((f for f in v["video_files"] if f.get("file_type") == "video/mp4" and (f.get("width") or 0) >= 700), key=lambda f: f["width"])
        if files:
            out.append({"kind": "clip", "url": next((f for f in files if f["width"] >= config.WIDTH), files[-1])["link"], "small": v["image"], "from": "Pexels",
                        "credit": f"Video by {v['user']['name']} on Pexels", "page": v["url"]})
    return out


def openverse(q: str) -> list[dict[str, Any]]:
    """Works without a key, but only for a few searches per day. Good as a reserve."""
    out: list[dict[str, Any]] = []
    for p in get(config.OPENVERSE_API + "/v1/images/", {"q": q, "license": "cc0,pdm", "category": "photograph", "page_size": 20, "mature": "false"}).get("results", []):
        if (p.get("height") or 0) >= 1000 and not p.get("mature"):
            licence = "CC0" if p["license"] == "cc0" else "public domain"
            out.append({"kind": "photo", "url": p["url"], "small": p["thumbnail"], "from": "Openverse", "wide": p["width"] > p["height"], "scan": p.get("source") not in ("stocksnap", "rawpixel"),
                        "credit": f"Photo by {p.get('creator') or 'unknown'}, {licence} ({p.get('source')})", "page": p["foreign_landing_url"]})
    out.sort(key=lambda p: (p["scan"], p["wide"]))  # photo sites first: the others have many scans
    return out[:CHOICES]


def search(q: str, say: str = "") -> list[dict[str, Any]]:
    """The choices for one scene: by the search words, and own files also by the longer words of the sentence."""
    out = own(q)
    out += [c for c in own(" ".join(re.findall(r"\w{4,}", say))) if c not in out]
    for source in (pexels, openverse):
        if len(out) < CHOICES:
            try:
                out += source(q)
            except (Later, KeyError, TypeError) as e:  # one source is down or has changed: the others still work
                log.warning("Picture search: %s", str(e)[:200])
    return out[:CHOICES]


def small(choice: dict[str, Any], box: tuple[int, int]) -> Image.Image | None:
    try:
        if choice.get("file") and choice["kind"] == "clip":
            return Image.new("RGB", box, "#777777")
        data = pathlib.Path(choice["file"]).read_bytes() if choice.get("file") else download(choice["small"], 8_000_000, ("image/",))[0]
        return ImageOps.fit(ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB"), box)
    except (Unusable, Later, OSError, ValueError, Image.DecompressionBombError) as e:
        log.warning("A picture could not be opened: %s", str(e)[:200])
        return None


def choose(scenes: list[dict[str, Any]], choices: list[list[dict[str, Any]]]) -> tuple[list[int], float]:
    """Claude sees all choices on one sheet, one row for each scene, and picks one for each row. 0 means: none fits."""
    w, h, left = 220, 290, 60
    sheet = Image.new("RGB", (left + CHOICES * w, len(scenes) * h), "white")
    pen, font = ImageDraw.Draw(sheet), ImageFont.truetype(str(config.ROOT / "fonts" / "captions.ttf"), 34)
    for r, row in enumerate(choices):
        pen.text((6, r * h + 10), f"S{r + 1}", "black", font)
        for c, choice in enumerate(row):
            if pic := small(choice, (w - 8, h - 8)):
                sheet.paste(pic, (left + c * w, r * h))
                pen.rectangle((left + c * w, r * h, left + c * w + 34, r * h + 42), "white")
                pen.text((left + c * w + 8, r * h), str(c + 1), "black", font)
            else:
                choice["broken"] = True
    out = io.BytesIO()
    sheet.save(out, "JPEG", quality=80)
    lines = "\n".join(f"S{i}: the voice says: {s['say']} (searched for: {s['show']})" for i, s in enumerate(scenes, 1))
    answer, usd = ask(
        "You choose pictures for a short company video. Each row of the sheet is a scene, each numbered picture is a choice.",
        [{"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": base64.b64encode(out.getvalue()).decode()}},
         {"type": "text", "text": f"{lines}\n\nFor each scene pick the picture that shows what the voice talks about. Answer 0 if none fits, for example a wrong plant, a drawing, a document, "
                                  "text or a logo in the picture, or a person's face as the main subject. A wrong picture is worse than none. For S1 a picture of the general subject of the video is enough. Use each photo for one scene only: where it fits best. Photos that look almost the same count as one."}],
        obj(picks={"type": "array", "items": obj(scene={"type": "integer"}, shows=words("What the best picture shows, in a few words"), pick={"type": "integer"})}))
    picks = {p["scene"]: p["pick"] for p in answer["picks"]}
    return [p if 1 <= (p := picks.get(i, 0)) <= len(row) and not row[p - 1].get("broken") else 0 for i, row in enumerate(choices, 1)], usd


def fetch(choice: dict[str, Any], folder: pathlib.Path, name: str) -> pathlib.Path:
    if choice.get("file"):
        return pathlib.Path(choice["file"])
    clip = choice["kind"] == "clip"
    data, _ = download(choice["url"], 150_000_000 if clip else 25_000_000, ("video/", "application/octet-stream") if clip else ("image/",))
    f = folder / (name + (".mp4" if clip else ".img"))
    f.write_bytes(data)
    return f


def find(scenes: list[dict[str, Any]], folder: pathlib.Path) -> tuple[list[dict[str, Any] | None], float]:
    """One picture for each scene. If nothing fits, the picture of the neighbour stays longer. None: there is no picture at all, the scenes show the colour of the company."""
    choices = [search(s["show"], s["say"]) for s in scenes]
    if not any(choices):
        return [None] * len(scenes), 0.0
    picks, usd = choose(scenes, choices)
    out: list[dict[str, Any] | None] = []
    used: set[str] = set()
    for i, (row, pick) in enumerate(zip(choices, picks, strict=True)):
        found = None
        if pick and (where := row[pick - 1].get("url") or row[pick - 1]["file"]) not in used:
            with contextlib.suppress(Unusable, Later, OSError):
                found = {**row[pick - 1], "path": str(fetch(row[pick - 1], folder, f"scene{i}"))}
                used.add(where)
        out.append(found)
    for i, row in enumerate(choices):  # the writer asked for exactly this photo of the company, and it is still free
        mine = next((c for c in row if not out[i] and c.get("file") and c["file"] not in used and not c.get("broken") and name(pathlib.Path(c["file"])).lower() == scenes[i]["show"].lower()), None)
        if mine:
            out[i] = {**mine, "path": mine["file"]}
            used.add(mine["file"])
    for i, found in enumerate(out):
        if not found and (near := (out[i - 1] if i else None) or next((x for x in out[i + 1:] if x), None)):
            out[i] = {**near, "again": True}
    return out, usd
