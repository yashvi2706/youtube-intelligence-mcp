"""Playlist constraint solver (FR-5, REQ-5.2, ADR-0007).

Also holds the hard filters of REQ-5.1, topic relevance (REQ-5.6) and the playlist summary
(REQ-5.5).

Chooses the subset of candidate videos with the highest total relevance whose total duration
stays within the cap, using exact 0/1 knapsack dynamic programming.

Durations are rounded *up* to whole ``granularity``-second units before solving and the cap is
rounded *down*, so the real total duration can never exceed the cap (REQ-5.2).
Every candidate gets one extra micro-unit of value, so a zero-relevance video still counts
and a non-empty answer exists whenever any single video fits. The result is deterministic:
candidates are ordered by relevance (descending) then video ID, and a later candidate replaces
an earlier choice only when it is strictly better.
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any

from youtube_mcp.intelligence.stats import bucket_counts
from youtube_mcp.intelligence.text import (
    cosine_similarity,
    idf_weights,
    tfidf_vector,
    weighted_term_counts,
)
from youtube_mcp.models import VideoMetadata

DEFAULT_GRANULARITY_SECONDS = 15
_RELEVANCE_SCALE = 1_000_000


@dataclass(frozen=True)
class Candidate:
    video_id: str
    relevance: float
    duration_seconds: int


def total_duration_seconds(selected: Iterable[Candidate]) -> int:
    return sum(c.duration_seconds for c in selected)


def _relevance_units(relevance: float) -> int:
    bounded = max(0.0, min(1.0, float(relevance)))
    return int(round(bounded * _RELEVANCE_SCALE)) + 1


def select_playlist(
    candidates: Iterable[Candidate],
    max_total_seconds: int,
    max_video_seconds: int,
    granularity: int = DEFAULT_GRANULARITY_SECONDS,
) -> list[Candidate]:
    """Return the best compliant subset, or an empty list when none fits.

    The caller maps an empty list to ``NO_COMPLIANT_PLAYLIST``. Candidates with a missing or
    zero duration, or longer than ``max_video_seconds``, are discarded. Duplicate video IDs are
    collapsed to the first occurrence after ordering.
    """
    if granularity <= 0:
        raise ValueError("granularity must be positive")
    if max_total_seconds <= 0 or max_video_seconds <= 0:
        return []

    ordered = sorted(candidates, key=lambda c: (-c.relevance, c.video_id))
    capacity = max_total_seconds // granularity

    items: list[tuple[Candidate, int, int]] = []
    seen: set[str] = set()
    for cand in ordered:
        if cand.video_id in seen:
            continue
        if cand.duration_seconds <= 0 or cand.duration_seconds > max_video_seconds:
            continue
        weight = math.ceil(cand.duration_seconds / granularity)
        if weight > capacity:
            continue
        seen.add(cand.video_id)
        items.append((cand, weight, _relevance_units(cand.relevance)))

    if not items:
        return []

    best = [0] * (capacity + 1)
    took = [[False] * (capacity + 1) for _ in items]
    for index, (_, weight, value) in enumerate(items):
        row = took[index]
        for cap in range(capacity, weight - 1, -1):
            candidate_value = best[cap - weight] + value
            if candidate_value > best[cap]:
                best[cap] = candidate_value
                row[cap] = True

    chosen: list[Candidate] = []
    cap = capacity
    for index in range(len(items) - 1, -1, -1):
        if took[index][cap]:
            cand, weight, _ = items[index]
            chosen.append(cand)
            cap -= weight
    chosen.reverse()
    return chosen


# ---- hard filters, relevance and summary ---------------------------------------------------
def normalize_language(tag: str) -> str:
    """``"en-US"`` or ``"en_GB"`` becomes ``"en"``; empty stays empty."""
    return tag.strip().lower().replace("_", "-").split("-")[0] if tag else ""


def video_language(video: VideoMetadata) -> str:
    """Default audio language, falling back to the default metadata language (REQ-5.1)."""
    return normalize_language(video.default_audio_language or video.default_language)


def filter_videos(
    videos: Iterable[VideoMetadata],
    *,
    max_video_seconds: int,
    language: str,
    allow_unknown_language: bool = False,
) -> list[VideoMetadata]:
    """Drop videos that break a hard constraint (REQ-5.1).

    Removed: zero or missing duration (live streams), longer than ``max_video_seconds``, a
    language other than ``language``, and unknown language unless explicitly allowed.
    """
    kept: list[VideoMetadata] = []
    seen: set[str] = set()
    for video in videos:
        if video.video_id in seen:
            continue
        seen.add(video.video_id)
        if video.duration_seconds <= 0 or video.duration_seconds > max_video_seconds:
            continue
        found = video_language(video)
        if found:
            if found != language:
                continue
        elif not allow_unknown_language:
            continue
        kept.append(video)
    return kept


def topic_relevance(topic: str, videos: Sequence[VideoMetadata]) -> dict[str, float]:
    """Cosine relevance in [0, 1] of each video to the requested topic (REQ-5.6)."""
    topic_counts = weighted_term_counts([(topic, 1)])
    docs = {
        v.video_id: weighted_term_counts(
            [(v.title, 3), (" ".join(v.tags), 2), (v.description, 1)]
        )
        for v in videos
    }
    idf = idf_weights([topic_counts, *docs.values()])
    topic_vector = tfidf_vector(topic_counts, idf)
    return {
        video_id: round(cosine_similarity(topic_vector, tfidf_vector(counts, idf)), 6)
        for video_id, counts in docs.items()
    }


def summarize_playlist(videos: Sequence[VideoMetadata]) -> dict[str, Any]:
    """Total, mean and median duration, unique channels, categories, buckets (REQ-5.5)."""
    durations = [v.duration_seconds for v in videos if v.duration_seconds > 0]
    categories: dict[str, int] = {}
    for video in videos:
        key = video.category_id or "unknown"
        categories[key] = categories.get(key, 0) + 1
    return {
        "video_count": len(videos),
        "total_seconds": sum(durations),
        "mean_seconds": round(statistics.fmean(durations), 1) if durations else 0.0,
        "median_seconds": float(statistics.median(durations)) if durations else 0.0,
        "unique_channels": len({v.channel_id for v in videos if v.channel_id}),
        "category_distribution": dict(sorted(categories.items())),
        "duration_buckets": bucket_counts(durations),
        "videos_without_duration": len(videos) - len(durations),
    }
