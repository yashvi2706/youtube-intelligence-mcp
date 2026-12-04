# User Guide (SE-7)

How to run the YouTube Video Intelligence MCP Server and connect an AI client. Developers should
also read `docs/api-reference.md`.

## 1. Requirements
- Python 3.10 or newer (the team uses 3.12), Git, and an MCP client such as Claude Desktop.
- For live use: a Google Cloud project with the YouTube Data API v3 enabled, an API key, and an
  OAuth client of type "Desktop app". Every person who signs in must be listed as a test user on
  the OAuth consent screen, and must have a YouTube channel to create playlists.

## 2. Install
```bash
git clone https://github.com/yashvi2706/youtube-intelligence-mcp.git
cd youtube-intelligence-mcp
python -m venv .venv
source .venv/bin/activate          # Windows PowerShell: .\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
```

## 3. Try it offline (fixture mode)
Fixture mode needs no keys, no network and uses no quota:
```bash
python scripts/local_check.py      # build, tests, start server, one fetch, report
```

## 4. Configure live mode
Copy `.env.example` to `.env` outside version control or export the variables in your shell. Keep
credentials files **outside** the repository.

| Variable | Meaning |
| :--- | :--- |
| `YOUTUBE_PROVIDER_MODE` | `fixture` (default) or `live` |
| `YOUTUBE_API_KEY` | API key for public reads |
| `YOUTUBE_CLIENT_SECRET_PATH` | Path to the downloaded OAuth client JSON |
| `YOUTUBE_TOKEN_PATH` | Where the sign-in token is stored (default `~/.youtube-mcp/token.json`) |
| `YOUTUBE_DAILY_QUOTA_LIMIT` | Daily unit budget (default 10000) |

Profile and cache settings accept positive whole numbers. Restart the server after changing them.

| Variable | Default | Applies to |
| --- | ---: | --- |
| `YOUTUBE_PROFILE_ITEM_CAP` | 500 | Likes, subscriptions and playlists per source, including quota preflight |
| `YOUTUBE_CACHE_METADATA_TTL_SECONDS` | 86400 | Newly cached video and channel metadata |
| `YOUTUBE_CACHE_SEARCH_TTL_SECONDS` | 21600 | Newly cached searches and upload lists |
| `YOUTUBE_CACHE_PROFILE_TTL_SECONDS` | 3600 | Newly cached user profile data |

Existing cache entries keep their stored expiry.

Sign in once for personal tools (recommendations, engagement analysis):
```bash
python -m youtube_mcp.auth signin          # read-only access
python -m youtube_mcp.auth signin --write  # only when you want to create playlists
python -m youtube_mcp.auth status
python -m youtube_mcp.auth signout
```
While the OAuth consent screen is in Testing mode Google expires the sign-in after 7 days; the
server then answers `REAUTH_REQUIRED` and you run `signin` again.

## 5. Connect Claude Desktop
Add this to the Claude Desktop MCP configuration (use the full path to the Python of your virtual
environment) and restart the app:
```json
{
  "mcpServers": {
    "youtube-intelligence": {
      "command": "/full/path/to/.venv/bin/python",
      "args": ["-m", "youtube_mcp.server"],
      "env": { "YOUTUBE_PROVIDER_MODE": "live", "YOUTUBE_API_KEY": "your-key" }
    }
  }
}
```
On Windows use `C:\\full\\path\\.venv\\Scripts\\python.exe`. Never paste your key into a chat.
For a dry run replace the `env` block with `{ "YOUTUBE_PROVIDER_MODE": "fixture" }`.

## 6. Example prompts
- "Show me details for https://youtu.be/pybasics001." (fixture mode)
- "Find 10 videos similar to this one."
- "Which channels are similar to @codecraftpython?"
- "Recommend something I have not watched about neural networks."
- "Analyse my YouTube activity over the last 90 days."
- "Build a two-hour English playlist on Python with no video over 20 minutes."
  The assistant shows the proposal and asks you to confirm; nothing is created before you say yes.

## 7. Playlist safety
Playlists are always created **private**. The server cannot change or delete existing playlists.
Creation needs your explicit confirmation of a specific proposal, and the proposal expires after
15 minutes.

## 8. Quota
The default budget is 10,000 units per day (resets at midnight Pacific time). Read the
`quota://status` resource to see usage. A request that would exceed the remaining budget is refused
before any YouTube call (`QUOTA_BUDGET_EXCEEDED`). Repeated lookups are served from a local cache.

## 9. Troubleshooting
| Symptom | Fix |
| :--- | :--- |
| `REAUTH_REQUIRED` | Run `python -m youtube_mcp.auth signin` (add `--write` for playlist creation) |
| `YOUTUBE_CHANNEL_REQUIRED` | Create a YouTube channel for the Google account |
| `QUOTA_BUDGET_EXCEEDED` / `QUOTA_EXCEEDED` | Wait for the reset time shown in `quota://status` |
| Server not listed in the client | Check the path to the virtual environment's Python and restart the client |
| `local_check.py` step 3 or 4 fails | Run `pip install -e ".[dev]"` again and check the Python version |
