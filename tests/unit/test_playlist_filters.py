"""TQ-1: REQ-5.1 hard filters, REQ-5.6 relevance and REQ-5.5 summary."""

import pytest

from youtube_mcp.intelligence.playlist import (
    filter_videos,
    normalize_language,
    summarize_playlist,
    topic_relevance,
    video_language,
)
from youtube_mcp.models import VideoMetadata


def v(i, dur=600, lang="en", audio="", title="python tutorial", ch="UC1", cat="27",
      tags=("python",)):
    return VideoMetadata(video_id=f"v{i:010d}", title=title, channel_id=ch, category_id=cat,
                         duration_seconds=dur, default_language=lang,
                         default_audio_language=audio, tags=tags)


@pytest.mark.parametrize(("raw", "norm"), [("en-US", "en"), ("EN", "en"), ("hi_IN", "hi"),
                                           ("", ""), (" fr ", "fr")])
def test_normalize_language(raw, norm):
    assert normalize_language(raw) == norm


def test_audio_language_wins_over_metadata_language():
    assert video_language(v(1, lang="en", audio="hi")) == "hi"
    assert video_language(v(2, lang="en", audio="")) == "en"
    assert video_language(v(3, lang="", audio="")) == ""


def test_hard_filters():
    videos = [
        v(1),  # ok
        v(2, dur=1500),  # too long
        v(3, dur=0),  # live stream
        v(4, lang="hi"),  # wrong language
        v(5, lang=""),  # unknown language
        v(6, lang="en", audio="hi"),  # audio language differs
        v(1),  # duplicate
    ]
    kept = filter_videos(videos, max_video_seconds=1200, language="en")
    assert [x.video_id for x in kept] == [v(1).video_id]


def test_unknown_language_allowed_only_on_request():
    videos = [v(1, lang=""), v(2, lang="hi")]
    kept = filter_videos(videos, max_video_seconds=1200, language="en", allow_unknown_language=True)
    assert [x.video_id for x in kept] == [v(1, lang="").video_id]


def test_max_video_limit_is_inclusive():
    kept = filter_videos([v(1, dur=1200)], max_video_seconds=1200, language="en")
    assert len(kept) == 1


def test_topic_relevance_orders_on_topic_first_and_is_bounded():
    videos = [v(1, title="python decorators", tags=("python",)),
              v(2, title="pasta recipe", tags=("food",))]
    scores = topic_relevance("python decorators", videos)
    assert scores[videos[0].video_id] > scores[videos[1].video_id]
    assert all(0.0 <= s <= 1.0 for s in scores.values())
    assert scores[videos[1].video_id] == 0.0


def test_summary_covers_every_req_5_5_figure():
    videos = [v(1, dur=300, ch="UC1"), v(2, dur=900, ch="UC2", cat="28"),
              v(3, dur=3900, ch="UC2"), v(4, dur=0, ch="UC3")]
    summary = summarize_playlist(videos)
    assert summary["video_count"] == 4
    assert summary["total_seconds"] == 5100
    assert summary["mean_seconds"] == 1700.0
    assert summary["median_seconds"] == 900.0
    assert summary["unique_channels"] == 3
    assert summary["category_distribution"] == {"27": 3, "28": 1}
    assert summary["duration_buckets"]["60_min_and_over"] == 1
    assert summary["videos_without_duration"] == 1


def test_empty_summary():
    summary = summarize_playlist([])
    assert summary["total_seconds"] == 0 and summary["unique_channels"] == 0
