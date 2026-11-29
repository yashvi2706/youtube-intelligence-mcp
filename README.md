# YouTube Video Intelligence MCP Server

[![Build, lint and test](https://github.com/yashvi2706/youtube-intelligence-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/yashvi2706/youtube-intelligence-mcp/actions/workflows/ci.yml)

Discover related videos and channels, get recommendations from authorised account activity,
compare engagement periods, and build private playlists under explicit duration and language
constraints. The server uses the official YouTube Data API v3 over a provider interface and
exposes eight tools, two resource templates and a quota resource over MCP stdio.

## Quick start

Run at the repository root with Python 3.10 or newer.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
python scripts/local_check.py
```

In PowerShell, activate with `.\.venv\Scripts\Activate.ps1`. The local check builds the
package, runs fixture tests, starts the server and makes a read-only MCP call. See the
[user guide](docs/user-guide.md) for client setup, OAuth and common errors.

| Feature | Example prompt |
| --- | --- |
| Similar videos | Find 10 videos similar to this seed. |
| Similar channels | Find five channels similar to this channel handle. |
| Recommendations | Suggest five videos based on my likes, subscriptions and playlists. |
| Engagement | Compare my YouTube activity over the last 90 days with the previous 90 days. |
| Playlist | Build an English Python playlist of at most 120 minutes, with each video 20 minutes or shorter. Show the proposal and wait for my approval. |

For a fixture run, use seed `pybasics001`, channel `@codecraftpython` and playlist topic
`python tutorial`. Live use requires real public identifiers. Recommendations and engagement
need user OAuth. Playlist creation needs write scope and positive human form elicitation in the
MCP client. Created playlists are private. A proposal is read-only.

## Project documentation

- [User guide](docs/user-guide.md) and [developer API reference](docs/api-reference.md)
- [Architecture](docs/architecture.md), [requirements traceability](docs/traceability.md)
  and [SRS](docs/SRS.pdf)
- [Stage 4 live demo](docs/demo-script.md) and [branch and PR workflow](docs/stage-4-workflow.md)
- [Engineering guidance](AGENTS.md) and [Second Brain entry point](brain/index.md)

The forkBombers team is Raj Gandhi, Yashvi Mehta and Dhyan Patel.
