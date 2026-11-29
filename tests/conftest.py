"""Shared pytest fixtures: temp database, fake clock and the offline fixture provider."""

from __future__ import annotations

from pathlib import Path

import pytest

from youtube_mcp.providers.fixture import FixtureProvider
from youtube_mcp.storage import Database

FIXTURES = Path(__file__).parent / "fixtures"

# 2026-06-15 12:00:00 UTC, a Monday in Pacific daylight time.
START_EPOCH = 1_781_524_800


class Clock:
    """A controllable clock; call it like ``time.time``."""

    def __init__(self, now: float = START_EPOCH) -> None:
        self.now = float(now)

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


@pytest.fixture
def fixtures_dir() -> Path:
    return FIXTURES


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def db(tmp_path):
    database = Database(tmp_path / "state.sqlite3")
    yield database
    database.close()


@pytest.fixture
def provider() -> FixtureProvider:
    return FixtureProvider(FIXTURES)
