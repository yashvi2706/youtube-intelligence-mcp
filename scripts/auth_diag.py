"""Prints WHY REAUTH_REQUIRED happens. Never prints tokens, secrets or URLs. Run after loading .env."""
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from youtube_mcp.config import load_config

cfg = load_config()
print("mode:", cfg.provider_mode, "| token file exists:", cfg.token_path.exists())
cs = cfg.client_secret_path
print("client secret file exists:", bool(cs and cs.exists()))
tok = json.loads(cfg.token_path.read_text())
print("scopes:", tok.get("scope"))
print("has refresh_token:", bool(tok.get("refresh_token")))
print("access token seconds left:", int(float(tok.get("expires_at", 0)) - time.time()))
raw = json.loads(cs.read_text())
client = raw.get("installed") or raw.get("web") or {}
print("client type:", "installed(Desktop)" if "installed" in raw else "web (WRONG: need Desktop app)")


def call(req):
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"{}")
        except ValueError:
            return e.code, {}


data = urllib.parse.urlencode({"grant_type": "refresh_token", "refresh_token": tok.get("refresh_token", ""),
                               "client_id": client.get("client_id", ""),
                               "client_secret": client.get("client_secret", "")}).encode()
st, body = call(urllib.request.Request(client.get("token_uri", "https://oauth2.googleapis.com/token"), data=data))
print("REFRESH ->", st, body.get("error", "ok"), body.get("error_description", ""))
access = body.get("access_token") or tok.get("access_token")
st, body = call(urllib.request.Request(
    "https://www.googleapis.com/youtube/v3/channels?part=id&mine=true",
    headers={"Authorization": f"Bearer {access}"}))
reason = (body.get("error", {}).get("errors") or [{}])[0].get("reason", "")
print("channels.mine ->", st, reason, "| channels found:", len(body.get("items", [])))
