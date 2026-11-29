"""TQ-1: interest profile and recommendation scoring (REQ-3.1 to REQ-3.3)."""

import pytest

from youtube_mcp.intelligence.recommend import (
    WEIGHTS,
    build_profile,
    profile_top_terms,
    recommend,
)
from youtube_mcp.models import VideoMetadata


def v(i, title, tags=(), cat="27", dur=600, topics=(), ch="UC1"):
    return VideoMetadata(video_id=f"r{i:010d}", title=title, tags=tags, category_id=cat,
                         duration_seconds=dur, topic_categories=topics, channel_id=ch)


LIKES = [v(1, "python decorators tutorial", ("python",), dur=600),
         v(2, "python generators explained", ("python",), dur=900),
         v(3, "python async guide", ("python",), dur=1200)]


def test_weights_sum_to_one():
    assert sum(WEIGHTS.values()) == pytest.approx(1.0)


def test_profile_collects_terms_topics_and_duration_range():
    profile = build_profile(LIKES, ["Python Channel"])
    assert profile.size == 4
    assert "python" in profile.term_counts
    assert "category:27" in profile.topics
    low, high = profile.duration_range
    assert low <= 900 <= high
    assert profile_top_terms(profile)[0] == "python"


def test_empty_profile():
    assert build_profile([], []).is_empty


def test_single_video_profile_gets_a_symmetric_duration_range():
    low, high = build_profile([v(1, "x", dur=1000)]).duration_range
    assert (low, high) == (750.0, 1250.0)


def test_liked_and_saved_videos_are_excluded():
    profile = build_profile(LIKES)
    cands = [v(10, "python closures"), v(11, "python modules")]
    result = recommend(profile, cands, excluded_ids=[cands[0].video_id])
    assert [r.video.video_id for r in result] == [cands[1].video_id]


def test_on_topic_candidates_rank_above_off_topic():
    profile = build_profile(LIKES)
    on = v(10, "python decorators deep dive", ("python",))
    off = v(11, "pasta recipe", ("food",), cat="26", dur=600)
    ranked = recommend(profile, [off, on])
    assert ranked[0].video.video_id == on.video_id
    assert "python" in ranked[0].matching_terms
    assert 0.0 <= ranked[0].score <= 1.0


def test_duration_fit_labels():
    profile = build_profile(LIKES)
    by_id = {r.video.video_id: r.duration_fit for r in recommend(
        profile, [v(10, "python a", dur=900), v(11, "python b", dur=60),
                  v(12, "python c", dur=9000), v(13, "python d", dur=0)])}
    assert by_id[v(10, "").video_id] == "within"
    assert by_id[v(11, "").video_id] == "shorter"
    assert by_id[v(12, "").video_id] == "longer"
    assert by_id[v(13, "").video_id] == "unknown"


def test_subscription_flag_and_deterministic_ties():
    profile = build_profile(LIKES)
    cands = [v(21, "python same", ch="UC9"), v(20, "python same", ch="UC9")]
    ranked = recommend(profile, cands, subscribed_channel_ids=["UC9"], limit=5)
    assert all(r.from_subscription for r in ranked)
    assert [r.video.video_id for r in ranked] == sorted(r.video.video_id for r in ranked)


def test_limit():
    profile = build_profile(LIKES)
    cands = [v(30 + i, f"python topic{i}") for i in range(6)]
    assert len(recommend(profile, cands, limit=2)) == 2
