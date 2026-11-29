"""NFR-2/NFR-10/ADR-0005: SQLite storage, WAL mode, atomic transactions, secrets."""

import os
import sqlite3

import pytest

from youtube_mcp.storage import SCHEMA_VERSION, Database, load_or_create_secret


def test_schema_is_created_with_version(db):
    assert db.schema_version == SCHEMA_VERSION
    tables = {r["name"] for r in db.query_all("SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"quota_ledger", "cache_entry", "proposal", "proposal_item"} <= tables


def test_wal_mode_is_enabled_for_file_databases(db):
    assert db.query_one("PRAGMA journal_mode")[0].lower() == "wal"


def test_reopening_keeps_data_and_does_not_duplicate_version_row(tmp_path):
    path = tmp_path / "s.sqlite3"
    first = Database(path)
    first.execute("INSERT INTO cache_entry VALUES ('k','metadata','{}',9999999999)")
    first.close()
    second = Database(path)
    assert second.query_one("SELECT COUNT(*) FROM cache_entry")[0] == 1
    assert second.query_one("SELECT COUNT(*) FROM schema_version")[0] == 1
    second.close()


def test_transaction_commits_on_success_and_rolls_back_on_error(db):
    with db.transaction() as conn:
        conn.execute("INSERT INTO cache_entry VALUES ('a','metadata','{}',1)")
    assert db.query_one("SELECT COUNT(*) FROM cache_entry")[0] == 1
    with pytest.raises(RuntimeError), db.transaction() as conn:
        conn.execute("INSERT INTO cache_entry VALUES ('b','metadata','{}',1)")
        raise RuntimeError("boom")
    assert db.query_one("SELECT COUNT(*) FROM cache_entry")[0] == 1


def test_foreign_keys_are_enforced(db):
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("INSERT INTO proposal_item(proposal_id, position, video_id, relevance,"
                   " duration_seconds) VALUES ('nope', 0, 'v', 0.5, 60)")


@pytest.mark.skipif(os.name != "posix", reason="POSIX permission bits")
def test_database_file_and_directory_are_owner_only(tmp_path):
    path = tmp_path / "state" / "s.sqlite3"
    Database(path).close()
    assert oct(path.stat().st_mode & 0o777) == "0o600"
    assert oct(path.parent.stat().st_mode & 0o777) == "0o700"


def test_signing_secret_is_created_once_and_reused(tmp_path):
    path = tmp_path / "keys" / "signing.key"
    first = load_or_create_secret(path)
    assert len(first) == 32
    assert load_or_create_secret(path) == first
    if os.name == "posix":
        assert oct(path.stat().st_mode & 0o777) == "0o600"


def test_in_memory_database_works():
    memory = Database(":memory:")
    assert memory.schema_version == SCHEMA_VERSION
    memory.close()
