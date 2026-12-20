"""The public demo: a visitor picks an article of the made-up shop or pastes a text, and gets a video. Off unless DEMO=1.
Nothing is published from here. Limits: a few videos per visitor and hour, a short queue, and the daily budget for Claude."""

import json
import logging
import secrets
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from starlette.middleware.cors import CORSMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Mount, Route

from . import claude, config, footage, work, writer
from .sources import Later, Unusable, tidy

log = logging.getLogger("studio")
BRAND = {"company": "Thistlecombe Garden Centre", "about": "A family garden centre in the south west of England that sells plants, pots and tools and gives honest growing advice.",
         "closing": "More growing tips at Thistlecombe Garden Centre.", "language": "British English", "voice": "bf_emma", "colour": "#1F4D3A", "accent": "#FFD166"}
WAITING = 3  # more people than this in the queue: please come back
TEXT = 6000
jobs: dict[str, dict[str, Any]] = {}
visits: dict[str, list[float]] = {}
door = threading.Lock()
worker = ThreadPoolExecutor(1)


def articles() -> dict[str, dict[str, str]]:
    return {a["slug"]: a for a in json.loads(config.DEMO_ARTICLES.read_text("utf-8"))}


def fresh(ip: str) -> list[float]:
    now = time.time()
    for k in [k for k, v in visits.items() if v[-1] < now - 3600]:
        del visits[k]
    return [t for t in visits.get(ip, []) if t > now - 3600]


def ahead(job: dict[str, Any] | None = None) -> int:
    return sum(j["stage"] not in ("done", "failed") and (job is None or j["at"] < job["at"]) for j in jobs.values())


def live() -> bool:
    return claude.spent_today() < config.DAILY_BUDGET_USD


def begin(ip: str, order: dict[str, Any]) -> dict[str, Any]:
    source, before, wish = None, None, " ".join(str(order.get("wish") or "").split())[:200]
    if old := jobs.get(str(order.get("again") or "")):
        source, before = old["source"], [s["say"] for s in (old.get("script") or {}).get("scenes", [])]
    elif a := articles().get(str(order.get("article") or "")):
        source = {"url": a["slug"], "title": a["title"], "text": a["text"]}
    else:
        text = tidy(str(order.get("text") or ""))
        if len(text.split()) < 80:
            raise Unusable("Please paste at least 80 words, so there are enough facts for a video.")
        if len(text) > TEXT:
            raise Unusable(f"Please paste at most {TEXT:,} characters.")
        source = {"url": "", "title": "Your text", "text": text}
    with door:
        for k in [k for k, j in jobs.items() if j["at"] < time.time() - 7200]:
            del jobs[k]
        if not live():
            raise Later("The live demo has used up its budget for today. The recorded examples still work.")
        mine = fresh(ip)
        if len(mine) >= config.DEMO_PER_HOUR:
            raise Later(f"That were {config.DEMO_PER_HOUR} videos in one hour. Please come back later. The recorded examples still work.")
        if ahead() >= WAITING:
            raise Later("Several people are making videos right now. Please try again in a few minutes.")
        visits[ip] = [*mine, time.time()]
        job = {"id": secrets.token_hex(8), "at": time.time(), "stage": "waiting", "source": source}
        jobs[job["id"]] = job
    worker.submit(run, job, wish, before)
    return job


def run(job: dict[str, Any], wish: str, before: list[str] | None) -> None:
    began = time.time()
    try:
        job["stage"] = "script"
        job["script"] = writer.write("", [job["source"]], BRAND, wish, before, footage.names())
        job["script_took"] = round(time.time() - began, 1)
        job["video"] = work.video(job["id"], job["script"], BRAND, lambda stage: job.update(stage=stage))
        job.update(stage="done", took=round(time.time() - began, 1))
    except (Unusable, Later) as e:
        job.update(stage="failed", error=str(e))
    except Exception:
        log.exception("A demo video failed")
        job.update(stage="failed", error="Something went wrong on the demo server. Please try again.")


def shown(job: dict[str, Any]) -> dict[str, Any]:
    out = {k: job[k] for k in ("id", "stage", "script", "script_took", "took", "error") if k in job}
    if job["stage"] == "waiting":
        out["ahead"] = ahead(job)
    if v := job.get("video"):
        out["video"] = {"file": "media/" + v["video"], "cover": "media/" + v["cover"], **{k: v[k] for k in ("seconds", "starts", "pictures", "usd")}}
    return out


async def state(request: Request) -> Response:
    return JSONResponse({"live": live(), "left": max(0, config.DEMO_PER_HOUR - len(fresh(request.client.host if request.client else ""))), "ahead": ahead()})


async def make(request: Request) -> Response:
    from .app import body
    try:
        return JSONResponse(shown(begin(request.client.host if request.client else "", await body(request, 40_000))))
    except Unusable as e:
        return JSONResponse({"error": str(e)}, 422)
    except Later as e:
        return JSONResponse({"error": str(e)}, 429)


async def look(request: Request) -> Response:
    job = jobs.get(request.path_params["id"])
    return JSONResponse(shown(job)) if job else JSONResponse({"error": "This video is gone. The demo keeps it for two hours."}, 404)


def routes() -> list[Any]:
    from .app import media
    inner = [Route("/state", state), Route("/make", make, methods=["POST"]), Route("/job/{id}", look), Route("/media/{name}", media)]
    api = Mount("/api", routes=inner)
    api.app = CORSMiddleware(api.app, allow_origins=config.DEMO_ORIGINS, allow_methods=["GET", "POST"], allow_headers=["content-type"])
    return [api]
