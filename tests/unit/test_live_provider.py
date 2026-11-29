"""TQ-2/TQ-4/SEC-1/SEC-2: LiveProvider against recorded API responses (no network).

A fake transport returns recorded-style JSON from tests/fixtures/api and records every request,
so the tests can check URLs, headers, retries and the mapping of YouTube errors.
"""

import json
import urllib.parse
from pathlib import Path

import pytest

from youtube_mcp.errors import (
    ChannelNotFound,
    InvalidParameter,
    QuotaExceeded,
    RateLimited,
    ReauthRequired,
    UpstreamUnavailable,
    VideoNotFoundOrPrivate,
    YoutubeChannelRequired,
)
from youtube_mcp.http import HttpResponse
from youtube_mcp.providers.live import (
    LiveProvider,
    channel_from_api,
    map_error,
    video_from_api,
)

API = Path(__file__).resolve().parents[1] / "fixtures" / "api"
KEY = "test-api-key-not-real"


def load(name):
    return json.loads((API / name).read_text(encoding="utf-8"))


class FakeTransport:
    """Returns queued responses in order and records the requests."""

    def __init__(self, *responses):
        self.queue = list(responses)
        self.requests = []

    def __call__(self, method, url, headers, body):
        self.requests.append((method, url, dict(headers), body))
        status, payload = self.queue.pop(0) if len(self.queue) > 1 else self.queue[0]
        return HttpResponse(status, json.dumps(payload).encode("utf-8"))


class FakeAuth:
    def __init__(self, signed_in=True, write=True):
        self.signed_in, self.write = signed_in, write
        self.calls = []

    def has_token(self):
        return self.signed_in

    def access_token(self, *, write=False):
        self.calls.append(write)
        if not self.signed_in or (write and not self.write):
            raise ReauthRequired("no token")
        return "fake-bearer-token"

    def ensure_write(self):
        if not (self.signed_in and self.write):
            raise ReauthRequired("no write")


def make(*responses, auth=None, key=KEY):
    transport = FakeTransport(*responses)
    sleeps = []
    return LiveProvider(key, auth, transport, sleeps.append), transport, sleeps


def query(url):
    return urllib.parse.parse_qs(urllib.parse.urlparse(url).query)


# ---- mapping --------------------------------------------------------------------------------
def test_video_mapping():
    video = video_from_api(load("videos_list.json")["items"][0])
    assert video.video_id == "pybasics001"
    assert video.duration_seconds == 14 * 60 + 20
    assert video.tags == ("python", "tutorial")
    assert video.default_audio_language == "en-US"
    assert video.topic_categories == ("https://en.wikipedia.org/wiki/Computer_programming",)


def test_live_stream_has_zero_duration_and_missing_fields_default():
    live = video_from_api(load("videos_list.json")["items"][1])
    assert live.duration_seconds == 0 and live.tags == () and live.default_language == ""


def test_channel_mapping_and_hidden_subscribers():
    first, hidden = (channel_from_api(i) for i in load("channels_list.json")["items"])
    assert first.handle == "@codecraftpython" and first.subscriber_count == 120000
    assert first.uploads_playlist_id == "UUCodeCraftPythonxxxxxxx"
    assert hidden.subscriber_count is None and hidden.subscriber_count_hidden


@pytest.mark.parametrize(
    ("status", "reason", "error"),
    [
        (401, "authError", ReauthRequired),
        (403, "quotaExceeded", QuotaExceeded),
        (403, "dailyLimitExceeded", QuotaExceeded),
        (403, "youtubeSignupRequired", YoutubeChannelRequired),
        (403, "insufficientPermissions", ReauthRequired),
        (403, "forbidden", InvalidParameter),
        (404, "videoNotFound", VideoNotFoundOrPrivate),
        (404, "channelNotFound", ChannelNotFound),
        (404, "playlistNotFound", InvalidParameter),
        (400, "badRequest", InvalidParameter),
        (418, "", UpstreamUnavailable),
    ],
)
def test_error_mapping(status, reason, error):
    assert isinstance(map_error(status, reason), error)


# ---- requests ---------------------------------------------------------------------------------
def test_api_key_is_sent_in_a_header_never_in_the_url():
    provider, transport, _ = make((200, load("videos_list.json")))
    provider.get_videos(["pybasics001", "nnweekly005"])
    method, url, headers, _body = transport.requests[0]
    assert method == "GET" and url.startswith("https://www.googleapis.com/youtube/v3/videos?")
    assert headers["x-goog-api-key"] == KEY and "Authorization" not in headers
    assert KEY not in url
    params = query(url)
    assert params["id"] == ["pybasics001,nnweekly005"]
    assert params["part"] == ["snippet,contentDetails,topicDetails"]


def test_empty_id_list_makes_no_request():
    provider, transport, _ = make((200, {}))
    assert provider.get_videos([]) == [] and provider.get_channels([]) == []
    assert transport.requests == []


def test_get_channels_and_resolve_handle():
    provider, transport, _ = make((200, load("channels_list.json")))
    assert len(provider.get_channels(["UCCodeCraftPythonxxxxxxx"])) == 2
    channel = provider.resolve_handle("@codecraftpython")
    assert channel.channel_id == "UCCodeCraftPythonxxxxxxx"
    assert query(transport.requests[1][1])["forHandle"] == ["@codecraftpython"]


def test_resolve_handle_not_found():
    provider, _, _ = make((200, {"items": []}))
    with pytest.raises(ChannelNotFound):
        provider.resolve_handle("@nobody")


def test_search_filters_by_kind_and_costs_one_call():
    provider, transport, _ = make((200, load("search_videos.json")))
    hits = provider.search("python", "video", 99)
    assert [h.item_id for h in hits] == ["pybasics001", "pybasics002"]
    assert query(transport.requests[0][1])["maxResults"] == ["50"]
    assert query(transport.requests[0][1])["type"] == ["video"]
    channels, _, _ = make((200, load("search_channels.json")))
    assert [h.item_id for h in channels.search("python", "channel", 5)] == [
        "UCCodeCraftPythonxxxxxxx"]


def test_uploads_use_the_uploads_playlist_convention_and_paginate():
    provider, transport, _ = make((200, load("playlist_items_page1.json")),
                                  (200, load("playlist_items_page2.json")))
    ids = provider.get_channel_uploads("UCCodeCraftPythonxxxxxxx", 10)
    assert ids == ["pybasics001", "pybasics002", "pybasics003"]
    first, second = transport.requests
    assert query(first[1])["playlistId"] == ["UUCodeCraftPythonxxxxxxx"]
    assert query(second[1])["pageToken"] == ["PAGE2"]


def test_uploads_limit_caps_the_result():
    provider, _, _ = make((200, load("playlist_items_page1.json")))
    assert len(provider.get_channel_uploads("UCCodeCraftPythonxxxxxxx", 1)) == 1


def test_channel_without_uploads_playlist_returns_empty():
    provider, _, _ = make((404, load("error_playlist_not_found.json")))
    assert provider.get_channel_uploads("UCCodeCraftPythonxxxxxxx", 5) == []


# ---- user data and auth ----------------------------------------------------------------------
def test_user_reads_use_the_bearer_token_not_the_key():
    auth = FakeAuth()
    provider, transport, _ = make((200, load("subscriptions_list.json")), auth=auth)
    subs = provider.list_subscriptions(10)
    assert subs[0].channel_id == "UCCodeCraftPythonxxxxxxx"
    assert subs[0].subscribed_at == "2026-03-01T09:00:00Z"
    headers = transport.requests[0][2]
    assert headers["Authorization"] == "Bearer fake-bearer-token"
    assert "x-goog-api-key" not in headers
    assert query(transport.requests[0][1])["mine"] == ["true"]
    assert auth.calls == [False]  # read-only scope only (SEC-1)


def test_liked_videos_and_playlists():
    provider, transport, _ = make((200, load("videos_list.json")), auth=FakeAuth())
    assert len(provider.list_liked_videos(5)) == 2
    assert query(transport.requests[0][1])["myRating"] == ["like"]
    provider2, _, _ = make((200, load("playlists_list.json")), auth=FakeAuth())
    playlist = provider2.list_user_playlists()[0]
    assert (playlist.playlist_id, playlist.title, playlist.item_count) == (
        "PLfixtureWatchLater1", "Study Queue", 3)


def test_user_reads_without_sign_in_need_reauth():
    provider, transport, _ = make((200, {}), auth=FakeAuth(signed_in=False))
    with pytest.raises(ReauthRequired):
        provider.list_liked_videos()
    assert transport.requests == []
    no_auth, _, _ = make((200, {}), auth=None)
    with pytest.raises(ReauthRequired):
        no_auth.list_subscriptions()


def test_no_key_and_no_token_gives_a_helpful_reauth_error():
    provider, transport, _ = make((200, {}), key=None, auth=FakeAuth(signed_in=False))
    with pytest.raises(ReauthRequired) as info:
        provider.get_videos(["pybasics001"])
    assert "YOUTUBE_API_KEY" in info.value.hint and transport.requests == []


def test_public_read_falls_back_to_the_token_without_a_key():
    provider, transport, _ = make((200, load("videos_list.json")), key=None, auth=FakeAuth())
    provider.get_videos(["pybasics001"])
    assert transport.requests[0][2]["Authorization"].startswith("Bearer ")


def test_playlist_items_prefer_the_token_when_signed_in():
    provider, transport, _ = make((200, load("playlist_items_page2.json")), auth=FakeAuth())
    items = provider.list_playlist_items("PLfixtureWatchLater1")
    assert items[0].video_id == "pybasics003" and items[0].added_at == "2026-10-04T08:00:00Z"
    assert "Authorization" in transport.requests[0][2]


# ---- writes -------------------------------------------------------------------------------------
def test_create_playlist_is_private_and_uses_the_write_scope():
    auth = FakeAuth()
    provider, transport, _ = make((200, load("playlist_insert.json")), auth=auth)
    playlist_id = provider.create_playlist("My list", "desc")
    assert playlist_id == "PLnewlyCreated0001"
    method, url, headers, body = transport.requests[0]
    assert method == "POST" and "/playlists?" in url
    assert json.loads(body)["status"]["privacyStatus"] == "private"
    assert headers["Content-Type"] == "application/json"
    assert auth.calls == [True]


def test_add_playlist_item_body():
    provider, transport, _ = make((200, {"id": "item"}), auth=FakeAuth())
    provider.add_playlist_item("PLx", "pybasics001")
    body = json.loads(transport.requests[0][3])
    assert body["snippet"]["playlistId"] == "PLx"
    assert body["snippet"]["resourceId"] == {"kind": "youtube#video", "videoId": "pybasics001"}


def test_write_without_write_scope_is_refused_before_any_request():
    provider, transport, _ = make((200, {}), auth=FakeAuth(write=False))
    with pytest.raises(ReauthRequired):
        provider.create_playlist("x")
    with pytest.raises(ReauthRequired):
        provider.ensure_write_access()
    assert transport.requests == []


def test_write_access_check_without_auth_manager():
    with pytest.raises(ReauthRequired):
        LiveProvider(KEY, None, FakeTransport((200, {}))).ensure_write_access()


def test_signup_required_maps_to_youtube_channel_required():
    provider, _, _ = make((403, load("error_signup_required.json")), auth=FakeAuth())
    with pytest.raises(YoutubeChannelRequired):
        provider.create_playlist("x")


# ---- errors and retries (TQ-4) -----------------------------------------------------------------
def test_quota_exceeded_is_not_retried():
    provider, transport, sleeps = make((403, load("error_quota_exceeded.json")))
    with pytest.raises(QuotaExceeded):
        provider.get_videos(["pybasics001"])
    assert len(transport.requests) == 1 and sleeps == []


def test_video_not_found_error():
    provider, _, _ = make((404, load("error_video_not_found.json")))
    with pytest.raises(VideoNotFoundOrPrivate):
        provider.get_videos(["pybasics001"])


def test_http_429_backs_off_then_succeeds():
    provider, transport, sleeps = make((429, {}), (429, {}), (200, load("videos_list.json")))
    assert len(provider.get_videos(["pybasics001"])) == 2
    assert sleeps == [1.0, 2.0] and len(transport.requests) == 3


def test_persistent_429_becomes_rate_limited_after_three_retries():
    provider, transport, sleeps = make((429, {}))
    with pytest.raises(RateLimited):
        provider.get_videos(["pybasics001"])
    assert sleeps == [1.0, 2.0, 4.0] and len(transport.requests) == 4


def test_rate_limit_reason_on_403_is_retried_like_429():
    provider, _, sleeps = make((403, load("error_rate_limit.json")))
    with pytest.raises(RateLimited):
        provider.get_videos(["pybasics001"])
    assert sleeps == [1.0, 2.0, 4.0]


def test_persistent_5xx_becomes_upstream_unavailable():
    provider, transport, sleeps = make((503, {}))
    with pytest.raises(UpstreamUnavailable):
        provider.search("python")
    assert sleeps == [1.0, 2.0, 4.0] and len(transport.requests) == 4


def test_transient_5xx_then_success():
    provider, _, sleeps = make((500, {}), (200, load("search_videos.json")))
    assert provider.search("python")
    assert sleeps == [1.0]


def test_garbage_response_body_is_handled():
    class Garbage:
        def __call__(self, *args):
            return HttpResponse(200, b"<html>not json</html>")

    provider = LiveProvider(KEY, None, Garbage(), lambda s: None)
    assert provider.get_videos(["pybasics001"]) == []


def test_errors_never_echo_the_key_or_upstream_text():
    body = {"error": {"code": 403, "message": f"secret {KEY} leaked",
                      "errors": [{"reason": "forbidden"}]}}
    provider, _, _ = make((403, body))
    with pytest.raises(InvalidParameter) as info:
        provider.get_videos(["pybasics001"])
    assert KEY not in info.value.message and "leaked" not in info.value.message


def test_only_the_eight_documented_endpoints_are_used():
    allowed = {"/videos", "/channels", "/playlists", "/playlistItems", "/subscriptions", "/search"}
    provider, transport, _ = make((200, {"items": []}), auth=FakeAuth())
    provider.get_videos(["a"])
    provider.get_channels(["b"])
    provider.search("q")
    provider.list_liked_videos(1)
    provider.list_subscriptions(1)
    provider.list_user_playlists(1)
    provider.list_playlist_items("PLx", 1)
    provider.get_channel_uploads("UC" + "a" * 22, 1)
    paths = {
        urllib.parse.urlparse(r[1]).path.replace("/youtube/v3", "") for r in transport.requests
    }
    assert paths <= allowed
