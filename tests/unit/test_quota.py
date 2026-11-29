"""TQ-1/TQ-6: estimator table, Pacific-time reset, reserve/commit ledger (ADR-0004)."""

from datetime import datetime, timedelta, timezone

import pytest

from youtube_mcp.errors import QuotaBudgetExceeded
from youtube_mcp.services.quota import (
    QuotaEstimator,
    QuotaLedger,
    next_reset,
    pacific_date,
    pacific_offset,
)


def utc(*args):
    return datetime(*args, tzinfo=timezone.utc)


# ---- Pacific time -------------------------------------------------------------------------
def test_dst_boundaries_for_2026():
    assert pacific_offset(utc(2026, 3, 8, 9, 59)) == timedelta(hours=-8)
    assert pacific_offset(utc(2026, 3, 8, 10, 0)) == timedelta(hours=-7)
    assert pacific_offset(utc(2026, 11, 1, 8, 59)) == timedelta(hours=-7)
    assert pacific_offset(utc(2026, 11, 1, 9, 0)) == timedelta(hours=-8)


def test_pacific_date_uses_local_day():
    assert pacific_date(utc(2026, 7, 1, 12, 0)) == "2026-07-01"
    assert pacific_date(utc(2026, 7, 1, 6, 59)) == "2026-06-30"  # 23:59 PDT
    assert pacific_date(utc(2026, 7, 1, 7, 0)) == "2026-07-01"  # midnight PDT
    assert pacific_date(utc(2026, 12, 1, 7, 59)) == "2026-11-30"  # 23:59 PST


def test_next_reset_is_next_pacific_midnight():
    assert next_reset(utc(2026, 7, 1, 12, 0)) == utc(2026, 7, 2, 7, 0)
    assert next_reset(utc(2026, 12, 1, 12, 0)) == utc(2026, 12, 2, 8, 0)
    assert next_reset(utc(2026, 11, 1, 5, 0)) == utc(2026, 11, 1, 7, 0)


# ---- Estimator ----------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("tool", "params", "units"),
    [
        ("get_video_details", {}, 1),
        ("resource_video", {}, 1),
        ("resource_channel", {}, 1),
        ("resource_quota", {}, 0),
        ("find_similar_videos", {}, 104),
        ("find_similar_channels", {}, 128),
        ("recommend_videos", {}, 62),
        ("recommend_videos", {"focus_topic": "python"}, 163),
        ("recommend_videos", {"cap": 50}, 3 + 10 + 10 + 10 + 2),
        ("analyze_engagement", {}, 50),
        ("propose_playlist", {}, 101),
        ("propose_playlist", {"seed_video": "x"}, 104),
        ("confirm_create_playlist", {"n_videos": 10}, 550),
        ("confirm_create_playlist", {"n_videos": 0}, 50),
        ("analyze_playlist", {"proposal_id": "p"}, 0),
        ("analyze_playlist", {"playlist_id": "PL1"}, 2),
    ],
)
def test_estimator_table(tool, params, units):
    assert QuotaEstimator().estimate(tool, params) == units


def test_estimator_rejects_unknown_tool():
    with pytest.raises(ValueError):
        QuotaEstimator().estimate("delete_playlist", {})


# ---- Ledger -------------------------------------------------------------------------------
def make_ledger(db, clock, limit=1000):
    return QuotaLedger(db, limit, clock)


def test_fresh_ledger_has_full_budget_and_status_shape(db, clock):
    ledger = make_ledger(db, clock)
    status = ledger.status()
    assert status["daily_limit"] == 1000
    assert status["units_remaining"] == 1000
    assert status["units_committed"] == 0 and status["units_reserved"] == 0
    assert status["pacific_date"] == "2026-06-15"
    assert status["resets_at"].startswith("2026-06-16T07:00:00")


def test_session_commits_actual_usage_and_releases_the_rest(db, clock):
    ledger = make_ledger(db, clock)
    with ledger.session(100) as session:
        assert ledger.remaining() == 900  # reserved counts against the budget
        ledger.charge(30)
        assert session.actual == 30
    status = ledger.status()
    assert status["units_committed"] == 30
    assert status["units_reserved"] == 0
    assert status["units_remaining"] == 970


def test_over_budget_request_is_refused_before_anything_runs(db, clock):
    ledger = make_ledger(db, clock, limit=100)
    ran = []
    with pytest.raises(QuotaBudgetExceeded) as info, ledger.session(101):
        ran.append(True)
    assert ran == []
    assert "Estimated 101 units but only 100 remain today" in info.value.message
    assert ledger.status()["units_reserved"] == 0


def test_concurrent_reservations_cannot_overspend(db, clock):
    ledger = make_ledger(db, clock, limit=100)
    with ledger.session(60):
        with pytest.raises(QuotaBudgetExceeded), ledger.session(60):
            pass
        with ledger.session(40):
            pass


def test_charge_above_reservation_is_rejected(db, clock):
    ledger = make_ledger(db, clock)
    with ledger.session(10):
        ledger.charge(10)
        with pytest.raises(QuotaBudgetExceeded):
            ledger.charge(1)


def test_usage_is_committed_even_when_the_call_fails(db, clock):
    ledger = make_ledger(db, clock)
    with pytest.raises(RuntimeError), ledger.session(50):
        ledger.charge(20)
        raise RuntimeError("upstream failed")
    assert ledger.status()["units_committed"] == 20
    assert ledger.status()["units_reserved"] == 0


def test_charge_outside_a_session_commits_directly(db, clock):
    ledger = make_ledger(db, clock)
    ledger.charge(7)
    assert ledger.status()["units_committed"] == 7


def test_new_pacific_day_starts_with_a_fresh_budget(db, clock):
    ledger = make_ledger(db, clock, limit=100)
    with ledger.session(100) as session:
        ledger.charge(100)
        assert session.actual == 100
    assert ledger.remaining() == 0
    clock.advance(24 * 3600)
    assert ledger.remaining() == 100


def test_mark_exhausted_blocks_the_rest_of_the_day(db, clock):
    ledger = make_ledger(db, clock, limit=500)
    ledger.mark_exhausted()
    assert ledger.remaining() == 0
    with pytest.raises(QuotaBudgetExceeded):
        ledger.reserve(1)


def test_reset_reservations_clears_crashed_reservations(db, clock):
    ledger = make_ledger(db, clock, limit=100)
    ledger.reserve(80)
    assert ledger.remaining() == 20
    ledger.reset_reservations()
    assert ledger.remaining() == 100


def test_usage_survives_restart(tmp_path, clock):
    from youtube_mcp.storage import Database

    path = tmp_path / "s.sqlite3"
    first = Database(path)
    QuotaLedger(first, 100, clock).charge(40)
    first.close()
    second = Database(path)
    assert QuotaLedger(second, 100, clock).remaining() == 60
    second.close()
