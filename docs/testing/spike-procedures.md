# Stage 3 Spike Procedures

Spikes answer open questions in Proposed ADRs by running a small experiment. The result is
written into the ADR as a dated "Spike result" section and the ADR status is updated.
Rules for every spike: use a throw-away folder **outside the repository**, never paste secrets
or tokens into the repository, an issue, or an AI tool, and record only field names, counts and
yes/no outcomes, never titles or other personal data from a real account.

## Spike A: MCP SDK and client confirmation behaviour (ADR-0003, ADR-0008)
Owner: Dhyan (Windows machine, the demo client). Result recorded in ADR-0003 and ADR-0008.
1. In the project's virtual environment run `pip install -e ".[dev]"` and note the exact MCP SDK
   version that was installed (`pip show mcp`).
2. Run `python scripts/local_check.py` and note whether steps 3 and 4 pass on Windows.
3. Register the server in Claude Desktop (see `docs/user-guide.md`, fixture mode) and, in a
   chat, run the `video-to-playlist` flow up to the confirmation question and after it.
4. Record: (a) the installed SDK version; (b) whether the client asks the user to approve the
   write-style tool call; (c) whether the SDK and client support a server-initiated confirmation
   prompt (elicitation); (d) whether Claude Desktop shows its own approval dialog for `confirm_create_playlist`, which is
   the fallback gate of ADR-0008; (e) any limitation that affects REQ-5.4.
5. Update ADR-0003 (SDK choice and pinned version) and ADR-0008 (how confirmation is obtained).

## Spike B: owner-only token file permissions (ADR-0010)
Owners: Yashvi (Linux) runs step 1 and reports the result to Dhyan in the issue; Dhyan runs step 2
and records both results in ADR-0010.
1. Linux: create a file, run `chmod 600 file`, confirm `stat -c '%a' file` prints `600`.
2. Windows PowerShell: create a file, restrict it to the current user with `icacls`
   (disable inheritance, grant only the current user), and confirm with `icacls <file>` that no
   other principal is listed.
3. Record whether the approach works on each OS and the exact command that should go into the
   storage module.

## Spike C: like timestamps (ADR-0011, TBD-3)
Owner: Yashvi. Result recorded in ADR-0011. Uses the "Try this API" panel in the official YouTube
Data API documentation while signed in as a test user (about 3 quota units in total).
1. `channels.list` with `part=contentDetails` and `mine=true`: note whether
   `contentDetails.relatedPlaylists` includes a liked-videos playlist ID.
2. If it does, `playlistItems.list` with `part=snippet` on that playlist, `maxResults=5`: note
   whether `snippet.publishedAt` is present. The API documentation defines this field as the
   time the item was added to the playlist; confirm what it actually contains for liked videos.
3. `videos.list` with `myRating=like`, `part=snippet`, `maxResults=5`: note which date fields
   exist. Expect only the video's own publication date; confirm.
4. Record yes/no for each question. If liked-video action timestamps are unavailable, ADR-0011
   keeps the documented fallback (video publication date, flagged in the output per REQ-4.2).



## Stage 4 status

The real stdio fixture rehearsal verifies the adopted SDK and form elicitation (ADR-0003 and
ADR-0008). A client without an affirmative elicitation signal cannot create a playlist over MCP.
Follow the [Stage 4 preflight](../demo-checklist.md) for the chosen human-operated AI client,
Windows credential directory ACL and live timestamp evidence. Capture the observed results in
the Stage 4 review note.
