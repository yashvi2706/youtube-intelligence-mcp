"""OAuth 2.0 for installed apps: token storage, refresh and loopback sign-in (NFR-3, ADR-0010).

* Scopes: ``youtube.readonly`` by default; the write scope ``youtube`` only when the user runs
  ``sign-in --write`` (needed for confirmed playlist creation).
* Tokens live in a file outside the repository with owner-only permissions. They are never
  printed, logged or returned by any tool.
* While the consent screen is in Testing mode, refresh tokens expire after 7 days. A refresh
  that Google rejects (``invalid_grant``) deletes the stored token and raises ``REAUTH_REQUIRED``.
* Sign-in uses the authorisation-code flow with PKCE and a loopback redirect on 127.0.0.1.
"""

from __future__ import annotations

import base64
import hashlib
import json
import secrets
import threading
import time
import urllib.parse
import webbrowser
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any

from youtube_mcp.errors import ReauthRequired, UpstreamUnavailable
from youtube_mcp.http import HttpResponse, Transport, urllib_transport
from youtube_mcp.storage import restrict_permissions

READ_SCOPE = "https://www.googleapis.com/auth/youtube.readonly"
WRITE_SCOPE = "https://www.googleapis.com/auth/youtube"
WRITE_SCOPES = frozenset({WRITE_SCOPE, "https://www.googleapis.com/auth/youtube.force-ssl"})
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
EXPIRY_MARGIN_SECONDS = 60


class TokenStore:
    """JSON token file with owner-only permissions."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)

    def load(self) -> dict[str, Any] | None:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return data if isinstance(data, dict) else None

    def save(self, token: dict[str, Any]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(token), encoding="utf-8")
        restrict_permissions(self.path)

    def delete(self) -> None:
        try:
            self.path.unlink()
        except OSError:
            pass


def load_client_secret(path: Path | None) -> dict[str, Any]:
    """Read ``client_id`` and ``client_secret`` from a Google client-secret JSON file."""
    if path is None:
        raise ReauthRequired(
            "No OAuth client file is configured.",
            hint="Set YOUTUBE_CLIENT_SECRET_PATH to your Google client-secret JSON file.",
        )
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ReauthRequired(
            "The OAuth client file could not be read.",
            hint="Check YOUTUBE_CLIENT_SECRET_PATH points to the downloaded client JSON.",
        ) from exc
    section = raw.get("installed") or raw.get("web") or {}
    if "client_id" not in section:
        raise ReauthRequired("The OAuth client file has no client_id.")
    return {
        "client_id": section["client_id"],
        "client_secret": section.get("client_secret", ""),
        "token_uri": section.get("token_uri", TOKEN_URL),
        "auth_uri": section.get("auth_uri", AUTH_URL),
    }


def _form(data: dict[str, str]) -> bytes:
    return urllib.parse.urlencode(data).encode("ascii")


class AuthManager:
    def __init__(
        self,
        token_path: Path,
        client_secret_path: Path | None = None,
        transport: Transport = urllib_transport,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.store = TokenStore(token_path)
        self.client_secret_path = client_secret_path
        self._transport = transport
        self._clock = clock

    # -- state -----------------------------------------------------------------------------
    def has_token(self) -> bool:
        return self.store.load() is not None

    def granted_scopes(self) -> set[str]:
        token = self.store.load() or {}
        return set(str(token.get("scope", "")).split())

    def can_write(self) -> bool:
        return bool(self.granted_scopes() & WRITE_SCOPES)

    # -- access tokens ---------------------------------------------------------------------
    def access_token(self, *, write: bool = False) -> str:
        """Return a valid access token, refreshing it if needed (``REAUTH_REQUIRED`` if not)."""
        token = self.store.load()
        if not token or not (token.get("refresh_token") or token.get("access_token")):
            raise ReauthRequired("No Google authorisation is stored.")
        if write and not self.can_write():
            raise ReauthRequired(
                "The stored authorisation does not include write access.",
                hint="Run: python -m youtube_mcp.auth signin --write",
            )
        if float(token.get("expires_at", 0)) - EXPIRY_MARGIN_SECONDS > self._clock():
            return str(token["access_token"])
        return self._refresh(token)

    def ensure_write(self) -> None:
        if not self.has_token():
            raise ReauthRequired("No Google authorisation is stored.")
        if not self.can_write():
            raise ReauthRequired(
                "The stored authorisation does not include write access.",
                hint="Run: python -m youtube_mcp.auth signin --write",
            )

    def _refresh(self, token: dict[str, Any]) -> str:
        refresh_token = token.get("refresh_token")
        if not refresh_token:
            self.store.delete()
            raise ReauthRequired("The stored authorisation has expired.")
        client = load_client_secret(self.client_secret_path)
        response = self._post(
            client["token_uri"],
            {
                "grant_type": "refresh_token",
                "refresh_token": refresh_token,
                "client_id": client["client_id"],
                "client_secret": client["client_secret"],
            },
        )
        payload = self._json(response)
        if response.status == 400 and payload.get("error") == "invalid_grant":
            self.store.delete()  # expired (7-day Testing limit) or revoked
            raise ReauthRequired("The Google authorisation has expired or was revoked.")
        if response.status >= 400 or "access_token" not in payload:
            if response.status in (400, 401):
                raise ReauthRequired("Google rejected the stored authorisation.")
            raise UpstreamUnavailable("Google's token service is unavailable.")
        updated = {
            **token,
            "access_token": payload["access_token"],
            "expires_at": self._clock() + float(payload.get("expires_in", 3600)),
        }
        if payload.get("scope"):
            updated["scope"] = payload["scope"]
        self.store.save(updated)
        return str(updated["access_token"])

    # -- sign-in (loopback + PKCE) ---------------------------------------------------------
    def sign_in(
        self,
        *,
        write: bool = False,
        open_browser: Callable[[str], Any] = webbrowser.open,
        timeout: float = 300.0,
    ) -> set[str]:
        client = load_client_secret(self.client_secret_path)
        scopes = [READ_SCOPE] + ([WRITE_SCOPE] if write else [])
        verifier = secrets.token_urlsafe(64)
        challenge = (
            base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest())
            .rstrip(b"=")
            .decode("ascii")
        )
        state = secrets.token_urlsafe(24)
        captured: dict[str, str] = {}

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
                captured.update({k: v[0] for k, v in query.items()})
                self.send_response(200)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.end_headers()
                self.wfile.write(b"Signed in. You can close this tab and return to the terminal.")

            def log_message(self, *args: object) -> None:  # silence request logging
                return None

        server = HTTPServer(("127.0.0.1", 0), Handler)
        server.timeout = timeout
        redirect_uri = f"http://127.0.0.1:{server.server_port}"
        url = client["auth_uri"] + "?" + urllib.parse.urlencode(
            {
                "client_id": client["client_id"],
                "redirect_uri": redirect_uri,
                "response_type": "code",
                "scope": " ".join(scopes),
                "state": state,
                "code_challenge": challenge,
                "code_challenge_method": "S256",
                "access_type": "offline",
                "prompt": "consent",
            }
        )
        worker = threading.Thread(target=server.handle_request, daemon=True)
        worker.start()
        try:
            open_browser(url)
            worker.join(timeout)
        finally:
            server.server_close()

        if captured.get("state") != state or "code" not in captured:
            raise ReauthRequired("Sign-in was not completed.")
        response = self._post(
            client["token_uri"],
            {
                "grant_type": "authorization_code",
                "code": captured["code"],
                "code_verifier": verifier,
                "redirect_uri": redirect_uri,
                "client_id": client["client_id"],
                "client_secret": client["client_secret"],
            },
        )
        payload = self._json(response)
        if response.status >= 400 or "access_token" not in payload:
            raise ReauthRequired("Google did not accept the sign-in.")
        token = {
            "access_token": payload["access_token"],
            "refresh_token": payload.get("refresh_token", ""),
            "expires_at": self._clock() + float(payload.get("expires_in", 3600)),
            "scope": payload.get("scope", " ".join(scopes)),
        }
        self.store.save(token)
        return set(str(token["scope"]).split())

    # -- helpers ---------------------------------------------------------------------------
    def _post(self, url: str, data: dict[str, str]) -> HttpResponse:
        return self._transport(
            "POST", url, {"Content-Type": "application/x-www-form-urlencoded"}, _form(data)
        )

    @staticmethod
    def _json(response: HttpResponse) -> dict[str, Any]:
        try:
            data = json.loads(response.body.decode("utf-8"))
        except ValueError:
            return {}
        return data if isinstance(data, dict) else {}


def main(argv: list[str] | None = None) -> int:
    """``python -m youtube_mcp.auth signin|status|signout`` (never prints tokens)."""
    import argparse

    from youtube_mcp.config import load_config

    parser = argparse.ArgumentParser(prog="youtube_mcp.auth")
    parser.add_argument("command", choices=["signin", "status", "signout"])
    parser.add_argument("--write", action="store_true", help="also request playlist write access")
    args = parser.parse_args(argv)

    config = load_config()
    manager = AuthManager(config.token_path, config.client_secret_path)
    if args.command == "signout":
        manager.store.delete()
        print("Stored authorisation removed.")
        return 0
    if args.command == "status":
        if not manager.has_token():
            print("Not signed in.")
            return 1
        print("Signed in. Write access:", "yes" if manager.can_write() else "no")
        return 0
    try:
        scopes = manager.sign_in(write=args.write)
    except ReauthRequired as exc:
        print(f"Sign-in failed: {exc.message} {exc.hint}")
        return 1
    print("Signed in. Granted:", ", ".join(sorted(s.rsplit("/", 1)[-1] for s in scopes)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
