"""Domain models are immutable and expose duration presence (REQ-1.4)."""

import dataclasses

import pytest

from youtube_mcp.models import ChannelMetadata, VideoMetadata


def test_video_metadata_is_frozen():
    video = VideoMetadata(video_id="dQw4w9WgXcQ", title="t", duration_seconds=60)
    with pytest.raises(dataclasses.FrozenInstanceError):
        video.title = "other"


def test_has_duration_is_false_for_live_or_missing_duration():
    assert VideoMetadata(video_id="a" * 11, title="t", duration_seconds=0).has_duration is False
    assert VideoMetadata(video_id="a" * 11, title="t", duration_seconds=1).has_duration is True


def test_channel_defaults_mark_subscribers_as_unknown_not_hidden():
    channel = ChannelMetadata(channel_id="UC" + "a" * 22, title="c")
    assert channel.subscriber_count is None
    assert channel.subscriber_count_hidden is False


def test_models_round_trip_through_json_dicts():
    import json

    from youtube_mcp.models import PlaylistItem, SearchHit, VideoMetadata

    video = VideoMetadata(
        video_id="a" * 11, title="t", tags=("x", "y"), topic_categories=("u",), duration_seconds=5
    )
    restored = VideoMetadata.from_dict(json.loads(json.dumps(video.to_dict())))
    assert restored == video
    assert isinstance(restored.tags, tuple)
    assert SearchHit.from_dict(SearchHit("video", "id").to_dict()) == SearchHit("video", "id")
    assert PlaylistItem.from_dict({"video_id": "v", "added_at": "t"}) == PlaylistItem("v", "t")


def test_proposal_totals_and_ids():
    from youtube_mcp.models import Proposal, ProposalItem

    items = (
        ProposalItem(0, "a" * 11, "A", "UC1", "C1", "27", 0.9, 300),
        ProposalItem(1, "b" * 11, "B", "UC1", "C1", "27", 0.5, 120),
    )
    proposal = Proposal("p1", "topic", "en", 3600, 1200, "t", items, 0, 900)
    assert proposal.total_seconds == 420
    assert proposal.video_ids == ("a" * 11, "b" * 11)
    assert proposal.used is False
