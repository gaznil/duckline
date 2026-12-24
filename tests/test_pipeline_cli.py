import io
import json
import os
import subprocess
import sys
import tempfile
import types
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

import tools.pipeline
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


    def job_file(self, jid):
        return self.root / "jobs" / jid / "job.json"

    def edit_job(self, jid, **changes):
        job = json.loads(self.job_file(jid).read_text(encoding="utf-8"))
        job.update(changes)
        self.job_file(jid).write_text(json.dumps(job), encoding="utf-8")

    def config(self, **values):
        (self.root / "pipeline.config.json").write_text(json.dumps(values), encoding="utf-8")

    def test_new_over_the_call_cap_is_refused(self):
        self.config(max_subagent_calls=1)                             # script = maker + critic = 2
        code, out = run(["new", "mini", "--seed", "topic=claude"], self.root)
        self.assertEqual(code, 2)
        self.assertIn("on its first pass", out["error"])
        self.assertFalse((self.root / "jobs").exists())

    def test_bad_ids_are_refused_before_any_path(self):
        jid = self.new()
        for bad in ("../x", "a/b", "a" + chr(92) + "b", jid + ".", "con", "NUL.json", ".hidden"):
            for argv in (["next", bad], ["where", bad], ["cancel", bad], ["fail", bad, "--reason", "r"],
                         ["set", bad, "scriptId=1"], ["record", bad, "script", "--output", "{}"],
                         ["approve", bad, "script", "--by", "chat", "--yes-text", "y"],
                         ["reject", bad, "script", "--notes", "n"], ["new", "mini", "--from-job", bad]):
                code, out = run(argv, self.root)
                self.assertEqual(code, 2, argv)
                self.assertIn("bad job id", out["error"], argv)
        self.assertEqual([p.name for p in (self.root / "jobs").iterdir()], [jid])

    def test_unknown_job_leaves_no_folder(self):
        code, out = run(["cancel", "nope"], self.root)
        self.assertEqual(code, 2)
        self.assertIn("no job file", out["error"])
        self.assertFalse((self.root / "jobs" / "nope").exists())

    def test_saved_change_is_not_reported_as_failed_when_next_refuses(self):
        jid = self.new()
        self.edit_job(jid, max_calls=0)
        code, res = run(["set", jid, "scriptId=abc"], self.root)
        self.assertEqual((code, res["set"], res["next"]["status"]), (0, {"scriptId": "abc"}, "error"))
        self.assertIn("call cap", res["next"]["error"])
        self.assertEqual(json.loads(self.job_file(jid).read_text(encoding="utf-8"))["data"]["scriptId"], "abc")
        code, out = run(["next", jid], self.root)
        self.assertEqual(code, 2)
        self.assertIn("call cap", out["error"])

    def test_new_reports_the_saved_job_when_next_refuses(self):
        (self.root / "pipeline" / "agents.json").write_text(json.dumps(
            {"results": {"writes": ["m"], "model": "code", "wait_hours": 24, "wait_from": "published_at"}}))
        (self.root / "pipeline" / "workflows" / "wait.json").write_text(json.dumps({"steps": ["results"]}))
        code, made = run(["new", "wait", "--seed", "published_at=soon"], self.root)
        self.assertEqual((code, made["next"]["status"]), (0, "error"))
        self.assertTrue(self.job_file(made["id"]).exists())

    def test_list_shows_broken_jobs_and_still_lists_the_rest(self):
        good, capped = self.new(), self.new()
        self.edit_job(capped, max_calls=0)
        broken = {"half": b'{"id": "half", "data": "', "bytes": bytes([123, 34, 195]),
                  "bare": b'{"id": "bare"}'}
        for name, raw in broken.items():
            self.job_file(name).parent.mkdir(parents=True)
            self.job_file(name).write_bytes(raw)
        for argv in (["list"], ["list", "--due"]):
            code, rows = run(argv, self.root)
            self.assertEqual(code, 0, rows)
            by_id = {r["id"]: r for r in rows}
            self.assertEqual(sorted(by_id), sorted([good, capped, *broken]))
            self.assertNotIn("error", by_id[good])
            self.assertIn("call cap", by_id[capped]["error"])
            self.assertEqual(by_id[capped]["workflow"], "mini")
            for name in broken:
                self.assertTrue(by_id[name]["error"], name)

    def test_doctor_row_keys(self):
        _, out = run(["doctor"], self.root)
        for row in out["checks"]:
            self.assertEqual(set(row), {"name", "status", "need", "detail", "install"})
            self.assertIn(row["need"], ("required", "video", "optional"))

    def test_errors_are_one_json_line(self):
        for argv in (["nope"], ["record"], ["next", "nope"], ["record", "x", "y", "--output", "{bad"]):
            buf = io.StringIO()
            with redirect_stdout(buf):
                self.assertEqual(cli.main(argv, root=self.root), 2)
            self.assertEqual(buf.getvalue().count(chr(10)), 1, argv)
            self.assertEqual(list(json.loads(buf.getvalue())), ["error"])

    def test_broken_registry_presets_workflow_and_os_errors_are_json(self):
        for rel, argv in (("pipeline/agents.json", ["list"]), ("pipeline/presets.json", ["presets"]),
                          ("pipeline/workflows/mini.json", ["validate", "mini"])):
            path = self.root / rel
            keep = path.read_text()
            for text in ("{bad", "[1]"):
                path.write_text(text)
                code, out = run(argv, self.root)
                self.assertEqual(code, 2, (rel, text))
                self.assertIn(path.name, out["error"], (rel, text))
            path.write_text(keep)
        (self.root / "pipeline" / "agents.json").unlink()
        code, out = run(["list"], self.root)
        self.assertEqual(code, 2)
        self.assertIn("agents.json", out["error"])

    def test_not_pipeline_ready_preset_is_refused(self):
        (self.root / "pipeline" / "agents.json").write_text(json.dumps({"render": {"writes": ["video"],
                                                                                  "model": "code"}}))
        (self.root / "pipeline" / "workflows" / "vid.json").write_text(json.dumps({"steps": ["render"]}))
        (self.root / "pipeline" / "presets.json").write_text(json.dumps(
            {"select": {"cameras": ["faceless"], "pipeline_ready": False}}))
        for cmd in ("new", "validate"):
            code, out = run([cmd, "vid"], self.root)
            self.assertEqual(code, 1)
            self.assertIn("not pipeline-ready", out["errors"][0])
        self.assertFalse((self.root / "jobs").exists())

    def test_environment_error_spends_no_round(self):               # E10
        jid = self.new()
        cli_ctx = cli.Ctx(self.root)
        cli_ctx.checks_path(jid, "script", {"id": jid, "history": {}}).mkdir()   # unreadable checks file
        agents = dict(AGENTS, script=dict(AGENTS["script"], checks="script"))
        (self.root / "pipeline" / "agents.json").write_text(json.dumps(agents))
        before = self.job_file(jid).read_bytes()
        code, out = run(["record", jid, "script", "--output", '{"script": "s"}', "--critic", PASS], self.root)
        self.assertEqual(code, 2)
        self.assertIn("error", out)
        self.assertEqual(self.job_file(jid).read_bytes(), before)

    def test_approve_edited_post_is_rechecked(self):                # E10, E14
        jid = self.new()
        run(["record", jid, "script", "--output", '{"script": "s"}', "--critic", PASS], self.root)
        before = self.job_file(jid).read_bytes()

        def missing(*a, **k):
            raise OSError("ffmpeg not found")

        argv = ["approve", jid, "script", "--by", "chat", "--yes-text", "yes", "--edits", '{"post": {}}']
        for result, want in ((missing, "ffmpeg not found"),
                             (lambda *a, **k: {"ok": False, "failures": ["too long"]}, "package checks")):
            fake = types.SimpleNamespace(run=result)
            with mock.patch.dict(sys.modules, {"tools.pipeline.checks": fake}), \
                    mock.patch.object(tools.pipeline, "checks", fake, create=True):
                code, out = run(argv, self.root)
            self.assertEqual(code, 2)
            self.assertIn(want, out["error"])
            self.assertEqual(self.job_file(jid).read_bytes(), before)

    def test_output_is_utf8_whatever_the_console_uses(self):
        cfg = self.root / "other.json"
        cfg.write_text(json.dumps({"jobs_dir": str(self.root / "jobs")}), encoding="utf-8")
        env = dict(os.environ, PIPELINE_CONFIG=str(cfg), PYTHONIOENCODING="cp1252")
        bad = "caf" + chr(233) + chr(8594)                          # the arrow is not in cp1252
        code = "import sys; from tools.pipeline import cli; sys.exit(cli.main(sys.argv[2:], root=sys.argv[1]))"
        out = subprocess.run([sys.executable, "-c", code, str(self.root), "next", bad], env=env,
                             capture_output=True, cwd=Path(__file__).resolve().parents[1], timeout=60)
        self.assertEqual((out.returncode, out.stderr), (2, b""))
        self.assertIn(bad, json.loads(out.stdout.decode("utf-8"))["error"])


if __name__ == "__main__":
    unittest.main()
