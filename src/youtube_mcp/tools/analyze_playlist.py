"""``analyze_playlist`` (REQ-5.5): duration and channel summary of a proposal or a playlist."""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from youtube_mcp.durations import format_duration
from youtube_mcp.errors import InvalidParameter, ProposalInvalidOrExpired
from youtube_mcp.intelligence.engagement import category_name
from youtube_mcp.intelligence.playlist import summarize_playlist
from youtube_mcp.models import VideoMetadata
from youtube_mcp.services.discovery import fetch_videos
from youtube_mcp.tools.base import ConsentFn, ToolResult, ToolSpec, markdown_table, text_param
from youtube_mcp.validation import reject_unknown_fields

PLAYLIST_ID_RE = re.compile(r"^[A-Za-z0-9_-]{2,64}$")
PROPOSAL_ID_RE = re.compile(r"^prop_[0-9a-f]{16}$")
MAX_ITEMS = 50


def parse(params: Mapping[str, Any]) -> dict[str, Any]:
    reject_unknown_fields(params, ["proposal_id", "playlist_id"])
    proposal_id = text_param(params, "proposal_id", max_len=40, required=False)
    playlist_id = text_param(params, "playlist_id", max_len=64, required=False)
    if bool(proposal_id) == bool(playlist_id):
        raise InvalidParameter("Provide exactly one of proposal_id or playlist_id")
    if proposal_id and not PROPOSAL_ID_RE.match(proposal_id):
        raise InvalidParameter("proposal_id has an invalid format")
    if playlist_id and not PLAYLIST_ID_RE.match(playlist_id):
        raise InvalidParameter("playlist_id has an invalid format")
    return {"proposal_id": proposal_id, "playlist_id": playlist_id}


def _videos_from_proposal(app: Any, proposal_id: str) -> list[VideoMetadata]:
    proposal = app.confirmation.get(proposal_id)
    if proposal is None or not (proposal.used or app.confirmation.is_usable(proposal)):
        raise ProposalInvalidOrExpired(
            "The proposal ID or confirmation token is invalid, expired, or already used."
        )
    return [
        VideoMetadata(
            video_id=i.video_id,
            title=i.title,
            channel_id=i.channel_id,
            category_id=i.category_id,
            duration_seconds=i.duration_seconds,
        )
        for i in proposal.items
    ]


def _videos_from_playlist(app: Any, playlist_id: str) -> list[VideoMetadata]:
    items = app.provider.list_playlist_items(playlist_id, MAX_ITEMS)
    return list(fetch_videos(app.provider, [i.video_id for i in items]).values())


def run(app: Any, args: dict[str, Any], consent: ConsentFn | None) -> ToolResult:
    if args["proposal_id"]:
        videos = _videos_from_proposal(app, args["proposal_id"])
        source = {"type": "proposal", "id": args["proposal_id"]}
    else:
        videos = _videos_from_playlist(app, args["playlist_id"])
        source = {"type": "playlist", "id": args["playlist_id"], "analysed_first_items": MAX_ITEMS}
    summary = summarize_playlist(videos)
    summary["category_distribution"] = {
        category_name(k): v for k, v in summary["category_distribution"].items()
    }
    data = {
        "source": source,
        **summary,
        "total_duration": format_duration(int(summary["total_seconds"])),
        "mean_duration": format_duration(int(summary["mean_seconds"])),
        "median_duration": format_duration(int(summary["median_seconds"])),
    }
    rows = [
        ["Videos", data["video_count"]],
        ["Total duration", data["total_duration"]],
        ["Mean / median", f"{data['mean_duration']} / {data['median_duration']}"],
        ["Unique channels", data["unique_channels"]],
    ]
    return ToolResult(data, markdown_table(["Metric", "Value"], rows), [])


SPEC = ToolSpec(
    name="analyze_playlist",
    description="Summarise a playlist proposal or an existing playlist: total, mean and median "
    "duration, number of channels, category distribution and duration buckets. Provide exactly "
    "one of proposal_id or playlist_id. Free for a proposal, about 2 quota units for a playlist.",
    input_schema={
        "type": "object",
        "properties": {"proposal_id": {"type": "string"}, "playlist_id": {"type": "string"}},
        "additionalProperties": False,
    },
    read_only=True,
    quota_key="analyze_playlist",
    parse=parse,
    run=run,
)
