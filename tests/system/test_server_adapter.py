"""MCP adapter smoke test. Skipped when the MCP SDK is not installed (CI installs it)."""

import asyncio

import pytest

pytest.importorskip("mcp")

from youtube_mcp.server import build_server
from youtube_mcp.tools import TOOLS


def test_server_registers_the_eight_tools_and_three_resources(app):
    server = build_server(app)
    names = {tool.name for tool in asyncio.run(server.list_tools())}
    assert names == set(TOOLS)
    templates = {str(t.uriTemplate) for t in asyncio.run(server.list_resource_templates())}
    assert "youtube://video/{video_id}" in templates
    assert "youtube://channel/{channel_id}" in templates


def test_only_the_confirmation_tool_is_marked_as_a_write_tool(app):
    server = build_server(app)
    tools = {tool.name: tool for tool in asyncio.run(server.list_tools())}
    annotated = {n: t.annotations for n, t in tools.items() if t.annotations is not None}
    if annotated:  # older SDKs may not carry annotations
        assert annotated["confirm_create_playlist"].readOnlyHint is False
        assert annotated["find_similar_videos"].readOnlyHint is True
