# Requirements Traceability Matrix (SE-5)

Chain: requirement -> GitHub issue -> design -> ADR -> code -> tests -> skill ->
brain note. PR numbers are recorded in `brain/projects/stage-2-deliverables.md` (branch to PR
table) so that this file does not change after merging.

Notes on numbering:
- Issue numbers are the **actual** numbers on GitHub (#1 to #12 exist). The SRS section 6.3 used
  planned numbers (#1 to #23, PRs #101 to #107); SRS TBD-1 requires the replacement. Where the
  SRS planned a different number (for example NFR-7 as #12), this table follows GitHub.
- A dash means no issue exists yet; open one at the start of Stage 3.
- Stage 3 added the implementation; section 5 maps each requirement to the code and tests that
  now exist. Test results are recorded only in `docs/testing/test-plan.md` after a real run.

## 1. Functional requirements
| Req | Issue | Design (`docs/architecture.md`) | ADR | Code | Tests (TQ/SEC) | Skill | Brain notes |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| FR-1 | #1 | sec 9.1, 14 | 0006 | `tools/find_similar_videos.py`, `intelligence/similarity.py` | TQ-1, 2, 3, 4, 6 | video-to-playlist | RN-02, RN-04 |
| FR-2 | #2 | sec 14 | 0006 | `tools/find_similar_channels.py`, `intelligence/similarity.py` | TQ-1, 2, 3, 4, 6 | - | RN-02, RN-04 |
| FR-3 | #3 | sec 14 | 0006 | `tools/recommend_videos.py`, `intelligence/recommend.py` | TQ-1, 2, 3, 4, 6 | - | RN-03, RN-04, RN-05 |
| FR-4 | #4 | sec 14 | 0011 | `tools/analyze_engagement.py`, `intelligence/engagement.py` | TQ-1, 2, 3, 4, 6 | - | RN-02, RN-06 |
| FR-5 | #5 | sec 9.2, 10 | 0007, 0008 | `tools/propose_playlist.py`, `tools/confirm_create_playlist.py`, `intelligence/playlist.py` | TQ-1, 2, 3, 4, 6, SEC-4 | video-to-playlist | RN-07, RN-10, RN-12 |
| REQ-1.7 / 1.8 | - | sec 8 | 0009 | `tools/get_video_details.py`, `resources.py` | TQ-1, 4 | video-to-playlist | RN-02 |
| REQ-2.6 | - | sec 8 | 0009 | `resources.py` | TQ-1, 4 | - | RN-02 |
| REQ-5.5 | - | sec 8 | - | `tools/analyze_playlist.py` | TQ-1, 3 | video-to-playlist | RN-06, RN-07 |

## 2. Nonfunctional, safety and governance requirements
| Req | Issue | Design | ADR | Code | Tests (TQ/SEC) | Skill | Brain notes |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| NFR-1 | #6 | sec 4, 6, 7 | 0002 | `providers/` | TQ-2, 5 | local-check | RN-01, RN-09 |
| NFR-2 / SAF-1 | #7 | sec 8, 11 | 0004, 0005 | `services/quota.py` | TQ-1, 6 | - | RN-03, RN-11 |
| NFR-3 | #8 | sec 9.3, 12 | 0010 | `services/auth.py` | TQ-4, SEC-1 | - | RN-05 |
| NFR-4 | #9 | sec 4, 6 | 0009, 0008 | `sanitize.py` | TQ-4, SEC-4 | video-to-playlist | RN-10, RN-12 |
| NFR-5 | #10 | sec 13 | 0002 | `errors.py` | TQ-4, TQ-8 | - | RN-02 |
| NFR-6 | #11 | sec 2 | 0002 | `.github/workflows/` | TQ-5, TQ-7 | local-check | RN-09, RN-13 |
| NFR-7 | - | sec 12 | 0010 | `.gitignore`, CI secret scan | SEC-2, SEC-5 | - | RN-05, RN-13 |
| NFR-8 | - | sec 14 | 0006, 0007 | `intelligence/` | TQ-1 (benchmark) | - | RN-04 |
| NFR-9 | - | sec 4 | 0009 | `validation.py` | TQ-4, SEC-3 | - | RN-10 |
| NFR-10 | - | sec 4, 11 | 0002, 0005 | `services/cache.py`, `providers/cached.py` | TQ-2, 6 | - | RN-03, RN-11 |
| NFR-11 | #11 | sec 3 | 0001 | `.github/workflows/ci.yml`, `scripts/validate_*.py` | every PR | local-check | RN-09 |
| NFR-12 | - | all docs | all | `docs/` | review | - | RN-01 |
| NFR-13 | #12 | - | 0001 | `AGENTS.md`, `docs/team-workflow.md` | PR review | brain-ingest | RN-08 |
| SAF-2 / SAF-3 | #5 | sec 9.2, 10 | 0008 | `services/confirmation.py` | TQ-3, SEC-4 | video-to-playlist | RN-10, RN-12 |

## 3. Agent skills
| Req | Issue | Skill file | ADR | Tests / evals | Brain notes |
| :--- | :--- | :--- | :--- | :--- | :--- |
| SK-1 | #12 | `.skills/brain-ingest/SKILL.md` | 0001 | TQ-7, `validate_skills.py` | RN-08 |
| SK-2 | - | `.skills/brain-refine/SKILL.md` | 0001 | TQ-7, `validate_skills.py` | RN-08 |
| SK-3 | - | `.skills/brain-query/SKILL.md` | 0001 | TQ-7, `validate_skills.py` | RN-08 |
| SK-4 | - | `.skills/local-check/SKILL.md`, `scripts/local_check.py` | 0001 | `tests/test_local_check.py`, TQ-7 | RN-01, RN-09, RN-13 |
| SK-5 | - | `.skills/video-to-playlist/SKILL.md` | 0001 | TQ-3, TQ-7 | RN-04, RN-07, RN-10 |

## 4. Stage 1 provenance (from git history)
| Item | Author (commit) | Merged via | Note |
| :--- | :--- | :--- | :--- |
| RN-01 to RN-04 | Yashvi | PR #2 | brain-ingest runs RUN-001 to RUN-004 |
| RN-05 to RN-07 | Raj ("Add files via upload") | PR #14 | no brain-ingest runs logged for these three notes |
| RN-08 to RN-10, ai-session | Dhyan | PR #15 | RUN-005 to RUN-007 |
| Skeleton, CI, AGENTS.md | Dhyan (`bfe7aac`) | branch `feat/stage1-skeleton-and-ci` | verify the PR number on GitHub |
| SRS review notes, stage review | team | PR #16 (`stage1-srs-and-review`) | |
| Empty PARA folders restored, CI green | Yashvi | PR #17 (`fix/missing-para-dirs`) | |
Planned PR numbers (#101 to #107) in the SRS and in some Stage 1 brain notes do not exist; they
are replaced as SRS TBD-1 requires in the next SRS revision.

## 5. Stage 3 implementation map
| Req | Code | Tests |
| :--- | :--- | :--- |
| FR-1 | `services/discovery.py`, `intelligence/similarity.py`, `tools/find_similar_videos.py` | `unit/test_similarity.py`, `integration/test_discovery_services.py`, `system/test_fr_system.py` |
| FR-2 | `services/discovery.py`, `intelligence/similarity.py`, `tools/find_similar_channels.py` | same, plus `system/test_negative.py` |
| FR-3 | `intelligence/recommend.py`, `services/discovery.py`, `tools/recommend_videos.py` | `unit/test_recommend.py`, `integration/test_discovery_services.py` |
| FR-4 | `intelligence/engagement.py`, `intelligence/stats.py`, `tools/analyze_engagement.py` | `unit/test_engagement.py`, `unit/test_stats.py` |
| FR-5 | `services/playlists.py`, `services/confirmation.py`, `intelligence/playlist.py`, `tools/propose_playlist.py`, `tools/confirm_create_playlist.py` | `unit/test_playlist_selector.py`, `unit/test_confirmation.py`, `integration/test_playlist_service.py`, `system/test_security.py` |
| REQ-1.7, 1.8, 2.6, 5.5 | `tools/get_video_details.py`, `tools/resources.py`, `tools/analyze_playlist.py` | `system/test_fr_system.py` |
| NFR-1 | `providers/` | `integration/test_provider_stack.py`, `unit/test_fixture_provider.py` |
| NFR-2 / SAF-1 | `services/quota.py` | `unit/test_quota.py`, `system/test_quota_budget.py` |
| NFR-3 | `services/auth.py`, `storage.py` | `unit/test_auth.py`, `system/test_security.py` |
| NFR-4 | `sanitize.py` | `unit/test_sanitize.py`, `system/test_security.py` |
| NFR-5 | `errors.py`, `app.py` | `unit/test_errors.py`, `system/test_negative.py` |
| NFR-6 | `.github/workflows/live-api-tests.yml`, `tests/live/` | scheduled run |
| NFR-8 | `intelligence/` | latency tests in `unit/test_similarity.py`, `unit/test_playlist_selector.py` |
| NFR-9 | `validation.py`, `tools/base.py` | `unit/test_validation.py`, `system/test_security.py` |
| NFR-10 | `services/cache.py`, `providers/cached.py` | `unit/test_cache.py`, `integration/test_provider_stack.py` |
| SK-4, SK-5 | `scripts/local_check.py`, `.skills/video-to-playlist/SKILL.md` | `test_local_check.py`, `unit/test_local_check_fetch.py`, `docs/testing/skill-evals.md` |

Stage 3 GitHub issue and PR numbers are added here after the PRs exist (SRS TBD-1).
