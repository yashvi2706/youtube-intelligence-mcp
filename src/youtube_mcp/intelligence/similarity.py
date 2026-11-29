"""Video and channel similarity scoring (FR-1, FR-2, REQ-1.3 to REQ-1.5, REQ-2.2, ADR-0006).

Video composite: ``0.60 text + 0.25 category/topic + 0.15 duration``.
Channel composite: ``0.50 text + 0.30 shared topics + 0.10 cadence + 0.10 average duration``.
A factor that cannot be computed is dropped and the remaining weights are re-normalised
(REQ-1.4); the dropped fields are listed so the response can say so. Scores are rounded to six
decimals before sorting, and ties break by ID, so output is fully deterministic (REQ-1.5).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from youtube_mcp.intelligence.stats import (
    jaccard,
    min_max_ratio,
    parse_timestamp,
    topic_name,
)
from youtube_mcp.intelligence.text import (
    cosine_similarity,
    idf_weights,
    tfidf_vector,
    weighted_term_counts,
)
from youtube_mcp.models import ChannelMetadata, VideoMetadata

VIDEO_WEIGHTS = {"text": 0.60, "category_topic": 0.25, "duration": 0.15}
CHANNEL_WEIGHTS = {"text": 0.50, "topics": 0.30, "cadence": 0.10, "avg_duration": 0.10}
CATEGORY_MATCH_FLOOR = 0.5
DECIMALS = 6


# ---- videos --------------------------------------------------------------------------------
@dataclass(frozen=True)
class ScoredVideo:
    video: VideoMetadata
    score: float
    factors: Mapping[str, float]
    flags: tuple[str, ...] = ()
    missing_fields: tuple[str, ...] = ()


def video_term_counts(video: VideoMetadata) -> dict[str, float]:
    """Title x3, tags x2, description x1 (ADR-0006)."""
    return weighted_term_counts(
        [(video.title, 3), (" ".join(video.tags), 2), (video.description, 1)]
    )


def seed_missing_fields(seed: VideoMetadata) -> tuple[str, ...]:
    """Fields the seed lacks, reported once per response (REQ-1.4)."""
    missing = []
    if not seed.tags:
        missing.append("tags")
    if not seed.topic_categories and not seed.category_id:
        missing.append("topic_categories")
    if seed.duration_seconds <= 0:
        missing.append("duration")
    return tuple(missing)


def _category_topic_score(seed: VideoMetadata, cand: VideoMetadata) -> float:
    score = jaccard(seed.topic_categories, cand.topic_categories)
    if seed.category_id and seed.category_id == cand.category_id:
        score = max(score, CATEGORY_MATCH_FLOOR)
    return score


def rank_videos(
    seed: VideoMetadata, candidates: Iterable[VideoMetadata], limit: int = 10
) -> list[ScoredVideo]:
    """Rank ``candidates`` by similarity to ``seed``; the seed itself is excluded."""
    unique: dict[str, VideoMetadata] = {}
    for cand in candidates:
        if cand.video_id != seed.video_id:
            unique.setdefault(cand.video_id, cand)
    pool = list(unique.values())

    seed_counts = video_term_counts(seed)
    counts = {cand.video_id: video_term_counts(cand) for cand in pool}
    idf = idf_weights([seed_counts, *counts.values()])
    seed_vector = tfidf_vector(seed_counts, idf)

    seed_has_topics = bool(seed.topic_categories or seed.category_id)
    seed_has_duration = seed.duration_seconds > 0

    scored: list[ScoredVideo] = []
    for cand in pool:
        factors: dict[str, float] = {
            "text": cosine_similarity(seed_vector, tfidf_vector(counts[cand.video_id], idf))
        }
        weights = {"text": VIDEO_WEIGHTS["text"]}
        flags: list[str] = []
        missing: list[str] = []

        if not cand.tags:
            missing.append("tags")
        if seed_has_topics:
            if cand.topic_categories or cand.category_id:
                factors["category_topic"] = _category_topic_score(seed, cand)
                weights["category_topic"] = VIDEO_WEIGHTS["category_topic"]
            else:
                missing.append("topic_categories")
        if seed_has_duration:
            weights["duration"] = VIDEO_WEIGHTS["duration"]
            if cand.duration_seconds > 0:
                factors["duration"] = min_max_ratio(seed.duration_seconds, cand.duration_seconds)
            else:
                factors["duration"] = 0.0
                flags.append("missing_duration")
                missing.append("duration")

        total = sum(weights.values())
        composite = sum(weights[name] * factors[name] for name in weights) / total
        scored.append(
            ScoredVideo(
                video=cand,
                score=round(composite, DECIMALS),
                factors={k: round(v, DECIMALS) for k, v in factors.items()},
                flags=tuple(flags),
                missing_fields=tuple(missing),
            )
        )
    scored.sort(key=lambda item: (-item.score, item.video.video_id))
    return scored[: max(0, limit)]


# ---- channels ------------------------------------------------------------------------------
@dataclass(frozen=True)
class ChannelProfile:
    """A channel plus its most recent uploads (up to 10), used for FR-2 scoring."""

    channel: ChannelMetadata
    uploads: tuple[VideoMetadata, ...] = ()

    @property
    def uploads_per_week(self) -> float | None:
        stamps = [parse_timestamp(v.published_at) for v in self.uploads]
        dated = sorted(s for s in stamps if s is not None)
        if len(dated) < 2:
            return None
        span_days = (dated[-1] - dated[0]).total_seconds() / 86400
        if span_days <= 0:
            return None
        return (len(dated) - 1) / span_days * 7

    @property
    def avg_duration_seconds(self) -> float | None:
        durations = [v.duration_seconds for v in self.uploads if v.duration_seconds > 0]
        return sum(durations) / len(durations) if durations else None


@dataclass(frozen=True)
class ScoredChannel:
    profile: ChannelProfile
    score: float
    factors: Mapping[str, float]
    shared_topics: tuple[str, ...] = ()
    missing_fields: tuple[str, ...] = ()


def channel_term_counts(profile: ChannelProfile) -> dict[str, float]:
    channel = profile.channel
    topic_words = " ".join(topic_name(t) for t in channel.topic_categories)
    upload_titles = " ".join(v.title for v in profile.uploads)
    return weighted_term_counts(
        [
            (channel.title, 3),
            (topic_words, 2),
            (channel.description, 1),
            (upload_titles, 1),
        ]
    )


def rank_channels(
    seed: ChannelProfile, candidates: Sequence[ChannelProfile], limit: int = 10
) -> list[ScoredChannel]:
    """Rank candidate channels by similarity to the seed channel (seed excluded)."""
    unique: dict[str, ChannelProfile] = {}
    for cand in candidates:
        if cand.channel.channel_id != seed.channel.channel_id:
            unique.setdefault(cand.channel.channel_id, cand)
    pool = list(unique.values())

    seed_counts = channel_term_counts(seed)
    counts = {p.channel.channel_id: channel_term_counts(p) for p in pool}
    idf = idf_weights([seed_counts, *counts.values()])
    seed_vector = tfidf_vector(seed_counts, idf)

    seed_topics = seed.channel.topic_categories
    seed_cadence = seed.uploads_per_week
    seed_duration = seed.avg_duration_seconds

    scored: list[ScoredChannel] = []
    for cand in pool:
        cid = cand.channel.channel_id
        factors: dict[str, float] = {
            "text": cosine_similarity(seed_vector, tfidf_vector(counts[cid], idf))
        }
        weights = {"text": CHANNEL_WEIGHTS["text"]}
        missing: list[str] = []

        if seed_topics:
            if cand.channel.topic_categories:
                factors["topics"] = jaccard(seed_topics, cand.channel.topic_categories)
                weights["topics"] = CHANNEL_WEIGHTS["topics"]
            else:
                missing.append("topic_categories")
        if seed_cadence is not None:
            cadence = cand.uploads_per_week
            if cadence is not None:
                factors["cadence"] = min_max_ratio(seed_cadence, cadence)
                weights["cadence"] = CHANNEL_WEIGHTS["cadence"]
            else:
                missing.append("cadence")
        if seed_duration is not None:
            avg = cand.avg_duration_seconds
            if avg is not None:
                factors["avg_duration"] = min_max_ratio(seed_duration, avg)
                weights["avg_duration"] = CHANNEL_WEIGHTS["avg_duration"]
            else:
                missing.append("avg_duration")

        total = sum(weights.values())
        composite = sum(weights[name] * factors[name] for name in weights) / total
        shared = sorted(set(seed_topics) & set(cand.channel.topic_categories))
        scored.append(
            ScoredChannel(
                profile=cand,
                score=round(composite, DECIMALS),
                factors={k: round(v, DECIMALS) for k, v in factors.items()},
                shared_topics=tuple(topic_name(t) for t in shared),
                missing_fields=tuple(missing),
            )
        )
    scored.sort(key=lambda item: (-item.score, item.profile.channel.channel_id))
    return scored[: max(0, limit)]
