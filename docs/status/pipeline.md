# Agent pipeline: status

**Where we are (21 Dec 2026):** plan v6 is FINAL. Review loop converged: round 1 (3 critics, ~115 findings) -> round 2 (2 critics, ~45) -> round 3 (5) -> v5 check (2) -> v6 check: no blockers or majors; its 3 minors folded in by hand. The owner's decisions F1-F8 and
G1-G4 are in `private/pipeline/2026-12-21-review-r3.md` (earlier rounds: D1-D17 in `...-review-r1.md`, E1-E26 in
`...-review-r2.md`). Nothing is built yet.
- Design: `docs/plans/2026-12-20-agent-pipeline-design.md` (v3-v6 sections at the end).
- Plan (the queue, v6): `docs/plans/2026-12-20-agent-pipeline.md`.
  - Phases: 0 fact checks, 1 foundation, 2 runner, 3 checks/tools, 4 agents, 5 `sos-select`, 6 orchestrator,
    7 getting started, 8 owner setup. Cut pieces (ideas, repurpose, must_be_true) are short specs in "Later".
  - All code in the plan was run green by the plan author: 202 tests, 1 skipped without ffmpeg. A clean copy
    (repo HEAD + every plan code block) runs 263 tests; only the 3 known ones fail, and plan steps fix them
    (Task 1.1 leak scrub, plugin.json entries, Task 1.5 deepdive skip).
  - First-pass subagent calls: daily-reel 6, faceless-reel 6, from-video 5, make-video 2, script-only 2, demo 3.
- Owner-only tasks: `private/pipeline/plan-private.md` (includes porting his own video kit before his looks are
  used; the first real reel is a `faceless-reel` on the public preset or the ported kit).
- Source: a reference reel showing a 7-agent workflow. Transcript and frames were made with
  `python -m tools.sos.deepdive` (needs real ffmpeg on PATH; see Gotchas).

**24 Dec 2026 (owner's decision, replaces the "3 reels by hand first" order):** build the whole plan now, Phase 0 to 8,
subagent-driven. Test reels come after the build. Work happens in the worktree `.worktrees/agent-pipeline` (branch
`agent-pipeline`); progress ledger there: `.superpowers/sdd/2026-12-20-agent-pipeline/progress.md` + `git log`. Topic research for the test account is in the private repo (`research/2026-12-24-*`).

**Progress (24 Dec):** Phase 1 built and reviewed on branch `agent-pipeline` (not merged, not pushed): leak test + scrub,
CI file, config with strict validation, tool finder + doctor, safer `yt_upload` (no past dates, no duplicates, whole
batch checked first). Open in Phase 1: Task 1.1 Step 4. Next: Phase 2 (Tasks 2.1-2.4). Settings to make before the
merge and before the next dashboard publish: `private/pipeline/facts.md`.

**Still needs the owner's yes when reached:** Task 0.1 (one unpublished IG container) and Task 1.1 Step 4 (move owner
status files out of the public repo).

## Decisions (owner, 20 Dec 2026)
- Lives in this PUBLIC repo as a full pipeline that others can install, and also works mix-and-match (any subset of
  agents).
- First real test runs on a NEW Instagram account (the owner picks the niche and handle).
- v3 shape (D1-D17):
  - runs locally only;
  - three gates (script, stills, release); v4 adds E1-E26 (Posting Hub owns YouTube, crash-safe send, guard hook); v5 adds F1-F8 (pipeline-ready presets,
    safe demo, no double post); v6 adds G1-G4 (no past YouTube slot, cloud-safe double-post guard);
  - code checks before any critic; at most 8 subagent calls per daily reel;
  - send only after the release yes, with a ledger;
  - the public `sos-select` preset diverges from the owner's private kit.
- A/B trial reels, improve-system and a facecam preset are deferred, with triggers (plan "Later").

## Facts (checked 20 Dec 2026)
- Instagram trial reels through the API: `trial_params` `{"graduation_strategy": "MANUAL"|"SS_PERFORMANCE"}` on a
  REELS container. They need a public professional account with 200+ followers.
- Instagram: `is_ai_generated` exists on containers; 100 API posts per 24 h; media = public URL or a staged file.
- YouTube uploads have their own quota bucket: 100 per day at 1 unit each.
- HyperFrames is Apache-2.0: `npx hyperframes lint|check|render --output`, Node 22+ and FFmpeg.
- ElevenLabs Scribe supports `timestamps_granularity: "word"`.
- Subagents can start subagents (up to 3 layers by default). The orchestrator still runs in the main session
  because the gates live in chat; custom subagents run in the background, so the skill waits for the result notice.
- `ig-human/detect.py` scores texts under about 40 words as "too short to judge" (REVIEW). Real 60-110 word
  scripts pass.

## Facts (Phase 0, checked 24 Dec 2026)
- **0.1 Instagram staged file: WORKS** (24 Dec, one hidden container, never published). `INSTAGRAM_POST_IG_USER_MEDIA`
  with `video_file` `{name, mimetype, s3key}` reached `FINISHED` within a few minutes; read the status with
  `INSTAGRAM_GET_POST_STATUS` (`creation_id`; `INSTAGRAM_GET_IG_MEDIA` refuses unpublished containers).
  NOT proven yet: getting a file from the PC to an `s3key`. The test clip was made and staged inside the Composio
  sandbox (`upload_local_file`). The documented PC route is `POST /api/v3.1/files/upload/request` with a Composio
  project API key, then `PUT` the file. Open question: does the connected session accept an `s3key` made that way?
- **0.2 Word clock:** Scribe takes `model_id`, `timestamps_granularity: "word"`, `language_code` (null = auto-detect).
  The reply has `text` + `words`, no segments. `scribe_v2` and the newer `scribe_v3` both cost $0.20 per audio hour
  (v3: 27% fewer errors by their own page). The plan keeps `scribe_v2`; v3 is a one-line config change after a test.
  Forced alignment: price not found on the API or price page, so it is not used; `align.py` does the job.
- **0.3 DM automation:** created after publish (needs the post id): yes. The tool also has a `NEXT_POST` target, but
  the post id is safer, so the plan's "after publish" stays.
- **0.4 HyperFrames:** 0.10.68, Apache-2.0, Node 24. Doctor is green with the real FFmpeg 9.1 folder on PATH (with the
  shell shims it fails). Kit render + stills test (steps 2-3) runs after Task 5.2.
- **0.6 AI label:** Instagram `is_ai_generated` works on containers. YouTube `status.containsSyntheticMedia` is
  writable on `videos.insert` and `videos.update` (not returned by `videos.list`), so Task 1.5 keeps that line.
- **0.6 Subagent fences:** `disallowedTools` accepts `mcp__*`; subagent `hooks:` with PreToolUse + exit code 2 block a
  call; `CLAUDE_PROJECT_DIR` is set for hooks; hook commands run in Git Bash on Windows (PowerShell if it is missing).
  Two limits: `hooks` are ignored for subagents shipped inside a plugin, and in a worktree `CLAUDE_PROJECT_DIR` stays
  the folder the session started in.
- **0.6 step 4** (`dup-check` in the cloud run): open, needs Task 4.2 merged first.

**0.5 Publish routes**
| Target | Free official route | Config value |
|---|---|---|
| `instagram.reel` | `INSTAGRAM_POST_IG_USER_MEDIA` + `..._PUBLISH` | `manual` until the PC upload in 0.1 is proven, then `composio` |
| `instagram.story` | same tools, `media_type: STORIES` | `manual` until tested |
| `threads.video` | `THREADS_CREATE_POST` (no account connected) | `manual` |
| `linkedin.video` | `LINKEDIN_CREATE_VIDEO_POST` | `manual` until tested |
| `x.video` | tool exists, but no free API tier | `manual` |

## Gotchas
- `tools.sos.deepdive` fails with WinError 2 when `ffmpeg`/`ffprobe` on PATH are shell shims that Python cannot run.
  Put the real FFmpeg `bin` folder first on PATH before running it. The owner's exact command is in his private
  notes.
- Tests use unittest: `python -m unittest discover -s tests -p "test_*.py" -v`. pytest is not installed.
