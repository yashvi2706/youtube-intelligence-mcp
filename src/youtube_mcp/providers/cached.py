"""CachedProvider: serves repeat reads from the SQLite cache at zero quota units (NFR-10).

Wraps ``MeteredProvider`` so a cache hit never reaches the meter. Writes are never cached.
Video metadata is cached per ID, so a batch is served partly from cache and only the missing IDs
go upstream. TTLs: metadata 24 h, search and upload lists 6 h, user data 1 h.
"""

from __future__ import annotations

from collections.abc import Sequence

from youtube_mcp.models import (
    ChannelMetadata,
    PlaylistInfo,
    PlaylistItem,
    SearchHit,
    Subscription,
    VideoMetadata,
)
from youtube_mcp.providers.base import YouTubeProvider
from youtube_mcp.services.cache import ResponseCache


class CachedProvider(YouTubeProvider):
    def __init__(self, inner: YouTubeProvider, cache: ResponseCache) -> None:
        self._inner = inner
        self._cache = cache
        self.hits = 0
        self.misses = 0

    def _hit(self) -> None:
        self.hits += 1

    # -- public data -----------------------------------------------------------------------
    def get_videos(self, video_ids: Sequence[str]) -> list[VideoMetadata]:
        found: dict[str, VideoMetadata] = {}
        missing: list[str] = []
        for video_id in dict.fromkeys(video_ids):
            cached = self._cache.get(f"video:{video_id}")
            if cached is not None:
                found[video_id] = VideoMetadata.from_dict(cached)
                self._hit()
            else:
                missing.append(video_id)
        if missing:
            self.misses += 1
            for video in self._inner.get_videos(missing):
                found[video.video_id] = video
                self._cache.put(f"video:{video.video_id}", "metadata", video.to_dict())
        return [found[i] for i in dict.fromkeys(video_ids) if i in found]

    def get_channels(self, channel_ids: Sequence[str]) -> list[ChannelMetadata]:
        found: dict[str, ChannelMetadata] = {}
        missing: list[str] = []
        for channel_id in dict.fromkeys(channel_ids):
            cached = self._cache.get(f"channel:{channel_id}")
            if cached is not None:
                found[channel_id] = ChannelMetadata.from_dict(cached)
                self._hit()
            else:
                missing.append(channel_id)
        if missing:
            self.misses += 1
            for channel in self._inner.get_channels(missing):
                found[channel.channel_id] = channel
                self._cache.put(f"channel:{channel.channel_id}", "metadata", channel.to_dict())
        return [found[i] for i in dict.fromkeys(channel_ids) if i in found]

    def resolve_handle(self, handle: str) -> ChannelMetadata:
        key = f"handle:{handle.lower()}"
        cached = self._cache.get(key)
        if cached is not None:
            self._hit()
            return ChannelMetadata.from_dict(cached)
        self.misses += 1
        channel = self._inner.resolve_handle(handle)
        self._cache.put(key, "metadata", channel.to_dict())
        return channel

    def get_channel_uploads(self, channel_id: str, limit: int = 50) -> list[str]:
        key = f"uploads:{channel_id}:{limit}"
        cached = self._cache.get(key)
        if cached is not None:
            self._hit()
            return list(cached)
        self.misses += 1
        result = self._inner.get_channel_uploads(channel_id, limit)
        self._cache.put(key, "search", result)
        return result

    def search(self, query: str, kind: str = "video", max_results: int = 25) -> list[SearchHit]:
        key = f"search:{kind}:{max_results}:{query.strip().lower()}"
        cached = self._cache.get(key)
        if cached is not None:
            self._hit()
            return [SearchHit.from_dict(item) for item in cached]
        self.misses += 1
        result = self._inner.search(query, kind, max_results)
        self._cache.put(key, "search", [hit.to_dict() for hit in result])
        return result

    # -- signed-in user data (1 hour) ------------------------------------------------------
    def list_liked_videos(self, cap: int = 500) -> list[VideoMetadata]:
        key = f"profile:likes:{cap}"
        cached = self._cache.get(key)
        if cached is not None:
            self._hit()
            return [VideoMetadata.from_dict(item) for item in cached]
        self.misses += 1
        result = self._inner.list_liked_videos(cap)
        self._cache.put(key, "profile", [v.to_dict() for v in result])
        return result

    def list_subscriptions(self, cap: int = 500) -> list[Subscription]:
        key = f"profile:subscriptions:{cap}"
        cached = self._cache.get(key)
        if cached is not None:
            self._hit()
            return [Subscription.from_dict(item) for item in cached]
        self.misses += 1
        result = self._inner.list_subscriptions(cap)
        self._cache.put(key, "profile", [s.to_dict() for s in result])
        return result

    def list_user_playlists(self, cap: int = 500) -> list[PlaylistInfo]:
        key = f"profile:playlists:{cap}"
        cached = self._cache.get(key)
        if cached is not None:
            self._hit()
            return [PlaylistInfo.from_dict(item) for item in cached]
        self.misses += 1
        result = self._inner.list_user_playlists(cap)
        self._cache.put(key, "profile", [p.to_dict() for p in result])
        return result

    def list_playlist_items(self, playlist_id: str, cap: int = 500) -> list[PlaylistItem]:
        key = f"profile:items:{playlist_id}:{cap}"
        cached = self._cache.get(key)
        if cached is not None:
            self._hit()
            return [PlaylistItem.from_dict(item) for item in cached]
        self.misses += 1
        result = self._inner.list_playlist_items(playlist_id, cap)
        self._cache.put(key, "profile", [i.to_dict() for i in result])
        return result

    # -- writes: never cached --------------------------------------------------------------
    def create_playlist(
        self, title: str, description: str = "", privacy: str = "private"
    ) -> str:
        return self._inner.create_playlist(title, description, privacy)

    def add_playlist_item(self, playlist_id: str, video_id: str) -> None:
        self._inner.add_playlist_item(playlist_id, video_id)

    def ensure_write_access(self) -> None:
        self._inner.ensure_write_access()
