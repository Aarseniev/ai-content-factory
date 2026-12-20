"""One question to Claude with an answer in a fixed form, inside a daily budget."""

import contextlib
import json
import logging
import sqlite3
from typing import Any

import anthropic

from . import config
from .sources import Later, Unusable

log = logging.getLogger("studio")


def book() -> sqlite3.Connection:
    config.DATA.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(config.DATA / "studio.db", timeout=20, isolation_level=None)
    c.execute("create table if not exists spending (day text primary key, usd real not null)")
    return c


def spent_today() -> float:
    with contextlib.closing(book()) as c:
        return (c.execute("select usd from spending where day = date('now')").fetchone() or (0.0,))[0]


def note(usd: float) -> None:
    with contextlib.closing(book()) as c:
        c.execute("insert into spending values (date('now'), ?) on conflict (day) do update set usd = usd + excluded.usd", (usd,))


def ask(system: str, content: str | list[dict[str, Any]], form: dict[str, Any], effort: str = "low", most: int = 8000) -> tuple[dict[str, Any], float]:
    if spent_today() >= config.DAILY_BUDGET_USD:
        raise Later("The daily budget for Claude is used up. Work goes on tomorrow.")
    try:
        r = anthropic.Anthropic(max_retries=2, timeout=90).messages.create(
            model=config.MODEL, max_tokens=most, system=system,
            messages=[{"role": "user", "content": content}],  # type: ignore[typeddict-item]
            output_config={"effort": effort, "format": {"type": "json_schema", "schema": form}},  # type: ignore[typeddict-item]
        )
    except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as e:
        raise Later("The Claude key was refused. Please check it.") from e
    except anthropic.BadRequestError as e:
        if "credit balance" in str(e).lower():
            raise Later("The Claude account has no credit left.") from e
        log.error("Claude refused a request: %s", str(e)[:300])
        raise Unusable("Claude could not work with this text.") from e
    except anthropic.APIError as e:
        raise Later("Claude did not answer.") from e
    fees = config.PRICE.get(config.MODEL, (10, 50))
    usd = (r.usage.input_tokens * fees[0] + r.usage.output_tokens * fees[1]) / 1e6
    note(usd)
    if r.stop_reason != "end_turn":
        raise Unusable("Claude declined to write about this." if r.stop_reason == "refusal" else "The answer of Claude was too long.")
    try:
        return json.loads("".join(b.text for b in r.content if b.type == "text")), usd
    except ValueError as e:
        raise Later("The answer of Claude was not complete.") from e


def obj(**fields: Any) -> dict[str, Any]:
    return {"type": "object", "properties": fields, "required": list(fields), "additionalProperties": False}


def words(about: str) -> dict[str, Any]:
    return {"type": "string", "description": about}
