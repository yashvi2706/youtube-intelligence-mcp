"""Application core: wires the provider stack and services, and dispatches tool calls.

``App.dispatch`` is the single entry point used by the MCP adapter (``server.py``), by the system
tests and by local-check. For every call it: validates all parameters before any network use
(NFR-9), estimates the worst-case quota and reserves it (QUOTA_BUDGET_EXCEEDED before any YouTube
call, NFR-2), runs the tool, and returns either a success or an error envelope (NFR-5). Nothing
raised by a tool escapes as an unhandled exception.
"""

from __future__ import annotations

import json
import sys
import time
from collections.abc import Callable, Mapping
from typing import Any

from youtube_mcp.config import Config, load_config
from youtube_mcp.errors import InvalidParameter, YouTubeMcpError
from youtube_mcp.providers.base import YouTubeProvider
from youtube_mcp.providers.cached import CachedProvider
from youtube_mcp.providers.fixture import FixtureProvider
from youtube_mcp.providers.live import LiveProvider
from youtube_mcp.providers.metered import MeteredProvider
from youtube_mcp.services.auth import AuthManager
from youtube_mcp.services.cache import ResponseCache
from youtube_mcp.services.confirmation import ConfirmationService
from youtube_mcp.services.playlists import PlaylistService
from youtube_mcp.services.quota import QuotaEstimator, QuotaLedger
from youtube_mcp.storage import Database, load_or_create_secret
from youtube_mcp.tools import ALL_SPECS
from youtube_mcp.tools.base import ConsentFn
from youtube_mcp.tools.confirm_create_playlist import confirmation_prompt


class App:
    def __init__(
        self,
        config: Config,
        inner: YouTubeProvider | None = None,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.config = config
        self.clock = clock
        self.db = Database(config.state_db_path)
        self.ledger = QuotaLedger(self.db, config.daily_quota_limit, clock)
        self.ledger.reset_reservations()
        self.estimator = QuotaEstimator()
        self.inner = inner or self._build_inner(config)
        cache = ResponseCache(self.db, clock, ttls={
            "metadata": config.cache_metadata_ttl_seconds,
            "search": config.cache_search_ttl_seconds,
            "profile": config.cache_profile_ttl_seconds,
        })
        self.provider = CachedProvider(MeteredProvider(self.inner, self.ledger), cache)
        self.confirmation = ConfirmationService(
            self.db,
            load_or_create_secret(config.signing_key_path),
            clock,
            config.confirm_ttl_seconds,
        )
        self.playlists = PlaylistService(self.provider, self.confirmation)

    @staticmethod
    def _build_inner(config: Config) -> YouTubeProvider:
        if config.provider_mode == "fixture":
            return FixtureProvider(config.fixtures_dir)
        auth = AuthManager(config.token_path, config.client_secret_path)
        return LiveProvider(config.api_key, auth)

    def close(self) -> None:
        self.db.close()

    # -- helpers for the MCP adapter ---------------------------------------------------------
    def confirmation_prompt(self, proposal_id: Any) -> str | None:
        """Question to show the user for a usable proposal, or ``None`` if there is none."""
        proposal = self.confirmation.get(proposal_id) if isinstance(proposal_id, str) else None
        if proposal is None or not self.confirmation.is_usable(proposal):
            return None
        return confirmation_prompt(proposal)

    # -- dispatch ----------------------------------------------------------------------------
    def dispatch(
        self,
        name: str,
        arguments: Mapping[str, Any] | None = None,
        consent: ConsentFn | None = None,
    ) -> dict[str, Any]:
        """Run one tool call and return a JSON-serialisable envelope. Never raises."""
        try:
            spec = ALL_SPECS.get(name)
            if spec is None:
                raise InvalidParameter("Unknown tool name")
            if arguments is not None and not isinstance(arguments, Mapping):
                raise InvalidParameter("Arguments must be an object")
            args = spec.parse(arguments or {})
            estimate = self.estimator.estimate(spec.quota_key, spec.quota_params(self, args))
            hits_before = self.provider.hits
            with self.ledger.session(estimate) as session:
                result = spec.run(self, args, consent)
            return {
                "ok": True,
                "data": result.data,
                "markdown": result.markdown,
                "quota": {
                    "units_consumed": session.actual,
                    "cache_hit": self.provider.hits > hits_before,
                    "remaining_today": self.ledger.remaining(),
                },
                "untrusted_fields": result.untrusted_fields,
            }
        except YouTubeMcpError as exc:
            return exc.to_envelope()
        except Exception as exc:  # noqa: BLE001 - NFR-5: never crash; log the type only, never the details
            print(f"internal error in {name}: {type(exc).__name__}", file=sys.stderr)
            return YouTubeMcpError("An internal error occurred.").to_envelope()

    def dispatch_json(
        self,
        name: str,
        arguments: Mapping[str, Any] | None = None,
        consent: ConsentFn | None = None,
    ) -> str:
        return json.dumps(self.dispatch(name, arguments, consent), ensure_ascii=False)


def build_app(
    config: Config | None = None,
    *,
    inner: YouTubeProvider | None = None,
    clock: Callable[[], float] = time.time,
) -> App:
    return App(config or load_config(), inner=inner, clock=clock)
