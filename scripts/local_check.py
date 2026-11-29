"""local-check driver (SK-4), version 1.0: build, test, start server, fetch, report.

1. Build: ``pip install -e ".[dev]"``.
2. Tests: ``pytest -q`` in fixture mode (no network, no quota).
3. Server: start ``python -m youtube_mcp.server`` over stdio in fixture mode and confirm it stays
   up for a few seconds.
4. Fetch: open a real MCP session over stdio (initialize, then tools/call) and invoke the
   read-only tool ``get_video_details`` on a fixture video; check that a sanitised payload comes
   back.
5. Report: a table with PASS, FAIL or SKIP per step and an overall line. A SKIP is never reported
   as PASS, and the overall result is INCOMPLETE while any step is skipped.

The check never reads credentials and never calls the live YouTube API.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import threading
from collections.abc import Callable
from dataclasses import dataclass

PASS = "PASS"
FAIL = "FAIL"
SKIP = "SKIP"
SERVER_MODULE = "youtube_mcp.server"
SERVER_START_SECONDS = 3
FETCH_TIMEOUT_SECONDS = 30
SERVER_SHUTDOWN_SECONDS = 5
FETCH_VIDEO_ID = "pybasics001"  # a synthetic video in tests/fixtures
PROTOCOL_VERSION = "2024-11-05"


@dataclass(frozen=True)
class StepResult:
    number: int
    name: str
    status: str
    detail: str


def _tail(text: str, lines: int = 3) -> str:
    parts = [line for line in text.strip().splitlines() if line.strip()]
    return " | ".join(parts[-lines:]) if parts else ""


def _run(cmd: list[str], extra_env: dict[str, str] | None = None) -> tuple[int, str]:
    env = dict(os.environ)
    if extra_env:
        env.update(extra_env)
    try:
        proc = subprocess.run(
            cmd, capture_output=True, text=True, env=env, timeout=900, check=False
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 1, f"{type(exc).__name__}: {exc}"
    return proc.returncode, proc.stdout + proc.stderr


def step_build() -> StepResult:
    code, out = _run([sys.executable, "-m", "pip", "install", "-e", ".[dev]"])
    status = PASS if code == 0 else FAIL
    return StepResult(1, "Build project", status, _tail(out))


def step_tests() -> StepResult:
    code, out = _run(
        [sys.executable, "-m", "pytest", "-q"], {"YOUTUBE_PROVIDER_MODE": "fixture"}
    )
    status = PASS if code == 0 else FAIL
    return StepResult(2, "Run automated tests", status, _tail(out))


def _server_module_exists() -> bool:
    try:
        return importlib.util.find_spec(SERVER_MODULE) is not None
    except ModuleNotFoundError:
        return False


def _fixture_env(home: str) -> dict[str, str]:
    """Environment for a server that is offline, credential-free and uses a throw-away state dir."""
    env = dict(os.environ)
    env.update(
        {
            "YOUTUBE_PROVIDER_MODE": "fixture",
            "YOUTUBE_MCP_HOME": home,
            "PYTHONUNBUFFERED": "1",
        }
    )
    for name in ("YOUTUBE_API_KEY", "YOUTUBE_CLIENT_SECRET_PATH", "YOUTUBE_TOKEN_PATH"):
        env.pop(name, None)
    return env


def _stop_server(proc: subprocess.Popen[str]) -> None:
    """Close stdio and let the server release its state before removing the temp directory."""
    try:
        proc.communicate(timeout=SERVER_SHUTDOWN_SECONDS)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.communicate()


def step_server() -> StepResult:
    name = "Start local MCP server"
    if not _server_module_exists():
        return StepResult(3, name, SKIP, f"{SERVER_MODULE} not found")
    with tempfile.TemporaryDirectory() as home:
        try:
            proc = subprocess.Popen(
                [sys.executable, "-m", SERVER_MODULE],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                env=_fixture_env(home),
            )
        except OSError as exc:
            return StepResult(3, name, FAIL, f"could not start: {exc}")
        try:
            proc.wait(timeout=SERVER_START_SECONDS)
        except subprocess.TimeoutExpired:
            _stop_server(proc)
            return StepResult(3, name, PASS, f"server stayed up for {SERVER_START_SECONDS}s")
        _, err = proc.communicate()
        return StepResult(3, name, FAIL, f"exited early with code {proc.returncode}: {_tail(err)}")


def _read_response(proc: subprocess.Popen[str], request_id: int) -> dict[str, object]:
    """Read newline-delimited JSON-RPC messages until the response with ``request_id``."""
    assert proc.stdout is not None
    while True:
        line = proc.stdout.readline()
        if not line:
            raise RuntimeError("server closed the connection")
        try:
            message = json.loads(line)
        except ValueError:
            continue
        if isinstance(message, dict) and message.get("id") == request_id:
            return message


def _send(proc: subprocess.Popen[str], message: dict[str, object]) -> None:
    assert proc.stdin is not None
    proc.stdin.write(json.dumps(message) + "\n")
    proc.stdin.flush()


def call_tool_over_mcp(
    command: list[str],
    env: dict[str, str],
    tool: str,
    arguments: dict[str, object],
    timeout: float = FETCH_TIMEOUT_SECONDS,
) -> dict[str, object]:
    """Run one MCP session (initialize, tools/call) against a stdio server and return the result."""
    proc = subprocess.Popen(
        command,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        env=env,
    )
    watchdog = threading.Timer(timeout, proc.kill)
    watchdog.start()
    try:
        _send(
            proc,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": PROTOCOL_VERSION,
                    "capabilities": {},
                    "clientInfo": {"name": "local-check", "version": "1.0.0"},
                },
            },
        )
        _read_response(proc, 1)
        _send(proc, {"jsonrpc": "2.0", "method": "notifications/initialized"})
        _send(
            proc,
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {"name": tool, "arguments": arguments},
            },
        )
        response = _read_response(proc, 2)
    finally:
        watchdog.cancel()
        _stop_server(proc)
    if "error" in response:
        raise RuntimeError(f"protocol error: {response['error']}")
    result = response.get("result")
    if not isinstance(result, dict):
        raise TypeError("tools/call returned no result")
    return result


def step_fetch(
    command: list[str] | None = None, timeout: float = FETCH_TIMEOUT_SECONDS
) -> StepResult:
    name = "Invoke one read-only fetch tool"
    if command is None and not _server_module_exists():
        return StepResult(4, name, SKIP, f"{SERVER_MODULE} not found")
    argv = command or [sys.executable, "-m", SERVER_MODULE]
    with tempfile.TemporaryDirectory() as home:
        try:
            result = call_tool_over_mcp(
                argv, _fixture_env(home), "get_video_details", {"video": FETCH_VIDEO_ID}, timeout
            )
            content = result["content"]
            envelope = json.loads(content[0]["text"])  # type: ignore[index]
        except (OSError, RuntimeError, ValueError, KeyError, IndexError, TypeError) as exc:
            return StepResult(4, name, FAIL, f"{type(exc).__name__}: {exc}")
    data = envelope.get("data", {}) if isinstance(envelope, dict) else {}
    if not (isinstance(envelope, dict) and envelope.get("ok") is True):
        return StepResult(4, name, FAIL, f"tool returned an error: {_tail(json.dumps(envelope))}")
    if data.get("video_id") != FETCH_VIDEO_ID or not data.get("title"):
        return StepResult(4, name, FAIL, "payload is missing the expected video fields")
    if "untrusted_fields" not in envelope:
        return StepResult(4, name, FAIL, "payload is missing the untrusted_fields marker")
    return StepResult(4, name, PASS, "get_video_details returned a sanitised payload")


def skipped(number: int, name: str, why: str) -> Callable[[], StepResult]:
    return lambda: StepResult(number, name, SKIP, why)


def build_steps(args: argparse.Namespace) -> list[Callable[[], StepResult]]:
    build = step_build
    tests = step_tests
    if args.skip_build:
        build = skipped(1, "Build project", "skipped by --skip-build")
    if args.skip_tests:
        tests = skipped(2, "Run automated tests", "skipped by --skip-tests")
    return [build, tests, step_server, step_fetch]


def overall(results: list[StepResult]) -> str:
    if any(r.status == FAIL for r in results):
        return FAIL
    if any(r.status == SKIP for r in results):
        return "INCOMPLETE"
    return PASS


def render_table(results: list[StepResult]) -> str:
    header = ("#", "Step", "Result", "Detail")
    rows = [(str(r.number), r.name, r.status, r.detail) for r in results]
    widths = [max(len(row[i]) for row in [header, *rows]) for i in range(3)]
    lines = []
    for row in [header, *rows]:
        cells = [row[i].ljust(widths[i]) for i in range(3)]
        lines.append(" | ".join(cells) + " | " + row[3])
    lines.insert(1, "-+-".join("-" * w for w in widths) + "-+-" + "-" * 6)
    lines.append(f"Step 5 - Overall: {overall(results)}")
    return "\n".join(lines)


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="local-check: verify this machine (SK-4)")
    parser.add_argument("--skip-build", action="store_true", help="skip pip install step")
    parser.add_argument("--skip-tests", action="store_true", help="skip pytest step")
    return parser.parse_args(argv)


def main(
    argv: list[str] | None = None,
    steps: list[Callable[[], StepResult]] | None = None,
) -> int:
    args = parse_args(argv)
    runners = steps if steps is not None else build_steps(args)
    results: list[StepResult] = []
    for index, runner in enumerate(runners, start=1):
        try:
            results.append(runner())
        # A crashing step must be reported as FAIL instead of aborting the whole report.
        except Exception as exc:  # noqa: BLE001
            detail = f"{type(exc).__name__}: {exc}"
            results.append(StepResult(index, f"Step {index}", FAIL, detail))
    print(render_table(results))
    return 1 if overall(results) == FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
