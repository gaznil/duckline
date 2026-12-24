import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from tools.pipeline.config import DEFAULTS
from tools.pipeline.post import (HUB, build_post, caption_hash, hub_item, load_plan, mark_sent,
                                 pipeline_media_ids,
                                 release_message, send_plan, skip_import)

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
        j["history"]["release"] = {"approved": True, "approved_at": "2026-12-20T10:00:00+00:00", "yes_text": ""}
        with self.assertRaises(ValueError):
            send_plan(j)

    def test_ledger_is_idempotent_and_sets_published_at(self):
        j = job_with_post()
        j["history"]["release"] = {"approved": True, "approved_at": "2026-12-20T10:00:00+00:00", "yes_text": "yes post"}
        plan = send_plan(j)
        self.assertEqual(([t["target"] for t in plan["todo"]], plan["verify"]), (["instagram.reel", "dm.automation"], []))
        self.assertEqual([t["target"] for t in plan["waiting"]], [HUB])             # F3: Hub waits for the IG id
        self.assertTrue(all(t["is_ai_generated"] for t in plan["todo"]))           # E26: passed to the hand-off
        self.assertEqual(plan["todo"][0]["dashboard_status"], "approved")          # composio route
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
        j["history"]["release"] = {"approved": True, "approved_at": "2026-12-20T10:00:00+00:00", "yes_text": "yes"}
        mark_sent(j, "instagram.reel", "sending")
        plan = send_plan(j)
        self.assertEqual([t["target"] for t in plan["verify"]], ["instagram.reel"])
        self.assertNotIn("instagram.reel", [t["target"] for t in plan["todo"]])

    def test_manual_route_hands_off_and_hub_uses_the_posted_id(self):   # F3: no double post on the dashboard
        cfg = dict(CFG, publish_route="manual", dm_route=None)
        j = {"id": "j2", "data": {**DATA, "post": build_post(DATA, cfg)}, "history": {
            "release": {"approved": True, "approved_at": "2026-12-20T10:00:00+00:00", "yes_text": "yes"}}}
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
    YES = {"release": {"approved": True, "approved_at": "2026-12-20T10:00:00+00:00", "yes_text": "yes"}}

    def job(self, approved=True, **extra):
        return {**job_with_post(), "history": dict(self.YES) if approved else {}, **extra}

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
                                              "error": None, "at": "2026-12-20T10:05:00+00:00"}])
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
            mark_sent(j, "instagram.reel", "failed", error="boom")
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


def tearDownModule():
    Path(PLAN_DIR).rmdir()


if __name__ == "__main__":
    unittest.main()
