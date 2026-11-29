# Defect Log (TQ-8)

Every significant defect found after Stage 2 is recorded here, linked to a GitHub Issue, fixed
in a pull request, and protected by a regression test that fails without the fix.

## How to add an entry
1. Open a GitHub Issue describing the defect, with steps to reproduce and the affected
   requirement ID.
2. Add a row below with the next `DEF-NNN` number.
3. Write the regression test first and confirm it fails; then fix the code and confirm it passes.
4. Fill in the PR number and the regression test name, and set the status to `Fixed`.

Never paste secrets, tokens or real user data into an issue or this log.

## Log
| ID | Date found | Found by | Requirement | Issue | Description | Root cause | Fix PR | Regression test | Status |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| DEF-001 | 2026-11-30 | Stage 4 package verification | REQ-5.4, REQ-5.7, SAF-3, SEC-4 | Refs #5, #9 | A valid proposal token could authorize a fixture write without a human signal. | The handler rejected only an explicit false verdict. | Stage 4 Raj branch | `test_confirming_with_a_valid_token_still_requires_a_human_signal` and `test_stage4_mcp_rehearsal` | Regression reproduced and fix verified in fixtures | |
| DEF-002 | 2026-11-30 | Stage 4 package verification | SK-4, TQ-7, TQ-8 | Refs #27 | Windows sometimes kept the fixture SQLite file locked after the MCP fetch. | The check killed the process before graceful stdio shutdown. | Stage 4 Raj branch | `test_fetch_passes_against_a_well_behaved_server` verifies the server sees EOF and exits | Regression reproduced and fix verified |
