"""``find_similar_channels`` (FR-2): ranked list of channels similar to a seed channel."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from youtube_mcp.durations import format_duration
from youtube_mcp.sanitize import clean_text, clean_title
from youtube_mcp.services.discovery import find_similar_channels
from youtube_mcp.tools.base import (
    ConsentFn,
    ToolResult,
    ToolSpec,
    int_param,
    markdown_table,
    require,
)
from youtube_mcp.validation import (
    DEFAULT_LIMIT,
    MAX_LIMIT,
    MIN_LIMIT,
    parse_channel_identifier,
    reject_unknown_fields,
)


def parse(params: Mapping[str, Any]) -> dict[str, Any]:
    reject_unknown_fields(params, ["channel", "limit"])
    ref = parse_channel_identifier(require(params, "channel"))
    return {
        "channel": ref,
        "limit": int_param(params, "limit", low=MIN_LIMIT, high=MAX_LIMIT, default=DEFAULT_LIMIT),
    }


def _subscribers(meta: Any) -> Any:
    if meta.subscriber_count_hidden:
        return "hidden"
    return meta.subscriber_count if meta.subscriber_count is not None else "unknown"


def run(app: Any, args: dict[str, Any], consent: ConsentFn | None) -> ToolResult:
    result = find_similar_channels(app.provider, args["channel"], args["limit"])
    items = []
    for ranked in result.items:
        meta = ranked.profile.channel
        avg = ranked.profile.avg_duration_seconds
        items.append(
            {
                "channel_id": meta.channel_id,
                "handle": clean_text(meta.handle, 100),
                "title": clean_title(meta.title),
                "subscriber_count": _subscribers(meta),
                "avg_upload_duration": format_duration(int(avg)) if avg else "unknown",
                "shared_topics": [clean_text(t, 100) for t in ranked.shared_topics],
                "score": ranked.score,
                "factors": dict(ranked.factors),
                "missing_fields": list(ranked.missing_fields),
            }
        )
    data = {
        "seed": {
            "channel_id": result.seed.channel_id,
            "handle": clean_text(result.seed.handle, 100),
            "title": clean_title(result.seed.title),
        },
        "candidates_considered": result.candidates_considered,
        "items": items,
    }
    rows = [
        [n + 1, i["title"], i["handle"], i["subscriber_count"], i["avg_upload_duration"],
         i["score"]]
        for n, i in enumerate(items)
    ]
    table = markdown_table(["#", "Channel", "Handle", "Subscribers", "Avg upload", "Score"], rows)
    return ToolResult(
        data,
        table,
        ["seed.title", "seed.handle", "items[].title", "items[].handle", "items[].shared_topics"],
    )


SPEC = ToolSpec(
    name="find_similar_channels",
    description="Rank YouTube channels similar to a seed channel from channel metadata and recent "
    "uploads. Accepts a channel URL, UC channel ID or @handle. Read-only; up to 128 quota units.",
    input_schema={
        "type": "object",
        "properties": {
            "channel": {"type": "string", "description": "Channel URL, UC... ID or @handle"},
            "limit": {"type": "integer", "minimum": 1, "maximum": 25, "default": 10},
        },
        "required": ["channel"],
        "additionalProperties": False,
    },
    read_only=True,
    quota_key="find_similar_channels",
    parse=parse,
    run=run,
)
