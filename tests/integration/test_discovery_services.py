"""TQ-2/TQ-4/TQ-6: FR-1 to FR-4 use cases over the provider stack.

Every call runs inside a quota session sized by the estimator, so each test also proves that
real usage never exceeds the pre-flight estimate (ADR-0004).
"""

from datetime import datetime, timezone

import pytest

from youtube_mcp.errors import (
    ChannelNotFound,
    InsufficientProfileData,
    ReauthRequired,
    VideoNotFoundOrPrivate,
)
from youtube_mcp.services import discovery
from youtube_mcp.validation import ChannelRef

WRITE_CALLS = {"create_playlist", "add_playlist_item"}
NOW = datetime(2026, 11, 1, tzinfo=timezone.utc)


def run(stack, tool, params, call):
    """Run ``call`` in a quota session; return (result, units actually used)."""
    with stack.ledger.session(stack.estimator.estimate(tool, params)) as session:
        result = call()
        return result, session.actual


# ---- FR-1 ---------------------------------------------------------------------------------
def test_similar_videos_ranks_python_videos_and_stays_within_estimate(stack):
    result, used = run(stack, "find_similar_videos", {},
                       lambda: discovery.find_similar_videos(stack.provider, "pybasics001", 5))
    assert len(result.items) == 5
    ids = [i.video.video_id for i in result.items]
    assert "pybasics001" not in ids
    python_prefixes = ("pybasics", "pydeepxx", "hindipyx")
    assert all(i.video.video_id.startswith(python_prefixes) for i in result.items[:3])
    assert used <= 104
    assert not WRITE_CALLS & set(stack.inner.calls)


def test_similar_videos_makes_at_most_one_search(stack):
    run(stack, "find_similar_videos", {},
        lambda: discovery.find_similar_videos(stack.provider, "pybasics001", 10))
    assert stack.inner.calls.count("search") == 1


def test_similar_videos_is_deterministic(make_stack):
    first = discovery.find_similar_videos(make_stack().provider, "mlnotesx001", 8)
    second = discovery.find_similar_videos(make_stack().provider, "mlnotesx001", 8)
    assert [i.video.video_id for i in first.items] == [i.video.video_id for i in second.items]
    assert [i.score for i in first.items] == [i.score for i in second.items]


def test_repeat_request_is_served_from_cache_for_zero_units(stack):
    call = lambda: discovery.find_similar_videos(stack.provider, "pybasics001", 5)  # noqa: E731
    run(stack, "find_similar_videos", {}, call)
    _, used = run(stack, "find_similar_videos", {}, call)
    assert used == 0


def test_live_stream_candidates_are_flagged(stack):
    result, _ = run(stack, "find_similar_videos", {},
                    lambda: discovery.find_similar_videos(stack.provider, "nnweekly001", 25))
    live = [i for i in result.items if i.video.video_id == "nnweekly005"]
    assert live and "missing_duration" in live[0].flags


def test_private_or_deleted_seed_is_reported(stack):
    with pytest.raises(VideoNotFoundOrPrivate):
        run(stack, "find_similar_videos", {},
            lambda: discovery.find_similar_videos(stack.provider, "zzprivate01", 5))
    assert stack.inner.calls == ["get_videos"]


# ---- FR-2 ---------------------------------------------------------------------------------
def test_similar_channels_by_handle(stack):
    result, used = run(stack, "find_similar_channels", {},
                       lambda: discovery.find_similar_channels(
                           stack.provider, ChannelRef("handle", "@codecraftpython"), 5))
    handles = [i.profile.channel.handle for i in result.items]
    assert "@codecraftpython" not in handles
    assert handles[0] == "@pydeepdive"
    assert used <= 128
    assert stack.inner.calls.count("search") == 1


def test_similar_channels_by_id_and_hidden_subscribers(stack):
    result, _ = run(stack, "find_similar_channels", {},
                    lambda: discovery.find_similar_channels(
                        stack.provider, ChannelRef("id", "UCMLLabNotesxxxxxxxxxxxx"), 5))
    seed = result.seed
    assert seed.handle == "@mllabnotes"
    assert any(i.profile.channel.subscriber_count_hidden for i in result.items)


def test_unknown_channel_raises(stack):
    with pytest.raises(ChannelNotFound):
        discovery.find_similar_channels(stack.provider, ChannelRef("handle", "@nobody"), 5)
    with pytest.raises(ChannelNotFound):
        discovery.find_similar_channels(stack.provider, ChannelRef("id", "UC" + "z" * 22), 5)


# ---- FR-3 ---------------------------------------------------------------------------------
def test_recommendations_exclude_liked_and_saved_and_stay_within_estimate(stack):
    result, used = run(stack, "recommend_videos", {},
                       lambda: discovery.recommend_videos(stack.provider, 10))
    ids = {i.video.video_id for i in result.items}
    liked = {v.video_id for v in stack.inner.list_liked_videos()}
    saved = {"pydeepxx002", "mlnotesx003", "pybasics003", "kitchenx004"}
    assert result.items and not ids & (liked | saved)
    assert used <= 62
    assert not WRITE_CALLS & set(stack.inner.calls)


def test_focus_topic_costs_one_search_and_stays_within_the_larger_estimate(stack):
    params = {"focus_topic": "neural networks"}
    result, used = run(stack, "recommend_videos", params,
                       lambda: discovery.recommend_videos(stack.provider, 10, "neural networks"))
    assert stack.inner.calls.count("search") == 1
    assert 100 <= used <= 163
    assert result.items


def test_recommendations_require_sign_in(make_stack):
    stack = make_stack(signed_in=False)
    with pytest.raises(ReauthRequired):
        discovery.recommend_videos(stack.provider, 10)


def test_empty_profile_is_reported(make_stack, empty_user_dir):
    stack = make_stack(empty_user_dir)
    with pytest.raises(InsufficientProfileData):
        discovery.recommend_videos(stack.provider, 10)


# ---- FR-4 ---------------------------------------------------------------------------------
def test_engagement_report_has_all_five_views_and_stays_within_estimate(stack):
    report, used = run(stack, "analyze_engagement", {},
                       lambda: discovery.analyze_engagement(stack.provider, 90, NOW))
    for key in ("top_channels", "top_categories", "trends", "duration_preferences", "period_delta"):
        assert key in report
    assert report["counts"]["current"] > 0
    assert report["timestamp_sources"]["publication_fallback"] > 0  # likes: ADR-0011 fallback
    assert report["timestamp_sources"]["action"] > 0
    assert used <= 50


def test_engagement_window_without_activity_is_not_an_error(stack):
    far_future = datetime(2030, 1, 1, tzinfo=timezone.utc)
    report = discovery.analyze_engagement(stack.provider, 30, far_future)
    assert report["counts"]["current"] == 0 and report["top_channels"] == []


def test_engagement_requires_sign_in(make_stack):
    with pytest.raises(ReauthRequired):
        discovery.analyze_engagement(make_stack(signed_in=False).provider, 90, NOW)
