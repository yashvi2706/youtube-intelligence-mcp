# Test fixtures

Synthetic data for offline tests (TQ-5, NFR-6, SEC-5). **Nothing here comes from a real account.**

| File | Content |
| :--- | :--- |
| `videos.json` | 33 videos: python (English and Hindi), machine learning, cooking and noise. Includes a live stream (`P0D`), a video without tags/topics, a video without language, long videos, and hostile titles/descriptions for prompt-injection tests (SEC-4). |
| `channels.json` | 7 channels, one with hidden subscriber count. |
| `uploads.json` | Channel ID to video IDs, newest first. |
| `user.json` | Synthetic likes, subscriptions and playlists for the signed-in fixture user. |

`FixtureProvider` reads these files. IDs that are absent (for example `zzprivate01`) behave like
deleted or private videos. Recorded API error bodies used by the live-provider tests live in
`tests/fixtures/api/` (added with the live provider).
