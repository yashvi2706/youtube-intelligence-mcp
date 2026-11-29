"""Shared building blocks for the MCP tools: specs, parameter helpers and safe rendering.

Every YouTube-originated string passes through ``youtube_mcp.sanitize`` before it is placed in a
response (NFR-4, ADR-0009). Fields that carry such text are listed in ``untrusted_fields`` so the
AI client treats them as data.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from youtube_mcp.durations import format_duration
from youtube_mcp.errors import InvalidParameter
from youtube_mcp.intelligence.engagement import category_name
from youtube_mcp.models import VideoMetadata
from youtube_mcp.sanitize import clean_description, clean_tags, clean_title, escape_table_cell

# A consent callback receives the confirmation prompt and returns True (approved),
# False (declined) or None (the client cannot ask; its tool-approval dialog is the gate).
ConsentFn = Callable[[str], "bool | None"]


@dataclass
class ToolResult:
    data: dict[str, Any]
    markdown: str = ""
    untrusted_fields: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    input_schema: dict[str, Any]
    read_only: bool
    quota_key: str
    parse: Callable[[Mapping[str, Any]], dict[str, Any]]
    run: Callable[[Any, dict[str, Any], ConsentFn | None], ToolResult]
    quota_params: Callable[[Any, dict[str, Any]], dict[str, Any]] = lambda app, args: dict(args)
    exposed: bool = True  # False for the internal specs behind MCP resources


# ---- parameter helpers (NFR-9) -------------------------------------------------------------
def require(params: Mapping[str, Any], name: str) -> Any:
    if name not in params or params[name] is None:
        raise InvalidParameter(f"{name} is required")
    return params[name]


def text_param(
    params: Mapping[str, Any], name: str, *, min_len: int = 1, max_len: int, required: bool = True
) -> str | None:
    if name not in params or params[name] is None:
        if required:
            raise InvalidParameter(f"{name} is required")
        return None
    value = params[name]
    if not isinstance(value, str):
        raise InvalidParameter(f"{name} must be a string")
    stripped = value.strip()
    if not min_len <= len(stripped) <= max_len:
        raise InvalidParameter(f"{name} must be {min_len} to {max_len} characters")
    return stripped


def int_param(
    params: Mapping[str, Any], name: str, *, low: int, high: int, default: int | None = None
) -> int:
    if name not in params or params[name] is None:
        if default is None:
            raise InvalidParameter(f"{name} is required")
        return default
    value = params[name]
    if isinstance(value, bool) or not isinstance(value, int):
        raise InvalidParameter(f"{name} must be a whole number")
    if not low <= value <= high:
        raise InvalidParameter(f"{name} must be between {low} and {high}")
    return value


def bool_param(params: Mapping[str, Any], name: str, default: bool = False) -> bool:
    if name not in params or params[name] is None:
        return default
    value = params[name]
    if not isinstance(value, bool):
        raise InvalidParameter(f"{name} must be true or false")
    return value


# ---- safe rendering ------------------------------------------------------------------------
def video_core(video: VideoMetadata) -> dict[str, Any]:
    """Sanitised identifying fields shared by every video listing."""
    return {
        "video_id": video.video_id,
        "title": clean_title(video.title),
        "channel_title": clean_title(video.channel_title),
        "duration": format_duration(video.duration_seconds),
        "duration_seconds": video.duration_seconds,
    }


def video_detail(video: VideoMetadata) -> dict[str, Any]:
    data = video_core(video)
    data.update(
        {
            "category": category_name(video.category_id),
            "tags": list(clean_tags(video.tags)),
            "description": clean_description(video.description),
        }
    )
    return data


def cell(value: object) -> str:
    return escape_table_cell(str(value))


def markdown_table(headers: Sequence[str], rows: Sequence[Sequence[object]]) -> str:
    """A Markdown table; every cell is already-sanitised text with ``|`` neutralised."""
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    lines += ["| " + " | ".join(cell(c) for c in row) + " |" for row in rows]
    return "\n".join(lines)
