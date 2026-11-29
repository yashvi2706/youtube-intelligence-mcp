"""Strict input validation, run before any network call (NFR-9, REQ-1.1, REQ-2.1).

Every function either returns a normalised value or raises a ``YouTubeMcpError`` subclass.
Nothing here touches the network, so malformed input never costs quota.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any
from urllib.parse import parse_qs, urlparse

from youtube_mcp.errors import InvalidIdentifier, InvalidParameter, InvalidVideoId

VIDEO_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
CHANNEL_ID_RE = re.compile(r"^UC[A-Za-z0-9_-]{22}$")
HANDLE_RE = re.compile(r"^@[A-Za-z0-9_.-]{3,30}$")

YOUTUBE_HOSTS = frozenset({"youtube.com", "www.youtube.com", "m.youtube.com"})
SHORT_HOSTS = frozenset({"youtu.be", "www.youtu.be"})

MIN_LIMIT, MAX_LIMIT, DEFAULT_LIMIT = 1, 25, 10
MIN_WINDOW_DAYS, MAX_WINDOW_DAYS, DEFAULT_WINDOW_DAYS = 7, 730, 90

# ISO 639-1 two-letter language codes (NFR-9).
ISO_639_1_CODES = frozenset(
    ["aa", "ab", "ae", "af", "ak", "am", "an", "ar", "as", "av", "ay", "az", "ba", "be", "bg", "bh", "bi", "bm", "bn", "bo", "br", "bs", "ca", "ce", "ch", "co", "cr", "cs", "cu", "cv", "cy", "da", "de", "dv", "dz", "ee", "el", "en", "eo", "es", "et", "eu", "fa", "ff", "fi", "fj", "fo", "fr", "fy", "ga", "gd", "gl", "gn", "gu", "gv", "ha", "he", "hi", "ho", "hr", "ht", "hu", "hy", "hz", "ia", "id", "ie", "ig", "ii", "ik", "io", "is", "it", "iu", "ja", "jv", "ka", "kg", "ki", "kj", "kk", "kl", "km", "kn", "ko", "kr", "ks", "ku", "kv", "kw", "ky", "la", "lb", "lg", "li", "ln", "lo", "lt", "lu", "lv", "mg", "mh", "mi", "mk", "ml", "mn", "mr", "ms", "mt", "my", "na", "nb", "nd", "ne", "ng", "nl", "nn", "no", "nr", "nv", "ny", "oc", "oj", "om", "or", "os", "pa", "pi", "pl", "ps", "pt", "qu", "rm", "rn", "ro", "ru", "rw", "sa", "sc", "sd", "se", "sg", "si", "sk", "sl", "sm", "sn", "so", "sq", "sr", "ss", "st", "su", "sv", "sw", "ta", "te", "tg", "th", "ti", "tk", "tl", "tn", "to", "tr", "ts", "tt", "tw", "ty", "ug", "uk", "ur", "uz", "ve", "vi", "vo", "wa", "wo", "xh", "yi", "yo", "za", "zh", "zu"]
)


@dataclass(frozen=True)
class ChannelRef:
    """A validated channel reference: ``kind`` is ``"id"`` or ``"handle"``."""

    kind: str
    value: str


def _require_text(value: Any, error: type[Exception], what: str) -> str:
    if not isinstance(value, str):
        raise error(f"{what} must be a string")
    text = value.strip()
    if not text:
        raise error(f"{what} must not be empty")
    return text


def parse_video_id(value: Any) -> str:
    """Accept a watch URL, a youtu.be URL or a raw 11-character ID (REQ-1.1)."""
    text = _require_text(value, InvalidVideoId, "Video input")
    if VIDEO_ID_RE.match(text):
        return text

    parsed = urlparse(text)
    candidate = ""
    host = (parsed.hostname or "").lower()
    if parsed.scheme in ("http", "https"):
        if host in YOUTUBE_HOSTS and parsed.path == "/watch":
            values = parse_qs(parsed.query).get("v", [])
            candidate = values[0] if values else ""
        elif host in SHORT_HOSTS:
            candidate = parsed.path.lstrip("/").split("/")[0]
    if VIDEO_ID_RE.match(candidate):
        return candidate
    raise InvalidVideoId("The value is not a valid YouTube video URL or 11-character video ID")


def parse_channel_identifier(value: Any) -> ChannelRef:
    """Accept a canonical channel URL, a ``UC`` channel ID or an ``@handle`` (REQ-2.1)."""
    text = _require_text(value, InvalidIdentifier, "Channel input")
    if CHANNEL_ID_RE.match(text):
        return ChannelRef("id", text)
    if HANDLE_RE.match(text):
        return ChannelRef("handle", text)

    parsed = urlparse(text)
    host = (parsed.hostname or "").lower()
    if parsed.scheme in ("http", "https") and host in YOUTUBE_HOSTS:
        parts = [p for p in parsed.path.split("/") if p]
        if parts and parts[0] in ("c", "user"):
            raise InvalidIdentifier(
                "Legacy custom channel URLs (/c/ and /user/) are not supported"
            )
        if len(parts) >= 2 and parts[0] == "channel" and CHANNEL_ID_RE.match(parts[1]):
            return ChannelRef("id", parts[1])
        if parts and HANDLE_RE.match(parts[0]):
            return ChannelRef("handle", parts[0])
    raise InvalidIdentifier("The value is not a valid channel URL, @handle or UC channel ID")


def _require_int(value: Any, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise InvalidParameter(f"{name} must be a whole number")
    return value


def validate_limit(value: Any = DEFAULT_LIMIT, name: str = "limit") -> int:
    """Result limit in [1, 25] (default 10)."""
    number = _require_int(value, name)
    if not MIN_LIMIT <= number <= MAX_LIMIT:
        raise InvalidParameter(f"{name} must be between {MIN_LIMIT} and {MAX_LIMIT}")
    return number


def validate_window_days(value: Any = DEFAULT_WINDOW_DAYS, name: str = "window_days") -> int:
    """Engagement window length in [7, 730] days (default 90, REQ-4.1)."""
    number = _require_int(value, name)
    if not MIN_WINDOW_DAYS <= number <= MAX_WINDOW_DAYS:
        raise InvalidParameter(
            f"{name} must be between {MIN_WINDOW_DAYS} and {MAX_WINDOW_DAYS} days"
        )
    return number


def validate_positive_seconds(value: Any, name: str) -> int:
    """A duration constraint in whole seconds, greater than zero."""
    number = _require_int(value, name)
    if number <= 0:
        raise InvalidParameter(f"{name} must be greater than zero")
    return number


def validate_language(value: Any, name: str = "language") -> str:
    """Normalise to a lower-case ISO 639-1 code or raise INVALID_PARAMETER (NFR-9)."""
    if not isinstance(value, str):
        raise InvalidParameter(f"{name} must be a string")
    code = value.strip().lower()
    if code not in ISO_639_1_CODES:
        raise InvalidParameter(f"{name} must be a valid ISO 639-1 two-letter code")
    return code


def reject_unknown_fields(params: Mapping[str, Any], allowed: Iterable[str]) -> None:
    """Reject any parameter the tool schema does not declare (NFR-9)."""
    unknown = sorted(set(params) - set(allowed))
    if unknown:
        raise InvalidParameter(f"Unknown parameter(s): {', '.join(unknown)}")
