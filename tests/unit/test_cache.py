"""NFR-10/TQ-2: TTL cache; hits are free and fast."""

import time

import pytest

from youtube_mcp.services.cache import (
    TTL_METADATA,
    TTL_PROFILE,
    TTL_SEARCH,
    ResponseCache,
)


def test_default_ttls_match_the_srs():
    assert (TTL_METADATA, TTL_SEARCH, TTL_PROFILE) == (24 * 3600, 6 * 3600, 3600)


def test_put_then_get_round_trips_json(db, clock):
    cache = ResponseCache(db, clock)
    cache.put("k", "metadata", {"a": [1, 2], "b": "x"})
    assert cache.get("k") == {"a": [1, 2], "b": "x"}


def test_miss_returns_none(db, clock):
    assert ResponseCache(db, clock).get("absent") is None


@pytest.mark.parametrize(
    ("kind", "ttl"), [("metadata", TTL_METADATA), ("search", TTL_SEARCH), ("profile", TTL_PROFILE)]
)
def test_entries_expire_after_their_ttl(db, clock, kind, ttl):
    cache = ResponseCache(db, clock)
    cache.put("k", kind, [1])
    clock.advance(ttl - 1)
    assert cache.get("k") == [1]
    clock.advance(2)
    assert cache.get("k") is None


def test_put_overwrites_and_refreshes_expiry(db, clock):
    cache = ResponseCache(db, clock)
    cache.put("k", "profile", "old")
    clock.advance(TTL_PROFILE - 10)
    cache.put("k", "profile", "new")
    clock.advance(100)
    assert cache.get("k") == "new"


def test_purge_expired_removes_only_stale_rows(db, clock):
    cache = ResponseCache(db, clock)
    cache.put("short", "profile", 1)
    cache.put("long", "metadata", 2)
    clock.advance(TTL_PROFILE + 1)
    assert cache.purge_expired() == 1
    assert cache.get("long") == 2


def test_custom_ttl_override(db, clock):
    cache = ResponseCache(db, clock, ttls={"search": 10})
    cache.put("k", "search", 1)
    clock.advance(11)
    assert cache.get("k") is None


def test_hit_resolves_in_under_20_ms(db):
    cache = ResponseCache(db)
    cache.put("k", "metadata", {"x": "y" * 2000})
    start = time.perf_counter()
    for _ in range(20):
        cache.get("k")
    assert (time.perf_counter() - start) / 20 < 0.02
