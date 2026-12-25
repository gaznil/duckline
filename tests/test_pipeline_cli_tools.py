import io
import json
import os
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

from tools.pipeline import checks as K
from tools.pipeline import cli
from tools.pipeline import post as P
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
AT = "2026-12-20T10:00:00+00:00"
YES = {"approved": True, "approved_by": "chat", "approved_at": AT, "yes_text": "yes"}
FAKE_STT = '''
def from_text(text, duration):
    toks = text.split()
    step = duration / len(toks)
    words = [{"text": t, "start": i * step, "end": (i + 1) * step} for i, t in enumerate(toks)]
    return {"engine": "text", "words": words, "segments": []}


def transcribe(path, engine, model="m", whisper_model="s", language=None, script=None, duration=None):
    print("loading model")                                   # a kit may print: stdout stays JSON
    if engine == "elevenlabs":
        raise ValueError("ElevenLabs Scribe failed: 401")
    if language == "empty":
        return {"engine": "fake", "words": [], "segments": []}
    return {**from_text(script, duration), "engine": "fake:" + str(language)}
'''


def run(argv, root=ROOT):
    buf = io.StringIO()
    with redirect_stdout(buf):
        code = cli.main(argv, root=root)
    return code, json.loads(buf.getvalue())


class Base(unittest.TestCase):
    CFG = {}

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)
        self.ledger = self.d / "yt_uploaded.json"
        patch = mock.patch("tools.sos.yt_upload.LEDGER", self.ledger)     # never the owner's real one
        patch.start()
        self.addCleanup(patch.stop)
        self.cfg()

    def tearDown(self):
        os.environ.pop("PIPELINE_CONFIG", None)
        self.tmp.cleanup()

    def cfg(self, **over):
        path = self.d / "cfg.json"
        path.write_text(json.dumps({"jobs_dir": str(self.d / "jobs"),
                                    "results_log": str(self.d / "jobs" / "results.jsonl"), **self.CFG, **over}),
                        encoding="utf-8")
        os.environ["PIPELINE_CONFIG"] = str(path)

    def job(self, jid):
        return json.loads((self.d / "jobs" / jid / "job.json").read_text(encoding="utf-8"))

    def put(self, job):
        folder = self.d / "jobs" / job["id"]
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "job.json").write_text(json.dumps(job), encoding="utf-8")

    def hand_job(self, jid="j1", steps=("release", "send"), step=0, status="running", data=None, history=None):
        """A job written by hand, at the step under test. Its post's final.mp4 exists, and a release yes in
        `history` is a yes for exactly this post."""
        job = {"id": jid, "workflow": "x", "steps": list(steps), "seed": [], "status": status, "step": step,
               "created": AT, "data": data or {}, "history": history or {}, "calls": 0, "max_calls": 8}
        self.put(job)
        if (job["data"].get("post") or {}).get("video") == "final.mp4":
            (self.d / "jobs" / jid / "final.mp4").write_bytes(b"video")
        if "release" in job["history"]:
            job["history"] = {**job["history"], "release": {
                **job["history"]["release"], "stamp": P.stamp(job, [self.d / "jobs" / jid, ROOT])}}
            self.put(job)
        return jid

    def broken(self, jid="broken"):
        (self.d / "jobs" / jid).mkdir(parents=True, exist_ok=True)
        (self.d / "jobs" / jid / "job.json").write_text("{half", encoding="utf-8")


def post(*targets, **over):
    return {"caption": "c #a #b #c", "hashtags": ["#a", "#b", "#c"], "keyword": "PDF", "dm": None, "hook": "h",
            "video": "final.mp4", "cover": None, "ai_disclosure": {"needed": False, "parts": []},
            "targets": [{"target": t, "route": "manual"} for t in targets or ("instagram.reel",)], **over}


class DemoFlowTest(Base):
    def to_release(self):
        _, made = run(["new", "demo", "--seed", "topic=free PDF readers"])
        jid = made["id"]
        code, chk = run(["check", jid, "script", "--output", json.dumps(SCRIPT)])
        self.assertEqual(code, 0, chk)
        self.assertTrue(Path(chk["path"]).exists())
        _, res = run(["record", jid, "script", "--output", json.dumps(SCRIPT), "--critic", PASS])
        self.assertEqual(res["decision"], "wait", res)
        run(["approve", jid, "script", "--by", "chat", "--yes-text", "yes"])
        _, chk = run(["check", jid, "beat-sheet", "--output", json.dumps(BEATS)])
        self.assertTrue(chk["checks"]["ok"])
        run(["record", jid, "beat-sheet", "--output", json.dumps(BEATS)])
        _, res = run(["package", jid])
        self.assertEqual(res["decision"], "pass", res)
        _, res = run(["release", jid])
        self.assertEqual(res["decision"], "wait", res)
        return jid, res

    def test_record_reads_checks_only_from_the_check_file(self):     # E7
        _, made = run(["new", "demo", "--seed", "topic=free PDF readers"])
        jid = made["id"]
        code, out = run(["record", jid, "script", "--output", json.dumps(SCRIPT), "--critic", PASS])
        self.assertEqual(code, 2)
        self.assertIn("run `check", out["error"])
        code, chk = run(["check", jid, "script", "--output", json.dumps(SCRIPT)])
        self.assertEqual(Path(chk["path"]).name, "checks-script-r1.json")
        saved = json.loads(Path(chk["path"]).read_text(encoding="utf-8"))
        self.assertEqual({k: saved[k] for k in ("output_sha", "files", "rewinds")},
                         cli.check_stamp(self.job(jid), SCRIPT))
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
        code, res = run(["sent", jid, "--target", "instagram.reel", "--status", "sending"])
        self.assertEqual(code, 2)
        run(["approve", jid, "release", "--by", "chat", "--yes-text", "yes post it"])
        _, h = run(["caption-hash", jid])                                          # G2: stored on the posts doc
        doc = {"id": "p1", "source": "pipeline", "status": "handed_off", "captionHash": h["captionHash"]}
        caption = self.job(jid)["data"]["post"]["caption"]
        _, dup = run(["dup-check", "--reel", json.dumps({"id": "M1", "caption": caption}),
                      "--docs", json.dumps([doc])])
        self.assertTrue(dup["skip"])
        _, plan = run(["send-plan", jid])
        self.assertEqual(([t["target"] for t in plan["todo"]], plan["verify"]), (["instagram.reel"], []))
        run(["sent", jid, "--target", "instagram.reel", "--status", "sending"])       # E11: before the call
        _, plan = run(["send-plan", jid])
        self.assertEqual(([t["target"] for t in plan["verify"]], plan["todo"]), (["instagram.reel"], []))
        self.assertEqual(plan["verify"][0]["attempt"], 1)
        _, res = run(["sent", jid, "--target", "instagram.reel", "--status", "handed_off"])
        self.assertEqual((res["done"], res["decision"], res["next"]["status"]), (True, "done", "done"))
        code, out = run(["reject", jid, "release", "--notes", "x", "--to", "script"])
        self.assertEqual(code, 2)                                   # E12: a done job never rewinds
        code, out = run(["log", jid])
        self.assertEqual(code, 2)                                   # E26: log guard (demo has no log step)
        self.assertFalse((self.d / "jobs" / "results.jsonl").exists())
        self.assertEqual(run(["sent-ids"])[1], [])                  # handed off, no media id yet
        _, res = run(["sent", jid, "--target", "instagram.reel", "--status", "posted", "--id", "M1"])
        self.assertNotIn("decision", res)                           # `send` is recorded once
        self.assertEqual(run(["sent-ids"])[1], ["M1"])              # F3: sos-inbox 1b3 skips this id

    def test_caption_change_at_release_is_an_edit_plus_recheck(self):              # E14
        jid, res = self.to_release()
        old = self.job(jid)["data"]["post"]
        code, out = run(["approve", jid, "release", "--by", "chat", "--yes-text", "yes",
                         "--edits", json.dumps({"post": {**old, "caption": "x" * 2300}})])
        self.assertEqual(code, 2)
        self.assertIn("package checks", out["error"])
        for edits in ({"hook_index": 1}, {"post": old, "hook_index": 1}, {"release": {"message": "z"}}):
            code, out = run(["approve", jid, "release", "--by", "chat", "--yes-text", "yes",
                             "--edits", json.dumps(edits)])
            self.assertEqual(code, 2, edits)
            self.assertIn("in `post`", out["error"])
        self.assertEqual(self.job(jid)["status"], "waiting")
        for key in ("ai_disclosure", "targets", "dm"):
            code, out = run(["approve", jid, "release", "--by", "chat", "--yes-text", "yes",
                             "--edits", json.dumps({"post": {k: v for k, v in old.items() if k != key}})])
            self.assertEqual(code, 2, key)
            self.assertIn(f"'{key}'", out["error"])
        new = {**old, "caption": old["caption"].replace("Nine readers", "9 readers")}
        code, out = run(["approve", jid, "release", "--by", "chat", "--yes-text", "yes, with my caption",
                         "--edits", json.dumps({"post": new})])
        self.assertEqual(code, 0, out)
        self.assertTrue(self.job(jid)["data"]["post"]["caption"].startswith("9 readers"))
        code, out = run(["approve", jid, "send", "--by", "chat", "--yes-text", "y", "--edits", '{"script": "z"}'])
        self.assertEqual(code, 2)


class CheckTest(Base):
    def new(self):
        return run(["new", "demo", "--seed", "topic=free PDF readers"])[1]["id"]

    def test_a_machine_problem_writes_no_checks_file_and_uses_no_round(self):
        jid = self.new()
        for error in (ToolMissing("ffmpeg"), OSError("chrome failed"), ValueError("no probe output"),
                      subprocess.TimeoutExpired("chrome", 120), subprocess.CalledProcessError(1, "ffmpeg")):
            with mock.patch.object(K, "run", side_effect=error):
                code, out = run(["check", jid, "script", "--output", json.dumps(SCRIPT)])
            self.assertEqual((code, list(out)), (2, ["error"]), error)
        self.assertEqual(list((self.d / "jobs" / jid).glob("checks-*")), [])
        self.assertEqual(self.job(jid)["history"], {})

    def test_the_files_are_stamped_after_the_checks_ran(self):
        jid = self.new()
        made = self.d / "made.txt"

        def checks(*args, **kwargs):
            made.write_text("written by the check", encoding="utf-8")
            return K.result([])

        with mock.patch.object(K, "run", side_effect=checks):
            _, chk = run(["check", jid, "script", "--output", json.dumps({**SCRIPT, "file": str(made)})])
        saved = json.loads(Path(chk["path"]).read_text(encoding="utf-8"))
        self.assertEqual(saved["files"], cli.file_stamps({"file": str(made)}))

    def test_a_failed_render_check_names_the_fix(self):
        jid = self.hand_job(steps=("render",))
        with mock.patch.object(K, "run", return_value=K.result(["loudness -20 LUFS"])):
            _, chk = run(["check", jid, "render", "--output", "{}"])
        self.assertEqual(chk["checks"]["fix"], "remix")

    def test_an_agent_without_checks_or_unknown_is_refused(self):
        jid = self.new()
        for agent, words in (("release", "no code checks"), ("nope", "unknown agent")):
            code, out = run(["check", jid, agent, "--output", "{}"])
            self.assertEqual(code, 2)
            self.assertIn(words, out["error"])

    def test_an_unreadable_job_is_skipped_and_named(self):
        jid = self.new()
        self.broken()
        self.put({"id": "copied"})                                   # loads, but is no job
        code, chk = run(["check", jid, "script", "--output", json.dumps(SCRIPT)])
        self.assertEqual(code, 0, chk)
        self.assertEqual(sorted(w.split(":")[0] for w in chk["warnings"]), ["broken", "copied"])
        _, health = run(["health"])
        self.assertEqual(len(health["warnings"]), 2)
        code, out = run(["sent-ids"])
        self.assertEqual(code, 2, out)                               # the double-post guard fails loudly

    def test_dup_check_refuses_what_is_not_posts(self):
        for reel, docs in (("[]", "[]"), ("{}", "{}"), ("{}", '["x"]')):
            code, out = run(["dup-check", "--reel", reel, "--docs", docs])
            self.assertEqual(code, 2, (reel, docs, out))


class VideoJobTest(Base):
    def make_video_job(self):
        code, made = run(["new", "make-video", "--seed", f"script={SCRIPT['script']}", "--seed-json",
                          '{"media": {"path": "missing.wav", "kind": "voice"}}'])
        self.assertEqual(code, 0, made)
        stt = {"engine": "test", "words": [{"text": w, "start": i * 0.3, "end": i * 0.3 + 0.25}
                                           for i, w in enumerate(SCRIPT["script"].split())], "segments": []}
        sttf = self.d / "stt.json"
        sttf.write_text(json.dumps(stt), encoding="utf-8")
        return made["id"], sttf

    def measured(self):
        return (mock.patch.object(K, "intervals", return_value=[]), mock.patch.object(K, "peak", return_value=-3.0))

    def test_align_with_given_stt(self):
        jid, sttf = self.make_video_job()
        a, b = self.measured()
        with a, b:
            _, res = run(["align", jid, "--stt-json", str(sttf)])
        self.assertEqual(res["decision"], "pass", res)
        self.assertEqual(res["next"]["agent"], "storyboard")
        words = json.loads(Path(self.job(jid)["data"]["words"]).read_text(encoding="utf-8"))
        self.assertEqual(words["mode"], "word")

    def test_missing_ffmpeg_is_an_error_not_a_quality_fail(self):                  # E10
        jid, sttf = self.make_video_job()
        with mock.patch.object(K, "intervals", side_effect=ToolMissing("ffmpeg", "install it")):
            code, out = run(["align", jid, "--stt-json", str(sttf)])
        self.assertEqual(code, 2)
        self.assertIn("ffmpeg", out["error"])
        self.assertEqual(run(["next", jid])[1]["agent"], "align")   # the job did not advance

    def test_align_on_the_wrong_step_touches_nothing_and_runs_no_stt(self):
        jid, sttf = self.make_video_job()
        a, b = self.measured()
        with a, b:
            run(["align", jid, "--stt-json", str(sttf)])
        words = self.d / "jobs" / jid / "words.json"
        words.write_text("kept", encoding="utf-8")
        with mock.patch.object(K, "intervals", side_effect=AssertionError("measured")):
            code, out = run(["align", jid, "--stt-json", str(sttf)])
        self.assertEqual(code, 2)
        self.assertIn("cannot record", out["error"])
        self.assertEqual(words.read_text(encoding="utf-8"), "kept")


class PackageTest(Base):
    def test_package_stores_absolute_file_names(self):
        data = {"hooks": [{"text": "h"}], "post_captions": ["c"], "hashtags": ["#a", "#b", "#c"], "goal": "reach",
                "keyword": None, "video": "final.mp4"}
        jid = self.hand_job("j1", steps=("package", "release"), data=data)
        (self.d / "jobs" / jid / "final.mp4").write_bytes(b"x")
        code, res = run(["package", jid])
        self.assertEqual((code, res["decision"]), (0, "pass"), res)   # the Hub item and send-plan get this path
        self.assertEqual(res["post"]["video"], str((self.d / "jobs" / jid / "final.mp4").resolve()))


class ReleaseEditTest(Base):
    def test_an_edited_post_keeps_absolute_file_names(self):
        jid = "j1"
        folder = self.d / "jobs" / jid
        shown = post(keyword=None, video="final.mp4", cover=str((folder / "cover.png").resolve()))
        self.hand_job(jid, data={"topic": "t", "keyword": None, "goal": "reach", "post": shown})
        (folder / "cover.png").write_bytes(b"x")
        run(["release", jid])
        edited = post(keyword=None, video="final.mp4", cover="cover.png", caption="new #a #b #c")
        code, out = run(["approve", jid, "release", "--by", "chat", "--yes-text", "yes",
                         "--edits", json.dumps({"post": edited})])
        self.assertEqual(code, 0, out)
        got = self.job(jid)["data"]["post"]
        for key, name in (("video", "final.mp4"), ("cover", "cover.png")):
            self.assertEqual(got[key], str((self.d / "jobs" / jid / name).resolve()))


class OwnKitTest(Base):
    """video-prep and align use the preset's own kit (F1, E4)."""
    def setUp(self):
        super().setUp()
        self.kit = self.d / "my-kit"
        self.kit.mkdir()
        (self.kit / "stt.py").write_text(FAKE_STT, encoding="utf-8")
        (self.d / "presets.json").write_text(json.dumps({
            "house": {"skill": "x", "kit": str(self.d / "old"), "cameras": ["faceless", "facecam"], "probe": False,
                      "pipeline_ready": False},
            "mine": {"skill": "x", "kit": str(self.kit), "cameras": ["faceless"], "probe": False}}), encoding="utf-8")
        self.cfg(presets_file=str(self.d / "presets.json"))

    def new(self, preset="mine", script="one two three"):
        return run(["new", "make-video", "--seed", f"script={script}", "--seed", f"preset={preset}", "--seed",
                    "camera=faceless", "--seed-json", '{"media": {"path": "a.wav", "kind": "voice"}}'])

    def align(self, jid, *extra):
        with mock.patch.object(K, "intervals", return_value=[]), mock.patch.object(K, "peak", return_value=-3.0), \
                mock.patch.object(K, "ffprobe", return_value={"duration": 3.0}):
            return run(["align", jid, *extra])

    def test_not_ready_preset_is_refused(self):
        code, out = self.new("house")
        self.assertEqual((code, out["ask"]), (3, "style"), out)
        self.assertIn("not pipeline-ready", out["reason"])

    def test_filmed_workflow_needs_a_facecam_preset(self):
        code, out = run(["validate", "daily-reel", "--seed", "preset=mine", "--seed", "camera=faceless"])
        self.assertEqual(code, 1, out)
        self.assertIn("films you", " ".join(out["errors"]))

    def test_video_prep_uses_the_preset_kit_and_style(self):
        _, made = self.new()
        with mock.patch("tools.pipeline.video.prepare", return_value={"ok": True}) as prep:
            code, out = run(["video-prep", made["id"]])
        self.assertEqual(code, 0, out)
        self.assertEqual(Path(prep.call_args[0][1]), self.kit)
        self.assertEqual(prep.call_args.kwargs["style"], "mine")

    def test_align_runs_the_kit_stt_with_the_speech_language(self):
        self.cfg(presets_file=str(self.d / "presets.json"), speech_language="xx")
        _, made = self.new()
        code, res = self.align(made["id"])
        self.assertEqual((code, res["decision"]), (0, "pass"), res)
        self.assertEqual(self.job(made["id"])["data"]["align"]["engine"], "fake:xx")

    def test_stt_none_times_the_script_and_asks(self):
        for mode in ("spoken", "translated"):
            self.cfg(presets_file=str(self.d / "presets.json"), stt="none", caption_mode=mode)
            _, made = self.new()
            code, res = self.align(made["id"])
            self.assertEqual((code, res["decision"]), (0, "wait"), res)

    def test_stt_failures_stop_with_the_cause(self):
        for over, words in (({"stt": "elevenlabs"}, "Scribe failed"), ({"speech_language": "empty"}, "empty"),
                            ({"speech_language": "empty", "caption_mode": "translated"}, "no speech segments")):
            self.cfg(presets_file=str(self.d / "presets.json"), **over)
            _, made = self.new()
            code, out = self.align(made["id"])
            self.assertEqual(code, 2, out)
            self.assertIn(words, out["error"])
            self.assertEqual(self.job(made["id"])["history"], {})


CUT = "2026-12-20T10:05:00+00:00"       # a send old enough to be called cut off


class SendingTest(Base):
    def test_a_posted_composio_reel_with_a_local_cover_tells_the_steps(self):
        cover = dict(post(), cover="c.png", targets=[{"target": "instagram.reel", "route": "composio"}])
        jid = self.hand_job("k1", step=1, data={"post": cover}, history={"release": dict(YES)})
        self.sent(jid, "sending")
        self.assertIn("three dots, Edit, Cover", self.sent(jid, "posted", "--id", "M1")[1]["tell_owner"])
    def released(self, jid="j1", *targets, **data):
        return self.hand_job(jid, step=1, data={"post": post(*targets), **data}, history={"release": dict(YES)})

    def sent(self, jid, status, *extra, target="instagram.reel"):
        return run(["sent", jid, "--target", target, "--status", status, *extra])

    def test_two_runners_recover_from_one_crash_and_only_one_gets_through(self):
        jid = self.released()
        self.assertEqual(self.sent(jid, "sending", "--at", CUT)[1]["attempt"], 1)
        a = run(["send-plan", jid])[1]["verify"][0]["attempt"]
        b = run(["send-plan", jid])[1]["verify"][0]["attempt"]
        self.assertEqual((a, b), (1, 1))
        code, res = self.sent(jid, "sending", "--verified-absent", str(a), "--again-yes-text", "yes, post it")
        self.assertEqual((code, res["attempt"]), (0, 2), res)
        code, out = self.sent(jid, "sending", "--verified-absent", str(b))
        self.assertEqual(code, 2)
        self.assertIn("attempt", out["error"])

    def test_a_stalled_runners_late_failed_reopens_nothing(self):
        jid = self.released()
        a = self.sent(jid, "sending", "--at", CUT)[1]["attempt"]                     # A stalls
        b = self.sent(jid, "sending", "--verified-absent", str(a), "--again-yes-text", "yes")[1]
        self.assertEqual(b["attempt"], 2)
        for extra in ((), ("--attempt", str(a))):
            code, out = self.sent(jid, "failed", *extra)
            self.assertEqual(code, 2, out)
            self.assertIn("attempt", out["error"])
        self.assertEqual(run(["send-plan", jid])[1]["todo"], [])                     # C finds nothing to send
        self.assertEqual(self.sent(jid, "failed", "--attempt", "2")[0], 0)

    def test_verified_absent_is_only_for_sending(self):
        jid = self.released()
        self.sent(jid, "sending")
        for status in ("queued", "failed", "posted", "handed_off"):
            code, out = self.sent(jid, status, "--verified-absent", "1")
            self.assertEqual(code, 2, status)
            self.assertIn("--verified-absent", out["error"])

    def copy_of(self, source="a1", jid="c1"):
        return self.hand_job(jid, step=1, data={"post": post(), "from_job": source}, history={"release": dict(YES)})

    def test_an_earlier_copy_posted_after_the_yes_needs_a_new_yes(self):
        self.released("a1")
        self.copy_of()
        self.sent("a1", "sending")
        self.sent("a1", "posted", "--id", "M1")                                  # now = after the yes of c1
        _, plan = run(["send-plan", "c1"])
        self.assertEqual(([t["target"] for t in plan["ask"]], plan["todo"]), (["instagram.reel"], []))
        for status in ("sending", "handed_off"):
            code, out = self.sent("c1", status)
            self.assertEqual(code, 2, status)
            for words in ("a1", "M1", "Ask the owner", "--again-yes-text"):
                self.assertIn(words, out["error"])
        self.assertNotIn("sent", self.job("c1")["data"])
        code, res = self.sent("c1", "sending", "--again-yes-text", "yes, again")
        self.assertEqual(code, 0, res)
        self.assertEqual(self.job("c1")["data"]["sent"][0]["again"]["text"], "yes, again")
        self.assertNotIn("already_sent", self.job("c1")["data"])                  # only a release names them
        _, plan = run(["send-plan", "c1"])
        self.assertEqual([t["target"] for t in plan["verify"]], ["instagram.reel"])
        self.assertEqual(self.sent("c1", "handed_off")[0], 0)

    def unreleased(self, jid, source=None, *targets):
        data = {"topic": "t", "post": post(*targets), **({"from_job": source} if source else {})}
        return self.hand_job(jid, data=data)

    def say_yes(self, jid):
        self.assertEqual(run(["approve", jid, "release", "--by", "chat", "--yes-text", "yes"])[0], 0)

    def test_what_the_release_message_did_not_name_is_asked(self):
        self.released("a1")
        self.unreleased("c1", "a1")
        run(["release", "c1"])                                                   # names nothing
        self.sent("a1", "handed_off", "--at", "2020-01-01T00:00:00+00:00")       # before the yes, not named
        self.say_yes("c1")
        _, plan = run(["send-plan", "c1"])
        self.assertEqual(([t["target"] for t in plan.get("ask", [])], plan["todo"]), (["instagram.reel"], []))
        code, out = self.sent("c1", "sending")
        self.assertEqual(code, 2)
        self.assertIn("did not name", out["error"])

    def test_what_the_release_message_named_is_not_asked(self):
        self.released("a1")
        self.sent("a1", "handed_off")
        self.unreleased("c1", "a1")
        self.assertIn("in another job: instagram.reel", run(["release", "c1"])[1]["message"])
        self.say_yes("c1")
        self.assertNotIn("ask", run(["send-plan", "c1"])[1])
        self.assertEqual(self.sent("c1", "sending")[0], 0)

    def test_a_source_job_sees_what_its_copy_posted(self):
        self.released("a1")
        self.copy_of()
        self.sent("c1", "sending")
        self.sent("c1", "posted", "--id", "M9")
        _, plan = run(["send-plan", "a1"])
        self.assertEqual(([t["target"] for t in plan.get("ask", [])], plan["todo"]), (["instagram.reel"], []))
        code, out = self.sent("a1", "sending")
        self.assertEqual(code, 2)
        self.assertIn("M9", out["error"])

    def test_release_of_a_source_names_what_its_copy_sent(self):
        self.copy_of()
        self.sent("c1", "handed_off")
        self.unreleased("a1")
        _, res = run(["release", "a1"])
        self.assertIn("Already handed off in another job: instagram.reel", res["message"])
        self.say_yes("a1")
        self.assertEqual(self.sent("a1", "sending")[0], 0)

    def test_a_sibling_that_is_sending_counts(self):
        self.released("a1")
        self.copy_of(jid="b1")
        self.copy_of(jid="c1")
        self.sent("b1", "sending")
        code, out = self.sent("c1", "sending")
        self.assertEqual(code, 2, out)
        for words in ("b1", "is being sent now"):
            self.assertIn(words, out["error"])

    def test_a_missing_or_broken_family_member_is_a_warning(self):
        self.copy_of("gone")
        self.broken("bad")                                                       # outside this family: no warning
        _, plan = run(["send-plan", "c1"])
        self.assertEqual([t["target"] for t in plan["todo"]], ["instagram.reel"])
        self.assertNotIn("ask", plan)
        warnings = " | ".join(plan.get("warnings", []))
        self.assertIn("gone is missing", warnings)
        self.assertNotIn("bad", warnings)
        self.copy_of("bad", jid="d1")
        self.assertIn("bad cannot be read", " | ".join(run(["send-plan", "d1"])[1].get("warnings", [])))

    def test_a_reel_with_no_copies_never_sees_a_question(self):
        self.released("a1")
        self.released("z1")
        self.sent("z1", "handed_off")                                            # another reel
        _, plan = run(["send-plan", "a1"])
        self.assertEqual(sorted(plan), ["todo", "verify", "waiting"])
        self.assertEqual(self.sent("a1", "sending")[0], 0)

    def test_a_declined_target_is_skipped_and_the_rest_still_goes(self):
        targets = ("instagram.reel", "x.post")
        self.released("a1", *targets)
        self.released("c1", *targets, from_job="a1")
        self.assertEqual(self.sent("c1", "skipped", target="x.post")[0], 2)      # nothing to decline
        self.sent("a1", "handed_off", target="x.post")
        self.assertEqual([t["target"] for t in run(["send-plan", "c1"])[1]["ask"]], ["x.post"])
        self.assertEqual(self.sent("c1", "handed_off")[0], 0)
        code, res = self.sent("c1", "skipped", target="x.post")
        self.assertEqual((code, res["done"]), (0, True), res)
        self.assertIn("decision", res)
        _, plan = run(["send-plan", "c1"])
        self.assertEqual((plan["todo"], "ask" in plan), ([], False))
        self.assertEqual(self.sent("c1", "sending", target="x.post")[0], 2)

    def test_the_dm_of_a_skipped_reel_can_be_skipped(self):
        targets = ("instagram.reel", "dm.automation")
        self.released("a1", *targets)
        self.released("c1", *targets, from_job="a1")
        self.sent("a1", "handed_off")
        self.assertEqual(self.sent("c1", "skipped")[0], 0)
        code, res = self.sent("c1", "skipped", target="dm.automation")
        self.assertEqual((code, res["done"]), (0, True), res)

    def skipped_reel(self, *targets):
        """c1, a copy of a1, whose reel the owner declined to post again."""
        targets = targets or ("instagram.reel",)
        self.released("a1", *targets)
        self.sent("a1", "handed_off")
        self.hand_job("c1", steps=("release", "send", "results", "learn", "log"), step=1,
                      data={"post": post(*targets), "from_job": "a1"}, history={"release": dict(YES)})
        return self.sent("c1", "skipped")

    def test_a_skipped_reel_does_not_wait_for_results(self):
        code, res = self.skipped_reel()
        self.assertEqual((code, res["done"], res["next"]["agent"]), (0, True, "log"), res)
        self.assertEqual(self.job("c1")["not_needed"],
                         {"results": "posted by another copy", "learn": "posted by another copy"})
        words = "results, learn not needed: posted by another copy"
        self.assertIn(words, run(["where", "c1"])[1]["line"])
        code, out = run(["log", "c1"])
        self.assertEqual(code, 0, out)
        self.assertEqual(self.job("c1")["status"], "done")
        self.assertIn(words, run(["where", "c1"])[1]["line"])

    def test_dropping_youtube_or_the_dm_is_told_to_the_owner(self):
        code, res = self.skipped_reel("instagram.reel", "youtube.hub", "dm.automation")
        self.assertNotIn("tell_owner", res)
        for target, words in (("youtube.hub", "YouTube will not get this reel from this job"),
                              ("dm.automation", "The comment DM will not be set up from this job")):
            code, res = self.sent("c1", "skipped", target=target)
            self.assertEqual((code, res.get("tell_owner")), (0, words), res)

    def test_a_skip_can_be_undone_with_the_owners_words(self):
        self.skipped_reel()
        code, out = self.sent("c1", "sending")
        self.assertEqual(code, 2)
        self.assertIn("--again-yes-text", out["error"])
        self.assertEqual(self.sent("c1", "handed_off", "--again-yes-text", "post it")[0], 2)
        code, res = self.sent("c1", "sending", "--again-yes-text", "post it after all")
        self.assertEqual(code, 0, res)
        self.assertEqual(self.sent("c1", "handed_off")[0], 0)

    def test_a_hand_corrupted_entry_stops_nothing(self):
        self.released("z1", already_sent=["oops", {"job": "q"}])                 # another reel
        self.released("a1")
        _, plan = run(["send-plan", "a1"])
        self.assertEqual(([t["target"] for t in plan.get("todo", [])], "warnings" in plan), (["instagram.reel"], False))
        self.assertEqual(self.sent("a1", "sending")[0], 0)
        code, plan = run(["send-plan", "z1"])
        self.assertEqual(code, 0, plan)
        self.assertIn("z1", " | ".join(plan.get("warnings", [])))
        self.assertEqual(self.sent("z1", "sending")[0], 0)
        self.unreleased("y1", "z1")
        self.assertEqual(run(["release", "y1"])[0], 0)

    def test_skipped_needs_a_release_and_keeps_the_queued_time(self):
        self.released("a1")
        self.sent("a1", "handed_off")
        self.unreleased("c1", "a1")
        code, out = self.sent("c1", "skipped")
        self.assertEqual(code, 2)
        self.assertIn("release is not approved", out["error"])
        self.released("d1", from_job="a1")
        self.sent("d1", "queued", "--at", "2026-12-21T08:00:00+00:00")
        self.assertEqual(self.sent("d1", "skipped")[0], 0)
        self.assertEqual(self.job("d1")["data"]["sent"][0]["at"], "2026-12-21T08:00:00+00:00")

    def test_a_missing_source_job_blocks_nothing(self):
        self.copy_of("gone")
        self.assertEqual(self.sent("c1", "sending")[0], 0)

    def test_a_new_release_yes_after_a_rewind_also_clears_it(self):
        self.released("a1")
        self.hand_job("c1", steps=("release", "send"), step=1, data={"post": post(), "from_job": "a1"},
                      history={"release": dict(YES)})
        self.sent("a1", "handed_off")
        self.assertEqual(self.sent("c1", "sending")[0], 2)
        self.assertEqual(run(["reject", "c1", "send", "--to", "release", "--notes", "ask again"])[0], 0)
        _, res = run(["release", "c1"])
        self.assertIn("Already handed off in another job", res["message"])
        run(["approve", "c1", "release", "--by", "chat", "--yes-text", "yes again"])
        self.assertEqual(self.sent("c1", "sending")[0], 0)

    def test_sent_waits_for_the_job_lock(self):
        from tools.pipeline import job as J
        jid = self.released()
        with J.locked(self.d / "jobs" / jid / "job.json"):
            code, out = self.sent(jid, "sending")
        self.assertEqual(code, 2)
        self.assertIn("busy", out["error"])

    def test_a_cancelled_job_still_takes_what_happened(self):
        jid = self.released()
        self.sent(jid, "sending")
        run(["cancel", jid])
        code, res = self.sent(jid, "posted", "--id", "M1")
        self.assertEqual((code, res["done"]), (0, True), res)
        self.assertNotIn("decision", res)
        self.assertEqual(self.job(jid)["data"]["sent"][0]["id"], "M1")

    def test_the_ledger_cannot_be_written_with_record(self):
        jid = self.released()
        self.sent(jid, "sending")
        code, out = run(["record", jid, "send", "--output", '{"sent": [], "published_at": null, "published": {}}'])
        self.assertEqual(code, 2)
        self.assertIn("`sent", out["error"])
        self.assertEqual(self.job(jid)["data"]["sent"][0]["status"], "sending")

    def test_release_links_are_absolute_from_the_job_folder(self):
        jid = self.hand_job("j1", data={"topic": "t", "post": post(video="final.mp4")})
        (self.d / "jobs" / jid / "final.mp4").write_bytes(b"x")
        _, res = run(["release", jid])
        self.assertIn((self.d / "jobs" / jid / "final.mp4").resolve().as_uri(), res["message"])

    def test_a_send_made_after_the_copy_is_named_too(self):
        first = self.released("a1")
        self.hand_job("b1", data={"post": post(), "from_job": "a1"})
        self.hand_job("c1", data={"post": post(), "from_job": "b1"})
        self.sent(first, "sending")
        self.sent(first, "posted", "--id", "M1")
        _, res = run(["release", "c1"])
        self.assertIn("Already posted in another job: instagram.reel", res["message"])
        run(["approve", "c1", "release", "--by", "chat", "--yes-text", "yes"])
        _, plan = run(["send-plan", "c1"])
        self.assertEqual([(e["job"], e["status"]) for e in plan["already_sent"]], [("a1", "posted")])

    def test_from_job_stores_the_source(self):
        jid = self.hand_job("a1", steps=("script",), data={"topic": "t"})
        _, made = run(["new", "demo", "--from-job", jid])
        self.assertEqual(self.job(made["id"])["data"]["from_job"], "a1")
        _, again = run(["new", "demo", "--from-job", made["id"]])
        self.assertEqual(self.job(again["id"])["data"]["from_job"], made["id"])
        code, out = run(["new", "demo", "--seed", "topic=t", "--seed", "from_job=a1"])
        self.assertEqual(code, 2)

    def test_the_hub_waits_for_the_media_id(self):
        jid = self.released("j1", "instagram.reel", "youtube.hub")
        code, out = self.sent(jid, "handed_off", target="youtube.hub")
        self.assertEqual(code, 2)
        self.assertIn("media id", out["error"])


class AtomicTest(Base):
    def test_checks_and_words_are_written_whole_or_not_at_all(self):
        jid = self.hand_job("j1", steps=("render",))
        with mock.patch.object(K, "run", return_value=K.result([])):
            _, chk = run(["check", jid, "render", "--output", "{}"])
            before = Path(chk["path"]).read_bytes()
            with mock.patch("tools.pipeline.job.replace", side_effect=OSError("disk full")):
                code, out = run(["check", jid, "render", "--output", '{"video": "v"}'])
        self.assertEqual(code, 2, out)
        self.assertEqual(Path(chk["path"]).read_bytes(), before)

    def test_the_checks_file_is_written_under_the_job_lock(self):
        from tools.pipeline import job as J
        jid = self.hand_job("j1", steps=("render",))
        with mock.patch.object(K, "run", return_value=K.result([])), J.locked(self.d / "jobs" / jid / "job.json"):
            code, out = run(["check", jid, "render", "--output", "{}"])
        self.assertEqual(code, 2)
        self.assertIn("busy", out["error"])
        self.assertEqual(list((self.d / "jobs" / jid).glob("checks-*")), [])

    def test_a_reject_while_the_checks_ran_voids_them(self):
        jid = self.hand_job("j1", steps=("render",))

        def rejected_meanwhile(*args, **kwargs):
            job = self.job(jid)
            job["rewinds"] = 1
            self.put(job)
            return K.result([])

        with mock.patch.object(K, "run", side_effect=rejected_meanwhile):
            code, out = run(["check", jid, "render", "--output", "{}"])
        self.assertEqual(code, 2)
        self.assertIn("rejected", out["error"])

    def test_words_json_is_not_left_half_written(self):
        jid = self.hand_job("j1", steps=("align", "send"),
                            data={"script": "one two", "media": {"path": "a.wav"}})
        words = self.d / "jobs" / jid / "words.json"
        words.write_text("old", encoding="utf-8")
        stt = json.dumps({"words": [{"text": "one", "start": 0, "end": 1}, {"text": "two", "start": 1, "end": 2}]})
        with mock.patch.object(K, "intervals", return_value=[]), mock.patch.object(K, "peak", return_value=-3.0), \
                mock.patch("tools.pipeline.job.replace", side_effect=OSError("disk full")):
            code, out = run(["align", jid, "--stt-json", stt])
        self.assertEqual(code, 2, out)
        self.assertEqual(words.read_text(encoding="utf-8"), "old")


class RealKitSttTest(Base):
    """align against the shipped sos-select stt.py (copied, so nothing is written next to it). No network."""
    def setUp(self):
        super().setUp()
        kit = self.d / "kit"
        kit.mkdir()
        (kit / "stt.py").write_bytes((ROOT / ".claude/skills/sos-select/kit/stt.py").read_bytes())
        (self.d / "presets.json").write_text(json.dumps(
            {"real": {"kit": str(kit), "cameras": ["faceless"], "probe": False}}), encoding="utf-8")
        for patch in (mock.patch.dict(os.environ, {"ELEVENLABS_API_KEY": ""}),
                      mock.patch("urllib.request.urlopen", side_effect=AssertionError("network"))):
            patch.start()
            self.addCleanup(patch.stop)

    def align(self, **cfg):
        self.cfg(presets_file=str(self.d / "presets.json"), **cfg)
        (self.d / "a.wav").write_bytes(b"x")
        jid = self.hand_job("j1", steps=("align", "send"), data={
            "script": "one two three", "preset": "real", "media": {"path": str(self.d / "a.wav")}})
        with mock.patch.object(K, "intervals", return_value=[]), mock.patch.object(K, "peak", return_value=-3.0), \
                mock.patch.object(K, "ffprobe", return_value={"duration": 3.0}):
            code, res = run(["align", jid])
        return code, res, self.job(jid)

    def test_whisper_words_and_segments(self):
        said = [type("W", (), {"word": f" {w}", "start": i, "end": i + 0.5})()
                for i, w in enumerate("one two three".split())]
        seg = type("S", (), {"text": "one two three", "start": 0.0, "end": 2.5, "words": said})()
        model = type("M", (), {"__init__": lambda self, *a, **k: None,
                               "transcribe": lambda self, *a, **k: ([seg], type("I", (), {"language": "en"})())})
        fake = type(os)("faster_whisper")
        fake.WhisperModel = model
        with mock.patch.dict("sys.modules", {"faster_whisper": fake}):
            for mode in ("spoken", "translated"):
                code, res, job = self.align(stt="whisper", caption_mode=mode)
                self.assertEqual((code, res["decision"]), (0, "pass"), res)
                self.assertEqual(job["data"]["align"]["engine"], "whisper")

    def test_auto_with_nothing_times_the_script_and_asks(self):
        with mock.patch.dict("sys.modules", {"faster_whisper": None}):
            code, res, job = self.align(stt="auto")
        self.assertEqual((code, res["decision"], job["data"]["align"]["engine"]), (0, "wait", "text"), res)

    def test_none_uses_from_text_and_elevenlabs_without_a_key_stops(self):
        code, res, job = self.align(stt="none")
        self.assertEqual((code, res["decision"], job["data"]["align"]["engine"]), (0, "wait", "text"), res)
        code, res, job = self.align(stt="elevenlabs")
        self.assertEqual(code, 2)
        self.assertIn("ELEVENLABS_API_KEY", res["error"])
        self.assertEqual(job["history"], {})


class SlotTest(Base):
    def setUp(self):
        super().setUp()
        self.plan = self.d / "PLAN.json"
        self.plan.write_text(json.dumps([{"file": "r1", "title": "r1", "publishAt": "2026-12-20T18:00:00Z"}]))
        self.ledger.write_text(json.dumps({"r1": {"id": "VID1", "publishAt": "2026-12-20T18:00:00Z"}}))

    def slot(self, *extra, now=AT):
        return run(["yt-slot", "--plan", str(self.plan), "--ledger", str(self.ledger), "--now", now, *extra])

    def items(self):
        return json.loads(self.plan.read_text(encoding="utf-8"))

    def test_yt_slot(self):
        add = ["--approved-at", AT, "--add", '{"file": "new.mp4", "title": "New", "job": "j1"}']
        _, dry = self.slot(*add)
        self.assertEqual((dry["written"], dry["reschedule"], len(self.items())), (False, [], 1))
        self.assertEqual(dry["displaced"][0]["to"], "2026-12-21T18:00:00Z")
        _, res = self.slot(*add, "--write")
        self.assertEqual(res["slot"], "2026-12-20T18:00:00+00:00")
        self.assertEqual(res["displaced"][0]["to"], "2026-12-21T18:00:00Z")
        self.assertEqual(self.items()[0]["file"], "new.mp4")
        self.assertEqual(res["reschedule"][0]["cmd"],                        # F8: r1 is already on YouTube
                         "python -m tools.sos.yt_upload reschedule VID1 2026-12-21T18:00:00Z --yes")
        _, again = self.slot(*add, "--write")                                 # F7: same job again = no-op
        self.assertEqual((again["already"], again["written"], again["displaced"]), (True, False, []))
        self.assertEqual(again["reschedule"], res["reschedule"])              # still pending: printed again
        self.assertEqual(self.slot("--approved-at", AT)[1]["reschedule"], res["reschedule"])
        self.ledger.write_text(json.dumps({"r1": {"id": "VID1", "publishAt": "2026-12-21T18:00:00.000Z"}}))
        _, done = self.slot(*add, "--write")
        self.assertEqual(done["reschedule"], [])                              # moved on YouTube: nothing left
        self.assertEqual(len(self.items()), 2)
        code, out = self.slot("--approved-at", AT, "--add", '{"file": "new.mp4", "title": "N", "job": "j2"}')
        self.assertEqual(code, 2)
        self.assertIn("already in the plan", out["error"])
        _, late = self.slot("--approved-at", AT, now="2026-12-23T20:00:00+00:00")
        self.assertEqual(late["slot"], "2026-12-24T18:00:00+00:00")          # G1: counted from now, not the yes
        code, res = run(["yt-slot", "--approved-at", "2026-12-20T10:00:00"])
        self.assertEqual(code, 2)                                            # naive time refused
        for bad, words in (('{"file": "x.mp4"}', "needs 'title'"), ("[1]", "JSON object")):
            code, res = self.slot("--approved-at", AT, "--add", bad)
            self.assertEqual(code, 2)
            self.assertIn(words, res["error"])

    def test_retry(self):
        self.slot("--approved-at", AT, "--add", '{"file": "new.mp4", "title": "New"}', "--write")
        _, kept = self.slot("--retry", "new.mp4", "--write")
        self.assertEqual((kept["slot"], kept["written"]), (None, False))
        self.assertEqual([c["video_id"] for c in kept["reschedule"]], ["VID1"])     # r1 has not been moved yet
        before = self.items()
        _, dry = self.slot("--retry", "new.mp4", now="2026-12-23T10:00:00+00:00")
        self.assertEqual((dry["slot"], dry["written"], self.items()), ("2026-12-23T18:00:00+00:00", False, before))
        code, res = self.slot("--retry", "new.mp4", "--write", now="2026-12-23T10:00:00+00:00")
        self.assertEqual((code, res["written"]), (0, True), res)
        self.assertEqual(self.items()[0]["publishAt"], "2026-12-23T18:00:00Z")

    def test_a_broken_ledger_stops_before_the_plan_is_written(self):
        before = self.plan.read_text(encoding="utf-8")
        for text in ("{half", "[1]"):
            self.ledger.write_text(text, encoding="utf-8")
            code, out = self.slot("--approved-at", AT, "--add", '{"file": "n", "title": "n"}', "--write")
            self.assertEqual(code, 2, out)
            self.assertEqual(self.plan.read_text(encoding="utf-8"), before)

    def test_a_video_moved_by_hand_is_not_moved_back(self):
        self.ledger.write_text(json.dumps({"r1": {"id": "VID1", "publishAt": "2026-12-25T09:00:00.000Z"}}))
        _, dry = self.slot("--approved-at", AT)
        self.assertEqual((dry["reschedule"], self.items()[0]["publishAt"]), ([], "2026-12-20T18:00:00Z"))
        _, res = self.slot("--approved-at", AT, "--write")
        self.assertEqual((res["reschedule"], res["written"]), ([], False))
        self.assertEqual(self.items()[0]["publishAt"], "2026-12-25T09:00:00Z")
        self.assertEqual(res["moved_by_hand"], [{"file": "r1", "from": "2026-12-20T18:00:00Z",
                                                 "to": "2026-12-25T09:00:00Z"}])

    def test_a_video_we_displaced_and_then_moved_by_hand_stays_there(self):
        add = ["--approved-at", AT, "--add", '{"file": "new.mp4", "title": "New"}', "--write"]
        self.assertEqual(len(self.slot(*add)[1]["reschedule"]), 1)
        self.ledger.write_text(json.dumps({"r1": {"id": "VID1", "publishAt": "2026-12-28T09:00:00Z"}}))
        _, res = self.slot("--approved-at", AT, "--write")
        self.assertEqual(res["reschedule"], [])
        self.assertEqual(self.items()[1], {"file": "r1", "title": "r1", "publishAt": "2026-12-28T09:00:00Z"})

    def test_past_times_get_no_command(self):
        self.plan.write_text(json.dumps([{"file": "r1", "title": "r1", "publishAt": "2026-12-22T18:00:00Z"}]))
        _, res = self.slot("--approved-at", AT, now="2026-12-21T10:00:00+00:00")     # YouTube's time has passed
        self.assertEqual(res["reschedule"], [])

    def test_flags_that_do_not_go_together_are_refused(self):
        add = '{"file": "n", "title": "n"}'
        for extra in (["--job", "j1", "--add", add], ["--job", "j1", "--retry", "n"],
                      ["--add", add, "--retry", "n"]):
            code, out = self.slot("--approved-at", AT, "--write", *extra)
            self.assertEqual(code, 2, extra)
            self.assertIn("cannot be used together", out["error"])

    def test_the_job_route_needs_the_yes_and_the_reel(self):
        data = {"post": post("instagram.reel", "youtube.hub")}
        jid = self.hand_job("j1", data=data)
        for extra in ([], ["--approved-at", AT]):
            code, out = self.slot("--job", jid, "--write", *extra)
            self.assertEqual(code, 2)
            self.assertIn("not approved", out["error"])
        self.hand_job("j1", step=1, data=data, history={"release": dict(YES)})
        code, out = self.slot("--job", jid, "--write")
        self.assertEqual(code, 2)
        self.assertIn("instagram.reel", out["error"])
        run(["sent", jid, "--target", "instagram.reel", "--status", "posted", "--id", "M1"])
        code, res = self.slot("--job", jid, "--write")
        self.assertEqual((code, res["written"]), (0, True), res)
        self.assertEqual(self.items()[0]["job"], "j1")
        run(["sent", jid, "--target", "youtube.hub", "--status", "handed_off"])
        self.plan.write_text("[]")                                   # handed off: never added a second time
        _, res = self.slot("--job", jid, "--write")
        self.assertEqual((res["already"], res["written"], self.items()), (True, False, []))

    def test_a_job_without_a_video_says_so(self):
        jid = self.hand_job("j1", step=1, data={"post": post("youtube.hub", video=None)},
                            history={"release": dict(YES)})
        code, out = self.slot("--job", jid, "--write")
        self.assertEqual(code, 2)
        self.assertIn("has no video", out["error"])

    def test_a_job_without_a_hub_target_never_gets_one(self):
        jid = self.hand_job("j1", step=1, data={"post": post()}, history={"release": dict(YES)})
        code, out = self.slot("--job", jid, "--write")
        self.assertEqual(code, 2)
        self.assertIn("youtube.hub", out["error"])

    def test_the_plan_is_locked_while_it_is_written(self):
        from tools.pipeline import job as J
        with J.locked(self.plan):
            code, out = self.slot("--approved-at", AT, "--add", '{"file": "n", "title": "n"}', "--write")
        self.assertEqual(code, 2)
        self.assertIn("busy", out["error"])


class LogTest(Base):
    def test_health_and_winners_empty(self):
        self.assertEqual(run(["health"])[1], {"agents": [], "jobs": []})
        self.assertEqual(run(["winners", "--agent", "script"])[1], [])

    def test_log_appends_once_and_winners_reads_it(self):
        jid = self.hand_job("j1", steps=("log",), data={"topic": "a\u2028b", "script": "s",
                                                        "verdict": {"score": 2}})
        log = self.d / "jobs" / "results.jsonl"
        log.write_text("{half", encoding="utf-8")                   # an earlier crash left no newline
        _, res = run(["log", jid])
        self.assertEqual((res["decision"], res["next"]["status"]), ("done", "done"), res)
        code, _ = run(["log", jid])
        self.assertEqual(code, 2)
        self.assertEqual(len(log.read_text(encoding="utf-8").strip().split("\n")), 2)
        _, got = run(["winners", "--agent", "script"])
        self.assertEqual([w["job"] for w in got["winners"]], ["j1"])
        self.assertEqual(len(got["warnings"]), 1)

    def test_a_cancelled_job_is_not_logged(self):
        jid = self.hand_job("j1", steps=("log",), status="cancelled")
        code, _ = run(["log", jid])
        self.assertEqual(code, 2)
        self.assertFalse((self.d / "jobs" / "results.jsonl").exists())


if __name__ == "__main__":
    unittest.main()
