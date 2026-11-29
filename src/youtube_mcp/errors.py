"""Structured error taxonomy (SRS section 6.4, NFR-5).

Every tool failure is reported as a ``YouTubeMcpError`` that serialises to the same envelope:
machine-readable ``code``, human-readable ``message``, boolean ``retryable`` and a remediation
``hint``. Messages and hints are fixed text written by us. They never embed untrusted YouTube
text (NFR-4), tokens, or API keys (NFR-7).
"""

from __future__ import annotations

from typing import Any


class YouTubeMcpError(Exception):
    """Base class for every structured error returned by the server."""

    code: str = "INTERNAL_ERROR"
    retryable: bool = False
    default_hint: str = "Report this problem to the maintainers."

    def __init__(
        self,
        message: str,
        *,
        hint: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.hint = hint if hint is not None else self.default_hint
        self.details = dict(details) if details else {}

    def to_dict(self) -> dict[str, Any]:
        """Return the structured error object required by SRS section 3.1."""
        payload: dict[str, Any] = {
            "code": self.code,
            "message": self.message,
            "retryable": self.retryable,
            "hint": self.hint,
        }
        if self.details:
            payload["details"] = self.details
        return payload

    def to_envelope(self) -> dict[str, Any]:
        """Wrap the error the way every MCP tool returns failures."""
        return {"ok": False, "error": self.to_dict()}


class InvalidVideoId(YouTubeMcpError):
    code = "INVALID_VIDEO_ID"
    default_hint = "Provide a youtube.com/watch?v= URL, a youtu.be URL, or an 11-character ID."


class VideoNotFoundOrPrivate(YouTubeMcpError):
    code = "VIDEO_NOT_FOUND_OR_PRIVATE"
    default_hint = "Check that the video exists and is public, then try another video."


class InvalidIdentifier(YouTubeMcpError):
    code = "INVALID_IDENTIFIER"
    default_hint = (
        "Provide a channel URL of the form youtube.com/channel/UC..., an @handle, "
        "or a 24-character UC... channel ID. Legacy /c/ and /user/ URLs are not supported."
    )


class ChannelNotFound(YouTubeMcpError):
    code = "CHANNEL_NOT_FOUND"
    default_hint = "Check the channel ID or @handle and try again."


class InvalidParameter(YouTubeMcpError):
    code = "INVALID_PARAMETER"
    default_hint = "Fix the named parameter so it satisfies the documented type and range."


class InsufficientProfileData(YouTubeMcpError):
    code = "INSUFFICIENT_PROFILE_DATA"
    default_hint = "Like some videos, subscribe to channels, or use find_similar_videos instead."


class ReauthRequired(YouTubeMcpError):
    code = "REAUTH_REQUIRED"
    default_hint = "Sign in again to refresh the stored Google authorisation, then retry."


class QuotaBudgetExceeded(YouTubeMcpError):
    code = "QUOTA_BUDGET_EXCEEDED"
    default_hint = "Try again after the daily quota reset (see the quota://status resource)."


class QuotaExceeded(YouTubeMcpError):
    code = "QUOTA_EXCEEDED"
    default_hint = "YouTube reports the daily quota is used up. Try again after the reset."


class RateLimited(YouTubeMcpError):
    code = "RATE_LIMITED"
    retryable = True
    default_hint = "Wait a short while and retry the request."


class UpstreamUnavailable(YouTubeMcpError):
    code = "UPSTREAM_UNAVAILABLE"
    retryable = True
    default_hint = "YouTube is temporarily unavailable. Retry in a few minutes."


class NoCompliantPlaylist(YouTubeMcpError):
    code = "NO_COMPLIANT_PLAYLIST"
    default_hint = "Relax the duration, maximum video length, or language limits and retry."


class ConfirmationRequired(YouTubeMcpError):
    code = "CONFIRMATION_REQUIRED"
    default_hint = "Show the proposal to the user and obtain their explicit confirmation."


class ProposalInvalidOrExpired(YouTubeMcpError):
    code = "PROPOSAL_INVALID_OR_EXPIRED"
    default_hint = "Create a new proposal with propose_playlist."


class YoutubeChannelRequired(YouTubeMcpError):
    code = "YOUTUBE_CHANNEL_REQUIRED"
    default_hint = "Create a YouTube channel for this Google account, then retry."


class PlaylistPartiallyCreated(YouTubeMcpError):
    code = "PLAYLIST_PARTIALLY_CREATED"
    default_hint = (
        "Add the missing videos manually or create a new proposal. "
        "The confirmation token has already been used."
    )


ALL_ERROR_CLASSES: tuple[type[YouTubeMcpError], ...] = (
    InvalidVideoId,
    VideoNotFoundOrPrivate,
    InvalidIdentifier,
    ChannelNotFound,
    InvalidParameter,
    InsufficientProfileData,
    ReauthRequired,
    QuotaBudgetExceeded,
    QuotaExceeded,
    RateLimited,
    UpstreamUnavailable,
    NoCompliantPlaylist,
    ConfirmationRequired,
    ProposalInvalidOrExpired,
    YoutubeChannelRequired,
    PlaylistPartiallyCreated,
)

ERROR_CODES: frozenset[str] = frozenset(cls.code for cls in ALL_ERROR_CLASSES)
