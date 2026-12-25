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
from tools.pipeline.config import DEFAULTS
from tools.pipeline.post import release_message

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

    def test_from_job_names_what_was_already_sent(self):                      # fix 4
        jid = self.new()
        path = self.root / "jobs" / jid / "job.json"
        job = json.loads(path.read_text(encoding="utf-8"))
        at = "2026-12-20T10:00:00+00:00"
        job["data"]["sent"] = [
            {"target": "instagram.reel", "status": "posted", "id": "M1", "error": None, "at": at},
            {"target": "youtube.hub", "status": "failed", "id": None, "error": "x", "at": at}]
        path.write_text(json.dumps(job), encoding="utf-8")
        _, made = run(["new", "mini", "--from-job", jid], self.root)
        data = json.loads((self.root / "jobs" / made["id"] / "job.json").read_text(encoding="utf-8"))["data"]
        first = {"target": "instagram.reel", "status": "posted", "id": "M1", "at": at, "job": jid}
        self.assertEqual(data["already_sent"], [first])
        self.assertNotIn("sent", data)
        post = {"caption": "c", "keyword": None, "dm": None, "targets": [{"target": "instagram.reel",
                "route": "manual"}], "ai_disclosure": {"needed": False, "parts": []}}
        msg = release_message({"id": made["id"], "data": {**data, "post": post}, "history": {}}, DEFAULTS)
        self.assertIn("Already posted in another job: instagram.reel (2026-12-20)", msg)

        path = self.root / "jobs" / made["id"] / "job.json"                  # the next copy keeps both
        job = json.loads(path.read_text(encoding="utf-8"))
        job["data"]["sent"] = [{"target": "youtube.hub", "status": "queued", "id": None, "error": None, "at": at}]
        path.write_text(json.dumps(job), encoding="utf-8")
        _, third = run(["new", "mini", "--from-job", made["id"]], self.root)
        data = json.loads((self.root / "jobs" / third["id"] / "job.json").read_text(encoding="utf-8"))["data"]
        self.assertEqual(data["already_sent"], [first, {"target": "youtube.hub", "status": "queued", "id": None,
                                                        "at": at, "job": made["id"]}])
        for argv in (["new", "mini", "--seed", "topic=t", "--seed", "already_sent=x"],
                     ["set", jid, "already_sent=x"]):
            code, out = run(argv, self.root)
            self.assertEqual((code, "already_sent" in out["error"]), (2, True), argv)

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
            {"results": {"writes": ["m"], "model": "code", "wait_hours": 24, "wait_from": "seen_at"}}))
        (self.root / "pipeline" / "workflows" / "wait.json").write_text(json.dumps({"steps": ["results"]}))
        code, made = run(["new", "wait", "--seed", "seen_at=soon"], self.root)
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
            self.assertIn(row["need"], ("required", "video", "posting", "optional"))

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


class ReviewOne(unittest.TestCase):
    """Review 1 of Tasks 2.3 + 2.4: one test per probe."""
    setUp, tearDown, new, job_file = CliTest.setUp, CliTest.tearDown, CliTest.new, CliTest.job_file

    def render_flow(self):
        agents = {"script": {"writes": ["script"], "model": "code", "checks": "script", "max_rounds": 3},
                  "render": {"reads": ["script"], "writes": ["video"], "model": "code", "checks": "render",
                             "max_rounds": 3},
                  "log": {"reads": ["video"], "writes": ["log_id"], "edits": ["post"], "model": "code",
                          "max_rounds": 1}}
        (self.root / "pipeline" / "agents.json").write_text(json.dumps(agents))
        (self.root / "pipeline" / "workflows" / "mini.json").write_text(json.dumps(
            {"steps": ["script", "render", "log"]}))
        (self.root / "pipeline" / "presets.json").write_text(json.dumps(
            {"select": {"skill": "s", "cameras": ["faceless"]}}))
        code, made = run(["new", "mini"], self.root)
        self.assertEqual(code, 0, made)
        return made["id"]

    def check(self, jid, agent, output):
        """What Task 4.2's `check` command writes."""
        ctx = cli.Ctx(self.root)
        job = ctx.open(jid)
        res = {"ok": True, "failures": [], **cli.check_stamp(job, output)}
        ctx.checks_path(jid, agent, job).write_text(json.dumps(res), encoding="utf-8")

    def rec(self, jid, agent, output):
        return run(["record", jid, agent, "--output", json.dumps(output)], self.root)

    def to_render(self):
        jid = self.render_flow()
        self.check(jid, "script", {"script": "s"})
        self.assertEqual(self.rec(jid, "script", {"script": "s"})[0], 0)
        video = self.root / "final.mp4"
        video.write_bytes(b"first render")
        return jid, {"video": str(video)}, video

    def assert_refused(self, jid, agent, output, words):
        before = self.job_file(jid).read_bytes()
        code, out = self.rec(jid, agent, output)
        self.assertEqual(code, 2, out)
        self.assertIn(words, out["error"])
        self.assertEqual(self.job_file(jid).read_bytes(), before)

    def reject_probe(self, to):
        jid, out, _ = self.to_render()
        self.check(jid, "render", out)
        self.assertEqual(self.rec(jid, "render", out)[0], 0)
        if to:
            run(["reject", jid, "render", "--notes", "n", "--to", "script"], self.root)
            self.check(jid, "script", {"script": "s2"})
            self.assertEqual(self.rec(jid, "script", {"script": "s2"})[0], 0)
        else:                                   # the job is on `log` now: rewind to render itself
            run(["reject", jid, "render", "--notes", "n", "--to", "render"], self.root)
        self.assert_refused(jid, "render", out, "check")

    def test_old_check_is_dead_after_a_reject_to_an_earlier_step(self):        # 1
        self.reject_probe(to=True)

    def test_old_check_is_dead_after_a_reject_of_the_same_step(self):          # 1
        self.reject_probe(to=False)

    def test_unrecorded_check_is_dead_after_a_reject(self):                    # 1
        jid, out, _ = self.to_render()
        self.check(jid, "render", out)
        run(["reject", jid, "render", "--notes", "n"], self.root)
        self.assert_refused(jid, "render", out, "check")

    def test_file_changed_or_gone_after_check_is_refused(self):                # 1
        jid, out, video = self.to_render()
        self.check(jid, "render", out)
        video.write_bytes(b"a second, different render")
        self.assert_refused(jid, "render", out, "changed after `check`")
        video.unlink()
        self.assert_refused(jid, "render", out, "does not exist")
        self.check(jid, "render", out)                       # checked while missing: still refused
        self.assert_refused(jid, "render", out, "does not exist")

    def test_files_inside_a_named_folder_are_covered(self):                    # 1
        jid = self.to_render()[0]
        (self.root / "sb").mkdir()
        scenes = self.root / "sb" / "scenes.js"
        scenes.write_text("a")
        out = {"video": str(self.root / "final.mp4"), "storyboard": {"dir": str(self.root / "sb")}}
        self.check(jid, "render", out)
        scenes.write_text("changed")
        self.assert_refused(jid, "render", out, "changed after `check`")

    def test_set_refuses_keys_of_later_steps(self):                            # 2
        jid = self.render_flow()
        for key in ("video", "post", "release", "metrics", "log_id", "hook_index", "sent", "published_at"):
            code, out = run(["set", jid, f"{key}=x"], self.root)
            self.assertEqual(code, 2, key)
            self.assertIn("cannot set", out["error"])
        self.assertEqual(run(["set", jid, "scriptId=a", "postId=b", "briefId=c"], self.root)[0], 0)

    def test_from_job_drops_dashboard_ids(self):                               # 3
        jid = self.new()
        run(["set", jid, "scriptId=a", "postId=b", "briefId=c"], self.root)
        job = json.loads(self.job_file(jid).read_text(encoding="utf-8"))
        job["data"].update(log_id="l", hook_index=2, angle="keep")
        self.job_file(jid).write_text(json.dumps(job), encoding="utf-8")
        code, made = run(["new", "mini", "--from-job", jid], self.root)
        self.assertEqual(code, 0, made)
        data = json.loads(self.job_file(made["id"]).read_text(encoding="utf-8"))["data"]
        self.assertEqual(sorted(data), ["angle", "camera", "from_job", "hook_index", "preset", "topic"])  # no step writes hooks
        self.assertEqual(run(["set", made["id"], "scriptId=new"], self.root)[0], 0)

    def test_copied_job_folder_is_refused_and_listed_as_broken(self):          # 4
        jid = self.new()
        (self.root / "jobs" / "copy").mkdir()
        self.job_file("copy").write_bytes(self.job_file(jid).read_bytes())
        before = self.job_file(jid).read_bytes()
        for argv in (["next", "copy"], ["cancel", "copy"]):
            code, out = run(argv, self.root)
            self.assertEqual(code, 2, argv)
            self.assertIn("folder", out["error"])
        rows = {r["id"]: r for r in run(["list"], self.root)[1]}
        self.assertEqual(sorted(rows), sorted(["copy", jid]))
        self.assertIn("folder", rows["copy"]["error"])
        self.assertEqual(self.job_file(jid).read_bytes(), before)

    def test_run_keys_cannot_be_seeded(self):                                  # 5
        for extra in (["--seed", "sent=x"], ["--seed", "published_at=x"], ["--seed-json", '{"post": {}}'],
                      ["--seed", "scriptId=x"]):
            for cmd in ("new", "validate"):
                code, out = run([cmd, "mini", "--seed", "topic=t", *extra], self.root)
                self.assertEqual(code, 2, (cmd, extra))
                self.assertIn("cannot seed", out["error"])
        self.assertFalse((self.root / "jobs").exists())

    def test_output_must_be_an_object(self):                                   # 6
        jid = self.new()
        before = self.job_file(jid).read_bytes()
        for bad in ('["script"]', '[{"script": "s"}]'):
            code, out = run(["record", jid, "script", "--output", bad, "--critic", PASS], self.root)
            self.assertEqual(code, 2)
            self.assertIn("must be a JSON object", out["error"])
        self.assertEqual(self.job_file(jid).read_bytes(), before)

    def test_record_checks_state_and_agent_before_looking_for_checks(self):    # 7
        jid = self.render_flow()
        for agent in ("render", "nope"):
            code, out = self.rec(jid, agent, {"video": "v"})
            self.assertIn("cannot record", out["error"], agent)
        run(["cancel", jid], self.root)
        code, out = self.rec(jid, "script", {"script": "s"})
        self.assertEqual(code, 2)
        self.assertIn("is cancelled", out["error"])

    def test_bad_workflow_shows_validate_errors(self):                         # 8
        for text in ("{}", '{"steps": 5}'):
            (self.root / "pipeline" / "workflows" / "mini.json").write_text(text)
            for cmd in ("new", "validate"):
                code, out = run([cmd, "mini"], self.root)
                self.assertEqual(code, 1, (cmd, text, out))
                self.assertIn('"steps" must be', out["errors"][0])

    def test_workflow_name_that_cannot_be_a_job_id(self):                      # 9
        (self.root / "pipeline" / "workflows" / "my flow.json").write_text(json.dumps({"steps": ["script"]}))
        for cmd in ("new", "validate"):
            code, out = run([cmd, "my flow", "--seed", "topic=t"], self.root)
            self.assertEqual(code, 1, (cmd, out))
            self.assertIn("workflow name 'my flow'", out["errors"][0])
        self.assertFalse((self.root / "jobs").exists())

    def test_preset_flags_and_kit_are_validated(self):                         # 10, 11
        self.render_flow()
        cases = (({"skill": "s", "pipeline_ready": "false"}, "true or false"),
                 ({"skill": "s", "pipeline_ready": 0}, "true or false"),
                 ({"skill": "s", "pipeline_ready": None}, "true or false"),
                 ({"skill": None}, "no kit"), ({}, "no kit"))
        for preset, words in cases:
            (self.root / "pipeline" / "presets.json").write_text(json.dumps(
                {"select": {"cameras": ["faceless"], **preset}}))
            code, out = run(["validate", "mini"], self.root)
            self.assertEqual(code, 1, (preset, out))
            self.assertIn(words, out["errors"][0])
        (self.root / "pipeline" / "presets.json").write_text(json.dumps(
            {"select": {"cameras": ["faceless"], "skill": None, "kit": "k", "pipeline_ready": True}}))
        self.assertEqual(run(["validate", "mini"], self.root)[0], 0)


STYLE_AGENTS = {
    "script": {"reads": ["topic"], "writes": ["script"], "model": "code", "gate": True},
    "voice": {"reads": ["script"], "writes": ["media"], "model": "human"},
    "align": {"reads": ["media"], "writes": ["words"], "model": "code"},
    "storyboard": {"reads": ["words", "preset", "camera"], "writes": ["storyboard"], "model": "code", "gate": True},
    "render": {"reads": ["storyboard", "preset"], "writes": ["video"], "model": "code"},
    "cover": {"reads": ["video"], "writes": ["cover"], "model": "code"},
    "release": {"reads": ["cover"], "writes": ["release"], "model": "code", "gate": True},
}
STYLES = {"calm": {"skill": "s", "cameras": ["faceless"], "description": "slow"},
          "bold": {"skill": "s", "cameras": ["faceless"], "description": "loud"},
          "face": {"skill": "s", "cameras": ["facecam"], "description": "talking head"},
          "old": {"skill": "s", "cameras": ["faceless"], "pipeline_ready": False}}
CHOICES = [{"name": "bold", "description": "loud"}, {"name": "calm", "description": "slow"}]


class StyleCliTest(unittest.TestCase):
    """Task 2.5: new / validate / style / presets, and --from-job."""
    job_file, config = CliTest.job_file, CliTest.config
    tearDown = CliTest.tearDown

    def setUp(self):
        CliTest.setUp(self)
        (self.root / "pipeline" / "agents.json").write_text(json.dumps(STYLE_AGENTS))
        (self.root / "pipeline" / "presets.json").write_text(json.dumps(STYLES))
        self.workflow("video", list(STYLE_AGENTS))
        self.workflow("text", ["script"])
        self.config(defaults={"preset": "calm"})

    def workflow(self, name, steps):
        (self.root / "pipeline" / "workflows" / f"{name}.json").write_text(json.dumps({"steps": steps}))

    def new(self, *extra, workflow="video"):
        code, made = run(["new", workflow, "--seed", "topic=t", *extra], self.root)
        self.assertEqual(code, 0, made)
        return made["id"]

    def data(self, jid):
        return json.loads(self.job_file(jid).read_text(encoding="utf-8"))["data"]

    def pair(self, jid):
        data = self.data(jid)
        return data.get("preset"), data.get("style_why")

    def ask(self, argv, words):
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = cli.main(argv, root=self.root)
        self.assertEqual(code, 3, buf.getvalue())
        self.assertEqual(buf.getvalue().count(chr(10)), 1)
        out = json.loads(buf.getvalue())
        self.assertEqual((out["ask"], out["choices"]), ("style", CHOICES))
        self.assertIn(words, out["reason"])

    def unchanged(self, argv, code, words):
        before = self.job_file(argv[1]).read_bytes()
        buf = io.StringIO()
        with redirect_stdout(buf):
            got = cli.main(argv, root=self.root)
        self.assertEqual(got, code, buf.getvalue())
        out = json.loads(buf.getvalue())
        self.assertIn(words, out.get("error") or out.get("reason"))
        self.assertEqual(self.job_file(argv[1]).read_bytes(), before)

    def test_new_asks_and_creates_no_job(self):
        for cmd in ("new", "validate"):
            self.ask([cmd, "video", "--seed", "topic=t", "--seed", "account=ig-example"], "ig-example")
            self.ask([cmd, "video", "--seed", "topic=t", "--seed", "preset=nope"], "unknown preset")
        self.assertFalse((self.root / "jobs").exists())

    def test_new_stores_the_style_and_why(self):
        self.assertEqual(self.pair(self.new()), ("calm", "default"))
        self.assertEqual(self.pair(self.new("--seed", "preset=bold")), ("bold", "asked"))
        self.assertEqual(self.pair(self.new("--seed-json", '{"preset": "bold"}')), ("bold", "asked"))
        self.config(account_styles={"ig-example": "bold"})
        self.assertEqual(self.pair(self.new("--seed", "account=ig-example")), ("bold", "account"))

    def test_a_default_is_not_a_named_style(self):
        self.ask(["new", "video", "--seed", "topic=t", "--seed", "account=ig-example"], "ig-example")
        self.config(defaults={"preset": "calm", "account": "ig-example"})
        self.ask(["new", "video", "--seed", "topic=t"], "ig-example")

    def test_workflow_without_video_never_asks(self):
        jid = self.new("--seed", "account=ig-example", "--seed", "preset=nope", workflow="text")
        self.assertEqual(self.data(jid)["preset"], "nope")
        self.assertIsNone(self.data(self.new("--seed", "account=ig-example", workflow="text")).get("style_why"))

    def test_no_ready_style_is_an_error(self):
        (self.root / "pipeline" / "presets.json").write_text(json.dumps({"calm": STYLES["old"]}))
        for cmd in ("new", "validate"):
            code, out = run([cmd, "video", "--seed", "topic=t", "--seed", "account=ig-example"], self.root)
            self.assertEqual(code, 1, out)
            self.assertIn("no ready style", out["errors"][-1])

    def test_named_style_with_the_wrong_camera_is_refused(self):
        code, out = run(["new", "video", "--seed", "topic=t", "--seed", "preset=face"], self.root)
        self.assertEqual(code, 1, out)
        self.assertIn("no faceless mode", out["errors"][0])

    def test_style_why_is_protected(self):
        jid = self.new()
        for argv in (["set", jid, "style_why=account"], ["set", jid, "preset=bold"],
                     ["new", "video", "--seed", "topic=t", "--seed", "style_why=account"],
                     ["new", "video", "--seed-json", '{"style_why": "account"}']):
            code, out = run(argv, self.root)
            self.assertEqual(code, 2, (argv, out))

    def test_from_job_keeps_the_style_for_the_same_account(self):
        src = self.new("--seed", "account=ig-example", "--seed", "preset=bold")
        for extra in ([], ["--seed", "account=ig-example"]):
            jid = self.new("--from-job", src, *extra)
            self.assertEqual(self.pair(jid), ("bold", "asked"))

    def test_from_job_for_another_account_picks_again(self):
        src = self.new("--seed", "account=ig-example", "--seed", "preset=bold")
        self.ask(["new", "video", "--from-job", src, "--seed", "account=ig-second"], "ig-second")
        self.config(account_styles={"ig-second": "calm"})
        self.assertEqual(self.pair(self.new("--from-job", src, "--seed", "account=ig-second")), ("calm", "account"))

    def test_from_job_does_not_name_an_unpicked_default(self):
        src = self.new("--seed", "account=ig-example", workflow="text")        # holds only the default
        self.ask(["new", "video", "--from-job", src], "ig-example")

    def presets(self, *names):
        (self.root / "pipeline" / "presets.json").write_text(json.dumps({n: STYLES[n] for n in names}))

    def test_from_job_picks_again_when_the_account_style_changed(self):
        self.config(account_styles={"ig-example": "calm"})
        src = self.new("--seed", "account=ig-example")
        self.assertEqual(self.pair(src), ("calm", "account"))
        self.config(account_styles={"ig-example": "bold"})
        self.assertEqual(self.pair(self.new("--from-job", src)), ("bold", "account"))

    def test_from_job_picks_again_after_only_one(self):
        self.presets("calm", "face")
        src = self.new("--seed", "account=ig-example")
        self.assertEqual(self.pair(src), ("calm", "only_one"))
        self.presets("calm", "face", "bold")
        self.ask(["new", "video", "--from-job", src], "ig-example")

    def test_from_job_picks_again_after_a_default(self):
        src = self.new()
        self.assertEqual(self.pair(src), ("calm", "default"))
        self.config(defaults={"preset": "bold"})
        self.assertEqual(self.pair(self.new("--from-job", src)), ("bold", "default"))
        self.ask(["new", "video", "--from-job", src, "--seed", "account=ig-example"], "ig-example")

    def test_from_job_keeps_a_switched_style(self):
        self.config(account_styles={"ig-example": "calm"})
        src = self.new("--seed", "account=ig-example")
        self.assertEqual(run(["style", src, "bold"], self.root)[0], 0)
        self.assertEqual(self.pair(self.new("--from-job", src)), ("bold", "asked"))

    def test_a_job_without_video_does_not_turn_a_picked_style_into_an_asked_one(self):
        self.config(account_styles={"ig-example": "calm"})
        src = self.new("--seed", "account=ig-example")
        text = self.new("--from-job", src, workflow="text")
        self.assertEqual(self.pair(text), ("calm", None))              # still there for the steps to read
        self.config(account_styles={"ig-example": "bold"})
        self.assertEqual(self.pair(self.new("--from-job", text)), ("bold", "account"))

    def test_from_job_keeps_the_hook_only_if_it_is_not_written_again(self):
        src = self.new("--seed", "preset=bold")
        job = json.loads(self.job_file(src).read_text(encoding="utf-8"))
        job["data"].update(script="s", hooks=["a", "b"], hook_index=1)
        self.job_file(src).write_text(json.dumps(job), encoding="utf-8")
        agents = dict(STYLE_AGENTS, hooks={"reads": ["script"], "writes": ["hooks"], "model": "code"},
                      script=dict(STYLE_AGENTS["script"], writes=["script", "hooks"]),
                      draft={"reads": ["topic"], "writes": ["hooks"], "model": "code"})
        (self.root / "pipeline" / "agents.json").write_text(json.dumps(agents))
        self.workflow("again", ["voice"])
        self.workflow("rehook", ["hooks"])
        self.assertEqual(self.data(self.new("--from-job", src, workflow="again"))["hook_index"], 1)
        self.workflow("redraft", ["draft"])                    # decided by what a step writes, not its name
        for wf in ("text", "rehook", "redraft", "video"):
            self.assertNotIn("hook_index", self.data(self.new("--from-job", src, workflow=wf)), wf)
        agents["script"] = STYLE_AGENTS["script"]              # a "script" step that writes no hooks
        (self.root / "pipeline" / "agents.json").write_text(json.dumps(agents))
        self.assertEqual(self.data(self.new("--from-job", src, workflow="text"))["hook_index"], 1)
        for argv in (["set", src, "hook_index=0"], ["new", "again", "--from-job", src, "--seed", "hook_index=0"]):
            self.assertEqual(run(argv, self.root)[0], 2, argv)

    def test_presets_shows_ready(self):
        _, out = run(["presets"], self.root)
        self.assertEqual({n: p["ready"] for n, p in out.items()},
                         {"calm": True, "bold": True, "face": True, "old": False})

    def test_style_refusals(self):
        jid = self.new()
        for name, words in (("nope", "unknown preset"), ("old", "not pipeline-ready")):
            self.ask(["style", jid, name], words)
            self.unchanged(["style", jid, name], 3, words)
        self.unchanged(["style", jid, "face"], 2, "no faceless mode")
        self.unchanged(["style", jid, "face"], 2, "Ready styles: bold, calm")
        self.unchanged(["style", jid, "calm"], 2, "already")
        self.unchanged(["style", jid, "bold", "--camera", "selfie"], 2, "invalid choice")
        self.unchanged(["style", self.new(workflow="text"), "nope"], 2, "makes no video")
        run(["cancel", jid], self.root)
        self.unchanged(["style", jid, "nope"], 2, "is cancelled")

    def test_style_with_a_camera(self):
        jid = self.new()
        code, res = run(["style", jid, "face", "--camera", "facecam"], self.root)
        self.assertEqual((code, res["preset"], res["next"]["agent"]), (0, "face", "script"), res)
        self.assertEqual(self.data(jid)["camera"], "facecam")

    def test_switch_at_the_release_gate(self):
        self.config(account_styles={"ig-example": "calm"})
        jid = self.new("--seed", "account=ig-example")
        outputs = {"script": {"script": "s"}, "voice": {"media": "m"}, "align": {"words": "w"},
                   "storyboard": {"storyboard": "sb"}, "render": {"video": "v"}, "cover": {"cover": "c"},
                   "release": {"release": "r"}}

        def play(agents):
            for agent in agents:
                code, res = run(["record", jid, agent, "--output", json.dumps(outputs[agent])], self.root)
                self.assertEqual(code, 0, res)
                if STYLE_AGENTS[agent].get("gate") and agent != "release":
                    run(["approve", jid, agent, "--by", "chat", "--yes-text", "yes"], self.root)

        play(outputs)
        self.assertEqual(run(["next", jid], self.root)[1]["for"], "approval")
        code, res = run(["style", jid, "bold"], self.root)
        self.assertEqual((code, res["next"]["agent"], res["next"]["inputs"]["preset"]), (0, "storyboard", "bold"))
        self.assertEqual(self.pair(jid), ("bold", "asked"))
        data = self.data(jid)
        self.assertEqual((data["script"], data["media"], data["words"]), ("s", "m", "w"))
        for key in ("storyboard", "video", "cover", "release"):
            self.assertNotIn(key, data)
        code, _ = run(["approve", jid, "release", "--by", "chat", "--yes-text", "y"], self.root)
        self.assertEqual(code, 2)                                        # the old yes gate is gone
        play(["storyboard", "render", "cover", "release"])
        self.assertEqual(run(["next", jid], self.root)[1],
                         {"status": "waiting", "agent": "release", "for": "approval", "reason": "gate"})
        config = json.loads((self.root / "pipeline.config.json").read_text(encoding="utf-8"))
        self.assertEqual(config["account_styles"], {"ig-example": "calm"})     # one reel only


if __name__ == "__main__":
    unittest.main()
