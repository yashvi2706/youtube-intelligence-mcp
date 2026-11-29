---
id: RN-16
title: "Implementation Note: Live Provider, OAuth Flow and MCP Adapter"
type: resource
stage: 3
author: "Yashvi Mehta (yashvi2706)"
created: "2026-11-28"
requirements: ["NFR-1", "NFR-3", "NFR-5", "NFR-6", "NFR-7", "SAF-3", "SK-4", "SK-5", "TQ-4", "TQ-5"]
issues: []
prs: []
---

# Implementation Note: Live Provider, OAuth Flow and MCP Adapter

Built on [[RN-02-youtube-data-api-v3-endpoints]], [[RN-05-oauth2-token-lifecycle]],
[[RN-10-prompt-injection-mitigation]] and [[RN-09-ci-cd-fixture-testing-strategy]]; the decision
is recorded in ADR-0012.

## Live provider
Plain HTTPS through an injectable transport, so every failure mode of TQ-4 (429, 5xx,
`quotaExceeded`, `youtubeSignupRequired`, expired tokens) is reproduced with recorded-style JSON in
`tests/fixtures/api/`. The API key travels in a header, never in the URL or an error message.

## OAuth
Authorisation-code flow with PKCE and a loopback redirect. Read-only sign-in asks only for
`youtube.readonly`; `--write` adds the write scope. A refresh rejected with `invalid_grant`
(7-day Testing expiry or revocation) deletes the token and returns `REAUTH_REQUIRED`.

## MCP adapter
`App.dispatch` holds all behaviour; `server.py` only registers tools and forwards calls, so the
logic is tested without the SDK. For `confirm_create_playlist` the adapter first asks the user
through MCP elicitation; if the client cannot, the write-tool annotation makes the client's own
approval dialog the gate (ADR-0008, still Proposed until the spike).

## local-check
Step 4 speaks real newline-delimited JSON-RPC to the server process: `initialize`, then
`tools/call` of `get_video_details` on a fixture video.

## Open points
- The `mcp` package version is not pinned yet (ADR-0003 spike).
- Live-only behaviour is checked by the scheduled workflow, not by pull-request CI.

## Connected Brain Nodes
- Entry Point: [[index]]
- Related: [[RN-05-oauth2-token-lifecycle]], [[RN-10-prompt-injection-mitigation]]
