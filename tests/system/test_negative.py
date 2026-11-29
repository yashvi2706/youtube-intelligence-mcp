"""TQ-4: negative tests. Every failure is a structured error, never an exception (NFR-5)."""

import io
import json
import shutil
import sys

import pytest

from youtube_mcp.errors import ERROR_CODES, QuotaExceeded, RateLimited, UpstreamUnavailable

SEED = "pybasics001"
PROPOSE = {"topic": "python tutorial", "max_total_minutes": 120, "max_video_minutes": 20,
           "language": "en"}
WRITES = {"create_playlist", "add_playlist_item"}


def err(envelope):
    assert envelope["ok"] is False, envelope
    error = envelope["error"]
    assert set(error) >= {"code", "message", "retryable", "hint"}
    assert error["code"] in ERROR_CODES
    assert isinstance(error["retryable"], bool) and error["hint"] and error["message"]
    return error


def propose(app):
    result = app.dispatch("propose_playlist", PROPOSE)
    assert result["ok"], result
    return result["data"]


def confirm(app, proposal, consent=lambda prompt: True, token=None):
    return app.dispatch(
        "confirm_create_playlist",
        {"proposal_id": proposal["proposal_id"],
         "confirmation_token": token or proposal["confirmation_token"]},
        consent=consent,
    )


@pytest.mark.parametrize(("tool", "args", "code"), [
    ("get_video_details", {"video": "short"}, "INVALID_VIDEO_ID"),
    ("get_video_details", {"video": ""}, "INVALID_VIDEO_ID"),
    ("get_video_details", {"video": 12345678901}, "INVALID_VIDEO_ID"),
    ("get_video_details", {"video": "https://evil.example/watch?v=pybasics001"},
     "INVALID_VIDEO_ID"),
    ("find_similar_videos", {"video": "not a video"}, "INVALID_VIDEO_ID"),
    ("find_similar_channels", {"channel": "https://www.youtube.com/c/Fireship"},
     "INVALID_IDENTIFIER"),
    ("find_similar_channels", {"channel": "Fireship"}, "INVALID_IDENTIFIER"),
    ("find_similar_channels", {"channel": "@ab"}, "INVALID_IDENTIFIER"),
    ("find_similar_videos", {"video": SEED, "limit": 0}, "INVALID_PARAMETER"),
    ("find_similar_videos", {"video": SEED, "limit": 26}, "INVALID_PARAMETER"),
    ("find_similar_videos", {"video": SEED, "limit": "5"}, "INVALID_PARAMETER"),
    ("find_similar_videos", {"video": SEED, "extra": 1}, "INVALID_PARAMETER"),
    ("recommend_videos", {"limit": 99}, "INVALID_PARAMETER"),
    ("recommend_videos", {"focus_topic": ""}, "INVALID_PARAMETER"),
    ("analyze_engagement", {"window_days": 6}, "INVALID_PARAMETER"),
    ("analyze_engagement", {"window_days": 731}, "INVALID_PARAMETER"),
    ("propose_playlist", {**PROPOSE, "language": "xx"}, "INVALID_PARAMETER"),
    ("propose_playlist", {k: v for k, v in PROPOSE.items() if k != "language"},
     "INVALID_PARAMETER"),
    ("propose_playlist", {**PROPOSE, "max_video_minutes": 121}, "INVALID_PARAMETER"),
    ("propose_playlist", {**PROPOSE, "max_total_minutes": 4}, "INVALID_PARAMETER"),
    ("propose_playlist", {**PROPOSE, "seed_video": "bad"}, "INVALID_VIDEO_ID"),
    ("confirm_create_playlist", {"proposal_id": "nope", "confirmation_token": "x"},
     "INVALID_PARAMETER"),
    ("analyze_playlist", {}, "INVALID_PARAMETER"),
    ("analyze_playlist", {"proposal_id": "prop_0123456789abcdef", "playlist_id": "PLx"},
     "INVALID_PARAMETER"),
    ("nonexistent_tool", {}, "INVALID_PARAMETER"),
])
def test_malformed_input_is_rejected_before_any_youtube_call(app, tool, args, code):
    error = err(app.dispatch(tool, args))
    assert error["code"] == code and error["retryable"] is False
    assert app.inner.calls == []
    assert app.ledger.status()["units_committed"] == 0


def test_arguments_that_are_not_an_object(app):
    assert err(app.dispatch("get_video_details", ["pybasics001"]))["code"] == "INVALID_PARAMETER"
    assert app.dispatch("resource_quota", None)["ok"] is True


def test_private_or_deleted_video(app):
    for tool, args in (("get_video_details", {"video": "zzprivate01"}),
                       ("find_similar_videos", {"video": "zzprivate01"}),
                       ("propose_playlist", {**PROPOSE, "seed_video": "zzprivate01"}),
                       ("resource_video", {"id": "zzprivate01"})):
        assert err(app.dispatch(tool, args))["code"] == "VIDEO_NOT_FOUND_OR_PRIVATE"


def test_channel_not_found(app):
    assert err(app.dispatch("find_similar_channels", {"channel": "@nobodyhere"}))["code"] == (
        "CHANNEL_NOT_FOUND")
    assert err(app.dispatch("find_similar_channels", {"channel": "UC" + "z" * 22}))["code"] == (
        "CHANNEL_NOT_FOUND")
    assert err(app.dispatch("resource_channel", {"id": "UC" + "z" * 22}))["code"] == (
        "CHANNEL_NOT_FOUND")
    assert err(app.dispatch("resource_channel", {"id": "@handle"}))["code"] == (
        "INVALID_IDENTIFIER")


def test_missing_tags_and_topics_are_handled(app):
    details = app.dispatch("get_video_details", {"video": "pydeepxx005"})
    assert details["ok"] and details["data"]["tags"] == []
    similar = app.dispatch("find_similar_videos", {"video": "pydeepxx005"})
    assert similar["ok"] and "tags" in similar["data"]["seed_missing_fields"]
    assert "topic_categories" not in similar["data"]["seed_missing_fields"]  # category is set


def test_live_streams_are_flagged_not_fatal(app):
    result = app.dispatch("find_similar_videos", {"video": "nnweekly001", "limit": 25})
    assert result["ok"]
    live = [i for i in result["data"]["items"] if i["video_id"] == "nnweekly005"]
    assert live and "missing_duration" in live[0]["flags"]


def test_quota_exceeded_from_youtube_then_budget_is_exhausted(make_app):
    app = make_app(fail={"get_videos": QuotaExceeded("quotaExceeded")})
    first = err(app.dispatch("get_video_details", {"video": SEED}))
    assert first["code"] == "QUOTA_EXCEEDED" and first["retryable"] is False
    calls = len(app.inner.calls)
    second = err(app.dispatch("get_video_details", {"video": "pybasics002"}))
    assert second["code"] == "QUOTA_BUDGET_EXCEEDED"
    assert len(app.inner.calls) == calls  # refused before any call


def test_account_without_a_youtube_channel(make_app):
    app = make_app(has_channel=False)
    proposal = propose(app)
    assert err(confirm(app, proposal))["code"] == "YOUTUBE_CHANNEL_REQUIRED"
    assert app.inner.created_playlists == {}


@pytest.mark.parametrize(("tool", "args"), [("recommend_videos", {}),
                                            ("analyze_engagement", {})])
def test_expired_or_missing_token_requires_reauth(make_app, tool, args):
    app = make_app(signed_in=False)
    error = err(app.dispatch(tool, args))
    assert error["code"] == "REAUTH_REQUIRED" and error["retryable"] is False
    assert app.dispatch("get_video_details", {"video": SEED})["ok"]  # public tools still work


def test_missing_write_scope_keeps_the_token_usable(make_app):
    app = make_app(write_scope=False)
    proposal = propose(app)
    assert err(confirm(app, proposal))["code"] == "REAUTH_REQUIRED"
    assert not WRITES & set(app.inner.calls)
    app.inner.write_scope = True  # the user signs in again with write access
    assert confirm(app, proposal)["ok"] is True


def test_rate_limiting_is_retryable(make_app):
    app = make_app(fail={"search": RateLimited("429")})
    error = err(app.dispatch("propose_playlist", PROPOSE))
    assert error["code"] == "RATE_LIMITED" and error["retryable"] is True


def test_persistent_5xx_is_retryable(make_app):
    app = make_app(fail={"get_videos": UpstreamUnavailable("503")})
    error = err(app.dispatch("get_video_details", {"video": SEED}))
    assert error["code"] == "UPSTREAM_UNAVAILABLE" and error["retryable"] is True


def test_write_failure_part_way_reports_partial_creation(make_app):
    app = make_app(fail_insert_from=3)
    proposal = propose(app)
    error = err(confirm(app, proposal))
    assert error["code"] == "PLAYLIST_PARTIALLY_CREATED"
    ids = [t["video_id"] for t in proposal["tracklist"]]
    assert error["details"]["inserted_video_ids"] == ids[:2]
    assert error["details"]["missing_video_ids"] == ids[2:]
    assert error["details"]["playlist_url"].startswith("https://www.youtube.com/playlist")
    assert err(confirm(app, proposal))["code"] == "PROPOSAL_INVALID_OR_EXPIRED"  # token used


def test_no_compliant_playlist(app):
    error = err(app.dispatch("propose_playlist", {**PROPOSE, "language": "fr"}))
    assert error["code"] == "NO_COMPLIANT_PLAYLIST" and "limits" in error["hint"].lower()


def test_empty_profile(make_app, tmp_path, fixtures_dir):
    empty = tmp_path / "empty"
    shutil.copytree(fixtures_dir, empty)
    (empty / "user.json").write_text(
        json.dumps({"likes": [], "subscriptions": [], "playlists": []}), encoding="utf-8")
    app = make_app(directory=empty)
    assert err(app.dispatch("recommend_videos", {}))["code"] == "INSUFFICIENT_PROFILE_DATA"
    zero = app.dispatch("analyze_engagement", {})
    assert zero["ok"] and zero["data"]["counts"]["current"] == 0  # zero counts, not an error


def test_invalid_expired_and_reused_proposals(app, clock):
    proposal = propose(app)
    unknown = {"proposal_id": "prop_0123456789abcdef",
               "confirmation_token": proposal["confirmation_token"]}
    assert err(app.dispatch("confirm_create_playlist", unknown, consent=lambda p: True))[
        "code"] == "PROPOSAL_INVALID_OR_EXPIRED"
    assert err(confirm(app, proposal, token="deadbeef.cafebabe"))["code"] == (
        "PROPOSAL_INVALID_OR_EXPIRED")
    assert confirm(app, proposal)["ok"]
    assert err(confirm(app, proposal))["code"] == "PROPOSAL_INVALID_OR_EXPIRED"  # replay
    fresh = propose(app)
    clock.advance(901)
    assert err(confirm(app, fresh))["code"] == "PROPOSAL_INVALID_OR_EXPIRED"  # expired
    assert err(app.dispatch("analyze_playlist", {"proposal_id": fresh["proposal_id"]}))[
        "code"] == "PROPOSAL_INVALID_OR_EXPIRED"


def test_analyze_unknown_playlist(app):
    assert err(app.dispatch("analyze_playlist", {"playlist_id": "PLdoesnotexist"}))["code"] == (
        "INVALID_PARAMETER")


def test_unexpected_exception_becomes_a_generic_error_without_details(make_app, monkeypatch):
    app = make_app(fail={"get_videos": RuntimeError("super-secret-token-value")})
    captured = io.StringIO()
    monkeypatch.setattr(sys, "stderr", captured)
    envelope = app.dispatch("get_video_details", {"video": SEED})
    assert envelope["ok"] is False and envelope["error"]["code"] == "INTERNAL_ERROR"
    assert "super-secret" not in json.dumps(envelope) and "super-secret" not in captured.getvalue()
    assert "RuntimeError" in captured.getvalue()
    assert app.ledger.status()["units_reserved"] == 0  # reservation released
    app.inner._fail.clear()
    assert app.dispatch("get_video_details", {"video": SEED})["ok"]  # the server keeps working
