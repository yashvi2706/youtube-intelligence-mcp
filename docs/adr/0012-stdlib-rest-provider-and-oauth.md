# ADR-0012: Live provider and OAuth on the Python standard library

- Status: Accepted
- Date: 2026-11-28
- Deciders: Yashvi Mehta, Dhyan Patel, Raj Gandhi
- Requirements: NFR-1, NFR-3, NFR-5, NFR-7, SE-6, TQ-2, TQ-4, TQ-5
- Issues: Refs #10

## Context
ADR-0002 requires all YouTube access to sit behind `YouTubeProvider`, and ADR-0010 requires
minimum scopes, owner-only token storage and re-authorisation after the 7-day Testing expiry.
The Google client libraries are large, add dependencies and hide the HTTP layer that TQ-4 needs
to fake (429, 5xx, `quotaExceeded`, `youtubeSignupRequired`). The project uses only eight
endpoints, all plain REST calls to the official API.

## Decision
1. `LiveProvider` calls the official YouTube Data API v3 over HTTPS with `urllib` through an
   injectable transport (`youtube_mcp.http`). Public reads send the API key in the
   `x-goog-api-key` header, never in the URL; user reads and writes send an OAuth bearer token.
2. Retries follow SRS 3.4: HTTP 429, `rateLimitExceeded` and 5xx are retried with delays of
   1, 2 and 4 seconds, then become `RATE_LIMITED` or `UPSTREAM_UNAVAILABLE`. Error messages are
   fixed text and never echo upstream bodies.
3. OAuth uses the authorisation-code flow with PKCE and a loopback redirect on 127.0.0.1
   (`python -m youtube_mcp.auth signin [--write]`). Read-only sign-in requests `youtube.readonly`
   only; `--write` adds `youtube`. Tokens are stored at `YOUTUBE_TOKEN_PATH` with owner-only
   permissions. `invalid_grant` on refresh deletes the token and returns `REAUTH_REQUIRED`.
4. `get_channel_uploads` returns video IDs (one `playlistItems.list` page, 1 unit) and the use
   cases fetch details with `videos.list` in batches of 50. A channel's uploads playlist ID is
   `"UU" + channel_id[2:]`; the scheduled live workflow checks this convention.
5. The runtime dependencies are the MCP SDK (`mcp`, ADR-0003) and `pydantic` (used for the
   confirmation prompt schema). Nothing else is installed at run time.
6. Worst-case quota estimates are computed from the code paths: FR-2 is 128 units (SRS planning
   estimate: about 123), FR-3 is 62 (163 with `focus_topic`), FR-4 is 50, FR-5 proposal is 101
   (104 with a seed video). Tests assert that real usage never exceeds the estimate.
7. Errors outside the SRS list (a bug) are returned as `INTERNAL_ERROR` with a generic message;
   details go to stderr as the exception type only.

## Consequences
- Fewer dependencies and fully fakeable HTTP; the cost is that pagination, error mapping and the
  OAuth flow are our code and need the tests in `tests/unit/test_live_provider.py` and
  `tests/unit/test_auth.py`.
- Live behaviour that fixtures cannot prove (the uploads convention, real error bodies) is
  covered by the scheduled live workflow (at most 500 units per run).
- ADR-0003 and ADR-0008 record the adopted stdio and elicitation decisions. The Stage 4
  protocol rehearsal covers both, and the demo checklist covers the selected live client.

## Brain Citations
- [[RN-02-youtube-data-api-v3-endpoints]]
- [[RN-05-oauth2-token-lifecycle]]
- [[RN-09-ci-cd-fixture-testing-strategy]]
