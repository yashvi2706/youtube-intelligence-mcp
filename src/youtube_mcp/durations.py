"""ISO 8601 duration parsing and display formatting (TQ-1, REQ-1.4, SRS section 3.1)."""

from __future__ import annotations

import math
import re

_ISO_DURATION_RE = re.compile(
    r"^P(?:(?P<weeks>\d+)W)?(?:(?P<days>\d+)D)?"
    r"(?:T(?:(?P<hours>\d+)H)?(?:(?P<minutes>\d+)M)?(?:(?P<seconds>\d+(?:\.\d+)?)S)?)?$"
)


def parse_iso8601_duration(value: str) -> int:
    """Convert an ISO 8601 duration such as ``PT1H2M3S`` into whole seconds.

    Fractional seconds are rounded up, so a parsed duration is never shorter than the real
    one (REQ-5.2). ``P0D`` and ``PT0S`` (used by YouTube for live streams) return 0.
    Raises ``ValueError`` for anything that is not a well-formed duration.
    """
    if not isinstance(value, str):
        raise ValueError("duration must be a string")  # noqa: TRY004
    text = value.strip()
    match = _ISO_DURATION_RE.match(text)
    if not match or text in ("P", "PT") or text.endswith("T"):
        raise ValueError(f"not a valid ISO 8601 duration: {value!r}")
    parts = match.groupdict()
    seconds = float(parts["seconds"] or 0)
    total = (
        int(parts["weeks"] or 0) * 604_800
        + int(parts["days"] or 0) * 86_400
        + int(parts["hours"] or 0) * 3_600
        + int(parts["minutes"] or 0) * 60
    )
    return total + math.ceil(seconds)


def format_duration(seconds: int) -> str:
    """Format whole seconds as ``MM:SS`` or, from one hour upward, ``HH:MM:SS``."""
    if isinstance(seconds, bool) or not isinstance(seconds, int) or seconds < 0:
        raise ValueError("seconds must be a non-negative integer")
    hours, remainder = divmod(seconds, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"
