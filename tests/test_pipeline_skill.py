"""The sos-pipeline skill against the built code: every command and flag it (and the cards) names exists in the
real parser, and it says what to do for every gate, exit code and `next` status the code can return."""
import argparse
import json
import re
import tempfile
import unittest
from pathlib import Path

from tools.pipeline import cli
from tools.pipeline.config import load_config
from tools.pipeline.workflow import load_registry

ROOT = Path(__file__).resolve().parent.parent
SKILLS = ROOT / ".claude" / "skills"
SKILL = SKILLS / "sos-pipeline" / "SKILL.md"
DOCS = [SKILL, SKILLS / "sos-inbox" / "SKILL.md", SKILLS / "sos-account" / "SKILL.md",
        SKILLS / "sos-select" / "SKILL.md", ROOT / "pipeline" / "youtube.md", *sorted((ROOT / "pipeline" / "agents").glob("*.md"))]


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

    def test_inbox_guards_the_import(self):
        inbox = (SKILLS / "sos-inbox" / "SKILL.md").read_text(encoding="utf-8")
        for words in ("No dashboard?", "dup-check", "sent-ids", 'source: "pipeline"'):
            self.assertIn(words, inbox)

    def test_the_pipeline_runs_only_when_it_is_called(self):
        flat = " ".join(self.text.split())
        head = flat.split("---")[1]
        for part in (head, flat):
            for words in ('"Duckline"', "/duckline", '"run the pipeline"', '"daily reel"', '"pipeline setup"', "job id",
                          '"make a reel about X"', "scheduled run"):
                self.assertIn(words, part)
        self.assertIn("Use ONLY when", head)
        self.assertIn('NOT for a plain "make a reel about X"', head)
        self.assertIn("is not a call", flat)
        self.assertIn("first what is due", flat)
        due = flat[flat.index("- **due**"):flat.index("- **setup**")]
        for words in ("cli list --due", "pipeline/youtube.md", "never the cloud run"):
            self.assertIn(words, due)
        self.assertLess(due.index("cli list --due"), due.index("pipeline/youtube.md"))

    def test_nothing_else_starts_the_pipeline(self):
        """No session start, scheduled run or other skill: only the two shipped places that hand a job on name it."""
        for path in sorted(SKILLS.glob("sos-*/SKILL.md")):
            if path.parent.name in ("sos-pipeline", "sos-inbox", "sos-select"):
                continue
            self.assertNotIn("sos-pipeline", path.read_text(encoding="utf-8"), path.parent.name)
        inbox = (SKILLS / "sos-inbox" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("Never start Duckline (`sos-pipeline`) from here", inbox)
        self.assertEqual(inbox.count("sos-pipeline"), 1)
        for words in ("list --due", "yt_upload", "yt-slot", "youtube_plan", "1b4.", "1d."):
            self.assertNotIn(words, inbox)
        for name in ("README.md", "pipeline/README.md"):
            self.assertIn("Nothing runs by itself", (ROOT / name).read_text(encoding="utf-8"), name)
        rules = (ROOT / "CLAUDE.md").read_text(encoding="utf-8")
        self.assertIn("runs only when the owner calls it", rules)
        self.assertNotIn("ticks due pipeline jobs", rules)

    def test_a_new_account_is_asked_its_edit_style(self):
        text = (SKILLS / "sos-account" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("account_styles", text)
        self.assertIn("edit style", text)


class ReviewTest(unittest.TestCase):
    """What the first review found: the sentences that stop a double post, an unseen caption or a stuck job."""
    @classmethod
    def setUpClass(cls):
        cls.text = " ".join(SKILL.read_text(encoding="utf-8").split())
        cls.inbox = " ".join((SKILLS / "sos-inbox" / "SKILL.md").read_text(encoding="utf-8").split())

    def says(self, *words, text=None):
        for w in words:
            self.assertIn(w, text or self.text, w)

    def test_the_dashboard_doc_is_never_flipped_back(self):
        self.says("Only when `send-plan` lists `instagram.reel` in `todo`", "never for a `verify` item",
                  "Read the doc first", "Already `approved`, `posting` or `posted`", "change nothing and send nothing",
                  "the publisher will post it", "no `sending` is written")

    def test_a_cut_off_send_waits_and_asks(self):
        self.says("**Cut off**", "a doc already `posting`", "anything but `posted`", "`not_before`", "`ask_owner`",
                  "send only on yes")
        send = " ".join((ROOT / "pipeline" / "agents" / "send.md").read_text(encoding="utf-8").split())
        self.says("`ask_owner`", "`not_before`", "already `approved`", text=send)

    def test_resume_says_a_broken_job(self):
        resume = self.text[self.text.index("**resume**"):self.text.index("**due**")]
        self.says("`error` = say it, skip that job", text=resume)

    def test_the_cover_reaches_instagram_or_the_owner(self):
        self.says("`thumbnailUrl`", "`tell_owner`")
        publish = (ROOT / "platforms" / "instagram" / "PUBLISH.md").read_text(encoding="utf-8")
        self.says("`cover_url` = `thumbnailUrl`", "https URL", text=publish)

    def test_a_composio_doc_is_never_approved_so_no_publisher_run_takes_it(self):
        self.says("`posting`, never `approved`", "PUBLISH.md")
        send = " ".join((ROOT / "pipeline" / "agents" / "send.md").read_text(encoding="utf-8").split())
        self.says("never `approved`", text=send)
        self.assertNotIn("hand off to `sos-publish`", send)

    def test_a_changed_caption_is_shown_before_it_counts_as_a_yes(self):
        self.says("show the whole caption back", '"Post it with this caption? (yes / what to change)"',
                  "Only after that yes", "dictated the exact new text")

    def test_every_answer_to_posted(self):
        self.says("Paste the link if yes", "Not yet = record nothing", "`cli cancel <job>` after they confirm",
                  "No id findable", "Paste the reel's link?", 'never "Posted?" again', "or `posted` without one")

    def test_the_dashboard_doc_is_complete(self):
        data = (ROOT / "docs" / "DATA.md").read_text(encoding="utf-8")
        posts = next(line for line in data.splitlines() if line.startswith("- `posts/{postId}`"))
        for field in ("accountId", "platform", "format", "title", "caption", "mediaUrls", "plannedAt",
                      "approvedAt", "approvedBy", "postedAt", "platformPostId"):
            self.says(f"`{field}" if field != "platform" else "`platform:")
            self.assertIn(f"`{field}`", posts, field)

    def test_one_question_at_a_time(self):
        self.says("one job's question only", "names the reel's topic", "belongs to the question just asked",
                  "Nothing waits = say nothing")

    def test_a_maker_that_cannot_work_is_not_a_round(self):
        self.says("not the Output JSON", "record nothing", "open a new session")

    def test_no_inline_json_argument(self):
        self.says("Every JSON argument: write a file and pass its path")
        self.assertNotRegex(self.text, r"--(edits|output|critic|seed-json|reel|docs) '\{")

    def test_the_smaller_points(self):
        self.says("your picture will not appear", "`briefs/{today}`", "`private/accounts/`", "never for `demo`",
                  "`defaults.account` if set", "other ready styles", "shell profile")

    def test_setup_answers_make_a_config_that_loads(self):
        setup = self.text.split("**setup**")[1].split("## The loop")[0]
        nullable = re.search(r"null for ([^;]*?) only", setup).group(1)
        nullable = set(re.findall(r"`(\w+)`", nullable))
        self.assertEqual(nullable, {"speech_language", "inbox_dir", "voice_file"})
        answers = {"timezone": ["UTC", "+05:30"], "language": ["en"], "speech_language": ["de"],
                   "caption_mode": ["spoken", "translated"], "stt": ["elevenlabs", "whisper", "auto", "none"],
                   "inbox_dir": ["inbox"], "publish_route": ["manual", "composio", "postiz"], "voice_file": ["voice.md"]}
        for key in answers:
            self.assertIn(f"`{key}`", setup, key)
        self.assertIn('Never write ""', setup)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "pipeline.config.json"
            for key, values in answers.items():
                no_answer = [{key: None}] if key in nullable else [{}]      # otherwise the key is left out
                for cfg in [{key: v} for v in values] + no_answer:
                    path.write_text(json.dumps(cfg), encoding="utf-8")
                    load_config(tmp, path)
            path.write_text(json.dumps({"account_styles": {"a": "select"}, "defaults": {"preset": "select"}}),
                            encoding="utf-8")
            load_config(tmp, path)

    def test_inbox_review_points(self):
        self.says("load deferred tools first", "an empty dashboard is still a dashboard", "do not import",
                  "read `LESSONS.md` and stop", "No Python in this run", text=self.inbox)

    def test_the_youtube_copy_is_uploaded_by_its_own_step_only(self):
        step = " ".join((ROOT / "pipeline" / "youtube.md").read_text(encoding="utf-8").split())
        self.says("never in the scheduled cloud run", "--source pipeline --limit 1 --yes", "yt-slot --retry",
                  "`reschedule`", "not the video the owner said yes to", "NOT saved", text=step)
        self.says('"cancelled" or "YouTube copy declined" = never upload it', "take the item out of the plan file now",
                  "Leave it out = `python -m tools.pipeline.cli sent <job> --target youtube.hub --status skipped`; still "
                  "wanted = put the approved file back", text=step)
        self.assertLess(step.index("cli where"), step.index("(a dry run"))
        self.says("Never leave out `--source pipeline`", "No `youtube_plan`", "it does not go up by itself", text=step)
        self.says("the upload ledger (`yt_uploaded.json`", "every time Duckline is called until they say it is deleted",
                  "YouTube Studio, Content, the video, Delete forever", text=step)
        self.assertLess(step.index("until they say it is deleted"), step.index('"0 to upload"'))     # which ends the step
        self.says("still wants the YouTube copy = do not cancel")
        self.says("then do `pipeline/youtube.md` now")
        send = (ROOT / "pipeline" / "agents" / "send.md").read_text(encoding="utf-8")
        for text in (self.text, send):
            self.assertIn("upload to YouTube other than through `pipeline/youtube.md`", " ".join(text.split("## Never")[1].split()))

    def test_every_no_and_every_failed_send_has_its_way_on(self):
        card = {n: " ".join((ROOT / "pipeline" / "agents" / f"{n}.md").read_text(encoding="utf-8").split())
                for n in ("send", "render", "results")}
        self.says("No = `cli cancel <job>` after they confirm, doc `status: \"rejected\"` (never `failed`",
                  "say 'publish' if it has not gone out", "no retry in this session unless they ask",
                  '"Too many actions" (error 9) = stop', "if this reel should change too")
        self.says("No -> `cli cancel <job>` after they confirm", "never `failed`: its button would post it",
                  "say 'publish' if it has not gone out", "no retry in the same session unless they ask",
                  '"Too many actions" (error 9): stop', '"may still be running"', text=card["send"])
        self.says("use `TP=-2.5` in step 3", text=card["render"])
        self.says("No dashboard or Composio", "`metrics: {}`, `signals: {}`, `score: null`", text=card["results"])

    def test_without_python_the_inbox_matches_by_id_or_caption(self):
        self.says("same media id", "the doc's `caption`", "spaces, line breaks and upper/lower case are ignored",
                  text=self.inbox)
        self.assertNotIn("sha256", self.inbox)


if __name__ == "__main__":
    unittest.main()
