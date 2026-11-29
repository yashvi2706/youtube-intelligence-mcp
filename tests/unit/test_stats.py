"""TQ-1: statistics helpers (REQ-4.3 duration buckets, quartiles, timestamps)."""

import pytest

from youtube_mcp.intelligence.stats import (
    bucket_counts,
    duration_bucket,
    duration_summary,
    jaccard,
    min_max_ratio,
    parse_timestamp,
    quartiles,
    topic_name,
)


@pytest.mark.parametrize(
    ("seconds", "bucket"),
    [
        (1, "under_5_min"),
        (299, "under_5_min"),
        (300, "5_to_under_20_min"),
        (1199, "5_to_under_20_min"),
        (1200, "20_to_under_60_min"),
        (3599, "20_to_under_60_min"),
        (3600, "60_min_and_over"),
        (99999, "60_min_and_over"),
    ],
)
def test_bucket_boundaries_match_the_srs(seconds, bucket):
    assert duration_bucket(seconds) == bucket


def test_bucket_counts_has_all_four_buckets():
    counts = bucket_counts([100, 400, 400, 2000, 4000])
    assert counts == {
        "under_5_min": 1,
        "5_to_under_20_min": 2,
        "20_to_under_60_min": 1,
        "60_min_and_over": 1,
    }


def test_duration_summary_ignores_missing_durations():
    summary = duration_summary([0, 600, 1200, 1800])
    assert summary["count"] == 3
    assert summary["mean_seconds"] == 1200.0
    assert summary["median_seconds"] == 1200.0
    assert summary["iqr_seconds"] == 600.0


def test_empty_summary_is_all_zero():
    summary = duration_summary([])
    assert summary["count"] == 0 and summary["mean_seconds"] == 0.0
    assert summary["iqr_seconds"] == 0.0
    assert sum(summary["buckets"].values()) == 0


def test_quartiles_need_two_values():
    assert quartiles([5]) is None
    assert quartiles([1, 2, 3, 4, 5]) == (2.0, 4.0)


def test_parse_timestamp_variants():
    assert parse_timestamp("2026-10-01T10:00:00Z").hour == 10
    assert parse_timestamp("2026-10-01T10:00:00+02:00").hour == 8  # converted to UTC
    assert parse_timestamp("2026-10-01T10:00:00").tzinfo is not None
    for bad in (None, "", "yesterday", "2026-13-45"):
        assert parse_timestamp(bad) is None


def test_jaccard_and_ratio():
    assert jaccard(["a", "b"], ["b", "c"]) == pytest.approx(1 / 3)
    assert jaccard([], ["a"]) == 0.0
    assert min_max_ratio(100, 200) == 0.5
    assert min_max_ratio(0, 200) == 0.0


def test_topic_name():
    assert topic_name("https://en.wikipedia.org/wiki/Machine_learning") == "Machine learning"
