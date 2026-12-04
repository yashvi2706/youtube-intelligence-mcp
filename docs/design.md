# Project Submission 2 · Design

**Team forkBombers** · YouTube Video Intelligence MCP Server  
[GitHub repository](https://github.com/yashvi2706/youtube-intelligence-mcp) · Paths below start at the repository root.

## Architecture and design

Open [`docs/architecture.md`](https://github.com/yashvi2706/youtube-intelligence-mcp/blob/HEAD/docs/architecture.md) for the system context and component layers (§§3–4), the UML class model (§6), and sequence diagrams for video discovery, playlist confirmation and OAuth (§9). The playlist state model (§10) shows how a proposal progresses to an authorised write.

## Architecture Decision Records

[`docs/adr/`](https://github.com/yashvi2706/youtube-intelligence-mcp/tree/HEAD/docs/adr) contains the decision records and their research citations. For one design trail, open [`docs/adr/0006-similarity-scoring-design.md`](https://github.com/yashvi2706/youtube-intelligence-mcp/blob/HEAD/docs/adr/0006-similarity-scoring-design.md) alongside the distilled scoring note [`brain/resources/RN-04-tfidf-cosine-similarity-design.md`](https://github.com/yashvi2706/youtube-intelligence-mcp/blob/HEAD/brain/resources/RN-04-tfidf-cosine-similarity-design.md).

## Workflow skills

Our repository keeps each skill directly under `.skills/`. The directory choice is recorded in [`docs/adr/0001-skills-directory-location.md`](https://github.com/yashvi2706/youtube-intelligence-mcp/blob/HEAD/docs/adr/0001-skills-directory-location.md).

| Requested skill | Repository file |
| --- | --- |
| Refine a captured note into reusable knowledge | [`.skills/brain-refine/SKILL.md`](https://github.com/yashvi2706/youtube-intelligence-mcp/blob/HEAD/.skills/brain-refine/SKILL.md) |
| Query the vault for evidence behind a decision | [`.skills/brain-query/SKILL.md`](https://github.com/yashvi2706/youtube-intelligence-mcp/blob/HEAD/.skills/brain-query/SKILL.md) |
| Run local project checks | [`.skills/local-check/SKILL.md`](https://github.com/yashvi2706/youtube-intelligence-mcp/blob/HEAD/.skills/local-check/SKILL.md) |

## Second Brain and stage review

Start at [`brain/index.md`](https://github.com/yashvi2706/youtube-intelligence-mcp/blob/HEAD/brain/index.md) to navigate the Obsidian vault and [`brain/log.md`](https://github.com/yashvi2706/youtube-intelligence-mcp/blob/HEAD/brain/log.md) for its activity history. Refined PARA notes are organised under [`brain/projects/`](https://github.com/yashvi2706/youtube-intelligence-mcp/tree/HEAD/brain/projects), [`brain/areas/`](https://github.com/yashvi2706/youtube-intelligence-mcp/tree/HEAD/brain/areas), [`brain/resources/`](https://github.com/yashvi2706/youtube-intelligence-mcp/tree/HEAD/brain/resources) and [`brain/archive/`](https://github.com/yashvi2706/youtube-intelligence-mcp/tree/HEAD/brain/archive).

The team’s design-stage review is [`brain/projects/stage-2-review.md`](https://github.com/yashvi2706/youtube-intelligence-mcp/blob/HEAD/brain/projects/stage-2-review.md). The corresponding deliverables tracker is [`brain/projects/stage-2-deliverables.md`](https://github.com/yashvi2706/youtube-intelligence-mcp/blob/HEAD/brain/projects/stage-2-deliverables.md).
