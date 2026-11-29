# System Architecture and Design — YouTube Video Intelligence MCP Server

Stage 2 deliverable (SE-2), updated in Stage 4 (WP4.2). Baseline: SRS v1.5.0. Diagrams use
Mermaid and render on GitHub. Decisions behind this design are recorded in `docs/adr/`
(ADR-0002 to ADR-0012). Research is in the second brain (`brain/`). Section 16 records
design decisions and the checks that depend on the live environment.

## 1. Purpose and scope

The server lets an MCP client call 8 tools and read 3 resources to discover, analyse and curate
YouTube videos for an authorised user (FR-1 to FR-5), using only the official YouTube Data API v3.
This document describes how the SRS requirements are realised: layers, modules, data stores,
runtime interactions and the error model. It does not contain code.

## 2. Architectural drivers

| Driver | Requirement | Design consequence |
| :--- | :--- | :--- |
| No YouTube calls in CI | NFR-1, NFR-6, TQ-5 | All API access behind `YouTubeProvider`; `FixtureProvider` serves recorded JSON |
| 10,000 units/day | NFR-2, SAF-1, TQ-6 | Pre-flight estimator + persistent quota ledger; reject before any call |
| Repeat calls must be free | NFR-10 | Cache decorator with TTLs; hits cost 0 units |
| Hostile metadata | NFR-4, SEC-4 | One sanitizer for all untrusted text; confirmation is server-side state |
| No unconfirmed writes | SAF-2, SAF-3, REQ-5.3/5.4 | Two-step propose/confirm with signed single-use token |
| Least privilege | NFR-3, SEC-1 | Read tools request `youtube.readonly`; write scope only on confirm |
| Determinism | REQ-1.5, NFR-8 | Pure-Python scoring, stable tie-breaks, no randomness in ranking |
| Structured errors | NFR-5, section 6.4 | One exception hierarchy mapped to the 16 SRS error codes (plus `INTERNAL_ERROR` for bugs, ADR-0012) |

## 3. System context

```mermaid
flowchart LR
    user([User]) --> client["MCP client with form elicitation"]
    client -- "MCP over stdio (JSON-RPC 2.0)" --> server["YouTube Video Intelligence MCP Server"]
    server -- "HTTPS, official API only" --> yt["YouTube Data API v3"]
    server -- "OAuth 2.0 (Testing mode)" --> goauth["Google OAuth 2.0"]
    server --> store[("Local state directory outside the repo: SQLite, tokens")]
    ci["GitHub Actions CI"] -. "fixture mode, no network" .-> server
```

## 4. Layered component view

```mermaid
flowchart TB
    subgraph L1["MCP Interface Layer"]
        reg["server.py: tool and resource registration"]
        val["validation.py: input schemas (NFR-9)"]
        tools["tools/: 8 tool handlers"]
        res["resources.py: 3 resources"]
        env["errors.py and envelope: structured responses"]
    end
    subgraph L2["Intelligence Layer"]
        text["intelligence/text.py: tokenize, TF-IDF, cosine"]
        sim["intelligence/similarity.py: video and channel scoring"]
        rec["intelligence/recommend.py: profile and candidates"]
        eng["intelligence/engagement.py: five views"]
        pl["intelligence/playlist.py: selector and summary"]
        san["sanitize.py: untrusted metadata (NFR-4)"]
        conf["services/confirmation.py: tokens (FR-5)"]
        quota["services/quota.py: estimator and ledger"]
        auth["services/auth.py: OAuth lifecycle"]
    end
    subgraph L3["YouTube Provider Layer"]
        cached["CachedProvider (NFR-10)"]
        metered["MeteredProvider (quota accounting)"]
        live["LiveYouTubeProvider"]
        fixture["FixtureProvider"]
    end
    store[("storage.py: SQLite WAL")]
    tools --> val
    tools --> sim
    tools --> rec
    tools --> eng
    tools --> pl
    tools --> conf
    tools --> quota
    tools --> san
    res --> san
    sim --> text
    rec --> text
    pl --> sim
    tools --> cached
    cached --> metered
    metered --> live
    metered --> fixture
    quota --> store
    cached --> store
    conf --> store
    live --> auth
```

Dependency rule: the Intelligence Layer never imports a concrete provider; it receives a
`YouTubeProvider` instance. `app.py` constructs the provider stack for the mode selected by
`YOUTUBE_PROVIDER_MODE`.

## 5. Package layout (Stage 3 implementation — final)

```
src/youtube_mcp/
  server.py          MCP wiring and stdio entry point
  app.py             App dispatcher; tested without the SDK
  config.py          environment loading
  errors.py          YouTubeMcpError hierarchy and all 16 SRS error codes
  models.py          VideoMetadata, ChannelMetadata, Proposal, SearchHit, ...
  validation.py      ID/URL parsing and parameter validation
  sanitize.py        control-character stripping, truncation, data boundaries
  storage.py         SQLite connection (WAL), schema creation
  http.py            stdlib urllib wrapper for live HTTP calls (ADR-0012)
  auth.py            CLI entry point: signin, status, signout
  durations.py       ISO 8601 duration parsing
  tools/             one module per MCP tool (8 tools + base + resources)
  intelligence/      text, similarity, recommend, engagement, playlist, stats
  services/          quota, cache, confirmation, auth, discovery, playlists
  providers/         base, live, fixture, metered, cached
```

## 6. Class model

```mermaid
classDiagram
    class YouTubeProvider {
        <<abstract>>
        +get_video_metadata(video_id) dict
        +search_videos(query, max_results) list
        +get_videos(video_ids) list~VideoMetadata~
        +get_channels(channel_ids) list~ChannelMetadata~
        +resolve_handle(handle) ChannelMetadata
        +get_channel_uploads(channel_id, limit) list~VideoMetadata~
        +search(query, kind, max_results) list~SearchHit~
        +list_liked_videos(cap) list~VideoMetadata~
        +list_subscriptions(cap) list~Subscription~
        +list_user_playlists(cap) list~PlaylistInfo~
        +list_playlist_items(playlist_id, cap) list~PlaylistItem~
        +create_playlist(title, description, privacy) str
        +add_playlist_item(playlist_id, video_id) None
    }
    class LiveYouTubeProvider
    class FixtureProvider
    class MeteredProvider
    class CachedProvider
    class QuotaLedger {
        +remaining() int
        +reserve(units) None
        +commit(units) None
        +release(units) None
    }
    class QuotaEstimator {
        +estimate(tool, params) int
    }
    class ResponseCache {
        +get(key) object
        +put(key, value, ttl) None
    }
    class Sanitizer {
        +clean_text(value, max_len) str
        +wrap(field, value) str
    }
    class SimilarityEngine {
        +rank_videos(seed, candidates) list~ScoredVideo~
        +rank_channels(seed, candidates) list~ScoredChannel~
    }
    class PlaylistSelector {
        +select(candidates, max_total_s, max_video_s) list~Candidate~
    }
    class ConfirmationService {
        +issue(proposal) ConfirmationToken
        +consume(proposal_id, token) Proposal
    }
    class EngagementAnalyzer {
        +analyze(profile, window_days) EngagementReport
    }
    class YouTubeMcpError {
        +code str
        +retryable bool
        +hint str
    }
    YouTubeProvider <|-- LiveYouTubeProvider
    YouTubeProvider <|-- FixtureProvider
    YouTubeProvider <|-- MeteredProvider
    YouTubeProvider <|-- CachedProvider
    MeteredProvider o-- YouTubeProvider : wraps
    CachedProvider o-- YouTubeProvider : wraps
    MeteredProvider --> QuotaLedger
    CachedProvider --> ResponseCache
    SimilarityEngine --> Sanitizer
    ConfirmationService --> PlaylistSelector : proposal items
    YouTubeMcpError <|-- QuotaBudgetExceeded
    YouTubeMcpError <|-- ReauthRequired
    YouTubeMcpError <|-- ProposalInvalidOrExpired
```

## 7. Provider contract and quota cost

| Provider method | YouTube endpoint | Units | Auth |
| :--- | :--- | :--- | :--- |
| `get_videos` (<= 50 IDs) | `videos.list` | 1 | API key |
| `get_channels` / `resolve_handle` | `channels.list` (`id` / `forHandle`) | 1 | API key |
| `get_channel_uploads` | `playlistItems.list` on the uploads playlist | 1 per page | API key |
| `search` | `search.list` | 100 | API key |
| `list_liked_videos` | `videos.list` (`myRating=like`) | 1 per page | OAuth `youtube.readonly` |
| `list_subscriptions` | `subscriptions.list` | 1 per page | OAuth `youtube.readonly` |
| `list_user_playlists` | `playlists.list` | 1 per page | OAuth `youtube.readonly` |
| `list_playlist_items` | `playlistItems.list` | 1 per page | OAuth `youtube.readonly` |
| `create_playlist` | `playlists.insert` | 50 | OAuth `youtube` write scope |
| `add_playlist_item` | `playlistItems.insert` | 50 | OAuth `youtube` write scope |

Costs are from SRS section 2.5.

## 8. Tool to module to quota map

| Tool | Feature | Main modules | Worst-case units |
| :--- | :--- | :--- | :--- |
| `get_video_details` | REQ-1.7 | validation, sanitize, provider | 1 |
| `find_similar_videos` | FR-1 | similarity, text, provider, cache | ~104 |
| `find_similar_channels` | FR-2 | similarity, text, provider, cache | ~128 (ADR-0012) |
| `recommend_videos` | FR-3 | recommend, text, auth, provider | ~62 (163 with focus_topic) |
| `analyze_engagement` | FR-4 | engagement, auth, provider | ~50 |
| `propose_playlist` | FR-5 step 1 | playlist, similarity, confirmation | ~101 (104 with seed) |
| `confirm_create_playlist` | FR-5 step 2 | confirmation, auth, provider | 50 + 50 × N |
| `analyze_playlist` | REQ-5.5 | playlist, auth (private only) | 0 for a proposal, ~2 for a playlist |

## 9. Runtime behaviour

### 9.1 find_similar_videos (FR-1)

```mermaid
sequenceDiagram
    participant C as AI client
    participant T as Tool handler
    participant V as Validation
    participant Q as Quota estimator
    participant P as CachedProvider
    participant S as SimilarityEngine
    C->>T: find_similar_videos(video, limit)
    T->>V: parse and validate video ID
    alt malformed ID
        V-->>T: INVALID_VIDEO_ID
        T-->>C: structured error (no network call)
    else valid
        T->>Q: estimate worst-case units
        alt over budget
            Q-->>T: QUOTA_BUDGET_EXCEEDED
            T-->>C: structured error (no network call)
        else within budget
            T->>P: get_videos([seed])
            T->>P: get_channel_uploads(channel, 50)
            T->>P: search(distinctive terms) at most once, cached
            T->>P: get_videos(candidate IDs, batches of 50)
            T->>S: rank_videos(seed, candidates)
            S-->>T: scored list with factor breakdown
            T-->>C: sanitized JSON plus Markdown table, units consumed
        end
    end
```

### 9.2 Propose and confirm a playlist (FR-5)

```mermaid
sequenceDiagram
    participant U as User
    participant C as AI client
    participant T as Tool handlers
    participant K as ConfirmationService
    participant P as Provider (metered)
    C->>T: propose_playlist(topic, limits, language)
    T->>P: candidate search and details (read-only)
    T->>T: filter, select subset, sanitize
    T->>K: issue(proposal)
    K-->>T: proposal ID and token (stored hashed, expires in 15 min)
    T-->>C: tracklist, total duration, creation cost, confirm prompt
    C->>U: show proposal and ask for confirmation
    U-->>C: explicit yes (user turn)
    C->>T: confirm_create_playlist(proposal ID, token)
    T->>C: Elicit form confirmation
    C->>U: Show confirmation form
    U-->>C: Accept or decline
    C-->>T: Return form result
    T->>T: verify user confirmation signal (ADR-0008)
    T->>K: consume(proposal ID, token)
    alt token invalid, expired or used
        K-->>T: PROPOSAL_INVALID_OR_EXPIRED
        T-->>C: structured error, nothing written
    else valid
        K-->>T: proposal (token now marked used)
        T->>P: create_playlist (private)
        loop each video in order
            T->>P: add_playlist_item
        end
        alt an insert fails
            T-->>C: PLAYLIST_PARTIALLY_CREATED with inserted and missing IDs
        else all inserted
            T-->>C: playlist URL
        end
    end
```

### 9.3 OAuth re-authorisation

A missing, expired or revoked token raises `ReauthRequired` (code `REAUTH_REQUIRED`). The tool
returns the structured error with a hint to re-run the sign-in command; the server never opens a
browser from inside a tool call. Tokens in Testing mode last 7 days (ADR-0010).

## 10. FR-5 state model

```mermaid
stateDiagram-v2
    [*] --> Idle
    Idle --> ProposalPending: propose_playlist finds a compliant set
    Idle --> NoCompliantPlaylist: no subset satisfies the constraints
    ProposalPending --> PlaylistCreated: valid confirmation, token and quota
    ProposalPending --> Rejected: missing confirmation, bad or expired token, no channel, no scope, low quota
    PlaylistCreated --> PartiallyCreated: an insert fails after the playlist exists
    NoCompliantPlaylist --> [*]
    PlaylistCreated --> [*]
    PartiallyCreated --> [*]
    Rejected --> [*]
```

Matches SRS Appendix B.2. A token is consumed immediately before the first write.

## 11. Data model (local SQLite, WAL mode)

```mermaid
erDiagram
    QUOTA_LEDGER {
        text pacific_date PK
        int units_committed
        int units_reserved
        text updated_at
    }
    CACHE_ENTRY {
        text cache_key PK
        text kind
        text payload_json
        int expires_at
    }
    PROPOSAL {
        text proposal_id PK
        text constraints_json
        int total_seconds
        int expires_at
        int used
        text token_hash
        text created_at
    }
    PROPOSAL_ITEM {
        text proposal_id FK
        int position
        text video_id
        real relevance
        int duration_seconds
    }
    PROPOSAL ||--|{ PROPOSAL_ITEM : contains
```

Rationale and alternatives: ADR-0005 and `[[RN-11-quota-ledger-and-cache-storage-design]]`.
The OAuth token file and the signing secret are separate files outside the repository with
owner-only permissions on POSIX (ADR-0010). Cached payloads contain public video metadata only; user
profile data cached for 1 hour is stored in the same table with `kind = profile` and is never
logged (NFR-10).

## 12. Configuration (environment variables)

| Variable | Meaning | Default |
| :--- | :--- | :--- |
| `YOUTUBE_PROVIDER_MODE` | `fixture` or `live` | `fixture` |
| `YOUTUBE_API_KEY` | API key for public tools | none |
| `YOUTUBE_CLIENT_SECRET_PATH` | OAuth client file, outside the repo | none |
| `YOUTUBE_TOKEN_PATH` | OAuth token file, outside the repo | `~/.youtube-mcp/token.json` |
| `YOUTUBE_DAILY_QUOTA_LIMIT` | Daily budget in units | `10000` |
| `YOUTUBE_MCP_HOME` | State directory for SQLite and signing secret | `~/.youtube-mcp` |
| `YOUTUBE_CONFIRM_TTL_SECONDS` | Proposal lifetime | `900` |
| `YOUTUBE_FIXTURES_DIR` | Custom fixture directory for tests | source checkout `tests/fixtures/` |

## 13. Error model

`YouTubeMcpError` carries `code`, `message`, `retryable` and `hint`. Every code in SRS 6.4
has exactly one subclass; tools never let a raw exception escape (NFR-5). The response envelope
for failures is `{"ok": false, "error": {"code", "message", "retryable", "hint"}}`
(`docs/api-reference.md`). Mapping from YouTube reasons: `quotaExceeded` → `QUOTA_EXCEEDED`;
`youtubeSignupRequired` → `YOUTUBE_CHANNEL_REQUIRED`; HTTP 429 after 3 backoff retries →
`RATE_LIMITED`; persistent 5xx → `UPSTREAM_UNAVAILABLE`; `invalid_grant` or missing token →
`REAUTH_REQUIRED`; missing video in `videos.list` response → `VIDEO_NOT_FOUND_OR_PRIVATE`.

## 14. Per-feature design summary

| Feature | Design |
| :--- | :--- |
| FR-1 | Seed details, 50 latest uploads of the seed channel and at most one cached keyword search give candidates; score = text 0.60 + category/topic 0.25 + duration 0.15 (ADR-0006) |
| FR-2 | Candidate channels from one cached search; score = text 0.50 + shared topics 0.30 + cadence 0.10 + average duration 0.10 (ADR-0006). Worst-case 128 units, not 123 (ADR-0012) |
| FR-3 | Profile of terms, topics and duration range from likes, subscriptions and playlists; candidates from subscribed channels' uploads; exclude liked/saved videos |
| FR-4 | Five views over the current and previous window; timestamp sources show the action-time and publication-time fallback counts (ADR-0011) |
| FR-5 | Hard filters, then bounded knapsack selection (ADR-0007), then HMAC token (ADR-0008); writes only after positive MCP form elicitation and token validation |

## 15. Requirement-to-design traceability

Full matrix: `docs/traceability.md`. Highlights: NFR-1 to sections 4 and 7; NFR-2 to sections 8
and 11; NFR-3 to 9.3 and 12; NFR-4 to the Sanitizer in sections 4 and 6 (ADR-0009); NFR-5 to
section 13; NFR-10 to sections 4 and 11; SAF-2 and SAF-3 to sections 9.2 and 10.

## 16. Stage 4 decisions and live checks

- **MCP transport and consent (DEP-2).** The adapter runs over stdio with the official MCP Python
  SDK. A later human approval and positive form elicitation are required for MCP playlist writes.
  Unknown or failed elicitation denies the write. The integration rehearsal verifies decline,
  approval and replay over the wire. The demo checklist verifies the selected AI client.
- **Activity timestamps (TBD-3).** The live liked-videos request uses `videos.list(myRating=like)`.
  Its payload is a video resource, so the implementation uses the video publication date for
  likes without an action timestamp. Show `timestamp_sources` during review and record the
  observed result. Subscriptions and playlist items carry their own timestamps when available.
  [YouTube videos.list reference](https://developers.google.com/youtube/data/reference/rest/v3/videos/list)
- **Credential storage (NFR-3, SEC-1).** POSIX files use owner-only permissions. On Windows the
  account must use a private directory and verify its inherited ACL. Record that check during
  preflight. The Windows automated run skips POSIX mode-bit assertions.
- **Scoring and quota.** The implemented scoring weights are in section 14 and tested with
  fixtures. Quota reservations in section 8 come from `services/quota.py`, including 128 units
  for `find_similar_channels` (ADR-0012).
