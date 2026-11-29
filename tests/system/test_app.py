"""App dispatch behaviour: envelopes, cache flag, JSON output (NFR-5, NFR-10)."""

import json

SEED = "pybasics001"


def test_dispatch_json_is_valid_json(app):
    payload = json.loads(app.dispatch_json("get_video_details", {"video": SEED}))
    assert payload["ok"] is True and payload["data"]["video_id"] == SEED


def test_cache_hit_flag_and_zero_units_on_repeat(app):
    first = app.dispatch("get_video_details", {"video": SEED})["quota"]
    second = app.dispatch("get_video_details", {"video": SEED})["quota"]
    assert first["cache_hit"] is False and first["units_consumed"] == 1
    assert second["cache_hit"] is True and second["units_consumed"] == 0
    assert second["remaining_today"] == first["remaining_today"]


def test_errors_do_not_leave_reservations_behind(app):
    app.dispatch("get_video_details", {"video": "zzprivate01"})
    assert app.ledger.status()["units_reserved"] == 0


def test_app_restart_clears_stale_reservations(make_app):
    app = make_app()
    app.ledger.reserve(500)  # simulate a crash mid-request
    assert app.ledger.remaining() == 9500
    app.ledger.reset_reservations()
    assert app.ledger.remaining() == 10_000


def test_get_video_details_fields(app):
    data = app.dispatch("get_video_details", {"video": SEED})["data"]
    assert set(data) == {"video_id", "title", "channel_title", "duration", "duration_seconds",
                         "category", "tags", "description"}
    assert data["duration"] == "14:20" and data["category"] == "Education"
