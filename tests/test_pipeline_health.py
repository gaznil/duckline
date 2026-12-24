import unittest

from tools.pipeline.health import agent_health, job_costs, log_line, top_winners


def job(hist, data=None, calls=4):
    return {"id": "j", "workflow": "w", "calls": calls, "max_calls": 8,
            "data": data or {"topic": "t", "winner": 2}, "history": hist}


class HealthTest(unittest.TestCase):
    def test_worst_agent_first_and_overrule_rate(self):
        hist = {"script": {"rounds": [{"score": 5, "critic": {}, "passed": False, "tokens": 900},
                                      {"score": 5, "critic": {}, "passed": False, "tokens": 800}],
                           "result": "kept_best"},
                "cover": {"rounds": [{"score": 10, "critic": {}, "passed": True}], "result": "pass",
                          "rejected": [{"score": 10, "critic": {}, "passed": True}], "rejects": 1, "overruled": 1}}
        rows = agent_health([job(hist)])
        self.assertEqual(rows[0]["agent"], "script")
        cover = next(r for r in rows if r["agent"] == "cover")
        self.assertEqual((cover["rejects"], cover["overruleRate"]), (1, 0.5))
        self.assertEqual(job_costs([job(hist)])[0]["tokens"], 1700)

    def test_log_line_carries_results_and_string_winner(self):
        line = log_line(job({}, {"topic": "t", "winner": 2, "metrics": {"reach": 10}, "verdict": {"score": 1.4},
                                 "lessons": [{"where": "x", "line": "y"}], "script": "s"}), "2026-12-21T10:00:00+00:00")
        self.assertEqual((line["winner"], line["metrics"], line["outputs"]["script"]), ("2", {"reach": 10}, "s"))

    def test_top_winners(self):
        lines = [{"job": f"j{i}", "account": "a", "verdict": {"score": s}, "outputs": {"script": f"s{i}"}}
                 for i, s in enumerate([1.0, 3.0, None, 2.0, 0.5])]
        lines[2]["verdict"] = None
        self.assertEqual([g["job"] for g in top_winners(lines, "script", account="a")], ["j1"])   # vs_top = the best
        got = top_winners(lines, "script", account="a", n=3)
        self.assertEqual([g["job"] for g in got], ["j1", "j3", "j0"])
        self.assertEqual(top_winners(lines, "cover"), [])

    def test_demo_jobs_never_count(self):
        hist = {"script": {"rounds": [{"score": 10, "critic": {}, "passed": True, "tokens": 5}], "result": "pass"}}
        demo = {**job(hist), "workflow": "demo"}
        self.assertEqual((agent_health([demo]), job_costs([demo])), ([], []))
        self.assertEqual(agent_health([job(hist), demo])[0]["runs"], 1)
        line = log_line(demo, "2026-12-21T10:00:00+00:00")                 # still logged
        self.assertEqual(line["workflow"], "demo")
        won = {**line, "verdict": {"score": 9.0}, "outputs": {"script": "s"}}
        self.assertEqual(top_winners([won], "script"), [])

    def test_equal_scores_give_the_newest(self):
        lines = [{"job": name, "loggedAt": at, "verdict": {"score": 2.0}, "outputs": {"script": name}}
                 for name, at in (("old", "2026-12-01T10:00:00+00:00"), ("new", "2026-12-21T10:00:00+00:00"),
                                  ("mid", "2026-12-11T10:00:00+00:00"))]
        for order in (lines, lines[::-1]):
            self.assertEqual([g["job"] for g in top_winners(order, "script", n=3)], ["new", "mid", "old"])


if __name__ == "__main__":
    unittest.main()
