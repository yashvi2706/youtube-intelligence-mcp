# Stage 4 implementation and release workflow

Start from GitHub `main` with Stage 3 PR #33 merged. Extract each ZIP into the repository
root while on its owner's branch. Each owner starts after the preceding PR is merged.

| Order | Owner | Branch | Reviewer | Work |
| --- | --- | --- | --- | --- |
| 1 | Raj | `fix/stage4-demo-and-consent` | Yashvi | Demo, verification harness, fail-closed consent and regression tests |
| 2 | Yashvi | `docs/stage4-readme-and-userguide` | Dhyan | README, user guide and prompts |
| 3 | Dhyan | `docs/stage4-api-and-closeout` | Raj | API, architecture, evidence, traceability, retrospective and changelog |

1. Open a GitHub issue for each work package. Raj also opens defect issues for missing consent
   and the intermittent Windows local-check shutdown failure. Record real issue IDs and PR links in the Stage 4 traceability section and
   corresponding brain notes or defect record. Use GitHub's actual PR URLs once allocated.
2. On a clean checkout run `git switch main` then `git pull --ff-only origin main`.
   Run `git switch -c` followed by your branch name. Extract the matching ZIP.
3. Run `python -m pip install -e ".[dev]"`, `python -m ruff check src tests scripts`,
   `python scripts/validate_skills.py`, `python scripts/validate_brain.py`,
   `python scripts/validate_adrs.py` and `python -m pytest -q` in fixture mode.
   Review `git status --short` and `git diff --check`. Stage only the paths in your ZIP
   and any evidence or traceability updates you authored for this PR.
4. Commit using `type(scope): summary (#issue)` with your Git identity and the real issue number.
   Push your branch with `git push -u origin HEAD`. On GitHub open a PR into `main`, complete the
   PR template, cite the relevant requirements and add `Closes #number` or `Refs #number`.
5. Request the reviewer in the table. After peer approval, resolved conversations and green
   **Build, Lint, Test, Secret Scan, Skill & Brain Validation**, merge with a merge commit.
   Let the next author start from the resulting `main`. Dhyan records shared brain index and log updates.
6. Before merging the final PR, Dhyan coordinates the live run from the integrated branch and
   records actual results. Record the review build commit, client and approval method. If fixes
   are needed, rerun the affected cases and use the same review gates before release.

## Release

After the review passes and the three PRs are merged, Dhyan syncs `main` and checks `git status`,
`git log -1` and `git ls-remote --tags origin refs/tags/v0.1.0`. Run the full local check on this
commit. Once the release parent is confirmed and the remote tag name is available, run
`git tag -a v0.1.0 -m "Stage 4 release"` and `git push origin refs/tags/v0.1.0`. Verify
`git ls-remote --tags origin "refs/tags/v0.1.0*"` shows the tag and its peeled commit.
Publish the release notes from `CHANGELOG.md` using the existing tag.
