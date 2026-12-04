# YouTube Video Intelligence MCP Server

**Project submission report · Team forkBombers**  
Dhyan Patel, Yashvi Mehta and Raj Gandhi · [GitHub repository](https://github.com/yashvi2706/youtube-intelligence-mcp)

## 1. Problem and summary

A viewer can find one helpful video and still spend longer than the video itself finding what to watch next. We built a server that lets a viewer give an AI client a starting video, a topic and a time budget. The client can discover related material, explain a proposed playlist and ask for approval before saving it to the viewer’s YouTube account. In our Antigravity demonstration, the user approved a private playlist of 19 videos. Reading it back from YouTube gave a total duration of 41 minutes 55 seconds against a 45-minute budget.

## 2. Scope and functional status

| Requirement | Status | Evidence and qualification |
| --- | --- | --- |
| FR-1 · Similar videos | Done | From a Corey Schafer video, Antigravity returned scored matches from 99 candidates. An unrelated puppy video illustrated a ranking-quality limitation. |
| FR-2 · Similar channels | Done | The client resolved `@coreyms` and returned ranked channels from 19 candidates. The live-provider run reported cache hits for both similarity calls. |
| FR-3 · Personal recommendations | Partial | The implementation and fixture tests cover recommendations from the authorised profile. In the live run, the tool reported a profile size of 501 and zero candidates. We still need a live example that returns a recommendation with a rationale. |
| FR-4 · Engagement analysis | Done | We requested a 90-day analysis covering top channels and categories, duration preferences, trends and comparison with the previous period. |
| FR-5 · Playlist creation | Done | The client presented a constrained proposal, the user approved it in a Windows dialog, and the server created a private playlist. We analysed the saved playlist using its returned YouTube ID. |

## 3. Architecture and key decisions

The AI runs in the client. Antigravity interprets a request such as “build me a 45-minute playlist”, chooses tools and explains their output. Our Python server exposes eight tools through FastMCP over standard input/output. Its application layer validates inputs, ranks candidates, selects videos against duration constraints and manages consent. The provider layer talks to YouTube Data API v3. This split lets us test the same application logic against repeatable fixtures and live data.

Three design decisions mattered during the demo. First, we put a cache ahead of the metered provider so repeated reads can save YouTube quota. Second, we kept selection and duration arithmetic in code so we could verify exactly which videos fit. Third, we separated proposing a playlist from creating it. A single-use token binds approval to a proposal, and a human confirmation step guards the account write. [Architecture](docs/architecture.md) · [Decision records](docs/adr/)

## 4. Testing and quality of AI-generated code

Our recorded Windows test run had **600 passes and three platform-specific skips**. Two live read-only checks passed separately. Fixtures let us exercise provider failures on demand, including quota exhaustion, an account requiring YouTube signup and malformed identifiers. We also tested refusal without consent and replay of a consumed confirmation token. These cases matter because a successful playlist demo alone would never reveal a duplicate write or an error incorrectly reported as success.

We held AI-assisted code to the same review and regression checks as handwritten code. One benchmark aggregated 200 engagement records in about 0.63 ms on our test laptop, inside the 500 ms target on that machine. Its hardware exceeded the reference configuration, so the measurement is machine-specific. [Test plan](docs/testing/test-plan.md) · [Defect log](docs/testing/defect-log.md)

## 5. Agent Skills and our second brain

We built five skills. During research, **brain-ingest** captured source material, **brain-refine** distilled it into reusable notes and **brain-query** retrieved those notes when we needed to justify a design choice. The Obsidian vault’s index helped us find a note again, while its log recorded activity across stages. **local-check** gave reviewers a repeatable pre-submission check. **video-to-playlist** joined the product tools into one user task, from a metadata summary of a seed video through discovery, proposal, approval, creation and analysis. [Vault index](brain/index.md) · [Skill evaluations](docs/testing/skill-evals.md)

## 6. AI-assisted development and human judgment

AI helped us draft tool contracts and scaffold tests. Fixtures made that work possible offline, but a stub could return convincing output while telling us little about a real account. We saw the distinction most clearly with consent. The web console created a playlist after a button click, while Antigravity returned `CONFIRMATION_REQUIRED` even after a user typed “confirm”. A developer had to trace how the client delivered approval, preserve the server’s consent check and test an explicit Windows prompt. A human then reviewed the proposed videos and authorised the real write.

## 7. Team process and contributions

We divided work by subsystem and coordinated handoffs through GitHub issues, pull requests and a documented review rotation. The workflow assigned shared vault index and log edits to the final stage PR to reduce conflicting changes. The table identifies contributions by deliverable rather than treating commit volume as effort. [Team workflow](docs/team-workflow.md)

| Member | Contribution | Example PRs |
| --- | --- | --- |
| Dhyan Patel | Similarity scoring, playlist selection and confirmation, Windows confirmation integration | [#30](https://github.com/yashvi2706/youtube-intelligence-mcp/pull/30), [#43](https://github.com/yashvi2706/youtube-intelligence-mcp/pull/43) |
| Yashvi Mehta | MCP tools and live provider integration, OAuth, CI checks and user documentation | [#31](https://github.com/yashvi2706/youtube-intelligence-mcp/pull/31), [#39](https://github.com/yashvi2706/youtube-intelligence-mcp/pull/39) |
| Raj Gandhi | Provider contracts, storage, quota and caching foundations, rehearsal fixes | [#29](https://github.com/yashvi2706/youtube-intelligence-mcp/pull/29), [#37](https://github.com/yashvi2706/youtube-intelligence-mcp/pull/37) |

## 8. Challenges

- **Technical.** The web console and CLI delivered consent differently. Testing the same proposal flow through both clients isolated the failure to the approval step.
- **Team and coordination.** Provider, intelligence and MCP work progressed separately. Shared contracts and fixture IDs gave us a way to catch disagreements about input formats before a live run.
- **AI-related.** A fluent summary could make an empty candidate set or weak match sound successful. Inspecting tool calls, candidate counts and returned playlist IDs gave us a way to judge the underlying result.

## 9. Individual reflections

- **Dhyan · Ranking and consent.** Meeting a duration budget is easy to demonstrate numerically. Judging whether the selected videos belong together takes inspection. Both checks belong in a playlist demo.
- **Yashvi · Client integration.** Calling a tool successfully establishes connectivity. The stronger integration test follows a user request through the actual client and checks the resulting account operation.
- **Raj · Provider foundations.** A repeatable fixture is valuable when it reproduces failures as well as successes. Separating provider behaviour from application logic helped us investigate quota and consent without repeatedly spending live quota.

## 10. Limitations and future work

Our analysis uses data exposed by the YouTube API. A seed summary describes available metadata, and engagement signals give an incomplete picture of what a viewer watches. Our next priorities are to inspect why the live recommendation run produced no candidates, evaluate ranking relevance against human judgments and test confirmation on another MCP client. For release closeout, the remaining publication step identified by the team is to tag the reviewed revision. [Requirements traceability](docs/traceability.md)
