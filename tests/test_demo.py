"""The public demo with its limits. Claude, voice and pictures are replaced."""
import importlib
import json
import time

import pytest
from starlette.testclient import TestClient
from test_studio import SOURCE, script

from studio import app, claude, config, demo, work, writer
from studio.sources import Later

PAGE = {"Origin": "https://aarseniev.github.io"}


@pytest.fixture
def web(monkeypatch, tmp_path):
    (tmp_path / "a.json").write_text(json.dumps([{"slug": "split", "title": "T", "text": SOURCE[0]["text"]}]))
    monkeypatch.setattr(config, "DEMO", True)
    monkeypatch.setattr(config, "DEMO_ARTICLES", tmp_path / "a.json")
    monkeypatch.setattr(config, "DAILY_BUDGET_USD", 100)
    monkeypatch.setattr(writer, "write", lambda topic, sources, brand, wish, before, photos: {**script(), "problems": [], "tries": 1, "usd": 0.01, "got": [wish, before]})
    monkeypatch.setattr(work, "video", lambda number, text, brand, say: say("voice") or {"video": f"{number}.x.mp4", "cover": "c.jpg", "seconds": 30, "starts": [0], "pictures": [], "usd": 0})
    demo.jobs.clear()
    demo.visits.clear()
    importlib.reload(app)
    yield TestClient(app.app)
    monkeypatch.undo()
    importlib.reload(app)


def finished(web, job):
    for _ in range(100):
        r = web.get(f"/api/job/{job}").json()
        if r["stage"] in ("done", "failed"):
            return r
        time.sleep(0.02)
    raise AssertionError("not finished")


def test_a_visitor_makes_a_video_and_another_version(web):
    r = web.post("/api/make", json={"article": "split"}, headers=PAGE)
    assert r.status_code == 200 and r.headers["access-control-allow-origin"] == PAGE["Origin"]
    done = finished(web, r.json()["id"])
    assert done["stage"] == "done" and done["video"]["file"].startswith("media/") and done["script"]["scenes"]
    again = finished(web, web.post("/api/make", json={"again": done["id"], "wish": "shorter"}).json()["id"])
    assert again["script"]["got"][0] == "shorter" and len(again["script"]["got"][1]) == 5


def test_other_pages_can_not_use_it(web):
    assert "access-control-allow-origin" not in web.get("/api/state", headers={"Origin": "https://evil.example"}).headers


def test_the_jobs_for_n8n_do_not_exist_here(web):
    assert web.post("/script", json={}).status_code == 404 and web.post("/video", json={}).status_code == 404


def test_limits(web, monkeypatch):
    assert "80 words" in web.post("/api/make", json={"text": "too short"}).json()["error"]
    assert web.post("/api/make", json={"text": "word " * 3000}).status_code == 422
    assert web.post("/api/make", content=b"x" * 50_000).status_code == 422
    for _ in range(config.DEMO_PER_HOUR):
        finished(web, web.post("/api/make", json={"article": "split"}).json()["id"])
    r = web.post("/api/make", json={"article": "split"})
    assert r.status_code == 429 and "come back later" in r.json()["error"] and web.get("/api/state").json()["left"] == 0
    demo.visits.clear()
    monkeypatch.setattr(config, "DAILY_BUDGET_USD", 0)
    r = web.post("/api/make", json={"article": "split"})
    assert r.status_code == 429 and "budget" in r.json()["error"] and web.get("/api/state").json()["live"] is False


def test_a_failure_is_explained(web, monkeypatch):
    def broken(*a):
        raise Later("Claude did not answer.")
    monkeypatch.setattr(writer, "write", broken)
    assert finished(web, web.post("/api/make", json={"article": "split"}).json()["id"])["error"] == "Claude did not answer."
    monkeypatch.setattr(writer, "write", lambda *a: 1 / 0)
    assert "went wrong" in finished(web, web.post("/api/make", json={"article": "split"}).json()["id"])["error"]


def test_a_full_queue(web, monkeypatch):
    monkeypatch.setattr(demo, "ahead", lambda job=None: 3)
    assert "Several people" in web.post("/api/make", json={"article": "split"}).json()["error"]
    assert claude.spent_today() >= 0
