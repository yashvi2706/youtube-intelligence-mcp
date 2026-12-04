# Requirements Traceability Matrix

This matrix links the YouTube Video Intelligence MCP Server requirements to GitHub issues, pull requests, design decisions, implementation, tests, Agent Skills, and Second Brain notes. It supports SE-5 and updates the planned issue and PR numbers in SRS v1.5.0 under TBD-1.

The original feature issues describe what the system must do. Later stage issues track the implementation and verification work, so several requirements can share a PR. “Pending verification” identifies a link or outcome for which the project record does not establish the result.

## 1. Functional requirements

| Requirement | GitHub issues | Merged PRs | Design and implementation | Verification | Skill and brain notes |
| --- | --- | --- | --- | --- | --- |
| FR-1 — Given a video URL or ID, return ranked similar videos | [#1][i1], [#26][i26] | [#30][p30], [#31][p31] | [Architecture §9.1 and §14][architecture], ADR-0006. `services/discovery.py`, `intelligence/similarity.py`, `tools/find_similar_videos.py` | `tests/unit/test_similarity.py`, `tests/integration/test_discovery_services.py`, `tests/system/test_fr_system.py` | `video-to-playlist`, RN-02, RN-04 |
| FR-2 — Given a channel URL, handle, or ID, return ranked similar channels | [#2][i2], [#26][i26] | [#30][p30], [#31][p31] | [Architecture §14][architecture], ADR-0006. `services/discovery.py`, `intelligence/similarity.py`, `tools/find_similar_channels.py` | Discovery integration tests, FR-2 system tests, and `tests/system/test_negative.py` | RN-02, RN-04 |
| FR-3 — Recommend videos from the authorized user's likes, subscriptions, and playlists | [#3][i3], [#26][i26], [#27][i27] | [#30][p30], [#31][p31] | [Architecture §14][architecture], ADR-0006. `intelligence/recommend.py`, `services/discovery.py`, `tools/recommend_videos.py` | `tests/unit/test_recommend.py`, discovery integration tests, and FR-3 system tests | RN-03, RN-04, RN-05 |
| FR-4 — Analyze engagement, duration preferences, trends, and changes between periods | [#4][i4], [#26][i26], [#27][i27] | [#30][p30], [#31][p31] | [Architecture §14][architecture], ADR-0011. `intelligence/engagement.py`, `intelligence/stats.py`, `tools/analyze_engagement.py` | `tests/unit/test_engagement.py`, `tests/unit/test_stats.py`, and FR-4 system tests | RN-04, RN-06 |
| FR-5 — Propose a constrained playlist, obtain explicit approval, create it privately, and analyze it | [#5][i5], [#26][i26], [#27][i27], [#35][i35] | [#30][p30], [#31][p31], [#37][p37], [#43][p43] | [Architecture §9.2 and §10][architecture], ADR-0007 and ADR-0008. `intelligence/playlist.py`, `services/playlists.py`, `services/confirmation.py`, playlist tools, and the MCP server adapter | Playlist selection and confirmation unit tests, `tests/integration/test_playlist_service.py`, security tests, stdio rehearsal, and Windows dialog fixture tests | `video-to-playlist`, RN-07, RN-10, RN-12 |

Implementation paths in the tables are relative to `src/youtube_mcp/` unless they begin with `tests/`, `scripts/`, `.github/`, or `docs/`. Detailed SRS requirements inherit their parent FR's issue and PR links. The following entries identify interfaces and safeguards that are easy to miss in the feature-level mapping.

| Detailed requirement | Implementation | Verification |
| --- | --- | --- |
| REQ-1.7 / REQ-1.8 — Video details tool and video resource | `tools/get_video_details.py`, `tools/resources.py`, `server.py` | FR system tests, resource tests, and the stdio rehearsal |
| REQ-2.6 — Channel metadata resource | `tools/resources.py`, `server.py` | FR system tests and MCP resource-registration tests |
| REQ-4.2 — Activity timestamps and fallback provenance | ADR-0011, `providers/live.py`, `intelligence/engagement.py` | Live-provider unit tests and engagement tests; the live timestamp check is described in the [spike procedures][spikes] |
| REQ-5.1 / REQ-5.2 / REQ-5.6 — Candidate gathering, language and duration constraints, and selection | `services/playlists.py`, `intelligence/playlist.py` | `tests/unit/test_playlist_filters.py`, `tests/unit/test_playlist_selector.py`, and playlist integration tests |
| REQ-5.3 / REQ-5.4 — Expiring, single-use token and explicit human consent | ADR-0008, `services/confirmation.py`, `tools/confirm_create_playlist.py`, `server.py`, `windows_confirmation.py` | Token expiry, tampering, replay, absent consent, decline, and approval tests |
| REQ-5.5 — Analyze a proposal or an existing playlist | `tools/analyze_playlist.py`, `services/playlists.py` | FR system tests and `tests/system/test_stage4_rehearsal.py`. Live verification of a created playlist uses its `playlist_id`; analysis by `proposal_id` reads the saved proposal. |
| REQ-5.7 / REQ-5.8 — Structured errors and partial playlist creation | `errors.py`, `services/playlists.py`, `tools/confirm_create_playlist.py` | `tests/integration/test_playlist_service.py` and `tests/system/test_negative.py` |

## 2. Nonfunctional and safety requirements

| Requirement | Related GitHub work | Design and implementation | Verification and brain notes |
| --- | --- | --- | --- |
| NFR-1 — Isolate YouTube behind a provider interface | [#6][i6], [#25][i25] → [#29][p29] | ADR-0002; `providers/` | Fixture-provider unit tests and provider-stack integration tests; RN-01, RN-09 |
| NFR-2 / SAF-1 — Estimate quota and reject unaffordable requests before making API calls | [#7][i7], [#25][i25] → [#29][p29] | ADR-0004 and ADR-0005; `services/quota.py`, `providers/metered.py` | `tests/unit/test_quota.py`, `tests/system/test_quota_budget.py`; RN-03, RN-11 |
| NFR-3 — OAuth scopes, credential storage, and reauthorization | [#8][i8], [#27][i27] → [#31][p31] | ADR-0010 and ADR-0012; `services/auth.py`, `storage.py` | Auth and security tests; RN-05, RN-13. Local credential placement and Windows filesystem permissions require separate verification. |
| NFR-4 — Treat YouTube metadata as untrusted input | [#9][i9], [#35][i35] → [#37][p37] | ADR-0008 and ADR-0009; `sanitize.py`, confirmation handler | Sanitization tests, hostile-metadata tests, and the consent regression; RN-10, RN-12 |
| NFR-5 — Return structured errors for invalid inputs and upstream failures | [#10][i10], [#27][i27] → [#31][p31] | [Architecture §13][architecture]; `errors.py`, `app.py`, `providers/live.py` | Error-model, live-provider, and negative system tests; RN-02 |
| NFR-6 — Separate fixture-based PR checks from scheduled live tests | [#11][i11], [#27][i27] → [#31][p31] | `.github/workflows/ci.yml`, `.github/workflows/live-api-tests.yml` | [Test plan][test-plan], `tests/live/`; RN-09, RN-13. A successful scheduled run requires its Actions run record. |
| NFR-7 — Protect credentials, logs, and test data | Related: [#8][i8], [#11][i11] | `.gitignore`, CI secret scanner, synthetic fixtures | SEC-2 and SEC-5; RN-05, RN-13. The checkout scan excludes `.git`; full-history scan evidence is pending. |
| NFR-8 — Meet the local computation latency target | Related: [#26][i26] → [#30][p30] | ADR-0006 and ADR-0007; `intelligence/` | Similarity and playlist-selection benchmarks; RN-04. A corresponding engagement-aggregation benchmark is pending verification. |
| NFR-9 — Validate tool inputs | Related: [#10][i10], [#27][i27] → [#31][p31] | ADR-0009; `validation.py`, `tools/base.py`, tool parsers | Input boundary, malformed-input, and security tests; RN-10 |
| NFR-10 — Cache responses by data type and charge zero quota for cache hits | [#25][i25] → [#29][p29] | ADR-0002 and ADR-0005; `services/cache.py`, `providers/cached.py` | Cache unit tests and provider-stack latency and quota checks; RN-03, RN-11 |
| NFR-11 — Run automated PR quality gates | [#11][i11], [#18][i18] → [#21][p21]; [#27][i27] → [#31][p31] | `.github/workflows/ci.yml`, project validators | Build, lint, tests, secret scanning, skill validation, vault validation, and ADR validation; RN-09. Merge enforcement is verified through GitHub rules and PR checks. |
| NFR-12 — Maintain architecture, ADRs, development plan, user guide, and API documentation | [#19][i19] → [#23][p23]; [#38][i38] → [#39][p39]; [#40][i40] → [#41][p41] | [Architecture][architecture], [ADRs][adrs], [development plan][dev-plan], [user guide][user-guide], [API reference][api-reference] | Documentation and requirement review; RN-01 |
| NFR-13 — Maintain repository governance and release records | [#12][i12], [#18][i18] → [#21][p21]; [#40][i40] → [#41][p41] | `AGENTS.md`, team workflow, [Stage 4 workflow][stage4-workflow], [changelog][changelog] | PR reviews, contribution history, issue links, and release tag; RN-08. Release-closeout documentation merged in [#41][p41]; tag publication requires separate evidence. |
| SAF-2 / SAF-3 — Restrict writes to approved creation of private playlists | [#5][i5], [#35][i35] → [#37][p37]; Windows support in [#43][p43] | ADR-0008; `services/confirmation.py`, `tools/confirm_create_playlist.py`, `server.py` | MCP tool-surface tests, security tests, stdio rehearsal, and Windows approval/cancel/replay tests; RN-10, RN-12 |

## 3. Agent Skills

The five skills live under `.skills/`. [ADR-0001][adr-skills] records the team's directory decision. The submitted SRS uses `skills/`. The MCP server exposes tools and resources, and a repository-aware agent can read the skill instructions from disk.

| Requirement | Skill | Related issue and PR | Verification | Brain notes |
| --- | --- | --- | --- | --- |
| SK-1 — Ingest research into the vault | [brain-ingest](../.skills/brain-ingest/SKILL.md) | [#12][i12]; Stage 1 provenance in §5 | Vault validator, `brain/log.md`, and [skill evaluations][skill-evals] | RN-08 |
| SK-2 — Refine and organize vault notes | [brain-refine](../.skills/brain-refine/SKILL.md) | [#19][i19] → [#23][p23] | Skill evaluation using an isolated vault and the vault validator | RN-08 |
| SK-3 — Answer engineering questions using cited vault notes | [brain-query](../.skills/brain-query/SKILL.md) | [#19][i19] → [#23][p23] | Recorded repository-backed evaluation in [skill evaluations][skill-evals]; live Stage 4 invocation is a separate review step | RN-08 |
| SK-4 — Build, run tests, start the server, and call a read-only tool | [local-check](../.skills/local-check/SKILL.md) | [#18][i18] → [#21][p21]; [#27][i27] → [#31][p31], [#32][p32]; [#36][i36] → [#37][p37] | `scripts/local_check.py`, driver tests, and recorded Windows and Ubuntu fixture runs | RN-01, RN-09, RN-13 |
| SK-5 — Summarize a seed video, find similar videos, propose a playlist, obtain approval, create it, and analyze it | [video-to-playlist](../.skills/video-to-playlist/SKILL.md) | [#26][i26] → [#30][p30]; [#34][i34], [#35][i35] → [#37][p37]; Windows confirmation in [#43][p43] | FR system tests, stdio fixture rehearsal, security tests, and [skill evaluations][skill-evals] | RN-04, RN-07, RN-10, RN-12 |

## 4. Test and security requirements

The [test plan][test-plan] describes the test layers and records dated runs. The [skill evaluation record][skill-evals] covers agent workflows. The [defect log][defects] links identified failures to their regression tests.

| Requirement | Verification | Related implementation or evidence |
| --- | --- | --- |
| TQ-1 — Unit tests and computation benchmarks | `tests/unit/` covers scoring, recommendations, engagement, duration parsing, playlist constraints, quota, OAuth, and validation. Similarity and playlist selection have timing tests. | [#29][p29], [#30][p30], [#31][p31]. See the NFR-8 benchmark gap in §2. |
| TQ-2 — Integration tests | `tests/integration/test_provider_stack.py`, `test_discovery_services.py`, and `test_playlist_service.py` exercise service and provider interactions, cache behavior, and quota accounting. | [#29][p29], [#30][p30], [#31][p31] |
| TQ-3 — End-to-end system tests through MCP | `tests/system/test_fr_system.py` covers application behavior. `tests/system/test_stage4_rehearsal.py` starts a real stdio MCP session, discovers the tools and resources, exercises FR-1 through FR-5, and analyzes the resulting fixture playlist. | [#34][i34] → [#37][p37] |
| TQ-4 — Negative cases and structured errors | Negative system and live-provider unit tests cover malformed identifiers, unavailable resources, authorization failures, rate limits, quota errors, and partial writes. | [#10][i10], [#27][i27] → [#31][p31] |
| TQ-5 — Fixture CI and scheduled live tests | PR CI selects fixture tests. A separate [live workflow](../.github/workflows/live-api-tests.yml) schedules read-only YouTube API smoke tests. | [#11][i11], [#27][i27] → [#31][p31]. The date and link of a successful scheduled Actions run are pending verification. |
| TQ-6 — Reject requests exceeding the quota budget | `tests/system/test_quota_budget.py` and quota unit tests exercise preflight refusal before an upstream call. | [#7][i7], [#25][i25] → [#29][p29] |
| TQ-7 — Evaluate active skills before each stage submission | [Skill evaluations][skill-evals] records prompts, pass criteria, and observed results. The detailed SK-4 and SK-5 fixture evidence is dated Stage 4. | [#20][i20], [#34][i34]. Evidence of evaluation before every individual stage deadline is incomplete. |
| TQ-8 — Add regression tests for significant defects | DEF-001 covers a valid token without human approval. DEF-002 covers cleanup after the local MCP fetch on Windows. The Windows confirmation adapter also has approval, cancellation, and replay tests. | [#35][i35], [#36][i36] → [#37][p37]; [#43][p43] |
| SEC-1 — Verify OAuth scope and restricted credential storage | Auth and security tests cover scope handling and token storage. | [#8][i8], [#27][i27]; ADR-0010. Deployment-specific credential placement and Windows permissions require verification. |
| SEC-2 — Scan for exposed secrets | The [CI workflow](../.github/workflows/ci.yml) scans checkout files for credential patterns. | Related: [#11][i11]. A scan covering repository history is pending verification. |
| SEC-3 — Exercise input boundaries and malformed parameters | `tests/unit/test_validation.py`, `tests/system/test_negative.py`, and `tests/system/test_security.py` cover input validation and rejection. | [#10][i10]; ADR-0009 |
| SEC-4 — Prevent metadata or a token from substituting for human consent | Sanitization and security tests use hostile metadata. Confirmation tests check absent consent, refusal, approval, and replay. | [#9][i9], [#35][i35] → [#37][p37]; [#43][p43] |
| SEC-5 — Keep real personal data out of fixtures and logs | Synthetic fixtures, fixture documentation, and security tests support review of recorded data. | RN-05, RN-13; [test plan][test-plan] |

## 5. Stage 1 provenance

| Deliverable | Issue or PR | Evidence |
| --- | --- | --- |
| Second Brain vault, ingestion skill, and ten initial research notes | [#12][i12] | The ten notes are present. `brain/log.md` records seven Stage 1 ingestion runs. |
| RN-01 to RN-04 — Yashvi | [#13 — Research notes, part 1][p13] | RUN-001 through RUN-004 in the [vault log][brain-log] |
| RN-05 to RN-07 — Raj | [PR #14 — research-note files](https://github.com/yashvi2706/youtube-intelligence-mcp/pull/14/files) | Delivery verified. PR #14 added the OAuth token lifecycle, engagement analytics, and playlist constraint notes, completing the set of ten Stage 1 research notes. The [Stage 1 vault log](https://github.com/yashvi2706/youtube-intelligence-mcp/blob/88e388259db85a6f468baecb2dda75c342151756/brain/log.md) records seven dated `brain-ingest` runs covering RN-01–RN-04 and RN-08–RN-10. Whether `brain-ingest` was run for RN-05–RN-07 during Stage 1 remains unverified. |
| RN-08 to RN-10 and Stage 1 AI-session note — Dhyan | [#15 — Research notes and AI-session record][p15] | RUN-005 through RUN-007 |
| Repository skeleton, CI, and `AGENTS.md` | [#11 — CI skeleton and validators][i11] | The existing project record identifies commit `bfe7aac`. Its merge PR is pending verification. |
| Stage 1 brain areas, project notes, and validation updates | [#16 — Stage 1 vault and validation updates][p16] | [Stage 1 review](../brain/projects/stage-1-review.md) and vault records |
| Restore empty PARA directories | [#17 — Preserve inbox and archive folders][p17] | Directory placeholders preserve the vault structure on a clean checkout. |

## 6. Stage 2 design traceability

| Deliverable | Issue | Merged PR | Evidence |
| --- | --- | --- | --- |
| Governance documents, ADR validation, initial `local-check`, and traceability | [#18 — Governance and CI gates][i18] | [#21 — Governance, gates, local-check, and traceability][p21] | `AGENTS.md`, validator scripts, [Stage 2 deliverables][stage2-tracker] |
| Architecture, API contract, brain skills, and development plan | [#19 — Design and skills][i19] | [#23 — Stage 2 design and skills][p23] | [Architecture][architecture], [development plan][dev-plan], SK-2 and SK-3 |
| ADRs, vault index and log, review note, and skill-evaluation documentation | [#20 — ADRs and closeout][i20] | [#24 — Stage 2 ADRs and closeout][p24] | [ADR directory][adrs], [Stage 2 review](../brain/projects/stage-2-review.md), [skill evaluations][skill-evals] |
| Windows checkout compatibility | Dedicated issue pending verification | [#22 — Remove Zone.Identifier files][p22] | PR records the Windows checkout fix. |

## 7. Stage 3 implementation traceability

| Deliverable | Issue | Merged PR | Evidence |
| --- | --- | --- | --- |
| Contracts, storage, quota, cache, fixtures, and providers | [#25 — Foundation][i25] | [#29 — Stage 3 foundation][p29] | Provider and quota unit tests, integration tests, RN-14 |
| Similarity, recommendations, engagement, playlist selection, confirmation, and product skill | [#26 — Intelligence and product skill][i26] | [#30 — Stage 3 intelligence][p30] | Intelligence unit tests, discovery and playlist integration tests, FR system tests, RN-15 |
| Live provider, OAuth, MCP adapter, tools, local-check, CI, and documentation | [#27 — MCP surface][i27] | [#31 — Stage 3 MCP surface][p31], [#32 — MCP import, lint, and stdio fixes][p32] | Provider tests, adapter tests, local-check tests, RN-16 |
| Design spikes for transport, consent, credential storage, and timestamps | [#28 — Stage 3 spikes][i28] | Dedicated completion PR pending verification | [Spike procedures][spikes]; ADR-0003, ADR-0008, ADR-0010, and ADR-0011 |
| Diagnostic scripts and manual test console | Dedicated issue pending verification | [#33 — Stage 3 diagnostics and console fixes][p33] | `scripts/web_console.py` and diagnostic scripts |

The [Stage 3 deliverables tracker][stage3-tracker] and [implementation session note][stage3-session] describe the implementation split and testing limitations during that session. Use the dated results in the [test plan][test-plan] and [skill evaluations][skill-evals] when reporting which checks ran before a particular submission.

## 8. Stage 4 review and release traceability

| Requirements or work | GitHub issue | Merged PR | Verification or deliverable |
| --- | --- | --- | --- |
| FR-1 through FR-5, SK-4, SK-5, TQ-3, TQ-7 — demo rehearsal | [#34 — Demo rehearsal and runtime fixes][i34] | [#37 — MCP demo, consent, and shutdown][p37] | [Demo script][demo], [preflight checklist][preflight], real stdio fixture rehearsal, [skill evaluations][skill-evals] |
| FR-5, REQ-5.4, SAF-3, SEC-4, TQ-8 — require affirmative consent | [#35 — Playlist consent defect][i35] | [#37 — MCP demo, consent, and shutdown][p37] | DEF-001. `test_confirming_with_a_valid_token_still_requires_a_human_signal` and the stdio rehearsal cover the regression. |
| SK-4, TQ-8 — stop the server before Windows cleanup | [#36 — Windows cleanup defect][i36] | [#37 — MCP demo, consent, and shutdown][p37] | DEF-002. `test_fetch_passes_against_a_well_behaved_server` checks graceful shutdown after the fetch. |
| SE-7, NFR-12 — README, setup instructions, and example prompts | [#38 — README and user guide][i38] | [#39 — Stage 4 README and user guide][p39] | [README](../README.md), [user guide][user-guide] |
| SE-5, SE-7, SB-2, BR-4, NFR-12, NFR-13 — API, traceability, retrospective, and release closeout | [#40 — API, traceability, and release closeout][i40] | [#41 — Stage 4 API and release closeout][p41] | [API reference][api-reference], this matrix, [Stage 4 review][stage4-review], [changelog][changelog] |
| Follow-up changes titled “Minor fixes” | Issue and requirement mapping pending verification | [#42 — Minor fixes][p42] | The PR is merged. Its title alone does not establish which requirements it verifies. |
| FR-5, REQ-5.4, SAF-3 — Windows approval dialog for Antigravity | Related: [#5 — Playlist creation][i5], [#35 — Affirmative MCP consent][i35]. Dedicated Antigravity issue pending verification. | [#43 — Windows playlist confirmation for Antigravity][p43] | `tests/system/test_server_adapter.py` exercises cancellation, approval, private fixture creation, and replay rejection. ADR-0008 documents the local approval option. |

### Stage 4 verification status

| Check | Available evidence | Remaining verification |
| --- | --- | --- |
| FR-1 through FR-5 over MCP | The scripted fixture rehearsal exercised all five features through stdio. | Record the human-operated live client, date, commit, and outcome for each feature. |
| FR-5 live creation | The live web console reported creation of a private playlist with seven videos. The displayed analysis used the proposal ID. | Record a successful write from the selected AI client and analyze the resulting YouTube playlist by `playlist_id`. |
| SK-5 end-to-end product skill | The fixture rehearsal covered seed details, similar videos, proposal, decline, approval, creation, replay rejection, and analysis. | Record one human-operated live run from the seed video through analysis of the created playlist. |
| SK-4 local-check | The dated results record successful Windows and Ubuntu fixture runs. | Record the live review invocation if the classroom run is being claimed. |
| SK-3 and SE-5 walkthrough | The evaluation describes a repository-backed query using RN-12, RN-10, and RN-17. The demo script identifies the requirement, ADR, implementation, and test to show. | Record the actual review invocation and walkthrough. |
| Final release | Closeout documentation merged in [#41][p41]. | Link the published release tag and its target commit once verified. |

## 9. Governance and outstanding traceability

| Requirement | Evidence | Outstanding item |
| --- | --- | --- |
| SB-1, SB-3, BR-3 — Link notes, requirements, ADRs, and skills | [Vault index][brain-index], [vault log][brain-log], [ADRs][adrs], skill frontmatter | The Stage 1 provenance exceptions are listed in §5. |
| SB-2, BR-4 — Stage retrospectives and significant AI-session records | Stage 1, Stage 2, and Stage 4 review notes; Stage 3 tracker and AI-session record | Verify the dedicated Stage 3 team review note and team review before marking the Stage 3 retrospective complete. |
| SB-4 — Repository instructions | Root `AGENTS.md` and [Stage 2 governance PR][p21] | See the repository instructions for current workflow and review rules. |
| SB-5, BR-1, NFR-11 — Peer review and required CI | Verified merged PRs listed above, [CI workflow](../.github/workflows/ci.yml), and team workflow | Verify approval records and required checks on GitHub for any claim covering every merge. |
| SB-6, BR-2 — Team contributions | Stage 1 provenance and the three Stage 3 implementation workstreams | Verify individual authorship and incremental contributions against commit history when reporting team contribution. |
| SE-5 / TBD-1 — Replace planned references with actual repository identifiers | Stage 2, Stage 3, and Stage 4 mappings in §§6–8 | The Stage 4 deliverables merged through [#37][p37], [#39][p39], and [#41][p41]. Remaining unverified mappings are identified in their own rows. |

The PR numbers #101–#107 in the submitted SRS were planning placeholders. Use the merged PR links in this matrix when tracing implementation or review evidence.

[architecture]: architecture.md
[adrs]: adr/
[adr-skills]: adr/0001-skills-directory-location.md
[dev-plan]: dev-plan.md
[user-guide]: user-guide.md
[api-reference]: api-reference.md
[test-plan]: testing/test-plan.md
[skill-evals]: testing/skill-evals.md
[defects]: testing/defect-log.md
[spikes]: testing/spike-procedures.md
[demo]: demo-script.md
[preflight]: demo-checklist.md
[stage4-workflow]: stage-4-workflow.md
[changelog]: ../CHANGELOG.md
[brain-index]: ../brain/index.md
[brain-log]: ../brain/log.md
[stage2-tracker]: ../brain/projects/stage-2-deliverables.md
[stage3-tracker]: ../brain/projects/stage-3-deliverables.md
[stage3-session]: ../brain/resources/ai-session-stage3-implementation.md
[stage4-review]: ../brain/projects/stage-4-review.md

[i1]: https://github.com/yashvi2706/youtube-intelligence-mcp/issues/1
[i2]: https://github.com/yashvi2706/youtube-intelligence-mcp/issues/2
[i3]: https://github.com/yashvi2706/youtube-intelligence-mcp/issues/3
[i4]: https://github.com/yashvi2706/youtube-intelligence-mcp/issues/4
[i5]: https://github.com/yashvi2706/youtube-intelligence-mcp/issues/5
[i6]: https://github.com/yashvi2706/youtube-intelligence-mcp/issues/6
[i7]: https://github.com/yashvi2706/youtube-intelligence-mcp/issues/7
[i8]: https://github.com/yashvi2706/youtube-intelligence-mcp/issues/8
[i9]: https://github.com/yashvi2706/youtube-intelligence-mcp/issues/9
[i10]: https://github.com/yashvi2706/youtube-intelligence-mcp/issues/10
[i11]: https://github.com/yashvi2706/youtube-intelligence-mcp/issues/11
[i12]: https://github.com/yashvi2706/youtube-intelligence-mcp/issues/12
[i18]: https://github.com/yashvi2706/youtube-intelligence-mcp/issues/18
[i19]: https://github.com/yashvi2706/youtube-intelligence-mcp/issues/19
[i20]: https://github.com/yashvi2706/youtube-intelligence-mcp/issues/20
[i25]: https://github.com/yashvi2706/youtube-intelligence-mcp/issues/25
[i26]: https://github.com/yashvi2706/youtube-intelligence-mcp/issues/26
[i27]: https://github.com/yashvi2706/youtube-intelligence-mcp/issues/27
[i28]: https://github.com/yashvi2706/youtube-intelligence-mcp/issues/28
[i34]: https://github.com/yashvi2706/youtube-intelligence-mcp/issues/34
[i35]: https://github.com/yashvi2706/youtube-intelligence-mcp/issues/35
[i36]: https://github.com/yashvi2706/youtube-intelligence-mcp/issues/36
[i38]: https://github.com/yashvi2706/youtube-intelligence-mcp/issues/38
[i40]: https://github.com/yashvi2706/youtube-intelligence-mcp/issues/40

[p13]: https://github.com/yashvi2706/youtube-intelligence-mcp/pull/13
[p14]: https://github.com/yashvi2706/youtube-intelligence-mcp/pull/14
[p15]: https://github.com/yashvi2706/youtube-intelligence-mcp/pull/15
[p16]: https://github.com/yashvi2706/youtube-intelligence-mcp/pull/16
[p17]: https://github.com/yashvi2706/youtube-intelligence-mcp/pull/17
[p21]: https://github.com/yashvi2706/youtube-intelligence-mcp/pull/21
[p22]: https://github.com/yashvi2706/youtube-intelligence-mcp/pull/22
[p23]: https://github.com/yashvi2706/youtube-intelligence-mcp/pull/23
[p24]: https://github.com/yashvi2706/youtube-intelligence-mcp/pull/24
[p29]: https://github.com/yashvi2706/youtube-intelligence-mcp/pull/29
[p30]: https://github.com/yashvi2706/youtube-intelligence-mcp/pull/30
[p31]: https://github.com/yashvi2706/youtube-intelligence-mcp/pull/31
[p32]: https://github.com/yashvi2706/youtube-intelligence-mcp/pull/32
[p33]: https://github.com/yashvi2706/youtube-intelligence-mcp/pull/33
[p37]: https://github.com/yashvi2706/youtube-intelligence-mcp/pull/37
[p39]: https://github.com/yashvi2706/youtube-intelligence-mcp/pull/39
[p41]: https://github.com/yashvi2706/youtube-intelligence-mcp/pull/41
[p42]: https://github.com/yashvi2706/youtube-intelligence-mcp/pull/42
[p43]: https://github.com/yashvi2706/youtube-intelligence-mcp/pull/43