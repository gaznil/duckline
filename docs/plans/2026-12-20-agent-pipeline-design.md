# Agent Pipeline: design (approved 20 Dec 2026)

## Why
A reference reel (an AI creator's "workflow that got me 600k followers") shows a chain of agents:
research (outliers) -> strategy (ranked topics) -> script (3 hooks + outline) -> creator records -> editing
(cut mistakes, graphics, captions, 5 versions) -> publishing (5 Instagram trial reels + comment-to-DM) ->
analytics (after 24 h, pick the winner) -> winner to main feed + every platform -> cross-post to X/LinkedIn ->
log everything in a database.

The user wants the same thing, built open source in this public repo, as a **full pipeline other people can
install and run**, and also **mix-and-match**: any workflow can use all agents, two agents, or one, in any
order that makes sense (for example starting from an existing video). Every agent loops until its work is good.
Two first uses: (1) make a reel on a topic, (2) point the same agents at Social OS to improve the system.

## What already exists (reuse, do not rebuild)
| Video's agent | Social OS today |
|---|---|
| Research (outliers) | `sos-research` (daily cloud run), `sos-radar` (outlier multiple scoring), `*-viral` swipe files |
| Strategy | `sos-research` ranked options, `ig-plan`, `yt-plan` |
| Script | `sos-create`, `ig-reel` (3 hooks + `hookscore.py`), `short-form-video-script` |
| Editing | `sos-studio` -> the owner's private video tools (his rule for Studio prompt jobs); `talking-head-recut`, `embedded-captions`, `hyperframes` skills |
| Publishing | `sos-publish` via Composio, `tools/sos/yt_upload.py` |
| ManyChat | the owner's own DM tool (config `dm_route`, follow gate always ON) |
| Analytics | `sos-results` + `tools/sos/results.py` scorecard (watch time, shares/reach, likes/reach) |
| Cross-post | `x-repurpose`, `linkedin-repurposer`, `yt-shorts` |
| Database | dashboard database + `private/analytics` |

## What is new
1. **Pipeline layer** (`pipeline/` + `tools/pipeline/`): agents are named blocks with a contract; workflows are
   ordered lists of blocks; a job file carries the state from block to block, so a run can stop and resume.
2. **Critic loop**: every judgment block is scored 0-10 by a separate critic (never grades its own work).
   Under the pass score (8) -> redo with the critic's notes; max 3 rounds; then keep the best round and flag it.
   Code decides retry/pass, not the model.
3. **Gates**: blocks that need the human pause the job (`waiting`): pick the topic, approve the script, record,
   approve posting. The user's "chat = done" rule counts: a yes in chat approves.
4. **Timers**: the judge block sleeps until 24 h after publishing; the daily cloud run wakes due jobs.
5. **New blocks**: `variants` (5 versions differing in hook, cover text and caption), `publish` with
   Instagram trial reels, `judge` (winner after 24 h), `log` (results file + dashboard).
6. **Improve-system workflow**: `audit -> propose -> build -> verify -> log`, fed by the pipeline's own health
   numbers (which agents score low, retry most, or end with "kept best").
7. **Public-ready**: config file per user, README quick start, setup mode, a dry run that needs no accounts,
   `manual` publish route and `hyperframes`/`manual` edit engines so it works without the user's private tools.

## Decisions
- **Runs inside Claude Code as skills + small stdlib Python** (no paid API, no n8n server) = zero spend rule holds.
  Rejected: Claude Agent SDK/API orchestrator (pay per token), n8n (a server to host, second system to maintain).
- **Lives in this public repo** (user, 20 Dec): `pipeline/` folder + `sos-pipeline` skill in the existing plugin.
- **JSON, not YAML**, for agents and workflows: no new dependency, same as the rest of `tools/sos`.
- **Edit engines**: the owner's private engine (his accounts), `hyperframes`
  (public default: open-source HTML-to-video), `manual` (user edits and drops a file).
- **Publish routes**: `composio` (the user's; Instagram trial reels through `COMPOSIO_PROXY_EXECUTE` on the
  connected account, if Phase 0 proves it), `direct` (own token in `.env`), `manual` (copy + open app).
- **Trial reels facts (checked 20 Dec 2026)**: API: `trial_params` = `{"graduation_strategy": "MANUAL" | "SS_PERFORMANCE"}`
  on a `REELS` container; MANUAL graduation is done in the Instagram app. Eligibility: public professional account
  with **200+ followers** (personal: 1,000+). One developer report says API trial reels stopped reaching
  non-followers -> the first real run is also the test.
- **First test account = a NEW account** (user, 20 Dec). Under 200 followers it cannot trial -> the pipeline runs
  in `single` mode (posts the best-scored version only, keeps the other hooks for later reposts) and switches to
  `trial` mode by itself once the account is eligible.
- **Winner rule**: rank the versions on the same three signals the scorecard already uses (avg watch time,
  shares per reach, likes per reach); most rank points wins; tie -> more reach. "Confident" only if the winner
  leads 2 of 3 signals and every version reached the minimum (`judge_min_reach`, starting value 100, tuned later).
- **Outlier rule**: views / median of the same channel's other videos; starting threshold 3x
  (`outlier_min_multiple`), needs 5+ videos of history.

## Out of scope (for now)
Dashboard "Pipeline" screen (jobs show in chat and the existing Posting Hub first; optional last phase),
TikTok, paid tools, auto-graduating trial reels without the user.

---

## v2 (20 Dec 2026, same day) — fitted to the user's real workflow
The user: "we don't need to copy the exact framework; build one that fits me and everyone; we use the SELECT preset from
my private notes; in public only the SELECT preset as a skill, not my details." Changes from v1:
- **Default chain = his real workflow** (mapped from the owner's private notes + social-os files): daily cloud brief -> pick -> script
  (playbook + hookscore) -> he films or makes the voice by hand -> word clock (Scribe) -> preset storyboard STILLS (his OK)
  -> ONE render + proof -> cover (account's cover family) -> package (caption, keyword ask, DM spec) -> publish
  -> YouTube same/next day (`yt_slot`, his 10 Dec rule, was a TODO) + Threads/X/LinkedIn -> results after 24 h vs own
  median -> lessons into the preset's LESSONS + LESSONS.md.
- **5 versions + 24 h winner = optional `ab-test` workflow**, not the default (and only at 200+ followers).
- **Video step = Claude builds with a preset** (SELECT first) instead of "prompt only"; that old rule stays
  for dashboard Studio prompt jobs.
- **Presets**: public registry ships `select` (new `sos-select` skill = engine + words + STT + neutral example, no SFX,
  no refs, no client scenes); his `<private presets>` are added from a
  private presets file named in his git-ignored config.
- **Critic loop = first try + 2 fixes** (his explainer-kit rule), video judged on stills before the single render.
- **Each agent = a fresh small-context subagent** fed only by the job file (his credit audit: big chats and rework were
  the main waste).
- 21 agents, 10 workflows. Plan: `docs/plans/2026-12-20-agent-pipeline.md` (20 tasks, 11 phases).

---

## v3 (20 Dec, after review round 1)
Three critics found about 115 issues. The owner's decisions (full text in his private review file) changed the
design as follows. Plan: `docs/plans/2026-12-20-agent-pipeline.md` (v3).
- D1: runs locally only. The tick is `sos-inbox` at local session start; the cloud keeps only the morning brief.
- D2: one source of truth per thing. job.json holds state and paths; dashboard docs are referenced by id; chat
  approval sets `approvedBy:"chat"`.
- D3: no side effects inside a retriable round. Makers cannot post; critics only read; a `send` code step after the
  release gate keeps an idempotent ledger.
- D4: three gates (script, stills, release). The release message has a fixed format with ONE question; one yes
  covers every platform.
- D5: measured checks first, then a narrow critic: PASS/FAIL lines, pairwise vs the previous round and the top-3
  winners, ties to the newer round, a different model. Health tracks the overrule rate and tokens.
- D6: at most 8 subagent calls per daily reel; LLM critics only for script, storyboard and cover.
- D7: render is a code step with one automatic re-render.
- D8: daily-reel seeds from the brief; research and pick live only in `ideas`; outliers keep a limited role.
- D9: goal and keyword are decided in the script; package only checks them.
- D10: the Posting Hub owns cross-posting. The YouTube slot uses the release-yes time, displaces to the end, and
  allows one fresh video per day.
- D11: word-level STT (Scribe pinned, or whisper) aligned to the approved script; an elevenlabs failure stops the
  run; translated captions use phrase mode; inbox originals are checked.
- D12: every state-machine bug from the review is fixed with a test; Python 3.11+.
- D13: A/B trial reels (at 200 followers, with known fixes), improve-system (after 3 reels, branch + PR) and a
  facecam preset are deferred.
- D14: getting-started work: README, doctor, demo, CONFIG.md with validation, CI, a leak test and scrub, a neutral
  CLAUDE.md.
- D15: the public `sos-select` diverges from the private kit (own colours, box, motion, open fonts, no sfx,
  faceless).
- D16: Phase 0 fact checks (IG file staging, ElevenLabs, DM media id, HyperFrames, per-type routes) come before
  building.
- D17: AI disclosure, `post_captions`, a light hooks step for from-video, resume mode, a "where we are" line at each
  gate, an optional warm-up.

## v4 (20 Dec, after review round 2)
Two critics re-ran every test in plan v3 and walked the owner's day. The owner's decisions E1-E26 (full text in his
private review file) changed the design as follows. Plan: `docs/plans/2026-12-20-agent-pipeline.md` (v4).
- E1: `record` accepts no critic when the code checks failed; that round costs only the maker call.
- E2: one probe schema (`pipeline/specs/probe.md`) for captions, text and cards; presets can set `probe: false`
  (boxes then not measured, and the release message says so).
- E3: public kit caption box starts about 1060 px (two lines end by 1248), cards sit between y 300 and 950.
- E4: word-level STT builds segments from words; `speech_language` goes to STT, `language` is for captions only.
- E5: the Posting Hub is the only YouTube owner; `send` writes a hub item with a fresh slot and never uploads.
- E6: the call budget counts this round plus the first pass of every later LLM step before allowing a new round.
- E7: `record` reads checks only from the checks file that `check` wrote (with the output hash).
- E8: storyboard pace and duration are measured from the scenes file and the audio, never from maker numbers.
- E9: the maker subagent has no MCP tools and a PreToolUse guard hook that blocks posting and state commands.
- E10: a missing tool (Chrome, ffmpeg, npx) is an error that names the fix; it never counts as a failed round.
- E11: send is crash-safe: a `sending` mark before each platform call; unfinished items come back as `verify`.
- E12: approve edits are limited to the step's own outputs; no rewind past a posted send or of a finished job.
- E13: `cli set` stores dashboard ids; the manual route asks "Posted?" and records the real media id.
- E14: a caption change at the release gate is an approve edit plus a package re-check, not a rewind.
- E15: the DM message is checked and shown at the script gate when the goal is a lead.
- E16: the render path is complete (voice file, fixed root duration, audio clip attributes) and re-renders only
  after a fix that matches the failure.
- E17: stills use absolute paths, a file check per shot and a padded contact sheet.
- E18: recording v1 is one clean take with the chosen hook; no take cutting.
- E19: media never goes in git; jobs live under the owner's media folder.
- E20: the demo runs in a temp folder and never feeds the originality corpus.
- E21: with no dashboard, `sos-inbox` only reads the lessons and runs the pipeline tick.
- E22: the leak test learned the owner's region and language words; the scrub list grew.
- E23: YouTube re-auth is run by Claude; the owner only clicks Allow.
- E24: cut as waste: `repurpose`/`adapt`, `ideas`/research/pick/outliers and `must_be_true`/`rewind_to` (all moved
  to the plan's Later section as short specs); CI is two jobs.
- E25: the from-video hooks check also sees the job's script.
- E26: minors: subagents can nest (the orchestrator stays in the main session because gates live in chat), sharper
  critic inputs, README plugin lines and glossary, `stt: auto` fallback with a yes, "(if installed)" skill marks,
  the brief's top idea as the default pick.

## v5 (21 Dec, after review round 3)
Round 3 re-extracted the v4 plan and found 1 blocker, 4 majors and 3 minors. The owner's decisions F1-F8 (full
text in his private review file) changed the design as follows. Plan: `docs/plans/2026-12-20-agent-pipeline.md` (v5).
- F1: a preset must be `pipeline_ready` (its kit follows the kit contract in `pipeline/README.md`) or `new` refuses
  it; `video-prep` uses the preset's own `kit`; the public `select` runs until a private kit is ported.
- F2: the demo runs on pure defaults and a `demo` post is always one manual reel: no Hub item, no DM.
- F3: the Hub piece waits for the IG media id and is named `ig-<id>`; `sos-inbox` skips ids the pipeline posted;
  the posts doc is `approved` only on the composio route, else `handed_off`.
- F4: the maker guard also blocks `yt-slot`, YouTube plan files and `results.jsonl`.
- F5: the default daily workflow is `faceless-reel`; a filmed workflow needs a preset with `facecam`.
- F6: "boxes not measured" comes from the preset's `probe`, not from job data.
- F7: adding a job's fresh video to the YouTube plan twice changes nothing.
- F8: a displaced repost already on YouTube gets a reschedule command, run as part of the send.

## v6 (21 Dec, after the final check of v5)
The final check passed F1-F8 and found 2 majors and 2 minors. The owner's decisions G1-G4 (full text in his private
review file). Plan: `docs/plans/2026-12-20-agent-pipeline.md` (v6).
- G1: the YouTube slot counts from the later of the release yes and now, so a late manual post never gets a past slot.
- G2: a cloud-safe double-post guard: the posts doc carries `source: "pipeline"` and a caption hash, and
  `sos-inbox` skips a new IG reel that matches it, even in the cloud run with no job files.
- G3: the demo's package check skips the DM-spec rule.
- G4: the YouTube plan file name must end in `PLAN.json`, the ending the maker guard protects.
