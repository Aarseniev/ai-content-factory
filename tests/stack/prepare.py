"""Prepares the test: certificates, test logins and test settings. The workflows stay as they are,
only their timers run every few seconds, so the test does not have to wait."""
import json
import pathlib
import shutil
import subprocess

root = pathlib.Path(__file__).resolve().parents[2]
out = root / "tests/stack/out"
shutil.rmtree(out, ignore_errors=True)
(out / "config").mkdir(parents=True)
shutil.copytree(root / "n8n", out / "n8n")
for f in (out / "n8n").glob("*.json"):
    w = json.loads(f.read_text("utf-8"))
    for n in w["nodes"]:
        if n["type"].endswith("scheduleTrigger"):
            n["parameters"]["rule"]["interval"] = [{"field": "seconds", "secondsInterval": 4 if n["name"] == "Every minute" else 10}]
        if n["type"].endswith(".wait"):
            n["parameters"]["amount"] = 2
    f.write_text(json.dumps(w), "utf-8")
s = json.loads((root / "config/settings.json").read_text("utf-8"))
s |= {"team_chat_id": "42", "blog_feed": "http://mock/feed.xml", "sheet_id": "TestSheet", "channels": ["youtube", "instagram", "tiktok"],
      "instagram_account_id": "777", "buffer_organization_id": "org", "buffer_tiktok_channel_id": "tt"}
(out / "config/settings.json").write_text(json.dumps(s), "utf-8")


def ssl(*a):
    subprocess.run(["openssl", *a], cwd=out, check=True, capture_output=True)


ssl("req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj", "/CN=Test CA", "-keyout", "ca.key", "-out", "ca.pem")
ssl("req", "-newkey", "rsa:2048", "-nodes", "-subj", "/CN=mock", "-keyout", "server.key", "-out", "server.csr")
(out / "ext").write_text("subjectAltName=" + ",".join("DNS:" + h for h in (
    "api.telegram.org", "graph.facebook.com", "oauth2.googleapis.com", "sheets.googleapis.com", "www.googleapis.com", "api.buffer.com", "uploads.buffer.com")))
ssl("x509", "-req", "-in", "server.csr", "-CA", "ca.pem", "-CAkey", "ca.key", "-CAcreateserial", "-days", "2", "-extfile", "ext", "-out", "server.pem")
for f in out.iterdir():
    if f.is_file():
        f.chmod(0o644)
(root / "secrets/google-test.json").write_text(json.dumps(
    {"client_email": "robot@test.iam.gserviceaccount.com", "private_key": (out / "server.key").read_text()}), "utf-8")
for f in sorted((root / "demo/photos").glob("*.jpg"))[:40]:
    shutil.copy(f, root / "clips")
env = (root / ".env").read_text("utf-8")
for k, v in {"DOMAIN": "n8n.localhost", "ANTHROPIC_API_KEY": "test-claude-key", "TELEGRAM_BOT_TOKEN": "1:test", "GOOGLE_KEY_FILE": "google-test.json",
             "YOUTUBE_CLIENT_ID": "c", "YOUTUBE_CLIENT_SECRET": "s", "INSTAGRAM_TOKEN": "ig", "BUFFER_API_KEY": "buf"}.items():
    env = "\n".join(f"{k}={v}" if line.startswith(k + "=") else line for line in env.split("\n"))
(root / ".env").write_text(env, "utf-8")
