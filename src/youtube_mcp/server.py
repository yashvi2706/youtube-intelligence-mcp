"""MCP server over stdio (SRS 3.3/3.4, ADR-0003, ADR-0008).

A thin adapter: it registers the tools and resources on a FastMCP server and forwards every call
to ``App.dispatch`` (see ``app.py``). All behaviour (validation, quota, sanitisation,
confirmation) lives in ``App`` and is tested without the SDK.

Confirmation (ADR-0008): ``confirm_create_playlist`` first asks the user through MCP elicitation
or an explicitly configured local Windows dialog and requires a positive response.
The write annotation informs clients about side effects.

Run with ``python -m youtube_mcp.server`` (stdio). Only protocol messages may go to stdout;
diagnostics go to stderr.
"""

from __future__ import annotations

import os
import sys
from typing import Any

from mcp.server.fastmcp import Context, FastMCP
from pydantic import BaseModel, Field

from youtube_mcp.app import App, build_app
from youtube_mcp.tools import TOOLS
from youtube_mcp.windows_confirmation import request_approval


class _Confirm(BaseModel):
    confirm: bool = Field(description="Create this private playlist?")


def _pack(**values: Any) -> dict[str, Any]:
    """Drop parameters the caller did not supply; defaults are applied by the app."""
    return {k: v for k, v in values.items() if v is not None}


def _tool_kwargs(name: str) -> dict[str, Any]:
    spec = TOOLS[name]
    kwargs: dict[str, Any] = {"name": spec.name, "description": spec.description}
    try:
        from mcp.types import ToolAnnotations
    except ImportError:  # older SDKs: annotations are optional
        return kwargs
    kwargs["annotations"] = ToolAnnotations(
        readOnlyHint=spec.read_only,
        destructiveHint=False,
        idempotentHint=spec.read_only,
        openWorldHint=True,
    )
    return kwargs


def build_server(app: App | None = None) -> FastMCP:
    app = app or build_app()
    server = FastMCP("youtube-intelligence")

    @server.tool(**_tool_kwargs("get_video_details"))
    def get_video_details(video: str) -> str:
        return app.dispatch_json("get_video_details", _pack(video=video))

    @server.tool(**_tool_kwargs("find_similar_videos"))
    def find_similar_videos(video: str, limit: int | None = None) -> str:
        return app.dispatch_json("find_similar_videos", _pack(video=video, limit=limit))

    @server.tool(**_tool_kwargs("find_similar_channels"))
    def find_similar_channels(channel: str, limit: int | None = None) -> str:
        return app.dispatch_json("find_similar_channels", _pack(channel=channel, limit=limit))

    @server.tool(**_tool_kwargs("recommend_videos"))
    def recommend_videos(limit: int | None = None, focus_topic: str | None = None) -> str:
        return app.dispatch_json(
            "recommend_videos", _pack(limit=limit, focus_topic=focus_topic)
        )

    @server.tool(**_tool_kwargs("analyze_engagement"))
    def analyze_engagement(window_days: int | None = None) -> str:
        return app.dispatch_json("analyze_engagement", _pack(window_days=window_days))

    @server.tool(**_tool_kwargs("propose_playlist"))
    def propose_playlist(
        topic: str,
        max_total_minutes: int,
        max_video_minutes: int,
        language: str,
        seed_video: str | None = None,
        allow_unknown_language: bool | None = None,
        playlist_title: str | None = None,
    ) -> str:
        return app.dispatch_json(
            "propose_playlist",
            _pack(
                topic=topic,
                max_total_minutes=max_total_minutes,
                max_video_minutes=max_video_minutes,
                language=language,
                seed_video=seed_video,
                allow_unknown_language=allow_unknown_language,
                playlist_title=playlist_title,
            ),
        )

    @server.tool(**_tool_kwargs("confirm_create_playlist"))
    async def confirm_create_playlist(
        proposal_id: str, confirmation_token: str, ctx: Context
    ) -> str:
        verdict = False
        prompt = app.confirmation_prompt(proposal_id)
        if prompt is not None:
            try:
                if os.environ.get("YOUTUBE_CONFIRMATION_UI") == "windows":
                    verdict = await request_approval(
                        f"Proposal {proposal_id} ({app.config.provider_mode} mode)\n\n{prompt}"
                    )
                else:
                    answer = await ctx.elicit(message=prompt, schema=_Confirm)
                    verdict = answer.action == "accept" and bool(answer.data.confirm)
            except Exception:  # noqa: BLE001 - missing or failed elicitation denies consent
                verdict = False
        return app.dispatch_json(
            "confirm_create_playlist",
            _pack(proposal_id=proposal_id, confirmation_token=confirmation_token),
            consent=lambda _prompt: verdict,
        )

    @server.tool(**_tool_kwargs("analyze_playlist"))
    def analyze_playlist(proposal_id: str | None = None, playlist_id: str | None = None) -> str:
        return app.dispatch_json(
            "analyze_playlist", _pack(proposal_id=proposal_id, playlist_id=playlist_id)
        )

    @server.resource("youtube://video/{video_id}")
    def video_resource(video_id: str) -> str:
        return app.dispatch_json("resource_video", {"id": video_id})

    @server.resource("youtube://channel/{channel_id}")
    def channel_resource(channel_id: str) -> str:
        return app.dispatch_json("resource_channel", {"id": channel_id})

    @server.resource("quota://status")
    def quota_resource() -> str:
        return app.dispatch_json("resource_quota", {})

    return server


def main() -> None:
    server = build_server()
    print("youtube-intelligence MCP server ready (stdio)", file=sys.stderr)
    server.run()


if __name__ == "__main__":
    main()
