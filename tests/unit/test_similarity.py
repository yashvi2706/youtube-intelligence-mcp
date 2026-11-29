"""TQ-1: similarity scoring (REQ-1.3 to REQ-1.5, REQ-2.2, NFR-8, ADR-0006)."""

import random
import time
from datetime import datetime, timedelta, timezone

import pytest

from youtube_mcp.intelligence.similarity import (
    CHANNEL_WEIGHTS,
    VIDEO_WEIGHTS,
    ChannelProfile,
    rank_channels,
    rank_videos,
    seed_missing_fields,
)
from youtube_mcp.models import ChannelMetadata, VideoMetadata


def vid(i, title="python tutorial", tags=("python",), cat="27", topics=("t1",), dur=600,
        desc="learn python", pub="2026-01-01T00:00:00Z"):
    return VideoMetadata(
        video_id=f"vid{i:08d}", title=title, tags=tags, category_id=cat,
        topic_categories=topics, duration_seconds=dur, description=desc, published_at=pub,
    )


SEED = vid(0)


def test_weights_follow_the_srs_order_and_sum_to_one():
    assert sum(VIDEO_WEIGHTS.values()) == pytest.approx(1.0)
    assert VIDEO_WEIGHTS["text"] > VIDEO_WEIGHTS["category_topic"] > VIDEO_WEIGHTS["duration"]
    assert sum(CHANNEL_WEIGHTS.values()) == pytest.approx(1.0)
    assert CHANNEL_WEIGHTS["text"] > CHANNEL_WEIGHTS["topics"] > CHANNEL_WEIGHTS["cadence"]


def test_seed_is_excluded_and_identical_clone_scores_one():
    clone = vid(1)
    ranked = rank_videos(SEED, [SEED, clone])
    assert [r.video.video_id for r in ranked] == [clone.video_id]
    assert ranked[0].score == pytest.approx(1.0)
    assert set(ranked[0].factors) == {"text", "category_topic", "duration"}


def test_scores_are_bounded_and_factors_exposed():
    cands = [vid(1, title="cooking pasta", tags=("food",), cat="26", topics=("t9",), dur=60),
             vid(2)]
    for item in rank_videos(SEED, cands):
        assert 0.0 <= item.score <= 1.0
        assert all(0.0 <= v <= 1.0 for v in item.factors.values())


def test_more_similar_ranks_first():
    close = vid(1, title="python tutorial advanced", dur=620)
    far = vid(2, title="cooking pasta", tags=("food",), desc="dinner", cat="26",
              topics=("t9",), dur=60)
    ranked = rank_videos(SEED, [far, close])
    assert [r.video.video_id for r in ranked] == [close.video_id, far.video_id]


def test_ties_break_by_video_id_and_order_is_deterministic():
    twins = [vid(i) for i in (5, 3, 4)]
    first = [r.video.video_id for r in rank_videos(SEED, twins)]
    assert first == sorted(first)
    shuffled = twins[:]
    random.Random(1).shuffle(shuffled)
    assert [r.video.video_id for r in rank_videos(SEED, shuffled)] == first


def test_limit_is_applied_after_ranking():
    assert len(rank_videos(SEED, [vid(i) for i in range(1, 8)], limit=3)) == 3


def test_missing_tags_are_noted_but_text_still_scored():
    item = rank_videos(SEED, [vid(1, tags=())])[0]
    assert "tags" in item.missing_fields
    assert item.factors["text"] > 0


def test_missing_topics_drop_the_factor_and_renormalise():
    item = rank_videos(SEED, [vid(1, cat="", topics=())])[0]
    assert "topic_categories" in item.missing_fields
    assert "category_topic" not in item.factors
    expected = (0.60 * item.factors["text"] + 0.15 * item.factors["duration"]) / 0.75
    assert item.score == pytest.approx(expected, abs=1e-5)


def test_zero_duration_candidate_gets_zero_credit_and_a_flag():
    item = rank_videos(SEED, [vid(1, dur=0)])[0]
    assert item.factors["duration"] == 0.0
    assert "missing_duration" in item.flags


def test_missing_seed_duration_omits_duration_for_everyone():
    seed = vid(0, dur=0)
    items = rank_videos(seed, [vid(1), vid(2, dur=0)])
    assert all("duration" not in i.factors for i in items)
    assert all("missing_duration" not in i.flags for i in items)
    assert seed_missing_fields(seed) == ("duration",)


def test_category_match_raises_the_topic_factor_to_at_least_half():
    seed = vid(0, topics=("a",))
    item = rank_videos(seed, [vid(1, topics=("b",), cat="27")])[0]
    assert item.factors["category_topic"] == 0.5


def test_200_candidates_rank_within_500_ms():
    rng = random.Random(9)
    words = ["python", "data", "model", "graph", "tree", "sort", "search", "cook", "bake", "music", "game"]
    cands = [
        vid(i, title=" ".join(rng.sample(words, 3)), tags=tuple(rng.sample(words, 2)),
            desc=" ".join(rng.sample(words, 5)), dur=rng.randint(60, 3000))
        for i in range(1, 201)
    ]
    start = time.perf_counter()
    rank_videos(SEED, cands, limit=25)
    assert time.perf_counter() - start < 0.5


# ---- channels -----------------------------------------------------------------------------
def chan(i, title="python channel", topics=("https://x/wiki/Programming",), n=4, dur=600,
         gap_days=7, desc="python tutorials"):
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    uploads = tuple(
        VideoMetadata(
            video_id=f"c{i}v{k}".ljust(11, "x"),
            title=f"python lesson {k}",
            duration_seconds=dur,
            published_at=(start + timedelta(days=k * gap_days)).isoformat(),
        )
        for k in range(n)
    )
    meta = ChannelMetadata(channel_id=f"UC{i:022d}", title=title, description=desc,
                           topic_categories=topics)
    return ChannelProfile(meta, uploads)


def test_channel_ranking_excludes_seed_and_orders_by_similarity():
    seed = chan(0)
    close = chan(1, title="python channel two")
    far = chan(2, title="cooking baking", desc="food", topics=("https://x/wiki/Food",), dur=60)
    ranked = rank_channels(seed, [seed, far, close])
    assert [r.profile.channel.channel_id for r in ranked] == [
        close.channel.channel_id, far.channel.channel_id]
    assert ranked[0].shared_topics == ("Programming",)
    assert set(ranked[0].factors) == {"text", "topics", "cadence", "avg_duration"}


def test_channel_missing_topics_and_uploads_are_renormalised():
    seed = chan(0)
    bare = ChannelProfile(
        ChannelMetadata(channel_id="UC" + "9" * 22, title="python channel", description="python"),
        (),
    )
    item = rank_channels(seed, [bare])[0]
    assert set(item.factors) == {"text"}
    assert set(item.missing_fields) == {"topic_categories", "cadence", "avg_duration"}
    assert item.score == pytest.approx(item.factors["text"], abs=1e-5)


def test_channel_cadence_needs_two_dated_uploads():
    assert chan(0, n=1).uploads_per_week is None
    assert chan(0, n=4).uploads_per_week > 0
    assert chan(0, n=0).avg_duration_seconds is None
