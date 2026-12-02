"""MCP adapter smoke test. Skipped when the MCP SDK is not installed (CI installs it)."""

import asyncio
import sys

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

@pytest.mark.skipif(sys.platform != "win32", reason="Windows approval UI")
def test_windows_fixture_confirmation(app, monkeypatch):
    import json
    import tkinter as tk
    from tkinter import ttk

    from youtube_mcp.windows_confirmation import show_dialog

    server = build_server(app)
    proposal = app.dispatch("propose_playlist", {
        "topic": "python tutorial", "max_total_minutes": 120,
        "max_video_minutes": 20, "language": "en",
    })["data"]
    args = {key: proposal[key] for key in ("proposal_id", "confirmation_token")}
    decisions = iter(["Cancel", "Create private playlist"])
    prompts = []

    async def exercise_dialog(prompt):
        assert app.config.provider_mode == "fixture"
        prompts.append(prompt)
        button_name = next(decisions)
        mainloop = tk.Tk.mainloop

        def click_in_fixture(root):
            def click():
                frame = next(w for w in root.winfo_children() if isinstance(w, ttk.Frame))
                next(w for w in frame.winfo_children() if w.cget("text") == button_name).invoke()
            root.after(20, click)
            root.after(2000, root.destroy)
            mainloop(root)

        with monkeypatch.context() as patch:
            patch.setattr(tk.Tk, "mainloop", click_in_fixture)
            return show_dialog(prompt)

    monkeypatch.setenv("YOUTUBE_CONFIRMATION_UI", "windows")
    monkeypatch.setattr("youtube_mcp.server.request_approval", exercise_dialog)

    async def confirm():
        result = await server.call_tool("confirm_create_playlist", args)
        content = result[0] if isinstance(result, tuple) else result
        return json.loads(content[0].text)

    assert asyncio.run(confirm())["error"]["code"] == "CONFIRMATION_REQUIRED"
    assert asyncio.run(confirm())["data"]["privacy"] == "private"
    assert asyncio.run(confirm())["error"]["code"] == "PROPOSAL_INVALID_OR_EXPIRED"
    assert len(prompts) == 2 and args["proposal_id"] in prompts[0]
