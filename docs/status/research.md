# Branch: Research, radar, cloud run (current state)

Parent: `CLAUDE.md`. Old detail: `history.md`.

## Now
- **Cloud routine** "Social OS daily research" (6 AM, account's local time), id `trig_01MUBE3T8MeXRUThWfz4XDbP`, cron `30 0 * * *` UTC, Sonnet 5.5, repos social-os + social-os-private, connectors Composio/Apify/Firecrawl. One run: sources + broad lane + scored radar cards + clash check vs own `archive` + one ranked list starting `Shoot today:`. Never posts, never watches video. 29 Nov run worked (Apify ~$0.16, 5 new options).
- **12 Dec fix:** cloud runs had silently skipped GitHub/HN/Reddit (skill named PC-only tools). `sos-research` now gives curl routes. Cloud env network = Limited: GitHub allowed by default; `hn.algolia.com` + `www.reddit.com` must be added to the environment's allowed domains (user, claude.ai/code env settings). **13 Dec: user says both are added.** Not yet proven: the 13 Dec run (before the change) was still blocked. Check the 14 Dec run log / brief 'sources' for Reddit + HN; if still blocked, get a screenshot of the env network page. Firecrawl was 0/1000 credits on 12 Dec (resets 19 Dec), so it can't be the daily route. 11 Dec run died on the weekly usage limit (3-4 Dec likely same). Duet checked 12 Dec: not a replacement (same limit, Opus, no repo skills); user chose to stay on the routine.
- **Apify:** free $5/month, cycle reset 17 Nov, ends 16 Dec. Never trust a note; check `users/me/limits` live. Caps $0.20/run ($0.30 Sunday). Broad-lane keywords: `private/accounts/<id>/broad-keywords.md`.
- **Radar:** all 96 saved links read (batches 1-4 done 28 Nov), cards in dashboard `inspirations`, files in `private/research/radar/`. Only `p6a2e1` needs a human watch.
- **Reel reading pipeline (PC only):** yt-dlp (plain, no cookie flag) -> Whisper small on ffmpeg-piped audio (numpy array; ffmpeg not on bash PATH, add the WinGet Gyan folder) or ElevenLabs Scribe -> Sonnet agents read + verify -> `score-radar`.
- Free sources: last30days (`LAST30DAYS_ALLOW_ENGINE_PLAN=1 ... --auto-resolve --no-browser-cookies`), Firecrawl, Agent Reach (no-login channels).
- X trending: not worth building (checked 28 Nov).

## Open
- End-of-radar questions to the user; own-posts clash check; follower-gate check (DM tool follow check (config `dm_route`) + Meta rules) before any comment-and-follow ask.
- Not built: text-hook library from competitor first frames, word-trigger bank from radar transcripts.

## Cost rules
- Apify `get-dataset-items`: request only needed fields (`shortCode,videoUrl,images`), never `latestComments`/`childPosts`.
- Images (slides, frames): shrink to ≤ 1000 px wide before an agent Reads them (ffmpeg/PIL); a contact sheet beats 10 separate frames.
- Composio: tool slugs and shapes are already in `docs/DATA.md` and the plans; call the tool directly, skip `COMPOSIO_SEARCH_TOOLS` when the slug is known.
- Radar/reading/verify work = Sonnet agents (or Haiku for plain fetch/summarise), never Opus.
