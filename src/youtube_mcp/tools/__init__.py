"""Registry of the 8 MCP tools and the internal specs behind the 3 resources (SRS 3.3)."""

from __future__ import annotations

from youtube_mcp.tools import (
    analyze_engagement,
    analyze_playlist,
    confirm_create_playlist,
    find_similar_channels,
    find_similar_videos,
    get_video_details,
    propose_playlist,
    recommend_videos,
    resources,
)
from youtube_mcp.tools.base import ToolSpec

_MODULES = (
    get_video_details,
    find_similar_videos,
    find_similar_channels,
    recommend_videos,
    analyze_engagement,
    propose_playlist,
    confirm_create_playlist,
    analyze_playlist,
)

TOOLS: dict[str, ToolSpec] = {m.SPEC.name: m.SPEC for m in _MODULES}
INTERNAL: dict[str, ToolSpec] = {s.name: s for s in resources.SPECS}
ALL_SPECS: dict[str, ToolSpec] = {**TOOLS, **INTERNAL}

__all__ = ["ALL_SPECS", "INTERNAL", "TOOLS"]
