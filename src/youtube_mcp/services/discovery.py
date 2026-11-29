"""Use cases for FR-1 to FR-4: gather candidates through a provider, then score (REQ-1.2 etc.).

These functions only talk to a ``YouTubeProvider`` (never a concrete one), respect the fan-out
limits that the quota estimator budgets for, and return domain objects. Sanitising and formatting
for the client happens in the tool layer.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime

from youtube_mcp.errors import ChannelNotFound, InsufficientProfileData, VideoNotFoundOrPrivate
from youtube_mcp.intelligence.engagement import (
    SOURCE_ACTION,
    SOURCE_FALLBACK,
    ActivityRecord,
    analyze,
)
from youtube_mcp.intelligence.recommend import (
    Recommendation,
    build_profile,
    profile_top_terms,
    recommend,
)
from youtube_mcp.intelligence.similarity import (
    ChannelProfile,
    ScoredChannel,
    ScoredVideo,
    channel_term_counts,
    rank_channels,
    rank_videos,
    video_term_counts,
)
from youtube_mcp.intelligence.stats import parse_timestamp
from youtube_mcp.intelligence.text import distinctive_terms, tfidf_vector
from youtube_mcp.models import ChannelMetadata, PlaylistItem, Subscription, VideoMetadata
from youtube_mcp.providers.base import YouTubeProvider
from youtube_mcp.services.quota import (
    BATCH_SIZE,
    DEFAULT_ITEM_CAP,
    PLAYLIST_ITEMS_PER_PLAYLIST,
    RECOMMEND_PLAYLISTS_SCANNED,
    RECOMMEND_SUBSCRIPTIONS_SCANNED,
    SEED_UPLOADS,
    SIMILAR_CHANNEL_CANDIDATES,
    SIMILAR_CHANNEL_UPLOADS,
    UPLOADS_PER_CHANNEL,
)
from youtube_mcp.validation import ChannelRef

QUERY_TERMS = 5
SEARCH_RESULTS = 50


def fetch_videos(provider: YouTubeProvider, ids: Iterable[str]) -> dict[str, VideoMetadata]:
    """Fetch details in batches of at most 50 IDs per call (REQ-1.2); order preserved."""
    unique = list(dict.fromkeys(ids))
    found: dict[str, VideoMetadata] = {}
    for start in range(0, len(unique), BATCH_SIZE):
        for video in provider.get_videos(unique[start : start + BATCH_SIZE]):
            found[video.video_id] = video
    return {i: found[i] for i in unique if i in found}


# ---- FR-1 ----------------------------------------------------------------------------------
@dataclass(frozen=True)
class SimilarVideos:
    seed: VideoMetadata
    items: list[ScoredVideo]
    candidates_considered: int


def find_similar_videos(provider: YouTubeProvider, seed_id: str, limit: int) -> SimilarVideos:
    seeds = provider.get_videos([seed_id])
    if not seeds:
        raise VideoNotFoundOrPrivate("The video was not found, or it is private or deleted.")
    seed = seeds[0]

    upload_ids = (
        provider.get_channel_uploads(seed.channel_id, SEED_UPLOADS) if seed.channel_id else []
    )
    terms = distinctive_terms(tfidf_vector(video_term_counts(seed), {}), QUERY_TERMS)
    search_ids = (
        [hit.item_id for hit in provider.search(" ".join(terms), "video", SEARCH_RESULTS)]
        if terms
        else []
    )
    candidate_ids = [i for i in dict.fromkeys([*upload_ids, *search_ids]) if i != seed.video_id]
    details = fetch_videos(provider, candidate_ids)
    ranked = rank_videos(seed, details.values(), limit)
    return SimilarVideos(seed, ranked, len(details))


# ---- FR-2 ----------------------------------------------------------------------------------
@dataclass(frozen=True)
class SimilarChannels:
    seed: ChannelMetadata
    items: list[ScoredChannel]
    candidates_considered: int


def find_similar_channels(
    provider: YouTubeProvider, ref: ChannelRef, limit: int
) -> SimilarChannels:
    if ref.kind == "handle":
        seed = provider.resolve_handle(ref.value)
    else:
        found = provider.get_channels([ref.value])
        if not found:
            raise ChannelNotFound("No channel matches that ID.")
        seed = found[0]

    seed_upload_ids = provider.get_channel_uploads(seed.channel_id, SIMILAR_CHANNEL_UPLOADS)
    seed_uploads = fetch_videos(provider, seed_upload_ids)
    seed_profile = ChannelProfile(seed, tuple(seed_uploads.values()))

    terms = distinctive_terms(tfidf_vector(channel_term_counts(seed_profile), {}), QUERY_TERMS)
    hits = (
        provider.search(" ".join(terms), "channel", SIMILAR_CHANNEL_CANDIDATES) if terms else []
    )
    candidate_ids = [h.item_id for h in hits if h.item_id != seed.channel_id]
    candidate_ids = candidate_ids[:SIMILAR_CHANNEL_CANDIDATES]
    channels = provider.get_channels(candidate_ids) if candidate_ids else []

    uploads_by_channel = {
        c.channel_id: provider.get_channel_uploads(c.channel_id, SIMILAR_CHANNEL_UPLOADS)
        for c in channels
    }
    all_ids = [i for ids in uploads_by_channel.values() for i in ids]
    details = fetch_videos(provider, all_ids)
    profiles = [
        ChannelProfile(
            c, tuple(details[i] for i in uploads_by_channel[c.channel_id] if i in details)
        )
        for c in channels
    ]
    return SimilarChannels(seed, rank_channels(seed_profile, profiles, limit), len(profiles))


# ---- FR-3 ----------------------------------------------------------------------------------
@dataclass(frozen=True)
class Recommendations:
    items: list[Recommendation]
    profile_size: int
    profile_terms: list[str]
    candidates_considered: int


def _read_user_data(
    provider: YouTubeProvider, cap: int
) -> tuple[list[VideoMetadata], list[Subscription], dict[str, list[PlaylistItem]]]:
    """Likes, subscriptions and (up to 10) playlists with their first 50 item IDs."""
    likes = provider.list_liked_videos(cap)
    subs = provider.list_subscriptions(cap)
    playlist_items: dict[str, list[PlaylistItem]] = {}
    for playlist in provider.list_user_playlists(cap)[:RECOMMEND_PLAYLISTS_SCANNED]:
        playlist_items[playlist.playlist_id] = provider.list_playlist_items(
            playlist.playlist_id, PLAYLIST_ITEMS_PER_PLAYLIST
        )
    return likes, subs, playlist_items


def recommend_videos(
    provider: YouTubeProvider,
    limit: int,
    focus_topic: str | None = None,
    cap: int = DEFAULT_ITEM_CAP,
) -> Recommendations:
    likes, subs, playlist_items = _read_user_data(provider, cap)
    liked_ids = {v.video_id for v in likes}
    saved_ids = {i.video_id for items in playlist_items.values() for i in items}
    if not likes and not subs and not saved_ids:
        raise InsufficientProfileData("The account has no likes, subscriptions or playlist items.")

    saved_videos = fetch_videos(provider, [i for i in saved_ids if i not in liked_ids])
    profile = build_profile([*likes, *saved_videos.values()], [s.title for s in subs if s.title])

    recent = sorted(subs, key=lambda s: (s.subscribed_at, s.channel_id), reverse=True)
    candidate_ids: list[str] = []
    for sub in recent[:RECOMMEND_SUBSCRIPTIONS_SCANNED]:
        candidate_ids += provider.get_channel_uploads(sub.channel_id, UPLOADS_PER_CHANNEL)
    if focus_topic:
        candidate_ids += [h.item_id for h in provider.search(focus_topic, "video", SEARCH_RESULTS)]
    seen = liked_ids | saved_ids
    candidates = fetch_videos(provider, [i for i in candidate_ids if i not in seen])

    items = recommend(
        profile,
        candidates.values(),
        excluded_ids=seen,
        subscribed_channel_ids=[s.channel_id for s in subs],
        limit=limit,
    )
    return Recommendations(items, profile.size, profile_top_terms(profile), len(candidates))


# ---- FR-4 ----------------------------------------------------------------------------------
def analyze_engagement(
    provider: YouTubeProvider,
    window_days: int,
    now: datetime,
    cap: int = DEFAULT_ITEM_CAP,
) -> dict[str, object]:
    likes, subs, playlist_items = _read_user_data(provider, cap)
    added_at: dict[str, str] = {}
    for items in playlist_items.values():
        for item in items:
            added_at.setdefault(item.video_id, item.added_at)
    known = {v.video_id: v for v in likes}
    saved = fetch_videos(provider, [i for i in added_at if i not in known])

    records: list[ActivityRecord] = []
    for video in likes:  # ADR-0011: no like time is available, so publication date is used
        records.append(
            ActivityRecord(
                "like", parse_timestamp(video.published_at), SOURCE_FALLBACK,
                video.channel_id, video.channel_title, video,
            )
        )
    for sub in subs:
        records.append(
            ActivityRecord(
                "subscription", parse_timestamp(sub.subscribed_at), SOURCE_ACTION,
                sub.channel_id, sub.title, None,
            )
        )
    for video_id, stamp in added_at.items():
        video = known.get(video_id) or saved.get(video_id)
        if video is None:
            continue
        records.append(
            ActivityRecord(
                "playlist_item", parse_timestamp(stamp), SOURCE_ACTION,
                video.channel_id, video.channel_title, video,
            )
        )
    return analyze(
        records,
        window_days=window_days,
        now=now,
        subscribed_channel_ids=[s.channel_id for s in subs],
    )

