"""Stage 4 fixture rehearsal through an actual MCP stdio session."""

import asyncio
import json
import os
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.types import ElicitResult


def test_stage4_mcp_rehearsal(tmp_path):
    async def rehearse():
        env = {
            key: value for key, value in os.environ.items()
            if not key.startswith("YOUTUBE_")
        }
        env.update(YOUTUBE_PROVIDER_MODE="fixture", YOUTUBE_MCP_HOME=str(tmp_path))
        params = StdioServerParameters(
            command=sys.executable, args=["-m", "youtube_mcp.server"], env=env,
        )
        approvals = iter([False, True])
        prompts = []

        async def elicit(_context, request):
            prompts.append(request.message)
            if not next(approvals):
                return ElicitResult(action="decline")
            return ElicitResult(action="accept", content={"confirm": True})

        async with (
            stdio_client(params) as (reader, writer),
            ClientSession(reader, writer, elicitation_callback=elicit) as client,
        ):
            await client.initialize()
            tools = {tool.name: tool for tool in (await client.list_tools()).tools}
            assert set(tools) == {
                "get_video_details", "find_similar_videos", "find_similar_channels",
                "recommend_videos", "analyze_engagement", "propose_playlist",
                "confirm_create_playlist", "analyze_playlist",
            }
            assert tools["confirm_create_playlist"].annotations.readOnlyHint is False

            async def call(name, error=None, **arguments):
                result = await client.call_tool(name, arguments)
                assert not result.isError, name
                body = json.loads(result.content[0].text)
                if error:
                    assert not body["ok"] and body["error"]["code"] == error, name
                    return
                assert body["ok"], (name, body.get("error"))
                return body["data"]

            seed = "pybasics001"
            assert (await call("get_video_details", video=seed))["video_id"] == seed
            similar = await call("find_similar_videos", video=seed, limit=10)
            assert similar["items"] and similar["items"][0]["video_id"] != seed
            channels = await call("find_similar_channels", channel="@codecraftpython")
            assert channels["items"][0]["handle"] == "@pydeepdive"
            assert (await call("recommend_videos", limit=5))["items"][0]["rationale"]
            engagement = await call("analyze_engagement", window_days=90)
            assert {
                "top_channels", "top_categories", "trends", "duration_preferences",
                "period_delta",
            } <= engagement.keys()

            proposal = await call(
                "propose_playlist", topic="python tutorial", seed_video=seed,
                max_total_minutes=120, max_video_minutes=20, language="en",
            )
            assert prompts == []
            assert proposal["total_seconds"] <= 7200
            assert all(item["duration_seconds"] <= 1200 for item in proposal["tracklist"])
            args = {key: proposal[key] for key in ("proposal_id", "confirmation_token")}
            await call("confirm_create_playlist", "CONFIRMATION_REQUIRED", **args)
            created = await call("confirm_create_playlist", **args)
            assert created["privacy"] == "private"
            assert created["video_ids"] == [item["video_id"] for item in proposal["tracklist"]]
            assert len(prompts) == 2 and all("PRIVATE playlist" in p for p in prompts)
            await call("confirm_create_playlist", "PROPOSAL_INVALID_OR_EXPIRED", **args)

            summary = await call("analyze_playlist", playlist_id=created["playlist_id"])
            assert summary["video_count"] == len(proposal["tracklist"])
            assert summary["total_seconds"] == proposal["total_seconds"]
            resources = await client.list_resources()
            assert "quota://status" in {str(resource.uri) for resource in resources.resources}
            templates = await client.list_resource_templates()
            assert {template.uriTemplate for template in templates.resourceTemplates} == {
                "youtube://video/{video_id}", "youtube://channel/{channel_id}",
            }

    asyncio.run(asyncio.wait_for(rehearse(), timeout=45))
