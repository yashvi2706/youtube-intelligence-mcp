---
id: RN-14
title: "Implementation Note: Provider Stack, Quota Ledger and Local State"
type: resource
stage: 3
author: "Raj Gandhi (rajg2906)"
created: "2026-11-28"
requirements: ["NFR-1", "NFR-2", "NFR-5", "NFR-9", "NFR-10", "SAF-1", "TQ-2", "TQ-6"]
issues: []
prs: []
---

# Implementation Note: Provider Stack, Quota Ledger and Local State

How the Stage 2 designs [[RN-11-quota-ledger-and-cache-storage-design]] and
[[RN-01-mcp-protocol-architecture]] were built in Stage 3, and which choices were made on the way.

## Provider stack
`CachedProvider(MeteredProvider(FixtureProvider or LiveProvider))`. Cache hits never reach the
meter, so they cost zero units. The meter charges *before* a fixed-cost call (a call can never
spend more than its reservation) and charges list calls one page up front, the rest once the
result size is known. A `QuotaExceeded` answer from YouTube marks the day as exhausted.

## Quota ledger
- Usage is stored per **Pacific-time day**. The Pacific offset is computed from the US daylight
  saving rules (second Sunday of March, first Sunday of November) so Windows machines do not need
  a time-zone database.
- A tool call reserves its worst-case estimate (`QuotaEstimator`, SRS 2.5 cost table) inside one
  `BEGIN IMMEDIATE` transaction, runs, then commits the actual units and releases the rest.
  Reservations left by a crashed process are cleared at start-up.
- Estimates are upper bounds taken from the code paths; see [[RN-03-youtube-quota-budget-management]].

## Storage
One SQLite file in WAL mode in the state directory (`YOUTUBE_MCP_HOME`), outside the repository,
with owner-only permissions (`chmod` on POSIX, `icacls` on Windows, pending the ADR-0010 spike).
The signing secret for confirmation tokens is a separate owner-only file.

## Contracts
`errors.py` holds the 16 SRS error codes as one exception hierarchy; `validation.py` enforces
NFR-9 before any network use; `sanitize.py` neutralises untrusted text idempotently.

## Open points
- Windows permission handling needs the spike in `docs/testing/spike-procedures.md`.

## Connected Brain Nodes
- Entry Point: [[index]]
- Related: [[RN-11-quota-ledger-and-cache-storage-design]], [[RN-03-youtube-quota-budget-management]]
