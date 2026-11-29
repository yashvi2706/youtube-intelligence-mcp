"""System-test wiring: a full App (all layers) over the offline fixture provider."""

from __future__ import annotations

import pytest

from youtube_mcp.app import build_app
from youtube_mcp.config import load_config
from youtube_mcp.providers.fixture import FixtureProvider


@pytest.fixture
def make_app(tmp_path, clock, fixtures_dir):
    apps = []

    def factory(limit=10_000, directory=None, **fixture_kwargs):
        home = tmp_path / f"home{len(apps)}"
        config = load_config({
            "YOUTUBE_MCP_HOME": str(home),
            "YOUTUBE_DAILY_QUOTA_LIMIT": str(limit),
            "YOUTUBE_FIXTURES_DIR": str(directory or fixtures_dir),
        })
        inner = FixtureProvider(directory or fixtures_dir, **fixture_kwargs)
        app = build_app(config, inner=inner, clock=clock)
        apps.append(app)
        return app

    yield factory
    for app in apps:
        app.close()


@pytest.fixture
def app(make_app):
    return make_app()

