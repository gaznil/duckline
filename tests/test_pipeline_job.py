import json
import os
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from tools.pipeline import job as J
from tools.pipeline.health import agent_health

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
        j = fresh({"name": "t", "steps": ["script"]})       # a maker step: failed media or code cannot be approved
        J.record(j, REG, "script", {"script": "a"}, checks=BAD)
        J.record(j, REG, "script", {"script": "b"}, checks=BAD)
        self.assertEqual(J.record(j, REG, "script", {"script": "c"}, checks=BAD), "kept_best")
        self.assertEqual(j["status"], "waiting")
        J.approve(j, REG, "script", by="chat", yes_text="ok use it")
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
            p = Path(d) / "job1" / "job.json"           # the folder is the job id
            J.save(fresh(), p)
            p.write_text("\ufeff" + p.read_text(encoding="utf-8"), encoding="utf-8")
            self.assertEqual(J.load(p)["id"], "job1")
            self.assertFalse((Path(d) / "job1" / "job.json.tmp").exists())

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


def state(j):
    return json.dumps(j, sort_keys=True)


def done_job():
    j = fresh({"name": "t", "steps": ["log"]})
    J.record(j, REG, "log", {"log_id": "x"})
    return j


class TerminalStatesStayTerminal(unittest.TestCase):
    def at_gate(self, stop):
        j = fresh()
        J.record(j, REG, "script", {"script": "s"}, checks=OK, critic=crit(True))
        stop(j)
        return j

    def test_cancelled_or_failed_job_refuses_every_change(self):
        calls = {
            "approve": lambda j: J.approve(j, REG, "script", by="chat", yes_text="yes"),
            "reject": lambda j: J.reject(j, REG, "script", "again"),
            "rewind": lambda j: J.reject(j, REG, "script", "again", to="script"),
            "record": lambda j: J.record(j, REG, "script", {"script": "s2"}, checks=OK, critic=crit(True)),
            "set_data": lambda j: J.set_data(j, REG, {"scriptId": "abc"}),
            "cancel": J.cancel,
            "fail": lambda j: J.fail(j, "other"),
        }
        for how, stop in (("cancelled", J.cancel), ("failed", lambda j: J.fail(j, "broke"))):
            for name, call in calls.items():
                with self.subTest(how=how, call=name):
                    j = self.at_gate(stop)
                    before = state(j)
                    with self.assertRaisesRegex(J.JobError, how):
                        call(j)
                    self.assertEqual(state(j), before)
                    self.assertEqual(J.next_action(j, REG)["status"], how)

    def test_done_job_cannot_be_cancelled_or_failed_then_revived(self):
        for name, call in (("cancel", J.cancel), ("fail", lambda j: J.fail(j, "x"))):
            with self.subTest(name):
                j = done_job()
                with self.assertRaisesRegex(J.JobError, "done"):
                    call(j)
                self.assertEqual(j["status"], "done")
                with self.assertRaises(J.JobError):
                    J.reject(j, REG, "log", "again", to="log")

    def test_advance_never_revives_a_terminal_job(self):
        j = fresh()
        J.cancel(j)
        with self.assertRaises(J.JobError):
            J._advance(j)
        self.assertEqual((j["status"], j["step"]), ("cancelled", 0))


class RewindKeepsTheSendLedger(unittest.TestCase):
    STEPS = {"name": "t", "steps": ["render", "send", "log"]}

    def at_send(self, ledger):
        j = fresh(self.STEPS, seed={"script": "s"})
        J.record(j, REG, "render", {"video": "v.mp4"}, checks=OK)
        j["data"]["sent"] = ledger
        return j

    def test_any_status_but_failed_blocks_the_rewind_after_send(self):
        for status in ("posted", "handed_off", "queued", "sending", "something_new", None):
            with self.subTest(status=status):
                ledger = [{"target": "youtube.hub", "status": "failed"}, {"target": "instagram.reel", "status": status}]
                j = self.at_send(ledger)
                J.record(j, REG, "send", {"sent": ledger})
                before = state(j)
                with self.assertRaisesRegex(J.JobError, "instagram.reel"):
                    J.reject(j, REG, "log", "redo", to="render")
                self.assertEqual(state(j), before)

    def test_ledger_written_before_send_is_recorded_blocks_the_rewind(self):
        for status in ("posted", "handed_off", "queued", "sending"):
            for to in ("render", "send"):
                with self.subTest(status=status, to=to):
                    j = self.at_send([{"target": "instagram.reel", "status": status}])
                    with self.assertRaises(J.JobError):
                        J.reject(j, REG, "send", "redo", to=to)
                    self.assertEqual(j["data"]["sent"][0]["status"], status)

    def test_all_failed_ledger_allows_the_rewind(self):
        ledger = [{"target": "instagram.reel", "status": "failed"}]
        j = self.at_send(ledger)
        J.record(j, REG, "send", {"sent": ledger})
        J.reject(j, REG, "log", "redo", to="render")
        self.assertEqual(j["step"], 0)


class CallCap(unittest.TestCase):
    REG = {**REG, "cover": {"reads": ["script"], "writes": ["cover"], "model": "sonnet", "critic_model": "opus",
                            "max_rounds": 2}}
    WF = {"name": "big-reel", "steps": ["script", "cover"]}

    def test_new_job_over_the_cap_is_refused_and_named(self):
        with self.assertRaises(J.JobError) as e:
            J.new_job(self.WF, {"topic": "t"}, "j1", max_calls=3, registry=self.REG)
        for part in ("big-reel", "4", "3"):
            self.assertIn(part, str(e.exception))
        self.assertEqual(J.new_job(self.WF, {"topic": "t"}, "j1", max_calls=4, registry=self.REG)["max_calls"], 4)

    def test_llm_round_over_the_cap_is_refused_before_it_runs(self):
        j = fresh(max_calls=1)                                   # a job created without the registry check
        with self.assertRaisesRegex(J.JobError, "cap"):
            J.next_action(j, REG)
        with self.assertRaisesRegex(J.JobError, "cap"):
            J.record(j, REG, "script", {"script": "s"}, checks=OK, critic=crit(True))
        self.assertEqual((j["calls"], j["history"]), (0, {}))
        self.assertIn("cap", J.where_line(j, REG))

    def test_code_steps_run_with_the_cap_used_up(self):
        j = fresh({"name": "t", "steps": ["log"]}, max_calls=0)
        self.assertEqual(J.next_action(j, REG)["status"], "run")

    def test_owner_reject_still_raises_the_budget(self):
        j = fresh(max_calls=2)
        J.record(j, REG, "script", {"script": "s"}, checks=OK, critic=crit(True))
        J.reject(j, REG, "script", "again")
        self.assertEqual((j["max_calls"], J.next_action(j, REG)["status"]), (4, "run"))


class StrictVerdicts(unittest.TestCase):
    def refused(self, checks=OK, critic=None, agent_reg=REG):
        j = fresh()
        with self.assertRaises(J.JobError):
            J.record(j, agent_reg, "script", {"script": "s"}, checks=checks,
                     critic=crit(True) if critic is None else critic)
        self.assertEqual((j["history"], j["calls"]), ({}, 0))

    def test_string_booleans_are_refused(self):
        self.refused(critic={"lines": [{"line": "hook", "pass": "false"}]})
        self.refused(critic={"lines": [{"line": "hook", "pass": 1}]})
        self.refused(checks={"ok": "false", "failures": []})

    def test_bad_shapes_raise_job_error(self):
        for checks in ({}, {"failures": []}, [], "ok", {"ok": False, "failures": "bad"},
                       {"ok": False, "failures": [1]}):
            with self.subTest(checks=checks):
                self.refused(checks=checks)
        for critic in ({}, [], "PASS", {"lines": []}, {"lines": "PASS"}, {"lines": ["PASS"]},
                       {"lines": [{"line": "hook"}]}):
            with self.subTest(critic=critic):
                self.refused(critic=critic)

    def test_empty_checks_refused_even_when_the_card_lists_none(self):
        j = fresh({"name": "t", "steps": ["log"]})
        with self.assertRaises(J.JobError):
            J.record(j, REG, "log", {"log_id": "x"}, checks={})
        self.assertEqual(J.record(j, REG, "log", {"log_id": "x"}), "done")


class Budget(unittest.TestCase):
    def test_reject_adds_nothing_for_a_step_with_no_rounds(self):
        j = fresh()
        J.record(j, REG, "script", {"script": "s"}, checks=OK, critic=crit(True))
        J.reject(j, REG, "script", "again")
        self.assertEqual(j["max_calls"], 10)
        J.reject(j, REG, "script", "and shorter")                # nothing has run since
        self.assertEqual(j["max_calls"], 10)


class OwnerNotes(unittest.TestCase):
    def rejected(self):
        j = fresh()
        J.record(j, REG, "script", {"script": "s"}, checks=OK, critic=crit(True))
        J.reject(j, REG, "script", "not my voice")
        return j

    def test_notes_stay_after_the_next_failed_rounds(self):
        j = self.rejected()
        for _ in range(2):
            J.record(j, REG, "script", {"script": "v"}, checks=BAD)
            feedback = J.next_action(j, REG)["feedback"]
            self.assertIn("not my voice", feedback)
            self.assertIn("140 words", feedback)

    def test_notes_go_once_the_step_passes(self):
        j = self.rejected()
        J.record(j, REG, "script", {"script": "v"}, checks=OK, critic=crit(True))
        self.assertNotIn("feedback", j["history"]["script"])

    def test_new_notes_replace_old_ones(self):
        j = self.rejected()
        J.reject(j, REG, "script", "shorter")
        self.assertEqual(J.next_action(j, REG)["feedback"], "shorter")


class JobIds(unittest.TestCase):
    BAD_IDS = ["", ".", "..", ".hidden", "a..b", "../x", "a/b", "a\\b", "a b", "a:b", "caf\u00e9", "a\n", None, 7]

    def test_ids_windows_would_rewrite_are_refused(self):
        for bad in ("job.", "a..", "con", "PRN", "Aux.txt", "nul.json", "COM1", "com9.x", "LPT1", "lpt9.tar.gz"):
            with self.assertRaises(J.JobError, msg=bad):
                J.check_id(bad)
        for good in ("console", "com0", "com10", "nul-1", "a.con", "lpt", "20261224-con-abc123"):
            self.assertEqual(J.check_id(good), good)

    def test_new_job_refuses_bad_ids(self):
        for bad in self.BAD_IDS:
            with self.subTest(bad=bad):
                with self.assertRaises(J.JobError):
                    J.new_job(WF, {"topic": "t"}, bad)
        for good in ("job1", "20261220-daily-reel-a1b2c3", "A_b.c-1"):
            self.assertEqual(J.new_job(WF, {"topic": "t"}, good)["id"], good)
            self.assertEqual(J.check_id(good), good)

    def test_load_refuses_a_bad_stored_id(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "job.json"
            for text in ('{"id": "../x"}', '{}', '[]'):
                with self.subTest(text=text):
                    p.write_text(text, encoding="utf-8")
                    with self.assertRaises(J.JobError):
                        J.load(p)


class Lock(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "job.json"
        self.lock = self.path.with_suffix(".lock")

    def take(self):
        cm = J.locked(self.path)
        cm.__enter__()
        return cm

    def make_stale(self):
        old = time.time() - J.LOCK_STALE_S - 5
        os.utime(self.lock, (old, old))

    def assert_held(self):
        with self.assertRaisesRegex(J.JobError, "busy"):
            self.take()

    def test_old_holder_does_not_delete_the_new_owners_lock(self):
        a = self.take()
        self.make_stale()
        b = self.take()
        a.__exit__(None, None, None)
        self.assertTrue(self.lock.exists())
        self.assert_held()
        b.__exit__(None, None, None)
        self.assertFalse(self.lock.exists())

    def test_only_one_of_two_contenders_takes_a_stale_lock(self):
        dead = self.take()
        self.make_stale()
        real_stat, winners, losers = Path.stat, [], []

        def contend():
            try:
                winners.append(self.take())
            except J.JobError:
                losers.append(1)

        def stat_then_rival(p, *a, **kw):
            result = real_stat(p, *a, **kw)
            if p == self.lock and not winners and not losers and time.time() - result.st_mtime > J.LOCK_STALE_S:
                losers.append(0)                                  # inject once
                contend()                                         # a rival runs between our check and our takeover
            return result

        with mock.patch.object(Path, "stat", stat_then_rival), mock.patch.object(J, "LOCK_WAIT_S", 0.1, create=True):
            contend()
        self.assertEqual(len(winners), 1, "the stale lock was taken over twice or not at all")
        winners[0].__exit__(None, None, None)
        self.assertFalse(self.lock.exists())

    def test_windows_permission_error_on_create_is_retried(self):
        real, calls = os.open, []

        def flaky(p, *a, **kw):
            if str(p) == str(self.lock) and not calls:
                calls.append(1)
                raise PermissionError("delete pending")
            return real(p, *a, **kw)

        with mock.patch.object(J.os, "open", flaky):
            with J.locked(self.path):
                self.assertTrue(self.lock.exists())
        self.assertEqual(calls, [1])

    def test_lock_vanishing_before_stat_is_retried(self):
        self.lock.write_text("another command")
        real_stat, calls = Path.stat, []

        def released_just_now(p, *a, **kw):
            if p == self.lock and not calls:
                calls.append(1)
                os.unlink(p)
                raise FileNotFoundError(str(p))
            return real_stat(p, *a, **kw)

        with mock.patch.object(Path, "exists", lambda p: False), mock.patch.object(Path, "stat", released_just_now):
            with J.locked(self.path):
                self.assertTrue(os.path.exists(self.lock))
        self.assertEqual(calls, [1])

    def test_a_lock_that_can_never_be_created_is_a_job_error(self):
        real = os.open

        def denied(p, *a, **kw):
            if str(p) == str(self.lock):
                raise PermissionError("denied")
            return real(p, *a, **kw)

        with mock.patch.object(J.os, "open", denied), mock.patch.object(J, "LOCK_WAIT_S", 0.1, create=True):
            with self.assertRaises(J.JobError):
                with J.locked(self.path):
                    pass

    def test_two_processes_never_lose_an_update(self):
        counter = self.path.with_name("count.txt")
        counter.write_text("0")
        self.lock.write_text("a dead command")
        self.make_stale()
        child = textwrap.dedent("""
            import sys, time
            from pathlib import Path
            from tools.pipeline import job as J
            path, counter = Path(sys.argv[1]), Path(sys.argv[2])
            end = time.monotonic() + 30
            for _ in range(25):
                while True:
                    try:
                        with J.locked(path):
                            n = int(counter.read_text())
                            time.sleep(0.002)
                            counter.write_text(str(n + 1))
                        break
                    except J.JobError:
                        assert time.monotonic() < end, "starved"
                        time.sleep(0.001)
            """)
        root = Path(__file__).resolve().parent.parent
        procs = [subprocess.Popen([sys.executable, "-c", child, str(self.path), str(counter)], cwd=root,
                                  stderr=subprocess.PIPE, text=True) for _ in range(2)]
        for p in procs:
            err = p.communicate(timeout=60)[1]
            self.assertEqual(p.returncode, 0, err)
        self.assertEqual(counter.read_text(), "50")
        self.assertFalse(self.lock.exists())


STYLE_REG = dict(REG,
                 storyboard={"reads": ["script"], "writes": ["storyboard"], "model": "sonnet",
                             "critic_model": "opus", "max_rounds": 3, "gate": True},
                 cover={"reads": ["video"], "writes": ["cover"], "model": "code", "max_rounds": 1})
STYLE_WF = {"name": "v", "steps": ["script", "voice", "storyboard", "render", "cover", "release", "send"]}


class SwitchStyle(unittest.TestCase):
    """Task 2.5: switch_preset."""

    def job(self, upto="storyboard"):
        j = fresh(STYLE_WF, {"topic": "t", "preset": "calm", "camera": "faceless"}, max_calls=20)
        outputs = {"script": {"script": "s"}, "voice": {"media": "m"}, "storyboard": {"storyboard": "sb"},
                   "render": {"video": "v"}, "cover": {"cover": "c"}, "release": {"release": "r"},
                   "send": {"sent": []}}
        for agent in STYLE_WF["steps"]:
            if agent == upto:
                break
            card = STYLE_REG[agent]
            J.record(j, STYLE_REG, agent, outputs[agent], checks=OK if card.get("checks") else None,
                     critic=crit(True) if card.get("critic_model") else None)
            if card.get("gate"):
                J.approve(j, STYLE_REG, agent, by="chat", yes_text="yes")
        return j

    def refused(self, j, words, name="bold", camera=None):
        before = json.dumps(j, sort_keys=True)
        with self.assertRaisesRegex(J.JobError, words):
            J.switch_preset(j, STYLE_REG, name, camera=camera)
        self.assertEqual(json.dumps(j, sort_keys=True), before)

    def test_before_the_stills_only_the_style_changes(self):
        j = self.job(upto="voice")
        J.switch_preset(j, STYLE_REG, "bold", camera="facecam")
        self.assertEqual((j["data"]["preset"], j["data"]["camera"], j["data"]["style_why"]),
                         ("bold", "facecam", "asked"))
        self.assertEqual((j["step"], j["max_calls"], j.get("rewinds", 0)), (1, 20, 0))
        self.assertTrue(j["history"]["script"]["approved"])

    def test_at_the_release_gate_it_rewinds_like_an_owner_reject(self):
        j = self.job(upto="release")
        J.record(j, STYLE_REG, "release", {"release": "r"})
        calls, cap = j["calls"], j["max_calls"]
        J.switch_preset(j, STYLE_REG, "bold")
        self.assertEqual((J.current_agent(j), j["status"], j["rewinds"]), ("storyboard", "running", 1))
        self.assertEqual((j["calls"], j["max_calls"]), (calls, cap + 2))       # storyboard maker + critic
        self.assertEqual(sorted(j["data"]), ["camera", "media", "preset", "script", "style_why", "topic"])
        for agent in ("storyboard", "render", "cover", "release"):
            self.assertEqual(j["history"][agent]["rounds"], [])
            self.assertNotIn("approved", j["history"][agent])
        self.assertEqual(J.next_action(j, STYLE_REG)["feedback"],
                         "edit style switched from calm to bold: plan new stills in the new style")

    def test_the_camera_alone_is_a_switch(self):
        j = self.job(upto="render")
        J.switch_preset(j, STYLE_REG, "calm", camera="facecam")
        self.assertEqual((j["data"]["camera"], J.current_agent(j)), ("facecam", "storyboard"))
        self.assertEqual(J.next_action(j, STYLE_REG)["feedback"],
                         "camera switched from faceless to facecam: plan new stills for the new camera")

    def test_the_same_style_and_camera_is_refused(self):
        for camera in (None, "faceless"):
            self.refused(self.job(), "already", name="calm", camera=camera)

    def test_a_workflow_without_stills_is_refused(self):
        self.refused(fresh(), "this workflow makes no video")

    def test_finished_jobs_are_refused(self):
        for status in J.TERMINAL:
            j = self.job()
            j["status"] = status
            self.refused(j, f"is {status}")

    def test_anything_sent_refuses_the_switch(self):
        for status in ("sending", "handed_off", "queued", "posted"):
            j = self.job(upto="send")
            j["data"]["sent"] = [{"target": "instagram.reel", "status": status}]
            self.refused(j, "already sent")
        j["data"]["sent"] = [{"target": "instagram.reel", "status": "failed"}]
        J.switch_preset(j, STYLE_REG, "bold")

    def test_a_switch_is_not_an_owner_reject_in_the_health_numbers(self):
        j = self.job(upto="release")
        J.reject(j, STYLE_REG, "storyboard", "other shots", to="storyboard")      # a real one still counts
        J.record(j, STYLE_REG, "storyboard", {"storyboard": "sb2"}, critic=crit(True))
        J.switch_preset(j, STYLE_REG, "bold")
        h = j["history"]["storyboard"]
        self.assertEqual((h["rejects"], h["overruled"]), (1, 1))
        self.assertEqual((h["rounds"], len(h["rejected"]), j["rewinds"]), ([], 2, 2))

    def test_health_keeps_runs_that_a_reject_dropped(self):                    # fix 10
        j = self.job(upto="storyboard")
        for _ in range(3):
            J.record(j, STYLE_REG, "storyboard", {"storyboard": "sb"}, critic=crit(False))
        self.assertEqual(j["history"]["storyboard"]["result"], "kept_best")
        J.reject(j, STYLE_REG, "storyboard", "no")
        J.record(j, STYLE_REG, "storyboard", {"storyboard": "sb2"}, critic=crit(True))
        row = next(r for r in agent_health([j]) if r["agent"] == "storyboard")
        self.assertEqual((row["runs"], row["keptBest"]), (2, 1))

    def test_rounds_dropped_by_a_switch_are_runs_but_not_overrule_chances(self):   # fixes 10, 11
        j = self.job(upto="release")
        J.switch_preset(j, STYLE_REG, "bold")
        J.record(j, STYLE_REG, "storyboard", {"storyboard": "sb2"}, critic=crit(True))
        J.reject(j, STYLE_REG, "storyboard", "other shots")
        row = next(r for r in agent_health([j]) if r["agent"] == "storyboard")
        self.assertEqual((row["runs"], row["rejects"], row["overruleRate"]), (2, 1, 1.0))
        self.assertIn("critic-passed rounds", agent_health.__doc__)

    def test_the_new_style_survives_save_and_load(self):
        j = self.job(upto="render")
        J.switch_preset(j, STYLE_REG, "bold")
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "job1" / "job.json"
            J.save(j, path)
            self.assertEqual(J.load(path)["data"]["preset"], "bold")


if __name__ == "__main__":
    unittest.main()
