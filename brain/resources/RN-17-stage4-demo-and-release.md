---
id: RN-17
title: "Stage 4 demo evidence and playlist approval"
type: research
stage: 4
author: "Raj Gandhi (rajg2906)"
created: "2026-11-30"
requirements: ["FR-5", "SAF-3", "DEP-2", "SK-4", "SK-5", "TQ-7"]
issues: ["#5", "#9"]
prs: []
---

# Demo evidence and playlist approval

## Core Concepts & Findings

The Stage 4 protocol rehearsal uses the real MCP adapter over stdio with the fixture provider.
A form elicitation supplies the consent signal for writes. A valid signed proposal token
protects integrity and replay. A missing signal with a valid token previously allowed a write,
which the Stage 4 regression now rejects. An MCP write annotation lets the client label
a side effect and carries no consent data.

## Architectural & Requirement Impact

ADR-0008 records the form approval requirement (FR-5, SAF-3, DEP-2). The demo pauses after
displaying the proposal and resumes after explicit user approval in a later turn. Fixture
rehearsal and SK-4 exercise the local protocol without using YouTube. The final review exercises
the real API and records its outcome independently (SK-5, TQ-7).

## Connected Brain Nodes

- [[RN-12-confirmation-token-design]]
- [[RN-10-prompt-injection-mitigation]]
- [[stage-4-deliverables]]
- [[index]]
