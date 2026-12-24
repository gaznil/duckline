import unittest
from datetime import datetime, timedelta, timezone

from tools.pipeline.yt_slot import (add_fresh, displace, fresh_slot, item_errors, reschedules, retry_slot,
                                    slot_base, taken_fresh)

TZ = timezone(timedelta(hours=5, minutes=30))     # tests use a fixed offset: no tz database needed


def utc(*a):
    return datetime(*a, tzinfo=timezone.utc)


def item(name, iso, **kw):
    return {"file": name, "title": name, "publishAt": iso, **kw}


class SlotTest(unittest.TestCase):
    def test_before_cutoff_same_day(self):                       # 10:00 UTC = 15:30 local
        self.assertEqual(fresh_slot(utc(2026, 12, 20, 10, 0), [], TZ), datetime(2026, 12, 20, 18, 0, tzinfo=TZ))

    def test_after_cutoff_next_day(self):                         # 11:00 UTC = 16:30 local
        self.assertEqual(fresh_slot(utc(2026, 12, 20, 11, 0), [], TZ), datetime(2026, 12, 21, 18, 0, tzinfo=TZ))

    def test_one_fresh_video_a_day(self):
        plan = [item("old", "2026-12-21T12:30:00Z", fresh=True)]   # 18:00 local on the 21st
        self.assertEqual(taken_fresh(plan, TZ), {datetime(2026, 12, 21).date()})
        self.assertEqual(fresh_slot(utc(2026, 12, 20, 11, 0), plan, TZ), datetime(2026, 12, 22, 18, 0, tzinfo=TZ))

    def test_late_manual_post_never_gets_a_past_slot(self):       # G1: base = max(yes, now)
        yes = datetime(2026, 12, 20, 15, 0, tzinfo=TZ)              # yes yesterday 15:00 (before the cutoff)
        now = datetime(2026, 12, 21, 20, 0, tzinfo=TZ)              # the IG post is done by hand today 20:00
        slot = fresh_slot(slot_base(yes, now), [], TZ)
        self.assertEqual(slot, datetime(2026, 12, 22, 18, 0, tzinfo=TZ))
        self.assertGreater(slot, now)
        self.assertEqual(slot_base(now, yes), now)

    def test_refuses_naive_times(self):
        with self.assertRaises(ValueError):
            fresh_slot(datetime(2026, 12, 20, 10, 0), [], TZ)
        with self.assertRaises(ValueError):
            taken_fresh([item("x", "2026-12-21T12:30:00", fresh=True)], TZ)


class DisplaceTest(unittest.TestCase):
    def plan(self):
        return [item("r1", "2026-12-21T12:30:00Z"),     # 18:00 local on the 21st -> moves
                item("r2", "2026-12-21T07:00:00Z"),     # 12:30 local -> stays
                item("r3", "2026-12-25T12:30:00Z")]     # last item, 18:00 on the 25th

    def test_slot_repost_moves_to_end_no_cascade(self):
        plan = self.plan()
        moved = displace(plan, datetime(2026, 12, 21, 18, 0, tzinfo=TZ), TZ)
        self.assertEqual(moved, [{"file": "r1", "from": "2026-12-21T12:30:00Z", "to": "2026-12-26T12:30:00Z"}])
        self.assertEqual(plan[1]["publishAt"], "2026-12-21T07:00:00Z")
        self.assertEqual(plan[2]["publishAt"], "2026-12-25T12:30:00Z")

    def test_nothing_to_move(self):
        self.assertEqual(displace(self.plan(), datetime(2026, 12, 22, 18, 0, tzinfo=TZ), TZ), [])

    def test_add_fresh_goes_first(self):
        plan = self.plan()
        add_fresh(plan, {"file": "new.mp4", "title": "New"}, datetime(2026, 12, 21, 18, 0, tzinfo=TZ), TZ)
        self.assertEqual((plan[0]["file"], plan[0]["fresh"], plan[0]["publishAt"]), ("new.mp4", True, "2026-12-21T12:30:00Z"))
        self.assertEqual(plan[1]["publishAt"], "2026-12-26T12:30:00Z")


    def test_add_fresh_is_idempotent_per_job(self):                       # F7: a re-run adds nothing
        plan = self.plan()
        slot = datetime(2026, 12, 21, 18, 0, tzinfo=TZ)
        self.assertEqual(len(add_fresh(plan, {"file": "new.mp4", "title": "New", "job": "j1"}, slot, TZ)), 1)
        before = [dict(p) for p in plan]
        self.assertEqual(add_fresh(plan, {"file": "new.mp4", "title": "New", "job": "j1"}, slot, TZ), [])
        self.assertEqual(plan, before)

    def test_uploaded_displaced_repost_gets_a_reschedule(self):           # F8
        moved = [{"file": "r1", "from": "2026-12-21T12:30:00Z", "to": "2026-12-26T12:30:00Z"},
                 {"file": "r9", "from": "2026-12-21T12:30:00Z", "to": "2026-12-27T12:30:00Z"}]
        got = reschedules(moved, {"r1": {"id": "VID1", "publishAt": "2026-12-21T12:30:00Z"}})
        self.assertEqual(got, [{"file": "r1", "video_id": "VID1", "to": "2026-12-26T12:30:00Z",
                                "cmd": "python -m tools.sos.yt_upload reschedule VID1 2026-12-26T12:30:00Z --yes"}])


class HubTest(unittest.TestCase):
    def test_add_item_shape(self):                                         # E26: --add shape is defined
        self.assertEqual(item_errors({"file": "a.mp4", "title": "A", "tags": ["x"], "is_ai_generated": False}), [])
        errs = item_errors({"file": "a.mp4", "publishAt": "2026-12-20T12:30:00Z", "colour": 1, "tags": "x"})
        self.assertEqual(len(errs), 4)                                     # no title, publishAt, unknown, tags type
        self.assertIn("100", item_errors({"file": "a", "title": "x" * 101})[0])

    def test_retry_reslots_only_when_under_an_hour(self):                  # E5: after uploadLimitExceeded
        plan = [item("new.mp4", "2026-12-20T12:30:00Z", fresh=True), item("r1", "2026-12-22T12:30:00Z")]
        self.assertIsNone(retry_slot(plan, "new.mp4", utc(2026, 12, 20, 10, 0), TZ))    # 2.5 h away: kept
        new = retry_slot(plan, "new.mp4", utc(2026, 12, 20, 12, 0), TZ)                # 30 min away: re-slot
        self.assertEqual(new, datetime(2026, 12, 21, 18, 0, tzinfo=TZ))
        self.assertEqual(plan[0]["publishAt"], "2026-12-21T12:30:00Z")
        with self.assertRaises(ValueError):
            retry_slot(plan, "nope.mp4", utc(2026, 12, 20, 12, 0), TZ)


if __name__ == "__main__":
    unittest.main()
