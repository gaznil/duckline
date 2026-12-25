"""The owner's yes belongs to exactly the post that was shown: text, files, targets and account. A change after the
release message needs a new message; what really happened can always be recorded."""
import hashlib
import io
import json
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_pipeline_cli_tools import Base, post, run  # noqa: E402
from tools.pipeline import job as J  # noqa: E402
from tools.sos import yt_upload  # noqa: E402

REEL, HUB, DM = "instagram.reel", "youtube.hub", "dm.automation"
BACK = "reject j1 release --to release"


class StampBase(Base):
    def make(self, *targets, account="ig-example", route="manual", **over):
        """A job at its release step, with real files behind it."""
        folder = self.d / "jobs" / "j1"
        folder.mkdir(parents=True, exist_ok=True)
        self.video, self.cover = folder / "final.mp4", folder / "cover.png"
        self.video.write_bytes(b"video")
        self.cover.write_bytes(b"cover")
        made = post(*targets, **{"video": str(self.video), "cover": str(self.cover),
                                 "dm": {"keyword": "PDF", "message": "Here it is", "link": None}, **over})
        made["targets"] = [{**t, "route": "hub" if t["target"] == HUB else route if t["target"] == REEL else "manual"}
                           for t in made["targets"]]
        return self.hand_job("j1", steps=("release", "send", "results", "learn", "log"), data={
            "topic": "t", "goal": "lead", "keyword": "PDF", "post": made, "account": account})

    def release(self):
        code, res = run(["release", "j1"])
        self.assertEqual(code, 0, res)
        return res["message"]

    def approve(self, post=None):
        extra = ["--edits", json.dumps({"post": post})] if post else []
        return run(["approve", "j1", "release", "--by", "chat", "--yes-text", "yes", *extra])

    def yes(self, *targets, **kw):
        self.make(*targets, **kw)
        self.release()
        self.assertEqual(self.approve()[0], 0)

    def sent(self, status, *extra, target=REEL):
        return run(["sent", "j1", "--target", target, "--status", status, *extra])

    def change(self, **data):
        job = self.job("j1")
        job["data"].update(data)
        self.put(job)

    def posted_reel(self, *targets, **kw):
        self.yes(*targets, **kw)
        self.assertEqual(self.sent("sending")[0], 0)
        self.assertEqual(self.sent("posted", "--id", "M1")[0], 0)

    def refused(self, answer, *words):
        code, out = answer
        self.assertEqual((code, list(out)), (2, ["error"]), out)
        for word in words:
            self.assertIn(word, out["error"])


class StampTest(StampBase):
    def test_other_bytes_after_the_yes_are_not_sent(self):                     # I1 a
        self.yes()
        self.assertEqual([t["target"] for t in run(["send-plan", "j1"])[1]["todo"]], [REEL])
        for file, name in ((self.video, "the video file"), (self.cover, "the cover file")):
            before = file.read_bytes()
            file.write_bytes(before[::-1])                                     # same size, other bytes
            for answer in (run(["send-plan", "j1"]), self.sent("sending"), self.sent("handed_off")):
                self.refused(answer, name, BACK, "ask again")
            file.write_bytes(before)
        self.assertNotIn("sent", self.job("j1")["data"])
        self.assertEqual(self.sent("sending")[0], 0)

    def test_the_way_out_of_a_change_works(self):
        self.yes()
        self.video.write_bytes(b"better sound")
        self.assertEqual(run(["reject", "j1", "release", "--to", "release", "--notes", "new sound"])[0], 0)
        self.refused(run(["send-plan", "j1"]), "not approved")
        self.release()
        self.assertEqual(self.approve()[0], 0)
        self.assertEqual(self.sent("sending")[0], 0)

    def test_a_change_between_the_message_and_the_yes(self):                   # I1 b
        self.make()
        self.release()
        self.video.write_bytes(b"other")
        self.refused(self.approve(), "the video file", "changed since the release message", BACK)
        self.assertEqual(self.job("j1")["status"], "waiting")
        self.video.unlink()
        self.refused(self.approve(), "the video file is missing")

    def test_an_edit_at_the_yes_changes_the_text_only(self):                   # I1 c
        self.make(REEL, DM)
        self.release()
        old = self.job("j1")["data"]["post"]
        other = self.d / "other.mp4"
        other.write_bytes(b"x")
        composio = {"target": "facebook.reel", "route": "composio"}
        for edit, name in (({"video": str(other)}, "video"), ({"targets": old["targets"] + [composio]}, "targets"),
                           ({"targets": [{"target": REEL, "route": "composio"}]}, "targets"),
                           ({"targets": old["targets"][::-1]}, "targets"),
                           ({"dm": {**old["dm"], "message": "z"}}, "dm"), ({"extra": 1}, "extra"),
                           ({"hook": "z"}, "hook"), ({"cover": None}, "cover")):
            self.refused(self.approve({**old, **edit}), name, "reject")
        self.assertEqual(self.approve({**old, "caption": "New. Comment PDF. #a #b #c"})[0], 0)
        self.assertEqual(self.sent("sending")[0], 0)                           # the stamp is the edited post's

    def test_a_target_can_be_dropped_at_the_yes(self):
        self.make(REEL, HUB, DM)
        self.release()
        old = self.job("j1")["data"]["post"]
        self.assertEqual(self.approve({**old, "caption": old["caption"] + " PDF",
                                       "targets": [t for t in old["targets"] if t["target"] != HUB]})[0], 0)
        plan = run(["send-plan", "j1"])[1]
        self.assertEqual([t["target"] for t in plan["todo"] + plan["waiting"]], [REEL, DM])

    def test_the_account_is_in_the_message_and_fixed_by_it(self):              # I1 d
        self.make(account=None)
        self.assertEqual(run(["set", "j1", "account=ig-example"])[0], 0)
        self.assertIn("\nAccount: ig-example\n", self.release())
        self.refused(run(["set", "j1", "account=ig-other"]), "account", BACK)
        self.approve()
        self.refused(run(["set", "j1", "account=ig-other"]), "account", BACK)
        self.assertEqual(run(["set", "j1", "postId=p1"])[0], 0)                # the other ids stay settable
        self.make(account=None)
        self.assertIn("\nAccount: not set\n", self.release())

    def test_a_wrong_seeded_account_names_the_way_that_works(self):
        self.make(account="ig-example")
        job = self.job("j1")
        job["seed"] = ["account"]
        self.put(job)
        self.release()
        answer = run(["set", "j1", "account=ig-other"])
        self.refused(answer, "`cancel j1`", f"`new {job['workflow']} --from-job j1 --seed account=<the right one>`")
        self.assertNotIn("reject", answer[1]["error"])                           # after it, `set` is refused too

    def test_a_job_file_changed_after_the_yes(self):                           # I1 e
        self.yes()
        now = self.job("j1")["data"]
        for data, name in (({"account": "ig-other"}, "the account"),
                           ({"post": {**now["post"], "caption": "z"}}, "the caption"),
                           ({"post": {**now["post"], "targets": now["post"]["targets"] * 2}}, "where it goes")):
            self.change(**data)
            for answer in (run(["send-plan", "j1"]), self.sent("sending")):
                self.refused(answer, name, BACK)
            self.change(**now)

    def test_a_yes_without_a_stamp_is_no_yes(self):
        self.yes()
        job = self.job("j1")
        del job["history"]["release"]["stamp"]
        self.put(job)
        for answer in (run(["send-plan", "j1"]), self.sent("sending"), self.sent("handed_off")):
            self.refused(answer, BACK)

    def test_what_happened_is_recorded_whatever_changed(self):
        for status in ("posted", "failed"):
            self.yes()
            self.sent("sending")
            self.video.unlink()
            self.assertEqual(self.sent(status, "--attempt", "1")[0], 0, status)
        self.yes()
        self.sent("sending")
        self.video.write_bytes(b"other")
        self.assertEqual(self.sent("handed_off", "--attempt", "1")[0], 0)      # the result of a send that was checked

    def test_a_missing_file_stops_the_message(self):
        self.make()
        self.video.unlink()
        self.refused(run(["release", "j1"]), "the video file is missing", str(self.video.name), "reject j1 release")

    def test_a_cut_off_send_is_not_repeated_with_another_file(self):
        self.yes(route="composio")
        self.sent("sending", "--at", "2026-01-01T00:00:00+00:00")
        self.video.write_bytes(b"other")
        self.assertEqual([t["target"] for t in run(["send-plan", "j1"])[1]["verify"]], [REEL])   # still looked up
        self.refused(self.sent("sending", "--verified-absent", "1", "--again-yes-text", "yes"),
                     "the video file", "cancel j1", "--from-job j1")


class AfterThePostTest(StampBase):
    """The reel is out, so the job cannot go back: every other target still has a way forward."""
    def test_a_changed_file_stops_youtube_but_not_the_dm(self):
        self.posted_reel(REEL, HUB, DM)
        self.video.write_bytes(b"other")
        plan = run(["send-plan", "j1"])[1]
        self.assertEqual(([t["target"] for t in plan["todo"]], [t["target"] for t in plan["changed"]]), ([DM], [HUB]))
        for text in (plan["changed"][0]["why"], self.sent("sending", target=HUB)[1]["error"]):
            self.assertIn("the video file", text)
            self.assertIn("--status skipped", text)
            self.assertNotIn("reject", text)
        self.assertEqual(self.sent("sending", target=DM)[0], 0)
        self.assertEqual(self.sent("handed_off", "--attempt", "1", target=DM)[0], 0)

    def test_a_cut_off_copy_whose_file_changed_can_be_closed(self):
        self.posted_reel(REEL, HUB)
        self.sent("sending", target=HUB)
        self.video.write_bytes(b"other")
        answer = self.sent("sending", "--verified-absent", "1", target=HUB)
        self.refused(answer, "the video file", "--status failed --attempt 1", "--status skipped")
        self.assertNotIn("cancel", answer[1]["error"])
        self.assertEqual(self.sent("failed", "--attempt", "1", target=HUB)[0], 0)
        self.assertEqual(self.sent("skipped", target=HUB)[1]["next"]["agent"], "results")

    def test_a_changed_account_or_text_stops_the_dm_too(self):
        self.posted_reel(REEL, DM)
        self.change(account="ig-other")
        plan = run(["send-plan", "j1"])[1]
        self.assertEqual((plan["todo"], [t["target"] for t in plan["changed"]]), ([], [DM]))
        self.refused(self.sent("sending", target=DM), "the account", "--status skipped")

    def test_the_youtube_plan_takes_only_the_approved_file(self):
        plan = self.d / "PLAN.json"
        self.cfg(youtube_plan=str(plan))
        self.posted_reel(REEL, HUB)
        slot = ["yt-slot", "--job", "j1", "--ledger", str(self.d / "none.json"), "--write"]
        self.video.write_bytes(b"other")
        self.refused(run(slot), "the video file")
        self.assertFalse(plan.exists())
        self.video.write_bytes(b"video")
        self.assertEqual(run(slot)[0], 0)
        self.assertEqual(len(json.loads(plan.read_text(encoding="utf-8"))), 1)


    def test_the_plan_item_carries_the_approved_video(self):
        plan = self.d / "PLAN.json"
        self.cfg(youtube_plan=str(plan))
        self.posted_reel(REEL, HUB)
        run(["yt-slot", "--job", "j1", "--ledger", str(self.d / "none.json"), "--write"])
        item = json.loads(plan.read_text(encoding="utf-8"))[0]
        self.assertEqual((item["source"], item["sha256"]), ("pipeline", hashlib.sha256(b"video").hexdigest()))


class DroppedAfterThePostTest(StampBase):
    """The owner says no to YouTube or the DM when the reel is already out: the job still ends with its numbers."""
    def test_youtube_and_the_dm_can_be_declined(self):
        for target in (HUB, DM):
            for before in (None, "failed"):
                self.posted_reel(REEL, target)
                if before:
                    self.sent(before, target=target)
                code, res = self.sent("skipped", target=target)
                self.assertEqual((code, res["done"], res["decision"]), (0, True, "pass"), res)
                self.assertIn("tell_owner", res)
                self.assertEqual(res["next"]["agent"], "results")                # results and lessons still come
                self.assertNotIn("not_needed", self.job("j1"))

    def test_before_the_reel_is_out_too(self):
        self.yes(REEL, HUB)
        self.assertEqual(self.sent("skipped", target=HUB)[0], 0)
        self.sent("sending")
        self.assertEqual(self.sent("posted", "--id", "M1")[1]["next"]["agent"], "results")

    def test_what_went_out_or_may_have_cannot_be_skipped(self):
        self.posted_reel(REEL, DM)
        self.sent("sending", target=DM)
        self.refused(self.sent("skipped", target=DM), "cannot be skipped")
        self.sent("posted", "--attempt", "1", target=DM)
        self.refused(self.sent("skipped", target=DM), "already posted")
        self.yes()
        self.refused(self.sent("skipped"), "cannot be skipped")                  # the reel itself: cancel instead


class NoToYoutubeTest(StampBase):
    """A cancelled job, or a no to its YouTube copy: the code takes the video out of the plan and keeps it out; one that
    is already on YouTube has to be deleted there."""
    OLD = [{"file": "r1.mp4", "title": "r1", "publishAt": "2030-01-01T12:30:00Z", "extra": "\u00e9"},
           {"file": "r2.mp4", "title": "r2", "publishAt": "2030-01-02T18:00:00Z", "moved_from": ["2030-01-01T18:00:00Z"]}]
    DELETE = "YouTube Studio, Content, the video, Delete forever."
    WAYS = {"cancel": ["cancel", "j1"], "decline": ["sent", "j1", "--target", HUB, "--status", "skipped"]}

    def setUp(self):
        super().setUp()
        self.plan = self.d / "PLAN.json"
        self.cfg(youtube_plan=str(self.plan))

    def items(self):
        return json.loads(self.plan.read_text(encoding="utf-8"))

    def slot(self, *extra):
        return run(["yt-slot", *extra, "--write"])

    def planned(self, status="handed_off"):
        """The reel is out and its YouTube item is in the plan, between two older reposts; nothing is uploaded."""
        self.ledger.write_text("{}", encoding="utf-8")
        self.plan.write_text(json.dumps(self.OLD), encoding="utf-8")
        self.posted_reel(REEL, HUB)
        code, res = self.slot("--job", "j1")
        self.assertEqual((code, res["written"]), (0, True), res)
        mine, *old = self.items()
        self.plan.write_text(json.dumps([old[0], mine, old[1]]), encoding="utf-8")
        if status:
            self.assertEqual(self.sent(status, target=HUB)[0], 0)

    def uploaded(self):
        self.ledger.write_text(json.dumps({str(self.video): {"id": "VID1", "publishAt": "2030-01-01T18:00:00Z"}}),
                               encoding="utf-8")

    def ways(self):
        for argv in self.WAYS.values():
            for status in ("handed_off", None):                 # None = the session stopped before it was recorded
                self.planned(status)
                yield argv

    def stopped(self, argv):
        """The no itself always works, and the job is where it belongs."""
        code, res = run(argv)
        self.assertEqual(code, 0, res)
        if argv[0] == "cancel":
            self.assertEqual((res["status"], self.job("j1")["status"]), ("cancelled", "cancelled"))
        else:
            self.assertEqual((res["done"], res["next"]["agent"]), (True, "results"))
        return res

    def to_upload(self):
        """How many videos yt_upload would send next, by its own dry run."""
        with redirect_stdout(io.StringIO()) as out:
            yt_upload.upload(str(self.plan), 1, False, source="pipeline")
        return out.getvalue().split(" to upload")[0]

    def test_not_uploaded_is_taken_out_and_the_rest_stays(self):
        for argv in self.ways():
            res = self.stopped(argv)
            self.assertEqual((res["youtube"], self.items()), ("taken out of the plan", self.OLD))
            self.assertNotIn("elete", res.get("tell_owner", ""))
            self.assertEqual(self.to_upload(), "0")

    def test_uploaded_has_to_be_deleted_there(self):
        for argv in self.ways():
            self.uploaded()
            before = self.items()
            res = self.stopped(argv)
            self.assertEqual((res["tell_owner"], self.items()), (
                f"The video is already on YouTube (id VID1, private until its time). Delete it there: {self.DELETE}",
                before))
            self.assertNotIn("youtube", res)

    def test_uploaded_is_told_without_an_item_too(self):                         # review 3, B4
        for argv in self.WAYS.values():
            self.posted_reel(REEL, HUB)
            self.uploaded()
            self.assertIn("VID1", self.stopped(argv)["tell_owner"])

    def test_a_ledger_nobody_can_read_takes_it_out_and_names_the_other_case(self):
        for text in ("{half", "[1]", None):
            for argv in self.ways():
                self.ledger.write_text(text, encoding="utf-8") if text else self.ledger.unlink()
                res = self.stopped(argv)
                self.assertEqual((res["youtube"], self.items()), ("taken out of the plan", self.OLD))
                self.assertIn("If the video is already on YouTube", res["tell_owner"])
                self.assertIn(self.DELETE, res["tell_owner"])

    def test_a_damaged_plan_says_what_is_left_to_do(self):
        for argv in self.ways():
            self.plan.write_text("[half", encoding="utf-8")
            told = self.stopped(argv)["tell_owner"]
            for words in (str(self.plan), "j1", "out of that file", "If the video is already on YouTube", self.DELETE):
                self.assertIn(words, told)
            self.assertEqual(self.plan.read_text(encoding="utf-8"), "[half")

    def test_a_locked_plan_says_so_and_the_item_gets_no_new_slot(self):
        for argv in self.ways():
            before = self.items()
            with J.locked(self.plan):
                told = self.stopped(argv)["tell_owner"]
            self.assertIn("out of that file", told)
            self.assertIn("If the video is already on YouTube", told)
            self.assertEqual(self.items(), before)
            self.refused(self.slot("--retry", str(self.video)), "j1")

    def test_a_missing_plan_never_stops_a_no(self):
        for argv in self.WAYS.values():
            self.planned()
            self.plan.unlink()
            told = self.stopped(argv)["tell_owner"]
            self.assertIn("not there", told)
            self.assertIn("If the video is already on YouTube", told)
            self.assertFalse(self.plan.exists())

    def test_a_no_repeated_after_the_plan_was_locked_takes_it_out(self):
        self.planned()
        with J.locked(self.plan):
            self.stopped(self.WAYS["decline"])
        self.assertEqual(self.stopped(self.WAYS["decline"])["youtube"], "taken out of the plan")
        self.assertEqual(self.items(), self.OLD)

    def test_a_passed_slot_never_brings_it_back(self):                           # review 3, B1 and B2
        for argv in self.ways():
            plan = self.items()
            plan[1]["publishAt"] = "2020-01-01T18:00:00Z"                        # the upload failed that day
            self.plan.write_text(json.dumps(plan), encoding="utf-8")
            self.stopped(argv)
            kept = self.items()
            self.refused(self.slot("--retry", str(self.video)), "no fresh item")
            self.refused(self.slot("--job", "j1"), "j1")
            self.assertEqual((self.items(), self.to_upload()), (kept, "0"))
            self.plan.write_text(json.dumps(plan), encoding="utf-8")             # an old copy of the plan comes back
            self.refused(self.slot("--retry", str(self.video)), "j1", "out of the plan")
            self.assertEqual(self.items(), plan)
            item = json.dumps({k: v for k, v in plan[1].items() if k not in ("publishAt", "fresh")})
            self.plan.write_text("[]", encoding="utf-8")
            self.refused(self.slot("--approved-at", "2026-12-20T10:00:00Z", "--add", item), "j1")
            self.assertEqual(self.items(), [])

    def test_a_job_that_cannot_be_read_gets_no_new_slot(self):
        for text in ("{half", None):
            self.planned()
            before, file = self.items(), self.d / "jobs" / "j1" / "job.json"
            file.write_text(text, encoding="utf-8") if text else file.unlink()
            self.refused(self.slot("--retry", str(self.video)), "cannot be read", "j1")
            self.refused(self.slot("--job", "j1"), "j1")
            self.assertEqual(self.items(), before)

    def test_a_wanted_copy_still_gets_its_new_slot(self):
        self.planned()
        plan = self.items()
        plan[1]["publishAt"] = "2020-01-01T18:00:00Z"
        self.plan.write_text(json.dumps(plan), encoding="utf-8")
        code, res = self.slot("--retry", str(self.video))
        self.assertEqual((code, res["written"], self.to_upload()), (0, True, "1"), res)

    def test_a_decline_can_be_undone(self):
        self.planned()
        self.stopped(self.WAYS["decline"])
        self.assertIn("YouTube copy declined", run(["where", "j1"])[1]["line"])  # what sos-inbox 1b4 looks at
        self.refused(self.slot("--job", "j1"), "--again-yes-text")
        self.assertEqual(self.sent("sending", "--again-yes-text", "do post it", target=HUB)[0], 0)
        self.assertNotIn("declined", run(["where", "j1"])[1]["line"])
        self.assertTrue(self.slot("--job", "j1")[1]["written"])
        self.assertEqual(self.sent("handed_off", target=HUB)[0], 0)

    def test_a_copy_marked_sending_names_the_way_that_works(self):               # review 3, B3
        self.planned("sending")
        self.refused(run(self.WAYS["decline"]), "cannot be skipped", "--status failed --attempt 1", "--status skipped")
        self.assertEqual(self.sent("failed", "--attempt", "1", target=HUB)[0], 0)
        self.assertEqual(self.stopped(self.WAYS["decline"])["youtube"], "taken out of the plan")
        self.planned("sending")
        self.assertEqual(self.stopped(self.WAYS["cancel"])["youtube"], "taken out of the plan")

    def test_a_copy_recorded_as_posted_names_the_way_to_delete_it(self):
        self.planned()
        self.assertEqual(self.sent("posted", "--id", "VID1", target=HUB)[0], 0)
        self.refused(run(self.WAYS["decline"]), "already posted", self.DELETE)

    def test_a_finished_job_can_still_be_declined(self):
        self.planned()
        self.put({**self.job("j1"), "status": "done", "step": 5})
        code, res = run(self.WAYS["decline"])
        self.assertEqual((code, res["youtube"], self.items()), (0, "taken out of the plan", self.OLD), res)

    def test_before_the_item_was_written_there_is_nothing_to_do(self):
        for plan in (self.OLD, None):
            for argv in self.WAYS.values():
                self.plan.write_text(json.dumps(plan), encoding="utf-8") if plan else self.plan.unlink(missing_ok=True)
                self.posted_reel(REEL, HUB)
                res = self.stopped(argv)
                self.assertNotIn("youtube", res)
                self.assertEqual(res.get("tell_owner"),
                                 None if argv[0] == "cancel" else "YouTube will not get this reel from this job")
                self.assertEqual(self.items() if self.plan.exists() else None, plan)
                self.refused(self.slot("--job", "j1"), "j1")

    def test_a_job_without_a_youtube_target_never_looks_there(self):
        self.plan.write_text("[half", encoding="utf-8")
        self.ledger.write_text("{half", encoding="utf-8")
        self.posted_reel(REEL, DM)
        self.assertEqual(sorted(run(["cancel", "j1"])[1]), ["next", "status"])
        self.posted_reel(REEL, DM)
        self.assertEqual(self.sent("skipped", target=DM)[1]["tell_owner"],
                         "The comment DM will not be set up from this job")

    def test_a_copy_of_the_reel_does_not_answer_for_the_first_one(self):
        """Both jobs use one video file. The first one's upload is wanted: a no to the second must not ask to delete it."""
        self.planned()
        self.uploaded()
        first, before = self.job("j1"), self.items()
        data = {k: v for k, v in first["data"].items() if k not in ("sent", "published", "published_at")}
        self.hand_job("j2", step=1, data={**data, "from_job": "j1"}, history=first["history"])
        code, res = run(["sent", "j2", "--target", HUB, "--status", "skipped"])
        self.assertEqual((code, res.get("tell_owner")), (0, "YouTube will not get this reel from this job"), res)
        self.assertNotIn("tell_owner", run(["cancel", "j2"])[1])
        self.assertEqual(self.items(), before)


class PackageAccountTest(StampBase):
    def test_a_composio_post_needs_an_account(self, route="composio"):
        self.cfg(publish_route={REEL: route})
        self.make()
        job = self.job("j1")
        job["steps"], job["seed"] = ["package", "release", "send"], ["account"]
        job["data"].update(account=None, hooks=[{"text": "h"}], post_captions=["Comment PDF."],
                           hashtags=["#a", "#b", "#c"], video=str(self.video))
        self.put(job)
        self.refused(run(["package", "j1"]), "account", "set j1 account=")
        self.assertEqual(self.job("j1")["history"], {})
        self.assertEqual(run(["set", "j1", "account=ig-example"])[0], 0)       # an empty seed does not lock it
        self.assertEqual(run(["package", "j1"])[0], 0)

    def test_a_postiz_post_needs_one_too(self):
        self.test_a_composio_post_needs_an_account("postiz")

    def test_the_route_is_switched_through_a_new_release_message(self):
        """What the skill does for "post with postiz": the old yes does not cover the new way."""
        self.test_a_composio_post_needs_an_account()
        self.release()
        self.assertEqual(self.approve()[0], 0)
        self.cfg(publish_route={REEL: "postiz"})
        self.assertEqual(run(["reject", "j1", "release", "--to", "package", "--notes", "post with postiz"])[0], 0)
        self.assertNotEqual(run(["send-plan", "j1"])[0], 0)
        self.assertEqual(run(["package", "j1"])[0], 0)
        self.assertIn("postiz", self.release())


if __name__ == "__main__":
    unittest.main()
