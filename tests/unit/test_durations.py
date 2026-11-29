"""TQ-1: ISO 8601 duration parsing and formatting."""

import pytest

from youtube_mcp.durations import format_duration, parse_iso8601_duration


@pytest.mark.parametrize(
    ("text", "seconds"),
    [
        ("PT15M33S", 933),
        ("PT1H", 3600),
        ("PT1H2M3S", 3723),
        ("PT45S", 45),
        ("PT5M", 300),
        ("P1DT1H", 90_000),
        ("P1W", 604_800),
        ("PT0S", 0),
        ("P0D", 0),
        ("PT1.2S", 2),
        (" PT10M ", 600),
    ],
)
def test_parse_valid_durations(text, seconds):
    assert parse_iso8601_duration(text) == seconds


@pytest.mark.parametrize(
    "text", ["", "P", "PT", "P1DT", "15:33", "PT-5M", "1H", "pt5m", "PTM", "PT5X", "PT1H2", None, 5]
)
def test_parse_rejects_malformed_durations(text):
    with pytest.raises(ValueError):
        parse_iso8601_duration(text)


@pytest.mark.parametrize(
    ("seconds", "text"),
    [
        (0, "00:00"),
        (5, "00:05"),
        (933, "15:33"),
        (3599, "59:59"),
        (3600, "01:00:00"),
        (3723, "01:02:03"),
    ],
)
def test_format_duration(seconds, text):
    assert format_duration(seconds) == text


@pytest.mark.parametrize("bad", [-1, 1.5, "10", None, True])
def test_format_duration_rejects_bad_input(bad):
    with pytest.raises(ValueError):
        format_duration(bad)
