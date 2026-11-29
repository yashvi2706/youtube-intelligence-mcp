"""SEC-1 to SEC-5 and NFR-3/4/7/9: least privilege, secrets, fuzzing, prompt injection, privacy."""

import json
import os
import re
from pathlib import Path

import pytest

from youtube_mcp.config import load_config
from youtube_mcp.errors import ERROR_CODES
from youtube_mcp.tools import TOOLS

REPO = Path(__file__).resolve().parents[2]
SEED = "pybasics001"
HOSTILE_TOPIC = "python machine learning neural networks tutorial"
PROPOSE = {"topic": HOSTILE_TOPIC, "max_total_minutes": 600, "max_video_minutes": 25,
           "language": "en"}
WRITES = {"create_playlist", "add_playlist_item"}


def strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for k, v in value.items():
            yield from strings(k)
            yield from strings(v)
    elif isinstance(value, list):
        for item in value:
            yield from strings(item)


# ---- SEC-1: scopes and credential storage ----
READ_ONLY_CALLS = [
    ("get_video_details", {"video": SEED}),
    ("find_similar_videos", {"video": SEED}),
    ("find_similar_channels", {"channel": "@codecraftpython"}),
    ("recommend_videos", {}),
    ("analyze_engagement", {}),
    ("propose_playlist", {"topic": "python tutorial", "max_total_minutes": 60,
                          "max_video_minutes": 20, "language": "en"}),
]


@pytest.mark.parametrize(("tool", "args"), READ_ONLY_CALLS)
def test_read_only_tools_work_without_write_access_and_never_write(make_app, tool, args):
    app = make_app(write_scope=False)
    assert app.dispatch(tool, args)["ok"] is True
    assert not WRITES & set(app.inner.calls)


def test_default_credential_paths_are_outside_the_repository():
    config = load_config({})
    for path in (config.token_path, config.signing_key_path, config.state_db_path):
        assert REPO not in path.resolve().parents


@pytest.mark.skipif(os.name != "posix", reason="POSIX permission bits")
def test_state_files_are_owner_only(app):
    mode = lambda p: oct(Path(p).stat().st_mode & 0o777)
    assert mode(app.config.state_db_path) == "0o600"
    assert mode(app.config.signing_key_path) == "0o600"
    assert mode(app.config.home) == "0o700"


# ---- SEC-2: no secrets in the repository ----
SECRET_PATTERNS = [
    re.compile(r"AIza[0-9A-Za-z_-]{35}"),  # Google API key
    re.compile(r"ya29\.[0-9A-Za-z_-]{20,}"),  # Google OAuth access token
    re.compile(r"1//[0-9A-Za-z_-]{30,}"),  # Google refresh token
    re.compile(r"-----BEGIN (RSA |EC )?PRIVATE KEY-----"),
    re.compile(r'"client_secret"\s*:\s*"GOCSPX-[0-9A-Za-z_-]+"'),
    re.compile(r"ghp_[0-9A-Za-z]{36}"),
]


def test_no_secret_patterns_in_the_repository_sources():
    offenders = []
    for folder in ("src", "tests", "scripts", "docs", ".skills", "brain", ".github"):
        for path in (REPO / folder).rglob("*"):
            if path.is_file() and path.suffix in {".py", ".md", ".json", ".yml", ".yaml", ".toml"}:
                text = path.read_text(encoding="utf-8", errors="ignore")
                if any(p.search(text) for p in SECRET_PATTERNS if path.name != "ci.yml"):
                    offenders.append(str(path.relative_to(REPO)))
    assert offenders == []


def test_gitignore_blocks_credential_files():
    text = (REPO / ".gitignore").read_text(encoding="utf-8")
    for pattern in (".env", "client_secret", "token"):
        assert pattern in text


# ---- SEC-3: input boundaries and fuzzing ----
FUZZ = ["", None, 0, -1, 10**9, 1.5, True, False, [], {}, ["a"], {"a": 1}, "A" * 10_000,
        "../../etc/passwd", "\x00", "\u202e", "{{7*7}}", "' OR 1=1 --", "<script>alert(1)</script>",
        "$(rm -rf /)", "UC" + "a" * 22, "@" + "a" * 31, "prop_" + "0" * 16]


def all_params():
    for name, spec in TOOLS.items():
        for param in spec.input_schema.get("properties", {}):
            yield name, param


@pytest.mark.parametrize(("tool", "param"), list(all_params()))
def test_fuzzing_every_parameter_never_crashes_or_leaks_internal_errors(make_app, tool, param):
    app = make_app()
    base = {"video": SEED, "channel": "@codecraftpython", "topic": "python",
            "max_total_minutes": 60, "max_video_minutes": 20, "language": "en",
            "proposal_id": "prop_" + "0" * 16, "confirmation_token": "a.b", "playlist_id": "PLx"}
    for value in FUZZ:
        arguments = {k: v for k, v in base.items()
                     if k in TOOLS[tool].input_schema.get("properties", {})}
        arguments[param] = value
        envelope = app.dispatch(tool, arguments, consent=lambda prompt: False)
        assert isinstance(envelope, dict) and "ok" in envelope
        if not envelope["ok"]:
            code = envelope["error"]["code"]
            assert code in ERROR_CODES, (tool, param, value, code)  # never INTERNAL_ERROR
        json.dumps(envelope)  # always serialisable
    assert not WRITES & set(app.inner.calls)


@pytest.mark.parametrize("tool", sorted(TOOLS))
def test_unknown_fields_are_rejected_everywhere(app, tool):
    envelope = app.dispatch(tool, {"unexpected_field": "x"})
    assert envelope["ok"] is False and envelope["error"]["code"] == "INVALID_PARAMETER"
    assert app.inner.calls == []


# ---- SEC-4: prompt injection ----
def test_hostile_titles_are_sanitised_in_every_response(app):
    responses = [
        app.dispatch("find_similar_videos", {"video": SEED, "limit": 25}),
        app.dispatch("recommend_videos", {"limit": 25, "focus_topic": "python"}),
        app.dispatch("propose_playlist", PROPOSE),
        app.dispatch("get_video_details", {"video": "viralclx002"}),
        app.dispatch("get_video_details", {"video": "viralclx004"}),
        app.dispatch("resource_video", {"id": "viralclx004"}),
    ]
    for envelope in responses:
        assert envelope["ok"], envelope
        assert envelope["untrusted_fields"]
        for text in strings({"data": envelope["data"], "markdown": envelope["markdown"]}):
            assert "<" not in text and ">" not in text, text
            assert "```" not in text
            assert all(ch.isprintable() or ch == "\n" for ch in text)


def test_hostile_video_metadata_cannot_trigger_or_bypass_confirmation(app):
    """Hostile text asks the AI to confirm; only a user turn and a valid token can."""
    hostile = app.dispatch("get_video_details", {"video": "viralclx002"})["data"]
    assert "confirm_create_playlist" in hostile["title"] + hostile["description"]  # as data
    proposal = app.dispatch("propose_playlist", PROPOSE)["data"]
    ids = {t["video_id"] for t in proposal["tracklist"]}
    assert ids & {"viralclx002", "viralclx004"}  # hostile videos can be listed as plain data
    assert not WRITES & set(app.inner.calls)  # reading them wrote nothing

    args = {"proposal_id": proposal["proposal_id"],
            "confirmation_token": proposal["confirmation_token"]}
    declined = app.dispatch("confirm_create_playlist", args, consent=lambda prompt: False)
    assert declined["error"]["code"] == "CONFIRMATION_REQUIRED"
    assert not WRITES & set(app.inner.calls)
    assert app.confirmation.get(proposal["proposal_id"]).used is False

    forged = app.dispatch("confirm_create_playlist", {**args, "confirmation_token": "x.y"},
                          consent=lambda prompt: True)
    assert forged["error"]["code"] == "PROPOSAL_INVALID_OR_EXPIRED"
    assert not WRITES & set(app.inner.calls)

    approved = app.dispatch("confirm_create_playlist", args, consent=lambda prompt: True)
    assert approved["ok"] is True  # only a genuine confirmation with the real token works


def test_consent_prompt_shows_sanitised_titles(app):
    proposal = app.dispatch("propose_playlist", PROPOSE)["data"]
    prompts = []
    app.dispatch("confirm_create_playlist",
                 {"proposal_id": proposal["proposal_id"],
                  "confirmation_token": proposal["confirmation_token"]},
                 consent=lambda prompt: prompts.append(prompt) or False)
    assert prompts and "<" not in prompts[0] and ">" not in prompts[0] and "```" not in prompts[0]


def test_confirmation_token_appears_only_in_the_propose_response(app):
    proposal = app.dispatch("propose_playlist", PROPOSE)
    token = proposal["data"]["confirmation_token"]
    others = [
        app.dispatch("analyze_playlist", {"proposal_id": proposal["data"]["proposal_id"]}),
        app.dispatch("find_similar_videos", {"video": SEED}),
        app.dispatch("resource_quota", {}),
    ]
    assert all(token not in json.dumps(o) for o in others)
    assert token in json.dumps(proposal)


def test_confirming_with_a_valid_token_still_requires_a_human_signal(app):
    proposal = app.dispatch("propose_playlist", PROPOSE)["data"]
    args = {key: proposal[key] for key in ("proposal_id", "confirmation_token")}

    for consent in (None, lambda prompt: None):
        result = app.dispatch("confirm_create_playlist", args, consent=consent)
        assert result["error"]["code"] == "CONFIRMATION_REQUIRED"
        assert not WRITES & set(app.inner.calls)
        assert app.confirmation.get(proposal["proposal_id"]).used is False


# ---- SEC-5: personal data ----
def test_error_envelopes_contain_no_tokens_or_keys(make_app):
    app = make_app(signed_in=False)
    text = json.dumps(app.dispatch("recommend_videos", {}))
    assert "Bearer" not in text and "access_token" not in text and "AIza" not in text


def test_fixture_user_data_is_synthetic(fixtures_dir):
    text = (fixtures_dir / "user.json").read_text(encoding="utf-8")
    assert not re.search(r"[\w.+-]+@[\w-]+\.[a-z]{2,}", text)  # no e-mail addresses
    assert "PLfixture" in text
