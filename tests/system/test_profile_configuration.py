"""Verify profile configuration through the fixture application."""
from unittest.mock import patch

import pytest

from youtube_mcp.app import build_app
from youtube_mcp.config import load_config


@pytest.mark.parametrize(("tool", "args"), [
    ("recommend_videos", {"focus_topic": "python", "limit": 3}),
    ("analyze_engagement", {"window_days": 90}),
])
def test_configured_profile_and_expiry(tmp_path, fixtures_dir, clock, tool, args):
    cfg = load_config({
        "YOUTUBE_MCP_HOME": str(tmp_path),
        "YOUTUBE_FIXTURES_DIR": str(fixtures_dir),
        "YOUTUBE_PROFILE_ITEM_CAP": "2",
        "YOUTUBE_CACHE_METADATA_TTL_SECONDS": "120",
        "YOUTUBE_CACHE_SEARCH_TTL_SECONDS": "60",
        "YOUTUBE_CACHE_PROFILE_TTL_SECONDS": "30",
    })
    app = build_app(cfg, clock=clock)
    try:
        with patch.object(app.estimator, "estimate", wraps=app.estimator.estimate) as estimate:
            result = app.dispatch(tool, args)
        assert result["ok"], result.get("error")
        estimate.assert_called_once_with(tool, {**args, "cap": 2})
        for source in ("likes", "subscriptions", "playlists"):
            key = f"profile:{source}:2"
            assert app.db.query_one("SELECT 1 FROM cache_entry WHERE cache_key = ?", (key,))
        if tool == "recommend_videos":
            assert app.dispatch("get_video_details", {"video": "pybasics001"})["ok"]
            for kind, ttl in (("metadata", 120), ("search", 60), ("profile", 30)):
                row = app.db.query_one(
                    "SELECT MIN(expires_at) AS lo, MAX(expires_at) AS hi "
                    "FROM cache_entry WHERE kind = ?", (kind,)
                )
                assert row["lo"] == row["hi"] == int(clock()) + ttl, kind
    finally:
        app.close()
