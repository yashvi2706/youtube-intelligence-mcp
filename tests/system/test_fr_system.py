"""TQ-3: end-to-end tests of FR-1 to FR-5 through the MCP tool interface (App.dispatch)."""

import json
from datetime import datetime, timezone

from youtube_mcp.tools import ALL_SPECS, INTERNAL, TOOLS

SEED = "pybasics001"
EXPECTED_TOOLS = {
    "get_video_details", "find_similar_videos", "find_similar_channels", "recommend_videos",
    "analyze_engagement", "propose_playlist", "confirm_create_playlist", "analyze_playlist",
}
PROPOSE = {"topic": "python tutorial", "max_total_minutes": 120, "max_video_minutes": 20,
           "language": "en"}


def ok(envelope):
    assert envelope["ok"] is True, envelope
    return envelope


def test_the_server_exposes_exactly_the_eight_tools_and_three_resources():
    assert set(TOOLS) == EXPECTED_TOOLS
    assert set(INTERNAL) == {"resource_video", "resource_channel", "resource_quota"}
    assert not any(word in name for name in ALL_SPECS for word in ("delete", "update", "remove"))


def test_only_confirm_create_playlist_is_a_write_tool():
    writers = {name for name, spec in TOOLS.items() if not spec.read_only}
    assert writers == {"confirm_create_playlist"}


def test_every_tool_has_a_schema_that_forbids_extra_fields():
    for spec in TOOLS.values():
        assert spec.input_schema["type"] == "object"
        assert spec.input_schema["additionalProperties"] is False
        assert spec.description


def test_success_envelope_shape(app):
    result = ok(app.dispatch("get_video_details", {"video": SEED}))
    assert set(result) == {"ok", "data", "markdown", "quota", "untrusted_fields"}
    assert set(result["quota"]) == {"units_consumed", "cache_hit", "remaining_today"}
    assert result["quota"]["units_consumed"] == 1
    assert "title" in result["untrusted_fields"]
    json.loads(app.dispatch_json("get_video_details", {"video": SEED}))


def test_fr1_similar_videos(app):
    result = ok(app.dispatch("find_similar_videos", {"video": f"https://youtu.be/{SEED}",
                                                      "limit": 5}))
    items = result["data"]["items"]
    assert len(items) == 5 and SEED not in [i["video_id"] for i in items]
    assert items == sorted(items, key=lambda i: (-i["score"], i["video_id"]))
    assert set(items[0]["factors"]) <= {"text", "category_topic", "duration"}
    assert "| # | Title |" in result["markdown"]
    assert 0 < result["quota"]["units_consumed"] <= 104


def test_fr2_similar_channels(app):
    result = ok(app.dispatch("find_similar_channels", {"channel": "@codecraftpython"}))
    items = result["data"]["items"]
    assert items and items[0]["handle"] == "@pydeepdive"
    assert set(items[0]) >= {"channel_id", "title", "subscriber_count", "shared_topics",
                             "score", "factors"}
    assert result["quota"]["units_consumed"] <= 128


def test_fr2_hidden_subscriber_count_is_marked(app):
    result = ok(app.dispatch("find_similar_channels", {"channel": "UCMLLabNotesxxxxxxxxxxxx"}))
    assert "hidden" in [i["subscriber_count"] for i in result["data"]["items"]]


def test_fr3_recommendations_have_plain_english_rationales(app):
    result = ok(app.dispatch("recommend_videos", {"limit": 5}))
    first = result["data"]["items"][0]
    assert first["rationale"]["text"].startswith("This video ")
    assert set(first["rationale"]) >= {"matching_terms", "duration_fit", "source_channel"}
    liked = {"pybasics001", "pybasics002", "pydeepxx001", "mlnotesx001", "mlnotesx002",
             "kitchenx001", "viralclx001"}
    assert not liked & {i["video_id"] for i in result["data"]["items"]}


def test_fr3_focus_topic(app):
    result = ok(app.dispatch("recommend_videos", {"focus_topic": "neural networks"}))
    assert result["quota"]["units_consumed"] >= 100


def test_fr4_engagement_has_all_five_views(app, clock):
    clock.now = datetime(2026, 11, 1, tzinfo=timezone.utc).timestamp()  # after the fixture data
    result = ok(app.dispatch("analyze_engagement", {"window_days": 90}))
    data = result["data"]
    for view in ("top_channels", "top_categories", "trends", "duration_preferences",
                 "period_delta"):
        assert view in data
    assert set(data["duration_preferences"]["buckets"]) == {
        "under_5_min", "5_to_under_20_min", "20_to_under_60_min", "60_min_and_over"}
    assert data["timestamp_sources"]["publication_fallback"] > 0


def test_fr5_two_step_playlist_creation(app):
    proposal = ok(app.dispatch("propose_playlist", PROPOSE))["data"]
    assert not any(c in app.inner.calls for c in ("create_playlist", "add_playlist_item"))
    assert proposal["total_seconds"] <= 7200
    assert all(t["duration_seconds"] <= 1200 for t in proposal["tracklist"])
    assert proposal["creation_cost_units"] == 50 + 50 * len(proposal["tracklist"])
    assert proposal["confirmation_token"] and proposal["proposal_id"].startswith("prop_")

    created = ok(app.dispatch(
        "confirm_create_playlist",
        {"proposal_id": proposal["proposal_id"],
         "confirmation_token": proposal["confirmation_token"]},
        consent=lambda prompt: True,
    ))["data"]
    playlist = app.inner.created_playlists[created["playlist_id"]]
    assert playlist["privacy"] == "private" and created["privacy"] == "private"
    assert [i["video_id"] for i in playlist["items"]] == [t["video_id"]
                                                          for t in proposal["tracklist"]]
    assert created["playlist_url"].startswith("https://www.youtube.com/playlist?list=")


def test_sk5_video_to_playlist_workflow_end_to_end(app):
    """The five steps of the video-to-playlist skill, in order."""
    details = ok(app.dispatch("get_video_details", {"video": SEED}))
    assert details["data"]["video_id"] == SEED
    similar = ok(app.dispatch("find_similar_videos", {"video": SEED, "limit": 10}))
    assert similar["data"]["items"]
    proposal = ok(app.dispatch("propose_playlist", {**PROPOSE, "seed_video": SEED}))["data"]
    assert proposal["tracklist"][0]["video_id"] == SEED
    assert "confirm_create_playlist" in proposal["confirmation_prompt"]
    prompts = []
    created = ok(app.dispatch(
        "confirm_create_playlist",
        {"proposal_id": proposal["proposal_id"],
         "confirmation_token": proposal["confirmation_token"]},
        consent=lambda prompt: prompts.append(prompt) or True,
    ))["data"]
    assert prompts and "PRIVATE playlist" in prompts[0]
    summary = ok(app.dispatch("analyze_playlist", {"playlist_id": created["playlist_id"]}))
    assert summary["data"]["video_count"] == len(proposal["tracklist"])
    assert summary["data"]["total_seconds"] == proposal["total_seconds"]


def test_analyze_playlist_for_a_proposal_costs_nothing(app):
    proposal = ok(app.dispatch("propose_playlist", PROPOSE))["data"]
    summary = ok(app.dispatch("analyze_playlist", {"proposal_id": proposal["proposal_id"]}))
    assert summary["quota"]["units_consumed"] == 0
    data = summary["data"]
    for key in ("total_seconds", "mean_seconds", "median_seconds", "unique_channels",
                "category_distribution", "duration_buckets"):
        assert key in data


def test_resources(app):
    video = ok(app.dispatch("resource_video", {"id": SEED}))["data"]
    assert video["video_id"] == SEED
    channel = ok(app.dispatch("resource_channel", {"id": "UCCodeCraftPythonxxxxxxx"}))["data"]
    assert channel["handle"] == "@codecraftpython"
    quota = ok(app.dispatch("resource_quota", {}))["data"]
    assert quota["daily_limit"] == 10_000 and "resets_at" in quota
    assert set(quota) >= {"units_committed", "units_remaining", "pacific_date"}


def test_tool_usage_matches_the_ledger(app):
    before = app.ledger.status()["units_committed"]
    used = ok(app.dispatch("find_similar_videos", {"video": SEED}))["quota"]["units_consumed"]
    assert app.ledger.status()["units_committed"] - before == used
    again = ok(app.dispatch("find_similar_videos", {"video": SEED}))["quota"]
    assert again["units_consumed"] == 0 and again["cache_hit"] is True
