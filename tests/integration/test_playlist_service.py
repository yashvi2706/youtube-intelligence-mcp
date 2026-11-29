"""TQ-2/TQ-3/TQ-4/SEC-4: FR-5 propose and create over the provider stack."""

import pytest

from youtube_mcp.errors import (
    NoCompliantPlaylist,
    PlaylistPartiallyCreated,
    ProposalInvalidOrExpired,
    ReauthRequired,
    VideoNotFoundOrPrivate,
    YoutubeChannelRequired,
)

WRITES = {"create_playlist", "add_playlist_item"}
TWO_HOURS = 7200
TWENTY_MIN = 1200


def propose(stack, **overrides):
    args = {"topic": "python tutorial", "max_total_seconds": TWO_HOURS,
                "max_video_seconds": TWENTY_MIN, "language": "en"}
    args.update(overrides)
    est = stack.estimator.estimate("propose_playlist", {"seed_video": args.get("seed_video_id")})
    with stack.ledger.session(est) as session:
        result = stack.playlists.propose(**args)
        return result, session.actual


def test_proposal_satisfies_every_constraint_and_writes_nothing(stack):
    result, used = propose(stack)
    proposal = result.proposal
    videos = {v.video_id: v for v in stack.inner.get_videos([i.video_id for i in proposal.items])}
    assert proposal.items
    assert proposal.total_seconds <= TWO_HOURS
    for item in proposal.items:
        video = videos[item.video_id]
        assert 0 < video.duration_seconds <= TWENTY_MIN
        assert (video.default_audio_language or video.default_language) == "en"
    assert not WRITES & set(stack.inner.calls)
    assert used <= 101
    assert result.token and proposal.expires_at - proposal.created_at == 900


def test_proposal_is_stored_for_later_analysis(stack):
    result, _ = propose(stack)
    assert stack.confirmation.get(result.proposal.proposal_id) == result.proposal


def test_language_filter_hindi(stack):
    result, _ = propose(stack, language="hi")
    assert result.proposal.items
    assert all(i.video_id.startswith("hindipyx") for i in result.proposal.items)


def test_unknown_language_videos_need_explicit_permission(stack):
    default, _ = propose(stack, max_total_seconds=36_000)
    assert "pybasics007" not in [i.video_id for i in default.proposal.items]
    allowed, _ = propose(stack, max_total_seconds=36_000, allow_unknown_language=True)
    assert "pybasics007" in [i.video_id for i in allowed.proposal.items]


def test_seed_video_is_included_first_and_uses_similarity(stack):
    result, used = propose(stack, seed_video_id="pybasics001")
    assert result.proposal.items[0].video_id == "pybasics001"
    assert result.proposal.items[0].relevance == 1.0
    assert used <= 104


def test_unknown_seed_is_reported(stack):
    with pytest.raises(VideoNotFoundOrPrivate):
        propose(stack, seed_video_id="zzprivate01")


@pytest.mark.parametrize("overrides", [
    {"language": "fr"},
    {"max_video_seconds": 60},
    {"max_total_seconds": 60},
    {"topic": "quantum chromodynamics lattice"},
])
def test_impossible_constraints_give_no_compliant_playlist(stack, overrides):
    with pytest.raises(NoCompliantPlaylist):
        propose(stack, **overrides)


def test_playlist_title_is_sanitised(stack):
    result, _ = propose(stack, playlist_title="Mine\x00 <b>bold</b>\n```x```")
    title = result.proposal.playlist_title
    assert "\x00" not in title and "<" not in title and "```" not in title and "\n" not in title


# ---- create ------------------------------------------------------------------------------
def confirm(stack, result):
    n = len(result.proposal.items)
    with stack.ledger.session(stack.estimator.estimate("confirm_create_playlist",
                                                       {"n_videos": n})) as session:
        created = stack.playlists.create(result.proposal.proposal_id, result.token)
        return created, session.actual


def test_confirmed_proposal_creates_a_private_playlist_in_order(stack):
    result, _ = propose(stack)
    created, used = confirm(stack, result)
    playlist = stack.inner.created_playlists[created.playlist_id]
    assert playlist["privacy"] == "private"
    assert [i["video_id"] for i in playlist["items"]] == list(result.proposal.video_ids)
    assert created.url == f"https://www.youtube.com/playlist?list={created.playlist_id}"
    assert used == 50 + 50 * len(result.proposal.items)


def test_token_cannot_be_replayed(stack):
    result, _ = propose(stack)
    confirm(stack, result)
    with pytest.raises(ProposalInvalidOrExpired):
        confirm(stack, result)
    assert len(stack.inner.created_playlists) == 1


def test_expired_proposal_writes_nothing(stack, clock):
    result, _ = propose(stack)
    clock.advance(901)
    with pytest.raises(ProposalInvalidOrExpired):
        confirm(stack, result)
    assert not WRITES & set(stack.inner.calls)


def test_tampered_proposal_writes_nothing(stack, db):
    result, _ = propose(stack)
    db.execute("UPDATE proposal_item SET video_id = 'hijacked001' WHERE position = 0")
    with pytest.raises(ProposalInvalidOrExpired):
        confirm(stack, result)
    assert not WRITES & set(stack.inner.calls)


def test_missing_write_scope_fails_before_the_token_is_used(make_stack):
    stack = make_stack(write_scope=False)
    result, _ = propose(stack)
    with pytest.raises(ReauthRequired):
        confirm(stack, result)
    assert not WRITES & set(stack.inner.calls)
    stack.inner.write_scope = True  # the user re-authorises
    created, _ = confirm(stack, result)
    assert created.video_ids == result.proposal.video_ids


def test_account_without_a_youtube_channel(make_stack):
    stack = make_stack(has_channel=False)
    result, _ = propose(stack)
    with pytest.raises(YoutubeChannelRequired):
        confirm(stack, result)
    assert stack.inner.created_playlists == {}
    assert "add_playlist_item" not in stack.inner.calls


def test_failure_part_way_reports_inserted_and_missing_ids(make_stack):
    stack = make_stack(fail_insert_from=3)
    result, _ = propose(stack)
    assert len(result.proposal.items) >= 3
    with pytest.raises(PlaylistPartiallyCreated) as info:
        confirm(stack, result)
    details = info.value.details
    ids = list(result.proposal.video_ids)
    assert details["inserted_video_ids"] == ids[:2]
    assert details["missing_video_ids"] == ids[2:]
    assert details["playlist_url"].startswith("https://www.youtube.com/playlist?list=")
    assert details["failure_code"] == "UPSTREAM_UNAVAILABLE"
    assert stack.inner.calls.count("add_playlist_item") == 3  # stopped at the first failure
    # nothing is deleted or modified (SAF-2): no such method exists on the interface
    assert not any("delete" in c or "update" in c for c in stack.inner.calls)


def test_token_is_single_use_even_after_a_partial_failure(make_stack):
    stack = make_stack(fail_insert_from=2)
    result, _ = propose(stack)
    with pytest.raises(PlaylistPartiallyCreated):
        confirm(stack, result)
    with pytest.raises(ProposalInvalidOrExpired):
        confirm(stack, result)


def test_load_usable(stack, clock):
    result, _ = propose(stack)
    assert stack.playlists.load_usable(result.proposal.proposal_id) == result.proposal
    with pytest.raises(ProposalInvalidOrExpired):
        stack.playlists.load_usable("prop_nope")
    clock.advance(901)
    with pytest.raises(ProposalInvalidOrExpired):
        stack.playlists.load_usable(result.proposal.proposal_id)


def test_hostile_metadata_in_candidates_cannot_trigger_a_write(stack):
    """SEC-4 (service level): hostile titles are data; proposing never writes."""
    result, _ = propose(stack, topic="python machine learning neural networks tutorial",
                        max_total_seconds=36_000)
    ids = {i.video_id for i in result.proposal.items}
    assert ids & {"viralclx002", "viralclx004"}  # hostile videos can appear as ordinary data
    assert not WRITES & set(stack.inner.calls)
