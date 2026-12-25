# Social OS: rules for Claude

**Start card**
1. What: one system that researches, plans, writes, makes, posts and measures content for social accounts.
2. Where we are: the owner's status lives in `private/CLAUDE.md` (imported at the end); public status of the
   pipeline is in `docs/status/pipeline.md`.
3. Private data (accounts, voices, drafts, numbers, ids) lives in `private/` (git-ignored). Never copy it here.
4. Every post waits for the owner's yes for that exact post. No exceptions.
5. Free tiers only; anything that costs money is flagged, never used.

## Rules
- **Approval gate:** nothing is published until the owner approves that exact post (in chat or the dashboard).
  A decision made in chat counts as approved (`approvedBy: "chat"`); posting still needs a yes for that post.
- **Public repo hygiene:** no account names, handles, voices, drafts, numbers, ids, private paths or secrets.
  `tests/test_public_leaks.py` enforces it. Keys go in git-ignored `.env` files or `$SOS_HOME` (default `~/.social-os`).
- **Voice files:** vendored skills look for `~/.claude/<platform>/voice.md`; use the active account's
  `private/accounts/<account-id>/voice.md` instead (public users: config `voice_file`).
- **One niche per account.** Never post the same content to two accounts on the same platform.
- **Never automate** likes, follows, mass comments or cold DMs. Posting only through official APIs.
- **Rulebook:** `RULES.md` = one rule per task; it beats any outside skill.
- **Skills first:** every `sos-*` skill names the skill for each step; load them before the work.
  A new `sos-*` skill must be listed in `.claude-plugin/plugin.json` (`tests/test_plugin.py`).
- **Session start:** in a work session run `sos-inbox` first (it reads `LESSONS.md`). Skip it in a chat that only
  asks questions.
- **Duckline (the pipeline) runs only when the owner calls it:** "Duckline", /duckline, a direct pipeline command or a job
  id. Never at a session start, in a scheduled run or from another skill; "make a reel about X" is not a call.
- **Learn from every mistake:** any correction or failed step -> `sos-learn` in the same turn (lesson in
  `LESSONS.md` + fix the skill that caused it).
- **Cost:** grep big files before reading; shrink images to 1000 px before reading; fetch/summarise with small
  models; judgment-heavy work only on the big model.

## Gotchas
- X (Twitter) API has no free tier for new developers; X posts go out by "copy + open X".
- Instagram API: max 100 API posts per account per 24 h; Creator or Business account; media = public URL or a
  staged file.
- LinkedIn: one personal profile per human; extra accounts must be company pages.
- Claude cloud scheduled tasks run at most once an hour. None of them runs Duckline: due jobs, YouTube copies and results
  wait until it is called in a session on the owner's computer (results: 24 h or more after the post).

@private/CLAUDE.md
