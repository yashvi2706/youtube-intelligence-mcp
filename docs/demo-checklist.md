# Stage 4 preflight and evidence checklist

## Before the review

- Install the project and its dev dependencies in a virtual environment. Run the fixture suite and
  the governance checks in [the test plan](testing/test-plan.md).
- Run `python -m pytest -q tests/system/test_stage4_rehearsal.py`. Rehearse all sections in
  [the demo script](demo-script.md), including the later-turn approval. For fixture examples use
  video `pybasics001`, channel `@codecraftpython` and playlist topic `python tutorial`.
- Configure the live MCP server using exported variables or the client's environment block.
  Keep API and OAuth credentials outside the repository. Use the project's existing Google Cloud
  project and a demo account with a channel, likes, subscriptions and playlists.
- Sign in with `python -m youtube_mcp.auth signin` for the personal read steps. Sign in with
  `--write` before the creation steps and run `python -m youtube_mcp.auth status` to check scope.
  Use the same token path for the CLI and client. Reauthorise if Testing-mode consent has expired.
- Use an MCP client paired with a repository-aware agent that can read the two project skills.
  Confirm the client supports MCP form elicitation. Test a denial in fixture mode first.
  For tool-level testing, [MCP Inspector](https://github.com/modelcontextprotocol/inspector)
  supports form elicitation. Run the conversational skill in a repository-aware agent that
  can operate the same tools and present the elicitation to the human.
- Confirm 8 tools, 2 resource templates and `quota://status`. Choose a real public seed and
  channel. Preflight their details and, for SK-5, verify the seed's duration and language metadata
  work with the limits. Fixture identifiers are synthetic.
- Read `quota://status` before the live run. Allow for discovery and proposal calls, plus the
  exact `creation_cost_units` shown by the proposal and two units for final analysis. The 500-unit
  budget applies to the scheduled smoke workflow. Check the actual remaining daily budget before
  attempting the demo; the server reserves a worst-case budget per tool.
- Hide secrets, confirmation tokens and personal detail from shared screens and PR evidence.

## Record observed evidence

In [skill evaluations](testing/skill-evals.md), record the date, runner, base commit, client and
observed result for each skill. In the Stage 4 review note record FR-1 through FR-5, the note
walkthrough and any missed or repeated steps. Link redacted evidence and issue numbers.
For a failed live step, capture the error code and what was exercised. A fixture rehearsal
can show the flow during an outage; record the live result based on the live run.
See the [defect log](testing/defect-log.md) for issue and regression-test tracking.
