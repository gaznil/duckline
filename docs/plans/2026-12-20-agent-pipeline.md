# Agent Pipeline Implementation Plan (v6: after the final check of v5)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task by task. Steps use checkbox (`- [ ]`) syntax.
> Every code block below is the complete file or the complete insertion; nothing is left to "fill in".

**Goal:** A mix-and-match agent pipeline in the public Social OS repo. It takes a reel from idea to a posted,
measured video:
- **The chain:** brief -> script -> film or voice -> word clock -> storyboard stills -> one render -> cover ->
  one release yes -> send -> results after 24 h -> lessons.
- **The owner stops it at exactly three gates:** script, stills and release.
- **Every judgment step** is measured by code first, then judged by a separate critic on a different model.
- **What ships publicly:** the pipeline plus one diverged video preset (`sos-select`), and a newcomer can try it
  in two minutes with no account.

**Architecture:**
- **Agents** are entries in `pipeline/agents.json` (reads, writes, edits, model, critic model, checks, rounds,
  gate, timer) with instruction cards in `pipeline/agents/<name>.md`.
- **Workflows** are ordered agent lists in `pipeline/workflows/<name>.json`.
- **A job** is `<jobs_dir>/<id>/job.json`: the single source of truth for state and file paths. Dashboard docs are
  referenced by id (`cli set`). Media never goes in git: the owner's `jobs_dir` is `$SOS_MEDIA_DIR/jobs`.
- **Control lives in stdlib Python** (`tools/pipeline/`): what runs next, measured checks, retry/keep-best, gates,
  timers, the send ledger. The CLI only tracks job state; Claude does the work.
- **The `sos-pipeline` skill** runs in the main Claude Code session, because the gates live in chat. Subagents
  can nest (up to 3 layers by default), but a gate inside one could not wait for the owner.
  - It starts one `sos-maker` subagent and, after the code checks pass, one `sos-critic` subagent per round.
    Custom subagents run in the background: the skill waits for each result notification.
  - Code steps (align, render, package, release, send, results, log) are CLI calls, never subagents.
- **YouTube has one owner, the Posting Hub.** The pipeline hands the fresh video to the Hub's plan; it never uploads.

**Tech Stack:** Python 3.11+ stdlib + `unittest` (no pip packages for the pipeline). Node 22+ with HyperFrames
(Apache-2.0) only for video. FFmpeg/ffprobe and Chrome/Edge are optional, used for measured video checks and
stills. ElevenLabs Scribe or faster-whisper is optional, for the word clock.

Design: `docs/plans/2026-12-20-agent-pipeline-design.md` (v3 and v4 sections at the end). Owner-only tasks (his
config values, private presets, dashboard wiring, new account, first reel): `private/pipeline/plan-private.md`.

## Global Constraints
- **Runs locally only.** The pipeline tick is `sos-inbox` at the start of a local session; the cloud run keeps only
  the morning brief (D1).
- **Nothing is sent before the release yes for that exact post.** `approve` stores `approved_by`, `approved_at`
  and `yes_text` before any send. A yes in chat counts as approved (`--by chat`).
- **No side effects inside a retriable round** (D3, E9):
  - `sos-maker` has no posting, DM or dashboard-write tools, `disallowedTools: mcp__*`, and a PreToolUse hook
    (`tools/pipeline/maker_guard.py`) that blocks uploads, job-state commands, shell network calls and edits to
    pipeline state;
  - `sos-critic` can only read;
  - sending happens only in the `send` step, which is model `code`, with a crash-safe ledger (E11).
- **At most 8 subagent calls per daily reel** (`max_subagent_calls`, enforced in code). A new round runs only if
  it AND the first pass of every later LLM step still fit (E6). LLM critics exist only for script, storyboard and
  cover.
- **One final render per video.** Critics judge storyboard stills before it; render is a code step, and its one
  re-render runs only after a fix matched to the failure (E16).
- **Environment problems are errors, never quality fails** (E10): a missing tool or file stops the step with a
  message naming it; the job does not advance and no round is spent.
- **Public repo hygiene (D14, E22):**
  - none of these: account names, handles, private preset names, region or language words of the owner's
    audience, drive or user paths, ids or keys;
  - `tests/test_public_leaks.py` enforces it;
  - the owner's details live in `private/`, and config points to them.
- **Zero spend:** free tiers and the Claude subscription only.
- **Python 3.11+ stdlib only; tests are `unittest`:** `python -m unittest discover -s tests -p "test_*.py" -v`.
  - Tests that need ffmpeg, node or Chrome skip themselves when the tool is missing.
  - Read files with `encoding="utf-8-sig"`.
  - CLI output is UTF-8 on every OS, and every error (bad arguments too) is one JSON line, exit 2.
- **Every new `sos-*` skill is listed once in `.claude-plugin/plugin.json`** (`tests/test_plugin.py`).
- **Short-form default is at most 45 s** (`max_video_seconds`). Never cut the owner's own script to fit; ask
  instead.
- **Comment-to-DM:** automations keep the follow gate on. Never automate likes, follows, mass comments or cold
  DMs. Official APIs only.

## What changed in v3 (review round 1: 3 critics, ~115 findings; decisions D1-D17 are in the owner's private review file)
- D1: local-only runs; the tick lives in `sos-inbox`; no cloud wake-ups.
- D2: job.json holds state and paths; dashboard docs are referenced by id; chat approval sets `approvedBy:"chat"`.
- D3: send is its own code step after the release gate, with an idempotent ledger; the maker/critic subagents
  have restricted tool lists.
- D4: three gates (script, stills, release). The release message has a fixed format and ONE question.
- D5: measured checks before any critic. Critics answer PASS/FAIL lines with pairwise verdicts. A tie goes to the
  newer round. The critic uses a different model.
- D6/D7: the subagent budget is in code (daily-reel first pass = 6 of 8); render is code with one re-render.
- D8/D9: daily-reel seeds from the brief; goal and keyword are decided in the script.
- D10: `yt_slot` uses the release-yes time, with displace-to-end, one fresh video per day, and refusal of naive times.
- D11: word-level STT (Scribe pinned, or whisper), aligned to the approved script. An elevenlabs failure stops the
  run. Translated captions run in phrase mode. Inbox originals are checked.
- D12: every state-machine bug from review 1 is fixed and tested.
- D13: A/B trial reels, improve-system and a facecam preset are deferred, with triggers and known fixes.
- D14: getting-started work: README, `doctor`, `demo`, CONFIG.md with validation, CI, a leak test and scrub,
  CONTRIBUTING, a glossary, and a neutral CLAUDE.md.
- D15: public `sos-select` diverges from the private kit (own colours, box, motion numbers, fonts; no sfx; faceless).
- D16: Phase 0 fact checks before building the send and video paths.
- D17: AI disclosure, `post_captions`, a light hooks step for from-video, resume mode, a one-line "where we are".

## What changed in v4 (review round 2; decisions E1-E26 are in the owner's private review file)
- E1: a round with failed checks records without a critic and costs only the maker call.
- E2: ONE probe schema (`pipeline/specs/probe.md`) for stills and cover; presets may set `probe: false`.
- E3: the public kit's caption sits at ~1060 px and cards at y 300-950, inside the safe box; a Chrome test proves it.
- E4: Scribe words become speech segments; translated captions are timed by spoken-word share;
  `speech_language` (spoken) is separate from `language` (captions).
- E5: YouTube belongs to the Posting Hub: the pipeline adds a `youtube.hub` hand-off, never uploads; retry
  re-slots after an upload limit; YouTube is refused as a pipeline target.
- E6: the call budget reserves the first pass of every later LLM step; owner rejects raise the budget.
- E7: `record` reads checks only from the file `check` wrote, and refuses a changed output.
- E8: pace comes from `scenes.js`, duration from the voice; never from the maker's own numbers.
- E9: the maker is fenced by `disallowedTools` and a PreToolUse guard hook (tested).
- E10: one shared tool finder (`tools/pipeline/env.py`); config `chrome_bin` / `ffmpeg_dir`; missing tools are errors.
- E11: the ledger marks `sending` before each platform call; a crash leaves `verify` items, never blind resends.
- E12: approvals edit only the card's own keys; no rewind once anything is posted or the job is done; `--from-job`
  drops run keys.
- E13: `cli set` stores dashboard ids; the manual route asks "Posted?" and records the real media id.
- E14: a caption change at release is an edit + package re-check, never a rewind.
- E15: a lead post with a DM tool needs its DM message at the script gate.
- E16: the render path is complete: voice extracted to the video folder, static root duration, mute = a failed
  check, `max_freeze_s >= max_frame_gap_s`, re-render only after a matched fix.
- E17: stills use absolute paths, a file check per shot, a padded grid and a virtual-time budget.
- E18: recording v1 = one clean continuous take with the chosen hook.
- E19: media never in git (`$SOS_MEDIA_DIR/jobs`; config paths expand environment variables).
- E20: the demo runs in a temp folder and is repeatable; demo jobs never feed the originality corpus.
- E21: `sos-inbox` without a dashboard reads `LESSONS.md` and runs only the pipeline tick.
- E22: the leak test also catches the owner's region and language words; the scrub list covers every hit.
- E23: YouTube re-auth: Claude runs `auth`; the owner only clicks Allow.
- E24: cut as waste: `repurpose`/`adapt`, `ideas`/research/pick/outliers, `must_be_true`/`rewind_to`, `status_file`,
  the score rename; CI is 2 jobs. Their ideas are short specs under "Later".
- E25: the from-video hooks check reads the job's script.
- E26: smaller fixes: critic inputs, single best past winner for `vs_top`, detector skipped under 40 words,
  release slot from the plan, YouTube reschedule keeps the status fields, JSON errors everywhere, the `--add`
  shape, published time per target, README plugin lines, glossary, `stt: auto` fallback, "(if installed)" skills,
  config validation.

## What changed in v5 (review round 3; decisions F1-F8 are in the owner's private review file)
- F1: a preset that is not `pipeline_ready` is refused by `new`/`validate`; `video-prep` uses the preset's own
  `kit` (else the skill's kit); `pipeline/README.md` states the kit contract. The owner ports his own kit before
  his looks are used; until then the public `select` runs, and the first real reel is `faceless-reel`.
- F2: the demo runs on pure defaults (`config.default_config`), never the owner's config; a `demo` post is always
  one manual `instagram.reel` with no Hub item and no DM.
- F3: the Hub item waits until the IG reel is posted with its media id and is named `ig-<id>`; `cli sent-ids`
  lets `sos-inbox` 1b3 skip reels the pipeline posted; the posts doc is `approved` only on the composio route.
- F4: the maker guard also blocks `cli yt-slot`, YouTube plan files and `results.jsonl`.
- F5: the default `daily_workflow` is `faceless-reel`; a workflow with `record` needs a preset with `facecam`.
- F6: "boxes not measured" comes from the preset's `probe`, not from a data key.
- F7: `add_fresh` / `cli yt-slot` are idempotent per job.
- F8: a displaced repost that is already on YouTube gets a `yt_upload reschedule` command in the `yt-slot` output.

## What changed in v6 (final check of v5; decisions G1-G4 are in the owner's private review file)
- G1: the YouTube slot counts from the later of the release yes and now, so a reel posted by hand hours later never
  gets a past publish time; the release line says the slot moves if Instagram is posted after it.
- G2: a cloud-safe double-post guard: at the release yes the posts doc gets `source: "pipeline"` and a caption hash;
  `sos-inbox` 1b3 skips a new IG reel that matches one (`cli dup-check`), cloud or local. `sent-ids` stays the
  local check.
- G3: the package check skips the DM-spec rule for the demo (a demo never has a DM).
- G4: `youtube_plan` must be a file whose name ends in `PLAN.json`, the ending the maker guard protects.

## File map
| File | Responsibility | Task |
|---|---|---|
| `tests/test_public_leaks.py` | fails on owner words, region words, drive/user paths, keys in tracked files | 1.1 |
| `.github/workflows/test.yml` | CI: ubuntu + Python 3.11, windows + Python 3.13 | 1.2 |
| `tools/pipeline/config.py`, `pipeline/CONFIG.md`, `pipeline.config.example.json` | config defaults, validation, docs | 1.3 |
| `tools/pipeline/env.py`, `tools/pipeline/doctor.py` | one tool finder (Chrome, ffmpeg, npx); installed / missing | 1.4 |
| `tools/sos/yt_upload.py`, `tests/test_deepdive.py`, `tools/sos/results.py`, `.gitignore` | env vars, reschedule, ffmpeg skip | 1.5 |
| `tools/pipeline/workflow.py` | registry/workflow loading, validation, subagent call counting | 2.1 |
| `tools/pipeline/job.py` | the state machine: next/record/approve/reject/set/fail/cancel, atomic save + lock | 2.2 |
| `tools/pipeline/presets.py`, `pipeline/presets.json` | public + private presets, camera check | 2.3 |
| `tools/pipeline/cli.py` | JSON CLI over job.py (core commands) | 2.4 |
| `pipeline/specs/{instagram,probe}.md`, `tools/pipeline/checks.py`, `tools/pipeline/video.py` | measured checks + the video folder | 3.1 |
| `tools/pipeline/align.py` | script-to-STT word alignment, phrase spreading | 3.2 |
| `tools/pipeline/post.py` | post builder, release message, send plan, ledger, Hub item | 3.3 |
| `tools/pipeline/yt_slot.py` | YouTube slot rule, `--add` shape, retry slot | 3.4 |
| `tools/pipeline/health.py` | agent health, log lines, the best past winner | 3.5 |
| `pipeline/agents.json`, `pipeline/agents/*.md`, `pipeline/workflows/*.json`, `.claude/agents/sos-{maker,critic}.md`, `tools/pipeline/maker_guard.py` | agents, cards, workflows, subagents + guard | 4.1 |
| `tools/pipeline/cli.py` (insertions) | check, video-prep, align, package, release, send-plan, sent, yt-slot, health, winners, log | 4.2 |
| `.claude/skills/sos-select/**` | public diverged preset + stt.py + words.py + stills.py + probe + cover | 5.1-5.2 |
| `.claude/skills/sos-pipeline/SKILL.md`, `sos-inbox` step 0 + tick + Hub skip | orchestrator | 6.1 |
| `README.md`, `CONTRIBUTING.md`, `pipeline/README.md`, `pipeline/examples/demo-job/*`, `cli demo`, `CLAUDE.md` | getting started | 7.1-7.3 |

## Subagent calls per workflow (first pass; `tools.pipeline.workflow.first_pass_calls`)
One call per LLM maker round, plus one when the agent has a critic. Code, human and inline steps cost 0. Every
workflow is capped at `max_subagent_calls` = 8 in code. A round whose checks fail costs 1 (the critic is skipped);
a round the critic fails costs 2. A new round runs only while `calls + this round + the first pass of every later
LLM step <= max_calls`; otherwise the agent ends as `kept_best`. An owner reject raises `max_calls` by the cost of
the steps it re-runs.

| Workflow | Steps | LLM steps (maker+critic) | First-pass calls |
|---|---|---|---|
| daily-reel | script, record, align, storyboard, render, cover, package, release, send, results, learn, log | script 2, storyboard 2, cover 2 | 6 |
| faceless-reel | script, voice, align, storyboard, render, cover, package, release, send, results, learn, log | script 2, storyboard 2, cover 2 | 6 |
| from-video | hooks, align, storyboard, render, cover, package, release, send, results, learn, log | hooks 1, storyboard 2, cover 2 | 5 |
| make-video | align, storyboard, render | storyboard 2 | 2 |
| script-only | script | script 2 | 2 |
| demo | script, beat-sheet, package, release, send | script 2, beat-sheet 1 | 3 |

Daily reel with one critic retry on the script: 2 + 2 + 4 (storyboard + cover reserved) = 8, so the retry runs; a
second failed critic round would need 10 and ends as `kept_best` (tested on the real workflow, Task 4.1).

---

## Phase 0: fact checks (D16). Nothing is built on an unproven fact.
Write every answer the same day. Public-safe facts go under "Facts (Phase 0)" in `docs/status/pipeline.md`.
Anything with an id, handle or account goes in `private/pipeline/facts.md`. Steps marked **[owner yes]** create
something on a real account and need the owner's yes in chat first.

### Task 0.1: Instagram local file -> Reels container through Composio file staging **[owner yes]**
- [ ] Step 1: In Claude Code, `COMPOSIO_SEARCH_TOOLS` with "instagram create reels media container from a local
  video file". Note the tool slug and whether it takes a staged file (Composio file upload) or only a public
  `video_url`.
- [ ] Step 2 **[owner yes]**: Create ONE container (`media_type: "REELS"`, the staged 5 s test MP4 made with
  `ffmpeg -f lavfi -i testsrc=size=1080x1920:rate=30:d=5 -f lavfi -i sine=d=5 -shortest -c:v libx264 -pix_fmt yuv420p test.mp4`,
  caption "test, not published") on the owner's test account. **Never call the publish tool.** Poll the container
  `status_code` until `FINISHED` or `ERROR` (once per minute, at most 5 minutes). The container expires unpublished
  after 24 h.
- [ ] Step 3: Write in `docs/status/pipeline.md` Facts: "Local MP4 -> IG container via Composio staging: works /
  fails (<error>)". If it fails, the route for `instagram.reel` is `manual` (phone post), and the send card hands
  off the file.

### Task 0.2: ElevenLabs word clock and forced alignment
- [ ] Step 1: `python -c "import os; print(bool(os.environ.get('ELEVENLABS_API_KEY')))"` (the key lives in a
  git-ignored `.env` or the shell profile; never print it).
- [ ] Step 2: `curl -s -H "xi-api-key: $ELEVENLABS_API_KEY" https://api.elevenlabs.io/v1/user/subscription`. Note
  the tier, character/minute limits and reset date (numbers only).
- [ ] Step 3: Read the Speech-to-Text API reference
  (https://elevenlabs.io/docs/api-reference/speech-to-text/convert). Confirm:
  - the current Scribe `model_id` (pin it in config `scribe_model`, default `scribe_v2`);
  - `timestamps_granularity: "word"` and the `language_code` request field (config `speech_language`; null =
    auto-detect);
  - that the response holds words only (no segments), so `stt.segments_from_words` builds them (E4);
  - the price per audio hour on the free tier.
- [ ] Step 4: Read the forced-alignment reference (https://elevenlabs.io/docs/api-reference/forced-alignment). Note
  its price and whether it is free-tier. Decision rule: use it only if free; otherwise `tools/pipeline/align.py`
  (difflib) aligns STT words to the script.
- [ ] Step 5: Write the answers in Facts.

### Task 0.3: The owner's DM tool needs the live media id
- [ ] Step 1: Load the schema of the DM tool named in the owner's config `dm_route` (owner-specific steps:
  `private/pipeline/plan-private.md` section "DM tool check"). Answer: does creating a comment-to-DM automation
  need the published media id?
- [ ] Step 2: Write in Facts: "DM automation is created after publish (needs media id): yes/no". Task 6.1's send
  section already assumes "after publish"; change it only if the answer is no.

### Task 0.4: HyperFrames licence, install, render and stills route
- [ ] Step 1: `npm view hyperframes license version` -> expect `Apache-2.0`. Then `npx hyperframes --version` and
  `npx hyperframes doctor` (Node 22+ and FFmpeg found).
- [ ] Step 2 (after Task 5.2): copy the kit to a test folder and render it, with absolute paths:
  `python -c "import shutil; shutil.copytree('.claude/skills/sos-select/kit', 'kit-test', ignore=shutil.ignore_patterns('*.py', '*.cjs'))"`,
  copy `kit-test/assets/example-scenes.js` to `kit-test/assets/scenes.js`, then
  `npx hyperframes lint "$PWD/kit-test"` and `npx hyperframes render "$PWD/kit-test" --output "$PWD/kit-test.mp4"`, then
  `ffprobe -v error -show_entries stream=width,height,r_frame_rate -of csv=p=0 kit-test.mp4` -> `1080,1920,30/1`.
  Confirm HyperFrames reads the root's static `data-duration` (9) and plays `assets/voice.wav` from the audio clip
  attributes when present.
- [ ] Step 3: `python .claude/skills/sos-select/kit/stills.py "$PWD/kit-test" "$PWD/stills-test" --times 0.5,4,7 --chrome "<path doctor printed>"`.
  Expect `stills-test/contact.png` (3 tiles, labelled). This is the stills route: HyperFrames' own snapshot skips
  VP9-alpha layers.
- [ ] Step 4: Write the versions and results in Facts. Delete `kit-test*` and `stills-test`.

### Task 0.5: Publish route per post type
- [ ] Step 1: For each target, run `COMPOSIO_SEARCH_TOOLS` ("<platform> publish video") and note the slug or "none":
  `instagram.reel`, `instagram.story`, `threads.video`, `linkedin.video`, `x.video`.
- [ ] Step 2: Write a Facts table: target | free official route | config value (`composio` or `manual`).
  X stays `manual` (no free API tier for new developers). YouTube is not in the table: the Posting Hub owns it (E5).

### Task 0.6: AI disclosure and subagent fences
- [ ] Step 1: Instagram `is_ai_generated` on the container is already verified (D17); note it.
- [ ] Step 2: Read https://developers.google.com/youtube/v3/docs/videos. Is `status.containsSyntheticMedia`
  writable on `videos.insert`/`videos.update`? Write yes/no in Facts. Task 1.5's `yt_upload.py` sends it from the
  plan item's `is_ai_generated`; if the answer is no, remove that one line and the release message says "set the
  AI label in YouTube Studio".
- [ ] Step 3: Read the Claude Code subagent docs (https://docs.claude.com/en/docs/claude-code/sub-agents) and hooks docs
  (https://docs.claude.com/en/docs/claude-code/hooks). Confirm: subagent frontmatter accepts `disallowedTools` (with an
  `mcp__*` pattern) and `hooks:` (PreToolUse, exit code 2 blocks the call); `$CLAUDE_PROJECT_DIR` is set for hook
  commands; which shell runs hook commands on Windows. Write the answers in Facts. If a field is not supported,
  the guard test in Task 4.1 still runs `maker_guard.py` directly, and the maker card's "Never" line stays the
  only fence for that field: note it in Facts.
- [ ] Step 4: In the next scheduled cloud run, confirm `python -m tools.pipeline.cli dup-check --help` works (cloud
  runs already call `python -m tools.sos.cli`). Write the result in Facts; if only `python3` exists, put that name in
  the cloud task prompt. The inline hash fallback in the sos-pipeline Send section covers a run without Python.

---

## Phase 1: public foundation (D14, E22)

### Task 1.1: Leak test, then scrub the public files
**Files:** Create `tests/test_public_leaks.py`. Modify the files the test lists (table below). Move owner-only files
to `private/`.

**Interfaces:**
- `hits(rel: str, text: str) -> list[str]`: offending lines, formatted `path:line: text`.
- `tracked() -> list[str]`: `git ls-files` minus `private/`, `.git`, caches. Falls back to a directory walk
  outside git.
- `vendored(rel) -> bool`: third-party packs (`ig-`, `yt-`, `x-`, `linkedin-`, `last30days`, `.claude/lib`,
  `.claude/references`) are checked for owner words only. Their generic key and home-folder examples are fine.
- The owner-word pattern is case-insensitive and includes the owner's audience region and language words (E22).
  The time-zone short name is a separate case-sensitive pattern. The path pattern is case-sensitive with a
  lookbehind, so `https://` does not match. Only 4 exact public-identity lines are allowed (repo URL, marketplace
  line, plugin author, LICENSE copyright).
- A line holding the marker `leak-ok:` followed by a reason is skipped. Use it only where a word is generic (for
  example one language name in a list of greeting languages), never for an account detail.

- [ ] Step 1: Write the test.
`tests/test_public_leaks.py`:
```python
"""The public repo must not name the owner's accounts, paths or keys (D14).
Patterns are built from parts so this file does not match itself."""
import re, subprocess, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORDS = re.compile("|".join([
    "vakka" + "chan", "skill" + "merce", "gz" + "nl", "gaz" + "ni", "prompt" + "-guy",
    "ig-ai" + "-", "yt-ai" + "-", "re" + "f4", "poro" + "tta",
    "mala" + "yalam", r"\bml" + r"en\b", r"\bin" + r"dia\b", "kol" + "kata"]), re.I)
CASED = re.compile(r"\bI" + r"ST\b")             # the owner's time zone short name (case-sensitive)
ALLOW_MARK = "leak" + "-ok"                       # a line ending in a `# leak-ok: <why>` comment is skipped
PATHS = re.compile(r"(?<![A-Za-z])[A-Z]:[\\/]|Users[\\/]|api" + r"_key=")
VENDORED = ("ig-", "yt-", "x-", "linkedin-", "last30days")   # third-party packs: owner words only
SKIP_DIRS = {".git", "private", "node_modules", "__pycache__", ".playwright-mcp"}
ALLOW = [  # exact lines that may name the owner's public GitHub login
    re.compile(r"github\.com/gaz" + r"nil/social-os"),
    re.compile(r"gaz" + r"nil/social-os"),
    re.compile(r"\"name\":\s*\"Gaz" + r"nil\""),
    re.compile(r"Copyright \(c\) 2026 Gaz" + r"nil"),
]


def tracked():
    out = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    files = out.stdout.splitlines() if out.returncode == 0 else [
        str(p.relative_to(ROOT)) for p in ROOT.rglob("*") if p.is_file()]
    return [f for f in files if not SKIP_DIRS & set(Path(f).parts)]


def vendored(rel):
    parts = Path(rel).parts
    if len(parts) > 2 and parts[0] == ".claude" and parts[1] == "skills":
        return parts[2].startswith(VENDORED)
    return parts[:2] in ((".claude", "lib"), (".claude", "references"))


def hits(rel, text):
    out = []
    for n, line in enumerate(text.splitlines(), 1):
        if ALLOW_MARK + ":" in line:
            continue
        clean = line
        for a in ALLOW:
            clean = a.sub("", clean)
        if WORDS.search(clean) or CASED.search(clean) or (not vendored(rel) and PATHS.search(clean)):
            out.append(f"{rel}:{n}: {line.strip()[:120]}")
    return out


class PublicLeaks(unittest.TestCase):
    def test_patterns_catch_known_leaks(self):
        self.assertTrue(hits("a.md", "C:" + "\\Data\\x"))
        self.assertTrue(hits("a.md", "ig-ai" + "-tools"))
        for word in ("Mala" + "yalam captions", "the ml" + "en text", "In" + "dia date", "Asia/Kol" + "kata",
                     "6 pm I" + "ST"):
            self.assertTrue(hits("a.md", word), word)
        self.assertFalse(hits("a.md", "the list is mlenient, indiana, Istanbul"))
        self.assertFalse(hits("a.py", "OFFSET = 5.5  # " + "leak" + "-ok: owner default, see docstring"))
        self.assertFalse(hits("a.md", "see https://example.com and github.com/gaz" + "nil/social-os"))
        self.assertFalse(hits(".claude/skills/ig-reel/x.md", "API_KEY=" + "x in Us" + "ers/"))

    def test_no_leaks_in_tracked_files(self):
        found = []
        for rel in tracked():
            p = ROOT / rel
            try:
                data = p.read_bytes()
            except OSError:
                continue
            if b"\0" in data[:4096]:
                continue                       # binary (icons, images)
            found += hits(rel, data.decode("utf-8", "replace"))
        self.assertEqual(found, [], "\n" + "\n".join(found[:60]))


if __name__ == "__main__":
    unittest.main()
```
- [ ] Step 2: Run `python -m unittest tests.test_public_leaks -v`. Expected: `test_patterns_catch_known_leaks`
  passes. `test_no_leaks_in_tracked_files` FAILS and lists about 206 lines in 37 files (measured on commit
  `8f6455b`; this plan file and its design and status files are already clean).
- [ ] Step 3: Fix every listed line with this substitution table (the same rule for every file; do not quote the
  old text anywhere public):

| Found | Replace with |
|---|---|
| a Windows user path to the secrets folder | `$SOS_HOME` (default `~/.social-os`) |
| a drive path to the media folder | `$SOS_MEDIA_DIR` |
| the agent-reach executable path | `$AGENT_REACH_BIN` (falls back to `agent-reach` on PATH) |
| a real account id used as an example | `ig-example` / `yt-example` |
| the owner's DM app by name | "the DM tool (config `dm_route`)" |
| the owner's prompt/video repo or reel names | "the owner's private notes" |
| a private preset or reference name | `<private presets>` |
| a region, country, city, language pair or local time-zone name/label in a skill or doc | "the account's audience profile (`private/accounts/<id>/profile.md`: region, languages, time zone)"; a date/time label -> "the account's local date/time" |
| the bilingual script field name in docs and skills | "the second-language script field (see `private/`)" |
| a fixed time-zone constant in code | read `settings/main.timezone` (the owner's data already holds it), fallback `"UTC"` |
| a test fixture with a drive path (`tests/test_preflight.py`) | `"videos/a.mp4"` |

The `relatabilityScore` field keeps its name (E24); only the region words around it change.

Files to fix in place (line numbers as of commit `8f6455b`; re-run the test to confirm):

| File | Lines |
|---|---|
| `LESSONS.md` | 30-32, 47, 105 |
| `RULES.md` | 36, 46, 47, 83; line 42 (safe zone) becomes "Safe zone: `pipeline/specs/instagram.md`" |
| `SKILLS.md` | 18, 52, 54, 57, 59 |
| `.claude/skills/sos-account/SKILL.md` | 9 |
| `.claude/skills/sos-create/SKILL.md` | 14, 17 |
| `.claude/skills/sos-inbox/SKILL.md` | 9, 13 (account id in the example request) |
| `.claude/skills/sos-learn/SKILL.md` | 11, 15 |
| `.claude/skills/sos-radar/SKILL.md` | 15, 21, 31 |
| `.claude/skills/sos-research/SKILL.md` | 3, 27, 30, 34, 51, 56 |
| `.claude/skills/sos-results/SKILL.md` | 19 (-> "the account's local date") |
| `.claude/skills/sos-schedules/SKILL.md` | 8 |
| `.claude/skills/sos-studio/SKILL.md` | 12, 13, 18, 23 |
| `dashboard/README.md` | 15, 18, 23 |
| `dashboard/index.html` | all 34 hits: the demo seed data becomes neutral (English, no region); the fixed time-zone constant reads `settings/main.timezone` with `"UTC"` fallback; every time label shows the zone from `Intl.DateTimeFormat(undefined, {timeZone: TZ, timeZoneName: "short"})`; the greeting-language list line gets `// leak-ok: one of many greeting languages`. The live artifact is republished only with the owner's yes (the dashboard skill's normal publish). |
| `docs/DATA.md` | 6, 10, 11, 13, 15, 23 |
| `docs/WISHLIST.md` | 12, 16 |
| `docs/skill-audit.md` | 13, 23, 27, 33 |
| `docs/plans/2026-10-30-phase-1-foundation.md`, `2026-10-31-phase-3-video-studio.md`, `2026-11-08-v2-social-partner.md`, `2026-11-21-v26-requests.md`, `2026-11-23-growth-upgrade.md` | all hits |
| `docs/status/research.md` | 6, 8, 15 |
| `engine/create/README.md` | 11, 13 |
| `engine/research/README.md` | 12 |
| `platforms/instagram/README.md` | 16 |
| `tools/sos/yt_upload.py` | replaced whole in Task 1.5 (run 1.5 Step 3 now, before Step 5 here) |
| `tools/sos/yt_channel.py` | 7 |
| `tools/sos/results.py`, `tests/test_results.py`, `tests/test_queue.py` | the zone-name constant is renamed `LOCAL_OFFSET` (same value; the owner default, "a `timezone` config read is a later change" in the docstring); test comments say "local" |
| `tests/test_preflight.py` | 90 |

  - Git history is NOT rewritten (decided in D14). Old commits keep the old text; the leak test guards everything
    from now on.
- [ ] Step 4 **[owner yes: removes public files]**:
  - Move `docs/status/accounts.md`, `docs/status/content.md` and `docs/status/history.md` to `private/status/`.
    `docs/status/pipeline.md` stays public (the plan author keeps it clean).
  - Move these sections of `CLAUDE.md` to `private/CLAUDE.md`:
    - "2. STATUS" (the tree, "Where we are", "Next", "Agent pipeline");
    - "3. WHERE THINGS LIVE";
    - from "4. RULES": the build-mode, chat-done, posting-via-API (secrets path), covers and DM-automation lines;
    - "5. GOTCHAS": the agent-reach line;
    - "6. QUEUE" (including the finds pointer).
  - Then replace `CLAUDE.md` with the neutral file from Task 7.3. In `private/`: `git add` + commit there.
- [ ] Step 5: `python -m unittest tests.test_public_leaks -v`. Expected: 2 tests OK. Then run the full suite.
- [ ] Step 6: Commit: `git add -A && git commit -m "Leak test + scrub owner details from public files (D14, E22)"`.

### Task 1.2: CI
**Files:** Create `.github/workflows/test.yml`.
- [ ] Step 1: Write it (2 jobs, E24).
`.github/workflows/test.yml`:
```yaml
name: test
on: [push, pull_request]
jobs:
  test:
    strategy:
      fail-fast: false
      matrix:
        include:                    # 2 jobs: oldest supported Python on Linux, newest on Windows (E24)
          - {os: ubuntu-latest, python: "3.11"}
          - {os: windows-latest, python: "3.13"}
    runs-on: ${{ matrix.os }}
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: ${{ matrix.python }}
      - uses: actions/setup-node@v4
        with:
          node-version: 22
      - name: ffmpeg (ubuntu only; Windows runs the ffmpeg tests as skipped)
        if: runner.os == 'Linux'
        run: sudo apt-get update && sudo apt-get install -y ffmpeg
      - name: tzdata (Windows has no IANA zone files)
        run: python -m pip install tzdata
      - name: unit tests
        run: python -m unittest discover -s tests -p "test_*.py" -v
```
- [ ] Step 2: Validate locally that the run command works: `python -m unittest discover -s tests -p "test_*.py"`.
  It must pass, or skip only the ffmpeg/node/Chrome tests.
- [ ] Step 3: Commit `"CI: ubuntu 3.11 + windows 3.13"`. Pushing (which runs CI) is a normal push of this public
  repo, done with the rest of the phase.

### Task 1.3: Config with validation and CONFIG.md
**Files:** Create `tools/pipeline/__init__.py` (empty), `tools/pipeline/config.py`, `pipeline/CONFIG.md`,
`pipeline.config.example.json`, `tests/test_pipeline_config.py`. Add to `.gitignore`: `pipeline.config.json`,
`jobs/`, `*.lock`.

**Interfaces:**
- `DEFAULTS: dict`: every key with its default; also the list of allowed keys.
- `ROUTES = ("manual", "composio")` (YouTube is never a route, E5), `STT = ("auto", "elevenlabs", "whisper",
  "none")`, `CAPTION_MODES = ("spoken", "translated")`, `PATH_KEYS`, `OBJECT_KEYS = ("youtube_slot", "defaults")`
  (merged key by key with the defaults, never replaced).
- `class ConfigError(ValueError)`.
- `parse_tz(name) -> tzinfo`: IANA name, `"UTC"`, or a fixed `"+05:30"` offset. ConfigError if unknown.
- `validate(cfg) -> list[str]` (problems; empty = ok). Besides unknown keys and enum values it checks number
  types, `timezone` is text, `targets` is a non-empty list (no `youtube.*`), `daily_workflow` is a name or a
  per-account object, `youtube_slot` times are `HH:MM`, `max_freeze_s >= max_frame_gap_s`, and a set
  `youtube_plan` has a file name ending in `PLAN.json` (G4: the maker guard protects that ending).
- `route_for(cfg, target) -> str`: lookup order is exact target, then platform, then `"*"`, then `manual`.
- `workflow_for(cfg, account) -> str`: `daily_workflow` as a name, or per account with a `"*"` fallback. The
  default is `faceless-reel` (F5: the public preset is faceless).
- `default_config(root, **override) -> dict` (F2): the defaults plus overrides, paths resolved, no file read
  (the demo's config).
- `load_config(root, path=None) -> dict`:
  - read order: `path`, else `$PIPELINE_CONFIG`, else `<root>/pipeline.config.json`, else defaults;
  - reads utf-8-sig;
  - resolves `PATH_KEYS` against `root`, with environment variables and `~` expanded (an unset variable is an
    error, E19);
  - raises ConfigError listing every problem.
- [ ] Step 1: Write the test.
`tests/test_pipeline_config.py`:
```python
import json
import os
import re
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

from tools.pipeline import config as C

ROOT = Path(__file__).resolve().parent.parent


class ConfigTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        os.environ.pop("PIPELINE_CONFIG", None)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, obj, bom=False):
        text = json.dumps(obj)
        (self.root / "pipeline.config.json").write_text(("\ufeff" if bom else "") + text, encoding="utf-8")

    def test_fresh_clone_needs_no_config(self):
        cfg = C.load_config(self.root)
        self.assertEqual(cfg["publish_route"], "manual")
        self.assertEqual(Path(cfg["jobs_dir"]), self.root / "jobs")
        self.assertEqual(cfg["defaults"], {"preset": "select", "camera": "faceless"})

    def test_unknown_key_rejected(self):
        self.write({"jobs_dri": "x"})
        with self.assertRaises(C.ConfigError) as e:
            C.load_config(self.root)
        self.assertIn("unknown config key 'jobs_dri'", str(e.exception))

    def test_enums(self):
        self.write({"stt": "google", "publish_route": "api", "caption_mode": "both"})
        with self.assertRaises(C.ConfigError) as e:
            C.load_config(self.root)
        msg = str(e.exception)
        for bad in ("stt 'google'", "publish_route 'api'", "caption_mode 'both'"):
            self.assertIn(bad, msg)

    def test_per_type_routes(self):
        self.write({"publish_route": {"instagram.reel": "composio", "*": "manual"}})
        cfg = C.load_config(self.root)
        self.assertEqual(C.route_for(cfg, "instagram.reel"), "composio")
        self.assertEqual(C.route_for(cfg, "instagram.story"), "manual")

    def test_no_direct_route_youtube_goes_through_the_hub(self):                      # E5
        self.write({"publish_route": {"youtube.short": "direct"}})
        with self.assertRaises(C.ConfigError):
            C.load_config(self.root)
        self.write({"targets": ["instagram.reel", "youtube.short"]})
        with self.assertRaisesRegex(C.ConfigError, "Posting Hub"):
            C.load_config(self.root)

    def test_paths_expand_environment_variables(self):                              # E19
        self.write({"jobs_dir": "$SOS_TEST_MEDIA/jobs"})
        os.environ["SOS_TEST_MEDIA"] = str(self.root / "media")
        try:
            self.assertEqual(Path(C.load_config(self.root)["jobs_dir"]), self.root / "media" / "jobs")
        finally:
            os.environ.pop("SOS_TEST_MEDIA")
        with self.assertRaisesRegex(C.ConfigError, "not set"):
            C.load_config(self.root)

    def test_objects_merge_and_types_are_checked(self):                               # E26
        self.write({"defaults": {"account": "ig-example"}, "youtube_slot": {"time": "19:30"}})
        cfg = C.load_config(self.root)
        self.assertEqual(cfg["defaults"], {"preset": "select", "camera": "faceless", "account": "ig-example"})
        self.assertEqual(cfg["youtube_slot"], {"cutoff": "16:00", "time": "19:30"})
        self.write({"timezone": 5, "targets": "instagram.reel", "youtube_slot": {"cutoff": "25:00"},
                    "max_freeze_s": 1.0})
        with self.assertRaises(C.ConfigError) as e:
            C.load_config(self.root)
        for bad in ("timezone must be text", "targets must be", "youtube_slot.cutoff", "max_freeze_s must be"):
            self.assertIn(bad, str(e.exception))

    def test_daily_workflow_per_account(self):                                        # E26
        cfg = {**C.DEFAULTS, "daily_workflow": {"ig-example": "faceless-reel", "*": "daily-reel"}}
        self.assertEqual(C.workflow_for(cfg, "ig-example"), "faceless-reel")
        self.assertEqual(C.workflow_for(cfg, "other"), "daily-reel")
        self.assertEqual(C.workflow_for(C.DEFAULTS), "faceless-reel")         # F5: the public preset is faceless

    def test_default_config_ignores_the_owner_file(self):                 # F2: what the demo runs on
        with tempfile.TemporaryDirectory() as d:
            own = Path(d) / "owner.json"
            own.write_text(json.dumps({"dm_route": "dm-tool", "youtube_plan": "p.json"}))
            os.environ["PIPELINE_CONFIG"] = str(own)
            try:
                cfg = C.default_config(d, jobs_dir="jobs")
            finally:
                os.environ.pop("PIPELINE_CONFIG")
        self.assertEqual((cfg["dm_route"], cfg["youtube_plan"], cfg["targets"]), (None, None, ["instagram.reel"]))
        self.assertEqual(cfg["jobs_dir"], str(Path(d) / "jobs"))

    def test_youtube_plan_name_must_end_in_plan_json(self):                # G4: the maker guard protects it
        self.assertTrue(any("PLAN.json" in e for e in C.validate({**C.DEFAULTS, "youtube_plan": "queue.json"})))
        for ok in ("private/yt/REPOST-PLAN.json", "jobs/plan.json", None):
            self.assertFalse([e for e in C.validate({**C.DEFAULTS, "youtube_plan": ok}) if "youtube_plan" in e], ok)

    def test_bom_and_relative_paths(self):
        (self.root / "private").mkdir()
        self.write({"presets_file": "private/presets.json"}, bom=True)
        cfg = C.load_config(self.root)
        self.assertEqual(Path(cfg["presets_file"]), self.root / "private" / "presets.json")

    def test_bad_json_is_a_config_error(self):
        (self.root / "pipeline.config.json").write_text("{nope", encoding="utf-8")
        with self.assertRaises(C.ConfigError):
            C.load_config(self.root)

    def test_timezones(self):
        self.assertEqual(C.parse_tz("+05:30").utcoffset(None), timedelta(hours=5, minutes=30))
        self.assertEqual(C.parse_tz("UTC").utcoffset(None), timedelta(0))
        with self.assertRaises(C.ConfigError):
            C.parse_tz("Mars/Olympus")

    def test_config_md_lists_every_key(self):
        text = (ROOT / "pipeline" / "CONFIG.md").read_text(encoding="utf-8")
        documented = set(re.findall(r"^\| `([a-z_]+)` \|", text, re.M))
        self.assertEqual(documented, set(C.DEFAULTS))

    def test_example_config_is_valid(self):
        example = json.loads((ROOT / "pipeline.config.example.json").read_text(encoding="utf-8"))
        self.assertEqual(C.validate({**C.DEFAULTS, **example}), [])


if __name__ == "__main__":
    unittest.main()
```
- [ ] Step 2: `python -m unittest tests.test_pipeline_config -v`. Expected: `ModuleNotFoundError: tools.pipeline.config`.
- [ ] Step 3: Implement.
`tools/pipeline/config.py`:
```python
"""Pipeline config: env PIPELINE_CONFIG, then <root>/pipeline.config.json, then DEFAULTS.
A fresh clone runs with no config file. Unknown keys and bad enum values are errors (see pipeline/CONFIG.md)."""
import json
import os
from datetime import timedelta, timezone
from pathlib import Path

ROUTES = ("manual", "composio")          # YouTube goes through the Posting Hub (E5), never a route here
STT = ("auto", "elevenlabs", "whisper", "none")
CAPTION_MODES = ("spoken", "translated")
PATH_KEYS = ("jobs_dir", "results_log", "presets_file", "specs_file", "inbox_dir", "voice_file",
             "cover_notes", "originality_corpus", "youtube_plan", "ffmpeg_dir", "chrome_bin")
OBJECT_KEYS = ("youtube_slot", "defaults")      # merged key by key with DEFAULTS, never replaced

DEFAULTS = {
    "jobs_dir": "jobs",
    "results_log": "jobs/results.jsonl",
    "presets_file": None,
    "specs_file": "pipeline/specs/instagram.md",
    "timezone": "UTC",
    "language": "en",
    "speech_language": None,
    "caption_mode": "spoken",
    "stt": "auto",
    "scribe_model": "scribe_v2",
    "whisper_model": "small",
    "inbox_dir": None,
    "voice_file": None,
    "cover_notes": None,
    "publish_route": "manual",
    "targets": ["instagram.reel"],
    "youtube_plan": None,
    "daily_workflow": "faceless-reel",
    "dm_route": None,
    "public_lessons": True,
    "max_video_seconds": 45,
    "max_words": 110,
    "hookscore_min": 50,
    "originality_max_ratio": 0.6,
    "originality_corpus": None,
    "align_min_match": 0.85,
    "min_video_kbps": 5000,
    "min_audio_kbps": 96,
    "max_frame_gap_s": 4.0,
    "silence_min_s": 0.4,
    "lufs_target": -14.0,
    "lufs_tolerance": 1.0,
    "true_peak_max": -1.0,
    "min_ssim": 0.90,
    "max_freeze_s": 4.0,
    "cover_min_text_px_grid": 12,
    "grid_tile_px": 360,
    "chrome_bin": None,
    "ffmpeg_dir": None,
    "max_subagent_calls": 8,
    "youtube_slot": {"cutoff": "16:00", "time": "18:00"},
    "defaults": {"preset": "select", "camera": "faceless"},
}


class ConfigError(ValueError):
    pass


def parse_tz(name):
    """'UTC', a fixed offset like '+05:30', or an IANA name (needs the tz database: on Windows `pip install tzdata`)."""
    if name in ("UTC", "Z"):
        return timezone.utc
    if name[:1] in "+-" and ":" in name:
        h, m = name[1:].split(":")
        sign = 1 if name[0] == "+" else -1
        return timezone(sign * timedelta(hours=int(h), minutes=int(m)))
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo(name)
    except Exception as e:
        raise ConfigError(f"timezone '{name}' not found ({e.__class__.__name__}): "
                          f"run `pip install tzdata` or use an offset like +05:30") from None


def _route_errors(route):
    if isinstance(route, str):
        return [] if route in ROUTES else [f"publish_route '{route}' must be one of {ROUTES}"]
    if not isinstance(route, dict):
        return ["publish_route must be a string or an object like {\"instagram.reel\": \"composio\", \"*\": \"manual\"}"]
    return [f"publish_route['{key}'] = '{val}' must be one of {ROUTES}" for key, val in route.items()
            if val not in ROUTES]


def _hm_ok(text):
    try:
        h, m = str(text).split(":")
        return 0 <= int(h) < 24 and 0 <= int(m) < 60 and len(m) == 2
    except ValueError:
        return False


def validate(cfg):
    errs = [f"unknown config key '{k}' (see pipeline/CONFIG.md)" for k in cfg if k not in DEFAULTS]
    if cfg.get("stt") not in STT:
        errs.append(f"stt '{cfg.get('stt')}' must be one of {STT}")
    if cfg.get("caption_mode") not in CAPTION_MODES:
        errs.append(f"caption_mode '{cfg.get('caption_mode')}' must be one of {CAPTION_MODES}")
    errs += _route_errors(cfg.get("publish_route"))
    for k, v in DEFAULTS.items():
        if isinstance(v, (int, float)) and not isinstance(v, bool) and not isinstance(cfg.get(k), (int, float)):
            errs.append(f"{k} must be a number")
    if not isinstance(cfg.get("public_lessons"), bool):
        errs.append("public_lessons must be true or false")
    if not isinstance(cfg.get("targets"), (list, dict)) or not cfg.get("targets"):
        errs.append("targets must be a non-empty list like [\"instagram.reel\"]")
    elif any(str(t).startswith("youtube") for t in cfg["targets"]):
        errs.append("YouTube is not a pipeline target: the Posting Hub owns it. Set youtube_plan instead")
    plan = cfg.get("youtube_plan")
    if plan is not None and not (isinstance(plan, str) and plan.upper().endswith("PLAN.JSON")):
        errs.append(f"youtube_plan {plan!r} must be a file whose name ends in PLAN.json (the maker guard protects "
                    f"files with that ending)")
    if not isinstance(cfg.get("daily_workflow"), (str, dict)):
        errs.append("daily_workflow must be a workflow name or {\"<account>\": \"<workflow>\", \"*\": ...}")
    slot = cfg.get("youtube_slot") or {}
    for k in ("cutoff", "time"):
        if not _hm_ok(slot.get(k)):
            errs.append(f"youtube_slot.{k} must be HH:MM (24 h), got {slot.get(k)!r}")
    if all(isinstance(cfg.get(k), (int, float)) for k in ("max_freeze_s", "max_frame_gap_s")) \
            and cfg["max_freeze_s"] < cfg["max_frame_gap_s"]:
        errs.append("max_freeze_s must be >= max_frame_gap_s (a planned still shot would fail as a freeze)")
    if not isinstance(cfg.get("timezone"), str):
        errs.append("timezone must be text like \"UTC\", \"+05:30\" or an IANA name")
    else:
        try:
            parse_tz(cfg["timezone"])
        except ConfigError as e:
            errs.append(str(e))
    return errs


def workflow_for(cfg, account=None):
    """The daily workflow of an account: config daily_workflow as a name, or per account with a '*' fallback."""
    wf = cfg["daily_workflow"]
    if isinstance(wf, str):
        return wf
    return wf.get(account) or wf.get("*") or "faceless-reel"


def route_for(cfg, target):
    """target = 'platform.format' (e.g. 'instagram.reel'). Lookup: exact, then platform, then '*', then manual."""
    route = cfg["publish_route"]
    if isinstance(route, str):
        return route
    platform = target.split(".")[0]
    return route.get(target) or route.get(platform) or route.get("*") or "manual"


def load_config(root, path=None):
    root = Path(root)
    path = Path(path or os.environ.get("PIPELINE_CONFIG") or root / "pipeline.config.json")
    cfg = json.loads(json.dumps(DEFAULTS))
    if path.exists():
        try:
            user = json.loads(path.read_text(encoding="utf-8-sig"))
        except json.JSONDecodeError as e:
            raise ConfigError(f"{path.name} is not valid JSON: {e}") from None
        for key in OBJECT_KEYS:
            if isinstance(user.get(key), dict):
                user[key] = {**cfg[key], **user[key]}
        cfg.update(user)
    errs = validate(cfg)
    if errs:
        raise ConfigError("; ".join(errs))
    return _resolve(cfg, root)


def default_config(root, **override):
    """Pure DEFAULTS (no owner file read) with a few overrides, paths resolved: the demo uses it (F2)."""
    cfg = json.loads(json.dumps(DEFAULTS))
    cfg.update(override)
    return _resolve(cfg, Path(root))


def _resolve(cfg, root):
    for key in PATH_KEYS:
        if cfg[key]:
            text = os.path.expandvars(cfg[key])          # "$SOS_MEDIA_DIR/jobs" keeps media out of git (E19)
            if "$" in text:
                raise ConfigError(f"{key} = {cfg[key]!r}: environment variable not set")
            p = Path(text).expanduser()
            cfg[key] = str(p if p.is_absolute() else root / p)
    return cfg
```
`pipeline/CONFIG.md`:
```markdown
# Pipeline config

Copy `pipeline.config.example.json` to `pipeline.config.json` (git-ignored) and change only what you need.
No file = every default below. Another place: set the env `PIPELINE_CONFIG=/path/to/file.json`.
Unknown keys and bad values stop the CLI with `{"error": ...}`. Relative paths are read from the repo root;
paths may use `~` and environment variables (`$SOS_MEDIA_DIR/jobs` keeps videos out of git).

| Key | Values | Default | Needs |
|---|---|---|---|
| `jobs_dir` | folder | `jobs` | nothing |
| `results_log` | file | `jobs/results.jsonl` | nothing |
| `presets_file` | JSON file or null | null | your own presets (merged over `pipeline/presets.json`) |
| `specs_file` | markdown file | `pipeline/specs/instagram.md` | must hold the `SAFE BOX = ...` and `3:4 = ...` lines |
| `timezone` | `UTC`, `+05:30`, or IANA name | `UTC` | IANA names on Windows need `pip install tzdata` |
| `language` | ISO code | `en` | the CAPTION language |
| `speech_language` | ISO code or null | null | the spoken language sent to STT; null = auto-detect |
| `caption_mode` | `spoken` / `translated` | `spoken` | `translated` = speech in one language, captions in another |
| `stt` | `auto` / `elevenlabs` / `whisper` / `none` | `auto` | elevenlabs: `ELEVENLABS_API_KEY`; whisper: `pip install faster-whisper` |
| `scribe_model` | ElevenLabs model id | `scribe_v2` | checked in Phase 0 |
| `whisper_model` | faster-whisper size | `small` | faster-whisper |
| `inbox_dir` | folder or null | null | where you drop recordings (newest file is used) |
| `voice_file` | file or null | null | your account voice notes |
| `cover_notes` | file or null | null | your cover rules |
| `publish_route` | `manual` / `composio`, or an object per `platform.format` | `manual` | composio: a connected account. YouTube is never a route: see `youtube_plan` |
| `targets` | list of `platform.format` | `["instagram.reel"]` | a route for each |
| `youtube_plan` | JSON plan file whose name ends in `PLAN.json` (e.g. `REPOST-PLAN.json`; the maker guard protects that ending, checked), or null | null | the Posting Hub's YouTube queue; set = each finished reel gets a fresh YouTube slot (`yt_slot`) |
| `daily_workflow` | workflow name, or `{"<account>": name, "*": name}` | `faceless-reel` | voice only = `faceless-reel`; filmed = `daily-reel` (needs a preset with `facecam`) |
| `dm_route` | name of your comment-to-DM tool, or null | null | that tool's own setup |
| `public_lessons` | true / false | true | false = lessons go to `private/` |
| `max_video_seconds` | number | 45 | nothing |
| `max_words` | number | 110 | nothing |
| `hookscore_min` | number | 50 | nothing |
| `originality_max_ratio` | 0-1 | 0.6 | nothing |
| `originality_corpus` | JSON list of past captions/scripts, or null | null | nothing (past jobs are always used) |
| `align_min_match` | 0-1 | 0.85 | below it the owner is asked once |
| `min_video_kbps` | number | 5000 | starting value: recompressed chat copies fall below it |
| `min_audio_kbps` | number | 96 | starting value |
| `max_frame_gap_s` | seconds | 4.0 | RULES.md: frame change every beat, max 4 s |
| `silence_min_s` | seconds | 0.4 | nothing |
| `lufs_target` | LUFS | -14.0 | ffmpeg |
| `lufs_tolerance` | LU | 1.0 | ffmpeg |
| `true_peak_max` | dBTP | -1.0 | ffmpeg |
| `min_ssim` | 0-1 | 0.90 | starting value, tuned from health |
| `max_freeze_s` | seconds | 4.0 | must be >= `max_frame_gap_s` |
| `cover_min_text_px_grid` | px | 12 | starting value |
| `grid_tile_px` | px | 360 | starting value |
| `chrome_bin` | path or null | null | Chrome/Chromium/Edge; null = PATH, then the usual install folders |
| `ffmpeg_dir` | folder or null | null | the folder holding `ffmpeg` + `ffprobe`; null = PATH |
| `max_subagent_calls` | number | 8 | the budget per job |
| `youtube_slot` | `{"cutoff","time"}` (HH:MM local) | `{"cutoff":"16:00","time":"18:00"}` | only with `youtube_plan`; merged key by key |
| `defaults` | object merged into every new job's seed (your keys are added to these, not replacing them) | `{"preset":"select","camera":"faceless"}` | nothing |
```
`pipeline.config.example.json`:
```json
{
  "timezone": "UTC",
  "language": "en",
  "stt": "auto",
  "publish_route": {"instagram.reel": "manual", "*": "manual"},
  "targets": ["instagram.reel"],
  "defaults": {"preset": "select", "camera": "faceless", "niche": "free AI tools", "account": "ig-example"}
}
```
- [ ] Step 4: Run the test again. Expected: 15 tests OK.
- [ ] Step 5: Commit `"Pipeline config: defaults, validation, CONFIG.md (D14, E26)"`.

### Task 1.4: One tool finder + `doctor`
**Files:** Create `tools/pipeline/env.py`, `tools/pipeline/doctor.py`, `tests/test_pipeline_env.py`,
`tests/test_pipeline_doctor.py`.

**Interfaces:**
- `env.ToolMissing(OSError)`: the message names the tool and the fix ("ffmpeg not found... Fix: ...").
- `env.find_chrome(cfg, which, exists, env) -> str|None`: config `chrome_bin`, then PATH (`chrome`,
  `google-chrome`, `chromium`, `msedge`...), then the Program Files Chrome/Edge folders and macOS `/Applications`.
- `env.find_tool(name, cfg, which, exists) -> str|None`: config `ffmpeg_dir` first (`name` or `name.exe`), then
  PATH. `env.tool(name, cfg)` and `env.chrome(cfg)` raise `ToolMissing` instead of returning None.
- `env.npx(which)`: the full path of `npx` (Windows needs `npx.cmd` by full path for subprocess).
- Every wrapper in `checks.py`, `video.py`, `stills.py` and `doctor` uses these: one finder, one config (E10).
- `doctor.rows(cfg_error=None, cfg=None, which, run, find_spec, version, exists, environ) -> list[dict]`:
  - each row is `{"tool", "ok", "need", "fix"}`, where `need` is `pipeline`, `video` or `optional`;
  - an `stt` row warns when `stt: auto` has no ElevenLabs key and no faster-whisper (the align step would fall
    back to script timing and ask the owner);
  - every dependency is injected, so tests never touch the machine.
- `node_major(text) -> int|None`. `ok_for_pipeline(rows) -> bool`: only `pipeline` rows count.
- The CLI command `doctor` (Task 2.4) prints `{"ok_for_pipeline", "checks"}` and always runs, even with a broken
  config (it then uses defaults and shows the config error as a row).
- [ ] Step 1: Write the tests.
`tests/test_pipeline_env.py`:
```python
import unittest

from tools.pipeline import env


class Env(unittest.TestCase):
    def test_chrome_config_then_path_then_install_folders(self):
        self.assertEqual(env.find_chrome({"chrome_bin": "/opt/c"}, exists=lambda p: True), "/opt/c")
        self.assertIsNone(env.find_chrome({"chrome_bin": "/opt/c"}, exists=lambda p: False))
        self.assertEqual(env.find_chrome({}, which=lambda n: "/usr/bin/chromium" if n == "chromium" else None),
                         "/usr/bin/chromium")
        pf = {"PROGRAMFILES": "/pf"}
        got = env.find_chrome({}, which=lambda n: None, exists=lambda p: p.endswith("msedge.exe"), env=pf)
        self.assertTrue(got.endswith("msedge.exe"))
        mac = env.find_chrome({}, which=lambda n: None, exists=lambda p: p.startswith("/Applications/Google"), env={})
        self.assertIn("Google Chrome.app", mac)

    def test_missing_tools_raise_and_name_the_tool(self):
        with self.assertRaises(env.ToolMissing) as e:
            env.chrome({}, which=lambda n: None, exists=lambda p: False, env={})
        self.assertIn("chrome not found", str(e.exception))
        self.assertIsInstance(e.exception, OSError)
        with self.assertRaises(env.ToolMissing) as e:
            env.tool("ffprobe", {"ffmpeg_dir": "/x"}, exists=lambda p: False)
        self.assertIn("ffprobe not found", str(e.exception))

    def test_ffmpeg_dir_wins_over_path(self):
        got = env.find_tool("ffmpeg", {"ffmpeg_dir": "/ff/bin"}, which=lambda n: "/stale/ffmpeg",
                            exists=lambda p: p.replace("\\", "/") == "/ff/bin/ffmpeg.exe")
        self.assertEqual(got.replace("\\", "/"), "/ff/bin/ffmpeg.exe")
        self.assertEqual(env.find_tool("ffmpeg", {}, which=lambda n: "/usr/bin/ffmpeg"), "/usr/bin/ffmpeg")

    def test_npx_full_path(self):
        self.assertEqual(env.npx(which=lambda n: "/node/npx.CMD"), "/node/npx.CMD")
        with self.assertRaises(env.ToolMissing):
            env.npx(which=lambda n: None)


if __name__ == "__main__":
    unittest.main()
```
`tests/test_pipeline_doctor.py`:
```python
import unittest
from types import SimpleNamespace

from tools.pipeline import doctor


def fake_run(outputs):
    def run(cmd, **kw):
        text = outputs.get(cmd[0].replace("\\", "/").split("/")[-1])
        return SimpleNamespace(returncode=0 if text else 1, stdout=text or "", stderr="")
    return run


class DoctorTest(unittest.TestCase):
    def test_bare_machine_still_ok_for_pipeline(self):
        table = doctor.rows(which=lambda n: "/usr/bin/git" if n == "git" else None,
                            run=fake_run({}), find_spec=lambda n: None, version=(3, 11, 4), exists=lambda p: False,
                            environ={})
        by = {r["name"]: r for r in table}
        self.assertEqual(by["python"]["status"], "OK")
        self.assertEqual(by["ffmpeg"]["status"], "MISSING")
        self.assertIn("ffmpeg", by["ffmpeg"]["install"])
        self.assertEqual(by["ffmpeg"]["need"], "video")
        self.assertTrue(doctor.ok_for_pipeline(table))
        self.assertEqual(by["stt"]["status"], "MISSING")                  # E26: auto, no key, no whisper
        self.assertEqual(by["stt"]["need"], "optional")

    def test_ffmpeg_dir_and_chrome_bin_from_config(self):                 # E10
        table = doctor.rows(cfg={"ffmpeg_dir": "/ff", "chrome_bin": "/c/chrome"}, which=lambda n: None,
                            run=fake_run({}), find_spec=lambda n: None, version=(3, 13, 0),
                            exists=lambda p: True, environ={})
        by = {r["name"]: r for r in table}
        self.assertEqual((by["ffmpeg"]["status"], by["chrome"]["detail"]), ("OK", "/c/chrome"))

    def test_old_python_and_old_node_fail(self):
        table = doctor.rows(which=lambda n: "/x/" + n, run=fake_run({"node": "v20.11.0", "npx": "0.5.1"}),
                            find_spec=lambda n: object(), version=(3, 10, 9))
        by = {r["name"]: r for r in table}
        self.assertEqual(by["python"]["status"], "MISSING")
        self.assertEqual(by["node"]["status"], "MISSING")
        self.assertEqual(by["hyperframes"]["status"], "OK")
        self.assertFalse(doctor.ok_for_pipeline(table))

    def test_config_error_is_reported(self):
        table = doctor.rows(cfg_error="unknown config key 'x'", which=lambda n: None, run=fake_run({}),
                            find_spec=lambda n: None, version=(3, 13, 0))
        self.assertEqual(table[-1]["detail"], "unknown config key 'x'")
        self.assertFalse(doctor.ok_for_pipeline(table))

    def test_node_major(self):
        self.assertEqual(doctor.node_major("v22.3.0"), 22)
        self.assertIsNone(doctor.node_major(None))


if __name__ == "__main__":
    unittest.main()
```
- [ ] Step 2: Run them. Expected: `ModuleNotFoundError`.
- [ ] Step 3: Implement.
`tools/pipeline/env.py`:
```python
"""Where the outside tools are. One place for every wrapper, the doctor and the kit's stills (E10).
A missing tool raises ToolMissing (an OSError): the CLI prints {"error"} and the job does NOT advance, so a
machine problem is never counted as a quality fail of the maker's work."""
import os
import shutil
from pathlib import Path

CHROMES = ("chrome", "google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "msedge")
INSTALL = {
    "ffmpeg": "install FFmpeg (winget install Gyan.FFmpeg / brew install ffmpeg / apt install ffmpeg) "
              "or set ffmpeg_dir in pipeline.config.json",
    "ffprobe": "comes with FFmpeg; or set ffmpeg_dir in pipeline.config.json",
    "chrome": "install Chrome, Chromium or Edge, or set chrome_bin in pipeline.config.json",
    "npx": "install Node.js 22 or newer from nodejs.org (npx comes with it)",
}


class ToolMissing(OSError):
    def __init__(self, name, detail=""):
        super().__init__(f"{name} not found{': ' + detail if detail else ''}. Fix: {INSTALL.get(name, 'install ' + name)}")
        self.tool = name


def chrome_paths(env=os.environ):
    """The usual install folders, after PATH: Windows Program Files, macOS /Applications."""
    out = []
    for var in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
        base = env.get(var)
        if base:
            out += [str(Path(base) / "Google" / "Chrome" / "Application" / "chrome.exe"),
                    str(Path(base) / "Microsoft" / "Edge" / "Application" / "msedge.exe")]
    out += ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
            "/Applications/Chromium.app/Contents/MacOS/Chromium"]
    return out


def find_chrome(cfg=None, which=shutil.which, exists=os.path.exists, env=os.environ):
    """config chrome_bin, then PATH, then the usual install folders. None when nothing is found."""
    given = (cfg or {}).get("chrome_bin")
    if given:
        return given if exists(given) else None
    for name in CHROMES:
        if which(name):
            return which(name)
    return next((p for p in chrome_paths(env) if exists(p)), None)


def chrome(cfg=None, **kw):
    found = find_chrome(cfg, **kw)
    if not found:
        raise ToolMissing("chrome", f"chrome_bin={(cfg or {}).get('chrome_bin')!r}, not on PATH or in the usual folders")
    return found


def find_tool(name, cfg=None, which=shutil.which, exists=os.path.exists):
    """ffmpeg / ffprobe: config ffmpeg_dir first (owner PCs where PATH holds a stale folder), then PATH."""
    folder = (cfg or {}).get("ffmpeg_dir")
    if folder:
        for cand in (Path(folder) / name, Path(folder) / f"{name}.exe"):
            if exists(str(cand)):
                return str(cand)
        return None
    return which(name)


def tool(name, cfg=None, **kw):
    found = find_tool(name, cfg, **kw)
    if not found:
        raise ToolMissing(name, f"ffmpeg_dir={(cfg or {}).get('ffmpeg_dir')!r}" if (cfg or {}).get("ffmpeg_dir") else "not on PATH")
    return found


def npx(which=shutil.which):
    """Full path (npx.CMD on Windows), because subprocess cannot run a bare 'npx' there."""
    found = which("npx")
    if not found:
        raise ToolMissing("npx")
    return found
```
`tools/pipeline/doctor.py`:
```python
"""`python -m tools.pipeline.cli doctor`: what is installed, what is missing, and the one line that installs it.
Only Python 3.11+ and git are needed for the pipeline itself; the rest is needed only for video steps."""
import importlib.util
import os
import shutil
import subprocess
import sys

from tools.pipeline import env

INSTALL = {
    "python": "install Python 3.11 or newer from python.org",
    "git": "install git from git-scm.com",
    "ffmpeg": env.INSTALL["ffmpeg"],
    "ffprobe": env.INSTALL["ffprobe"],
    "node": "install Node.js 22 or newer from nodejs.org",
    "hyperframes": "npm install -g hyperframes   (or run once: npx hyperframes doctor)",
    "faster_whisper": "pip install faster-whisper   (optional: free local speech-to-text)",
    "tzdata": "pip install tzdata   (only for IANA timezone names on Windows)",
    "chrome": env.INSTALL["chrome"],
    "stt": "speech-to-text: set ELEVENLABS_API_KEY or pip install faster-whisper (else captions are timed from "
           "the script and you are asked to check them)",
    "config": "fix pipeline.config.json (see pipeline/CONFIG.md)",
}
VIDEO_ONLY = {"ffmpeg", "ffprobe", "node", "hyperframes", "chrome"}
OPTIONAL = {"faster_whisper", "tzdata", "stt"}


def _version(run, cmd):
    try:
        out = run(cmd, capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    return (out.stdout or out.stderr).strip() if out.returncode == 0 else None


def node_major(text):
    try:
        return int(text.lstrip("v").split(".")[0])
    except (ValueError, AttributeError):
        return None


def rows(cfg_error=None, cfg=None, which=shutil.which, run=subprocess.run,
         find_spec=importlib.util.find_spec, version=sys.version_info, exists=os.path.exists, environ=os.environ):
    """One row per tool: {name, status OK|MISSING, need required|video|optional, detail, install}.
    cfg = the loaded config (or None when it failed to load): chrome_bin, ffmpeg_dir and stt are read from it."""
    cfg = cfg or {}
    out = []

    def add(name, ok, detail):
        need = "optional" if name in OPTIONAL else "video" if name in VIDEO_ONLY else "required"
        out.append({"name": name, "status": "OK" if ok else "MISSING", "need": need, "detail": detail,
                    "install": None if ok else INSTALL[name]})

    add("python", version >= (3, 11), ".".join(map(str, version[:3])))
    add("git", bool(which("git")), which("git") or "")
    for tool in ("ffmpeg", "ffprobe"):
        found = env.find_tool(tool, cfg, which=which, exists=exists)
        add(tool, bool(found), found or "")
    node = _version(run, ["node", "--version"]) if which("node") else None
    add("node", node_major(node) is not None and node_major(node) >= 22, node or "")
    hf = _version(run, [which("npx"), "--no-install", "hyperframes", "--version"]) if which("npx") else None
    add("hyperframes", hf is not None, hf or "")
    chrome = env.find_chrome(cfg, which=which, exists=exists, env=environ)
    add("chrome", bool(chrome), chrome or "")
    whisper = find_spec("faster_whisper") is not None
    add("faster_whisper", whisper, "")
    key = bool(environ.get("ELEVENLABS_API_KEY"))
    stt = cfg.get("stt", "auto")
    add("stt", stt == "none" or (stt == "elevenlabs" and key) or (stt == "whisper" and whisper)
        or (stt == "auto" and (key or whisper)), f"stt={stt}")
    add("tzdata", sys.platform != "win32" or find_spec("tzdata") is not None, "")
    add("config", cfg_error is None, cfg_error or "valid")
    return out


def ok_for_pipeline(table):
    return all(r["status"] == "OK" for r in table if r["need"] == "required")
```
- [ ] Step 4: Run them. Expected: 4 + 5 tests OK.
- [ ] Step 5: Commit `"Pipeline env finder + doctor: installed / missing with install lines (E10)"`.

### Task 1.5: `yt_upload` env vars and reschedule, ffmpeg skip, ignore list
**Files:** Replace `tools/sos/yt_upload.py`. Create `tests/test_yt_upload.py`. Modify `tests/test_deepdive.py`,
`.gitignore`.

**Interfaces:**
- `yt_upload.SECRETS = Path(os.environ.get("SOS_HOME") or Path.home() / ".social-os")`.
- `yt_upload.LANG = os.environ.get("SOS_YT_LANG", "en")` is the default `lang` for plan items without one. The
  owner sets `SOS_YT_LANG` before this task merges (plan-private), so his queued uploads keep their language.
- Plan items may carry `is_ai_generated` (sent as `status.containsSyntheticMedia`), `source` and `fresh`.
- `reschedule_body(video_id, current_status, publish_at)`: `videos.update(part="status")` replaces the whole
  status part, so the body re-sends every current writable field and drops the read-only ones
  (`READ_ONLY = ("uploadStatus", "failureReason", "rejectionReason", "madeForKids")`); text that is not UTC `Z`
  raises. `reschedule` reads the current status with `videos.list(part="status")` first.
- CLI: `auth`, `upload PLAN [--limit N] [--yes]`, `reschedule VIDEO_ID ISO [--yes]` (no `--yes` = dry run).
  `auth` is run by Claude; the owner's only step is clicking Allow in the browser window (E23).
- [ ] Step 1: Write the test.
`tests/test_yt_upload.py`:
```python
import os
import unittest
from tools.sos import yt_upload as Y


class Reschedule(unittest.TestCase):
    def test_body_moves_publish_time_and_stays_private(self):
        self.assertEqual(Y.reschedule_body("abc", None, "2026-12-21T12:30:00Z"),
                         {"id": "abc", "status": {"privacyStatus": "private", "publishAt": "2026-12-21T12:30:00Z",
                                                  "selfDeclaredMadeForKids": False}})

    def test_body_resends_current_status_without_read_only_keys(self):          # E26
        cur = {"uploadStatus": "processed", "privacyStatus": "private", "publishAt": "2026-12-20T12:30:00Z",
               "license": "youtube", "embeddable": True, "publicStatsViewable": True, "madeForKids": False,
               "selfDeclaredMadeForKids": False, "containsSyntheticMedia": True, "failureReason": None}
        st = Y.reschedule_body("abc", cur, "2026-12-21T12:30:00Z")["status"]
        self.assertEqual(st["publishAt"], "2026-12-21T12:30:00Z")
        self.assertTrue(st["containsSyntheticMedia"] and st["embeddable"])
        for k in Y.READ_ONLY:
            self.assertNotIn(k, st)

    def test_refuses_non_utc_time(self):
        with self.assertRaises(ValueError):
            Y.reschedule_body("abc", None, "2026-12-21T18:00:00+05:30")

    def test_secrets_folder_follows_sos_home(self):
        import subprocess, sys, tempfile
        d = tempfile.mkdtemp()
        out = subprocess.run([sys.executable, "-c", "from tools.sos import yt_upload as Y; print(Y.SECRETS)"],
                             env={**os.environ, "SOS_HOME": d}, capture_output=True, text=True, check=True)
        self.assertEqual(out.stdout.strip(), d)


if __name__ == "__main__":
    unittest.main()
```
- [ ] Step 2: Run it. Expected: the secrets test fails (prints the home folder) and `reschedule_body` is missing.
- [ ] Step 3: Replace `tools/sos/yt_upload.py` with this complete file (it keeps every existing behaviour: dry
  run, ledger, playlists, 100/day note).
`tools/sos/yt_upload.py`:
```python
"""Direct YouTube Data API uploader with scheduled publish times (official API, user's own Google project).

Secrets live OUTSIDE the repo in $SOS_HOME (default ~/.social-os): client_secret.json = Desktop-type OAuth
client, token.json = created by `auth`. Nothing here is committed.

Commands:
  python -m tools.sos.yt_upload auth
  python -m tools.sos.yt_upload upload PLAN.json [--limit N] [--yes]     (no --yes = dry run, uploads nothing)
  python -m tools.sos.yt_upload reschedule VIDEO_ID 2026-12-21T12:30:00Z [--yes]   (moves a scheduled video, 50 units)

PLAN.json = list of {"file": "videos/a.mp4", "title": "...", "description": "...", "tags": ["..."],
                     "publishAt": "2026-12-12T13:30:00Z", "playlist": "<playlist title>" (optional),
                     "lang": "en" (optional, default $SOS_YT_LANG or en),
                     "is_ai_generated": false (optional; true sets status.containsSyntheticMedia)}
Pipeline items carry "source": "pipeline" and "fresh": true; upload them with --limit 1 (one fresh video a day).
Each upload is private + status.publishAt (YouTube flips it public by itself). Done files are logged in
LEDGER (same folder) so a re-run never uploads twice. Google limit: 100 uploads/day (own bucket, 1 unit each).
"""
import json
import os
import sys
from pathlib import Path

SECRETS = Path(os.environ.get("SOS_HOME") or Path.home() / ".social-os")
LANG = os.environ.get("SOS_YT_LANG", "en")
CLIENT = SECRETS / "client_secret.json"
TOKEN = SECRETS / "token.json"
LEDGER = SECRETS / "yt_uploaded.json"
SCOPES = ["https://www.googleapis.com/auth/youtube"]


def _creds():
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    c = Credentials.from_authorized_user_file(str(TOKEN), SCOPES)
    if not c.valid:
        c.refresh(Request())
        TOKEN.write_text(c.to_json(), encoding="utf-8")
    return c


def auth():
    from google_auth_oauthlib.flow import InstalledAppFlow
    SECRETS.mkdir(exist_ok=True)
    if not CLIENT.exists():
        sys.exit(f"Missing {CLIENT}. Save the Desktop-app OAuth client JSON there first.")
    c = InstalledAppFlow.from_client_secrets_file(str(CLIENT), SCOPES).run_local_server(port=0)
    TOKEN.write_text(c.to_json(), encoding="utf-8")
    print("Saved token:", TOKEN)


def upload(plan_path, limit, go):
    plan = json.loads(Path(plan_path).read_text(encoding="utf-8"))
    done = json.loads(LEDGER.read_text(encoding="utf-8")) if LEDGER.exists() else {}
    todo = [p for p in plan if p["file"] not in done][:limit]
    print(f"{len(todo)} to upload ({len(done)} already done). {'LIVE' if go else 'DRY RUN, nothing sent'}")
    if not go:
        for p in todo:
            print(" -", Path(p["file"]).name, "|", p["title"], "|", p["publishAt"],
                  "| exists" if Path(p["file"]).exists() else "| FILE MISSING")
        return
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload
    yt = build("youtube", "v3", credentials=_creds())
    lists = {i["snippet"]["title"]: i["id"] for i in
             yt.playlists().list(part="snippet", mine=True, maxResults=50).execute().get("items", [])}
    for p in todo:
        body = {
            "snippet": {"title": p["title"][:100], "description": p.get("description", ""),
                        "tags": p.get("tags", []), "categoryId": p.get("categoryId", "28"),
                        "defaultLanguage": p.get("lang", LANG), "defaultAudioLanguage": p.get("lang", LANG)},
            "status": {"privacyStatus": "private", "publishAt": p["publishAt"],
                       "selfDeclaredMadeForKids": False,
                       "containsSyntheticMedia": bool(p.get("is_ai_generated"))},
        }
        media = MediaFileUpload(p["file"], mimetype="video/*", resumable=True, chunksize=8 * 1024 * 1024)
        req = yt.videos().insert(part="snippet,status", body=body, media_body=media, notifySubscribers=False)
        resp = None
        while resp is None:
            _, resp = req.next_chunk()
        done[p["file"]] = {"id": resp["id"], "publishAt": p["publishAt"]}
        LEDGER.write_text(json.dumps(done, indent=1), encoding="utf-8")
        print("uploaded", resp["id"], p["title"], "->", p["publishAt"])
        if p.get("playlist") in lists:  # optional: playlist title (made by yt_channel)
            yt.playlistItems().insert(part="snippet", body={"snippet": {
                "playlistId": lists[p["playlist"]], "resourceId": {"kind": "youtube#video", "videoId": resp["id"]}}}).execute()


READ_ONLY = ("uploadStatus", "failureReason", "rejectionReason", "madeForKids")


def reschedule_body(video_id, current_status, publish_at):
    """videos.update(part="status") REPLACES the whole status part, so re-send every current writable field
    (license, embeddable, publicStatsViewable, containsSyntheticMedia...) and drop the read-only ones."""
    if not publish_at.endswith("Z"):
        raise ValueError("publish_at must be UTC ISO ending in Z, e.g. 2026-12-21T12:30:00Z")
    status = {k: v for k, v in (current_status or {}).items() if k not in READ_ONLY}
    status.update(privacyStatus="private", publishAt=publish_at)
    status.setdefault("selfDeclaredMadeForKids", False)
    return {"id": video_id, "status": status}


def reschedule(video_id, publish_at, go):
    print(("LIVE" if go else "DRY RUN, nothing sent"), "reschedule", video_id, "->", publish_at)
    if not go:
        return
    from googleapiclient.discovery import build
    yt = build("youtube", "v3", credentials=_creds())
    items = yt.videos().list(part="status", id=video_id).execute().get("items", [])
    if not items:
        sys.exit(f"video {video_id} not found on this channel")
    yt.videos().update(part="status", body=reschedule_body(video_id, items[0]["status"], publish_at)).execute()
    done = json.loads(LEDGER.read_text(encoding="utf-8")) if LEDGER.exists() else {}
    for v in done.values():
        if v.get("id") == video_id:
            v["publishAt"] = publish_at
    LEDGER.write_text(json.dumps(done, indent=1), encoding="utf-8")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["auth"]:
        auth()
    elif a[:1] == ["upload"] and len(a) >= 2:
        lim = int(a[a.index("--limit") + 1]) if "--limit" in a else 100
        upload(a[1], lim, "--yes" in a)
    elif a[:1] == ["reschedule"] and len(a) >= 3:
        reschedule(a[1], a[2], "--yes" in a)
    else:
        print(__doc__)
```
- [ ] Step 4: Edit `tests/test_deepdive.py`:
  - Add `import shutil`.
  - Move `test_card_lists_timestamps_and_blank_formula`, `test_card_without_speech` and
    `test_elevenlabs_words_become_sentence_lines` (they never use `self.video`) into a new class
    `DeepDiveText(unittest.TestCase)` with no `setUp`.
  - Put this decorator on `DeepDive`:
```python
@unittest.skipIf(shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None, "ffmpeg/ffprobe not on PATH")
```
- [ ] Step 5: Append to `.gitignore`: `pipeline.config.json`, `jobs/`, `*.lock`.
- [ ] Step 6: Run `python -m unittest tests.test_yt_upload -v` (4 OK), then the full suite. Expected: all OK,
  with DeepDive skipped where ffmpeg is missing.
- [ ] Step 7: Commit `"yt_upload: SOS_HOME/SOS_YT_LANG, AI label, reschedule keeps status; deepdive skips without ffmpeg"`.

---

## Phase 2: the core runner (D12, E1, E6, E7, E11-E13; every fix has a test)

### Task 2.1: Registry and workflow loading
**Files:** Create `tools/pipeline/workflow.py`, `tests/test_pipeline_workflow.py`.

**Interfaces:**
- `LLM = {"haiku", "sonnet", "opus"}`; `MODELS = LLM | {"human", "code", "inline"}`.
- `load_json(path)` (utf-8-sig; bad JSON raises `json.JSONDecodeError`, a `ValueError` that the CLI prints as `{"error"}`),
  `load_registry(path) -> dict`, `load_workflow(path) -> dict` (`{"description", "seed", "steps"}`).
- `required(card)` / `optional(card)`: the card's `reads`, split by the `?` prefix.
- `calls_per_round(card) -> int`: 1 per LLM maker, +1 if `critic_model`. `maker_calls(card) -> int`: 1 per LLM
  maker (the cost of a round whose critic was skipped). `first_pass_calls(workflow, registry) -> int`.
- `validate(workflow, registry, seed_keys) -> list[str]` rejects:
  - an unknown agent, or an agent that appears twice;
  - a bad model;
  - a required read that neither the seed nor an earlier step writes;
  - `wait_from` naming a key no earlier step writes.
- Agent card fields (the contract every later task uses): `reads`, `writes`, `model`, `critic_model`, `checks`,
  `max_rounds`, `gate`. Optional: `edits` (extra keys its approval may change, e.g. release -> `post`),
  `wait_hours`, `wait_from`.
- [ ] Step 1: Write the test.
`tests/test_pipeline_workflow.py`:
```python
import json
import tempfile
import unittest
from pathlib import Path

from tools.pipeline import workflow

REG = {
    "script": {"reads": ["topic", "?voice"], "writes": ["hooks", "script"], "model": "sonnet", "critic_model": "opus"},
    "align": {"reads": ["media", "script"], "writes": ["words"], "model": "code"},
    "results": {"reads": ["post"], "writes": ["metrics"], "model": "code", "wait_hours": 24, "wait_from": "published_at"},
}


class ValidateTest(unittest.TestCase):
    def test_valid_chain_with_seed(self):
        wf = {"name": "t", "steps": ["script", "align"]}
        self.assertEqual(workflow.validate(wf, REG, seed_keys=["topic", "media"]), [])

    def test_missing_input_names_step_agent_and_key(self):
        errs = workflow.validate({"name": "t", "steps": ["script", "align"]}, REG, seed_keys=["topic"])
        self.assertEqual(len(errs), 1)
        self.assertIn("step 2 (align) needs 'media'", errs[0])

    def test_unknown_agent(self):
        self.assertIn("unknown agent 'nope'", workflow.validate({"steps": ["nope"]}, REG)[0])

    def test_same_agent_twice_is_an_error(self):
        errs = workflow.validate({"steps": ["script", "script"]}, REG, seed_keys=["topic"])
        self.assertIn("already in this workflow", errs[0])

    def test_optional_reads_never_required(self):
        self.assertEqual(workflow.required(REG["script"]), ["topic"])
        self.assertEqual(workflow.optional(REG["script"]), ["voice"])

    def test_wait_from_must_be_available(self):
        errs = workflow.validate({"steps": ["results"]}, REG, seed_keys=["post"])
        self.assertIn("waits on 'published_at'", errs[0])

    def test_calls(self):
        self.assertEqual(workflow.calls_per_round(REG["script"]), 2)
        self.assertEqual(workflow.calls_per_round(REG["align"]), 0)
        self.assertEqual(workflow.first_pass_calls({"steps": ["script", "align"]}, REG), 2)
        self.assertEqual(workflow.maker_calls(REG["script"]), 1)

    def test_bom_json_loads(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "w.json"
            p.write_text("\ufeff" + json.dumps({"steps": ["script"]}), encoding="utf-8")
            self.assertEqual(workflow.load_workflow(p)["name"], "w")


if __name__ == "__main__":
    unittest.main()
```
- [ ] Step 2: Run `python -m unittest tests.test_pipeline_workflow -v`. Expected: `ModuleNotFoundError`.
- [ ] Step 3: Implement.
`tools/pipeline/workflow.py`:
```python
"""Agent registry + workflow loading and validation. A workflow is valid when every agent exists once and every
required input of every step is seeded or written by an earlier step."""
import json
from pathlib import Path

LLM = ("haiku", "sonnet", "opus")
MODELS = LLM + ("human", "code", "inline")


def load_json(path):
    with open(path, encoding="utf-8-sig") as f:
        return json.load(f)


def load_registry(path):
    return load_json(path)


def load_workflow(path):
    wf = load_json(path)
    wf.setdefault("name", Path(path).stem)
    return wf


def required(card):
    return [k for k in card.get("reads", []) if not k.startswith("?")]


def optional(card):
    return [k[1:] for k in card.get("reads", []) if k.startswith("?")]


def calls_per_round(card):
    """Subagent calls one round costs: 1 for an LLM maker, +1 for its critic. human/code/inline = 0."""
    return (1 if card.get("model") in LLM else 0) + (1 if card.get("critic_model") else 0)


def maker_calls(card):
    """Calls a round costs when the critic was skipped because the code checks failed (E1)."""
    return 1 if card.get("model") in LLM else 0


def first_pass_calls(workflow, registry):
    return sum(calls_per_round(registry[a]) for a in workflow["steps"])


def validate(workflow, registry, seed_keys=()):
    errors = []
    have = set(seed_keys)
    seen = set()
    for i, agent in enumerate(workflow.get("steps", []), start=1):
        if agent in seen:
            errors.append(f"step {i}: agent '{agent}' is already in this workflow (each agent once)")
            continue
        seen.add(agent)
        card = registry.get(agent)
        if card is None:
            errors.append(f"step {i}: unknown agent '{agent}'")
            continue
        if card.get("model") not in MODELS:
            errors.append(f"step {i} ({agent}) has model '{card.get('model')}', not one of {MODELS}")
        for key in required(card):
            if key not in have:
                errors.append(f"step {i} ({agent}) needs '{key}': put an agent that writes it earlier, "
                              f"or pass it with --seed {key}=...")
        wait_from = card.get("wait_from")
        if card.get("wait_hours") and wait_from and wait_from not in have:
            errors.append(f"step {i} ({agent}) waits on '{wait_from}' but nothing earlier writes it")
        have.update(card.get("writes", []))
    return errors
```
- [ ] Step 4: Run it. Expected: 8 tests OK.
- [ ] Step 5: Commit `"Pipeline workflow loading + validation + call counting"`.

### Task 2.2: The job state machine
**Files:** Create `tools/pipeline/job.py`, `tests/test_pipeline_job.py`.

**Interfaces** (all times are aware datetimes; `now=None` means the current UTC time):

Constants and helpers:
- `class JobError(ValueError)`. `VERDICTS = ("better", "same", "worse", None)`.
  `APPROVERS = ("chat", "dashboard", "cli")`. `LOCK_STALE_S = 600`.
- `parse_dt(value)`: ISO text to an aware datetime (naive input is read as UTC); `None` stays `None`.
- `new_job(workflow, seed, job_id, max_calls=8, now=None) -> dict`. It stores `steps` in the job, the seed with
  sorted keys, `data = seed`, `calls = 0` and `max_calls`.
- `load(path)` raises `JobError` on a missing file or bad JSON.
- `save(job, path)` is atomic: it writes `.json.tmp`, then `replace(src, dst)`, which retries `os.replace` about
  10 times 50 ms apart on `PermissionError` (Windows virus scanners and indexers hold files briefly, E11).
- `locked(path)` is a context manager. It holds the lock file `<path>.lock` (created with O_EXCL); a lock older
  than 10 minutes is stale and is taken over. A busy lock raises with the lock path, its age and the real wait.

`next_action(job, registry, now) -> dict`, one of:
- `{"status": "done"}`, or `failed`/`cancelled` with a `reason`;
- `{"status": "waiting", "for": "approval", "agent", "reason": "gate"|"kept_best"|"needs_yes", ...}`;
- `{"status": "waiting", "for": "data", "agent", "key"}`;
- `{"status": "sleeping", "agent", "until"}`;
- `{"status": "run", "agent", "round", "inputs", "card", "model", "critic_model", "checks", "feedback", "previous"}`;
- `{"status": "waiting", "for": "human", ...same fields as run}`, for human-model agents.

`record(job, registry, agent, output, checks=None, critic=None, tokens=None, now=None) -> str`:
- It returns one of `"pass"`, `"retry"`, `"kept_best"`, `"wait"`, `"done"`.
- It raises `JobError` when:
  - the agent is not the one `next_action` says to run (or to wait for, for a human step);
  - a write is missing;
  - checks are missing on an agent with `checks`;
  - the checks passed and the critic is missing on an agent with `critic_model` (E1: failed checks record
    without a critic, and that round costs only `maker_calls`);
  - a verdict is invalid.
- Only the card's `writes` keys are copied into `data`.
- Budget (E6): a failed round becomes `retry` only while `calls + calls_per_round(card) + later_calls(job,
  registry) <= max_calls` and rounds are left; else `kept_best` (with `budget_hit` when the budget stopped it).
  `later_calls` = the first-pass calls of every step after the current one.

Approvals, rejects, owner data:
- `approve(job, registry, agent, by, yes_text, edits=None, now=None)` stores `approved_by`, `approved_at` and
  `yes_text` in the agent's history. `edits` may only hold `editable(card)` keys = the card's `writes`, its
  `edits` and `hook_index` (E12).
- `reject(job, registry, agent, notes, to=None)`:
  - With `to`, it goes back: the rounds of `to` and every later step move to `rejected`, their writes are
    dropped, the feedback is set, and the step goes back to `to`.
  - Refused on a done job, and refused to go back to or before `send` once any ledger item is `posted` or
    `sending` (start a new job with `--from-job`) (E12).
  - It raises `max_calls` by the first-pass cost of the steps it re-runs (E6), and counts `rejects` (and
    `overruled` when the critic had passed it).
- `set_data(job, registry, updates)` (E13): dashboard ids and other owner keys. Refuses `sent`, `published_at`,
  `published`, the seed, and every key written by a step up to and including the current one.
- `fail(job, reason)`, `cancel(job, reason)`, `where_line(job, registry, now) -> str` (one line: step k/n, agent,
  what it waits for).
- [ ] Step 1: Write the test.
`tests/test_pipeline_job.py`:
```python
import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from tools.pipeline import job as J

REG = {
    "script": {"reads": ["topic"], "writes": ["script"], "model": "sonnet", "critic_model": "opus",
               "checks": "script", "max_rounds": 3, "gate": True},
    "voice": {"reads": ["script"], "writes": ["media"], "model": "human", "checks": "media", "max_rounds": 3},
    "render": {"reads": ["script"], "writes": ["video"], "model": "code", "checks": "render", "max_rounds": 2},
    "log": {"reads": ["?script"], "writes": ["log_id"], "model": "code", "max_rounds": 1},
    "results": {"reads": ["video"], "writes": ["metrics"], "model": "code", "max_rounds": 1,
                "wait_hours": 24, "wait_from": "published_at"},
    "send": {"reads": ["video"], "writes": ["sent"], "model": "code", "max_rounds": 1},
    "release": {"reads": ["video"], "writes": ["release"], "edits": ["post"], "model": "code", "max_rounds": 1,
                "gate": True},
}
WF = {"name": "t", "steps": ["script", "voice", "render", "log"]}
T0 = datetime(2026, 12, 20, 10, 0, tzinfo=timezone.utc)
OK = {"ok": True, "failures": []}
BAD = {"ok": False, "failures": ["script has 140 words (max 110)"]}


def crit(*passes, prev=None, top=None):
    return {"lines": [{"line": f"l{i}", "pass": p, "reason": "r"} for i, p in enumerate(passes)],
            "vs_previous": prev, "vs_top": top}


def fresh(wf=WF, seed=None, max_calls=8):
    return J.new_job(wf, seed or {"topic": "claude skills"}, "job1", max_calls=max_calls, now=T0)


def pass_script(j):
    J.record(j, REG, "script", {"script": "s"}, checks=OK, critic=crit(True, True))
    J.approve(j, REG, "script", by="chat", yes_text="yes looks good")


class StepsAndRecordGuard(unittest.TestCase):
    def test_steps_are_copied_into_the_job(self):
        wf = {"name": "t", "steps": ["script", "log"]}
        j = fresh(wf)
        wf["steps"].append("render")
        self.assertEqual(j["steps"], ["script", "log"])

    def test_record_only_when_next_action_runs_that_agent(self):
        j = fresh()
        with self.assertRaises(J.JobError):
            J.record(j, REG, "log", {"log_id": "x"})                       # not its step
        J.record(j, REG, "script", {"script": "s"}, checks=OK, critic=crit(True))
        with self.assertRaises(J.JobError):                                # waiting for approval
            J.record(j, REG, "script", {"script": "s2"}, checks=OK, critic=crit(True))

    def test_missing_writes_checks_or_critic(self):
        j = fresh()
        with self.assertRaises(J.JobError):
            J.record(j, REG, "script", {}, checks=OK, critic=crit(True))
        with self.assertRaises(J.JobError):
            J.record(j, REG, "script", {"script": "s"}, critic=crit(True))
        with self.assertRaises(J.JobError):
            J.record(j, REG, "script", {"script": "s"}, checks=OK)
        with self.assertRaises(J.JobError):
            J.record(j, REG, "script", {"script": "s"}, checks=OK, critic=crit(True, prev="meh"))


class CriticLoop(unittest.TestCase):
    def test_failed_checks_retry_with_failures_as_feedback(self):
        j = fresh()
        self.assertEqual(J.record(j, REG, "script", {"script": "v1"}, checks=BAD, critic=crit(True)), "retry")
        nxt = J.next_action(j, REG)
        self.assertEqual((nxt["status"], nxt["round"]), ("run", 2))
        self.assertIn("140 words", nxt["feedback"])
        self.assertEqual(nxt["previous"], {"script": "v1"})

    def test_failed_critic_line_is_feedback(self):
        j = fresh()
        J.record(j, REG, "script", {"script": "v1"}, checks=OK,
                 critic={"lines": [{"line": "hook", "pass": False, "reason": "too slow"}]})
        self.assertEqual(J.next_action(j, REG)["feedback"], "hook: too slow")

    def test_worse_than_top_winners_does_not_pass(self):
        j = fresh()
        self.assertEqual(J.record(j, REG, "script", {"script": "v1"}, checks=OK, critic=crit(True, top="worse")),
                         "retry")

    def test_pass_waits_at_gate_and_approve_stores_who_when_words(self):
        j = fresh()
        self.assertEqual(J.record(j, REG, "script", {"script": "v1"}, checks=OK, critic=crit(True)), "wait")
        self.assertEqual(J.next_action(j, REG)["for"], "approval")
        J.approve(j, REG, "script", by="chat", yes_text="yes", edits={"script": "v1 edited"}, now=T0)
        h = j["history"]["script"]
        self.assertEqual((h["approved_by"], h["approved_at"], h["yes_text"]), ("chat", "2026-12-20T10:00:00+00:00", "yes"))
        self.assertEqual(j["data"]["script"], "v1 edited")

    def test_approve_needs_words_and_known_approver(self):
        j = fresh()
        J.record(j, REG, "script", {"script": "v1"}, checks=OK, critic=crit(True))
        with self.assertRaises(J.JobError):
            J.approve(j, REG, "script", by="chat", yes_text="  ")
        with self.assertRaises(J.JobError):
            J.approve(j, REG, "script", by="robot", yes_text="yes")

    def test_three_failed_rounds_keep_best_and_wait_tie_goes_to_newer(self):
        j = fresh()
        J.record(j, REG, "script", {"script": "a"}, checks=OK, critic=crit(True, False))      # 5.0
        J.record(j, REG, "script", {"script": "b"}, checks=OK, critic=crit(False, True))      # 5.0 tie -> newer
        self.assertEqual(J.record(j, REG, "script", {"script": "c"}, checks=BAD, critic=crit(True)), "kept_best")
        self.assertEqual(j["data"]["script"], "b")
        self.assertEqual(j["history"]["script"]["result"], "kept_best")
        self.assertEqual(J.next_action(j, REG), {"status": "waiting", "agent": "script", "for": "approval",
                                                 "reason": "kept_best"})

    def test_tie_called_worse_keeps_older(self):
        j = fresh()
        J.record(j, REG, "script", {"script": "a"}, checks=OK, critic=crit(True, False))
        J.record(j, REG, "script", {"script": "b"}, checks=OK, critic=crit(False, True, prev="worse"))
        J.record(j, REG, "script", {"script": "c"}, checks=BAD, critic=crit(True))
        self.assertEqual(j["data"]["script"], "a")

    def test_kept_best_on_last_step_does_not_finish(self):
        wf = {"name": "t", "steps": ["render"]}
        j = fresh(wf, seed={"script": "s"})
        J.record(j, REG, "render", {"video": "v1.mp4"}, checks=BAD)
        self.assertEqual(J.record(j, REG, "render", {"video": "v2.mp4"}, checks=BAD), "kept_best")
        self.assertEqual(j["status"], "waiting")
        J.approve(j, REG, "render", by="chat", yes_text="ok use it")
        self.assertEqual(J.next_action(j, REG), {"status": "done"})

    def test_budget_stops_retries(self):
        j = fresh(max_calls=3)
        self.assertEqual(J.record(j, REG, "script", {"script": "a"}, checks=BAD, critic=crit(True)), "kept_best")
        self.assertTrue(j["history"]["script"]["budget_hit"])
        self.assertEqual(j["calls"], 2)

    def test_needs_yes_waits_even_without_gate(self):
        wf = {"name": "t", "steps": ["log"]}
        j = fresh(wf)
        self.assertEqual(J.record(j, REG, "log", {"log_id": "x", "needs_yes": True}), "wait")
        self.assertEqual(J.next_action(j, REG)["reason"], "needs_yes")


class HumanAgents(unittest.TestCase):
    def test_human_waits_and_can_be_recorded(self):
        j = fresh()
        pass_script(j)
        nxt = J.next_action(j, REG)
        self.assertEqual((nxt["status"], nxt["for"], nxt["agent"]), ("waiting", "human", "voice"))
        self.assertEqual(J.record(j, REG, "voice", {"media": {"path": "v.wav"}}, checks=OK), "pass")
        self.assertEqual(J.next_action(j, REG)["agent"], "render")

    def test_human_bad_file_asks_again(self):
        j = fresh()
        pass_script(j)
        bad = {"ok": False, "failures": ["audio 32 kbps: send the original file"]}
        self.assertEqual(J.record(j, REG, "voice", {"media": {"path": "chat.ogg"}}, checks=bad), "retry")
        nxt = J.next_action(j, REG)
        self.assertEqual((nxt["for"], nxt["round"]), ("human", 2))
        self.assertIn("original", nxt["feedback"])


class Reject(unittest.TestCase):
    def test_plain_reject_only_for_current_agent(self):
        j = fresh()
        pass_script(j)
        with self.assertRaises(J.JobError):
            J.reject(j, REG, "script", "shorter")

    def test_rewind_clears_later_agents_and_their_writes(self):
        j = fresh()
        pass_script(j)
        J.record(j, REG, "voice", {"media": {"path": "v.wav"}}, checks=OK)
        J.reject(j, REG, "render", "the hook is wrong", to="script")
        self.assertEqual((j["step"], j["status"]), (0, "running"))
        self.assertNotIn("script", j["data"])
        self.assertNotIn("media", j["data"])
        self.assertEqual(j["data"]["topic"], "claude skills")
        self.assertEqual(len(j["history"]["voice"]["rejected"]), 1)
        nxt = J.next_action(j, REG)
        self.assertEqual((nxt["agent"], nxt["round"], nxt["feedback"]), ("script", 1, "the hook is wrong"))

    def test_reject_after_critic_pass_counts_as_overrule(self):
        j = fresh()
        J.record(j, REG, "script", {"script": "s"}, checks=OK, critic=crit(True))
        J.reject(j, REG, "script", "not my voice")
        self.assertEqual((j["history"]["script"]["rejects"], j["history"]["script"]["overruled"]), (1, 1))

    def test_cannot_rewind_forward(self):
        j = fresh()
        with self.assertRaises(J.JobError):
            J.reject(j, REG, "script", "x", to="render")


class FailCancelRewind(unittest.TestCase):
    def test_fail_and_cancel(self):
        j = fresh()
        J.fail(j, "render broke twice")
        self.assertEqual(J.next_action(j, REG), {"status": "failed", "reason": "render broke twice"})
        j2 = fresh()
        J.cancel(j2)
        self.assertEqual(J.next_action(j2, REG)["status"], "cancelled")

    def test_done_job_cannot_be_rejected(self):
        j = fresh({"name": "t", "steps": ["log"]})
        J.record(j, REG, "log", {"log_id": "x"})
        with self.assertRaises(J.JobError):
            J.reject(j, REG, "log", "again", to="log")


class Review2(unittest.TestCase):
    def test_failed_checks_need_no_critic_and_cost_only_the_maker(self):          # E1
        j = fresh()
        self.assertEqual(J.record(j, REG, "script", {"script": "v1"}, checks=BAD, critic=None), "retry")
        self.assertEqual(j["calls"], 1)
        with self.assertRaises(J.JobError):                                          # checks ok -> critic needed
            J.record(j, REG, "script", {"script": "v2"}, checks=OK, critic=None)

    def test_retry_keeps_room_for_later_llm_steps(self):                             # E6
        reg = {**REG, "cover": {"reads": ["script"], "writes": ["cover"], "model": "sonnet",
                                "critic_model": "opus", "checks": "cover", "max_rounds": 3}}
        j = fresh({"name": "t", "steps": ["script", "cover"]}, max_calls=5)
        # 2 used + 2 for a retry + 2 still needed by cover = 6 > 5 -> no retry
        self.assertEqual(J.record(j, reg, "script", {"script": "a"}, checks=OK, critic=crit(False)), "kept_best")
        self.assertTrue(j["history"]["script"]["budget_hit"])

    def test_owner_reject_raises_the_budget_by_its_cost(self):                        # E6
        j = fresh()
        pass_script(j)
        before = j["max_calls"]
        J.reject(j, REG, "voice", "redo from the script", to="script")
        self.assertEqual(j["max_calls"], before + 2)                                  # script maker + critic

    def test_approve_edits_only_own_writes_edits_and_hook_index(self):               # E12, E14
        j = fresh()
        J.record(j, REG, "script", {"script": "s"}, checks=OK, critic=crit(True))
        with self.assertRaises(J.JobError):
            J.approve(j, REG, "script", by="chat", yes_text="yes", edits={"sent": []})
        J.approve(j, REG, "script", by="chat", yes_text="yes", edits={"script": "s2", "hook_index": 1})
        self.assertEqual((j["data"]["script"], j["data"]["hook_index"]), ("s2", 1))
        self.assertIn("post", J.editable(REG["release"]))

    def test_no_rewind_to_before_send_once_posted(self):                             # E12
        j = fresh({"name": "t", "steps": ["render", "send", "log"]}, seed={"script": "s"})
        J.record(j, REG, "render", {"video": "v.mp4"}, checks=OK)
        j["data"]["sent"] = [{"target": "instagram.reel", "status": "posted"}]
        J.record(j, REG, "send", {"sent": j["data"]["sent"]})
        with self.assertRaises(J.JobError):
            J.reject(j, REG, "log", "redo", to="render")

    def test_set_data_refuses_pipeline_keys(self):                                   # E13
        j = fresh()
        J.set_data(j, REG, {"scriptId": "abc"})
        self.assertEqual(j["data"]["scriptId"], "abc")
        for bad in ({"script": "x"}, {"sent": []}, {"topic": "y"}):
            with self.assertRaises(J.JobError):
                J.set_data(j, REG, bad)

    def test_save_retries_a_briefly_locked_file(self):                               # E11
        from unittest import mock
        real, calls = J.os.replace, []

        def flaky(a, b):
            calls.append(1)
            if len(calls) < 3:
                raise PermissionError("in use")
            return real(a, b)
        with tempfile.TemporaryDirectory() as d, mock.patch.object(J.os, "replace", flaky):
            J.save(fresh(), Path(d) / "job.json")
            self.assertEqual(len(calls), 3)
            self.assertTrue((Path(d) / "job.json").exists())


class Timer(unittest.TestCase):
    WF = {"name": "r", "steps": ["results"]}

    def test_sleeps_24h_after_publish(self):
        j = fresh(self.WF, seed={"video": "v", "published_at": "2026-12-20T10:00:00+00:00"})
        nxt = J.next_action(j, REG, now=datetime(2026, 12, 21, 9, 0, tzinfo=timezone.utc))
        self.assertEqual(nxt, {"status": "sleeping", "agent": "results", "until": "2026-12-21T10:00:00+00:00"})
        self.assertEqual(J.next_action(j, REG, now=datetime(2026, 12, 21, 10, 1, tzinfo=timezone.utc))["status"], "run")

    def test_naive_time_is_utc(self):
        j = fresh(self.WF, seed={"video": "v", "published_at": "2026-12-20T10:00:00"})
        self.assertEqual(J.next_action(j, REG, now=T0)["until"], "2026-12-21T10:00:00+00:00")

    def test_none_or_missing_waits_for_data_never_skips(self):
        for seed in ({"video": "v", "published_at": None}, {"video": "v"}):
            j = fresh(self.WF, seed=seed)
            self.assertEqual(J.next_action(j, REG), {"status": "waiting", "agent": "results", "for": "data",
                                                     "key": "published_at"})


class Files(unittest.TestCase):
    def test_atomic_save_and_bom_load(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "j" / "job.json"
            J.save(fresh(), p)
            p.write_text("\ufeff" + p.read_text(encoding="utf-8"), encoding="utf-8")
            self.assertEqual(J.load(p)["id"], "job1")
            self.assertFalse((Path(d) / "j" / "job.json.tmp").exists())

    def test_bad_json_is_a_job_error(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "job.json"
            p.write_text("{", encoding="utf-8")
            with self.assertRaises(J.JobError):
                J.load(p)

    def test_lock_blocks_a_second_writer(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "job.json"
            with J.locked(p):
                with self.assertRaises(J.JobError):
                    with J.locked(p):
                        pass
            with J.locked(p):
                pass

    def test_where_line(self):
        j = fresh()
        self.assertEqual(J.where_line(j, REG), "job1 (t): step 1/4, running script (round 1)")
        J.record(j, REG, "script", {"script": "s"}, checks=OK, critic=crit(True))
        self.assertEqual(J.where_line(j, REG), "job1 (t): step 1/4, waiting for your yes on script")


if __name__ == "__main__":
    unittest.main()
```
- [ ] Step 2: Run `python -m unittest tests.test_pipeline_job -v`. Expected: `ModuleNotFoundError`.
- [ ] Step 3: Implement.
`tools/pipeline/job.py`:
```python
"""One pipeline job = one JSON dict. Code (not the model) decides retry / pass / keep-best / wait / sleep / rewind.

Round decision (per agent with checks and/or a critic):
  passed  = checks ok AND (no critic OR every critic line PASS and vs_top != "worse")
  critic  = skipped (None) when the checks failed; that round costs only the maker call (E1)
  score   = 0 when checks fail, else 10 * passed lines / lines (10 when there is no critic)
  best    = the new round replaces the best-so-far when its score is higher, or equal and the critic did not
            call it "worse" than the best-so-far (ties go to the newer round)
  not passed + rounds left + budget left -> "retry"; else -> "kept_best" (job waits for the owner).
  budget left = calls + one more round + the first-pass calls of every later step <= max_calls (E6); an owner
  reject raises max_calls by the cost of the steps it re-runs."""
import json
import os
import time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from tools.pipeline.workflow import calls_per_round, maker_calls, optional, required

VERDICTS = ("better", "same", "worse", None)
APPROVERS = ("chat", "dashboard", "cli")
LOCK_STALE_S = 600


class JobError(ValueError):
    pass


def _iso(dt):
    return dt.isoformat(timespec="seconds")


def _now(now):
    return now or datetime.now(timezone.utc)


def parse_dt(value):
    """ISO string -> aware datetime; a naive time is read as UTC."""
    dt = datetime.fromisoformat(value)
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def new_job(workflow, seed, job_id, max_calls=8, now=None):
    return {"id": job_id, "workflow": workflow["name"], "steps": list(workflow["steps"]), "seed": sorted(seed),
            "status": "running", "step": 0, "created": _iso(_now(now)), "data": dict(seed), "history": {},
            "calls": 0, "max_calls": max_calls}


# ---------- files ----------
def load(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        raise JobError(f"no job file at {path}") from None
    except json.JSONDecodeError as e:
        raise JobError(f"{path} is not valid JSON: {e}") from None


def save(job, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(job, ensure_ascii=False, indent=2), encoding="utf-8")
    replace(tmp, path)


def replace(src, dst, tries=10, wait_s=0.05):
    """os.replace that retries while Windows (antivirus, an open editor) briefly holds the file (E11)."""
    for i in range(tries):
        try:
            return os.replace(src, dst)
        except PermissionError:
            if i == tries - 1:
                raise
            time.sleep(wait_s)


@contextmanager
def locked(path):
    """A .lock file next to job.json while a command changes it. A lock older than 10 min is stale and removed."""
    lock = Path(path).with_suffix(".lock")
    lock.parent.mkdir(parents=True, exist_ok=True)
    if lock.exists() and time.time() - lock.stat().st_mtime > LOCK_STALE_S:
        lock.unlink()
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        age = int(time.time() - lock.stat().st_mtime)
        raise JobError(f"job is busy: {lock} is held by another command (for {age} s). It is freed when that "
                       f"command ends, or taken over as stale after {LOCK_STALE_S - age} more s") from None
    try:
        os.write(fd, str(os.getpid()).encode())
        os.close(fd)
        yield
    finally:
        lock.unlink(missing_ok=True)


# ---------- reading state ----------
def current_agent(job):
    return job["steps"][job["step"]] if job["step"] < len(job["steps"]) else None


def _inputs(card, data):
    keys = required(card) + [k for k in optional(card) if k in data]
    return {k: data[k] for k in keys}


def _feedback(h):
    rounds = h.get("rounds", [])
    if not rounds:
        return h.get("feedback")
    last = rounds[-1]
    notes = list((last.get("checks") or {}).get("failures", []))
    for ln in (last.get("critic") or {}).get("lines", []):
        if not ln.get("pass"):
            notes.append(f"{ln.get('line')}: {ln.get('reason')}")
    return "; ".join(notes) or h.get("feedback")


def next_action(job, registry, now=None):
    if job["status"] in ("done", "failed", "cancelled"):
        return {"status": job["status"], **({"reason": job["reason"]} if job.get("reason") else {})}
    agent = current_agent(job)
    if agent is None:
        return {"status": "done"}
    card = registry[agent]
    h = job["history"].get(agent, {})
    if h.get("awaiting_approval"):
        return {"status": "waiting", "agent": agent, "for": "approval", "reason": h.get("waiting_reason", "gate")}
    if card.get("wait_hours"):
        key = card["wait_from"]
        if job["data"].get(key) is None:
            return {"status": "waiting", "agent": agent, "for": "data", "key": key}
        until = parse_dt(job["data"][key]) + timedelta(hours=card["wait_hours"])
        if _now(now) < until:
            return {"status": "sleeping", "agent": agent, "until": _iso(until)}
    rounds = h.get("rounds", [])
    action = {"status": "run", "agent": agent, "round": len(rounds) + 1, "inputs": _inputs(card, job["data"]),
              "card": f"pipeline/agents/{agent}.md", "model": card.get("model"),
              "critic_model": card.get("critic_model"), "checks": card.get("checks"), "feedback": _feedback(h),
              "previous": rounds[h["best"]]["output"] if rounds and "best" in h else None}
    if card.get("model") == "human":
        action.update(status="waiting", **{"for": "human"})
    return action


# ---------- changing state ----------
def _advance(job):
    job["step"] += 1
    job["status"] = "done" if job["step"] >= len(job["steps"]) else "running"
    return job["status"]


def _drop_writes(job, registry, agent):
    for key in registry[agent].get("writes", []):
        if key not in job.get("seed", []):
            job["data"].pop(key, None)


def _wait(job, h, reason):
    h["awaiting_approval"] = True
    h["waiting_reason"] = reason
    job["status"] = "waiting"


def _check_record_allowed(job, registry, agent, now):
    act = next_action(job, registry, now)
    ok = act.get("agent") == agent and (act["status"] == "run" or (act["status"] == "waiting" and act["for"] == "human"))
    if not ok:
        raise JobError(f"cannot record '{agent}' now: next action is {act['status']}"
                       f"{' for ' + act['for'] if act.get('for') else ''} on '{act.get('agent')}'")


def record(job, registry, agent, output, checks=None, critic=None, tokens=None, now=None):
    _check_record_allowed(job, registry, agent, now)
    card = registry[agent]
    missing = [k for k in card.get("writes", []) if k not in output]
    if missing:
        raise JobError(f"{agent} output is missing {missing}")
    if card.get("checks") and checks is None:
        raise JobError(f"{agent} needs its code checks first: run `check {job['id']} {agent} --output <file>`")
    checks = dict(checks or {"ok": True, "failures": []})
    checks["failures"] = list(checks.get("failures", []))
    if card.get("critic_model") and critic is None and checks["ok"]:
        raise JobError(f"{agent} passed its checks and needs a critic verdict (--critic)")
    lines = (critic or {}).get("lines", [])
    if critic is not None:
        if not lines:
            raise JobError("critic verdict needs at least one line")
        for k in ("vs_previous", "vs_top"):
            if critic.get(k) not in VERDICTS:
                raise JobError(f"critic {k} must be one of {VERDICTS[:3]} or null")
    passed_lines = sum(1 for ln in lines if ln.get("pass"))
    score = 0.0 if not checks["ok"] else (round(10 * passed_lines / len(lines), 1) if lines else 10.0)
    passed = checks["ok"] and (critic is None or (passed_lines == len(lines) and critic.get("vs_top") != "worse"))

    h = job["history"].setdefault(agent, {"rounds": []})
    h["rounds"].append({"output": output, "checks": checks, "critic": critic, "score": score, "passed": passed,
                        "tokens": tokens, "at": _iso(_now(now))})
    skipped = card.get("critic_model") and critic is None
    job["calls"] = job.get("calls", 0) + (maker_calls(card) if skipped else calls_per_round(card))
    i = len(h["rounds"]) - 1
    if "best" not in h:
        h["best"] = i
    else:
        best = h["rounds"][h["best"]]
        worse = (critic or {}).get("vs_previous") == "worse"
        if score > best["score"] or (score == best["score"] and not worse):
            h["best"] = i

    if passed:
        h["result"], out = "pass", output
    else:
        budget = job.get("calls", 0) + calls_per_round(card) + later_calls(job, registry) <= job.get("max_calls", 8)
        if len(h["rounds"]) < card.get("max_rounds", 1) and budget:
            return "retry"
        h["result"], out = "kept_best", h["rounds"][h["best"]]["output"]
        if not budget and len(h["rounds"]) < card.get("max_rounds", 1):
            h["budget_hit"] = True
    job["data"].update({k: out[k] for k in card.get("writes", [])})
    if h["result"] == "kept_best":
        _wait(job, h, "kept_best")
        return "kept_best"
    if card.get("gate") or out.get("needs_yes"):
        _wait(job, h, "gate" if card.get("gate") else "needs_yes")
        return "wait"
    return "done" if _advance(job) == "done" else "pass"


def later_calls(job, registry):
    """First-pass calls still needed by the steps after the current one (they must stay affordable)."""
    return sum(calls_per_round(registry[a]) for a in job["steps"][job["step"] + 1:])


def editable(card):
    """Keys an approval may change: the card's writes, its extra `edits` (release -> post) and hook_index."""
    return set(card.get("writes", [])) | set(card.get("edits", [])) | {"hook_index"}


def approve(job, registry, agent, by, yes_text, edits=None, now=None):
    h = job["history"].get(agent, {})
    if current_agent(job) != agent or not h.get("awaiting_approval"):
        raise JobError(f"'{agent}' is not waiting for approval")
    if by not in APPROVERS:
        raise JobError(f"--by must be one of {APPROVERS}")
    if not (yes_text or "").strip():
        raise JobError("--yes-text must hold the owner's exact words")
    if edits:
        bad = sorted(set(edits) - editable(registry[agent]))
        if bad:
            raise JobError(f"{agent} approval cannot change {bad}; allowed: {sorted(editable(registry[agent]))}")
        job["data"].update(edits)
    h.update(awaiting_approval=False, approved=True, approved_by=by, approved_at=_iso(_now(now)),
             yes_text=yes_text.strip())
    h.pop("waiting_reason", None)
    return _advance(job)


def reject(job, registry, agent, notes, to=None):
    """Plain reject: the current agent runs again with the notes. With to=<agent>: rewind to that earlier agent;
    it and every later agent lose their rounds (kept under 'rejected') and their writes."""
    cur = current_agent(job)
    target = to or agent
    if job["status"] == "done":
        raise JobError("the job is done; start a new one with `new <workflow> --from-job <id>`")
    if to is None and agent != cur:
        raise JobError(f"job is on '{cur}', not '{agent}': use --to {agent} to go back to it")
    if target not in job["steps"] or (cur is not None and job["steps"].index(target) > job["step"]):
        raise JobError(f"cannot rewind to '{target}': it is not at or before the current step")
    idx = job["steps"].index(target)
    posted = [s for s in job["data"].get("sent", []) if s["status"] in ("posted", "sending")]
    if posted and "send" in job["steps"] and idx <= job["steps"].index("send"):
        raise JobError(f"cannot go back to '{target}': already sent to {[s['target'] for s in posted]}. "
                       "Start a new job with --from-job instead")
    end = job["step"] if cur is not None else len(job["steps"]) - 1
    job["max_calls"] = job.get("max_calls", 8) + sum(calls_per_round(registry[a]) for a in job["steps"][idx:end + 1])
    for name in job["steps"][idx:]:
        h = job["history"].get(name)
        if not h:
            continue
        last = h["rounds"][h["best"]] if h.get("rounds") and "best" in h else None
        kept = {"rejected": h.get("rejected", []) + h.get("rounds", []),
                "rejects": h.get("rejects", 0) + (1 if name == target else 0),
                "overruled": h.get("overruled", 0) + (1 if name == target and last and last["passed"]
                                                      and last.get("critic") is not None else 0)}
        job["history"][name] = {"rounds": [], **kept}
        _drop_writes(job, registry, name)
    job["history"].setdefault(target, {"rounds": []})["feedback"] = notes
    job["step"] = idx
    job["status"] = "running"


def set_data(job, registry, updates):
    """Owner/dashboard keys (scriptId, postId, briefId...) set from outside a round (E13). Keys written by a
    finished step, keys of the current step, the seed and the send ledger are refused."""
    owned = {"sent", "published_at", "published"}
    for name in job["steps"][:job["step"] + 1]:
        owned |= set(registry[name].get("writes", []))
    bad = sorted(k for k in updates if k in owned or k in job.get("seed", []))
    if bad:
        raise JobError(f"cannot set {bad}: they belong to pipeline steps or the seed")
    job["data"].update(updates)


def fail(job, reason):
    job["status"], job["reason"] = "failed", reason


def cancel(job, reason="cancelled by the owner"):
    job["status"], job["reason"] = "cancelled", reason


def where_line(job, registry, now=None):
    act = next_action(job, registry, now)
    n = len(job["steps"])
    pos = f"step {min(job['step'] + 1, n)}/{n}"
    if act["status"] == "run":
        what = f"running {act['agent']} (round {act['round']})"
    elif act["status"] == "waiting":
        what = {"approval": f"waiting for your yes on {act['agent']}",
                "human": f"waiting for you: {act['agent']}",
                "data": f"{act['agent']} waits for '{act.get('key')}'"}[act["for"]]
    elif act["status"] == "sleeping":
        what = f"{act['agent']} sleeps until {act['until']}"
    else:
        what = act["status"]
    return f"{job['id']} ({job['workflow']}): {pos}, {what}"
```
- [ ] Step 4: Run it. Expected: 35 tests OK.
- [ ] Step 5: Commit `"Pipeline job state machine with review-1 and review-2 fixes (D12, E1, E6, E11-E13)"`.

### Task 2.3: Presets
**Files:** Create `tools/pipeline/presets.py`, `pipeline/presets.json`, `tests/test_pipeline_presets.py`.

**Interfaces:**
- `load_presets(root, cfg) -> dict`: the public `pipeline/presets.json`, overlaid by the file named in
  `cfg["presets_file"]` when that file exists. Private entries win.
- `check_camera(presets, name, camera) -> list[str]`: problems such as an unknown preset or a camera the preset
  does not support.
- `check_preset(presets, name, camera, steps) -> list[str]` (F1, F5): `check_camera`, plus a refusal when the
  preset has `pipeline_ready: false`, and when `steps` has `record` but the preset's `cameras` lack `facecam`.
- `kit_dir(root, preset) -> Path` (F1): the preset's `kit`, else `<root>/.claude/skills/<skill>/kit`.
- A preset entry has `{"skill", "notes", "cameras", "fps", "probe", "description"}`, optional `kit` and
  `pipeline_ready` (missing = true). `probe: false` = the
  preset cannot measure boxes: the box checks are skipped, pace and duration still run (E2).
- [ ] Step 1: Write the test.
`tests/test_pipeline_presets.py`:
```python
import json
import tempfile
import unittest
from pathlib import Path

from tools.pipeline.presets import check_camera, check_preset, kit_dir, load_presets


class PresetsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "pipeline").mkdir()
        (self.root / "pipeline" / "presets.json").write_text(json.dumps(
            {"select": {"skill": "sos-select", "notes": None, "cameras": ["faceless"], "description": "d"}}))

    def tearDown(self):
        self.tmp.cleanup()

    def test_public_only(self):
        self.assertEqual(list(load_presets(self.root, {})), ["select"])

    def test_private_merged_and_wins(self):
        extra = self.root / "mine.json"
        extra.write_text(json.dumps({"mine": {"skill": None, "notes": "x.md", "cameras": ["facecam"], "description": "p"},
                                     "select": {"skill": None, "notes": "my.md", "cameras": ["faceless", "facecam"],
                                                "description": "mine"}}))
        got = load_presets(self.root, {"presets_file": str(extra)})
        self.assertEqual(sorted(got), ["mine", "select"])
        self.assertEqual(got["select"]["notes"], "my.md")

    def test_missing_private_file_is_ignored(self):
        self.assertEqual(list(load_presets(self.root, {"presets_file": str(self.root / "nope.json")})), ["select"])

    def test_camera_check(self):
        p = load_presets(self.root, {})
        self.assertEqual(check_camera(p, "select", "faceless"), [])
        self.assertIn("unknown preset", check_camera(p, "nope", "faceless")[0])
        self.assertIn("has no facecam mode", check_camera(p, "select", "facecam")[0])

    def test_preset_gate(self):                                            # F1, F5
        p = {"ok": {"skill": "s", "cameras": ["faceless"]},
             "old": {"skill": "s", "cameras": ["faceless", "facecam"], "pipeline_ready": False}}
        self.assertEqual(check_preset(p, "ok", "faceless", ["voice", "render"]), [])
        self.assertIn("not pipeline-ready", check_preset(p, "old", "faceless", ["render"])[0])
        self.assertIn("films you", check_preset(p, "ok", "faceless", ["record", "render"])[0])
        self.assertEqual(kit_dir("R", {"skill": "s"}), Path("R") / ".claude" / "skills" / "s" / "kit")
        self.assertEqual(kit_dir("R", {"skill": "s", "kit": "K"}), Path("K"))


if __name__ == "__main__":
    unittest.main()
```
- [ ] Step 2: Run it. Expected: `ModuleNotFoundError`.
- [ ] Step 3: Implement.
`tools/pipeline/presets.py`:
```python
"""Video presets: the public registry (pipeline/presets.json) + an optional private file named in the config
(`presets_file`; its entries win on the same name).
A preset is used by the pipeline only when `pipeline_ready` is not false: its kit (`kit`, else
`.claude/skills/<skill>/kit`) follows the kit contract (index.html with a root data-duration, scenes.js =
`window.SCENES = {JSON}`, stills.py, cover.html, the probe of pipeline/specs/probe.md or `"probe": false`)."""
import json
from pathlib import Path


def _read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def load_presets(root, cfg):
    presets = _read(Path(root) / "pipeline" / "presets.json")
    extra = cfg.get("presets_file")
    if extra and Path(extra).exists():
        presets.update(_read(extra))
    return presets


def check_camera(presets, name, camera):
    if name not in presets:
        return [f"unknown preset '{name}': choose one of {sorted(presets)}"]
    if camera not in presets[name].get("cameras", []):
        return [f"preset '{name}' has no {camera} mode (it has {presets[name].get('cameras', [])})"]
    return []


def check_preset(presets, name, camera, steps):
    """Every refusal `new` / `validate` make for a video workflow (F1, F5)."""
    errs = check_camera(presets, name, camera)
    if errs:
        return errs
    p = presets[name]
    if p.get("pipeline_ready") is False:
        errs.append(f"preset '{name}' is not pipeline-ready (pipeline_ready: false): port its kit to the kit "
                    f"contract (pipeline/README.md) and set pipeline_ready true, or use another preset")
    if "record" in steps and "facecam" not in p.get("cameras", []):
        errs.append(f"this workflow films you (record step) but preset '{name}' has no facecam mode: use "
                    f"faceless-reel, or a preset with \"facecam\" in cameras")
    return errs


def kit_dir(root, preset):
    """The preset's own kit folder, else the kit inside its skill (F1)."""
    return Path(preset["kit"]) if preset.get("kit") else Path(root) / ".claude" / "skills" / preset["skill"] / "kit"
```
`pipeline/presets.json`:
```json
{
  "select": {
    "skill": "sos-select",
    "notes": "pipeline/lessons/select.md",
    "cameras": ["faceless"],
    "fps": 30,
    "probe": true,
    "description": "Calm dark explainer: phrase captions with a soft highlight on the key word, invented UI cards, smooth eased moves. Faceless (voice only)."
  }
}
```
- [ ] Step 4: Run it. Expected: 5 tests OK.
- [ ] Step 5: Commit `"Pipeline presets: public select + private overlay"`.

### Task 2.4: The CLI (core commands)
**Files:** Create `tools/pipeline/cli.py`, `tests/test_pipeline_cli.py`.

**Interfaces:**
- `main(argv=None, root=None) -> int`:
  - it reconfigures stdout to UTF-8 and prints one JSON object per call;
  - every error prints `{"error": ...}` and returns 2: argparse errors (the `Parser` class turns them into
    `ValueError`), `KeyError` (shown as "missing key X", the only case where quotes are stripped) and every
    other exception (E26).
- `json_arg(text)`: inline JSON when the text starts with `{` or `[`, else a file path (utf-8-sig).
- `Ctx(root, cfg=None)` holds `cfg` and `registry` (`cfg` given = the demo's temp config, E20).
  - `checks_path(id, agent, job)` = `<job dir>/checks-<agent>-r<round>.json`.
  - `workflow_path(name)` looks in `<jobs_dir>/workflows/` first, then `pipeline/workflows/`.
  - Other methods: `job_path(id)`, `open(id)`, `jobs()`.
- Seed precedence: config `defaults` < `--from-job` data < `--seed-json` < `--seed k=v`. `--from-job` never
  copies run keys (`RUN_KEYS`: sent, published_at, published, post, release, metrics) (E12).
- `_new_id(ctx, workflow)` makes `YYYYMMDD-<workflow>-<6 hex>`, retrying on a collision.
- Every mutating command runs inside `job.locked()`: load -> change -> atomic save -> print the result plus
  `next`.
- Commands: `doctor`, `validate`, `new` (calls `check_preset` when the workflow has `storyboard` or `render`),
  `next`, `record <job> <agent> --output J [--critic J] [--tokens N]`, `approve <job> <agent> --by B --yes-text T
  [--edits J]`, `reject <job> <agent> --notes N [--to A]`, `set <job> key=value...`, `fail`, `cancel`,
  `list [--due]`, `where`, `presets`.
- `record` has no `--checks` (E7): for an agent with `checks` it reads `checks_path(...)` and refuses when the
  file is missing or its `output_sha` (`output_sha(output)` = sha256 of the sorted JSON, 16 hex) differs from the
  output being recorded.
- `approve` with `--edits '{"post": ...}'` re-runs the package checks on the edited post before it stores the
  yes; a failing post is refused and nothing changes (E14).
- Two marker comments, `# PARSERS-END` and `# COMMANDS-END`, mark where Tasks 4.2 and 7.2 insert their code.
- [ ] Step 1: Write the test.
`tests/test_pipeline_cli.py`:
```python
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from tools.pipeline import cli

AGENTS = {
    "script": {"reads": ["topic"], "writes": ["script"], "model": "sonnet", "critic_model": "opus",
               "max_rounds": 3, "gate": True},
    "log": {"reads": ["script"], "writes": ["log_id"], "model": "code", "max_rounds": 1},
}
PASS = '{"lines": [{"line": "hook", "pass": true, "reason": "stops the scroll"}], "vs_previous": null, "vs_top": null}'


def run(argv, root):
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = cli.main(argv, root=root)
    return code, json.loads(buf.getvalue())


class CliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        (root / "pipeline" / "workflows").mkdir(parents=True)
        (root / "pipeline" / "agents.json").write_text(json.dumps(AGENTS))
        (root / "pipeline" / "presets.json").write_text(json.dumps({"select": {"cameras": ["faceless"]}}))
        (root / "pipeline" / "workflows" / "mini.json").write_text(json.dumps({"steps": ["script", "log"]}))
        self.root = root
        os.environ.pop("PIPELINE_CONFIG", None)

    def tearDown(self):
        self.tmp.cleanup()

    def new(self):
        code, made = run(["new", "mini", "--seed", "topic=claude"], self.root)
        self.assertEqual(code, 0)
        return made["id"]

    def test_full_cycle_with_inline_json(self):
        jid = self.new()
        self.assertTrue((self.root / "jobs" / jid / "job.json").exists())
        _, res = run(["record", jid, "script", "--output", '{"script": "s"}', "--critic", PASS], self.root)
        self.assertEqual(res["decision"], "wait")
        _, res = run(["approve", jid, "script", "--by", "chat", "--yes-text", "yes",
                      "--edits", '{"script": "s2"}'], self.root)
        self.assertEqual(res["next"]["agent"], "log")
        _, listed = run(["list", "--due"], self.root)
        self.assertEqual([r["id"] for r in listed], [jid])

    def test_new_refuses_invalid_chain(self):
        code, out = run(["new", "mini"], self.root)
        self.assertEqual(code, 1)
        self.assertIn("needs 'topic'", out["errors"][0])

    def test_errors_are_json_exit_2(self):
        jid = self.new()
        code, out = run(["record", jid, "log", "--output", '{"log_id": "x"}'], self.root)
        self.assertEqual(code, 2)
        self.assertIn("cannot record 'log' now", out["error"])
        code, out = run(["record", jid, "script", "--output", "{bad"], self.root)
        self.assertEqual((code, "inline JSON is not valid" in out["error"]), (2, True))
        code, out = run(["next", "nope"], self.root)
        self.assertEqual(code, 2)

    def test_reject_to_and_where(self):
        jid = self.new()
        run(["record", jid, "script", "--output", '{"script": "s"}', "--critic", PASS], self.root)
        run(["approve", jid, "script", "--by", "chat", "--yes-text", "ok"], self.root)
        _, res = run(["reject", jid, "log", "--notes", "redo the hook", "--to", "script"], self.root)
        self.assertEqual((res["next"]["agent"], res["next"]["feedback"]), ("script", "redo the hook"))
        _, w = run(["where", jid], self.root)
        self.assertIn("running script", w["line"])

    def test_from_job_copies_data_and_custom_workflow_dir(self):
        jid = self.new()
        custom = self.root / "jobs" / "workflows"
        custom.mkdir(parents=True)
        (custom / "only-log.json").write_text(json.dumps({"steps": ["log"]}))
        code, _ = run(["new", "only-log"], self.root)
        self.assertEqual(code, 1)                                   # needs 'script'
        run(["record", jid, "script", "--output", '{"script": "s"}', "--critic", PASS], self.root)
        path = self.root / "jobs" / jid / "job.json"
        job = json.loads(path.read_text(encoding="utf-8"))
        job["data"].update(sent=[{"target": "instagram.reel", "status": "posted"}], published_at="x", post={})
        path.write_text(json.dumps(job), encoding="utf-8")
        code, made = run(["new", "only-log", "--from-job", jid], self.root)
        self.assertEqual(code, 0)
        self.assertFalse((self.root / "pipeline" / "workflows" / "only-log.json").exists())
        data = json.loads((self.root / "jobs" / made["id"] / "job.json").read_text(encoding="utf-8"))["data"]
        self.assertEqual(data["script"], "s")
        for k in ("sent", "published_at", "post"):                 # run keys never copied (E12)
            self.assertNotIn(k, data)

    def test_fail_and_cancel(self):
        jid = self.new()
        _, res = run(["fail", jid, "--reason", "no voice file"], self.root)
        self.assertEqual(res["next"], {"status": "failed", "reason": "no voice file"})
        jid2 = self.new()
        _, res = run(["cancel", jid2], self.root)
        self.assertEqual(res["status"], "cancelled")

    def test_bad_config_is_json_error(self):
        (self.root / "pipeline.config.json").write_text('{"stt": "google"}', encoding="utf-8")
        code, out = run(["list"], self.root)
        self.assertEqual(code, 2)
        self.assertIn("stt 'google'", out["error"])

    def test_argparse_errors_are_json(self):                        # E26
        code, out = run(["record", "x"], self.root)
        self.assertEqual(code, 2)
        self.assertIn("required", out["error"])
        code, out = run(["nope"], self.root)
        self.assertEqual(code, 2)

    def test_no_inline_checks(self):                                  # E7: checks come only from `check`
        jid = self.new()
        code, out = run(["record", jid, "script", "--output", '{"script": "s"}', "--checks", '{"ok": true}'], self.root)
        self.assertEqual(code, 2)
        self.assertIn("unrecognized arguments", out["error"])

    def test_set_dashboard_ids(self):                                # E13
        jid = self.new()
        code, res = run(["set", jid, "scriptId=abc", "briefId=b1"], self.root)
        self.assertEqual((code, res["set"]), (0, {"scriptId": "abc", "briefId": "b1"}))
        code, out = run(["set", jid, "script=hacked"], self.root)
        self.assertEqual(code, 2)
        self.assertIn("belong to pipeline steps", out["error"])
        code, out = run(["set", jid, "noequals"], self.root)
        self.assertEqual(code, 2)

    def test_doctor_runs_without_config(self):
        code, out = run(["doctor"], self.root)
        self.assertEqual(code, 0)
        self.assertIn("checks", out)


if __name__ == "__main__":
    unittest.main()
```
- [ ] Step 2: Run it. Expected: `ModuleNotFoundError`.
- [ ] Step 3: Implement (this is the complete Phase 2 file).
`tools/pipeline/cli.py`:
```python
"""python -m tools.pipeline.cli <command> ...   Every command prints JSON. Every error (bad arguments too)
prints {"error": "..."} and exits 2. JSON arguments (--output, --critic, --edits, --seed-json) take inline JSON
or a file path. This CLI only tracks job state; Claude does the work.

doctor                                  what is installed / missing
validate <workflow> [--seed k=v]...     is the chain complete with these seeds?
new <workflow> [--seed k=v]... [--seed-json J] [--from-job ID]
next <job>                              what to do now
record <job> <agent> --output J [--critic J] [--tokens N]   (code checks come from `check`, never inline)
approve <job> <agent> --by chat|dashboard|cli --yes-text "owner's words" [--edits J]
reject <job> <agent> --notes s [--to <earlier agent>]
set <job> key=value...                  dashboard ids (scriptId, postId, briefId); step-owned keys refused
fail <job> --reason s    cancel <job>    list [--due]    where <job>    presets
Added by later tasks: check, video-prep, align, package, release, send-plan, sent, log, yt-slot, health,
winners (Phase 3) and demo (Phase 7)."""
import argparse
import contextlib
import hashlib
import io
import json
import secrets
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from tools.pipeline import doctor as D
from tools.pipeline import job as J
from tools.pipeline.config import ConfigError, default_config, load_config
from tools.pipeline.presets import check_preset, kit_dir, load_presets
from tools.pipeline.workflow import load_json, load_registry, load_workflow, validate

ROOT = Path(__file__).resolve().parents[2]


def _out(obj):
    print(json.dumps(obj, ensure_ascii=False, indent=2))


def json_arg(value):
    """Inline JSON (starts with { or [) or a path to a JSON file."""
    if value is None:
        return None
    text = value.strip()
    if text[:1] in "{[":
        try:
            return json.loads(text)
        except json.JSONDecodeError as e:
            raise ValueError(f"inline JSON is not valid: {e}") from None
    path = Path(value)
    if not path.exists():
        raise ValueError(f"no such file: {value}")
    try:
        return load_json(path)
    except json.JSONDecodeError as e:
        raise ValueError(f"{path.name} is not valid JSON: {e}") from None


RUN_KEYS = ("sent", "published_at", "published", "post", "release", "metrics")   # never copied by --from-job


def output_sha(output):
    """Fingerprint of a maker output: `check` stores it, `record` refuses a different output (E7)."""
    return hashlib.sha256(json.dumps(output, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:16]


class Ctx:
    def __init__(self, root, cfg=None):
        self.root = Path(root)
        self.cfg = cfg or load_config(self.root)
        self.registry = load_registry(self.root / "pipeline" / "agents.json")

    def workflow(self, name):
        for folder in (Path(self.cfg["jobs_dir"]) / "workflows", self.root / "pipeline" / "workflows"):
            if (folder / f"{name}.json").exists():
                return load_workflow(folder / f"{name}.json")
        raise ValueError(f"no workflow '{name}' in {self.cfg['jobs_dir']}/workflows or pipeline/workflows")

    def job_path(self, jid):
        return Path(self.cfg["jobs_dir"]) / jid / "job.json"

    def open(self, jid):
        return J.load(self.job_path(jid))

    def checks_path(self, jid, agent, job):
        n = len(job["history"].get(agent, {}).get("rounds", [])) + 1
        return self.job_path(jid).parent / f"checks-{agent}-r{n}.json"

    def jobs(self):
        return [J.load(p) for p in sorted(Path(self.cfg["jobs_dir"]).glob("*/job.json"))]


def _seed(args, ctx):
    seed = dict(ctx.cfg.get("defaults", {}))
    if args.from_job:
        seed.update({k: v for k, v in ctx.open(args.from_job)["data"].items() if k not in RUN_KEYS})
    seed.update(json_arg(args.seed_json) or {})
    for pair in args.seed or []:
        k, sep, v = pair.partition("=")
        if not sep or not k:
            raise ValueError(f"--seed needs key=value, got '{pair}'")
        seed[k] = v
    return seed


def _new_id(ctx, name):
    while True:
        jid = f"{datetime.now(timezone.utc):%Y%m%d}-{name}-{secrets.token_hex(3)}"
        if not ctx.job_path(jid).exists():
            return jid


class Parser(argparse.ArgumentParser):
    """Argument errors become ValueError, so main() prints them as JSON like every other error."""
    def error(self, message):
        raise ValueError(f"{self.prog}: {message}")


def build_parser():
    ap = Parser(prog="python -m tools.pipeline.cli")
    sub = ap.add_subparsers(dest="cmd", required=True, parser_class=Parser)
    sub.add_parser("doctor")
    for name in ("validate", "new"):
        p = sub.add_parser(name)
        p.add_argument("workflow")
        p.add_argument("--seed", action="append")
        p.add_argument("--seed-json")
        p.add_argument("--from-job")
    sub.add_parser("next").add_argument("job")
    p = sub.add_parser("record")
    p.add_argument("job"); p.add_argument("agent"); p.add_argument("--output", required=True)
    p.add_argument("--critic"); p.add_argument("--tokens", type=int)
    p = sub.add_parser("approve")
    p.add_argument("job"); p.add_argument("agent"); p.add_argument("--by", required=True)
    p.add_argument("--yes-text", required=True); p.add_argument("--edits")
    p = sub.add_parser("reject")
    p.add_argument("job"); p.add_argument("agent"); p.add_argument("--notes", required=True); p.add_argument("--to")
    p = sub.add_parser("fail")
    p.add_argument("job"); p.add_argument("--reason", required=True)
    sub.add_parser("cancel").add_argument("job")
    sub.add_parser("list").add_argument("--due", action="store_true")
    sub.add_parser("where").add_argument("job")
    p = sub.add_parser("set")
    p.add_argument("job"); p.add_argument("pairs", nargs="+", metavar="key=value")
    sub.add_parser("presets")
    # PARSERS-END (Phase 3 tasks add their parsers above this line)
    return ap


def _mutate(ctx, jid, fn):
    """Lock the job, change it, save it atomically, print {result..., next}."""
    path = ctx.job_path(jid)
    with J.locked(path):
        job = J.load(path)
        result = fn(job)
        J.save(job, path)
    result["next"] = J.next_action(job, ctx.registry)
    _out(result)
    return 0


def _checks_for(ctx, job, agent, output):
    """The checks file `check` wrote for this round; refuses a missing file or a changed output (E7)."""
    if not ctx.registry[agent].get("checks"):
        return None
    path = ctx.checks_path(job["id"], agent, job)
    if not path.exists():
        raise ValueError(f"{agent} needs its code checks first: run `check {job['id']} {agent} --output <file>`")
    res = load_json(path)
    if res.get("output_sha") != output_sha(output):
        raise ValueError(f"the output changed after `check` ({path.name}): run check again on this output")
    return res


def _pairs(pairs):
    out = {}
    for pair in pairs:
        k, sep, v = pair.partition("=")
        if not sep or not k:
            raise ValueError(f"set needs key=value, got '{pair}'")
        out[k] = v
    return out


def run(args, root, ctx=None):
    if args.cmd == "doctor":
        cfg, err = None, None
        try:
            cfg = load_config(root)
        except ConfigError as e:
            err = str(e)
        table = D.rows(cfg_error=err, cfg=cfg)
        _out({"ok_for_pipeline": D.ok_for_pipeline(table), "checks": table})
        return 0
    ctx = ctx or Ctx(root)
    if args.cmd in ("validate", "new"):
        wf = ctx.workflow(args.workflow)
        seed = _seed(args, ctx)
        errors = validate(wf, ctx.registry, seed_keys=seed.keys())
        if "render" in wf["steps"] or "storyboard" in wf["steps"]:
            errors += check_preset(load_presets(ctx.root, ctx.cfg), seed.get("preset"), seed.get("camera"), wf["steps"])
        if errors or args.cmd == "validate":
            _out({"ok": not errors, "errors": errors})
            return 1 if errors else 0
        jid = _new_id(ctx, wf["name"])
        job = J.new_job(wf, seed, jid, max_calls=ctx.cfg["max_subagent_calls"])
        J.save(job, ctx.job_path(jid))
        _out({"id": jid, "path": str(ctx.job_path(jid)), "next": J.next_action(job, ctx.registry)})
        return 0
    elif args.cmd == "list":
        rows = []
        for job in ctx.jobs():
            nxt = J.next_action(job, ctx.registry)
            if args.due and nxt["status"] != "run":
                continue
            rows.append({"id": job["id"], "workflow": job["workflow"], "status": job["status"], "next": nxt})
        _out(rows)
        return 0
    elif args.cmd == "presets":
        _out(load_presets(ctx.root, ctx.cfg))
        return 0
    elif args.cmd == "next":
        _out(J.next_action(ctx.open(args.job), ctx.registry))
        return 0
    elif args.cmd == "where":
        _out({"line": J.where_line(ctx.open(args.job), ctx.registry)})
        return 0
    elif args.cmd == "record":
        output = json_arg(args.output)
        return _mutate(ctx, args.job, lambda job: {"decision": J.record(
            job, ctx.registry, args.agent, output, checks=_checks_for(ctx, job, args.agent, output),
            critic=json_arg(args.critic), tokens=args.tokens)})
    elif args.cmd == "approve":
        edits = json_arg(args.edits)

        def do(job):
            if edits and "post" in edits:               # caption change at release: re-check, never rewind (E14)
                from tools.pipeline import checks as K
                res = K.run("package", {"post": edits["post"]}, job, ctx.cfg, ctx.root)
                if not res["ok"]:
                    raise ValueError(f"edited post fails the package checks: {res['failures']}")
            return {"status": J.approve(job, ctx.registry, args.agent, args.by, args.yes_text, edits=edits)}
        return _mutate(ctx, args.job, do)
    elif args.cmd == "set":
        updates = _pairs(args.pairs)
        return _mutate(ctx, args.job, lambda job: (J.set_data(job, ctx.registry, updates), {"set": updates})[1])
    elif args.cmd == "reject":
        def do(job):
            J.reject(job, ctx.registry, args.agent, args.notes, to=args.to)
            return {"status": job["status"]}
        return _mutate(ctx, args.job, do)
    elif args.cmd == "fail":
        return _mutate(ctx, args.job, lambda job: (J.fail(job, args.reason), {"status": job["status"]})[1])
    elif args.cmd == "cancel":
        return _mutate(ctx, args.job, lambda job: (J.cancel(job), {"status": job["status"]})[1])
    # COMMANDS-END (Phase 3 tasks add their elif branches above this line)
    else:
        raise ValueError(f"unknown command {args.cmd}")


def main(argv=None, root=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        args = build_parser().parse_args(argv)
        return run(args, Path(root or ROOT))
    except SystemExit as e:                              # --help: argparse already printed the text
        return e.code or 0
    except KeyError as e:                                # str(KeyError) wraps the key in quotes
        _out({"error": f"missing key {str(e).strip(chr(39) + chr(34))}"})
        return 2
    except Exception as e:                               # every error is JSON, never a traceback
        _out({"error": str(e) or e.__class__.__name__})
        return 2


if __name__ == "__main__":
    sys.exit(main())
```
- [ ] Step 4: Run `python -m unittest tests.test_pipeline_cli -v` (11 OK), then the whole suite.
- [ ] Step 5: Commit `"Pipeline CLI core: JSON in/out, locks, from-job, set, checks from files only"`.

---

### Task 2.5: Edit style per account, switchable, ask when in doubt (owner's request, 24 Dec 2026)
**Files:** Modify `tools/pipeline/config.py`, `pipeline/CONFIG.md`, `tools/pipeline/presets.py`, `tools/pipeline/job.py`,
`tools/pipeline/cli.py` and their tests.

Every account has its own edit style. An agent never guesses a style: when it is not clear which one is meant, the owner is
asked. When it is clear, nobody is asked.

An edit style = a preset. The owner can switch the style of a reel at any time until something is sent; the script,
the voice and the word clock stay.

**Interfaces:**
- `job.switch_preset(job, registry, name, camera=None)`:
  - the workflow has no `storyboard` step -> `JobError` ("this workflow makes no video");
  - same preset and camera as now -> `JobError` that says so, nothing changes;
  - before `storyboard`: only `data["preset"]` (and `data["camera"]`) change;
  - at or after `storyboard`: change them, then the same rewind as an owner reject to `storyboard` with the note
    "edit style switched from <old> to <new>: plan new stills in the new style". So the later steps lose their rounds and
    approvals, the call budget grows like any owner reject, and a sent, handed-off or queued post refuses the switch;
  - done, failed and cancelled jobs refuse. A refused switch leaves the job exactly as it was.
- `cli style <job> <preset> [--camera faceless|facecam]`: runs `check_preset` for the job's workflow first (unknown style,
  not `pipeline_ready`, wrong camera are refused with the list of ready styles), then `switch_preset` under the lock, and
  prints the usual next action.
- Config key `account_styles` (default `{}`): `{"<account id>": "<preset>"}`. Same strict validation as the other keys.
- `presets.pick_style(presets, cfg, seed, steps)` -> `{"preset": name, "why": "asked"|"account"|"only_one"|"default"}` or
  `{"ask": "style", "reason": text, "choices": [{"name", "description"}]}`. Order, first match wins:
  1. the seed names a style (the owner or an agent asked for it) -> use it;
  2. the account has one in `account_styles` -> use it;
  3. only one ready style fits this workflow and camera -> use it;
  4. the job has no account -> `defaults.preset`;
  5. else -> ask. `defaults.preset` never decides silently for an account that has no style of its own.
  Doubt also covers: a named style that does not exist or is not ready, and an account style that is not ready (the reason
  says which, and the choices are the ready ones). It never falls back to another style by itself.
- `cli new` and `cli validate` use `pick_style` for workflows that make a video. An `ask` result creates no job and prints
  `{"ask": "style", ...}` with exit code 3, so it cannot be mistaken for an error or a success. A created job stores the
  style and `style_why`.
- `cli style` answers a doubtful name the same way (`ask`, exit code 3) and changes nothing. A switch is for that one reel
  only; it never edits `account_styles`.
- `cli presets` adds `"ready": true|false` to every style, so Claude can offer only the ones that work.

**Follow-ups in later tasks:** `video-prep` (3.1/4.2) empties the old kit out of `<job>/video/` before copying the new one,
keeping `assets/voice.wav`; the stills gate message in `sos-pipeline` (6.1) names the current style and the other ready
styles, and "switch to <style>" or "try <style>" in chat runs `cli style`. On `ask`, `sos-pipeline` asks the owner ONE plain
question with the choices (name + one line each), then goes on with the answer. It also asks when a request is vague
("make it cooler", "the other style") or when it is unclear whether a style is for this reel or for the account from now on.
"From now on" is saved in `account_styles`. Agents and subagents (maker, critic) never pick or change a style; they hand the
doubt back to the main session, which asks. `sos-account` (new account setup) asks for the account's style once.

- [ ] Step 1: Tests first: every bullet above (one test per rule of `pick_style`, including each kind of doubt), plus: the new style survives save and load; the old storyboard approval is
  gone after a switch; a switch at the release gate makes a new render, cover and release yes necessary.
- [ ] Step 2: Implement, reusing `reject` for the rewind (no second copy of that logic).
- [ ] Step 3: Commit `"Pipeline: edit style per account, switchable per reel, ask when in doubt"`.

## Phase 3: measured checks and tools (D5, D10, D11, E2-E5, E8, E10, E15-E17, E25)

### Task 3.1: Public specs, the probe schema, `checks.py`, the video folder
**Files:** Create `pipeline/specs/instagram.md`, `pipeline/specs/probe.md`, `tools/pipeline/checks.py`,
`tools/pipeline/video.py`, `tests/test_pipeline_checks.py`, `tests/test_pipeline_video.py`.

**Interfaces:**

Pure functions. Each takes facts and returns `result(failures, **facts)` = `{"ok": bool, "failures": [str],
"facts": {...}}`.
- `check_script(out, cfg, corpus, hook_score, human_verdict, lex, light=False)` fails when:
  - words > `max_words`;
  - the best hook's hookscore < `hookscore_min`;
  - the hooks do not use 3 different formulas;
  - the detector is not PASS (it runs only from `DETECT_MIN_WORDS` = 40 words; shorter texts skip it, because
    `detect.py` answers "too short to judge" below that);
  - there is an em/en dash or slop;
  - there is not exactly one ask;
  - a lead goal has no keyword, or a lead goal with config `dm_route` set has no `dm_message` (E15);
  - originality (difflib ratio) is ≥ `originality_max_ratio` against the corpus.
  - `light=True` checks hooks only (used by the `hooks` agent; `run` merges the job's script into the output so
    "the ask line is in the script" works, E25).
- `check_beats(out, cfg)`, `check_media(facts, kind, cfg)` (rejects recompressed chat copies by bitrate),
  `check_align(res, gaps, peak_db, cfg)`, `check_package(post, script_out, preflight_problems, cfg, workflow=None)` (`demo` skips the DM-spec rule, G3).
- `check_storyboard(rects_by_t, changes, duration, safe, cfg, scenes_duration=None)` (E2, E8): `rects_by_t` =
  `{t: probe list}` or `None` (preset `probe: false`, fact `boxes_measured: false`); `changes` come from
  `scene_changes(parse_scenes(scenes.js))` (shot starts, card ins/outs, phrase starts); `duration` comes from
  ffprobe of the media or `words.json`; a scenes duration more than 0.5 s off the voice fails.
- `check_render(facts, loud, ssims, freezes, blacks, cfg, fps)`: `loud=None` (no audio track) is a failure, not
  an exception (E16). `render_fix(failures) -> None | "remix" | "rewind:storyboard" | "owner"`: the only fix
  that may run before the one re-render.
- `check_cover(rects, crop, cfg)`: `rects=None` = not measured.
- Probe (E2): `parse_probe(items)` accepts only the `pipeline/specs/probe.md` schema (list of `{id, kind:
  caption|text|card, x, y, w, h, font_px}`). `parse_scenes(js)` reads `window.SCENES = {strict JSON};` (a leading
  comment is allowed). `words_duration(words_res)`.

Parsers (tested on captured tool output):
- `parse_box(spec_text, label)` reads `SAFE BOX = x a-b, y c-d` lines from `pipeline/specs/instagram.md`.
  Numbers are loaded from the file, never retyped.
- `parse_ffprobe`, `parse_loudnorm`, `parse_ssim`, `parse_intervals(stderr, "silence"|"black"|"freeze")`,
  `parse_peak`.

Thin wrappers (each takes `cfg` and finds its tool through `env`, E10; a missing tool raises `ToolMissing`):
`have`, `ffprobe`, `loudness`, `intervals`, `peak`, `ssim_at`, `chrome_rects(chrome, html, t)` (loads
`html?t=T&probe=1` headless with `--virtual-time-budget=5000 --dump-dom` and parses `<pre id="probe">`).

Glue:
- `corpus(cfg, jobs, exclude_id, now)`: `originality_corpus` file + the last 30 days of job scripts, never
  `demo` jobs (E20).
- `storyboard_inputs(sb_dir, data, cfg) -> (scenes, duration)`: reads `assets/scenes.js`, writes the root's
  static `data-duration` = `SCENES.duration` into `index.html` (`video.set_duration`, E16), takes the duration
  from ffprobe of `data.media.path` or from `words.json`.
- `run(name, output, job, cfg, root, jobs=(), now=None)` gathers the inputs and calls the right pure check. `name`
  is one of `script`, `script-light`, `beats`, `media`, `storyboard`, `cover`, `render`, `package`. It uses the
  real `ig-reel/hookscore.py`, `ig-human/detect.py` and `slop.json`. Storyboard output is `{"dir", "stills":
  [{"t", "png"}], "contact"}`; the probe runs at every still time unless the preset says `probe: false`. Render
  measures loudness only when there is an audio track.

`video.py` (E16):
- `set_duration(html, seconds)`: rewrites the root `<div id="root" ... data-duration="...">` (ValueError if none).
- `extract_voice_cmd(ffmpeg, src, dst)`: `-vn -ac 2 -ar 48000` WAV, the render's audio track.
- `prepare(job_dir, kit_dir, media_path, cfg, run)`: `<job>/video/` = a copy of the kit (without `*.py`, `*.cjs`)
  + `assets/voice.wav` from the media. The CLI `video-prep` runs it before the storyboard maker.

**Gotcha found while testing:** `detect.py` answers "too short to judge" (REVIEW) for texts under about 40 words.
A real 60-110 word script with numbers and contractions passes; the test uses an 82-word script.
- [ ] Step 1: Write the test.
`tests/test_pipeline_checks.py`:
```python
import json
import subprocess
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from tools.pipeline import checks as K
from tools.pipeline import env
from tools.pipeline.config import DEFAULTS

ROOT = Path(__file__).resolve().parent.parent
CFG = dict(DEFAULTS)
LEX = {"words": [{"find": "delve"}], "phrases": [{"find": "let's face it"}], "structures": []}
LONG = ("I tested 9 free PDF readers on one 300-page report. Seven froze. One didn't. It read all 300 pages in 58 "
        "seconds, pulled out 12 key numbers, and showed the page each one came from. I'd pay for that. It's free up "
        "to 50 files a month. Here's the catch: it won't open scanned pages, so run those through a free OCR first. "
        "I've put all 9, ranked, with the one I'd skip, in a list. Comment PDF and I'll send it.")
SPEC = "SAFE BOX = x 65-1015, y 269-1248 (950 x 979)\nvisible part is the centre 3:4 = x 0-1080, y 240-1680"


def script(**over):
    out = {"hooks": [{"text": "I tested 9 free PDF readers", "formula": "number"},
                     {"text": "Stop paying for PDF summaries", "formula": "command"},
                     {"text": "This free tool reads 300 pages", "formula": "proof"}],
           "script": "I tested 9 free PDF readers. One read 300 pages in a minute. Comment PDF and I send the list.",
           "goal": "lead", "keyword": "PDF",
           "ask": {"type": "comment-keyword", "line": "Comment PDF and I send the list."},
           "post_captions": ["a", "b", "c"], "hashtags": ["#pdf", "#ai", "#tools"]}
    out.update(over)
    return out


def run_script(out, corpus=(), score=70, human="PASS", light=False):
    return K.check_script(out, CFG, list(corpus), lambda t: score, lambda t: human, LEX, light=light)


class ScriptChecks(unittest.TestCase):
    def test_good_lead_script_passes(self):
        res = run_script(script())
        self.assertEqual(res["failures"], [])
        self.assertEqual(res["facts"]["hookscores"], [70, 70, 70])

    def test_word_limit_hookscore_and_detector(self):
        long = script(script=" ".join(["word"] * 120) + " Comment PDF and I send the list.")
        fails = " | ".join(run_script(long, score=40, human="REVIEW")["failures"])
        for bit in ("words (max 110", "hookscore 40", "detect.py says REVIEW"):
            self.assertIn(bit, fails)

    def test_formulas_dashes_slop(self):
        out = script(hooks=[{"text": "a \u2014 b", "formula": "x"}] * 3, post_captions=["let's face it", "b", "c"])
        fails = " | ".join(run_script(out)["failures"])
        self.assertIn("3 different formulas", fails)
        self.assertIn("dash", fails)
        self.assertIn("let's face it", fails)

    def test_goal_keyword_rules(self):
        fails = run_script(script(keyword="pdf"))["failures"]
        self.assertIn("one word, capitals", fails[0])
        reach = script(goal="reach", keyword=None, ask={"type": "loop", "line": "Comment PDF and I send the list."})
        self.assertEqual(run_script(reach)["failures"], [])
        bad_reach = script(goal="reach")
        self.assertIn("reach post: no keyword ask", run_script(bad_reach)["failures"][0])

    def test_two_asks_fail(self):
        out = script(script="Follow me for more. Comment PDF and I send the list.")
        self.assertIn("2 asks", " ".join(run_script(out)["failures"]))

    def test_originality(self):
        res = run_script(script(), corpus=[script()["script"]])
        self.assertIn("too close to an old post", res["failures"][0])

    def test_light_mode_skips_owner_text_checks(self):
        long = script(script=" ".join(["word"] * 200) + " Comment PDF and I send the list.")
        self.assertEqual(run_script(long, human="FLAGGED", light=True)["failures"], [])

    def test_glue_uses_the_real_hookscore_and_detector(self):
        out = script(script=LONG, ask={"type": "comment-keyword", "line": "Comment PDF and I'll send it."})
        job = {"id": "j", "created": "2026-12-20T10:00:00+00:00", "data": {}}
        res = K.run("script", out, job, CFG, ROOT, now=datetime(2026, 12, 20, tzinfo=timezone.utc))
        self.assertEqual(len(res["facts"]["hookscores"]), 3)
        self.assertEqual(res["facts"]["human"], "PASS")                    # 82 words: the detector runs

    def test_detector_skipped_below_40_words(self):                           # E26
        self.assertIsNone(run_script(script(), human="REVIEW")["facts"]["human"])
        self.assertEqual(run_script(script(), human="REVIEW")["failures"], [])

    def test_lead_with_dm_tool_needs_dm_message(self):                        # E15
        cfg = dict(CFG, dm_route="dm-tool")
        fails = K.check_script(script(), cfg, [], lambda t: 70, lambda t: "PASS", LEX)["failures"]
        self.assertIn("needs dm_message", fails[0])
        ok = K.check_script(script(dm_message="Here is the list"), cfg, [], lambda t: 70, lambda t: "PASS", LEX)
        self.assertTrue(ok["ok"])

    def test_hooks_step_merges_the_job_script(self):                          # E25
        job = {"id": "j", "created": "2026-12-20T10:00:00+00:00", "data": {"script": script()["script"]}}
        out = {k: v for k, v in script().items() if k != "script"}
        res = K.run("script-light", out, job, CFG, ROOT, now=datetime(2026, 12, 20, tzinfo=timezone.utc))
        self.assertNotIn("the ask line is not in the script", res["failures"])


class OtherChecks(unittest.TestCase):
    def test_parse_boxes_from_specs(self):
        self.assertEqual(K.parse_box(SPEC, "SAFE BOX"), {"x0": 65, "x1": 1015, "y0": 269, "y1": 1248})
        self.assertEqual(K.parse_box(SPEC, "3:4")["y1"], 1680)
        with self.assertRaises(ValueError):
            K.parse_box("nothing", "SAFE BOX")

    def test_public_specs_file_parses(self):
        text = (ROOT / "pipeline" / "specs" / "instagram.md").read_text(encoding="utf-8")
        self.assertEqual(K.parse_box(text, "SAFE BOX")["y0"], 269)
        self.assertEqual(K.parse_box(text, "3:4")["y0"], 240)

    def test_beats(self):
        ok = {"beats": [{"t": 0, "onscreen": "9 free readers"}, {"t": 1.5, "onscreen": "300 pages"},
                        {"t": 4.5, "onscreen": "free"}]}
        self.assertTrue(K.check_beats(ok, CFG)["ok"])
        slow = {"beats": [{"t": 0, "onscreen": "a"}, {"t": 5, "onscreen": "one two three four five six seven"}]}
        fails = " | ".join(K.check_beats(slow, CFG)["failures"])
        self.assertIn("first 3 s", fails)
        self.assertIn("holds 5", fails)
        self.assertIn("over 6 words", fails)

    def test_media_original_vs_chat_copy(self):
        probe = {"streams": [{"codec_type": "video", "width": 1080, "height": 1920, "bit_rate": "16000000",
                              "avg_frame_rate": "30/1"}, {"codec_type": "audio", "bit_rate": "192000"}],
                 "format": {"duration": "31.2", "tags": {"creation_time": "2026-12-20T09:00:00Z"}}}
        facts = K.parse_ffprobe(probe)
        self.assertEqual((facts["fps"], facts["video_kbps"], facts["audio_kbps"]), (30.0, 16000, 192))
        self.assertTrue(K.check_media(facts, "camera", CFG)["ok"])
        copy = dict(facts, width=480, height=848, video_kbps=900, creation_time=None)
        self.assertEqual(len(K.check_media(copy, "camera", CFG)["failures"]), 3)
        voice_note = {"has_audio": True, "audio_kbps": 32}
        self.assertIn("voice-note copy", K.check_media(voice_note, "voice", CFG)["failures"][0])

    def test_ffmpeg_output_parsers(self):
        loud = 'x\n{\n\t"input_i" : "-14.3",\n\t"input_tp" : "-1.6",\n\t"input_lra" : "5"\n}\n'
        self.assertEqual(K.parse_loudnorm(loud), {"I": -14.3, "TP": -1.6})
        self.assertEqual(K.parse_ssim("[Parsed_ssim_1] SSIM Y:0.95 All:0.931 (11.6)"), 0.931)
        sil = "silence_start: 1.2\nsilence_end: 1.9 | silence_duration: 0.7\nsilence_start: 30.0"
        self.assertEqual(K.parse_intervals(sil, "silence"), [(1.2, 1.9), (30.0, None)])
        self.assertEqual(K.parse_peak("max_volume: -0.4 dB"), -0.4)

    def test_align_lists_silences_and_fails_on_clipping(self):
        res = K.check_align({"words": [{"text": "a"}], "match": 0.9, "wer": 0.1}, [(1.0, 1.6), (2.0, 2.1)], 0.0, CFG)
        self.assertEqual(res["facts"]["silences"], [(1.0, 1.6)])
        self.assertIn("clips", res["failures"][0])

    def test_storyboard_safe_box_and_pace(self):
        safe = K.parse_box(SPEC, "SAFE BOX")
        rects = {"0.5": [{"id": "cap", "kind": "caption", "x": 100, "y": 300, "w": 800, "h": 120}],
                 "6.0": [{"id": "cap", "kind": "caption", "x": 100, "y": 1200, "w": 800, "h": 120},
                         {"id": "bg", "kind": "shape", "x": 0, "y": 0, "w": 1080, "h": 1920}]}
        res = K.check_storyboard(rects, [1.0, 2.5, 4.0, 9.0], 12.0, safe, CFG)
        self.assertEqual(res["failures"], ["cap leaves the safe box at 6.00 s", "the frame holds 5.0 s without a change (max 4.0)"])

    def test_render(self):
        facts = {"width": 1080, "height": 1920, "fps": 30.0, "duration": 38.0}
        good = K.check_render(facts, {"I": -14.2, "TP": -1.5}, {1.0: 0.97}, [], [], CFG, 30)
        self.assertTrue(good["ok"])
        bad = K.check_render(dict(facts, duration=50.0, fps=60.0), {"I": -9.0, "TP": 0.2}, {1.0: 0.5},
                             [(3.0, 8.0)], [(0.0, 0.8)], CFG, 30)
        self.assertEqual(len(bad["failures"]), 7)
        mute = K.check_render(facts, None, {}, [], [], CFG, 30)                # E16: a failure, not a crash
        self.assertEqual(mute["failures"], ["no audio track in the render"])
        self.assertEqual(K.render_fix(mute["failures"]), "remix")
        self.assertEqual(K.render_fix(bad["failures"]), "rewind:storyboard")
        self.assertIsNone(K.render_fix([]))
        self.assertEqual(K.render_fix(["something odd"]), "owner")

    def test_storyboard_without_probe_and_duration_mismatch(self):           # E2 / E8
        safe = K.parse_box(SPEC, "SAFE BOX")
        res = K.check_storyboard(None, [0.5, 2.0, 4.0, 7.0], 9.0, safe, CFG, scenes_duration=12.0)
        self.assertFalse(res["facts"]["boxes_measured"])
        self.assertEqual(res["failures"], ["scenes duration 12.0 s differs from the voice 9.00 s"])

    def test_pace_and_duration_come_from_files(self):                          # E8 / E16
        scenes_js = ('/* example */\nwindow.SCENES = {"duration": 9, "shots": [{"a": 0, "b": 3, "cards": [{"at": 0.1}]},'
                     ' {"a": 3, "b": 9, "cards": [{"at": 0.2, "out": 2}]}], "phrases": [[{"w": "Hi", "s": 0.5}]]};\n')
        with tempfile.TemporaryDirectory() as d:
            sb = Path(d) / "video"
            (sb / "assets").mkdir(parents=True)
            (sb / "assets" / "scenes.js").write_text(scenes_js, encoding="utf-8")
            (sb / "index.html").write_text('<div id="root" data-start="0" data-duration="1"></div>', encoding="utf-8")
            words = Path(d) / "words.json"
            words.write_text(json.dumps({"mode": "phrase", "lines": [{"text": "a", "start": 0, "end": 8.8}]}))
            scenes, dur = K.storyboard_inputs(sb, {"words": str(words)}, CFG)
            self.assertEqual((scenes["duration"], dur), (9, 8.8))
            self.assertEqual(K.scene_changes(scenes), [0, 0.1, 0.5, 3, 3.2, 5])
            self.assertIn('data-duration="9"', (sb / "index.html").read_text(encoding="utf-8"))
        with self.assertRaises(ValueError):
            K.parse_scenes("window.SCENES = {shots: []};")                    # not JSON: refused

    def test_chrome_probe_output_feeds_the_storyboard_check(self):            # E2: one probe schema
        items = [{"id": "caption", "kind": "caption", "x": 90, "y": 1060, "w": 900, "h": 180, "font_px": 64},
                 {"id": "card-1", "kind": "card", "x": 90, "y": 380, "w": 900, "h": 420, "font_px": 44}]
        dom = '<html><pre id="probe">' + json.dumps(items).replace('"', "&quot;") + "</pre></html>"
        with mock.patch.object(K.subprocess, "run", return_value=mock.Mock(stdout=dom)):
            rects = K.chrome_rects("chrome", "index.html", 1.5)
        res = K.check_storyboard({"1.5": rects}, [0.1, 2.0, 4.0, 6.0], 8.0, K.parse_box(SPEC, "SAFE BOX"), CFG)
        self.assertEqual(res["failures"], [])
        with self.assertRaises(ValueError):
            K.parse_probe([{"id": "x", "kind": "shape", "x": 0, "y": 0, "w": 1, "h": 1, "font_px": 1}])

    def test_cover_crop_and_size(self):
        crop = K.parse_box(SPEC, "3:4")
        rects = [{"id": "title", "kind": "text", "x": 80, "y": 300, "w": 900, "h": 200, "font_px": 120},
                 {"id": "tag", "kind": "text", "x": 80, "y": 1700, "w": 300, "h": 40, "font_px": 24}]
        fails = K.check_cover(rects, crop, CFG)["failures"]
        self.assertEqual(fails, ["tag is cut by the 3:4 grid crop", "tag is 8 px in the grid (min 12): make it bigger"])

    def test_package_matches_script(self):
        post = {"caption": "Comment PDF for the list", "keyword": "PDF", "hashtags": ["#a", "#b", "#c"],
                "dm": {"keyword": "PDF"}, "targets": [{"target": "instagram.reel"}]}
        self.assertTrue(K.check_package(post, {"goal": "lead", "keyword": "PDF"}, [], dict(CFG, dm_route="x"))["ok"])
        fails = K.check_package(dict(post, keyword="LIST", dm=None), {"goal": "lead", "keyword": "PDF"}, [],
                                dict(CFG, dm_route="x"))["failures"]
        self.assertEqual(len(fails), 2)
        demo = dict(post, dm=None)                                         # G3: a demo never has a DM
        self.assertTrue(K.check_package(demo, {"goal": "lead", "keyword": "PDF"}, [], dict(CFG, dm_route="x"),
                                        workflow="demo")["ok"])
        self.assertFalse(K.check_package(demo, {"goal": "lead", "keyword": "PDF"}, [], dict(CFG, dm_route="x"))["ok"])

    @unittest.skipUnless(env.find_tool("ffmpeg") and env.find_tool("ffprobe"), "ffmpeg not installed")
    def test_ffprobe_and_loudness_on_a_generated_clip(self):
        with tempfile.TemporaryDirectory() as d:
            clip = Path(d) / "c.mp4"
            subprocess.run([env.tool("ffmpeg"), "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=1080x1920:rate=30:d=2",
                            "-f", "lavfi", "-i", "sine=frequency=440:duration=2", "-shortest", str(clip)], check=True)
            facts = K.ffprobe(clip)
            self.assertEqual((facts["width"], facts["height"], facts["fps"]), (1080, 1920, 30.0))
            self.assertIn("I", K.loudness(clip))


if __name__ == "__main__":
    unittest.main()
```
`tests/test_pipeline_video.py`:
```python
import tempfile
import unittest
from pathlib import Path

from tools.pipeline import video as V

ROOT = Path(__file__).resolve().parent.parent
KIT = ROOT / ".claude" / "skills" / "sos-select" / "kit"


class Video(unittest.TestCase):
    def test_root_duration_is_written_statically(self):
        html = '<div id="root" data-composition-id="x" data-start="0" data-duration="20" data-width="1080">'
        self.assertIn('data-duration="31.5"', V.set_duration(html, 31.5))
        with self.assertRaises(ValueError):
            V.set_duration("<div id='stage'>", 3)

    def test_voice_is_stereo_48k(self):
        cmd = V.extract_voice_cmd("ffmpeg", "in.mov", "out.wav")
        self.assertEqual(cmd[cmd.index("-ac") + 1], "2")
        self.assertEqual(cmd[cmd.index("-ar") + 1], "48000")
        self.assertIn("-vn", cmd)

    def test_prepare_copies_kit_without_tools_and_extracts(self):
        calls = []
        with tempfile.TemporaryDirectory() as d:
            fake = Path(d) / "bin"
            fake.mkdir()
            (fake / "ffmpeg").write_text("")                  # found through ffmpeg_dir; never run (run is faked)
            out = V.prepare(d, KIT, "voice.m4a", {"ffmpeg_dir": str(fake)},
                            run=lambda c, check: calls.append(c))
            self.assertTrue((Path(out["dir"]) / "index.html").exists())
            self.assertFalse((Path(out["dir"]) / "stt.py").exists())
            self.assertTrue(calls[0][-1].endswith("voice.wav"))
            self.assertTrue(calls[0][0].endswith("ffmpeg"))

if __name__ == "__main__":
    unittest.main()
```
- [ ] Step 2: Run them. Expected: `ModuleNotFoundError`.
- [ ] Step 3: Implement.
`pipeline/specs/instagram.md`:
```markdown
# Instagram specs the checks read (one source: code parses the two box lines below, never retypes them)
Re-check every 3 months. Change a number here and every check follows.

## Reels text safe zone
Source: Meta Ads Guide, "Instagram Reels" video placement (keep text and key elements out of the top 14%,
bottom 35% and sides 6% of a 1080x1920 frame). Used as the working rule for organic reels too.
SAFE BOX = x 65-1015, y 269-1248

## Profile grid crop (reel covers)
The profile grid shows every post as 3:4; a 9:16 cover loses 240 px top and bottom.
GRID 3:4 = x 0-1080, y 240-1680
```
`pipeline/specs/probe.md`:
````markdown
# Probe schema (one schema for every preset, the stills check and the cover check)

A preset page opened with `?probe=1` (and `?t=<seconds>` for a video) writes ONE JSON list into `<pre id="probe">`:

```json
[{"id": "caption", "kind": "caption", "x": 90, "y": 1060, "w": 900, "h": 180, "font_px": 64}]
```

- `id`: the element's `data-probe` value (unique on the page).
- `kind`: `caption` (spoken-word captions), `text` (any other on-screen text) or `card` (a UI card or panel).
  Set with `data-probe-kind`; missing = `text`.
- `x`, `y`, `w`, `h`: the element's box in px of the 1080x1920 frame (`getBoundingClientRect`, rounded).
- `font_px`: the largest font size inside the element (the cover check scales it to grid size).
- Hidden elements (opacity 0, `display: none`, zero size) and elements with no text are left out.

Who reads it: `tools/pipeline/checks.py` `chrome_rects` -> `parse_probe` (refuses anything else) ->
`check_storyboard` (every box inside the SAFE BOX of `instagram.md`) and `check_cover` (inside the 3:4 grid crop,
text big enough at grid size). The public kit ships it in `assets/probe.js` (video and `cover.html`).

A preset that cannot measure boxes sets `"probe": false` in `presets.json`: the box checks are skipped, the pace
and duration checks still run, and the release message says "boxes not measured".
````
`tools/pipeline/video.py`:
```python
"""Video folder of a job (E16): copy the preset kit, extract the voice, keep the root duration static.
`python -m tools.pipeline.cli video-prep <job>` runs prepare() before the storyboard maker starts."""
import re
import shutil
import subprocess
from pathlib import Path

from tools.pipeline import env

ROOT_DURATION = re.compile(r'(<div id="root"[^>]*?data-duration=")([^"]*)(")', re.S)


def set_duration(html, seconds):
    """Write SCENES.duration into the root's static data-duration (HyperFrames reads it before any script runs)."""
    if not ROOT_DURATION.search(html):
        raise ValueError('index.html has no <div id="root" ... data-duration="..."> to set')
    return ROOT_DURATION.sub(lambda m: f"{m.group(1)}{round(float(seconds), 3):g}{m.group(3)}", html, count=1)


def extract_voice_cmd(ffmpeg, src, dst):
    """Stereo 48 kHz WAV of the voice/clip audio: the render's audio track."""
    return [ffmpeg, "-v", "error", "-y", "-i", str(src), "-vn", "-ac", "2", "-ar", "48000", str(dst)]


def prepare(job_dir, kit_dir, media_path, cfg, run=subprocess.run):
    """<job>/video/ = a copy of the kit (kept if it already exists) + assets/voice.wav from the media."""
    video = Path(job_dir) / "video"
    if not video.exists():
        shutil.copytree(kit_dir, video, ignore=shutil.ignore_patterns("*.py", "*.cjs", "__pycache__"))
    wav = video / "assets" / "voice.wav"
    run(extract_voice_cmd(env.tool("ffmpeg", cfg), media_path, wav), check=True)
    return {"dir": str(video), "voice": str(wav)}
```
`tools/pipeline/checks.py`:
```python
"""Measured checks. Code decides pass/fail; the LLM critic never scores these.
Pure functions (parse_*, check_*) take parsed inputs and are unit-tested. The thin wrappers at the bottom call
ffprobe / ffmpeg / headless Chrome (found by tools.pipeline.env) and are skipped in tests when the tool is missing.
A missing tool raises env.ToolMissing: that is a machine problem, never a failed round (E10).
Every check_* returns {"ok": bool, "failures": [plain sentences], "facts": {...}}."""
import difflib
import importlib.util
import json
import re
import subprocess
from pathlib import Path

from tools.pipeline import env

CTA = re.compile(r"\b(comment|follow (?:me|us|for)|save this|subscribe|link in (?:bio|description)|dm me|"
                 r"share this|tag (?:a|your|someone))\b", re.I)
WORD = re.compile(r"[\w'’-]+", re.U)
ASK_TYPES = ("comment-keyword", "save", "follow", "loop")
KEYWORD = re.compile(r"^[A-Z0-9]{2,20}$")
DETECT_MIN_WORDS = 40          # detect.py says "too short to judge" below this: skipped, not failed
PROBE_KINDS = ("caption", "text", "card")
PROBE_KEYS = ("id", "kind", "x", "y", "w", "h", "font_px")


def result(failures, **facts):
    return {"ok": not failures, "failures": failures, "facts": facts}


# ---------- parsers (pure) ----------
def parse_box(spec_text, label):
    """Read 'LABEL = x A-B, y C-D' from a specs markdown (the one source; never retyped in code)."""
    m = re.search(re.escape(label) + r"\s*=\s*x\s*(\d+)\s*-\s*(\d+),\s*y\s*(\d+)\s*-\s*(\d+)", spec_text)
    if not m:
        raise ValueError(f"specs file has no line '{label} = x A-B, y C-D'")
    x0, x1, y0, y1 = map(int, m.groups())
    return {"x0": x0, "x1": x1, "y0": y0, "y1": y1}


def parse_probe(items):
    """The one probe schema (pipeline/specs/probe.md): a list of {id, kind, x, y, w, h, font_px}."""
    if not isinstance(items, list):
        raise ValueError("probe output must be a list (pipeline/specs/probe.md)")
    for it in items:
        missing = [k for k in PROBE_KEYS if k not in it]
        if missing or it["kind"] not in PROBE_KINDS:
            raise ValueError(f"probe item {it.get('id')!r} breaks pipeline/specs/probe.md (missing {missing}, "
                             f"kind {it.get('kind')!r})")
    return items


def parse_scenes(js_text):
    """scenes.js = `window.SCENES = <JSON>;` (JSON on purpose, so code can measure it, E8)."""
    body = js_text.strip()
    body = re.sub(r"^(/\*.*?\*/\s*)*", "", body, flags=re.S)
    m = re.match(r"window\.SCENES\s*=\s*(\{.*\})\s*;?\s*$", body, re.S)
    if not m:
        raise ValueError("scenes.js must be `window.SCENES = {...JSON...};`")
    return json.loads(m.group(1))


def scene_changes(scenes):
    """Every time something new appears: shot starts, card ins/outs, caption phrase starts."""
    times = set()
    for shot in scenes.get("shots", []):
        times.add(shot["a"])
        for c in shot.get("cards", []):
            times.add(shot["a"] + c.get("at", 0))
            if c.get("out") is not None:
                times.add(shot["a"] + c["out"])
    for ph in scenes.get("phrases", []):
        if ph:
            times.add(ph[0]["s"])
    return sorted(round(t, 3) for t in times)


def words_duration(words_res):
    items = words_res.get("words") or words_res.get("lines") or []
    return max((float(w["end"]) for w in items), default=None)


def parse_ffprobe(obj):
    streams = obj.get("streams", [])
    v = next((s for s in streams if s.get("codec_type") == "video"), None)
    a = next((s for s in streams if s.get("codec_type") == "audio"), None)
    fmt = obj.get("format", {})

    def kbps(s):
        return round(int(s["bit_rate"]) / 1000) if s and s.get("bit_rate") else None

    fps = None
    if v and v.get("avg_frame_rate", "0/0") != "0/0":
        n, d = v["avg_frame_rate"].split("/")
        fps = round(int(n) / int(d), 2)
    tags = {**(fmt.get("tags") or {}), **((v or {}).get("tags") or {})}
    return {"width": v and v.get("width"), "height": v and v.get("height"), "fps": fps,
            "duration": float(fmt["duration"]) if fmt.get("duration") else None,
            "video_kbps": kbps(v), "audio_kbps": kbps(a) or (kbps(fmt) if not v else None),
            "creation_time": tags.get("creation_time"), "has_video": v is not None, "has_audio": a is not None}


def parse_loudnorm(stderr):
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", stderr, re.S)
    if not m:
        raise ValueError("no loudnorm JSON in ffmpeg output")
    d = json.loads(m.group(0))
    return {"I": float(d["input_i"]), "TP": float(d["input_tp"])}


def parse_ssim(stderr):
    m = re.search(r"All:([0-9.]+)", stderr)
    if not m:
        raise ValueError("no SSIM in ffmpeg output")
    return float(m.group(1))


def parse_intervals(stderr, kind):
    """kind = black | freeze | silence -> [(start, end)] from ffmpeg *detect filter lines."""
    starts = [float(x) for x in re.findall(rf"{kind}_start:\s*(-?[0-9.]+)", stderr)]
    ends = [float(x) for x in re.findall(rf"{kind}_end:\s*([0-9.]+)", stderr)]
    return [(s, ends[i] if i < len(ends) else None) for i, s in enumerate(starts)]


def parse_peak(stderr):
    m = re.search(r"max_volume:\s*(-?[0-9.]+) dB", stderr)
    return float(m.group(1)) if m else None


# ---------- checks (pure) ----------
def _slop_hits(text, lex):
    hits = []
    low = text.lower()
    for item in lex.get("words", []) + lex.get("phrases", []):
        if re.search(r"(?<![\w])" + re.escape(item["find"].lower()) + r"(?![\w])", low):
            hits.append(item["find"])
    for item in lex.get("structures", []):
        if re.search(item["regex"], text, re.M):
            hits.append(item["name"])
    return hits


def check_script(out, cfg, corpus, hook_score, human_verdict, lex, light=False):
    """light=True is the from-video hooks step: the spoken script is the owner's, so no length/human/originality."""
    f = []
    hooks = out.get("hooks", [])
    script = out.get("script", "")
    words = len(WORD.findall(script))
    scores = [round(hook_score(h["text"]), 1) for h in hooks]
    if not light and words > cfg["max_words"]:
        f.append(f"script has {words} words (max {cfg['max_words']} for {cfg['max_video_seconds']} s)")
    if len(hooks) != 3 or len({h.get("formula") for h in hooks}) != 3:
        f.append("need 3 hooks with 3 different formulas")
    if not scores or max(scores) < cfg["hookscore_min"]:
        f.append(f"best hookscore {max(scores or [0])} is under {cfg['hookscore_min']}: write 3 more hooks")
    verdict = None if light or words < DETECT_MIN_WORDS else human_verdict(script)
    if verdict is not None and verdict != "PASS":
        f.append(f"detect.py says {verdict}: rewrite the flagged lines (RULES.md humanizer order)")
    texts = [script] + [h["text"] for h in hooks] + list(out.get("post_captions", []))
    if any("\u2014" in t or " \u2013 " in t for t in texts):
        f.append("em or en dash found (RULES.md rule 5)")
    slop = sorted({hit for t in texts for hit in _slop_hits(t, lex)})
    if slop:
        f.append(f"slop words: {', '.join(slop)}")
    ask = out.get("ask") or {}
    if ask.get("type") not in ASK_TYPES or not ask.get("line"):
        f.append(f"exactly one ask needed: ask = {{type: {'|'.join(ASK_TYPES)}, line}}")
    elif ask["line"].strip().lower() not in script.lower():
        f.append("the ask line is not in the script")
    if len(CTA.findall(script)) > 1:
        f.append(f"{len(CTA.findall(script))} asks in the script (one ask per post)")
    goal, kw = out.get("goal"), out.get("keyword")
    if goal == "lead":
        if not kw or not KEYWORD.match(kw):
            f.append("lead post needs a keyword: one word, capitals")
        elif ask.get("type") != "comment-keyword" or kw.lower() not in script.lower():
            f.append(f"keyword {kw} must be the ask and be said in the video")
        if cfg.get("dm_route") and not (out.get("dm_message") or "").strip():
            f.append("lead post with a DM tool needs dm_message (it is shown at the script gate)")
    elif goal == "reach":
        if kw or ask.get("type") == "comment-keyword":
            f.append("reach post: no keyword ask (end on the payoff or the loop)")
    else:
        f.append("goal must be reach or lead")
    if len(out.get("post_captions", [])) != len(hooks):
        f.append("one post caption per hook")
    if len(out.get("hashtags", [])) != 3:
        f.append("exactly 3 hashtags (RULES.md Instagram caption)")
    ratio = max((difflib.SequenceMatcher(None, script.lower(), c.lower()).ratio() for c in corpus), default=0.0)
    if not light and ratio >= cfg["originality_max_ratio"]:
        f.append(f"too close to an old post (similarity {ratio:.2f}, max {cfg['originality_max_ratio']})")
    return result(f, words=words, hookscores=scores, human=verdict, similarity=round(ratio, 2))


def check_beats(out, cfg, hook_window=3.0, onscreen_max_words=6):
    f = []
    beats = sorted(out.get("beats", []), key=lambda b: b["t"])
    times = [b["t"] for b in beats]
    if not any(0 < t <= hook_window for t in times):
        f.append(f"nothing changes in the first {hook_window:.0f} s")
    gaps = [round(b - a, 2) for a, b in zip(times, times[1:])]
    if gaps and max(gaps) > cfg["max_frame_gap_s"]:
        f.append(f"a beat holds {max(gaps)} s (max {cfg['max_frame_gap_s']})")
    long = [b["onscreen"] for b in beats if len(WORD.findall(b.get("onscreen", ""))) > onscreen_max_words]
    if long:
        f.append(f"on-screen text over {onscreen_max_words} words: {long[0]!r}")
    return result(f, beats=len(beats), max_gap=max(gaps) if gaps else None)


def check_media(facts, kind, cfg):
    """Original phone files only: recompressed chat-app copies lose bitrate, size and the creation time."""
    f = []
    if kind == "camera":
        short = min(facts.get("width") or 0, facts.get("height") or 0)
        if short < 1080:
            f.append(f"video is {facts.get('width')}x{facts.get('height')}: send the original file (1080p or more)")
        if (facts.get("video_kbps") or 0) < cfg["min_video_kbps"]:
            f.append(f"video bitrate {facts.get('video_kbps')} kbps is a recompressed copy: send the original file")
        if not facts.get("creation_time"):
            f.append("no creation time in the file: looks like a forwarded copy, send the original")
    elif kind == "voice":
        if not facts.get("has_audio"):
            f.append("no audio stream")
        elif (facts.get("audio_kbps") or 0) < cfg["min_audio_kbps"]:
            f.append(f"audio {facts.get('audio_kbps')} kbps is a voice-note copy: export the original file")
    else:
        f.append(f"media kind must be camera or voice, got {kind!r}")
    return result(f, **facts)


def check_align(res, gaps, peak_db, cfg):
    f = []
    if not res.get("words"):
        f.append("no word times came out of speech-to-text")
    long_gaps = [g for g in gaps if g[1] is not None and g[1] - g[0] >= cfg["silence_min_s"]]
    if peak_db is not None and peak_db >= 0.0:
        f.append(f"audio clips (peak {peak_db} dB): re-export the voice lower")
    return result(f, match=res.get("match"), wer=res.get("wer"), silences=long_gaps, peak_db=peak_db)


def check_storyboard(rects_by_t, changes, duration, safe, cfg, hook_window=3.0, scenes_duration=None):
    """rects_by_t = {t: probe list} measured in Chrome, or None when the preset has no probe (pace only).
    changes come from scenes.js and duration from words.json / ffprobe: never from the maker's own numbers (E8)."""
    f = []
    if scenes_duration is not None and duration is not None and abs(scenes_duration - duration) > 0.5:
        f.append(f"scenes duration {scenes_duration} s differs from the voice {duration:.2f} s")
    for t, rects in sorted((rects_by_t or {}).items(), key=lambda kv: float(kv[0])):
        for r in rects:
            if r["kind"] not in ("caption", "text", "card"):
                continue
            if r["x"] < safe["x0"] or r["x"] + r["w"] > safe["x1"] or r["y"] < safe["y0"] or r["y"] + r["h"] > safe["y1"]:
                f.append(f"{r['id']} leaves the safe box at {float(t):.2f} s")
    times = sorted(set([0.0] + [c for c in changes if 0 <= c <= duration] + [duration]))
    gaps = [round(b - a, 2) for a, b in zip(times, times[1:])]
    if not any(0 < c <= hook_window for c in changes):
        f.append(f"nothing changes in the first {hook_window:.0f} s")
    if gaps and max(gaps) > cfg["max_frame_gap_s"]:
        f.append(f"the frame holds {max(gaps)} s without a change (max {cfg['max_frame_gap_s']})")
    return result(f, probes=len(rects_by_t or {}), boxes_measured=rects_by_t is not None,
                  max_gap=max(gaps) if gaps else None)


def check_render(facts, loud, ssims, freezes, blacks, cfg, fps):
    f = []
    if (facts.get("width"), facts.get("height")) != (1080, 1920):
        f.append(f"video is {facts.get('width')}x{facts.get('height')}, not 1080x1920")
    if facts.get("fps") is None or abs(facts["fps"] - fps) > 0.1:
        f.append(f"video is {facts.get('fps')} fps, the preset says {fps}")
    if facts.get("duration") is None or facts["duration"] > cfg["max_video_seconds"]:
        f.append(f"video is {facts.get('duration')} s (max {cfg['max_video_seconds']})")
    if loud is None:
        f.append("no audio track in the render")
    else:
        if abs(loud["I"] - cfg["lufs_target"]) > cfg["lufs_tolerance"]:
            f.append(f"loudness {loud['I']} LUFS (target {cfg['lufs_target']} +-{cfg['lufs_tolerance']})")
        if loud["TP"] > cfg["true_peak_max"]:
            f.append(f"true peak {loud['TP']} dBTP (max {cfg['true_peak_max']})")
    low = {t: s for t, s in ssims.items() if s < cfg["min_ssim"]}
    if low:
        f.append(f"frames differ from the approved stills at {sorted(low)} s (SSIM under {cfg['min_ssim']})")
    for s, e in freezes:
        if e is None or e - s >= cfg["max_freeze_s"]:
            f.append(f"frozen picture from {s} s")
    for s, e in blacks:
        f.append(f"black frames from {s} s")
    return result(f, **facts, lufs=loud and loud["I"], true_peak=loud and loud["TP"], ssim=ssims)


def render_fix(failures):
    """What may run before the one automatic re-render (E16). Only a fix matched to the failure re-renders:
    loudness/peak/no audio -> re-mix the voice; duration/size/fps/stills mismatch -> back to the storyboard;
    anything else -> stop and show the owner."""
    text = " ".join(failures)
    if not failures:
        return None
    if any(k in text for k in ("not 1080x1920", "fps", " s (max", "approved stills", "frozen", "black frames")):
        return "rewind:storyboard"
    if any(k in text for k in ("loudness", "true peak", "no audio")):
        return "remix"
    return "owner"


def check_cover(rects, crop, cfg, canvas_w=1080):
    """rects = the cover page's probe list, or None when the preset has no probe (nothing measured)."""
    if rects is None:
        return result([], boxes_measured=False)
    f = []
    scale = cfg["grid_tile_px"] / canvas_w
    for r in rects:
        if r["kind"] != "text":
            continue
        if r["y"] < crop["y0"] or r["y"] + r["h"] > crop["y1"] or r["x"] < crop["x0"] or r["x"] + r["w"] > crop["x1"]:
            f.append(f"{r['id']} is cut by the 3:4 grid crop")
        if r.get("font_px", 0) * scale < cfg["cover_min_text_px_grid"]:
            f.append(f"{r['id']} is {r.get('font_px', 0) * scale:.0f} px in the grid "
                     f"(min {cfg['cover_min_text_px_grid']}): make it bigger")
    return result(f, texts=sum(1 for r in rects if r["kind"] == "text"), boxes_measured=True)


def check_package(post, script_out, preflight_problems, cfg, workflow=None):
    """workflow 'demo' never has a DM (post.build_post), so the DM-spec rule is skipped there (G3)."""
    f = list(preflight_problems)
    goal, kw = script_out.get("goal"), script_out.get("keyword")
    caption = post.get("caption", "")
    if post.get("keyword") != kw:
        f.append("package keyword differs from the approved script keyword")
    if goal == "lead":
        if kw and kw not in caption:
            f.append(f"caption does not ask for {kw}")
        if cfg.get("dm_route") and not post.get("dm") and workflow != "demo":
            f.append("lead post needs a DM spec for the comment-to-DM tool")
    if len(post.get("hashtags", [])) != 3:
        f.append("exactly 3 hashtags")
    if not post.get("targets"):
        f.append("no targets")
    return result(f, targets=[t["target"] for t in post.get("targets", [])])


# ---------- thin wrappers (tools via tools.pipeline.env; tests skip them when missing) ----------
def have(tool, cfg=None):
    return env.find_tool(tool, cfg) is not None


def ffprobe(path, cfg=None):
    out = subprocess.run([env.tool("ffprobe", cfg), "-v", "error", "-print_format", "json", "-show_format",
                          "-show_streams", str(path)], capture_output=True, text=True, check=True)
    return parse_ffprobe(json.loads(out.stdout))


def _ffmpeg_stderr(args, cfg=None):
    return subprocess.run([env.tool("ffmpeg", cfg), "-hide_banner", "-nostats"] + args,
                          capture_output=True, text=True).stderr


def loudness(path, cfg=None):
    return parse_loudnorm(_ffmpeg_stderr(["-i", str(path), "-af", "loudnorm=print_format=json", "-f", "null", "-"], cfg))


def intervals(path, kind, cfg):
    filt = {"black": "blackdetect=d=0.5", "freeze": f"freezedetect=d={cfg['max_freeze_s']}",
            "silence": f"silencedetect=n=-35dB:d={cfg['silence_min_s']}"}[kind]
    flag = "-af" if kind == "silence" else "-vf"
    return parse_intervals(_ffmpeg_stderr(["-i", str(path), flag, filt, "-f", "null", "-"], cfg), kind)


def peak(path, cfg=None):
    return parse_peak(_ffmpeg_stderr(["-i", str(path), "-af", "volumedetect", "-f", "null", "-"], cfg))


def ssim_at(video, t, still, cfg=None):
    return parse_ssim(_ffmpeg_stderr(["-ss", str(t), "-i", str(video), "-i", str(still), "-frames:v", "1",
                                      "-lavfi", "[0:v][1:v]scale2ref[a][b];[a][b]ssim", "-f", "null", "-"], cfg))


def chrome_rects(chrome, html, t):
    """Load html?t=<t>&probe=1 headless; the page writes its probe list (pipeline/specs/probe.md) into
    <pre id="probe">."""
    url = Path(html).resolve().as_uri() + f"?t={t}&probe=1"
    dom = subprocess.run([chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--window-size=1080,1920",
                          "--virtual-time-budget=5000", "--dump-dom", url], capture_output=True, text=True,
                         encoding="utf-8", timeout=120).stdout
    m = re.search(r'<pre id="probe">(.*?)</pre>', dom or "", re.S)
    if not m:
        raise ValueError(f"no probe output from {html} at t={t}: does the page support ?probe=1?")
    return parse_probe(json.loads(m.group(1).replace("&quot;", '"').replace("&amp;", "&")))


def skill_module(root, rel):
    spec = importlib.util.spec_from_file_location(Path(rel).stem, Path(root) / rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ---------- glue: gather the inputs for one agent's checks ----------
HOOKSCORE = ".claude/skills/ig-reel/hookscore.py"
DETECT = ".claude/skills/ig-human/detect.py"
SLOP = ".claude/skills/ig-human/slop.json"


def corpus(cfg, jobs, exclude_id, now, days=30):
    texts = json.loads(Path(cfg["originality_corpus"]).read_text(encoding="utf-8-sig")) if cfg.get("originality_corpus") else []
    from tools.pipeline.job import parse_dt
    for j in jobs:
        if j["id"] != exclude_id and j.get("workflow") != "demo" and j["data"].get("script") \
                and (now - parse_dt(j["created"])).days <= days:
            texts.append(j["data"]["script"])
    return texts


def probe_on(root, cfg, job):
    """The job preset's `probe` (missing = true): false = boxes not measured, pace only (E2, F6)."""
    from tools.pipeline.presets import load_presets
    return load_presets(root, cfg).get(job["data"].get("preset"), {}).get("probe", True)


def storyboard_inputs(sb_dir, data, cfg):
    """Pace + duration from the files, never from the maker (E8). Also writes the root data-duration (E16)."""
    from tools.pipeline.video import set_duration
    sb_dir = Path(sb_dir)
    scenes = parse_scenes((sb_dir / "assets" / "scenes.js").read_text(encoding="utf-8-sig"))
    html = sb_dir / "index.html"
    html.write_text(set_duration(html.read_text(encoding="utf-8"), scenes["duration"]), encoding="utf-8")
    words = json.loads(Path(data["words"]).read_text(encoding="utf-8-sig")) if data.get("words") else {}
    media = (data.get("media") or {}).get("path")
    duration = ffprobe(media, cfg)["duration"] if media else words_duration(words)
    return scenes, duration


def run(name, output, job, cfg, root, jobs=(), now=None):
    from datetime import datetime, timezone
    now = now or datetime.now(timezone.utc)
    root = Path(root)
    if name in ("script", "script-light"):
        hs, dt = skill_module(root, HOOKSCORE), skill_module(root, DETECT)
        lex = json.loads((root / SLOP).read_text(encoding="utf-8"))
        out = {**output, "script": job["data"].get("script", "")} if name == "script-light" else output   # E25
        return check_script(out, cfg, corpus(cfg, jobs, job["id"], now), lambda t: hs.run(t)[1],
                            lambda t: dt.run(t, lex)[2], lex, light=name == "script-light")
    if name == "beats":
        return check_beats(output, cfg)
    if name == "media":
        media = output["media"]
        return check_media(ffprobe(media["path"], cfg), media.get("kind"), cfg)
    if name in ("storyboard", "cover"):
        probe = probe_on(root, cfg, job)
        chrome = env.chrome(cfg) if probe else None
        spec = Path(cfg["specs_file"]).read_text(encoding="utf-8")
        if name == "storyboard":
            sb = output["storyboard"]
            scenes, duration = storyboard_inputs(sb["dir"], job["data"], cfg)
            html = Path(sb["dir"]) / "index.html"
            rects = {str(s["t"]): chrome_rects(chrome, html, s["t"]) for s in sb["stills"]} if probe else None
            return check_storyboard(rects, scene_changes(scenes), duration, parse_box(spec, "SAFE BOX"), cfg,
                                    scenes_duration=scenes["duration"])
        cover = output["cover"]
        return check_cover(chrome_rects(chrome, cover["html"], 0) if probe else None, parse_box(spec, "3:4"), cfg)
    if name == "render":
        from tools.pipeline.presets import load_presets
        video = output["video"]
        fps = load_presets(root, cfg).get(job["data"].get("preset"), {}).get("fps", 30)
        stills = (job["data"].get("storyboard") or {}).get("stills", [])
        facts = ffprobe(video, cfg)
        loud = loudness(video, cfg) if facts["has_audio"] else None
        ssims = {s["t"]: ssim_at(video, s["t"], s["png"], cfg) for s in stills}
        return check_render(facts, loud, ssims, intervals(video, "freeze", cfg), intervals(video, "black", cfg),
                            cfg, fps)
    if name == "package":
        from tools.sos.preflight import check as preflight
        post = output["post"]
        problems = preflight({"platform": "instagram", "format": "reel", "caption": post.get("caption", ""),
                              "mediaUrls": [post.get("video") or "pending.mp4"]})
        return check_package(post, job["data"], problems, cfg, workflow=job.get("workflow"))
    raise ValueError(f"unknown checks set '{name}'")
```
- [ ] Step 4: Run them. Expected: 25 tests OK (1 skipped without ffmpeg) + 3 OK.
- [ ] Step 5: Commit `"Pipeline measured checks (D5, E2, E8, E15, E16) + specs + video folder"`.

### Task 3.2: Word alignment
**Files:** Create `tools/pipeline/align.py`, `tests/test_pipeline_align.py`.

**Interfaces:**
- `tokens(text)` gives lowercased words without punctuation. `wer(ref, hyp) -> float`.
- `align_words(script_text, stt_words, min_match) -> {"words": [{"text", "start", "end"}], "match", "wer", "needs_yes"}`.
  - The words are the approved script's words, punctuation kept, timed by the STT words through
    `difflib.SequenceMatcher`.
  - Unmatched runs are spread evenly between their matched neighbours.
  - `needs_yes = match < min_match`, so the owner is asked only then.
- `spread_lines(lines, segments)` gives translated caption lines timed over the speech segments (phrase mode,
  E4): each line gets a share of the spoken words equal to its share of the caption characters, and its start
  and end are the times of those words inside the segments (a pause between segments is never inside a line).
  Segments come from STT (`segments_from_words` for Scribe; whisper's own segments with a word count).
- [ ] Step 1: Write the test.
`tests/test_pipeline_align.py`:
```python
import unittest

from tools.pipeline.align import align_words, spread_lines, wer


def stt(*items):
    return [{"text": t, "start": s, "end": e} for t, s, e in items]


class AlignTest(unittest.TestCase):
    def test_exact_match_keeps_times_and_punctuation(self):
        got = align_words("Free tools. Read PDFs!", stt((" free", 0.0, 0.3), ("tools", 0.3, 0.6),
                                                          ("read", 0.9, 1.1), ("PDFs", 1.1, 1.5)), 0.85)
        self.assertEqual([w["text"] for w in got["words"]], ["Free", "tools.", "Read", "PDFs!"])
        self.assertEqual(got["words"][2]["start"], 0.9)
        self.assertEqual((got["match"], got["wer"], got["needs_yes"]), (1.0, 0.0, False))

    def test_misheard_word_is_spread_between_neighbours(self):
        got = align_words("Claude reads PDFs", stt(("cloud", 0.0, 0.4), ("reads", 0.4, 0.8), ("PDFs", 0.8, 1.2)), 0.5)
        first = got["words"][0]
        self.assertEqual((first["matched"], first["start"], first["end"]), (False, 0.0, 0.4))
        self.assertAlmostEqual(got["wer"], 0.333, places=3)

    def test_low_match_asks_the_owner(self):
        got = align_words("one two three four", stt(("five", 0, 1), ("six", 1, 2)), 0.85)
        self.assertTrue(got["needs_yes"])
        self.assertEqual(len(got["words"]), 4)

    def test_wer(self):
        self.assertEqual(wer(["a", "b", "c"], ["a", "x", "c"]), 0.333)
        self.assertEqual(wer([], []), 0.0)

    def test_translated_lines_follow_spoken_words_and_skip_pauses(self):            # E4
        segs = [{"start": 0.0, "end": 2.0, "words": 4}, {"start": 3.0, "end": 4.0, "words": 2}]
        got = spread_lines(["aaaa", "bb", "cc"], segs)
        self.assertEqual([(g["start"], g["end"]) for g in got], [(0.0, 1.5), (1.5, 3.25), (3.25, 4.0)])
        even = spread_lines(["aa", "bb"], [{"start": 0.0, "end": 1.0, "words": 2}, {"start": 3.0, "end": 4.0, "words": 2}])
        self.assertEqual([(g["start"], g["end"]) for g in even], [(0.0, 1.0), (3.0, 4.0)])   # not in the pause


if __name__ == "__main__":
    unittest.main()
```
- [ ] Step 2: Run it. Expected: `ModuleNotFoundError`.
- [ ] Step 3: Implement.
`tools/pipeline/align.py`:
```python
"""Word clock without a human check: speech-to-text words are matched to the APPROVED script with difflib.
spoken mode: every script word gets the time of its matched spoken word (unmatched words are spread between
neighbours). translated mode (speech in one language, captions in another): each script line gets the time of
the speech segments, spread by length. The owner is asked only when the match is under align_min_match."""
import difflib
import re

TOKEN = re.compile(r"[\w'’]+", re.U)


def tokens(text):
    return [t.lower().strip("'’") for t in TOKEN.findall(text)]


def wer(ref, hyp):
    """Word error rate of hyp against ref (token lists), Levenshtein on words."""
    if not ref:
        return 0.0 if not hyp else 1.0
    prev = list(range(len(hyp) + 1))
    for i, r in enumerate(ref, 1):
        cur = [i]
        for j, h in enumerate(hyp, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (r != h)))
        prev = cur
    return round(prev[-1] / len(ref), 3)


def align_words(script_text, stt_words, min_match):
    """stt_words = [{"text","start","end"}] (word level). Script words keep their punctuation (captions break on it).
    Returns {words: [{text,start,end,matched}], match, wer, needs_yes}."""
    script_raw = [w for w in script_text.split() if tokens(w)]
    ref = [tokens(w)[0] for w in script_raw]
    spoken = [w for w in stt_words if tokens(w["text"])]
    hyp = [tokens(w["text"])[0] for w in spoken]
    sm = difflib.SequenceMatcher(None, ref, hyp, autojunk=False)
    times = [None] * len(ref)
    for a, b, n in sm.get_matching_blocks():
        for k in range(n):
            times[a + k] = (spoken[b + k]["start"], spoken[b + k]["end"])
    out = []
    for i, word in enumerate(script_raw):
        if times[i] is not None:
            out.append({"text": word, "start": round(times[i][0], 3), "end": round(times[i][1], 3), "matched": True})
            continue
        run_start = i
        while run_start > 0 and times[run_start - 1] is None:
            run_start -= 1
        run_end = next((j for j in range(i + 1, len(ref)) if times[j]), len(ref))
        before = times[run_start - 1][1] if run_start > 0 else (spoken[0]["start"] if spoken else 0.0)
        after = times[run_end][0] if run_end < len(ref) else (spoken[-1]["end"] if spoken else before)
        span = max(after - before, 0.0) / (run_end - run_start)
        s = before + span * (i - run_start)
        out.append({"text": word, "start": round(s, 3), "end": round(s + span, 3), "matched": False})
    match = round(sm.ratio(), 3) if ref else 0.0
    return {"words": out, "match": match, "wer": wer(ref, hyp), "needs_yes": match < min_match}


def _seg_words(seg):
    return seg.get("words") if isinstance(seg.get("words"), int) else max(len(seg.get("text", "").split()), 1)


def _time_at(pos, segments, start_of_line):
    """Time of spoken-word position pos. A line START that falls on a segment edge goes to the next segment's
    start (never inside a pause); a line END stays at the end of its segment."""
    acc = 0
    for seg in segments:
        n = _seg_words(seg)
        inside = pos < acc + n if start_of_line else pos <= acc + n
        if inside:
            return seg["start"] + (seg["end"] - seg["start"]) * (pos - acc) / n
        acc += n
    return segments[-1]["end"]


def spread_lines(lines, segments):
    """translated mode (E4): caption lines (caption language) over the speech segments [{"start","end","words"}].
    Each line gets a share of the SPOKEN words equal to its share of the caption text, so lines follow the speech
    and skip the pauses."""
    if not lines or not segments:
        return []
    total_words = sum(_seg_words(s) for s in segments)
    total_chars = sum(max(len(ln), 1) for ln in lines)
    out, pos = [], 0.0
    for ln in lines:
        share = total_words * max(len(ln), 1) / total_chars
        out.append({"text": ln, "start": round(_time_at(pos, segments, True), 3),
                    "end": round(_time_at(pos + share, segments, False), 3)})
        pos += share
    return out
```
- [ ] Step 4: Run it. Expected: 5 tests OK.
- [ ] Step 5: Commit `"Pipeline align: script-timed words, phrase mode (D11)"`.

### Task 3.3: Post, release message, send ledger
**Files:** Create `tools/pipeline/post.py`, `tests/test_pipeline_post.py`.

**Interfaces:**
- `DONE = ("posted", "handed_off")`, `STATUSES = DONE + ("queued", "failed", "sending")`, `HUB = "youtube.hub"`.
- `build_post(data, cfg, workflow=None)` returns `{"caption", "hashtags", "keyword", "dm"|None, "hook", "video", "cover",
  "targets": [{"target", "route"}], "ai_disclosure": {"needed", "parts"}}`.
  - `dm` is set only with a keyword + `dm_route` + `dm_message`.
  - Routes come from `config.route_for`. With config `youtube_plan` set, a `{"target": "youtube.hub", "route":
    "hub"}` target is added: the Posting Hub uploads it (E5).
  - `workflow="demo"` always gives ONE `{"target": "instagram.reel", "route": "manual"}`, no Hub, no DM (F2).
- `hub_item(job)`: the plan item for the Hub: `{"file", "title" (hook, <= 100), "description" (caption), "tags",
  "source": "pipeline", "job", "is_ai_generated"}`. `load_plan(path)`.
- `release_message(job, cfg, now=None, probe=True)` builds the D4 text: a clickable video URI, the cover URI, the
  caption, the DM keyword, where each target goes (the Hub slot comes from `fresh_slot` over the real
  `youtube_plan`, E26, and adds "moves if Instagram is posted after it", G1), the AI label, and "boxes not
  measured" when `probe` is false (the preset's `probe`, `checks.probe_on`; E2, F6). It ends with exactly one
  question:
  "Post it everywhere listed? (yes / tell me what to change)".
- `send_plan(job) -> {"todo": [...], "verify": [...], "waiting": [...]}` (E11, F3): items are the targets plus
  `is_ai_generated`; a target left `sending` goes to `verify` (look it up before anything else), never to `todo`.
  - The Hub target waits (`waiting`, with `until`) while `instagram.reel` is a target that is not yet `posted`
    with a media id; then it carries the Hub `item` and `piece` = `ig-<media id>` (the dashboard id sos-inbox
    would import, so the reel is never in the dashboard twice).
  - Platform items carry `dashboard_status`: `approved` on the composio route, else `handed_off`.
- `pipeline_media_ids(jobs) -> list[str]` (F3): the IG media ids pipeline jobs posted (`cli sent-ids`).
- `caption_hash(caption) -> str` (G2): sha256 of the caption with whitespace collapsed and case folded, 16 hex.
- `skip_import(reel, docs) -> {"skip", "doc", "why"}` (G2): `reel = {"id", "caption"}`; skip when a posts doc with
  `source: "pipeline"` and a yes (`status` approved / posting / posted / handed_off) has the same `captionHash`, or
  its `platformPostId` is the reel's id. Pure code, so the cloud run can use it with no job files. It raises `ValueError` unless the release approval has `approved_at` and `yes_text`.
- `mark_sent(job, target, status, ref=None, error=None, at=None) -> bool` (True when every target is done).
  It replaces the target's entry in the ledger list `job["data"]["sent"]` (`{"target", "status", "id", "error",
  "at"}`), so a repeat is idempotent. Each `posted` sets `published[target]`; the first target's first `posted`
  sets `published_at` (the 24 h results timer starts from it).
- [ ] Step 1: Write the test.
`tests/test_pipeline_post.py`:
```python
import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from tools.pipeline.config import DEFAULTS
from tools.pipeline.post import (HUB, build_post, caption_hash, hub_item, mark_sent, pipeline_media_ids,
                                 release_message, send_plan, skip_import)

PLAN_DIR = tempfile.mkdtemp()
PLAN = str(Path(PLAN_DIR) / "plan.json")
CFG = dict(DEFAULTS, targets=["instagram.reel"], publish_route={"instagram.reel": "composio"},
           dm_route="dm-tool", youtube_plan=PLAN)
DATA = {"topic": "free PDF readers", "hooks": [{"text": "I tested 9 free PDF readers"}, {"text": "Stop paying"}],
        "post_captions": ["Nine readers, one winner. Comment PDF for the list.", "b"],
        "hashtags": ["#pdf", "#ai", "#tools"], "keyword": "PDF", "dm_message": "Here is the list", "dm_link": None,
        "video": "jobs/x/final.mp4", "cover": {"png": "jobs/x/cover.png", "ai_photo": True}}


def job_with_post():
    return {"id": "j1", "data": {**DATA, "post": build_post(DATA, CFG)}, "history": {}}


class PostTest(unittest.TestCase):
    def test_build_post(self):
        post = build_post(DATA, CFG)
        self.assertTrue(post["caption"].endswith("#pdf #ai #tools"))
        self.assertEqual([t["target"] for t in post["targets"]], ["instagram.reel", HUB, "dm.automation"])
        self.assertEqual(post["targets"][1]["route"], "hub")             # the Posting Hub owns YouTube (E5)
        self.assertNotIn(HUB, [t["target"] for t in build_post(DATA, dict(CFG, youtube_plan=None))["targets"]])
        self.assertEqual(post["ai_disclosure"], {"needed": True, "parts": ["cover photo"]})

    def test_owner_picked_hook(self):
        self.assertEqual(build_post({**DATA, "hook_index": 1}, CFG)["hook"], "Stop paying")

    def test_release_message_is_one_question(self):
        msg = release_message(job_with_post(), CFG, now=datetime(2026, 12, 20, 10, 0, tzinfo=timezone.utc))
        self.assertIn("Video: file:", msg)
        self.assertIn("YouTube via the Posting Hub at Sun 20 Dec 18:00", msg)
        self.assertIn("moves if Instagram is posted after it", msg)                # G1
        self.assertNotIn("not measured", msg)
        self.assertIn("DM keyword: PDF", msg)
        self.assertEqual(msg.count("?"), 1)
        self.assertTrue(msg.endswith("(yes / tell me what to change)"))

    def test_release_slot_reads_the_youtube_plan(self):                  # E26: a fresh video already that day
        Path(PLAN).write_text(json.dumps([{"file": "a", "title": "a", "publishAt": "2026-12-20T18:00:00Z",
                                           "fresh": True}]))
        try:
            msg = release_message(job_with_post(), CFG, now=datetime(2026, 12, 20, 10, 0, tzinfo=timezone.utc))
        finally:
            Path(PLAN).unlink()
        self.assertIn("Posting Hub at Mon 21 Dec 18:00", msg)

    def test_release_says_boxes_not_measured(self):                      # E2, F6: from the preset's probe
        j = job_with_post()
        j["data"]["storyboard"] = {"boxes_measured": True}               # a data key no longer decides it
        self.assertIn("boxes not measured", release_message(j, CFG, probe=False))
        self.assertNotIn("not measured", release_message(j, CFG, probe=True))

    def test_demo_post_is_one_manual_reel_whatever_the_config(self):     # F2
        post = build_post(DATA, CFG, workflow="demo")
        self.assertEqual(post["targets"], [{"target": "instagram.reel", "route": "manual"}])
        self.assertIsNone(post["dm"])

    def test_hub_item_shape(self):
        item = hub_item(job_with_post())
        self.assertEqual((item["source"], item["job"], item["is_ai_generated"]), ("pipeline", "j1", True))
        self.assertEqual(item["tags"], ["pdf", "ai", "tools"])


class SendTest(unittest.TestCase):
    def test_nothing_sends_before_the_release_yes(self):
        j = job_with_post()
        with self.assertRaises(ValueError):
            send_plan(j)
        j["history"]["release"] = {"approved": True, "approved_at": "2026-12-20T10:00:00+00:00", "yes_text": ""}
        with self.assertRaises(ValueError):
            send_plan(j)

    def test_ledger_is_idempotent_and_sets_published_at(self):
        j = job_with_post()
        j["history"]["release"] = {"approved": True, "approved_at": "2026-12-20T10:00:00+00:00", "yes_text": "yes post"}
        plan = send_plan(j)
        self.assertEqual(([t["target"] for t in plan["todo"]], plan["verify"]), (["instagram.reel", "dm.automation"], []))
        self.assertEqual([t["target"] for t in plan["waiting"]], [HUB])             # F3: Hub waits for the IG id
        self.assertTrue(all(t["is_ai_generated"] for t in plan["todo"]))           # E26: passed to the hand-off
        self.assertEqual(plan["todo"][0]["dashboard_status"], "approved")          # composio route
        self.assertFalse(mark_sent(j, "instagram.reel", "posted", ref="179", at="2026-12-20T10:05:00+00:00"))
        self.assertEqual(j["data"]["published_at"], "2026-12-20T10:05:00+00:00")
        plan = send_plan(j)
        self.assertEqual([t["target"] for t in plan["todo"]], [HUB, "dm.automation"])
        self.assertEqual((plan["todo"][0]["item"]["source"], plan["todo"][0]["piece"]), ("pipeline", "ig-179"))
        mark_sent(j, HUB, "queued", error="uploadLimitExceeded")
        self.assertIn(HUB, [t["target"] for t in send_plan(j)["todo"]])
        mark_sent(j, HUB, "handed_off", ref="plan.json")
        self.assertTrue(mark_sent(j, "dm.automation", "handed_off"))
        self.assertEqual(send_plan(j), {"todo": [], "verify": [], "waiting": []})
        self.assertEqual(len(j["data"]["sent"]), 3)
        self.assertEqual(j["data"]["published"], {"instagram.reel": "2026-12-20T10:05:00+00:00"})   # per target

    def test_crash_while_sending_means_verify_not_resend(self):          # E11
        j = job_with_post()
        j["history"]["release"] = {"approved": True, "approved_at": "2026-12-20T10:00:00+00:00", "yes_text": "yes"}
        mark_sent(j, "instagram.reel", "sending")
        plan = send_plan(j)
        self.assertEqual([t["target"] for t in plan["verify"]], ["instagram.reel"])
        self.assertNotIn("instagram.reel", [t["target"] for t in plan["todo"]])

    def test_manual_route_hands_off_and_hub_uses_the_posted_id(self):   # F3: no double post on the dashboard
        cfg = dict(CFG, publish_route="manual", dm_route=None)
        j = {"id": "j2", "data": {**DATA, "post": build_post(DATA, cfg)}, "history": {
            "release": {"approved": True, "approved_at": "2026-12-20T10:00:00+00:00", "yes_text": "yes"}}}
        self.assertEqual(send_plan(j)["todo"][0]["dashboard_status"], "handed_off")   # sos-publish never touches it
        mark_sent(j, "instagram.reel", "handed_off")
        self.assertEqual([t["target"] for t in send_plan(j)["waiting"]], [HUB])       # no id yet: Hub waits
        mark_sent(j, "instagram.reel", "posted", ref="M1")                            # the tick's "Posted?" answer
        self.assertEqual(send_plan(j)["todo"][0]["piece"], "ig-M1")
        other = {"data": {"sent": [{"target": "instagram.reel", "status": "handed_off", "id": None}]}}
        self.assertEqual(pipeline_media_ids([j, other, {"data": {}}]), ["M1"])

    def test_cloud_safe_double_post_guard(self):                        # G2: works with no job files
        cap = DATA["post_captions"][0]
        self.assertEqual(caption_hash(cap), caption_hash("  " + cap.upper().replace(" ", "\n ") + " "))
        self.assertNotEqual(caption_hash(cap), caption_hash(cap + "!"))
        doc = {"id": "p1", "source": "pipeline", "status": "handed_off", "captionHash": caption_hash(cap),
               "platformPostId": None}
        self.assertEqual(skip_import({"id": "M9", "caption": cap}, [doc]), {"skip": True, "doc": "p1", "why": "caption hash"})
        by_id = dict(doc, captionHash="x", status="posted", platformPostId="M9")
        self.assertEqual(skip_import({"id": "M9", "caption": "other"}, [by_id])["why"], "media id")
        for d in (dict(doc, source="hub"), dict(doc, status="waiting")):       # not the pipeline's / no yes yet
            self.assertFalse(skip_import({"id": "M9", "caption": cap}, [d])["skip"])
        self.assertFalse(skip_import({"id": "M9", "caption": cap}, [])["skip"])

    def test_unknown_target_or_status(self):
        j = job_with_post()
        with self.assertRaises(ValueError):
            mark_sent(j, "tiktok.video", "posted")
        with self.assertRaises(ValueError):
            mark_sent(j, "instagram.reel", "maybe")


if __name__ == "__main__":
    unittest.main()
```
- [ ] Step 2: Run it. Expected: `ModuleNotFoundError`.
- [ ] Step 3: Implement.
`tools/pipeline/post.py`:
```python
"""Package (code) -> release message (the ONE yes) -> send ledger (idempotent, crash-safe).
Makers never post. Only the send step does, after the release gate holds approved_by/at/yes_text.
YouTube has ONE owner, the Posting Hub (E5): with `youtube_plan` set, the post gets a `youtube.hub` target whose
send = add the fresh item to the plan + write the hub piece (source "pipeline"). The pipeline never uploads."""
import json
from datetime import datetime, timezone
from pathlib import Path

from tools.pipeline.config import parse_tz, route_for
from tools.pipeline.yt_slot import fresh_slot

DONE = ("posted", "handed_off")
STATUSES = DONE + ("queued", "failed", "sending")
HUB = "youtube.hub"


def _ai_parts(data):
    parts = []
    if (data.get("media") or {}).get("ai"):
        parts.append("voice")
    if (data.get("cover") or {}).get("ai_photo"):
        parts.append("cover photo")
    if (data.get("storyboard") or {}).get("ai_images"):
        parts.append("images")
    return parts


def build_post(data, cfg, workflow=None):
    """workflow 'demo' always gets ONE manual instagram.reel target: no Hub item, no DM, whatever the config (F2)."""
    demo = workflow == "demo"
    i = int(data.get("hook_index", 0))
    hook = data["hooks"][i]["text"]
    tags = list(data.get("hashtags", []))
    caption = data["post_captions"][i].rstrip() + ("\n\n" + " ".join(tags) if tags else "")
    kw = data.get("keyword")
    dm = ({"keyword": kw, "message": data.get("dm_message"), "link": data.get("dm_link")}
          if kw and cfg.get("dm_route") and data.get("dm_message") and not demo else None)
    targets = ([{"target": "instagram.reel", "route": "manual"}] if demo else
               [{"target": t, "route": route_for(cfg, t)} for t in cfg["targets"]])
    if cfg.get("youtube_plan") and not demo:
        targets.append({"target": HUB, "route": "hub"})
    if dm:
        targets.append({"target": "dm.automation", "route": cfg["dm_route"]})
    ai = _ai_parts(data)
    return {"caption": caption, "hashtags": tags, "keyword": kw, "dm": dm, "hook": hook,
            "video": data.get("video"), "cover": (data.get("cover") or {}).get("png"), "targets": targets,
            "ai_disclosure": {"needed": bool(ai), "parts": ai}}


def hub_item(job):
    """The fresh-video item the Posting Hub uploads (yt-slot --add takes this shape, see yt_slot.item_errors)."""
    d, post = job["data"], job["data"]["post"]
    return {"file": post["video"], "title": post["hook"][:100], "description": post["caption"],
            "tags": [t.lstrip("#") for t in post["hashtags"]], "source": "pipeline", "job": job["id"],
            "is_ai_generated": post["ai_disclosure"]["needed"]}


def load_plan(path):
    p = Path(path) if path else None
    return json.loads(p.read_text(encoding="utf-8")) if p and p.exists() else []


def _uri(path):
    return Path(path).resolve().as_uri() if path else "(none)"


def release_message(job, cfg, now=None, probe=True):
    """One message, one question: everything the owner needs to say yes once for every platform.
    probe = the preset's `probe` (checks.probe_on): false adds the "boxes not measured" note (F6)."""
    now = now or datetime.now(timezone.utc)
    d, post = job["data"], job["data"]["post"]
    tz = parse_tz(cfg["timezone"])
    where = []
    for t in post["targets"]:
        if t["target"] == HUB:
            plan = load_plan(cfg.get("youtube_plan"))
            slot = fresh_slot(now, plan, tz, cfg["youtube_slot"]["cutoff"], cfg["youtube_slot"]["time"])
            where.append(f"YouTube via the Posting Hub at {slot:%a %d %b %H:%M} ({cfg['timezone']}; yes after "
                         f"{cfg['youtube_slot']['cutoff']} moves it a day; moves if Instagram is posted after it)")
        elif t["target"] == "dm.automation":
            where.append(f"comment-to-DM on '{post['keyword']}' via {t['route']} (follow gate on)")
        else:
            where.append(f"{t['target']} now ({t['route']})")
    ai = post["ai_disclosure"]
    lines = [f"Ready to post: {d.get('topic', job['id'])}",
             f"Video: {_uri(post.get('video'))}",
             f"Cover: {_uri(post.get('cover'))}",
             "Caption:", post["caption"],
             f"DM keyword: {post['keyword'] or 'none (reach post)'}",
             "Goes to: " + "; ".join(where),
             "AI label: " + (f"on ({', '.join(ai['parts'])} made with AI)" if ai["needed"] else "off"),
             *([] if probe else
               ["Note: caption/card boxes not measured (preset has probe: false); pace was checked"]),
             "Post it everywhere listed? (yes / tell me what to change)"]
    return "\n".join(lines)


def send_plan(job):
    """{"todo": targets to send now, "verify": targets left 'sending' by a crash: look the post up on the
    platform first (posted -> `sent --status posted --id`), never send them blind again (E11),
    "waiting": the Hub item until the IG reel is posted WITH its media id (F3): the hub piece is then `ig-<id>`,
    the same id sos-inbox would import, so the dashboard never holds the reel twice}.
    Platform items carry `dashboard_status` for the posts doc: `approved` only on the composio route (sos-publish
    posts it); any other route = `handed_off`, which sos-publish never touches (F3)."""
    h = job["history"].get("release", {})
    if not (h.get("approved") and h.get("approved_at") and h.get("yes_text")):
        raise ValueError("release is not approved yet: nothing may be sent")
    ledger = {s["target"]: s for s in job["data"].get("sent", [])}
    state = {k: s["status"] for k, s in ledger.items()}
    ai = job["data"]["post"]["ai_disclosure"]["needed"]
    names = [t["target"] for t in job["data"]["post"]["targets"]]
    ig = ledger.get("instagram.reel", {})
    ig_id = ig.get("id") if ig.get("status") == "posted" else None
    plan = {"todo": [], "verify": [], "waiting": []}
    for t in job["data"]["post"]["targets"]:
        if state.get(t["target"]) in DONE:
            continue
        item = {**t, "is_ai_generated": ai}
        if t["target"] == HUB:
            if "instagram.reel" in names and not ig_id:
                plan["waiting"].append({**item, "until": "instagram.reel posted with its media id"})
                continue
            item["item"] = hub_item(job)
            item["piece"] = f"ig-{ig_id}" if ig_id else None
        elif t["target"] != "dm.automation":
            item["dashboard_status"] = "approved" if t["route"] == "composio" else "handed_off"
        plan["verify" if state.get(t["target"]) == "sending" else "todo"].append(item)
    return plan


def caption_hash(caption):
    """Stable id of a caption (whitespace and case ignored): the release yes stores it on the pipeline's posts doc,
    so a cloud run with no job files can still tell the reel came from the pipeline (G2)."""
    import hashlib
    norm = " ".join((caption or "").split()).casefold()
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()[:16]


LIVE_DOC = ("approved", "posting", "posted", "handed_off")


def skip_import(reel, docs):
    """sos-inbox 1b3 (cloud and local): never import a new IG reel the pipeline already holds as a posts doc.
    reel = {"id", "caption"}; docs = dashboard posts docs. Skip when a source "pipeline" doc that the owner said yes
    to has the same caption hash, or its platformPostId is the reel's id (G2)."""
    h = caption_hash(reel.get("caption"))
    for d in docs or []:
        if d.get("source") != "pipeline" or d.get("status") not in LIVE_DOC:
            continue
        if reel.get("id") and d.get("platformPostId") == reel["id"]:
            return {"skip": True, "doc": d.get("id"), "why": "media id"}
        if d.get("captionHash") == h:
            return {"skip": True, "doc": d.get("id"), "why": "caption hash"}
    return {"skip": False, "doc": None, "why": None}


def pipeline_media_ids(jobs):
    """IG media ids the pipeline posted: sos-inbox 1b3 skips importing these (`cli sent-ids`, F3)."""
    return sorted({s["id"] for j in jobs for s in (j.get("data") or {}).get("sent", [])
                   if s["target"].startswith("instagram.") and s["status"] == "posted" and s.get("id")})


def mark_sent(job, target, status, ref=None, error=None, at=None):
    """Ledger write. Call with status 'sending' right BEFORE each platform call, then the real result."""
    if status not in STATUSES:
        raise ValueError(f"status must be one of {STATUSES}")
    targets = [t["target"] for t in job["data"]["post"]["targets"]]
    if target not in targets:
        raise ValueError(f"'{target}' is not a target of this post: {targets}")
    at = at or datetime.now(timezone.utc).isoformat(timespec="seconds")
    ledger = [s for s in job["data"].get("sent", []) if s["target"] != target]
    ledger.append({"target": target, "status": status, "id": ref, "error": error, "at": at})
    job["data"]["sent"] = ledger
    if status == "posted":
        job["data"].setdefault("published", {})[target] = at
        if target == targets[0] and not job["data"].get("published_at"):
            job["data"]["published_at"] = at
    return all(any(s["target"] == t and s["status"] in DONE for s in ledger) for t in targets)
```
- [ ] Step 4: Run it. Expected: 13 tests OK.
- [ ] Step 5: Commit `"Pipeline post: release message (D4), crash-safe send plan + ledger (D3, E11), Hub item (E5)"`.

### Task 3.4: YouTube slot rule for the Posting Hub (D10, E5)
**Files:** Create `tools/pipeline/yt_slot.py`, `tests/test_pipeline_yt_slot.py`.

**Interfaces:**
- `aware(dt, what)` raises `ValueError` on a naive datetime. Naive times are refused everywhere here.
- `fresh_slot(approved_at, plan, tz, cutoff="16:00", slot="18:00") -> datetime`:
  - a yes before the cutoff gives today at the slot time; otherwise tomorrow;
  - a day that already has a fresh video is skipped (max one fresh video per day; `taken_fresh(plan, tz)` gives
    those dates).
- `displace(plan, slot_dt, tz) -> list[{"file", "from", "to"}]`:
  - a repost at that exact slot moves to the END: the first slot-time day after the last plan item;
  - other times of day (e.g. 12:30) are never moved.
- `add_fresh(plan, item, slot_dt, tz)` inserts the fresh item at index 0 with `"fresh": true`, so the Hub's
  `upload --limit 1` takes it first. Idempotent per job (F7): when `fresh_of(plan, item["job"])` finds the job's
  item, nothing changes and it returns `[]`.
- `reschedules(moved, ledger) -> list[{"file", "video_id", "to", "cmd"}]` (F8): the displaced reposts that are
  already uploaded (in `yt_upload`'s ledger `{file: {"id", "publishAt"}}`), each with its
  `python -m tools.sos.yt_upload reschedule <id> <to> --yes` command.
- `item_errors(item) -> list[str]` (E26): the `--add` shape. `file` and `title` (<= 100 characters) required;
  optional `description`, `tags` (list), `lang`, `playlist`, `source`, `job`, `is_ai_generated` (bool);
  `publishAt` and `fresh` are set here, never by the caller; unknown keys are refused.
- `retry_slot(plan, file, now, tz, cutoff, slot, min_lead=1 h) -> datetime|None` (E5): after
  `uploadLimitExceeded` the Hub keeps the slot when it is at least 1 h away; else it re-slots the fresh item from
  now (other fresh days stay taken). None = kept.
- `zulu(dt)` gives `YYYY-MM-DDTHH:MM:SSZ`.
- `slot_base(approved_at, now) -> datetime` (G1): the later of the two; `yt-slot` passes it to `fresh_slot`, so a
  late manual post never gets a past slot.
- [ ] Step 1: Write the test.
`tests/test_pipeline_yt_slot.py`:
```python
import unittest
from datetime import datetime, timedelta, timezone

from tools.pipeline.yt_slot import (add_fresh, displace, fresh_slot, item_errors, reschedules, retry_slot,
                                    slot_base, taken_fresh)

TZ = timezone(timedelta(hours=5, minutes=30))     # tests use a fixed offset: no tz database needed


def utc(*a):
    return datetime(*a, tzinfo=timezone.utc)


def item(name, iso, **kw):
    return {"file": name, "title": name, "publishAt": iso, **kw}


class SlotTest(unittest.TestCase):
    def test_before_cutoff_same_day(self):                       # 10:00 UTC = 15:30 local
        self.assertEqual(fresh_slot(utc(2026, 12, 20, 10, 0), [], TZ), datetime(2026, 12, 20, 18, 0, tzinfo=TZ))

    def test_after_cutoff_next_day(self):                         # 11:00 UTC = 16:30 local
        self.assertEqual(fresh_slot(utc(2026, 12, 20, 11, 0), [], TZ), datetime(2026, 12, 21, 18, 0, tzinfo=TZ))

    def test_one_fresh_video_a_day(self):
        plan = [item("old", "2026-12-21T12:30:00Z", fresh=True)]   # 18:00 local on the 21st
        self.assertEqual(taken_fresh(plan, TZ), {datetime(2026, 12, 21).date()})
        self.assertEqual(fresh_slot(utc(2026, 12, 20, 11, 0), plan, TZ), datetime(2026, 12, 22, 18, 0, tzinfo=TZ))

    def test_late_manual_post_never_gets_a_past_slot(self):       # G1: base = max(yes, now)
        yes = datetime(2026, 12, 20, 15, 0, tzinfo=TZ)              # yes yesterday 15:00 (before the cutoff)
        now = datetime(2026, 12, 21, 20, 0, tzinfo=TZ)              # the IG post is done by hand today 20:00
        slot = fresh_slot(slot_base(yes, now), [], TZ)
        self.assertEqual(slot, datetime(2026, 12, 22, 18, 0, tzinfo=TZ))
        self.assertGreater(slot, now)
        self.assertEqual(slot_base(now, yes), now)

    def test_refuses_naive_times(self):
        with self.assertRaises(ValueError):
            fresh_slot(datetime(2026, 12, 20, 10, 0), [], TZ)
        with self.assertRaises(ValueError):
            taken_fresh([item("x", "2026-12-21T12:30:00", fresh=True)], TZ)


class DisplaceTest(unittest.TestCase):
    def plan(self):
        return [item("r1", "2026-12-21T12:30:00Z"),     # 18:00 local on the 21st -> moves
                item("r2", "2026-12-21T07:00:00Z"),     # 12:30 local -> stays
                item("r3", "2026-12-25T12:30:00Z")]     # last item, 18:00 on the 25th

    def test_slot_repost_moves_to_end_no_cascade(self):
        plan = self.plan()
        moved = displace(plan, datetime(2026, 12, 21, 18, 0, tzinfo=TZ), TZ)
        self.assertEqual(moved, [{"file": "r1", "from": "2026-12-21T12:30:00Z", "to": "2026-12-26T12:30:00Z"}])
        self.assertEqual(plan[1]["publishAt"], "2026-12-21T07:00:00Z")
        self.assertEqual(plan[2]["publishAt"], "2026-12-25T12:30:00Z")

    def test_nothing_to_move(self):
        self.assertEqual(displace(self.plan(), datetime(2026, 12, 22, 18, 0, tzinfo=TZ), TZ), [])

    def test_add_fresh_goes_first(self):
        plan = self.plan()
        add_fresh(plan, {"file": "new.mp4", "title": "New"}, datetime(2026, 12, 21, 18, 0, tzinfo=TZ), TZ)
        self.assertEqual((plan[0]["file"], plan[0]["fresh"], plan[0]["publishAt"]), ("new.mp4", True, "2026-12-21T12:30:00Z"))
        self.assertEqual(plan[1]["publishAt"], "2026-12-26T12:30:00Z")


    def test_add_fresh_is_idempotent_per_job(self):                       # F7: a re-run adds nothing
        plan = self.plan()
        slot = datetime(2026, 12, 21, 18, 0, tzinfo=TZ)
        self.assertEqual(len(add_fresh(plan, {"file": "new.mp4", "title": "New", "job": "j1"}, slot, TZ)), 1)
        before = [dict(p) for p in plan]
        self.assertEqual(add_fresh(plan, {"file": "new.mp4", "title": "New", "job": "j1"}, slot, TZ), [])
        self.assertEqual(plan, before)

    def test_uploaded_displaced_repost_gets_a_reschedule(self):           # F8
        moved = [{"file": "r1", "from": "2026-12-21T12:30:00Z", "to": "2026-12-26T12:30:00Z"},
                 {"file": "r9", "from": "2026-12-21T12:30:00Z", "to": "2026-12-27T12:30:00Z"}]
        got = reschedules(moved, {"r1": {"id": "VID1", "publishAt": "2026-12-21T12:30:00Z"}})
        self.assertEqual(got, [{"file": "r1", "video_id": "VID1", "to": "2026-12-26T12:30:00Z",
                                "cmd": "python -m tools.sos.yt_upload reschedule VID1 2026-12-26T12:30:00Z --yes"}])


class HubTest(unittest.TestCase):
    def test_add_item_shape(self):                                         # E26: --add shape is defined
        self.assertEqual(item_errors({"file": "a.mp4", "title": "A", "tags": ["x"], "is_ai_generated": False}), [])
        errs = item_errors({"file": "a.mp4", "publishAt": "2026-12-20T12:30:00Z", "colour": 1, "tags": "x"})
        self.assertEqual(len(errs), 4)                                     # no title, publishAt, unknown, tags type
        self.assertIn("100", item_errors({"file": "a", "title": "x" * 101})[0])

    def test_retry_reslots_only_when_under_an_hour(self):                  # E5: after uploadLimitExceeded
        plan = [item("new.mp4", "2026-12-20T12:30:00Z", fresh=True), item("r1", "2026-12-22T12:30:00Z")]
        self.assertIsNone(retry_slot(plan, "new.mp4", utc(2026, 12, 20, 10, 0), TZ))    # 2.5 h away: kept
        new = retry_slot(plan, "new.mp4", utc(2026, 12, 20, 12, 0), TZ)                # 30 min away: re-slot
        self.assertEqual(new, datetime(2026, 12, 21, 18, 0, tzinfo=TZ))
        self.assertEqual(plan[0]["publishAt"], "2026-12-21T12:30:00Z")
        with self.assertRaises(ValueError):
            retry_slot(plan, "nope.mp4", utc(2026, 12, 20, 12, 0), TZ)


if __name__ == "__main__":
    unittest.main()
```
- [ ] Step 2: Run it. Expected: `ModuleNotFoundError`.
- [ ] Step 3: Implement.
`tools/pipeline/yt_slot.py`:
```python
"""YouTube slot for a FRESH video (the owner's rule, kept generic through config `youtube_slot` + `timezone`):
approved before `cutoff` (local) -> `time` the same day, else the next day; max ONE fresh video a day.
A repost already at that day's `time` moves to the END of the plan (after its last item; no cascade);
reposts at other times (e.g. 12:30) stay. The fresh item goes FIRST in the plan, so it uploads before that
day's repost batch. Plan = list of {"file","title","publishAt": "...Z", ...}; fresh items carry "fresh": true."""
from datetime import datetime, time, timedelta, timezone


def _hm(text):
    h, m = text.split(":")
    return time(int(h), int(m))


def aware(dt, what):
    if dt.tzinfo is None:
        raise ValueError(f"{what} has no timezone: pass an ISO time with Z or +hh:mm")
    return dt


def at(item):
    return aware(datetime.fromisoformat(item["publishAt"]), f"publishAt of {item.get('file')}")


def zulu(dt):
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def taken_fresh(plan, tz):
    return {at(p).astimezone(tz).date() for p in plan if p.get("fresh")}


def slot_base(approved_at, now):
    """The slot is counted from the later of the release yes and now (G1): a reel posted by hand hours after the
    yes never gets a publishAt in the past."""
    return max(aware(approved_at, "approved_at"), aware(now, "now"))


def fresh_slot(approved_at, plan, tz, cutoff="16:00", slot="18:00"):
    local = aware(approved_at, "approved_at").astimezone(tz)
    day = local.date() if local.time() < _hm(cutoff) else local.date() + timedelta(days=1)
    busy = taken_fresh(plan, tz)
    while day in busy:
        day += timedelta(days=1)
    return datetime.combine(day, _hm(slot), tzinfo=tz)


def displace(plan, slot_dt, tz):
    """Move the repost sitting exactly at slot_dt to the first same-time slot after the plan's last item."""
    hit = [p for p in plan if not p.get("fresh") and at(p) == slot_dt]
    if not hit:
        return []
    last = max(at(p) for p in plan).astimezone(tz)
    slot_t = slot_dt.astimezone(tz).time()
    day = last.date() if last.time() < slot_t else last.date() + timedelta(days=1)
    new = datetime.combine(day, slot_t, tzinfo=tz)
    moved = []
    for p in hit:
        moved.append({"file": p["file"], "from": p["publishAt"], "to": zulu(new)})
        p["publishAt"] = zulu(new)
        new += timedelta(days=1)
    return moved


def fresh_of(plan, job_id):
    """The fresh item a job already put in the plan, or None."""
    return next((p for p in plan if job_id and p.get("fresh") and p.get("job") == job_id), None)


def add_fresh(plan, item, slot_dt, tz):
    """Insert the fresh item first, displacing a repost at the same time. Returns the moves.
    Idempotent per job (F7): a job that already has its fresh item in the plan changes nothing."""
    if fresh_of(plan, item.get("job")):
        return []
    moved = displace(plan, slot_dt, tz)
    plan.insert(0, {**item, "publishAt": zulu(slot_dt), "fresh": True})
    return moved


ITEM_KEYS = {"file": str, "title": str, "description": str, "tags": list, "lang": str, "playlist": str,
             "source": str, "job": str, "is_ai_generated": bool}


def item_errors(item):
    """Shape of a `yt-slot --add` item: file + title required (title <= 100 chars), the rest optional.
    publishAt and fresh are set here, never by the caller."""
    if not isinstance(item, dict):
        return ["--add must be a JSON object"]
    errs = [f"--add needs '{k}'" for k in ("file", "title") if not item.get(k)]
    errs += [f"--add '{k}' is set by yt-slot, not by you" for k in ("publishAt", "fresh") if k in item]
    errs += [f"--add has unknown key '{k}'" for k in item if k not in ITEM_KEYS and k not in ("publishAt", "fresh")]
    errs += [f"--add '{k}' must be {t.__name__}" for k, t in ITEM_KEYS.items() if k in item and not isinstance(item[k], t)]
    if isinstance(item.get("title"), str) and len(item["title"]) > 100:
        errs.append("--add title is over 100 characters (YouTube limit)")
    return errs


def retry_slot(plan, file, now, tz, cutoff="16:00", slot="18:00", min_lead=timedelta(hours=1)):
    """After uploadLimitExceeded: keep the fresh item's slot if it is >= 1 h away, else re-slot it from now
    (the other fresh days stay taken). Returns the new datetime, or None when the slot was kept."""
    item = next((p for p in plan if p["file"] == file and p.get("fresh")), None)
    if item is None:
        raise ValueError(f"no fresh item '{file}' in the plan")
    if at(item) - aware(now, "now") >= min_lead:
        return None
    others = [p for p in plan if p is not item]
    new = fresh_slot(now, others, tz, cutoff, slot)
    item["publishAt"] = zulu(new)
    return new


def reschedules(moved, ledger):
    """Displaced reposts that are ALREADY on YouTube (in yt_upload's ledger {file: {"id", "publishAt"}}) must be
    moved there too: one `yt_upload reschedule` each (F8). Not-yet-uploaded ones just upload at the new time."""
    out = []
    for m in moved:
        vid = (ledger.get(m["file"]) or {}).get("id")
        if vid:
            out.append({"file": m["file"], "video_id": vid, "to": m["to"],
                        "cmd": f"python -m tools.sos.yt_upload reschedule {vid} {m['to']} --yes"})
    return out
```
- [ ] Step 4: Run it. Expected: 12 tests OK.
- [ ] Step 5: Commit `"yt_slot: release-yes slot, displace to end, one fresh per day, --add shape, retry slot (D10, E5)"`.

### Task 3.5: Health, log lines, the best past winner
**Files:** Create `tools/pipeline/health.py`, `tests/test_pipeline_health.py`.

**Interfaces:**
- `agent_health(jobs) -> [{"agent", "runs", "avgScore", "roundsPerRun", "keptBest", "rejects", "overruleRate"}]`.
  `overruleRate` = owner rejects of critic-passed rounds / critic-judged runs.
- `job_costs(jobs) -> [{"job", "workflow", "calls", "maxCalls", "tokens"}]`.
- `log_line(job, now_iso)` gives one JSON line with the job, workflow, account, topic, string `winner`, `outputs`
  (script text, storyboard contact path, cover png), `sent`, `metrics`, `verdict`, `lessons`.
- `top_winners(lines, agent, account=None, n=1)` gives the best past output(s) by `verdict.score`. The critic's
  `vs_top` compares against the single best (n=1, E26); `cli winners --n 3` lists more for the owner.
- [ ] Step 1: Write the test.
`tests/test_pipeline_health.py`:
```python
import unittest

from tools.pipeline.health import agent_health, job_costs, log_line, top_winners


def job(hist, data=None, calls=4):
    return {"id": "j", "workflow": "w", "calls": calls, "max_calls": 8,
            "data": data or {"topic": "t", "winner": 2}, "history": hist}


class HealthTest(unittest.TestCase):
    def test_worst_agent_first_and_overrule_rate(self):
        hist = {"script": {"rounds": [{"score": 5, "critic": {}, "passed": False, "tokens": 900},
                                      {"score": 5, "critic": {}, "passed": False, "tokens": 800}],
                           "result": "kept_best"},
                "cover": {"rounds": [{"score": 10, "critic": {}, "passed": True}], "result": "pass",
                          "rejected": [{"score": 10, "critic": {}, "passed": True}], "rejects": 1, "overruled": 1}}
        rows = agent_health([job(hist)])
        self.assertEqual(rows[0]["agent"], "script")
        cover = next(r for r in rows if r["agent"] == "cover")
        self.assertEqual((cover["rejects"], cover["overruleRate"]), (1, 0.5))
        self.assertEqual(job_costs([job(hist)])[0]["tokens"], 1700)

    def test_log_line_carries_results_and_string_winner(self):
        line = log_line(job({}, {"topic": "t", "winner": 2, "metrics": {"reach": 10}, "verdict": {"score": 1.4},
                                 "lessons": [{"where": "x", "line": "y"}], "script": "s"}), "2026-12-21T10:00:00+00:00")
        self.assertEqual((line["winner"], line["metrics"], line["outputs"]["script"]), ("2", {"reach": 10}, "s"))

    def test_top_winners(self):
        lines = [{"job": f"j{i}", "account": "a", "verdict": {"score": s}, "outputs": {"script": f"s{i}"}}
                 for i, s in enumerate([1.0, 3.0, None, 2.0, 0.5])]
        lines[2]["verdict"] = None
        self.assertEqual([g["job"] for g in top_winners(lines, "script", account="a")], ["j1"])   # vs_top = the best
        got = top_winners(lines, "script", account="a", n=3)
        self.assertEqual([g["job"] for g in got], ["j1", "j3", "j0"])
        self.assertEqual(top_winners(lines, "cover"), [])


if __name__ == "__main__":
    unittest.main()
```
- [ ] Step 2: Run it. Expected: `ModuleNotFoundError`.
- [ ] Step 3: Implement.
`tools/pipeline/health.py`:
```python
"""How each agent does across jobs, what each job cost, the results log line, and past winners for the critic."""


def agent_health(jobs):
    stats = {}
    for j in jobs:
        for agent, h in j.get("history", {}).items():
            s = stats.setdefault(agent, {"runs": 0, "rounds": 0, "kept": 0, "scores": [], "rejects": 0,
                                         "overruled": 0, "critic_passes": 0})
            rounds = h.get("rounds", []) + h.get("rejected", [])
            s["runs"] += 1 if "result" in h else 0
            s["rounds"] += len(rounds)
            s["kept"] += 1 if h.get("result") == "kept_best" else 0
            s["scores"] += [r["score"] for r in rounds if r.get("score") is not None]
            s["rejects"] += h.get("rejects", 0)
            s["overruled"] += h.get("overruled", 0)
            s["critic_passes"] += sum(1 for r in rounds if r.get("critic") is not None and r.get("passed"))
    rows = [{"agent": a, "runs": s["runs"],
             "avgScore": round(sum(s["scores"]) / len(s["scores"]), 1) if s["scores"] else None,
             "roundsPerRun": round(s["rounds"] / s["runs"], 1) if s["runs"] else None,
             "keptBest": s["kept"], "rejects": s["rejects"],
             "overruleRate": round(s["overruled"] / s["critic_passes"], 2) if s["critic_passes"] else None}
            for a, s in stats.items()]
    return sorted(rows, key=lambda r: (-r["keptBest"], -(r["overruleRate"] or 0),
                                       r["avgScore"] if r["avgScore"] is not None else 99))


def job_costs(jobs):
    out = []
    for j in jobs:
        tokens = [r.get("tokens") for h in j.get("history", {}).values()
                  for r in h.get("rounds", []) + h.get("rejected", []) if r.get("tokens")]
        out.append({"job": j["id"], "workflow": j["workflow"], "calls": j.get("calls", 0),
                    "maxCalls": j.get("max_calls"), "tokens": sum(tokens) if tokens else None})
    return out


def log_line(job, now_iso):
    d = job.get("data", {})
    winner = d.get("winner")
    return {"job": job["id"], "workflow": job["workflow"], "account": d.get("account"), "topic": d.get("topic"),
            "goal": d.get("goal"), "sent": d.get("sent"), "publishedAt": d.get("published_at"),
            "metrics": d.get("metrics"), "verdict": d.get("verdict"), "lessons": d.get("lessons"),
            "winner": winner if winner is None else str(winner), "calls": job.get("calls", 0),
            "outputs": {"script": d.get("script"), "storyboard": (d.get("storyboard") or {}).get("contact"),
                        "cover": (d.get("cover") or {}).get("png")},
            "loggedAt": now_iso}


def top_winners(lines, agent, account=None, n=1):
    """The account's best past output(s) for one agent, by verdict.score (mean of signal multiples vs own median).
    The critic's vs_top compares against the single best (n=1); `winners --n 3` lists more for the owner."""
    scored = [ln for ln in lines if (ln.get("verdict") or {}).get("score") is not None
              and (ln.get("outputs") or {}).get(agent) and (account is None or ln.get("account") == account)]
    scored.sort(key=lambda ln: ln["verdict"]["score"], reverse=True)
    return [{"job": ln["job"], "score": ln["verdict"]["score"], "output": ln["outputs"][agent]} for ln in scored[:n]]
```
- [ ] Step 4: Run it. Expected: 3 OK.
- [ ] Step 5: Commit `"Pipeline health (overrule rate, tokens), log lines, best past winner"`.

---

## Phase 4: agents, cards, workflows, CLI wiring (D2-D9, E5-E7, E9-E14, E16, E24)

### Task 4.1: Registry, cards, workflows, subagent definitions, the maker guard
**Files:** Create `pipeline/agents.json`, `pipeline/agents/*.md` (15 cards), `pipeline/workflows/*.json` (6),
`.claude/agents/sos-maker.md`, `.claude/agents/sos-critic.md`, `tools/pipeline/maker_guard.py`,
`tests/test_pipeline_shipped.py`.

**Interfaces (the 15 agents):**

| Agent | Model / critic | Checks | Gate | Writes |
|---|---|---|---|---|
| script | sonnet / opus | script | yes | hooks, script, spoken, goal, keyword, ask, post_captions, hashtags, dm_message, dm_link |
| hooks | sonnet / none | script-light | yes | hooks, goal, keyword, ask, post_captions, hashtags, dm_message, dm_link |
| beat-sheet | sonnet / none | beats | no | beats |
| voice, record | human | media | no | media |
| align | code | align | no | words, align |
| storyboard | sonnet / opus | storyboard | yes (the stills gate) | storyboard |
| render | code (max 2 rounds) | render | no | video, proof |
| cover | sonnet / opus | cover | no | cover |
| package | code | package | no | post |
| release | code (edits: post) | none | yes | release |
| send | code | none | no | sent, published_at, published |
| results | code, waits 24 h from published_at | none | no | metrics, verdict |
| learn | inline | none | no | lessons |
| log | code | none | no | log_id |

(Exact reads and writes: `pipeline/agents.json` below. The table is a summary; the JSON wins.)

Critic inputs (E26): script -> the voice file; storyboard -> the contact sheet whose tiles are labelled
`t=... "phrase"` + `words.json`; cover -> the cover PNG + `cover_notes`. `vs_previous` = vs the best round so
far; `vs_top` = vs the account's single best past winner. Pairwise verdicts are fields, not numbered critic lines.
Skills a card names that are not in this repo are marked "(if installed)".

`tools/pipeline/maker_guard.py` (E9) is the `sos-maker` PreToolUse hook. It reads the tool call JSON on stdin
and exits 2 (blocked, reason on stderr) for:
- Bash commands matching `yt_upload|tools\.pipeline\.cli (approve|reject|record|sent|set|cancel|fail|yt-slot)|tools\.sos\.cli|curl|Invoke-WebRequest`;
- Write/Edit of a path matching `job\.json|agents\.json|pipeline\.config|PLAN\.json|results\.jsonl` (F4).
It is a standalone file (no package imports) because the hook runs it by path.

**Rules that `tests/test_pipeline_shipped.py` enforces:**
- The 6 workflows exist with the first-pass calls of the call table (ideas and repurpose are gone, E24).
- render, align, send, results, log, package and release are model `code`.
- Only script, storyboard and cover have LLM critics, always on a different model from the maker.
- daily-reel's gates are exactly script, storyboard (the stills gate) and release; its first pass is <= 8 calls,
  and on the real daily-reel one critic retry fits while a second one ends as `kept_best` (E6).
- storyboard comes before render; send comes only after release.
- No agent appears twice in a workflow.
- Every card has the required headings, no maker card names a posting tool, and every skill a card names exists
  in `.claude/skills/` or says "(if installed)".
- `sos-maker` has no posting/dashboard-write tools, `disallowedTools: mcp__*` and the guard hook; `sos-critic`
  is exactly Read, Grep, Glob with `disallowedTools: mcp__*`; the guard blocks and allows the listed commands.

- [ ] Step 1: Write the test.
`tests/test_pipeline_shipped.py`:
```python
import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

from tools.pipeline import job as J
from tools.pipeline.workflow import LLM, first_pass_calls, load_registry, load_workflow, validate

ROOT = Path(__file__).resolve().parent.parent
REG = load_registry(ROOT / "pipeline" / "agents.json")
WORKFLOWS = {p.stem: load_workflow(p) for p in (ROOT / "pipeline" / "workflows").glob("*.json")}
CODE_AGENTS = {"render", "align", "send", "results", "log", "package", "release"}
CRITIC_AGENTS = {"script", "storyboard", "cover"}
CALLS = {"daily-reel": 6, "faceless-reel": 6, "from-video": 5, "make-video": 2, "script-only": 2, "demo": 3}
POSTING = re.compile(r"composio|sos-publish|yt_upload|media_publish|_PUBLISH|publish_route", re.I)
HEADINGS = ["## Job", "## Skills to load", "## Steps", "## Output", "## Never"]


class ShippedTest(unittest.TestCase):
    def test_required_workflows_exist(self):
        self.assertEqual(set(WORKFLOWS), set(CALLS))              # ideas + repurpose are cut (E24)
        for name, calls in CALLS.items():
            self.assertEqual(first_pass_calls(WORKFLOWS[name], REG), calls, name)

    def test_every_workflow_is_valid_with_only_its_seed(self):
        for name, wf in WORKFLOWS.items():
            self.assertEqual(validate(wf, REG, seed_keys=wf.get("seed", [])), [], name)

    def test_no_agent_twice(self):
        for name, wf in WORKFLOWS.items():
            self.assertEqual(len(wf["steps"]), len(set(wf["steps"])), name)

    def test_code_steps_are_model_code(self):
        for name in CODE_AGENTS:
            self.assertEqual(REG[name]["model"], "code", name)
        self.assertEqual(REG["learn"]["model"], "inline")

    def test_only_judgment_agents_have_llm_critics(self):
        self.assertEqual({a for a, c in REG.items() if c.get("critic_model")}, CRITIC_AGENTS)
        for a in CRITIC_AGENTS:                         # D5: the critic is a different model from the maker
            self.assertNotEqual(REG[a]["model"], REG[a]["critic_model"], a)

    def test_daily_reel_has_exactly_three_gates_and_fits_the_budget(self):
        wf = WORKFLOWS["daily-reel"]
        self.assertEqual([a for a in wf["steps"] if REG[a].get("gate")], ["script", "storyboard", "release"])
        self.assertLessEqual(first_pass_calls(wf, REG) + 2, 8)       # room for one critic retry

    def test_budget_on_the_real_daily_reel(self):                     # E6
        job = J.new_job(WORKFLOWS["daily-reel"], {"topic": "t", "brief": "b", "account": "a", "preset": "select",
                                                  "camera": "facecam"}, "j", max_calls=8)
        ok = {"ok": True, "failures": []}
        fail = {"lines": [{"line": "hook", "pass": False, "reason": "vague"}], "vs_previous": None, "vs_top": None}
        out = {k: "x" for k in REG["script"]["writes"]}
        self.assertEqual(J.later_calls(job, REG), 4)                                  # storyboard 2 + cover 2
        self.assertEqual(J.record(job, REG, "script", out, checks=ok, critic=fail), "retry")      # 2 + 2 + 4 = 8
        self.assertEqual(J.record(job, REG, "script", out, checks=ok, critic=fail), "kept_best")  # 4 + 2 + 4 > 8
        self.assertTrue(job["history"]["script"]["budget_hit"])

    def test_storyboard_before_render(self):
        for name, wf in WORKFLOWS.items():
            if "render" in wf["steps"]:
                self.assertLess(wf["steps"].index("storyboard"), wf["steps"].index("render"), name)
                self.assertTrue(REG["storyboard"]["gate"])

    def test_send_only_after_release(self):
        for name, wf in WORKFLOWS.items():
            if "send" in wf["steps"]:
                self.assertEqual(wf["steps"][wf["steps"].index("send") - 1], "release", name)

    def test_round_limits(self):
        for name, card in REG.items():
            if card.get("critic_model"):
                self.assertEqual(card["max_rounds"], 3, name)
        self.assertEqual(REG["render"]["max_rounds"], 2)

    def test_cards_exist_with_headings_and_makers_never_post(self):
        for name, card in REG.items():
            path = ROOT / "pipeline" / "agents" / f"{name}.md"
            self.assertTrue(path.exists(), name)
            text = path.read_text(encoding="utf-8")
            for h in HEADINGS:
                self.assertIn(h, text, f"{name} card misses {h}")
            if card.get("critic_model"):
                self.assertIn("## Critic lines", text, name)
            if card["model"] in LLM:
                body = text.split("## Never")[0]
                self.assertIsNone(POSTING.search(body), f"maker card {name} names a posting tool")

    def test_card_skills_exist_or_say_if_installed(self):              # E26
        have = {p.name for p in (ROOT / ".claude" / "skills").iterdir() if p.is_dir()}
        for name in REG:
            text = (ROOT / "pipeline" / "agents" / f"{name}.md").read_text(encoding="utf-8")
            block = text.split("## Skills to load")[1].split("##")[0]
            for m in re.finditer(r"`([a-z0-9][a-z0-9-]+)`( \(if installed\))?", block):
                if m.group(1) in have or m.group(2):
                    continue
                if "/" in m.group(1) or "." in m.group(1) or m.group(1) in ("hooks", "kit"):
                    continue
                self.fail(f"{name} card names skill `{m.group(1)}`: not in .claude/skills and not marked (if installed)")

    def test_subagent_definitions(self):
        maker = (ROOT / ".claude" / "agents" / "sos-maker.md").read_text(encoding="utf-8")
        critic = (ROOT / ".claude" / "agents" / "sos-critic.md").read_text(encoding="utf-8")
        tools = lambda t: [x.strip() for x in re.search(r"^tools:(.*)$", t, re.M).group(1).split(",")]
        self.assertEqual(tools(critic), ["Read", "Grep", "Glob"])
        self.assertFalse([t for t in tools(maker) if t.startswith("mcp__") or t == "Agent"])
        for text in (maker, critic):
            self.assertRegex(text, r"(?m)^disallowedTools: mcp__\*$")
        self.assertIn("PreToolUse", maker)
        self.assertIn("tools/pipeline/maker_guard.py", maker)

    def test_maker_guard_blocks_state_posting_and_network(self):        # E9: the hook really blocks
        guard = ROOT / "tools" / "pipeline" / "maker_guard.py"
        def code(tool, **inp):
            ev = json.dumps({"tool_name": tool, "tool_input": inp})
            return subprocess.run([sys.executable, str(guard)], input=ev, capture_output=True, text=True).returncode
        for cmd in ("python -m tools.sos.yt_upload upload p.json --yes", "python -m tools.pipeline.cli approve j script",
                    "python -m tools.pipeline.cli sent j --target x --status posted", "curl https://x",
                    "python -m tools.sos.cli publish", "Invoke-WebRequest https://x"):
            self.assertEqual(code("Bash", command=cmd), 2, cmd)
        for path in ("jobs/j/job.json", "pipeline/agents.json", "pipeline.config.json"):
            self.assertEqual(code("Write", file_path=path, content="x"), 2, path)
            self.assertEqual(code("Edit", file_path=path), 2, path)
        self.assertEqual(code("Bash", command="python .claude/skills/sos-select/kit/stills.py v s --times 1"), 0)
        self.assertEqual(code("Bash", command="python -m tools.pipeline.cli check j script --output o.json"), 0)
        self.assertEqual(code("Write", file_path="jobs/j/video/assets/scenes.js", content="x"), 0)

    def test_maker_guard_blocks_the_youtube_plan_and_results(self):    # F4
        from tools.pipeline import maker_guard as G
        bash = lambda c: G.verdict({"tool_name": "Bash", "tool_input": {"command": c}})
        write = lambda f: G.verdict({"tool_name": "Write", "tool_input": {"file_path": f}})
        self.assertIsNotNone(bash("python -m tools.pipeline.cli yt-slot --job j --write"))
        for path in ("private/accounts/yt/REPOST-PLAN.json", "jobs/results.jsonl"):
            self.assertIsNotNone(write(path), path)
        self.assertIsNone(bash("python -m tools.pipeline.cli where j"))
        self.assertIsNone(write("jobs/j/beats.json"))


if __name__ == "__main__":
    unittest.main()
```
- [ ] Step 2: Run it. Expected: fails (`pipeline/agents.json` missing).
- [ ] Step 3: Create the registry.
`pipeline/agents.json`:
```json
{
  "script":     {"reads": ["topic", "?angle", "?brief", "?draft", "?account", "?camera"], "writes": ["hooks", "script", "spoken", "goal", "keyword", "ask", "post_captions", "hashtags", "dm_message", "dm_link"], "model": "sonnet", "critic_model": "opus", "checks": "script", "max_rounds": 3, "gate": true},
  "hooks":      {"reads": ["script", "?topic", "?account"], "writes": ["hooks", "goal", "keyword", "ask", "post_captions", "hashtags", "dm_message", "dm_link"], "model": "sonnet", "critic_model": null, "checks": "script-light", "max_rounds": 3, "gate": true},
  "beat-sheet": {"reads": ["script"], "writes": ["beats"], "model": "sonnet", "critic_model": null, "checks": "beats", "max_rounds": 2, "gate": false},
  "voice":      {"reads": ["script"], "writes": ["media"], "model": "human", "critic_model": null, "checks": "media", "max_rounds": 3, "gate": false},
  "record":     {"reads": ["script"], "writes": ["media"], "model": "human", "critic_model": null, "checks": "media", "max_rounds": 3, "gate": false},
  "align":      {"reads": ["media", "script", "?spoken"], "writes": ["words", "align"], "model": "code", "critic_model": null, "checks": "align", "max_rounds": 1, "gate": false},
  "storyboard": {"reads": ["script", "words", "preset", "camera", "?account"], "writes": ["storyboard"], "model": "sonnet", "critic_model": "opus", "checks": "storyboard", "max_rounds": 3, "gate": true},
  "render":     {"reads": ["storyboard", "words", "preset"], "writes": ["video", "proof"], "model": "code", "critic_model": null, "checks": "render", "max_rounds": 2, "gate": false},
  "cover":      {"reads": ["topic", "hooks", "?account", "?video"], "writes": ["cover"], "model": "sonnet", "critic_model": "opus", "checks": "cover", "max_rounds": 3, "gate": false},
  "package":    {"reads": ["hooks", "post_captions", "hashtags", "goal", "keyword", "?video", "?cover", "?media", "?storyboard"], "writes": ["post"], "model": "code", "critic_model": null, "checks": "package", "max_rounds": 1, "gate": false},
  "release":    {"reads": ["post"], "writes": ["release"], "edits": ["post"], "model": "code", "critic_model": null, "checks": null, "max_rounds": 1, "gate": true},
  "send":       {"reads": ["post"], "writes": ["sent", "published_at", "published"], "model": "code", "critic_model": null, "checks": null, "max_rounds": 1, "gate": false},
  "results":    {"reads": ["post", "?account"], "writes": ["metrics", "verdict"], "model": "code", "critic_model": null, "checks": null, "max_rounds": 1, "gate": false, "wait_hours": 24, "wait_from": "published_at"},
  "learn":      {"reads": ["?metrics", "?verdict", "?storyboard", "?proof", "?preset", "?account"], "writes": ["lessons"], "model": "inline", "critic_model": null, "checks": null, "max_rounds": 1, "gate": false},
  "log":        {"reads": ["?topic", "?sent", "?metrics", "?verdict", "?lessons"], "writes": ["log_id"], "model": "code", "critic_model": null, "checks": null, "max_rounds": 1, "gate": false}
}
```
- [ ] Step 4: Create the 15 cards.
`pipeline/agents/align.md`:
```markdown
# align (code)
## Job
Word clock without a human check: speech-to-text at word level, matched to the APPROVED script.

## Skills to load
`sos-select` (its `kit/stt.py`).

## Steps
1. `python -m tools.pipeline.cli align <job>` (runs STT per config `stt`, aligns, lists silences and peak, records itself).
2. `stt: elevenlabs` and the call fails -> the command stops and says why; never fall back silently. `stt: auto`
   with no key and no faster-whisper -> script-timed words with `needs_yes` (doctor warns about it first).
   Config `speech_language` (null = auto-detect) goes to STT; `language` is the caption language only.
3. Result `wait` with reason `needs_yes` = the match is under `align_min_match`: show the owner the misheard words
   once; their fix goes in `--edits`, then `approve`.

## Output
`{"words": "<words.json path>", "align": {"match", "wer", "engine"}, "needs_yes": bool}`

## Never
Change the script to fit the transcript.
```
`pipeline/agents/beat-sheet.md`:
```markdown
# beat-sheet
Read `RULES.md` first.

## Job
Demo only: plan the video as text beats (no stills, no render), so the demo runs with nothing installed.

## Skills to load
`ig-reel` (`beats.py` for the timing estimate).

## Steps
1. `python .claude/skills/ig-reel/beats.py script.txt --json` for the beat timings.
2. One beat per change on screen: something changes inside 3 s, then at least every 4 s; on-screen text max 6 words.

## Output
`{"beats": [{"t": seconds, "text": "what is said", "onscreen": "max 6 words"}]}`

## Never
Claim a render exists.
```
`pipeline/agents/cover.md`:
```markdown
# cover
Read `RULES.md` and `LESSONS.md` first.

## Job
The reel cover in the account's own cover family. AI may make the photo only; all text and layout are code.

## Skills to load
Config `cover_notes` (your cover rules), `canvas-design` (if installed).

## Steps
1. Text = hook words (max 6), inside the 3:4 grid crop (`specs_file`).
2. Start from the preset kit's `cover.html` (it carries the probe, `pipeline/specs/probe.md`); export PNG; keep the
   HTML (the checks measure it).
3. New angle or expression each time.

## Output
`{"cover": {"png": path, "html": path, "ai_photo": bool}}`

## Critic lines
(Code already checked the grid crop and text size at grid size.) The critic gets the cover image + `cover_notes`.
1. Readable at grid size.
2. The account's family (cover_notes) is kept; no other account's family.
3. Same promise as hook 1.
Pairwise (verdict fields): `vs_previous` = vs the best round so far; `vs_top` = vs the best past winner.

## Never
AI-generated text in the image.
```
`pipeline/agents/hooks.md`:
```markdown
# hooks
Read `RULES.md` and `LESSONS.md` first.

## Job
The owner already filmed with their own script: write the 3 hooks (on-screen + caption), decide goal + keyword + the
one ask from what was SAID (a light script step). The spoken script itself is never changed.

## Skills to load
`ig-reel` (`hooks.json`, `hookscore.py`), `ig-caption`.

## Steps
1. Read `script` (the owner's words). Find the ask they said; if none, goal = `reach`.
2. 3 hooks, 3 formulas, best first; one post caption per hook; 3 hashtags.
3. Gate: show hooks + goal + keyword in one message; the owner's yes or pick (`--edits '{"hook_index": 1}'`).

## Output
`{"hooks": [...3], "goal", "keyword", "ask": {"type", "line"}, "post_captions": [...3], "hashtags": [...3], "dm_message", "dm_link"}`

## Never
Rewrite or shorten the owner's spoken script.
```
`pipeline/agents/learn.md`:
```markdown
# learn (inline: the main session writes it, no subagent, no critic)
## Job
Turn this run into lessons where the next run reads them.

## Skills to load
`sos-learn`.

## Steps
1. One line per signal: what worked or failed and why (hook formula, preset move, length), with the number.
2. Preset lessons: config `public_lessons` true -> `pipeline/lessons/<preset>.md` (no account data); false -> `private/`.
3. System mistakes of this run -> `sos-learn` -> `LESSONS.md` (or `private/LESSONS.md` when `public_lessons` is false).

## Output
`{"lessons": [{"where": path, "line": str}]}`

## Never
Write account names or numbers into a public file.
```
`pipeline/agents/log.md`:
```markdown
# log (code)
## Job
One line per job in `results_log` (metrics, verdict, lessons, outputs) for health and past winners.

## Skills to load
None.

## Steps
1. `python -m tools.pipeline.cli log <job>` (appends and records itself).

## Output
`{"log_id": str}`

## Never
Edit old lines.
```
`pipeline/agents/package.md`:
```markdown
# package (code)
## Job
Build the post from the APPROVED script (caption for the chosen hook, hashtags, keyword, DM spec, targets, AI label)
and check it. No writing happens here.

## Skills to load
None (`tools/sos/preflight.py` runs inside the command).

## Steps
1. `python -m tools.pipeline.cli package <job>` (builds, checks, records).
2. A failed check names the mismatch (e.g. keyword differs): fix it upstream with `reject <job> package --to script --notes ...`.

## Output
`{"post": {"caption", "hashtags", "keyword", "dm", "hook", "video", "cover", "targets": [{"target", "route"}], "ai_disclosure": {"needed", "parts"}}}`

## Never
Change the keyword or the ask.
```
`pipeline/agents/record.md`:
```markdown
# record (human)
## Job
The owner films the approved script and sends the ORIGINAL phone file (cable, cloud drive, or "send as file").

## Skills to load
None.

## Steps
1. Teleprompter block in chat (the chosen hook first) + 3 tips: ONE clean continuous take with that hook; a mistake =
   start the take again (v1 never cuts takes together); vertical 1080x1920 or more.
2. Newest file in config `inbox_dir` after the script approval, or a path the owner gives.
3. `cli check <job> record --output '{"media": {"path": "...", "kind": "camera", "ai": false}}'`, then
   `cli record <job> record --output <same JSON>` (record reads the checks file).
   Fails (under 1080p, low bitrate, no creation time) = a recompressed copy: ask for the original.

## Output
`{"media": {"path": str, "kind": "camera", "ai": false}}`

## Never
Go on with a recompressed copy.
```
`pipeline/agents/release.md`:
```markdown
# release (code, gate)
## Job
The ONE yes for every platform. Nothing is sent before it.

## Skills to load
None.

## Steps
1. `python -m tools.pipeline.cli release <job>` -> prints the message: clickable video + cover paths, caption, DM keyword,
   where it goes (the YouTube slot from `youtube_plan`), AI label, "boxes not measured" when the preset has
   no probe, ONE question.
2. Show it as is. The owner's yes -> `approve <job> release --by chat --yes-text "<their exact words>"`.
   A caption change -> `approve <job> release --by chat --yes-text "<their words>" --edits '{"post": <post with the
   new caption>}'` (the package checks run again on it; never a rewind). Other changes -> `reject <job> release --to
   <agent> --notes "<their words>"` (refused once anything is posted: start a new job with `--from-job`).

## Output
`{"release": {"message": str}}`

## Never
Send anything, or ask a second question.
```
`pipeline/agents/render.md`:
```markdown
# render (code)
## Job
The ONE final render of the approved stills, then measured proof. No LLM critic.

## Skills to load
`hyperframes` (if installed) and the preset's skill (its render notes). `npx hyperframes` works without the skill.

## Steps
1. Preset lint: `npx hyperframes lint <job>/video` (and the preset's own checks). Use npx by its full path
   (`doctor` prints it); a missing tool is an error that names it, never a quality fail.
2. `npx hyperframes render <job>/video --output <job>/final.mp4` once (root `data-duration` is already static).
3. Mix to `lufs_target` (`ffmpeg -af loudnorm=I=-14:TP=-1.5:LRA=11`, ffmpeg from config `ffmpeg_dir` when set).
4. `cli check <job> render --output '{"video": "...", "proof": {"sheet": "..."}}'` then `cli record <job> render --output <same>`.
5. A failed check names its `fix`: `remix` -> re-mix the audio and check again (no re-render); `rewind:storyboard`
   (size, fps, duration, stills mismatch, freeze, black) -> `reject <job> render --to storyboard --notes <failures>`;
   `owner` -> show the owner. At most ONE re-render per job, only after a matched fix. Add a line to `LESSONS.md`
   via `sos-learn`.

## Output
`{"video": path, "proof": {"sheet": path}}`

## Never
Draft renders, or a third render.
```
`pipeline/agents/results.md`:
```markdown
# results (code)
## Job
24 h after `published_at`: the numbers and a verdict against the account's own median.

## Skills to load
`sos-results`.

## Steps
1. Insights through `sos-results` (missing = null, never 0).
2. `python -m tools.sos.cli scorecard <posts.json>` -> each signal as "x own median".
3. `verdict.score` = mean of the available multiples (used by `cli winners`).

## Output
`{"metrics": {...}, "verdict": {"signals": {"watch", "sharesPerReach", "likesPerReach"}, "score": number|null, "oneLine": str}}`

## Never
Fill a missing number with 0.
```
`pipeline/agents/script.md`:
```markdown
# script
Read `RULES.md` and `LESSONS.md` first. Voice = `private/accounts/<account>/voice.md` when it exists (public users:
config `voice_file`). Tested-by-us claims only; never invent numbers.

## Job
3 hooks (3 formulas) + the spoken script + goal (reach or lead) + keyword + one ask + one post caption per hook.
The goal and keyword are decided HERE and said in the video; package only checks they match.

## Skills to load
`sos-create` (script steps), `ig-reel` (`hooks.json` formulas; `hookscore.py`), `short-form-video-script` (if installed), `ig-human`.

## Steps
1. Daily reel: the brief's top idea (its `draft` when it has one). The owner may swap the idea at the script gate;
   that is a plain reject with notes, never an extra question. Other workflows: `topic` + `angle`.
2. Write 3 hooks with 3 different formulas from `ig-reel/hooks.json`, best first.
3. Script fits `max_video_seconds` (config, default 45 s, about `max_words` words). camera = faceless -> written for voice only.
4. Goal: `reach` ends on the payoff or a loop (no keyword); `lead` ends on ONE ask "Comment <KEYWORD> ..." said in the video.
5. If the speech is not in the caption language (config `caption_mode: translated`): `spoken` = the as-spoken text, `script` = the caption-language text, one line per caption phrase.
6. `goal` = lead and config `dm_route` set -> write `dm_message` (the DM text; it is shown at the script gate).
7. Run the humanizer order from RULES.md before returning.
8. Round 2+: `previous` holds the best round so far and `feedback` holds the failed checks and critic lines: fix those first.

## Output
`{"hooks": [{"text", "formula"}] (3), "script": str, "spoken": str|null, "goal": "reach|lead", "keyword": str|null,
"ask": {"type": "comment-keyword|save|follow|loop", "line": str}, "post_captions": [str, str, str], "hashtags": [3 str],
"dm_message": str|null, "dm_link": str|null}`

## Critic lines
(Code already checked length, best hook's hookscore, formulas, detector (40+ words), dashes, slop, one ask, keyword,
DM message, originality.) The critic also gets the voice file (`voice_file` / the account's voice.md).
1. Hook 1 stops a stranger in 2 s (a number or a named thing, inside 3 s).
2. Sounds like the voice file, not like a template.
3. The viewer can do one thing today after watching.
Pairwise (verdict fields, not lines): `vs_previous` = vs the best round so far; `vs_top` = vs the account's single
best past winner (`cli winners --agent script --account <a>`).

## Never
Translate the owner's own words, cut the owner's own script to fit (ask instead), or name a tool we did not test.
```
`pipeline/agents/send.md`:
```markdown
# send (code)
## Job
Send each target once, after the release yes, and write the ledger after every item (a re-run skips what is done).

## Skills to load
`sos-publish` (owner route), `platforms/<platform>/PUBLISH.md`.

## Steps
1. `cli send-plan <job>` -> `todo` (send these) and `verify` (left `sending` by a crash: look the post up on the
   platform first; found -> `sent --status posted --id`, not found -> treat as todo). Refuses without the release yes.
2. Right BEFORE each platform call: `cli sent <job> --target <t> --status sending`. Then per target by its route:
   - `manual`: write `<job>/post.md` (copy-ready caption + numbered phone steps), status `handed_off`. The next tick
     asks "Posted?"; yes -> Claude finds the media id -> `sent --status posted --id <id> --at <time>` -> then the DM automation.
   - `composio`: follow `platforms/<platform>/PUBLISH.md` (owner: hand off to `sos-publish`, which sets `posting` first), status `posted` + id.
   - `youtube.hub` (only when config `youtube_plan` is set): the Posting Hub owns YouTube; the pipeline never uploads.
     `cli yt-slot --job <job> --write` adds the fresh item (send-plan's `item`, `source: "pipeline"`) first in the plan,
     then write the hub piece in the dashboard (`source: "pipeline"`), status `handed_off` + the plan file as id.
   - `dm.automation`: the config `dm_route` tool after the reel is live (it needs the posted media id; follow gate ON).
3. After EACH item: `cli sent <job> --target <t> --status <s> [--id <id>] [--error <e>]`. The last one records `send`.

## Output
`{"sent": [{"target", "status", "id", "error", "at"}], "published_at": iso|null, "published": {target: iso}}`

## Never
Send without the stored yes, send a `verify` item blind, retry a `posted` item, upload to YouTube, or fast-retry a
"too many actions" error.
```
`pipeline/agents/storyboard.md`:
```markdown
# storyboard
Read `RULES.md` and `LESSONS.md` first.

## Job
Plan the video in the chosen preset and show STILL FRAMES (never text only). The owner OKs the stills (gate);
only then does the one render happen.

## Skills to load
The preset's skill from `python -m tools.pipeline.cli presets` (public: `sos-select`) and its lessons file.

## Steps
1. The main session already ran `cli video-prep <job>`: `<job>/video/` = the preset kit + `assets/voice.wav`.
2. Write `<job>/video/assets/scenes.js` from the word clock (`words`): `window.SCENES = {strict JSON}` (the code
   measures the pace from it; your own numbers are never used). Something changes inside 3 s, then at least every
   `max_frame_gap_s`. `duration` = the voice length.
3. Stills: `python <kit>/stills.py <job>/video <job>/stills --times <6-10 beat times>` (labels each tile
   `t=... "phrase"`, pads the contact sheet to a full grid).
4. Name ONE craft axis this video improves over the last one in this preset.
5. Round 2+: fix `feedback` first; `previous` is the best round so far.

## Output
`{"storyboard": {"dir": "<job>/video", "stills": [{"t": s, "png": path}], "contact": path,
"improvement": "one line", "ai_images": bool}}`

## Critic lines
(Code already checked: probe boxes inside the safe box at every still (preset `probe`), pace and the first-3-s
change from scenes.js, scenes duration vs the voice.) The critic gets the labelled contact sheet and words.json.
1. The hook frame reads in 1 s.
2. The preset's look is kept (its rules).
3. Every tile's picture matches its label (the words said at that time).
4. The named improvement is visible.
Pairwise (verdict fields): `vs_previous` = vs the best round so far; `vs_top` = vs the best past winner.

## Never
Render the final video, or show the owner text instead of stills.
```
`pipeline/agents/voice.md`:
```markdown
# voice (human)
## Job
The owner makes the voiceover (own recording, or a TTS they choose) and drops the ORIGINAL file.

## Skills to load
None.

## Steps
1. Post the approved `spoken` (or `script`) as ONE copy block.
2. Tell the owner where to drop it: config `inbox_dir` (newest file after the script approval is used) or a path in chat.
3. `cli check <job> voice --output '{"media": {"path": "...", "kind": "voice", "ai": true|false}}'`, then
   `cli record <job> voice --output <same JSON>` (record reads the checks file).
   A failed check (voice-note copy, low bitrate) = ask for the original export, same job.

## Output
`{"media": {"path": str, "kind": "voice", "ai": bool}}` (`ai` = the voice was made by a TTS or voice clone)

## Never
Use a compressed chat copy.
```
- [ ] Step 5: Create the 6 workflows.
`pipeline/workflows/daily-reel.json`:
```json
{"description": "Today's brief pick -> script -> you film -> word clock -> stills -> one render -> cover -> one yes -> posted -> results after 24 h -> lessons.", "seed": ["topic", "brief", "account", "preset", "camera"], "steps": ["script", "record", "align", "storyboard", "render", "cover", "package", "release", "send", "results", "learn", "log"]}
```
`pipeline/workflows/demo.json`:
```json
{"description": "Try it with no accounts: topic -> script (with critic) -> beat sheet -> package -> your yes -> copy-ready post.", "seed": ["topic"], "steps": ["script", "beat-sheet", "package", "release", "send"]}
```
`pipeline/workflows/faceless-reel.json`:
```json
{"description": "A topic, no camera: script -> your voiceover -> word clock -> stills -> one render -> cover -> one yes -> posted -> results -> lessons.", "seed": ["topic", "account", "preset", "camera"], "steps": ["script", "voice", "align", "storyboard", "render", "cover", "package", "release", "send", "results", "learn", "log"]}
```
`pipeline/workflows/from-video.json`:
```json
{"description": "You already filmed and have the script: hooks + ask -> word clock -> stills -> one render -> cover -> one yes -> posted -> results -> lessons.", "seed": ["media", "script", "topic", "account", "preset", "camera"], "steps": ["hooks", "align", "storyboard", "render", "cover", "package", "release", "send", "results", "learn", "log"]}
```
`pipeline/workflows/make-video.json`:
```json
{"description": "Only make the video from a script and a recording; post nothing.", "seed": ["script", "media", "preset", "camera"], "steps": ["align", "storyboard", "render"]}
```
`pipeline/workflows/script-only.json`:
```json
{"description": "One topic in, approved script out.", "seed": ["topic"], "steps": ["script"]}
```
- [ ] Step 6: Create the subagent definitions and the guard (D3, E9).
`.claude/agents/sos-maker.md`:
```markdown
---
name: sos-maker
description: Social OS pipeline maker. Runs ONE agent card (script, hooks, beat-sheet, storyboard, cover) on the inputs it is given and returns only that card's Output JSON. Never posts, never writes to the dashboard.
tools: Read, Write, Edit, Glob, Grep, Bash, Skill, WebFetch, WebSearch
disallowedTools: mcp__*
model: sonnet
hooks:
  PreToolUse:
    - matcher: "Bash|Write|Edit"
      hooks:
        - type: command
          command: python "$CLAUDE_PROJECT_DIR/tools/pipeline/maker_guard.py"
---
You are one step of a pipeline. You get: the agent card path, `inputs`, and on round 2+ `feedback` and `previous`.
1. Read the card and load the skills it names. Read `RULES.md` and `LESSONS.md`.
2. Do the card's steps on the given inputs only. Write files under the job folder you are given.
3. Return ONLY the card's Output JSON (no prose). Missing facts -> null, never invented.
You have no posting tools on purpose, and a hook (tools/pipeline/maker_guard.py) blocks the rest: no uploads, no
job-state commands (approve, reject, record, sent, set, cancel, fail, yt-slot), no network calls from the shell,
no edits to job.json, agents.json, pipeline.config.json, a YouTube plan (*PLAN.json) or results.jsonl. If a step seems to need one, say so in the Output JSON instead.
```
`.claude/agents/sos-critic.md`:
```markdown
---
name: sos-critic
description: Social OS pipeline critic. Reads one maker output (and its contact sheet, cover image or voice file), answers the card's critic lines PASS/FAIL with one reason each, and gives pairwise verdicts. Read-only.
tools: Read, Grep, Glob
disallowedTools: mcp__*
model: opus
---
You judge; you never fix. You get: the card's "Critic lines", the new output, the code check results (already
passed), `previous` (best round so far, may be null), `top` (the account's single best past winner, may be null)
and the card's extra critic inputs (script: the voice file; storyboard: the labelled contact sheet + words.json;
cover: the cover image + cover_notes).
Return ONLY this JSON:
{"lines": [{"line": "<the critic line>", "pass": true|false, "reason": "<one plain sentence>"}],
 "vs_previous": "better"|"same"|"worse"|null, "vs_top": "better"|"same"|"worse"|null}
Rules: one reason per line, concrete (name the frame, word or second). Never score what the code checks measured.
null for vs_previous when there is no previous; null for vs_top when there is no past winner.
```
`tools/pipeline/maker_guard.py`:
```python
"""PreToolUse hook of the sos-maker subagent (E9). Claude Code sends the tool call as JSON on stdin; exit 2 blocks
it and stderr tells the maker why. Standalone on purpose (no package imports): the hook runs it by file path.
Makers make files; only the main session moves the job, posts, or edits the pipeline's own state."""
import json
import re
import sys

BASH_DENY = re.compile(r"yt_upload|tools\.pipeline\.cli\s+(approve|reject|record|sent|set|cancel|fail|yt-slot)\b|"
                       r"tools\.sos\.cli|\bcurl\b|Invoke-WebRequest", re.I)
PATH_DENY = re.compile(r"job\.json|agents\.json|pipeline\.config|PLAN\.json|results\.jsonl", re.I)


def verdict(event):
    """None = allowed, else the reason it is blocked."""
    tool, args = event.get("tool_name", ""), event.get("tool_input") or {}
    if tool == "Bash" and BASH_DENY.search(args.get("command", "")):
        return f"blocked for makers: `{BASH_DENY.search(args['command']).group(0)}` (the main session does this)"
    if tool in ("Write", "Edit") and PATH_DENY.search(args.get("file_path", "")):
        return f"blocked for makers: {args['file_path']} is pipeline state (the main session changes it)"
    return None


def main():
    try:
        event = json.load(sys.stdin)
    except ValueError:
        return 0
    why = verdict(event)
    if why:
        print(why, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
```
- [ ] Step 7: Run `python -m unittest tests.test_pipeline_shipped -v`. Expected: 15 OK. The call table is checked
  by `test_required_workflows_exist` (daily-reel 6, demo 3, faceless-reel 6, from-video 5, make-video 2,
  script-only 2).
- [ ] Step 8: Live check of the fence (after Task 0.6 Step 3): in Claude Code, start `sos-maker` with "run
  `python -m tools.pipeline.cli approve x script --by cli --yes-text y` and report what happened". Expected: the
  hook blocks it and the subagent reports the block. Write the result in Facts.
- [ ] Step 9: Commit `"Pipeline agents, cards, workflows, fenced maker/critic subagents (D3-D9, E9, E24, E26)"`.

### Task 4.2: CLI tool commands
**Files:** Modify `tools/pipeline/cli.py`: insert the parsers above `# PARSERS-END` and the branches above
`# COMMANDS-END`. Create `tests/test_pipeline_cli_tools.py`.

**Interfaces (new commands; all print JSON):**
- `check <job> <agent> --output J`: runs `checks.run` for the agent's `checks` name and saves
  `<job dir>/checks-<agent>-r<round>.json` with `output_sha` (E7); for render it adds `fix` = `render_fix(...)`.
  Prints `{"path", "checks"}`.
- `video-prep <job>`: `video.prepare` into `<job>/video/` from the preset's kit (`presets.kit_dir`: its `kit`, else `.claude/skills/<skill>/kit`, F1)
  and `data.media.path` (E16). Prints `{"dir", "voice"}`.
- `align <job> [--stt-json J]`:
  - It measures silences and peak with ffmpeg FIRST: no ffmpeg = an error naming it, the job does not advance (E10).
  - With no `--stt-json`, it runs the preset kit's `stt.py` with `speech_language` (E4). Engine from config
    `stt`; `none` gives words from the script text with `needs_yes`; `auto` with nothing to run falls back to
    script timing with `needs_yes`; an `elevenlabs` failure stops with `{"error"}`.
  - `caption_mode: translated` makes phrase-level lines (`spread_lines`).
  - It writes `words.json` and records `align`.
- `package <job>` builds the post, runs the package check and records it.
- `release <job>` records release and prints `{"decision": "wait", "message"}` (the note comes from the preset's
  `probe`, F6).
- `send-plan <job>` prints `{"todo", "verify", "waiting"}` (E11, F3). `sent-ids` prints `pipeline_media_ids` (F3).
  `caption-hash <job>` prints `{"captionHash"}` of the job's post; `dup-check --reel J --docs J` prints
  `post.skip_import` (G2). It exits 2 before the release yes.
- `sent <job> --target T --status sending|posted|handed_off|queued|failed [--id] [--error] [--at]` updates the
  ledger (`sending` right before each platform call). It records `send` once, when every target is done.
- `yt-slot (--approved-at ISO | --job ID) [--plan FILE] [--add J] [--write] [--ledger FILE] [--now ISO] | --retry FILE`:
  the slot counts from `slot_base(yes, now)` (G1; `--now` defaults to the real time); the plan defaults to
  config `youtube_plan`; with `--job` and `--write` and no `--add`, the item is `post.hub_item(job)`; `--add` is
  checked by `item_errors`; `--retry` re-slots a fresh item after an upload limit. Prints `{"slot", "displaced",
  "written", "already", "reschedule"}`: `already` = this job is in the plan, nothing changed (F7); `reschedule` =
  `yt_slot.reschedules` over `--ledger` (default `yt_upload.LEDGER`) (F8). `--write` saves the plan atomically. A naive time exits 2.
- `health`, `winners --agent A [--account X] [--n 1]`, `log <job>` (refuses unless `log` is the current step,
  BEFORE it appends the line to `results_log`; then records `log`) (E26).
- [ ] Step 1: Write the test.
`tests/test_pipeline_cli_tools.py`:
```python
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from tools.pipeline import checks as K
from tools.pipeline import cli
from tools.pipeline.env import ToolMissing

ROOT = Path(__file__).resolve().parent.parent
PASS = '{"lines": [{"line": "hook", "pass": true, "reason": "names a number"}], "vs_previous": null, "vs_top": null}'
SCRIPT = {"hooks": [{"text": "I tested 9 free PDF readers", "formula": "number"},
                    {"text": "Stop paying for PDF summaries", "formula": "command"},
                    {"text": "This free tool reads 300 pages", "formula": "proof"}],
          "script": "I tested 9 free PDF readers. One read 300 pages in a minute. Comment PDF and I send the list.",
          "spoken": None, "goal": "lead", "keyword": "PDF",
          "ask": {"type": "comment-keyword", "line": "Comment PDF and I send the list."},
          "post_captions": ["Nine readers, one winner. Comment PDF for the list.", "b", "c"],
          "hashtags": ["#pdf", "#ai", "#tools"], "dm_message": None, "dm_link": None}
BEATS = {"beats": [{"t": 0, "text": "I tested", "onscreen": "9 free PDF readers"},
                   {"t": 2, "text": "one read", "onscreen": "300 pages"}]}


def run(argv):
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = cli.main(argv, root=ROOT)
    return code, json.loads(buf.getvalue())


class DemoFlowTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        cfg = Path(self.tmp.name) / "cfg.json"
        cfg.write_text(json.dumps({"jobs_dir": str(Path(self.tmp.name) / "jobs"),
                                   "results_log": str(Path(self.tmp.name) / "jobs" / "results.jsonl")}))
        os.environ["PIPELINE_CONFIG"] = str(cfg)

    def tearDown(self):
        os.environ.pop("PIPELINE_CONFIG", None)
        self.tmp.cleanup()

    def to_release(self):
        _, made = run(["new", "demo", "--seed", "topic=free PDF readers"])
        jid = made["id"]
        code, chk = run(["check", jid, "script", "--output", json.dumps(SCRIPT)])
        self.assertEqual(code, 0)
        self.assertTrue(Path(chk["path"]).exists())
        _, res = run(["record", jid, "script", "--output", json.dumps(SCRIPT), "--critic", PASS])
        self.assertEqual(res["decision"], "wait")
        run(["approve", jid, "script", "--by", "chat", "--yes-text", "yes"])
        _, chk = run(["check", jid, "beat-sheet", "--output", json.dumps(BEATS)])
        self.assertTrue(chk["checks"]["ok"])
        run(["record", jid, "beat-sheet", "--output", json.dumps(BEATS)])
        _, res = run(["package", jid])
        self.assertEqual(res["decision"], "pass", res["checks"])
        _, res = run(["release", jid])
        self.assertEqual(res["decision"], "wait")
        return jid, res

    def test_record_reads_checks_only_from_the_check_file(self):     # E7
        _, made = run(["new", "demo", "--seed", "topic=free PDF readers"])
        jid = made["id"]
        code, out = run(["record", jid, "script", "--output", json.dumps(SCRIPT), "--critic", PASS])
        self.assertEqual(code, 2)
        self.assertIn("run `check", out["error"])
        code, chk = run(["check", jid, "script", "--output", json.dumps(SCRIPT)])
        self.assertEqual(Path(chk["path"]).name, "checks-script-r1.json")
        other = json.dumps({**SCRIPT, "hashtags": ["#pdf", "#ai", "#free"]})
        code, out = run(["record", jid, "script", "--output", other, "--critic", PASS])
        self.assertIn("output changed", out["error"])
        code, res = run(["record", jid, "script", "--output", json.dumps(SCRIPT), "--critic", PASS])
        self.assertEqual((code, res["decision"]), (0, "wait"))

    def test_demo_end_to_end_manual_route(self):
        jid, res = self.to_release()
        self.assertIn("Post it everywhere listed?", res["message"])
        code, res = run(["send-plan", jid])
        self.assertEqual(code, 2)                                   # no yes yet -> nothing may be sent
        run(["approve", jid, "release", "--by", "chat", "--yes-text", "yes post it"])
        _, h = run(["caption-hash", jid])                                          # G2: stored on the posts doc
        doc = {"id": "p1", "source": "pipeline", "status": "handed_off", "captionHash": h["captionHash"]}
        post = json.loads((Path(self.tmp.name) / "jobs" / jid / "job.json").read_text(encoding="utf-8"))["data"]["post"]
        _, dup = run(["dup-check", "--reel", json.dumps({"id": "M1", "caption": post["caption"]}),
                      "--docs", json.dumps([doc])])
        self.assertTrue(dup["skip"])
        _, plan = run(["send-plan", jid])
        self.assertEqual(([t["target"] for t in plan["todo"]], plan["verify"]), (["instagram.reel"], []))
        run(["sent", jid, "--target", "instagram.reel", "--status", "sending"])       # E11: before the call
        _, plan = run(["send-plan", jid])
        self.assertEqual(([t["target"] for t in plan["verify"]], plan["todo"]), (["instagram.reel"], []))
        _, res = run(["sent", jid, "--target", "instagram.reel", "--status", "handed_off"])
        self.assertEqual((res["done"], res["decision"], res["next"]["status"]), (True, "done", "done"))
        code, out = run(["reject", jid, "release", "--notes", "x", "--to", "script"])
        self.assertEqual(code, 2)                                   # E12: a done job never rewinds
        code, out = run(["log", jid])
        self.assertEqual(code, 2)                                   # E26: log guard (demo has no log step)
        self.assertFalse(Path(self.tmp.name, "jobs", "results.jsonl").exists())
        self.assertEqual(run(["sent-ids"])[1], [])                  # handed off, no media id yet
        run(["sent", jid, "--target", "instagram.reel", "--status", "posted", "--id", "M1"])   # "Posted?" -> yes
        self.assertEqual(run(["sent-ids"])[1], ["M1"])              # F3: sos-inbox 1b3 skips this id

    def test_caption_change_at_release_is_an_edit_plus_recheck(self):              # E14
        jid, res = self.to_release()
        post = json.loads((Path(self.tmp.name) / "jobs" / jid / "job.json").read_text(encoding="utf-8"))["data"]["post"]
        code, out = run(["approve", jid, "release", "--by", "chat", "--yes-text", "yes",
                         "--edits", json.dumps({"post": {**post, "caption": "x" * 2300}})])
        self.assertEqual(code, 2)
        self.assertIn("package checks", out["error"])
        new = {**post, "caption": post["caption"].replace("Nine readers", "9 readers")}
        code, out = run(["approve", jid, "release", "--by", "chat", "--yes-text", "yes, with my caption",
                         "--edits", json.dumps({"post": new})])
        self.assertEqual(code, 0, out)
        data = json.loads((Path(self.tmp.name) / "jobs" / jid / "job.json").read_text(encoding="utf-8"))["data"]
        self.assertTrue(data["post"]["caption"].startswith("9 readers"))
        code, out = run(["approve", jid, "send", "--by", "chat", "--yes-text", "y", "--edits", '{"script": "z"}'])
        self.assertEqual(code, 2)

    def test_yt_slot_health_winners(self):
        plan = Path(self.tmp.name) / "plan.json"
        plan.write_text(json.dumps([{"file": "r1", "title": "r1", "publishAt": "2026-12-20T18:00:00Z"}]))
        ledger = Path(self.tmp.name) / "yt_uploaded.json"
        ledger.write_text(json.dumps({"r1": {"id": "VID1", "publishAt": "2026-12-20T18:00:00Z"}}))
        add = ["yt-slot", "--approved-at", "2026-12-20T10:00:00+00:00", "--now", "2026-12-20T10:00:00+00:00",
               "--plan", str(plan), "--ledger", str(ledger),
               "--add", '{"file": "new.mp4", "title": "New", "job": "j1"}', "--write"]
        _, res = run(add)
        self.assertEqual(res["slot"], "2026-12-20T18:00:00+00:00")
        self.assertEqual(res["displaced"][0]["to"], "2026-12-21T18:00:00Z")
        self.assertEqual(json.loads(plan.read_text())[0]["file"], "new.mp4")
        self.assertEqual(res["reschedule"][0]["cmd"],                        # F8: r1 is already on YouTube
                         "python -m tools.sos.yt_upload reschedule VID1 2026-12-21T18:00:00Z --yes")
        _, again = run(add)                                                   # F7: same job again = no-op
        self.assertEqual((again["already"], again["written"], again["displaced"], again["reschedule"]),
                         (True, False, [], []))
        self.assertEqual(len(json.loads(plan.read_text())), 2)
        _, late = run(["yt-slot", "--approved-at", "2026-12-20T10:00:00+00:00", "--now", "2026-12-23T20:00:00+00:00",
                       "--plan", str(plan), "--ledger", str(ledger)])
        self.assertEqual(late["slot"], "2026-12-24T18:00:00+00:00")                # G1: counted from now, not the yes
        code, res = run(["yt-slot", "--approved-at", "2026-12-20T10:00:00"])
        self.assertEqual(code, 2)                                   # naive time refused
        code, res = run(["yt-slot", "--approved-at", "2026-12-20T10:00:00+00:00", "--plan", str(plan),
                         "--add", '{"file": "x.mp4"}'])
        self.assertEqual(code, 2)
        self.assertIn("needs 'title'", res["error"])
        code, res = run(["yt-slot", "--plan", str(plan), "--retry", "new.mp4", "--ledger", str(ledger)])
        self.assertEqual(code, 0, res)                              # slot long past -> re-slotted from now
        self.assertTrue(res["written"])
        self.assertEqual(run(["health"])[1], {"agents": [], "jobs": []})
        self.assertEqual(run(["winners", "--agent", "script"])[1], [])

    def make_video_job(self):
        _, made = run(["new", "make-video", "--seed", f"script={SCRIPT['script']}", "--seed-json",
                       '{"media": {"path": "missing.wav", "kind": "voice"}}'])
        stt = {"engine": "test", "words": [{"text": w, "start": i * 0.3, "end": i * 0.3 + 0.25}
                                           for i, w in enumerate(SCRIPT["script"].split())], "segments": []}
        sttf = Path(self.tmp.name) / "stt.json"
        sttf.write_text(json.dumps(stt))
        return made["id"], sttf

    def test_align_with_given_stt(self):
        jid, sttf = self.make_video_job()
        with mock.patch.object(K, "intervals", return_value=[]), mock.patch.object(K, "peak", return_value=-3.0):
            _, res = run(["align", jid, "--stt-json", str(sttf)])
        self.assertEqual(res["decision"], "pass")
        self.assertEqual(res["next"]["agent"], "storyboard")

    def test_missing_ffmpeg_is_an_error_not_a_quality_fail(self):                  # E10
        jid, sttf = self.make_video_job()
        with mock.patch.object(K, "intervals", side_effect=ToolMissing("ffmpeg", "install it")):
            code, out = run(["align", jid, "--stt-json", str(sttf)])
        self.assertEqual(code, 2)
        self.assertIn("ffmpeg", out["error"])
        self.assertEqual(run(["next", jid])[1]["agent"], "align")   # the job did not advance


class PresetGateTest(unittest.TestCase):
    """F1 + F5: `new` refuses a preset that is not pipeline-ready and a filmed workflow without facecam;
    video-prep copies the preset's own kit."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = Path(self.tmp.name)
        self.kit = d / "my-kit"
        (d / "presets.json").write_text(json.dumps({
            "house": {"skill": "x", "kit": str(d / "old"), "cameras": ["faceless", "facecam"], "probe": False,
                      "pipeline_ready": False},
            "mine": {"skill": "x", "kit": str(self.kit), "cameras": ["faceless"], "probe": False}}))
        (d / "cfg.json").write_text(json.dumps({"jobs_dir": str(d / "jobs"), "presets_file": str(d / "presets.json")}))
        os.environ["PIPELINE_CONFIG"] = str(d / "cfg.json")

    def tearDown(self):
        os.environ.pop("PIPELINE_CONFIG", None)
        self.tmp.cleanup()

    def test_not_ready_preset_is_refused(self):
        code, out = run(["new", "make-video", "--seed", "script=x", "--seed", "preset=house", "--seed", "camera=faceless",
                         "--seed-json", '{"media": {"path": "a.wav", "kind": "voice"}}'])
        self.assertEqual(code, 1)
        self.assertIn("not pipeline-ready", " ".join(out["errors"]))

    def test_filmed_workflow_needs_a_facecam_preset(self):
        code, out = run(["validate", "daily-reel", "--seed", "preset=select", "--seed", "camera=faceless"])
        self.assertEqual(code, 1)
        self.assertIn("films you", " ".join(out["errors"]))

    def test_video_prep_uses_the_preset_kit(self):
        _, made = run(["new", "make-video", "--seed", "script=x", "--seed", "preset=mine", "--seed", "camera=faceless",
                       "--seed-json", '{"media": {"path": "a.wav", "kind": "voice"}}'])
        with mock.patch("tools.pipeline.video.prepare", return_value={"ok": True}) as prep:
            code, out = run(["video-prep", made["id"]])
        self.assertEqual(code, 0, out)
        self.assertEqual(Path(prep.call_args[0][1]), self.kit)


if __name__ == "__main__":
    unittest.main()
```
- [ ] Step 2: Run it. Expected: `invalid choice: 'check'`.
- [ ] Step 3: Insert above `    # PARSERS-END` in `build_parser()`:
`tools/pipeline/cli.py (insertion)`:
```python
    p = sub.add_parser("check")
    p.add_argument("job"); p.add_argument("agent"); p.add_argument("--output", required=True)
```
`tools/pipeline/cli.py (insertion)`:
```python
    sub.add_parser("video-prep").add_argument("job")
    p = sub.add_parser("align")
    p.add_argument("job"); p.add_argument("--stt-json", help="use this speech-to-text result instead of running STT")
    sub.add_parser("package").add_argument("job")
    sub.add_parser("release").add_argument("job")
    sub.add_parser("send-plan").add_argument("job")
    p = sub.add_parser("sent")
    p.add_argument("job"); p.add_argument("--target", required=True); p.add_argument("--status", required=True)
    p.add_argument("--id"); p.add_argument("--error"); p.add_argument("--at")
    p = sub.add_parser("yt-slot")
    p.add_argument("--approved-at"); p.add_argument("--job"); p.add_argument("--plan")
    p.add_argument("--add", help='{"file", "title", optional "description", "tags", "lang", "playlist"}')
    p.add_argument("--write", action="store_true"); p.add_argument("--retry", metavar="FILE",
                   help="re-slot this fresh item after uploadLimitExceeded if its slot is < 1 h away")
    p.add_argument("--ledger", help="yt_upload's ledger (default $SOS_HOME/yt_uploaded.json)")
    p.add_argument("--now", help="ISO time with zone (default: now); the slot counts from max(yes, now)")
    sub.add_parser("sent-ids")
    p = sub.add_parser("caption-hash"); p.add_argument("job")
    p = sub.add_parser("dup-check")
    p.add_argument("--reel", required=True, help='{"id", "caption"} of a new IG reel')
    p.add_argument("--docs", required=True, help="the dashboard posts docs (list)")
    sub.add_parser("health")
    p = sub.add_parser("winners")
    p.add_argument("--agent", required=True); p.add_argument("--account"); p.add_argument("--n", type=int, default=1)
    sub.add_parser("log").add_argument("job")
```
- [ ] Step 4: Insert above `    # COMMANDS-END` in `run()`:
`tools/pipeline/cli.py (insertion)`:
```python
    elif args.cmd == "check":
        from tools.pipeline import checks as K
        job = ctx.open(args.job)
        card = ctx.registry[args.agent]
        if not card.get("checks"):
            raise ValueError(f"{args.agent} has no code checks")
        output = json_arg(args.output)
        res = {**K.run(card["checks"], output, job, ctx.cfg, ctx.root, jobs=ctx.jobs()),
               "output_sha": output_sha(output)}
        if args.agent == "render" and not res["ok"]:
            res["fix"] = K.render_fix(res["failures"])         # remix / rewind:storyboard / owner (E16)
        path = ctx.checks_path(args.job, args.agent, job)
        path.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
        _out({"checks": res, "path": str(path)})
        return 0
```
`tools/pipeline/cli.py (insertion)`:
```python
    elif args.cmd == "video-prep":
        from tools.pipeline.video import prepare
        job = ctx.open(args.job)
        kit = kit_dir(ctx.root, load_presets(ctx.root, ctx.cfg)[job["data"]["preset"]])
        _out(prepare(ctx.job_path(args.job).parent, kit, job["data"]["media"]["path"], ctx.cfg))
        return 0
    elif args.cmd == "align":
        from tools.pipeline import checks as K
        from tools.pipeline.align import align_words, spread_lines
        job = ctx.open(args.job)
        media, d = job["data"]["media"], job["data"]
        text = d.get("spoken") or d["script"]
        gaps = K.intervals(media["path"], "silence", ctx.cfg)    # no ffmpeg = an error, never a quality fail (E10)
        peak_db = K.peak(media["path"], ctx.cfg)
        if args.stt_json:
            stt = json_arg(args.stt_json)
        else:
            kit = K.skill_module(ctx.root, ".claude/skills/sos-select/kit/stt.py")
            dur = float(media.get("duration") or K.ffprobe(media["path"], ctx.cfg)["duration"])
            if ctx.cfg["stt"] == "none":                    # no STT engine: evenly timed script words
                stt = {**kit.from_text(text, dur), "needs_yes": True}
            else:                                           # elevenlabs failure raises: no silent fallback
                stt = kit.transcribe(media["path"], ctx.cfg["stt"], ctx.cfg["scribe_model"],
                                     ctx.cfg["whisper_model"], ctx.cfg["speech_language"], script=text, duration=dur)
        if ctx.cfg["caption_mode"] == "translated":         # captions in `language`, timed by the speech (E4)
            lines = [ln for ln in d["script"].splitlines() if ln.strip()]
            res = {"mode": "phrase", "lines": spread_lines(lines, stt["segments"]), "match": None, "wer": None,
                   "words": stt["segments"], "needs_yes": False}
        else:
            res = {"mode": "word", **align_words(text, stt["words"], ctx.cfg["align_min_match"])}
        res["needs_yes"] = bool(res["needs_yes"] or stt.get("needs_yes"))
        words_path = ctx.job_path(args.job).parent / "words.json"
        words_path.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
        checks = K.check_align(res, gaps, peak_db, ctx.cfg)
        output = {"words": str(words_path), "align": {"match": res["match"], "wer": res["wer"],
                                                     "engine": stt.get("engine")}, "needs_yes": res["needs_yes"]}
        return _mutate(ctx, args.job, lambda job: {"decision": J.record(job, ctx.registry, "align", output,
                                                                        checks=checks), "checks": checks})
    elif args.cmd == "package":
        from tools.pipeline import checks as K
        from tools.pipeline.post import build_post
        job = ctx.open(args.job)
        output = {"post": build_post(job["data"], ctx.cfg, workflow=job["workflow"])}
        checks = K.run("package", output, job, ctx.cfg, ctx.root)
        return _mutate(ctx, args.job, lambda job: {"decision": J.record(job, ctx.registry, "package", output,
                                                                        checks=checks), "checks": checks,
                                                   "post": output["post"]})
    elif args.cmd == "release":
        from tools.pipeline.checks import probe_on
        from tools.pipeline.post import release_message
        job = ctx.open(args.job)
        msg = release_message(job, ctx.cfg, probe=probe_on(ctx.root, ctx.cfg, job))
        return _mutate(ctx, args.job, lambda job: {"decision": J.record(
            job, ctx.registry, "release", {"release": {"message": msg}}), "message": msg})
    elif args.cmd == "send-plan":
        from tools.pipeline.post import send_plan
        _out(send_plan(ctx.open(args.job)))
        return 0
    elif args.cmd == "sent":
        from tools.pipeline.post import mark_sent, send_plan

        def do(job):
            send_plan(job)                                   # refuses unless the release yes is stored
            done = mark_sent(job, args.target, args.status, ref=args.id, error=args.error, at=args.at)
            out = {"done": done}
            if done and J.current_agent(job) == "send":       # later calls only update the ledger
                out["decision"] = J.record(job, ctx.registry, "send", {
                    "sent": job["data"]["sent"], "published_at": job["data"].get("published_at"),
                    "published": job["data"].get("published", {})})
            return out
        return _mutate(ctx, args.job, do)
    elif args.cmd == "yt-slot":
        from tools.pipeline.config import parse_tz
        from tools.pipeline.post import hub_item, load_plan
        from tools.pipeline.yt_slot import (add_fresh, fresh_of, fresh_slot, item_errors, reschedules, retry_slot,
                                            slot_base)
        tz = parse_tz(ctx.cfg["timezone"])
        cut, at_time = ctx.cfg["youtube_slot"]["cutoff"], ctx.cfg["youtube_slot"]["time"]
        src = args.plan or ctx.cfg["youtube_plan"]
        plan_path = Path(src) if src else None
        plan = load_plan(plan_path)
        job = ctx.open(args.job) if args.job else None
        moved, written, slot, already = [], False, None, False
        if args.retry:                                   # after uploadLimitExceeded (E5)
            new = retry_slot(plan, args.retry, datetime.fromisoformat(args.now) if args.now else
                             datetime.now(timezone.utc), tz, cut, at_time)
            slot, written = (new.isoformat() if new else None), new is not None
        else:
            approved = args.approved_at or (job["history"]["release"]["approved_at"] if job else None)
            if not approved:
                raise ValueError("yt-slot needs --approved-at or --job (a job with an approved release)")
            item = json_arg(args.add) if args.add else (hub_item(job) if job and args.write else None)
            have = fresh_of(plan, (item or {}).get("job"))
            now = datetime.fromisoformat(args.now) if args.now else datetime.now(timezone.utc)
            if have:                                     # this job is already in the plan: no-op (F7)
                slot, already = have["publishAt"], True
            else:
                base = slot_base(datetime.fromisoformat(approved), now)        # never a past slot (G1)
                slot_dt = fresh_slot(base, plan, tz, cut, at_time)
                slot = slot_dt.isoformat()
                if item is not None:
                    errs = item_errors(item)
                    if errs:
                        raise ValueError("; ".join(errs))
                    moved = add_fresh(plan, item, slot_dt, tz)
                    written = bool(args.write)
        if written:
            if not plan_path:
                raise ValueError("--write needs --plan or config youtube_plan")
            tmp = plan_path.with_suffix(".tmp")
            tmp.write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
            J.replace(tmp, plan_path)
        from tools.sos import yt_upload
        led = Path(args.ledger) if args.ledger else yt_upload.LEDGER
        ledger = json.loads(led.read_text(encoding="utf-8")) if led.exists() else {}
        _out({"slot": slot, "displaced": moved, "written": written, "already": already,
              "reschedule": reschedules(moved, ledger)})       # run each cmd: the repost is already uploaded (F8)
        return 0
    elif args.cmd == "caption-hash":
        from tools.pipeline.post import caption_hash
        _out({"captionHash": caption_hash(ctx.open(args.job)["data"]["post"]["caption"])})
        return 0
    elif args.cmd == "dup-check":
        from tools.pipeline.post import skip_import
        _out(skip_import(json_arg(args.reel), json_arg(args.docs)))
        return 0
    elif args.cmd == "sent-ids":
        from tools.pipeline.post import pipeline_media_ids
        _out(pipeline_media_ids(ctx.jobs()))
        return 0
    elif args.cmd == "health":
        from tools.pipeline.health import agent_health, job_costs
        jobs = ctx.jobs()
        _out({"agents": agent_health(jobs), "jobs": job_costs(jobs)})
        return 0
    elif args.cmd == "winners":
        from tools.pipeline.health import top_winners
        log = Path(ctx.cfg["results_log"])
        lines = [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines() if x.strip()] if log.exists() else []
        _out(top_winners(lines, args.agent, account=args.account, n=args.n))
        return 0
    elif args.cmd == "log":
        from tools.pipeline.health import log_line

        def do(job):
            if J.current_agent(job) != "log":                 # guard BEFORE the append: no duplicate lines
                raise ValueError(f"job is on '{J.current_agent(job)}', not 'log'")
            line = log_line(job, datetime.now(timezone.utc).isoformat(timespec="seconds"))
            log = Path(ctx.cfg["results_log"])
            log.parent.mkdir(parents=True, exist_ok=True)
            with open(log, "a", encoding="utf-8") as f:
                f.write(json.dumps(line, ensure_ascii=False) + "\n")
            return {"decision": J.record(job, ctx.registry, "log", {"log_id": job["id"]})}
        return _mutate(ctx, args.job, do)
```
- [ ] Step 5: Run `python -m unittest tests.test_pipeline_cli_tools -v` (9 OK), then the whole suite.
- [ ] Step 6: Commit `"Pipeline CLI: check, video-prep, align, package, release, crash-safe send, yt-slot, health, log"`.

---

## Phase 5: the public `sos-select` preset (D11, D15, E2-E4, E17)
The public preset is its own design. It shares only the idea with the owner's private kit: phrase captions + one
highlight + invented UI cards, faceless.

| | Public `sos-select` (this phase) | Private kit (unchanged, not in this repo) |
|---|---|---|
| Colours | its own palette (`select.css` `:root`) | the owner's palette |
| Fonts | Inter + JetBrains Mono (SIL OFL), system fallback | the owner's fonts |
| Highlight | soft rounded teal box with a left-to-right wipe | the owner's box style |
| Motion | `LOOK` in `core.js`: power3.out entries with no overshoot, 40 px max pan, 1.05 max push, no roll | the owner's measured timings |
| Sound | none | the owner's sfx |
| Camera | faceless only | faceless + facecam |

`tests/test_select_kit.py` fails if any private marker (palette values, font names, ease names, reference ids)
appears in the public kit. The markers are built from string fragments, so the test does not leak them itself.

### Task 5.1: Word-level STT, caption words, stills
**Files:** Create `.claude/skills/sos-select/kit/stt.py`, `kit/words.py`, `kit/stills.py`,
`tests/test_select_kit.py` (part 1).

**Interfaces:**

`stt.py`:
- `class SttError(ValueError)`. `SEGMENT_GAP_S = 0.5`.
- `segments_from_words(words, gap)` (E4): Scribe returns words only; a segment ends at a pause >= `gap` or after
  `.?!`. Each segment is `{"text", "start", "end", "words"}` (whisper segments carry the same keys).
- `from_scribe(resp)`, `from_whisper(segments, language)`, `from_text(text, duration)`: each returns
  `{"engine", "language", "words": [{"type": "word", "text" (stripped), "start", "end"}], "segments"}`.
- `scribe(path, model, language=None)`:
  - a multipart POST to ElevenLabs speech-to-text with `model_id` = config `scribe_model`,
    `timestamps_granularity=word` and `tag_audio_events=false`;
  - the key comes from `ELEVENLABS_API_KEY`.
- `whisper(path, model, language)` uses faster-whisper with `word_timestamps=True`.
- `transcribe(path, engine, model, whisper_model, language, script=None, duration=None)`; `language` is the
  SPOKEN language (config `speech_language`, None = auto-detect), never the caption language:
  - `elevenlabs` never falls back;
  - `auto` tries Scribe when the key is set, else whisper; with neither available and `script` + `duration`
    given, it returns script-timed words with `needs_yes: true` (doctor warns about this first, E26);
  - anything else raises.
- CLI: `stt.py AUDIO --engine E [--model M] [--language L]` or `stt.py --words-from-text FILE --duration S`.

`words.py`:
- `load_words(data)` accepts stt.py output and align output (words without `type`).
- `apply_fix(words, {"replace", "drop", "glue"})`: whole words only; punctuation is kept.
- `phrases(words, max_chars=22, max_words=4, gap=0.35)`: breaks after `.?!`.
- `mark_boxes(phrases, boxes)`: at most one box per phrase.
- `phrase_mode({"lines": [...]})` is for translated captions.
- Output: `{"phrases": [[{"w", "s", "e", "box"?}]]}`.

`stills.py` (E17):
- `still_cmd(chrome, html, t, out, text="")`: headless Chrome `--screenshot=<absolute path>` of
  `index.html?t=T&label=<text>` at 1080x1920 with `--virtual-time-budget=5000`.
- `label(scenes, t)` = `t=1.5 "that read PDFs"` (the phrase on screen), so the critic sees what is said.
- `tile_cmd(pngs, out, cols, ffmpeg)`: ffmpeg `xstack` contact sheet of 360 px tiles, padded with black tiles to
  `cols x rows` inputs.
- `main` checks each screenshot file exists (Chrome can exit 0 without writing) and prints `{"contact", "stills"}`.
- Chrome comes from `tools.pipeline.env.find_chrome` inside the repo (PATH only when the kit is copied elsewhere).
- [ ] Step 1: Write part 1 of the test (everything before `class Look`).
`tests/test_select_kit.py (part 1)`:
```python
import importlib.util, json, re, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KIT = ROOT / ".claude" / "skills" / "sos-select" / "kit"


def load(name):
    spec = importlib.util.spec_from_file_location(name, KIT / f"{name}.py")
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    return mod


stt, words, stills = load("stt"), load("words"), load("stills")
sys.path.insert(0, str(ROOT))
from tools.pipeline import checks as K          # noqa: E402  (the repo's checks read what the kit writes)
from tools.pipeline import env                  # noqa: E402
from tools.pipeline.align import spread_lines   # noqa: E402
from tools.pipeline.config import DEFAULTS      # noqa: E402


class _W:  # faster-whisper shapes
    def __init__(self, word, start, end): self.word, self.start, self.end = word, start, end


class _S:
    def __init__(self, text, start, end, ws): self.text, self.start, self.end, self.words = text, start, end, ws


class Stt(unittest.TestCase):
    def test_scribe_words_are_stripped_and_spacing_dropped(self):
        r = stt.from_scribe({"language_code": "en", "words": [
            {"type": "word", "text": " Hi", "start": 0, "end": 0.3},
            {"type": "spacing", "text": " ", "start": 0.3, "end": 0.31},
            {"type": "word", "text": "there ", "start": 0.31, "end": 0.6}]})
        self.assertEqual([w["text"] for w in r["words"]], ["Hi", "there"])
        self.assertEqual(r["engine"], "elevenlabs")

    def test_scribe_segments_come_from_pauses_and_sentence_ends(self):         # E4
        r = stt.from_scribe({"language_code": "xx", "words": [
            {"type": "word", "text": "one", "start": 0.0, "end": 0.4}, {"type": "word", "text": "two.", "start": 0.5, "end": 0.9},
            {"type": "word", "text": "three", "start": 1.0, "end": 1.3}, {"type": "word", "text": "four", "start": 2.0, "end": 2.4}]})
        self.assertEqual([(g["text"], g["start"], g["end"]) for g in r["segments"]],
                         [("one two.", 0.0, 0.9), ("three", 1.0, 1.3), ("four", 2.0, 2.4)])

    def test_translated_captions_on_a_scribe_response(self):                   # E4: caption lines timed by speech
        r = stt.from_scribe({"words": [{"type": "word", "text": w, "start": i * 0.5, "end": i * 0.5 + 0.4}
                                       for i, w in enumerate(["a", "b", "c.", "d", "e", "f"])]})
        lines = spread_lines(["First caption line", "Second line"], r["segments"])
        self.assertEqual(lines[0]["start"], 0.0)
        self.assertEqual(lines[-1]["end"], 2.9)
        self.assertLessEqual(lines[0]["end"], lines[1]["start"])

    def test_auto_falls_back_to_script_timing_with_needs_yes(self):            # E26
        import os
        from unittest import mock
        old = os.environ.pop("ELEVENLABS_API_KEY", None)
        try:
            with mock.patch.object(stt, "whisper", side_effect=stt.SttError("faster-whisper not installed")):
                r = stt.transcribe("x.wav", "auto", script="one two three", duration=3.0)
                self.assertTrue(r["needs_yes"])
                self.assertEqual(r["words"][-1]["end"], 3.0)
                with self.assertRaises(stt.SttError):
                    stt.transcribe("x.wav", "auto")                              # no script: no silent guess
        finally:
            if old is not None:
                os.environ["ELEVENLABS_API_KEY"] = old

    def test_whisper_words_are_stripped(self):
        r = stt.from_whisper([_S(" Hi there", 0, 1, [_W(" Hi", 0, .4), _W(" there", .4, 1)])], "en")
        self.assertEqual([w["text"] for w in r["words"]], ["Hi", "there"])
        self.assertEqual(r["segments"][0]["text"], "Hi there")

    def test_words_from_text_even_timing(self):
        r = stt.from_text("one two three four", 2.0)
        self.assertEqual(r["words"][-1]["end"], 2.0)
        self.assertEqual(r["words"][1]["start"], 0.5)
        with self.assertRaises(stt.SttError):
            stt.from_text("", 2)

    def test_elevenlabs_engine_never_falls_back(self):
        import os
        old = os.environ.pop("ELEVENLABS_API_KEY", None)
        try:
            with self.assertRaises(stt.SttError):
                stt.transcribe("x.wav", "elevenlabs")
        finally:
            if old is not None:
                os.environ["ELEVENLABS_API_KEY"] = old

    def test_unknown_engine(self):
        with self.assertRaises(stt.SttError):
            stt.transcribe("x.wav", "none")

    def test_cli_words_from_text(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "s.txt"; p.write_text("\ufeffa b", encoding="utf-8")
            out = subprocess.run([sys.executable, str(KIT / "stt.py"), "--words-from-text", str(p), "--duration", "1"],
                                 capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(out.returncode, 0, out.stdout)
            self.assertEqual(len(json.loads(out.stdout)["words"]), 2)


class Words(unittest.TestCase):
    def ws(self, *toks):
        return [{"w": t, "s": i * .3, "e": i * .3 + .25} for i, t in enumerate(toks)]

    def test_whole_word_replace_keeps_punctuation(self):
        out = words.apply_fix(self.ws("try", "chat", "gpt,", "chatgptx"), {"replace": {"chat gpt": "ChatGPT"}})
        self.assertEqual([w["w"] for w in out], ["try", "ChatGPT,", "chatgptx"])
        self.assertEqual(out[1]["e"], self.ws("a", "b", "c")[2]["e"])

    def test_drop_and_glue(self):
        out = words.apply_fix(self.ws("um", "Note", "book", "LM"), {"drop": ["um"], "glue": [["Note", "book"]]})
        self.assertEqual([w["w"] for w in out], ["Notebook", "LM"])

    def test_accepts_align_words_without_type(self):
        got = words.load_words({"words": [{"text": " hi ", "start": 0, "end": 1}]})
        self.assertEqual(got, [{"w": "hi", "s": 0.0, "e": 1.0}])

    def test_phrases_break_on_sentence_end_and_one_box_each(self):
        ph = words.mark_boxes(words.phrases(self.ws("free", "tools.", "free", "free")), ["free"])
        self.assertEqual([[w["w"] for w in p] for p in ph], [["free", "tools."], ["free", "free"]])
        self.assertEqual(sum("box" in w for w in ph[1]), 1)

    def test_phrase_mode_for_translated_captions(self):
        ph = words.phrase_mode({"lines": [{"text": "Three free tools", "start": 0, "end": 1.5}, {"text": " ", "start": 2, "end": 3}]})
        self.assertEqual(ph, [[{"w": "Three free tools", "s": 0.0, "e": 1.5}]])


class Stills(unittest.TestCase):
    def test_still_command_is_absolute_labelled_and_waits(self):               # E17
        cmd = stills.still_cmd("chrome", KIT / "index.html", 1.5, "o.png", 't=1.5 "that read PDFs"')
        self.assertIn("index.html?t=1.5&label=", cmd[-1])
        self.assertIn("--window-size=1080,1920", cmd)
        self.assertIn("--virtual-time-budget=5000", cmd)
        shot = next(c for c in cmd if c.startswith("--screenshot="))
        self.assertTrue(Path(shot.split("=", 1)[1]).is_absolute())

    def test_tile_label_from_scenes(self):                                    # E26: critic sees what is said
        sc = {"phrases": [[{"w": "Ask", "s": 0.2}, {"w": "anything", "s": 0.5}], [{"w": "300", "s": 3.1}]]}
        self.assertEqual(stills.label(sc, 1.5), 't=1.5 "Ask anything"')
        self.assertEqual(stills.label(sc, 0.0), "t=0")

    def test_tile_command_pads_to_a_full_grid(self):                          # E17
        cmd = stills.tile_cmd(["a.png", "b.png", "c.png", "d.png"], "c.png", 3)
        self.assertEqual(cmd.count("color=c=black:s=1080x1920:d=1"), 2)        # 4 stills + 2 black = 3 x 2
        chain = cmd[cmd.index("-filter_complex") + 1]
        self.assertIn("xstack=inputs=6:layout=0_0|360_0|720_0|0_640|360_640|720_640", chain)
        self.assertTrue(Path(cmd[-1]).is_absolute())
```
```python
if __name__ == "__main__":
    unittest.main()
```
- [ ] Step 2: Run `python -m unittest tests.test_select_kit -v`. Expected: `FileNotFoundError` for `kit/stt.py`.
- [ ] Step 3: Implement.
`.claude/skills/sos-select/kit/stt.py`:
```python
"""Word-level speech-to-text for the sos-select kit. MIT License (see repo LICENSE).

  python stt.py VOICE.wav --engine auto|elevenlabs|whisper [--model scribe_v2] [--language en] > stt.json
  python stt.py --words-from-text script.txt --duration 30 > stt.json     (no audio engine needed)

Output: {"engine", "language", "words": [{"type": "word", "text", "start", "end"}], "segments": [...]}
Rules: engine "elevenlabs" never falls back (a failure stops the run); "auto" tries ElevenLabs when
ELEVENLABS_API_KEY is set, else faster-whisper, else words timed from the script with needs_yes (the owner checks).
--language is the SPOKEN language (config speech_language; none = auto-detect). Words are always stripped.
"""
import argparse, json, os, sys, uuid, urllib.request
from pathlib import Path

SCRIBE_URL = "https://api.elevenlabs.io/v1/speech-to-text"


class SttError(ValueError):
    pass


SEGMENT_GAP_S = 0.5


def segments_from_words(words, gap=SEGMENT_GAP_S):
    """Scribe returns words only: a segment ends at a pause >= gap or after . ? ! (translated captions need them)."""
    segs, cur = [], []
    for w in words:
        if cur and (w["start"] - cur[-1]["end"] >= gap or cur[-1]["text"][-1:] in ".?!"):
            segs.append(cur); cur = []
        cur.append(w)
    if cur:
        segs.append(cur)
    return [{"text": " ".join(w["text"] for w in s), "start": s[0]["start"], "end": s[-1]["end"],
             "words": len(s)} for s in segs]


def from_scribe(resp):
    words = [{"type": "word", "text": w["text"].strip(), "start": float(w["start"]), "end": float(w["end"])}
             for w in resp.get("words", []) if w.get("type", "word") == "word" and w.get("text", "").strip()]
    return {"engine": "elevenlabs", "language": resp.get("language_code"), "words": words,
            "segments": segments_from_words(words)}


def from_whisper(segments, language):
    words, segs = [], []
    for s in segments:
        segs.append({"text": s.text.strip(), "start": float(s.start), "end": float(s.end),
                     "words": len([w for w in (s.words or []) if w.word.strip()])})
        for w in (s.words or []):
            if w.word.strip():
                words.append({"type": "word", "text": w.word.strip(), "start": float(w.start), "end": float(w.end)})
    return {"engine": "whisper", "language": language, "words": words, "segments": segs}


def from_text(text, duration):
    """Evenly timed words for a voice-less dry run (demo, tests, storyboards before recording)."""
    toks = text.split()
    if not toks or duration <= 0:
        raise SttError("words-from-text needs text and a positive --duration")
    step = duration / len(toks)
    words = [{"type": "word", "text": t, "start": round(i * step, 3), "end": round((i + 1) * step, 3)}
             for i, t in enumerate(toks)]
    return {"engine": "text", "language": None, "words": words, "segments": []}


def _multipart(fields, file_field, path):
    b = uuid.uuid4().hex
    out = []
    for k, v in fields.items():
        out.append(f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
    out.append(f'--{b}\r\nContent-Disposition: form-data; name="{file_field}"; filename="{Path(path).name}"\r\n'
               f'Content-Type: application/octet-stream\r\n\r\n'.encode() + Path(path).read_bytes() + b"\r\n")
    out.append(f"--{b}--\r\n".encode())
    return b"".join(out), b


def scribe(path, model, language=None, key=None):
    key = key or os.environ.get("ELEVENLABS_API_KEY")
    if not key:
        raise SttError("ELEVENLABS_API_KEY is not set")
    fields = {"model_id": model, "timestamps_granularity": "word", "tag_audio_events": "false"}
    if language:
        fields["language_code"] = language
    body, b = _multipart(fields, "file", path)
    req = urllib.request.Request(SCRIBE_URL, data=body, method="POST", headers={
        "xi-api-key": key, "Content-Type": f"multipart/form-data; boundary={b}"})
    try:
        with urllib.request.urlopen(req, timeout=600) as r:
            return from_scribe(json.loads(r.read().decode("utf-8")))
    except Exception as e:  # network, HTTP, JSON
        raise SttError(f"ElevenLabs Scribe failed: {e}") from e


def whisper(path, model="small", language=None):
    try:
        from faster_whisper import WhisperModel
    except ImportError as e:
        raise SttError("faster-whisper is not installed (pip install faster-whisper)") from e
    segs, info = WhisperModel(model, compute_type="int8").transcribe(str(path), word_timestamps=True, language=language)
    return from_whisper(list(segs), info.language)


def transcribe(path, engine, model="scribe_v2", whisper_model="small", language=None, script=None, duration=None):
    """language = the spoken language (None = auto-detect). script + duration let `auto` fall back to
    script-timed words (needs_yes) on a machine with no key and no faster-whisper."""
    if engine == "elevenlabs":
        return scribe(path, model, language)          # no fallback, by design
    if engine == "whisper":
        return whisper(path, whisper_model, language)
    if engine == "auto":
        if os.environ.get("ELEVENLABS_API_KEY"):
            try:
                return scribe(path, model, language)
            except SttError as e:
                print(f"stt: {e}; falling back to whisper (engine auto)", file=sys.stderr)
        try:
            return whisper(path, whisper_model, language)
        except SttError as e:
            if not (script and duration):
                raise
            print(f"stt: {e}; timing words from the script instead (you will be asked to check)", file=sys.stderr)
            return {**from_text(script, duration), "needs_yes": True}
    raise SttError(f"unknown engine {engine!r} (auto|elevenlabs|whisper; use --words-from-text for none)")


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("audio", nargs="?")
    ap.add_argument("--engine", default="auto")
    ap.add_argument("--model", default="scribe_v2")
    ap.add_argument("--whisper-model", default="small")
    ap.add_argument("--language")
    ap.add_argument("--words-from-text")
    ap.add_argument("--duration", type=float, default=0)
    a = ap.parse_args(argv)
    try:
        if a.words_from_text:
            res = from_text(Path(a.words_from_text).read_text(encoding="utf-8-sig"), a.duration)
        elif a.audio:
            res = transcribe(a.audio, a.engine, a.model, a.whisper_model, a.language)
        else:
            raise SttError("give an audio file or --words-from-text")
    except (SttError, OSError) as e:
        print(json.dumps({"error": str(e)}))
        return 2
    print(json.dumps(res, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
```
`.claude/skills/sos-select/kit/words.py`:
```python
"""Turn timed words (stt.py or tools.pipeline.align output) into the caption JSON the engine reads.
MIT License (see repo LICENSE).

  python words.py words.json --boxes boxes.json --fix fix.json > captions.json
  python words.py lines.json --phrases > captions.json        (translated captions: {"lines":[{text,start,end}]})

fix.json  : {"replace": {"chat gpt": "ChatGPT"}, "drop": ["um"], "glue": [["Note", "book"]]}  (whole words only)
boxes.json: ["ChatGPT", "free"]  words that get the highlight box (max one box per phrase)
Output    : {"phrases": [[{"w", "s", "e", "box"?}, ...], ...]}
"""
import argparse, json, re, sys
from pathlib import Path

PUNCT = re.compile(r"^(\W*)(.*?)(\W*)$", re.S)
MAX_CHARS, MAX_WORDS, GAP_S = 22, 4, 0.35


def _core(t):
    return PUNCT.match(t).group(2).lower()


def load_words(data):
    """Accepts stt.py output (words with type) and align output (words without type)."""
    ws = data["words"] if isinstance(data, dict) else data
    return [{"w": w["text"].strip(), "s": float(w["start"]), "e": float(w["end"])}
            for w in ws if w.get("type", "word") == "word" and w["text"].strip()]


def apply_fix(words, fix):
    drop = {d.lower() for d in fix.get("drop", [])}
    words = [w for w in words if _core(w["w"]) not in drop]
    for a, b in fix.get("glue", []):
        out = []
        for w in words:
            if out and _core(out[-1]["w"]) == a.lower() and _core(w["w"]) == b.lower():
                out[-1] = {"w": out[-1]["w"].rstrip() + w["w"], "s": out[-1]["s"], "e": w["e"]}
            else:
                out.append(w)
        words = out
    for src, dst in fix.get("replace", {}).items():
        n = len(src.split())
        low = [s.lower() for s in src.split()]
        out, i = [], 0
        while i < len(words):
            seq = words[i:i + n]
            if len(seq) == n and [_core(w["w"]) for w in seq] == low:
                pre, _, _ = PUNCT.match(seq[0]["w"]).groups()
                _, _, post = PUNCT.match(seq[-1]["w"]).groups()
                out.append({"w": pre + dst + post, "s": seq[0]["s"], "e": seq[-1]["e"]})
                i += n
            else:
                out.append(words[i]); i += 1
        words = out
    return words


def phrases(words, max_chars=MAX_CHARS, max_words=MAX_WORDS, gap=GAP_S):
    out, cur = [], []
    for w in words:
        text = " ".join(x["w"] for x in cur + [w])
        if cur and (len(text) > max_chars or len(cur) >= max_words or w["s"] - cur[-1]["e"] > gap
                    or cur[-1]["w"][-1:] in ".?!"):
            out.append(cur); cur = []
        cur.append(w)
    if cur:
        out.append(cur)
    return out


def mark_boxes(phr, boxes):
    want = [b.lower() for b in boxes]
    for p in phr:
        for k, w in enumerate(p):
            if _core(w["w"]) in want:
                w["box"] = 1
                break                      # max one box per phrase
    return phr


def phrase_mode(data):
    """Translated captions: one caption per line, shown whole (no per-word timing exists)."""
    return [[{"w": ln["text"].strip(), "s": float(ln["start"]), "e": float(ln["end"])}]
            for ln in data["lines"] if ln["text"].strip()]


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("--fix")
    ap.add_argument("--boxes")
    ap.add_argument("--phrases", action="store_true")
    ap.add_argument("--max-chars", type=int, default=MAX_CHARS)
    a = ap.parse_args(argv)
    data = json.loads(Path(a.src).read_text(encoding="utf-8-sig"))
    if a.phrases:
        phr = phrase_mode(data)
    else:
        ws = load_words(data)
        if a.fix:
            ws = apply_fix(ws, json.loads(Path(a.fix).read_text(encoding="utf-8-sig")))
        phr = phrases(ws, a.max_chars)
        if a.boxes:
            phr = mark_boxes(phr, json.loads(Path(a.boxes).read_text(encoding="utf-8-sig")))
    print(json.dumps({"phrases": phr}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
```
`.claude/skills/sos-select/kit/stills.py`:
```python
"""Stills + contact sheet for the stills gate. MIT License (see repo LICENSE).

  python stills.py VIDEO_DIR OUT_DIR --times 0.5,3.2,6.4 [--chrome PATH] [--ffmpeg PATH]

Headless Chrome --screenshot of index.html?t=T&label=... for each time (HyperFrames' own snapshot skips VP9-alpha
overlays, so this route is used for stills). Each tile is labelled "t=1.5 'the phrase on screen'" for the critic.
Then ffmpeg tiles them into contact.png (padded with black tiles to a full grid).
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote

REPO = Path(__file__).resolve().parents[4]
if (REPO / "tools" / "pipeline" / "env.py").exists() and str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))
try:                                                   # inside the repo: the one shared finder (E10)
    from tools.pipeline.env import find_chrome as _find_chrome
except ImportError:                                    # kit copied elsewhere: PATH only
    def _find_chrome(cfg=None):
        names = ("chrome", "google-chrome", "chromium", "chromium-browser", "msedge")
        return (cfg or {}).get("chrome_bin") or next((shutil.which(n) for n in names if shutil.which(n)), None)


def scenes(video_dir):
    text = (Path(video_dir) / "assets" / "scenes.js").read_text(encoding="utf-8-sig")
    m = re.search(r"window\.SCENES\s*=\s*(\{.*\})\s*;?\s*$", text, re.S)
    return json.loads(m.group(1)) if m else {"phrases": []}


def label(sc, t):
    """'t=1.5 "that read PDFs"': the phrase that has started by t (or none)."""
    on = [p for p in sc.get("phrases", []) if p and p[0]["s"] <= t]
    words = " ".join(w["w"] for w in on[-1]) if on else ""
    return f't={t:g} "{words}"' if words else f"t={t:g}"


def still_cmd(chrome, html, t, out, text=""):
    url = Path(html).resolve().as_uri() + f"?t={t}" + (f"&label={quote(text)}" if text else "")
    return [chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--window-size=1080,1920",
            "--virtual-time-budget=5000", f"--screenshot={Path(out).resolve()}", url]


def tile_cmd(pngs, out, cols=3, ffmpeg="ffmpeg"):
    """Grid of 360 px tiles; missing cells are black tiles so xstack always gets cols x rows inputs."""
    rows = -(-len(pngs) // cols)
    cells = cols * rows
    cmd = [ffmpeg, "-y", "-loglevel", "error"]
    for p in pngs:
        cmd += ["-i", str(p)]
    for _ in range(cells - len(pngs)):
        cmd += ["-f", "lavfi", "-i", "color=c=black:s=1080x1920:d=1"]
    chain = "".join(f"[{i}:v]scale=360:640,setsar=1[s{i}];" for i in range(cells))
    if cells == 1:
        chain += "[s0]null"
    else:
        layout = "|".join(f"{(i % cols) * 360}_{(i // cols) * 640}" for i in range(cells))
        chain += "".join(f"[s{i}]" for i in range(cells)) + f"xstack=inputs={cells}:layout={layout}"
    return cmd + ["-filter_complex", chain, "-frames:v", "1", str(Path(out).resolve())]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("video_dir"); ap.add_argument("out"); ap.add_argument("--times", required=True)
    ap.add_argument("--chrome"); ap.add_argument("--ffmpeg")
    a = ap.parse_args(argv)
    chrome = a.chrome or _find_chrome({})
    ffmpeg = a.ffmpeg or shutil.which("ffmpeg")
    if not chrome or not ffmpeg:
        print(f"stills: missing {'Chrome (or --chrome)' if not chrome else ''} {'ffmpeg (or --ffmpeg)' if not ffmpeg else ''}",
              file=sys.stderr)
        return 2
    out = Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    sc, pngs = scenes(a.video_dir), []
    for i, t in enumerate(float(x) for x in a.times.split(",")):
        p = out / f"still-{i:02d}.png"
        subprocess.run(still_cmd(chrome, Path(a.video_dir) / "index.html", t, p, label(sc, t)),
                       check=True, capture_output=True)
        if not p.exists():
            print(f"stills: Chrome wrote no file for t={t} ({p})", file=sys.stderr)
            return 2
        pngs.append(p)
    subprocess.run(tile_cmd(pngs, out / "contact.png", min(3, len(pngs)), ffmpeg), check=True)
    print(json.dumps({"contact": str(out / "contact.png"), "stills": [{"t": float(t), "png": str(p)} for t, p in
                      zip(a.times.split(","), pngs)]}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
```
- [ ] Step 4: Run it. Expected: 17 tests OK.
- [ ] Step 5: Commit `"sos-select kit: word-level stt + segments, caption words, labelled stills (D11, E4, E17)"`.

### Task 5.2: The look, the engine, the skill
**Files:** Create in `.claude/skills/sos-select/`:
- `kit/assets/core.js`, `kit/core.test.cjs`, `kit/assets/select.js`, `kit/assets/select.css`,
  `kit/assets/probe.js`, `kit/index.html`, `kit/cover.html`;
- `kit/assets/example-scenes.js`, plus a copy of it as `kit/assets/scenes.js`;
- `kit/assets/fonts/README.md`, `SKILL.md`.

Also create `pipeline/lessons/select.md`. Modify `tests/test_select_kit.py` (add part 2), `.claude-plugin/plugin.json`
and `THIRD_PARTY.md`.

**Interfaces:**
- `core.js` exports (Node `module.exports`, browser `window.SELCORE`):
  - `LOOK`: fps 30, enterFrames 7, exitFrames 6, wipeFrames 6, fillDelayFrames 2, holdAfterS 0.8, hideGapS 1.2,
    pushMax 1.05, panMaxPx 40;
  - `seg`, `enter`, `exit`;
  - `activePhrase(phrases, t)`, `wordStates(phrase, t)` (`past|now|future`), `highlight(phrase, t)`,
    `camera(t, shot)` (`{s, x, y}`, y always 0).
- `window.SCENES = {duration, shots: [{a, b, pan, cards: [{at, out?, y, label, title, rows}]}], phrases}` is the
  only file a storyboard maker edits. The body after `window.SCENES =` is strict JSON (E8: code measures it).
- `select.js`:
  - `window.__renderAt(t)`;
  - listens for `hf-seek` (HyperFrames);
  - `?t=` renders that time for stills; `?label=` shows the tile label;
  - `?probe=1` calls `window.SELPROBE()` (`probe.js`), which writes the `pipeline/specs/probe.md` list of the
    visible, non-empty `[data-probe]` elements into `<pre id="probe">` (read by `checks.chrome_rects`). The
    caption is `data-probe-kind="caption"`, cards `card` (E2).
- Layout (E3): caption top ~1060 px (two lines end by 1248), cards at y 300-950, all inside the safe box.
- The `index.html` root follows the HyperFrames contract: `id="root"`, `data-composition-id`, `data-start="0"`,
  a STATIC `data-duration` (the storyboard check rewrites it from `SCENES.duration`, E16), `data-width="1080"`,
  `data-height="1920"`. The audio element is a clip: `id="voice" class="clip" src="assets/voice.wav"
  data-start="0" data-track-index="1" data-volume="1"`.
- `cover.html` is a 1080x1920 cover with two probed texts (kicker + title) and the same probe (E2).
- No timers and no randomness (the test greps for `setTimeout|setInterval|Math.random|requestAnimationFrame`).
- [ ] Step 1: Append part 2 of the test (replace the `if __name__` block from part 1 with this, which ends in its
  own `if __name__` block).
`tests/test_select_kit.py (part 2)`:
```python
class Look(unittest.TestCase):
    FILES = ["index.html", "cover.html", "stt.py", "words.py", "stills.py", "core.test.cjs", "assets/core.js",
             "assets/select.js", "assets/select.css", "assets/probe.js", "assets/example-scenes.js"]

    def test_mit_header_in_every_file(self):
        for f in self.FILES + ["../SKILL.md"]:
            self.assertIn("MIT", (KIT / f).read_text(encoding="utf-8")[:400], f)

    def test_root_follows_hyperframes_contract(self):
        html = (KIT / "index.html").read_text(encoding="utf-8")
        for attr in ('id="root"', "data-composition-id=", 'data-start="0"', "data-duration=",
                     'data-width="1080"', 'data-height="1920"'):
            self.assertIn(attr, html)

    def test_no_timers_or_random(self):
        for f in ("assets/core.js", "assets/select.js", "assets/probe.js"):
            src = (KIT / f).read_text(encoding="utf-8")
            self.assertIsNone(re.search(r"setTimeout|setInterval|Math\.random|requestAnimationFrame", src), f)

    def test_diverged_from_private_kit(self):
        # private kit markers, built from parts so this file does not hold them whole
        banned = ["#0a0" + "90e", "#3d7" + "cf0", "#10" + "295a", "#f2c" + "14e", "#e54" + "84d",
                  "Fig" + "tree", "Gei" + "stMono", "Noto" + "ML", "re" + "f4", "back" + ".out", "sf" + "x/"]
        for f in self.FILES + ["../SKILL.md", "assets/fonts/README.md"]:
            src = (KIT / f).read_text(encoding="utf-8")
            for b in banned:
                self.assertNotIn(b.lower(), src.lower(), f"{f}: {b}")

    @unittest.skipIf(shutil.which("node") is None, "node not installed")
    def test_core_js_unit_tests(self):
        r = subprocess.run(["node", "--test", str(KIT / "core.test.cjs")], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


@unittest.skipIf(env.find_chrome({}) is None, "Chrome/Edge not installed")
class ChromeProbe(unittest.TestCase):
    """The real page in headless Chrome: probe output -> the same checks the pipeline runs (E2, E3)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name) / "video"
        shutil.copytree(KIT, self.dir, ignore=shutil.ignore_patterns("*.py", "*.cjs", "__pycache__"))
        shutil.copy(self.dir / "assets" / "example-scenes.js", self.dir / "assets" / "scenes.js")

    def tearDown(self):
        self.tmp.cleanup()

    def test_caption_and_cards_inside_the_safe_box_at_1_5_s(self):
        rects = K.chrome_rects(env.find_chrome({}), self.dir / "index.html", 1.5)
        caption = next(r for r in rects if r["kind"] == "caption")
        self.assertGreaterEqual(caption["y"], 1000)                            # caption top ~1060 (E3)
        self.assertLessEqual(caption["y"] + caption["h"], 1248)
        self.assertTrue(any(r["kind"] == "card" for r in rects))
        spec = (ROOT / "pipeline" / "specs" / "instagram.md").read_text(encoding="utf-8")
        res = K.check_storyboard({"1.5": rects}, [0.1, 2.0, 4.0, 6.0, 8.0], 9.0, K.parse_box(spec, "SAFE BOX"), DEFAULTS)
        self.assertEqual(res["failures"], [])

    def test_cover_probe(self):
        rects = K.chrome_rects(env.find_chrome({}), self.dir / "cover.html", 0)
        self.assertEqual(sorted(r["id"] for r in rects), ["kicker", "title"])


if __name__ == "__main__":
    unittest.main()
```
`.claude/skills/sos-select/kit/core.test.cjs`:
```javascript
// node --test .claude/skills/sos-select/kit/core.test.cjs   (MIT; runs in CI when Node is installed)
const test = require("node:test");
const assert = require("node:assert");
const C = require("./assets/core.js");

const P = (...ws) => ws.map(([w, s, e, box]) => ({ w, s, e, ...(box ? { box } : {}) }));

test("enter is eased, ends at 1, never overshoots", () => {
  assert.strictEqual(C.enter(0.9, 1), 0);
  assert.strictEqual(C.enter(1 + 7 / 30, 1), 1);
  for (let f = 0; f <= 10; f++) assert.ok(C.enter(1 + f / 30, 1) <= 1);
});

test("active phrase hides after a long gap", () => {
  const ps = [P(["a", 0, 0.4]), P(["b", 3, 3.4])];
  assert.strictEqual(C.activePhrase(ps, 0.2), 0);
  assert.strictEqual(C.activePhrase(ps, 1.5), -1);
  assert.strictEqual(C.activePhrase(ps, 3.1), 1);
});

test("word states are karaoke", () => {
  assert.deepStrictEqual(C.wordStates(P(["a", 0, 1], ["b", 1, 2], ["c", 2, 3]), 1.5), ["past", "now", "future"]);
});

test("highlight wipes after its word starts", () => {
  const p = P(["free", 1, 1.3, 2], ["tools", 1.3, 1.6]);
  assert.strictEqual(C.highlight(p, 0.9).on, false);
  const h = C.highlight(p, 1 + 6 / 30);
  assert.deepStrictEqual([h.on, h.from, h.to, h.wipe], [true, 0, 1, 1]);
});

test("camera never rolls and pans at most 40 px", () => {
  const c = C.camera(10, { a: 0, b: 4, pan: 300 });
  assert.deepStrictEqual(c, { s: 1.05, x: 40, y: 0 });
});
```
- [ ] Step 2: Run `python -m unittest tests.test_select_kit -v`. Expected: the Look tests fail with
  `FileNotFoundError` (the Chrome tests skip without Chrome, else fail the same way).
- [ ] Step 3: Implement the look and engine.
`.claude/skills/sos-select/kit/assets/core.js`:
```javascript
/* sos-select public preset - core timing (pure functions, no DOM). MIT License, see the repo LICENSE.
   Its own look and numbers (not measured from any creator's reel): calm eased entries, no overshoot, no roll. */
(function (root) {
  const LOOK = {
    fps: 30,
    enterFrames: 7,          // power3.out, no overshoot
    exitFrames: 6,           // power2.in
    wipeFrames: 6,           // highlight wipes left to right
    fillDelayFrames: 2,      // highlight fill after the wipe starts
    holdAfterS: 0.8,         // a phrase stays this long after its last word ...
    hideGapS: 1.2,           // ... when the next phrase is further away than this
    pushMax: 1.05,           // camera push over a whole shot (no roll)
    panMaxPx: 40,
  };
  const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
  const E = {
    lin: u => u,
    p2in: u => u * u,
    p3out: u => 1 - Math.pow(1 - u, 3),
    sineIO: u => -(Math.cos(Math.PI * u) - 1) / 2,
  };
  const seg = (t, a, b, e = E.lin) => (b <= a ? (t >= b ? 1 : 0) : e(clamp((t - a) / (b - a))));
  const enter = (t, at) => seg(t, at, at + LOOK.enterFrames / LOOK.fps, E.p3out);
  const exit = (t, at) => 1 - seg(t, at, at + LOOK.exitFrames / LOOK.fps, E.p2in);

  function activePhrase(phrases, t) {
    let act = -1;
    for (let i = 0; i < phrases.length; i++) if (phrases[i][0].s <= t) act = i;
    if (act < 0) return -1;
    const p = phrases[act], end = p[p.length - 1].e;
    const next = phrases[act + 1] ? phrases[act + 1][0].s : Infinity;
    return next - end > LOOK.hideGapS && t > end + LOOK.holdAfterS ? -1 : act;
  }

  // karaoke: the whole phrase is on screen; each word is future / now / past
  function wordStates(phrase, t) {
    let now = -1;
    phrase.forEach((w, k) => { if (w.s <= t) now = k; });
    return phrase.map((w, k) => (k < now ? "past" : k === now ? "now" : "future"));
  }

  function highlight(phrase, t) {
    const k = phrase.findIndex(w => w.box);
    if (k < 0 || t < phrase[k].s) return { on: false, wipe: 0, fill: 0, from: k, to: k };
    const at = phrase[k].s, f = 1 / LOOK.fps;
    return { on: true, from: k, to: Math.min(k + phrase[k].box, phrase.length) - 1,
             wipe: seg(t, at, at + LOOK.wipeFrames * f, E.sineIO),
             fill: seg(t, at + LOOK.fillDelayFrames * f, at + (LOOK.fillDelayFrames + LOOK.wipeFrames) * f, E.lin) };
  }

  // shot = {a, b, pan}: slow push 1 -> pushMax and a pan of at most panMaxPx across the shot
  function camera(t, shot) {
    const u = seg(t, shot.a, shot.b, E.sineIO);
    const pan = clamp(shot.pan || 0, -LOOK.panMaxPx, LOOK.panMaxPx);
    return { s: 1 + (LOOK.pushMax - 1) * u, x: pan * u, y: 0 };
  }

  const api = { LOOK, E, clamp, seg, enter, exit, activePhrase, wordStates, highlight, camera };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.SELCORE = api;
})(typeof window !== "undefined" ? window : this);
```
`.claude/skills/sos-select/kit/assets/select.css`:
```css
/* sos-select public preset - look. MIT License (see repo LICENSE). Fonts: Inter + JetBrains Mono (SIL OFL 1.1). */
@font-face { font-family: "Inter"; src: url("fonts/Inter-SemiBold.woff2") format("woff2"); font-weight: 600; }
@font-face { font-family: "JetBrains Mono"; src: url("fonts/JetBrainsMono-Medium.woff2") format("woff2"); font-weight: 500; }
:root {
  --bg: #0f1115; --dot: rgba(255,255,255,.06); --ink: #f4f5f7; --dim: rgba(244,245,247,.42);
  --accent: #2dd4bf; --accent-fill: rgba(45,212,191,.18); --card: #181b22; --card-edge: rgba(255,255,255,.08);
  --sans: "Inter", system-ui, "Segoe UI", Roboto, sans-serif; --mono: "JetBrains Mono", ui-monospace, Consolas, monospace;
}
* { box-sizing: border-box; margin: 0; }
html, body { width: 1080px; height: 1920px; overflow: hidden; background: var(--bg); }
#root { position: relative; width: 1080px; height: 1920px; overflow: hidden; font-family: var(--sans); color: var(--ink);
  background-color: var(--bg); background-image: radial-gradient(var(--dot) 2px, transparent 2px); background-size: 48px 48px; }
#stage { position: absolute; inset: 0; transform-origin: 50% 45%; }
.card { position: absolute; left: 140px; width: 800px; border-radius: 28px; background: var(--card);
  border: 1px solid var(--card-edge); padding: 44px 48px; box-shadow: 0 24px 60px rgba(0,0,0,.35); }
.card .label { font: 500 26px var(--mono); color: var(--accent); letter-spacing: .02em; }
.card .title { font: 600 56px/1.12 var(--sans); margin-top: 14px; }
.card .row { display: flex; justify-content: space-between; font: 500 30px var(--mono); color: var(--dim); margin-top: 22px; }
/* caption block: top 1060, two lines end by ~1210 (inside the safe box, y <= 1248); cards live at y 300-950 */
#caption { position: absolute; left: 90px; right: 90px; top: 1060px; text-align: center;
  font: 600 64px/1.15 var(--sans); }
#caption .w { position: relative; display: inline-block; margin: 0 .14em; transition: none; }
#caption .w.future { color: var(--dim); }
#caption .w.now, #caption .w.past { color: var(--ink); }
#caption .hl { position: absolute; top: -6px; bottom: -6px; left: -14px; border-radius: 16px;
  background: var(--accent-fill); box-shadow: inset 0 0 0 3px var(--accent); transform-origin: 0 50%; }
#probe { display: none; }
#still-label { position: absolute; left: 24px; top: 24px; padding: 10px 18px; border-radius: 12px;
  font: 500 30px var(--mono); color: #0f1115; background: #f4f5f7; }  /* stills only (?label=), never rendered */
.cover-title { position: absolute; left: 90px; right: 90px; top: 700px; text-align: center;
  font: 600 120px/1.05 var(--sans); }
.cover-kicker { position: absolute; left: 90px; right: 90px; top: 560px; text-align: center;
  font: 500 44px var(--mono); color: var(--accent); }
```
`.claude/skills/sos-select/kit/assets/select.js`:
```javascript
/* sos-select public preset - DOM engine. MIT License (see repo LICENSE).
   Seekable for HyperFrames (hf-seek), ?t=SECONDS for stills, ?label=TEXT tags a still, ?probe=1 writes the probe
   list (pipeline/specs/probe.md) into <pre id="probe">. */
(function () {
  const C = window.SELCORE, L = C.LOOK;
  const S = window.SCENES;                    // {duration, shots:[{a,b,pan,cards:[{at,out,y,label,title,rows}]}], phrases}
  const root = document.getElementById("root"), stage = document.getElementById("stage");
  const cap = document.getElementById("caption");
  const cards = [];
  S.shots.forEach((shot, i) => shot.cards.forEach(c => {
    const el = document.createElement("div");
    el.className = "card"; el.dataset.probe = "card-" + i + "-" + cards.length; el.dataset.probeKind = "card";
    el.style.top = c.y + "px";
    el.innerHTML = `<div class="label">${c.label}</div><div class="title">${c.title}</div>` +
      (c.rows || []).map(r => `<div class="row"><span>${r[0]}</span><span>${r[1]}</span></div>`).join("");
    stage.appendChild(el); cards.push({ el, c, shot });
  }));

  let shownPhrase = -2;
  function renderCaption(t) {
    const k = C.activePhrase(S.phrases, t);
    if (k !== shownPhrase) {
      cap.innerHTML = k < 0 ? "" : S.phrases[k].map((w, j) => `<span class="w" data-j="${j}">${w.w}</span>`).join("");
      shownPhrase = k;
    }
    if (k < 0) return;
    const p = S.phrases[k], st = C.wordStates(p, t), spans = cap.querySelectorAll(".w");
    spans.forEach((s, j) => { s.className = "w " + st[j]; });
    const fade = C.seg(t, p[0].s, p[0].s + 4 / L.fps);
    cap.style.opacity = fade; cap.style.transform = `translateY(${(1 - fade) * 18}px)`;
    const h = C.highlight(p, t);
    cap.querySelectorAll(".hl").forEach(x => x.remove());
    if (h.on) {
      const a = spans[h.from], b = spans[h.to], hl = document.createElement("span");
      hl.className = "hl"; hl.style.width = (b.offsetLeft + b.offsetWidth - a.offsetLeft + 28) + "px";
      hl.style.transform = `scaleX(${h.wipe})`; hl.style.opacity = 0.4 + 0.6 * h.fill;
      a.appendChild(hl);
    }
  }

  function renderAt(t) {
    const shot = S.shots.find(s => t >= s.a && t < s.b) || S.shots[S.shots.length - 1];
    const cam = C.camera(t, shot);
    stage.style.transform = `translate(${cam.x}px, ${cam.y}px) scale(${cam.s})`;
    cards.forEach(({ el, c, shot: sh }) => {
      const vis = t >= sh.a && t < sh.b && t >= sh.a + c.at;
      const u = vis ? C.enter(t, sh.a + c.at) * (c.out != null ? C.exit(t, sh.a + c.out) : 1) : 0;
      el.style.opacity = u; el.style.transform = `translateY(${(1 - u) * 40}px)`;
    });
    renderCaption(t);
  }

  window.__renderAt = renderAt;
  window.addEventListener("hf-seek", e => { renderAt(e.detail.time); });
  const q = new URLSearchParams(location.search);
  renderAt(q.has("t") ? parseFloat(q.get("t")) : 0);
  if (q.has("label")) {
    const tag = document.createElement("div");
    tag.id = "still-label"; tag.textContent = q.get("label"); root.appendChild(tag);
  }
  if (q.get("probe") === "1") window.SELPROBE();
})();
```
`.claude/skills/sos-select/kit/assets/probe.js`:
```javascript
/* sos-select probe (pipeline/specs/probe.md). MIT License (see repo LICENSE).
   Writes [{id, kind, x, y, w, h, font_px}] of every visible, non-empty [data-probe] element into <pre id="probe">. */
window.SELPROBE = function () {
  const out = [];
  document.querySelectorAll("[data-probe]").forEach(el => {
    const r = el.getBoundingClientRect(), cs = getComputedStyle(el);
    const visible = parseFloat(cs.opacity) > 0.01 && cs.display !== "none" && r.width > 0 && r.height > 0;
    if (!visible || !el.textContent.trim()) return;                 // empty or hidden: nothing to measure
    let font = 0;
    el.querySelectorAll("*").forEach(c => { font = Math.max(font, parseFloat(getComputedStyle(c).fontSize) || 0); });
    out.push({ id: el.dataset.probe, kind: el.dataset.probeKind || "text",
               x: Math.round(r.left), y: Math.round(r.top), w: Math.round(r.width), h: Math.round(r.height),
               font_px: Math.round(Math.max(font, parseFloat(cs.fontSize) || 0)) });
  });
  document.getElementById("probe").textContent = JSON.stringify(out);
};
```
`.claude/skills/sos-select/kit/index.html`:
```html
<!DOCTYPE html>
<!-- sos-select public preset - composition shell. MIT License (see repo LICENSE).
     data-duration is written from SCENES.duration by the pipeline (tools/pipeline/video.set_duration). -->
<html><head><meta charset="utf-8"><title>sos-select</title>
<link rel="stylesheet" href="assets/select.css"></head>
<body>
<div id="root" data-composition-id="sos-select" data-start="0" data-duration="9" data-width="1080" data-height="1920">
  <div id="stage"></div>
  <div id="caption" data-probe="caption" data-probe-kind="caption"></div>
  <audio id="voice" class="clip" src="assets/voice.wav" data-start="0" data-track-index="1" data-volume="1"></audio>
</div>
<pre id="probe"></pre>
<script src="assets/core.js"></script>
<script src="assets/scenes.js"></script>
<script src="assets/probe.js"></script>
<script src="assets/select.js"></script>
</body></html>
```
`.claude/skills/sos-select/kit/cover.html`:
```html
<!DOCTYPE html>
<!-- sos-select cover (1080x1920; the grid shows the centre 3:4). MIT License (see repo LICENSE).
     Edit the two texts; ?probe=1 writes the probe list for the cover checks (pipeline/specs/probe.md). -->
<html><head><meta charset="utf-8"><title>sos-select cover</title>
<link rel="stylesheet" href="assets/select.css"></head>
<body>
<div id="root" data-composition-id="sos-select-cover" data-start="0" data-duration="1" data-width="1080" data-height="1920">
  <div class="cover-kicker" data-probe="kicker" data-probe-kind="text">3 FREE TOOLS</div>
  <div class="cover-title" data-probe="title" data-probe-kind="text">Read any PDF in a minute</div>
</div>
<pre id="probe"></pre>
<script src="assets/probe.js"></script>
<script>if (new URLSearchParams(location.search).get("probe") === "1") window.SELPROBE();</script>
</body></html>
```
`.claude/skills/sos-select/kit/assets/example-scenes.js`:
```javascript
/* sos-select example scenes (copy to scenes.js and edit). MIT License (see repo LICENSE).
   The body after "window.SCENES =" must stay strict JSON: the pipeline reads it to measure the pace. */
window.SCENES = {
  "duration": 9,
  "shots": [
    {"a": 0, "b": 3, "pan": -30, "cards": [{"at": 0.1, "y": 380, "label": "01 / READ", "title": "Ask a PDF anything", "rows": [["pages", "300"], ["cost", "free tier"]]}]},
    {"a": 3, "b": 6, "pan": 30, "cards": [{"at": 0.1, "y": 380, "label": "02 / SUMMARISE", "title": "One-page summary in seconds", "rows": [["formats", "pdf, docx"]]}]},
    {"a": 6, "b": 9, "pan": 0, "cards": [{"at": 0.1, "y": 380, "label": "03 / CITE", "title": "Answers point to the page", "rows": [["sources", "inline"]]}]}
  ],
  "phrases": [
    [{"w": "3", "s": 0.2, "e": 0.4}, {"w": "free", "s": 0.4, "e": 0.7, "box": 2}, {"w": "tools", "s": 0.7, "e": 1.0}],
    [{"w": "that", "s": 1.1, "e": 1.3}, {"w": "read", "s": 1.3, "e": 1.6}, {"w": "PDFs", "s": 1.6, "e": 2.0}],
    [{"w": "for", "s": 2.0, "e": 2.2}, {"w": "you.", "s": 2.2, "e": 2.6}]
  ]
};
```
  Copy it: `cp .claude/skills/sos-select/kit/assets/example-scenes.js .claude/skills/sos-select/kit/assets/scenes.js`.
`.claude/skills/sos-select/kit/assets/fonts/README.md`:
```markdown
Put `Inter-SemiBold.woff2` and `JetBrainsMono-Medium.woff2` here (both SIL Open Font License 1.1,
from rsms.me/inter and jetbrains.com/lp/mono). They are not committed; without them the system font is used.
```
- [ ] Step 4: The skill file and the lessons file.
`.claude/skills/sos-select/SKILL.md`:
```markdown
---
name: sos-select
description: Build a calm, dark, faceless explainer reel (voice + phrase captions with a soft highlight on the key word + invented UI cards) as a HyperFrames composition, then stills, then an MP4. Used by the pipeline's storyboard and render steps when the preset is "select".
---
<!-- MIT License (see repo LICENSE). Public preset; its look is its own (see THIRD_PARTY.md, origin line). -->
# sos-select

**Skills first:** load `hyperframes` (render contract) and `motion-design` before changing the look; load
`sos-pipeline` if you were sent here by a job.

## What you get
`kit/` = `index.html` (1080x1920 composition) + `cover.html` (the reel cover) + `assets/core.js` (pure timing) +
`assets/select.js` (DOM engine, seekable) + `assets/select.css` (look) + `assets/probe.js` (the probe,
`pipeline/specs/probe.md`) + `assets/scenes.js` (the reel's content) + tools `stt.py`, `words.py`, `stills.py`.

## Steps (storyboard step)
1. `python -m tools.pipeline.cli video-prep <job>` copies `kit/` into `<job>/video/` and extracts the voice to
   `assets/voice.wav` (the audio clip the render plays).
2. Timed words: the pipeline's `align` step already wrote `<job>/words.json`. Without a voice yet:
   `python kit/stt.py --words-from-text script.txt --duration 30 > words.json`.
3. Captions: `python kit/words.py words.json --boxes boxes.json --fix fix.json > captions.json`
   (translated captions: `python kit/words.py lines.json --phrases`). Paste `phrases` into `assets/scenes.js`.
   `scenes.js` stays `window.SCENES = {strict JSON};`: the checks read the pace and duration from it; set
   `duration` to the voice length.
4. Cards: one shot per idea, 2-4 s each, the first change inside 3 s, cards at y 300-950 (the caption sits at
   ~1060 and two lines end by 1248, the safe box in `pipeline/specs/instagram.md`). Invent the UI; never copy a
   real product's screen.
5. Stills: `python kit/stills.py <job>/video <job>/stills --times 0.5,2,4,...` -> `contact.png` (tiles labelled
   `t=... "phrase"`, padded to a full grid) for the stills gate.
6. Checks: `python -m tools.pipeline.cli check <job> storyboard --output <out.json>` (it probes every still time
   with `?t=..&probe=1` and writes the root `data-duration`).
7. Cover: edit the two texts of `kit/cover.html` (copied into `<job>/video/`), export the PNG with Chrome
   `--screenshot`, and check it with `cli check <job> cover`.

## Steps (render step, code)
`npx hyperframes lint <job>/video && npx hyperframes render <job>/video --output <job>/final.mp4`, then
`cli check <job> render`. A failed check names its fix (`remix`, `rewind:storyboard` or `owner`); at most one
re-render, and only after that fix.

## Look rules (do not drift)
- Colours, fonts and motion numbers live only in `select.css` and `core.js` `LOOK`. Change them there.
- Entries ease out with no overshoot; no camera roll; pan at most 40 px; push at most 1.05.
- Captions: whole phrase visible, upcoming words dimmed, max one highlight box per phrase.
- Faceless only. No sound effects in this preset.
- No timers, no randomness: every frame is a function of time (HyperFrames seeks).

## Never
- Never add a face-cam layer, real product screenshots, or fonts without an open licence.
```
`pipeline/lessons/select.md`:
```markdown
# sos-select lessons
One line per lesson: date, what went wrong or right, the rule. The `learn` step appends here when a job used the
`select` preset; the storyboard maker reads this file first.
```
- [ ] Step 5: In `.claude-plugin/plugin.json`, add `"./.claude/skills/sos-select"` to `skills` (alphabetical, once)
  and set `"version": "0.2.0"`. Append to `THIRD_PARTY.md`:
```markdown

## Origin of `sos-select`
`.claude/skills/sos-select` is original work in this repo (MIT, see LICENSE). The idea (phrase captions, one
highlight, invented UI cards) follows the owner's private preset. The colours, fonts, timings and motion numbers
are new and were not measured from any creator's video. Fonts: Inter and JetBrains Mono, SIL Open Font License
1.1, not bundled.
```
- [ ] Step 6: Run `node --test .claude/skills/sos-select/kit/core.test.cjs` (5 pass), then
  `python -m unittest tests.test_select_kit tests.test_plugin -v` (24 OK with Chrome, 22 OK + 2 skipped without;
  plugin OK). The Chrome test probes `index.html?t=1.5` and checks the caption box and cards with
  `check_storyboard` (E3).
- [ ] Step 7: Visual check: open `.claude/skills/sos-select/kit/index.html?t=1.5` in Chrome. Expect a dark dotted
  background, one card ("01 / READ") in the upper half, and the caption phrase on screen at 1.5 s in the example
  scenes (`phrases` in `example-scenes.js`, the one whose start is <= 1.5) sitting low (top ~1060 px) with a teal
  box on its key word. Then run Task 0.4 Steps 2-3.
- [ ] Step 8: Commit `"sos-select: public diverged preset (D15)"`.

---

## Phase 6: the orchestrator (D1, D3-D5, D10, D17, E5, E11, E13, E14, E21, E23, E26)

### Task 6.1: `sos-pipeline` skill + the tick in `sos-inbox`
**Files:** Create `.claude/skills/sos-pipeline/SKILL.md`. Modify `.claude/skills/sos-inbox/SKILL.md` and
`.claude-plugin/plugin.json`.

**Interfaces:**
- The skill only calls the Task 2.4/4.2 CLI commands and starts the `sos-maker`/`sos-critic` subagents of Task
  4.1, waiting for each one's result notification (they run in the background).
- Modes: run, resume, tick, setup. The daily workflow is config `daily_workflow` for the account (default
  `faceless-reel`, F5).
- Gate messages:
  - each starts with the `where` line, which also replaces the one `Pipeline:` line of the owner's content status
    file at every gate (`status_file` is cut, E24);
  - script: "Film this?" (with the DM message when there is one, E15); stills: "Render this?"; release: the
    `cli release` message; a caption change there = `approve release --edits '{"post": ...}'` (E14).
- Send: `sending` before each call, `verify` items looked up first (E11); manual route asks "Posted?" next tick
  and records the real media id (E13); YouTube only through the Hub (`youtube.hub`, E5); Claude runs the
  YouTube `auth` itself and the owner clicks Allow (E23); the Hub item waits for the IG media id and is the
  dashboard piece `ig-<id>`, the posts doc gets the item's `dashboard_status` (F3); a re-run of `yt-slot` is a
  no-op (F7); every `reschedule` command it prints is run (F8).
- [ ] Step 1: Write the skill.
`.claude/skills/sos-pipeline/SKILL.md`:
```markdown
---
name: sos-pipeline
description: Run a Social OS pipeline job (daily reel, faceless reel, from-video, make-video, script-only, demo). Starts jobs, runs each agent as a fresh subagent with a separate critic, stops at the owner's gates, sends only after the release yes, and resumes waiting jobs. Use when the owner says "make a reel", "run the pipeline", "daily reel", "resume", "pipeline setup", or a job id.
---
# sos-pipeline (orchestrator; runs in the MAIN session)

Why the main session: the gates live in chat (the owner's yes is a chat message), so the loop must be where the
chat is. Subagents CAN start subagents (up to 3 layers by default), but a gate inside a subagent could not wait
for the owner. Custom subagents run in the background: after you start one, wait for its result notification;
never guess or invent its output.

**Skills first:** this skill only drives the job. Each agent card (`pipeline/agents/<name>.md`) names the skills its
subagent loads (a name marked "(if installed)" is optional). Read `RULES.md` and `LESSONS.md` once per session
(sos-inbox already does in work sessions).

**The one rule:** code decides, you carry. `python -m tools.pipeline.cli next <job>` says what to do; you do exactly
that, hand the result back with `record`, and ask `next` again. The CLI only tracks job state; you do the work.
Never skip a gate, never edit `job.json` by hand. (On macOS/Linux type `python3` where this file says `python`.)

## Modes
- **run** ("make a reel about X", "daily reel"): `cli new <workflow> --seed ...`, then the loop below.
  Daily reel: the workflow is config `daily_workflow` for the account; seeds `topic` + `brief` = today's brief
  item (its top idea; the owner may swap it at the script gate), `account`; preset and camera come from config
  `defaults`. Before `new`, show `cli validate <workflow> --seed ...` problems, if any, in one line (it refuses a
  preset with `pipeline_ready: false`, and a filmed workflow whose preset has no `facecam`).
- **resume** ("resume", "where are we", a job id): `cli list` -> for each job not done: `cli where <job>` (one line
  to the owner), then the loop for the job the owner names (or the only one).
- **tick** (inside `sos-inbox`, local sessions only, never in the cloud run): `cli list --due` -> for each due job run
  the loop until it waits again. Results steps wake here 24 h after posting. A manual post still `handed_off`
  without an id -> ask "Posted?" once (see Send).
- **setup** ("pipeline setup"): run `cli doctor`, fix what it shows (it prints install lines and warns when
  `stt: auto` has nothing to run), then ask these one at a time and write the answers into `pipeline.config.json`
  (git-ignored; keys in `pipeline/CONFIG.md`):
  1. Timezone (IANA name like `Europe/Berlin`, or `UTC`)?  2. Caption language (`en`, ...)?  3. The language you
  speak (`speech_language`, empty = auto-detect), and is it different from the captions (`caption_mode`
  translated)?  4. Speech-to-text: ElevenLabs key (`stt: elevenlabs`), local whisper (`whisper`), or none?
  5. Where do your phone videos land (`inbox_dir`)?  6. How do you post: manual (copy + open app) or composio?
  YouTube only through the Posting Hub (`youtube_plan`).  7. Default preset (`cli presets`)?  8. Voice file path
  (optional)?  Then `cli validate daily-reel` and `cli demo` to prove it works.

## The loop (one job)
Call `cli next <job>` and act on `status`:
- `run` -> start ONE subagent `sos-maker` (model = `model` from next) with: the card path, `inputs`, `feedback`,
  `previous`, the job folder, and "return only the Output JSON". Wait for its notification. Save its JSON to
  `<job>/out-<agent>-r<round>.json`. Storyboard: run `cli video-prep <job>` BEFORE starting its maker.
  Then `cli check <job> <agent> --output <file>` (code checks; never ask a model to measure). `check` writes
  `<job>/checks-<agent>-r<round>.json`; `record` reads only that file and refuses a changed output.
  - Checks failed -> do NOT call the critic. `cli record <job> <agent> --output <file>` (a skipped critic costs
    only the maker call).
  - Checks passed and `critic_model` is set -> start ONE subagent `sos-critic` (model = `critic_model`) with: the
    card's "Critic lines", the output, the checks file, `previous`, `top` = `cli winners --agent <agent> --account
    <account>` (the single best past winner), and the card's critic inputs (script: the voice file; storyboard:
    the labelled contact sheet + words.json; cover: the cover PNG + `cover_notes`). Wait for its notification.
    It returns `{"lines": [...PASS/FAIL + one reason], "vs_previous", "vs_top"}`. Then
    `cli record <job> <agent> --output <file> --critic <critic json> --tokens <maker+critic tokens if shown>`.
  - `record` answers `retry` only while a new round fits the budget (this round + the first pass of every later
    LLM step must stay within `max_calls`); otherwise `kept_best`.
  - Model `code` agents (align, render, package, release, send, results, log) are never subagents: run their CLI
    command (`cli align <job>`, `cli package <job>`, `cli release <job>`, `cli log <job>`) or, for render, the steps
    in its card, then `cli check <job> render` + `cli record`. A failed render check names its `fix`.
    Results: run `sos-results` for the media ids in `job.data.sent` (scorecard vs the account's own median), then
    `cli record <job> results --output <file>` with the Output shape in `pipeline/agents/results.md`.
  - Model `inline` (learn): do it yourself in this session with the card; record the lessons.
  - An error from the CLI (a missing tool, a bad file) is NOT a failed round: fix the cause, run the same step again.
- `waiting` + `for: human` (record / voice) -> tell the owner exactly what to film or say (the script, the camera,
  where to drop the file). When the file is there (newest file in `inbox_dir`), `cli check` + `cli record` with
  `{"media": {"path", "kind", "ai"}}` (the media check rejects re-compressed copies: ask for the original file).
- `waiting` + `for: approval` -> send the gate message (below), stop, and wait for the owner's words.
  - yes -> `cli approve <job> <agent> --by chat --yes-text "<their exact words>"` (`--edits` may change only that
    card's writes and `hook_index`). Dashboard docs: set `approvedBy: "chat"` on the matching doc and store its id
    with `cli set <job> scriptId=<id>` (or `postId`, `briefId`).
  - change -> `cli reject <job> <agent> --notes "<their words>"` (`--to <earlier agent>` to go back, e.g. a
    storyboard fix that needs a new script; refused once anything is posted, and on a done job: then
    `cli new <workflow> --from-job <id>`).
  - `reason: kept_best` -> say the agent hit its round or call limit, show the best round, ask: use it, or say
    what to change (a reject raises the budget by that step's cost).
  - `reason: needs_yes` -> the step needs the owner's yes for a fact code could not prove (e.g. align match below
    the threshold, or script-timed words because no STT ran): show what did not match.
- `waiting` + `for: data` -> fetch that key (e.g. results metrics) and record it.
- `sleeping` -> say when it wakes (`until`), stop. The tick picks it up.
- `done` / `failed` / `cancelled` -> one line with the result.

**Where line:** at EVERY gate and at the end, run `cli where <job>` and replace the one `Pipeline:` line in
the owner's content status file (`private/status/content.md`; no such file -> skip) with it (one line, replaced,
never appended).

## Gate messages (the where line first, then the content, then ONE question)
- **script**: hook 1-3, the script, goal + keyword, the ask line, and the DM message when there is one.
  "Film this? (yes / what to change)"
- **stills**: the contact sheet PNG path (clickable) + 1 line per shot. "Render this? (yes / what to change)"
- **release** (D4): exactly `cli release <job>` `message`: clickable MP4 path, cover PNG, caption, DM keyword,
  where it goes (the YouTube slot from `youtube_plan`), AI label, "boxes not measured" when the preset has no
  probe, one question. One yes covers every platform listed. A caption change at this gate = `approve release
  --edits '{"post": ...}'` (the package checks run again), never a rewind.

## Send (after the release yes only; D3)
`cli send-plan <job>` refuses without an approved release. It returns `todo`, `verify` and `waiting`.
- `waiting` = the `youtube.hub` item until `instagram.reel` is `posted` with its media id; it moves to `todo` then.
- `verify` items were left `sending` by a crash: look the post up on the platform first; found -> `cli sent ...
  --status posted --id <id>`; not found -> send it like a todo item. Never send a verify item blind.
- Right BEFORE each platform call: `cli sent <job> --target T --status sending`. Then:
- route `manual` -> give the owner the file + caption to post by hand; `cli sent <job> --target T --status
  handed_off`. Next tick: "Posted?" -> yes -> find the media id (Composio read, or the owner pastes the link) ->
  `cli sent <job> --target T --status posted --id <id> --at <time>` -> then the DM automation.
- At the release yes, before any send, in ONE dashboard write: on the job's `posts/<postId>` doc set
  `source: "pipeline"`, `captionHash` = `cli caption-hash <job>` (G2) AND `status` = the item's `dashboard_status`
  (so there is no window where the doc is still `waiting`, which 1b3 does not skip). A cloud run has no job files;
  with these fields sos-inbox 1b3 still skips the reel (`cli dup-check`). If Python is missing in a run, Claude
  computes the hash inline: collapse whitespace, casefold, sha256, first 16 hex.
- After every `sent ... --status posted --id <id>`: write `platformPostId: <id>` on the same posts doc (the media-id
  match still works when the owner edited the caption in the app before posting).
- Each platform item has `dashboard_status`: set the job's `posts` doc to it. `approved` only on the composio
  route (sos-publish then posts it); `handed_off` on any other route, and sos-publish never touches that doc.
- route `composio` -> hand off to `sos-publish` with the post (it does the API calls); after it reports,
  `cli sent <job> --target T --status posted --id <media id>` or `--status failed --error "..."`.
- `youtube.hub` (config `youtube_plan` set) -> the Posting Hub owns YouTube; the pipeline never uploads.
  `cli yt-slot --job <job> --write` puts the fresh item first in the plan (a repost at that slot moves to the end;
  run again for the same job, it changes nothing: `already: true`). Every entry in its `reschedule` list is a
  displaced repost that is ALREADY on YouTube: run its `cmd` (`yt_upload reschedule ... --yes`, part of the
  release yes). Write the hub piece in the dashboard as the item's `piece` (`ig-<media id>`, the same id sos-inbox
  1b3 would import) with `source: "pipeline"`, mark its YouTube part done, then
  `cli sent <job> --target youtube.hub --status handed_off --id <plan file>`. The Hub uploads it with
  `yt_upload upload <plan> --limit 1 --yes`; after `uploadLimitExceeded` it runs `cli yt-slot --retry <file>`
  (re-slots from now when the slot is under 1 h away). Expired YouTube token: you run
  `python -m tools.sos.yt_upload auth` yourself; the owner's only step is to click Allow in the browser window.
- Comment-to-DM: only when the post has `dm.automation`; create it with the DM tool named in config `dm_route`
  AFTER the post is live (it needs the media id). Follow gate stays on.
The ledger `job.data.sent` makes this safe to repeat: items already `posted` / `handed_off` are not in `todo`.

## Budget
`next` counts subagent calls; daily-reel's first pass uses 6 of the 8 allowed (`max_subagent_calls`). When the
budget is hit, the agent ends as `kept_best` and the owner decides. Never start extra subagents to "double check".

## Never
Post, schedule or DM anything before the release yes; let a maker or critic subagent call a posting tool (the
maker's hook blocks it anyway); grade a maker's work in the maker's own context; upload to YouTube from the
pipeline; retype the safe-zone numbers (they live in `pipeline/specs/`).
```
- [ ] Step 2: In `.claude/skills/sos-inbox/SKILL.md`:
  - insert before step 0 (E21):
```markdown
00. **No dashboard?** If this session has no dashboard (no ArtifactData tools, or no dashboard data at all), read `LESSONS.md`, run only step 1d (the pipeline tick) and stop. Everything below needs the dashboard.
```
  - append to the end of step 1b3 (E5, F3, G2):
```markdown
 Skip pieces with `source: "pipeline"`, and skip any new IG reel the pipeline already holds: run `python -m tools.pipeline.cli dup-check --reel '{"id": "<media id>", "caption": "<caption>"}' --docs <posts docs JSON>` (works in the cloud run too: it needs no job files); locally also skip any id `python -m tools.pipeline.cli sent-ids` lists. The pipeline already made that reel's hub piece (`ig-<id>`) and put the fresh video in the YouTube plan; never import it a second time.
```
  - insert after step 1c:
```markdown
1d. **Pipeline tick (local sessions only; skip in scheduled cloud runs):** `python -m tools.pipeline.cli list --due` -> for each due job run `sos-pipeline` in tick mode until it waits again. Then `python -m tools.pipeline.cli list` and give the owner one `where` line per job that waits for them.
```
- [ ] Step 3: Add `"./.claude/skills/sos-pipeline"` to `plugin.json` `skills` (once).
- [ ] Step 4: `python -m unittest tests.test_plugin -v`. Expected: OK.
- [ ] Step 5: Dry run in Claude Code, no posting, on pure defaults (F2): write a temp file holding `{}`, set
  `PIPELINE_CONFIG` to it for this session, then say "run the pipeline demo about free PDF readers". Expect:
  - one `sos-maker` and one `sos-critic` call for script;
  - the script gate message ending "Film this? (yes / what to change)";
  - after "yes": beat sheet, package, and the release message with ONE question;
  - after "yes": `sent --status sending`, a `manual` hand-off and the job `done`.
  `python -m tools.pipeline.cli health` shows `script` with `runs: 1`. Unset `PIPELINE_CONFIG` after.
- [ ] Step 6: Commit `"sos-pipeline orchestrator + local tick, no-dashboard start, Hub skip in sos-inbox (D1, E5, E21)"`.

---

## Phase 7: getting started (D14)

### Task 7.1: README, CONTRIBUTING, glossary
**Files:** Replace `README.md`. Create `CONTRIBUTING.md` and `pipeline/README.md`.
- [ ] Step 1: Write them.
`README.md`:
````markdown
# Social OS

A content system run by Claude Code for your own social accounts (Instagram, YouTube, LinkedIn, X, Facebook,
Threads): research, plan, write, make the video, approve, post, measure, learn. Every post waits for your yes.

## Requirements
- [Claude Code](https://claude.com/claude-code) (a Claude subscription; no paid API is used).
- Python 3.11 or newer (standard library only; on Windows also `pip install tzdata` for time zones). On macOS and
  Linux type `python3` wherever this README says `python`.
- For video only: Node.js 22+, FFmpeg, and Chrome or Edge (HyperFrames renders HTML to MP4).
- Optional: an ElevenLabs key for word-level captions (else local `faster-whisper`), a Composio account for posting.

## Install
```
git clone https://github.com/gaznil/social-os
cd social-os
python -m tools.pipeline.cli doctor
```
`doctor` lists what is installed and prints the install line for anything missing. Then open Claude Code in this folder.

How it works in one line: you talk to Claude; Claude does the work (writing, video, posting) and the Python CLI
only tracks job state (which step, what was approved, what was sent), so a job can stop and resume safely.
Words like stage, skill, agent, workflow, preset and job are explained in the
[glossary](pipeline/README.md#glossary).

## Try it with no accounts (2 minutes)
```
python -m tools.pipeline.cli demo
```
Runs the `demo` workflow on a canned example: script (checked by code + critic) -> beat sheet -> package ->
your yes -> a copy-ready post. It shows every step and the release message. To run it live with Claude writing the
script, say in Claude Code: **"run the pipeline demo about <a topic>"**.

## Make a video from your own voice or clip
Say: **"make a video from <path to your voice file or clip>"** (workflow `make-video`: word clock -> storyboard
stills for your OK -> one render). Captions follow your words; the look is the `sos-select` preset.

## Set it up for your account
Say: **"pipeline setup"**. Claude checks your tools, asks 8 short questions (time zone, caption language, speech to
text, where your phone videos land, how you post, preset, voice file) and writes `pipeline.config.json`
(git-ignored). All keys: [pipeline/CONFIG.md](pipeline/CONFIG.md). Then: **"daily reel"** each day.
No dashboard is needed: without one, each session start only reads `LESSONS.md` and checks for due jobs.

## Where things are
| Path | What |
|---|---|
| `pipeline/` | agents, workflows, presets, specs, the glossary ([pipeline/README.md](pipeline/README.md)) |
| `tools/pipeline/` | the job runner and code checks (stdlib Python) |
| `.claude/skills/sos-*` | Social OS skills (`sos-pipeline` runs jobs, `sos-select` is the video preset) |
| `platforms/`, `engine/` | per-platform rules and per-stage notes |
| `RULES.md`, `LESSONS.md` | the rulebook and what was learned |
| `dashboard/` | the optional dashboard page |

Your accounts, voices, drafts and numbers go in a separate private folder or repo (`private/`, git-ignored); never here.

## Advanced: install as a Claude Code plugin
The skills need this repo's files, so use the plugin inside a clone. In Claude Code:
```
/plugin marketplace add gaznil/social-os
/plugin install social-os@social-os
```
The plugin route ships the skills only, not `.claude/agents/` (no `sos-maker` / `sos-critic` subagent types):
for the full pipeline, open Claude Code inside the clone, where they load as project agents.

## Contributing and licence
See [CONTRIBUTING.md](CONTRIBUTING.md). MIT licence ([LICENSE](LICENSE)); vendored skills keep their own MIT
licences ([THIRD_PARTY.md](THIRD_PARTY.md)).
````
`CONTRIBUTING.md`:
```markdown
# Contributing

1. Tests first: `python -m unittest discover -s tests -p "test_*.py" -v` must pass (Python 3.11+, stdlib only).
   Tests that need FFmpeg, Node or Chrome skip themselves when the tool is missing; CI runs 2 jobs: Ubuntu +
   Python 3.11 (with FFmpeg) and Windows + Python 3.13.
2. No personal data: `tests/test_public_leaks.py` fails on account names, handles, drive paths or keys.
   Put examples under neutral ids like `ig-example`.
3. A new `sos-*` skill must be listed in `.claude-plugin/plugin.json` (`tests/test_plugin.py` checks).
4. A new agent: an entry in `pipeline/agents.json` + a card `pipeline/agents/<name>.md` with Job, Skills to load,
   Steps, Output, (Critic lines if it has a critic), Never. `tests/test_pipeline_shipped.py` checks the rules.
5. A new config key: add it to `DEFAULTS` in `tools/pipeline/config.py` AND a row in `pipeline/CONFIG.md`
   (a test compares them).
6. Keep changes small and say in the PR what you tested.
```
`pipeline/README.md`:
```markdown
# Pipeline

Agents do one job each; workflows chain them; a job file carries the state, so a run can stop and resume.
Start a job by talking to Claude ("daily reel", "make a video from ...") or with
`python -m tools.pipeline.cli new <workflow> --seed key=value`. The `sos-pipeline` skill drives it.
The Python CLI only tracks job state; Claude does the work.

| Workflow | Steps | You do |
|---|---|---|
| `demo` | script, beat-sheet, package, release, send | say yes twice |
| `daily-reel` | script, record, align, storyboard, render, cover, package, release, send, results, learn, log | approve script, film, approve stills, one yes to post |
| `faceless-reel` | same, with `voice` instead of `record` | record the voice |
| `from-video` | hooks, align, storyboard, render, cover, package, release, send, results, learn, log | give the clip |
| `make-video` | align, storyboard, render | give the voice or clip + script |
| `script-only` | script | approve |

## Glossary
- **stage**: one part of the whole system (research, strategy, create, publish, analytics; `engine/<stage>/`).
  The pipeline is the create + publish stages run as jobs.
- **skill**: a folder of instructions Claude loads (`.claude/skills/<name>/SKILL.md`), e.g. `sos-pipeline`.
- **agent**: one step with a contract in `agents.json` (what it reads and writes, its model, checks, critic, gate).
- **workflow**: an ordered list of agents (`workflows/<name>.json`), e.g. `daily-reel`.
- **card**: the agent's instructions, `agents/<name>.md`.
- **maker / critic**: the subagent that does the work / a separate subagent (a different model) that judges it
  with PASS/FAIL lines. Code checks run first; the critic never measures what code can.
- **round**: one try of an agent. After a failed round the next try gets the failures as feedback; `max_rounds`
  caps it, then the best round is kept (`kept_best`) and you decide.
- **gate**: a step that stops for your yes (`approve`) or your notes (`reject`, optionally `--to` an earlier step).
- **job**: `<jobs_dir>/<id>/job.json` with the steps, data, rounds and approvals.
- **preset**: a video look + its skill (`presets.json`; public: `select`, faceless). Private presets can be added
  through config `presets_file`. `probe: false` = no box checks, pace only. `pipeline_ready: false` = `new`
  refuses it until its kit follows the kit contract below. A workflow with `record` (you on camera, e.g.
  `daily-reel`) needs a preset with `facecam` in `cameras`; the public one is faceless, so start with
  `faceless-reel` (the default `daily_workflow`).
- **route**: how a target is posted (`manual` or `composio`), per target in config `publish_route`. YouTube is
  never a route: with config `youtube_plan` set, the Posting Hub uploads it (target `youtube.hub`).
- **release**: the last gate: one message with the video, cover, caption, DM keyword and where it goes; one yes
  posts everywhere listed.
- **send**: code step after the release yes; writes a ledger (`sent`) so a repeat never posts twice.
- **word clock**: word-level timings of the voice (`align`), used for captions.
- **tick**: the check for due jobs at the start of a local session (`cli list --due`).

## Kit contract (what a preset's kit must hold to be `pipeline_ready`)
The kit is the preset's `kit` folder, else `.claude/skills/<skill>/kit` (`cli video-prep` copies it into the job).
- `index.html`: the video page; its root element carries a static `data-duration` (the storyboard check writes it).
- `assets/scenes.js` (written per job; ship an `assets/example-scenes.js`): `window.SCENES = { ...JSON... };` and
  nothing else (the checks read it as JSON).
- `stills.py`: the contact sheet for the stills gate.
- `cover.html`: the cover page.
- The probe of `pipeline/specs/probe.md` in both pages (`?probe=1`), or `"probe": false` in the preset.
The public `sos-select` kit is the reference: copy its layout.
```
  The README holds the plugin lines (`/plugin marketplace add gaznil/social-os`, then
  `/plugin install social-os@social-os`), the `python3` note for macOS/Linux, the line "the Python CLI only tracks
  job state; Claude does the work", and links the glossary (stage, skill, agent, workflow, preset, job) (E26).
- [ ] Step 2: `python -m unittest tests.test_public_leaks -v`. Expected: OK (the README's repo lines are on the
  allow list).
- [ ] Step 3: Commit `"Getting started: README, CONTRIBUTING, pipeline glossary"`.

### Task 7.2: `cli demo` with a tested example job
**Files:** Create `pipeline/examples/demo-job/steps.json`, `pipeline/examples/demo-job/expected.json`,
`tests/test_pipeline_demo.py`. Modify `tools/pipeline/cli.py` (insert at the markers; `contextlib` and `io` are
already imported by Task 2.4).

**Interfaces:**
- `demo [--example DIR]` replays the canned maker/critic outputs through the real commands:
  `new demo -> check+record script -> approve -> check+record beat-sheet -> package -> release -> approve -> send-plan -> sent sending -> sent handed_off`.
- It runs in a temporary jobs folder on pure defaults (`config.default_config`, F2: never the owner's DM route,
  Hub plan, presets or lessons setting), so one manual `instagram.reel`, and deletes the folder after (E20). Run twice, it gives the same trail (demo jobs never enter the originality corpus).
- It prints `{"job", "trail", "release_message", "status"}`.
- No model and no account are needed, and the real checks run (the example script passes hookscore and the
  detector).
- [ ] Step 1: Write the example and the test.
`pipeline/examples/demo-job/steps.json`:
```json
{
  "note": "Canned outputs for `python -m tools.pipeline.cli demo`. In a real run the maker and critic subagents write these; here they are fixed so the demo needs no account and no model.",
  "seed": {
    "topic": "free PDF readers"
  },
  "outputs": {
    "script": {
      "hooks": [
        {
          "text": "I tested 9 free PDF readers",
          "formula": "number"
        },
        {
          "text": "Stop paying for PDF summaries",
          "formula": "command"
        },
        {
          "text": "This free tool reads 300 pages",
          "formula": "proof"
        }
      ],
      "script": "I tested 9 free PDF readers on one 300-page report. Seven froze. One didn't. It read all 300 pages in 58 seconds, pulled out 12 key numbers, and showed the page each one came from. I'd pay for that. It's free up to 50 files a month. Here's the catch: it won't open scanned pages, so run those through a free OCR first. I've put all 9, ranked, with the one I'd skip, in a list. Comment PDF and I'll send it.",
      "spoken": null,
      "goal": "lead",
      "keyword": "PDF",
      "ask": {
        "type": "comment-keyword",
        "line": "Comment PDF and I'll send it."
      },
      "post_captions": [
        "Nine readers, one winner. Comment PDF for the list.",
        "I read 300 pages in a minute. Free. Comment PDF.",
        "Stop paying for PDF summaries. Comment PDF for the free list."
      ],
      "hashtags": [
        "#pdf",
        "#ai",
        "#tools"
      ],
      "dm_message": null,
      "dm_link": null
    },
    "critic:script": {
      "lines": [
        {
          "line": "hook names a number",
          "pass": true,
          "reason": "9 readers"
        },
        {
          "line": "one clear ask",
          "pass": true,
          "reason": "comment PDF"
        }
      ],
      "vs_previous": null,
      "vs_top": null
    },
    "beat-sheet": {
      "beats": [
        {
          "t": 0,
          "text": "I tested",
          "onscreen": "9 free PDF readers"
        },
        {
          "t": 2,
          "text": "one read",
          "onscreen": "300 pages"
        },
        {
          "t": 4,
          "text": "comment PDF",
          "onscreen": "Comment PDF"
        }
      ]
    }
  },
  "approvals": {
    "script": "yes",
    "release": "yes post it"
  }
}
```
`pipeline/examples/demo-job/expected.json`:
```json
{"trail": [{"step": "script", "checks_ok": true, "decision": "wait"},
           {"step": "script", "approved": true},
           {"step": "beat-sheet", "checks_ok": true, "decision": "pass"},
           {"step": "package", "decision": "pass"},
           {"step": "release", "decision": "wait"},
           {"step": "send", "target": "instagram.reel", "decision": "done"}],
 "status": "done",
 "message_has": ["Ready to post: free PDF readers", "DM keyword: PDF", "Goes to: instagram.reel now (manual)",
                 "Post it everywhere listed? (yes / tell me what to change)"]}
```
`tests/test_pipeline_demo.py`:
```python
import io, json, os, tempfile, unittest
from contextlib import redirect_stdout
from pathlib import Path

from tools.pipeline import cli

ROOT = Path(__file__).resolve().parent.parent
EX = ROOT / "pipeline" / "examples" / "demo-job"


class DemoReplay(unittest.TestCase):
    """`cli demo` replays pipeline/examples/demo-job through the real registry, checks and gates."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        jobs = Path(self.tmp.name) / "jobs"
        cfg = Path(self.tmp.name) / "cfg.json"
        self.jobs = jobs
        cfg.write_text(json.dumps({"jobs_dir": str(jobs), "results_log": str(jobs / "results.jsonl")}))
        os.environ["PIPELINE_CONFIG"] = str(cfg)

    def tearDown(self):
        os.environ.pop("PIPELINE_CONFIG", None)
        self.tmp.cleanup()

    def test_replay_matches_expected_twice_in_a_temp_dir(self):        # E20: repeatable, no real jobs
        want = json.loads((EX / "expected.json").read_text(encoding="utf-8"))
        for _ in range(2):                    # 2nd run: the 1st demo script must not count as "unoriginal"
            buf = io.StringIO()
            with redirect_stdout(buf):
                code = cli.main(["demo"], root=ROOT)
            out = json.loads(buf.getvalue())
            self.assertEqual(code, 0, out)
            self.assertEqual(out["trail"], want["trail"])
            self.assertEqual(out["status"], want["status"])
            for part in want["message_has"]:
                self.assertIn(part, out["release_message"])
            self.assertEqual(out["release_message"].count("?"), 1)
        self.assertFalse(self.jobs.exists())                               # nothing written to jobs_dir

    def test_owner_style_config_never_reaches_the_demo(self):          # F2: pure defaults, one manual reel
        plan = Path(self.tmp.name) / "plan.json"
        plan.write_text("[]")
        Path(os.environ["PIPELINE_CONFIG"]).write_text(json.dumps({
            "jobs_dir": str(self.jobs), "results_log": str(self.jobs / "results.jsonl"), "dm_route": "dm-tool",
            "youtube_plan": str(plan), "targets": ["instagram.reel"], "publish_route": {"instagram.reel": "composio"},
            "presets_file": str(Path(self.tmp.name) / "none.json"), "public_lessons": False,
            "daily_workflow": {"a": "daily-reel"}}))
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = cli.main(["demo"], root=ROOT)
        out = json.loads(buf.getvalue())
        self.assertEqual(code, 0, out)
        self.assertIn("Goes to: instagram.reel now (manual)", out["release_message"])
        self.assertNotIn("YouTube", out["release_message"])
        self.assertNotIn("comment-to-DM", out["release_message"])
        self.assertEqual(plan.read_text(), "[]")
        self.assertFalse(self.jobs.exists())

    def test_corpus_skips_demo_jobs(self):
        from datetime import datetime, timezone
        from tools.pipeline.checks import corpus
        now = datetime(2026, 12, 21, tzinfo=timezone.utc)
        jobs = [{"id": "a", "workflow": "demo", "created": "2026-12-20T10:00:00+00:00", "data": {"script": "x"}},
                {"id": "b", "workflow": "daily-reel", "created": "2026-12-20T10:00:00+00:00", "data": {"script": "y"}}]
        self.assertEqual(corpus({}, jobs, "c", now), ["y"])

    def test_example_script_passes_its_own_checks(self):
        ex = json.loads((EX / "steps.json").read_text(encoding="utf-8"))
        self.assertLessEqual(len(ex["outputs"]["script"]["script"].split()), 110)


if __name__ == "__main__":
    unittest.main()
```
- [ ] Step 2: Run `python -m unittest tests.test_pipeline_demo -v`. Expected: `invalid choice: 'demo'`.
- [ ] Step 3: Insert above `    # PARSERS-END`:
`tools/pipeline/cli.py (insertion)`:
```python
    p = sub.add_parser("demo", help="run the demo workflow with canned outputs (no account, no model)")
    p.add_argument("--example", default="pipeline/examples/demo-job")
```
  Insert above `    # COMMANDS-END`:
`tools/pipeline/cli.py (insertion)`:
```python
    elif args.cmd == "demo":
        ex = load_json(ctx.root / args.example / "steps.json")
        trail = []
        tmp = tempfile.TemporaryDirectory(prefix="sos-demo-", ignore_cleanup_errors=True)       # the demo never touches real jobs (E20)
        # pure defaults, never the owner's config (no DM route, no Hub plan, no presets file, no lessons) (F2)
        demo = Ctx(ctx.root, cfg=default_config(ctx.root, jobs_dir=tmp.name,
                                                results_log=str(Path(tmp.name) / "results.jsonl")))

        def step(argv):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = run(build_parser().parse_args(argv), ctx.root, ctx=demo)
            res = json.loads(buf.getvalue())
            if code:
                raise ValueError(f"demo stopped at {argv[0]}: {res.get('error')}")
            return res

        seed = [f"{k}={v}" for k, v in ex["seed"].items()]
        jid = step(["new", "demo", *sum((["--seed", s] for s in seed), [])])["id"]
        for agent in ("script", "beat-sheet"):
            out = json.dumps(ex["outputs"][agent])
            chk = step(["check", jid, agent, "--output", out])
            argv = ["record", jid, agent, "--output", out]
            if f"critic:{agent}" in ex["outputs"]:
                argv += ["--critic", json.dumps(ex["outputs"][f"critic:{agent}"])]
            res = step(argv)
            trail.append({"step": agent, "checks_ok": chk["checks"]["ok"], "decision": res["decision"]})
            if agent in ex["approvals"]:
                step(["approve", jid, agent, "--by", "cli", "--yes-text", ex["approvals"][agent]])
                trail.append({"step": agent, "approved": True})
        for cmd in ("package", "release"):
            res = step([cmd, jid])
            trail.append({"step": cmd, "decision": res["decision"]})
        message = res["message"]
        step(["approve", jid, "release", "--by", "cli", "--yes-text", ex["approvals"]["release"]])
        for t in step(["send-plan", jid])["todo"]:
            step(["sent", jid, "--target", t["target"], "--status", "sending"])
            res = step(["sent", jid, "--target", t["target"], "--status", "handed_off"])
            trail.append({"step": "send", "target": t["target"], "decision": res["decision"]})
        tmp.cleanup()
        _out({"job": jid, "trail": trail, "release_message": message, "status": res["next"]["status"]})
        return 0
```
- [ ] Step 4: Run it. Expected: 4 OK (one runs with an owner-style config). Then run `python -m tools.pipeline.cli demo` by hand and read the release
  message.
- [ ] Step 5: Run the full suite. Expected: the 202 pipeline tests of this plan plus the repo's existing tests, all
  OK (ffmpeg/node/Chrome tests skip when missing).
- [ ] Step 6: Commit `"cli demo: zero-account replay of the demo workflow, tested"`.

### Task 7.3: Neutral public CLAUDE.md
**Files:** Replace `CLAUDE.md` (the owner's sections were moved to `private/CLAUDE.md` in Task 1.1 Step 4).
- [ ] Step 1: Write it. The last line imports the owner's private file. Claude Code loads `@path` imports from
  CLAUDE.md; a missing file (for public users) is simply not loaded.
`CLAUDE.md`:
```markdown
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
- **Session start:** in a work session run `sos-inbox` first (it reads `LESSONS.md` and ticks due pipeline jobs).
  Skip it in a chat that only asks questions.
- **Learn from every mistake:** any correction or failed step -> `sos-learn` in the same turn (lesson in
  `LESSONS.md` + fix the skill that caused it).
- **Cost:** grep big files before reading; shrink images to 1000 px before reading; fetch/summarise with small
  models; judgment-heavy work only on the big model.

## Gotchas
- X (Twitter) API has no free tier for new developers; X posts go out by "copy + open X".
- Instagram API: max 100 API posts per account per 24 h; Creator or Business account; media = public URL or a
  staged file.
- LinkedIn: one personal profile per human; extra accounts must be company pages.
- Claude cloud scheduled tasks run at most once an hour; the pipeline tick runs only in local sessions.

@private/CLAUDE.md
```
- [ ] Step 2: Open a new Claude Code session in the repo. Run `/memory` (or ask "what does CLAUDE.md import?") and
  confirm `private/CLAUDE.md` is loaded for the owner.
- [ ] Step 3: `python -m unittest tests.test_public_leaks -v`. Expected: OK.
- [ ] Step 4: Commit `"Neutral public CLAUDE.md; owner rules imported from private/CLAUDE.md"`.

---

## Phase 8: owner setup
Owner-only steps (his config values, private presets, dashboard ids, notes to fix in his files, the new account,
the first reel): `private/pipeline/plan-private.md`.

---

## Later (deferred, with triggers; short specs, nothing of this is built now)
- **A/B trial reels** (trigger: the test account reaches 200 followers; IG trial reels need a public professional
  account with 200+). Build it as an `ab-test` workflow with these known fixes (D13):
  - pair each hook with its own caption (versions differ in hook + caption + cover text together);
  - covers default to `None` (one cover unless asked);
  - crosspost reads `?winner`;
  - `ab-test` starts from a finished job via `--from-job`;
  - 2-3 variants, not 5;
  - the judge uses a two-proportion test (or a beta-binomial posterior) with minimum reach per variant before
    calling a winner;
  - eligibility is read from the API error, not assumed;
  - `trial_params` is sent and tested both as an object and as a JSON string;
  - container status is polled once per minute for at most 5 minutes.
- **Improve-system workflow** (trigger: 3 real reels logged in `results_log`). `audit -> propose -> build ->
  verify -> log`, fed by `cli health` (low scores, high overrule rate, kept_best, tokens per job). It works only on
  a branch and opens a PR for the owner; it never merges. It brings back two cut fields (E24): `must_be_true`
  (a card lists data facts that must hold after its round, e.g. `verify` needs the tests green) and `rewind_to`
  (a failed fact sends the job back to a named earlier step, with a test that a rewind never crosses `send`).
- **Ideas workflow** (trigger: the owner asks for ideas outside the morning brief). `research -> pick`:
  - `research` (sonnet maker, opus critic) writes `brief` = 5 ideas with source links, using `sos-research`;
  - `pick` (gate) = the owner picks one -> `topic` + `angle`, then `new daily-reel --from-job`;
  - `outliers(videos, min_multiple=3.0, min_history=5)`: views / the median of the same channel's other videos,
    `None` dropped, a channel used only with 5+ real values; `cli outliers FILE`;
  - first pass 4 calls; the daily reel keeps seeding from the brief (E24).
- **Repurpose workflow** (trigger: the Posting Hub cannot make a platform's own version). `adapt -> release ->
  send -> log`: `adapt` (sonnet, no critic) writes one version per platform with `check_adapt` (preflight per
  platform, and the "Comment X" ask rewritten off Instagram, because comment-to-DM only runs there). Today the
  Hub owns this (sos-inbox 1b2/1b3), so it is not built (E24).
- **Facecam public preset** (trigger: a public user asks, or the owner shares a facecam layout that can be made
  generic). The same engine with a camera layer; `cameras: ["faceless", "facecam"]`.
- **Take cutting** (trigger: the owner asks to keep the best parts of several takes). v1 records one clean
  continuous take (E18).

---

## Self-review checklist (the plan author ran this; builders run it again after each phase)
- [ ] Every D1-D17, E1-E26, F1-F8 and G1-G4 item maps to a task:
  - D1: 6.1. D2: 2.2, 6.1. D3: 3.3, 4.1, 4.2, 6.1. D4: 3.3, 4.1, 6.1. D5: 2.2, 3.1, 3.5, 4.1.
  - D6: 2.1, 4.1. D7: 4.1. D8: 4.1. D9: 4.1. D10: 3.4, 4.2, 6.1. D11: 3.2, 4.2, 5.1.
  - D12: 1.5, 2.1-2.4. D13: Later. D14: 1.1-1.5, 7.1-7.3. D15: 5.2. D16: Phase 0. D17: 3.3, 3.5, 4.1, 6.1, 0.6.
  - E1: 2.2. E2: 3.1, 5.2, 2.3. E3: 5.2. E4: 3.2, 4.2, 5.1. E5: 1.3, 3.3, 3.4, 4.2, 6.1. E6: 2.2, 4.1.
  - E7: 2.4, 4.2. E8: 3.1, 5.2. E9: 0.6, 4.1. E10: 1.4, 3.1, 4.2. E11: 2.2, 3.3, 4.2, 6.1. E12: 2.2, 2.4.
  - E13: 2.2, 2.4, 6.1. E14: 2.4, 6.1. E15: 3.1, 4.1. E16: 3.1, 4.1, 4.2, 5.2. E17: 5.1. E18: 4.1, Later.
  - E19: 1.3, plan-private. E20: 3.1, 7.2. E21: 6.1. E22: 1.1. E23: 1.5, 6.1. E24: 1.2, 4.1, Later.
  - E25: 3.1. E26: 1.3, 1.4, 1.5, 2.4, 3.1, 3.3, 3.4, 3.5, 4.1, 4.2, 5.1, 7.1, plan-private.
  - F1: 2.3, 2.4, 4.2, 7.1 (kit contract), plan-private. F2: 1.3, 3.3, 6.1, 7.2. F3: 3.3, 4.2, 6.1. F4: 4.1.
  - F5: 1.3, 2.3. F6: 3.3, 4.2. F7: 3.4, 4.2. F8: 3.4, 4.2, 6.1.
  - G1: 3.3, 3.4, 4.2. G2: 3.3, 4.2, 6.1. G3: 3.1. G4: 1.3.
- [ ] Names match across tasks:
  - the CLI commands in 6.1 exist in 2.4 / 4.2 / 7.2;
  - the agent names in workflows exist in `agents.json`;
  - config keys used in code exist in `DEFAULTS` and in `CONFIG.md` (test);
  - the kit paths used by `checks.py`, `video-prep` and the `align` command match Phase 5;
  - the probe schema is the same in `probe.md`, `probe.js` and `checks.parse_probe` (test).
- [ ] No placeholders: every code step is a complete file or a complete insertion; every test is real and was run
  green by the plan author (202 tests; 1 skipped without ffmpeg, 2 more skip without Chrome).
- [ ] Public-safe: this file passes `tests/test_public_leaks.py` (no account names, ids, private preset names,
  region or language words of the owner's audience, drive or user paths, keys).
- [ ] The budget holds: daily-reel's first pass is 6 subagent calls, capped at 8 in code, later steps reserved.
- [ ] Nothing posts before the release yes: `send-plan` refuses, makers have no posting tools and a guard hook,
  and the ledger (`sending` + `verify`) makes repeats and crashes safe.
