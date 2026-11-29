"""FR-5 use cases: build a constraint-compliant proposal, then create it after confirmation.

``PlaylistService.propose`` performs zero YouTube writes (REQ-5.3). ``PlaylistService.create``
creates a private playlist only with a valid, unused, unexpired token (REQ-5.4) and reports a
partial failure with the playlist URL and the inserted/missing IDs (REQ-5.8). Human consent is
checked by the tool layer before ``create`` is called (ADR-0008).
"""

from __future__ import annotations

from dataclasses import dataclass

from youtube_mcp.errors import (
    NoCompliantPlaylist,
    PlaylistPartiallyCreated,
    ProposalInvalidOrExpired,
    VideoNotFoundOrPrivate,
    YouTubeMcpError,
)
from youtube_mcp.intelligence.playlist import (
    Candidate,
    filter_videos,
    select_playlist,
    topic_relevance,
)
from youtube_mcp.intelligence.similarity import rank_videos
from youtube_mcp.models import Proposal, ProposalItem, VideoMetadata
from youtube_mcp.providers.base import YouTubeProvider
from youtube_mcp.sanitize import clean_text
from youtube_mcp.services.confirmation import ConfirmationService
from youtube_mcp.services.discovery import SEARCH_RESULTS, fetch_videos
from youtube_mcp.services.quota import SEED_UPLOADS

MIN_RELEVANCE = 0.05  # candidates below this are not on topic and are never selected
MAX_TITLE = 150
PLAYLIST_URL = "https://www.youtube.com/playlist?list="


@dataclass(frozen=True)
class ProposalResult:
    proposal: Proposal
    token: str
    candidates_considered: int
    candidates_compliant: int


@dataclass(frozen=True)
class CreatedPlaylist:
    playlist_id: str
    url: str
    video_ids: tuple[str, ...]


def playlist_url(playlist_id: str) -> str:
    return PLAYLIST_URL + playlist_id


class PlaylistService:
    def __init__(self, provider: YouTubeProvider, confirmation: ConfirmationService) -> None:
        self._provider = provider
        self._confirmation = confirmation

    # -- step 1: propose -------------------------------------------------------------------
    def propose(
        self,
        *,
        topic: str,
        max_total_seconds: int,
        max_video_seconds: int,
        language: str,
        seed_video_id: str | None = None,
        allow_unknown_language: bool = False,
        playlist_title: str | None = None,
    ) -> ProposalResult:
        provider = self._provider
        seed: VideoMetadata | None = None
        ids: list[str] = []
        if seed_video_id:
            found = provider.get_videos([seed_video_id])
            if not found:
                raise VideoNotFoundOrPrivate("The seed video was not found, or it is private.")
            seed = found[0]
            if seed.channel_id:
                ids += provider.get_channel_uploads(seed.channel_id, SEED_UPLOADS)
            ids.append(seed.video_id)
        ids += [hit.item_id for hit in provider.search(topic, "video", SEARCH_RESULTS)]

        videos = list(fetch_videos(provider, ids).values())
        compliant = filter_videos(
            videos,
            max_video_seconds=max_video_seconds,
            language=language,
            allow_unknown_language=allow_unknown_language,
        )
        if seed is not None:
            relevance = {
                s.video.video_id: s.score
                for s in rank_videos(seed, compliant, limit=len(compliant))
            }
            relevance[seed.video_id] = 1.0
        else:
            relevance = topic_relevance(topic, compliant)

        by_id = {v.video_id: v for v in compliant}
        candidates = [
            Candidate(video_id, score, by_id[video_id].duration_seconds)
            for video_id, score in relevance.items()
            if score >= MIN_RELEVANCE and video_id in by_id
        ]
        chosen = select_playlist(candidates, max_total_seconds, max_video_seconds)
        if not chosen:
            raise NoCompliantPlaylist("No set of videos satisfies all the constraints.")

        items = tuple(
            ProposalItem(
                position=i,
                video_id=c.video_id,
                title=by_id[c.video_id].title,
                channel_id=by_id[c.video_id].channel_id,
                channel_title=by_id[c.video_id].channel_title,
                category_id=by_id[c.video_id].category_id,
                relevance=c.relevance,
                duration_seconds=c.duration_seconds,
            )
            for i, c in enumerate(chosen)
        )
        title = clean_text(playlist_title or f"{topic} (curated)", MAX_TITLE) or "Curated playlist"
        proposal, token = self._confirmation.issue(
            topic=clean_text(topic, 200),
            language=language,
            max_total_seconds=max_total_seconds,
            max_video_seconds=max_video_seconds,
            playlist_title=title,
            items=items,
        )
        return ProposalResult(proposal, token, len(videos), len(compliant))

    # -- step 2: create --------------------------------------------------------------------
    def create(self, proposal_id: str, token: str) -> CreatedPlaylist:
        """Create the private playlist. Call only after human consent has been obtained."""
        provider = self._provider
        provider.ensure_write_access()  # fail before the token is used up
        proposal = self._confirmation.consume(proposal_id, token)

        description = (
            f"Created with YouTube Intelligence MCP from proposal {proposal.proposal_id}."
        )
        playlist_id = provider.create_playlist(proposal.playlist_title, description, "private")

        inserted: list[str] = []
        for video_id in proposal.video_ids:
            try:
                provider.add_playlist_item(playlist_id, video_id)
            except Exception as exc:  # any failure after creation is a partial result
                missing = [v for v in proposal.video_ids if v not in inserted]
                reason = exc.code if isinstance(exc, YouTubeMcpError) else "UNKNOWN"
                raise PlaylistPartiallyCreated(
                    "The playlist was created but not every video could be added.",
                    details={
                        "playlist_url": playlist_url(playlist_id),
                        "inserted_video_ids": inserted,
                        "missing_video_ids": missing,
                        "failure_code": reason,
                    },
                ) from exc
            inserted.append(video_id)
        return CreatedPlaylist(playlist_id, playlist_url(playlist_id), tuple(inserted))

    # -- helpers for the tool layer --------------------------------------------------------
    def load_usable(self, proposal_id: str) -> Proposal:
        """Fetch a proposal that can still be confirmed, else ``PROPOSAL_INVALID_OR_EXPIRED``."""
        proposal = self._confirmation.get(proposal_id)
        if proposal is None or not self._confirmation.is_usable(proposal):
            raise ProposalInvalidOrExpired(
                "The proposal ID or confirmation token is invalid, expired, or already used."
            )
        return proposal
