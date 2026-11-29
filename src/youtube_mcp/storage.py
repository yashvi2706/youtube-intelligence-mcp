"""Local state in one SQLite database, WAL mode (ADR-0005, NFR-2, NFR-10, REQ-5.3).

Holds the quota ledger, the response cache and playlist proposals. The file lives in the state
directory (``YOUTUBE_MCP_HOME``), outside the repository, with owner-only permissions where the
OS supports them (ADR-0010). Transactions are short and take the write lock up front
(``BEGIN IMMEDIATE``) so a check-then-update such as quota reservation cannot interleave with
another writer.
"""

from __future__ import annotations

import contextlib
import os
import secrets
import sqlite3
import subprocess
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1

_SCHEMA = """
CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS quota_ledger (
    pacific_date TEXT PRIMARY KEY,
    units_committed INTEGER NOT NULL DEFAULT 0,
    units_reserved INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS cache_entry (
    cache_key TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    expires_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS proposal (
    proposal_id TEXT PRIMARY KEY,
    constraints_json TEXT NOT NULL,
    total_seconds INTEGER NOT NULL,
    expires_at INTEGER NOT NULL,
    used INTEGER NOT NULL DEFAULT 0,
    token_hash TEXT NOT NULL,
    created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS proposal_item (
    proposal_id TEXT NOT NULL REFERENCES proposal(proposal_id),
    position INTEGER NOT NULL,
    video_id TEXT NOT NULL,
    title TEXT NOT NULL DEFAULT '',
    channel_id TEXT NOT NULL DEFAULT '',
    channel_title TEXT NOT NULL DEFAULT '',
    category_id TEXT NOT NULL DEFAULT '',
    relevance REAL NOT NULL,
    duration_seconds INTEGER NOT NULL,
    PRIMARY KEY (proposal_id, position)
);
"""


def restrict_permissions(path: Path, *, directory: bool = False) -> bool:
    """Limit ``path`` to the current user. Returns True when a restriction was applied.

    POSIX: mode 0700 for directories and 0600 for files. Windows: ``icacls`` removes inherited
    entries and grants only the current user (method to be confirmed by the ADR-0010 spike).
    """
    try:
        if os.name == "posix":
            os.chmod(path, 0o700 if directory else 0o600)
            return True
        user = os.environ.get("USERNAME", "")
        if not user:
            return False
        grant = f"{user}:(OI)(CI)F" if directory else f"{user}:F"
        result = subprocess.run(
            ["icacls", str(path), "/inheritance:r", "/grant:r", grant],
            capture_output=True,
            check=False,
            timeout=20,
        )
        return result.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def load_or_create_secret(path: Path, size: int = 32) -> bytes:
    """Return the server signing secret, creating an owner-only file on first use (ADR-0008)."""
    path = Path(path)
    if path.exists():
        data = path.read_bytes()
        if len(data) >= 16:
            return data
    path.parent.mkdir(parents=True, exist_ok=True)
    data = secrets.token_bytes(size)
    path.write_bytes(data)
    restrict_permissions(path)
    return data


class Database:
    """Thin, thread-safe wrapper around one SQLite connection."""

    def __init__(self, path: Path | str) -> None:
        self.path = str(path)
        in_memory = self.path == ":memory:"
        if not in_memory:
            parent = Path(self.path).parent
            parent.mkdir(parents=True, exist_ok=True)
            restrict_permissions(parent, directory=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(
            self.path, isolation_level=None, check_same_thread=False, timeout=10
        )
        self._conn.row_factory = sqlite3.Row
        if not in_memory:
            self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA foreign_keys=ON")
        self._init_schema()
        if not in_memory:
            restrict_permissions(Path(self.path))

    def _init_schema(self) -> None:
        with self._lock:
            self._conn.executescript(_SCHEMA)
            row = self._conn.execute("SELECT version FROM schema_version").fetchone()
            if row is None:
                self._conn.execute(
                    "INSERT INTO schema_version(version) VALUES (?)", (SCHEMA_VERSION,)
                )

    @property
    def schema_version(self) -> int:
        return int(self.query_one("SELECT version FROM schema_version")["version"])

    @contextlib.contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Run a block atomically; takes the write lock immediately."""
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                yield self._conn
            except BaseException:
                self._conn.execute("ROLLBACK")
                raise
            else:
                self._conn.execute("COMMIT")

    def execute(self, sql: str, params: tuple[Any, ...] = ()) -> int:
        """Run one statement and return the number of affected rows."""
        with self._lock:
            return self._conn.execute(sql, params).rowcount

    def query_one(self, sql: str, params: tuple[Any, ...] = ()) -> sqlite3.Row | None:
        with self._lock:
            return self._conn.execute(sql, params).fetchone()

    def query_all(self, sql: str, params: tuple[Any, ...] = ()) -> list[sqlite3.Row]:
        with self._lock:
            return list(self._conn.execute(sql, params).fetchall())

    def close(self) -> None:
        with self._lock:
            self._conn.close()
