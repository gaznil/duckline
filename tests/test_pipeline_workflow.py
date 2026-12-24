import json
import tempfile
import unittest
from pathlib import Path

from tools.pipeline import workflow

REG = {
    "script": {"reads": ["topic", "?voice"], "writes": ["hooks", "script"], "model": "sonnet", "critic_model": "opus"},
    "align": {"reads": ["media", "script"], "writes": ["words"], "model": "code"},
    "results": {"reads": ["post"], "writes": ["metrics"], "model": "code", "wait_hours": 24, "wait_from": "published_at"},
}


class ValidateTest(unittest.TestCase):
    def test_valid_chain_with_seed(self):
        wf = {"name": "t", "steps": ["script", "align"]}
        self.assertEqual(workflow.validate(wf, REG, seed_keys=["topic", "media"]), [])

    def test_missing_input_names_step_agent_and_key(self):
        errs = workflow.validate({"name": "t", "steps": ["script", "align"]}, REG, seed_keys=["topic"])
        self.assertEqual(len(errs), 1)
        self.assertIn("step 2 (align) needs 'media'", errs[0])

    def test_unknown_agent(self):
        self.assertIn("unknown agent 'nope'", workflow.validate({"steps": ["nope"]}, REG)[0])

    def test_same_agent_twice_is_an_error(self):
        errs = workflow.validate({"steps": ["script", "script"]}, REG, seed_keys=["topic"])
        self.assertIn("already in this workflow", errs[0])

    def test_optional_reads_never_required(self):
        self.assertEqual(workflow.required(REG["script"]), ["topic"])
        self.assertEqual(workflow.optional(REG["script"]), ["voice"])

    def test_wait_from_must_be_available(self):
        errs = workflow.validate({"steps": ["results"]}, REG, seed_keys=["post"])
        self.assertIn("waits on 'published_at'", errs[0])

    def test_calls(self):
        self.assertEqual(workflow.calls_per_round(REG["script"]), 2)
        self.assertEqual(workflow.calls_per_round(REG["align"]), 0)
        self.assertEqual(workflow.first_pass_calls({"steps": ["script", "align"]}, REG), 2)
        self.assertEqual(workflow.maker_calls(REG["script"]), 1)

    def test_bom_json_loads(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "w.json"
            p.write_text("\ufeff" + json.dumps({"steps": ["script"]}), encoding="utf-8")
            self.assertEqual(workflow.load_workflow(p)["name"], "w")


if __name__ == "__main__":
    unittest.main()
