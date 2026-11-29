"""Signed, single-use confirmation tokens and proposal storage (FR-5, ADR-0008, REQ-5.3/5.4).

``issue`` stores a proposal and returns a token ``<nonce>.<hmac>``. The HMAC-SHA256 covers the
proposal ID, the expiry, the *exact ordered* video IDs and the nonce, using a server secret kept
outside the repository. Only the SHA-256 of the token is stored. ``consume`` rebuilds the HMAC
from the *stored* proposal, compares in constant time, checks expiry, and marks the proposal used
with one conditional UPDATE, so two confirms cannot both succeed. Every failure raises the same
``PROPOSAL_INVALID_OR_EXPIRED`` error so callers learn nothing about which check failed.
"""

from __future__ import annotations

import dataclasses
import hashlib
import hmac
import json
import secrets
import time
from collections.abc import Callable, Sequence

from youtube_mcp.errors import ProposalInvalidOrExpired
from youtube_mcp.models import Proposal, ProposalItem
from youtube_mcp.storage import Database

DEFAULT_TTL_SECONDS = 900

_INVALID_MESSAGE = "The proposal ID or confirmation token is invalid, expired, or already used."


def _invalid() -> ProposalInvalidOrExpired:
    return ProposalInvalidOrExpired(_INVALID_MESSAGE)


class ConfirmationService:
    def __init__(
        self,
        db: Database,
        secret: bytes,
        clock: Callable[[], float] = time.time,
        ttl_seconds: int = DEFAULT_TTL_SECONDS,
    ) -> None:
        if len(secret) < 16:
            raise ValueError("signing secret must be at least 16 bytes")
        self._db = db
        self._secret = secret
        self._clock = clock
        self.ttl_seconds = ttl_seconds

    # -- token primitives ------------------------------------------------------------------
    def _mac(
        self, proposal_id: str, expires_at: int, video_ids: Sequence[str], nonce: str
    ) -> str:
        message = "\n".join([proposal_id, str(expires_at), ",".join(video_ids), nonce])
        return hmac.new(self._secret, message.encode("utf-8"), hashlib.sha256).hexdigest()

    @staticmethod
    def _hash(token: str) -> str:
        return hashlib.sha256(token.encode("utf-8")).hexdigest()

    # -- issue -----------------------------------------------------------------------------
    def issue(
        self,
        *,
        topic: str,
        language: str,
        max_total_seconds: int,
        max_video_seconds: int,
        playlist_title: str,
        items: Sequence[ProposalItem],
    ) -> tuple[Proposal, str]:
        """Store a proposal (zero YouTube writes) and return it with its one-time token."""
        proposal_id = "prop_" + secrets.token_hex(8)
        now = int(self._clock())
        expires_at = now + self.ttl_seconds
        ordered = tuple(
            ProposalItem(
                position=i,
                video_id=item.video_id,
                title=item.title,
                channel_id=item.channel_id,
                channel_title=item.channel_title,
                category_id=item.category_id,
                relevance=item.relevance,
                duration_seconds=item.duration_seconds,
            )
            for i, item in enumerate(items)
        )
        nonce = secrets.token_hex(16)
        mac = self._mac(proposal_id, expires_at, [i.video_id for i in ordered], nonce)
        token = f"{nonce}.{mac}"
        constraints = json.dumps(
            {
                "topic": topic,
                "language": language,
                "max_total_seconds": max_total_seconds,
                "max_video_seconds": max_video_seconds,
                "playlist_title": playlist_title,
            },
            sort_keys=True,
        )
        with self._db.transaction() as conn:
            conn.execute(
                "INSERT INTO proposal(proposal_id, constraints_json, total_seconds, expires_at,"
                " used, token_hash, created_at) VALUES (?, ?, ?, ?, 0, ?, ?)",
                (
                    proposal_id,
                    constraints,
                    sum(i.duration_seconds for i in ordered),
                    expires_at,
                    self._hash(token),
                    now,
                ),
            )
            conn.executemany(
                "INSERT INTO proposal_item(proposal_id, position, video_id, title, channel_id,"
                " channel_title, category_id, relevance, duration_seconds)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    (
                        proposal_id, i.position, i.video_id, i.title, i.channel_id,
                        i.channel_title, i.category_id, i.relevance, i.duration_seconds,
                    )
                    for i in ordered
                ],
            )
        proposal = Proposal(
            proposal_id=proposal_id,
            topic=topic,
            language=language,
            max_total_seconds=max_total_seconds,
            max_video_seconds=max_video_seconds,
            playlist_title=playlist_title,
            items=ordered,
            created_at=now,
            expires_at=expires_at,
        )
        return proposal, token

    # -- read ------------------------------------------------------------------------------
    def get(self, proposal_id: str) -> Proposal | None:
        """Load a stored proposal (used or not, expired or not), or ``None``."""
        if not isinstance(proposal_id, str):
            return None
        row = self._db.query_one(
            "SELECT constraints_json, expires_at, used, created_at FROM proposal"
            " WHERE proposal_id = ?",
            (proposal_id,),
        )
        if row is None:
            return None
        constraints = json.loads(row["constraints_json"])
        rows = self._db.query_all(
            "SELECT position, video_id, title, channel_id, channel_title, category_id,"
            " relevance, duration_seconds FROM proposal_item WHERE proposal_id = ?"
            " ORDER BY position",
            (proposal_id,),
        )
        items = tuple(
            ProposalItem(
                position=r["position"],
                video_id=r["video_id"],
                title=r["title"],
                channel_id=r["channel_id"],
                channel_title=r["channel_title"],
                category_id=r["category_id"],
                relevance=r["relevance"],
                duration_seconds=r["duration_seconds"],
            )
            for r in rows
        )
        return Proposal(
            proposal_id=proposal_id,
            topic=constraints["topic"],
            language=constraints["language"],
            max_total_seconds=constraints["max_total_seconds"],
            max_video_seconds=constraints["max_video_seconds"],
            playlist_title=constraints["playlist_title"],
            items=items,
            created_at=row["created_at"],
            expires_at=row["expires_at"],
            used=bool(row["used"]),
        )

    def is_usable(self, proposal: Proposal) -> bool:
        return not proposal.used and int(self._clock()) <= proposal.expires_at

    # -- consume ---------------------------------------------------------------------------
    def consume(self, proposal_id: str, token: str) -> Proposal:
        """Validate and atomically use the token; raises ``PROPOSAL_INVALID_OR_EXPIRED``."""
        if not isinstance(token, str) or token.count(".") != 1:
            raise _invalid()
        proposal = self.get(proposal_id)
        if proposal is None or not self.is_usable(proposal):
            raise _invalid()

        stored = self._db.query_one(
            "SELECT token_hash FROM proposal WHERE proposal_id = ?", (proposal_id,)
        )
        if stored is None or not hmac.compare_digest(stored["token_hash"], self._hash(token)):
            raise _invalid()
        nonce, mac = token.split(".")
        expected = self._mac(proposal_id, proposal.expires_at, proposal.video_ids, nonce)
        if not hmac.compare_digest(expected, mac):
            raise _invalid()

        changed = self._db.execute(
            "UPDATE proposal SET used = 1 WHERE proposal_id = ? AND used = 0 AND expires_at >= ?",
            (proposal_id, int(self._clock())),
        )
        if changed != 1:
            raise _invalid()
        return dataclasses.replace(proposal, used=True)
