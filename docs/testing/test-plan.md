# Test and CI Plan (SDLC Stage 3: continuous testing and CI plan/results)

Requirements: TQ-1 to TQ-8, SEC-1 to SEC-5, NFR-6, NFR-11 (SRS sections 5.4 and 6.2).

## 1. Test layers
| Layer | Folder | Needs network? | Runs in PR CI? | Requirement |
| :--- | :--- | :--- | :--- | :--- |
| Unit | `tests/unit/` | No | Yes | TQ-1, TQ-4, SEC-3, SEC-4 |
| Integration | `tests/integration/` | No (fixture provider) | Yes | TQ-2, TQ-6 |
| System / negative / security | `tests/system/` | No (fixture provider, in-process MCP dispatch) | Yes | TQ-3, TQ-4, TQ-6, SEC-1 to SEC-5 |
| Live | `tests/live/` | Yes (real API) | **No**, scheduled workflow only | TQ-5, NFR-6 |
| Governance scripts | `tests/test_local_check.py`, `tests/test_smoke.py` | No | Yes | NFR-11 |

## 2. Commands
```bash
pip install -e ".[dev]"                         # build step
ruff check src/ tests/ scripts/                 # lint
YOUTUBE_PROVIDER_MODE=fixture pytest -v         # everything except live tests
pytest -m live -v                               # live tests (needs YOUTUBE_API_KEY, live mode)
python scripts/validate_skills.py && python scripts/validate_brain.py && python scripts/validate_adrs.py
python scripts/local_check.py                   # SK-4 end-to-end check on this machine
```
PowerShell equivalent for the fixture run: `$env:YOUTUBE_PROVIDER_MODE="fixture"; pytest -v`.

## 3. CI gates on every pull request (NFR-11)
Workflow `.github/workflows/ci.yml`, job "Build, Lint, Test, Secret Scan, Skill & Brain
Validation": build, Ruff lint, secret scan, SKILL.md validation, brain validation, ADR validation,
placeholder gate, and `pytest -v`. `pyproject.toml` excludes the `live` marker by default, so no
PR can reach the real API (NFR-6).

## 4. Scheduled live workflow (TQ-5, TBD-2)
`.github/workflows/live-api-tests.yml` runs every Monday at 04:17 UTC and on manual dispatch with
the repository secret `YOUTUBE_API_KEY` (public read-only endpoints; OAuth refresh tokens expire
after 7 days in Testing mode). Budget: at most 500 quota units per run; the suite uses 2 units.

## 5. Requirement to test mapping
| Requirement | Tests |
| :--- | :--- |
| Error codes and envelope (SRS 6.4, NFR-5) | `unit/test_errors.py`, `system/test_negative.py` |
| Input validation (NFR-9, REQ-1.1, REQ-2.1, SEC-3) | `unit/test_validation.py`, `system/test_negative.py`, `system/test_security.py` (fuzzing) |
| Sanitisation and prompt injection (NFR-4, SEC-4) | `unit/test_sanitize.py`, `system/test_security.py`, `integration/test_playlist_service.py` |
| Configuration and secrets (NFR-3, NFR-7, SEC-1, SEC-2) | `unit/test_config.py`, `unit/test_auth.py`, `system/test_security.py` |
| Duration parsing (TQ-1) | `unit/test_durations.py` |
| Similarity scoring (REQ-1.3 to 1.5, REQ-2.2, NFR-8) | `unit/test_text.py`, `unit/test_similarity.py` |
| Recommendations (REQ-3.x) | `unit/test_recommend.py`, `integration/test_discovery_services.py` |
| Engagement analysis (REQ-4.x) | `unit/test_stats.py`, `unit/test_engagement.py`, `integration/test_discovery_services.py` |
| Playlist constraints and solver (REQ-5.1, 5.2, NFR-8) | `unit/test_playlist_selector.py`, `unit/test_playlist_filters.py` |
| Confirmation token (REQ-5.3, 5.4, SAF-3) | `unit/test_confirmation.py`, `integration/test_playlist_service.py`, `system/test_security.py` |
| Partial failure (REQ-5.8) | `integration/test_playlist_service.py`, `system/test_negative.py` |
| Quota ledger, estimator, pre-flight refusal (NFR-2, TQ-6) | `unit/test_quota.py`, `system/test_quota_budget.py` |
| Cache and provider stack (NFR-10, TQ-2) | `unit/test_cache.py`, `integration/test_provider_stack.py` |
| Storage (NFR-2, ADR-0005) | `unit/test_storage.py` |
| LiveProvider mapping, retries, errors (TQ-4) | `unit/test_live_provider.py` |
| FR-1 to FR-5 end to end (TQ-3), SK-5 workflow | `system/test_fr_system.py` |
| MCP adapter | `system/test_server_adapter.py` (needs the `mcp` package) |
| local-check (SK-4) | `test_local_check.py`, `unit/test_local_check_fetch.py` |
| Live connectivity (TQ-5) | `live/test_live_smoke.py` |

## 6. Skill evaluations (TQ-7)
Recorded in `docs/testing/skill-evals.md` before each stage submission.

## 7. Results log
Only results that were actually observed are recorded. Add a row after every real run.

| Date | Commit / PR | Command | Result | Run by |
| :--- | :--- | :--- | :--- | :--- |
| 2026-11-30 | Stage 4 consent and regression package based on `c27d1b5` | `python scripts/local_check.py` (Windows, Python 3.12) | Overall PASS. 588 tests passed, 3 POSIX-only skips, 2 live deselected. | Codex |
| 2026-11-30 | Same Stage 4 baseline and runtime changes | `python scripts/local_check.py` (Ubuntu, Python 3.12) | Overall PASS. 591 tests passed, 2 live deselected. | Codex |

## 8. Failure handling
A failing test is never edited to make it pass. If the test is right, fix the code. If a defect
is found, log it in `docs/testing/defect-log.md` and add a regression test (TQ-8).

### Engagement aggregation benchmark (TQ-1 / NFR-8)

On 2026-12-04, Python 3.12.5 on Windows completed aggregation of 200 fixture
records in **0.63 ms** (target: at most 500 ms). The test verified 100 records in
each comparison window and timed only the aggregation call. Test machine: Intel
Core i9-14900HX, 24 physical cores, approximately 32 GB RAM. A measurement on
the specified 4-core, 8 GB reference configuration remains outstanding.
