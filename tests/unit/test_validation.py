"""TQ-1/TQ-4/SEC-3: strict input validation (NFR-9, REQ-1.1, REQ-1.6, REQ-2.1, REQ-2.5)."""

import pytest

from youtube_mcp.errors import InvalidIdentifier, InvalidParameter, InvalidVideoId
from youtube_mcp.validation import (
    ChannelRef,
    parse_channel_identifier,
    parse_video_id,
    reject_unknown_fields,
    validate_language,
    validate_limit,
    validate_positive_seconds,
    validate_window_days,
)

VID = "dQw4w9WgXcQ"
UC = "UC" + "a" * 22


@pytest.mark.parametrize(
    "value",
    [
        VID,
        f"https://www.youtube.com/watch?v={VID}",
        f"https://youtube.com/watch?v={VID}&t=30s",
        f"https://m.youtube.com/watch?v={VID}",
        f"https://youtu.be/{VID}",
        f"  {VID}  ",
        f"{VID}\n",
    ],
)
def test_parse_video_id_accepts_valid_forms(value):
    assert parse_video_id(value) == VID


@pytest.mark.parametrize(
    "value",
    [
        "",
        "   ",
        "short",
        "this-is-way-too-long-for-an-id",
        "bad id with sp",
        "https://evil.example/watch?v=" + VID,
        "https://www.youtube.com/watch",
        "https://www.youtube.com/watch?v=tooshort",
        "https://www.youtube.com/playlist?list=" + VID,
        "javascript:alert(1)",
        "a\nb" + VID[:7],
        None,
        12345678901,
        ["a"],
    ],
)
def test_parse_video_id_rejects_malformed_input(value):
    with pytest.raises(InvalidVideoId):
        parse_video_id(value)


def test_parse_channel_identifier_accepts_id_handle_and_urls():
    assert parse_channel_identifier(UC) == ChannelRef("id", UC)
    assert parse_channel_identifier("@Fireship") == ChannelRef("handle", "@Fireship")
    assert parse_channel_identifier(f"https://www.youtube.com/channel/{UC}") == ChannelRef("id", UC)
    assert parse_channel_identifier("https://www.youtube.com/@Fireship") == ChannelRef(
        "handle", "@Fireship"
    )


@pytest.mark.parametrize(
    "value",
    [
        "",
        "Fireship",
        "@ab",
        "@" + "a" * 31,
        "@bad handle",
        "UC" + "a" * 21,
        "UD" + "a" * 22,
        "https://www.youtube.com/c/Fireship",
        "https://www.youtube.com/user/Fireship",
        "https://example.com/@Fireship",
        None,
        42,
    ],
)
def test_parse_channel_identifier_rejects_bad_input(value):
    with pytest.raises(InvalidIdentifier):
        parse_channel_identifier(value)


def test_legacy_urls_get_an_explanatory_message():
    with pytest.raises(InvalidIdentifier) as info:
        parse_channel_identifier("https://www.youtube.com/c/Fireship")
    assert "Legacy" in info.value.message


@pytest.mark.parametrize("value", [1, 10, 25])
def test_validate_limit_accepts_range(value):
    assert validate_limit(value) == value


@pytest.mark.parametrize("value", [0, 26, -1, 10.5, "10", None, True])
def test_validate_limit_rejects_out_of_range_and_wrong_types(value):
    with pytest.raises(InvalidParameter):
        validate_limit(value)


@pytest.mark.parametrize("value", [7, 90, 730])
def test_validate_window_days_accepts_range(value):
    assert validate_window_days(value) == value


@pytest.mark.parametrize("value", [6, 731, 0, "90", 1.5, False])
def test_validate_window_days_rejects_bad_values(value):
    with pytest.raises(InvalidParameter):
        validate_window_days(value)


@pytest.mark.parametrize("value", ["en", "EN", " hi ", "ja"])
def test_validate_language_normalises(value):
    assert validate_language(value) == value.strip().lower()


@pytest.mark.parametrize("value", ["eng", "e", "xx", "", "e1", None, 5])
def test_validate_language_rejects_non_iso_codes(value):
    with pytest.raises(InvalidParameter):
        validate_language(value)


def test_validate_positive_seconds():
    assert validate_positive_seconds(1200, "max_video_seconds") == 1200
    for bad in (0, -5, 1.5, "60", True):
        with pytest.raises(InvalidParameter):
            validate_positive_seconds(bad, "max_video_seconds")


def test_reject_unknown_fields():
    reject_unknown_fields({"video": "x", "limit": 3}, ["video", "limit"])
    with pytest.raises(InvalidParameter) as info:
        reject_unknown_fields({"video": "x", "admin": True}, ["video", "limit"])
    assert "admin" in info.value.message
