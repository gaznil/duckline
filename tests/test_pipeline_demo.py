import io, json, os, socket, subprocess, tempfile, unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from tools.pipeline import cli, env, text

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

    def demo(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = cli.main(["demo"], root=ROOT)
        return code, json.loads(buf.getvalue())

    def test_owner_config_is_never_read(self):     # a broken or missing one would stop any command that reads it
        cfg = Path(os.environ["PIPELINE_CONFIG"])
        cfg.write_text("{ not json")
        code, out = self.demo()
        self.assertEqual(code, 0, out)
        cfg.unlink()
        code, out = self.demo()
        self.assertEqual(code, 0, out)

    def test_needs_no_tool_and_no_network_and_leaves_no_folder(self):
        boom = AssertionError("the demo must not start a program or open a connection")
        with mock.patch.object(env, "find_tool", side_effect=boom), mock.patch.object(subprocess, "Popen", side_effect=boom), \
             mock.patch.object(socket, "socket", side_effect=boom), mock.patch.object(tempfile, "tempdir", self.tmp.name):
            code, out = self.demo()
        self.assertEqual(code, 0, out)
        self.assertEqual(list(Path(self.tmp.name).glob("sos-demo-*")), [])

    def stopped(self, change):
        """The error of a demo whose canned outputs were changed."""
        ex = json.loads((EX / "steps.json").read_text(encoding="utf-8"))
        change(ex["outputs"])
        folder = Path(self.tmp.name) / "ex"
        folder.mkdir()
        (folder / "steps.json").write_text(json.dumps(ex), encoding="utf-8")
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = cli.main(["demo", "--example", str(folder)], root=ROOT)
        out = json.loads(buf.getvalue())
        self.assertEqual(code, 2, out)
        self.assertIn("demo stopped at script", out["error"])
        return out["error"]

    def test_a_script_that_fails_its_checks_stops_the_demo(self):      # no canned yes gets past a failed check
        self.assertIn("3 hashtags", self.stopped(lambda outputs: outputs["script"].update(hashtags=[])))

    def test_a_critic_that_says_no_stops_the_demo_with_its_reason(self):
        no = {"line": "one clear ask", "pass": False, "reason": "there are two asks"}
        error = self.stopped(lambda outputs: outputs["critic:script"].update(lines=[no]))
        self.assertIn("the critic said no: one clear ask: there are two asks", error)

    def test_corpus_skips_demo_jobs(self):
        from datetime import datetime, timezone
        from tools.pipeline.checks import corpus
        now = datetime(2026, 12, 21, tzinfo=timezone.utc)
        jobs = [{"id": "a", "workflow": "demo", "created": "2026-12-20T10:00:00+00:00", "data": {"script": "x"}},
                {"id": "b", "workflow": "daily-reel", "created": "2026-12-20T10:00:00+00:00", "data": {"script": "y"}}]
        self.assertEqual(corpus({}, jobs, "c", now), ["y"])

    def test_example_script_passes_its_own_checks(self):
        ex = json.loads((EX / "steps.json").read_text(encoding="utf-8"))
        self.assertLessEqual(len(text.words(ex["outputs"]["script"]["script"])), 110)


if __name__ == "__main__":
    unittest.main()
