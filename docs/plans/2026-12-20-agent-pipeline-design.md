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
| Editing | `sos-studio` -> Prompt Guy -> Motion King (the user's rule: video = Prompt Guy); `talking-head-recut`, `embedded-captions`, `hyperframes` skills |
| Publishing | `sos-publish` via Composio, `tools/sos/yt_upload.py` |
| ManyChat | Porotta (the user's own app, follow gate always ON) |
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
- **Edit engines**: `prompt-guy` (the user's accounts; keeps his rule "video = Prompt Guy"), `hyperframes`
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
Prompt Guy; in public only the SELECT preset as a skill, not my details." Changes from v1:
- **Default chain = his real workflow** (mapped from prompt-guy + social-os files): daily cloud brief -> pick -> script
  (playbook + hookscore) -> he films or makes the voice by hand -> word clock (Scribe) -> preset storyboard STILLS (his OK)
  -> ONE render + proof -> cover (account's cover family) -> package (caption, keyword ask, Porotta DM spec) -> publish
  -> YouTube same/next day (`yt_slot`, his 10 Dec rule, was a TODO) + Threads/X/LinkedIn -> results after 24 h vs own
  median -> lessons into the preset's LESSONS + LESSONS.md.
- **5 versions + 24 h winner = optional `ab-test` workflow**, not the default (and only at 200+ followers).
- **Video step = Claude builds with a preset** (SELECT first) instead of "Prompt Guy prompt only"; that old rule stays
  for dashboard Studio prompt jobs.
- **Presets**: public registry ships `select` (new `sos-select` skill = engine + words + STT + neutral example, no SFX,
  no refs, no client scenes); his presets (SELECT full, dark/light/studio kit, Orbit, Paper Star) are added from a
  private presets file named in his git-ignored config.
- **Critic loop = first try + 2 fixes** (his explainer-kit rule), video judged on stills before the single render.
- **Each agent = a fresh small-context subagent** fed only by the job file (his credit audit: big chats and rework were
  the main waste).
- 21 agents, 10 workflows. Plan: `docs/plans/2026-12-20-agent-pipeline.md` (20 tasks, 11 phases).
