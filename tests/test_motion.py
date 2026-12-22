"""The part that hands a video to Remotion. Remotion itself is not started here: tests/motion/edges.py does that."""

import json
import subprocess

import numpy as np
import pytest
from PIL import Image

from studio import config, motion, render


def track(lines):
    timed, starts, ends, t = [], [], [], 0.0
    for line in lines:
        words = [(w, i * 0.3, i * 0.3 + 0.28) for i, w in enumerate(line.split())]
        timed.append(words)
        starts.append(t)
        ends.append(t + words[-1][2])
        t = ends[-1] + 0.28
    return np.zeros(int(24000 * t), dtype=np.float32), timed, starts, ends


def test_key_words_are_numbers_and_title_words_never_small_ones():
    words = "Water your tomatoes 2 or 3 times a week in summer.".split()
    key = {words[i] for i in motion.accents(words, "Why tomatoes split")}
    assert key == {"2", "3"}  # numbers first, about one word in four
    words = "Water your tomatoes slowly at the base in the morning.".split()
    key = {words[i] for i in motion.accents(words, "Why tomatoes split")}
    assert "tomatoes" in key and not key & {"your", "at", "the", "in"} and len(key) <= len(words) // 4
    assert motion.accents(["the", "a", "of"], "") == set()


def test_pictures_for_words():
    assert motion.emoji("Tomatoes,") == "🍅" and motion.emoji("watering") == "💧" and motion.emoji("table") is None


def test_a_long_word_gets_a_smaller_size():
    assert motion.fit("Strawberries,") < motion.fit("Pots") and motion.fit("WWWWWWWWWW") < 100


def test_props_follow_the_voice():
    t = track(["Tomatoes split when the soil dries.", "Water 2 times a week.", "More tips at Thistlecombe."])
    p = motion.props(t, ["photo0.jpg", None, "photo2.jpg"], ["photo", "photo", "photo"], {"company": "Thistlecombe", "colour": "bad", "accent": "#123456"}, "Why tomatoes split", True, "kinetic", None)
    first, second, last = p["scenes"]
    assert p["style"] == "kinetic" and p["brand"]["colour"] == "#1F4D3A" and p["brand"]["accent"] == "#123456"
    assert first["picture"] == {"src": "photo0.jpg", "kind": "photo"} and second["picture"] is None
    assert last["closing"] and last["picture"] is None and not any("emoji" in w for w in last["words"])
    assert second["words"][0]["startMs"] == round(t[2][1] * 1000) and p["durationMs"] == round(t[3][-1] * 1000)
    assert [w["text"] for w in second["words"] if w["accent"]] == ["2"]


@pytest.fixture
def quick(monkeypatch, tmp_path):
    made = {}

    def run(cmd, **kw):
        made["cmd"] = cmd
        made["props"] = json.loads((tmp_path / "props.json").read_text("utf-8"))
        if not made.get("code"):
            (tmp_path / "video.mp4").touch()
        return subprocess.CompletedProcess(cmd, made.get("code", 0), "", "boom")

    monkeypatch.setattr(motion.subprocess, "run", run)
    return made


def brand(**more):
    return {"company": "Thistlecombe", "colour": "#1F4D3A", "accent": "#FFD166"} | more


def test_a_video_is_handed_to_remotion(quick, tmp_path, monkeypatch):
    Image.new("RGB", (400, 300), "red").save(tmp_path / "in.jpg")
    (tmp_path / "broken.jpg").write_text("not a picture")
    monkeypatch.setattr(render, "ffmpeg", lambda *a, where: (where / a[-1]).touch())
    r = motion.build(track(["One two.", "Three four.", "Bye now."]), [{"kind": "photo", "path": str(tmp_path / "in.jpg")}, {"kind": "photo", "path": str(tmp_path / "broken.jpg")}, None], brand(style="broll", music="off"), "Title", tmp_path, True)
    p = quick["props"]
    assert r["style"] == "broll" and p["style"] == "broll" and p["music"] is None
    assert p["voice"].startswith("http://127.0.0.1:") and p["scenes"][0]["picture"]["src"].endswith("/photo0.jpg") and p["scenes"][1]["picture"] is None
    assert Image.open(tmp_path / "photo0.jpg").size == (round(render.W * 1.2), round(render.H * 1.2))
    assert "Short" in quick["cmd"] and f"--props={tmp_path / 'props.json'}" in quick["cmd"]


def test_an_unknown_style_becomes_captions_with_music(quick, tmp_path, monkeypatch):
    monkeypatch.setattr(render, "ffmpeg", lambda *a, where: (where / a[-1]).touch())
    motion.build(track(["One two."]), [None], brand(style="disco"), "", tmp_path, False)
    assert quick["props"]["style"] == "captions" and quick["props"]["music"] == "music/ukulele.mp3"


def test_a_failed_render_is_an_error_and_the_files_are_closed(quick, tmp_path, monkeypatch):
    quick["code"] = 1
    monkeypatch.setattr(render, "ffmpeg", lambda *a, where: None)
    with pytest.raises(RuntimeError, match="could not be put together"):
        motion.build(track(["One two."]), [None], brand(), "", tmp_path, False)
    port = int(quick["props"]["voice"].split(":")[2].split("/")[0])
    with pytest.raises(OSError):
        import urllib.request
        urllib.request.urlopen(f"http://127.0.0.1:{port}/voice.wav", timeout=2)


def test_the_studio_uses_remotion_unless_told_otherwise():
    assert config.MAKER in ("remotion", "ffmpeg")
