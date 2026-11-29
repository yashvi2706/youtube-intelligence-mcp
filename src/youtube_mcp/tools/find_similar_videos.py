"""``find_similar_videos`` (FR-1): ranked list of similar videos with factor breakdowns."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from youtube_mcp.durations import format_duration
from youtube_mcp.intelligence.similarity import seed_missing_fields
from youtube_mcp.services.discovery import find_similar_videos
from youtube_mcp.tools.base import (
    ConsentFn,
    ToolResult,
    ToolSpec,
    int_param,
    markdown_table,
    require,
    video_core,
)
from youtube_mcp.validation import (
    DEFAULT_LIMIT,
    MAX_LIMIT,
    MIN_LIMIT,
    parse_video_id,
    reject_unknown_fields,
)


def parse(params: Mapping[str, Any]) -> dict[str, Any]:
    reject_unknown_fields(params, ["video", "limit"])
    return {
        "video": parse_video_id(require(params, "video")),
        "limit": int_param(params, "limit", low=MIN_LIMIT, high=MAX_LIMIT, default=DEFAULT_LIMIT),
    }


def run(app: Any, args: dict[str, Any], consent: ConsentFn | None) -> ToolResult:
    result = find_similar_videos(app.provider, args["video"], args["limit"])
    items = []
    for ranked in result.items:
        item = video_core(ranked.video)
        item.update(
            {
                "score": ranked.score,
                "factors": dict(ranked.factors),
                "flags": list(ranked.flags),
                "missing_fields": list(ranked.missing_fields),
            }
        )
        items.append(item)
    data = {
        "seed": video_core(result.seed),
        "seed_missing_fields": list(seed_missing_fields(result.seed)),
        "candidates_considered": result.candidates_considered,
        "items": items,
    }
    rows = [
        [
            n + 1,
            i["title"],
            i["channel_title"],
            format_duration(i["duration_seconds"]),
            i["score"],
            ", ".join(f"{k}={v}" for k, v in i["factors"].items()),
        ]
        for n, i in enumerate(items)
    ]
    table = markdown_table(["#", "Title", "Channel", "Duration", "Score", "Factors"], rows)
    return ToolResult(
        data, table, ["seed.title", "seed.channel_title", "items[].title", "items[].channel_title"]
    )


SPEC = ToolSpec(
    name="find_similar_videos",
    description="Rank YouTube videos similar to a seed video using metadata only (no engagement "
    "signals). Read-only; about 104 quota units worst case.",
    input_schema={
        "type": "object",
        "properties": {
            "video": {"type": "string", "description": "Watch URL, youtu.be URL or ID"},
            "limit": {"type": "integer", "minimum": 1, "maximum": 25, "default": 10},
        },
        "required": ["video"],
        "additionalProperties": False,
    },
    read_only=True,
    quota_key="find_similar_videos",
    parse=parse,
    run=run,
)
