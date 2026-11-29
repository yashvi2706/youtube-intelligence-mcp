"""Internal specs behind the three MCP resources (REQ-1.8, REQ-2.6, SAF-1)."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from youtube_mcp.errors import ChannelNotFound, InvalidIdentifier
from youtube_mcp.intelligence.stats import topic_name
from youtube_mcp.sanitize import clean_description, clean_text, clean_title
from youtube_mcp.tools.base import ConsentFn, ToolResult, ToolSpec, require
from youtube_mcp.tools.get_video_details import details_for
from youtube_mcp.validation import parse_channel_identifier, parse_video_id, reject_unknown_fields


def _parse_video(params: Mapping[str, Any]) -> dict[str, Any]:
    reject_unknown_fields(params, ["id"])
    return {"video": parse_video_id(require(params, "id"))}


def _run_video(app: Any, args: dict[str, Any], consent: ConsentFn | None) -> ToolResult:
    return details_for(app, args["video"])


def _parse_channel(params: Mapping[str, Any]) -> dict[str, Any]:
    reject_unknown_fields(params, ["id"])
    ref = parse_channel_identifier(require(params, "id"))
    if ref.kind != "id":
        raise InvalidIdentifier("The channel resource needs a 24-character UC channel ID")
    return {"channel_id": ref.value}


def _run_channel(app: Any, args: dict[str, Any], consent: ConsentFn | None) -> ToolResult:
    found = app.provider.get_channels([args["channel_id"]])
    if not found:
        raise ChannelNotFound("No channel matches that ID.")
    channel = found[0]
    data = {
        "channel_id": channel.channel_id,
        "handle": clean_text(channel.handle, 100),
        "title": clean_title(channel.title),
        "description": clean_description(channel.description),
        "subscriber_count": "hidden"
        if channel.subscriber_count_hidden
        else channel.subscriber_count,
        "topic_categories": [clean_text(topic_name(t), 100) for t in channel.topic_categories],
    }
    return ToolResult(data, "", ["title", "handle", "description", "topic_categories"])


def _parse_none(params: Mapping[str, Any]) -> dict[str, Any]:
    reject_unknown_fields(params, [])
    return {}


def _run_quota(app: Any, args: dict[str, Any], consent: ConsentFn | None) -> ToolResult:
    return ToolResult(app.ledger.status(), "", [])


_NO_SCHEMA = {"type": "object", "additionalProperties": False}

SPECS = (
    ToolSpec("resource_video", "youtube://video/{id}", _NO_SCHEMA, True, "resource_video",
             _parse_video, _run_video, exposed=False),
    ToolSpec("resource_channel", "youtube://channel/{id}", _NO_SCHEMA, True, "resource_channel",
             _parse_channel, _run_channel, exposed=False),
    ToolSpec("resource_quota", "quota://status", _NO_SCHEMA, True, "resource_quota",
             _parse_none, _run_quota, exposed=False),
)
