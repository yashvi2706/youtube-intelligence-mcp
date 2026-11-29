"""Immutable domain models shared by providers, the intelligence layer and tools (ADR-0002).

All text fields hold *raw* provider data. Sanitisation (``sanitize.py``) happens at the tool
boundary, so models stay faithful to what YouTube returned and remain easy to test.
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass
from typing import Any


class _Serializable:
    """JSON round-trip helpers used by the response cache (NFR-10)."""

    def to_dict(self) -> dict[str, Any]:
        return dataclasses.asdict(self)  # type: ignore[call-overload,no-any-return]

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Any:
        kwargs: dict[str, Any] = {}
        for item in dataclasses.fields(cls):  # type: ignore[arg-type]
            if item.name in data:
                value = data[item.name]
                kwargs[item.name] = tuple(value) if isinstance(value, list) else value
        return cls(**kwargs)


@dataclass(frozen=True)
class VideoMetadata(_Serializable):
    video_id: str
    title: str
    channel_id: str = ""
    channel_title: str = ""
    description: str = ""
    tags: tuple[str, ...] = ()
    category_id: str = ""
    topic_categories: tuple[str, ...] = ()
    duration_seconds: int = 0
    published_at: str = ""
    default_language: str = ""
    default_audio_language: str = ""

    @property
    def has_duration(self) -> bool:
        """False for live streams and videos whose duration is missing (REQ-1.4)."""
        return self.duration_seconds > 0


@dataclass(frozen=True)
class ChannelMetadata(_Serializable):
    channel_id: str
    title: str
    handle: str = ""
    description: str = ""
    subscriber_count: int | None = None
    subscriber_count_hidden: bool = False
    topic_categories: tuple[str, ...] = ()
    uploads_playlist_id: str = ""


@dataclass(frozen=True)
class SearchHit(_Serializable):
    kind: str  # "video" or "channel"
    item_id: str


@dataclass(frozen=True)
class Subscription(_Serializable):
    channel_id: str
    title: str = ""
    subscribed_at: str = ""


@dataclass(frozen=True)
class PlaylistItem(_Serializable):
    video_id: str
    added_at: str = ""


@dataclass(frozen=True)
class PlaylistInfo(_Serializable):
    playlist_id: str
    title: str = ""
    item_count: int = 0


@dataclass(frozen=True)
class ProposalItem:
    position: int
    video_id: str
    title: str
    channel_id: str
    channel_title: str
    category_id: str
    relevance: float
    duration_seconds: int


@dataclass(frozen=True)
class Proposal:
    """A read-only draft playlist produced by ``propose_playlist`` (FR-5 step 1)."""

    proposal_id: str
    topic: str
    language: str
    max_total_seconds: int
    max_video_seconds: int
    playlist_title: str
    items: tuple[ProposalItem, ...]
    created_at: int
    expires_at: int
    used: bool = False

    @property
    def total_seconds(self) -> int:
        return sum(item.duration_seconds for item in self.items)

    @property
    def video_ids(self) -> tuple[str, ...]:
        return tuple(item.video_id for item in self.items)
