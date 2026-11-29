"""Manual test console for the YouTube Intelligence MCP server (Stage 3/4 demo aid).

A small local web page that calls the SAME ``App.dispatch`` the MCP server uses, so what you click
here is exactly what an AI client would get. It adds no new behaviour and no new dependency
(standard library only).

    python scripts/web_console.py                 # fixture mode, http://127.0.0.1:8765
    YOUTUBE_PROVIDER_MODE=live YOUTUBE_API_KEY=... python scripts/web_console.py

Safety (NFR-3, NFR-7, SAF-3):
* binds to 127.0.0.1 only and rejects foreign Host headers (DNS-rebinding guard);
* every POST needs a random per-run session token that only the served page knows;
* secrets are never sent to the browser; only the mode and quota numbers are shown;
* creating a playlist needs the human to press the confirm button, which is the consent the
  server demands (ADR-0008). The browser cannot confirm on its own.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from youtube_mcp.app import App, build_app
from youtube_mcp.tools import TOOLS

MAX_BODY = 64 * 1024
SESSION_TOKEN = secrets.token_urlsafe(24)

VERIFY_COMMANDS: dict[str, list[str]] = {
    "pytest": [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"],
    "ruff": [sys.executable, "-m", "ruff", "check", "src/", "tests/", "scripts/"],
    "skills": [sys.executable, "scripts/validate_skills.py"],
    "brain": [sys.executable, "scripts/validate_brain.py"],
    "adrs": [sys.executable, "scripts/validate_adrs.py"],
    "local-check": [sys.executable, "scripts/local_check.py"],
}

_lock = threading.Lock()  # App/SQLite is used from one request at a time
APP: App | None = None


def get_app() -> App:
    global APP
    if APP is None:
        APP = build_app()
    return APP


def tool_catalogue() -> list[dict[str, Any]]:
    return [
        {
            "name": spec.name,
            "description": spec.description,
            "read_only": spec.read_only,
            "schema": spec.input_schema,
        }
        for spec in TOOLS.values()
    ]


def status() -> dict[str, Any]:
    app = get_app()
    return {
        "mode": app.config.provider_mode,
        "has_api_key": bool(app.config.api_key),
        "has_token": app.config.token_path.exists(),
        "quota": app.dispatch("resource_quota", {}),
    }


def call(name: str, arguments: dict[str, Any], user_confirmed: bool) -> dict[str, Any]:
    """Run one tool. ``user_confirmed`` is True only when the human pressed the confirm button."""
    app = get_app()
    if name in ("resource_video", "resource_channel", "resource_quota"):
        return app.dispatch(name, arguments)
    if name not in TOOLS:
        return {"ok": False, "error": {"code": "INVALID_PARAMETER", "message": "Unknown tool"}}
    consent = (lambda _prompt: True) if user_confirmed else (lambda _prompt: False)
    if name != "confirm_create_playlist":
        consent = None  # type: ignore[assignment]
    return app.dispatch(name, arguments, consent=consent)


def run_verify(key: str) -> dict[str, Any]:
    cmd = VERIFY_COMMANDS.get(key)
    if cmd is None:
        return {"key": key, "code": 2, "status": "FAIL", "output": "unknown check"}
    env = dict(os.environ, YOUTUBE_PROVIDER_MODE="fixture")
    try:
        proc = subprocess.run(
            cmd, cwd=ROOT, capture_output=True, text=True, timeout=600, env=env, check=False
        )
        out = (proc.stdout + proc.stderr).strip()
        result = "PASS" if proc.returncode == 0 else "FAIL"
        if key == "local-check" and result == "PASS":
            summary = re.search(r"^Step 5 - Overall: (PASS|INCOMPLETE)$", proc.stdout, re.MULTILINE)
            result = summary[1] if summary else "FAIL"
        return {"key": key, "code": proc.returncode, "status": result, "output": out[-6000:]}
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"key": key, "code": 1, "status": "FAIL", "output": f"{type(exc).__name__}: {exc}"}


HOST_RE = re.compile(r"^(127\.0\.0\.1|localhost)(:\d+)?$")


class Handler(BaseHTTPRequestHandler):
    server_version = "YtMcpConsole/1.0"

    def log_message(self, fmt: str, *args: Any) -> None:  # keep terminal quiet, no payloads
        sys.stderr.write("console: " + (fmt % args).split(" HTTP")[0] + "\n")

    # -- helpers
    def _host_ok(self) -> bool:
        return bool(HOST_RE.match(self.headers.get("Host", "")))

    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code: int, payload: Any) -> None:
        self._send(code, json.dumps(payload, ensure_ascii=False).encode(), "application/json")

    # -- routes
    def do_GET(self) -> None:
        if not self._host_ok():
            return self._json(403, {"error": "bad host"})
        if self.path == "/":
            page = PAGE.replace("__TOKEN__", SESSION_TOKEN)
            return self._send(200, page.encode(), "text/html; charset=utf-8")
        if self.path == "/api/tools":
            return self._json(200, tool_catalogue())
        if self.path == "/api/status":
            with _lock:
                return self._json(200, status())
        self._json(404, {"error": "not found"})

    def do_POST(self) -> None:
        if not self._host_ok():
            return self._json(403, {"error": "bad host"})
        if self.headers.get("X-Session-Token") != SESSION_TOKEN:
            return self._json(403, {"error": "bad session token"})
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 <= length <= MAX_BODY:
                return self._json(413, {"error": "body too large"})
            body = json.loads(self.rfile.read(length) or b"{}")
        except (ValueError, OSError):
            return self._json(400, {"error": "invalid JSON"})
        if self.path == "/api/call":
            name = body.get("name")
            args = body.get("arguments") or {}
            if not isinstance(name, str) or not isinstance(args, dict):
                return self._json(400, {"error": "name and arguments required"})
            with _lock:
                result = call(name, args, body.get("user_confirmed") is True)
                result["_status"] = status()
            return self._json(200, result)
        if self.path == "/api/verify":
            return self._json(200, run_verify(str(body.get("key", ""))))
        self._json(404, {"error": "not found"})


def main() -> int:
    parser = argparse.ArgumentParser(description="Local manual-test console")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    with _lock:
        info = status()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"Console: http://127.0.0.1:{args.port}   provider mode: {info['mode']}", file=sys.stderr)
    if info["mode"] == "live" and not info["has_api_key"]:
        print("WARNING: live mode but YOUTUBE_API_KEY is not set.", file=sys.stderr)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        if APP is not None:
            APP.close()
    return 0


PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>YouTube MCP Test Console</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
:root{--bg:#f7f7f8;--card:#fff;--fg:#1c1c1e;--mute:#6b6b70;--line:#dcdce0;--ok:#157f3b;--bad:#b3261e;--acc:#2457d6}
@media(prefers-color-scheme:dark){:root{--bg:#141416;--card:#1e1e21;--fg:#ececee;--mute:#9a9aa1;--line:#34343a;--ok:#4cc38a;--bad:#f2766d;--acc:#7da2ff}}
*{box-sizing:border-box}body{margin:0;font:14px/1.45 system-ui,sans-serif;background:var(--bg);color:var(--fg)}
header{display:flex;gap:16px;align-items:center;flex-wrap:wrap;padding:12px 20px;border-bottom:1px solid var(--line);background:var(--card)}
h1{font-size:16px;margin:0}.pill{padding:2px 10px;border-radius:99px;border:1px solid var(--line);font-size:12px}
.live{border-color:var(--bad);color:var(--bad)}.fix{border-color:var(--ok);color:var(--ok)}
main{display:grid;grid-template-columns:230px 1fr;min-height:calc(100vh - 54px)}
nav{border-right:1px solid var(--line);padding:12px;background:var(--card)}
nav button{display:block;width:100%;text-align:left;margin:2px 0;padding:7px 10px;border:0;border-radius:6px;background:none;color:var(--fg);cursor:pointer;font:inherit}
nav button.on{background:var(--acc);color:#fff}nav h4{margin:14px 6px 4px;font-size:11px;color:var(--mute);text-transform:uppercase}
section{padding:18px 22px;max-width:1100px}.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px;margin-bottom:14px}
label{display:block;margin:8px 0 2px;font-weight:600}label small{font-weight:400;color:var(--mute)}
input,select,textarea{width:100%;padding:7px;border:1px solid var(--line);border-radius:6px;background:var(--bg);color:var(--fg);font:inherit}
button.go{margin-top:12px;padding:8px 16px;border:0;border-radius:6px;background:var(--acc);color:#fff;cursor:pointer;font:inherit}
button.warn{background:var(--bad)}button:disabled{opacity:.5}
pre{background:var(--bg);border:1px solid var(--line);border-radius:6px;padding:10px;overflow:auto;max-height:340px;white-space:pre-wrap;word-break:break-word;font-size:12px}
table{border-collapse:collapse;width:100%}td,th{border:1px solid var(--line);padding:5px 8px;text-align:left;vertical-align:top}
.ok{color:var(--ok);font-weight:700}.bad{color:var(--bad);font-weight:700}.mute{color:var(--mute)}
.bar{height:8px;background:var(--line);border-radius:5px;overflow:hidden;width:220px;display:inline-block;vertical-align:middle}.bar i{display:block;height:100%;background:var(--acc)}
.banner{border:2px solid var(--bad);border-radius:8px;padding:10px;margin:10px 0}
</style></head><body>
<header><h1>YouTube MCP Test Console</h1><span id="mode" class="pill">…</span>
<span>Quota <span class="bar"><i id="qbar" style="width:0"></i></span> <span id="qtxt" class="mute"></span></span>
<span id="auth" class="mute"></span></header>
<main><nav id="nav"></nav><section id="view"></section></main>
<script>
const TOKEN="__TOKEN__";let TOOLS=[],ST=null,LAST=null;
const $=s=>document.querySelector(s),esc=s=>String(s).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
async function api(path,body){const r=await fetch(path,body?{method:"POST",headers:{"Content-Type":"application/json","X-Session-Token":TOKEN},body:JSON.stringify(body)}:{});return r.json()}
function paint(st){ST=st;const live=st.mode==="live";$("#mode").textContent=st.mode.toUpperCase()+" provider";$("#mode").className="pill "+(live?"live":"fix");
 const q=(st.quota.data||{});const lim=q.daily_limit??10000,used=q.units_committed??0;
 $("#qbar").style.width=Math.min(100,100*used/lim)+"%";$("#qtxt").textContent=(q.units_remaining??lim-used)+" / "+lim+" units left";
 $("#auth").textContent=(live?"API key: "+(st.has_api_key?"set":"MISSING")+" · ":"")+"sign-in token: "+(st.has_token?"present":"none")}
function nav(){const n=$("#nav");n.innerHTML="<h4>Tools</h4>";TOOLS.forEach(t=>{const b=document.createElement("button");b.textContent=t.name+(t.read_only?"":" ✎");b.onclick=()=>show(t.name,b);n.append(b)});
 n.insertAdjacentHTML("beforeend","<h4>Guided</h4>");[["flow","Playlist flow (FR-5)"],["res","Resources"],["verify","Verify implementation"]].forEach(([k,l])=>{const b=document.createElement("button");b.textContent=l;b.onclick=()=>show(k,b);n.append(b)})}
function mark(b){document.querySelectorAll("nav button").forEach(x=>x.classList.remove("on"));b&&b.classList.add("on")}
const SAMPLES={video:"pybasics001",channel:"@pythoncourses",topic:"python basics",language:"en"};
function field(k,p,req){const id="f_"+k;let h=`<label>${k}${req?"":" <small>(optional)</small>"} <small>${esc(p.description||"")}</small></label>`;
 if(p.type==="boolean")h+=`<select id="${id}"><option value="">(default)</option><option>true</option><option>false</option></select>`;
 else{const v=SAMPLES[k]??"";h+=`<input id="${id}" data-t="${p.type}" value="${p.type==="integer"?"":esc(v)}" placeholder="${p.type==="integer"?(p.minimum??"")+" – "+(p.maximum??""):""}">`}return h}
function collect(t){const a={};for(const[k,p]of Object.entries(t.schema.properties||{})){const el=$("#f_"+k);if(!el||el.value==="")continue;a[k]=p.type==="integer"?Number(el.value):p.type==="boolean"?el.value==="true":el.value}return a}
function show(name,btn){mark(btn);LAST=null;if(name==="flow")return flow();if(name==="res")return res();if(name==="verify")return verify();
 const t=TOOLS.find(x=>x.name===name);const req=t.schema.required||[];
 const isConfirmation=t.name==="confirm_create_playlist";
 const description=isConfirmation
  ?"Review the proposed tracklist first. Enter the proposal ID and token from that proposal, then approve the confirmation dialog to create a private playlist."
  :t.description;
 $("#view").innerHTML=`<div class="card"><h3>${t.name} ${t.read_only?"":"<span class='bad'>WRITES to YouTube</span>"}</h3><p class="mute">${esc(description)}</p>`+
 Object.entries(t.schema.properties||{}).map(([k,p])=>field(k,p,req.includes(k))).join("")+
 `<button class="go${isConfirmation?" warn":""}" id="run">${isConfirmation?"Confirm creation":"Run"}</button></div><div id="out"></div>`;
 $("#run").onclick=async()=>{
  const args=collect(t);
  const request={name:t.name,arguments:args};
  if(isConfirmation&&args.proposal_id&&args.confirmation_token){
   if(!window.confirm(`Create the private playlist for proposal ${args.proposal_id}?`))return;
   request.user_confirmed=true;
  }
  out(await api("/api/call",request));
 }}
function out(r,into="#out"){if(r._status){paint(r._status);delete r._status}
 let h=r.ok?`<span class="ok">OK</span> · units consumed: <b>${r.quota?.units_consumed}</b> · cache hit: ${r.quota?.cache_hit} · remaining: ${r.quota?.remaining_today}`:`<span class="bad">ERROR ${esc(r.error?.code||"")}</span> — ${esc(r.error?.message||"")} <span class="mute">retryable: ${r.error?.retryable} · hint: ${esc(r.error?.hint||"")}</span>`;
 h+=r.markdown?`<h4>Markdown the AI client sees</h4><pre>${esc(r.markdown)}</pre>`:"";
 h+=`<details><summary>Raw JSON envelope</summary><pre>${esc(JSON.stringify(r,null,2))}</pre></details>`;$(into).innerHTML=`<div class="card">${h}</div>`}
function res(){$("#view").innerHTML=`<div class="card"><h3>MCP resources</h3><label>youtube://video/{id}</label><input id="rv" value="pybasics001"><button class="go" id="b1">Read</button>
<label>youtube://channel/{id}</label><input id="rc" placeholder="UC… (24 chars)"><button class="go" id="b2">Read</button><br><button class="go" id="b3">Read quota://status</button></div><div id="out"></div>`;
 $("#b1").onclick=async()=>out(await api("/api/call",{name:"resource_video",arguments:{id:$("#rv").value}}));
 $("#b2").onclick=async()=>out(await api("/api/call",{name:"resource_channel",arguments:{id:$("#rc").value}}));
 $("#b3").onclick=async()=>out(await api("/api/call",{name:"resource_quota",arguments:{}}))}
let PROP=null;
function flow(){PROP=null;$("#view").innerHTML=`<div class="card"><h3>FR-5 two-step playlist flow</h3><p class="mute">Step 1 proposes (no write). Step 2 only runs after YOU press the confirm button.</p>
<label>topic</label><input id="p_topic" value="python basics"><label>max_total_minutes</label><input id="p_tot" value="60"><label>max_video_minutes</label><input id="p_vid" value="20"><label>language</label><input id="p_lang" value="en">
<label>seed_video <small>(optional)</small></label><input id="p_seed"><button class="go" id="prop">1 · Propose playlist</button></div><div id="out"></div><div id="step2"></div>`;
 $("#prop").onclick=async()=>{const a={topic:$("#p_topic").value,max_total_minutes:+$("#p_tot").value,max_video_minutes:+$("#p_vid").value,language:$("#p_lang").value};if($("#p_seed").value)a.seed_video=$("#p_seed").value;
  const r=await api("/api/call",{name:"propose_playlist",arguments:a});const d=r.ok?r.data:null;out(r);$("#step2").innerHTML="";
  if(d){PROP=d;$("#step2").innerHTML=`<div class="banner"><b>Step 2 — this WRITES a private playlist to the account (${d.creation_cost_units} quota units).</b><br>Proposal ${esc(d.proposal_id)} · ${d.tracklist.length} videos · ${esc(d.total_duration)}<br>
  <button class="go warn" id="conf">I confirm — create the playlist</button> <button class="go" id="replay" disabled>Replay same token (must fail)</button></div><div id="out2"></div>`;
  $("#conf").onclick=async()=>{const r2=await api("/api/call",{name:"confirm_create_playlist",arguments:{proposal_id:d.proposal_id,confirmation_token:d.confirmation_token},user_confirmed:true});out(r2,"#out2");$("#replay").disabled=false;$("#conf").disabled=true;
   if(r2.ok)$("#out2").insertAdjacentHTML("beforeend",`<p>Open: <a href="${esc(r2.data.playlist_url)}" target="_blank" rel="noopener noreferrer">${esc(r2.data.playlist_url)}</a></p>`)};
  $("#replay").onclick=async()=>{const r3=await api("/api/call",{name:"confirm_create_playlist",arguments:{proposal_id:d.proposal_id,confirmation_token:d.confirmation_token},user_confirmed:true});out(r3,"#out2")}}}}
const CHECKS=[["pytest","pytest (fixture mode)"],["ruff","ruff check"],["skills","validate SKILL.md"],["brain","validate brain"],["adrs","validate ADRs"],["local-check","local-check (build, tests, server and fetch)"]];
function verify(){$("#view").innerHTML=`<div class="card"><h3>Is it implemented? Run the evidence</h3><p class="mute">Runs on this machine. Paste real output into docs/testing/test-plan.md section 7.</p>
<table id="vt">${CHECKS.map(([k,l])=>`<tr><td>${l}</td><td id="s_${k}" class="mute">not run</td><td><button class="go" onclick="runv('${k}')">Run</button></td></tr>`).join("")}</table>
<button class="go" onclick="runAll()">Run all</button></div><pre id="vout">Output appears here.</pre>`}
async function runv(k){
 const c=$("#s_"+k);c.textContent="running…";c.className="mute";
 const r=await api("/api/verify",{key:k});
 c.textContent=r.status;c.className=r.status==="PASS"?"ok":r.status==="FAIL"?"bad":"mute";
 $("#vout").textContent="$ "+k+"\n"+r.output;
}
async function runAll(){for(const[k]of CHECKS)await runv(k)}
(async()=>{TOOLS=await api("/api/tools");nav();paint(await api("/api/status"));show("flow",$("#nav").lastChild.previousSibling.previousSibling)})();
</script></body></html>
"""

if __name__ == "__main__":
    sys.exit(main())
