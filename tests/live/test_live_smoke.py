"""Live connectivity smoke test (TQ-5, NFR-6). Runs ONLY in the scheduled live workflow.

It makes a single ``videos.list`` call (1 quota unit) with the API key sent in a header, so the
key never appears in a URL or a traceback. Pull-request CI runs with
``YOUTUBE_PROVIDER_MODE=fixture`` and ``-m "not live"``, so this test never runs there.
"""

import json
import os
import urllib.request

import pytest

pytestmark = pytest.mark.live

API_KEY = os.environ.get("YOUTUBE_API_KEY", "")
LIVE_MODE = os.environ.get("YOUTUBE_PROVIDER_MODE", "") == "live"
STABLE_PUBLIC_VIDEO_ID = "jNQXAC9IVRw"  # the first video ever uploaded to YouTube
ENDPOINT = "https://www.googleapis.com/youtube/v3/videos?part=snippet&id=" + STABLE_PUBLIC_VIDEO_ID


@pytest.mark.skipif(not (API_KEY and LIVE_MODE), reason="live mode and YOUTUBE_API_KEY required")
def test_api_key_can_read_one_public_video():
    request = urllib.request.Request(ENDPOINT, headers={"x-goog-api-key": API_KEY})
    with urllib.request.urlopen(request, timeout=20) as response:
        assert response.status == 200
        body = json.load(response)
    assert len(body["items"]) == 1
    assert body["items"][0]["id"] == STABLE_PUBLIC_VIDEO_ID


UPLOADS_ENDPOINT = (
    "https://www.googleapis.com/youtube/v3/playlistItems?part=contentDetails"
    "&maxResults=1&playlistId=UU_x5XG1OV2P6uZZ5FSM9Ttw"
)


@pytest.mark.skipif(not (API_KEY and LIVE_MODE), reason="live mode and YOUTUBE_API_KEY required")
def test_uploads_playlist_id_convention_holds():
    """LiveProvider derives a channel's uploads playlist as 'UU' + channel_id[2:] (1 unit)."""
    request = urllib.request.Request(UPLOADS_ENDPOINT, headers={"x-goog-api-key": API_KEY})
    with urllib.request.urlopen(request, timeout=20) as response:
        assert response.status == 200
        body = json.load(response)
    assert len(body["items"]) == 1
