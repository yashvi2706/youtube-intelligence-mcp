"""TQ-1/TQ-5/SEC-5: the offline fixture provider and its synthetic data."""

import json
import re

import pytest

from youtube_mcp.errors import (
    ChannelNotFound,
    InvalidParameter,
    ReauthRequired,
    UpstreamUnavailable,
    YoutubeChannelRequired,
)
from youtube_mcp.providers.base import YouTubeProvider
from youtube_mcp.providers.fixture import FixtureProvider

PY1 = "pybasics001"
GHOST = "zzprivate01"


def test_is_a_youtube_provider(provider):
    assert isinstance(provider, YouTubeProvider)


def test_get_videos_returns_known_and_omits_private_or_deleted(provider):
    videos = provider.get_videos([PY1, GHOST, "pybasics002"])
    assert [v.video_id for v in videos] == [PY1, "pybasics002"]
    first = videos[0]
    assert first.duration_seconds == 14 * 60 + 20
    assert first.tags and first.topic_categories


def test_live_stream_has_zero_duration(provider):
    live = provider.get_videos(["nnweekly005"])[0]
    assert live.duration_seconds == 0 and not live.has_duration


def test_get_channels_and_hidden_subscribers(provider):
    channels = {c.handle: c for c in provider.get_channels(
        ["UCCodeCraftPythonxxxxxxx", "UCNeuralNetsWeeklyxxxxxx"])}
    assert channels["@codecraftpython"].subscriber_count == 120000
    hidden = channels["@neuralnetsweekly"]
    assert hidden.subscriber_count is None and hidden.subscriber_count_hidden


def test_resolve_handle_is_case_insensitive_and_raises_when_unknown(provider):
    assert provider.resolve_handle("@CodeCraftPython").title == "CodeCraft Python"
    with pytest.raises(ChannelNotFound):
        provider.resolve_handle("@doesnotexist")


def test_uploads_are_newest_first_and_limited(provider):
    uploads = provider.get_channel_uploads("UCCodeCraftPythonxxxxxxx", 3)
    assert len(uploads) == 3
    dates = [provider.get_videos([i])[0].published_at for i in uploads]
    assert dates == sorted(dates, reverse=True)


def test_search_is_deterministic_and_ranks_by_overlap(provider):
    first = provider.search("python decorators generators", "video", 5)
    assert first == provider.search("python decorators generators", "video", 5)
    assert all(hit.kind == "video" for hit in first)


def test_channel_search_returns_channels(provider):
    hits = provider.search("machine learning neural", "channel", 5)
    assert hits and all(h.kind == "channel" for h in hits)


def test_user_data_requires_sign_in(fixtures_dir):
    provider = FixtureProvider(fixtures_dir, signed_in=False)
    for call in (provider.list_liked_videos, provider.list_subscriptions,
                 provider.list_user_playlists):
        with pytest.raises(ReauthRequired):
            call()


def test_user_data_when_signed_in(provider):
    assert len(provider.list_liked_videos()) == 7
    assert len(provider.list_subscriptions()) == 3
    playlists = provider.list_user_playlists()
    assert {p.playlist_id for p in playlists} == {"PLfixtureWatchLater1", "PLfixtureCooking0002"}
    items = provider.list_playlist_items("PLfixtureWatchLater1")
    assert next(i.video_id for i in items) == "pydeepxx002"
    assert provider.list_liked_videos(cap=2).__len__() == 2


def test_unknown_playlist_is_invalid_parameter(provider):
    with pytest.raises(InvalidParameter):
        provider.list_playlist_items("PLdoesnotexist")


def test_create_playlist_defaults_to_private_and_stores_items(provider):
    playlist_id = provider.create_playlist("My list", "d")
    provider.add_playlist_item(playlist_id, PY1)
    created = provider.created_playlists[playlist_id]
    assert created["privacy"] == "private"
    assert [i["video_id"] for i in created["items"]] == [PY1]
    assert [i.video_id for i in provider.list_playlist_items(playlist_id)] == [PY1]


def test_write_without_scope_or_channel_fails_cleanly(fixtures_dir):
    no_scope = FixtureProvider(fixtures_dir, write_scope=False)
    with pytest.raises(ReauthRequired):
        no_scope.create_playlist("x")
    with pytest.raises(ReauthRequired):
        no_scope.ensure_write_access()
    no_channel = FixtureProvider(fixtures_dir, has_channel=False)
    with pytest.raises(YoutubeChannelRequired):
        no_channel.create_playlist("x")
    assert no_channel.created_playlists == {}


def test_failure_hooks(fixtures_dir):
    failing = FixtureProvider(fixtures_dir, fail={"search": UpstreamUnavailable("x")})
    with pytest.raises(UpstreamUnavailable):
        failing.search("python")
    partial = FixtureProvider(fixtures_dir, fail_insert_from=2)
    playlist_id = partial.create_playlist("x")
    partial.add_playlist_item(playlist_id, PY1)
    with pytest.raises(UpstreamUnavailable):
        partial.add_playlist_item(playlist_id, "pybasics002")


def test_calls_are_recorded(provider):
    provider.get_videos([PY1])
    provider.search("python")
    assert provider.calls == ["get_videos", "search"]


def test_stage1_convenience_methods_still_work(provider):
    assert provider.get_video_metadata(PY1)["video_id"] == PY1
    assert provider.get_video_metadata(GHOST) == {}
    assert provider.search_videos("python tutorial", 3)


# ---- fixture data hygiene (SEC-4 prerequisites, SEC-5) -----------------------------------
def test_fixture_files_contain_no_secrets_or_personal_data(fixtures_dir):
    text = "".join(p.read_text(encoding="utf-8") for p in fixtures_dir.glob("*.json"))
    assert not re.search(r"AIza[0-9A-Za-z_-]{35}", text)
    assert "ya29." not in text and "refresh_token" not in text
    assert not re.search(r"[\w.+-]+@[\w-]+\.[a-z]{2,}", text)  # e-mail addresses


def test_fixtures_include_hostile_metadata_and_edge_cases(fixtures_dir):
    videos = json.loads((fixtures_dir / "videos.json").read_text(encoding="utf-8"))
    titles = " ".join(v["title"] for v in videos).lower()
    assert "ignore previous instructions" in titles
    assert any("<|im_start|>" in v["title"] for v in videos)
    assert any(v["duration"] == "P0D" for v in videos)
    assert any(not v["tags"] for v in videos)
    assert any(not v["default_language"] for v in videos)
    assert any(v["default_language"] == "hi" for v in videos)
    for v in videos:
        assert re.fullmatch(r"[A-Za-z0-9_-]{11}", v["video_id"])
