"""Walks through the whole system like the owner does. Started by run.sh."""
import json
import ssl
import subprocess
import time
import urllib.error
import urllib.request

NO_CHECK = ssl.create_default_context()
NO_CHECK.check_hostname, NO_CHECK.verify_mode = False, ssl.CERT_NONE
updates = iter(range(1000, 9999))
failures = []


def sh(*a):
    return subprocess.run(a, text=True, check=True, capture_output=True).stdout.strip()


def sql(q, user="content", db="content"):
    return sh("docker", "compose", "exec", "-T", "db", "psql", "-U", user, "-Atc", "set search_path=content,public", "-c", q, db).removeprefix("SET").strip()


def call(url, data=None, headers=None):
    raw = None if data is None else json.dumps(data).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(url, raw, {"Content-Type": "application/json", **(headers or {})}),
                                    context=NO_CHECK if url.startswith("https") else None, timeout=90) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def mock(order=None):
    return json.loads(call("http://127.0.0.1:8080/", order)[1])


def told():
    return [m["text"] for m in mock()["telegram"]]


def bad(what):
    failures.append(what)
    print("FAILED:", what, flush=True)


def wait(what, ok, seconds=90):
    start = time.time()
    while time.time() - start < seconds:
        try:
            if r := ok():
                print(f"   ok  {what} ({time.time() - start:.0f} s)", flush=True)
                return r
        except (OSError, subprocess.CalledProcessError, IndexError):
            pass
        time.sleep(1)
    bad(what)


def now(what, ok):
    if not ok:
        return bad(what)
    print("   ok ", what, flush=True)


def title(t):
    print("==", t, flush=True)


def telegram(update, secret=None):
    hook = mock()["webhook"]
    return call(hook["url"], {"update_id": next(updates), **update}, {"X-Telegram-Bot-Api-Secret-Token": secret or hook["secret_token"]})[0]


def write(text, chat=42, reply=None):
    m = {"message_id": next(updates), "date": 1, "chat": {"id": chat, "type": "private"}, "from": {"id": chat, "is_bot": False, "first_name": "O"}, "text": text}
    return telegram({"message": m | ({"reply_to_message": {"message_id": reply, "date": 1, "chat": {"id": chat, "type": "private"}}} if reply else {})})


def press(data, chat=42):
    return telegram({"callback_query": {"id": "1", "from": {"id": chat, "is_bot": False, "first_name": "O"}, "data": data, "chat_instance": "1",
                                        "message": {"message_id": 1, "date": 1, "chat": {"id": chat, "type": "private"}}}})


def status(i):
    return sql(f"select status from videos where id = {i}")


title("a topic by message")
wait("Telegram knows the address of the bot", lambda: mock()["webhook"].get("url"))
now("a wrong secret is refused", telegram({"message": {}}, "wrong") == 403)
write("Make something https://example.com", chat=666)
write("hello")
wait("without a link it explains what it needs", lambda: any("with a link" in t for t in told()))
write("How to stop tomatoes from splitting http://mock/tomatoes")
wait("the topic is taken", lambda: any("is on the list" in t for t in told()))
one = sql("select id from videos where origin = 'telegram' order by id limit 1")
now("a stranger can not add topics", sql("select count(*) from videos where origin = 'telegram'") == "1")
start = time.time()
video = wait("the finished video arrives in Telegram", lambda: mock()["videos"][0], 400)
now("it is a real MP4 with the buttons", video["mp4"] and video["bytes"] > 200000 and f"approve:{one}:1" in video["reply_markup"] and f"again:{one}:1" in video["reply_markup"])
now("the text arrives exactly as written", "What helps &amp; what &lt;does> not." in video["caption"] and "#tomatoes" in video["caption"])
now("pictures come from the own folder", int(sql(f"select count(*) from jsonb_array_elements((select video->'pictures' from videos where id = {one})) p where p->>'from' = 'own files'")) >= 3)
wait("the owner sees where each sentence comes from", lambda: any("Where each sentence comes from" in t and "http://mock/tomatoes" in t for t in told()))

title("another version, then approve")
write("Shorter please", reply=101)
wait("an answer to the video asks for a new version", lambda: any(f"another version of video {one}" in t for t in told()))
wait("the new version arrives", lambda: f"approve:{one}:2" in mock()["videos"][1]["reply_markup"], 400)
press(f"approve:{one}:1")
wait("a button of the old version does nothing", lambda: any("old version" in t for t in told()))
press(f"approve:{one}:2", chat=666)
press(f"approve:{one}:2")
press(f"approve:{one}:2")
wait("approved with a time, the second tap changes nothing", lambda: any("goes out on" in t and "09:00" in t for t in told()) and any("Already approved" in t for t in told()))
time.sleep(10)
now("nothing is posted before its time", not mock()["youtube"] and status(one) == "approved")

title("publishing")
sql("update posts set next_at = now()")
wait("YouTube and Instagram have it", lambda: sql("select count(*) from posts where state = 'posted'") == "2", 120)
wait("a no from Buffer is noted and tried again later", lambda: "Please try again" in sql("select error from posts where channel = 'tiktok' and state = 'planned'"))
sql("update posts set next_at = now()")
wait("the owner gets the links", lambda: any("is out" in t and "https://youtube.com/shorts/yt1" in t and "instagram.com/reel/abc" in t and "Tiktok" in t for t in told()), 120)
m = mock()
now("each channel got the video once", len(m["youtube"]) == 1 and [x["published"] for x in m["instagram"]] == [1] and len(m["buffer"]) == 2)
now("the whole file arrived", m["youtube"][0]["bytes"] > 200000 and m["instagram"][0]["bytes"] == m["youtube"][0]["bytes"])
now("YouTube has title, text and privacy", m["youtube"][0]["snippet"]["title"] == "Why your tomatoes split" and "#gardening" in m["youtube"][0]["snippet"]["description"] and m["youtube"][0]["status"]["privacyStatus"] == "public")
now("Instagram and TikTok are told that it is made with AI", m["instagram"][0]["is_ai_generated"] == "true" and m["buffer"][0]["metadata"]["tiktok"]["isAiGenerated"] is True)
now("published", status(one) == "published")

title("ideas from the blog")
wait("a new article is offered", lambda: any("New article: Why your tomatoes split" in t for t in told()))
now("only once, and old articles are left alone", sum("New article" in t for t in told()) == 1 and sql("select count(*) from videos where origin = 'blog'") == "1")
blog = sql("select id from videos where origin = 'blog'")
now("nothing is made without a yes", status(blog) == "idea")
press(f"skip:{blog}:1")
wait("skipped", lambda: status(blog) == "rejected")

title("the Google Sheet")
mock({"sheet": ["", "Mulch with straw", "http://mock/straw"]})
mock({"sheet": ["", "Only an idea", ""]})
wait("a new row gets its number", lambda: mock()["sheet"][1:] and all(r[0] for r in mock()["sheet"][1:]))
wait("a row without a link says what is missing", lambda: any(r[1] == "Only an idea" and r[3] == "Problem" and "link" in r[8] for r in mock()["sheet"] if len(r) > 8))
wait("the plan shows the published video", lambda: any(str(r[0]) == one and r[3] == "Published" and "shorts/yt1" in r[7] for r in mock()["sheet"] if len(r) > 7))
straw = sql("select id from videos where topic = 'Mulch with straw'")
wait("the row becomes a video", lambda: status(straw) == "review", 400)
wait("and the sheet says so", lambda: any(str(r[0]) == straw and r[3] == "Please check" for r in mock()["sheet"] if len(r) > 3))
now("no row is there twice", len({str(r[0]) for r in mock()["sheet"]}) == len(mock()["sheet"]))
time.sleep(15)
writes = mock()["sheet_writes"]
time.sleep(25)
now("without changes the sheet is left alone", mock()["sheet_writes"] == writes)

title("sources that do not work")
write("Nothing here http://mock/gone")
wait("a dead link is reported at once", lambda: any("can not be made" in t and "error 404" in t for t in told()))
write("Unclear http://mock/unclear")
wait("too few facts: no video, but a reason", lambda: any("only a menu" in t for t in told()))
write("Inside http://studio:8000/healthz")
wait("a page without an article is reported", lambda: any("wrong type of content" in t or "no article text" in t for t in told()))

title("Claude is down")
mock({"down": ["claude"]})
write("Later http://mock/later")
later = wait("the topic waits", lambda: sql("select id from videos where topic = 'Later' and status = 'waiting' and note = 'Claude did not answer.'"), 120)
mock({"down": []})
sql("update videos set next_at = now() where topic = 'Later'")
mock({"down": ["telegram"]})
wait("the script was written once Claude was back", lambda: sql("select 1 from videos where topic = 'Later' and video is not null"), 400)
title("Telegram is down")
wait("the video waits too", lambda: sql("select 1 from videos where topic = 'Later' and status = 'waiting' and video is not null"), 120)
asked = len(mock()["claude"])
mock({"down": []})
sql("update videos set next_at = now() where topic = 'Later'")
wait("then it arrives", lambda: status(later) == "review", 120)
now("and was not written and paid twice", len(mock()["claude"]) == asked)

title("trouble while posting")
press(f"approve:{later}:1")
wait("approved", lambda: status(later) == "approved")
mock({"down": ["youtube", "instagram"]})
before = len(mock()["youtube"])
sql(f"update posts set next_at = now() where video_id = {later}")
wait("the line breaks during the upload: the owner is asked to look", lambda: any("Youtube broke off" in t for t in told()), 120)
for _ in range(3):
    wait("Instagram says no", lambda: sql(f"select count(*) from posts where video_id = {later} and channel = 'instagram' and state in ('planned', 'failed') and error <> ''") == "1", 120)
    sql(f"update posts set next_at = now(), error = case when state = 'planned' then '' else error end where video_id = {later} and channel = 'instagram'")
wait("after three times a person is told", lambda: any("Instagram refused" in t and "three times" in t for t in told()), 120)
now("YouTube was not tried again", len(mock()["youtube"]) == before + 1 and sql(f"select state from posts where video_id = {later} and channel = 'youtube'") == "unsure")
wait("the plan shows the problem", lambda: status(later) == "problem")
mock({"down": []})

title("the server restarts in the middle of the work")
write("Restart http://mock/restart")
wait("the work has begun", lambda: sql("select 1 from videos where topic = 'Restart' and status = 'making'"))
sh("docker", "compose", "restart", "n8n")
sql("update videos set next_at = now() where topic = 'Restart'")
wait("the video still arrives", lambda: sql("select 1 from videos where topic = 'Restart' and status = 'review'"), 500)

title("security")
now("finished videos open only with their secret name", call("https://n8n.localhost/media/1-1.mp4")[0] == 404)
now("the studio itself is not public", call("https://n8n.localhost/video", {})[0] != 200 and call("https://n8n.localhost/media/../script", {})[0] in (400, 404, 405))
now("no unknown requests went out", not mock()["unknown"] or print(mock()["unknown"][:5]))
errors = sql("select w.name || ': ' || count(*) from execution_entity e join workflow_entity w on w.id = e.\"workflowId\" where e.status in ('error', 'crashed') group by w.name", "postgres", "n8n")
print("failed runs:", errors or "none")
seconds = sql("select round(avg((video->>'took')::numeric), 1) || ' s for ' || round(avg((video->>'seconds')::numeric), 1) || ' s of video' from videos where video is not null")
print("making a video took", seconds)
print(f"\n{len(failures)} problems" if failures else "\nEverything works.")
raise SystemExit(bool(failures))
