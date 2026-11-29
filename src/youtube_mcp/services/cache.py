"""SQLite response cache with per-kind TTLs (NFR-10, ADR-0002, ADR-0005).

A hit costs zero quota units and is a single indexed lookup (well under 20 ms). Payloads are
public video/channel metadata, plus user-profile lists with a short TTL; they are never logged.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from typing import Any

from youtube_mcp.storage import Database

TTL_METADATA = 24 * 3600  # video and channel metadata
TTL_SEARCH = 6 * 3600  # search results and channel upload lists
TTL_PROFILE = 3600  # signed-in user's likes, subscriptions, playlists

DEFAULT_TTLS = {"metadata": TTL_METADATA, "search": TTL_SEARCH, "profile": TTL_PROFILE}


class ResponseCache:
    def __init__(
        self,
        db: Database,
        clock: Callable[[], float] = time.time,
        ttls: dict[str, int] | None = None,
    ) -> None:
        self._db = db
        self._clock = clock
        self.ttls = {**DEFAULT_TTLS, **(ttls or {})}

    def get(self, key: str) -> Any | None:
        row = self._db.query_one(
            "SELECT payload_json, expires_at FROM cache_entry WHERE cache_key = ?", (key,)
        )
        if row is None:
            return None
        if row["expires_at"] <= int(self._clock()):
            self._db.execute("DELETE FROM cache_entry WHERE cache_key = ?", (key,))
            return None
        return json.loads(row["payload_json"])

    def put(self, key: str, kind: str, value: Any) -> None:
        ttl = self.ttls[kind]
        expires = int(self._clock()) + ttl
        self._db.execute(
            "INSERT INTO cache_entry(cache_key, kind, payload_json, expires_at) "
            "VALUES (?, ?, ?, ?) ON CONFLICT(cache_key) DO UPDATE SET "
            "kind=excluded.kind, payload_json=excluded.payload_json, "
            "expires_at=excluded.expires_at",
            (key, kind, json.dumps(value, sort_keys=True), expires),
        )

    def purge_expired(self) -> int:
        return self._db.execute(
            "DELETE FROM cache_entry WHERE expires_at <= ?", (int(self._clock()),)
        )
