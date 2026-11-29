"""TQ-4/SEC-1: OAuth token lifecycle, 7-day expiry, minimum scopes, safe storage (NFR-3)."""

import json
import os
import threading
import urllib.parse
import urllib.request

import pytest

from youtube_mcp.errors import ReauthRequired, UpstreamUnavailable
from youtube_mcp.http import HttpResponse
from youtube_mcp.services.auth import (
    READ_SCOPE,
    WRITE_SCOPE,
    AuthManager,
    TokenStore,
    load_client_secret,
)

CLIENT = {"installed": {"client_id": "cid", "client_secret": "csecret",
                        "auth_uri": "https://accounts.example/auth",
                        "token_uri": "https://oauth.example/token"}}


class Clock:
    now = 1_000_000.0

    def __call__(self):
        return self.now


class Transport:
    def __init__(self, status=200, payload=None):
        self.status, self.payload, self.requests = status, payload or {}, []

    def __call__(self, method, url, headers, body):
        self.requests.append((method, url, urllib.parse.parse_qs(body.decode("ascii"))))
        return HttpResponse(self.status, json.dumps(self.payload).encode("utf-8"))


@pytest.fixture
def client_file(tmp_path):
    path = tmp_path / "client.json"
    path.write_text(json.dumps(CLIENT), encoding="utf-8")
    return path


def manager(tmp_path, client_file, transport=None, clock=None):
    return AuthManager(tmp_path / "state" / "token.json", client_file,
                       transport or Transport(), clock or Clock())


def store(tmp_path, **fields):
    token = {"access_token": "old-access", "refresh_token": "refresh-1",
             "expires_at": Clock.now + 3600, "scope": READ_SCOPE}
    token.update(fields)
    TokenStore(tmp_path / "state" / "token.json").save(token)


def test_no_token_means_reauth(tmp_path, client_file):
    auth = manager(tmp_path, client_file)
    assert not auth.has_token()
    with pytest.raises(ReauthRequired):
        auth.access_token()
    with pytest.raises(ReauthRequired):
        auth.ensure_write()


def test_valid_token_is_returned_without_a_network_call(tmp_path, client_file):
    transport = Transport()
    auth = manager(tmp_path, client_file, transport)
    store(tmp_path)
    assert auth.access_token() == "old-access"
    assert transport.requests == []


def test_expired_access_token_is_refreshed_and_saved(tmp_path, client_file):
    transport = Transport(200, {"access_token": "new-access", "expires_in": 3600})
    auth = manager(tmp_path, client_file, transport)
    store(tmp_path, expires_at=Clock.now - 10)
    assert auth.access_token() == "new-access"
    sent = transport.requests[0][2]
    assert sent["grant_type"] == ["refresh_token"] and sent["refresh_token"] == ["refresh-1"]
    assert auth.store.load()["access_token"] == "new-access"
    assert auth.store.load()["refresh_token"] == "refresh-1"  # kept


def test_token_about_to_expire_is_refreshed(tmp_path, client_file):
    transport = Transport(200, {"access_token": "fresh", "expires_in": 3600})
    auth = manager(tmp_path, client_file, transport)
    store(tmp_path, expires_at=Clock.now + 30)  # inside the 60 s margin
    assert auth.access_token() == "fresh"


def test_expired_seven_day_refresh_token_asks_to_sign_in_again(tmp_path, client_file):
    transport = Transport(400, {"error": "invalid_grant"})
    auth = manager(tmp_path, client_file, transport)
    store(tmp_path, expires_at=Clock.now - 10)
    with pytest.raises(ReauthRequired):
        auth.access_token()
    assert not auth.has_token()  # the dead token is deleted


def test_google_outage_during_refresh_is_upstream_unavailable(tmp_path, client_file):
    auth = manager(tmp_path, client_file, Transport(503, {}))
    store(tmp_path, expires_at=Clock.now - 10)
    with pytest.raises(UpstreamUnavailable):
        auth.access_token()
    assert auth.has_token()  # kept: the failure was not the user's


def test_missing_refresh_token_requires_sign_in(tmp_path, client_file):
    auth = manager(tmp_path, client_file)
    store(tmp_path, refresh_token="", expires_at=Clock.now - 10)
    with pytest.raises(ReauthRequired):
        auth.access_token()


def test_missing_client_file_gives_an_actionable_error(tmp_path):
    auth = AuthManager(tmp_path / "t.json", None, Transport(), Clock())
    TokenStore(tmp_path / "t.json").save({"access_token": "a", "refresh_token": "r",
                                          "expires_at": 0, "scope": READ_SCOPE})
    with pytest.raises(ReauthRequired) as info:
        auth.access_token()
    assert "YOUTUBE_CLIENT_SECRET_PATH" in info.value.hint


def test_write_access_needs_the_write_scope(tmp_path, client_file):
    auth = manager(tmp_path, client_file)
    store(tmp_path)  # read-only token
    assert not auth.can_write()
    with pytest.raises(ReauthRequired) as info:
        auth.access_token(write=True)
    assert "signin --write" in info.value.hint
    with pytest.raises(ReauthRequired):
        auth.ensure_write()
    assert auth.access_token() == "old-access"  # reads are still fine


def test_write_scope_token_allows_writes(tmp_path, client_file):
    auth = manager(tmp_path, client_file)
    store(tmp_path, scope=f"{READ_SCOPE} {WRITE_SCOPE}")
    assert auth.can_write()
    auth.ensure_write()
    assert auth.access_token(write=True) == "old-access"


@pytest.mark.skipif(os.name != "posix", reason="POSIX permission bits")
def test_token_file_is_owner_only(tmp_path, client_file):
    store(tmp_path)
    mode = (tmp_path / "state" / "token.json").stat().st_mode & 0o777
    assert oct(mode) == "0o600"


def test_token_store_handles_garbage_and_missing_files(tmp_path):
    token_store = TokenStore(tmp_path / "t.json")
    assert token_store.load() is None
    (tmp_path / "t.json").write_text("not json", encoding="utf-8")
    assert token_store.load() is None
    token_store.delete()  # deleting a bad or absent file never raises
    token_store.delete()


def test_client_secret_loading(tmp_path, client_file):
    assert load_client_secret(client_file)["client_id"] == "cid"
    with pytest.raises(ReauthRequired):
        load_client_secret(tmp_path / "missing.json")
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"installed": {}}), encoding="utf-8")
    with pytest.raises(ReauthRequired):
        load_client_secret(bad)


# ---- sign-in (loopback + PKCE), driven by a simulated browser -----------------------------------
def simulated_browser(tamper_state=False, give_code=True):
    seen = {}

    def open_browser(url):
        query = urllib.parse.parse_qs(urllib.parse.urlparse(url).query)
        seen.update({k: v[0] for k, v in query.items()})
        redirect = f"{query['redirect_uri'][0]}/?" + urllib.parse.urlencode(
            {"state": "wrong" if tamper_state else query["state"][0],
             **({"code": "auth-code"} if give_code else {})})
        threading.Thread(target=lambda: urllib.request.urlopen(redirect, timeout=5).read(),
                         daemon=True).start()

    return open_browser, seen


def test_sign_in_requests_only_the_read_scope_by_default(tmp_path, client_file):
    transport = Transport(200, {"access_token": "a", "refresh_token": "r", "expires_in": 3600,
                                "scope": READ_SCOPE})
    auth = manager(tmp_path, client_file, transport)
    browser, seen = simulated_browser()
    granted = auth.sign_in(open_browser=browser, timeout=10)
    assert seen["scope"] == READ_SCOPE  # least privilege (NFR-3, SEC-1)
    assert seen["code_challenge_method"] == "S256" and seen["redirect_uri"].startswith(
        "http://127.0.0.1:")
    assert seen["access_type"] == "offline"
    assert granted == {READ_SCOPE}
    sent = transport.requests[0][2]
    assert sent["grant_type"] == ["authorization_code"] and sent["code"] == ["auth-code"]
    assert sent["code_verifier"][0] and sent["client_secret"] == ["csecret"]
    assert auth.store.load()["refresh_token"] == "r"


def test_sign_in_with_write_adds_the_write_scope(tmp_path, client_file):
    both = f"{READ_SCOPE} {WRITE_SCOPE}"
    transport = Transport(200, {"access_token": "a", "refresh_token": "r", "scope": both})
    auth = manager(tmp_path, client_file, transport)
    browser, seen = simulated_browser()
    auth.sign_in(write=True, open_browser=browser, timeout=10)
    assert set(seen["scope"].split()) == {READ_SCOPE, WRITE_SCOPE}
    assert auth.can_write()


def test_sign_in_rejects_a_mismatched_state(tmp_path, client_file):
    auth = manager(tmp_path, client_file, Transport(200, {"access_token": "a"}))
    browser, _ = simulated_browser(tamper_state=True)
    with pytest.raises(ReauthRequired):
        auth.sign_in(open_browser=browser, timeout=10)
    assert not auth.has_token()


def test_sign_in_without_a_code_fails(tmp_path, client_file):
    auth = manager(tmp_path, client_file, Transport(200, {"access_token": "a"}))
    browser, _ = simulated_browser(give_code=False)
    with pytest.raises(ReauthRequired):
        auth.sign_in(open_browser=browser, timeout=10)


def test_sign_in_fails_when_google_rejects_the_code(tmp_path, client_file):
    auth = manager(tmp_path, client_file, Transport(400, {"error": "invalid_grant"}))
    browser, _ = simulated_browser()
    with pytest.raises(ReauthRequired):
        auth.sign_in(open_browser=browser, timeout=10)
    assert not auth.has_token()


def test_cli_status_and_signout_never_print_tokens(tmp_path, client_file, monkeypatch, capsys):
    from youtube_mcp.services.auth import main

    monkeypatch.setenv("YOUTUBE_MCP_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("YOUTUBE_CLIENT_SECRET_PATH", str(client_file))
    # Isolate from the developer's real sign-in (DEF-TEST-ENV): a set YOUTUBE_TOKEN_PATH would
    # make this test read, and even delete, the real token.
    monkeypatch.delenv("YOUTUBE_TOKEN_PATH", raising=False)
    assert main(["status"]) == 1
    TokenStore(tmp_path / "home" / "token.json").save(
        {"access_token": "SECRET-ACCESS", "refresh_token": "SECRET-REFRESH",
         "expires_at": 0, "scope": READ_SCOPE})
    assert main(["status"]) == 0
    assert main(["signout"]) == 0
    printed = capsys.readouterr().out
    assert "SECRET" not in printed and "Signed in" in printed
    assert not (tmp_path / "home" / "token.json").exists()
