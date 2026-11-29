"""``get_video_details`` (REQ-1.7): sanitised metadata for one video, 1 quota unit."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from youtube_mcp.errors import VideoNotFoundOrPrivate
from youtube_mcp.tools.base import (
    ConsentFn,
    ToolResult,
    ToolSpec,
    markdown_table,
    require,
    video_detail,
)
from youtube_mcp.validation import parse_video_id, reject_unknown_fields

UNTRUSTED = ["title", "channel_title", "tags", "description"]


def parse(params: Mapping[str, Any]) -> dict[str, Any]:
    reject_unknown_fields(params, ["video"])
    return {"video": parse_video_id(require(params, "video"))}


def details_for(app: Any, video_id: str) -> ToolResult:
    videos = app.provider.get_videos([video_id])
    if not videos:
        raise VideoNotFoundOrPrivate("The video was not found, or it is private or deleted.")
    data = video_detail(videos[0])
    rows = [[k, data[k]] for k in ("title", "channel_title", "duration", "category")]
    return ToolResult(data, markdown_table(["Field", "Value"], rows), list(UNTRUSTED))


def run(app: Any, args: dict[str, Any], consent: ConsentFn | None) -> ToolResult:
    return details_for(app, args["video"])


SPEC = ToolSpec(
    name="get_video_details",
    description="Get sanitised metadata (title, channel, duration, category, tags, description) "
    "for one YouTube video. Read-only; costs 1 quota unit.",
    input_schema={
        "type": "object",
        "properties": {"video": {"type": "string", "description": "Watch URL, youtu.be URL or ID"}},
        "required": ["video"],
        "additionalProperties": False,
    },
    read_only=True,
    quota_key="get_video_details",
    parse=parse,
    run=run,
)
