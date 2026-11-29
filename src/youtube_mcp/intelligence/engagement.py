"""Engagement analysis: the five views of REQ-4.3 (FR-4, ADR-0011).

Windows (REQ-4.1): current ``[T-D, T]`` and previous ``[T-2D, T-D)``. Every activity record
carries ``timestamp_source``; ``"action"`` means the real interaction time (subscription date,
playlist-item addition time) and ``"publication_fallback"`` means the video's publication date
was used because YouTube gave no action time (REQ-4.2). The report counts both so the response
can say so.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from youtube_mcp.intelligence.stats import duration_summary, topic_name
from youtube_mcp.intelligence.text import tokenize
from youtube_mcp.models import VideoMetadata

CATEGORY_NAMES = {
    "1": "Film & Animation", "2": "Autos & Vehicles", "10": "Music", "15": "Pets & Animals",
    "17": "Sports", "19": "Travel & Events", "20": "Gaming", "22": "People & Blogs",
    "23": "Comedy", "24": "Entertainment", "25": "News & Politics", "26": "Howto & Style",
    "27": "Education", "28": "Science & Technology", "29": "Nonprofits & Activism",
}
SOURCE_ACTION = "action"
SOURCE_FALLBACK = "publication_fallback"
TOP_N = 10
EMERGING_TERMS = 5
WEEKLY_MAX_WINDOW_DAYS = 120


@dataclass(frozen=True)
class ActivityRecord:
    """One interaction: a like, a subscription or a playlist addition."""

    kind: str  # "like", "subscription" or "playlist_item"
    timestamp: datetime | None
    timestamp_source: str
    channel_id: str = ""
    channel_title: str = ""
    video: VideoMetadata | None = None


def category_name(category_id: str) -> str:
    if not category_id:
        return "Unknown"
    return CATEGORY_NAMES.get(category_id, f"Category {category_id}")


def _share(count: int, total: int) -> float:
    return round(100.0 * count / total, 1) if total else 0.0


def _top_channels(records: Sequence[ActivityRecord], subscribed: set[str]) -> list[dict[str, Any]]:
    counts: Counter[str] = Counter(r.channel_id for r in records if r.channel_id)
    titles = {r.channel_id: r.channel_title for r in records if r.channel_id}
    total = sum(counts.values())
    ranked = sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:TOP_N]
    return [
        {
            "channel_id": cid,
            "channel_title": titles.get(cid, ""),
            "count": n,
            "share_pct": _share(n, total),
            "subscribed": cid in subscribed,
        }
        for cid, n in ranked
    ]


def _category_shares(records: Sequence[ActivityRecord]) -> dict[str, float]:
    videos = [r.video for r in records if r.video is not None]
    counts = Counter(category_name(v.category_id) for v in videos)
    total = sum(counts.values())
    return {name: _share(n, total) for name, n in counts.items()}


def _top_categories(records: Sequence[ActivityRecord]) -> dict[str, list[dict[str, Any]]]:
    videos = [r.video for r in records if r.video is not None]
    cat_counts = Counter(category_name(v.category_id) for v in videos)
    topic_counts = Counter(topic_name(t) for v in videos for t in v.topic_categories)

    def rows(counter: Counter[str]) -> list[dict[str, Any]]:
        total = sum(counter.values())
        ranked = sorted(counter.items(), key=lambda item: (-item[1], item[0]))[:TOP_N]
        return [{"name": n, "count": c, "share_pct": _share(c, total)} for n, c in ranked]

    return {"categories": rows(cat_counts), "topics": rows(topic_counts)}


def _bucket_key(moment: datetime, weekly: bool) -> str:
    if weekly:
        iso = moment.isocalendar()
        return f"{iso[0]}-W{iso[1]:02d}"
    return f"{moment.year}-{moment.month:02d}"


def _title_terms(records: Sequence[ActivityRecord]) -> Counter[str]:
    terms: Counter[str] = Counter()
    for record in records:
        if record.video is not None:
            terms.update(tokenize(record.video.title))
    return terms


def _emerging_terms(
    current: Sequence[ActivityRecord], previous: Sequence[ActivityRecord]
) -> list[str]:
    now_terms, before_terms = _title_terms(current), _title_terms(previous)
    now_total, before_total = sum(now_terms.values()), sum(before_terms.values())
    if not now_total:
        return []
    shifts = {
        term: count / now_total - (before_terms.get(term, 0) / before_total if before_total else 0)
        for term, count in now_terms.items()
    }
    rising = [(t, s) for t, s in shifts.items() if s > 0]
    rising.sort(key=lambda item: (-item[1], item[0]))
    return [t for t, _ in rising[:EMERGING_TERMS]]


def _durations(records: Sequence[ActivityRecord]) -> list[int]:
    return [r.video.duration_seconds for r in records if r.video is not None]


def analyze(
    records: Sequence[ActivityRecord],
    *,
    window_days: int,
    now: datetime,
    subscribed_channel_ids: Sequence[str] = (),
) -> dict[str, Any]:
    """Build the five analytical views for the current and previous windows."""
    span = timedelta(days=window_days)
    start_current = now - span
    start_previous = now - 2 * span

    current: list[ActivityRecord] = []
    previous: list[ActivityRecord] = []
    undated = 0
    for record in records:
        stamp = record.timestamp
        if stamp is None:
            undated += 1
        elif start_current <= stamp <= now:
            current.append(record)
        elif start_previous <= stamp < start_current:
            previous.append(record)

    sources = Counter(r.timestamp_source for r in [*current, *previous])
    weekly = window_days <= WEEKLY_MAX_WINDOW_DAYS
    buckets: Counter[str] = Counter(
        _bucket_key(r.timestamp, weekly) for r in current if r.timestamp is not None
    )

    cur_shares, prev_shares = _category_shares(current), _category_shares(previous)
    shifts = [
        {
            "category": name,
            "current_pct": cur_shares.get(name, 0.0),
            "previous_pct": prev_shares.get(name, 0.0),
            "delta_pct": round(cur_shares.get(name, 0.0) - prev_shares.get(name, 0.0), 1),
        }
        for name in sorted(set(cur_shares) | set(prev_shares))
    ]
    shifts.sort(key=lambda row: (-abs(row["delta_pct"]), row["category"]))

    cur_duration = duration_summary(_durations(current))
    prev_duration = duration_summary(_durations(previous))
    avg_now, avg_before = cur_duration["mean_seconds"], prev_duration["mean_seconds"]

    return {
        "window_days": window_days,
        "current_window": {"start": start_current.isoformat(), "end": now.isoformat()},
        "previous_window": {
            "start": start_previous.isoformat(),
            "end": start_current.isoformat(),
        },
        "counts": {"current": len(current), "previous": len(previous), "undated": undated},
        "timestamp_sources": {
            SOURCE_ACTION: sources.get(SOURCE_ACTION, 0),
            SOURCE_FALLBACK: sources.get(SOURCE_FALLBACK, 0),
        },
        "top_channels": _top_channels(current, set(subscribed_channel_ids)),
        "top_categories": _top_categories(current),
        "trends": {
            "granularity": "week" if weekly else "month",
            "buckets": [{"period": k, "count": buckets[k]} for k in sorted(buckets)],
            "emerging_terms": _emerging_terms(current, previous),
        },
        "duration_preferences": cur_duration,
        "period_delta": {
            "category_share_shift": shifts,
            "avg_duration_current_seconds": avg_now,
            "avg_duration_previous_seconds": avg_before,
            "avg_duration_change_seconds": round(float(avg_now) - float(avg_before), 1),
        },
    }
