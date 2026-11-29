"""Interest profile and recommendation scoring (FR-3, REQ-3.1 to REQ-3.3).

The profile is built from the signed-in user's liked videos, playlist videos and subscribed
channel names: preferred terms, topics/categories and a typical duration range (the
interquartile range of their durations). Candidates are scored with
``0.60 text + 0.25 topic + 0.15 duration fit``; the duration factor is dropped and the weights
re-normalised when the profile has no duration range. Already liked or saved videos are excluded.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from youtube_mcp.intelligence.similarity import video_term_counts
from youtube_mcp.intelligence.stats import min_max_ratio, quartiles
from youtube_mcp.intelligence.text import (
    cosine_similarity,
    idf_weights,
    tfidf_vector,
    weighted_term_counts,
)
from youtube_mcp.models import VideoMetadata

WEIGHTS = {"text": 0.60, "topic": 0.25, "duration": 0.15}
MATCHING_TERMS_SHOWN = 3


@dataclass(frozen=True)
class UserProfile:
    term_counts: Mapping[str, float]
    topics: frozenset[str]
    duration_range: tuple[float, float] | None
    size: int

    @property
    def is_empty(self) -> bool:
        return self.size == 0


@dataclass(frozen=True)
class Recommendation:
    video: VideoMetadata
    score: float
    factors: Mapping[str, float]
    matching_terms: tuple[str, ...]
    duration_fit: str  # "within", "shorter", "longer" or "unknown"
    from_subscription: bool


def _topic_keys(video: VideoMetadata) -> set[str]:
    keys = set(video.topic_categories)
    if video.category_id:
        keys.add(f"category:{video.category_id}")
    return keys


def build_profile(
    videos: Iterable[VideoMetadata], subscription_titles: Iterable[str] = ()
) -> UserProfile:
    """Aggregate the user's own videos and subscriptions into a profile (REQ-3.1)."""
    totals: Counter[str] = Counter()
    topics: set[str] = set()
    durations: list[float] = []
    size = 0
    for video in videos:
        size += 1
        for term, count in video_term_counts(video).items():
            totals[term] += count
        topics |= _topic_keys(video)
        if video.duration_seconds > 0:
            durations.append(float(video.duration_seconds))
    for title in subscription_titles:
        size += 1
        for term, count in weighted_term_counts([(title, 1)]).items():
            totals[term] += count
    spread = quartiles(durations)
    if spread is None and durations:
        spread = (durations[0] * 0.75, durations[0] * 1.25)
    return UserProfile(dict(totals), frozenset(topics), spread, size)


def _duration_fit(profile: UserProfile, seconds: int) -> tuple[str, float | None]:
    if profile.duration_range is None or seconds <= 0:
        return "unknown", None
    low, high = profile.duration_range
    if low <= seconds <= high:
        return "within", 1.0
    if seconds < low:
        return "shorter", min_max_ratio(seconds, low)
    return "longer", min_max_ratio(seconds, high)


def recommend(
    profile: UserProfile,
    candidates: Iterable[VideoMetadata],
    *,
    excluded_ids: Iterable[str] = (),
    subscribed_channel_ids: Iterable[str] = (),
    limit: int = 10,
) -> list[Recommendation]:
    """Score and rank unseen candidates for the user (REQ-3.3 dedup applied)."""
    excluded = set(excluded_ids)
    subscribed = set(subscribed_channel_ids)
    pool: dict[str, VideoMetadata] = {}
    for video in candidates:
        if video.video_id not in excluded:
            pool.setdefault(video.video_id, video)

    counts = {vid: video_term_counts(v) for vid, v in pool.items()}
    idf = idf_weights([dict(profile.term_counts), *counts.values()])
    profile_vector = tfidf_vector(profile.term_counts, idf)

    results: list[Recommendation] = []
    for vid, video in pool.items():
        vector = tfidf_vector(counts[vid], idf)
        keys = _topic_keys(video)
        factors = {
            "text": cosine_similarity(profile_vector, vector),
            "topic": len(keys & profile.topics) / len(keys) if keys else 0.0,
        }
        weights = {"text": WEIGHTS["text"], "topic": WEIGHTS["topic"]}
        fit_name, fit_value = _duration_fit(profile, video.duration_seconds)
        if fit_value is not None:
            factors["duration"] = fit_value
            weights["duration"] = WEIGHTS["duration"]
        composite = sum(weights[n] * factors[n] for n in weights) / sum(weights.values())

        shared = sorted(
            (t for t in vector if t in profile_vector),
            key=lambda t: (-(vector[t] * profile_vector[t]), t),
        )
        results.append(
            Recommendation(
                video=video,
                score=round(composite, 6),
                factors={k: round(v, 6) for k, v in factors.items()},
                matching_terms=tuple(shared[:MATCHING_TERMS_SHOWN]),
                duration_fit=fit_name,
                from_subscription=video.channel_id in subscribed,
            )
        )
    results.sort(key=lambda r: (-r.score, r.video.video_id))
    return results[: max(0, limit)]


def profile_top_terms(profile: UserProfile, count: int = 5) -> list[str]:
    """Most prominent profile terms (for display)."""
    ranked: Sequence[tuple[str, float]] = sorted(
        profile.term_counts.items(), key=lambda item: (-item[1], item[0])
    )
    return [term for term, _ in ranked[:count]]
