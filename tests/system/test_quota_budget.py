"""TQ-6 / NFR-2 / SAF-1: pre-flight quota refusal and per-request cost tracking."""

import pytest

from youtube_mcp.services.quota import QuotaEstimator

SEED = "pybasics001"
PROPOSE = {"topic": "python tutorial", "max_total_minutes": 120, "max_video_minutes": 20,
           "language": "en"}


def test_request_over_the_remaining_budget_is_rejected_before_any_api_call(make_app):
    app = make_app(limit=50)
    envelope = app.dispatch("find_similar_videos", {"video": SEED})
    assert envelope["ok"] is False
    assert envelope["error"]["code"] == "QUOTA_BUDGET_EXCEEDED"
    assert "Estimated 104 units but only 50 remain today." in envelope["error"]["message"]
    assert envelope["error"]["retryable"] is False
    assert app.inner.calls == []  # not one call reached YouTube
    assert app.ledger.status()["units_committed"] == 0


def test_cheap_requests_still_work_under_a_small_budget(make_app):
    app = make_app(limit=50)
    assert app.dispatch("get_video_details", {"video": SEED})["ok"]
    assert app.dispatch("resource_quota", {})["data"]["units_committed"] == 1


@pytest.mark.parametrize(("tool", "args"), [
    ("find_similar_channels", {"channel": "@codecraftpython"}),
    ("recommend_videos", {}),
    ("analyze_engagement", {}),
    ("propose_playlist", PROPOSE),
])
def test_every_expensive_tool_is_refused_when_the_budget_is_too_small(make_app, tool, args):
    app = make_app(limit=10)
    envelope = app.dispatch(tool, args)
    assert envelope["error"]["code"] == "QUOTA_BUDGET_EXCEEDED"
    assert app.inner.calls == []


def test_confirmation_is_refused_when_quota_cannot_cover_50_plus_50n(make_app):
    app = make_app(limit=200)
    proposal = app.dispatch("propose_playlist", PROPOSE)["data"]
    n = len(proposal["tracklist"])
    assert 50 + 50 * n > app.ledger.remaining()
    envelope = app.dispatch(
        "confirm_create_playlist",
        {"proposal_id": proposal["proposal_id"],
         "confirmation_token": proposal["confirmation_token"]},
        consent=lambda prompt: True,
    )
    assert envelope["error"]["code"] == "QUOTA_BUDGET_EXCEEDED"
    assert f"Estimated {50 + 50 * n} units" in envelope["error"]["message"]
    assert app.inner.created_playlists == {}
    assert app.confirmation.get(proposal["proposal_id"]).used is False  # token not burned


def test_budget_resets_at_the_pacific_day_boundary(make_app, clock):
    app = make_app(limit=110)
    assert app.dispatch("find_similar_videos", {"video": SEED})["ok"]
    assert app.dispatch("find_similar_videos", {"video": "pybasics002"})["error"]["code"] == (
        "QUOTA_BUDGET_EXCEEDED")
    clock.advance(24 * 3600)
    assert app.dispatch("find_similar_videos", {"video": "pybasics002"})["ok"]


def test_quota_status_resource_reports_usage_and_reset(app, clock):
    app.dispatch("get_video_details", {"video": SEED})
    status = app.dispatch("resource_quota", {})["data"]
    assert status["units_committed"] == 1 and status["units_remaining"] == 9999
    assert status["resets_at"].startswith("2026-06-16T07:00:00")


@pytest.mark.parametrize(("tool", "args"), [
    ("get_video_details", {"video": SEED}),
    ("find_similar_videos", {"video": SEED}),
    ("find_similar_channels", {"channel": "@codecraftpython"}),
    ("recommend_videos", {}),
    ("recommend_videos", {"focus_topic": "python"}),
    ("analyze_engagement", {}),
    ("propose_playlist", PROPOSE),
    ("propose_playlist", {**PROPOSE, "seed_video": SEED}),
])
def test_real_usage_never_exceeds_the_preflight_estimate(app, tool, args):
    parsed = __import__("youtube_mcp.tools", fromlist=["ALL_SPECS"]).ALL_SPECS[tool]
    clean = parsed.parse(args)
    estimate = QuotaEstimator().estimate(parsed.quota_key, parsed.quota_params(app, clean))
    used = app.dispatch(tool, args)["quota"]["units_consumed"]
    assert 0 < used <= estimate


def test_confirmation_usage_equals_50_plus_50n(app):
    proposal = app.dispatch("propose_playlist", PROPOSE)["data"]
    result = app.dispatch(
        "confirm_create_playlist",
        {"proposal_id": proposal["proposal_id"],
         "confirmation_token": proposal["confirmation_token"]},
        consent=lambda prompt: True,
    )
    assert result["quota"]["units_consumed"] == 50 + 50 * len(proposal["tracklist"])
