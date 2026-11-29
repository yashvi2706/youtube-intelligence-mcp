"""TQ-1/TQ-4/SEC-4: confirmation token is tamper-proof, expiring and single-use (ADR-0008)."""

import pytest

from youtube_mcp.errors import ProposalInvalidOrExpired
from youtube_mcp.models import ProposalItem
from youtube_mcp.services.confirmation import ConfirmationService

SECRET = b"unit-test-secret-0123456789abcdef"


def items(*ids):
    return [ProposalItem(0, i, f"title {i}", "UC1", "Chan", "27", 0.5, 300) for i in ids]


@pytest.fixture
def service(db, clock):
    return ConfirmationService(db, SECRET, clock, ttl_seconds=900)


def issue(service, ids=("a" * 11, "b" * 11)):
    return service.issue(topic="python", language="en", max_total_seconds=3600,
                         max_video_seconds=1200, playlist_title="T", items=items(*ids))


def test_issue_stores_the_proposal_and_returns_a_token(service):
    proposal, token = issue(service)
    assert proposal.proposal_id.startswith("prop_")
    assert proposal.expires_at - proposal.created_at == 900
    assert [i.position for i in proposal.items] == [0, 1]
    assert "." in token and not proposal.used
    stored = service.get(proposal.proposal_id)
    assert stored == proposal


def test_only_the_token_hash_is_stored(service, db):
    _, token = issue(service)
    nonce = token.split(".")[0]
    dump = " ".join(str(tuple(r)) for r in db.query_all("SELECT * FROM proposal"))
    assert token not in dump and nonce not in dump


def test_valid_token_is_accepted_once(service):
    proposal, token = issue(service)
    consumed = service.consume(proposal.proposal_id, token)
    assert consumed.used and consumed.video_ids == proposal.video_ids
    with pytest.raises(ProposalInvalidOrExpired):
        service.consume(proposal.proposal_id, token)  # replay


def test_expired_token_is_rejected(service, clock):
    proposal, token = issue(service)
    clock.advance(901)
    with pytest.raises(ProposalInvalidOrExpired):
        service.consume(proposal.proposal_id, token)


def test_token_valid_until_the_expiry_second(service, clock):
    proposal, token = issue(service)
    clock.advance(900)
    assert service.consume(proposal.proposal_id, token).used


@pytest.mark.parametrize("bad", ["", "nodot", "a.b.c", "x." , ".y", None, 123, b"a.b"])
def test_malformed_tokens_are_rejected(service, bad):
    proposal, _ = issue(service)
    with pytest.raises(ProposalInvalidOrExpired):
        service.consume(proposal.proposal_id, bad)


def test_wrong_token_does_not_burn_the_real_one(service):
    proposal, token = issue(service)
    nonce, mac = token.split(".")
    with pytest.raises(ProposalInvalidOrExpired):
        service.consume(proposal.proposal_id, f"{nonce}.{'0' * len(mac)}")
    assert service.consume(proposal.proposal_id, token).used


def test_token_of_another_proposal_is_rejected(service):
    first, first_token = issue(service)
    second, second_token = issue(service, ids=("c" * 11,))
    with pytest.raises(ProposalInvalidOrExpired):
        service.consume(first.proposal_id, second_token)
    assert service.consume(second.proposal_id, second_token).used
    assert service.consume(first.proposal_id, first_token).used


def test_unknown_proposal_is_rejected(service):
    _, token = issue(service)
    with pytest.raises(ProposalInvalidOrExpired):
        service.consume("prop_missing", token)
    assert service.get("prop_missing") is None
    assert service.get(None) is None


def test_tampered_video_list_invalidates_the_token(service, db):
    proposal, token = issue(service)
    db.execute("UPDATE proposal_item SET video_id = ? WHERE proposal_id = ? AND position = 1",
               ("z" * 11, proposal.proposal_id))
    with pytest.raises(ProposalInvalidOrExpired):
        service.consume(proposal.proposal_id, token)


def test_reordered_video_list_invalidates_the_token(service, db):
    proposal, token = issue(service)
    db.execute("UPDATE proposal_item SET position = 5 WHERE proposal_id = ? AND position = 0",
               (proposal.proposal_id,))
    db.execute("UPDATE proposal_item SET position = 0 WHERE proposal_id = ? AND position = 1",
               (proposal.proposal_id,))
    db.execute("UPDATE proposal_item SET position = 1 WHERE proposal_id = ? AND position = 5",
               (proposal.proposal_id,))
    with pytest.raises(ProposalInvalidOrExpired):
        service.consume(proposal.proposal_id, token)


def test_extended_expiry_invalidates_the_token(service, db):
    proposal, token = issue(service)
    db.execute("UPDATE proposal SET expires_at = expires_at + 99999 WHERE proposal_id = ?",
               (proposal.proposal_id,))
    with pytest.raises(ProposalInvalidOrExpired):
        service.consume(proposal.proposal_id, token)


def test_token_from_a_different_server_secret_is_rejected(db, clock):
    other = ConfirmationService(db, b"another-secret-0123456789abcdef", clock)
    proposal, token = issue(ConfirmationService(db, SECRET, clock))
    with pytest.raises(ProposalInvalidOrExpired):
        other.consume(proposal.proposal_id, token)


def test_all_failures_use_the_same_message(service, clock):
    proposal, token = issue(service)
    messages = set()
    for call in (lambda: service.consume("prop_x", token),
                 lambda: service.consume(proposal.proposal_id, "bad"),
                 lambda: service.consume(proposal.proposal_id, "a.b")):
        with pytest.raises(ProposalInvalidOrExpired) as info:
            call()
        messages.add(info.value.message)
    assert len(messages) == 1


def test_short_secret_is_refused(db):
    with pytest.raises(ValueError):
        ConfirmationService(db, b"short")


def test_is_usable_reflects_used_and_expiry(service, clock):
    proposal, token = issue(service)
    assert service.is_usable(proposal)
    service.consume(proposal.proposal_id, token)
    assert not service.is_usable(service.get(proposal.proposal_id))
