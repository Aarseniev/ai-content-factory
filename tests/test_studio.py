"""The studio without the internet: Claude, the voice and the picture search are replaced."""
import copy

import numpy as np
import pytest
from PIL import Image
from starlette.testclient import TestClient

from studio import app, claude, config, footage, render, sources, voice, work, writer
from studio.sources import Later, Unusable

TEXT = ("Tomatoes split when the plant takes up a lot of water after a dry spell. The inside grows faster than the skin can stretch. "
        "In a hot week we water pots twice a day, early and late. A layer of straw about five centimetres deep keeps the soil damp. "
        "Split fruit is still fine to eat if you pick it the same day.")
SOURCE = [{"url": "https://example.com", "title": "Why tomatoes split", "text": TEXT}]
GOOD = {
    "enough": True, "missing": "", "title": "Why tomatoes split", "description": "Why it happens and what helps.", "hashtags": ["#tomatoes", "garden ing", "tomatoes"],
    "scenes": [
        {"say": "Your tomatoes were perfect, and now they have split.", "source": 1, "quote": "Tomatoes split when the plant takes up a lot of water", "show": "split tomato"},
        {"say": "It happens when the plant takes up a lot of water after a dry spell.", "source": 1, "quote": "takes up a lot of water after a dry spell", "show": "dry soil"},
        {"say": "The inside simply grows faster than the skin can stretch.", "source": 1, "quote": "The inside grows faster than the skin can stretch", "show": "tomato"},
        {"say": "In a hot week we water our pots twice a day, early and late.", "source": 1, "quote": "we water pots twice a day, early and late", "show": "watering can"},
        {"say": "Five centimetres of straw on top will help to keep the soil damp.", "source": 1, "quote": "straw about five centimetres deep keeps the soil damp", "show": "straw"},
    ]}


def script(**change):
    s = writer.clean(copy.deepcopy(GOOD))
    for k, v in change.items():
        scene, _, field = k.partition("_")
        if field:
            s["scenes"][int(scene[1:])][field] = v
        else:
            s[k] = v
    return s


def test_a_good_script_passes():
    assert writer.check(script(), SOURCE) == []


@pytest.mark.parametrize(("change", "where"), [
    ({"s1_quote": "takes up far too much water after a dry spell"}, 2),
    ({"s1_quote": "dry spell"}, 2),
    ({"s3_say": "In a hot week we water our pots three times a day."}, 4),
    ({"s4_say": "Ten centimetres of straw on top will help to keep the soil damp."}, 5),
    ({"title": "7 reasons why tomatoes split"}, "title"),
    ({"description": "Saves 30% water."}, "description"),
    ({"s0_source": 4}, 1),
])
def test_invented_things_are_found_without_ai(change, where):
    assert where in [p["where"] for p in writer.check(script(**change), SOURCE)]


@pytest.mark.parametrize(("text", "found"), [
    ("twenty-five degrees", {25}), ("1,500 pots and 2.5 litres", {1500, 2.5}), ("five hundred miles", {500}), ("one and a half bar", {1.5}), ("two and a half thousand", {2500}), ("one hundred", {100}), ("half a litre, twice a day", {0.5, 2}), ("one of them", set()), ("½ cup", {0.5})])
def test_numbers(text, found):
    assert writer.numbers(text) == found


def test_a_wrong_script_is_written_again(monkeypatch):
    bad = copy.deepcopy(GOOD)
    bad["scenes"][3]["say"] = "In a hot week we water our pots nine times a day, early and late."
    answers, asked = [bad, GOOD], []

    def ask(system, content, form, effort="low", most=0):
        asked.append(content)
        if "answers" in form["properties"]:
            return {"answers": [{"number": n, "verdict": "supported", "why": ""} for n in range(1, 8)]}, 0.001
        return copy.deepcopy(answers.pop(0)), 0.002
    monkeypatch.setattr(writer, "ask", ask)
    r = writer.write("", SOURCE, {})
    assert r["tries"] == 2 and r["problems"] == [] and r["hashtags"] == ["tomatoes", "gardening"]
    assert "The number 9 is not in the sources." in asked[2] and r["usd"] == pytest.approx(0.006)


def test_problems_that_stay_are_shown_to_the_owner(monkeypatch):
    def ask(system, content, form, effort="low", most=0):
        if "answers" in form["properties"]:
            return {"answers": [{"number": n, "verdict": "added" if n == 2 else "supported", "why": "Says always." if n == 2 else ""} for n in range(1, 7)]}, 0
        return copy.deepcopy(GOOD), 0
    monkeypatch.setattr(writer, "ask", ask)
    r = writer.write("", SOURCE, {})
    assert r["tries"] == 3 and {"where": 2, "why": "Says always."} in r["problems"]
    assert any("no answer" in p["why"] for p in r["problems"])  # statement 7 was left out by the second look


def test_not_enough_facts(monkeypatch):
    monkeypatch.setattr(writer, "ask", lambda *a, **k: ({**GOOD, "enough": False, "missing": "It is only a menu."}, 0))
    with pytest.raises(Unusable, match="only a menu"):
        writer.write("", SOURCE, {})


@pytest.mark.parametrize("url", ["http://127.0.0.1/", "http://localhost/x", "http://169.254.169.254/latest", "http://[::1]/", "ftp://example.com/a", "file:///etc/passwd", "http://10.0.0.5", "https://example.com:5678/", "nonsense"])
def test_links_into_the_own_network_are_refused(url):
    with pytest.raises(Unusable):
        sources.allowed(url)


def test_daily_budget(monkeypatch):
    monkeypatch.setattr(config, "DAILY_BUDGET_USD", 0.01)
    claude.note(0.02)
    with pytest.raises(Later, match="budget"):
        claude.ask("", "", {})


def test_own_files_come_first_and_a_dead_search_is_no_problem(tmp_path, monkeypatch):
    for n in ("tomato-leaves.jpg", "tomato.jpg", "watering-can.mp4", "notes.txt"):
        (tmp_path / n).write_bytes(b"x")
    monkeypatch.setattr(config, "OWN_CLIPS", tmp_path)
    monkeypatch.setattr(footage, "openverse", lambda q: (_ for _ in ()).throw(Later("down")))
    assert [c["credit"] for c in footage.search("tomato leaves")] == ["tomato-leaves.jpg", "tomato.jpg"]
    assert footage.names() == ["tomato", "tomato leaves", "watering can"] and footage.search("ripe tomatoes")
    assert [c["credit"] for c in footage.search("sky", "Once the tomatoes colour")] == ["tomato-leaves.jpg", "tomato.jpg"]
    assert footage.search("watering cans")[0]["kind"] == "clip" and footage.search("notes") == []


def test_every_picture_is_chosen_once_and_gaps_are_filled(tmp_path, monkeypatch):
    for n in ("straw.jpg", "pot.jpg", "old shed.jpg"):
        Image.new("RGB", (300, 400), "red").save(tmp_path / n)
    monkeypatch.setattr(config, "OWN_CLIPS", tmp_path)
    monkeypatch.setattr(footage, "openverse", lambda q: [])
    monkeypatch.setattr(footage, "ask", lambda *a, **k: ({"picks": [{"scene": 2, "shows": "", "pick": 1}, {"scene": 3, "shows": "", "pick": 1}, {"scene": 4, "shows": "", "pick": 9}, {"scene": 6, "shows": "", "pick": 1}]}, 0.001))
    found, usd = footage.find([{"say": "x", "show": s} for s in ("sky", "straw", "straw", "sky", "Old shed", "pot")], tmp_path)
    assert [f and (f["credit"], f.get("again", False)) for f in found] == [("straw.jpg", True), ("straw.jpg", False), ("straw.jpg", True), ("straw.jpg", True), ("old shed.jpg", False), ("pot.jpg", False)] and usd == 0.001


def test_captions_show_four_words_at_most():
    words = [(w, i * 0.3, i * 0.3 + 0.3) for i, w in enumerate("First this, then that happens every single day.".split())]
    assert [len(g) for g in render.groups(words)] == [2, 3, 3] or all(len(g) <= 4 for g in render.groups(words))
    text = render.captions([[("{\\b1}evil", 0.0, 0.5)]], [0.0], [1.0], {"company": "A {B}"}, False)
    assert "{\\b1}" not in text and "A (B)" in text


def say(text, *_):
    words = text.split()
    return np.zeros(int(voice.RATE * 0.12 * len(words)), dtype=np.float32), [(w, i * 0.12, i * 0.12 + 0.12) for i, w in enumerate(words)]


@pytest.fixture
def studio(monkeypatch, tmp_path):
    monkeypatch.setattr(voice, "speak", say)
    Image.effect_noise((900, 700), 60).save(tmp_path / "photo.jpg")
    (tmp_path / "broken.jpg").write_bytes(b"this is no picture")
    made = []

    def find(scenes, folder):
        made.append(1)
        row = [{"kind": "photo", "path": str(tmp_path / "photo.jpg"), "credit": "photo.jpg", "from": "own files"}, {"kind": "photo", "path": str(tmp_path / "broken.jpg"), "credit": "b", "from": "own files"}]
        return (row + [None] * 9)[:len(scenes)], 0.0
    monkeypatch.setattr(footage, "find", find)
    web = TestClient(app.app, headers={"Authorization": "Bearer secret"})
    web.made = made
    return web


def test_a_video_is_made_once_and_only_its_secret_address_opens_it(studio):
    order = {"number": "7-1", "script": script(), "brand": {"company": "Shop", "closing": "See you at the shop."}}
    r = studio.post("/video", json=order).json()
    assert r["without_picture"] == 4 and r["seconds"] > 5 and r["bytes"] > 5000  # the broken photo became the plain colour
    assert studio.post("/video", json=order).json() == r and len(studio.made) == 1
    got = studio.get("/media/" + r["video"], headers={"Authorization": ""})
    assert got.status_code == 200 and got.headers["content-type"] == "video/mp4" and got.content[4:8] == b"ftyp"
    assert studio.get("/media/" + r["cover"]).status_code == 200
    assert not (config.DATA / "videos/7-1/work").exists()
    for wrong in ("7-1.mp4", "7-1." + "0" * 24 + ".mp4", "..%2Fstudio.db", "done.json"):
        assert studio.get("/media/" + wrong).status_code == 404


def test_old_videos_are_deleted(studio, monkeypatch):
    studio.post("/video", json={"number": "8-1", "script": script()})
    monkeypatch.setattr(config, "KEEP_DAYS", -1)
    work.tidy_up()
    assert not (config.DATA / "videos/8-1").exists()


def test_the_answers_tell_n8n_if_it_should_try_again(studio, monkeypatch):
    assert studio.post("/video", json={}, headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert studio.post("/script", content=b"{{").status_code == 422
    assert studio.post("/script", json={"topic": "x", "links": []}).status_code == 422
    assert studio.post("/video", json={"number": "../x", "script": script()}).status_code == 422
    assert studio.post("/video", json={"number": "9-1", "script": {"scenes": []}}).status_code == 422
    monkeypatch.setattr(work.sources, "read", lambda url: (_ for _ in ()).throw(Later("The website did not answer: x")))
    r = studio.post("/script", json={"links": ["https://example.com"]})
    assert r.status_code == 503 and "did not answer" in r.json()["error"]
    monkeypatch.setattr(work, "video", lambda *a: 1 / 0)
    assert studio.post("/video", json={"number": "9-1", "script": {}}).status_code == 503
    assert studio.get("/healthz").json() == {"ok": True}
