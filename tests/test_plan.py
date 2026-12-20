"""The content plan in a real Postgres. Set TEST_DATABASE_URL to an empty test database."""
import json
import os
import pathlib

import pytest

psycopg = pytest.importorskip("psycopg")
URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL is not set")
SCRIPT = {"title": "T", "description": "D", "hashtags": ["a"], "scenes": [{"say": "One."}, {"say": "Two."}]}
PLAN = {"zone": "Europe/London", "days": [str(d) for d in range(1, 8)], "times": ["09:00", "17:30"], "channels": ["youtube", "instagram"]}
number = iter(range(1, 10000))


@pytest.fixture
def db():
    with psycopg.connect(URL, autocommit=True) as c:
        c.execute("drop schema if exists content cascade")
        for _ in range(2):  # loading twice is safe
            c.execute(pathlib.Path("db/schema.sql").read_text("utf-8"))
        yield c


def all_rows(db, sql, *args):
    cur = db.execute(sql, args)
    return [dict(zip([d.name for d in cur.description], r, strict=True)) for r in cur.fetchall()]


def tell(db, **p):
    return all_rows(db, "select * from incoming(%s::jsonb)", json.dumps({**PLAN, "update_id": next(number), **p}))[0]["answer"]


def state(db, i):
    return all_rows(db, "select * from videos where id = %s", i)[0]


def ready(db):
    """A new topic that has gone all the way to the owner."""
    tell(db, text="Watering https://example.com/a")
    v = all_rows(db, "select * from next_job()")[0]
    args = (v["id"], v["version"])
    assert all_rows(db, "select * from save_script(%s, %s, %s::jsonb)", *args, json.dumps(SCRIPT))
    assert all_rows(db, "select * from save_video(%s, %s, %s::jsonb)", *args, json.dumps({"video": "x.mp4"}))
    assert all_rows(db, "select * from shown(%s, %s, %s)", *args, 1000 + v["id"])
    return v["id"]


def test_a_topic_is_taken_once(db):
    idea = json.dumps({"key": "blog:1", "origin": "blog", "topic": "A", "links": ["https://example.com", "javascript:x"], "ask": True})
    a, b = (all_rows(db, "select * from add_idea(%s::jsonb)", idea)[0] for _ in range(2))
    assert a["id"] == b["id"] and a["is_new"] and not b["is_new"]
    assert state(db, a["id"])["status"] == "idea" and state(db, a["id"])["links"] == ["https://example.com"]
    assert all_rows(db, "select * from next_job()") == []  # nothing is made before the owner says yes
    assert "on the list" in tell(db, button=f"make:{a['id']}:1") and "already" in tell(db, button=f"make:{a['id']}:1")
    assert len(all_rows(db, "select * from next_job()")) == 1


def test_the_same_telegram_message_twice(db):
    tell(db, update_id=5, text="A https://example.com")
    tell(db, update_id=5, text="A https://example.com")
    assert len(all_rows(db, "select * from videos")) == 1


def test_messages_that_are_no_topic(db):
    assert "with a link" in tell(db, text="hello")
    assert "with a link" in tell(db, text=None)
    assert "not in the plan" in tell(db, button="approve:99:1")
    assert "newest video" in tell(db, text="shorter", reply_to=1)


def test_a_row_without_a_link_asks_for_one(db):
    all_rows(db, "select * from add_idea(%s::jsonb)", json.dumps({"key": "sheet:2", "origin": "sheet", "topic": "Roses", "links": []}))
    v = all_rows(db, "select * from videos")[0]
    assert v["status"] == "problem" and "link" in v["note"]


def test_approve_takes_the_next_free_times_and_posts_once(db):
    a, b = ready(db), ready(db)
    assert "goes out on" in tell(db, button=f"approve:{a}:1") and "Already approved" in tell(db, button=f"approve:{a}:1")
    tell(db, button=f"approve:{b}:1")
    assert state(db, a)["publish_at"] != state(db, b)["publish_at"]
    assert all_rows(db, "select * from next_post()") == []  # not yet
    db.execute("update posts set next_at = now() where video_id = %s", (a,))
    first, second = (all_rows(db, "select * from next_post()")[0] for _ in range(2))
    assert {first["channel"], second["channel"]} == {"youtube", "instagram"} and first["file"] == "x.mp4"
    assert all_rows(db, "select * from next_post()") == []
    assert all_rows(db, "select * from post_result(%s, 'youtube', 'https://y/1', '', true)", a) == []
    assert "is out" in all_rows(db, "select * from post_result(%s, 'instagram', '', '', true)", a)[0]["news"]
    assert state(db, a)["status"] == "published"
    assert "Too late" in tell(db, button=f"stop:{a}:1")


def test_an_unclear_post_is_never_sent_again(db):
    a = ready(db)
    tell(db, button=f"approve:{a}:1")
    db.execute("update posts set next_at = now()")
    all_rows(db, "select * from next_post()")
    all_rows(db, "select * from next_post()")
    news = all_rows(db, "select * from post_result(%s, 'youtube', '', 'timeout', false)", a)
    assert "look at the channel" in news[0]["news"]
    for n in range(3):
        news = all_rows(db, "select * from post_result(%s, 'instagram', '', 'no', true)", a)
        db.execute("update posts set next_at = now()")
        got = all_rows(db, "select * from next_post()")
        assert [g["channel"] for g in got] == (["instagram"] if n < 2 else [])  # a clear no is tried three times, youtube never again
    assert "three times" in news[0]["news"] and state(db, a)["status"] == "problem"


def test_a_post_that_was_lost_in_a_crash(db):
    a = ready(db)
    tell(db, button=f"approve:{a}:1", channels=["youtube"])
    db.execute("update posts set next_at = now()")
    all_rows(db, "select * from next_post()")
    assert all_rows(db, "select * from lost_posts()") == []
    db.execute("update posts set since = now() - interval '1 hour'")
    assert "server stopped" in all_rows(db, "select * from lost_posts()")[0]["news"]
    assert all_rows(db, "select * from lost_posts()") == [] and all_rows(db, "select * from next_post()") == []


def test_another_version(db):
    a = ready(db)
    assert "another version" in tell(db, text="Shorter please", reply_to=1000 + a)
    v = state(db, a)
    assert (v["version"], v["wish"], v["before"], v["script"], v["status"]) == (2, "Shorter please", ["One.", "Two."], None, "waiting")
    assert "old version" in tell(db, button=f"approve:{a}:1")
    assert all_rows(db, "select * from shown(%s, 1, 5)", a) == []  # a late result of the old version is ignored


def test_failures_wait_longer_and_then_call_a_person(db):
    tell(db, text="A https://example.com")
    for n in range(4):
        v = all_rows(db, "select * from next_job()")[0]
        r = all_rows(db, "select * from making_failed(%s, %s, 'Claude did not answer.', false)", v["id"], v["version"])
        assert len(r) == (n == 3)
        assert all_rows(db, "select * from next_job()") == []
        db.execute("update videos set next_at = now()")
    assert state(db, v["id"])["status"] == "problem"
    assert "another version" in tell(db, button=f"again:{v['id']}:1")


def test_the_owner_reads_only_the_reason(db):
    for said in (r'422 - "{\"error\":\"The page says \\\"no\\\".\"}"', '422 - {"error":"The page says no."}', "The page says no."):
        tell(db, text="A https://example.com")
        v = all_rows(db, "select * from next_job()")[0]
        note = all_rows(db, "select * from making_failed(%s, %s, %s, true)", v["id"], v["version"], said)[0]["note"]
        assert note.startswith("The page says") and note.endswith(".") and "{" not in note


def test_a_lost_job_comes_back(db):
    tell(db, text="A https://example.com")
    v = all_rows(db, "select * from next_job()")[0]
    assert all_rows(db, "select * from next_job()") == []
    db.execute("update videos set next_at = now() - interval '1 minute'")
    assert all_rows(db, "select * from next_job()")[0]["id"] == v["id"]


def test_stop_before_it_goes_out(db):
    a = ready(db)
    tell(db, button=f"approve:{a}:1")
    assert "Nothing will be posted" in tell(db, button=f"stop:{a}:1")
    assert all_rows(db, "select * from posts") == [] and state(db, a)["publish_at"] is None


def test_only_changes_go_to_the_sheet(db):
    a = ready(db)
    row = all_rows(db, "select * from for_sheet('Europe/London')")[0]
    assert (row["status"], row["script"], row["link"]) == ("Please check", "One. Two.", "https://example.com/a")
    db.execute("update videos set synced_at = %s::timestamptz where id = %s", (row["changed"], a))
    assert all_rows(db, "select * from for_sheet('Europe/London')") == []
    tell(db, button=f"approve:{a}:1")
    assert all_rows(db, "select * from for_sheet('Europe/London')")[0]["status"] == "Scheduled"
