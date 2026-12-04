---
id: REV-03
title: "Stage 3 Retrospective — Testing and CI"
type: review
stage: 3
author: "Team forkBombers (draft for team review)"
created: "2026-12-02"
requirements: ["SB-2", "BR-4", "SE-5", "TQ-1", "TQ-2", "TQ-3", "TQ-4", "TQ-5", "TQ-6", "TQ-7", "TQ-8", "SK-4", "SK-5"]
issues: ["#25", "#26", "#27"]
prs: ["#29", "#30", "#31", "#32"]
---

# Stage 3 retrospective

Stage 3 connected the YouTube provider, discovery and playlist services, and MCP tools. The testing goal was to verify FR-1 through FR-5 with repeatable fixture data while reserving live YouTube calls for a separate workflow. This retrospective was prepared after Stage 3 from the implementation notes, traceability matrix, and test records.

## What worked

- Testing the three implementation branches together exposed incorrect fixture video IDs and a test whose expectation disagreed with the input validator’s whitespace handling. Both problems were easier to see once the tools and services used the same fixtures.
- The fixture provider let the team test unusual YouTube metadata without spending API quota. Deliberately hostile video titles gave the team a repeatable way to check how the playlist workflow handled instructions embedded in metadata.
- The provider interface gave each workstream a clear boundary. Issue #25 covered providers, quota, storage, and fixtures. Issue #26 covered discovery, analysis, and playlist selection. Issue #27 covered OAuth, the live provider, the MCP adapter, and `local-check`. The [traceability matrix](../../docs/traceability.md) links these workstreams to their implementation PRs and tests.

## What did not work

- The Stage 3 AI-assisted session lacked the network access needed to install `pytest`, Ruff, and the MCP SDK. Its stand-in runner could catch fixture and application errors, but the adapter stub could not verify MCP startup, tool discovery, or the client’s confirmation response.
- That session also left live YouTube behavior and Windows credential permissions unverified. The Stage 3 tracker listed these as follow-up checks.
- The Stage 3 records do not establish when the full `local-check` and `video-to-playlist` evaluations were completed. The detailed Windows, Ubuntu, and MCP fixture results in the [skill evaluation log](../../docs/testing/skill-evals.md) are dated Stage 4.
- Stage 4 verification exposed a gap in the earlier consent tests. A valid proposal token could permit creation when the handler received no human consent signal. The [defect log](../../docs/testing/defect-log.md) records the fix and the regression test for that case.

## What to change

1. Run one real MCP session as soon as the adapter and service branches are integrated. Verify initialization, tool discovery, a video lookup, and a playlist proposal before the stage review.
2. Test playlist approval as separate cases: explicit approval, explicit refusal, missing consent, and reuse of a consumed token. Check whether the provider received a write call in each case.
3. Record each skill evaluation when it happens. Include the date, commit, operating system, client, fixture or live mode, and observed result so a later reviewer can identify exactly what passed before submission.

## Connected Brain Nodes

- [[index]]
- [[stage-3-deliverables]]
- [[ai-session-stage3-implementation]]
- [[RN-14-provider-stack-quota-and-state-implementation]]
- [[RN-15-similarity-recommendation-and-solver-implementation]]
- [[RN-16-live-provider-oauth-and-mcp-adapter-implementation]]
- [[stage-4-review]]