import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from tools.pipeline import job as J

REG = {
    "script": {"reads": ["topic"], "writes": ["script"], "model": "sonnet", "critic_model": "opus",
               "checks": "script", "max_rounds": 3, "gate": True},
    "voice": {"reads": ["script"], "writes": ["media"], "model": "human", "checks": "media", "max_rounds": 3},
    "render": {"reads": ["script"], "writes": ["video"], "model": "code", "checks": "render", "max_rounds": 2},
    "log": {"reads": ["?script"], "writes": ["log_id"], "model": "code", "max_rounds": 1},
    "results": {"reads": ["video"], "writes": ["metrics"], "model": "code", "max_rounds": 1,
                "wait_hours": 24, "wait_from": "published_at"},
    "send": {"reads": ["video"], "writes": ["sent"], "model": "code", "max_rounds": 1},
    "release": {"reads": ["video"], "writes": ["release"], "edits": ["post"], "model": "code", "max_rounds": 1,
                "gate": True},
}
WF = {"name": "t", "steps": ["script", "voice", "render", "log"]}
T0 = datetime(2026, 12, 20, 10, 0, tzinfo=timezone.utc)
OK = {"ok": True, "failures": []}
BAD = {"ok": False, "failures": ["script has 140 words (max 110)"]}


def crit(*passes, prev=None, top=None):
    return {"lines": [{"line": f"l{i}", "pass": p, "reason": "r"} for i, p in enumerate(passes)],
            "vs_previous": prev, "vs_top": top}


def fresh(wf=WF, seed=None, max_calls=8):
    return J.new_job(wf, seed or {"topic": "claude skills"}, "job1", max_calls=max_calls, now=T0)


def pass_script(j):
    J.record(j, REG, "script", {"script": "s"}, checks=OK, critic=crit(True, True))
    J.approve(j, REG, "script", by="chat", yes_text="yes looks good")


class StepsAndRecordGuard(unittest.TestCase):
    def test_steps_are_copied_into_the_job(self):
        wf = {"name": "t", "steps": ["script", "log"]}
        j = fresh(wf)
        wf["steps"].append("render")
        self.assertEqual(j["steps"], ["script", "log"])

    def test_record_only_when_next_action_runs_that_agent(self):
        j = fresh()
        with self.assertRaises(J.JobError):
            J.record(j, REG, "log", {"log_id": "x"})                       # not its step
        J.record(j, REG, "script", {"script": "s"}, checks=OK, critic=crit(True))
        with self.assertRaises(J.JobError):                                # waiting for approval
            J.record(j, REG, "script", {"script": "s2"}, checks=OK, critic=crit(True))

    def test_missing_writes_checks_or_critic(self):
        j = fresh()
        with self.assertRaises(J.JobError):
            J.record(j, REG, "script", {}, checks=OK, critic=crit(True))
        with self.assertRaises(J.JobError):
            J.record(j, REG, "script", {"script": "s"}, critic=crit(True))
        with self.assertRaises(J.JobError):
            J.record(j, REG, "script", {"script": "s"}, checks=OK)
        with self.assertRaises(J.JobError):
            J.record(j, REG, "script", {"script": "s"}, checks=OK, critic=crit(True, prev="meh"))


class CriticLoop(unittest.TestCase):
    def test_failed_checks_retry_with_failures_as_feedback(self):
        j = fresh()
        self.assertEqual(J.record(j, REG, "script", {"script": "v1"}, checks=BAD, critic=crit(True)), "retry")
        nxt = J.next_action(j, REG)
        self.assertEqual((nxt["status"], nxt["round"]), ("run", 2))
        self.assertIn("140 words", nxt["feedback"])
        self.assertEqual(nxt["previous"], {"script": "v1"})

    def test_failed_critic_line_is_feedback(self):
        j = fresh()
        J.record(j, REG, "script", {"script": "v1"}, checks=OK,
                 critic={"lines": [{"line": "hook", "pass": False, "reason": "too slow"}]})
        self.assertEqual(J.next_action(j, REG)["feedback"], "hook: too slow")

    def test_worse_than_top_winners_does_not_pass(self):
        j = fresh()
        self.assertEqual(J.record(j, REG, "script", {"script": "v1"}, checks=OK, critic=crit(True, top="worse")),
                         "retry")

    def test_pass_waits_at_gate_and_approve_stores_who_when_words(self):
        j = fresh()
        self.assertEqual(J.record(j, REG, "script", {"script": "v1"}, checks=OK, critic=crit(True)), "wait")
        self.assertEqual(J.next_action(j, REG)["for"], "approval")
        J.approve(j, REG, "script", by="chat", yes_text="yes", edits={"script": "v1 edited"}, now=T0)
        h = j["history"]["script"]
        self.assertEqual((h["approved_by"], h["approved_at"], h["yes_text"]), ("chat", "2026-12-20T10:00:00+00:00", "yes"))
        self.assertEqual(j["data"]["script"], "v1 edited")

    def test_approve_needs_words_and_known_approver(self):
        j = fresh()
        J.record(j, REG, "script", {"script": "v1"}, checks=OK, critic=crit(True))
        with self.assertRaises(J.JobError):
            J.approve(j, REG, "script", by="chat", yes_text="  ")
        with self.assertRaises(J.JobError):
            J.approve(j, REG, "script", by="robot", yes_text="yes")

    def test_three_failed_rounds_keep_best_and_wait_tie_goes_to_newer(self):
        j = fresh()
        J.record(j, REG, "script", {"script": "a"}, checks=OK, critic=crit(True, False))      # 5.0
        J.record(j, REG, "script", {"script": "b"}, checks=OK, critic=crit(False, True))      # 5.0 tie -> newer
        self.assertEqual(J.record(j, REG, "script", {"script": "c"}, checks=BAD, critic=crit(True)), "kept_best")
        self.assertEqual(j["data"]["script"], "b")
        self.assertEqual(j["history"]["script"]["result"], "kept_best")
        self.assertEqual(J.next_action(j, REG), {"status": "waiting", "agent": "script", "for": "approval",
                                                 "reason": "kept_best"})

    def test_tie_called_worse_keeps_older(self):
        j = fresh()
        J.record(j, REG, "script", {"script": "a"}, checks=OK, critic=crit(True, False))
        J.record(j, REG, "script", {"script": "b"}, checks=OK, critic=crit(False, True, prev="worse"))
        J.record(j, REG, "script", {"script": "c"}, checks=BAD, critic=crit(True))
        self.assertEqual(j["data"]["script"], "a")

    def test_kept_best_on_last_step_does_not_finish(self):
        wf = {"name": "t", "steps": ["render"]}
        j = fresh(wf, seed={"script": "s"})
        J.record(j, REG, "render", {"video": "v1.mp4"}, checks=BAD)
        self.assertEqual(J.record(j, REG, "render", {"video": "v2.mp4"}, checks=BAD), "kept_best")
        self.assertEqual(j["status"], "waiting")
        J.approve(j, REG, "render", by="chat", yes_text="ok use it")
        self.assertEqual(J.next_action(j, REG), {"status": "done"})

    def test_budget_stops_retries(self):
        j = fresh(max_calls=3)
        self.assertEqual(J.record(j, REG, "script", {"script": "a"}, checks=BAD, critic=crit(True)), "kept_best")
        self.assertTrue(j["history"]["script"]["budget_hit"])
        self.assertEqual(j["calls"], 2)

    def test_needs_yes_waits_even_without_gate(self):
        wf = {"name": "t", "steps": ["log"]}
        j = fresh(wf)
        self.assertEqual(J.record(j, REG, "log", {"log_id": "x", "needs_yes": True}), "wait")
        self.assertEqual(J.next_action(j, REG)["reason"], "needs_yes")


class HumanAgents(unittest.TestCase):
    def test_human_waits_and_can_be_recorded(self):
        j = fresh()
        pass_script(j)
        nxt = J.next_action(j, REG)
        self.assertEqual((nxt["status"], nxt["for"], nxt["agent"]), ("waiting", "human", "voice"))
        self.assertEqual(J.record(j, REG, "voice", {"media": {"path": "v.wav"}}, checks=OK), "pass")
        self.assertEqual(J.next_action(j, REG)["agent"], "render")

    def test_human_bad_file_asks_again(self):
        j = fresh()
        pass_script(j)
        bad = {"ok": False, "failures": ["audio 32 kbps: send the original file"]}
        self.assertEqual(J.record(j, REG, "voice", {"media": {"path": "chat.ogg"}}, checks=bad), "retry")
        nxt = J.next_action(j, REG)
        self.assertEqual((nxt["for"], nxt["round"]), ("human", 2))
        self.assertIn("original", nxt["feedback"])


class Reject(unittest.TestCase):
    def test_plain_reject_only_for_current_agent(self):
        j = fresh()
        pass_script(j)
        with self.assertRaises(J.JobError):
            J.reject(j, REG, "script", "shorter")

    def test_rewind_clears_later_agents_and_their_writes(self):
        j = fresh()
        pass_script(j)
        J.record(j, REG, "voice", {"media": {"path": "v.wav"}}, checks=OK)
        J.reject(j, REG, "render", "the hook is wrong", to="script")
        self.assertEqual((j["step"], j["status"]), (0, "running"))
        self.assertNotIn("script", j["data"])
        self.assertNotIn("media", j["data"])
        self.assertEqual(j["data"]["topic"], "claude skills")
        self.assertEqual(len(j["history"]["voice"]["rejected"]), 1)
        nxt = J.next_action(j, REG)
        self.assertEqual((nxt["agent"], nxt["round"], nxt["feedback"]), ("script", 1, "the hook is wrong"))

    def test_reject_after_critic_pass_counts_as_overrule(self):
        j = fresh()
        J.record(j, REG, "script", {"script": "s"}, checks=OK, critic=crit(True))
        J.reject(j, REG, "script", "not my voice")
        self.assertEqual((j["history"]["script"]["rejects"], j["history"]["script"]["overruled"]), (1, 1))

    def test_cannot_rewind_forward(self):
        j = fresh()
        with self.assertRaises(J.JobError):
            J.reject(j, REG, "script", "x", to="render")


class FailCancelRewind(unittest.TestCase):
    def test_fail_and_cancel(self):
        j = fresh()
        J.fail(j, "render broke twice")
        self.assertEqual(J.next_action(j, REG), {"status": "failed", "reason": "render broke twice"})
        j2 = fresh()
        J.cancel(j2)
        self.assertEqual(J.next_action(j2, REG)["status"], "cancelled")

    def test_done_job_cannot_be_rejected(self):
        j = fresh({"name": "t", "steps": ["log"]})
        J.record(j, REG, "log", {"log_id": "x"})
        with self.assertRaises(J.JobError):
            J.reject(j, REG, "log", "again", to="log")


class Review2(unittest.TestCase):
    def test_failed_checks_need_no_critic_and_cost_only_the_maker(self):          # E1
        j = fresh()
        self.assertEqual(J.record(j, REG, "script", {"script": "v1"}, checks=BAD, critic=None), "retry")
        self.assertEqual(j["calls"], 1)
        with self.assertRaises(J.JobError):                                          # checks ok -> critic needed
            J.record(j, REG, "script", {"script": "v2"}, checks=OK, critic=None)

    def test_retry_keeps_room_for_later_llm_steps(self):                             # E6
        reg = {**REG, "cover": {"reads": ["script"], "writes": ["cover"], "model": "sonnet",
                                "critic_model": "opus", "checks": "cover", "max_rounds": 3}}
        j = fresh({"name": "t", "steps": ["script", "cover"]}, max_calls=5)
        # 2 used + 2 for a retry + 2 still needed by cover = 6 > 5 -> no retry
        self.assertEqual(J.record(j, reg, "script", {"script": "a"}, checks=OK, critic=crit(False)), "kept_best")
        self.assertTrue(j["history"]["script"]["budget_hit"])

    def test_owner_reject_raises_the_budget_by_its_cost(self):                        # E6
        j = fresh()
        pass_script(j)
        before = j["max_calls"]
        J.reject(j, REG, "voice", "redo from the script", to="script")
        self.assertEqual(j["max_calls"], before + 2)                                  # script maker + critic

    def test_approve_edits_only_own_writes_edits_and_hook_index(self):               # E12, E14
        j = fresh()
        J.record(j, REG, "script", {"script": "s"}, checks=OK, critic=crit(True))
        with self.assertRaises(J.JobError):
            J.approve(j, REG, "script", by="chat", yes_text="yes", edits={"sent": []})
        J.approve(j, REG, "script", by="chat", yes_text="yes", edits={"script": "s2", "hook_index": 1})
        self.assertEqual((j["data"]["script"], j["data"]["hook_index"]), ("s2", 1))
        self.assertIn("post", J.editable(REG["release"]))

    def test_no_rewind_to_before_send_once_posted(self):                             # E12
        j = fresh({"name": "t", "steps": ["render", "send", "log"]}, seed={"script": "s"})
        J.record(j, REG, "render", {"video": "v.mp4"}, checks=OK)
        j["data"]["sent"] = [{"target": "instagram.reel", "status": "posted"}]
        J.record(j, REG, "send", {"sent": j["data"]["sent"]})
        with self.assertRaises(J.JobError):
            J.reject(j, REG, "log", "redo", to="render")

    def test_set_data_refuses_pipeline_keys(self):                                   # E13
        j = fresh()
        J.set_data(j, REG, {"scriptId": "abc"})
        self.assertEqual(j["data"]["scriptId"], "abc")
        for bad in ({"script": "x"}, {"sent": []}, {"topic": "y"}):
            with self.assertRaises(J.JobError):
                J.set_data(j, REG, bad)

    def test_save_retries_a_briefly_locked_file(self):                               # E11
        from unittest import mock
        real, calls = J.os.replace, []

        def flaky(a, b):
            calls.append(1)
            if len(calls) < 3:
                raise PermissionError("in use")
            return real(a, b)
        with tempfile.TemporaryDirectory() as d, mock.patch.object(J.os, "replace", flaky):
            J.save(fresh(), Path(d) / "job.json")
            self.assertEqual(len(calls), 3)
            self.assertTrue((Path(d) / "job.json").exists())


class Timer(unittest.TestCase):
    WF = {"name": "r", "steps": ["results"]}

    def test_sleeps_24h_after_publish(self):
        j = fresh(self.WF, seed={"video": "v", "published_at": "2026-12-20T10:00:00+00:00"})
        nxt = J.next_action(j, REG, now=datetime(2026, 12, 21, 9, 0, tzinfo=timezone.utc))
        self.assertEqual(nxt, {"status": "sleeping", "agent": "results", "until": "2026-12-21T10:00:00+00:00"})
        self.assertEqual(J.next_action(j, REG, now=datetime(2026, 12, 21, 10, 1, tzinfo=timezone.utc))["status"], "run")

    def test_naive_time_is_utc(self):
        j = fresh(self.WF, seed={"video": "v", "published_at": "2026-12-20T10:00:00"})
        self.assertEqual(J.next_action(j, REG, now=T0)["until"], "2026-12-21T10:00:00+00:00")

    def test_none_or_missing_waits_for_data_never_skips(self):
        for seed in ({"video": "v", "published_at": None}, {"video": "v"}):
            j = fresh(self.WF, seed=seed)
            self.assertEqual(J.next_action(j, REG), {"status": "waiting", "agent": "results", "for": "data",
                                                     "key": "published_at"})


class Files(unittest.TestCase):
    def test_atomic_save_and_bom_load(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "j" / "job.json"
            J.save(fresh(), p)
            p.write_text("\ufeff" + p.read_text(encoding="utf-8"), encoding="utf-8")
            self.assertEqual(J.load(p)["id"], "job1")
            self.assertFalse((Path(d) / "j" / "job.json.tmp").exists())

    def test_bad_json_is_a_job_error(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "job.json"
            p.write_text("{", encoding="utf-8")
            with self.assertRaises(J.JobError):
                J.load(p)

    def test_lock_blocks_a_second_writer(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "job.json"
            with J.locked(p):
                with self.assertRaises(J.JobError):
                    with J.locked(p):
                        pass
            with J.locked(p):
                pass

    def test_where_line(self):
        j = fresh()
        self.assertEqual(J.where_line(j, REG), "job1 (t): step 1/4, running script (round 1)")
        J.record(j, REG, "script", {"script": "s"}, checks=OK, critic=crit(True))
        self.assertEqual(J.where_line(j, REG), "job1 (t): step 1/4, waiting for your yes on script")


if __name__ == "__main__":
    unittest.main()
