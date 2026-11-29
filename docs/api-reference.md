# MCP API reference v1.0

The server uses JSON-RPC 2.0 over MCP stdio. Start it with `python -m youtube_mcp.server`.
Enumerate tools and resources using `tools/list`, `resources/list` and
`resources/templates/list`. Each tool or resource handler returns a serialized JSON body
as MCP text. Parse the text item before reading the fields below. The SDK may also return a
protocol or argument-validation error before the application handler runs.

## Application response

```json
{
  "ok": true,
  "data": {},
  "markdown": "",
  "quota": {"units_consumed": 0, "cache_hit": false, "remaining_today": 10000},
  "untrusted_fields": []
}
```

`cache_hit` marks at least one cached lookup. Field paths in `untrusted_fields` identify
sanitized external strings. Treat them as data. Application failures have `ok: false`
and an `error` object containing `code`, `message`, `retryable` and `hint`, plus
`details` for errors that provide additional context.

## Tool inputs and quota reservation

| Tool | Inputs | Live quota reserved |
| --- | --- | --- |
| `get_video_details` | `video` | 1 |
| `find_similar_videos` | `video`, optional `limit` | 104 |
| `find_similar_channels` | `channel`, optional `limit` | 128 |
| `recommend_videos` | Optional `limit` and `focus_topic` (1–100 characters) | 62, or 163 with focus |
| `analyze_engagement` | Optional `window_days`, integer 7–730, default 90 | 50 |
| `propose_playlist` | `topic` (1–200 characters), `max_total_minutes` (5–1440), `max_video_minutes` (1 to the total cap), `language`. Optional `seed_video`, `allow_unknown_language` (default false), `playlist_title` (1–150 characters). | 101, or 104 with seed |
| `confirm_create_playlist` | `proposal_id` and `confirmation_token` returned by the proposal | 50 + 50 per video |
| `analyze_playlist` | Exactly one of `proposal_id` or `playlist_id` | 0 for proposal, 2 for playlist |

`video` and `seed_video` accept a YouTube watch URL, short URL or 11-character video ID.
`channel` accepts a canonical channel or handle URL, a 24-character `UC` ID or a handle of
3–30 characters. Legacy `/c/` and `/user/` URLs are rejected. `limit` is an integer 1–25,
default 10. `language` is an ISO 639-1 two-letter code. A proposal ID starts with `prop_`
and has 16 hexadecimal characters after the prefix. A playlist ID contains 2–64
letters, digits, underscores or hyphens. Cost charged may be lower than the reservation.

## Tool results

- **Video details** returns `video_id`, `title`, `channel_title`, `duration`,
  `duration_seconds`, `category`, `tags` and `description`.
- **Similar videos** returns `seed`, `seed_missing_fields`, `candidates_considered` and
  `items`. Each item adds `score`, `factors`, `flags` and `missing_fields` to the
  video identification and duration fields. Factors cover text, category/topic and duration.
- **Similar channels** returns `seed`, `candidates_considered` and ranked `items`.
  Items include `channel_id`, `handle`, `title`, `subscriber_count` (integer, `hidden` or
  `unknown`), formatted `avg_upload_duration` or `unknown`, `shared_topics`, `score`,
  `factors` and `missing_fields`.
- **Recommendations** returns `profile_size`, `profile_terms`, `candidates_considered` and
  ranked `items`. Each video has a score and a `rationale` object with `text`,
  `matching_terms`, `duration_fit`, `subscribed_channel` and `source_channel`.
  Known liked and saved videos are excluded.
- **Engagement** returns `top_channels`, `top_categories`, `trends`, `duration_preferences`,
  `period_delta` and `timestamp_sources`. `publication_fallback` indicates publication dates
  used where a reliable interaction time is unavailable (ADR-0011).
- **Proposal** returns `proposal_id`, `confirmation_token`, `expires_at`, `playlist_title`,
  `tracklist`, `total_duration`, `total_seconds`, `limit_seconds`, `creation_cost_units`,
  `candidates_considered`, `candidates_compliant` and `confirmation_prompt`.
  Each track has position, video ID, title, channel title, formatted duration, duration in
  seconds and relevance. The client displays the proposal and waits for a later user turn.
- **Creation** returns `playlist_id`, `playlist_url`, `video_ids` and `privacy` (`private`).
  The MCP adapter requires positive form elicitation before the handler writes. The server
  checks proposal usability, quota, consent, write access and the one-time token. Proposal TTL
  defaults to 900 seconds. Partial creation includes `playlist_url`, `inserted_video_ids`,
  `missing_video_ids` and `failure_code` in the error details.
- **Playlist analysis** returns `source`, `video_count`, `total_seconds`, `mean_seconds`,
  `median_seconds`, formatted total/mean/median, `unique_channels`,
  `category_distribution` and `duration_buckets`. For a YouTube playlist, it reads its first
  50 entries at most and summarizes the retrievable video metadata.

Durations are formatted as `MM:SS` or `HH:MM:SS`.

## Resources

| URI or template | Data | Cost |
| --- | --- | --- |
| `youtube://video/{video_id}` | Video details | 1 |
| `youtube://channel/{channel_id}` | Channel ID, handle, title, description, subscriber count or hidden marker, and `topic_categories` | 1 |
| `quota://status` | `daily_limit`, `units_committed`, `units_reserved`, `units_remaining`, `pacific_date`, `resets_at` | 0 |

## Authentication and common errors

For public discovery and proposal calls, configure an API key. Live public reads can fall back
to OAuth if an API key is absent. Recommendations, engagement and private playlist reads
require user authorisation. Use `python -m youtube_mcp.auth signin` for read access and
`python -m youtube_mcp.auth signin --write` for creation. The analysis endpoint uses the stored
OAuth token for playlist reads when present. See the [user guide](user-guide.md) for configuration.

| Code | When it applies |
| --- | --- |
| `INVALID_PARAMETER`, `INVALID_VIDEO_ID`, `INVALID_IDENTIFIER` | Input validation |
| `VIDEO_NOT_FOUND_OR_PRIVATE`, `CHANNEL_NOT_FOUND` | Resource unavailable |
| `INSUFFICIENT_PROFILE_DATA` | Too little usable activity for recommendations |
| `REAUTH_REQUIRED`, `YOUTUBE_CHANNEL_REQUIRED` | Credentials, scope or account setup |
| `QUOTA_BUDGET_EXCEEDED`, `QUOTA_EXCEEDED` | Local quota refusal or upstream quota exhaustion |
| `RATE_LIMITED`, `UPSTREAM_UNAVAILABLE` | Retryable upstream errors after bounded retries |
| `NO_COMPLIANT_PLAYLIST`, `CONFIRMATION_REQUIRED`, `PROPOSAL_INVALID_OR_EXPIRED` | Playlist constraints, approval or token state |
| `PLAYLIST_PARTIALLY_CREATED` | Playlist exists and some items failed to insert |
| `INTERNAL_ERROR` | Unexpected application failure |

See SRS section 6.4 for the requirements and [ADR-0012](adr/0012-stdlib-rest-provider-and-oauth.md)
for implementation notes.
