"""TQ-2/TQ-6: CachedProvider(MeteredProvider(FixtureProvider)) with the quota ledger."""

import time

import pytest

from youtube_mcp.errors import QuotaBudgetExceeded, QuotaExceeded
from youtube_mcp.providers.cached import CachedProvider
from youtube_mcp.providers.fixture import FixtureProvider
from youtube_mcp.providers.metered import MeteredProvider
from youtube_mcp.services.cache import ResponseCache
from youtube_mcp.services.quota import QuotaLedger

PY = ["pybasics001", "pybasics002"]


@pytest.fixture
def stack(db, clock, fixtures_dir):
    inner = FixtureProvider(fixtures_dir)
    ledger = QuotaLedger(db, 10_000, clock)
    cached = CachedProvider(MeteredProvider(inner, ledger), ResponseCache(db, clock))
    return inner, ledger, cached


def committed(ledger):
    return ledger.status()["units_committed"]


def test_cost_table_is_charged_per_call(stack):
    _inner, ledger, provider = stack
    with ledger.session(500) as session:
        provider.get_videos(PY)  # one videos.list call
        assert session.actual == 1
        provider.get_channels(["UCCodeCraftPythonxxxxxxx"])  # 1
        provider.resolve_handle("@mllabnotes")  # 1
        provider.get_channel_uploads("UCCodeCraftPythonxxxxxxx", 50)  # 1
        provider.search("python", "video", 25)  # 100
        assert session.actual == 104
        provider.list_liked_videos()  # 1 page
        provider.list_subscriptions()
        provider.list_user_playlists()
        provider.list_playlist_items("PLfixtureWatchLater1")
        assert session.actual == 108
    assert committed(ledger) == 108


def test_cache_hit_costs_zero_units_and_never_reaches_the_inner_provider(stack):
    inner, ledger, provider = stack
    with ledger.session(200) as session:
        provider.search("python", "video", 10)
        assert session.actual == 100
        before = list(inner.calls)
        again = provider.search("python", "video", 10)
        assert session.actual == 100
        assert inner.calls == before
        assert again and provider.hits == 1


def test_batches_are_served_partly_from_cache(stack):
    inner, ledger, provider = stack
    with ledger.session(10) as session:
        provider.get_videos(["pybasics001"])
        provider.get_videos(["pybasics001", "pybasics002"])  # only the new ID goes upstream
        assert session.actual == 2
    assert inner.calls == ["get_videos", "get_videos"]


def test_cached_read_resolves_in_under_20_ms(stack):
    _, ledger, provider = stack
    with ledger.session(10):
        provider.get_videos(PY)
        start = time.perf_counter()
        provider.get_videos(PY)
        assert time.perf_counter() - start < 0.02


def test_returned_data_is_identical_from_cache(stack):
    _, ledger, provider = stack
    with ledger.session(10):
        first = provider.get_videos(PY)
        second = provider.get_videos(PY)
    assert first == second


def test_over_budget_call_is_refused_before_any_upstream_call(stack):
    inner, ledger, provider = stack
    with pytest.raises(QuotaBudgetExceeded), ledger.session(100_000):
        provider.search("python")
    assert inner.calls == []


def test_call_beyond_the_session_reservation_is_refused_before_the_call(stack):
    inner, ledger, provider = stack
    with ledger.session(50), pytest.raises(QuotaBudgetExceeded):
        provider.search("python")  # needs 100
    assert inner.calls == []
    assert committed(ledger) == 0


def test_quota_exceeded_from_youtube_exhausts_the_ledger(db, clock, fixtures_dir):
    inner = FixtureProvider(fixtures_dir, fail={"get_videos": QuotaExceeded("quotaExceeded")})
    ledger = QuotaLedger(db, 10_000, clock)
    provider = MeteredProvider(inner, ledger)
    with pytest.raises(QuotaExceeded), ledger.session(10):
        provider.get_videos(PY)
    assert ledger.remaining() == 0


def test_writes_are_charged_50_each_and_never_cached(stack):
    inner, ledger, provider = stack
    with ledger.session(150) as session:
        playlist_id = provider.create_playlist("x")
        provider.add_playlist_item(playlist_id, PY[0])
        provider.add_playlist_item(playlist_id, PY[1])
        assert session.actual == 150
    assert inner.calls.count("add_playlist_item") == 2


def test_empty_id_lists_cost_nothing(stack):
    inner, ledger, provider = stack
    with ledger.session(5) as session:
        assert provider.get_videos([]) == []
        assert provider.get_channels([]) == []
        assert session.actual == 0
    assert inner.calls == []


def test_write_access_check_is_delegated(db, clock, fixtures_dir):
    from youtube_mcp.errors import ReauthRequired

    inner = FixtureProvider(fixtures_dir, write_scope=False)
    ledger = QuotaLedger(db, 1000, clock)
    stack = CachedProvider(MeteredProvider(inner, ledger), ResponseCache(db, clock))
    with pytest.raises(ReauthRequired):
        stack.ensure_write_access()
