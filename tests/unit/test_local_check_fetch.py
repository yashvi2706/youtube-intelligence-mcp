"""SK-4 / TQ-7: local-check step 4 speaks real MCP JSON-RPC to a stdio server.

A tiny fake server script stands in for ``youtube_mcp.server`` so the client logic is tested
without the SDK, a network or pip.
"""

import importlib.util
import json
import pathlib
import sys

SCRIPT = pathlib.Path(__file__).resolve().parents[2] / "scripts" / "local_check.py"
_spec = importlib.util.spec_from_file_location("local_check_fetch_under_test", SCRIPT)
local_check = importlib.util.module_from_spec(_spec)
sys.modules["local_check_fetch_under_test"] = local_check
_spec.loader.exec_module(local_check)

FAKE_SERVER = r'''
import json, pathlib, sys
MODE = sys.argv[1]
GOOD = {"ok": True, "data": {"video_id": "pybasics001", "title": "Python"},
        "untrusted_fields": ["title"]}
for line in sys.stdin:
    msg = json.loads(line)
    if msg.get("method") == "initialize":
        reply = {"jsonrpc": "2.0", "id": msg["id"], "result": {
            "protocolVersion": "2024-11-05", "capabilities": {},
            "serverInfo": {"name": "fake", "version": "0"}}}
        print(json.dumps(reply), flush=True)
    elif msg.get("method") == "tools/call":
        if MODE == "die":
            sys.exit(3)
        if MODE == "protocol_error":
            print(json.dumps({"jsonrpc": "2.0", "id": msg["id"],
                              "error": {"code": -32601, "message": "nope"}}), flush=True)
            continue
        envelope = GOOD
        if MODE == "tool_error":
            envelope = {"ok": False, "error": {"code": "INVALID_VIDEO_ID", "message": "m",
                                               "retryable": False, "hint": "h"}}
        elif MODE == "bad_payload":
            envelope = {"ok": True, "data": {"video_id": "other"}, "untrusted_fields": []}
        elif MODE == "no_marker":
            envelope = {"ok": True, "data": {"video_id": "pybasics001", "title": "t"}}
        print("noise that is not json", flush=True)
        print(json.dumps({"jsonrpc": "2.0", "id": msg["id"], "result": {
            "content": [{"type": "text", "text": json.dumps(envelope)}]}}), flush=True)
if len(sys.argv) > 2:
    pathlib.Path(sys.argv[2]).write_text("closed", encoding="utf-8")
'''


def fake(tmp_path, mode):
    script = tmp_path / "fake_server.py"
    script.write_text(FAKE_SERVER, encoding="utf-8")
    return [sys.executable, str(script), mode]


def test_fetch_passes_against_a_well_behaved_server(tmp_path):
    marker = tmp_path / "shutdown.txt"
    result = local_check.step_fetch(command=[*fake(tmp_path, "ok"), str(marker)], timeout=20)
    assert result.status == local_check.PASS and result.number == 4
    assert marker.read_text(encoding="utf-8") == "closed"


def test_fetch_fails_when_the_tool_returns_an_error(tmp_path):
    result = local_check.step_fetch(command=fake(tmp_path, "tool_error"), timeout=20)
    assert result.status == local_check.FAIL and "error" in result.detail


def test_fetch_fails_on_a_protocol_error(tmp_path):
    result = local_check.step_fetch(command=fake(tmp_path, "protocol_error"), timeout=20)
    assert result.status == local_check.FAIL


def test_fetch_fails_when_the_server_dies(tmp_path):
    result = local_check.step_fetch(command=fake(tmp_path, "die"), timeout=20)
    assert result.status == local_check.FAIL


def test_fetch_fails_on_the_wrong_payload(tmp_path):
    bad = local_check.step_fetch(command=fake(tmp_path, "bad_payload"), timeout=20)
    missing = local_check.step_fetch(command=fake(tmp_path, "no_marker"), timeout=20)
    assert bad.status == local_check.FAIL and missing.status == local_check.FAIL


def test_fetch_fails_when_the_command_does_not_exist():
    result = local_check.step_fetch(command=["/definitely/not/a/program"], timeout=5)
    assert result.status == local_check.FAIL


def test_fixture_env_is_offline_and_credential_free(monkeypatch):
    monkeypatch.setenv("YOUTUBE_API_KEY", "should-not-leak")
    monkeypatch.setenv("YOUTUBE_TOKEN_PATH", "/tmp/x")
    env = local_check._fixture_env("/tmp/home")
    assert env["YOUTUBE_PROVIDER_MODE"] == "fixture"
    assert "YOUTUBE_API_KEY" not in env and "YOUTUBE_TOKEN_PATH" not in env
    assert env["YOUTUBE_MCP_HOME"] == "/tmp/home"


def test_the_fixture_video_exists_in_the_fixtures():
    path = SCRIPT.parents[1] / "tests" / "fixtures" / "videos.json"
    videos = json.loads(path.read_text(encoding="utf-8"))
    assert local_check.FETCH_VIDEO_ID in {v["video_id"] for v in videos}
