"""Plays Claude, Telegram, Google, Meta, Buffer and a blog for the test. Ports 443 and 80 are for the system, port 8080 for the test itself.
GET  :8080/      everything that was received
POST :8080/      {"down": ["claude", "telegram", "instagram", "youtube"]} or {"sheet": [row, values]}"""
import datetime
import email.utils
import json
import re
import ssl
import threading
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HEAD = ["Number", "Topic", "Link", "Status", "Title", "Script", "Goes out", "Posts", "Note"]
state = {"telegram": [], "videos": [], "callbacks": 0, "webhook": {}, "claude": [], "unknown": [], "down": [], "sheet": [HEAD], "sheet_writes": 0,
         "youtube": [], "instagram": [], "buffer": [], "polls": 0}
ARTICLE = """<!doctype html><html><head><title>Why your tomatoes split</title></head><body><article><h1>Why your tomatoes split</h1>
<p>Tomatoes split when the plant suddenly takes up a lot of water after a dry spell. The inside of the fruit grows faster than the skin can stretch. That is why so many tomatoes split after a summer storm.</p>
<p>In a hot week we water pots twice a day, early in the morning and late in the evening. A layer of straw about five centimetres deep keeps the soil damp for much longer. Split fruit is still fine to eat if you pick it on the same day.</p>
<p>Ask at the plant desk if you are not sure how much water your plants need in summer.</p></article></body></html>"""


def feed():
    def item(n, title, days):
        when = email.utils.format_datetime(datetime.datetime.now(datetime.UTC) - datetime.timedelta(days=days))
        return f"<item><title>{title}</title><link>http://mock/blog/{n}</link><guid>{n}</guid><pubDate>{when}</pubDate></item>"
    return f"<?xml version='1.0'?><rss version='2.0'><channel><title>Blog</title>{item('new', 'Why your tomatoes split', 1)}{item('old', 'An old article', 90)}</channel></rss>"


def col(letters):
    n = 0
    for c in letters:
        n = n * 26 + ord(c) - 64
    return n - 1


def corner(a1):
    m = re.fullmatch(r"([A-Z]*)(\d*)", a1)
    return (int(m[2]) - 1 if m[2] else None), (col(m[1]) if m[1] else None)


def parse(rng):
    rng = rng.split("!")[-1].replace("$", "")
    a, _, b = rng.partition(":")
    if not re.fullmatch(r"[A-Z]{0,2}\d*", a):      # only the sheet name: everything
        a = b = ""
    return corner(a), corner(b or a)


def read(rng):
    (r1, c1), (r2, c2) = parse(rng)
    return [r[c1 or 0:None if c2 is None else c2 + 1] for r in state["sheet"][r1 or 0:None if r2 is None else r2 + 1]]


def write(rng, values):
    state["sheet_writes"] += 1
    (r, c), _ = parse(rng)
    for i, row in enumerate(values):
        while len(state["sheet"]) <= (r or 0) + i:
            state["sheet"].append([])
        line = state["sheet"][(r or 0) + i]
        for j, v in enumerate(row):
            if v is not None:
                while len(line) <= (c or 0) + j:
                    line.append("")
                line[(c or 0) + j] = v


def claude(body):
    asked = body["output_config"]["format"]["schema"]["properties"]
    content = body["messages"][0]["content"]
    if "picks" in asked:
        answer = {"picks": [{"scene": n, "shows": "x", "pick": 1} for n in range(1, 8)]}
    elif "answers" in asked:
        answer = {"answers": [{"number": n, "verdict": "supported", "why": ""} for n in range(1, 11)]}
    else:
        text = re.search(r"<source [^>]*>(.*?)</source>", content, re.S)[1]
        lines = [x.strip() for x in re.split(r"(?<=[.])\s+", text) if 8 <= len(x.split()) <= 30][:6]
        shows = ["tomato", "soil", "storm", "watering can", "straw", "garden"]
        answer = {"enough": "UNCLEAR" not in content, "missing": "There is only a menu.", "title": "Why your tomatoes split", "description": "What helps & what <does> not.",
                  "hashtags": ["tomatoes", "gardening"], "scenes": [{"say": x, "source": 1, "quote": x, "show": s} for x, s in zip(lines, shows, strict=False)]}
    return {"id": "m", "type": "message", "role": "assistant", "stop_reason": "end_turn", "stop_sequence": None, "model": body["model"],
            "content": [{"type": "text", "text": json.dumps(answer)}], "usage": {"input_tokens": 1500, "output_tokens": 600}}


def fetched(url):
    """Instagram and Buffer fetch the video from the public address. So does this test."""
    trust = ssl.create_default_context()
    trust.check_hostname, trust.verify_mode = False, ssl.CERT_NONE
    with urllib.request.urlopen(url, context=trust, timeout=30) as r:
        data = r.read()
    return len(data) if data[4:8] == b"ftyp" else 0


def form_parts(raw, kind):
    out = {}
    for part in raw.split(b"--" + kind.split("boundary=")[1].strip('"').encode())[1:-1]:
        head, _, data = part.partition(b"\r\n\r\n")
        name = re.search(rb'name="([^"]+)"', head)[1].decode()
        out[name] = data[:-2] if b"filename=" in head else data[:-2].decode()
    return out


class Api(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def answer(self, data, code=200, kind="application/json", **headers):
        raw = data.encode() if isinstance(data, str) else json.dumps(data).encode()
        self.send_response(code)
        for k, v in {"Content-Type": kind, "Content-Length": str(len(raw)), **headers}.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(raw)

    def handle_any(self):
        host = self.headers["Host"].split(":")[0]
        url = urllib.parse.urlsplit(self.path)
        path, query = urllib.parse.unquote(url.path), dict(urllib.parse.parse_qsl(url.query))
        if "chunked" in self.headers.get("Transfer-Encoding", ""):
            raw = b""
            while size := int(self.rfile.readline().split(b";")[0], 16):
                raw += self.rfile.read(size)
                self.rfile.readline()
            self.rfile.readline()
        else:
            raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        kind = self.headers.get("Content-Type", "")
        try:
            body = json.loads(raw or b"{}")
        except ValueError:
            body = {}
        login = self.headers.get("Authorization", "")
        done = {"mock": self.web, "api.telegram.org": self.telegram, "graph.facebook.com": self.instagram, "www.googleapis.com": self.youtube,
                "sheets.googleapis.com": self.sheets, "api.buffer.com": self.buffer, "uploads.buffer.com": self.buffer_upload}.get(host, lambda *a: None)(path, query, raw, kind, body, login)
        if host == "oauth2.googleapis.com":
            done = self.answer({"access_token": "t", "expires_in": 3600, "token_type": "Bearer"}) or True
        if not done:
            state["unknown"].append([self.command, host, self.path, raw.decode("utf-8", "replace")[:500]])
            self.answer({"error": "the mock does not know this request"}, 404)

    do_GET = do_POST = do_PUT = handle_any

    def web(self, path, query, raw, kind, body, login):
        if path == "/v1/messages":
            if "claude" in state["down"]:
                self.answer({"type": "error", "error": {"type": "overloaded_error", "message": "Overloaded"}}, 529)
            elif login != "Bearer test-claude-key":
                self.answer({"type": "error", "error": {"type": "authentication_error", "message": "bad key"}}, 401)
            else:
                state["claude"].append(next(iter(body["output_config"]["format"]["schema"]["properties"])))
                self.answer(claude(body))
        elif path == "/v1/images/":
            self.answer({"detail": "Request was throttled."}, 429)
        elif path == "/feed.xml":
            self.answer(feed(), kind="application/rss+xml")
        elif path == "/unclear":
            self.answer(ARTICLE.replace("Ask at", "UNCLEAR. Ask at"), kind="text/html")
        elif path == "/gone":
            self.answer("no", 404, "text/html")
        else:
            self.answer(ARTICLE, kind="text/html")
        return True

    def telegram(self, path, query, raw, kind, body, login):
        what = path.rsplit("/", 1)[-1]
        if "telegram" in state["down"]:
            self.answer({"ok": False, "error_code": 500, "description": "down"}, 500)
        elif what == "sendMessage":
            if not body.get("text"):
                self.answer({"ok": False, "error_code": 400, "description": "Bad Request: message text is empty"}, 400)
                return True
            state["telegram"].append(body)
            self.answer({"ok": True, "result": {"message_id": 5000 + len(state["telegram"])}})
        elif what == "sendVideo":
            p = form_parts(raw, kind)
            data = p.pop("video")
            state["videos"].append({**p, "bytes": len(data), "mp4": data[4:8] == b"ftyp"})
            self.answer({"ok": True, "result": {"message_id": 100 + len(state["videos"])}})
        elif what == "answerCallbackQuery":
            state["callbacks"] += 1
            self.answer({"ok": True, "result": True})
        elif what == "setWebhook":
            state["webhook"] = body
            self.answer({"ok": True, "result": True})
        elif what in ("getWebhookInfo", "deleteWebhook"):
            self.answer({"ok": True, "result": {"url": ""}})
        else:
            return False
        return True

    def youtube(self, path, query, raw, kind, body, login):
        if path == "/upload/youtube/v3/videos" and self.command == "POST" and login == "Bearer t":
            state["youtube"].append({**body, "bytes": 0, "notify": query.get("notifySubscribers")})
            self.answer({}, Location=f"https://www.googleapis.com/upload/session/{len(state['youtube'])}")
        elif path.startswith("/upload/session/") and self.command == "PUT":   # the address itself is the key, as at Google
            if "youtube" in state["down"]:          # the line breaks in the middle of the upload
                self.close_connection = True
                self.connection.close()
                return True
            video = state["youtube"][int(path.rsplit("/", 1)[1]) - 1]
            video["bytes"] += len(raw)
            last, total = re.fullmatch(r"bytes \d+-(\d+)/(\d+)", self.headers["Content-Range"]).groups()
            self.answer({"id": "yt" + path.rsplit("/", 1)[1]} if int(last) + 1 == int(total) else {}, 200 if int(last) + 1 == int(total) else 308)
        else:
            return False
        return True

    def instagram(self, path, query, raw, kind, body, login):
        what = path.rsplit("/", 1)[-1]
        if "instagram" in state["down"]:
            self.answer({"error": {"message": "Media could not be fetched", "code": 9004}}, 400)
        elif self.command == "POST" and what == "media":
            state["instagram"].append({**query, "bytes": fetched(query["video_url"]), "published": 0})
            state["polls"] = 0
            self.answer({"id": f"c{len(state['instagram'])}"})
        elif self.command == "POST" and what == "media_publish":
            state["instagram"][int(query["creation_id"][1:]) - 1]["published"] += 1
            self.answer({"id": "m1"})
        elif what.startswith("c"):
            state["polls"] += 1
            self.answer({"status_code": "IN_PROGRESS" if state["polls"] < 3 else "FINISHED", "id": what})
        elif what == "m1":
            self.answer({"permalink": "https://www.instagram.com/reel/abc/", "id": "m1"})
        else:
            return False
        return True

    def buffer_upload(self, path, query, raw, kind, body, login):
        if path != "/uploads/url" or login != "Bearer buf" or self.headers.get("Prefer") != "wait=30":
            return False
        self.answer({"id": "asset1", "bytes": fetched(body["url"])})
        return True

    def buffer(self, path, query, raw, kind, body, login):
        if login != "Bearer buf" or "createPost" not in body.get("query", ""):
            return False
        state["buffer"].append(body["variables"]["i"])
        # errors come with the code 200
        first = len(state["buffer"]) == 1
        self.answer({"data": {"createPost": {"__typename": "InvalidInputError", "message": "Please try again"} if first else {"__typename": "PostActionSuccess", "post": {"id": "p1"}}}})
        return True

    def sheets(self, path, query, raw, kind, body, login):
        m = re.fullmatch(r"/v4/spreadsheets/TestSheet(?:/values/?(.*?))?(:\w+)?", path)
        if m and "/values" not in path and self.command == "GET":
            self.answer({"sheets": [{"properties": {"sheetId": 0, "title": "Plan", "index": 0, "sheetType": "GRID", "gridProperties": {"rowCount": 1000, "columnCount": 26}}}]})
        elif path.endswith("/TestSheet:batchUpdate") and all(set(r) == {"appendDimension"} for r in body["requests"]):
            self.answer({})             # room for one more row
        elif path.endswith("/values:batchUpdate"):
            for d in body["data"]:
                write(d["range"], d["values"])
            self.answer({})
        elif path.endswith(":append"):
            state["sheet"].extend([list(r) for r in body["values"]])
            self.answer({})
        elif m and self.command == "PUT":
            write(m[1], body["values"])
            self.answer({})
        elif m and self.command == "GET" and m[1]:
            self.answer({"values": read(m[1])})
        else:
            return False
        return True


class Control(Api):
    def do_GET(self):
        self.answer(state)

    def do_POST(self):
        order = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if "down" in order:
            state["down"] = order["down"]
        if "sheet" in order:
            state["sheet"].append(order["sheet"])
        self.answer({})


server = ThreadingHTTPServer(("0.0.0.0", 443), Api)
ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
ctx.load_cert_chain("/test/out/server.pem", "/test/out/server.key")
server.socket = ctx.wrap_socket(server.socket, server_side=True)
threading.Thread(target=server.serve_forever, daemon=True).start()
threading.Thread(target=ThreadingHTTPServer(("0.0.0.0", 80), Api).serve_forever, daemon=True).start()
ThreadingHTTPServer(("0.0.0.0", 8080), Control).serve_forever()
