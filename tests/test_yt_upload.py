import contextlib
import hashlib
import io
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import ModuleType
from unittest import mock

with mock.patch.dict(os.environ, {"SOS_HOME": tempfile.mkdtemp()}):   # never the real secrets folder
    from tools.sos import yt_upload as Y

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)
LATER = "2026-12-21T12:30:00Z"
BAD_DATES = ("2026-12-19T12:30:00Z", "2026-12-20T12:00:00Z", "2026-12-20T12:04:00Z",   # past, now, too soon
             "2026-12-21T18:00:00+05:30", "2026-12-21T12:30:00", "tomorrow Z", "2026-13-40T12:30:00Z",
             "2026-12-21 12:30:00Z", "", None)


class Call:
    def __init__(self, result):
        self.result = result

    def execute(self):
        return self.result

    def next_chunk(self):
        return None, self.result


class FakeYouTube:
    """Stands in for the API client: records what would be sent, never touches the network."""

    def __init__(self, status=None):
        self.status, self.inserted, self.updated, self.builds = status, [], [], 0

    def videos(self):
        return self

    def playlists(self):
        return SimpleList()

    def insert(self, **kw):
        self.inserted.append(kw)
        return Call({"id": f"VID{len(self.inserted)}"})

    def list(self, **kw):
        return Call({"items": [] if self.status is None else [{"status": self.status}]})

    def update(self, **kw):
        self.updated.append(kw)
        return Call({})


class SimpleList:
    def list(self, **kw):
        return Call({"items": []})


class Fake(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.ledger = self.dir / "yt_uploaded.json"
        self.addCleanup(os.chdir, os.getcwd())      # runs before the temp folder is removed
        os.chdir(self.dir)
        (self.dir / "videos").mkdir()
        for name in ("a.mp4", "b.mp4", "good.mp4", "bad.mp4", "new.mp4", "videos/a.mp4", "videos/b.mp4"):
            (self.dir / name).write_bytes(b"video")
        self.use(FakeYouTube())
        discovery, http = ModuleType("googleapiclient.discovery"), ModuleType("googleapiclient.http")

        def build(*a, **kw):
            self.yt.builds += 1
            return self.yt
        discovery.build, http.MediaFileUpload = build, lambda path, **kw: path
        for patch in (mock.patch.dict(sys.modules, {"googleapiclient": ModuleType("googleapiclient"),
                                                    "googleapiclient.discovery": discovery,
                                                    "googleapiclient.http": http}),
                      mock.patch.object(Y, "LEDGER", self.ledger),
                      mock.patch.object(Y, "_creds", lambda: None)):
            patch.start()
            self.addCleanup(patch.stop)

    def use(self, yt):
        self.yt = yt

    def plan(self, *items):
        path = self.dir / "plan.json"
        path.write_text(json.dumps(list(items)), encoding="utf-8")
        return path

    def quiet(self, fn, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            fn(*args, now=NOW)
        return out.getvalue()

    def done(self):
        return json.loads(self.ledger.read_text(encoding="utf-8")) if self.ledger.exists() else {}


def item(file, when=LATER, **kw):
    return {"file": file, "title": file, "publishAt": when, **kw}


class Upload(Fake):
    def test_dry_run_sends_nothing(self):
        out = self.quiet(Y.upload, self.plan(item("a.mp4")), 100, False)
        self.assertIn("1 to upload", out)
        self.assertEqual((self.yt.builds, self.yt.inserted, self.ledger.exists()), (0, [], False))

    def test_bad_date_stops_the_run_before_any_upload(self):
        for when in BAD_DATES:
            for go in (False, True):
                with self.subTest(when=when, go=go), self.assertRaises(SystemExit) as e:
                    self.quiet(Y.upload, self.plan(item("good.mp4"), item("bad.mp4", when)), 100, go)
                self.assertIn("bad.mp4", str(e.exception))
                self.assertIn(str(when) if when else "no publishAt", str(e.exception))
                self.assertEqual((self.yt.builds, self.yt.inserted), (0, []))

    def test_bad_item_stops_the_whole_batch(self):
        good = item("good.mp4")
        bad = {"no publishAt": {"file": "bad.mp4", "title": "t"}, "null publishAt": item("bad.mp4", None),
               "empty publishAt": item("bad.mp4", ""), "no title": {"file": "bad.mp4", "publishAt": LATER},
               "empty title": item("bad.mp4", title=" "), "title not text": item("bad.mp4", title=5),
               "file not on disk": item("gone.mp4"), "file is a folder": item("videos"),
               "no file": {"title": "gone.mp4", "publishAt": LATER}}
        for why, entry in bad.items():
            for go in (False, True):
                with self.subTest(why=why, go=go), self.assertRaises(SystemExit) as e:
                    self.quiet(Y.upload, self.plan(good, entry), 100, go)
                self.assertIn(entry.get("file", "gone.mp4"), str(e.exception))
                self.assertEqual((self.yt.builds, self.yt.inserted, self.ledger.exists()), (0, [], False))

    def test_items_not_uploaded_in_this_run_never_block_it(self):
        self.ledger.write_text(json.dumps({"gone.mp4": {"id": "X", "publishAt": LATER}}))
        plan = self.plan({"file": "gone.mp4"}, item("a.mp4"), {"file": "a.mp4"},           # done, ok, duplicate
                         {"file": "missing.mp4"}, {})                                      # beyond --limit
        for go in (False, True):
            self.quiet(Y.upload, plan, 1, go)
            self.assertEqual(len(self.yt.inserted), int(go))

    def test_old_dates_of_already_uploaded_files_are_fine(self):
        self.ledger.write_text(json.dumps({"old.mp4": {"id": "X", "publishAt": "2026-01-01T00:00:00Z"}}))
        self.quiet(Y.upload, self.plan(item("old.mp4", "2026-01-01T00:00:00Z"), item("new.mp4")), 100, True)
        self.assertEqual(len(self.yt.inserted), 1)
        self.assertEqual(set(self.done()), {"old.mp4", "new.mp4"})

    def test_same_file_spelled_three_ways_uploads_once(self):
        spellings = ["videos/a.mp4", "videos/a.mp4", "videos\\a.mp4", os.path.abspath("videos/a.mp4")]
        self.quiet(Y.upload, self.plan(*map(item, spellings), item("videos/b.mp4")), 2, True)
        self.assertEqual([k["media_body"] for k in self.yt.inserted], ["videos/a.mp4", "videos/b.mp4"])
        self.assertEqual(set(self.done()), {"videos/a.mp4", "videos/b.mp4"})       # raw keys, as before

    def test_any_existing_ledger_spelling_counts_as_done(self):
        for key in ("videos/a.mp4", "videos\\a.mp4", os.path.abspath("videos/a.mp4")):
            for spelled in ("videos/a.mp4", "videos\\a.mp4", os.path.abspath("videos/a.mp4")):
                with self.subTest(key=key, spelled=spelled):
                    self.ledger.write_text(json.dumps({key: {"id": "X", "publishAt": LATER}}))
                    self.quiet(Y.upload, self.plan(item(spelled)), 100, True)
                    self.assertEqual(self.yt.inserted, [])

    def test_ai_label_is_in_the_upload_body(self):
        self.quiet(Y.upload, self.plan(item("a.mp4", is_ai_generated=True), item("b.mp4")), 100, True)
        self.assertEqual([k["body"]["status"]["containsSyntheticMedia"] for k in self.yt.inserted], [True, False])
        self.assertEqual(self.yt.inserted[0]["body"]["status"]["publishAt"], LATER)

    def test_failed_ledger_write_keeps_the_old_ledger_and_names_the_upload(self):
        old = json.dumps({"old.mp4": {"id": "X", "publishAt": LATER}})
        for error in (OSError("disk full"), PermissionError("open in another program")):
            self.use(FakeYouTube())
            self.ledger.write_text(old)
            with mock.patch("os.replace", side_effect=error), mock.patch("time.sleep"), \
                    self.assertRaises(SystemExit) as e:
                self.quiet(Y.upload, self.plan(item("a.mp4"), item("b.mp4")), 100, True)
            for words in ("VID1", "NOT saved", "a.mp4", str(self.ledger), "before the next run", str(error)):
                self.assertIn(words, str(e.exception))
            self.assertEqual((self.ledger.read_text(), len(self.yt.inserted)), (old, 1))      # and nothing more goes

    def test_a_ledger_held_for_a_moment_is_waited_for(self):
        real, calls = os.replace, []

        def busy(src, dst):
            calls.append(dst)
            if len(calls) < 4:
                raise PermissionError("open in another program")
            return real(src, dst)
        with mock.patch("os.replace", side_effect=busy), mock.patch("time.sleep"):
            self.quiet(Y.upload, self.plan(item("a.mp4")), 100, True)
        self.assertEqual(self.done()["a.mp4"]["id"], "VID1")

    def test_a_slot_that_passes_during_the_batch_is_not_sent(self):
        clock = [NOW]

        class Clock(datetime):
            @classmethod
            def now(cls, tz=None):
                return clock[0]

        class Slow(FakeYouTube):
            def insert(self, **kw):
                clock[0] = datetime(2026, 12, 21, 12, 28, tzinfo=timezone.utc)       # a long first upload
                return super().insert(**kw)
        self.use(Slow())
        plan = self.plan(item("a.mp4", "2026-12-25T12:00:00Z"), item("b.mp4"))
        with mock.patch.object(Y, "datetime", Clock), contextlib.redirect_stdout(io.StringIO()), \
                self.assertRaises(SystemExit) as e:
            Y.upload(plan, 100, True)
        self.assertIn("b.mp4", str(e.exception))
        self.assertEqual((len(self.yt.inserted), list(self.done())), (1, ["a.mp4"]))


def fresh(file, when=LATER, data=b"video", **kw):
    return item(file, when, source="pipeline", fresh=True, sha256=hashlib.sha256(data).hexdigest(), **kw)


class PipelineItems(Fake):
    """`--source pipeline`: only what the pipeline put there, and only the video the owner said yes to."""
    def test_only_that_source_is_uploaded(self):
        plan = self.plan(item("a.mp4", "2026-01-01T00:00:00Z"), item("bad.mp4", source="hub"),     # not agreed to now
                         fresh("good.mp4"), fresh("new.mp4"))
        out = self.quiet(Y.upload, plan, 1, False, "pipeline")
        self.assertIn("1 to upload", out)
        self.quiet(Y.upload, plan, 1, True, "pipeline")
        self.assertEqual([k["media_body"] for k in self.yt.inserted], ["good.mp4"])
        self.quiet(Y.upload, plan, 1, True, "pipeline")
        self.quiet(Y.upload, plan, 1, True, "pipeline")                                            # nothing left
        self.assertEqual([k["media_body"] for k in self.yt.inserted], ["good.mp4", "new.mp4"])

    def test_its_past_slot_is_a_readable_stop(self):
        for go in (False, True):
            with self.assertRaises(SystemExit) as e:
                self.quiet(Y.upload, self.plan(fresh("good.mp4", "2026-12-20T11:00:00Z")), 1, go, "pipeline")
            self.assertIn("not at least 5 minutes in the future", str(e.exception))
        self.assertEqual(self.yt.inserted, [])

    def test_another_video_than_the_approved_one_is_not_uploaded(self):
        no_stamp = fresh("good.mp4")
        del no_stamp["sha256"]
        for entry in (fresh("good.mp4", data=b"what the owner saw"), no_stamp):
            for source in ("pipeline", None):
                with self.assertRaises(SystemExit) as e:
                    self.quiet(Y.upload, self.plan(entry), 1, True, source)
                self.assertIn("good.mp4", str(e.exception))
                self.assertIn("not the video the owner said yes to", str(e.exception))
        self.assertEqual(self.yt.inserted, [])

    def test_the_command_line(self):
        plan = str(self.plan(item("a.mp4"), fresh("good.mp4")))
        with mock.patch.object(Y, "upload") as up:
            Y.main(["upload", plan, "--source", "pipeline", "--limit", "1"])
            Y.main(["upload", plan, "--limit", "3", "--yes"])
            Y.main(["upload", plan])
            self.assertEqual([c.args for c in up.call_args_list],
                             [(plan, 1, False, "pipeline"), (plan, 3, True, None), (plan, 100, False, None)])
            up.reset_mock()
            for bad in (["--source"], ["--source", "--yes"], ["--souce", "pipeline", "--yes"], ["--limit"],
                        ["--limit", "x"], ["--source=pipeline", "--yes"], ["more"]):   # a typo must not upload the rest
                with self.assertRaises(SystemExit) as e:
                    Y.main(["upload", plan, *bad])
                self.assertIn("upload PLAN.json", str(e.exception))
            up.assert_not_called()


class RescheduleFlow(Fake):
    def test_bad_date_refused_in_dry_run_and_live(self):
        for when in BAD_DATES:
            for go in (False, True):
                with self.subTest(when=when, go=go), self.assertRaises(SystemExit) as e:
                    self.quiet(Y.reschedule, "VID1", when, go)
                self.assertIn(str(when), str(e.exception))
                self.assertEqual((self.yt.builds, self.yt.updated), (0, []))

    def test_dry_run_sends_nothing(self):
        self.quiet(Y.reschedule, "VID1", LATER, False)
        self.assertEqual((self.yt.builds, self.yt.updated), (0, []))

    def test_private_video_moves_and_ledger_follows(self):
        self.use(FakeYouTube({"privacyStatus": "private", "uploadStatus": "processed", "embeddable": True}))
        self.ledger.write_text(json.dumps({"a.mp4": {"id": "VID1", "publishAt": "2026-12-20T18:00:00Z"}}))
        self.quiet(Y.reschedule, "VID1", LATER, True)
        self.assertEqual(self.yt.updated[0]["body"], {"id": "VID1", "status": {
            "privacyStatus": "private", "publishAt": LATER, "embeddable": True}})
        self.assertEqual(self.done()["a.mp4"], {"id": "VID1", "publishAt": LATER})

    def test_public_unlisted_and_unknown_videos_are_refused(self):
        for status in ({"privacyStatus": "public"}, {"privacyStatus": "unlisted"}, {}, None):
            with self.subTest(status=status):
                self.use(FakeYouTube(status))
                with self.assertRaises(SystemExit) as e:
                    self.quiet(Y.reschedule, "VID1", LATER, True)
                self.assertIn("VID1", str(e.exception))
                self.assertEqual(self.yt.updated, [])


class Reschedule(unittest.TestCase):
    def test_body_moves_publish_time_and_stays_private(self):
        self.assertEqual(Y.reschedule_body("abc", None, "2026-12-21T12:30:00Z"),
                         {"id": "abc", "status": {"privacyStatus": "private", "publishAt": "2026-12-21T12:30:00Z",
                                                  "selfDeclaredMadeForKids": False}})

    def test_body_resends_current_status_without_read_only_keys(self):          # E26
        cur = {"uploadStatus": "processed", "privacyStatus": "private", "publishAt": "2026-12-20T12:30:00Z",
               "license": "youtube", "embeddable": True, "publicStatsViewable": True, "madeForKids": False,
               "selfDeclaredMadeForKids": False, "containsSyntheticMedia": True, "failureReason": None}
        st = Y.reschedule_body("abc", cur, "2026-12-21T12:30:00Z")["status"]
        self.assertEqual(st["publishAt"], "2026-12-21T12:30:00Z")
        self.assertTrue(st["containsSyntheticMedia"] and st["embeddable"])
        for k in Y.READ_ONLY:
            self.assertNotIn(k, st)

    def test_refuses_non_utc_time(self):
        with self.assertRaises(ValueError):
            Y.reschedule_body("abc", None, "2026-12-21T18:00:00+05:30")

    def test_secrets_folder_follows_sos_home(self):
        import subprocess, sys, tempfile
        d = tempfile.mkdtemp()
        out = subprocess.run([sys.executable, "-c", "from tools.sos import yt_upload as Y; print(Y.SECRETS)"],
                             env={**os.environ, "SOS_HOME": d}, capture_output=True, text=True, check=True)
        self.assertEqual(out.stdout.strip(), d)


if __name__ == "__main__":
    unittest.main()
