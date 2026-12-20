# Agent Pipeline Implementation Plan (v2: built around the user's real workflow)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A mix-and-match agent pipeline in the public Social OS repo that runs the user's real reel workflow end to end: daily brief -> pick -> script -> film or voice -> word clock -> preset storyboard -> ONE render + proof -> cover -> package -> publish (+ comment-to-DM) -> YouTube/Threads/X/LinkedIn -> results after 24 h -> lessons back into the preset and the system. Any workflow can use any subset of agents; every judgment agent is checked by a separate critic and fixed at most twice. The public repo ships the pipeline + ONE video preset skill (SELECT); everything personal stays private.

**Architecture:** Agents = entries in `pipeline/agents.json` (contract: reads, writes, model, critic, gate, timer) + `pipeline/agents/<name>.md` (instructions + critic checklist, naming existing skills). Workflows = `pipeline/workflows/<name>.json`. Presets = `pipeline/presets.json` (public: `select`) merged with a private presets file. A job = `<jobs_dir>/<job-id>/job.json`, the only thing passed between agents, so each agent runs as a fresh, small-context subagent (the cheapest way to run long chains: the credit audit found big chats and rework were the main waste). `tools/pipeline/` (stdlib Python) decides what runs next, retry/pass, gates and timers; the `sos-pipeline` skill runs agents and critics as separate subagents.

**Tech Stack:** Python 3 stdlib (unittest, json, argparse, statistics, zoneinfo-free fixed IST offset), Claude Code skills + subagents, HyperFrames + GSAP (SELECT preset render), ElevenLabs Scribe (word clock; public fallback faster-whisper), Composio (posting, the user's), Porotta (comment-to-DM, the user's), `tools/sos/yt_upload.py` (YouTube).

Design: `docs/plans/2026-12-20-agent-pipeline-design.md` (v2 section at the end).

## Global Constraints
- Not a copy of the reference video's framework: the default chain is the user's own workflow; 5-version A/B testing is an optional workflow (`ab-test`).
- Public repo = pipeline + the generic `sos-select` preset skill ONLY (user, 20 Dec). No account names, handles, voices, drafts, numbers, IDs, secrets, his other presets (dark/light/studio kit, Orbit, Paper Star), his SFX picks, his refs or client scenes. Those live in `private/` or `C:\Projects\prompt-guy` and are reached through the git-ignored `pipeline.config.json`.
- Zero spend: free tiers + Claude subscription only.
- Nothing is published without the user's yes for that exact post. Chat = done: a decision made in chat counts as approved (`approvedBy: "chat"`).
- Video in the pipeline = built by Claude with the chosen preset (user, 20 Dec: "we use the SELECT preset from Prompt Guy"). The old Studio rule "video = Prompt Guy prompt only" still applies to dashboard Studio prompt jobs.
- ONE final render per video (his rule): critics judge storyboard STILLS before the render; after the render only the proof checks run. No draft renders.
- Critic loop: separate subagent, never the maker; pass score 8/10; max 3 rounds = first try + 2 fixes (his explainer-kit "max 2 fix rounds" rule); then keep the best round and flag `kept_best`. Code decides, not the model.
- Word clock / transcripts: ElevenLabs Scribe v2 for the user (never Whisper); public fallback faster-whisper when no key.
- Original phone files only (never Telegram/WhatsApp copies). Short-form max 45 s unless asked. Never cut the user's own script to fit: ask.
- Covers: each account owns one cover family (`cover-families.md`); AI makes only the photo, all text in code.
- Comment-to-DM automations (Porotta) keep the follow gate ON. Never automate likes, follows, mass comments or cold DMs. Official APIs only.
- Trial reels only for public professional Instagram accounts with 200+ followers.
- Python stdlib only; tests are `unittest`: `python -m unittest discover -s tests -v`. Every `sos-*` skill is listed in `.claude-plugin/plugin.json`.
- Models: Haiku for fetch/summarise/mechanical, Sonnet for normal work and most critics, Opus only for judgment-heavy (pick, propose).

## File map
| File | Responsibility |
|---|---|
| `tools/pipeline/workflow.py` | load agent registry + workflow, validate the chain |
| `tools/pipeline/job.py` | job state: new, next action, record round (critic loop), approve, reject, timers |
| `tools/pipeline/config.py` | load the user's config (+ `defaults` merged into every new job's seed) |
| `tools/pipeline/outliers.py` | outlier detection (views vs channel median) |
| `tools/pipeline/variants.py` | trial/single test mode + variant specs (ab-test) |
| `tools/pipeline/judge.py` | winner after 24 h from three signals (ab-test) |
| `tools/pipeline/ig_trial.py` | Instagram (trial) reel request steps |
| `tools/pipeline/health.py` | per-agent scores across jobs + results log line |
| `tools/pipeline/presets.py` | public + private preset registry |
| `tools/pipeline/yt_slot.py` | YouTube slot for a fresh video (the user's 10 Dec rule; was a TODO) |
| `tools/pipeline/cli.py` | command line for the skill |
| `pipeline/agents.json`, `pipeline/agents/*.md` | 21 agent contracts + cards |
| `pipeline/workflows/*.json` | 10 workflows |
| `pipeline/presets.json` | public preset registry (`select`) |
| `pipeline/README.md`, `pipeline.config.example.json` | public quick start + config template |
| `.claude/skills/sos-pipeline/SKILL.md` | orchestrator skill (run / tick / setup) |
| `.claude/skills/sos-select/` | public SELECT preset skill (engine, words, stills, example) |
| `tests/test_pipeline_*.py` | tests per module |

---

## Phase 0 — Verify before building (no code; needs the user's yes where marked)

### Task 0: Prove the three unknowns and write the answers down

**Files:**
- Modify: `docs/status/pipeline.md` (create in Task 13 if not there yet; for now create it with a "Facts" section)

- [ ] **Step 1: Composio proxy can reach the Instagram Graph API on a connected account.** Load `COMPOSIO_SEARCH_TOOLS` with "proxy execute instagram". Run `COMPOSIO_PROXY_EXECUTE` GET `/me?fields=id,username,account_type,followers_count` on the ig account's connection (read only, no yes needed). Record: works yes/no, exact endpoint base it used, the `followers_count` field name.
- [ ] **Step 2: Trial container creation (state-changing -> ask the user first, exact words: "Want me to create one unpublished Instagram trial-reel container on ig-ai-tools to test the API? It is never published and expires in 24 h.").** Only after a yes: POST `/{ig-user-id}/media` with `media_type=REELS`, a public test video URL, `trial_params={"graduation_strategy":"MANUAL"}`. Record the error or the container id. Do NOT call `media_publish`.
- [ ] **Step 3: Trial reel insights.** Read Meta's IG Media Insights reference via Firecrawl scrape of `https://developers.facebook.com/docs/instagram-platform/reference/instagram-media/insights` and note whether trial reels return `reach`, `shares`, `likes`, `ig_reels_avg_watch_time`. If the page does not say, note "unknown, test on first real trial".
- [ ] **Step 4: HyperFrames licence + install line.** Firecrawl search "hyperframes heygen github license"; record licence and the official install/render command for `pipeline/README.md`.
- [ ] **Step 5: Write the four answers** under `## Facts (checked <date>)` in `docs/status/pipeline.md`, each with its source link. If Step 1 or 2 fails, set the user's `publish_route` to `manual` for Instagram trials and note it.
- [ ] **Step 6: Commit**

```bash
git add docs/status/pipeline.md
git commit -m "Pipeline: phase 0 facts (Composio proxy, trial reels, insights, HyperFrames)"
```

---

## Phase 1 — Core runner

### Task 1: Agent registry + workflow validation

**Files:**
- Create: `tools/pipeline/__init__.py` (empty)
- Create: `tools/pipeline/workflow.py`
- Test: `tests/test_pipeline_workflow.py`

**Interfaces:**
- Produces: `load_json(path) -> dict|list`; `load_registry(path) -> dict[str, dict]` (agent name -> card); `load_workflow(path) -> dict` with keys `name`, `description`, `steps: list[str]`; `required(card) -> list[str]` (reads without `?`); `optional(card) -> list[str]` (reads with `?`, prefix stripped); `validate(workflow, registry, seed_keys=()) -> list[str]` (empty = valid).
- Card shape (used by every later task): `{"reads": [str], "writes": [str], "model": "haiku|sonnet|opus|human|code", "critic_model": str|null, "pass_score": number|null, "max_rounds": int, "gate": bool, "wait_hours": number|null, "wait_from": str|null}`.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_pipeline_workflow.py
import unittest

from tools.pipeline import workflow

REG = {
    "script": {"reads": ["topic", "?voice"], "writes": ["hooks", "script"]},
    "edit": {"reads": ["raw_video", "script"], "writes": ["base_video"]},
    "judge": {"reads": ["published"], "writes": ["winner"], "wait_hours": 24, "wait_from": "published_at"},
}


class ValidateTest(unittest.TestCase):
    def test_valid_chain_with_seed(self):
        wf = {"name": "t", "steps": ["script", "edit"]}
        self.assertEqual(workflow.validate(wf, REG, seed_keys=["topic", "raw_video"]), [])

    def test_missing_input_names_step_agent_and_key(self):
        wf = {"name": "t", "steps": ["script", "edit"]}
        errs = workflow.validate(wf, REG, seed_keys=["topic"])
        self.assertEqual(len(errs), 1)
        self.assertIn("step 2 (edit) needs 'raw_video'", errs[0])

    def test_unknown_agent(self):
        errs = workflow.validate({"name": "t", "steps": ["nope"]}, REG, seed_keys=[])
        self.assertIn("unknown agent 'nope'", errs[0])

    def test_optional_reads_never_required(self):
        self.assertEqual(workflow.required(REG["script"]), ["topic"])
        self.assertEqual(workflow.optional(REG["script"]), ["voice"])

    def test_wait_from_must_be_available(self):
        errs = workflow.validate({"name": "t", "steps": ["judge"]}, REG, seed_keys=["published"])
        self.assertIn("waits on 'published_at'", errs[0])


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run it, expect FAIL** — `python -m unittest tests.test_pipeline_workflow -v` -> `ImportError: cannot import name 'workflow'`.

- [ ] **Step 3: Implement**

```python
# tools/pipeline/workflow.py
"""Agent registry + workflow loading and validation. A workflow is valid when every agent exists and every
required input of every step is either seeded or written by an earlier step."""
import json
from pathlib import Path


def load_json(path):
    with open(path, encoding="utf-8") as f:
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


def validate(workflow, registry, seed_keys=()):
    errors = []
    have = set(seed_keys)
    for i, agent in enumerate(workflow.get("steps", []), start=1):
        card = registry.get(agent)
        if card is None:
            errors.append(f"step {i}: unknown agent '{agent}'")
            continue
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

- [ ] **Step 4: Run it, expect PASS** — `python -m unittest tests.test_pipeline_workflow -v` -> 5 tests OK.
- [ ] **Step 5: Commit** — `git add tools/pipeline tests/test_pipeline_workflow.py && git commit -m "Pipeline: agent registry + workflow validation"`

### Task 2: Job state, critic loop, gates, timers

**Files:**
- Create: `tools/pipeline/job.py`
- Test: `tests/test_pipeline_job.py`

**Interfaces:**
- Consumes: card shape from Task 1; `workflow.required`, `workflow.optional`.
- Produces:
  - `new_job(workflow: dict, seed: dict, job_id: str, now: datetime|None) -> dict` — keys `id, workflow, status ("running"), step (0), created, data, history`.
  - `next_action(job, workflow, registry, now=None) -> dict` — one of `{"status":"done"}`, `{"status":"failed"}`, `{"status":"waiting","agent":a,"for":"approval"}`, `{"status":"sleeping","agent":a,"until":iso}`, `{"status":"run","agent":a,"round":n,"inputs":{...},"card":"pipeline/agents/<a>.md","model":m,"critic_model":c,"pass_score":p,"feedback":str|None}`.
  - `record(job, workflow, registry, agent, output: dict, score: float|None = None, notes: str = "", now=None) -> str` — returns `"retry" | "pass" | "kept_best" | "wait" | "done"`; raises `ValueError` on wrong agent, missing writes, or missing score when the card has `pass_score`.
  - `approve(job, workflow, agent, edits: dict|None = None) -> str` — returns new `job["status"]`.
  - `reject(job, agent, notes: str) -> None` — clears rounds, stores feedback, job back to `running` on the same step.
  - `history[agent]` keys: `rounds` (list of `{output, score, notes, at}`), `result`, `awaiting_approval`, `feedback`.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_pipeline_job.py
import unittest
from datetime import datetime, timezone

from tools.pipeline import job as J

REG = {
    "script": {"reads": ["topic"], "writes": ["script"], "model": "sonnet", "critic_model": "haiku",
               "pass_score": 8, "max_rounds": 3, "gate": True},
    "log": {"reads": ["?script"], "writes": ["log_id"], "model": "code", "pass_score": None, "max_rounds": 1},
    "judge": {"reads": ["published_at"], "writes": ["winner"], "model": "sonnet", "pass_score": None,
              "max_rounds": 1, "wait_hours": 24, "wait_from": "published_at"},
}
WF = {"name": "t", "steps": ["script", "log"]}
T0 = datetime(2026, 12, 20, 10, 0, tzinfo=timezone.utc)


def fresh():
    return J.new_job(WF, {"topic": "claude skills"}, "job1", now=T0)


class CriticLoopTest(unittest.TestCase):
    def test_low_score_retries_with_feedback(self):
        j = fresh()
        self.assertEqual(J.record(j, WF, REG, "script", {"script": "v1"}, score=6, notes="hook weak"), "retry")
        nxt = J.next_action(j, WF, REG)
        self.assertEqual((nxt["status"], nxt["round"], nxt["feedback"]), ("run", 2, "hook weak"))
        self.assertEqual(nxt["inputs"], {"topic": "claude skills"})

    def test_pass_then_gate_waits_for_approval(self):
        j = fresh()
        self.assertEqual(J.record(j, WF, REG, "script", {"script": "v1"}, score=9), "wait")
        self.assertEqual(J.next_action(j, WF, REG)["status"], "waiting")
        J.approve(j, WF, "script", edits={"script": "v1 edited"})
        self.assertEqual(j["data"]["script"], "v1 edited")
        self.assertEqual(J.next_action(j, WF, REG)["agent"], "log")

    def test_three_low_rounds_keep_best(self):
        j = fresh()
        J.record(j, WF, REG, "script", {"script": "a"}, score=5)
        J.record(j, WF, REG, "script", {"script": "b"}, score=7)
        self.assertEqual(J.record(j, WF, REG, "script", {"script": "c"}, score=6), "wait")
        self.assertEqual(j["data"]["script"], "b")
        self.assertEqual(j["history"]["script"]["result"], "kept_best")

    def test_reject_restarts_rounds_with_notes(self):
        j = fresh()
        J.record(j, WF, REG, "script", {"script": "a"}, score=9)
        J.reject(j, "script", "make it shorter")
        nxt = J.next_action(j, WF, REG)
        self.assertEqual((nxt["round"], nxt["feedback"]), (1, "make it shorter"))

    def test_no_critic_agent_finishes_job(self):
        j = fresh()
        J.record(j, WF, REG, "script", {"script": "a"}, score=9)
        J.approve(j, WF, "script")
        self.assertEqual(J.record(j, WF, REG, "log", {"log_id": "x"}), "done")
        self.assertEqual(J.next_action(j, WF, REG), {"status": "done"})

    def test_errors(self):
        j = fresh()
        with self.assertRaises(ValueError):
            J.record(j, WF, REG, "log", {"log_id": "x"})          # wrong step
        with self.assertRaises(ValueError):
            J.record(j, WF, REG, "script", {}, score=9)           # missing writes
        with self.assertRaises(ValueError):
            J.record(j, WF, REG, "script", {"script": "a"})       # missing score


class TimerTest(unittest.TestCase):
    def test_judge_sleeps_24h(self):
        wf = {"name": "j", "steps": ["judge"]}
        j = J.new_job(wf, {"published_at": "2026-12-20T10:00:00+00:00"}, "j2", now=T0)
        nxt = J.next_action(j, wf, REG, now=datetime(2026, 12, 21, 9, 0, tzinfo=timezone.utc))
        self.assertEqual(nxt, {"status": "sleeping", "agent": "judge", "until": "2026-12-21T10:00:00+00:00"})
        nxt = J.next_action(j, wf, REG, now=datetime(2026, 12, 21, 10, 1, tzinfo=timezone.utc))
        self.assertEqual(nxt["status"], "run")


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run it, expect FAIL** — `python -m unittest tests.test_pipeline_job -v` -> ImportError.

- [ ] **Step 3: Implement**

```python
# tools/pipeline/job.py
"""One pipeline job = one JSON dict. Code (not the model) decides retry / pass / keep-best / wait / sleep."""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from tools.pipeline.workflow import optional, required


def _iso(dt):
    return dt.isoformat(timespec="seconds")


def _now(now):
    return now or datetime.now(timezone.utc)


def new_job(workflow, seed, job_id, now=None):
    return {"id": job_id, "workflow": workflow["name"], "status": "running", "step": 0,
            "created": _iso(_now(now)), "data": dict(seed), "history": {}}


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def save(job, path):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(job, ensure_ascii=False, indent=2), encoding="utf-8")


def current_agent(job, workflow):
    steps = workflow["steps"]
    return steps[job["step"]] if job["step"] < len(steps) else None


def _inputs(card, data):
    keys = required(card) + [k for k in optional(card) if k in data]
    return {k: data[k] for k in keys}


def next_action(job, workflow, registry, now=None):
    if job["status"] in ("done", "failed"):
        return {"status": job["status"]}
    agent = current_agent(job, workflow)
    if agent is None:
        return {"status": "done"}
    card = registry[agent]
    h = job["history"].get(agent, {})
    if h.get("awaiting_approval"):
        return {"status": "waiting", "agent": agent, "for": "approval"}
    if card.get("wait_hours") and card.get("wait_from") in job["data"]:
        until = datetime.fromisoformat(job["data"][card["wait_from"]]) + timedelta(hours=card["wait_hours"])
        if _now(now) < until:
            return {"status": "sleeping", "agent": agent, "until": _iso(until)}
    rounds = h.get("rounds", [])
    feedback = rounds[-1]["notes"] if rounds and rounds[-1].get("notes") else h.get("feedback")
    return {"status": "run", "agent": agent, "round": len(rounds) + 1, "inputs": _inputs(card, job["data"]),
            "card": f"pipeline/agents/{agent}.md", "model": card.get("model"),
            "critic_model": card.get("critic_model"), "pass_score": card.get("pass_score"), "feedback": feedback}


def _advance(job, workflow):
    job["step"] += 1
    job["status"] = "done" if job["step"] >= len(workflow["steps"]) else "running"
    return job["status"]


def record(job, workflow, registry, agent, output, score=None, notes="", now=None):
    if current_agent(job, workflow) != agent:
        raise ValueError(f"job is on '{current_agent(job, workflow)}', not '{agent}'")
    card = registry[agent]
    missing = [k for k in card.get("writes", []) if k not in output]
    if missing:
        raise ValueError(f"{agent} output is missing {missing}")
    pass_score = card.get("pass_score")
    if pass_score is not None and score is None:
        raise ValueError(f"{agent} needs a critic score (pass score {pass_score})")
    h = job["history"].setdefault(agent, {"rounds": []})
    h["rounds"].append({"output": output, "score": score, "notes": notes, "at": _iso(_now(now))})
    if pass_score is not None:
        if score < pass_score and len(h["rounds"]) < card.get("max_rounds", 3):
            return "retry"
        best = max(h["rounds"], key=lambda r: r["score"])
        h["result"] = "pass" if best["score"] >= pass_score else "kept_best"
        output = best["output"]
    else:
        h["result"] = "pass"
    job["data"].update(output)
    if card.get("gate"):
        h["awaiting_approval"] = True
        job["status"] = "waiting"
        return "wait"
    return "done" if _advance(job, workflow) == "done" else h["result"]


def approve(job, workflow, agent, edits=None):
    h = job["history"].get(agent, {})
    if not h.get("awaiting_approval") or current_agent(job, workflow) != agent:
        raise ValueError(f"'{agent}' is not waiting for approval")
    if edits:
        job["data"].update(edits)
    h["awaiting_approval"] = False
    h["approved"] = True
    return _advance(job, workflow)


def reject(job, agent, notes):
    h = job["history"].setdefault(agent, {"rounds": []})
    h["rejected"] = h.get("rejected", []) + h.get("rounds", [])
    h["rounds"] = []
    h["awaiting_approval"] = False
    h["feedback"] = notes
    h.pop("result", None)
    job["status"] = "running"
```

- [ ] **Step 4: Run it, expect PASS** — `python -m unittest tests.test_pipeline_job -v` -> 7 tests OK.
- [ ] **Step 5: Commit** — `git add tools/pipeline/job.py tests/test_pipeline_job.py && git commit -m "Pipeline: job state, critic loop, gates, timers"`

### Task 3: Config + CLI (validate, new, next, record, approve, reject, list)

**Files:**
- Create: `tools/pipeline/config.py`, `tools/pipeline/cli.py`, `pipeline.config.example.json`
- Modify: `.gitignore` (add `jobs/` and `pipeline.config.json`)
- Test: `tests/test_pipeline_cli.py`

**Interfaces:**
- Consumes: Task 1 `load_registry`, `load_workflow`, `validate`; Task 2 `new_job`, `next_action`, `record`, `approve`, `reject`, `load`, `save`.
- Produces: `config.load_config(root: Path) -> dict` (keys below); `cli.main(argv: list[str], root: Path|None = None) -> int` printing JSON to stdout. Job file path = `<jobs_dir>/<job-id>/job.json`. Job id = `YYYYMMDD-<workflow>-<4 hex>`.
- Config keys + defaults: `{"jobs_dir": "jobs", "results_log": "jobs/results.jsonl", "presets_file": null, "stt": "auto", "publish_route": "manual", "dm_route": null, "cover_notes": null, "voice_file": null, "outlier_min_multiple": 3.0, "judge_min_reach": 100, "variants": 5, "trial_graduation": "MANUAL", "defaults": {}}`. `defaults` is merged into every new job's seed (seed flags win). Lookup: env `PIPELINE_CONFIG` -> `<root>/pipeline.config.json` -> defaults. Relative paths resolve against `root`.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_pipeline_cli.py
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from tools.pipeline import cli


def run(argv, root):
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = cli.main(argv, root=root)
    out = buf.getvalue().strip()
    return code, (json.loads(out) if out.startswith(("{", "[")) else out)


class CliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        (root / "pipeline" / "workflows").mkdir(parents=True)
        (root / "pipeline" / "agents.json").write_text(json.dumps({
            "script": {"reads": ["topic"], "writes": ["script"], "model": "sonnet", "critic_model": "haiku",
                       "pass_score": 8, "max_rounds": 3, "gate": False},
            "log": {"reads": ["script"], "writes": ["log_id"], "model": "code", "pass_score": None, "max_rounds": 1}}))
        (root / "pipeline" / "workflows" / "mini.json").write_text(json.dumps({"steps": ["script", "log"]}))
        self.root = root
        os.environ.pop("PIPELINE_CONFIG", None)

    def tearDown(self):
        self.tmp.cleanup()

    def test_full_cycle(self):
        code, made = run(["new", "mini", "--seed", "topic=claude"], self.root)
        self.assertEqual(code, 0)
        jid = made["id"]
        self.assertTrue((self.root / "jobs" / jid / "job.json").exists())
        _, nxt = run(["next", jid], self.root)
        self.assertEqual(nxt["agent"], "script")
        out = self.root / "o.json"
        out.write_text(json.dumps({"script": "s"}))
        _, res = run(["record", jid, "script", "--output", str(out), "--score", "9"], self.root)
        self.assertEqual(res["decision"], "pass")
        _, listed = run(["list"], self.root)
        self.assertEqual(listed[0]["next"]["agent"], "log")

    def test_new_refuses_invalid_chain(self):
        code, out = run(["new", "mini"], self.root)
        self.assertEqual(code, 1)
        self.assertIn("needs 'topic'", out["errors"][0])


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run it, expect FAIL** — `python -m unittest tests.test_pipeline_cli -v`.

- [ ] **Step 3: Implement config**

```python
# tools/pipeline/config.py
"""Find the user's pipeline config: env PIPELINE_CONFIG, then <root>/pipeline.config.json, then defaults."""
import json
import os
from pathlib import Path

DEFAULTS = {"jobs_dir": "jobs", "results_log": "jobs/results.jsonl", "presets_file": None, "stt": "auto",
            "publish_route": "manual", "dm_route": None, "cover_notes": None, "voice_file": None,
            "outlier_min_multiple": 3.0, "judge_min_reach": 100, "variants": 5, "trial_graduation": "MANUAL",
            "defaults": {}}


def load_config(root):
    root = Path(root)
    path = os.environ.get("PIPELINE_CONFIG") or (root / "pipeline.config.json")
    cfg = dict(DEFAULTS)
    if Path(path).exists():
        cfg.update(json.loads(Path(path).read_text(encoding="utf-8")))
    for key in ("jobs_dir", "results_log"):
        p = Path(cfg[key])
        cfg[key] = str(p if p.is_absolute() else root / p)
    return cfg
```

- [ ] **Step 4: Implement CLI**

```python
# tools/pipeline/cli.py
"""python -m tools.pipeline.cli <command> ...  (all output is JSON)
validate <workflow> [--seed k=v]   new <workflow> [--seed k=v] [--seed-json f]   next <job>
record <job> <agent> --output f.json [--score N] [--notes s]   approve <job> <agent> [--edits f.json]
reject <job> <agent> --notes s   list [--due]"""
import argparse
import json
import secrets
import sys
from datetime import datetime, timezone
from pathlib import Path

from tools.pipeline import job as J
from tools.pipeline.config import load_config
from tools.pipeline.workflow import load_json, load_registry, load_workflow, validate

ROOT = Path(__file__).resolve().parents[2]


def _out(obj):
    print(json.dumps(obj, ensure_ascii=False, indent=2))


def _seed(args):
    seed = load_json(args.seed_json) if getattr(args, "seed_json", None) else {}
    for pair in getattr(args, "seed", None) or []:
        k, _, v = pair.partition("=")
        seed[k] = v
    return seed


class Ctx:
    def __init__(self, root):
        self.root = Path(root)
        self.cfg = load_config(self.root)
        self.registry = load_registry(self.root / "pipeline" / "agents.json")

    def workflow(self, name):
        return load_workflow(self.root / "pipeline" / "workflows" / f"{name}.json")

    def job_path(self, jid):
        return Path(self.cfg["jobs_dir"]) / jid / "job.json"

    def open(self, jid):
        job = J.load(self.job_path(jid))
        return job, self.workflow(job["workflow"])


def main(argv=None, root=None):
    ap = argparse.ArgumentParser(prog="python -m tools.pipeline.cli")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("validate", "new"):
        p = sub.add_parser(name)
        p.add_argument("workflow")
        p.add_argument("--seed", action="append")
        p.add_argument("--seed-json")
    sub.add_parser("next").add_argument("job")
    p = sub.add_parser("record")
    p.add_argument("job"); p.add_argument("agent"); p.add_argument("--output", required=True)
    p.add_argument("--score", type=float); p.add_argument("--notes", default="")
    p = sub.add_parser("approve")
    p.add_argument("job"); p.add_argument("agent"); p.add_argument("--edits")
    p = sub.add_parser("reject")
    p.add_argument("job"); p.add_argument("agent"); p.add_argument("--notes", required=True)
    sub.add_parser("list").add_argument("--due", action="store_true")
    args = ap.parse_args(argv)
    ctx = Ctx(root or ROOT)

    if args.cmd in ("validate", "new"):
        wf = ctx.workflow(args.workflow)
        seed = {**ctx.cfg.get("defaults", {}), **_seed(args)}   # config defaults (account, preset, camera, niche) first
        errors = validate(wf, ctx.registry, seed_keys=seed.keys())
        if errors or args.cmd == "validate":
            _out({"ok": not errors, "errors": errors})
            return 1 if errors else 0
        jid = f"{datetime.now(timezone.utc):%Y%m%d}-{wf['name']}-{secrets.token_hex(2)}"
        job = J.new_job(wf, seed, jid)
        J.save(job, ctx.job_path(jid))
        _out({"id": jid, "path": str(ctx.job_path(jid))})
        return 0

    if args.cmd == "list":
        rows = []
        for path in sorted(Path(ctx.cfg["jobs_dir"]).glob("*/job.json")):
            job = J.load(path)
            nxt = J.next_action(job, ctx.workflow(job["workflow"]), ctx.registry)
            if args.due and nxt["status"] != "run":
                continue
            rows.append({"id": job["id"], "workflow": job["workflow"], "status": job["status"], "next": nxt})
        _out(rows)
        return 0

    job, wf = ctx.open(args.job)
    if args.cmd == "next":
        _out(J.next_action(job, wf, ctx.registry))
        return 0
    if args.cmd == "record":
        decision = J.record(job, wf, ctx.registry, args.agent, load_json(args.output), args.score, args.notes)
        result = {"decision": decision}
    elif args.cmd == "approve":
        result = {"status": J.approve(job, wf, args.agent, load_json(args.edits) if args.edits else None)}
    else:
        J.reject(job, args.agent, args.notes)
        result = {"status": job["status"]}
    J.save(job, ctx.job_path(args.job))
    result["next"] = J.next_action(job, wf, ctx.registry)
    _out(result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
```

- [ ] **Step 5: Config template + gitignore**

`pipeline.config.example.json`:
```json
{
  "jobs_dir": "jobs",
  "results_log": "jobs/results.jsonl",
  "presets_file": null,
  "stt": "auto",
  "publish_route": "manual",
  "dm_route": null,
  "cover_notes": null,
  "voice_file": null,
  "outlier_min_multiple": 3.0,
  "judge_min_reach": 100,
  "variants": 5,
  "trial_graduation": "MANUAL",
  "defaults": {"preset": "select", "camera": "faceless"}
}
```
Append to `.gitignore`:
```
# pipeline: each user's config and jobs stay local
pipeline.config.json
jobs/
```

- [ ] **Step 6: Run, expect PASS** — `python -m unittest tests.test_pipeline_cli -v` -> 2 OK; then `python -m unittest discover -s tests -v` -> all old tests still OK.
- [ ] **Step 7: Commit** — `git add tools/pipeline/config.py tools/pipeline/cli.py pipeline.config.example.json .gitignore tests/test_pipeline_cli.py && git commit -m "Pipeline: config + CLI"`

---

## Phase 2 — Agents and workflows (the user's real chain)

### Task 4: Agent contracts + workflows (with a test that every shipped workflow is valid)

**Files:**
- Create: `pipeline/agents.json`, `pipeline/workflows/*.json` (10 files below)
- Test: `tests/test_pipeline_shipped.py`

**Interfaces:**
- Consumes: Task 1 `validate`. Each workflow lists its seed keys in `"seed"`; the config's `defaults` (Task 3) usually supply `account`, `preset`, `camera`, `niche`.
- Produces data keys used by cards and tools: `niche, account, preset, camera ("faceless"|"facecam"), outliers, brief, topic, angle, hooks, script, captions, media, words, plate, storyboard, video, proof, cover, post, published, published_at, cross_posts, metrics, verdict, lessons, log_id, followers, test_mode, variants, winner, ranking, focus, findings, change, commit, tests_passed`.

- [ ] **Step 1: Write the failing test**

```python
# tests/test_pipeline_shipped.py
import unittest
from pathlib import Path

from tools.pipeline.workflow import load_registry, load_workflow, validate

ROOT = Path(__file__).resolve().parent.parent
REG = load_registry(ROOT / "pipeline" / "agents.json")
NO_CRITIC_OK = {"publish", "judge", "results", "log"}


class ShippedTest(unittest.TestCase):
    def test_every_workflow_is_valid_with_its_seed(self):
        for path in (ROOT / "pipeline" / "workflows").glob("*.json"):
            wf = load_workflow(path)
            self.assertEqual(validate(wf, REG, seed_keys=wf.get("seed", [])), [], path.name)

    def test_every_agent_has_a_card(self):
        for name in REG:
            self.assertTrue((ROOT / "pipeline" / "agents" / f"{name}.md").exists(), name)

    def test_judgment_agents_have_critics(self):
        for name, card in REG.items():
            if card["model"] in ("haiku", "sonnet", "opus") and card.get("pass_score") is None:
                self.assertIn(name, NO_CRITIC_OK, f"{name} is a model agent with no critic")

    def test_max_rounds_is_three(self):
        for name, card in REG.items():
            if card.get("pass_score") is not None:
                self.assertEqual(card["max_rounds"], 3, name)

    def test_no_render_before_storyboard_gate(self):
        for path in (ROOT / "pipeline" / "workflows").glob("*.json"):
            steps = load_workflow(path)["steps"]
            if "render" in steps:
                self.assertIn("storyboard", steps[:steps.index("render")], path.name)
                self.assertTrue(REG["storyboard"]["gate"])


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run, expect FAIL** — `python -m unittest tests.test_pipeline_shipped -v` (no agents.json).

- [ ] **Step 3: Write `pipeline/agents.json`**

```json
{
  "research":   {"reads": ["niche", "?account"], "writes": ["outliers", "brief"], "model": "sonnet", "critic_model": "haiku", "pass_score": 8, "max_rounds": 3, "gate": false},
  "pick":       {"reads": ["outliers", "brief", "?account"], "writes": ["topic", "angle"], "model": "opus", "critic_model": "sonnet", "pass_score": 8, "max_rounds": 3, "gate": true},
  "script":     {"reads": ["topic", "?angle", "?account", "?camera"], "writes": ["hooks", "script", "captions"], "model": "sonnet", "critic_model": "sonnet", "pass_score": 8, "max_rounds": 3, "gate": true},
  "voice":      {"reads": ["script"], "writes": ["media"], "model": "human", "critic_model": null, "pass_score": null, "max_rounds": 1, "gate": false},
  "record":     {"reads": ["script"], "writes": ["media"], "model": "human", "critic_model": null, "pass_score": null, "max_rounds": 1, "gate": false},
  "cut":        {"reads": ["media", "?script", "?camera"], "writes": ["words", "plate"], "model": "sonnet", "critic_model": "haiku", "pass_score": 8, "max_rounds": 3, "gate": false},
  "storyboard": {"reads": ["script", "words", "preset", "camera", "?plate", "?account"], "writes": ["storyboard"], "model": "sonnet", "critic_model": "sonnet", "pass_score": 8, "max_rounds": 3, "gate": true},
  "render":     {"reads": ["storyboard", "words", "preset", "?plate"], "writes": ["video", "proof"], "model": "sonnet", "critic_model": "haiku", "pass_score": 8, "max_rounds": 3, "gate": false},
  "cover":      {"reads": ["topic", "hooks", "?account"], "writes": ["cover"], "model": "sonnet", "critic_model": "sonnet", "pass_score": 8, "max_rounds": 3, "gate": false},
  "package":    {"reads": ["script", "hooks", "captions", "video", "cover", "?account"], "writes": ["post"], "model": "sonnet", "critic_model": "haiku", "pass_score": 8, "max_rounds": 3, "gate": false},
  "publish":    {"reads": ["post", "?variants", "?test_mode", "?account"], "writes": ["published", "published_at"], "model": "haiku", "critic_model": null, "pass_score": null, "max_rounds": 1, "gate": true},
  "crosspost":  {"reads": ["video", "script", "post", "?account", "?published_at"], "writes": ["cross_posts"], "model": "sonnet", "critic_model": "haiku", "pass_score": 8, "max_rounds": 3, "gate": true},
  "results":    {"reads": ["published", "published_at", "?account"], "writes": ["metrics", "verdict"], "model": "haiku", "critic_model": null, "pass_score": null, "max_rounds": 1, "gate": false, "wait_hours": 24, "wait_from": "published_at"},
  "learn":      {"reads": ["?metrics", "?verdict", "?storyboard", "?proof", "?preset", "?winner", "?account"], "writes": ["lessons"], "model": "sonnet", "critic_model": "haiku", "pass_score": 8, "max_rounds": 3, "gate": false},
  "log":        {"reads": ["?topic", "?published", "?cross_posts", "?metrics", "?winner", "?findings", "?commit"], "writes": ["log_id"], "model": "code", "critic_model": null, "pass_score": null, "max_rounds": 1, "gate": false},
  "variants":   {"reads": ["video", "hooks", "captions", "post", "?followers", "?account"], "writes": ["test_mode", "variants"], "model": "sonnet", "critic_model": "haiku", "pass_score": 8, "max_rounds": 3, "gate": false},
  "judge":      {"reads": ["published", "published_at"], "writes": ["winner", "ranking"], "model": "haiku", "critic_model": null, "pass_score": null, "max_rounds": 1, "gate": true, "wait_hours": 24, "wait_from": "published_at"},
  "audit":      {"reads": ["?focus"], "writes": ["findings"], "model": "sonnet", "critic_model": "haiku", "pass_score": 8, "max_rounds": 3, "gate": false},
  "propose":    {"reads": ["findings"], "writes": ["change"], "model": "opus", "critic_model": "sonnet", "pass_score": 8, "max_rounds": 3, "gate": false},
  "build":      {"reads": ["change"], "writes": ["commit"], "model": "sonnet", "critic_model": "sonnet", "pass_score": 8, "max_rounds": 3, "gate": false},
  "verify":     {"reads": ["commit"], "writes": ["tests_passed"], "model": "code", "critic_model": null, "pass_score": null, "max_rounds": 1, "gate": false}
}
```

- [ ] **Step 4: Write the 10 workflows** (each file: `{"description": ..., "seed": [...], "steps": [...]}`)

| File | Description (one line, plain words) | seed | steps |
|---|---|---|---|
| `daily-reel.json` | From today's research to a posted, measured reel (camera). | niche, account, preset, camera | research, pick, script, record, cut, storyboard, render, cover, package, publish, crosspost, results, learn, log |
| `facecam-reel.json` | You have a topic and will film it. | topic, account, preset, camera | script, record, cut, storyboard, render, cover, package, publish, crosspost, results, learn, log |
| `faceless-reel.json` | You have a topic; no camera, voice only. | topic, account, preset, camera | script, voice, cut, storyboard, render, cover, package, publish, crosspost, results, learn, log |
| `from-video.json` | You already filmed and have the script. | media, script, hooks, captions, topic, account, preset, camera | cut, storyboard, render, cover, package, publish, crosspost, results, learn, log |
| `make-video.json` | Only make the video, post nothing. | script, media, preset, camera | cut, storyboard, render |
| `ideas.json` | Tell me what to make next. | niche | research, pick |
| `script-only.json` | One topic in, approved script out. | topic | script |
| `repurpose.json` | A posted video to every other platform. | video, script, post, account | crosspost, log |
| `ab-test.json` | Test several hooks on non-followers, keep the winner (Instagram, 200+ followers). | video, hooks, captions, cover, script, account | package, variants, publish, judge, crosspost, learn, log |
| `improve-system.json` | Find the weakest part of the system (or one preset), change one thing, test, log. | (none) | audit, propose, build, verify, log |

Example (`pipeline/workflows/faceless-reel.json`):
```json
{
  "description": "You have a topic; no camera, voice only.",
  "seed": ["topic", "account", "preset", "camera"],
  "steps": ["script", "voice", "cut", "storyboard", "render", "cover", "package", "publish", "crosspost", "results", "learn", "log"]
}
```

- [ ] **Step 5: Run** -> `test_every_agent_has_a_card` FAILS until Task 5; the other four PASS. One commit for Tasks 4+5.

### Task 5: The 21 agent cards

**Files:** Create `pipeline/agents/<name>.md` for every agent in `agents.json`.

Every card has exactly these headings (the orchestrator relies on them): `# <name>`, `## Job`, `## Skills to load`, `## Steps`, `## Output` (exact JSON keys), `## Critic checklist` (lines with points summing to 10; omitted for no-critic agents), `## Never`.
Shared rules at the top of every card: read `RULES.md` + `LESSONS.md`; account voice = `private/accounts/<account>/voice.md` when it exists (public users: config `voice_file`); never invent numbers or claims; tested-by-us only.
Public cards name only public skills/tools; where the user's private tool is better, the card says "if config `<key>` is set, use it" (the private value lives in `pipeline.config.json`).

- [ ] **Step 1: Write the cards with this content**

**research** — Job: what is working now in the niche + today's shoot brief. Steps: 1) If a `briefs/<today>` doc exists (the daily cloud run already ran) -> reuse it, do not re-research. 2) Else run `sos-research` (its free sources; Apify only inside the free credit) and collect 30-60 videos with `channel, views, url, title, postedAt`. 3) `python -m tools.pipeline.cli outliers videos.json`. 4) Top 10 get a one-line why (hook, format, emotion) via `sos-radar` scoring. Output `{"outliers": [...max 10], "brief": {"picks": [{"topic","hook","why","shelfLife"}] (max 3)}}`. Critic: 3 >= 5 outliers at >= threshold; 2 inside the niche; 2 every why is concrete; 2 brief picks clash-checked against the account's own archive (no repeats); 1 shelf lives mixed.

**pick** — Job: rank 5 topics, the user picks one (gate). Skills: `ig-plan`, `niche-content-strategist`, `private/knowledge/script-playbook.md` Idea Value Matrix when present. Output `{"topic", "angle"}` (+ the ranked list shown in chat). Critic: 3 specific angles not categories; 3 reasons use numbers; 2 one evergreen; 2 not posted in the last 30 days. Gate: show 5 in one short message; the pick in chat = approval (`approve --edits {"topic":..., "angle":...}`).

**script** — Job: 3 hooks (3 formulas) + script + one caption per hook. Skills: `sos-create` steps (script-playbook 9 principles, Reach design triple), `ig-reel` (`hooks.json`, `hookscore.py`: under 50 -> 3 more), `short-form-video-script`, humanizer order from RULES.md. Rules: 45 s max (~110 words); camera=faceless -> written for voice only; tested-by-us claims only. Output `{"hooks": [{"text","formula","score"}], "script", "captions": [..3]}`. Critic: 3 hook 1 stops a stranger in 2 s; 2 three formulas; 2 fits 45 s; 2 sounds like the voice file; 1 one clear ask. Gate: the user approves (chat counts); Malayalam/Manglish scripts shown as written, never translated.

**voice** (human) — The user makes the voiceover (the user: ElevenLabs Starter with his own voice, by hand, no API; public: any TTS or own recording) and drops the file. Claude posts the approved script as one copy block. Output `{"media": {"path", "kind": "voice"}}`.

**record** (human) — Teleprompter block in chat + 3 tips (one take per hook, 1 s pause after a mistake, vertical, send the ORIGINAL file). Output `{"media": {"path", "kind": "camera"}}`. A compressed copy -> ask for the original before going on.

**cut** — Job: word clock + clean plate. Steps: 1) Transcribe with config `stt` (the user: `elevenlabs` Scribe v2 only, language from the account; public default: elevenlabs if `ELEVENLABS_API_KEY`, else faster-whisper) via `tools.sos.deepdive`'s transcriber. 2) Show the transcript AS SPOKEN to the user once (they confirm misheard words; known: Malayalam-English words get misheard). 3) camera: remove retakes/silences (`talking-head-recut`), grade + clean voice; facecam presets that need a cut-out start the matte in the background now (the user's kit: `cutout.py`). Output `{"words": "<words.json path>", "plate": "<path or null>"}`. Critic: 4 no retake/stumble left (transcript of result vs script); 3 word times within 1 frame on 3 spot checks; 3 audio clean, no clipped words.

**storyboard** — Job: plan the video in the chosen preset and show STILL FRAMES (never only text). Steps: 1) `python -m tools.pipeline.cli presets` -> the preset's skill/notes; load that skill (public: `sos-select`; the user's: his preset's `LESSONS.md` + `presets/README.md` via the private presets file). 2) Write beats on the voice clock, hook ~5 changes in the first 3 s, frame change at least every 4 s. 3) Render 6-10 stills (`?t=` headless stills), make one contact sheet <= 1000 px wide. 4) Improve ONE named craft axis vs the last reel in this preset (his Rule 0: every reel beats the last); write it in the storyboard notes. Output `{"storyboard": {"scenes": "<path>", "stills": "<contact sheet path>", "improvement": "<one line>"}}`. Critic (looks at the contact sheet only): 2 hook frame readable in 1 s; 2 captions inside safe box (x 65-1015, y 269-1248 @1080x1920), descenders not cut; 2 preset look kept (its rules); 2 every beat matches the words; 1 no frame static > 3 s by plan; 1 the named improvement is visible. Gate: the user OKs the stills (chat counts).

**render** — Job: the ONE final render + proof. Steps: 1) preset lint/checks (`sos-select`: `check`; the user's presets: `beatcheck.py`, `audit.py` as their LESSONS say). 2) `npx hyperframes render` once at 1080x1920 (60 fps if the preset says). 3) Sound: preset sounds under the voice, mix to -14 LUFS. 4) Proof: 6-frame contact sheet + `reverse-edit` proof if installed (the user) or the preset's own checks (public). A failed proof -> fix the scene code and render again (that is the only allowed re-render; counts as a round). Output `{"video": "<mp4>", "proof": {"sheet", "checks": {...}, "lufs"}}`. Critic: 3 proof checks all pass; 3 contact sheet matches approved stills; 2 -14 LUFS ±1, no clipping; 2 length <= 45 s, 1080x1920.

**cover** — Job: the reel cover in the account's cover family. Skills: config `cover_notes` (the user: `cover-toolbox.md` -> `cover-families.md`, `instagram-specs.md`; family claimed by one account is never used by another), `canvas-design`. Rules: AI makes only the photo (if any), text and layout in code; 3:4 grid-safe (key content y 240-1680); new angle/expression each time. Output `{"cover": "<png>"}`. Critic: 3 readable at grid size; 3 family kept; 2 hook words match hook 1; 2 grid-safe.

**package** — Job: final caption, keyword ask, hashtags, DM automation spec. Skills: `ig-caption` (`caption.py`), `ig-human`, `tools.sos.preflight`. Output `{"post": {"caption", "hashtags", "keyword": str|null, "dm": {"keyword","message","link"}|null, "video", "cover"}}`. Critic: 3 preflight passes; 3 humanizer PASS; 2 one ask only; 2 keyword ask matches a DM that will exist.

**publish** — Gate FIRST, nothing sent before the yes. `record` writes the plan (`published` items `{"platform","status":"planned","mediaId":null}`, `published_at: null`); show it and ask exactly: "Want me to post this reel to <account> now?" (ab-test: "these N trial reels"). After the yes: route by config `publish_route`: `composio` -> `sos-publish` path (ab-test with test_mode trial -> `cli ig-trial-steps` sent via `COMPOSIO_PROXY_EXECUTE`); `direct` -> same steps with the `.env` token; `manual` -> numbered app steps. Then the DM automation when `post.dm` is set and config `dm_route` = `porotta` (follow gate ON). Then `approve <job> publish --edits real.json` (`{"published": [ids, permalinks, "status":"posted"], "published_at": "<ISO UTC>"}`). The user's accounts: also update the dashboard `posts` doc (`approvedBy: "chat"`). Never: two accounts on one platform with the same video; trial under 200 followers.

**crosspost** — Job: the video to the other platforms + written versions. Steps: 1) YouTube: `python -m tools.pipeline.cli yt-slot --approved-at <ISO> --taken <fresh-slots.json>` (Task 12) -> schedule with `tools/sos/yt_upload.py` (the user's 10 Dec rule: approval of the final edit = the post yes for YouTube; fresh beats repost: move the repost in that slot one slot later in `REPOST-PLAN.json`). 2) Threads via Composio; X = copy + open (no free API) via `x-repurpose` + `x-human`; LinkedIn via `linkedin-repurposer` + `linkedin-humanizer` when an account exists. Output `{"cross_posts": [{"platform","kind","status","when","link"}]}`. Critic: 3 written posts stand alone; 3 platform rules met; 2 humanizer pass; 2 one niche per account respected. Gate: written drafts approved (chat counts); YouTube needs no extra yes (his rule).

**results** (no critic) — Sleeps 24 h after `published_at`. Reads insights through `sos-results` (missing = null, never 0) and runs `python -m tools.sos.cli scorecard` for this post vs the account's own median. Output `{"metrics": {...}, "verdict": {"signals": {"watch","sharesPerReach","likesPerReach"} each as "x own median", "oneLine": str}}`.

**learn** — Job: turn this run into lessons where the next run will read them. Steps: 1) one line per signal: what worked/failed and why (hook formula, preset move, length); 2) the preset's lessons: public -> `pipeline/lessons/<preset>.md` (no account data); the user -> his preset `LESSONS.md` section 5 log + Rule 0 "what was added"; 3) account lessons: `private/analytics/lessons.md`; system lessons: `sos-learn` -> `LESSONS.md`. Output `{"lessons": [{"where","line"}]}`. Critic: 4 each lesson has evidence (a number or a named frame); 3 written in the file the next run reads; 3 no duplicates of existing lessons.

**log** (code) — `python -m tools.pipeline.cli log <job-id>`: appends one line to `results_log` and records `{"log_id"}`.

**variants** (ab-test) — Steps: followers via the publish route (`/me?fields=followers_count,account_type`); `cli mode --followers N --professional --public`; trial -> top up hooks to `variants` (default 5) with `ig-reel` formulas, each >= 50 on hookscore; `cli variants hooks.json captions.json --mode M`; render only the first 2-3 s per variant (same body; the preset's hook scene re-rendered, then joined with ffmpeg, no full re-renders). Output `{"test_mode", "variants": [{"id","hook","caption","cover","video"}]}`. Critic: 4 hooks really differ; 3 each first frame shows its hook; 2 captions differ; 1 files play.

**judge** (ab-test, no critic) — Sleeps 24 h. Insights per variant -> `cli judge items.json`; not confident -> say so, suggest 24 h more; MANUAL graduation -> numbered steps for the user to share the winner to followers in the app. Output `{"winner", "ranking"}`. Gate.

**audit / propose / build / verify** (improve-system) — audit reads `cli health`, last 20 `LESSONS.md`, `kept_best`/failed jobs, status files, the `focus` (a preset name -> that preset's LESSONS + its last 3 proofs); output max 5 ranked findings with evidence. propose picks ONE with a runnable `done_when`; anything touching approval gates, RULES.md hard rules, secrets, account data or another account -> `needs_yes: true` and stops for the user. build: TDD (`superpowers:test-driven-development`), surgical, commit. verify: full test suite + `done_when`; fail -> `reject build --notes "<output>"` once, second fail -> stop and tell the user.

- [ ] **Step 2: Run** `python -m unittest tests.test_pipeline_shipped -v` -> 5 OK.
- [ ] **Step 3: Commit** — `git add pipeline tests/test_pipeline_shipped.py && git commit -m "Pipeline: 21 agent contracts + cards, 10 workflows"`

---

## Phase 3 — New tools

### Task 6: Outliers

**Files:** Create `tools/pipeline/outliers.py`; Modify `tools/pipeline/cli.py` (add `outliers` command); Test `tests/test_pipeline_outliers.py`

**Interfaces:**
- Produces: `find_outliers(videos: list[dict], min_multiple: float = 3.0, min_history: int = 5) -> list[dict]` — each video needs `channel`, `views`; returns copies with `multiple` (2 dp) and `channelMedian`, sorted by `multiple` desc. CLI: `outliers <videos.json> [--min-multiple X]` (default from config `outlier_min_multiple`).

- [ ] **Step 1: Failing test**

```python
# tests/test_pipeline_outliers.py
import unittest

from tools.pipeline.outliers import find_outliers


def ch(name, views):
    return [{"channel": name, "views": v, "url": f"{name}/{i}"} for i, v in enumerate(views)]


class OutliersTest(unittest.TestCase):
    def test_flags_video_far_above_its_own_channel(self):
        vids = ch("a", [1000, 1100, 900, 1000, 950, 5000]) + ch("b", [100000] * 6)
        got = find_outliers(vids)
        self.assertEqual([g["url"] for g in got], ["a/5"])
        self.assertEqual(got[0]["multiple"], 5.0)

    def test_skips_channels_without_history(self):
        self.assertEqual(find_outliers(ch("c", [10, 10, 1000])), [])

    def test_threshold(self):
        vids = ch("a", [1000, 1000, 1000, 1000, 1000, 2500])
        self.assertEqual(find_outliers(vids, min_multiple=3.0), [])
        self.assertEqual(len(find_outliers(vids, min_multiple=2.0)), 1)


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement**

```python
# tools/pipeline/outliers.py
"""Outlier = a video with views >= min_multiple x the median of the SAME channel's other videos."""
from statistics import median


def find_outliers(videos, min_multiple=3.0, min_history=5):
    by_channel = {}
    for v in videos:
        by_channel.setdefault(v["channel"], []).append(v)
    out = []
    for vids in by_channel.values():
        if len(vids) < min_history:
            continue
        for v in vids:
            base = median([o["views"] for o in vids if o is not v])
            if base > 0 and v["views"] / base >= min_multiple:
                out.append({**v, "multiple": round(v["views"] / base, 2), "channelMedian": base})
    return sorted(out, key=lambda x: x["multiple"], reverse=True)
```

CLI addition in `main()` (before `job, wf = ctx.open(...)`), parser: `p = sub.add_parser("outliers"); p.add_argument("file"); p.add_argument("--min-multiple", type=float)`; handler:
```python
    if args.cmd == "outliers":
        from tools.pipeline.outliers import find_outliers
        _out(find_outliers(load_json(args.file), args.min_multiple or ctx.cfg["outlier_min_multiple"]))
        return 0
```
- [ ] **Step 4: Run, expect PASS** (3 OK). **Step 5: Commit** `"Pipeline: outlier finder"`.

### Task 7: Mode + variants

**Files:** Create `tools/pipeline/variants.py`; Modify `cli.py` (`mode`, `variants` commands); Test `tests/test_pipeline_variants.py`

**Interfaces:**
- Produces: `TRIAL_MIN_FOLLOWERS = 200`; `choose_mode(followers: int, professional: bool, public: bool) -> "trial"|"single"`; `plan_variants(hooks: list[{"text","score"}], captions: list[str], mode: str, n: int = 5, covers: list[str]|None = None) -> list[{"id","hook","caption","cover"}]` raising `ValueError` when fewer distinct hooks than needed. CLI: `mode --followers N [--professional] [--public]`; `variants <hooks.json> <captions.json> --mode M [--n N]`.

- [ ] **Step 1: Failing test**

```python
# tests/test_pipeline_variants.py
import unittest

from tools.pipeline.variants import choose_mode, plan_variants

HOOKS = [{"text": f"hook {i}", "score": s} for i, s in enumerate([60, 90, 70, 80, 55])]


class ModeTest(unittest.TestCase):
    def test_trial_needs_200_public_professional(self):
        self.assertEqual(choose_mode(200, True, True), "trial")
        self.assertEqual(choose_mode(199, True, True), "single")
        self.assertEqual(choose_mode(5000, False, True), "single")
        self.assertEqual(choose_mode(5000, True, False), "single")


class VariantsTest(unittest.TestCase):
    def test_trial_makes_five_best_first(self):
        got = plan_variants(HOOKS, ["c1", "c2"], "trial")
        self.assertEqual([v["id"] for v in got], ["v1", "v2", "v3", "v4", "v5"])
        self.assertEqual(got[0]["hook"], "hook 1")
        self.assertEqual(got[1]["caption"], "c2")

    def test_single_keeps_best_only(self):
        self.assertEqual(len(plan_variants(HOOKS, ["c"], "single")), 1)

    def test_duplicate_hooks_rejected(self):
        dup = [{"text": "same", "score": 90}] * 5
        with self.assertRaises(ValueError):
            plan_variants(dup, ["c"], "trial")


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement**

```python
# tools/pipeline/variants.py
"""Trial reels need a public professional Instagram account with 200+ followers
(Instagram Help Center, checked 20 Dec 2026). Otherwise post one version (single mode)."""

TRIAL_MIN_FOLLOWERS = 200


def choose_mode(followers, professional, public):
    return "trial" if professional and public and followers >= TRIAL_MIN_FOLLOWERS else "single"


def plan_variants(hooks, captions, mode, n=5, covers=None):
    ranked = sorted(hooks, key=lambda h: h["score"], reverse=True)
    distinct = list(dict.fromkeys(h["text"].strip() for h in ranked))
    count = n if mode == "trial" else 1
    if len(distinct) < count:
        raise ValueError(f"need {count} different hooks, got {len(distinct)}: write more before making versions")
    covers = covers or distinct
    return [{"id": f"v{i + 1}", "hook": text, "caption": captions[i % len(captions)], "cover": covers[i % len(covers)]}
            for i, text in enumerate(distinct[:count])]
```

CLI: parsers `p = sub.add_parser("mode"); p.add_argument("--followers", type=int, required=True); p.add_argument("--professional", action="store_true"); p.add_argument("--public", action="store_true")` and `p = sub.add_parser("variants"); p.add_argument("hooks"); p.add_argument("captions"); p.add_argument("--mode", required=True); p.add_argument("--n", type=int)`; handlers:
```python
    if args.cmd == "mode":
        from tools.pipeline.variants import choose_mode
        _out({"mode": choose_mode(args.followers, args.professional, args.public)})
        return 0
    if args.cmd == "variants":
        from tools.pipeline.variants import plan_variants
        _out(plan_variants(load_json(args.hooks), load_json(args.captions), args.mode, args.n or ctx.cfg["variants"]))
        return 0
```
- [ ] **Step 4: PASS (4 OK).** **Step 5: Commit** `"Pipeline: trial/single mode + variant specs"`.

### Task 8: Judge

**Files:** Create `tools/pipeline/judge.py`; Modify `cli.py` (`judge` command); Test `tests/test_pipeline_judge.py`

**Interfaces:**
- Produces: `SIGNALS = ("avgWatchSec", "sharesPerReach", "likesPerReach")`; `pick_winner(items: list[{"id", "metrics": {"reach","shares","likes","avgWatchSec"}}], min_reach: int = 100) -> {"winner": id|None, "ranking": [id], "points": {id: int}, "confident": bool, "reason": str}`. CLI: `judge <items.json> [--min-reach N]`.

- [ ] **Step 1: Failing test**

```python
# tests/test_pipeline_judge.py
import unittest

from tools.pipeline.judge import pick_winner


def item(i, reach, shares, likes, watch):
    return {"id": i, "metrics": {"reach": reach, "shares": shares, "likes": likes, "avgWatchSec": watch}}


class JudgeTest(unittest.TestCase):
    def test_leader_on_two_signals_wins_confidently(self):
        got = pick_winner([item("v1", 500, 20, 30, 9.0), item("v2", 500, 5, 60, 6.0), item("v3", 500, 4, 10, 5.0)])
        self.assertEqual(got["winner"], "v1")
        self.assertTrue(got["confident"])
        self.assertEqual(got["ranking"][-1], "v3")

    def test_low_reach_versions_not_eligible_and_not_confident(self):
        got = pick_winner([item("v1", 500, 20, 30, 9.0), item("v2", 40, 30, 30, 20.0)])
        self.assertEqual(got["winner"], "v1")
        self.assertFalse(got["confident"])

    def test_nothing_eligible(self):
        got = pick_winner([item("v1", 10, 1, 1, 1.0)])
        self.assertIsNone(got["winner"])

    def test_missing_signal_is_skipped_not_zero(self):
        a = {"id": "a", "metrics": {"reach": 300, "shares": 9, "likes": 9, "avgWatchSec": None}}
        b = {"id": "b", "metrics": {"reach": 300, "shares": 3, "likes": 3, "avgWatchSec": None}}
        self.assertEqual(pick_winner([a, b])["winner"], "a")


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement**

```python
# tools/pipeline/judge.py
"""Pick the winning version after 24 h using the same three signals as the results scorecard:
average watch time, shares per reach, likes per reach. Rank points per signal; tie -> more reach."""

SIGNALS = ("avgWatchSec", "sharesPerReach", "likesPerReach")


def _row(item):
    m = item.get("metrics") or {}
    reach = m.get("reach") or 0

    def per_reach(key):
        return m[key] / reach if reach and m.get(key) is not None else None

    return {"id": item["id"], "reach": reach, "avgWatchSec": m.get("avgWatchSec"),
            "sharesPerReach": per_reach("shares"), "likesPerReach": per_reach("likes")}


def pick_winner(items, min_reach=100):
    rows = [_row(i) for i in items]
    eligible = [r for r in rows if r["reach"] >= min_reach]
    if not eligible:
        return {"winner": None, "ranking": [], "points": {}, "confident": False,
                "reason": f"no version reached {min_reach} accounts yet: wait longer"}
    points = {r["id"]: 0 for r in eligible}
    leads = {r["id"]: 0 for r in eligible}
    for s in SIGNALS:
        ordered = sorted((r for r in eligible if r[s] is not None), key=lambda r: r[s], reverse=True)
        for rank, r in enumerate(ordered):
            points[r["id"]] += len(ordered) - rank
        if ordered:
            leads[ordered[0]["id"]] += 1
    ranking = sorted(eligible, key=lambda r: (points[r["id"]], r["reach"]), reverse=True)
    win = ranking[0]["id"]
    confident = leads[win] >= 2 and len(eligible) == len(rows)
    reason = f"{win} led {leads[win]} of {len(SIGNALS)} signals"
    if len(eligible) < len(rows):
        reason += f"; {len(rows) - len(eligible)} version(s) under {min_reach} reach were left out"
    return {"winner": win, "ranking": [r["id"] for r in ranking], "points": points,
            "confident": confident, "reason": reason}
```

CLI: `p = sub.add_parser("judge"); p.add_argument("file"); p.add_argument("--min-reach", type=int)`; handler:
```python
    if args.cmd == "judge":
        from tools.pipeline.judge import pick_winner
        _out(pick_winner(load_json(args.file), args.min_reach or ctx.cfg["judge_min_reach"]))
        return 0
```
- [ ] **Step 4: PASS (4 OK).** **Step 5: Commit** `"Pipeline: winner judge"`.

### Task 9: Instagram trial-reel request steps

**Files:** Create `tools/pipeline/ig_trial.py`; Modify `cli.py` (`ig-trial-steps`); Test `tests/test_pipeline_ig_trial.py`

**Interfaces:**
- Produces: `container_params(video_url: str, caption: str, trial: bool = True, graduation: str = "MANUAL", cover_url: str|None = None) -> dict`; `publish_steps(ig_user_id: str, params: dict) -> list[{"method","path","params"}]` — 3 steps: create container, check status (`fields=status_code`, repeat until `FINISHED`), publish (`creation_id` placeholder `{creation_id}` filled by the caller). CLI: `ig-trial-steps --user-id ID --video-url URL --caption-file F [--graduation G] [--single]`.
- Facts used (Phase 0 confirms; update here if Phase 0 says otherwise): `trial_params` = JSON string `{"graduation_strategy": "MANUAL"|"SS_PERFORMANCE"}`, only with `media_type=REELS`.

- [ ] **Step 1: Failing test**

```python
# tests/test_pipeline_ig_trial.py
import json
import unittest

from tools.pipeline.ig_trial import container_params, publish_steps


class IgTrialTest(unittest.TestCase):
    def test_trial_params_added(self):
        p = container_params("https://x/v.mp4", "hi")
        self.assertEqual(p["media_type"], "REELS")
        self.assertEqual(json.loads(p["trial_params"]), {"graduation_strategy": "MANUAL"})

    def test_single_has_no_trial(self):
        self.assertNotIn("trial_params", container_params("https://x/v.mp4", "hi", trial=False))

    def test_bad_graduation(self):
        with self.assertRaises(ValueError):
            container_params("https://x/v.mp4", "hi", graduation="AUTO")

    def test_three_steps_in_order(self):
        steps = publish_steps("123", {"media_type": "REELS"})
        self.assertEqual([s["path"] for s in steps], ["/123/media", "/{creation_id}", "/123/media_publish"])
        self.assertEqual(steps[2]["params"], {"creation_id": "{creation_id}"})


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement**

```python
# tools/pipeline/ig_trial.py
"""Instagram (trial) reel publishing as plain request steps. The caller sends them through its route:
Composio COMPOSIO_PROXY_EXECUTE on the connected account, or the Graph API with its own token.
Never call this without the user's yes for these exact posts."""
import json

GRADUATIONS = ("MANUAL", "SS_PERFORMANCE")


def container_params(video_url, caption, trial=True, graduation="MANUAL", cover_url=None):
    params = {"media_type": "REELS", "video_url": video_url, "caption": caption}
    if cover_url:
        params["cover_url"] = cover_url
    if trial:
        if graduation not in GRADUATIONS:
            raise ValueError(f"graduation must be one of {GRADUATIONS}")
        params["trial_params"] = json.dumps({"graduation_strategy": graduation})
    return params


def publish_steps(ig_user_id, params):
    return [
        {"method": "POST", "path": f"/{ig_user_id}/media", "params": params,
         "note": "returns {id}: that id is creation_id"},
        {"method": "GET", "path": "/{creation_id}", "params": {"fields": "status_code"},
         "note": "repeat every 10 s until status_code is FINISHED; ERROR -> stop and report"},
        {"method": "POST", "path": f"/{ig_user_id}/media_publish", "params": {"creation_id": "{creation_id}"},
         "note": "returns the media id"},
    ]
```

CLI: parser `p = sub.add_parser("ig-trial-steps"); p.add_argument("--user-id", required=True); p.add_argument("--video-url", required=True); p.add_argument("--caption-file", required=True); p.add_argument("--graduation"); p.add_argument("--single", action="store_true")`; handler:
```python
    if args.cmd == "ig-trial-steps":
        from tools.pipeline.ig_trial import container_params, publish_steps
        caption = Path(args.caption_file).read_text(encoding="utf-8")
        params = container_params(args.video_url, caption, trial=not args.single,
                                  graduation=args.graduation or ctx.cfg["trial_graduation"])
        _out(publish_steps(args.user_id, params))
        return 0
```
- [ ] **Step 4: PASS (4 OK).** **Step 5: Commit** `"Pipeline: Instagram trial-reel request steps"`.

### Task 10: Health + results log

**Files:** Create `tools/pipeline/health.py`; Modify `cli.py` (`health`, `log` commands); Test `tests/test_pipeline_health.py`

**Interfaces:**
- Consumes: job dict shape (Task 2); `J.record` for the `log` command.
- Produces: `agent_health(jobs: list[dict]) -> list[{"agent","runs","avgScore","roundsPerRun","keptBest"}]` sorted worst first (most `keptBest`, then lowest `avgScore`); `log_line(job: dict, now_iso: str) -> dict` with `job, workflow, topic, winner, published, crossPosts, findings, commit, loggedAt`. CLI `health` (reads every job) and `log <job-id>` (appends `log_line` to `results_log`, then records agent `log` with `{"log_id": "<job-id>"}`).

- [ ] **Step 1: Failing test**

```python
# tests/test_pipeline_health.py
import unittest

from tools.pipeline.health import agent_health, log_line


def job(hist):
    return {"id": "j", "workflow": "w", "data": {"topic": "t", "winner": {"variantId": "v2"}}, "history": hist}


class HealthTest(unittest.TestCase):
    def test_worst_agent_first(self):
        jobs = [job({"script": {"rounds": [{"score": 6}, {"score": 7}, {"score": 7}], "result": "kept_best"},
                     "research": {"rounds": [{"score": 9}], "result": "pass"}})]
        rows = agent_health(jobs)
        self.assertEqual(rows[0]["agent"], "script")
        self.assertEqual(rows[0]["roundsPerRun"], 3.0)
        self.assertEqual(rows[1]["avgScore"], 9.0)

    def test_log_line(self):
        line = log_line(job({}), "2026-12-21T10:00:00+00:00")
        self.assertEqual((line["topic"], line["winner"]["variantId"]), ("t", "v2"))


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement**

```python
# tools/pipeline/health.py
"""How each agent is doing across all jobs (feeds the improve-system workflow) + the results log line."""


def agent_health(jobs):
    stats = {}
    for j in jobs:
        for agent, h in j.get("history", {}).items():
            s = stats.setdefault(agent, {"runs": 0, "rounds": 0, "kept": 0, "scores": []})
            s["runs"] += 1 if "result" in h else 0
            s["rounds"] += len(h.get("rounds", []))
            s["kept"] += 1 if h.get("result") == "kept_best" else 0
            s["scores"] += [r["score"] for r in h.get("rounds", []) if r.get("score") is not None]
    rows = [{"agent": a,
             "runs": s["runs"],
             "avgScore": round(sum(s["scores"]) / len(s["scores"]), 1) if s["scores"] else None,
             "roundsPerRun": round(s["rounds"] / s["runs"], 1) if s["runs"] else None,
             "keptBest": s["kept"]} for a, s in stats.items()]
    return sorted(rows, key=lambda r: (-r["keptBest"], r["avgScore"] if r["avgScore"] is not None else 99))


def log_line(job, now_iso):
    d = job.get("data", {})
    return {"job": job["id"], "workflow": job["workflow"], "topic": d.get("topic"), "winner": d.get("winner"),
            "published": d.get("published"), "crossPosts": d.get("cross_posts"), "findings": d.get("findings"),
            "commit": d.get("commit"), "loggedAt": now_iso}
```

CLI: `sub.add_parser("health")` and `sub.add_parser("log").add_argument("job")`; handlers (place `health` before `ctx.open`, `log` after it):
```python
    if args.cmd == "health":
        from tools.pipeline.health import agent_health
        _out(agent_health([J.load(p) for p in Path(ctx.cfg["jobs_dir"]).glob("*/job.json")]))
        return 0
```
```python
    if args.cmd == "log":
        from tools.pipeline.health import log_line
        line = log_line(job, datetime.now(timezone.utc).isoformat(timespec="seconds"))
        Path(ctx.cfg["results_log"]).parent.mkdir(parents=True, exist_ok=True)
        with open(ctx.cfg["results_log"], "a", encoding="utf-8") as f:
            f.write(json.dumps(line, ensure_ascii=False) + "\n")
        result = {"decision": J.record(job, wf, ctx.registry, "log", {"log_id": job["id"]})}
        J.save(job, ctx.job_path(args.job))
        result["next"] = J.next_action(job, wf, ctx.registry)
        _out(result)
        return 0
```
- [ ] **Step 4: PASS (2 OK) + full suite** `python -m unittest discover -s tests -v`. **Step 5: Commit** `"Pipeline: agent health + results log"`.

---

### Task 11: Preset registry (public `select` + the user's private presets)

**Files:** Create `tools/pipeline/presets.py`, `pipeline/presets.json`; Modify `cli.py` (`presets` command); Test `tests/test_pipeline_presets.py`

**Interfaces:**
- Produces: `load_presets(root: Path, cfg: dict) -> dict[str, dict]` — public registry merged with `cfg["presets_file"]` when set and present (private entries win on the same name); `check_camera(presets: dict, name: str, camera: str) -> list[str]` (errors). Preset entry shape: `{"skill": str|null, "notes": str|null, "cameras": ["faceless"|"facecam"], "description": str}`. CLI: `presets` prints the merged registry.

- [ ] **Step 1: Failing test**

```python
# tests/test_pipeline_presets.py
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
            {"select": {"skill": "sos-select", "notes": None, "cameras": ["faceless", "facecam"], "description": "d"}}))

    def tearDown(self):
        self.tmp.cleanup()

    def test_public_only(self):
        self.assertEqual(list(load_presets(self.root, {})), ["select"])

    def test_private_merged_and_wins(self):
        extra = self.root / "mine.json"
        extra.write_text(json.dumps({"paper-star": {"skill": None, "notes": "x/LESSONS.md", "cameras": ["facecam"], "description": "p"},
                                     "select": {"skill": None, "notes": "my/LESSONS.md", "cameras": ["faceless", "facecam"], "description": "mine"}}))
        got = load_presets(self.root, {"presets_file": str(extra)})
        self.assertEqual(sorted(got), ["paper-star", "select"])
        self.assertEqual(got["select"]["notes"], "my/LESSONS.md")

    def test_camera_check(self):
        p = load_presets(self.root, {})
        self.assertEqual(check_camera(p, "select", "faceless"), [])
        self.assertIn("unknown preset", check_camera(p, "nope", "faceless")[0])
        p["select"]["cameras"] = ["faceless"]
        self.assertIn("has no facecam mode", check_camera(p, "select", "facecam")[0])


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement**

```python
# tools/pipeline/presets.py
"""Video presets: the public registry (pipeline/presets.json) + an optional private file named in the config."""
import json
from pathlib import Path


def _read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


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
        return [f"preset '{name}' has no {camera} mode"]
    return []
```

`pipeline/presets.json`:
```json
{
  "select": {
    "skill": "sos-select",
    "notes": null,
    "cameras": ["faceless", "facecam"],
    "description": "Dark grid explainer: word-by-word captions with a blue selection box on the key word, real app UI, snappy object moves, slow camera drift."
  }
}
```
CLI: `sub.add_parser("presets")`; handler (before `ctx.open`):
```python
    if args.cmd == "presets":
        from tools.pipeline.presets import load_presets
        _out(load_presets(ctx.root, ctx.cfg))
        return 0
```
- [ ] **Step 4: PASS (3 OK).** **Step 5: Commit** `"Pipeline: preset registry"`.

### Task 12: YouTube slot for a fresh video (the user's 10 Dec rule)

**Files:** Create `tools/pipeline/yt_slot.py`; Modify `cli.py` (`yt-slot`); Test `tests/test_pipeline_yt_slot.py`

**Interfaces:**
- Rule (docs/status/accounts.md, 10 Dec): approved before 16:00 IST -> 18:00 IST the same day, else the next day; max 1 fresh video a day; fresh beats any repost (the card moves the repost).
- Produces: `IST`, `fresh_slot(approved_at: datetime, taken: list[datetime]) -> datetime` (aware, IST). CLI: `yt-slot --approved-at ISO [--taken file.json]` (file = JSON list of ISO times of FRESH videos already scheduled) -> `{"slot": ISO}`.

- [ ] **Step 1: Failing test**

```python
# tests/test_pipeline_yt_slot.py
import unittest
from datetime import datetime, timezone

from tools.pipeline.yt_slot import IST, fresh_slot


def utc(*a):
    return datetime(*a, tzinfo=timezone.utc)


class YtSlotTest(unittest.TestCase):
    def test_before_cutoff_same_day(self):       # 10:00 UTC = 15:30 IST
        self.assertEqual(fresh_slot(utc(2026, 12, 20, 10, 0), []), datetime(2026, 12, 20, 18, 0, tzinfo=IST))

    def test_after_cutoff_next_day(self):        # 11:00 UTC = 16:30 IST
        self.assertEqual(fresh_slot(utc(2026, 12, 20, 11, 0), []), datetime(2026, 12, 21, 18, 0, tzinfo=IST))

    def test_one_fresh_video_a_day(self):
        taken = [datetime(2026, 12, 21, 18, 0, tzinfo=IST)]
        self.assertEqual(fresh_slot(utc(2026, 12, 20, 11, 0), taken), datetime(2026, 12, 22, 18, 0, tzinfo=IST))


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement**

```python
# tools/pipeline/yt_slot.py
"""YouTube slot for a FRESH video (user rule, 10 Dec 2026): approved before 16:00 IST -> 18:00 IST same day,
else next day; max one fresh video a day. Reposts never block a fresh video (the caller moves them)."""
from datetime import datetime, time, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))
CUTOFF = time(16, 0)
SLOT = time(18, 0)


def fresh_slot(approved_at, taken):
    local = approved_at.astimezone(IST)
    day = local.date() if local.time() < CUTOFF else local.date() + timedelta(days=1)
    busy = {t.astimezone(IST).date() for t in taken}
    while day in busy:
        day += timedelta(days=1)
    return datetime.combine(day, SLOT, tzinfo=IST)
```
CLI: `p = sub.add_parser("yt-slot"); p.add_argument("--approved-at", required=True); p.add_argument("--taken")`; handler (before `ctx.open`):
```python
    if args.cmd == "yt-slot":
        from tools.pipeline.yt_slot import fresh_slot
        taken = [datetime.fromisoformat(t) for t in (load_json(args.taken) if args.taken else [])]
        _out({"slot": fresh_slot(datetime.fromisoformat(args.approved_at), taken).isoformat()})
        return 0
```
- [ ] **Step 4: PASS (3 OK) + full suite.** **Step 5: Commit** `"Pipeline: YouTube fresh-video slot"`; then in `docs/status/accounts.md` replace the "yt_slot.py NOT yet built" line with "built as `tools/pipeline/yt_slot.py` (20 Dec plan, Task 12)" in the same commit once the task is done.

---

## Phase 4 — The public SELECT preset skill (the only video skill in the public repo)

### Task 13: `sos-select` skill (engine + words + STT + example + stills)

**Files:**
- Create: `.claude/skills/sos-select/SKILL.md`
- Create: `.claude/skills/sos-select/kit/select.js`, `kit/select.css` (copied from `C:\Projects\prompt-guy\knowledge\gznl-house\presets\select\kit\`, with the comment "Numbers from ref4 (presets/_learning/ref4.md)" replaced by "Timing numbers measured from reference reels")
- Create: `.claude/skills/sos-select/kit/words.py` (refactor of the private `words.py` into an importable `phrases()` + CLI; same rules)
- Create: `.claude/skills/sos-select/kit/stt.py` (word clock: ElevenLabs Scribe v2 with `ELEVENLABS_API_KEY`, else faster-whisper `word_timestamps=True`; both write `{"words": [{"type": "word", "text", "start", "end"}]}`)
- Create: `.claude/skills/sos-select/kit/example-scenes.js` (NEW neutral 20 s example: "3 free tools that read PDFs for you" — anchor UI card, one card flip, one leader label, one counter WITHOUT a number; no client, no character, no names)
- Create: `.claude/skills/sos-select/kit/index.html` (HyperFrames composition shell loading select.css, words.js, select.js, scenes.js, voice audio)
- Modify: `.claude/skills/sos-select` is listed in `.claude-plugin/plugin.json`
- Test: `tests/test_select_words.py`

**Not copied (private, never in this repo):** `sfx/` (his picks), `character.js` + `env.py` (v1 stays faceless/cut-out-free for the public; face-cam = the user's cut-out video placed as a layer, described in SKILL.md without his tools), `example-scenes.js` (client reel), `_learning/ref*.md`, the LESSONS log.

**Interfaces:**
- Produces: `words.phrases(stt: dict, fix: dict|None = None) -> list[list[{"w","s","e","box"?}]]`; CLI `python .claude/skills/sos-select/kit/words.py STT.json OUT.js [--fix fix.json]` writes `window.WORDS=...;`. `stt.py AUDIO OUT.json [--language xx]`.

- [ ] **Step 1: Failing test**

```python
# tests/test_select_words.py
import importlib.util
import unittest
from pathlib import Path

SPEC = importlib.util.spec_from_file_location(
    "select_words", Path(__file__).resolve().parent.parent / ".claude" / "skills" / "sos-select" / "kit" / "words.py")
words = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(words)


def stt(*items):
    return {"words": [{"type": "word", "text": t, "start": s, "end": e} for t, s, e in items]}


class PhrasesTest(unittest.TestCase):
    def test_breaks_on_gap_and_punctuation(self):
        got = words.phrases(stt(("This", 0, .2), ("is", .2, .3), ("fast.", .3, .6), ("Next", 1.2, 1.4)))
        self.assertEqual([[w["w"] for w in p] for p in got], [["This", "is", "fast."], ["Next"]])

    def test_max_four_words(self):
        got = words.phrases(stt(*[(f"w{i}", i * .1, i * .1 + .09) for i in range(6)]))
        self.assertEqual([len(p) for p in got], [4, 2])

    def test_one_box_per_phrase(self):
        got = words.phrases(stt(("free", 0, .2), ("tools", .2, .4), ("free", .4, .6)), {"box": ["free"]})
        self.assertEqual([w.get("box") for w in got[0]], [1, None, None])

    def test_replace_and_drop(self):
        got = words.phrases(stt(("claud", 0, .2), ("umm", .2, .3)), {"replace": {"claud": "Claude"}, "drop": ["umm"]})
        self.assertEqual([[w["w"] for w in p] for p in got], [["Claude"]])


if __name__ == "__main__":
    unittest.main()
```

- [ ] **Step 2: Run, expect FAIL** (no file).
- [ ] **Step 3: Write `kit/words.py`** — same rules as the private file (phrase 1-4 words; break on `.?,!` or gap > 0.30 s or > `max_chars` (22); max ONE box per phrase; `replace`, `drop`, `glue`), as a function:

```python
"""SELECT preset - voice word times -> caption phrases (words.js).
usage: python words.py STT.json OUT.js [--fix fix.json]
fix.json: {"replace": {"claud": "Claude"}, "box": ["free", "two words"], "drop": ["umm"], "glue": [], "max_chars": 22}
Rules: phrase = 1-4 words; break on . ? , ! or a gap > 0.30 s or > max_chars; max ONE box per phrase."""
import json
import re
import sys


def bare(s):
    return re.sub(r"[\"'.,?!]", "", s).lower()


def phrases(stt, fix=None):
    fix = fix or {}
    rep, drop, glue = fix.get("replace", {}), set(fix.get("drop", [])), set(fix.get("glue", []))
    boxes = [b.split() for b in fix.get("box", [])]
    maxc = fix.get("max_chars", 22)
    ws = []
    for w in stt["words"]:
        if w.get("type") != "word":
            continue
        txt = w["text"].strip('"')
        for a, b in rep.items():
            txt = txt.replace(a, b)
        if bare(txt) in drop or not bare(txt):
            continue
        if ws and bare(txt) in glue:
            ws[-1]["w"] += "-" + txt
            ws[-1]["e"] = round(w["end"], 3)
            continue
        ws.append({"w": txt, "s": round(w["start"], 3), "e": round(w["end"], 3)})
    out, cur = [], []
    for w in ws:
        if cur:
            gap = w["s"] - cur[-1]["e"]
            chars = sum(len(x["w"]) + 1 for x in cur) + len(w["w"])
            if gap > 0.30 or chars > maxc or len(cur) >= 4 or re.search(r"[.?,!]$", cur[-1]["w"]):
                out.append(cur)
                cur = []
        cur.append(w)
    if cur:
        out.append(cur)
    for p in out:                      # max ONE box per phrase: the first matching word wins
        for i in range(len(p)):
            hit = next((b for b in boxes
                        if [bare(x["w"]).split("-")[0] for x in p[i:i + len(b)]] == [bare(x) for x in b]), None)
            if hit:
                p[i]["box"] = len(hit)
                break
    return out


def main(argv):
    stt = json.load(open(argv[1], encoding="utf-8"))
    fix = json.load(open(argv[argv.index("--fix") + 1], encoding="utf-8")) if "--fix" in argv else None
    ps = phrases(stt, fix)
    open(argv[2], "w", encoding="utf-8").write("window.WORDS=" + json.dumps(ps, ensure_ascii=False) + ";")
    for p in ps:
        print(f'{p[0]["s"]:6.2f}  ' + " ".join(f'[{x["w"]}]' if x.get("box") else x["w"] for x in p))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
```

- [ ] **Step 4: Run, expect PASS (4 OK).**
- [ ] **Step 5: Write `kit/stt.py`**: argparse `audio out [--language]`; if `ELEVENLABS_API_KEY` -> POST `https://api.elevenlabs.io/v1/speech-to-text` multipart (`model_id=scribe_v2`, `timestamps_granularity=word`, optional `language_code`), keep `words` of type `word`; else `from faster_whisper import WhisperModel` (`small`, `word_timestamps=True`) -> same shape. Reuse the multipart code pattern of `tools/sos/deepdive.py` `elevenlabs()` (stdlib urllib). No test (network); smoke-run on a 5 s clip in Step 8.
- [ ] **Step 6: Copy engine + write example + index.html.** Copy `select.js`/`select.css`; change only the ref4 comment. `example-scenes.js` uses only `SEL.scene`, `SEL.cam`, `SEL.snap`, `SEL.leader` and plain DOM ids declared in `index.html`.
- [ ] **Step 7: Write `SKILL.md`** (frontmatter `name: sos-select`, description: "Build a short vertical explainer video in the SELECT style — dark grid, word-by-word captions with a blue selection box on the key word, real app UI cards, snappy object moves and slow camera drift — with HyperFrames. Faceless (voice only) or with a cut-out of the speaker. Use when the pipeline's preset is `select` or the user asks for a SELECT reel."). Body: 1) the look (ground #0a090e + faint square grid; caption track top y ~19% inside the safe box y >= 269 px @1080x1920; current word bold white, past words grey, 2 f blur-in; ONE selection box per phrase on the info word: handles f+1, lines f+2, full f+3, navy fill f+4; colour roles white objects / gold value / blue attention / red wrong; no title cards, stock icons, shake, glitch or flash); 2) motion numbers (entries 3-4 f power4.inOut + small back.out settle; flings 8-15 f power1.in; camera push x1.07-1.2 + roll 2-4° per long shot, pan <= 60 px per shot; hook ~5 changes in the first 3 s; ~14 changes/min; fill holds with content motion like typing, not camera); 3) rules (never invent numbers in counters; real UI only, faithful to the current app; picture follows the voice clock; captions word-by-word on the voice); 4) build steps: `stt.py` -> `words.py --fix` -> write `scenes.js` from `example-scenes.js` patterns -> stills (`npx hyperframes` snapshot at the beat times, or headless Chrome `?t=`) -> contact sheet -> user OK -> ONE `npx hyperframes render` (command from Phase 0 Step 4) -> -14 LUFS mix; 5) face-cam: place the speaker's cut-out video as a layer standing bottom-left (scale ~.47, body to the bottom edge, side fades 16%/84%), never full-frame and never in a small rounded card; 6) "Improve one axis every video" + where to log it (`pipeline/lessons/select.md`); 7) sounds: bring your own (light UI ticks on builds, a typing sound under caption words with slight pitch variation, soft bed under the voice); none are bundled.
- [ ] **Step 8: Proof** — run the example end to end on a 20 s free TTS or self-recorded voice: stt -> words -> stills -> one render; check captions inside the safe box on 3 stills. Save nothing large in git (renders go to `jobs/`).
- [ ] **Step 9: Privacy check** — `grep -rniE "vakkachan|skillmerce|gznl|gazni|ref4|C:\\\\|api_key=" .claude/skills/sos-select` -> no hits.
- [ ] **Step 10: Commit** `"sos-select: public SELECT preset skill"`.

## Phase 5 — Orchestrator skill + public package

### Task 14: `sos-pipeline` skill

**Files:** Create `.claude/skills/sos-pipeline/SKILL.md`; Modify `.claude-plugin/plugin.json` (add `./.claude/skills/sos-pipeline` and `./.claude/skills/sos-select`; version `0.2.0`; description adds "mix-and-match agent pipeline + SELECT video preset"). Test: `tests/test_plugin.py` passes.

- [ ] **Step 1: Write the skill**

````markdown
---
name: sos-pipeline
description: Run the Social OS agent pipeline — research -> pick -> script -> film or voice -> word clock -> preset storyboard -> one render -> cover -> package -> publish -> cross-post -> results after 24 h -> lessons — or any mix of those agents (a workflow). Use on "pipeline", "run <workflow>", "make a reel on <topic>", "daily reel", "faceless reel", "from this video", "just make the video", "test hooks", "improve the system / the preset", in the scheduled run ("tick"), or "pipeline setup" for a new user.
---
**Rules:** `RULES.md` wins over any outside skill. Read `LESSONS.md` first (once per session).
**Skills rule:** each agent card names its skills; load them before that agent works; a better installed skill -> use it and add it to `SKILLS.md`.
**Learning rule:** any correction, failed step or waste -> `sos-learn` in the same turn.
**Approval rule:** nothing is posted without the user's yes for those exact posts; a decision in chat counts (chat = done).
**Cost rule:** each agent runs as a fresh subagent with only its card + inputs (never this whole chat); images <= 1000 px; videos are judged from contact sheets, never full files.

CLI = `python -m tools.pipeline.cli` (JSON). Workflows `pipeline/workflows/`, agents `pipeline/agents.json` + `pipeline/agents/`, presets `cli presets`.

## Mode: run
1. Pick the workflow from the ask: "daily reel" -> `daily-reel`; topic + I'll film -> `facecam-reel`; topic, no camera -> `faceless-reel`;
   a recorded file + script -> `from-video`; "just make the video" -> `make-video`; "what should I post" -> `ideas`;
   "test hooks" -> `ab-test`; "improve the system" or "improve <preset>" -> `improve-system` (`--seed focus=<preset>`).
   A custom mix ("just script and storyboard") -> write `pipeline/workflows/<short-name>.json`, run `validate`; its errors name the missing seed -> ask only for that.
2. `new <workflow> --seed k=v ...` (config `defaults` fill account/preset/camera/niche).
3. Loop on `next <job>`:
   - `run`: **maker** = Agent tool with `model` from the action (`human` -> ask the user as the card says; `code` -> run the card's command); prompt = card + `inputs` + `feedback` + "return ONLY the Output JSON". **critic** (when `pass_score`) = a SEPARATE Agent call with `critic_model`, the card's checklist + the output (+ contact sheet for video) + "score 0-10 with points per line and ONE fix note; JSON {score, notes}". Then `record <job> <agent> --output f --score S --notes N`; `retry` -> loop.
   - `waiting`: show exactly what waits (topics / script / stills / post / winner) in one short message with one question. Yes or pick -> `approve [--edits]`; changes -> `reject --notes`.
   - `sleeping`: say when it wakes in plain words and stop; the daily run picks it up.
   - `done`: show the win plainly (what posted, where, the 24 h verdict, the lesson saved).
## Mode: tick (scheduled run, inside sos-inbox)
`list --due` -> run each due job until it waits or sleeps. Never post in a scheduled run unless that job already holds the user's yes for those exact posts.
## Mode: setup (new public user)
Copy `pipeline.config.example.json` -> `pipeline.config.json`; ask one at a time: niche; platforms; camera or faceless; how to post (manual / own Instagram token / Composio). Then `validate facecam-reel` must print ok, and a dry run of `script-only` end to end.
````

- [ ] **Step 2:** plugin.json edits. **Step 3:** `python -m unittest tests.test_plugin -v` OK. **Step 4: Commit** `"Pipeline: sos-pipeline orchestrator skill"`.

### Task 15: Daily tick + public README + docs

**Files:** Modify `.claude/skills/sos-inbox/SKILL.md` (one step after message handling: "Pipeline: run `sos-pipeline` Mode tick."); Create `pipeline/README.md`, `pipeline/lessons/select.md` (empty log with a header); Modify `README.md` (section "Agent pipeline"), `SYSTEM.md` (one row + one line under the diagram), `SKILLS.md` (sos-pipeline, sos-select, talking-head-recut, embedded-captions, hyperframes, canvas-design: where used).

- [ ] **Step 1: `pipeline/README.md`**: what it is (diagram of the default chain in a code block), the 10 workflows table, "mix your own" (3-line JSON + `validate`), presets (`select` ships; add your own by writing a skill + one entry in your private presets file), quick start (clone, open in Claude Code, say "pipeline setup", then "make a faceless reel on <topic>"), requirements (Claude Code, Python 3.10+, ffmpeg, Node for HyperFrames + its install line from Phase 0; optional ElevenLabs key; Instagram professional account; 200+ followers for trial reels), approvals (nothing posts without your yes), the critic loop (separate critic, 8/10, first try + 2 fixes, video judged on stills before the single render), cost (runs on your Claude plan; no paid tool needed), licence MIT.
- [ ] **Step 2:** the other doc edits. **Step 3:** full suite OK.
- [ ] **Step 4: Dry run proof** — no config: `new script-only --seed topic="free tools that read PDFs"` and run it through the skill (one script round + critic, approve in chat) -> `next` = done. Delete that job folder (git-ignored).
- [ ] **Step 5: Commit + push** `"Pipeline: daily tick, public README, docs"`.

## Phase 6 — Wire it into the user's system (private side)

### Task 16: The user's config, private presets file, notes
- [ ] **Step 1:** `private/pipeline/config.json` (copied to repo root as git-ignored `pipeline.config.json`): `{"jobs_dir": "<abs>/private/pipeline/jobs", "results_log": "<abs>/private/pipeline/results.jsonl", "presets_file": "<abs>/private/pipeline/presets.json", "stt": "elevenlabs", "publish_route": "composio", "dm_route": "porotta", "cover_notes": "C:/Projects/prompt-guy/knowledge/cover-toolbox.md", "outlier_min_multiple": 3.0, "judge_min_reach": 100, "variants": 5, "trial_graduation": "MANUAL", "defaults": {"preset": "select", "camera": "faceless", "niche": "<new account niche>", "account": "<new account id>"}}`.
- [ ] **Step 2:** `private/pipeline/presets.json`: `select` -> `{"skill": null, "notes": "C:/Projects/prompt-guy/knowledge/gznl-house/presets/select/LESSONS.md", "cameras": ["faceless", "facecam"]}` (his full preset with SFX picks, character, cut-out tools wins over the public one), plus `dark`, `light`, `studio` (kit `reel.py`, `K/README.md`), `paper-star`, `orbit` (their LESSONS.md paths, cameras from each file).
- [ ] **Step 3: Notes that this change makes wrong (fix each, same session):** `sos-studio` SKILL.md line 8 add "Pipeline jobs build video with the chosen preset (user, 20 Dec); this rule covers Studio prompt jobs"; `engine/create/README.md` same line; `C:\Projects\prompt-guy\knowledge\gznl-house\presets\select\LESSONS.md` section 4b add "public copy = social-os `.claude/skills/sos-select` (engine + words only; keep both engines in step when the engine changes)"; `docs/status/accounts.md` yt_slot line; `docs/status/pipeline.md`; CLAUDE.md "Where we are / Next".
- [ ] **Step 4:** commit + push both repos (and prompt-guy).

## Phase 7 — First real run on a NEW account (the proof)

### Task 17: New account
- [ ] **Step 1 (the user decides):** niche + handle. Ask once: "What is the new account about, and what handle do you want?"
- [ ] **Step 2 (the user, ~10 min, numbered steps Claude gives):** create it in the Instagram app -> Settings -> Account type and tools -> Switch to professional -> Creator -> keep Public -> connect in Composio (Claude sends the link from `COMPOSIO_MANAGE_CONNECTIONS`) -> Porotta connect if DM automations are wanted.
- [ ] **Step 3:** `sos-account` (private folder, dashboard record, voice from his answers); claim an unclaimed cover family in `cover-families.md`; set `defaults.account/niche` in the private config.

### Task 18: First reel through the pipeline (SELECT)
- [ ] **Step 1:** `ideas` (research + pick); the user picks in chat.
- [ ] **Step 2:** `faceless-reel` (or `facecam-reel` if he wants to film) with `preset=select`; run through the skill. The user's steps: approve script, record voice (or film), OK stills, yes to post.
- [ ] **Step 3: Done when:** job `done`; reel live on Instagram + YouTube slot set; results line after 24 h; lesson in the SELECT LESSONS log + `pipeline/lessons/select.md` (public-safe line); `cli health` shows every agent with a score. Every correction -> `sos-learn` + card fix.

## Phase 8 — A/B hooks when the account can trial

### Task 19: Trial switch-on
- [ ] **Step 1:** when `followers_count >= 200` (read in `variants`), offer once: "The account can now test hooks on non-followers. Want the next reel as an A/B test (5 hooks)?" Yes -> `ab-test` after `make-video`. The first trial run doubles as the API test (forum risk): if trials don't reach non-followers, set `variants: 1` and note it in `docs/status/pipeline.md`.

## Phase 9 — Self-improvement loops

### Task 20: `improve-system` + `improve <preset>`
- [ ] **Step 1:** first `improve-system` run by hand; done when build commit + `tests_passed: true` + log line + one-line "what changed and why" to the user.
- [ ] **Step 2:** after every 3 reels in a preset, `improve-system --seed focus=<preset>` (audit reads that preset's lessons + last proofs; the change lands in the preset's code or LESSONS).
- [ ] **Step 3:** weekly Sunday cloud run for `improve-system` via `sos-schedules` — a settings change, ask exactly: "Want me to add a weekly Sunday run that improves one thing in Social OS?"

## Phase 10 — Optional (only if the user asks)
- Dashboard "Pipeline" panel (jobs + waiting step; follow `docs/status/dashboard.md` cheap-edit rules).
- GitHub Actions running the unittest suite on push (free for public repos).
- More public presets (each must be his own design with no third-party refs/assets inside).

---

## Self-review (v2, 20 Dec 2026)
- Spec coverage: his real chain (T4-5: research reuses the daily brief, pick, script, voice/record, cut, storyboard gate, one render, cover family, package + DM, publish, crosspost with yt_slot, results 24 h, learn into preset LESSONS), mix-and-match + custom workflows (T1, T4, T14), critic loop first+2 fixes (T2, T4 test), stills-before-render (T4 test), timers (T2, T15 tick), presets public+private (T11, T13, T16), public = pipeline + SELECT only (T13 privacy grep, T16 private files), A/B optional (T7-9, T19), improve loops (T5, T20), new account (T17-18), facts (T0).
- Placeholders: none; tunable starting values are config keys.
- Names consistent: `find_outliers`, `choose_mode`, `plan_variants`, `pick_winner`, `container_params`, `publish_steps`, `agent_health`, `log_line`, `load_presets`, `check_camera`, `fresh_slot`, `phrases`; variants writes `test_mode` (CLI `mode` command prints `{"mode": ...}`, the card stores it as `test_mode`).
