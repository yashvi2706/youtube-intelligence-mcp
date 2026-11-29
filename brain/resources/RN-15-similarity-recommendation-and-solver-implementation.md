---
id: RN-15
title: "Implementation Note: Similarity, Recommendations, Engagement and the Playlist Solver"
type: resource
stage: 3
author: "Dhyan Patel (dhyanpatel49)"
created: "2026-11-28"
requirements: ["FR-1", "FR-2", "FR-3", "FR-4", "FR-5", "NFR-8", "SAF-3", "TQ-1"]
issues: []
prs: []
---

# Implementation Note: Similarity, Recommendations, Engagement and the Playlist Solver

How [[RN-04-tfidf-cosine-similarity-design]], [[RN-06-engagement-analytics-metrics]],
[[RN-07-playlist-constraint-satisfaction]] and [[RN-12-confirmation-token-design]] were built.

## Scoring
- **Text:** sublinear TF-IDF with smoothed IDF; fields weighted title x3, tags x2, description x1.
- **Videos:** `0.60 text + 0.25 category/topic + 0.15 duration`. A factor that cannot be computed
  is dropped and the remaining weights are re-normalised; the dropped fields are listed per item.
- **Channels:** `0.50 text + 0.30 topics + 0.10 upload cadence + 0.10 average duration`.
- **Recommendations:** `0.60 text + 0.25 topic + 0.15 duration fit` against a profile built from
  likes, playlist videos and subscribed channel names; the duration range is the interquartile
  range of the user's durations.
- Scores are rounded to six decimals and ties break by ID, so identical data gives identical output.

## Playlist solver
Exact 0/1 knapsack. Durations round **up** to 15-second units and the cap rounds **down**, so the
real total can never exceed the cap. Each candidate gets one extra micro-unit of value so a
zero-relevance video still counts; candidates below relevance 0.05 are filtered out first so the
solver does not pad a playlist with off-topic videos.

## Confirmation token
`<nonce>.<HMAC-SHA256>` over proposal ID, expiry, the exact ordered video IDs and the nonce. Only
the token hash is stored. Consumption rebuilds the HMAC from the stored proposal and marks it
used with one conditional update. Every failure returns the same error text.

## Engagement
Windows are `[T-D, T]` and `[T-2D, T-D)`. Likes have no action time in the API (ADR-0011), so
their publication date is used and counted as `publication_fallback`.

## Connected Brain Nodes
- Entry Point: [[index]]
- Related: [[RN-04-tfidf-cosine-similarity-design]], [[RN-07-playlist-constraint-satisfaction]]
