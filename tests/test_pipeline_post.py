import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from tools.pipeline.config import DEFAULTS
from tools.pipeline.post import (HUB, build_post, caption_hash, hub_item, load_plan, mark_sent, require_sending,
                                 pipeline_media_ids,
                                 release_message, send_plan, skip_import, stamp)

LATER = datetime.now(timezone.utc) + timedelta(hours=1)      # long after a send these tests made
RESEND = {"again_yes_text": "yes, post it", "now": LATER}    # what a cut-off composio send needs

PLAN_DIR = tempfile.mkdtemp()
PLAN = str(Path(PLAN_DIR) / "plan.json")
CFG = dict(DEFAULTS, targets=["instagram.reel"], publish_route={"instagram.reel": "composio"},
           dm_route="dm-tool", youtube_plan=PLAN)
DATA = {"topic": "free PDF readers", "hooks": [{"text": "I tested 9 free PDF readers"}, {"text": "Stop paying"}],
        "post_captions": ["Nine readers, one winner. Comment PDF for the list.", "b"],
        "hashtags": ["#pdf", "#ai", "#tools"], "keyword": "PDF", "dm_message": "Here is the list", "dm_link": None,
        "video": "jobs/x/final.mp4", "cover": {"png": "jobs/x/cover.png", "ai_photo": True}}


def job_with_post():
    return {"id": "j1", "data": {**DATA, "post": build_post(DATA, CFG)}, "history": {}}


def say_yes(j):
    """The owner's yes for exactly the post of this job."""
    j["history"] = {"release": {"approved": True, "approved_by": "chat", "approved_at": "2026-12-20T10:00:00+00:00",
                                "yes_text": "yes", "stamp": stamp(j)}}
    return j


class PostTest(unittest.TestCase):
    def test_build_post(self):
        post = build_post(DATA, CFG)
        self.assertTrue(post["caption"].endswith("#pdf #ai #tools"))
        self.assertEqual([t["target"] for t in post["targets"]], ["instagram.reel", HUB, "dm.automation"])
        self.assertEqual(post["targets"][1]["route"], "hub")             # the Posting Hub owns YouTube (E5)
        self.assertNotIn(HUB, [t["target"] for t in build_post(DATA, dict(CFG, youtube_plan=None))["targets"]])
        self.assertEqual(post["ai_disclosure"], {"needed": True, "parts": ["cover photo"]})

    def test_owner_picked_hook(self):
        self.assertEqual(build_post({**DATA, "hook_index": 1}, CFG)["hook"], "Stop paying")

    def test_release_message_is_one_question(self):
        msg = release_message(job_with_post(), CFG, now=datetime(2026, 12, 20, 10, 0, tzinfo=timezone.utc))
        self.assertIn("Video: file:", msg)
        self.assertIn("YouTube via the Posting Hub at Sun 20 Dec 18:00", msg)
        self.assertIn("moves if Instagram is posted after it", msg)                # G1
        self.assertNotIn("not measured", msg)
        self.assertIn("DM keyword: PDF", msg)
        self.assertEqual(msg.count("?"), 1)
        self.assertTrue(msg.endswith("(yes / tell me what to change)"))

    def test_release_slot_reads_the_youtube_plan(self):                  # E26: a fresh video already that day
        Path(PLAN).write_text(json.dumps([{"file": "a", "title": "a", "publishAt": "2026-12-20T18:00:00Z",
                                           "fresh": True}]))
        try:
            msg = release_message(job_with_post(), CFG, now=datetime(2026, 12, 20, 10, 0, tzinfo=timezone.utc))
        finally:
            Path(PLAN).unlink()
        self.assertIn("Posting Hub at Mon 21 Dec 18:00", msg)

    def test_release_says_boxes_not_measured(self):                      # E2, F6: from the preset's probe
        j = job_with_post()
        j["data"]["storyboard"] = {"boxes_measured": True}               # a data key no longer decides it
        self.assertIn("boxes not measured", release_message(j, CFG, probe=False))
        self.assertNotIn("not measured", release_message(j, CFG, probe=True))

    def test_demo_post_is_one_manual_reel_whatever_the_config(self):     # F2
        post = build_post(DATA, CFG, workflow="demo")
        self.assertEqual(post["targets"], [{"target": "instagram.reel", "route": "manual"}])
        self.assertIsNone(post["dm"])

    def test_hub_item_shape(self):
        item = hub_item(job_with_post())
        self.assertEqual((item["source"], item["job"], item["is_ai_generated"]), ("pipeline", "j1", True))
        self.assertEqual(item["tags"], ["pdf", "ai", "tools"])


class SendTest(unittest.TestCase):
    def test_nothing_sends_before_the_release_yes(self):
        j = job_with_post()
        with self.assertRaises(ValueError):
            send_plan(j)
        j["history"]["release"] = {"approved": True, "approved_by": "chat", "approved_at": "2026-12-20T10:00:00+00:00", "yes_text": ""}
        with self.assertRaises(ValueError):
            send_plan(j)

    def test_ledger_is_idempotent_and_sets_published_at(self):
        j = job_with_post()
        say_yes(j)
        plan = send_plan(j)
        self.assertEqual(([t["target"] for t in plan["todo"]], plan["verify"]), (["instagram.reel"], []))
        self.assertEqual([t["target"] for t in plan["waiting"]], [HUB, "dm.automation"])   # both wait for the IG id
        self.assertTrue(all(t["is_ai_generated"] for t in plan["todo"]))           # E26: passed to the hand-off
        self.assertEqual(plan["todo"][0]["dashboard_status"], "posting")     # composio: never `approved` (a publisher run)
        self.assertFalse(mark_sent(j, "instagram.reel", "posted", ref="179", at="2026-12-20T10:05:00+00:00"))
        self.assertEqual(j["data"]["published_at"], "2026-12-20T10:05:00+00:00")
        plan = send_plan(j)
        self.assertEqual([t["target"] for t in plan["todo"]], [HUB, "dm.automation"])
        self.assertEqual((plan["todo"][0]["item"]["source"], plan["todo"][0]["piece"]), ("pipeline", "ig-179"))
        mark_sent(j, HUB, "queued", error="uploadLimitExceeded")
        self.assertIn(HUB, [t["target"] for t in send_plan(j)["todo"]])
        mark_sent(j, HUB, "handed_off", ref="plan.json")
        self.assertTrue(mark_sent(j, "dm.automation", "handed_off"))
        self.assertEqual(send_plan(j), {"todo": [], "verify": [], "waiting": []})
        self.assertEqual(len(j["data"]["sent"]), 3)
        self.assertEqual(j["data"]["published"], {"instagram.reel": "2026-12-20T10:05:00+00:00"})   # per target

    def test_crash_while_sending_means_verify_not_resend(self):          # E11
        j = job_with_post()
        say_yes(j)
        mark_sent(j, "instagram.reel", "sending")
        plan = send_plan(j)
        self.assertEqual([t["target"] for t in plan["verify"]], ["instagram.reel"])
        self.assertNotIn("instagram.reel", [t["target"] for t in plan["todo"]])

    def test_manual_route_hands_off_and_hub_uses_the_posted_id(self):   # F3: no double post on the dashboard
        cfg = dict(CFG, publish_route="manual", dm_route=None)
        j = say_yes({"id": "j2", "data": {**DATA, "post": build_post(DATA, cfg)}})
        self.assertEqual(send_plan(j)["todo"][0]["dashboard_status"], "handed_off")   # sos-publish never touches it
        mark_sent(j, "instagram.reel", "handed_off")
        self.assertEqual([t["target"] for t in send_plan(j)["waiting"]], [HUB])       # no id yet: Hub waits
        mark_sent(j, "instagram.reel", "posted", ref="M1")                            # the tick's "Posted?" answer
        self.assertEqual(send_plan(j)["todo"][0]["piece"], "ig-M1")
        other = {"data": {"sent": [{"target": "instagram.reel", "status": "handed_off", "id": None}]}}
        self.assertEqual(pipeline_media_ids([j, other, {"data": {}}]), ["M1"])

    def test_cloud_safe_double_post_guard(self):                        # G2: works with no job files
        cap = DATA["post_captions"][0]
        self.assertEqual(caption_hash(cap), caption_hash("  " + cap.upper().replace(" ", "\n ") + " "))
        self.assertNotEqual(caption_hash(cap), caption_hash(cap + "!"))
        doc = {"id": "p1", "source": "pipeline", "status": "handed_off", "captionHash": caption_hash(cap),
               "platformPostId": None}
        self.assertEqual(skip_import({"id": "M9", "caption": cap}, [doc]), {"skip": True, "doc": "p1", "why": "caption hash"})
        by_id = dict(doc, captionHash="x", status="posted", platformPostId="M9")
        self.assertEqual(skip_import({"id": "M9", "caption": "other"}, [by_id])["why"], "media id")
        for d in (dict(doc, source="hub"), dict(doc, status="waiting")):       # not the pipeline's / no yes yet
            self.assertFalse(skip_import({"id": "M9", "caption": cap}, [d])["skip"])
        self.assertFalse(skip_import({"id": "M9", "caption": cap}, [])["skip"])

    def test_unknown_target_or_status(self):
        j = job_with_post()
        with self.assertRaises(ValueError):
            mark_sent(j, "tiktok.video", "posted")
        with self.assertRaises(ValueError):
            mark_sent(j, "instagram.reel", "maybe")


class GuardTest(unittest.TestCase):
    """The double-post guard: a mistake here posts twice in public."""
    YES = {"release": {"approved": True, "approved_by": "chat", "approved_at": "2026-12-20T10:00:00+00:00", "yes_text": "yes"}}

    def job(self, approved=True, **extra):
        j = job_with_post()
        return {**(say_yes(j) if approved else j), **extra}

    def refused(self, j, *args, **kwargs):
        before = json.dumps(j, sort_keys=True)
        with self.assertRaises(ValueError):
            mark_sent(j, *args, **kwargs)
        self.assertEqual(json.dumps(j, sort_keys=True), before)           # and changes nothing

    def test_posted_is_final(self):
        j = self.job()
        mark_sent(j, "instagram.reel", "posted", at="2026-12-20T10:05:00+00:00")
        mark_sent(j, "instagram.reel", "posted", ref="M1", at="2026-12-20T11:00:00+00:00")   # fills the missing id
        mark_sent(j, "instagram.reel", "posted", ref="M1", at="2026-12-20T12:00:00+00:00")
        mark_sent(j, "instagram.reel", "posted", at="2026-12-20T13:00:00+00:00")             # keeps the id
        self.assertEqual(j["data"]["sent"], [{"target": "instagram.reel", "status": "posted", "id": "M1",
                                              "error": None, "at": "2026-12-20T10:05:00+00:00", "attempt": 0}])
        self.assertEqual(j["data"]["published"]["instagram.reel"], "2026-12-20T10:05:00+00:00")
        self.assertEqual(j["data"]["published_at"], "2026-12-20T10:05:00+00:00")
        self.refused(j, "instagram.reel", "posted", ref="M2")
        for status in ("sending", "queued", "handed_off", "failed"):
            self.refused(j, "instagram.reel", status)

    def test_handed_off_only_becomes_posted(self):
        j = self.job()
        mark_sent(j, "instagram.reel", "handed_off", ref="post.md")
        mark_sent(j, "instagram.reel", "handed_off")
        self.assertEqual(j["data"]["sent"][0]["id"], "post.md")
        for status in ("sending", "queued", "failed"):
            self.refused(j, "instagram.reel", status)
        mark_sent(j, "instagram.reel", "posted")                          # the hand-off note is not a media id
        self.assertIsNone(j["data"]["sent"][0]["id"])

    def test_failed_only_after_sending_queued_or_nothing(self):
        for before in (None, "sending", "queued"):
            j = self.job()
            if before:
                mark_sent(j, "instagram.reel", before)
            mark_sent(j, "instagram.reel", "failed", error="boom",
                      attempt=1 if before == "sending" else None)
            self.assertEqual(j["data"]["sent"][0]["status"], "failed")
        self.refused(j, "instagram.reel", "failed")
        mark_sent(j, "instagram.reel", "sending")                         # a failed one may be tried again

    def test_sending_needs_the_release_yes_but_results_are_always_recorded(self):
        j = self.job(approved=False)
        for status in ("sending", "queued", "handed_off"):
            self.refused(j, "instagram.reel", status)
        mark_sent(j, "instagram.reel", "failed")
        mark_sent(j, "instagram.reel", "posted", ref="M1")
        self.assertEqual(j["data"]["sent"][0]["status"], "posted")

    def test_a_stopped_job_sends_nothing(self):
        for state in ("cancelled", "failed"):
            j = self.job(status=state)
            with self.assertRaisesRegex(ValueError, state):
                send_plan(j)
            self.refused(j, "instagram.reel", "sending")
            mark_sent(j, "instagram.reel", "posted", ref="M1")            # what happened is still recorded
        self.assertTrue(send_plan(self.job(status="done"))["todo"])

    def test_the_youtube_plan_file(self):
        path = Path(PLAN_DIR) / "bom_PLAN.json"
        try:
            self.assertEqual(load_plan(str(path)), [])                    # not there yet
            path.write_text('[{"file": "a"}]', encoding="utf-8-sig")
            self.assertEqual(load_plan(str(path)), [{"file": "a"}])
            for bad in ('{"file": "a"}', "not json"):
                path.write_text(bad, encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "bom_PLAN.json"):
                    load_plan(str(path))
        finally:
            path.unlink(missing_ok=True)

    def test_an_empty_caption_only_matches_by_media_id(self):
        doc = {"id": "p1", "source": "pipeline", "status": "posted", "captionHash": caption_hash(""),
               "platformPostId": "M1"}
        for caption in ("", "  \n ", None):
            self.assertFalse(skip_import({"id": "M9", "caption": caption}, [doc])["skip"])
        self.assertEqual(skip_import({"id": "M1", "caption": ""}, [doc])["why"], "media id")

    def test_clear_errors_for_a_bad_hook_pick_or_a_job_with_no_post(self):
        for i in (2, -1):                                                 # -1 would silently post the last one
            with self.assertRaisesRegex(ValueError, "hook_index"):
                build_post({**DATA, "hook_index": i}, CFG)
        empty = {"id": "j9", "data": {}, "history": dict(self.YES)}
        with self.assertRaisesRegex(ValueError, "no post"):
            send_plan(empty)
        with self.assertRaisesRegex(ValueError, "no post"):
            mark_sent(empty, "instagram.reel", "posted")

    def test_a_second_runner_cannot_send_what_is_already_sending(self):    # fix 1
        j = self.job()
        a, b = send_plan(j), send_plan(j)                                  # both read the plan
        self.assertEqual(a["todo"], b["todo"])
        mark_sent(j, "instagram.reel", "sending")                          # A is first
        self.refused(j, "instagram.reel", "sending")                       # B
        with self.assertRaisesRegex(ValueError, "look it up.*verified_absent"):
            mark_sent(j, "instagram.reel", "sending")
        for wrong in (True, 0, 2):                                         # not the attempt that was looked up
            self.refused(j, "instagram.reel", "sending", verified_absent=wrong)
        mark_sent(j, "instagram.reel", "sending", verified_absent=1, **RESEND)   # looked: not on the platform
        self.refused(j, "instagram.reel", "sending", verified_absent=1)    # B looked at attempt 1 too: too late
        self.assertEqual(send_plan(j)["verify"][0]["attempt"], 2)
        mark_sent(j, "instagram.reel", "failed", attempt=2)
        self.refused(j, "instagram.reel", "sending", verified_absent=1)
        mark_sent(j, "instagram.reel", "sending")
        self.assertEqual(send_plan(j)["verify"][0]["attempt"], 3)

    def test_queued_after_sending_needs_proof(self):                       # fix 2
        j = self.job()
        mark_sent(j, "instagram.reel", "sending")
        self.refused(j, "instagram.reel", "queued")
        self.refused(j, "instagram.reel", "queued", verified_absent=1)     # verified-absent is for `sending` only
        mark_sent(j, "instagram.reel", "queued", attempt=1)
        for status in ("posted", "handed_off", "failed"):
            j = self.job()
            mark_sent(j, "instagram.reel", "sending")
            mark_sent(j, "instagram.reel", status, attempt=1)
        self.assertIn("answered with an error", mark_sent.__doc__)

    def test_the_dm_waits_for_the_media_id(self):                          # fix 3
        for status in (None, "sending", "failed", "handed_off", "posted"):
            j = self.job()
            if status:
                mark_sent(j, "instagram.reel", status)                     # posted here has no id
            plan = send_plan(j)
            waiting = {t["target"]: t["until"] for t in plan["waiting"]}
            self.assertIn("media id", waiting["dm.automation"], status)
            self.assertNotIn("dm.automation", [t["target"] for t in plan["todo"] + plan["verify"]])
            for dm in ("sending", "handed_off", "posted"):
                self.refused(j, "dm.automation", dm)
        mark_sent(j, "instagram.reel", "posted", ref="M7")
        item = next(t for t in send_plan(j)["todo"] if t["target"] == "dm.automation")
        self.assertEqual(item["media_id"], "M7")
        mark_sent(j, "dm.automation", "sending")
        self.assertEqual(send_plan(j)["verify"][0]["media_id"], "M7")
        mark_sent(j, "dm.automation", "posted")

    def test_verify_items_carry_no_dashboard_status(self):                 # fix 5
        j = self.job()
        self.assertIn("dashboard_status", send_plan(j)["todo"][0])
        mark_sent(j, "instagram.reel", "sending")
        self.assertNotIn("dashboard_status", send_plan(j)["verify"][0])
        self.assertEqual(send_plan(j)["verify"][0]["dashboard"], "do not write")

    def test_a_stopped_job_takes_no_queued_or_handed_off(self):            # fix 6
        for state in ("cancelled", "failed"):
            j = self.job(status=state)
            for status in ("queued", "handed_off"):
                self.refused(j, "instagram.reel", status)
            mark_sent(j, "instagram.reel", "failed")

    def test_the_yes_must_say_who_gave_it(self):                           # fix 7
        j = self.job()
        j["history"] = {"release": {k: v for k, v in self.YES["release"].items() if k != "approved_by"}}
        with self.assertRaises(ValueError):
            send_plan(j)
        self.refused(j, "instagram.reel", "sending")

    def test_release_shows_the_dm_and_earlier_sends(self):                 # fixes 4, 8
        j = self.job()
        now = datetime(2026, 12, 20, 10, 0, tzinfo=timezone.utc)
        msg = release_message(j, CFG, now=now)
        self.assertIn("DM message: Here is the list", msg)
        self.assertNotIn("DM link", msg)
        self.assertNotIn("another job", msg)
        linked = {**j, "data": {**j["data"], "post": build_post({**DATA, "dm_link": "https://example.com/l"}, CFG)}}
        linked["data"]["already_sent"] = [
            {"target": "instagram.reel", "status": "posted", "id": "M1", "at": "2026-12-20T09:00:00+00:00", "job": "a"},
            {"target": "instagram.reel", "status": "handed_off", "id": None, "at": "2026-12-21T09:00:00+00:00",
             "job": "b"},
            {"target": HUB, "status": "handed_off", "id": "x", "at": "2026-12-19T09:00:00+00:00", "job": "a"}]
        msg = release_message(linked, CFG, now=now)
        self.assertIn("DM link: https://example.com/l", msg)
        lines = msg.split("\n")
        self.assertIn("Already posted in another job: instagram.reel (2026-12-20)", lines)
        self.assertIn(f"Already handed off in another job: {HUB} (2026-12-19)", lines)
        self.assertEqual(sum("another job" in ln for ln in lines), 2)      # one line per target
        self.assertEqual(msg.count("?"), 1)
        self.assertTrue(lines[-1].endswith("(yes / tell me what to change)"))

    def test_every_plan_item_must_be_an_object(self):                      # fix 9
        path = Path(PLAN_DIR) / "bad_PLAN.json"
        try:
            path.write_text('[{"file": "a"}, "b.mp4"]', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "bad_PLAN.json.*item 2"):
                load_plan(str(path))
        finally:
            path.unlink()


def tearDownModule():
    Path(PLAN_DIR).rmdir()

class LateResultTest(unittest.TestCase):
    """A stalled runner's late answer must not undo what a second runner is doing."""
    job = GuardTest.job
    refused = GuardTest.refused
    YES = GuardTest.YES

    def resent(self):
        j = self.job()
        mark_sent(j, "instagram.reel", "sending")                          # A, then A stalls
        mark_sent(j, "instagram.reel", "sending", verified_absent=1, **RESEND)   # B re-sends
        return j

    def test_a_late_failed_or_queued_is_refused(self):
        j = self.resent()
        for status in ("failed", "queued"):
            with self.assertRaisesRegex(ValueError, "--attempt"):
                mark_sent(j, "instagram.reel", status)
            self.refused(j, "instagram.reel", status, attempt=1)
            with self.assertRaisesRegex(ValueError, "attempt 2"):
                mark_sent(j, "instagram.reel", status, attempt=1)
        c = send_plan(j)
        self.assertEqual((c["todo"], [t["target"] for t in c["verify"]]), ([], ["instagram.reel"]))
        mark_sent(j, "instagram.reel", "failed", attempt=2)                # B's own answer
        self.refused(j, "instagram.reel", "queued", attempt=1)             # stale whatever the state

    def test_a_real_post_is_always_recorded_and_a_late_one_is_noted(self):
        for status in ("posted", "handed_off"):
            j = self.resent()
            mark_sent(j, "instagram.reel", status, attempt=1)
            entry = j["data"]["sent"][0]
            self.assertEqual((entry["status"], entry["late_attempt"]), (status, 1))
        mark_sent(j, "instagram.reel", "posted", ref="M1")                 # no attempt needed; the note stays
        self.assertEqual(j["data"]["sent"][0]["late_attempt"], 1)
        j = self.resent()
        mark_sent(j, "instagram.reel", "posted", attempt=2)
        self.assertNotIn("late_attempt", j["data"]["sent"][0])


class EarlierSendTest(unittest.TestCase):
    """An earlier copy of the reel sent the same target after this job's yes: the owner does not know."""
    job = GuardTest.job
    refused = GuardTest.refused
    YES = GuardTest.YES

    def sends(self, at, target="instagram.reel", status="posted"):
        return [{"job": "a1", "target": target, "status": status, "id": "M1", "at": at}]

    def test_after_the_yes_it_is_asked_before_only_named(self):
        j = self.job()
        early, late = self.sends("2026-12-20T09:00:00+00:00"), self.sends("2026-12-20T11:00:00+00:00")
        j["data"]["already_sent"] = early                                  # what the release message named
        self.assertNotIn("ask", send_plan(j, early))
        plan = send_plan(j, late)
        self.assertEqual(([t["target"] for t in plan["ask"]], plan["todo"]), (["instagram.reel"], []))
        self.assertEqual(plan["ask"][0]["earlier"], late)
        self.assertNotIn("dashboard_status", plan["ask"][0])
        for status in ("sending", "handed_off"):                           # handing off is sending too
            self.refused(j, "instagram.reel", status, family=late)
        with self.assertRaisesRegex(ValueError, "(?s)already posted.*a1.*2026-12-20T11.*--again-yes-text"):
            mark_sent(j, "instagram.reel", "sending", family=late)
        mark_sent(j, "instagram.reel", "sending", family=early)

    def test_an_older_send_the_message_did_not_name_is_asked(self):
        early = self.sends("2026-12-20T09:00:00+00:00")
        self.assertIn("ask", send_plan(self.job(), early))

    def test_the_owners_new_yes_is_stored_and_covers_only_what_was_named(self):
        j = self.job()
        late = self.sends("2026-12-20T11:00:00+00:00")
        self.refused(j, "instagram.reel", "sending", family=late, again_yes_text="  ")
        self.refused(j, "instagram.reel", "posted", again_yes_text="yes")
        mark_sent(j, "instagram.reel", "sending", family=late, again_yes_text="yes, post it again")
        self.assertEqual(j["data"]["sent"][0]["again"]["text"], "yes, post it again")
        self.assertNotIn("ask", send_plan(j, late))
        newer = late + [dict(late[0], job="b1", at="2026-12-20T12:00:00+00:00")]
        with self.assertRaisesRegex(ValueError, "cut off.*[Aa]nother copy"):
            mark_sent(j, "instagram.reel", "sending", family=newer, verified_absent=1, now=LATER)
        mark_sent(j, "instagram.reel", "posted", ref="M2", family=newer)              # a real post is recorded

class CutOffTest(unittest.TestCase):
    """A composio send left `sending` may still be running, or have gone out unseen: never resent on a model's look."""
    job = GuardTest.job
    refused = GuardTest.refused
    YES = GuardTest.YES
    AT = datetime(2026, 12, 20, 10, 5, tzinfo=timezone.utc)
    ASK = "Posting 'free PDF readers' was cut off and I cannot see it on Instagram. Post it now?"

    def cut(self, at=None, **kw):
        j = self.job()
        mark_sent(j, "instagram.reel", "sending", at=at or self.AT.isoformat(), **kw)
        return j

    def resend(self, j, minutes, words=None):
        mark_sent(j, "instagram.reel", "sending", verified_absent=1, again_yes_text=words,
                  now=self.AT + timedelta(minutes=minutes))

    def test_before_15_minutes_even_a_yes_is_refused(self):
        j = self.cut()
        for words in (None, "yes"):
            with self.assertRaisesRegex(ValueError, "may still be running in another session; look again after "
                                        + (self.AT + timedelta(minutes=15)).astimezone().strftime("%H:%M")):
                self.resend(j, 14, words)
        self.assertEqual(j["data"]["sent"][0]["attempt"], 1)

    def test_after_15_minutes_it_takes_the_owners_words(self):
        j = self.cut()
        with self.assertRaises(ValueError) as caught:
            self.resend(j, 16)
        self.assertEqual(str(caught.exception), self.ASK)
        self.resend(j, 16, " yes, post it ")
        entry = j["data"]["sent"][0]
        self.assertEqual((entry["attempt"], entry["again"]["text"]), (2, "yes, post it"))
        with self.assertRaisesRegex(ValueError, "still be running"):          # the new send is young again
            mark_sent(j, "instagram.reel", "sending", verified_absent=2, again_yes_text="yes",
                      now=self.AT + timedelta(minutes=20))

    def test_an_unreadable_or_future_time_waits_for_nothing_but_needs_the_yes(self):
        for at in ("yesterday", "2027-01-01T00:00:00+00:00"):
            j = self.cut(at)
            with self.assertRaisesRegex(ValueError, "cut off"):
                self.resend(j, 16)
            self.assertNotIn("not_before", send_plan(j, now=self.AT)["verify"][0])
            self.resend(j, 16, "yes")

    def test_the_verify_item_says_what_to_ask_and_when(self):
        item = send_plan(self.cut(), now=self.AT)["verify"][0]
        self.assertEqual(item["ask_owner"], self.ASK)
        self.assertEqual(item["not_before"], "2026-12-20T10:20:00+00:00")

    def test_a_real_error_answer_then_a_retry_needs_no_new_yes(self):
        j = self.cut()
        mark_sent(j, "instagram.reel", "failed", attempt=1, error="(#100) bad video")
        self.assertEqual([t["target"] for t in send_plan(j)["todo"]], ["instagram.reel"])
        mark_sent(j, "instagram.reel", "sending")

    def test_another_copy_that_is_sending_now_is_waited_for(self):
        """Its call may still be running: not even the owner's yes sends a second one beside it."""
        family = [{"job": "a1", "target": "instagram.reel", "status": "sending", "id": None, "at": self.AT.isoformat()}]
        for words in (None, "yes"):
            j = self.job()
            with self.assertRaisesRegex(ValueError, "a1.*still be running.*look again after "
                                        + (self.AT + timedelta(minutes=15)).astimezone().strftime("%H:%M")):
                mark_sent(j, "instagram.reel", "sending", family=family, again_yes_text=words,
                          now=self.AT + timedelta(minutes=14))
            self.assertNotIn("sent", j["data"])
        late = self.AT + timedelta(minutes=16)
        with self.assertRaisesRegex(ValueError, "Ask the owner"):
            mark_sent(self.job(), "instagram.reel", "sending", family=family, now=late)
        mark_sent(self.job(), "instagram.reel", "sending", family=family, again_yes_text="yes", now=late)
        other = [dict(family[0], target="dm.automation")]                  # another target: nothing to wait for
        mark_sent(self.job(), "instagram.reel", "sending", family=other, now=self.AT)

    def test_the_manual_route_is_as_before(self):
        cfg = dict(CFG, publish_route={})
        j = say_yes({**self.job(), "data": {**DATA, "post": build_post(DATA, cfg)}})
        mark_sent(j, "instagram.reel", "sending")
        self.assertNotIn("ask_owner", send_plan(j)["verify"][0])
        mark_sent(j, "instagram.reel", "sending", verified_absent=1)


class PostizCutOffTest(CutOffTest):
    """The same guards for the other automatic route: every test above again with `postiz`."""
    def setUp(self):
        patch = mock.patch.dict(CFG, publish_route={"instagram.reel": "postiz"})
        patch.start()
        self.addCleanup(patch.stop)

    def test_its_doc_is_never_approved(self):
        self.assertEqual(send_plan(self.job())["todo"][0]["dashboard_status"], "posting")


class RequireSendingTest(unittest.TestCase):
    """What a tool that publishes by itself has to ask first."""
    NOW = datetime(2026, 12, 20, 10, 5, tzinfo=timezone.utc)
    job = GuardTest.job

    def ask(self, j, route="composio", minutes=1):
        return require_sending(j, "instagram.reel", route, now=self.NOW + timedelta(minutes=minutes))

    def test_only_what_is_being_sent_right_now(self):
        j = self.job()
        with self.assertRaisesRegex(ValueError, "not sent yet, not `sending`"):
            self.ask(j)
        mark_sent(j, "instagram.reel", "sending", at=self.NOW.isoformat())
        self.assertEqual(self.ask(j), 1)
        with self.assertRaisesRegex(ValueError, "goes out by composio, not by postiz"):
            self.ask(j, "postiz")
        for minutes in (14, 60, -5):
            with self.assertRaisesRegex(ValueError, "too long ago"):
                self.ask(j, minutes=minutes)
        j["data"]["post"]["caption"] += "!"
        with self.assertRaisesRegex(ValueError, "changed since"):
            self.ask(j)

    def test_never_without_the_yes_or_after_a_stop(self):
        j = job_with_post()
        with self.assertRaisesRegex(ValueError, "release"):
            self.ask(j)
        j = self.job()
        mark_sent(j, "instagram.reel", "sending", at=self.NOW.isoformat())
        j["status"] = "cancelled"
        with self.assertRaisesRegex(ValueError, "cancelled"):
            self.ask(j)


class CoverTest(unittest.TestCase):
    NOTE = ("(this route cannot upload it: Instagram shows a frame of the video until you set the cover in the app: "
            "open the reel, three dots, Edit, Cover (menu names can differ))")

    def line(self, cover, route="composio"):
        post = build_post(dict(DATA, cover={"png": cover}), dict(CFG, publish_route={"instagram.reel": route}))
        msg = release_message({"id": "j1", "data": {**DATA, "post": post}}, CFG)
        return next(ln for ln in msg.splitlines() if ln.startswith("Cover:"))

    def test_composio_says_a_local_cover_is_set_by_hand(self):
        self.assertTrue(self.line("jobs/x/cover.png").endswith(self.NOTE))
        self.assertNotIn("cannot upload", self.line("jobs/x/cover.png", "manual"))

    def test_an_https_cover_is_kept_as_it_is(self):
        url = "https://example.com/c.jpg"
        self.assertEqual(self.line(url), f"Cover: {url}")

    def test_postiz_takes_no_cover_at_all(self):
        for cover in ("jobs/x/cover.png", "https://example.com/c.jpg"):
            self.assertTrue(self.line(cover, "postiz").endswith(self.NOTE), cover)


if __name__ == "__main__":
    unittest.main()
