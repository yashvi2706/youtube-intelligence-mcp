# Stage 4 live review

Run the demo in an MCP client using the live provider. Follow the [preflight and evidence checklist](demo-checklist.md).
Use the same server session from proposal through analysis. The evaluator can watch the tool calls
and the user's approval. Keep returned confirmation tokens and credentials out of the shared view.

| Run | Prompt or action | Evidence to show |
| --- | --- | --- |
| A · FR-1 | Show details for the selected public seed and find 10 similar videos. | `get_video_details` followed by `find_similar_videos`. Show ranked results, score factors and quota. |
| B · FR-2 | Find five channels similar to the selected public channel handle. | `find_similar_channels`. Show ranked channels, shared topics and score factors. |
| C · FR-3 | Suggest five videos based on my likes, subscriptions and playlists. | `recommend_videos`. Show reasons and liked/saved exclusions. YouTube watch history is unavailable. |
| D · FR-4 | Analyse my YouTube activity over the last 90 days and compare it with the previous period. | `analyze_engagement`. Show top channels, categories, trends, duration preferences, period comparison and timestamp provenance. |
| E–F · FR-5 and SK-5 | Use `video-to-playlist` on the selected public seed. Build a private English playlist on its topic, with at most 120 minutes total and 20 minutes per video. | Follow the six actions below. One complete run covers FR-5 and SK-5. |
| G · SK-4 | Run `python scripts/local_check.py` at the repository root. | Show the build, tests, local MCP server and read-only fetch statuses, then overall PASS. This skill starts the server on demand using fixtures. |
| H · SK-3 and SE-5 | In the repository-aware agent, invoke `brain-query` and ask: “Which note explains why playlist creation needs both a signed token and a human approval? Which requirements does it support?” | Show the traversal and the note → ADR → code → tests chain below. |

## E–F · One consent-controlled workflow

1. Verify `get_video_details` runs and the agent summarises the seed's title, channel, category and runtime.
2. Verify `find_similar_videos` runs and the agent presents ranked candidates.
3. Verify `propose_playlist` receives the seed as `seed_video` along with the topic and limits. Show
   the tracklist, total runtime, creation cost and proposal expiry. The two hours are an upper
   limit. A shorter compliant playlist is valid.
4. Stop at the agent's confirmation question. Confirm the client has made zero creation calls.
5. Give an explicit yes in a new turn. Approve the MCP form elicitation for this exact proposal. Show `confirm_create_playlist` returning the private
   playlist link. Verify the result through the approved test account when recording evidence.
6. Verify `analyze_playlist` uses the returned `playlist_id`. Show duration, categories and channel
   counts. The proposal ID can also be used for a local summary if a playlist read is unavailable.
   If a write partially succeeds, record the partial result with its missing IDs redacted as
   appropriate. A partial result is a failed demo check.

## H · Trace from design to verification

Open `brain/index.md` and follow `[[RN-12-confirmation-token-design]]`. Explain token integrity
and replay protection separately from the client's human-approval signal. Follow
[ADR-0008](adr/0008-confirmation-token-and-user-consent.md) into
[the MCP adapter](../src/youtube_mcp/server.py),
[the confirmation service](../src/youtube_mcp/services/confirmation.py), and
[the creation handler](../src/youtube_mcp/tools/confirm_create_playlist.py).
Show the decline, approval and replay checks in
[the stdio rehearsal](../tests/system/test_stage4_rehearsal.py) and the hostile-metadata checks in
[the security tests](../tests/system/test_security.py). Connect the result to FR-5, REQ-5.4,
SAF-3, SEC-4 and DEP-2. Have the agent append the real query run to `brain/log.md`.
