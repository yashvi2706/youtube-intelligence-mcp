"""FixtureProvider: serves recorded, synthetic JSON offline (TQ-5, NFR-1, ADR-0002).

Reads ``videos.json``, ``channels.json``, ``uploads.json`` and ``user.json`` from the fixtures
directory (default ``tests/fixtures``). Data is entirely synthetic and contains no real user
data (SEC-5). Search is a deterministic term-overlap ranking, so identical queries always give
identical results. Failures can be injected by tests with ``fail=...``.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from youtube_mcp.durations import parse_iso8601_duration
from youtube_mcp.errors import (
    ChannelNotFound,
    InvalidParameter,
    ReauthRequired,
    UpstreamUnavailable,
    YoutubeChannelRequired,
)
from youtube_mcp.intelligence.text import tokenize
from youtube_mcp.models import (
    ChannelMetadata,
    PlaylistInfo,
    PlaylistItem,
    SearchHit,
    Subscription,
    VideoMetadata,
)
from youtube_mcp.providers.base import YouTubeProvider


def _load(directory: Path, name: str) -> Any:
    return json.loads((directory / name).read_text(encoding="utf-8"))


def _video(raw: Mapping[str, Any]) -> VideoMetadata:
    try:
        seconds = parse_iso8601_duration(raw.get("duration", ""))
    except ValueError:
        seconds = 0
    return VideoMetadata(
        video_id=raw["video_id"],
        title=raw.get("title", ""),
        channel_id=raw.get("channel_id", ""),
        channel_title=raw.get("channel_title", ""),
        description=raw.get("description", ""),
        tags=tuple(raw.get("tags", ())),
        category_id=raw.get("category_id", ""),
        topic_categories=tuple(raw.get("topic_categories", ())),
        duration_seconds=seconds,
        published_at=raw.get("published_at", ""),
        default_language=raw.get("default_language", ""),
        default_audio_language=raw.get("default_audio_language", ""),
    )


class FixtureProvider(YouTubeProvider):
    def __init__(
        self,
        directory: Path | str,
        *,
        signed_in: bool = True,
        write_scope: bool = True,
        has_channel: bool = True,
        fail: Mapping[str, Exception] | None = None,
        fail_insert_from: int | None = None,
    ) -> None:
        """Test hooks for recorded error cases (TQ-4).

        ``fail`` maps a method name to an exception raised on every call of that method.
        ``fail_insert_from=k`` makes ``add_playlist_item`` raise from its ``k``-th call on, to
        simulate a write that fails part-way through playlist creation (REQ-5.8).
        """
        base = Path(directory)
        self._videos = {v["video_id"]: _video(v) for v in _load(base, "videos.json")}
        self._channels: dict[str, ChannelMetadata] = {}
        for raw in _load(base, "channels.json"):
            self._channels[raw["channel_id"]] = ChannelMetadata(
                channel_id=raw["channel_id"],
                title=raw.get("title", ""),
                handle=raw.get("handle", ""),
                description=raw.get("description", ""),
                subscriber_count=raw.get("subscriber_count"),
                subscriber_count_hidden=bool(raw.get("subscriber_count_hidden", False)),
                topic_categories=tuple(raw.get("topic_categories", ())),
                uploads_playlist_id="UU" + raw["channel_id"][2:],
            )
        self._uploads: dict[str, list[str]] = _load(base, "uploads.json")
        user = _load(base, "user.json")
        self._likes: list[str] = list(user.get("likes", []))
        self._subs = [Subscription(**s) for s in user.get("subscriptions", [])]
        self._playlists: dict[str, dict[str, Any]] = {
            p["playlist_id"]: p for p in user.get("playlists", [])
        }
        self.signed_in = signed_in
        self.write_scope = write_scope
        self.has_channel = has_channel
        self._fail = dict(fail or {})
        self._fail_insert_from = fail_insert_from
        self.calls: list[str] = []  # method names, for "zero provider calls" assertions
        self.created_playlists: dict[str, dict[str, Any]] = {}
        self._write_calls = 0

    # -- helpers ---------------------------------------------------------------------------
    def _enter(self, method: str) -> None:
        self.calls.append(method)
        failure = self._fail.get(method)
        if failure is not None:
            raise failure

    def _need_user(self) -> None:
        if not self.signed_in:
            raise ReauthRequired("No valid Google authorisation is stored.")

    def ensure_write_access(self) -> None:
        self._need_user()
        if not self.write_scope:
            raise ReauthRequired("The stored authorisation does not include write access.")

    # -- public data -----------------------------------------------------------------------
    def get_videos(self, video_ids: Sequence[str]) -> list[VideoMetadata]:
        self._enter("get_videos")
        return [self._videos[i] for i in video_ids if i in self._videos]

    def get_channels(self, channel_ids: Sequence[str]) -> list[ChannelMetadata]:
        self._enter("get_channels")
        return [self._channels[i] for i in channel_ids if i in self._channels]

    def resolve_handle(self, handle: str) -> ChannelMetadata:
        self._enter("resolve_handle")
        for channel in self._channels.values():
            if channel.handle.lower() == handle.lower():
                return channel
        raise ChannelNotFound("No channel matches that handle.")

    def get_channel_uploads(self, channel_id: str, limit: int = 50) -> list[str]:
        self._enter("get_channel_uploads")
        return list(self._uploads.get(channel_id, []))[:limit]

    def search(self, query: str, kind: str = "video", max_results: int = 25) -> list[SearchHit]:
        self._enter("search")
        terms = set(tokenize(query))
        scored: list[tuple[int, str]] = []
        if kind == "channel":
            for channel in self._channels.values():
                words = set(tokenize(f"{channel.title} {channel.description}"))
                words |= {w for t in channel.topic_categories for w in tokenize(t)}
                overlap = len(terms & words)
                if overlap:
                    scored.append((overlap, channel.channel_id))
        else:
            for video in self._videos.values():
                words = set(tokenize(f"{video.title} {' '.join(video.tags)} {video.description}"))
                overlap = len(terms & words)
                if overlap:
                    scored.append((overlap, video.video_id))
        scored.sort(key=lambda item: (-item[0], item[1]))
        return [SearchHit(kind, item_id) for _, item_id in scored[:max_results]]

    # -- signed-in user data ---------------------------------------------------------------
    def list_liked_videos(self, cap: int = 500) -> list[VideoMetadata]:
        self._enter("list_liked_videos")
        self._need_user()
        return [self._videos[i] for i in self._likes if i in self._videos][:cap]

    def list_subscriptions(self, cap: int = 500) -> list[Subscription]:
        self._enter("list_subscriptions")
        self._need_user()
        return list(self._subs)[:cap]

    def list_user_playlists(self, cap: int = 500) -> list[PlaylistInfo]:
        self._enter("list_user_playlists")
        self._need_user()
        infos = [
            PlaylistInfo(p["playlist_id"], p.get("title", ""), len(p.get("items", [])))
            for p in self._playlists.values()
        ]
        return infos[:cap]

    def list_playlist_items(self, playlist_id: str, cap: int = 500) -> list[PlaylistItem]:
        self._enter("list_playlist_items")
        playlist = self._playlists.get(playlist_id) or self.created_playlists.get(playlist_id)
        if playlist is None:
            raise InvalidParameter("The playlist was not found or is private.")
        if playlist_id in self.created_playlists:
            self._need_user()
        return [PlaylistItem(**i) for i in playlist.get("items", [])][:cap]

    # -- writes ----------------------------------------------------------------------------
    def create_playlist(
        self, title: str, description: str = "", privacy: str = "private"
    ) -> str:
        self._enter("create_playlist")
        self.ensure_write_access()
        if not self.has_channel:
            raise YoutubeChannelRequired("This Google account has no YouTube channel.")
        playlist_id = f"PLfixture{len(self.created_playlists) + 1:04d}"
        self.created_playlists[playlist_id] = {
            "title": title,
            "description": description,
            "privacy": privacy,
            "items": [],
        }
        return playlist_id

    def add_playlist_item(self, playlist_id: str, video_id: str) -> None:
        self._enter("add_playlist_item")
        self.ensure_write_access()
        self._write_calls += 1
        if self._fail_insert_from is not None and self._write_calls >= self._fail_insert_from:
            raise UpstreamUnavailable("Simulated failure while inserting a video.")
        self.created_playlists[playlist_id]["items"].append(
            {"video_id": video_id, "added_at": "2026-01-01T00:00:00Z"}
        )

