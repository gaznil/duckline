# Duckline: the pipeline

Agents do one job each, workflows chain them, and a job file carries the state, so a run can stop and resume.
The Python CLI only tracks job state; Claude does the work.

Start a job by calling Duckline: "Duckline, a reel about <topic>", "daily reel", or `/duckline`. The `sos-pipeline` skill
drives it. **Nothing runs by itself:** no session start, no schedule and no other skill starts it, and a plain "make a
reel about <topic>" does not either. Each call first does what is due (open steps, YouTube copies, results), then what
you asked for.

By hand, from the repo root (`python3` on macOS and Linux):
```
python -m tools.pipeline.cli new script-only --seed "topic=free PDF readers"
python -m tools.pipeline.cli list
```
This creates a real job and shows its next step; Claude still has to do the step. An open job is picked up the
next time you call Duckline, so remove a trial one with `python -m tools.pipeline.cli cancel <job id>`.

## Workflows
| Workflow | Steps | You do |
|---|---|---|
| `demo` | script, beat-sheet, package, release, send | say yes twice (script, release) |
| `script-only` | script | approve the script |
| `faceless-reel` (the default) | script, voice, align, storyboard, render, cover, package, release, send, results, learn, log | approve the script, record the voice, approve the stills, one yes to post |
| `daily-reel` | script, record, align, storyboard, render, cover, package, release, send, results, learn, log | the same, but you film yourself instead |
| `from-video` | hooks, align, storyboard, render, cover, package, release, send, results, learn, log | give the recording and its script, pick a hook, approve the stills, one yes to post |
| `make-video` | align, storyboard, render | give the recording and its script, approve the stills |

With manual posting, "send" hands you the video, caption and steps; you post it and answer "Posted?". The results
step is due 24 hours after posting, runs the next time you call Duckline after that, and reads numbers with the `sos-results` skill, which
needs a Composio connection and the dashboard's account list. Without them there are no numbers to compare. Claude may
also ask you to check caption timing, or to decide when a step used up its retries.

`daily-reel` needs an edit style with a `facecam` camera. The public one has none, so use `faceless-reel`.

## Glossary
- **stage**: one part of the whole system (research, strategy, create, publish, analytics; `engine/<stage>/`).
  The pipeline is the create and publish stages run as jobs.
- **skill**: a folder of instructions Claude loads (`.claude/skills/<name>/SKILL.md`), for example `sos-pipeline`.
- **agent**: one step with a contract in `agents.json` (what it reads and writes, its model, checks, critic, gate).
- **card**: the agent's instructions, `agents/<name>.md`.
- **workflow**: an ordered list of agents (`workflows/<name>.json`).
- **job**: one run of a workflow, saved in `<jobs_dir>/<id>/job.json` with its steps, data, rounds and approvals.
  `jobs_dir` is a setting; the default is `jobs/`.
- **maker / critic**: the subagent (a helper Claude) that does the work, and a separate one on a different model
  that judges it with PASS/FAIL lines. Code checks run first; the critic does not measure what code can.
- **round**: one try of an agent. After a failed round the next try gets the failures as feedback. When the rounds
  or the job's subagent budget run out, the best try is kept (`kept_best`) and you decide.
- **gate**: a step that stops for your yes (`approve`) or your notes (`reject`, which can go back to an earlier
  step with `--to`).
- **edit style** (in files: **preset**): the look of a video and the skill that builds it (`presets.json`). This is
  what you switch: "switch to <name>" changes one video. The public one is `select`. Your own can live in a private
  file named by the setting `presets_file`.
- **account_styles**: a setting that gives each account its edit style, as `{"<account id>": "<preset>"}`.
- **ask**: when it is not clear which edit style you mean, the command changes nothing and returns
  `{"ask": "style", ...}` with the choices. Claude asks you one question.
- **route**: how a target (like `instagram.reel`) is posted: `manual` (by hand), `composio` or `postiz`, set in
  `publish_route`. What each one costs and can do: [POSTING.md](POSTING.md).
  YouTube is never a route: with the setting `youtube_plan`, the video joins the upload queue of the dashboard's
  Posting Hub (its page for queuing posts to other platforms), and Duckline uploads it from there, in a session on your
  own computer ([youtube.md](youtube.md)).
- **release**: the last gate: one message with the video, cover, caption, DM keyword (the comment word that gets
  someone a message) and where it goes. One yes covers everything listed.
- **send**: the step after that yes. It writes down what went where (`sent`), so a repeat does not post twice.
- **word clock**: the time of every caption word in the voice recording, made by the `align` step.
- **due**: the check at the start of every Duckline call for jobs that can go on (`python -m tools.pipeline.cli list
  --due`). It never runs by itself.

## Kit contract
A **kit** is the folder of files an edit style renders from. It is the preset's `kit` folder (absolute, or from the
repo root), else `.claude/skills/<skill>/kit`. Before the storyboard step, `cli video-prep <job>` copies it into
the job's `video/` folder (without `.py`, `.cjs` and `__pycache__`), adds `assets/voice.wav`, and writes `.style`,
which records the style the copy was made for. A change of style replaces the folder.

Copy the layout of the public kit, `.claude/skills/sos-select/kit`.

| File | Rule |
|---|---|
| `index.html` | The video page, a HyperFrames composition with a fixed 1080x1920 root (do not size from the window, `vw` or `vh`). The root tag starts `<div id="root"` and has a `data-duration="..."` in double quotes, which the storyboard check overwrites. It plays `assets/voice.wav`. `?t=<seconds>` shows that moment, and it follows HyperFrames' `hf-seek` event. |
| `assets/scenes.js` | Written for each job: `window.SCENES = {strict JSON};` and nothing else (comments above it are fine). `duration` is the voice length in seconds. The pace check reads `shots[].a`, `shots[].cards[].at` and `.out` (seconds after the shot's `a`), and the first `s` of each of `phrases`. Something must change in the first 3 s, then at least every `max_frame_gap_s` seconds. |
| `stt.py` | Loaded by the `align` step from the kit. `transcribe(path, engine, scribe_model, whisper_model, language, script=None, duration=None)` and `from_text(text, duration)` (used when `stt` is `none`). Both return `{"engine", "words": [{"text", "start", "end"}], "segments": [{"start", "end", "words": <count>}]}`. |
| `stills.py` | Run by the storyboard step: `python <kit>/stills.py <job>/video <job>/stills --times 0.5,2,4`. It prints `{"contact": <sheet png>, "stills": [{"t", "png"}]}`. Stills are 1080x1920; the render is compared with them. |
| `cover.html` | The cover page, 1080x1920. |

`index.html` and `cover.html` also answer `?probe=1` with the list of text boxes described in
[specs/probe.md](specs/probe.md). If a kit cannot, set `"probe": false` on the preset: the box checks are then
skipped and the release message says so.

A preset entry needs `cameras` (`faceless`, `facecam`) and `skill` or `kit`. It can also set `probe`, `fps`
(default 30), `description` and `pipeline_ready`. While `pipeline_ready` is `false`, the style is never used: `new` asks for another one, or refuses
if none fits.
