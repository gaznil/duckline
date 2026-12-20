# Agent pipeline — status

**Where we are (20 Dec 2026):** design approved, then re-fitted the same day to the user's REAL workflow (plan v2: 21 agents, 10 workflows, 20 tasks in 11 phases). Nothing built yet.
- Design: `docs/plans/2026-12-20-agent-pipeline-design.md`
- Plan (the queue, v2, 20 tasks in 11 phases): `docs/plans/2026-12-20-agent-pipeline.md`
- Source: a reference reel showing a 7-agent workflow (research outliers -> strategy -> script -> record -> edit + 5 versions -> trial reels -> 24 h winner -> cross-post -> database). Transcript + frames were made with `python -m tools.sos.deepdive` (needs the real ffmpeg folder on PATH, see Gotchas).

**Next:** Phase 0 (Task 0): check the Composio proxy, trial reels and HyperFrames facts. Step 2 creates an unpublished container and needs the user's yes first. Then Phases 1-5 (code, build mode, no waiting).

## Decisions (user, 20 Dec 2026)
- Lives in this PUBLIC repo as a full pipeline that other people can install and use, and also mix-and-match (any subset or order of agents).
- First real test runs on a NEW Instagram account (the user picks the niche and handle in Task 17).
- Critic loop: pass at 8/10, max 3 rounds, then keep the best version. Code decides this, not the model.
- NOT a copy of the reference video: default chain = his own workflow (daily brief -> pick -> script -> film/voice -> preset stills -> ONE render -> cover -> package + DM -> publish -> YouTube/Threads/X/LinkedIn -> 24 h results -> lessons). 5-version A/B = optional `ab-test` workflow.
- Video step = Claude builds with a preset, SELECT first ("we use the SELECT preset from Prompt Guy"). The old "Prompt Guy prompt only" rule stays for dashboard Studio prompt jobs.
- PUBLIC repo = pipeline + ONE preset skill `sos-select` (engine + words + STT + neutral example). His details, other presets, SFX picks, refs and client scenes stay private (private presets file via git-ignored config).
- Critic = first try + 2 fixes (his explainer-kit rule); video critics look at storyboard stills before the single render.

## Facts (checked 20 Dec 2026)
- Instagram trial reels through the API: `trial_params` `{"graduation_strategy": "MANUAL"|"SS_PERFORMANCE"}` on a REELS container. With MANUAL, graduating the reel is done in the app.
- Eligibility: public account. A professional account needs 200+ followers, a personal one 1,000+. The new account therefore starts in `single` mode (one version per post).
- Risk: one Meta forum report says API trial reels posted as normal reels or stopped reaching non-followers. Test this on the first trial.
- Still to check (Task 0): Composio proxy pass-through, insights on trial reels, HyperFrames licence + install line.

## Gotchas
- `tools.sos.deepdive` fails with WinError 2 because `ffmpeg`/`ffprobe` in `~/bin` are shell shims that Python can't run. Put the WinGet ffmpeg `bin` folder first on PATH before running it (Git Bash: `export PATH="$(ls -d /c/Users/gazni/AppData/Local/Microsoft/WinGet/Packages/Gyan.FFmpeg_*/ffmpeg-*/bin | tail -1):$PATH"`).
- Tests use unittest (`python -m unittest discover -s tests -v`). pytest is not installed.
