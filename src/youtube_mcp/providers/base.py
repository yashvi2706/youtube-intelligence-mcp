"""Abstract YouTubeProvider interface (SE-6 & NFR-1, ADR-0002).

Every YouTube access in the project goes through this interface, so the whole server can run
offline against recorded fixtures. Return types are the dataclasses in ``models.py``.
``get_video_metadata`` and ``search_videos`` are the two Stage 1 methods; they stay available as
thin conveniences over ``get_videos`` and ``search``.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Sequence
from typing import Any

from youtube_mcp.models import (
    ChannelMetadata,
    PlaylistInfo,
    PlaylistItem,
    SearchHit,
    Subscription,
    VideoMetadata,
)


class YouTubeProvider(ABC):
    """Isolates all external YouTube Data API v3 calls behind an interface."""

    # -- public data (API key) -------------------------------------------------------------
    @abstractmethod
    def get_videos(self, video_ids: Sequence[str]) -> list[VideoMetadata]:
        """Details for up to 50 IDs. Deleted or private videos are simply absent."""

    @abstractmethod
    def get_channels(self, channel_ids: Sequence[str]) -> list[ChannelMetadata]:
        """Details for up to 50 channel IDs. Unknown channels are absent."""

    @abstractmethod
    def resolve_handle(self, handle: str) -> ChannelMetadata:
        """Resolve ``@handle``; raises ``CHANNEL_NOT_FOUND`` when no channel matches."""

    @abstractmethod
    def get_channel_uploads(self, channel_id: str, limit: int = 50) -> list[str]:
        """IDs of the newest uploads of a channel, newest first."""

    @abstractmethod
    def search(self, query: str, kind: str = "video", max_results: int = 25) -> list[SearchHit]:
        """Keyword search (100 quota units); ``kind`` is ``"video"`` or ``"channel"``."""

    # -- signed-in user data (OAuth youtube.readonly) --------------------------------------
    @abstractmethod
    def list_liked_videos(self, cap: int = 500) -> list[VideoMetadata]: ...

    @abstractmethod
    def list_subscriptions(self, cap: int = 500) -> list[Subscription]: ...

    @abstractmethod
    def list_user_playlists(self, cap: int = 500) -> list[PlaylistInfo]: ...

    @abstractmethod
    def list_playlist_items(self, playlist_id: str, cap: int = 500) -> list[PlaylistItem]: ...

    # -- writes (OAuth write scope, only after confirmation) -------------------------------
    @abstractmethod
    def create_playlist(
        self, title: str, description: str = "", privacy: str = "private"
    ) -> str:
        """Create a playlist and return its ID."""

    @abstractmethod
    def add_playlist_item(self, playlist_id: str, video_id: str) -> None: ...

    def ensure_write_access(self) -> None:
        """Raise ``REAUTH_REQUIRED`` when write scope is missing. Default: allowed."""

    # -- Stage 1 conveniences (unchanged signatures) ---------------------------------------
    def get_video_metadata(self, video_id: str) -> dict[str, Any]:
        """Fetch metadata for a single video ID."""
        videos = self.get_videos([video_id])
        return videos[0].to_dict() if videos else {}

    def search_videos(self, query: str, max_results: int = 10) -> list[dict[str, Any]]:
        """Search candidate videos matching a query string."""
        return [hit.to_dict() for hit in self.search(query, "video", max_results)]
