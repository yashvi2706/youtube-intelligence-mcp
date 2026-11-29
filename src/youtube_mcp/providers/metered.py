"""MeteredProvider: charges the quota ledger for every call that reaches YouTube (ADR-0002/4).

Sits between ``CachedProvider`` (outside) and the real or fixture provider (inside), so cache
hits are never charged. Fixed-cost calls are charged *before* the call, so a request can never
spend more than its reservation. Paged list calls are charged one page up front and the
remaining pages after the result size is known. A ``QuotaExceeded`` answer from YouTube marks the
day's budget as exhausted.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import TypeVar

from youtube_mcp.errors import QuotaExceeded
from youtube_mcp.models import (
    ChannelMetadata,
    PlaylistInfo,
    PlaylistItem,
    SearchHit,
    Subscription,
    VideoMetadata,
)
from youtube_mcp.providers.base import YouTubeProvider
from youtube_mcp.services.quota import COST_LIST, COST_SEARCH, COST_WRITE, QuotaLedger, pages

T = TypeVar("T")


class MeteredProvider(YouTubeProvider):
    def __init__(self, inner: YouTubeProvider, ledger: QuotaLedger) -> None:
        self._inner = inner
        self._ledger = ledger

    def _run(self, units: int, call: Callable[[], T]) -> T:
        self._ledger.charge(units)
        try:
            return call()
        except QuotaExceeded:
            self._ledger.mark_exhausted()
            raise

    def _run_paged(self, call: Callable[[], list[T]]) -> list[T]:
        result = self._run(COST_LIST, call)
        extra = pages(len(result)) - 1
        if extra > 0:
            self._ledger.charge(extra * COST_LIST)
        return result

    # -- public data -----------------------------------------------------------------------
    def get_videos(self, video_ids: Sequence[str]) -> list[VideoMetadata]:
        if not video_ids:
            return []
        return self._run(
            pages(len(video_ids)) * COST_LIST, lambda: self._inner.get_videos(video_ids)
        )

    def get_channels(self, channel_ids: Sequence[str]) -> list[ChannelMetadata]:
        if not channel_ids:
            return []
        return self._run(
            pages(len(channel_ids)) * COST_LIST, lambda: self._inner.get_channels(channel_ids)
        )

    def resolve_handle(self, handle: str) -> ChannelMetadata:
        return self._run(COST_LIST, lambda: self._inner.resolve_handle(handle))

    def get_channel_uploads(self, channel_id: str, limit: int = 50) -> list[str]:
        return self._run(
            pages(limit) * COST_LIST, lambda: self._inner.get_channel_uploads(channel_id, limit)
        )

    def search(self, query: str, kind: str = "video", max_results: int = 25) -> list[SearchHit]:
        return self._run(COST_SEARCH, lambda: self._inner.search(query, kind, max_results))

    # -- signed-in user data ---------------------------------------------------------------
    def list_liked_videos(self, cap: int = 500) -> list[VideoMetadata]:
        return self._run_paged(lambda: self._inner.list_liked_videos(cap))

    def list_subscriptions(self, cap: int = 500) -> list[Subscription]:
        return self._run_paged(lambda: self._inner.list_subscriptions(cap))

    def list_user_playlists(self, cap: int = 500) -> list[PlaylistInfo]:
        return self._run_paged(lambda: self._inner.list_user_playlists(cap))

    def list_playlist_items(self, playlist_id: str, cap: int = 500) -> list[PlaylistItem]:
        return self._run_paged(lambda: self._inner.list_playlist_items(playlist_id, cap))

    # -- writes ----------------------------------------------------------------------------
    def create_playlist(
        self, title: str, description: str = "", privacy: str = "private"
    ) -> str:
        return self._run(
            COST_WRITE, lambda: self._inner.create_playlist(title, description, privacy)
        )

    def add_playlist_item(self, playlist_id: str, video_id: str) -> None:
        self._run(COST_WRITE, lambda: self._inner.add_playlist_item(playlist_id, video_id))

    def ensure_write_access(self) -> None:
        self._inner.ensure_write_access()
