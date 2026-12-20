"""The studio as a small web service. n8n calls it inside the private network. Only finished videos are open to the internet."""

import hmac
import json
import logging
from collections.abc import Callable
from typing import Any

import uvicorn
from anyio.to_thread import run_sync
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Route

from . import config, work
from .sources import Later, Unusable

log = logging.getLogger("studio")


async def body(request: Request, most: int = 500_000) -> dict[str, Any]:
    data = b""
    async for part in request.stream():
        data += part
        if len(data) > most:
            raise Unusable("This is too much text.")
    try:
        r = json.loads(data)
    except ValueError as e:
        raise Unusable("This is not valid JSON.") from e
    if not isinstance(r, dict):
        raise Unusable("This is not valid JSON.")
    return r


def job(run: Callable[[dict[str, Any]], dict[str, Any]]) -> Callable[[Request], Any]:
    """422: trying again will not help. 503: n8n tries again later."""
    async def answer(request: Request) -> Response:
        if not config.TOKEN or not hmac.compare_digest(request.headers.get("authorization", "").encode(), f"Bearer {config.TOKEN}".encode()):
            return JSONResponse({"error": "The studio token is wrong."}, 401)
        try:
            return JSONResponse(await run_sync(run, await body(request)))
        except Unusable as e:
            return JSONResponse({"error": str(e)}, 422)
        except Later as e:
            log.warning("%s", e)
            return JSONResponse({"error": str(e)}, 503)
        except Exception:
            log.exception("A job failed")
            return JSONResponse({"error": "The studio has a problem. See its log."}, 503)
    return answer


def make_video(order: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(order.get("script"), dict):
        raise Unusable("There is no script.")
    return work.video(str(order.get("number", "")), order["script"], order.get("brand") or {})


async def media(request: Request) -> Response:
    f = work.file(request.path_params["name"])
    return FileResponse(f, headers={"Cache-Control": "private, max-age=86400", "X-Content-Type-Options": "nosniff"}) if f else JSONResponse({"error": "not found"}, 404)


async def healthz(_: Request) -> Response:
    return JSONResponse({"ok": True})


def routes() -> list[Any]:
    out: list[Any] = [Route("/healthz", healthz), Route("/media/{name}", media)]
    if config.DEMO:
        from . import demo
        return out + demo.routes()
    return [*out, Route("/script", job(work.script), methods=["POST"]), Route("/video", job(make_video), methods=["POST"])]


app = Starlette(routes=routes())

if __name__ == "__main__":
    logging.basicConfig(level="INFO", format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("httpx2").setLevel("WARNING")
    uvicorn.run(app, host="0.0.0.0", port=config.PORT, proxy_headers=True, forwarded_allow_ips="*", access_log=False)  # noqa: S104
