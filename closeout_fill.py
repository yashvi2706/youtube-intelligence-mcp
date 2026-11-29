"""Fill the Stage 2 close-out placeholders on Raj's branch (run from the repo root).

Example:
  py closeout_fill.py --pr1 21 --pr2 22 --pr3 23 --runner Raj ^
     --skill "brain-ingest=PASS:Yashvi:note created, validator exit 0" ^
     --skill "brain-refine=PASS:Dhyan:inbox note moved" ^
     --skill "brain-query=PASS:Dhyan:cited RN-04" ^
     --skill "local-check=PASS:Yashvi:steps 3 and 4 SKIP as expected"

What it does:
  1. replaces <PR-B1>, <PR-B2>, <PR-B3> in brain/projects/stage-2-deliverables.md
  2. replaces the review-note placeholders with the draft sentences below
     (they describe things that really happened in Stage 2: EDIT THEM to your own words if needed)
  3. RUNS the four automated checks and writes their real result into docs/testing/skill-evals.md
  4. writes the --skill results you pass in; use STATUS = PASS, FAIL or "NOT RUN".
     Only pass PASS for a skill that was actually run and met its pass criteria.
"""

import argparse
import datetime
import pathlib
import re
import subprocess
import sys

DELIVERABLES = pathlib.Path("brain/projects/stage-2-deliverables.md")
REVIEW = pathlib.Path("brain/projects/stage-2-review.md")
EVALS = pathlib.Path("docs/testing/skill-evals.md")

REVIEW_LINES = {
    "- <TEAM-FILL> Yashvi: one thing from your Stage 2 branches that worked.":
        "- Yashvi: validating a clean export of the branch exposed the missing empty PARA "
        "folders before submission; PR #17 fixed it and CI went green.",
    "- <TEAM-FILL> Dhyan: one thing from your Stage 2 branches that worked.":
        "- Dhyan: the design branch passed ruff, all validators and the tests locally "
        "before the PR was opened, so review could focus on content.",
    "- <TEAM-FILL> Raj: one thing from your Stage 2 branches that worked.":
        "- Raj: the placeholder gate in CI stopped the close-out PR from merging with unfilled "
        "results, which forced real PR numbers and evaluation results to be recorded.",
    "- <TEAM-FILL> Each member: one thing that did not work in Stage 2 (process, tooling or timing).":
        "- Windows `Zone.Identifier` files were committed from a copied zip and blocked pulls on "
        "Windows until they were removed; a command block meant for another member was run by "
        "mistake; and code copied from chat lost its double underscores, breaking one test until "
        "the file was restored. Share files with `git archive`, extract zips inside the repo "
        "environment, and copy code with the copy button.",
}

AUTOMATED = [
    ("python scripts/validate_skills.py", [sys.executable, "scripts/validate_skills.py"]),
    ("python scripts/validate_brain.py", [sys.executable, "scripts/validate_brain.py"]),
    ("python scripts/validate_adrs.py", [sys.executable, "scripts/validate_adrs.py"]),
    ("pytest -v", [sys.executable, "-m", "pytest", "-q"]),
]
SKILL_ORDER = ["brain-ingest", "brain-refine", "brain-query", "local-check"]


def read(path: pathlib.Path) -> str:
    return path.read_text(encoding="utf-8")


def write(path: pathlib.Path, text: str) -> None:
    path.write_text(text, encoding="utf-8", newline="\n")


def run_check(cmd: list[str]) -> str:
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    return "PASS" if proc.returncode == 0 else "FAIL"


def fill_automated(text: str, today: str, runner: str) -> str:
    for label, cmd in AUTOMATED:
        result = run_check(cmd)
        print(f"  {label}: {result}")
        pattern = re.compile(
            r"^(\| `" + re.escape(label) + r"[^|]*\|[^|]*\| )<TEAM-FILL> \| <TEAM-FILL> \| <TEAM-FILL> \|",
            re.MULTILINE,
        )
        text, count = pattern.subn(rf"\g<1>{today} | {runner} | {result} |", text)
        if count != 1:
            sys.exit(f"could not find the table row for {label!r}")
    return text


def fill_skills(text: str, today: str, skills: dict[str, tuple[str, str, str]]) -> str:
    for name, (status, who, note) in skills.items():
        heading = re.search(r"^### 3\.\d `" + re.escape(name) + r"`", text, re.MULTILINE)
        if not heading:
            sys.exit(f"no section for skill {name!r}")
        row = "| <TEAM-FILL> | <TEAM-FILL> | <TEAM-FILL> | <TEAM-FILL> |"
        idx = text.find(row, heading.end())
        if idx == -1:
            sys.exit(f"no empty result row for skill {name!r}")
        new_row = f"| {today} | {who} | {status} | {note} |"
        text = text[:idx] + new_row + text[idx + len(row):]
    return text


def parse_skill(arg: str) -> tuple[str, tuple[str, str, str]]:
    name, _, rest = arg.partition("=")
    parts = rest.split(":", 2)
    if name not in SKILL_ORDER or len(parts) != 3:
        sys.exit(f"bad --skill value {arg!r}; use name=STATUS:Runner:note")
    status, who, note = (p.strip() for p in parts)
    if status not in ("PASS", "FAIL", "NOT RUN"):
        sys.exit("STATUS must be PASS, FAIL or NOT RUN")
    return name, (status, who, note.replace("|", "/"))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pr1", required=True, type=int)
    ap.add_argument("--pr2", required=True, type=int)
    ap.add_argument("--pr3", required=True, type=int)
    ap.add_argument("--runner", required=True)
    ap.add_argument("--skill", action="append", default=[])
    args = ap.parse_args()
    today = datetime.date.today().isoformat()

    text = read(DELIVERABLES)
    for tag, num in (("<PR-B1>", args.pr1), ("<PR-B2>", args.pr2), ("<PR-B3>", args.pr3)):
        text = text.replace(tag, f"#{num}")
    write(DELIVERABLES, text)

    text = read(REVIEW)
    for old, new in REVIEW_LINES.items():
        if old not in text:
            sys.exit(f"review line not found: {old[:40]}")
        text = text.replace(old, new)
    write(REVIEW, text)

    print("Running the automated checks (this records real results):")
    text = fill_automated(read(EVALS), today, args.runner)
    skills = dict(parse_skill(s) for s in args.skill)
    text = fill_skills(text, today, skills)
    write(EVALS, text)

    left = [f for f in (DELIVERABLES, REVIEW, EVALS) if "<TEAM-FILL>" in read(f) or "<PR-B" in read(f)]
    if left:
        print("Still has placeholders:", ", ".join(str(f) for f in left))
        print("Pass the missing skills with --skill, then re-run only if the files are still unfilled.")
    else:
        print("All placeholders filled.")


if __name__ == "__main__":
    main()
