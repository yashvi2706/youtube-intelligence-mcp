"""TQ-1/TQ-4: the error taxonomy matches SRS section 6.4 exactly (NFR-5)."""

import pytest

from youtube_mcp import errors

SRS_CODES = {
    "INVALID_VIDEO_ID",
    "VIDEO_NOT_FOUND_OR_PRIVATE",
    "INVALID_IDENTIFIER",
    "CHANNEL_NOT_FOUND",
    "INVALID_PARAMETER",
    "INSUFFICIENT_PROFILE_DATA",
    "REAUTH_REQUIRED",
    "QUOTA_BUDGET_EXCEEDED",
    "QUOTA_EXCEEDED",
    "RATE_LIMITED",
    "UPSTREAM_UNAVAILABLE",
    "NO_COMPLIANT_PLAYLIST",
    "CONFIRMATION_REQUIRED",
    "PROPOSAL_INVALID_OR_EXPIRED",
    "YOUTUBE_CHANNEL_REQUIRED",
    "PLAYLIST_PARTIALLY_CREATED",
}


def test_error_codes_match_srs_table_exactly():
    assert errors.ERROR_CODES == SRS_CODES
    assert len(errors.ALL_ERROR_CLASSES) == len(SRS_CODES)


def test_only_rate_limited_and_upstream_are_retryable():
    retryable = {c.code for c in errors.ALL_ERROR_CLASSES if c.retryable}
    assert retryable == {"RATE_LIMITED", "UPSTREAM_UNAVAILABLE"}


@pytest.mark.parametrize("cls", errors.ALL_ERROR_CLASSES)
def test_every_error_serialises_to_the_required_envelope(cls):
    err = cls("Something happened")
    body = err.to_dict()
    assert set(body) == {"code", "message", "retryable", "hint"}
    assert body["code"] == cls.code
    assert isinstance(body["retryable"], bool)
    assert body["hint"]
    assert err.to_envelope() == {"ok": False, "error": body}


def test_details_and_custom_hint_are_carried():
    err = errors.PlaylistPartiallyCreated(
        "Playlist created but some videos failed",
        hint="Add the rest by hand",
        details={"playlist_url": "https://example.invalid/p", "inserted": ["a"], "missing": ["b"]},
    )
    body = err.to_dict()
    assert body["hint"] == "Add the rest by hand"
    assert body["details"]["missing"] == ["b"]


def test_errors_are_exceptions():
    with pytest.raises(errors.YouTubeMcpError):
        raise errors.InvalidVideoId("bad")
