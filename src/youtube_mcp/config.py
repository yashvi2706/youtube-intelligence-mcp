"""Runtime configuration loaded from environment variables (NFR-3, NFR-7, ADR-0010).

Variable names follow docs/architecture.md section 12. Secrets (API key, OAuth files) come from
the environment or from paths outside the repository. They are never given defaults, never
logged, and never shown by ``repr``.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from youtube_mcp.services.cache import TTL_METADATA, TTL_PROFILE, TTL_SEARCH
from youtube_mcp.services.quota import DEFAULT_ITEM_CAP

VALID_PROVIDER_MODES = ("fixture", "live")
DEFAULT_DAILY_QUOTA_LIMIT = 10_000
DEFAULT_CONFIRM_TTL_SECONDS = 900


class ConfigError(ValueError):
    """Raised at start-up when the environment holds an invalid setting."""


def default_fixtures_dir() -> Path:
    """``tests/fixtures`` of a source checkout (editable installs, local-check, CI)."""
    return Path(__file__).resolve().parents[2] / "tests" / "fixtures"


@dataclass(frozen=True)
class Config:
    provider_mode: str = "fixture"
    api_key: str | None = field(default=None, repr=False)
    client_secret_path: Path | None = None
    token_path_override: Path | None = None
    home: Path = field(default_factory=lambda: Path.home() / ".youtube-mcp")
    fixtures_dir: Path = field(default_factory=default_fixtures_dir)
    daily_quota_limit: int = DEFAULT_DAILY_QUOTA_LIMIT
    confirm_ttl_seconds: int = DEFAULT_CONFIRM_TTL_SECONDS

    profile_item_cap: int = DEFAULT_ITEM_CAP
    cache_metadata_ttl_seconds: int = TTL_METADATA
    cache_search_ttl_seconds: int = TTL_SEARCH
    cache_profile_ttl_seconds: int = TTL_PROFILE

    @property
    def token_path(self) -> Path:
        return self.token_path_override or self.home / "token.json"

    @property
    def signing_key_path(self) -> Path:
        return self.home / "signing.key"

    @property
    def state_db_path(self) -> Path:
        # Separate files per mode: fixture data and quota must never leak into live runs (DEF-LIVE-1).
        name = "state.sqlite3" if self.provider_mode == "fixture" else f"state-{self.provider_mode}.sqlite3"
        return self.home / name


def _positive_int(env: Mapping[str, str], name: str, default: int) -> int:
    raw = env.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        value = int(raw.strip())
    except ValueError as exc:
        raise ConfigError(f"{name} must be a whole number") from exc
    if value <= 0:
        raise ConfigError(f"{name} must be greater than zero")
    return value


def _optional_path(env: Mapping[str, str], name: str) -> Path | None:
    raw = env.get(name, "").strip()
    return Path(raw).expanduser() if raw else None


def load_config(env: Mapping[str, str] | None = None) -> Config:
    """Build a ``Config`` from ``env`` (defaults to ``os.environ``)."""
    source = os.environ if env is None else env

    mode = source.get("YOUTUBE_PROVIDER_MODE", "fixture").strip().lower() or "fixture"
    if mode not in VALID_PROVIDER_MODES:
        raise ConfigError("YOUTUBE_PROVIDER_MODE must be 'fixture' or 'live'")

    home = _optional_path(source, "YOUTUBE_MCP_HOME") or Path.home() / ".youtube-mcp"
    return Config(
        provider_mode=mode,
        profile_item_cap=_positive_int(
            source, "YOUTUBE_PROFILE_ITEM_CAP", DEFAULT_ITEM_CAP
        ),
        cache_metadata_ttl_seconds=_positive_int(
            source, "YOUTUBE_CACHE_METADATA_TTL_SECONDS", TTL_METADATA
        ),
        cache_search_ttl_seconds=_positive_int(
            source, "YOUTUBE_CACHE_SEARCH_TTL_SECONDS", TTL_SEARCH
        ),
        cache_profile_ttl_seconds=_positive_int(
            source, "YOUTUBE_CACHE_PROFILE_TTL_SECONDS", TTL_PROFILE
        ),
        api_key=source.get("YOUTUBE_API_KEY", "").strip() or None,
        client_secret_path=_optional_path(source, "YOUTUBE_CLIENT_SECRET_PATH"),
        token_path_override=_optional_path(source, "YOUTUBE_TOKEN_PATH"),
        home=home,
        fixtures_dir=_optional_path(source, "YOUTUBE_FIXTURES_DIR") or default_fixtures_dir(),
        daily_quota_limit=_positive_int(
            source, "YOUTUBE_DAILY_QUOTA_LIMIT", DEFAULT_DAILY_QUOTA_LIMIT
        ),
        confirm_ttl_seconds=_positive_int(
            source, "YOUTUBE_CONFIRM_TTL_SECONDS", DEFAULT_CONFIRM_TTL_SECONDS
        ),
    )
