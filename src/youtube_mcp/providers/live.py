"""LiveProvider: the official YouTube Data API v3 over HTTPS (SE-6, NFR-1, ADR-0002, ADR-0012).

Only the eight endpoints of SRS 3.3 are used: videos.list, channels.list, playlists.list,
playlistItems.list, subscriptions.list, search.list, playlists.insert, playlistItems.insert.
Public reads authenticate with the API key (header ``x-goog-api-key``, never in the URL);
user-data reads and writes use the OAuth bearer token. HTTP 429, ``rateLimitExceeded`` and 5xx
answers are retried with exponential backoff (1 s, factor 2, at most 3 retries) and then become
``RATE_LIMITED`` or ``UPSTREAM_UNAVAILABLE``. Error messages are fixed text: nothing from the
response body is echoed back.
"""

from __future__ import annotations

import json
import time
import urllib.parse
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from youtube_mcp.durations import parse_iso8601_duration
from youtube_mcp.errors import (
    ChannelNotFound,
    InvalidParameter,
    QuotaExceeded,
    RateLimited,
    ReauthRequired,
    UpstreamUnavailable,
    VideoNotFoundOrPrivate,
    YoutubeChannelRequired,
    YouTubeMcpError,
)
from youtube_mcp.http import HttpResponse, Transport, urllib_transport
from youtube_mcp.models import (
    ChannelMetadata,
    PlaylistInfo,
    PlaylistItem,
    SearchHit,
    Subscription,
    VideoMetadata,
)
from youtube_mcp.providers.base import YouTubeProvider
from youtube_mcp.services.auth import AuthManager

BASE_URL = "https://www.googleapis.com/youtube/v3"
PAGE_SIZE = 50
MAX_RETRIES = 3
INITIAL_BACKOFF_SECONDS = 1.0
VIDEO_PARTS = "snippet,contentDetails,topicDetails"
CHANNEL_PARTS = "snippet,statistics,topicDetails,contentDetails"

_RATE_REASONS = {"rateLimitExceeded", "userRateLimitExceeded"}
_QUOTA_REASONS = {"quotaExceeded", "dailyLimitExceeded"}


# ---- JSON -> model mapping (pure functions, unit-tested with recorded samples) -------------
def video_from_api(item: Mapping[str, Any]) -> VideoMetadata:
    snippet = item.get("snippet", {})
    try:
        seconds = parse_iso8601_duration(item.get("contentDetails", {}).get("duration", ""))
    except ValueError:
        seconds = 0
    return VideoMetadata(
        video_id=item["id"],
        title=snippet.get("title", ""),
        channel_id=snippet.get("channelId", ""),
        channel_title=snippet.get("channelTitle", ""),
        description=snippet.get("description", ""),
        tags=tuple(snippet.get("tags", ())),
        category_id=snippet.get("categoryId", ""),
        topic_categories=tuple(item.get("topicDetails", {}).get("topicCategories", ())),
        duration_seconds=seconds,
        published_at=snippet.get("publishedAt", ""),
        default_language=snippet.get("defaultLanguage", ""),
        default_audio_language=snippet.get("defaultAudioLanguage", ""),
    )


def channel_from_api(item: Mapping[str, Any]) -> ChannelMetadata:
    snippet = item.get("snippet", {})
    stats = item.get("statistics", {})
    hidden = bool(stats.get("hiddenSubscriberCount", False))
    count = stats.get("subscriberCount")
    return ChannelMetadata(
        channel_id=item["id"],
        title=snippet.get("title", ""),
        handle=snippet.get("customUrl", ""),
        description=snippet.get("description", ""),
        subscriber_count=None if hidden or count is None else int(count),
        subscriber_count_hidden=hidden,
        topic_categories=tuple(item.get("topicDetails", {}).get("topicCategories", ())),
        uploads_playlist_id=item.get("contentDetails", {})
        .get("relatedPlaylists", {})
        .get("uploads", ""),
    )


def map_error(status: int, reason: str) -> YouTubeMcpError:
    """Translate a YouTube error answer into a structured error (SRS 6.4)."""
    if status == 401:
        return ReauthRequired("Google rejected the stored authorisation.")
    if status == 403:
        if reason in _QUOTA_REASONS:
            return QuotaExceeded("YouTube reports the daily quota is used up.")
        if reason == "youtubeSignupRequired":
            return YoutubeChannelRequired("This Google account has no YouTube channel.")
        if reason in ("insufficientPermissions", "authError"):
            return ReauthRequired("The stored authorisation lacks the required scope.")
        return InvalidParameter("Access to that resource is not permitted.")
    if status == 404:
        if reason == "videoNotFound":
            return VideoNotFoundOrPrivate("The video was not found, or it is private or deleted.")
        if reason == "channelNotFound":
            return ChannelNotFound("No channel matches that identifier.")
        return InvalidParameter("The requested resource was not found or is private.")
    if status == 400:
        return InvalidParameter("YouTube rejected the request parameters.")
    return UpstreamUnavailable("YouTube returned an unexpected answer.")


def _reason(payload: Mapping[str, Any]) -> str:
    errors = payload.get("error", {}).get("errors", []) if isinstance(payload, dict) else []
    return str(errors[0].get("reason", "")) if errors else ""


class LiveProvider(YouTubeProvider):
    def __init__(
        self,
        api_key: str | None,
        auth: AuthManager | None = None,
        transport: Transport = urllib_transport,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._api_key = api_key
        self._auth = auth
        self._transport = transport
        self._sleep = sleep

    # -- request core ----------------------------------------------------------------------
    def _headers(self, *, user: bool, write: bool) -> dict[str, str]:
        headers = {"Accept": "application/json"}
        if user:
            if self._auth is None:
                raise ReauthRequired("No Google authorisation is stored.")
            headers["Authorization"] = f"Bearer {self._auth.access_token(write=write)}"
        elif self._api_key:
            headers["x-goog-api-key"] = self._api_key
        elif self._auth is not None and self._auth.has_token():
            headers["Authorization"] = f"Bearer {self._auth.access_token()}"
        else:
            raise ReauthRequired(
                "Neither an API key nor a Google authorisation is configured.",
                hint="Set YOUTUBE_API_KEY or sign in with: python -m youtube_mcp.auth signin",
            )
        return headers

    def _request(
        self,
        method: str,
        path: str,
        params: Mapping[str, Any],
        *,
        user: bool = False,
        write: bool = False,
        body: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        url = f"{BASE_URL}{path}?{urllib.parse.urlencode(params, doseq=True)}"
        data = json.dumps(body).encode("utf-8") if body is not None else None
        for attempt in range(MAX_RETRIES + 1):
            headers = self._headers(user=user, write=write)
            if data is not None:
                headers["Content-Type"] = "application/json"
            response = self._transport(method, url, headers, data)
            payload = self._parse(response)
            reason = _reason(payload)
            retryable_rate = response.status == 429 or reason in _RATE_REASONS
            retryable_server = response.status >= 500
            if (retryable_rate or retryable_server) and attempt < MAX_RETRIES:
                self._sleep(INITIAL_BACKOFF_SECONDS * (2**attempt))
                continue
            if retryable_rate:
                raise RateLimited("YouTube is rate limiting requests.")
            if retryable_server:
                raise UpstreamUnavailable("YouTube is temporarily unavailable.")
            if response.status >= 400:
                raise map_error(response.status, reason)
            return payload
        raise UpstreamUnavailable("YouTube is temporarily unavailable.")  # pragma: no cover

    @staticmethod
    def _parse(response: HttpResponse) -> dict[str, Any]:
        try:
            data = json.loads(response.body.decode("utf-8"))
        except ValueError:
            return {}
        return data if isinstance(data, dict) else {}

    def _paged(
        self, path: str, params: dict[str, Any], cap: int, *, user: bool = False
    ) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        token: str | None = None
        while len(items) < cap:
            page = dict(params, maxResults=min(PAGE_SIZE, cap - len(items)))
            if token:
                page["pageToken"] = token
            payload = self._request("GET", path, page, user=user)
            items.extend(payload.get("items", []))
            token = payload.get("nextPageToken")
            if not token:
                break
        return items[:cap]

    # -- public data -----------------------------------------------------------------------
    def get_videos(self, video_ids: Sequence[str]) -> list[VideoMetadata]:
        if not video_ids:
            return []
        payload = self._request(
            "GET",
            "/videos",
            {"part": VIDEO_PARTS, "id": ",".join(video_ids), "maxResults": PAGE_SIZE},
        )
        return [video_from_api(i) for i in payload.get("items", [])]

    def get_channels(self, channel_ids: Sequence[str]) -> list[ChannelMetadata]:
        if not channel_ids:
            return []
        payload = self._request(
            "GET",
            "/channels",
            {"part": CHANNEL_PARTS, "id": ",".join(channel_ids), "maxResults": PAGE_SIZE},
        )
        return [channel_from_api(i) for i in payload.get("items", [])]

    def resolve_handle(self, handle: str) -> ChannelMetadata:
        payload = self._request("GET", "/channels", {"part": CHANNEL_PARTS, "forHandle": handle})
        items = payload.get("items", [])
        if not items:
            raise ChannelNotFound("No channel matches that handle.")
        return channel_from_api(items[0])

    def get_channel_uploads(self, channel_id: str, limit: int = 50) -> list[str]:
        uploads_playlist = "UU" + channel_id[2:]  # uploads playlist ID convention
        try:
            items = self._paged(
                "/playlistItems", {"part": "contentDetails", "playlistId": uploads_playlist}, limit
            )
        except InvalidParameter:  # channel has no uploads playlist
            return []
        return [i["contentDetails"]["videoId"] for i in items if "contentDetails" in i]

    def search(self, query: str, kind: str = "video", max_results: int = 25) -> list[SearchHit]:
        payload = self._request(
            "GET",
            "/search",
            {
                "part": "snippet",
                "type": kind,
                "q": query,
                "maxResults": min(PAGE_SIZE, max_results),
            },
        )
        key = "channelId" if kind == "channel" else "videoId"
        return [
            SearchHit(kind, i["id"][key])
            for i in payload.get("items", [])
            if isinstance(i.get("id"), dict) and key in i["id"]
        ]

    # -- signed-in user data ---------------------------------------------------------------
    def list_liked_videos(self, cap: int = 500) -> list[VideoMetadata]:
        items = self._paged("/videos", {"part": VIDEO_PARTS, "myRating": "like"}, cap, user=True)
        return [video_from_api(i) for i in items]

    def list_subscriptions(self, cap: int = 500) -> list[Subscription]:
        items = self._paged("/subscriptions", {"part": "snippet", "mine": "true"}, cap, user=True)
        return [
            Subscription(
                channel_id=i["snippet"]["resourceId"]["channelId"],
                title=i["snippet"].get("title", ""),
                subscribed_at=i["snippet"].get("publishedAt", ""),
            )
            for i in items
        ]

    def list_user_playlists(self, cap: int = 500) -> list[PlaylistInfo]:
        items = self._paged(
            "/playlists", {"part": "snippet,contentDetails", "mine": "true"}, cap, user=True
        )
        return [
            PlaylistInfo(
                playlist_id=i["id"],
                title=i.get("snippet", {}).get("title", ""),
                item_count=int(i.get("contentDetails", {}).get("itemCount", 0)),
            )
            for i in items
        ]

    def list_playlist_items(self, playlist_id: str, cap: int = 500) -> list[PlaylistItem]:
        signed_in = self._auth is not None and self._auth.has_token()
        items = self._paged(
            "/playlistItems",
            {"part": "snippet,contentDetails", "playlistId": playlist_id},
            cap,
            user=signed_in,
        )
        return [
            PlaylistItem(
                video_id=i["contentDetails"]["videoId"],
                added_at=i.get("snippet", {}).get("publishedAt", ""),
            )
            for i in items
            if "contentDetails" in i
        ]

    # -- writes ----------------------------------------------------------------------------
    def ensure_write_access(self) -> None:
        if self._auth is None:
            raise ReauthRequired("No Google authorisation is stored.")
        self._auth.ensure_write()

    def create_playlist(
        self, title: str, description: str = "", privacy: str = "private"
    ) -> str:
        payload = self._request(
            "POST",
            "/playlists",
            {"part": "snippet,status"},
            user=True,
            write=True,
            body={
                "snippet": {"title": title, "description": description},
                "status": {"privacyStatus": privacy},
            },
        )
        return str(payload["id"])

    def add_playlist_item(self, playlist_id: str, video_id: str) -> None:
        self._request(
            "POST",
            "/playlistItems",
            {"part": "snippet"},
            user=True,
            write=True,
            body={
                "snippet": {
                    "playlistId": playlist_id,
                    "resourceId": {"kind": "youtube#video", "videoId": video_id},
                }
            },
        )
