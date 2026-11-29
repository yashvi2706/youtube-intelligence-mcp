"""Minimal HTTPS transport built on ``urllib`` so tests can swap it for a fake (ADR-0012)."""

from __future__ import annotations

import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from typing import NamedTuple

from youtube_mcp.errors import UpstreamUnavailable

TIMEOUT_SECONDS = 20


class HttpResponse(NamedTuple):
    status: int
    body: bytes


# (method, url, headers, body) -> response
Transport = Callable[[str, str, Mapping[str, str], bytes | None], HttpResponse]


def urllib_transport(
    method: str, url: str, headers: Mapping[str, str], body: bytes | None
) -> HttpResponse:
    """Perform one HTTPS request; network failures become ``UPSTREAM_UNAVAILABLE``."""
    if not url.startswith("https://"):
        raise UpstreamUnavailable("Refusing to call a non-HTTPS URL.")
    request = urllib.request.Request(url, data=body, headers=dict(headers), method=method)
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            return HttpResponse(response.status, response.read())
    except urllib.error.HTTPError as exc:
        return HttpResponse(exc.code, exc.read())
    except (urllib.error.URLError, OSError, TimeoutError) as exc:
        raise UpstreamUnavailable("Could not reach the remote service.") from exc
