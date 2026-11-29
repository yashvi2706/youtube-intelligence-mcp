"""Integration-test wiring: services over CachedProvider(MeteredProvider(FixtureProvider))."""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass
from pathlib import Path

import pytest

from youtube_mcp.providers.cached import CachedProvider
from youtube_mcp.providers.fixture import FixtureProvider
from youtube_mcp.providers.metered import MeteredProvider
from youtube_mcp.services.cache import ResponseCache
from youtube_mcp.services.confirmation import ConfirmationService
from youtube_mcp.services.playlists import PlaylistService
from youtube_mcp.services.quota import QuotaEstimator, QuotaLedger

SECRET = b"integration-secret-0123456789abc"


@dataclass
class Stack:
    inner: FixtureProvider
    provider: CachedProvider
    ledger: QuotaLedger
    estimator: QuotaEstimator
    confirmation: ConfirmationService
    playlists: PlaylistService


def build_stack(db, clock, fixtures_dir, **fixture_kwargs) -> Stack:
    inner = FixtureProvider(fixtures_dir, **fixture_kwargs)
    ledger = QuotaLedger(db, 10_000, clock)
    provider = CachedProvider(MeteredProvider(inner, ledger), ResponseCache(db, clock))
    confirmation = ConfirmationService(db, SECRET, clock)
    return Stack(inner, provider, ledger, QuotaEstimator(), confirmation,
                 PlaylistService(provider, confirmation))


@pytest.fixture
def make_stack(db, clock, fixtures_dir):
    """Factory: ``make_stack(signed_in=False)`` builds a stack with custom fixture options."""

    def factory(directory=None, **fixture_kwargs) -> Stack:
        return build_stack(db, clock, directory or fixtures_dir, **fixture_kwargs)

    return factory


@pytest.fixture
def stack(make_stack) -> Stack:
    return make_stack()


@pytest.fixture
def empty_user_dir(tmp_path, fixtures_dir) -> Path:
    """A copy of the fixtures whose signed-in user has no activity (INSUFFICIENT_PROFILE_DATA)."""
    target = tmp_path / "empty_user"
    shutil.copytree(fixtures_dir, target)
    (target / "user.json").write_text(
        json.dumps({"likes": [], "subscriptions": [], "playlists": []}), encoding="utf-8"
    )
    return target
