"""The sos-pipeline skill against the built code: every command and flag it (and the cards) names exists in the
real parser, and it says what to do for every gate, exit code and `next` status the code can return."""
import argparse
import json
import re
import unittest
from pathlib import Path

from tools.pipeline import cli
from tools.pipeline.workflow import load_registry

ROOT = Path(__file__).resolve().parent.parent
SKILLS = ROOT / ".claude" / "skills"
SKILL = SKILLS / "sos-pipeline" / "SKILL.md"
DOCS = [SKILL, SKILLS / "sos-inbox" / "SKILL.md", SKILLS / "sos-account" / "SKILL.md",
        SKILLS / "sos-select" / "SKILL.md", *sorted((ROOT / "pipeline" / "agents").glob("*.md"))]


def parsers():
    action = next(a for a in cli.build_parser()._actions if isinstance(a, argparse._SubParsersAction))
    return {name: set(p._option_string_actions) for name, p in action.choices.items()}


def code_spans(text):
    fences = re.findall(r"```[^\n]*\n(.*?)```", text, re.S)
    rest = re.sub(r"```.*?```", " ", text, flags=re.S)
    return [line for f in fences for line in f.splitlines()] + re.findall(r"`([^`]+)`", rest)


def commands(text, known):
    """(command, flags) for every `cli <command>` / `tools.pipeline.cli <command>` in a code span, and for every
    span that starts with a command name (the cards write `sent <job> --target ...`)."""
    out = []
    for span in code_spans(text):
        span = " ".join(span.split())
        parts = re.split(r"(?:python3? -m tools\.pipeline\.cli|(?<![\w.])cli)(?= )", span)
        heads = parts[1:]
        first = parts[0].split()
        if first and first[0] in known and (len(first) > 1 and any(w.startswith(("-", "<")) for w in first[1:])):
            heads.append(parts[0])
        for part in heads:
            words = re.split(r"->|&&|;", re.sub(r"'[^']*'|\"[^\"]*\"", "X", part))[0].split()
            if words and re.fullmatch(r"[a-z][a-z-]*", words[0]):
                out.append((words[0], [w.split("=")[0].rstrip(".,)") for w in words[1:] if w.startswith("--")]))
    return out


class SkillTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = SKILL.read_text(encoding="utf-8")
        cls.parsers = parsers()
        cls.registry = load_registry(ROOT / "pipeline" / "agents.json")

    def test_the_reader_finds_commands_and_flags(self):
        found = commands("run `python -m tools.pipeline.cli check <job> record --output '{\"a\": \"--x\"}'` and "
                         "`sent <job> --target <t> --status sending`, then `cli demo`", self.parsers)
        self.assertEqual(found, [("check", ["--output"]), ("sent", ["--target", "--status"]), ("demo", [])])

    def test_every_command_and_flag_exists(self):
        for path in DOCS:
            for name, flags in commands(path.read_text(encoding="utf-8"), self.parsers):
                where = f"{path.parent.name}/{path.name}: cli {name}"
                self.assertIn(name, self.parsers, where)
                for flag in flags:
                    self.assertIn(flag, self.parsers[name], f"{where} {flag}")

    def test_the_skill_names_every_command_the_main_session_runs(self):
        named = {name for name, _ in commands(self.text, self.parsers)}
        need = {"doctor", "validate", "new", "next", "record", "approve", "reject", "cancel", "list", "where", "set",
                "presets", "style", "video-prep", "package", "release", "send-plan", "sent", "caption-hash", "log",
                "check", "align", "yt-slot", "winners"}
        self.assertEqual(need - named, set())

    def test_every_gate_has_its_own_message(self):
        section = self.text.split("## Gates")[1].split("\n## ")[0]
        for name, card in self.registry.items():
            if card.get("gate"):
                self.assertIn(f"**{name}**", section, name)

    def test_every_exit_code(self):
        for code in (1, 2, 3):
            self.assertIn(f"exit {code}", self.text.lower())

    def test_every_status_the_code_can_return(self):
        src = (ROOT / "tools" / "pipeline" / "job.py").read_text(encoding="utf-8")
        body = src.split("def next_action")[1].split("# ---------- changing state")[0]
        statuses = set(re.findall(r'"status": "(\w+)"', body)) | {"done", "failed", "cancelled", "error"}
        waits = set(re.findall(r'"for": "(\w+)"', body))
        decisions = set(re.findall(r'return "(\w+)"', src)) | {"pass"}
        reasons = {"gate", "kept_best", "needs_yes"}
        self.assertEqual(waits, {"approval", "human", "data"})
        for word in statuses | waits | decisions | reasons:
            self.assertRegex(self.text, rf"`[^`\n]*\b{word}\b[^`\n]*`", word)

    def test_short(self):
        self.assertLessEqual(len(self.text.splitlines()), 170)

    def test_listed_in_the_plugin_once(self):
        manifest = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["skills"].count("./.claude/skills/sos-pipeline"), 1)

    def test_inbox_runs_the_tick_and_guards_the_import(self):
        inbox = (SKILLS / "sos-inbox" / "SKILL.md").read_text(encoding="utf-8")
        for words in ("No dashboard?", "list --due", "dup-check", "sent-ids", 'source: "pipeline"'):
            self.assertIn(words, inbox)

    def test_a_new_account_is_asked_its_edit_style(self):
        text = (SKILLS / "sos-account" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("account_styles", text)
        self.assertIn("edit style", text)


if __name__ == "__main__":
    unittest.main()
