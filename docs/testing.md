# Project Submission 3 · Testing

**Team forkBombers** · YouTube Video Intelligence MCP Server  
[GitHub repository](https://github.com/yashvi2706/youtube-intelligence-mcp) · Paths below start at the repository root.

## Automated test suite

| Requested coverage | Where to look |
| --- | --- |
| Unit and integration tests | [`tests/unit/`](https://github.com/yashvi2706/youtube-intelligence-mcp/tree/HEAD/tests/unit) and [`tests/integration/`](https://github.com/yashvi2706/youtube-intelligence-mcp/tree/HEAD/tests/integration) |
| System behaviour for FR-1 through FR-5 | [`tests/system/test_fr_system.py`](https://github.com/yashvi2706/youtube-intelligence-mcp/blob/HEAD/tests/system/test_fr_system.py) |
| Negative cases and security checks | [`tests/system/test_negative.py`](https://github.com/yashvi2706/youtube-intelligence-mcp/blob/HEAD/tests/system/test_negative.py) and [`tests/system/test_security.py`](https://github.com/yashvi2706/youtube-intelligence-mcp/blob/HEAD/tests/system/test_security.py) |
| Repeatable YouTube test data | [`tests/fixtures/`](https://github.com/yashvi2706/youtube-intelligence-mcp/tree/HEAD/tests/fixtures) |

## Test plan, cases and execution results

The testing documentation is grouped under `docs/testing/`. Open [`docs/testing/test-plan.md`](https://github.com/yashvi2706/youtube-intelligence-mcp/blob/HEAD/docs/testing/test-plan.md) for the test layers (§1), execution commands (§2), requirement-to-test mapping (§5) and recorded results (§7). For skill evaluations, open [`docs/testing/skill-evals.md`](https://github.com/yashvi2706/youtube-intelligence-mcp/blob/HEAD/docs/testing/skill-evals.md).

## Product skill and evaluation

[`.skills/video-to-playlist/SKILL.md`](https://github.com/yashvi2706/youtube-intelligence-mcp/blob/HEAD/.skills/video-to-playlist/SKILL.md) defines the seed-video workflow, including playlist proposal, human confirmation, creation and analysis. Its evaluation is in **§3.5, video-to-playlist (SK-5)** of [`docs/testing/skill-evals.md`](https://github.com/yashvi2706/youtube-intelligence-mcp/blob/HEAD/docs/testing/skill-evals.md). The same file includes the stage-by-stage evaluation evidence.

## Defects and regression tests

[`docs/testing/defect-log.md`](https://github.com/yashvi2706/youtube-intelligence-mcp/blob/HEAD/docs/testing/defect-log.md) records defects and identifies the regression tests associated with their fixes. Use the test reference in each entry to find the corresponding case under [`tests/`](https://github.com/yashvi2706/youtube-intelligence-mcp/tree/HEAD/tests).

## Traceability and stage review

[`docs/traceability.md`](https://github.com/yashvi2706/youtube-intelligence-mcp/blob/HEAD/docs/traceability.md) maps the requirements to project evidence. The Stage 3 team review is [`brain/projects/stage-3-review.md`](https://github.com/yashvi2706/youtube-intelligence-mcp/blob/HEAD/brain/projects/stage-3-review.md), alongside the tracker at [`brain/projects/stage-3-deliverables.md`](https://github.com/yashvi2706/youtube-intelligence-mcp/blob/HEAD/brain/projects/stage-3-deliverables.md).
