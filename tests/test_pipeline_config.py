import json
import os
import re
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

from tools.pipeline import config as C

ROOT = Path(__file__).resolve().parent.parent


class ConfigTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        os.environ.pop("PIPELINE_CONFIG", None)

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, obj, bom=False):
        text = json.dumps(obj)
        (self.root / "pipeline.config.json").write_text(("\ufeff" if bom else "") + text, encoding="utf-8")

    def test_fresh_clone_needs_no_config(self):
        cfg = C.load_config(self.root)
        self.assertEqual(cfg["publish_route"], "manual")
        self.assertEqual(Path(cfg["jobs_dir"]), self.root / "jobs")
        self.assertEqual(cfg["defaults"], {"preset": "select", "camera": "faceless"})

    def test_unknown_key_rejected(self):
        self.write({"jobs_dri": "x"})
        with self.assertRaises(C.ConfigError) as e:
            C.load_config(self.root)
        self.assertIn("unknown config key 'jobs_dri'", str(e.exception))

    def test_enums(self):
        self.write({"stt": "google", "publish_route": "api", "caption_mode": "both"})
        with self.assertRaises(C.ConfigError) as e:
            C.load_config(self.root)
        msg = str(e.exception)
        for bad in ("stt 'google'", "publish_route 'api'", "caption_mode 'both'"):
            self.assertIn(bad, msg)

    def test_per_type_routes(self):
        self.write({"publish_route": {"instagram.reel": "composio", "*": "manual"}})
        cfg = C.load_config(self.root)
        self.assertEqual(C.route_for(cfg, "instagram.reel"), "composio")
        self.assertEqual(C.route_for(cfg, "instagram.story"), "manual")

    def test_no_direct_route_youtube_goes_through_the_hub(self):                      # E5
        self.write({"publish_route": {"youtube.short": "direct"}})
        with self.assertRaises(C.ConfigError):
            C.load_config(self.root)
        self.write({"targets": ["instagram.reel", "youtube.short"]})
        with self.assertRaisesRegex(C.ConfigError, "Posting Hub"):
            C.load_config(self.root)

    def test_paths_expand_environment_variables(self):                              # E19
        self.write({"jobs_dir": "$SOS_TEST_MEDIA/jobs"})
        os.environ["SOS_TEST_MEDIA"] = str(self.root / "media")
        try:
            self.assertEqual(Path(C.load_config(self.root)["jobs_dir"]), self.root / "media" / "jobs")
        finally:
            os.environ.pop("SOS_TEST_MEDIA")
        with self.assertRaisesRegex(C.ConfigError, "not set"):
            C.load_config(self.root)

    def test_objects_merge_and_types_are_checked(self):                               # E26
        self.write({"defaults": {"account": "ig-example"}, "youtube_slot": {"time": "19:30"}})
        cfg = C.load_config(self.root)
        self.assertEqual(cfg["defaults"], {"preset": "select", "camera": "faceless", "account": "ig-example"})
        self.assertEqual(cfg["youtube_slot"], {"cutoff": "16:00", "time": "19:30"})
        self.write({"timezone": 5, "targets": "instagram.reel", "youtube_slot": {"cutoff": "25:00"},
                    "max_freeze_s": 1.0})
        with self.assertRaises(C.ConfigError) as e:
            C.load_config(self.root)
        for bad in ("timezone must be text", "targets must be", "youtube_slot.cutoff", "max_freeze_s must be"):
            self.assertIn(bad, str(e.exception))

    def test_daily_workflow_per_account(self):                                        # E26
        cfg = {**C.DEFAULTS, "daily_workflow": {"ig-example": "faceless-reel", "*": "daily-reel"}}
        self.assertEqual(C.workflow_for(cfg, "ig-example"), "faceless-reel")
        self.assertEqual(C.workflow_for(cfg, "other"), "daily-reel")
        self.assertEqual(C.workflow_for(C.DEFAULTS), "faceless-reel")         # F5: the public preset is faceless

    def test_default_config_ignores_the_owner_file(self):                 # F2: what the demo runs on
        with tempfile.TemporaryDirectory() as d:
            own = Path(d) / "owner.json"
            own.write_text(json.dumps({"dm_route": "dm-tool", "youtube_plan": "p.json"}))
            os.environ["PIPELINE_CONFIG"] = str(own)
            try:
                cfg = C.default_config(d, jobs_dir="jobs")
            finally:
                os.environ.pop("PIPELINE_CONFIG")
        self.assertEqual((cfg["dm_route"], cfg["youtube_plan"], cfg["targets"]), (None, None, ["instagram.reel"]))
        self.assertEqual(cfg["jobs_dir"], str(Path(d) / "jobs"))

    def test_youtube_plan_name_must_end_in_plan_json(self):                # G4: the maker guard protects it
        self.assertTrue(any("PLAN.json" in e for e in C.validate({**C.DEFAULTS, "youtube_plan": "queue.json"})))
        for ok in ("private/yt/REPOST-PLAN.json", "jobs/plan.json", None):
            self.assertFalse([e for e in C.validate({**C.DEFAULTS, "youtube_plan": ok}) if "youtube_plan" in e], ok)

    def test_bom_and_relative_paths(self):
        (self.root / "private").mkdir()
        self.write({"presets_file": "private/presets.json"}, bom=True)
        cfg = C.load_config(self.root)
        self.assertEqual(Path(cfg["presets_file"]), self.root / "private" / "presets.json")

    def test_bad_json_is_a_config_error(self):
        (self.root / "pipeline.config.json").write_text("{nope", encoding="utf-8")
        with self.assertRaises(C.ConfigError):
            C.load_config(self.root)

    def test_timezones(self):
        self.assertEqual(C.parse_tz("+05:30").utcoffset(None), timedelta(hours=5, minutes=30))
        self.assertEqual(C.parse_tz("UTC").utcoffset(None), timedelta(0))
        with self.assertRaises(C.ConfigError):
            C.parse_tz("Mars/Olympus")

    def test_config_md_lists_every_key(self):
        text = (ROOT / "pipeline" / "CONFIG.md").read_text(encoding="utf-8")
        documented = set(re.findall(r"^\| `([a-z_]+)` \|", text, re.M))
        self.assertEqual(documented, set(C.DEFAULTS))

    def test_example_config_is_valid(self):
        example = json.loads((ROOT / "pipeline.config.example.json").read_text(encoding="utf-8"))
        self.assertEqual(C.validate({**C.DEFAULTS, **example}), [])


if __name__ == "__main__":
    unittest.main()
