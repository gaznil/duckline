# Agent Pipeline Implementation Plan (v3: after review round 1)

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
- **Agents** are entries in `pipeline/agents.json` (reads, writes, model, critic model, checks, rounds, gate, timer)
  with instruction cards in `pipeline/agents/<name>.md`.
- **Workflows** are ordered agent lists in `pipeline/workflows/<name>.json`.
- **A job** is `<jobs_dir>/<id>/job.json`: the single source of truth for state and file paths. Dashboard docs are
  referenced by id.
- **Control lives in stdlib Python** (`tools/pipeline/`): what runs next, measured checks, retry/keep-best, gates,
  timers, the send ledger.
- **The `sos-pipeline` skill** runs in the main Claude Code session, because subagents cannot start subagents.
  - It spawns one `sos-maker` subagent and, after the code checks pass, one `sos-critic` subagent per round.
  - Code steps (align, render, package, release, send, results, log) are CLI calls, never subagents.

**Tech Stack:** Python 3.11+ stdlib + `unittest` (no pip packages for the pipeline). Node 22+ with HyperFrames
(Apache-2.0) only for video. FFmpeg/ffprobe and Chrome/Edge are optional, used for measured video checks and
stills. ElevenLabs Scribe or faster-whisper is optional, for the word clock.

Design: `docs/plans/2026-12-20-agent-pipeline-design.md` (v3 section at the end). Owner-only tasks (his config
values, private presets, dashboard wiring, new account, first reel): `private/pipeline/plan-private.md`.

## Global Constraints
- **Runs locally only.** The pipeline tick is `sos-inbox` at the start of a local session; the cloud run keeps only
  the morning brief (D1).
- **Nothing is sent before the release yes for that exact post.** `approve` stores `approved_by`, `approved_at`
  and `yes_text` before any send. A yes in chat counts as approved (`--by chat`).
- **No side effects inside a retriable round** (D3):
  - `sos-maker` has no posting, DM or dashboard-write tools;
  - `sos-critic` can only read;
  - sending happens only in the `send` step, which is model `code`.
- **At most 8 subagent calls per daily reel** (`max_subagent_calls`, enforced in code). LLM critics exist only for
  script, storyboard and cover (plus research/pick in `ideas`).
- **One final render per video.** Critics judge storyboard stills before it; render is a code step with one
  automatic re-render.
- **Public repo hygiene (D14):**
  - none of these: account names, handles, private preset names, drive or user paths, ids or keys;
  - `tests/test_public_leaks.py` enforces it;
  - the owner's details live in `private/`, and config points to them.
- **Zero spend:** free tiers and the Claude subscription only.
- **Python 3.11+ stdlib only; tests are `unittest`:** `python -m unittest discover -s tests -p "test_*.py" -v`.
  - Tests that need ffmpeg, node or Chrome skip themselves when the tool is missing.
  - Read files with `encoding="utf-8-sig"`.
  - CLI output is UTF-8 on every OS.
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
- D4: three gates (script, stills, release). The release message has a fixed format and ONE question; pick is not
  in daily-reel.
- D5: measured checks before any critic. Critics answer PASS/FAIL lines with pairwise verdicts vs the previous
  round and vs the top-3 past winners. A tie goes to the newer round. The critic uses a different model.
- D6/D7: the subagent budget is in code (daily-reel first pass = 6 of 8); render is code with one re-render.
- D8/D9: daily-reel seeds from the brief; research/pick live only in `ideas`; goal and keyword are decided in the
  script.
- D10: the Posting Hub owns cross-posting. `yt_slot` uses the release-yes time, with displace-to-end, one fresh
  video per day, `--plan` and refusal of naive times.
- D11: word-level STT (Scribe pinned, or whisper), aligned to the approved script. An elevenlabs failure stops the
  run. Translated captions run in phrase mode. Inbox originals are checked.
- D12: every state-machine bug from review is fixed and tested (rewind, fail/cancel, record guard, timers,
  atomic save + lock, JSON errors, approvals, `--from-job`, custom workflows, id collisions).
- D13: A/B trial reels, improve-system and a facecam preset are deferred, with triggers and known fixes.
- D14: getting-started work: README, `doctor`, `demo`, CONFIG.md with validation, CI, a leak test and scrub,
  CONTRIBUTING, a glossary, and a neutral CLAUDE.md.
- D15: public `sos-select` diverges from the private kit (own colours, box, motion numbers, fonts; no sfx; faceless).
- D16: Phase 0 fact checks before building the send and video paths.
- D17: AI disclosure, `post_captions`, a light hooks step for from-video, resume mode, a one-line "where we are",
  and other small fixes.

## File map
| File | Responsibility | Task |
|---|---|---|
| `tests/test_public_leaks.py` | fails on owner words, drive/user paths, keys in tracked files | 1.1 |
| `.github/workflows/test.yml` | CI: ubuntu + windows x Python 3.11/3.13 | 1.2 |
| `tools/pipeline/config.py`, `pipeline/CONFIG.md`, `pipeline.config.example.json` | config defaults, validation, docs | 1.3 |
| `tools/pipeline/doctor.py` | what is installed / missing, with install lines | 1.4 |
| `tools/sos/yt_upload.py`, `tools/sos/radar.py`, `tests/test_deepdive.py`, `.gitignore` | env vars, audienceFitScore, ffmpeg skip | 1.5 |
| `tools/pipeline/workflow.py` | registry/workflow loading, validation, subagent call counting | 2.1 |
| `tools/pipeline/job.py` | the state machine: next/record/approve/reject/fail/cancel, atomic save + lock | 2.2 |
| `tools/pipeline/presets.py`, `pipeline/presets.json` | public + private presets, camera check | 2.3 |
| `tools/pipeline/cli.py` | JSON CLI over job.py (core commands) | 2.4 |
| `pipeline/specs/instagram.md`, `tools/pipeline/checks.py` | measured checks (pure) + thin tool wrappers | 3.1 |
| `tools/pipeline/align.py` | script-to-STT word alignment, phrase spreading | 3.2 |
| `tools/pipeline/post.py` | post builder, release message, send plan, ledger | 3.3 |
| `tools/pipeline/yt_slot.py` (+ `yt_upload reschedule`) | YouTube slot rule | 3.4 |
| `tools/pipeline/health.py`, `tools/pipeline/outliers.py` | agent health, log lines, winners, outliers | 3.5 |
| `pipeline/agents.json`, `pipeline/agents/*.md`, `pipeline/workflows/*.json`, `.claude/agents/sos-{maker,critic}.md` | agents, cards, workflows, subagent tool lists | 4.1 |
| `tools/pipeline/cli.py` (insertions) | check, align, package, release, send-plan, sent, yt-slot, health, winners, outliers, log | 4.2 |
| `.claude/skills/sos-select/**` | public diverged preset + stt.py + words.py + stills.py | 5.1-5.3 |
| `.claude/skills/sos-pipeline/SKILL.md`, `sos-inbox` tick line | orchestrator | 6.1 |
| `README.md`, `CONTRIBUTING.md`, `pipeline/README.md`, `pipeline/examples/demo-job/*`, `cli demo`, `CLAUDE.md` | getting started | 7.1-7.3 |

## Subagent calls per workflow (first pass; `tools.pipeline.workflow.first_pass_calls`)
One call per LLM maker round, plus one when the agent has a critic. Code, human and inline steps cost 0. Every
workflow is capped at `max_subagent_calls` = 8 in code. A failed round costs 1-2 more calls, until the budget ends
the agent as `kept_best`.

| Workflow | Steps | LLM steps (maker+critic) | First-pass calls |
|---|---|---|---|
| daily-reel | script, record, align, storyboard, render, cover, package, release, send, results, learn, log | script 2, storyboard 2, cover 2 | 6 |
| faceless-reel | script, voice, align, storyboard, render, cover, package, release, send, results, learn, log | script 2, storyboard 2, cover 2 | 6 |
| from-video | hooks, align, storyboard, render, cover, package, release, send, results, learn, log | hooks 1, storyboard 2, cover 2 | 5 |
| make-video | align, storyboard, render | storyboard 2 | 2 |
| ideas | research, pick | research 2, pick 2 | 4 |
| script-only | script | script 2 | 2 |
| demo | script, beat-sheet, package, release, send | script 2, beat-sheet 1 | 3 |
| repurpose | adapt, release, send, log | adapt 1 | 1 |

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
  fails (<error>)". If it fails, the route for `instagram.reel` is `manual` (phone post), and Task 4.2's send path
  hands off the file.

### Task 0.2: ElevenLabs word clock and forced alignment
- [ ] Step 1: `python -c "import os; print(bool(os.environ.get('ELEVENLABS_API_KEY')))"` (the key lives in a
  git-ignored `.env` or the shell profile; never print it).
- [ ] Step 2: `curl -s -H "xi-api-key: $ELEVENLABS_API_KEY" https://api.elevenlabs.io/v1/user/subscription`. Note
  the tier, character/minute limits and reset date (numbers only).
- [ ] Step 3: Read the Speech-to-Text API reference
  (https://elevenlabs.io/docs/api-reference/speech-to-text/convert). Confirm:
  - the current Scribe `model_id` (pin it in config `scribe_model`, default `scribe_v2`);
  - `timestamps_granularity: "word"`;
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
- [ ] Step 2 (after Task 5.2): `npx hyperframes lint .claude/skills/sos-select/kit`, then
  `npx hyperframes render .claude/skills/sos-select/kit --output kit-test.mp4`, then
  `ffprobe -v error -show_entries stream=width,height,r_frame_rate -of csv=p=0 kit-test.mp4` -> `1080,1920,30/1`.
- [ ] Step 3: `python .claude/skills/sos-select/kit/stills.py .claude/skills/sos-select/kit stills-test --times 0.5,4,7`.
  Expect `stills-test/contact.png`. This is the stills route: HyperFrames' own snapshot skips VP9-alpha layers.
- [ ] Step 4: Write the versions and results in Facts.

### Task 0.5: Publish route per post type
- [ ] Step 1: For each target, run `COMPOSIO_SEARCH_TOOLS` ("<platform> publish video") and note the slug or "none":
  `instagram.reel`, `instagram.story`, `youtube.short`, `threads.video`, `linkedin.video`, `x.video`.
- [ ] Step 2: Write a Facts table: target | free official route | config value (`composio`, `direct`, `manual`).
  X stays `manual` (no free API tier for new developers).

### Task 0.6: AI disclosure fields
- [ ] Step 1: Instagram `is_ai_generated` on the container is already verified (D17); note it.
- [ ] Step 2: Read https://developers.google.com/youtube/v3/docs/videos. Is `status.containsSyntheticMedia`
  writable on `videos.insert`/`videos.update`? Write yes/no in Facts. If yes, Task 3.4 Step 6 adds it to
  `yt_upload` when `post.ai_disclosure.needed` is true. If no, the release message says "set the AI label in
  YouTube Studio".

---

## Phase 1: public foundation (D14)

### Task 1.1: Leak test, then scrub the public files
**Files:** Create `tests/test_public_leaks.py`. Modify the files the test lists (table below). Move owner-only files
to `private/`.

**Interfaces:**
- `hits(rel: str, text: str) -> list[str]`: offending lines, formatted `path:line: text`.
- `tracked() -> list[str]`: `git ls-files` minus `private/`, `.git`, caches. Falls back to a directory walk
  outside git.
- `vendored(rel) -> bool`: third-party packs (`ig-`, `yt-`, `x-`, `linkedin-`, `last30days`, `.claude/lib`,
  `.claude/references`) are checked for owner words only. Their generic key and home-folder examples are fine.
- The owner-word pattern is case-insensitive. The path pattern is case-sensitive with a lookbehind, so `https://`
  does not match. Only 4 exact public-identity lines are allowed (repo URL, marketplace line, plugin author,
  LICENSE copyright).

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
    "ig-ai" + "-", "yt-ai" + "-", "re" + "f4", "poro" + "tta"]), re.I)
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
        clean = line
        for a in ALLOW:
            clean = a.sub("", clean)
        if WORDS.search(clean) or (not vendored(rel) and PATHS.search(clean)):
            out.append(f"{rel}:{n}: {line.strip()[:120]}")
    return out


class PublicLeaks(unittest.TestCase):
    def test_patterns_catch_known_leaks(self):
        self.assertTrue(hits("a.md", "C:" + "\\Data\\x"))
        self.assertTrue(hits("a.md", "ig-ai" + "-tools"))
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
  passes. `test_no_leaks_in_tracked_files` FAILS and lists about 131 lines in 31 files.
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
| a region/audience phrase in a skill (city, language pair, "India time") | "the account's audience profile (`private/accounts/<id>/profile.md`: region, languages, time zone)" |
| `relatabilityScore` in skill text | `audienceFitScore` (Task 1.5 makes the code read both) |
| a test fixture with a drive path (`tests/test_preflight.py`) | `"videos/a.mp4"` |

Files to fix in place (line numbers as of commit `05f4eff`; re-run the test to confirm):

| File | Lines |
|---|---|
| `LESSONS.md` | 30-32, 47, 105 |
| `RULES.md` | 36, 46, 47, 83 (the safe-zone line becomes "Safe zone: `pipeline/specs/instagram.md`") |
| `SKILLS.md` | 18, 52, 54, 57 |
| `.claude/skills/sos-account/SKILL.md` | 9 |
| `.claude/skills/sos-create/SKILL.md` | 17 |
| `.claude/skills/sos-inbox/SKILL.md` | 13 (account id in the example request) |
| `.claude/skills/sos-radar/SKILL.md` | 15, 21 |
| `.claude/skills/sos-research/SKILL.md` | 27, 30, 34, 56 |
| `.claude/skills/sos-schedules/SKILL.md` | 8 |
| `.claude/skills/sos-studio/SKILL.md` | 12, 13, 18, 23 |
| `.claude/skills/sos-results/SKILL.md` | 19 ("India date" -> "the account's local date") |
| `.claude/skills/sos-learn/SKILL.md` | region lines |
| `dashboard/README.md` | 23 |
| `docs/DATA.md` | 10, the "India time" line |
| `docs/WISHLIST.md` | 12 |
| `docs/skill-audit.md` | all hits |
| `docs/plans/2026-10-30-phase-1-foundation.md`, `2026-10-31-phase-3-video-studio.md`, `2026-11-08-v2-social-partner.md`, `2026-11-21-v26-requests.md` | all hits |
| `docs/status/research.md` | 8, 15 |
| `docs/status/pipeline.md` | the Gotchas ffmpeg line (already redacted by this plan's author) |
| `engine/create/README.md` | 11, 13 |
| `engine/research/README.md` | 12 |
| `platforms/instagram/README.md` | 16 |
| `tools/sos/yt_upload.py` | docstring (Task 1.5) |
| `tools/sos/yt_channel.py` | 7 |
| `tests/test_preflight.py` | 90 |

  - `tools/sos/results.py` and its tests keep their fixed IST offset. It is an internal default, not a name; it
    is noted in `tools/sos/results.py`'s docstring as "owner default; a `timezone` config read is a later change".
  - Git history is NOT rewritten (decided in D14). Old commits keep the old text; the leak test guards everything
    from now on.
- [ ] Step 4 **[owner yes: removes public files]**:
  - Move `docs/status/accounts.md`, `docs/status/content.md` and `docs/status/history.md` to `private/status/`.
  - Move these sections of `CLAUDE.md` to `private/CLAUDE.md`:
    - "2. STATUS" (the tree, "Where we are", "Next", "Agent pipeline");
    - "3. WHERE THINGS LIVE";
    - from "4. RULES": the build-mode, chat-done, posting-via-API (secrets path), covers and DM-automation lines;
    - "5. GOTCHAS": the agent-reach line;
    - "6. QUEUE" (including the finds pointer).
  - Then replace `CLAUDE.md` with the neutral file from Task 7.3. In `private/`: `git add` + commit there.
- [ ] Step 5: `python -m unittest tests.test_public_leaks -v`. Expected: 2 tests OK. Then run the full suite.
- [ ] Step 6: Commit: `git add -A && git commit -m "Leak test + scrub owner details from public files (D14)"`.

### Task 1.2: CI
**Files:** Create `.github/workflows/test.yml`.
- [ ] Step 1: Write it.
`.github/workflows/test.yml`:
```yaml
name: test
on: [push, pull_request]
jobs:
  test:
    strategy:
      fail-fast: false
      matrix:
        os: [ubuntu-latest, windows-latest]
        python: ["3.11", "3.13"]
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
- [ ] Step 3: Commit `"CI: ubuntu + windows, Python 3.11 and 3.13"`. Pushing (which runs CI) is a normal push of
  this public repo, done with the rest of the phase.

### Task 1.3: Config with validation and CONFIG.md
**Files:** Create `tools/pipeline/__init__.py` (empty), `tools/pipeline/config.py`, `pipeline/CONFIG.md`,
`pipeline.config.example.json`, `tests/test_pipeline_config.py`. Add to `.gitignore`: `pipeline.config.json`,
`jobs/`, `*.lock`.

**Interfaces:**
- `DEFAULTS: dict`: every key with its default; also the list of allowed keys.
- `ROUTES = {"manual", "direct", "composio"}`, `STT = {"auto", "elevenlabs", "whisper", "none"}`,
  `CAPTION_MODES = {"spoken", "translated"}`, `PATH_KEYS`.
- `class ConfigError(ValueError)`.
- `parse_tz(name) -> tzinfo`: IANA name, `"UTC"`, or a fixed `"+05:30"` offset. ConfigError if unknown.
- `validate(cfg) -> list[str]` (problems; empty = ok).
- `route_for(cfg, target) -> str`: lookup order is exact target, then platform, then `"*"`, then `manual`.
- `load_config(root, path=None) -> dict`:
  - read order: `path`, else `$PIPELINE_CONFIG`, else `<root>/pipeline.config.json`, else defaults;
  - reads utf-8-sig;
  - resolves `PATH_KEYS` against `root` (with `~` expanded);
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
        self.write({"publish_route": {"instagram.reel": "composio", "youtube": "direct", "*": "manual"}})
        cfg = C.load_config(self.root)
        self.assertEqual(C.route_for(cfg, "instagram.reel"), "composio")
        self.assertEqual(C.route_for(cfg, "instagram.story"), "manual")
        self.assertEqual(C.route_for(cfg, "youtube.short"), "direct")

    def test_direct_only_for_youtube(self):
        self.write({"publish_route": {"instagram.reel": "direct"}})
        with self.assertRaises(C.ConfigError):
            C.load_config(self.root)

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

ROUTES = ("manual", "direct", "composio")
STT = ("auto", "elevenlabs", "whisper", "none")
CAPTION_MODES = ("spoken", "translated")
PATH_KEYS = ("jobs_dir", "results_log", "presets_file", "specs_file", "inbox_dir", "voice_file",
             "cover_notes", "originality_corpus", "status_file")

DEFAULTS = {
    "jobs_dir": "jobs",
    "results_log": "jobs/results.jsonl",
    "status_file": "jobs/STATUS.md",
    "presets_file": None,
    "specs_file": "pipeline/specs/instagram.md",
    "timezone": "UTC",
    "language": "en",
    "caption_mode": "spoken",
    "stt": "auto",
    "scribe_model": "scribe_v2",
    "whisper_model": "small",
    "inbox_dir": None,
    "voice_file": None,
    "cover_notes": None,
    "publish_route": "manual",
    "targets": ["instagram.reel"],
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
    "max_freeze_s": 2.0,
    "cover_min_text_px_grid": 12,
    "grid_tile_px": 360,
    "chrome_bin": None,
    "max_subagent_calls": 8,
    "outlier_min_multiple": 3.0,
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
    errs = []
    for key, val in route.items():
        if val not in ROUTES:
            errs.append(f"publish_route['{key}'] = '{val}' must be one of {ROUTES}")
        elif val == "direct" and not (key.startswith("youtube") or key == "*"):
            errs.append(f"publish_route['{key}'] = 'direct' is only built for youtube (tools/sos/yt_upload.py)")
    return errs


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
    try:
        parse_tz(cfg.get("timezone", "UTC"))
    except ConfigError as e:
        errs.append(str(e))
    return errs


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
        cfg.update(user)
    errs = validate(cfg)
    if errs:
        raise ConfigError("; ".join(errs))
    for key in PATH_KEYS:
        if cfg[key]:
            p = Path(cfg[key]).expanduser()
            cfg[key] = str(p if p.is_absolute() else root / p)
    return cfg
```
`pipeline/CONFIG.md`:
```markdown
# Pipeline config

Copy `pipeline.config.example.json` to `pipeline.config.json` (git-ignored) and change only what you need.
No file = every default below. Another place: set the env `PIPELINE_CONFIG=/path/to/file.json`.
Unknown keys and bad values stop the CLI with `{"error": ...}`. Relative paths are read from the repo root.

| Key | Values | Default | Needs |
|---|---|---|---|
| `jobs_dir` | folder | `jobs` | nothing |
| `results_log` | file | `jobs/results.jsonl` | nothing |
| `status_file` | file | `jobs/STATUS.md` | nothing (one "where we are" line per gate) |
| `presets_file` | JSON file or null | null | your own presets (merged over `pipeline/presets.json`) |
| `specs_file` | markdown file | `pipeline/specs/instagram.md` | must hold the `SAFE BOX = ...` and `3:4 = ...` lines |
| `timezone` | `UTC`, `+05:30`, or IANA name | `UTC` | IANA names on Windows need `pip install tzdata` |
| `language` | ISO code | `en` | nothing |
| `caption_mode` | `spoken` / `translated` | `spoken` | `translated` = speech in one language, captions in another |
| `stt` | `auto` / `elevenlabs` / `whisper` / `none` | `auto` | elevenlabs: `ELEVENLABS_API_KEY`; whisper: `pip install faster-whisper` |
| `scribe_model` | ElevenLabs model id | `scribe_v2` | checked in Phase 0 |
| `whisper_model` | faster-whisper size | `small` | faster-whisper |
| `inbox_dir` | folder or null | null | where you drop recordings (newest file is used) |
| `voice_file` | file or null | null | your account voice notes |
| `cover_notes` | file or null | null | your cover rules |
| `publish_route` | `manual` / `direct` / `composio`, or an object per `platform.format` | `manual` | composio: a connected account; direct: YouTube OAuth (`tools/sos/yt_upload.py auth`) |
| `targets` | list of `platform.format` | `["instagram.reel"]` | a route for each |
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
| `max_freeze_s` | seconds | 2.0 | starting value |
| `cover_min_text_px_grid` | px | 12 | starting value |
| `grid_tile_px` | px | 360 | starting value |
| `chrome_bin` | path or null | null | Chrome/Chromium/Edge for still and caption checks |
| `max_subagent_calls` | number | 8 | the budget per job |
| `outlier_min_multiple` | number | 3.0 | nothing |
| `youtube_slot` | `{"cutoff","time"}` (local times) | `{"cutoff":"16:00","time":"18:00"}` | only with a youtube target |
| `defaults` | object merged into every new job's seed | `{"preset":"select","camera":"faceless"}` | nothing |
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
- [ ] Step 4: Run the test again. Expected: 10 tests OK.
- [ ] Step 5: Commit `"Pipeline config: defaults, validation, CONFIG.md (D14)"`.

### Task 1.4: `doctor`
**Files:** Create `tools/pipeline/doctor.py`, `tests/test_pipeline_doctor.py`.

**Interfaces:**
- `rows(cfg_error, chrome_bin, which, run, find_spec, version) -> list[dict]`:
  - each row is `{"tool", "ok", "need", "fix"}`, where `need` is `pipeline`, `video` or `optional`;
  - every dependency is injected, so tests never touch the machine.
- `node_major(text) -> int|None`.
- `ok_for_pipeline(rows) -> bool`: only `pipeline` rows count.
- The CLI command `doctor` (Task 2.4) prints `{"ok", "rows"}` and always runs, even with a broken config.
- [ ] Step 1: Write the test.
`tests/test_pipeline_doctor.py`:
```python
import unittest
from types import SimpleNamespace

from tools.pipeline import doctor


def fake_run(outputs):
    def run(cmd, **kw):
        text = outputs.get(cmd[0])
        return SimpleNamespace(returncode=0 if text else 1, stdout=text or "", stderr="")
    return run


class DoctorTest(unittest.TestCase):
    def test_bare_machine_still_ok_for_pipeline(self):
        table = doctor.rows(which=lambda n: "/usr/bin/git" if n == "git" else None,
                            run=fake_run({}), find_spec=lambda n: None, version=(3, 11, 4))
        by = {r["name"]: r for r in table}
        self.assertEqual(by["python"]["status"], "OK")
        self.assertEqual(by["ffmpeg"]["status"], "MISSING")
        self.assertIn("ffmpeg", by["ffmpeg"]["install"])
        self.assertEqual(by["ffmpeg"]["need"], "video")
        self.assertTrue(doctor.ok_for_pipeline(table))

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
- [ ] Step 2: Run it. Expected: `ModuleNotFoundError`.
- [ ] Step 3: Implement.
`tools/pipeline/doctor.py`:
```python
"""`python -m tools.pipeline.cli doctor`: what is installed, what is missing, and the one line that installs it.
Only Python 3.11+ and git are needed for the pipeline itself; the rest is needed only for video steps."""
import importlib.util
import shutil
import subprocess
import sys

INSTALL = {
    "python": "install Python 3.11 or newer from python.org",
    "git": "install git from git-scm.com",
    "ffmpeg": "install ffmpeg (winget install Gyan.FFmpeg / brew install ffmpeg / apt install ffmpeg)",
    "ffprobe": "comes with ffmpeg",
    "node": "install Node.js 22 or newer from nodejs.org",
    "hyperframes": "npm install -g hyperframes   (or run once: npx hyperframes doctor)",
    "faster_whisper": "pip install faster-whisper   (optional: free local speech-to-text)",
    "tzdata": "pip install tzdata   (only for IANA timezone names on Windows)",
    "chrome": "install Chrome, Chromium or Edge, or set chrome_bin in pipeline.config.json",
    "config": "fix pipeline.config.json (see pipeline/CONFIG.md)",
}
VIDEO_ONLY = {"ffmpeg", "ffprobe", "node", "hyperframes", "chrome"}
OPTIONAL = {"faster_whisper", "tzdata"}
CHROMES = ("chrome", "google-chrome", "chromium", "chromium-browser", "msedge")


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


def rows(cfg_error=None, chrome_bin=None, which=shutil.which, run=subprocess.run,
         find_spec=importlib.util.find_spec, version=sys.version_info):
    out = []

    def add(name, ok, detail):
        need = "optional" if name in OPTIONAL else "video" if name in VIDEO_ONLY else "required"
        out.append({"name": name, "status": "OK" if ok else "MISSING", "need": need, "detail": detail,
                    "install": None if ok else INSTALL[name]})

    add("python", version >= (3, 11), ".".join(map(str, version[:3])))
    add("git", bool(which("git")), which("git") or "")
    for tool in ("ffmpeg", "ffprobe"):
        add(tool, bool(which(tool)), which(tool) or "")
    node = _version(run, ["node", "--version"]) if which("node") else None
    add("node", node_major(node) is not None and node_major(node) >= 22, node or "")
    hf = _version(run, ["npx", "--no-install", "hyperframes", "--version"]) if which("npx") else None
    add("hyperframes", hf is not None, hf or "")
    chrome = chrome_bin or next((which(c) for c in CHROMES if which(c)), None)
    add("chrome", bool(chrome), chrome or "")
    add("faster_whisper", find_spec("faster_whisper") is not None, "")
    add("tzdata", sys.platform != "win32" or find_spec("tzdata") is not None, "")
    add("config", cfg_error is None, cfg_error or "valid")
    return out


def ok_for_pipeline(table):
    return all(r["status"] == "OK" for r in table if r["need"] == "required")
```
- [ ] Step 4: Run it. Expected: 4 tests OK.
- [ ] Step 5: Commit `"Pipeline doctor: installed / missing with install lines"`.

### Task 1.5: Env vars, audienceFitScore, ffmpeg skip, ignore list
**Files:** Modify `tools/sos/yt_upload.py`, `tools/sos/radar.py`, `tests/test_deepdive.py`, `.gitignore`. Create
`tests/test_yt_upload.py`, `tests/test_radar_audience.py`.

**Interfaces:**
- `yt_upload.SECRETS = Path(os.environ.get("SOS_HOME") or Path.home() / ".social-os")`.
- `yt_upload.LANG = os.environ.get("SOS_YT_LANG", "en")` is the default `lang` for plan items without one.
- `radar.score_item` reads `audienceFitScore`, falling back to `relatabilityScore`.
- [ ] Step 1: Write the tests.
```python
# tests/test_yt_upload.py
import os
import unittest
from tools.sos import yt_upload as Y


class Upload(unittest.TestCase):
    def test_secrets_folder_follows_sos_home(self):
        import subprocess, sys, tempfile
        d = tempfile.mkdtemp()
        out = subprocess.run([sys.executable, "-c", "from tools.sos import yt_upload as Y; print(Y.SECRETS)"],
                             env={**os.environ, "SOS_HOME": d}, capture_output=True, text=True, check=True)
        self.assertEqual(out.stdout.strip(), d)


if __name__ == "__main__":
    unittest.main()
```
`tests/test_radar_audience.py`:
```python
import unittest
from tools.sos import radar


class AudienceFit(unittest.TestCase):
    def test_new_and_old_field_score_the_same(self):
        base = {"outlierMultiple": 4, "ageDays": 2, "hookScore": 70, "fitScore": 60, "effort": "low"}
        new = radar.score_item({**base, "audienceFitScore": 90})
        old = radar.score_item({**base, "relatabilityScore": 90})
        self.assertEqual(new, old)
        self.assertNotEqual(new, radar.score_item(base))


if __name__ == "__main__":
    unittest.main()
```
- [ ] Step 2: Run both. Expected: the yt_upload test fails (prints the home folder); the radar test fails
  (`new == score_item(base)`).
- [ ] Step 3: Edit `tools/sos/yt_upload.py`:
  - Replace the docstring's secrets sentence with:
    "Secrets live OUTSIDE the repo in $SOS_HOME (default ~/.social-os): client_secret.json = Desktop-type OAuth
    client, token.json = created by `auth`. Nothing here is committed."
  - Make the PLAN example file `"videos/a.mp4"`, and write the `lang` note as
    `"lang": "en" (optional, default $SOS_YT_LANG or en)`.
  - Add `import os`.
  - Replace the `SECRETS = ...` line with:
```python
SECRETS = Path(os.environ.get("SOS_HOME") or Path.home() / ".social-os")
LANG = os.environ.get("SOS_YT_LANG", "en")
```
  - In `upload()`, the snippet becomes
    `"defaultLanguage": p.get("lang", LANG), "defaultAudioLanguage": p.get("lang", LANG)`.
  - The owner sets `SOS_YT_LANG` for his account (plan-private), so his remaining uploads keep their language.
- [ ] Step 4: Edit `tools/sos/radar.py` `score_item`:
```python
    aud = item.get("audienceFitScore", item.get("relatabilityScore"))   # old name still read
    if aud is not None:
        rel = _norm_100(aud, 70.0)
        fit = (fit * 0.65) + (rel * 0.35)
```
  In the docstring, replace the relatability line with:
  "`audienceFitScore` (float, 0-100 or 0-10, optional): fit with the account's audience profile (old name
  relatabilityScore is still read)".
- [ ] Step 5: Edit `tests/test_deepdive.py`:
  - Add `import shutil`.
  - Move `test_card_lists_timestamps_and_blank_formula`, `test_card_without_speech` and
    `test_elevenlabs_words_become_sentence_lines` (they never use `self.video`) into a new class
    `DeepDiveText(unittest.TestCase)` with no `setUp`.
  - Put this decorator on `DeepDive`:
```python
@unittest.skipIf(shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None, "ffmpeg/ffprobe not on PATH")
```
- [ ] Step 6: Append to `.gitignore`: `pipeline.config.json`, `jobs/`, `*.lock`.
- [ ] Step 7: Run the full suite. Expected: all OK, with DeepDive skipped where ffmpeg is missing.
- [ ] Step 8: Commit `"SOS_HOME/SOS_YT_LANG env, audienceFitScore, deepdive skips without ffmpeg"`.

---

## Phase 2: the core runner (D12; every fix has a test)

### Task 2.1: Registry and workflow loading
**Files:** Create `tools/pipeline/workflow.py`, `tests/test_pipeline_workflow.py`.

**Interfaces:**
- `LLM = {"haiku", "sonnet", "opus"}`; `MODELS = LLM | {"human", "code", "inline"}`.
- `load_json(path)` (utf-8-sig; bad JSON raises `json.JSONDecodeError`, a `ValueError` that the CLI prints as `{"error"}`),
  `load_registry(path) -> dict`, `load_workflow(path) -> dict` (`{"description", "seed", "steps"}`).
- `required(card)` / `optional(card)`: the card's `reads`, split by the `?` prefix.
- `calls_per_round(card) -> int`: 1 per LLM maker, +1 if `critic_model`. `first_pass_calls(workflow, registry) -> int`.
- `validate(workflow, registry, seed_keys) -> list[str]` rejects:
  - an unknown agent, or an agent that appears twice;
  - a bad model;
  - a required read that neither the seed nor an earlier step writes;
  - `wait_from` naming a key no earlier step writes;
  - `rewind_to` that is not an earlier step.
- Agent card fields (the contract every later task uses): `reads`, `writes`, `model`, `critic_model`, `checks`,
  `max_rounds`, `gate`. Optional: `wait_hours`, `wait_from`, `must_be_true`, `rewind_to`.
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
    "verify": {"reads": ["script"], "writes": ["tests_passed"], "model": "code", "rewind_to": "script"},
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

    def test_rewind_target_must_be_earlier(self):
        self.assertEqual(workflow.validate({"steps": ["script", "verify"]}, REG, seed_keys=["topic"]), [])
        errs = workflow.validate({"steps": ["verify"]}, REG, seed_keys=["script"])
        self.assertIn("rewinds to 'script'", errs[0])

    def test_calls(self):
        self.assertEqual(workflow.calls_per_round(REG["script"]), 2)
        self.assertEqual(workflow.calls_per_round(REG["align"]), 0)
        self.assertEqual(workflow.first_pass_calls({"steps": ["script", "align"]}, REG), 2)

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
        rewind = card.get("rewind_to")
        if rewind and rewind not in workflow["steps"][:i - 1]:
            errors.append(f"step {i} ({agent}) rewinds to '{rewind}', which is not an earlier step")
        have.update(card.get("writes", []))
    return errors
```
- [ ] Step 4: Run it. Expected: 9 tests OK.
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
- `save(job, path)` is atomic: it writes `.json.tmp`, then `os.replace`.
- `locked(path)` is a context manager. It holds the lock file `<path>.lock` (created with O_EXCL); a lock older
  than 10 minutes is stale and is taken over.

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
  - the critic is missing on an agent with `critic_model`;
  - a verdict is invalid.
- Only the card's `writes` keys are copied into `data`.

Approvals and rewinds:
- `approve(job, registry, agent, by, yes_text, edits=None, now=None)` stores
  `approvals[agent] = {"approved_by", "approved_at", "yes_text"}`. Edits must be keys in the card's `writes`.
- `reject(job, registry, agent, notes, to=None)`:
  - With `to`, it rewinds: the rounds of `to` and every later step move to `rejected`, their writes that are not
    in the seed are dropped, the feedback is set, and the step goes back to `to`.
  - It counts `rejects` (and `overruled` when the critic had passed it).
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
    "build": {"reads": [], "writes": ["commit"], "model": "sonnet", "max_rounds": 3},
    "verify": {"reads": ["commit"], "writes": ["tests_passed"], "model": "code", "max_rounds": 1,
               "must_be_true": ["tests_passed"], "rewind_to": "build"},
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

    def test_must_be_true_rewinds_once_then_fails(self):
        wf = {"name": "i", "steps": ["build", "verify"]}
        j = fresh(wf, seed={})
        J.record(j, REG, "build", {"commit": "abc"})
        self.assertEqual(J.record(j, REG, "verify", {"tests_passed": False}), "rewind")
        nxt = J.next_action(j, REG)
        self.assertEqual(nxt["agent"], "build")
        self.assertIn("tests_passed is not true", nxt["feedback"])
        J.record(j, REG, "build", {"commit": "def"})
        self.assertEqual(J.record(j, REG, "verify", {"tests_passed": False}), "failed")
        self.assertEqual(j["status"], "failed")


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
  passed  = checks ok AND must_be_true keys are true AND (no critic OR every critic line PASS and vs_top != "worse")
  score   = 0 when checks fail, else 10 * passed lines / lines (10 when there is no critic)
  best    = the new round replaces the best-so-far when its score is higher, or equal and the critic did not
            call it "worse" than the best-so-far (ties go to the newer round)
  not passed + rounds left + budget left -> "retry"; else -> "kept_best" (job waits for the owner)."""
import json
import os
import time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from tools.pipeline.workflow import calls_per_round, optional, required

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
    os.replace(tmp, path)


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
        raise JobError(f"job is busy (another command holds {lock.name}); try again in a minute") from None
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
    if card.get("critic_model") and critic is None:
        raise JobError(f"{agent} needs a critic verdict (--critic)")
    checks = dict(checks or {"ok": True, "failures": []})
    checks["failures"] = list(checks.get("failures", []))
    for key in card.get("must_be_true", []):
        if output.get(key) is not True:
            checks["ok"] = False
            checks["failures"].append(f"{key} is not true")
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
    job["calls"] = job.get("calls", 0) + calls_per_round(card)
    i = len(h["rounds"]) - 1
    if "best" not in h:
        h["best"] = i
    else:
        best = h["rounds"][h["best"]]
        worse = (critic or {}).get("vs_previous") == "worse"
        if score > best["score"] or (score == best["score"] and not worse):
            h["best"] = i

    if not passed and card.get("rewind_to") and any("is not true" in f for f in checks["failures"]):
        if job.setdefault("rewinds", {}).get(agent):
            fail(job, f"{agent}: {'; '.join(checks['failures'])} after one rewind")
            return "failed"
        job["rewinds"][agent] = 1
        reject(job, registry, card["rewind_to"], f"{agent} failed: {'; '.join(checks['failures'])}",
               to=card["rewind_to"])
        return "rewind"

    if passed:
        h["result"], out = "pass", output
    else:
        budget = job.get("calls", 0) + calls_per_round(card) <= job.get("max_calls", 8)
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


def approve(job, registry, agent, by, yes_text, edits=None, now=None):
    h = job["history"].get(agent, {})
    if current_agent(job) != agent or not h.get("awaiting_approval"):
        raise JobError(f"'{agent}' is not waiting for approval")
    if by not in APPROVERS:
        raise JobError(f"--by must be one of {APPROVERS}")
    if not (yes_text or "").strip():
        raise JobError("--yes-text must hold the owner's exact words")
    if edits:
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
    if to is None and agent != cur:
        raise JobError(f"job is on '{cur}', not '{agent}': use --to {agent} to go back to it")
    if target not in job["steps"] or (cur is not None and job["steps"].index(target) > job["step"]):
        raise JobError(f"cannot rewind to '{target}': it is not at or before the current step")
    idx = job["steps"].index(target)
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
- [ ] Step 4: Run it. Expected: 28 tests OK.
- [ ] Step 5: Commit `"Pipeline job state machine with all review-1 fixes (D12)"`.

### Task 2.3: Presets
**Files:** Create `tools/pipeline/presets.py`, `pipeline/presets.json`, `tests/test_pipeline_presets.py`.

**Interfaces:**
- `load_presets(root, cfg) -> dict`: the public `pipeline/presets.json`, overlaid by the file named in
  `cfg["presets_file"]` when that file exists. Private entries win.
- `check_camera(presets, name, camera) -> list[str]`: problems such as an unknown preset or a camera the preset
  does not support.
- A preset entry has `{"skill", "notes", "cameras", "fps", "description"}`.
- [ ] Step 1: Write the test.
`tests/test_pipeline_presets.py`:
```python
import json
import tempfile
import unittest
from pathlib import Path

from tools.pipeline.presets import check_camera, load_presets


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


if __name__ == "__main__":
    unittest.main()
```
- [ ] Step 2: Run it. Expected: `ModuleNotFoundError`.
- [ ] Step 3: Implement.
`tools/pipeline/presets.py`:
```python
"""Video presets: the public registry (pipeline/presets.json) + an optional private file named in the config
(`presets_file`; its entries win on the same name)."""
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
```
`pipeline/presets.json`:
```json
{
  "select": {
    "skill": "sos-select",
    "notes": "pipeline/lessons/select.md",
    "cameras": ["faceless"],
    "fps": 30,
    "description": "Calm dark explainer: phrase captions with a soft highlight on the key word, invented UI cards, smooth eased moves. Faceless (voice only)."
  }
}
```
- [ ] Step 4: Run it. Expected: 4 tests OK.
- [ ] Step 5: Commit `"Pipeline presets: public select + private overlay"`.

### Task 2.4: The CLI (core commands)
**Files:** Create `tools/pipeline/cli.py`, `tests/test_pipeline_cli.py`.

**Interfaces:**
- `main(argv=None, root=None) -> int`:
  - it reconfigures stdout to UTF-8 and prints one JSON object per call;
  - errors (`ValueError`, `KeyError`, `OSError`, including `ConfigError` and `JobError`) print `{"error": ...}`
    and return 2.
- `json_arg(text)`: inline JSON when the text starts with `{` or `[`, else a file path (utf-8-sig).
- `Ctx(root)` holds `cfg`, `registry` and `presets`.
  - `workflow_path(name)` looks in `<jobs_dir>/workflows/` first, then `pipeline/workflows/`.
  - Other methods: `job_path(id)`, `open(id)`, `jobs()`.
- Seed precedence: config `defaults` < `--from-job` data < `--seed-json` < `--seed k=v`.
- `_new_id(ctx, workflow)` makes `YYYYMMDD-<workflow>-<6 hex>`, retrying on a collision.
- Every mutating command runs inside `job.locked()`: load -> change -> atomic save -> print the result plus
  `next`.
- Commands: `doctor`, `validate`, `new` (calls `check_camera` when the workflow has `storyboard` or `render`),
  `next`, `record`, `approve`, `reject`, `fail`, `cancel`, `list [--due]`, `where [--save]` (`--save` appends the
  line to `status_file`), `presets`.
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
        _, w = run(["where", jid, "--save"], self.root)
        self.assertIn("running script", w["line"])
        self.assertIn(jid, (self.root / "jobs" / "STATUS.md").read_text(encoding="utf-8"))

    def test_from_job_copies_data_and_custom_workflow_dir(self):
        jid = self.new()
        custom = self.root / "jobs" / "workflows"
        custom.mkdir(parents=True)
        (custom / "only-log.json").write_text(json.dumps({"steps": ["log"]}))
        code, _ = run(["new", "only-log"], self.root)
        self.assertEqual(code, 1)                                   # needs 'script'
        run(["record", jid, "script", "--output", '{"script": "s"}', "--critic", PASS], self.root)
        code, made = run(["new", "only-log", "--from-job", jid], self.root)
        self.assertEqual(code, 0)
        self.assertFalse((self.root / "pipeline" / "workflows" / "only-log.json").exists())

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
"""python -m tools.pipeline.cli <command> ...   Every command prints JSON. Errors print {"error": "..."} and exit 2.
JSON arguments (--output, --checks, --critic, --edits, --seed-json) take inline JSON or a file path.

doctor                                  what is installed / missing
validate <workflow> [--seed k=v]...     is the chain complete with these seeds?
new <workflow> [--seed k=v]... [--seed-json J] [--from-job ID]
next <job>                              what to do now
record <job> <agent> --output J [--checks J] [--critic J] [--tokens N]
approve <job> <agent> --by chat|dashboard|cli --yes-text "owner's words" [--edits J]
reject <job> <agent> --notes s [--to <earlier agent>]
fail <job> --reason s    cancel <job>    list [--due]    where <job> [--save]    presets
Added by later tasks: check, align, package, release, send-plan, sent, log, yt-slot, health, winners,
outliers (Phase 3) and demo (Phase 7)."""
import argparse
import contextlib
import io
import json
import secrets
import sys
from datetime import datetime, timezone
from pathlib import Path

from tools.pipeline import doctor as D
from tools.pipeline import job as J
from tools.pipeline.config import ConfigError, load_config
from tools.pipeline.presets import check_camera, load_presets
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


class Ctx:
    def __init__(self, root):
        self.root = Path(root)
        self.cfg = load_config(self.root)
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

    def jobs(self):
        return [J.load(p) for p in sorted(Path(self.cfg["jobs_dir"]).glob("*/job.json"))]


def _seed(args, ctx):
    seed = dict(ctx.cfg.get("defaults", {}))
    if args.from_job:
        seed.update(ctx.open(args.from_job)["data"])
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


def build_parser():
    ap = argparse.ArgumentParser(prog="python -m tools.pipeline.cli")
    sub = ap.add_subparsers(dest="cmd", required=True)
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
    p.add_argument("--checks"); p.add_argument("--critic"); p.add_argument("--tokens", type=int)
    p = sub.add_parser("approve")
    p.add_argument("job"); p.add_argument("agent"); p.add_argument("--by", required=True)
    p.add_argument("--yes-text", required=True); p.add_argument("--edits")
    p = sub.add_parser("reject")
    p.add_argument("job"); p.add_argument("agent"); p.add_argument("--notes", required=True); p.add_argument("--to")
    p = sub.add_parser("fail")
    p.add_argument("job"); p.add_argument("--reason", required=True)
    sub.add_parser("cancel").add_argument("job")
    sub.add_parser("list").add_argument("--due", action="store_true")
    p = sub.add_parser("where")
    p.add_argument("job"); p.add_argument("--save", action="store_true")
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


def run(args, root):
    if args.cmd == "doctor":
        try:
            load_config(root)
            err = None
        except ConfigError as e:
            err = str(e)
        table = D.rows(cfg_error=err)
        _out({"ok_for_pipeline": D.ok_for_pipeline(table), "checks": table})
        return 0
    ctx = Ctx(root)
    if args.cmd in ("validate", "new"):
        wf = ctx.workflow(args.workflow)
        seed = _seed(args, ctx)
        errors = validate(wf, ctx.registry, seed_keys=seed.keys())
        if "render" in wf["steps"] or "storyboard" in wf["steps"]:
            errors += check_camera(load_presets(ctx.root, ctx.cfg), seed.get("preset"), seed.get("camera"))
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
        line = J.where_line(ctx.open(args.job), ctx.registry)
        if args.save:
            status = Path(ctx.cfg["status_file"])
            status.parent.mkdir(parents=True, exist_ok=True)
            with open(status, "a", encoding="utf-8") as f:
                f.write(f"- {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC {line}\n")
        _out({"line": line})
        return 0
    elif args.cmd == "record":
        return _mutate(ctx, args.job, lambda job: {"decision": J.record(
            job, ctx.registry, args.agent, json_arg(args.output), checks=json_arg(args.checks),
            critic=json_arg(args.critic), tokens=args.tokens)})
    elif args.cmd == "approve":
        return _mutate(ctx, args.job, lambda job: {"status": J.approve(
            job, ctx.registry, args.agent, args.by, args.yes_text, edits=json_arg(args.edits))})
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
    args = build_parser().parse_args(argv)
    try:
        return run(args, Path(root or ROOT))
    except (ValueError, KeyError, OSError) as e:
        _out({"error": str(e).strip("'\"")})
        return 2


if __name__ == "__main__":
    sys.exit(main())
```
- [ ] Step 4: Run `python -m unittest tests.test_pipeline_cli -v` (8 OK), then the whole suite.
- [ ] Step 5: Commit `"Pipeline CLI core: JSON in/out, locks, from-job, custom workflows"`.

---

## Phase 3: measured checks and tools (D5, D8, D10, D11)

### Task 3.1: Public specs + `checks.py`
**Files:** Create `pipeline/specs/instagram.md`, `tools/pipeline/checks.py`, `tests/test_pipeline_checks.py`.

**Interfaces:**

Pure functions. Each takes facts and returns `result(failures, **facts)` = `{"ok": bool, "failures": [str],
"facts": {...}}`.
- `check_script(out, cfg, corpus, hook_score, human_verdict, lex, light=False)` fails when:
  - words > `max_words`;
  - any hook's hookscore < `hookscore_min`;
  - the hooks do not use 3 different formulas;
  - the detector is not PASS;
  - there is an em/en dash or slop;
  - there is not exactly one ask;
  - a lead goal has no keyword;
  - originality (difflib ratio) is ≥ `originality_max_ratio` against the corpus.
  - `light=True` checks hooks only (used by the `hooks` agent).
- `check_beats(out, cfg)`, `check_media(facts, kind, cfg)` (rejects recompressed chat copies by bitrate),
  `check_align(res, gaps, peak_db, cfg)`, `check_storyboard(rects_by_t, changes, duration, safe, cfg)`,
  `check_render(facts, loud, ssims, freezes, blacks, cfg, fps)`, `check_cover(rects, crop, cfg)`,
  `check_package(post, script_out, preflight_problems, cfg)`, `check_adapt(versions, preflight)`.

Parsers (tested on captured tool output):
- `parse_box(spec_text, label)` reads `SAFE BOX = x a-b, y c-d` lines from `pipeline/specs/instagram.md`.
  Numbers are loaded from the file, never retyped.
- `parse_ffprobe`, `parse_loudnorm`, `parse_ssim`, `parse_intervals(stderr, "silence"|"black"|"freeze")`,
  `parse_peak`.

Thin wrappers (tests skip them when the tool is missing): `have`, `ffprobe`, `loudness`, `intervals`, `peak`,
`ssim_at`, `chrome_bin(cfg)`, `chrome_rects(chrome, html, t)` (loads `index.html?t=T&probe=1` with `--dump-dom`
and parses `<pre id="probe">`).

`run(name, output, job, cfg, root, jobs=(), now=None)` gathers the inputs and calls the right pure check. `name`
is one of `script`, `script-light`, `beats`, `media`, `storyboard`, `cover`, `render`, `package`, `adapt`. It uses
the real `ig-reel/hookscore.py`, `ig-human/detect.py` and `slop.json`.

**Gotcha found while testing:** `detect.py` answers "too short to judge" (REVIEW) for texts under about 40 words.
A real 60-110 word script with numbers and contractions passes. The demo example (Task 7.2) is an 82-word script
that passes.
- [ ] Step 1: Write the test.
`tests/test_pipeline_checks.py`:
```python
import json
import shutil
import subprocess
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from tools.pipeline import checks as K
from tools.pipeline.config import DEFAULTS

ROOT = Path(__file__).resolve().parent.parent
CFG = dict(DEFAULTS)
LEX = {"words": [{"find": "delve"}], "phrases": [{"find": "let's face it"}], "structures": []}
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
        job = {"id": "j", "created": "2026-12-20T10:00:00+00:00", "data": {}}
        res = K.run("script", script(), job, CFG, ROOT, now=datetime(2026, 12, 20, tzinfo=timezone.utc))
        self.assertEqual(len(res["facts"]["hookscores"]), 3)
        self.assertIn(res["facts"]["human"], ("PASS", "REVIEW", "FLAGGED"))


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
                             [(3.0, 6.0)], [(0.0, 0.8)], CFG, 30)
        self.assertEqual(len(bad["failures"]), 7)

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

    def test_adapt_blocks_comment_asks_off_instagram(self):
        res = K.check_adapt([{"platform": "threads", "caption": "Comment PDF for it"}], lambda v: [])
        self.assertIn("only work on Instagram", res["failures"][0])


@unittest.skipIf(shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None, "ffmpeg not on PATH")
class Wrappers(unittest.TestCase):
    def test_ffprobe_and_loudness_on_a_generated_clip(self):
        with tempfile.TemporaryDirectory() as d:
            clip = Path(d) / "c.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=1080x1920:rate=30:d=2",
                            "-f", "lavfi", "-i", "sine=frequency=440:duration=2", "-shortest", str(clip)], check=True)
            facts = K.ffprobe(clip)
            self.assertEqual((facts["width"], facts["height"], facts["fps"]), (1080, 1920, 30.0))
            self.assertIn("I", K.loudness(clip))


if __name__ == "__main__":
    unittest.main()
```
- [ ] Step 2: Run it. Expected: `ModuleNotFoundError`.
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
`tools/pipeline/checks.py`:
```python
"""Measured checks. Code decides pass/fail; the LLM critic never scores these.
Pure functions (parse_*, check_*) take parsed inputs and are unit-tested. The thin wrappers at the bottom call
ffprobe / ffmpeg / headless Chrome and are skipped in tests when the tool is missing.
Every check_* returns {"ok": bool, "failures": [plain sentences], "facts": {...}}."""
import difflib
import importlib.util
import json
import re
import shutil
import subprocess
from pathlib import Path

CTA = re.compile(r"\b(comment|follow (?:me|us|for)|save this|subscribe|link in (?:bio|description)|dm me|"
                 r"share this|tag (?:a|your|someone))\b", re.I)
WORD = re.compile(r"[\w'’-]+", re.U)
ASK_TYPES = ("comment-keyword", "save", "follow", "loop")
KEYWORD = re.compile(r"^[A-Z0-9]{2,20}$")
COMMENT_ASK = re.compile(r"\b(?i:comment)\s+[\"']?[A-Z0-9]{2,20}\b")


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
    verdict = None if light else human_verdict(script)
    if not light and verdict != "PASS":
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


def check_storyboard(rects_by_t, changes, duration, safe, cfg, hook_window=3.0):
    """rects_by_t = {t: [{"id","kind","x","y","w","h"}]} measured with getBoundingClientRect at each beat."""
    f = []
    for t, rects in sorted(rects_by_t.items(), key=lambda kv: float(kv[0])):
        for r in rects:
            if r["kind"] not in ("caption", "text"):
                continue
            if r["x"] < safe["x0"] or r["x"] + r["w"] > safe["x1"] or r["y"] < safe["y0"] or r["y"] + r["h"] > safe["y1"]:
                f.append(f"{r['id']} leaves the safe box at {float(t):.2f} s")
    times = sorted(set([0.0] + [c for c in changes if 0 <= c <= duration] + [duration]))
    gaps = [round(b - a, 2) for a, b in zip(times, times[1:])]
    if not any(0 < c <= hook_window for c in changes):
        f.append(f"nothing changes in the first {hook_window:.0f} s")
    if gaps and max(gaps) > cfg["max_frame_gap_s"]:
        f.append(f"the frame holds {max(gaps)} s without a change (max {cfg['max_frame_gap_s']})")
    return result(f, probes=len(rects_by_t), max_gap=max(gaps) if gaps else None)


def check_render(facts, loud, ssims, freezes, blacks, cfg, fps):
    f = []
    if (facts.get("width"), facts.get("height")) != (1080, 1920):
        f.append(f"video is {facts.get('width')}x{facts.get('height')}, not 1080x1920")
    if facts.get("fps") is None or abs(facts["fps"] - fps) > 0.1:
        f.append(f"video is {facts.get('fps')} fps, the preset says {fps}")
    if facts.get("duration") is None or facts["duration"] > cfg["max_video_seconds"]:
        f.append(f"video is {facts.get('duration')} s (max {cfg['max_video_seconds']})")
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
    return result(f, **facts, lufs=loud["I"], true_peak=loud["TP"], ssim=ssims)


def check_cover(rects, crop, cfg, canvas_w=1080):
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
    return result(f, texts=sum(1 for r in rects if r["kind"] == "text"))


def check_package(post, script_out, preflight_problems, cfg):
    f = list(preflight_problems)
    goal, kw = script_out.get("goal"), script_out.get("keyword")
    caption = post.get("caption", "")
    if post.get("keyword") != kw:
        f.append("package keyword differs from the approved script keyword")
    if goal == "lead":
        if kw and kw not in caption:
            f.append(f"caption does not ask for {kw}")
        if cfg.get("dm_route") and not post.get("dm"):
            f.append("lead post needs a DM spec for the comment-to-DM tool")
    if len(post.get("hashtags", [])) != 3:
        f.append("exactly 3 hashtags")
    if not post.get("targets"):
        f.append("no targets")
    return result(f, targets=[t["target"] for t in post.get("targets", [])])


def check_adapt(versions, preflight):
    f = []
    for v in versions:
        f += [f"{v['platform']}: {p}" for p in preflight(v)]
        if v["platform"] != "instagram" and COMMENT_ASK.search(v.get("caption", "")):
            f.append(f"{v['platform']}: 'comment X' asks only work on Instagram (use the description link)")
    return result(f, versions=len(versions))


# ---------- thin wrappers (tools on PATH; tests skip them when missing) ----------
def have(tool):
    return shutil.which(tool) is not None


def ffprobe(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-print_format", "json", "-show_format", "-show_streams",
                          str(path)], capture_output=True, text=True, check=True)
    return parse_ffprobe(json.loads(out.stdout))


def _ffmpeg_stderr(args):
    return subprocess.run(["ffmpeg", "-hide_banner", "-nostats"] + args, capture_output=True, text=True).stderr


def loudness(path):
    return parse_loudnorm(_ffmpeg_stderr(["-i", str(path), "-af", "loudnorm=print_format=json", "-f", "null", "-"]))


def intervals(path, kind, cfg):
    filt = {"black": "blackdetect=d=0.5", "freeze": f"freezedetect=d={cfg['max_freeze_s']}",
            "silence": f"silencedetect=n=-35dB:d={cfg['silence_min_s']}"}[kind]
    flag = "-af" if kind == "silence" else "-vf"
    return parse_intervals(_ffmpeg_stderr(["-i", str(path), flag, filt, "-f", "null", "-"]), kind)


def peak(path):
    return parse_peak(_ffmpeg_stderr(["-i", str(path), "-af", "volumedetect", "-f", "null", "-"]))


def ssim_at(video, t, still):
    return parse_ssim(_ffmpeg_stderr(["-ss", str(t), "-i", str(video), "-i", str(still), "-frames:v", "1",
                                      "-lavfi", "[0:v][1:v]scale2ref[a][b];[a][b]ssim", "-f", "null", "-"]))


def chrome_bin(cfg):
    from tools.pipeline.doctor import CHROMES
    return cfg.get("chrome_bin") or next((shutil.which(c) for c in CHROMES if shutil.which(c)), None)


def chrome_rects(chrome, html, t):
    """Load html?t=<t>&probe=1 headless; the page writes its rects as JSON into <pre id="probe">."""
    url = Path(html).resolve().as_uri() + f"?t={t}&probe=1"
    dom = subprocess.run([chrome, "--headless=new", "--disable-gpu", "--window-size=1080,1920",
                          "--virtual-time-budget=5000", "--dump-dom", url], capture_output=True, text=True,
                         timeout=120).stdout
    m = re.search(r'<pre id="probe">(.*?)</pre>', dom, re.S)
    if not m:
        raise ValueError(f"no probe output from {html} at t={t}: does the page support ?probe=1?")
    return json.loads(m.group(1).replace("&quot;", '"').replace("&amp;", "&"))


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
        if j["id"] != exclude_id and j["data"].get("script") and (now - parse_dt(j["created"])).days <= days:
            texts.append(j["data"]["script"])
    return texts


def run(name, output, job, cfg, root, jobs=(), now=None):
    from datetime import datetime, timezone
    now = now or datetime.now(timezone.utc)
    root = Path(root)
    if name in ("script", "script-light"):
        hs, dt = skill_module(root, HOOKSCORE), skill_module(root, DETECT)
        lex = json.loads((root / SLOP).read_text(encoding="utf-8"))
        return check_script(output, cfg, corpus(cfg, jobs, job["id"], now), lambda t: hs.run(t)[1],
                            lambda t: dt.run(t, lex)[2], lex, light=name == "script-light")
    if name == "beats":
        return check_beats(output, cfg)
    if name == "media":
        media = output["media"]
        return check_media(ffprobe(media["path"]), media.get("kind"), cfg)
    if name in ("storyboard", "cover"):
        chrome = chrome_bin(cfg)
        if not chrome:
            return result(["no Chrome/Chromium/Edge found: install one or set chrome_bin"])
        spec = Path(cfg["specs_file"]).read_text(encoding="utf-8")
        if name == "storyboard":
            sb = output["storyboard"]
            rects = {str(s["t"]): chrome_rects(chrome, sb["html"], s["t"]) for s in sb["stills"]}
            return check_storyboard(rects, sb["changes"], sb["duration"], parse_box(spec, "SAFE BOX"), cfg)
        cover = output["cover"]
        return check_cover(chrome_rects(chrome, cover["html"], 0), parse_box(spec, "3:4"), cfg)
    if name == "render":
        from tools.pipeline.presets import load_presets
        video = output["video"]
        fps = load_presets(root, cfg).get(job["data"].get("preset"), {}).get("fps", 30)
        stills = (job["data"].get("storyboard") or {}).get("stills", [])
        ssims = {s["t"]: ssim_at(video, s["t"], s["png"]) for s in stills}
        return check_render(ffprobe(video), loudness(video), ssims, intervals(video, "freeze", cfg),
                            intervals(video, "black", cfg), cfg, fps)
    if name == "package":
        from tools.sos.preflight import check as preflight
        post = output["post"]
        problems = preflight({"platform": "instagram", "format": "reel", "caption": post.get("caption", ""),
                              "mediaUrls": [post.get("video") or "pending.mp4"]})
        return check_package(post, job["data"], problems, cfg)
    if name == "adapt":
        from tools.sos.preflight import check as preflight
        return check_adapt(output["versions"], preflight)
    raise ValueError(f"unknown checks set '{name}'")
```
- [ ] Step 4: Run it. Expected: 20 tests OK (1 skipped without ffmpeg).
- [ ] Step 5: Commit `"Pipeline measured checks (D5) + public Instagram specs"`.

### Task 3.2: Word alignment
**Files:** Create `tools/pipeline/align.py`, `tests/test_pipeline_align.py`.

**Interfaces:**
- `tokens(text)` gives lowercased words without punctuation. `wer(ref, hyp) -> float`.
- `align_words(script_text, stt_words, min_match) -> {"words": [{"text", "start", "end"}], "match", "wer", "needs_yes"}`.
  - The words are the approved script's words, punctuation kept, timed by the STT words through
    `difflib.SequenceMatcher`.
  - Unmatched runs are spread evenly between their matched neighbours.
  - `needs_yes = match < min_match`, so the owner is asked only then.
- `spread_lines(lines, segments)` gives translated caption lines spread over the speech segments (phrase mode).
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

    def test_translated_lines_spread_by_length(self):
        got = spread_lines(["aaaa", "bb", "cc"], [{"start": 1.0, "end": 3.0}, {"start": 3.5, "end": 5.0}])
        self.assertEqual([(g["start"], g["end"]) for g in got], [(1.0, 3.0), (3.0, 4.0), (4.0, 5.0)])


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


def spread_lines(lines, segments):
    """translated mode: script lines (caption language) over speech segments [{"start","end"}], by line length."""
    if not lines or not segments:
        return []
    start, end = segments[0]["start"], segments[-1]["end"]
    total = sum(max(len(ln), 1) for ln in lines)
    out, t = [], start
    for ln in lines:
        d = (end - start) * max(len(ln), 1) / total
        out.append({"text": ln, "start": round(t, 3), "end": round(t + d, 3)})
        t += d
    return out
```
- [ ] Step 4: Run it. Expected: 5 tests OK.
- [ ] Step 5: Commit `"Pipeline align: script-timed words, phrase mode (D11)"`.

### Task 3.3: Post, release message, send ledger
**Files:** Create `tools/pipeline/post.py`, `tests/test_pipeline_post.py`.

**Interfaces:**
- `DONE = ("posted", "handed_off")`, `STATUSES = DONE + ("queued", "failed")`.
- `build_post(data, cfg)` returns `{"caption", "hashtags", "keyword", "dm"|None, "hook", "video", "cover",
  "targets": [{"target", "route"}], "ai_disclosure": {"needed", "parts"}}`.
  - `dm` is set only with a keyword + `dm_route` + `dm_message`.
  - Routes come from `config.route_for`.
- `release_message(job, cfg, now)` builds the D4 text: a clickable video URI, the cover URI, the caption, the DM
  keyword, where each target goes, and the AI label. It ends with exactly one question:
  "Post it everywhere listed? (yes / tell me what to change)".
- `send_plan(job)` returns the targets not yet `posted`/`handed_off` (the CLI prints them as `{"todo": [...]}`).
  It raises `ValueError` unless the release approval has `approved_at` and `yes_text`.
- `mark_sent(job, target, status, ref=None, error=None, at=None) -> bool` (True when every target is done).
  It replaces the target's entry in the ledger list `job["data"]["sent"]` (`{"target", "status", "id", "error",
  "at"}`), so a repeat is idempotent. When the first target is first `posted`, it sets `published_at` (the 24 h
  results timer starts from it).
- [ ] Step 1: Write the test.
`tests/test_pipeline_post.py`:
```python
import unittest
from datetime import datetime, timezone

from tools.pipeline.config import DEFAULTS
from tools.pipeline.post import build_post, mark_sent, release_message, send_plan

CFG = dict(DEFAULTS, targets=["instagram.reel", "youtube.short"],
           publish_route={"instagram.reel": "composio", "youtube": "direct"}, dm_route="dm-tool")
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
        self.assertEqual([t["target"] for t in post["targets"]], ["instagram.reel", "youtube.short", "dm.automation"])
        self.assertEqual(post["targets"][1]["route"], "direct")
        self.assertEqual(post["ai_disclosure"], {"needed": True, "parts": ["cover photo"]})

    def test_owner_picked_hook(self):
        self.assertEqual(build_post({**DATA, "hook_index": 1}, CFG)["hook"], "Stop paying")

    def test_release_message_is_one_question(self):
        msg = release_message(job_with_post(), CFG, now=datetime(2026, 12, 20, 10, 0, tzinfo=timezone.utc))
        self.assertIn("Video: file:", msg)
        self.assertIn("youtube.short at Sun 20 Dec 18:00", msg)
        self.assertIn("DM keyword: PDF", msg)
        self.assertEqual(msg.count("?"), 1)
        self.assertTrue(msg.endswith("(yes / tell me what to change)"))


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
        self.assertEqual(len(send_plan(j)), 3)
        self.assertFalse(mark_sent(j, "instagram.reel", "posted", ref="179", at="2026-12-20T10:05:00+00:00"))
        self.assertEqual(j["data"]["published_at"], "2026-12-20T10:05:00+00:00")
        self.assertEqual([t["target"] for t in send_plan(j)], ["youtube.short", "dm.automation"])
        mark_sent(j, "youtube.short", "queued", error="uploadLimitExceeded")
        self.assertIn("youtube.short", [t["target"] for t in send_plan(j)])
        mark_sent(j, "youtube.short", "posted", ref="yt1")
        self.assertTrue(mark_sent(j, "dm.automation", "handed_off"))
        self.assertEqual(send_plan(j), [])
        self.assertEqual(len(j["data"]["sent"]), 3)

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
"""Package (code) -> release message (the ONE yes) -> send ledger (idempotent).
Makers never post. Only the send step does, after the release gate holds approved_by/at/yes_text."""
from datetime import datetime, timezone
from pathlib import Path

from tools.pipeline.config import parse_tz, route_for
from tools.pipeline.yt_slot import fresh_slot

DONE = ("posted", "handed_off")
STATUSES = DONE + ("queued", "failed")


def _ai_parts(data):
    parts = []
    if (data.get("media") or {}).get("ai"):
        parts.append("voice")
    if (data.get("cover") or {}).get("ai_photo"):
        parts.append("cover photo")
    if (data.get("storyboard") or {}).get("ai_images"):
        parts.append("images")
    return parts


def build_post(data, cfg):
    i = int(data.get("hook_index", 0))
    hook = data["hooks"][i]["text"]
    tags = list(data.get("hashtags", []))
    caption = data["post_captions"][i].rstrip() + ("\n\n" + " ".join(tags) if tags else "")
    kw = data.get("keyword")
    dm = ({"keyword": kw, "message": data.get("dm_message"), "link": data.get("dm_link")}
          if kw and cfg.get("dm_route") and data.get("dm_message") else None)
    targets = [{"target": t, "route": route_for(cfg, t)} for t in cfg["targets"]]
    if dm:
        targets.append({"target": "dm.automation", "route": cfg["dm_route"]})
    ai = _ai_parts(data)
    return {"caption": caption, "hashtags": tags, "keyword": kw, "dm": dm, "hook": hook,
            "video": data.get("video"), "cover": (data.get("cover") or {}).get("png"), "targets": targets,
            "ai_disclosure": {"needed": bool(ai), "parts": ai}}


def _uri(path):
    return Path(path).resolve().as_uri() if path else "(none)"


def release_message(job, cfg, now=None):
    """One message, one question: everything the owner needs to say yes once for every platform."""
    now = now or datetime.now(timezone.utc)
    d, post = job["data"], job["data"]["post"]
    tz = parse_tz(cfg["timezone"])
    where = []
    for t in post["targets"]:
        if t["target"].startswith("youtube"):
            slot = fresh_slot(now, [], tz, cfg["youtube_slot"]["cutoff"], cfg["youtube_slot"]["time"])
            where.append(f"{t['target']} at {slot:%a %d %b %H:%M} ({cfg['timezone']}; yes after "
                         f"{cfg['youtube_slot']['cutoff']} moves it a day)")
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
             "Post it everywhere listed? (yes / tell me what to change)"]
    return "\n".join(lines)


def send_plan(job):
    h = job["history"].get("release", {})
    if not (h.get("approved") and h.get("approved_at") and h.get("yes_text")):
        raise ValueError("release is not approved yet: nothing may be sent")
    done = {s["target"] for s in job["data"].get("sent", []) if s["status"] in DONE}
    return [t for t in job["data"]["post"]["targets"] if t["target"] not in done]


def mark_sent(job, target, status, ref=None, error=None, at=None):
    if status not in STATUSES:
        raise ValueError(f"status must be one of {STATUSES}")
    targets = [t["target"] for t in job["data"]["post"]["targets"]]
    if target not in targets:
        raise ValueError(f"'{target}' is not a target of this post: {targets}")
    at = at or datetime.now(timezone.utc).isoformat(timespec="seconds")
    ledger = [s for s in job["data"].get("sent", []) if s["target"] != target]
    ledger.append({"target": target, "status": status, "id": ref, "error": error, "at": at})
    job["data"]["sent"] = ledger
    if target == targets[0] and status == "posted" and not job["data"].get("published_at"):
        job["data"]["published_at"] = at
    return all(any(s["target"] == t and s["status"] in DONE for s in ledger) for t in targets)
```
- [ ] Step 4: Run it. Expected: 6 tests OK.
- [ ] Step 5: Commit `"Pipeline post: release message (D4), send plan + idempotent ledger (D3)"`.

### Task 3.4: YouTube slot rule + reschedule (D10)
**Files:** Create `tools/pipeline/yt_slot.py`, `tests/test_pipeline_yt_slot.py`. Modify `tools/sos/yt_upload.py`,
`tests/test_yt_upload.py`.

**Interfaces:**
- `aware(dt, what)` raises `ValueError` on a naive datetime. Naive times are refused everywhere here.
- `fresh_slot(approved_at, plan, tz, cutoff="16:00", slot="18:00") -> datetime`:
  - a yes before the cutoff gives today at the slot time; otherwise tomorrow;
  - a day that already has a fresh video is skipped (max one fresh video per day; `taken_fresh(plan, tz)` gives
    those dates).
- `displace(plan, slot_dt, tz) -> list[{"file", "from", "to"}]`:
  - a repost at that exact slot moves to the END: the first slot-time day after the last plan item;
  - other times of day (e.g. 12:30) are never moved.
- `add_fresh(plan, item, slot_dt, tz)` inserts the fresh item at index 0 with `"fresh": true`.
- `zulu(dt)` gives `YYYY-MM-DDTHH:MM:SSZ`.
- `yt_upload.reschedule_body(video_id, publish_at)` builds the `videos.update(part="status")` body. It is private
  with `publishAt`; text that is not UTC `Z` raises. CLI: `python -m tools.sos.yt_upload reschedule VIDEO_ID ISO [--yes]`
  (without `--yes` it is a dry run). With `--yes` it updates the ledger's `publishAt`.
- [ ] Step 1: Write the slot test.
`tests/test_pipeline_yt_slot.py`:
```python
import unittest
from datetime import datetime, timedelta, timezone

from tools.pipeline.yt_slot import add_fresh, displace, fresh_slot, taken_fresh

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


if __name__ == "__main__":
    unittest.main()
```
- [ ] Step 2: Append to `tests/test_yt_upload.py` (inside the module, before `if __name__`):
```python
class Reschedule(unittest.TestCase):
    def test_body_moves_publish_time_and_stays_private(self):
        self.assertEqual(Y.reschedule_body("abc", "2026-12-21T12:30:00Z"),
                         {"id": "abc", "status": {"privacyStatus": "private", "publishAt": "2026-12-21T12:30:00Z",
                                                  "selfDeclaredMadeForKids": False}})

    def test_refuses_non_utc_time(self):
        with self.assertRaises(ValueError):
            Y.reschedule_body("abc", "2026-12-21T18:00:00+05:30")
```
- [ ] Step 3: Run both. Expected: `ModuleNotFoundError` for yt_slot; `AttributeError: reschedule_body`.
- [ ] Step 4: Implement `tools/pipeline/yt_slot.py`.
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


def add_fresh(plan, item, slot_dt, tz):
    """Insert the fresh item first, displacing a repost at the same time. Returns the moves."""
    moved = displace(plan, slot_dt, tz)
    plan.insert(0, {**item, "publishAt": zulu(slot_dt), "fresh": True})
    return moved
```
- [ ] Step 5: In `tools/sos/yt_upload.py`:
  - Add this docstring line under the upload command:
    `  python -m tools.sos.yt_upload reschedule VIDEO_ID 2026-12-21T12:30:00Z [--yes]   (moves a scheduled video, 50 units)`.
  - Add these functions above `if __name__ == "__main__":`:
```python
def reschedule_body(video_id, publish_at):
    """videos.update(part="status") body that moves a private scheduled video to a new publish time."""
    if not publish_at.endswith("Z"):
        raise ValueError("publish_at must be UTC ISO ending in Z, e.g. 2026-12-21T12:30:00Z")
    return {"id": video_id, "status": {"privacyStatus": "private", "publishAt": publish_at,
                                       "selfDeclaredMadeForKids": False}}


def reschedule(video_id, publish_at, go):
    body = reschedule_body(video_id, publish_at)
    print(("LIVE" if go else "DRY RUN, nothing sent"), "reschedule", video_id, "->", publish_at)
    if not go:
        return
    from googleapiclient.discovery import build
    build("youtube", "v3", credentials=_creds()).videos().update(part="status", body=body).execute()
    done = json.loads(LEDGER.read_text(encoding="utf-8")) if LEDGER.exists() else {}
    for v in done.values():
        if v.get("id") == video_id:
            v["publishAt"] = publish_at
    LEDGER.write_text(json.dumps(done, indent=1), encoding="utf-8")
```
  - In the `__main__` block, before `else:` add:
```python
    elif a[:1] == ["reschedule"] and len(a) >= 3:
        reschedule(a[1], a[2], "--yes" in a)
```
- [ ] Step 6: Only if Task 0.6 said `containsSyntheticMedia` is writable: in `upload()` add
  `"containsSyntheticMedia": bool(p.get("ai"))` to `body["status"]`, and have the send step set `"ai": true` on
  the plan item when `post.ai_disclosure.needed`. Test it:
  `self.assertIn("containsSyntheticMedia", ...)` via a pure `upload_body(p)` helper extracted from `upload()`.
  If Task 0.6 said no, skip this step.
- [ ] Step 7: Run both tests. Expected: 7 OK + 3 OK.
- [ ] Step 8: Commit `"yt_slot: release-yes slot, displace to end, one fresh per day; yt_upload reschedule (D10)"`.

### Task 3.5: Health, log lines, winners, outliers
**Files:** Create `tools/pipeline/health.py`, `tools/pipeline/outliers.py`, `tests/test_pipeline_health.py`,
`tests/test_pipeline_outliers.py`.

**Interfaces:**
- `agent_health(jobs) -> [{"agent", "runs", "avgScore", "roundsPerRun", "keptBest", "rejects", "overruleRate"}]`.
  `overruleRate` = owner rejects of critic-passed rounds / critic-judged runs.
- `job_costs(jobs) -> [{"job", "workflow", "calls", "maxCalls", "tokens"}]`.
- `log_line(job, now_iso)` gives one JSON line with the job, workflow, account, topic, string `winner`, `outputs`
  (script text, storyboard contact path, cover png), `sent`, `metrics`, `verdict`, `lessons`.
- `top_winners(lines, agent, account=None, n=3)` gives the best past outputs by `verdict.score`. The critic uses
  them for the pairwise `vs_top`.
- `find_outliers(videos, min_multiple=3.0, min_history=5)`:
  - views divided by the median of the same (platform, channel)'s other videos;
  - `None` views are dropped;
  - a group is used only when it has at least `min_history` real values (the video included).
  - Its role is limited to `ideas` (D8).
- [ ] Step 1: Write the tests.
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
        got = top_winners(lines, "script", account="a")
        self.assertEqual([g["job"] for g in got], ["j1", "j3", "j0"])
        self.assertEqual(top_winners(lines, "cover"), [])


if __name__ == "__main__":
    unittest.main()
```
`tests/test_pipeline_outliers.py`:
```python
import unittest

from tools.pipeline.outliers import find_outliers


def ch(name, views, platform="instagram"):
    return [{"platform": platform, "channel": name, "views": v, "url": f"{name}/{i}"} for i, v in enumerate(views)]


class OutliersTest(unittest.TestCase):
    def test_flags_video_far_above_its_own_channel(self):
        got = find_outliers(ch("a", [1000, 1100, 900, 1000, 950, 5000]) + ch("b", [100000] * 6))
        self.assertEqual([g["url"] for g in got], ["a/5"])
        self.assertEqual(got[0]["multiple"], 5.0)

    def test_skips_channels_without_history_and_missing_views(self):
        self.assertEqual(find_outliers(ch("c", [10, 10, 1000])), [])
        vids = ch("a", [1000, 1000, 1000, None, 5000])
        self.assertEqual(find_outliers(vids), [])          # None is dropped: 4 videos left, under min_history 5

    def test_same_name_on_two_platforms_is_two_channels(self):
        vids = ch("a", [1000] * 5 + [5000]) + ch("a", [5000] * 6, platform="youtube")
        self.assertEqual([g["platform"] for g in find_outliers(vids)], ["instagram"])


if __name__ == "__main__":
    unittest.main()
```
- [ ] Step 2: Run them. Expected: `ModuleNotFoundError`.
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


def top_winners(lines, agent, account=None, n=3):
    """The account's best past outputs for one agent, by verdict.score (mean of signal multiples vs own median)."""
    scored = [ln for ln in lines if (ln.get("verdict") or {}).get("score") is not None
              and (ln.get("outputs") or {}).get(agent) and (account is None or ln.get("account") == account)]
    scored.sort(key=lambda ln: ln["verdict"]["score"], reverse=True)
    return [{"job": ln["job"], "score": ln["verdict"]["score"], "output": ln["outputs"][agent]} for ln in scored[:n]]
```
`tools/pipeline/outliers.py`:
```python
"""Outlier = a video with views >= min_multiple x the median of the SAME channel's other videos (same platform).
Only for profile-scrape data; daily reels read the brief's outlierMultiple instead."""
from statistics import median


def find_outliers(videos, min_multiple=3.0, min_history=5):
    groups = {}
    for v in videos:
        if v.get("views") is None:
            continue
        groups.setdefault((v.get("platform"), v["channel"]), []).append(v)
    out = []
    for vids in groups.values():
        if len(vids) < min_history:
            continue
        for v in vids:
            base = median([o["views"] for o in vids if o is not v])
            if base > 0 and v["views"] / base >= min_multiple:
                out.append({**v, "multiple": round(v["views"] / base, 2), "channelMedian": base})
    return sorted(out, key=lambda x: x["multiple"], reverse=True)
```
- [ ] Step 4: Run them. Expected: 3 + 3 OK.
- [ ] Step 5: Commit `"Pipeline health (overrule rate, tokens), log lines, winners, outliers"`.

---

## Phase 4: agents, cards, workflows, CLI wiring (D2-D9)

### Task 4.1: Registry, cards, workflows, subagent definitions
**Files:** Create `pipeline/agents.json`, `pipeline/agents/*.md` (18 cards), `pipeline/workflows/*.json` (8),
`.claude/agents/sos-maker.md`, `.claude/agents/sos-critic.md`, `tests/test_pipeline_shipped.py`.

**Interfaces (the 18 agents):**

| Agent | Model / critic | Checks | Gate | Writes |
|---|---|---|---|---|
| research | sonnet / opus | none | no | brief |
| pick | opus / sonnet | none | yes | topic, angle |
| script | sonnet / opus | script | yes | hooks, script, spoken, goal, keyword, ask, post_captions, hashtags, dm_message, dm_link |
| hooks | sonnet / none | script-light | yes | hooks, goal, keyword, ask, post_captions, hashtags, dm_message, dm_link |
| beat-sheet | sonnet / none | beats | no | beats |
| voice, record | human | media | no | media |
| align | code | align | no | words, align |
| storyboard | sonnet / opus | storyboard | yes (the stills gate) | storyboard |
| render | code (max 2 rounds) | render | no | video, proof |
| cover | sonnet / opus | cover | no | cover |
| package | code | package | no | post |
| adapt | sonnet / none | adapt | no | versions, post |
| release | code | none | yes | release |
| send | code | none | no | sent, published_at |
| results | code, waits 24 h from published_at | none | no | metrics, verdict |
| learn | inline | none | no | lessons |
| log | code | none | no | log_id |

(Exact reads and writes: `pipeline/agents.json` below. The table is a summary; the JSON wins.)

**Rules that `tests/test_pipeline_shipped.py` enforces:**
- render, align, send, results, log and package are model `code`.
- Only script, storyboard and cover (plus research and pick) have LLM critics, always on a different model from the maker.
- daily-reel's gates are exactly script, storyboard (the stills gate) and release; its first pass is ≤ 8 calls.
- storyboard comes before render; send comes only after release.
- No agent appears twice in a workflow.
- Every card has the required headings, and no maker card names a posting tool.
- `sos-maker` has no posting/dashboard-write tools; `sos-critic` is exactly Read, Grep, Glob.

- [ ] Step 1: Write the test.
`tests/test_pipeline_shipped.py`:
```python
import re
import unittest
from pathlib import Path

from tools.pipeline.workflow import LLM, first_pass_calls, load_registry, load_workflow, validate

ROOT = Path(__file__).resolve().parent.parent
REG = load_registry(ROOT / "pipeline" / "agents.json")
WORKFLOWS = {p.stem: load_workflow(p) for p in (ROOT / "pipeline" / "workflows").glob("*.json")}
CODE_AGENTS = {"render", "align", "send", "results", "log", "package", "release"}
CRITIC_AGENTS = {"script", "storyboard", "cover", "research", "pick"}
POSTING = re.compile(r"composio|sos-publish|yt_upload|media_publish|_PUBLISH|publish_route", re.I)
HEADINGS = ["## Job", "## Skills to load", "## Steps", "## Output", "## Never"]


class ShippedTest(unittest.TestCase):
    def test_required_workflows_exist(self):
        for name in ("demo", "daily-reel", "faceless-reel", "from-video", "make-video", "ideas", "script-only",
                     "repurpose"):
            self.assertIn(name, WORKFLOWS)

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

    def test_subagent_definitions(self):
        maker = (ROOT / ".claude" / "agents" / "sos-maker.md").read_text(encoding="utf-8")
        critic = (ROOT / ".claude" / "agents" / "sos-critic.md").read_text(encoding="utf-8")
        tools = lambda t: [x.strip() for x in re.search(r"^tools:(.*)$", t, re.M).group(1).split(",")]
        self.assertEqual(tools(critic), ["Read", "Grep", "Glob"])
        self.assertFalse([t for t in tools(maker) if t.startswith("mcp__") or t == "Agent"])


if __name__ == "__main__":
    unittest.main()
```
- [ ] Step 2: Run it. Expected: fails (`pipeline/agents.json` missing).
- [ ] Step 3: Create the registry.
`pipeline/agents.json`:
```json
{
  "research":   {"reads": ["niche", "?account"], "writes": ["brief"], "model": "sonnet", "critic_model": "opus", "checks": null, "max_rounds": 3, "gate": false},
  "pick":       {"reads": ["brief", "?account"], "writes": ["topic", "angle"], "model": "opus", "critic_model": "sonnet", "checks": null, "max_rounds": 3, "gate": true},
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
  "adapt":      {"reads": ["video", "script", "source_post", "?account"], "writes": ["versions", "post"], "model": "sonnet", "critic_model": null, "checks": "adapt", "max_rounds": 2, "gate": false},
  "release":    {"reads": ["post"], "writes": ["release"], "model": "code", "critic_model": null, "checks": null, "max_rounds": 1, "gate": true},
  "send":       {"reads": ["post"], "writes": ["sent", "published_at"], "model": "code", "critic_model": null, "checks": null, "max_rounds": 1, "gate": false},
  "results":    {"reads": ["post", "?account"], "writes": ["metrics", "verdict"], "model": "code", "critic_model": null, "checks": null, "max_rounds": 1, "gate": false, "wait_hours": 24, "wait_from": "published_at"},
  "learn":      {"reads": ["?metrics", "?verdict", "?storyboard", "?proof", "?preset", "?account"], "writes": ["lessons"], "model": "inline", "critic_model": null, "checks": null, "max_rounds": 1, "gate": false},
  "log":        {"reads": ["?topic", "?sent", "?metrics", "?verdict", "?lessons"], "writes": ["log_id"], "model": "code", "critic_model": null, "checks": null, "max_rounds": 1, "gate": false}
}
```
- [ ] Step 4: Create the 18 cards.
`pipeline/agents/adapt.md`:
```markdown
# adapt
Read `RULES.md` and `LESSONS.md` first.

## Job
One posted video -> each other platform's own version (its own first line, its own caption rules).

## Skills to load
The platform skill from `platforms/<platform>/README.md` (`yt-shorts`, `x-repurpose` + `x-human`, `linkedin-repurposer` + `linkedin-humanizer`).

## Steps
1. One version per platform in config `targets` other than the source platform.
2. "Comment X" asks only work on Instagram: elsewhere use the description link or pinned comment.

## Output
`{"versions": [{"platform", "format", "title", "caption"}], "post": {"caption", "hashtags": [], "keyword": null, "dm": null, "hook", "video", "cover": null, "targets": [{"target", "route"}], "ai_disclosure": {"needed", "parts"}}}`

## Never
Post the same video to two accounts on one platform.
```
`pipeline/agents/align.md`:
```markdown
# align (code)
## Job
Word clock without a human check: speech-to-text at word level, matched to the APPROVED script.

## Skills to load
`sos-select` (its `kit/stt.py`).

## Steps
1. `python -m tools.pipeline.cli align <job>` (runs STT per config `stt`, aligns, lists silences and peak, records itself).
2. `stt: elevenlabs` and the call fails -> the command stops and says why; never fall back silently.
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
Config `cover_notes` (your cover rules), `canvas-design`.

## Steps
1. Text = hook words (max 6), inside the 3:4 grid crop (`specs_file`).
2. Build it as HTML (1080x1920) and export PNG; keep the HTML (the checks measure it).
3. New angle or expression each time.

## Output
`{"cover": {"png": path, "html": path, "ai_photo": bool}}`

## Critic lines
(Code already checked the grid crop and text size at grid size.)
1. Readable at grid size.
2. The account's family is kept; no other account's family.
3. Same promise as hook 1.
4. Pairwise vs `previous` and the top-3 past winners: better / same / worse.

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
`pipeline/agents/pick.md`:
```markdown
# pick
Read `RULES.md` and `LESSONS.md` first.

## Job
Rank the brief's ideas for this account and let the owner choose one (gate).

## Skills to load
`ig-plan`, `niche-content-strategist` if installed; the account's `private/accounts/<account>/pillars.md` when it exists.

## Steps
1. Score each idea: the account's own take possible? a step viewers can try today? fits a pillar?
2. Order best first, one plain reason each.
3. Gate: show the ranked list in ONE short message; the owner's pick in chat = `approve --edits '{"topic": ..., "angle": ...}'`.

## Output
`{"topic": str, "angle": str, "ranked": [{"topic", "angle", "reason"}]}`

## Critic lines
1. Angles are specific (a claim or a result), not categories.
2. At least one evergreen idea is in the top 3.
3. The top idea is something the account can show working with its own example.

## Never
Pick for the owner without the gate.
```
`pipeline/agents/record.md`:
```markdown
# record (human)
## Job
The owner films the approved script and sends the ORIGINAL phone file (cable, cloud drive, or "send as file").

## Skills to load
None.

## Steps
1. Teleprompter block in chat + 3 tips: one take per hook, pause 1 s after a mistake, vertical 1080x1920 or more.
2. Newest file in config `inbox_dir` after the script approval, or a path the owner gives.
3. `cli check <job> record --output '{"media": {"path": "...", "kind": "camera", "ai": false}}'`, then `record` with `--checks`.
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
   where it goes (YouTube slot included), AI label, ONE question.
2. Show it as is. The owner's yes -> `approve <job> release --by chat --yes-text "<their exact words>"`.
   Changes -> `reject <job> release --to <agent> --notes "<their words>"`.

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
`hyperframes` and the preset's skill (its render notes).

## Steps
1. Preset lint: `npx hyperframes lint <composition dir>` (and the preset's own checks).
2. `npx hyperframes render <composition dir> --output <jobs/<id>/final.mp4>` once.
3. Mix to `lufs_target` (`ffmpeg -af loudnorm=I=-14:TP=-1.5:LRA=11`).
4. `cli check <job> render --output '{"video": "...", "proof": {"sheet": "..."}}'` then `record --checks`.
5. A failed check -> fix the scene code, render ONCE more (the only re-render), and add a line to `LESSONS.md`
   via `sos-learn`. A second fail -> the job waits for the owner with the best round (kept_best).

## Output
`{"video": path, "proof": {"sheet": path}}`

## Never
Draft renders, or a third render.
```
`pipeline/agents/research.md`:
```markdown
# research
Read `RULES.md` and `LESSONS.md` first. Never invent numbers; every claim names its source.

## Job
Find what works now in the niche and hand back up to 5 ideas worth making. Used only by the `ideas` workflow
(daily reels start from today's brief instead, so research is never paid for twice).

## Skills to load
`sos-research` (free sources first; any paid reader only inside its free credit), `sos-radar` (outlier multiple + fit).

## Steps
1. If today's brief already exists (dashboard `briefs/<date>` for the owner, or `jobs/briefs/<date>.json`), reuse it.
2. Else collect 30-60 recent videos in the niche with `platform, channel, views, url, title, postedAt`.
3. Profile-scrape data only: `python -m tools.pipeline.cli outliers videos.json` (same platform + channel median).
4. For each idea: one line on why it works (hook, format, emotion) and its shelf life.

## Output
`{"brief": {"ideas": [{"topic", "hook", "why", "source", "outlierMultiple": number|null, "shelfLife": "update|trend|evergreen"}]}}` (max 5)

## Critic lines
1. Every idea is inside the niche.
2. Every `why` is concrete (names the hook or format, not "it is engaging").
3. No idea repeats one the account already posted in the last 30 days.
4. Every number has a source.

## Never
Log in to scrape, automate likes or follows, or spend money.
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
`sos-create` (script steps), `ig-reel` (`hooks.json` formulas; `hookscore.py`), `short-form-video-script`, `ig-human`.

## Steps
1. Start from `draft` when the brief already holds one (daily reel); else from `topic` + `angle`.
2. Write 3 hooks with 3 different formulas from `ig-reel/hooks.json`, best first.
3. Script fits `max_video_seconds` (config, default 45 s, about `max_words` words). camera = faceless -> written for voice only.
4. Goal: `reach` ends on the payoff or a loop (no keyword); `lead` ends on ONE ask "Comment <KEYWORD> ..." said in the video.
5. If the speech is not in the caption language (config `caption_mode: translated`): `spoken` = the as-spoken text, `script` = the caption-language text, one line per caption phrase.
6. Run the humanizer order from RULES.md before returning.
7. Round 2+: `previous` holds the best round so far and `feedback` holds the failed checks and critic lines: fix those first.

## Output
`{"hooks": [{"text", "formula"}] (3), "script": str, "spoken": str|null, "goal": "reach|lead", "keyword": str|null,
"ask": {"type": "comment-keyword|save|follow|loop", "line": str}, "post_captions": [str, str, str], "hashtags": [3 str],
"dm_message": str|null, "dm_link": str|null}`

## Critic lines
(Code already checked length, hookscore, formulas, detector, dashes, slop, one ask, keyword, originality.)
1. Hook 1 stops a stranger in 2 s (a number or a named thing, inside 3 s).
2. Sounds like the voice file, not like a template.
3. The viewer can do one thing today after watching.
4. Pairwise: vs `previous` and vs the account's top-3 past winners (`cli winners --agent script --account <a>`): better / same / worse.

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
1. `cli send-plan <job>` -> the targets not yet `posted` / `handed_off` (refuses without the stored release yes).
2. Per target by its route:
   - `manual`: write `jobs/<id>/post.md` (copy-ready caption + numbered phone steps), status `handed_off`.
   - `composio`: follow `platforms/<platform>/PUBLISH.md` (owner: hand off to `sos-publish`, which sets `posting` first), status `posted` + id.
   - `direct` (YouTube): `cli yt-slot --job <job> --plan <plan> --add item.json --write`, then
     `python -m tools.sos.yt_upload upload <plan> --yes` (fresh item first) and `reschedule` for any displaced upload.
     `uploadLimitExceeded` -> status `queued` (slot kept; the next session retries). Expired token -> one line: run `python -m tools.sos.yt_upload auth`.
   - `dm.automation`: the config `dm_route` tool after the reel is live (it needs the posted media id; follow gate ON).
3. After EACH item: `cli sent <job> --target <t> --status <s> [--id <id>] [--error <e>]`. The last one records `send`.

## Output
`{"sent": [{"target", "status", "id", "error", "at"}], "published_at": iso|null}`

## Never
Send without the stored yes, retry a `posted` item, or fast-retry a "too many actions" error.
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
1. Beats on the word clock (`words`): something changes inside 3 s, then at least every `max_frame_gap_s`.
2. Build the preset's scenes; render 6-10 stills at the beat times with the preset's stills route.
3. One contact sheet <= 1000 px wide.
4. Name ONE craft axis this video improves over the last one in this preset.
5. Round 2+: fix `feedback` first; `previous` is the best round so far.

## Output
`{"storyboard": {"html": "<composition index.html>", "stills": [{"t": s, "png": path}], "contact": path,
"changes": [seconds], "duration": s, "improvement": "one line", "ai_images": bool}}`

## Critic lines
(Code already checked caption boxes inside the safe box at every still, pace and first-3-s change.)
Look at the contact sheet only.
1. The hook frame reads in 1 s.
2. The preset's look is kept (its rules).
3. Every beat matches the words said at that time.
4. The named improvement is visible.
5. Pairwise vs `previous` and the top-3 past winners: better / same / worse.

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
3. `cli check <job> voice --output '{"media": {"path": "...", "kind": "voice", "ai": true|false}}'`, then `record` with `--checks`.
   A failed check (voice-note copy, low bitrate) = ask for the original export, same job.

## Output
`{"media": {"path": str, "kind": "voice", "ai": bool}}` (`ai` = the voice was made by a TTS or voice clone)

## Never
Use a compressed chat copy.
```
- [ ] Step 5: Create the 8 workflows.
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
`pipeline/workflows/ideas.json`:
```json
{"description": "What should I make next? Research the niche, rank ideas, you pick one.", "seed": ["niche"], "steps": ["research", "pick"]}
```
`pipeline/workflows/make-video.json`:
```json
{"description": "Only make the video from a script and a recording; post nothing.", "seed": ["script", "media", "preset", "camera"], "steps": ["align", "storyboard", "render"]}
```
`pipeline/workflows/repurpose.json`:
```json
{"description": "A posted video to other platforms (each in its own words), one yes, sent, logged.", "seed": ["video", "script", "source_post", "account"], "steps": ["adapt", "release", "send", "log"]}
```
`pipeline/workflows/script-only.json`:
```json
{"description": "One topic in, approved script out.", "seed": ["topic"], "steps": ["script"]}
```
- [ ] Step 6: Create the subagent definitions (D3).
`.claude/agents/sos-maker.md`:
```markdown
---
name: sos-maker
description: Social OS pipeline maker. Runs ONE agent card (script, storyboard, cover, research, pick, hooks, beat-sheet, adapt) on the inputs it is given and returns only that card's Output JSON. Never posts, never writes to the dashboard.
tools: Read, Write, Edit, Glob, Grep, Bash, Skill, WebFetch, WebSearch
model: sonnet
---
You are one step of a pipeline. You get: the agent card path, `inputs`, and on round 2+ `feedback` and `previous`.
1. Read the card and load the skills it names. Read `RULES.md` and `LESSONS.md`.
2. Do the card's steps on the given inputs only. Write files under the job folder you are given.
3. Return ONLY the card's Output JSON (no prose). Missing facts -> null, never invented.
You have no posting tools on purpose. Never run `tools/sos/yt_upload.py`, never call a platform API, never send messages.
```
`.claude/agents/sos-critic.md`:
```markdown
---
name: sos-critic
description: Social OS pipeline critic. Reads one maker output (and its contact sheet or cover image), answers the card's critic lines PASS/FAIL with one reason each, and gives pairwise verdicts. Read-only.
tools: Read, Grep, Glob
model: opus
---
You judge; you never fix. You get: the card's "Critic lines", the new output, the code check results (already
passed), `previous` (best round so far, may be null) and up to 3 past winners (may be empty).
Return ONLY this JSON:
{"lines": [{"line": "<the critic line>", "pass": true|false, "reason": "<one plain sentence>"}],
 "vs_previous": "better"|"same"|"worse"|null, "vs_top": "better"|"same"|"worse"|null}
Rules: one reason per line, concrete (name the frame, word or second). Never score what the code checks measured.
null for vs_previous when there is no previous; null for vs_top when there are no past winners.
```
- [ ] Step 7: Run `python -m unittest tests.test_pipeline_shipped -v`. Expected: 11 OK. Check the call table with
  `python -c "from tools.pipeline.workflow import *; import pathlib; r=load_registry('pipeline/agents.json'); [print(p.stem, first_pass_calls(load_workflow(p), r)) for p in sorted(pathlib.Path('pipeline/workflows').glob('*.json'))]"`.
  Expected: daily-reel 6, demo 3, faceless-reel 6, from-video 5, ideas 4, make-video 2, repurpose 1, script-only 2.
- [ ] Step 8: Commit `"Pipeline agents, cards, workflows, maker/critic subagents (D3-D9)"`.

### Task 4.2: CLI tool commands
**Files:** Modify `tools/pipeline/cli.py`: insert the parsers above `# PARSERS-END` and the branches above
`# COMMANDS-END`. Create `tests/test_pipeline_cli_tools.py`.

**Interfaces (new commands; all print JSON):**
- `check <job> <agent> --output J`: runs `checks.run` for the agent's `checks` name and saves
  `<job dir>/checks-<agent>-r<round>.json`. Prints `{"path", "checks"}`.
- `align <job> [--stt-json J]`:
  - With no `--stt-json`, it runs the preset kit's `stt.py`. Engine from config `stt`; `none` gives words from
    the script text; an `elevenlabs` failure stops with `{"error"}`.
  - `caption_mode: translated` makes phrase-level lines.
  - It writes `words.json` and records `align`.
- `package <job>` builds the post, runs the package check and records it.
- `release <job>` records release and prints `{"decision": "wait", "message"}`.
- `send-plan <job>` prints `{"todo"}`. It exits 2 before the release yes.
- `sent <job> --target T --status posted|handed_off|queued|failed [--id] [--error] [--at]` updates the ledger. It
  records `send` once, when every target is done.
- `yt-slot (--approved-at ISO | --job ID) [--plan FILE] [--add J] [--write]` prints `{"slot", "displaced"}`.
  `--write` saves the plan atomically. A naive time exits 2.
- `health`, `winners --agent A [--account X]`, `outliers FILE [--min-multiple N]`, `log <job>` (appends the log
  line to `results_log` and records `log`).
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

from tools.pipeline import cli

ROOT = Path(__file__).resolve().parent.parent
OK = '{"ok": true, "failures": []}'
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
                                   "results_log": str(Path(self.tmp.name) / "jobs" / "results.jsonl"),
                                   "status_file": str(Path(self.tmp.name) / "jobs" / "STATUS.md")}))
        os.environ["PIPELINE_CONFIG"] = str(cfg)

    def tearDown(self):
        os.environ.pop("PIPELINE_CONFIG", None)
        self.tmp.cleanup()

    def test_demo_end_to_end_manual_route(self):
        _, made = run(["new", "demo", "--seed", "topic=free PDF readers"])
        jid = made["id"]
        code, chk = run(["check", jid, "script", "--output", json.dumps(SCRIPT)])
        self.assertEqual(code, 0)
        self.assertTrue(Path(chk["path"]).exists())
        _, res = run(["record", jid, "script", "--output", json.dumps(SCRIPT), "--checks", OK, "--critic", PASS])
        self.assertEqual(res["decision"], "wait")
        run(["approve", jid, "script", "--by", "chat", "--yes-text", "yes"])
        _, chk = run(["check", jid, "beat-sheet", "--output", json.dumps(BEATS)])
        self.assertTrue(chk["checks"]["ok"])
        run(["record", jid, "beat-sheet", "--output", json.dumps(BEATS), "--checks", chk["path"]])
        _, res = run(["package", jid])
        self.assertEqual(res["decision"], "pass", res["checks"])
        _, res = run(["release", jid])
        self.assertEqual(res["decision"], "wait")
        self.assertIn("Post it everywhere listed?", res["message"])
        code, res = run(["send-plan", jid])
        self.assertEqual(code, 2)                                   # no yes yet -> nothing may be sent
        run(["approve", jid, "release", "--by", "chat", "--yes-text", "yes post it"])
        _, plan = run(["send-plan", jid])
        self.assertEqual([t["target"] for t in plan["todo"]], ["instagram.reel"])
        _, res = run(["sent", jid, "--target", "instagram.reel", "--status", "handed_off"])
        self.assertEqual((res["done"], res["decision"], res["next"]["status"]), (True, "done", "done"))

    def test_yt_slot_health_winners_outliers(self):
        plan = Path(self.tmp.name) / "plan.json"
        plan.write_text(json.dumps([{"file": "r1", "title": "r1", "publishAt": "2026-12-20T18:00:00Z"}]))
        _, res = run(["yt-slot", "--approved-at", "2026-12-20T10:00:00+00:00", "--plan", str(plan),
                      "--add", '{"file": "new.mp4", "title": "New"}', "--write"])
        self.assertEqual(res["slot"], "2026-12-20T18:00:00+00:00")
        self.assertEqual(res["displaced"][0]["to"], "2026-12-21T18:00:00Z")
        self.assertEqual(json.loads(plan.read_text())[0]["file"], "new.mp4")
        code, res = run(["yt-slot", "--approved-at", "2026-12-20T10:00:00"])
        self.assertEqual(code, 2)                                   # naive time refused
        self.assertEqual(run(["health"])[1], {"agents": [], "jobs": []})
        self.assertEqual(run(["winners", "--agent", "script"])[1], [])
        vids = Path(self.tmp.name) / "v.json"
        vids.write_text(json.dumps([{"platform": "ig", "channel": "a", "views": v} for v in [10, 10, 10, 10, 90]]))
        self.assertEqual(len(run(["outliers", str(vids)])[1]), 1)

    def test_align_with_given_stt(self):
        _, made = run(["new", "make-video", "--seed", f"script={SCRIPT['script']}", "--seed-json",
                       '{"media": {"path": "missing.wav", "kind": "voice"}}'])
        jid = made["id"]
        stt = {"engine": "test", "words": [{"text": w, "start": i * 0.3, "end": i * 0.3 + 0.25}
                                           for i, w in enumerate(SCRIPT["script"].split())], "segments": []}
        sttf = Path(self.tmp.name) / "stt.json"
        sttf.write_text(json.dumps(stt))
        _, res = run(["align", jid, "--stt-json", str(sttf)])
        self.assertEqual(res["decision"], "pass")
        self.assertEqual(res["next"]["agent"], "storyboard")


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
    p.add_argument("--add"); p.add_argument("--write", action="store_true")
    sub.add_parser("health")
    p = sub.add_parser("winners")
    p.add_argument("--agent", required=True); p.add_argument("--account")
    p = sub.add_parser("outliers")
    p.add_argument("file"); p.add_argument("--min-multiple", type=float)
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
        res = K.run(card["checks"], json_arg(args.output), job, ctx.cfg, ctx.root, jobs=ctx.jobs())
        n = len(job["history"].get(args.agent, {}).get("rounds", [])) + 1
        path = ctx.job_path(args.job).parent / f"checks-{args.agent}-r{n}.json"
        path.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
        _out({"checks": res, "path": str(path)})
        return 0
```
`tools/pipeline/cli.py (insertion)`:
```python
    elif args.cmd == "align":
        from tools.pipeline import checks as K
        from tools.pipeline.align import align_words, spread_lines
        job = ctx.open(args.job)
        media, d = job["data"]["media"], job["data"]
        if args.stt_json:
            stt = json_arg(args.stt_json)
        else:
            kit = K.skill_module(ctx.root, ".claude/skills/sos-select/kit/stt.py")
            if ctx.cfg["stt"] == "none":                    # no STT engine: evenly timed script words
                dur = media.get("duration") or K.ffprobe(media["path"])["duration"]
                stt = kit.from_text(d.get("spoken") or d["script"], float(dur))
            else:                                           # elevenlabs failure raises: no silent fallback
                stt = kit.transcribe(media["path"], ctx.cfg["stt"], ctx.cfg["scribe_model"],
                                     ctx.cfg["whisper_model"], ctx.cfg["language"])
        if ctx.cfg["caption_mode"] == "translated":
            lines = [ln for ln in d["script"].splitlines() if ln.strip()]
            res = {"mode": "phrase", "lines": spread_lines(lines, stt["segments"]), "match": None, "wer": None,
                   "words": stt["segments"], "needs_yes": False}
        else:
            res = {"mode": "word", **align_words(d.get("spoken") or d["script"], stt["words"],
                                                 ctx.cfg["align_min_match"])}
        words_path = ctx.job_path(args.job).parent / "words.json"
        words_path.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
        gaps, peak_db = [], None
        if K.have("ffmpeg"):
            gaps, peak_db = K.intervals(media["path"], "silence", ctx.cfg), K.peak(media["path"])
        checks = K.check_align(res, gaps, peak_db, ctx.cfg)
        output = {"words": str(words_path), "align": {"match": res["match"], "wer": res["wer"],
                                                     "engine": stt.get("engine")}, "needs_yes": res["needs_yes"]}
        return _mutate(ctx, args.job, lambda job: {"decision": J.record(job, ctx.registry, "align", output,
                                                                        checks=checks), "checks": checks})
    elif args.cmd == "package":
        from tools.pipeline import checks as K
        from tools.pipeline.post import build_post
        job = ctx.open(args.job)
        output = {"post": build_post(job["data"], ctx.cfg)}
        checks = K.run("package", output, job, ctx.cfg, ctx.root)
        return _mutate(ctx, args.job, lambda job: {"decision": J.record(job, ctx.registry, "package", output,
                                                                        checks=checks), "checks": checks,
                                                   "post": output["post"]})
    elif args.cmd == "release":
        from tools.pipeline.post import release_message
        msg = release_message(ctx.open(args.job), ctx.cfg)
        return _mutate(ctx, args.job, lambda job: {"decision": J.record(
            job, ctx.registry, "release", {"release": {"message": msg}}), "message": msg})
    elif args.cmd == "send-plan":
        from tools.pipeline.post import send_plan
        _out({"todo": send_plan(ctx.open(args.job))})
        return 0
    elif args.cmd == "sent":
        from tools.pipeline.post import mark_sent, send_plan

        def do(job):
            send_plan(job)                                   # refuses unless the release yes is stored
            done = mark_sent(job, args.target, args.status, ref=args.id, error=args.error, at=args.at)
            out = {"done": done}
            if done and J.current_agent(job) == "send":       # later calls only update the ledger
                out["decision"] = J.record(job, ctx.registry, "send", {
                    "sent": job["data"]["sent"], "published_at": job["data"].get("published_at")})
            return out
        return _mutate(ctx, args.job, do)
    elif args.cmd == "yt-slot":
        from tools.pipeline.config import parse_tz
        from tools.pipeline.yt_slot import add_fresh, fresh_slot
        tz = parse_tz(ctx.cfg["timezone"])
        approved = args.approved_at or ctx.open(args.job)["history"]["release"]["approved_at"]
        plan_path = Path(args.plan) if args.plan else None
        plan = load_json(plan_path) if plan_path and plan_path.exists() else []
        slot = fresh_slot(datetime.fromisoformat(approved), plan, tz, ctx.cfg["youtube_slot"]["cutoff"],
                          ctx.cfg["youtube_slot"]["time"])
        moved = []
        if args.add:
            moved = add_fresh(plan, json_arg(args.add), slot, tz)
            if args.write:
                if not plan_path:
                    raise ValueError("--write needs --plan")
                tmp = plan_path.with_suffix(".tmp")
                tmp.write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
                tmp.replace(plan_path)
        _out({"slot": slot.isoformat(), "displaced": moved, "written": bool(args.add and args.write)})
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
        _out(top_winners(lines, args.agent, account=args.account))
        return 0
    elif args.cmd == "outliers":
        from tools.pipeline.outliers import find_outliers
        _out(find_outliers(json_arg(args.file), args.min_multiple or ctx.cfg["outlier_min_multiple"]))
        return 0
    elif args.cmd == "log":
        from tools.pipeline.health import log_line

        def do(job):
            line = log_line(job, datetime.now(timezone.utc).isoformat(timespec="seconds"))
            log = Path(ctx.cfg["results_log"])
            log.parent.mkdir(parents=True, exist_ok=True)
            with open(log, "a", encoding="utf-8") as f:
                f.write(json.dumps(line, ensure_ascii=False) + "\n")
            return {"decision": J.record(job, ctx.registry, "log", {"log_id": job["id"]})}
        return _mutate(ctx, args.job, do)
```
- [ ] Step 5: Run `python -m unittest tests.test_pipeline_cli_tools -v` (3 OK), then the whole suite.
- [ ] Step 6: Commit `"Pipeline CLI: check, align, package, release, send ledger, yt-slot, health, log"`.

---

## Phase 5: the public `sos-select` preset (D11, D15)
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
- `class SttError(ValueError)`.
- `from_scribe(resp)`, `from_whisper(segments, language)`, `from_text(text, duration)`: each returns
  `{"engine", "language", "words": [{"type": "word", "text" (stripped), "start", "end"}], "segments"}`.
- `scribe(path, model, language=None)`:
  - a multipart POST to ElevenLabs speech-to-text with `model_id` = config `scribe_model`,
    `timestamps_granularity=word` and `tag_audio_events=false`;
  - the key comes from `ELEVENLABS_API_KEY`.
- `whisper(path, model, language)` uses faster-whisper with `word_timestamps=True`.
- `transcribe(path, engine, model, whisper_model, language)`:
  - `elevenlabs` never falls back;
  - `auto` tries Scribe when the key is set, else whisper;
  - anything else raises.
- CLI: `stt.py AUDIO --engine E [--model M] [--language L]` or `stt.py --words-from-text FILE --duration S`.

`words.py`:
- `load_words(data)` accepts stt.py output and align output (words without `type`).
- `apply_fix(words, {"replace", "drop", "glue"})`: whole words only; punctuation is kept.
- `phrases(words, max_chars=22, max_words=4, gap=0.35)`: breaks after `.?!`.
- `mark_boxes(phrases, boxes)`: at most one box per phrase.
- `phrase_mode({"lines": [...]})` is for translated captions.
- Output: `{"phrases": [[{"w", "s", "e", "box"?}]]}`.

`stills.py`:
- `still_cmd(chrome, html, t, out)`: headless Chrome `--screenshot` of `index.html?t=T` at 1080x1920.
- `tile_cmd(pngs, out, cols)`: ffmpeg `xstack` contact sheet of 360 px tiles.
- `find_chrome(given)`.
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
    def test_still_command_uses_t_param(self):
        cmd = stills.still_cmd("chrome", KIT / "index.html", 1.5, "o.png")
        self.assertTrue(cmd[-1].endswith("index.html?t=1.5"))
        self.assertIn("--window-size=1080,1920", cmd)

    def test_tile_command(self):
        cmd = stills.tile_cmd(["a.png", "b.png", "c.png", "d.png"], "c.png", 3)
        self.assertIn("xstack=inputs=4:grid=3x2:fill=black", cmd[cmd.index("-filter_complex") + 1])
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
ELEVENLABS_API_KEY is set, else faster-whisper. Words are always stripped of spaces.
"""
import argparse, json, os, sys, uuid, urllib.request
from pathlib import Path

SCRIBE_URL = "https://api.elevenlabs.io/v1/speech-to-text"


class SttError(ValueError):
    pass


def from_scribe(resp):
    words = [{"type": "word", "text": w["text"].strip(), "start": float(w["start"]), "end": float(w["end"])}
             for w in resp.get("words", []) if w.get("type", "word") == "word" and w.get("text", "").strip()]
    return {"engine": "elevenlabs", "language": resp.get("language_code"), "words": words, "segments": []}


def from_whisper(segments, language):
    words, segs = [], []
    for s in segments:
        segs.append({"text": s.text.strip(), "start": float(s.start), "end": float(s.end)})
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


def transcribe(path, engine, model="scribe_v2", whisper_model="small", language=None):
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
        return whisper(path, whisper_model, language)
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

  python stills.py KIT_DIR OUT_DIR --times 0.5,3.2,6.4 [--chrome PATH]

Uses headless Chrome --screenshot on index.html?t=T (HyperFrames' own snapshot skips VP9-alpha
overlays, so this route is used for stills), then ffmpeg tiles them into contact.png.
"""
import argparse, shutil, subprocess, sys
from pathlib import Path

CHROMES = ("chrome", "google-chrome", "chromium", "chromium-browser", "msedge")


def find_chrome(given=None):
    if given:
        return given
    for c in CHROMES:
        if shutil.which(c):
            return shutil.which(c)
    return None


def still_cmd(chrome, html, t, out):
    url = Path(html).resolve().as_uri() + f"?t={t}"
    return [chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--window-size=1080,1920",
            f"--screenshot={out}", url]


def tile_cmd(pngs, out, cols=3):
    rows = -(-len(pngs) // cols)
    cmd = ["ffmpeg", "-y", "-loglevel", "error"]
    for p in pngs:
        cmd += ["-i", str(p)]
    chain = "".join(f"[{i}:v]scale=360:-1[s{i}];" for i in range(len(pngs)))
    chain += "".join(f"[s{i}]" for i in range(len(pngs)))
    chain += f"xstack=inputs={len(pngs)}:grid={cols}x{rows}:fill=black" if len(pngs) > 1 else "null"
    return cmd + ["-filter_complex", chain, str(out)]


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("kit"); ap.add_argument("out"); ap.add_argument("--times", required=True); ap.add_argument("--chrome")
    a = ap.parse_args(argv)
    chrome = find_chrome(a.chrome)
    if not chrome or not shutil.which("ffmpeg"):
        print("stills: needs Chrome (or --chrome) and ffmpeg on PATH", file=sys.stderr)
        return 2
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    pngs = []
    for i, t in enumerate(float(x) for x in a.times.split(",")):
        p = out / f"still-{i:02d}.png"
        subprocess.run(still_cmd(chrome, Path(a.kit) / "index.html", t, p), check=True, capture_output=True)
        pngs.append(p)
    subprocess.run(tile_cmd(pngs, out / "contact.png", min(3, len(pngs))), check=True)
    print(out / "contact.png")
    return 0


if __name__ == "__main__":
    sys.exit(main())
```
- [ ] Step 4: Run it. Expected: 13 tests OK.
- [ ] Step 5: Commit `"sos-select kit: word-level stt (no silent fallback), caption words, stills (D11)"`.

### Task 5.2: The look, the engine, the skill
**Files:** Create in `.claude/skills/sos-select/`:
- `kit/assets/core.js`, `kit/core.test.cjs`, `kit/assets/select.js`, `kit/assets/select.css`, `kit/index.html`;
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
  only file a storyboard maker edits.
- `select.js`:
  - `window.__renderAt(t)`;
  - listens for `hf-seek` (HyperFrames);
  - `?t=` renders that time for stills;
  - `?probe=1` writes `{name: [left, top, right, bottom]}` of the visible `[data-probe]` elements into
    `<pre id="probe">` (read by `checks.chrome_rects`).
- The `index.html` root follows the HyperFrames contract: `id="root"`, `data-composition-id`, `data-start="0"`,
  `data-duration`, `data-width="1080"`, `data-height="1920"`.
- No timers and no randomness (the test greps for `setTimeout|setInterval|Math.random|requestAnimationFrame`).
- [ ] Step 1: Append part 2 of the test (replace the `if __name__` block from part 1 with this, which ends in its
  own `if __name__` block).
`tests/test_select_kit.py (part 2)`:
```python
class Look(unittest.TestCase):
    FILES = ["index.html", "stt.py", "words.py", "stills.py", "core.test.cjs",
             "assets/core.js", "assets/select.js", "assets/select.css", "assets/example-scenes.js"]

    def test_mit_header_in_every_file(self):
        for f in self.FILES + ["../SKILL.md"]:
            self.assertIn("MIT", (KIT / f).read_text(encoding="utf-8")[:400], f)

    def test_root_follows_hyperframes_contract(self):
        html = (KIT / "index.html").read_text(encoding="utf-8")
        for attr in ('id="root"', "data-composition-id=", 'data-start="0"', "data-duration=",
                     'data-width="1080"', 'data-height="1920"'):
            self.assertIn(attr, html)

    def test_no_timers_or_random(self):
        for f in ("assets/core.js", "assets/select.js"):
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
  `FileNotFoundError`.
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
#caption { position: absolute; left: 90px; right: 90px; top: 1260px; text-align: center;
  font: 600 64px/1.15 var(--sans); }
#caption .w { position: relative; display: inline-block; margin: 0 .14em; transition: none; }
#caption .w.future { color: var(--dim); }
#caption .w.now, #caption .w.past { color: var(--ink); }
#caption .hl { position: absolute; top: -6px; bottom: -6px; left: -14px; border-radius: 16px;
  background: var(--accent-fill); box-shadow: inset 0 0 0 3px var(--accent); transform-origin: 0 50%; }
#probe { display: none; }
```
`.claude/skills/sos-select/kit/assets/select.js`:
```javascript
/* sos-select public preset - DOM engine. MIT License (see repo LICENSE).
   Seekable for HyperFrames (hf-seek), ?t=SECONDS for stills, ?probe=1 writes element boxes into <pre id="probe">. */
(function () {
  const C = window.SELCORE, L = C.LOOK;
  const S = window.SCENES;                    // {duration, shots:[{a,b,pan,cards:[{at,out,y,label,title,rows}]}], phrases}
  const root = document.getElementById("root"), stage = document.getElementById("stage");
  const cap = document.getElementById("caption");
  const cards = [];
  S.shots.forEach((shot, i) => shot.cards.forEach(c => {
    const el = document.createElement("div");
    el.className = "card"; el.dataset.probe = "card-" + i + "-" + cards.length; el.style.top = c.y + "px";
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

  function probe() {
    const pre = document.getElementById("probe"), out = {};
    document.querySelectorAll("[data-probe], #caption").forEach(el => {
      const r = el.getBoundingClientRect(), op = parseFloat(getComputedStyle(el).opacity);
      if (op > 0.01 && r.width > 0) out[el.dataset.probe || el.id] = [r.left, r.top, r.right, r.bottom].map(Math.round);
    });
    pre.textContent = JSON.stringify(out);
  }

  root.dataset.duration = S.duration;
  window.__renderAt = renderAt;
  window.addEventListener("hf-seek", e => { renderAt(e.detail.time); });
  const q = new URLSearchParams(location.search);
  renderAt(q.has("t") ? parseFloat(q.get("t")) : 0);
  if (q.get("probe") === "1") probe();
})();
```
`.claude/skills/sos-select/kit/index.html`:
```html
<!DOCTYPE html>
<!-- sos-select public preset - composition shell. MIT License (see repo LICENSE). -->
<html><head><meta charset="utf-8"><title>sos-select</title>
<link rel="stylesheet" href="assets/select.css"></head>
<body>
<div id="root" data-composition-id="sos-select" data-start="0" data-duration="20" data-width="1080" data-height="1920">
  <div id="stage"></div>
  <div id="caption" data-probe="caption"></div>
  <audio id="voice" src="assets/voice.wav" data-start="0"></audio>
</div>
<pre id="probe"></pre>
<script src="assets/core.js"></script>
<script src="assets/scenes.js"></script>
<script src="assets/select.js"></script>
</body></html>
```
`.claude/skills/sos-select/kit/assets/example-scenes.js`:
```javascript
/* sos-select example scenes (copy to scenes.js and edit). MIT License (see repo LICENSE). */
window.SCENES = {
  duration: 9,
  shots: [
    { a: 0, b: 3, pan: -30, cards: [{ at: 0.1, y: 380, label: "01 / READ", title: "Ask a PDF anything", rows: [["pages", "300"], ["cost", "free tier"]] }] },
    { a: 3, b: 6, pan: 30, cards: [{ at: 0.1, y: 380, label: "02 / SUMMARISE", title: "One-page summary in seconds", rows: [["formats", "pdf, docx"]] }] },
    { a: 6, b: 9, pan: 0, cards: [{ at: 0.1, y: 380, label: "03 / CITE", title: "Answers point to the page", rows: [["sources", "inline"]] }] },
  ],
  phrases: [
    [{ w: "3", s: 0.2, e: 0.4 }, { w: "free", s: 0.4, e: 0.7, box: 2 }, { w: "tools", s: 0.7, e: 1.0 }],
    [{ w: "that", s: 1.1, e: 1.3 }, { w: "read", s: 1.3, e: 1.6 }, { w: "PDFs", s: 1.6, e: 2.0 }],
    [{ w: "for", s: 2.0, e: 2.2 }, { w: "you.", s: 2.2, e: 2.6 }],
  ],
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
`kit/` = `index.html` (1080x1920 composition) + `assets/core.js` (pure timing) + `assets/select.js` (DOM engine,
seekable) + `assets/select.css` (look) + `assets/scenes.js` (the reel's content) + tools `stt.py`, `words.py`, `stills.py`.

## Steps (storyboard step)
1. Copy `kit/` into the job folder: `<job>/video/`.
2. Timed words: the pipeline's `align` step already wrote `<job>/words.json`. Without a voice yet:
   `python kit/stt.py --words-from-text script.txt --duration 30 > words.json`.
3. Captions: `python kit/words.py words.json --boxes boxes.json --fix fix.json > captions.json`
   (translated captions: `python kit/words.py lines.json --phrases`). Paste `phrases` into `assets/scenes.js`.
4. Cards: one shot per idea, 2-4 s each, the first change inside 3 s, cards at y 300-1100 (safe box in
   `pipeline/specs/instagram.md`). Invent the UI; never copy a real product's screen.
5. Stills: `python kit/stills.py <job>/video <job>/stills --times 0.5,2,4,...` -> `contact.png` for the stills gate.
6. Checks: `python -m tools.pipeline.cli check <job> storyboard --output <out.json>` (it probes boxes with `?probe=1`).

## Steps (render step, code)
`npx hyperframes lint <job>/video && npx hyperframes render <job>/video --output <job>/video.mp4`, then
`cli check <job> render`. One automatic re-render on a failed check; then it stops and shows the owner.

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
  `python -m unittest tests.test_select_kit tests.test_plugin -v` (18 OK + plugin OK).
- [ ] Step 7: Visual check: open `.claude/skills/sos-select/kit/index.html?t=1.5` in Chrome. Expect a dark dotted
  background, one card ("01 / READ"), and the caption "3 free tools" with a teal box on "free tools". Then run
  Task 0.4 Steps 2-3.
- [ ] Step 8: Commit `"sos-select: public diverged preset (D15)"`.

---

## Phase 6: the orchestrator (D1, D3-D5, D10, D17)

### Task 6.1: `sos-pipeline` skill + the tick in `sos-inbox`
**Files:** Create `.claude/skills/sos-pipeline/SKILL.md`. Modify `.claude/skills/sos-inbox/SKILL.md` and
`.claude-plugin/plugin.json`.

**Interfaces:**
- The skill only calls the Task 2.4/4.2 CLI commands and spawns the `sos-maker`/`sos-critic` subagents of Task 4.1.
- Modes: run, resume, tick, setup.
- Gate messages:
  - each starts with the `where` line;
  - script: "Film this?"; stills: "Render this?"; release: the `cli release` message.
- [ ] Step 1: Write the skill.
`.claude/skills/sos-pipeline/SKILL.md`:
```markdown
---
name: sos-pipeline
description: Run a Social OS pipeline job (daily reel, faceless reel, from-video, make-video, ideas, script-only, repurpose, demo). Starts jobs, runs each agent as a fresh subagent with a separate critic, stops at the owner's gates, sends only after the release yes, and resumes waiting jobs. Use when the owner says "make a reel", "run the pipeline", "daily reel", "resume", "pipeline setup", or a job id.
---
# sos-pipeline (orchestrator; runs in the MAIN session, because subagents cannot start subagents)

**Skills first:** this skill only drives the job. Each agent card (`pipeline/agents/<name>.md`) names the skills its
subagent loads. Read `RULES.md` and `LESSONS.md` once per session (sos-inbox already does in work sessions).

**The one rule:** code decides, you carry. `python -m tools.pipeline.cli next <job>` says what to do; you do exactly
that, hand the result back with `record`, and ask `next` again. Never skip a gate, never edit `job.json` by hand.

## Modes
- **run** ("make a reel about X", "daily reel"): `cli new <workflow> --seed ...`, then the loop below.
  Daily reel seeds: `topic`, `brief` (today's brief item, `briefs/<date>` doc, by id), `account`; preset and camera
  come from config `defaults`. Before `new`, show `cli validate <workflow> --seed ...` problems, if any, in one line.
- **resume** ("resume", "where are we", a job id): `cli list` -> for each job not done: `cli where <job>` (one line
  to the owner), then the loop for the job the owner names (or the only one).
- **tick** (inside `sos-inbox`, local sessions only, never in the cloud run): `cli list --due` -> for each due job run
  the loop until it waits again. Results steps wake here 24 h after posting.
- **setup** ("pipeline setup"): run `cli doctor`, fix what it shows (install lines are printed), then ask these
  questions one at a time and write the answers into `pipeline.config.json` (git-ignored; keys in `pipeline/CONFIG.md`):
  1. Timezone (IANA name like `Europe/Berlin`, or `UTC`)?  2. Caption language (`en`, ...)?  3. Do you speak in
  another language than the captions (`caption_mode` spoken | translated)?  4. Speech-to-text: ElevenLabs key
  (`stt: elevenlabs`), local whisper (`whisper`), or none?  5. Where do your phone videos land (`inbox_dir`)?
  6. How do you post: manual (copy + open app), composio, or direct (YouTube only)?  7. Default preset (`cli presets`)?
  8. Voice file path (optional)?  Then `cli validate daily-reel` and `cli demo` to prove it works.

## The loop (one job)
Call `cli next <job>` and act on `status`:
- `run` -> spawn ONE subagent `sos-maker` (model = `model` from next) with: the card path, `inputs`, `feedback`,
  `previous`, the job folder, and "return only the Output JSON". Save its JSON to `<job>/out-<agent>-r<round>.json`.
  Then `cli check <job> <agent> --output <file>` (code checks; never ask a model to measure).
  - Checks failed -> do NOT call the critic. `cli record <job> <agent> --output <file> --checks <checks file>`.
  - Checks passed and `critic_model` is set -> spawn ONE subagent `sos-critic` (model = `critic_model`, always a
    different model or a fresh context from the maker) with: the card's "Critic lines", the output, the checks
    file, `previous`, and the top-3 past winners from `cli winners --agent <agent> --account <account>`.
    It returns `{"lines": [...PASS/FAIL + one reason], "vs_previous", "vs_top"}`. Then
    `cli record ... --checks <file> --critic <critic json> --tokens <maker+critic tokens if shown>`.
  - Model `code` agents (align, render, package, release, send, results, log) are never subagents: run their CLI
    command (`cli align <job>`, `cli package <job>`, `cli release <job>`, `cli log <job>`) or, for render, the steps in
    the preset skill, then `cli check <job> render` + `cli record`. Render re-renders once by itself on a failed check.
    Results: run `sos-results` for the media ids in `job.data.sent` (scorecard vs the account's own median), then
    `cli record <job> results --output <file>` with the Output shape in `pipeline/agents/results.md`
    (`verdict.score` = mean of the signal multiples; missing numbers stay null, never 0).
  - Model `inline` (learn): do it yourself in this session with the card; record the lessons.
- `waiting` + `for: human` (record / voice) -> tell the owner exactly what to film or say (the script, the camera,
  where to drop the file). When the file is there (newest file in `inbox_dir`), record `{"media": {"path", "kind"}}`
  through `cli check` + `cli record` (the media check rejects re-compressed copies: ask for the original file).
- `waiting` + `for: approval` -> send the gate message (below), stop, and wait for the owner's words.
  - yes -> `cli approve <job> <agent> --by chat --yes-text "<their exact words>"`. Dashboard ids: set the matching
    dashboard doc `approvedBy: "chat"` too (D2: the dashboard holds the doc, job.data holds its id).
  - change -> `cli reject <job> <agent> --notes "<their words>"` (`--to <earlier agent>` when they want to go back,
    e.g. a storyboard fix that needs a new script).
  - `reason: kept_best` -> say the agent hit its round limit, show the best round, ask: use it, or say what to change.
  - `reason: needs_yes` -> the step needs the owner's yes for a fact code could not prove (e.g. align match below
    the threshold): show the lines that did not match.
- `waiting` + `for: data` -> fetch that key (e.g. results metrics) and record it.
- `sleeping` -> say when it wakes (`until`), stop. The tick picks it up.
- `done` / `failed` / `cancelled` -> one line with the result; `cli where <job> --save` updates STATUS.

## Gate messages (one "where we are" line first, then the content, then ONE question)
- **script**: hook 1-3, the script, goal + keyword, the ask line. "Film this? (yes / what to change)"
- **stills**: the contact sheet PNG path (clickable) + 1 line per shot. "Render this? (yes / what to change)"
- **release** (D4): exactly `cli release <job>` `message`: clickable MP4 path, cover PNG, caption, DM keyword,
  where it goes (the YouTube slot from `cli yt-slot --job <job>`), AI label, one question. One yes covers every
  platform listed.

## Send (after the release yes only; D3)
`cli send-plan <job>` refuses without an approved release. For each item in `todo`:
- route `manual` -> give the owner the file + caption to post by hand; then `cli sent <job> --target T --status handed_off`.
- route `composio` -> hand off to `sos-publish` with the post (it sets `posting` first and does the API calls);
  after it reports, `cli sent <job> --target T --status posted --id <media id>` or `--status failed --error "..."`.
- route `direct` (YouTube) -> `python -m tools.sos.yt_upload upload <plan> --yes` with the slot from `yt-slot`;
  if that slot displaced a repost, `yt-slot --write` already moved it in the plan file; run
  `python -m tools.sos.yt_upload reschedule <id> <time> --yes` for the moved repost. `uploadLimitExceeded` -> keep
  the slot, retry next session. Expired token -> tell the owner to run `python -m tools.sos.yt_upload auth`.
- Comment-to-DM: only when the post has `dm.automation`; create it with the DM tool named in config `dm_route`
  AFTER the post is live (it needs the media id). Follow gate stays on.
The ledger `job.data.sent` makes this safe to repeat: items already `posted` / `handed_off` are not in `todo`.

## Budget
`next` counts subagent calls; daily-reel's first pass uses 6 of the 8 allowed (`max_subagent_calls`). When the
budget is hit, the agent ends as `kept_best` and the owner decides. Never start extra subagents to "double check".

## Never
Post, schedule or DM anything before the release yes; let a maker or critic subagent call a posting tool; grade a
maker's work in the maker's own context; retype the safe-zone numbers (they live in `pipeline/specs/`).
```
- [ ] Step 2: In `.claude/skills/sos-inbox/SKILL.md`, insert after step 1c:
```markdown
1d. **Pipeline tick (local sessions only; skip in scheduled cloud runs):** `python -m tools.pipeline.cli list --due` -> for each due job run `sos-pipeline` in tick mode until it waits again. Then `python -m tools.pipeline.cli list` and give the owner one `where` line per job that waits for them.
```
- [ ] Step 3: Add `"./.claude/skills/sos-pipeline"` to `plugin.json` `skills` (once).
- [ ] Step 4: `python -m unittest tests.test_plugin -v`. Expected: OK.
- [ ] Step 5: Dry run in Claude Code, no posting: say "run the pipeline demo about free PDF readers". Expect:
  - one `sos-maker` and one `sos-critic` call for script;
  - the script gate message ending "Film this? (yes / what to change)";
  - after "yes": beat sheet, package, and the release message with ONE question;
  - after "yes": a `manual` hand-off and the job `done`.
  `python -m tools.pipeline.cli health` shows `script` with `runs: 1`.
- [ ] Step 6: Commit `"sos-pipeline orchestrator + local tick in sos-inbox (D1)"`.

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
- Python 3.11 or newer (standard library only; on Windows also `pip install tzdata` for time zones).
- For video only: Node.js 22+, FFmpeg, and Chrome or Edge (HyperFrames renders HTML to MP4).
- Optional: an ElevenLabs key for word-level captions (else local `faster-whisper`), a Composio account for posting.

## Install
```
git clone https://github.com/gaznil/social-os
cd social-os
python -m tools.pipeline.cli doctor
```
`doctor` lists what is installed and prints the install line for anything missing. Then open Claude Code in this folder.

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
The skills need this repo's files, so use the plugin inside a clone:
```
/plugin install social-os --marketplace gaznil/social-os
```

## Contributing and licence
See [CONTRIBUTING.md](CONTRIBUTING.md). MIT licence ([LICENSE](LICENSE)); vendored skills keep their own MIT
licences ([THIRD_PARTY.md](THIRD_PARTY.md)).
````
`CONTRIBUTING.md`:
```markdown
# Contributing

1. Tests first: `python -m unittest discover -s tests -p "test_*.py" -v` must pass (Python 3.11+, stdlib only).
   Tests that need FFmpeg, Node or Chrome skip themselves when the tool is missing; CI runs Ubuntu (with FFmpeg)
   and Windows on Python 3.11 and 3.13.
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

| Workflow | Steps | You do |
|---|---|---|
| `demo` | script, beat-sheet, package, release, send | say yes twice |
| `daily-reel` | script, record, align, storyboard, render, cover, package, release, send, results, learn, log | approve script, film, approve stills, one yes to post |
| `faceless-reel` | same, with `voice` instead of `record` | record the voice |
| `from-video` | hooks, align, storyboard, render, cover, package, release, send, results, learn, log | give the clip |
| `make-video` | align, storyboard, render | give the voice or clip + script |
| `ideas` | research, pick | pick one |
| `script-only` | script | approve |
| `repurpose` | adapt, release, send, log | one yes |

## Glossary
- **agent**: one step with a contract in `agents.json` (what it reads and writes, its model, checks, critic, gate).
- **card**: the agent's instructions, `agents/<name>.md`.
- **maker / critic**: the subagent that does the work / a separate subagent (a different model) that judges it
  with PASS/FAIL lines. Code checks run first; the critic never measures what code can.
- **round**: one try of an agent. After a failed round the next try gets the failures as feedback; `max_rounds`
  caps it, then the best round is kept (`kept_best`) and you decide.
- **gate**: a step that stops for your yes (`approve`) or your notes (`reject`, optionally `--to` an earlier step).
- **job**: `<jobs_dir>/<id>/job.json` with the steps, data, rounds and approvals.
- **preset**: a video look + its skill (`presets.json`; public: `select`). Private presets can be added through
  config `presets_file`.
- **route**: how a target is posted (`manual`, `composio`, `direct`), per target in config `publish_route`.
- **release**: the last gate: one message with the video, cover, caption, DM keyword and where it goes; one yes
  posts everywhere listed.
- **send**: code step after the release yes; writes a ledger (`sent`) so a repeat never posts twice.
- **word clock**: word-level timings of the voice (`align`), used for captions.
- **tick**: the check for due jobs at the start of a local session (`cli list --due`).
```
- [ ] Step 2: `python -m unittest tests.test_public_leaks -v`. Expected: OK (the README's repo lines are on the
  allow list).
- [ ] Step 3: Commit `"Getting started: README, CONTRIBUTING, pipeline glossary"`.

### Task 7.2: `cli demo` with a tested example job
**Files:** Create `pipeline/examples/demo-job/steps.json`, `pipeline/examples/demo-job/expected.json`,
`tests/test_pipeline_demo.py`. Modify `tools/pipeline/cli.py` (insert at the markers; `contextlib` and `io` are
already imported by Task 2.4).

**Interfaces:**
- `demo [--example DIR]` replays the canned maker/critic outputs through the real commands:
  `new demo -> check+record script -> approve -> check+record beat-sheet -> package -> release -> approve -> send-plan -> sent`.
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
        cfg.write_text(json.dumps({"jobs_dir": str(jobs), "results_log": str(jobs / "results.jsonl"),
                                   "status_file": str(jobs / "STATUS.md")}))
        os.environ["PIPELINE_CONFIG"] = str(cfg)

    def tearDown(self):
        os.environ.pop("PIPELINE_CONFIG", None)
        self.tmp.cleanup()

    def test_replay_matches_expected(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = cli.main(["demo"], root=ROOT)
        out = json.loads(buf.getvalue())
        want = json.loads((EX / "expected.json").read_text(encoding="utf-8"))
        self.assertEqual(code, 0, out)
        self.assertEqual(out["trail"], want["trail"])
        self.assertEqual(out["status"], want["status"])
        for part in want["message_has"]:
            self.assertIn(part, out["release_message"])
        self.assertEqual(out["release_message"].count("?"), 1)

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

        def step(argv):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = run(build_parser().parse_args(argv), ctx.root)
            res = json.loads(buf.getvalue())
            if code:
                raise ValueError(f"demo stopped at {argv[0]}: {res.get('error')}")
            return res

        seed = [f"{k}={v}" for k, v in ex["seed"].items()]
        jid = step(["new", "demo", *sum((["--seed", s] for s in seed), [])])["id"]
        for agent in ("script", "beat-sheet"):
            out = json.dumps(ex["outputs"][agent])
            chk = step(["check", jid, agent, "--output", out])
            argv = ["record", jid, agent, "--output", out, "--checks", chk["path"]]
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
            res = step(["sent", jid, "--target", t["target"], "--status", "handed_off"])
            trail.append({"step": "send", "target": t["target"], "decision": res["decision"]})
        _out({"job": jid, "trail": trail, "release_message": message, "status": res["next"]["status"]})
        return 0
```
- [ ] Step 4: Run it. Expected: 2 OK. Then run `python -m tools.pipeline.cli demo` by hand and read the release
  message.
- [ ] Step 5: Run the full suite. Expected: about 147 tests, all OK (ffmpeg/node/Chrome tests skip when missing).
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

## Later (deferred, with triggers)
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
  a branch and opens a PR for the owner; it never merges.
- **Facecam public preset** (trigger: a public user asks, or the owner shares a facecam layout that can be made
  generic). The same engine with a camera layer; `cameras: ["faceless", "facecam"]`.

---

## Self-review checklist (the plan author ran this; builders run it again after each phase)
- [ ] Every D1-D17 item maps to a task:
  - D1: 6.1. D2: 2.2, 6.1. D3: 3.3, 4.1, 4.2, 6.1. D4: 3.3, 4.1, 6.1. D5: 2.2, 3.1, 3.5, 4.1.
  - D6: 2.1, 4.1. D7: 4.1. D8: 3.5, 4.1. D9: 4.1. D10: 3.4, 4.2, 6.1. D11: 3.2, 4.2, 5.1.
  - D12: 1.5, 2.1-2.4. D13: Later. D14: 1.1-1.5, 7.1-7.3. D15: 5.2. D16: Phase 0. D17: 3.3, 3.5, 4.1, 6.1, 0.6.
- [ ] Names match across tasks:
  - the CLI commands in 6.1 exist in 2.4 / 4.2 / 7.2;
  - the agent names in workflows exist in `agents.json`;
  - config keys used in code exist in `DEFAULTS` and in `CONFIG.md` (test);
  - the kit paths used by `checks.py` and the `align` command match Phase 5.
- [ ] No placeholders: every code step is a complete file or a complete insertion; every test is real and was run
  green by the plan author (147 tests, 1 skipped without ffmpeg).
- [ ] Public-safe: this file passes `tests/test_public_leaks.py` (no account names, ids, private preset names,
  drive or user paths, keys).
- [ ] The budget holds: daily-reel's first pass is 6 subagent calls, capped at 8 in code.
- [ ] Nothing posts before the release yes: `send-plan` refuses, makers have no posting tools, and the ledger
  makes repeats safe.
