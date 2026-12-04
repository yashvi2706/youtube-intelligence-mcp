"""``recommend_videos`` (FR-3): unseen videos based on likes, subscriptions and playlists."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from youtube_mcp.sanitize import clean_text
from youtube_mcp.services.discovery import recommend_videos
from youtube_mcp.tools.base import (
    ConsentFn,
    ToolResult,
    ToolSpec,
    int_param,
    markdown_table,
    text_param,
    video_core,
)
from youtube_mcp.validation import DEFAULT_LIMIT, MAX_LIMIT, MIN_LIMIT, reject_unknown_fields

_FIT_TEXT = {
    "within": "its length is within your usual range",
    "shorter": "it is shorter than your usual videos",
    "longer": "it is longer than your usual videos",
    "unknown": "its length is unknown",
}


def parse(params: Mapping[str, Any]) -> dict[str, Any]:
    reject_unknown_fields(params, ["limit", "focus_topic"])
    focus = text_param(params, "focus_topic", max_len=100, required=False)
    return {
        "limit": int_param(params, "limit", low=MIN_LIMIT, high=MAX_LIMIT, default=DEFAULT_LIMIT),
        "focus_topic": clean_text(focus, 100) if focus else None,
    }


def _rationale(rec: Any) -> dict[str, Any]:
    terms = list(rec.matching_terms)  # alphanumeric tokens produced by our own tokenizer
    topics = "is related to your activity"
    if terms:
        topics = f"matches your interest in {', '.join(terms)}"
    source = "from a channel you may like"
    if rec.from_subscription:
        source = "from a channel you subscribe to"
    return {
        "text": f"This video {topics}; {_FIT_TEXT[rec.duration_fit]}; it is {source}.",
        "matching_terms": terms,
        "duration_fit": rec.duration_fit,
        "subscribed_channel": rec.from_subscription,
        "source_channel": clean_text(rec.video.channel_title, 200),
    }


def run(app: Any, args: dict[str, Any], consent: ConsentFn | None) -> ToolResult:
    result = recommend_videos(
        app.provider, args["limit"], args["focus_topic"], cap=app.config.profile_item_cap
    )
    items = []
    for rec in result.items:
        item = video_core(rec.video)
        item.update({"score": rec.score, "rationale": _rationale(rec)})
        items.append(item)
    data = {
        "profile_size": result.profile_size,
        "profile_terms": result.profile_terms,
        "candidates_considered": result.candidates_considered,
        "items": items,
    }
    rows = [
        [n + 1, i["title"], i["channel_title"], i["duration"], i["score"], i["rationale"]["text"]]
        for n, i in enumerate(items)
    ]
    table = markdown_table(["#", "Title", "Channel", "Duration", "Score", "Why"], rows)
    return ToolResult(
        data, table, ["items[].title", "items[].channel_title", "items[].rationale.source_channel"]
    )


SPEC = ToolSpec(
    name="recommend_videos",
    description="Recommend videos the signed-in user has not liked or saved, based on their "
    "likes, subscriptions and playlists. Needs Google sign-in (read-only scope). About 62 quota "
    "units, up to 163 with focus_topic.",
    input_schema={
        "type": "object",
        "properties": {
            "limit": {"type": "integer", "minimum": 1, "maximum": 25, "default": 10},
            "focus_topic": {"type": "string", "maxLength": 100},
        },
        "additionalProperties": False,
    },
    read_only=True,
    quota_key="recommend_videos",
    quota_params=lambda app, args: {**args, "cap": app.config.profile_item_cap},
    parse=parse,
    run=run,
)
