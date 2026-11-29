"""Small statistics helpers shared by FR-4 and FR-5 (REQ-4.3, REQ-5.5, ADR-0006)."""

from __future__ import annotations

import statistics
from collections.abc import Iterable, Sequence
from datetime import datetime, timezone

# Duration buckets of REQ-4.3, in seconds: (name, inclusive lower bound, exclusive upper bound).
BUCKETS: tuple[tuple[str, int, int | None], ...] = (
    ("under_5_min", 0, 300),
    ("5_to_under_20_min", 300, 1200),
    ("20_to_under_60_min", 1200, 3600),
    ("60_min_and_over", 3600, None),
)


def duration_bucket(seconds: int) -> str:
    for name, low, high in BUCKETS:
        if seconds >= low and (high is None or seconds < high):
            return name
    return BUCKETS[0][0]


def bucket_counts(durations: Iterable[int]) -> dict[str, int]:
    counts = {name: 0 for name, _, _ in BUCKETS}
    for seconds in durations:
        counts[duration_bucket(seconds)] += 1
    return counts


def quartiles(values: Sequence[float]) -> tuple[float, float] | None:
    """(Q1, Q3) using the inclusive method; ``None`` for fewer than two values."""
    if len(values) < 2:
        return None
    q1, _, q3 = statistics.quantiles(values, n=4, method="inclusive")
    return q1, q3


def duration_summary(durations: Iterable[int]) -> dict[str, object]:
    """Mean, median, IQR and bucket counts. Zero or missing durations are ignored."""
    values = [d for d in durations if d > 0]
    quart = quartiles(values)
    return {
        "count": len(values),
        "mean_seconds": round(statistics.fmean(values), 1) if values else 0.0,
        "median_seconds": float(statistics.median(values)) if values else 0.0,
        "iqr_seconds": round(quart[1] - quart[0], 1) if quart else 0.0,
        "buckets": bucket_counts(values),
    }


def parse_timestamp(text: str | None) -> datetime | None:
    """Parse an ISO 8601 timestamp into an aware UTC datetime; ``None`` when unusable."""
    if not text:
        return None
    value = text.strip()
    if value.endswith("Z"):
        value = value[:-1] + "+00:00"
    try:
        moment = datetime.fromisoformat(value)
    except ValueError:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc)


def jaccard(a: Iterable[str], b: Iterable[str]) -> float:
    left, right = set(a), set(b)
    if not left or not right:
        return 0.0
    return len(left & right) / len(left | right)


def min_max_ratio(a: float, b: float) -> float:
    """``min / max`` of two non-negative numbers; 0.0 when either is not positive."""
    if a <= 0 or b <= 0:
        return 0.0
    return min(a, b) / max(a, b)


def topic_name(url: str) -> str:
    """Readable name of a Wikipedia-style topic category URL."""
    return url.rstrip("/").rsplit("/", 1)[-1].replace("_", " ")
