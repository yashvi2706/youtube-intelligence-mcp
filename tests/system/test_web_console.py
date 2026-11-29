"""Regression coverage for browser console playlist consent."""

import importlib.util
import json
from http.client import HTTPConnection
from pathlib import Path
from subprocess import CompletedProcess
from sys import executable
from threading import Thread

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "web_console.py"
SPEC = importlib.util.spec_from_file_location("web_console_for_test", SCRIPT)
web_console = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(web_console)


def test_console_playlist_creation_requires_boolean_approval(app, monkeypatch):
    monkeypatch.setattr(web_console, "APP", app)
    proposal = app.dispatch("propose_playlist", {
        "topic": "python tutorial", "max_total_minutes": 120,
        "max_video_minutes": 20, "language": "en",
    })["data"]
    call = {
        "name": "confirm_create_playlist",
        "arguments": {key: proposal[key] for key in ("proposal_id", "confirmation_token")},
    }
    headers = {"Content-Type": "application/json", "X-Session-Token": web_console.SESSION_TOKEN}

    with web_console.ThreadingHTTPServer(("127.0.0.1", 0), web_console.Handler) as server:
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        connection = HTTPConnection("127.0.0.1", server.server_port, timeout=5)
        try:
            def send(payload):
                connection.request("POST", "/api/call", json.dumps(payload), headers)
                response = connection.getresponse()
                assert response.status == 200
                return json.load(response)

            for payload in (call, {**call, "user_confirmed": "false"}):
                assert send(payload)["error"]["code"] == "CONFIRMATION_REQUIRED"
            assert not app.inner.created_playlists
            result = send({**call, "user_confirmed": True})
            assert result["ok"] is True
            assert result["data"]["privacy"] == "private"
        finally:
            connection.close()
            server.shutdown()
            worker.join()


@pytest.mark.parametrize(
    ("driver_status", "returncode", "expected_status"),
    [("PASS", 0, "PASS"), ("INCOMPLETE", 0, "INCOMPLETE"), ("FAIL", 1, "FAIL")],
)
def test_console_reports_full_local_check(monkeypatch, driver_status, returncode, expected_status):
    def run(command, *, env, **kwargs):
        assert command == [executable, "scripts/local_check.py"]
        assert env["YOUTUBE_PROVIDER_MODE"] == "fixture"
        return CompletedProcess(command, returncode, f"Step 5 - Overall: {driver_status}\n", "")

    monkeypatch.setattr(web_console.subprocess, "run", run)
    assert web_console.run_verify("local-check")["status"] == expected_status
