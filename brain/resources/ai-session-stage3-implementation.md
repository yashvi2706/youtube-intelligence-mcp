---
id: AI-03
title: "AI Session Log: Stage 3 Implementation, Tests and Workflow"
type: ai-session
stage: 3
author: "Team forkBombers"
created: "2026-11-28"
requirements: ["NFR-12", "NFR-13", "TQ-1", "TQ-2", "TQ-3", "TQ-4", "TQ-6", "SK-4", "SK-5"]
issues: []
prs: []
---

# AI Session Log: Stage 3 (Testing and CI)

## 1. Goal
Implement FR-1 to FR-5 behind the Stage 2 design, with tests, the live-API workflow, skills and
documents, split into three pull requests for three members.

## 2. Tool and inputs
Claude (Anthropic) in the chat interface. Inputs: SRS v1.5.0, project statement, SDLC handout,
the Stage 2 repository archive, GitHub screenshots (PR and issue lists, ruleset settings).

## 3. What worked
- Reading the ADRs and architecture first kept names, quota costs and layering consistent.
- Fixtures with deliberately hostile titles let the injection tests run offline.
- Running every test on a merged copy of all three branches caught real mistakes before review
  (wrong fixture IDs, a test that contradicted the validator's whitespace handling).

## 4. What did not
- The assistant's sandbox had no network, so `pytest`, `ruff` and the `mcp` package could not be
  installed. Tests were run with a small stand-in runner and the MCP adapter only against a stub.
  The real `pytest` and `ruff` runs and the SDK-level adapter test are the team's to run.
- Live YouTube behaviour and Windows permission handling could not be tested by the assistant.

## 5. Human review
Every member reads and can explain the files in their own pull request and reviews the next
member's pull request before merge (BR-1, SB-5).

## Connected Brain Nodes
- Entry Point: [[index]]
- Related: [[ai-session-stage2-design]]
