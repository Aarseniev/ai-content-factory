"""Measures the fact check with the real Claude API. Costs a few cents.
python evals/run.py planted   48 true sentences and 48 with a planted mistake: how many are passed and caught
python evals/run.py write     writes a script for each source: tries, time, cost and what stays open
"""

import concurrent.futures
import json
import pathlib
import statistics
import sys
import time

from studio import claude, writer

HERE = pathlib.Path(__file__).parent
SETS = json.loads((HERE / "planted.json").read_text("utf-8"))
BRAND = {"company": "our company", "about": "", "language": "British English"}


def planted(s: dict) -> list[dict]:
    """True and false sentences are mixed in one script, like in real life."""
    lines = [x for pair in zip([("true", "", t) for t in s["true"]], [("false", k, t) for k, t in s["false"]], strict=True) for x in pair]
    out = []
    for part in (lines[:6], lines[6:]):
        script = {"scenes": [{"say": t, "source": 1, "quote": " ".join(s["text"].split()[:8]), "show": "x"} for _, _, t in part], "title": s["title"], "description": ""}
        source = [{"title": s["title"], "text": s["text"]}]
        code = {p["where"]: p["why"] for p in writer.check(script, source) if isinstance(p["where"], int)}
        ai = {p["where"]: p["why"] for p in writer.second_look(script, source)[0] if isinstance(p["where"], int)}
        for i, (kind, what, text) in enumerate(part, 1):
            out.append({"source": s["title"], "is": kind, "mistake": what, "text": text, "marked_by_code": code.get(i, ""), "marked_by_claude": ai.get(i, "")})
    return out


def write(s: dict) -> dict:
    t = time.time()
    r = writer.write("", [{"url": "", "title": s["title"], "text": s["text"]}], BRAND)
    return {"source": s["title"], "seconds": round(time.time() - t, 1), **r}


def main(what: str) -> None:
    before = claude.spent_today()
    with concurrent.futures.ThreadPoolExecutor(3) as pool:
        rows = list(pool.map(planted if what == "planted" else write, SETS))
    if what == "planted":
        rows = [x for r in rows for x in r]
        marked = [bool(x["marked_by_code"] or x["marked_by_claude"]) for x in rows]
        false = [m for m, x in zip(marked, rows, strict=True) if x["is"] == "false"]
        true = [m for m, x in zip(marked, rows, strict=True) if x["is"] == "true"]
        total = {"planted mistakes": len(false), "caught": sum(false), "true sentences": len(true), "wrongly marked": sum(true)}
        for m, x in zip(marked, rows, strict=True):
            if m != (x["is"] == "false"):
                print("WRONG:", x["is"], x["mistake"], "|", x["text"], "|", x["marked_by_code"] or x["marked_by_claude"])
    else:
        total = {"scripts": len(rows), "passed all checks": sum(not r["problems"] for r in rows), "at the first try": sum(not r["problems"] and r["tries"] == 1 for r in rows),
                 "median seconds": statistics.median(r["seconds"] for r in rows), "longest seconds": max(r["seconds"] for r in rows), "average usd": round(statistics.mean(r["usd"] for r in rows), 5)}
    total["usd"] = round(claude.spent_today() - before, 4)
    print(json.dumps(total, indent=1))
    (HERE / "results").mkdir(exist_ok=True)
    (HERE / "results" / f"{what}.json").write_text(json.dumps({"model": claude.config.MODEL, "day": time.strftime("%Y-%m-%d"), "total": total, "rows": rows}, indent=1, ensure_ascii=False) + "\n", "utf-8", newline="\n")


if __name__ == "__main__":
    main(sys.argv[1])
