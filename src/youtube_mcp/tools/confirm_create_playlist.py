"""``confirm_create_playlist`` (FR-5 step 2): the only tool that writes to YouTube (SAF-3).

Gates, in order: valid arguments, a usable proposal, quota for ``50 + 50 x N`` units, the user's
own consent (ADR-0008), write access, then a valid unexpired single-use token. The playlist is
always created private. Nothing here can modify or delete an existing playlist (SAF-2).
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from youtube_mcp.durations import format_duration
from youtube_mcp.errors import ConfirmationRequired, InvalidParameter
from youtube_mcp.sanitize import clean_title
from youtube_mcp.tools.base import ConsentFn, ToolResult, ToolSpec, text_param
from youtube_mcp.validation import reject_unknown_fields

PROPOSAL_ID_RE = re.compile(r"^prop_[0-9a-f]{16}$")


def parse(params: Mapping[str, Any]) -> dict[str, Any]:
    reject_unknown_fields(params, ["proposal_id", "confirmation_token"])
    proposal_id = text_param(params, "proposal_id", max_len=40)
    if not PROPOSAL_ID_RE.match(proposal_id or ""):
        raise InvalidParameter("proposal_id has an invalid format")
    return {
        "proposal_id": proposal_id,
        "confirmation_token": text_param(params, "confirmation_token", max_len=200),
    }


def quota_params(app: Any, args: dict[str, Any]) -> dict[str, Any]:
    proposal = app.playlists.load_usable(args["proposal_id"])  # PROPOSAL_INVALID_OR_EXPIRED
    return {"n_videos": len(proposal.items)}


def confirmation_prompt(proposal: Any) -> str:
    """Plain-text question shown to the user, with sanitised titles."""
    lines = [
        (f"Create a PRIVATE playlist \"{clean_title(proposal.playlist_title)}\" with "
        f"{len(proposal.items)} videos ({format_duration(proposal.total_seconds)})?")
    ]
    lines += [f"{i + 1}. {clean_title(item.title)}" for i, item in enumerate(proposal.items[:15])]
    return "\n".join(lines)


def run(app: Any, args: dict[str, Any], consent: ConsentFn | None) -> ToolResult:
    proposal = app.playlists.load_usable(args["proposal_id"])
    verdict = consent(confirmation_prompt(proposal)) if consent is not None else None
    if verdict is not True:
        raise ConfirmationRequired("The user has not confirmed creating this playlist.")
    created = app.playlists.create(args["proposal_id"], args["confirmation_token"])
    data = {
        "playlist_id": created.playlist_id,
        "playlist_url": created.url,
        "video_ids": list(created.video_ids),
        "privacy": "private",
    }
    markdown = f"Created private playlist with {len(created.video_ids)} videos: {created.url}"
    return ToolResult(data, markdown, [])


SPEC = ToolSpec(
    name="confirm_create_playlist",
    description="Step 2 of playlist creation. WRITES to the user's YouTube account: creates a "
    "private playlist from a proposal. Call ONLY after the user has explicitly confirmed the "
    "proposal in their own message and approves the MCP confirmation prompt. Needs the proposal_id "
    "and confirmation_token from "
    "propose_playlist and the Google write scope. Costs 50 + 50 x N quota units.",
    input_schema={
        "type": "object",
        "properties": {
            "proposal_id": {"type": "string"},
            "confirmation_token": {"type": "string"},
        },
        "required": ["proposal_id", "confirmation_token"],
        "additionalProperties": False,
    },
    read_only=False,
    quota_key="confirm_create_playlist",
    parse=parse,
    run=run,
    quota_params=quota_params,
)
