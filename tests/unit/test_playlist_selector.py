"""TQ-1: playlist constraint logic (REQ-5.2, ADR-0007)."""

import itertools
import random
import time

import pytest

from youtube_mcp.intelligence.playlist import (
    Candidate,
    select_playlist,
    total_duration_seconds,
)

GRAN = 15


def _brute_force_value(cands, max_total, max_video):
    """Best total relevance over all subsets, using the same rounded-up weights."""
    cap = max_total // GRAN
    best = 0.0
    for r in range(1, len(cands) + 1):
        for combo in itertools.combinations(cands, r):
            if any(c.duration_seconds > max_video or c.duration_seconds <= 0 for c in combo):
                continue
            weight = sum(-(-c.duration_seconds // GRAN) for c in combo)
            if weight <= cap:
                best = max(best, sum(c.relevance for c in combo))
    return best


def test_empty_when_nothing_fits():
    assert select_playlist([], 3600, 1200) == []
    assert select_playlist([Candidate("a", 0.9, 1500)], 3600, 1200) == []
    assert select_playlist([Candidate("a", 0.9, 600)], 300, 1200) == []


def test_non_positive_limits_return_empty():
    cands = [Candidate("a", 0.9, 600)]
    assert select_playlist(cands, 0, 1200) == []
    assert select_playlist(cands, 3600, 0) == []


def test_bad_granularity_is_rejected():
    with pytest.raises(ValueError):
        select_playlist([], 3600, 1200, granularity=0)


def test_max_video_limit_is_a_hard_filter():
    cands = [Candidate("long", 1.0, 1201), Candidate("ok", 0.1, 1200)]
    chosen = select_playlist(cands, 7200, 1200)
    assert [c.video_id for c in chosen] == ["ok"]


def test_zero_or_missing_duration_is_excluded():
    cands = [Candidate("live", 1.0, 0), Candidate("ok", 0.5, 300)]
    assert [c.video_id for c in select_playlist(cands, 3600, 1200)] == ["ok"]


def test_total_never_exceeds_cap_even_with_awkward_durations():
    cands = [Candidate(f"v{i}", 0.5, 301) for i in range(30)]
    chosen = select_playlist(cands, 3600, 1200)
    assert chosen
    assert total_duration_seconds(chosen) <= 3600


def test_round_up_prevents_exceeding_cap_by_a_hair():
    # Two 1799-second videos fit raw (3598 <= 3600) but 1800s each after rounding: 3600 <= 3600.
    cands = [Candidate("a", 0.9, 1799), Candidate("b", 0.8, 1799)]
    assert len(select_playlist(cands, 3600, 1800)) == 2
    # With a cap of 3599 seconds, rounding makes the pair too long; only one video fits.
    assert len(select_playlist(cands, 3599, 1800)) == 1


def test_prefers_higher_total_relevance_not_just_highest_single():
    cands = [
        Candidate("big", 0.9, 3600),
        Candidate("s1", 0.6, 1800),
        Candidate("s2", 0.6, 1800),
    ]
    chosen = select_playlist(cands, 3600, 3600)
    assert sorted(c.video_id for c in chosen) == ["s1", "s2"]


def test_zero_relevance_candidates_can_still_form_a_playlist():
    chosen = select_playlist([Candidate("a", 0.0, 300)], 3600, 1200)
    assert [c.video_id for c in chosen] == ["a"]


def test_duplicate_ids_are_collapsed():
    cands = [Candidate("a", 0.9, 300), Candidate("a", 0.5, 300)]
    assert len(select_playlist(cands, 3600, 1200)) == 1


def test_output_is_ordered_by_relevance_then_id():
    cands = [Candidate("b", 0.5, 300), Candidate("a", 0.5, 300), Candidate("c", 0.9, 300)]
    assert [c.video_id for c in select_playlist(cands, 3600, 1200)] == ["c", "a", "b"]


def test_deterministic_under_input_shuffle():
    rng = random.Random(7)
    cands = [
        Candidate(f"v{i:02d}", round(rng.random(), 3), rng.randint(60, 900)) for i in range(40)
    ]
    expected = select_playlist(cands, 3600, 900)
    for seed in range(5):
        shuffled = cands[:]
        random.Random(seed).shuffle(shuffled)
        assert select_playlist(shuffled, 3600, 900) == expected


def test_matches_brute_force_optimum_on_random_instances():
    rng = random.Random(2026)
    for _ in range(25):
        cands = [
            Candidate(f"v{i}", round(rng.random(), 3), rng.randint(60, 1500)) for i in range(9)
        ]
        max_total = rng.randint(900, 5400)
        chosen = select_playlist(cands, max_total, 1200)
        eligible = [c for c in cands if c.duration_seconds <= 1200]
        assert total_duration_seconds(chosen) <= max_total
        got = sum(c.relevance for c in chosen)
        want = _brute_force_value(eligible, max_total, 1200)
        # The solver also adds one micro-unit per item, so allow a tiny tolerance per item.
        assert got >= want - 1e-3 * len(chosen) - 1e-9


def test_two_hour_playlist_with_20_minute_cap_scenario():
    """Project Statement example: two hours, no video over 20 minutes."""
    rng = random.Random(11)
    cands = [Candidate(f"v{i:03d}", rng.random(), rng.randint(180, 1500)) for i in range(60)]
    chosen = select_playlist(cands, 7200, 1200)
    assert chosen
    assert total_duration_seconds(chosen) <= 7200
    assert all(c.duration_seconds <= 1200 for c in chosen)


def test_latency_for_200_candidates_meets_nfr_8():
    rng = random.Random(3)
    cands = [Candidate(f"v{i:03d}", rng.random(), rng.randint(120, 1200)) for i in range(200)]
    start = time.perf_counter()
    select_playlist(cands, 7200, 1200)
    assert time.perf_counter() - start < 0.5
