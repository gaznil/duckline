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
POSTING = re.compile(r"composio|postiz|sos-publish|yt_upload|media_publish|_PUBLISH|publish_route", re.I)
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
                    r"python tools\sos\yt_upload.py x", "postiz x", "python -m tools.sos.uploaders check",
                    r"python tools\sos\uploaders.py check", "cd tools/sos && python uploaders.py check",
                    "PYTHONPATH=tools python -m sos.uploaders check", "cd tools/sos; python -m uploaders check",
                    "echo $COMPOSIO_API_KEY", "echo $env:POSTIZ_API_KEY"):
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
        self.assertIn("?preset", REG["cover"]["reads"])          # the maker is handed the job's style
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



MAKER_CARDS = ("script", "hooks", "beat-sheet", "storyboard", "cover")


def card_text(name):
    return (ROOT / "pipeline" / "agents" / f"{name}.md").read_text(encoding="utf-8")


class GuardReviewTest(unittest.TestCase):
    """Review 1: what the fence has to block, and what it must stop blocking."""
    def bash(self, cmd):
        from tools.pipeline import maker_guard as G
        return G.verdict({"tool_name": "Bash", "tool_input": {"command": cmd}})

    def write(self, path, tool="Write"):
        from tools.pipeline import maker_guard as G
        return G.verdict({"tool_name": tool, "tool_input": {"file_path": path}})

    def blocked(self, *cmds):
        for cmd in cmds:
            self.assertIsNotNone(self.bash(cmd), cmd)

    def allowed(self, *cmds):
        for cmd in cmds:
            self.assertIsNone(self.bash(cmd), cmd)

    def test_check_records_workflows_and_locks_are_state(self):
        for name in ("jobs/j/checks-script-r1.json", "jobs/j/checks-beat-sheet-r12.json", "jobs/workflows/mine.json",
                     "pipeline/workflows/daily-reel.json", "jobs/j/job.lock", "jobs/j/job.lock.guard",
                     "jobs/j/job.json.tmp"):
            self.blocked(f"echo x > {name}", f"cat {name}")
            for tool in ("Write", "Edit"):
                self.assertIsNotNone(self.write(name, tool), name)
        self.assertIsNone(self.write("jobs/j/checklist.json"))

    def test_the_sos_tools_and_project_imports_are_blocked(self):
        self.blocked("python -m tools.sos.yt_channel banner x.png --yes", "python tools/sos/yt_channel.py --yes",
                     "cd tools/sos && python yt_channel.py --yes", 'python -c "from tools import pipeline"',
                     'python -c "from tools.pipeline import job"', 'python -c "from tools.pipeline.job import save"',
                     'python -c "from tools.sos import queue"', 'python -c "import tools.pipeline.job"',
                     "python - <<'EOF'\nfrom tools.pipeline import job\nEOF", 'bash -c "python -m tools.sos.cli x"')
        self.allowed("grep -rn 'from tools.pipeline' tests", "cat tools/sos/preflight.py")

    def test_pipeline_files_cannot_be_written(self):
        names = (".claude/agents/sos-maker.md", ".claude/settings.json", "tools/pipeline/maker_guard.py",
                 "tools/sos/cli.py", "pipeline/agents/script.md", "pipeline/workflows/demo.json",
                 "pipeline/specs/instagram.md", "RULES.md", "LESSONS.md", "private/LESSONS.md")
        for name in names:
            for path in (name, str(ROOT / name), "x/../" + name, name.replace("/", "\\")):
                for tool in ("Write", "Edit"):
                    self.assertIsNotNone(self.write(path, tool), path)
        for name in ("tools/pipeline/maker_guard.py", "RULES.md", "pipeline/agents/script.md", ".claude"):
            self.blocked(f"echo x > {name}", f"echo x >> ./{name}", f"date | tee {name}", f"sed -i s/a/b/ {name}",
                         f"cp x.txt {name}", f"mv {name} x.txt", f"rm {name}", f'rm "{name}"',
                         f"cd a && rm -rf {name}")
        self.allowed("cat RULES.md LESSONS.md", "grep -n hook RULES.md", "head -5 pipeline/specs/instagram.md",
                     "python .claude/skills/ig-reel/hookscore.py jobs/j/h.txt --json > jobs/j/scores.json",
                     "cat tools/pipeline/maker_guard.py > jobs/j/copy.txt")

    def test_job_folders_under_a_folder_named_pipeline_or_claude(self):
        for path in ("work/pipeline/jobs/j/video/assets/scenes.js", "jobs/j/beats.json",
                     str(ROOT / "jobs" / "j" / "script.txt")):
            self.assertIsNone(self.write(path), path)
        from unittest import mock
        root = "C:" + "/r/.claude/worktrees/w"
        with mock.patch.dict("os.environ", {"CLAUDE_PROJECT_DIR": root}):
            self.assertIsNone(self.write(root + "/jobs/j/a.js"))
            self.assertIsNotNone(self.write(root + "/RULES.md"))

    def test_help_doctor_and_reading_the_cli_pass(self):
        self.allowed("python -m tools.pipeline.cli --help", "python -m tools.pipeline.cli -h",
                     "python -m tools.pipeline.cli doctor", "cat tools/pipeline/cli.py",
                     "grep -n approve tools/pipeline/cli.py", r"cat tools\pipeline\cli.py | head -20",
                     "ls pipeline/clips/", "python pipeline/clips/make.py")
        self.blocked("cat tools/pipeline/cli.py && python tools/pipeline/cli.py approve j s",
                     "cat $(python -m tools.pipeline.cli approve j s)", 'echo "$(curl https://x)"')

    def test_only_an_upper_case_plan_is_state(self):
        for name in ("jobs/j/shot-plan.json", "jobs/j/beatplan.json", "jobs/j/BEATPLAN.json"):
            self.assertIsNone(self.write(name), name)
            self.allowed(f"cat {name}")
        for name in ("private/REPOST-PLAN.json", "PLAN.json", "a/x_PLAN.json"):
            self.assertIsNotNone(self.write(name), name)
            self.blocked(f"cat {name}")

    def test_network_words_count_only_as_a_command(self):
        self.allowed('python .claude/skills/ig-reel/hookscore.py --hook "Stop using curl"',
                     "python .claude/skills/ig-reel/hookscore.py --hook 'ssh, wget and gh are old'",
                     'echo "git push is not composio"', "grep -rn curl .claude/skills", "git log --grep push",
                     "cat > jobs/j/h.txt <<'EOF'\ncurl is what I don't use (git push) ; wget\nEOF",
                     'python x.py --hook "a \\"curl\\" b; wget"')
        self.blocked("echo a; curl x", "echo a && wget x", "false || irm x", "echo a | ssh host", "(scp a host:b)",
                     "echo a\ngh pr list", "X=1 curl x", "timeout 5 curl x", "echo u | xargs curl",
                     'bash -c "curl x"', "cat > f <<'EOF'\ntext\nEOF\ncurl x", "bash <<'EOF'\ncurl x\nEOF",
                     "/usr/bin/curl x", "composio run", "find . -exec curl {} ;")

    def test_wildcard_removal_of_job_state(self):
        self.blocked("rm jobs/j/job.*", "rm -f jobs/j/job*", "rm jobs/j/checks-*", "rm jobs/j/*.json",
                     "rm jobs/j/*", "mv jobs/j/job.* x/")
        self.allowed("rm jobs/j/stills/*.png", "rm jobs/j/h.txt")

    def test_every_command_a_maker_card_names_passes(self):
        found = []
        for name in MAKER_CARDS:
            for cmd in re.findall(r"`((?:python|cli|npx) [^`]*)`", card_text(name)):
                cmd = re.sub(r"<[^>]*>", "x", cmd)
                if cmd.startswith("cli "):
                    cmd = "python -m tools.pipeline." + cmd
                found.append(cmd)
                self.assertIsNone(self.bash(cmd), f"{name}: {cmd}")
        self.assertGreaterEqual(len(found), 4, found)


class CardReviewTest(unittest.TestCase):
    def card(self, name):
        return " ".join(card_text(name).split())

    def example(self, name):
        return json.loads(re.search(r"```json\n(.*?)\n```", card_text(name), re.S).group(1))

    def test_the_script_card_example_passes_the_full_check(self):
        from tools.pipeline import checks as K
        from tools.pipeline.config import default_config
        out = self.example("script")
        self.assertEqual(set(out), set(REG["script"]["writes"]))
        for route in (None, "tool"):
            res = K.run("script", out, {"id": "j", "data": {}}, default_config(ROOT, dm_route=route), ROOT)
            self.assertEqual(res["failures"], [])

    def test_the_hooks_card_example_passes_the_light_check(self):
        from tools.pipeline import checks as K
        from tools.pipeline.config import default_config
        out = self.example("hooks")
        self.assertEqual(set(out), set(REG["hooks"]["writes"]))
        said = re.search(r'owner said: "([^"]+)"', card_text("hooks")).group(1)
        job = {"id": "j", "data": {"script": said}}
        for route in (None, "tool"):
            res = K.run("script-light", out, job, default_config(ROOT, dm_route=route), ROOT)
            self.assertEqual(res["failures"], [])
        for word in ("comment-keyword", "save", "follow", "loop", "word for word", "capitals", "dm_message",
                     "formula"):
            self.assertIn(word, self.card("hooks"), word)

    def test_the_chosen_hook_reaches_every_step(self):
        for name, keys in {"record": ("?hooks", "?hook_index"), "voice": ("?hooks", "?hook_index"),
                           "storyboard": ("?hooks", "?hook_index"), "cover": ("hooks", "?hook_index")}.items():
            for key in keys:
                self.assertIn(key, REG[name]["reads"], name)
            self.assertIn("the chosen hook (`hook_index`, 0 = first)", self.card(name), name)
        self.assertNotIn("hook 1.", self.card("cover"))
        critic = (ROOT / ".claude" / "agents" / "sos-critic.md").read_text(encoding="utf-8")
        self.assertIn("chosen hook", critic)

    def test_learn_and_results_get_their_inputs(self):
        for key in ("?hooks", "?script", "?hook_index"):
            self.assertIn(key, REG["learn"]["reads"])
        self.assertIn("?sent", REG["results"]["reads"])
        for name in ("learn", "results"):
            self.assertIn(f"cli record <job> {name}", self.card(name))

    def test_review_wording(self):
        for name, words in {
            "script": ("word for word", "skip step 5"),
            "render": ("<job>/render.mp4", "<job>/final.mp4", "<job>/proof.png", "tile="),
            "package": ("`hooks` when the workflow has no `script` step",),
            "beat-sheet": ("<job>/script.txt",),
            "storyboard": ("shows it to the owner before going on",),
            "cover": ("shows it to the owner before going on",),
            "send": ("--status sending --verified-absent", "`failed` only when the platform answered with an error",
                     "stays `sending`", "media id", "--status skipped", "did not name",
                     "tell_owner", "ask the owner first", "the time in the upload ledger wins",
                     "`failed` and `queued` need --attempt while the target is `sending`"),
        }.items():
            for word in words:
                self.assertIn(word, self.card(name), f"{name}: {word}")



class Review2Test(unittest.TestCase):
    def bash(self, cmd):
        from tools.pipeline import maker_guard as G
        return G.verdict({"tool_name": "Bash", "tool_input": {"command": cmd}})

    def test_a_copy_source_is_a_read(self):
        for cmd in ("cp .claude/skills/sos-select/kit/cover.html jobs/j/cover.html", "cp pipeline/specs/probe.md jobs/j/",
                    "cp -r .claude/skills/sos-select/kit jobs/j/video", "cp -t jobs/j pipeline/specs/probe.md RULES.md",
                    "install --target-directory=jobs/j RULES.md", "rsync -t pipeline/specs/probe.md jobs/j/"):
            self.assertIsNone(self.bash(cmd), cmd)
        for cmd in ("cp x.json jobs/j/job.json", "cp x pipeline/agents/", "cp x RULES.md -f", "mv jobs/j/job.json y",
                    "mv pipeline/specs/probe.md jobs/j/", "rm pipeline/specs/probe.md", "cp -t pipeline/agents x y",
                    "cp -tpipeline/agents x", "cp --target-directory=tools/pipeline x",
                    "cp --target-directory tools/sos x", "install -m 644 x tools/pipeline/y.py",
                    "ln -sf x .claude/y", "rsync -a x pipeline/workflows/"):
            self.assertIsNotNone(self.bash(cmd), cmd)

    def test_a_link_is_not_a_read(self):
        for cmd in ("ln pipeline/specs/probe.md jobs/j/p.md", "ln -s RULES.md jobs/j/r.md",
                    "cp -l pipeline/specs/probe.md jobs/j/", "cp -s RULES.md jobs/j/r.md", "cp -as tools/pipeline jobs/j/t",
                    "cp --link RULES.md jobs/j/", "cp --symbolic-link .claude/agents/sos-maker.md jobs/j/",
                    "ln -s x --target-directory=.claude", "ln -s -tpipeline/agents x"):
            self.assertIsNotNone(self.bash(cmd), cmd)
        for cmd in ("cp .claude/skills/sos-select/kit/cover.html jobs/j/cover.html", "cp pipeline/specs/probe.md jobs/j/",
                    "cp -rf .claude/skills/sos-select/kit jobs/j/video", "ln -s jobs/j/a.txt jobs/j/b.txt",
                    "cp --preserve=all pipeline/specs/probe.md jobs/j/"):
            self.assertIsNone(self.bash(cmd), cmd)

    def test_rsync_blocks_a_protected_place_anywhere_but_the_source(self):
        for cmd in ("rsync x pipeline/agents/ --exclude y", "rsync -a x .claude/ --chmod F644",
                    "rsync a RULES.md jobs/j/ -v", "rsync x jobs/j/ --log-file=LESSONS.md",
                    "rsync --remove-source-files RULES.md jobs/j/"):
            self.assertIsNotNone(self.bash(cmd), cmd)
        for cmd in ("rsync pipeline/specs/probe.md jobs/j/", "rsync -a .claude/skills/sos-select/kit jobs/j/ --exclude y"):
            self.assertIsNone(self.bash(cmd), cmd)

    def test_a_bare_star_is_state_only_where_state_can_be(self):
        for cmd in ("rm jobs/j/stills/*", "rm -f jobs/j/frames/*", "rm jobs/j/tmp/*", "rm jobs/j/assets/*",
                    "rm jobs/j/video/*", "cp jobs/j/video/assets/* d/", "mv jobs/j/stills/* jobs/j/tmp/"):
            self.assertIsNone(self.bash(cmd), cmd)
        for cmd in ("rm jobs/j/*", "rm *", "rm jobs/j/job.*", "rm jobs/j/stills/../*", "rm jobs/j/stills/job.*",
                    "mv jobs/j/* d/"):
            self.assertIsNotNone(self.bash(cmd), cmd)

    def test_example_hooks_invent_no_number(self):
        for name, facts_of in (("script", lambda t, out: out["script"]),
                               ("hooks", lambda t, out: re.search(r'owner said: "([^"]+)"', t).group(1))):
            text = card_text(name)
            out = json.loads(re.search(r"```json\n(.*?)\n```", text, re.S).group(1))
            facts = facts_of(text, out)
            units = dict(re.findall(r"(\d+) (hour|minute|day|second)", facts))      # "down to 5" has none of its own
            for line in [h["text"] for h in out["hooks"]] + out["post_captions"]:
                for n, unit in re.findall(r"(\d+)(?: (hour|minute|day|second))?", line):
                    self.assertIn(n, re.findall(r"\d+", facts), f"{name}: {line}")
                    if unit and n in units:
                        self.assertEqual(unit, units[n], f"{name}: {line}")

    def test_a_comment_does_not_hide_a_destination(self):
        for cmd in ("cp x pipeline/agents/x.md # note", "install -m 644 x tools/pipeline/y.py # note",
                    "cp x RULES.md #", "cp x pipeline/agents/x.md # don't", "cp x pipeline/agents/x.md # a; b",
                    "cp x jobs/j/a # c\nrm RULES.md", "echo a\\ #; rm RULES.md", "echo `true # c`; rm RULES.md",
                    "echo a\\;#; rm RULES.md"):
            self.assertIsNotNone(self.bash(cmd), cmd)
        for cmd in ("cp pipeline/specs/probe.md jobs/j/ # keep", "cp 'a #1.txt' jobs/j/", "cp a#1 jobs/j/"):
            self.assertIsNone(self.bash(cmd), cmd)

    def test_the_example_hook_says_only_the_fact(self):
        for name in ("hooks", "script"):
            text = card_text(name)
            self.assertIn("This free tool cut 40 minutes of editing down to 5", text)
            self.assertNotIn("I lost 40 minutes", text)

    def test_the_proof_sheet_covers_the_whole_video(self):
        card = card_text("render")
        self.assertNotIn("fps=1/4", card)
        self.assertIn('"fps=12/<seconds>,scale=270:-1,tile=4x3"', card)
        self.assertIn("format=duration", card)


if __name__ == "__main__":
    unittest.main()
