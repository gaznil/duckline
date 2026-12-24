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

**24 Dec 2026:** order changed: the first 3 test reels run the roles + 3 gates by hand in chat, then only the parts that proved needed get built. Topic research is in the private repo (`research/2026-12-24-*`).

**Next (after those reels):** build from Phase 0 (new chat, subagent-driven). Task 0.1 creates an unpublished IG container
and needs the owner's yes first. Task 1.1 Step 4 moves owner status files out of the public repo and also needs
his yes.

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

## Facts (Phase 0)
(empty until Phase 0 runs)

## Gotchas
- `tools.sos.deepdive` fails with WinError 2 when `ffmpeg`/`ffprobe` on PATH are shell shims that Python cannot run.
  Put the real FFmpeg `bin` folder first on PATH before running it. The owner's exact command is in his private
  notes.
- Tests use unittest: `python -m unittest discover -s tests -p "test_*.py" -v`. pytest is not installed.
