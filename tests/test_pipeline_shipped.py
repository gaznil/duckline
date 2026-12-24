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



class GuardFenceTest(unittest.TestCase):
    """The maker guard is stricter than a deny list: fail closed, pipeline CLI by allow list."""
    GUARD = ROOT / "tools" / "pipeline" / "maker_guard.py"

    def run_guard(self, stdin):
        return subprocess.run([sys.executable, str(self.GUARD)], input=stdin, capture_output=True)

    def bash(self, cmd):
        from tools.pipeline import maker_guard as G
        return G.verdict({"tool_name": "Bash", "tool_input": {"command": cmd}})

    def test_fails_closed(self):
        for bad in (b"not json", b"", b"[1]", b"\xff\xfe{", b"{}",
                    b'{"tool_name": "Bash"}', b'{"tool_name": "Bash", "tool_input": {}}',
                    b'{"tool_name": "Bash", "tool_input": {"command": 5}}',
                    b'{"tool_name": "Write", "tool_input": {"content": "x"}}',
                    b'{"tool_name": "Edit", "tool_input": "job"}'):
            done = self.run_guard(bad)
            self.assertEqual(done.returncode, 2, bad)
            self.assertTrue(done.stderr.strip(), bad)

    def test_non_latin_text_is_read_as_utf8(self):
        ev = {"tool_name": "Write", "tool_input": {"file_path": "jobs/j/a.js", "content": "\u00c1\u010f\u4e0d"}}
        self.assertEqual(self.run_guard(json.dumps(ev, ensure_ascii=False).encode("utf-8")).returncode, 0)

    def test_pipeline_cli_is_an_allow_list(self):
        for cmd in ("cli --root x approve j script", "cli approve j script", "cli reject j script --notes n",
                    "cli record j script --output o.json", "cli style j calm", "cli new script-only",
                    "cli package j", "cli release j", "cli send-plan j", "cli video-prep j", "cli next j",
                    "cli later-command j", "cli --root x presets", "cli presets-x", "cli",
                    "cli presets && python -m tools.pipeline.cli sent j --target x --status posted"):
            self.assertIsNotNone(self.bash("python -m tools.pipeline." + cmd), cmd)
        for cmd in ("python tools/pipeline/cli.py approve j script", r"python tools\pipeline\cli.py style j calm",
                    'python -m "tools.pipeline.cli" approve j script', "python -m tools.pipeline.cli 'approve' j s",
                    "python -m Tools.Pipeline.CLI APPROVE j s", "cd tools && python -m pipeline.cli cancel j",
                    "python -m tools.pipeline.cli\napprove j s"):
            self.assertIsNotNone(self.bash(cmd), cmd)
        for cmd in ("python -m tools.pipeline.cli presets", "python -m tools.pipeline.cli where j",
                    "python -m tools.pipeline.cli winners --agent script --account a",
                    "python -m tools.pipeline.cli check j script --output o.json",
                    r"python tools\pipeline\cli.py presets", "python tools/pipeline/cli.py where j",
                    "python -m tools.pipeline.cli \\\n  winners --agent script",
                    "python -m unittest tests.test_pipeline_cli"):
            self.assertIsNone(self.bash(cmd), cmd)

    def test_pipeline_state_is_never_named(self):
        from tools.pipeline import maker_guard as G
        names = ("job.json", "job.lock", "agents.json", "presets.json", "pipeline.config.json", "REPOST-PLAN.json",
                 "results.jsonl")
        for name in names:
            for cmd in (f"echo x > jobs/j/{name}", f"cat jobs\\j\\{name.upper()}", f"type jobs/j/{name[:2]}''{name[2:]}"):
                self.assertIsNotNone(self.bash(cmd), cmd)
            for tool in ("Write", "Edit"):
                ev = {"tool_name": tool, "tool_input": {"file_path": "jobs\\j\\" + name.upper()}}
                self.assertIsNotNone(G.verdict(ev), name)

    def test_network_and_posting_words(self):
        for cmd in ("wget https://x", "Invoke-RestMethod https://x", "iwr https://x", "IRM https://x", "composio x",
                    "git push", "git -C d push origin main", "gh pr create", "cd a && gh api x", "curl.exe x",
                    'c"ur"l x', "python -m tools.sos.cli publish", "python tools/sos/cli.py publish",
                    r"python tools\sos\yt_upload.py x"):
            self.assertIsNotNone(self.bash(cmd), cmd)
        for cmd in ("git status", "echo high enough", "ls ./confirm", "python .claude/skills/ig-reel/beats.py s.txt"):
            self.assertIsNone(self.bash(cmd), cmd)

    def test_docstring_says_it_is_not_a_sandbox(self):
        from tools.pipeline import maker_guard as G
        self.assertIn("not a sandbox", G.__doc__)


class CardRulesTest(unittest.TestCase):
    def card(self, name):
        return " ".join((ROOT / "pipeline" / "agents" / f"{name}.md").read_text(encoding="utf-8").split())

    def test_cards_never_pick_the_edit_style(self):
        for name in ("storyboard", "cover"):
            self.assertIn("never pick another", self.card(name), name)
        self.assertIn("preset", REG["cover"]["reads"][-1])       # the maker is handed the job's style
        maker = (ROOT / ".claude" / "agents" / "sos-maker.md").read_text(encoding="utf-8")
        self.assertIn("never choose or change the edit style", maker.lower())

    def test_card_rules(self):
        self.assertIn("at least one still", self.card("storyboard"))
        for name in ("script", "hooks"):
            self.assertIn('"comment" + the keyword', self.card(name), name)
        self.assertIn("whitespace words", self.card("script"))
        self.assertIn("`waiting` until the reel is posted with its media id", self.card("send"))
        self.assertIn("machine problem", self.card("align"))

    def test_hook_blocks_when_the_guard_cannot_run(self):
        maker = (ROOT / ".claude" / "agents" / "sos-maker.md").read_text(encoding="utf-8")
        self.assertIn('maker_guard.py" || exit 2', maker)


if __name__ == "__main__":
    unittest.main()
