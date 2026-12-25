"""The owner's yes belongs to exactly the post that was shown: text, files, targets and account. A change after the
release message needs a new message; what really happened can always be recorded."""
import hashlib
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_pipeline_cli_tools import Base, post, run  # noqa: E402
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

    def test_a_video_already_in_the_youtube_plan_is_taken_out_first(self):
        plan = self.d / "PLAN.json"
        self.cfg(youtube_plan=str(plan))
        self.posted_reel(REEL, HUB)
        run(["yt-slot", "--job", "j1", "--ledger", str(self.d / "none.json"), "--write"])
        self.refused(self.sent("skipped", target=HUB), "PLAN.json", "then skip it", "handed_off")
        plan.write_text("[]", encoding="utf-8")
        self.assertEqual(self.sent("skipped", target=HUB)[0], 0)

    def test_a_handed_off_youtube_copy_is_only_taken_out(self):
        """A skip after that is refused, so nothing may promise one; the job goes on without it."""
        plan = self.d / "PLAN.json"
        self.cfg(youtube_plan=str(plan))
        self.posted_reel(REEL, HUB)
        run(["yt-slot", "--job", "j1", "--ledger", str(self.d / "none.json"), "--write"])
        self.assertEqual(self.sent("handed_off", target=HUB)[1]["next"]["agent"], "results")
        answer = self.sent("skipped", target=HUB)
        self.refused(answer, "PLAN.json", "take its item out of that file", "nothing else")
        self.assertNotIn("skip it", answer[1]["error"])
        plan.write_text("[]", encoding="utf-8")
        self.refused(self.sent("skipped", target=HUB), "already handed_off")

    def test_cancel_says_what_happens_to_the_youtube_copy(self):
        ledger = self.d / "yt_uploaded.json"
        delete = "YouTube Studio, Content, the video, Delete forever."
        both = ("The YouTube copy is cancelled too: its item is taken out of the plan. If the video is already on YouTube "
                "(private, waiting for its time), delete it there: " + delete)
        with mock.patch.object(yt_upload, "LEDGER", ledger):                     # never the real one
            for text in (None, "{}", "{half"):                                   # a damaged ledger never stops a cancel
                if text:
                    ledger.write_text(text, encoding="utf-8")
                self.posted_reel(REEL, HUB)
                self.sent("handed_off", target=HUB)
                code, res = run(["cancel", "j1"])
                self.assertEqual((code, res["status"], res["tell_owner"]), (0, "cancelled", both))
            self.assertIn("cancelled", json.dumps(run(["where", "j1"])[1]))      # what sos-inbox 1b4 looks at
            self.assertEqual([r["status"] for r in run(["list"])[1]], ["cancelled"])
            self.posted_reel(REEL, HUB)
            self.sent("handed_off", target=HUB)
            ledger.write_text(json.dumps({str(self.video): {"id": "VID1", "publishAt": "2030-01-01T18:00:00Z"}}),
                              encoding="utf-8")
            told = run(["cancel", "j1"])[1]["tell_owner"]
            self.assertIn("VID1", told)
            self.assertTrue(told.endswith(delete), told)
            self.assertNotIn("If the video", told)
            self.posted_reel(REEL, HUB)
            self.sent("handed_off", target=HUB)
            self.change(post={**self.job("j1")["data"]["post"], "video": None})  # nor does a damaged job
            self.assertEqual(run(["cancel", "j1"])[1]["tell_owner"], both)
            self.posted_reel(REEL, HUB)
            self.assertNotIn("tell_owner", run(["cancel", "j1"])[1])             # nothing of it was planned


class PackageAccountTest(StampBase):
    def test_a_composio_post_needs_an_account(self):
        self.cfg(publish_route={REEL: "composio"})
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


if __name__ == "__main__":
    unittest.main()
