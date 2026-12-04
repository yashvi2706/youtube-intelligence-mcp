"""``analyze_engagement`` (FR-4): five analytical views over the user's activity."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, timezone
from typing import Any

from youtube_mcp.durations import format_duration
from youtube_mcp.sanitize import clean_text
from youtube_mcp.services.discovery import analyze_engagement
from youtube_mcp.tools.base import ConsentFn, ToolResult, ToolSpec, int_param, markdown_table
from youtube_mcp.validation import (
    DEFAULT_WINDOW_DAYS,
    MAX_WINDOW_DAYS,
    MIN_WINDOW_DAYS,
    reject_unknown_fields,
)


def parse(params: Mapping[str, Any]) -> dict[str, Any]:
    reject_unknown_fields(params, ["window_days"])
    return {
        "window_days": int_param(
            params,
            "window_days",
            low=MIN_WINDOW_DAYS,
            high=MAX_WINDOW_DAYS,
            default=DEFAULT_WINDOW_DAYS,
        )
    }


def _clean_report(report: dict[str, Any]) -> dict[str, Any]:
    for row in report["top_channels"]:
        row["channel_title"] = clean_text(row["channel_title"], 200)
    for key in ("categories", "topics"):
        for row in report["top_categories"][key]:
            row["name"] = clean_text(row["name"], 200)
    report["trends"]["emerging_terms"] = [
        clean_text(t, 50) for t in report["trends"]["emerging_terms"]
    ]
    return report


def run(app: Any, args: dict[str, Any], consent: ConsentFn | None) -> ToolResult:
    now = datetime.fromtimestamp(app.clock(), tz=timezone.utc)
    report = _clean_report(
        analyze_engagement(app.provider, args["window_days"], now, cap=app.config.profile_item_cap)
    )
    prefs = report["duration_preferences"]
    channel_rows = [
        [c["channel_title"], c["count"], f"{c['share_pct']}%", "yes" if c["subscribed"] else "no"]
        for c in report["top_channels"]
    ]
    parts = [
        (f"Window: {report['window_days']} days. Activity: {report['counts']['current']} now, "
        f"{report['counts']['previous']} before."),
        markdown_table(["Channel", "Count", "Share", "Subscribed"], channel_rows),
        ("Duration: mean "
        f"{format_duration(int(prefs['mean_seconds']))}, median "
        f"{format_duration(int(prefs['median_seconds']))}, buckets {prefs['buckets']}."),
    ]
    return ToolResult(
        report,
        "\n\n".join(parts),
        ["top_channels[].channel_title", "top_categories.categories[].name",
         "top_categories.topics[].name", "trends.emerging_terms"],
    )


SPEC = ToolSpec(
    name="analyze_engagement",
    description="Analyse the signed-in user's likes, subscriptions and playlists: top channels and "
    "categories, trends, duration preferences and period-over-period change. Needs Google "
    "sign-in (read-only scope). About 50 quota units.",
    input_schema={
        "type": "object",
        "properties": {
            "window_days": {"type": "integer", "minimum": 7, "maximum": 730, "default": 90}
        },
        "additionalProperties": False,
    },
    read_only=True,
    quota_key="analyze_engagement",
    quota_params=lambda app, args: {**args, "cap": app.config.profile_item_cap},
    parse=parse,
    run=run,
)
