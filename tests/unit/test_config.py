"""NFR-3/NFR-7: configuration comes from the environment and hides secrets."""

from pathlib import Path

import pytest

from youtube_mcp.config import Config, ConfigError, load_config


def test_defaults_are_safe_offline_values():
    cfg = load_config({})
    assert cfg.provider_mode == "fixture"
    assert cfg.api_key is None
    assert cfg.daily_quota_limit == 10_000
    assert cfg.confirm_ttl_seconds == 900


def test_values_are_read_and_normalised(tmp_path):
    cfg = load_config(
        {
            "YOUTUBE_PROVIDER_MODE": " LIVE ",
            "YOUTUBE_API_KEY": "fake-key-for-tests",
            "YOUTUBE_MCP_HOME": str(tmp_path),
            "YOUTUBE_DAILY_QUOTA_LIMIT": "500",
            "YOUTUBE_CONFIRM_TTL_SECONDS": "60",
            "YOUTUBE_CLIENT_SECRET_PATH": str(tmp_path / "client.json"),
            "YOUTUBE_TOKEN_PATH": str(tmp_path / "tok.json"),
        }
    )
    assert cfg.provider_mode == "live"
    assert cfg.api_key == "fake-key-for-tests"
    assert cfg.daily_quota_limit == 500
    assert cfg.confirm_ttl_seconds == 60
    assert cfg.home == Path(tmp_path)
    assert cfg.token_path == Path(tmp_path) / "tok.json"
    assert cfg.client_secret_path == Path(tmp_path) / "client.json"
    assert cfg.signing_key_path == Path(tmp_path) / "signing.key"
    assert cfg.state_db_path == Path(tmp_path) / "state.sqlite3"


def test_token_path_defaults_inside_home(tmp_path):
    cfg = load_config({"YOUTUBE_MCP_HOME": str(tmp_path)})
    assert cfg.token_path == Path(tmp_path) / "token.json"


def test_fixtures_dir_default_points_at_tests_fixtures():
    assert load_config({}).fixtures_dir.name == "fixtures"


def test_api_key_never_appears_in_repr():
    cfg = Config(api_key="super-secret-value")
    assert "super-secret-value" not in repr(cfg)


@pytest.mark.parametrize(
    "env",
    [
        {"YOUTUBE_PROVIDER_MODE": "production"},
        {"YOUTUBE_DAILY_QUOTA_LIMIT": "abc"},
        {"YOUTUBE_DAILY_QUOTA_LIMIT": "0"},
        {"YOUTUBE_DAILY_QUOTA_LIMIT": "-5"},
        {"YOUTUBE_CONFIRM_TTL_SECONDS": "x"},
    ],
)
def test_invalid_settings_raise_config_error(env):
    with pytest.raises(ConfigError):
        load_config(env)


def test_blank_values_fall_back_to_defaults():
    cfg = load_config({"YOUTUBE_DAILY_QUOTA_LIMIT": "  ", "YOUTUBE_API_KEY": " "})
    assert cfg.daily_quota_limit == 10_000
    assert cfg.api_key is None
