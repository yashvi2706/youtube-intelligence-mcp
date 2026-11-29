"""Pre-flight quota estimation and the persistent quota ledger (NFR-2, SAF-1, ADR-0004).

``QuotaEstimator`` computes the worst-case units of a request from the SRS 2.5 cost table.
``QuotaLedger`` stores usage per Pacific-time day in SQLite. A tool call reserves its estimate
*before* any provider call (``QUOTA_BUDGET_EXCEEDED`` if it does not fit), providers charge the
real units while the call runs, and on exit the actual total is committed and the unused part of
the reservation is released.
"""

from __future__ import annotations

import contextlib
import contextvars
import math
import time
from collections.abc import Callable, Iterator, Mapping
from datetime import date, datetime, timedelta, timezone
from datetime import time as dtime
from typing import Any

from youtube_mcp.errors import QuotaBudgetExceeded
from youtube_mcp.storage import Database

# --- SRS section 2.5 unit costs ------------------------------------------------------------
COST_LIST = 1  # videos/channels/playlists/playlistItems/subscriptions .list
COST_SEARCH = 100  # search.list
COST_WRITE = 50  # playlists.insert, playlistItems.insert
BATCH_SIZE = 50  # IDs per videos.list / channels.list call, items per page

# --- Fan-out limits shared by the use cases and the estimator -------------------------------
DEFAULT_ITEM_CAP = 500  # REQ-3.1: items read per source
RECOMMEND_PLAYLISTS_SCANNED = 10
RECOMMEND_SUBSCRIPTIONS_SCANNED = 10
PLAYLIST_ITEMS_PER_PLAYLIST = 50
UPLOADS_PER_CHANNEL = 10
SEED_UPLOADS = 50  # REQ-1.2
SIMILAR_CHANNEL_CANDIDATES = 20  # REQ-2.4
SIMILAR_CHANNEL_UPLOADS = 10  # REQ-2.4


def pages(items: int) -> int:
    """Number of 50-item API pages needed for ``items`` items (at least one)."""
    return max(1, math.ceil(items / BATCH_SIZE))


# --- Pacific-time day boundary (the YouTube quota reset) ------------------------------------
def _nth_weekday(year: int, month: int, weekday: int, n: int) -> date:
    first = date(year, month, 1)
    offset = (weekday - first.weekday()) % 7
    return first + timedelta(days=offset + 7 * (n - 1))


def pacific_offset(utc_moment: datetime) -> timedelta:
    """UTC offset of US Pacific time at ``utc_moment`` (US DST rules, no tz database needed)."""
    year = utc_moment.year
    dst_start = datetime.combine(_nth_weekday(year, 3, 6, 2), dtime(10, 0), tzinfo=timezone.utc)
    dst_end = datetime.combine(_nth_weekday(year, 11, 6, 1), dtime(9, 0), tzinfo=timezone.utc)
    return timedelta(hours=-7) if dst_start <= utc_moment < dst_end else timedelta(hours=-8)


def pacific_date(utc_moment: datetime) -> str:
    return (utc_moment + pacific_offset(utc_moment)).date().isoformat()


def next_reset(utc_moment: datetime) -> datetime:
    """The next Pacific-time midnight, as an aware UTC datetime."""
    local = utc_moment + pacific_offset(utc_moment)
    midnight = datetime.combine(local.date() + timedelta(days=1), dtime(0, 0))
    for hours in (-7, -8):
        candidate = (midnight - timedelta(hours=hours)).replace(tzinfo=timezone.utc)
        if pacific_offset(candidate) == timedelta(hours=hours):
            return candidate
    return (midnight + timedelta(hours=8)).replace(tzinfo=timezone.utc)


# --- Estimator -----------------------------------------------------------------------------
class QuotaEstimator:
    """Worst-case units per tool request (ADR-0004). Upper bounds, never under-estimates."""

    def estimate(self, tool: str, params: Mapping[str, Any] | None = None) -> int:
        p = params or {}
        if tool in ("get_video_details", "resource_video", "resource_channel"):
            return COST_LIST
        if tool == "resource_quota":
            return 0
        if tool == "find_similar_videos":
            # seed + uploads page + one search + two metadata batches (SRS 2.5: ~103-104)
            return COST_LIST + COST_LIST + COST_SEARCH + 2 * COST_LIST
        if tool == "find_similar_channels":
            # seed channel + seed uploads + seed upload details + search + candidate channels
            # + uploads of 20 candidates + their details in 4 batches
            candidates = SIMILAR_CHANNEL_CANDIDATES
            details = pages(candidates * SIMILAR_CHANNEL_UPLOADS)
            return 3 * COST_LIST + COST_SEARCH + COST_LIST + candidates + details
        if tool == "recommend_videos":
            sources = 3 * pages(int(p.get("cap", DEFAULT_ITEM_CAP)))
            items = RECOMMEND_PLAYLISTS_SCANNED
            details = pages(RECOMMEND_PLAYLISTS_SCANNED * PLAYLIST_ITEMS_PER_PLAYLIST)
            uploads = RECOMMEND_SUBSCRIPTIONS_SCANNED
            batches = pages(RECOMMEND_SUBSCRIPTIONS_SCANNED * UPLOADS_PER_CHANNEL)
            total = sources + items + details + uploads + batches
            if p.get("focus_topic"):
                total += COST_SEARCH + COST_LIST
            return total
        if tool == "analyze_engagement":
            sources = 3 * pages(int(p.get("cap", DEFAULT_ITEM_CAP)))
            items = RECOMMEND_PLAYLISTS_SCANNED
            details = pages(RECOMMEND_PLAYLISTS_SCANNED * PLAYLIST_ITEMS_PER_PLAYLIST)
            return sources + items + details
        if tool == "propose_playlist":
            if p.get("seed_video"):
                return 2 * COST_LIST + COST_SEARCH + 2 * COST_LIST
            return COST_SEARCH + COST_LIST
        if tool == "confirm_create_playlist":
            n_videos = int(p.get("n_videos", 0))
            return COST_WRITE + COST_WRITE * n_videos
        if tool == "analyze_playlist":
            return 2 * COST_LIST if p.get("playlist_id") else 0
        raise ValueError(f"unknown tool for quota estimate: {tool}")


# --- Ledger --------------------------------------------------------------------------------
class QuotaSession:
    """One tool call's reservation; providers add real usage with ``charge``."""

    def __init__(self, ledger: QuotaLedger, reserved: int, day: str) -> None:
        self.ledger = ledger
        self.reserved = reserved
        self.day = day
        self.actual = 0

    def charge(self, units: int) -> None:
        if self.actual + units > self.reserved:
            raise QuotaBudgetExceeded(
                f"The request needs {self.actual + units} units, above its {self.reserved}-unit "
                "budget estimate."
            )
        self.actual += units


_current: contextvars.ContextVar[QuotaSession | None] = contextvars.ContextVar(
    "youtube_mcp_quota_session", default=None
)


class QuotaLedger:
    def __init__(
        self, db: Database, limit: int, clock: Callable[[], float] = time.time
    ) -> None:
        if limit <= 0:
            raise ValueError("limit must be positive")
        self._db = db
        self.limit = limit
        self._clock = clock

    # -- helpers ---------------------------------------------------------------------------
    def _now(self) -> datetime:
        return datetime.fromtimestamp(self._clock(), tz=timezone.utc)

    def _today(self) -> str:
        return pacific_date(self._now())

    def _row(self, day: str) -> tuple[int, int]:
        row = self._db.query_one(
            "SELECT units_committed, units_reserved FROM quota_ledger WHERE pacific_date = ?",
            (day,),
        )
        return (int(row[0]), int(row[1])) if row else (0, 0)

    def _ensure_row(self, conn: Any, day: str) -> None:
        conn.execute(
            "INSERT OR IGNORE INTO quota_ledger(pacific_date, units_committed, units_reserved,"
            " updated_at) VALUES (?, 0, 0, ?)",
            (day, self._now().isoformat()),
        )

    # -- read side -------------------------------------------------------------------------
    def remaining(self) -> int:
        committed, reserved = self._row(self._today())
        return max(0, self.limit - committed - reserved)

    def status(self) -> dict[str, Any]:
        """Content of the ``quota://status`` resource (SAF-1)."""
        now = self._now()
        committed, reserved = self._row(pacific_date(now))
        return {
            "daily_limit": self.limit,
            "units_committed": committed,
            "units_reserved": reserved,
            "units_remaining": max(0, self.limit - committed - reserved),
            "pacific_date": pacific_date(now),
            "resets_at": next_reset(now).isoformat(),
        }

    # -- write side ------------------------------------------------------------------------
    def reserve(self, units: int) -> str:
        """Reserve ``units`` for today or raise ``QUOTA_BUDGET_EXCEEDED``. Returns the day."""
        day = self._today()
        with self._db.transaction() as conn:
            self._ensure_row(conn, day)
            committed, reserved = self._row(day)
            available = max(0, self.limit - committed - reserved)
            if units > available:
                raise QuotaBudgetExceeded(
                    f"Estimated {units} units but only {available} remain today."
                )
            conn.execute(
                "UPDATE quota_ledger SET units_reserved = units_reserved + ?, updated_at = ?"
                " WHERE pacific_date = ?",
                (units, self._now().isoformat(), day),
            )
        return day

    def _settle(self, day: str, reserved: int, actual: int) -> None:
        with self._db.transaction() as conn:
            self._ensure_row(conn, day)
            conn.execute(
                "UPDATE quota_ledger SET units_committed = units_committed + ?,"
                " units_reserved = MAX(0, units_reserved - ?), updated_at = ? "
                "WHERE pacific_date = ?",
                (actual, reserved, self._now().isoformat(), day),
            )

    def mark_exhausted(self) -> None:
        """YouTube said ``quotaExceeded``: treat today's budget as used up (ADR-0004 item 6)."""
        day = self._today()
        with self._db.transaction() as conn:
            self._ensure_row(conn, day)
            conn.execute(
                "UPDATE quota_ledger SET units_committed = MAX(units_committed, ?) "
                "WHERE pacific_date = ?",
                (self.limit, day),
            )

    def reset_reservations(self) -> None:
        """Drop reservations left behind by a crashed process (call once at start-up)."""
        self._db.execute("UPDATE quota_ledger SET units_reserved = 0")

    @contextlib.contextmanager
    def session(self, estimate: int) -> Iterator[QuotaSession]:
        """Reserve ``estimate`` units, yield a session, then commit the actual usage."""
        day = self.reserve(estimate)
        session = QuotaSession(self, estimate, day)
        token = _current.set(session)
        try:
            yield session
        finally:
            _current.reset(token)
            self._settle(day, estimate, session.actual)

    def charge(self, units: int) -> None:
        """Called by ``MeteredProvider``; charges the active session or commits directly."""
        session = _current.get()
        if session is not None:
            session.charge(units)
            return
        day = self.reserve(units)
        self._settle(day, units, units)
