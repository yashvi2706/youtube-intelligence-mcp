"""TQ-1: five engagement views, windows and timestamp sources (REQ-4.1 to REQ-4.3)."""

from datetime import datetime, timedelta, timezone
from time import perf_counter

from youtube_mcp.intelligence.engagement import (
    SOURCE_ACTION,
    SOURCE_FALLBACK,
    ActivityRecord,
    analyze,
    category_name,
)
from youtube_mcp.models import VideoMetadata

NOW = datetime(2026, 11, 1, tzinfo=timezone.utc)


def rec(days_ago, cat="27", dur=600, ch="UC1", title="python lesson", src=SOURCE_ACTION,
        kind="playlist_item", topics=()):
    video = VideoMetadata(video_id="x" * 11, title=title, channel_id=ch, channel_title=f"T{ch}",
                          category_id=cat, duration_seconds=dur, topic_categories=topics)
    return ActivityRecord(kind, NOW - timedelta(days=days_ago), src, ch, f"T{ch}", video)


def test_zero_activity_returns_zero_summaries_not_an_error():
    report = analyze([], window_days=90, now=NOW)
    assert report["counts"] == {"current": 0, "previous": 0, "undated": 0}
    assert report["top_channels"] == []
    assert report["duration_preferences"]["count"] == 0
    assert report["trends"]["buckets"] == []


def test_window_boundaries():
    records = [
        rec(0),  # exactly T: current
        rec(90),  # exactly T-D: current
        rec(90.001),  # just before T-D: previous
        rec(180),  # exactly T-2D: previous
        rec(181),  # outside both
    ]
    counts = analyze(records, window_days=90, now=NOW)["counts"]
    assert counts["current"] == 2 and counts["previous"] == 2


def test_undated_records_are_counted_but_not_analysed():
    undated = ActivityRecord("like", None, SOURCE_FALLBACK)
    report = analyze([undated, rec(5)], window_days=90, now=NOW)
    assert report["counts"]["undated"] == 1 and report["counts"]["current"] == 1


def test_timestamp_sources_are_reported():
    report = analyze([rec(5), rec(6, src=SOURCE_FALLBACK), rec(7, src=SOURCE_FALLBACK)],
                     window_days=90, now=NOW)
    assert report["timestamp_sources"] == {SOURCE_ACTION: 1, SOURCE_FALLBACK: 2}


def test_top_channels_with_share_and_subscription_status():
    records = [rec(1, ch="UC1"), rec(2, ch="UC1"), rec(3, ch="UC2")]
    top = analyze(records, window_days=90, now=NOW, subscribed_channel_ids=["UC2"])["top_channels"]
    assert [c["channel_id"] for c in top] == ["UC1", "UC2"]
    assert top[0]["count"] == 2 and top[0]["share_pct"] == 66.7 and top[0]["subscribed"] is False
    assert top[1]["subscribed"] is True


def test_top_categories_and_topics():
    records = [rec(1, cat="27", topics=("https://x/wiki/Python_(language)",)),
               rec(2, cat="27"), rec(3, cat="24")]
    view = analyze(records, window_days=90, now=NOW)["top_categories"]
    assert view["categories"][0] == {"name": "Education", "count": 2, "share_pct": 66.7}
    assert view["topics"][0]["name"] == "Python (language)"


def test_duration_preferences_use_the_four_buckets():
    records = [rec(1, dur=120), rec(2, dur=600), rec(3, dur=1500), rec(4, dur=4000)]
    prefs = analyze(records, window_days=90, now=NOW)["duration_preferences"]
    assert prefs["buckets"] == {"under_5_min": 1, "5_to_under_20_min": 1,
                                "20_to_under_60_min": 1, "60_min_and_over": 1}
    assert prefs["count"] == 4 and prefs["median_seconds"] == 1050.0


def test_trends_use_weeks_for_short_windows_and_months_for_long_ones():
    short = analyze([rec(1), rec(2)], window_days=30, now=NOW)["trends"]
    assert short["granularity"] == "week" and "-W" in short["buckets"][0]["period"]
    long = analyze([rec(1), rec(40)], window_days=365, now=NOW)["trends"]
    assert long["granularity"] == "month" and len(long["buckets"]) == 2


def test_emerging_terms_rise_between_windows():
    current = [rec(5, title="rust ownership"), rec(6, title="rust lifetimes")]
    previous = [rec(100, title="python basics"), rec(101, title="python loops")]
    terms = analyze(current + previous, window_days=90, now=NOW)["trends"]["emerging_terms"]
    assert "rust" in terms and "python" not in terms


def test_period_delta_for_category_share_and_duration():
    current = [rec(5, cat="27", dur=1200), rec(6, cat="27", dur=1200)]
    previous = [rec(100, cat="24", dur=600), rec(101, cat="27", dur=600)]
    delta = analyze(current + previous, window_days=90, now=NOW)["period_delta"]
    shifts = {s["category"]: s for s in delta["category_share_shift"]}
    assert shifts["Education"]["delta_pct"] == 50.0
    assert shifts["Entertainment"]["delta_pct"] == -50.0
    assert delta["avg_duration_change_seconds"] == 600.0


def test_subscription_records_count_for_channels_only():
    sub = ActivityRecord("subscription", NOW - timedelta(days=3), SOURCE_ACTION, "UC5", "Five")
    report = analyze([sub], window_days=90, now=NOW)
    assert report["top_channels"][0]["channel_id"] == "UC5"
    assert report["duration_preferences"]["count"] == 0


def test_category_names():
    assert category_name("28") == "Science & Technology"
    assert category_name("") == "Unknown"
    assert category_name("99") == "Category 99"


def test_engagement_aggregation_200_records_within_500_ms():
    records = [
        rec(
            days_ago=1 + index % 89 + 90 * (index // 100),
            cat=("27", "28", "24", "10")[index % 4],
            dur=(120, 600, 1800, 4200)[index % 4],
            ch=f"UC{index % 10:02d}",
            title=f"Python lesson {index}",
            kind="like" if index % 2 == 0 else "playlist_item",
        )
        for index in range(200)
    ]
    started = perf_counter()
    report = analyze(records, window_days=90, now=NOW)
    elapsed_ms = (perf_counter() - started) * 1000
    assert report["counts"] == {"current": 100, "previous": 100, "undated": 0}
    assert report["duration_preferences"]["count"] == 100
    print(f"Engagement aggregation, 200 records: {elapsed_ms:.2f} ms")
    assert elapsed_ms <= 500, f"Aggregation took {elapsed_ms:.2f} ms"
