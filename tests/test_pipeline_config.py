import json
import os
import re
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from unittest import mock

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

    def test_postiz_is_a_route_for_what_its_tool_can_post(self):
        self.assertEqual(C.ROUTES, ("manual",) + C.AUTO_ROUTES)
        for route in ("postiz", {"instagram.reel": "postiz"}, {"instagram": "postiz", "*": "manual"}):
            self.write({"publish_route": route})
            self.assertEqual(C.route_for(C.load_config(self.root), "instagram.reel"), "postiz")
        self.write({"publish_route": "postiz", "targets": ["instagram.reel", "facebook.reel"]})
        with self.assertRaisesRegex(ValueError, "postiz posts only instagram.reel.*'facebook.reel' another route"):
            C.load_config(self.root)

    def test_postiz_channels_name_one_channel_per_account(self):
        self.assertEqual(C.load_config(self.root)["postiz_channels"], {})
        self.write({"postiz_channels": {"ig-example": "ch1"}})
        cfg = C.load_config(self.root)
        self.assertEqual(C.postiz_channel(cfg, "ig-example"), "ch1")
        for account in ("other", None):
            with self.assertRaisesRegex(ValueError, "postiz_channels"):
                C.postiz_channel(cfg, account)
        for bad in ([], "ch1", {"ig-example": ""}, {"": "ch1"}, {"ig-example": None}, {"ig-example": 5}):
            self.write({"postiz_channels": bad})
            with self.assertRaisesRegex(ValueError, "postiz_channels must be"):
                C.load_config(self.root)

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


    def refused(self, call, part):
        with self.assertRaises(C.ConfigError) as e:
            call()
        self.assertIn(part, str(e.exception))

    def test_bad_values_are_config_errors_naming_the_key(self):
        cases = [([], "JSON object"), (None, "JSON object"), ("x", "JSON object"),
                 ({"youtube_slot": "18:00"}, "youtube_slot must be"), ({"youtube_slot": None}, "youtube_slot must be"),
                 ({"youtube_slot": {"cuttoff": "15:00"}}, "unknown config key 'youtube_slot.cuttoff'"),
                 ({"youtube_slot": {"time": 1800}}, "youtube_slot.time"),
                 ({"jobs_dir": 5}, "jobs_dir must be"), ({"jobs_dir": None}, "jobs_dir must be"),
                 ({"jobs_dir": ""}, "jobs_dir must be"), ({"results_log": None}, "results_log must be"),
                 ({"results_log": ""}, "results_log must be"), ({"specs_file": None}, "specs_file must be"),
                 ({"specs_file": " "}, "specs_file must be"), ({"presets_file": ""}, "presets_file must be"),
                 ({"chrome_bin": 1}, "chrome_bin must be"), ({"dm_route": ["x"]}, "dm_route must be"),
                 ({"defaults": None}, "defaults must be"), ({"defaults": "x"}, "defaults must be"),
                 ({"daily_workflow": {}}, "daily_workflow must be"), ({"daily_workflow": ""}, "daily_workflow must be"),
                 ({"daily_workflow": {"*": 5}}, "daily_workflow must be"),
                 ({"language": 5}, "language must be"), ({"language": None}, "language must be"),
                 ({"targets": [5]}, "targets must be"), ({"targets": {"a": 1}}, "targets must be"),
                 ({"targets": [""]}, "targets must be"), ({"targets": []}, "targets must be"),
                 ({"publish_route": {}}, "publish_route"), ({"publish_route": None}, "publish_route"),
                 ({"targets": ["YouTube.short"]}, "Posting Hub"), ({"targets": [" youtube .short"]}, "Posting Hub"),
                 ({"publish_route": {"youtube.short": "manual"}}, "Posting Hub"),
                 ({"publish_route": {" YouTube ": "composio"}}, "Posting Hub"),
                 ({"publish_route": {"youtube": {"short": "manual"}}}, "Posting Hub"),
                 ({"publish_route": {"instagram": {"youtube.short": "manual"}}}, "publish_route['instagram']"),
                 ({"max_words": True}, "max_words must be"), ({"max_words": "110"}, "max_words must be"),
                 ({"max_words": 0}, "max_words must be"), ({"max_video_seconds": -1}, "max_video_seconds must be"),
                 ({"silence_min_s": float("nan")}, "silence_min_s must be"),
                 ({"lufs_target": float("inf")}, "lufs_target must be"),
                 ({"lufs_tolerance": 0}, "lufs_tolerance must be"), ({"hookscore_min": -5}, "hookscore_min must be"),
                 ({"min_ssim": 1.5}, "min_ssim must be"), ({"align_min_match": -0.1}, "align_min_match must be"),
                 ({"grid_tile_px": 0}, "grid_tile_px must be"),
                 ({"max_subagent_calls": 0}, "max_subagent_calls must be"),
                 ({"max_subagent_calls": 2.5}, "max_subagent_calls must be")]
        cases += [({"timezone": tz}, "timezone") for tz in
                  ("+5:xx", "+25:00", "+05:30:00", "+05:99", "-15:00", "+0530", "")]
        for obj, part in cases:
            with self.subTest(obj=obj):
                self.write(obj)
                self.refused(lambda: C.load_config(self.root), part)

    def test_good_edge_values_are_accepted(self):
        nullable = [k for k, v in C.DEFAULTS.items() if v is None]
        for obj in (dict.fromkeys(nullable), {"timezone": "+14:00"}, {"timezone": "-03:30"}, {"hookscore_min": 0},
                    {"max_subagent_calls": 1}, {"true_peak_max": 0}, {"youtube_slot": {"time": "9:05"}},
                    {"publish_route": {"instagram": "composio"}}):
            with self.subTest(obj=obj):
                self.write(obj)
                C.load_config(self.root)

    def test_unreadable_file_says_save_as_utf8(self):
        path = self.root / "pipeline.config.json"
        path.write_text("{}", encoding="utf-16")
        self.refused(lambda: C.load_config(self.root), "UTF-8")
        path.unlink()
        path.mkdir()                                       # exists but cannot be read
        self.refused(lambda: C.load_config(self.root), "UTF-8")

    def test_unset_or_empty_variables_are_refused(self):
        for ref in ("$SOS_TEST_V", "${SOS_TEST_V}", "%SOS_TEST_V%"):
            self.write({"jobs_dir": ref + "/jobs"})
            with mock.patch.dict(os.environ):
                for value in (None, ""):
                    with self.subTest(ref=ref, value=value):
                        os.environ.pop("SOS_TEST_V", None)
                        if value is not None:
                            os.environ["SOS_TEST_V"] = value
                        self.refused(lambda: C.load_config(self.root), "SOS_TEST_V is not set or empty")
                os.environ["SOS_TEST_V"] = str(self.root / "m")
                with self.subTest(ref=ref, value="set"):
                    self.assertEqual(Path(C.load_config(self.root)["jobs_dir"]), self.root / "m" / "jobs")
        self.write({"jobs_dir": "cash$/50%/jobs%"})        # no variable reference: taken literally
        self.assertEqual(Path(C.load_config(self.root)["jobs_dir"]), self.root / "cash$" / "50%" / "jobs%")

    def test_a_named_config_file_must_exist(self):
        missing = self.root / "nope.json"
        self.refused(lambda: C.load_config(self.root, missing), "nope.json")
        with mock.patch.dict(os.environ, {"PIPELINE_CONFIG": str(missing)}):
            self.refused(lambda: C.load_config(self.root), "nope.json")

    def test_default_config_merges_objects_and_validates(self):
        cfg = C.default_config(self.root, youtube_slot={"time": "19:30"}, defaults={"niche": "x"})
        self.assertEqual(cfg["youtube_slot"], {"cutoff": "16:00", "time": "19:30"})
        self.assertEqual(cfg["defaults"], {"preset": "select", "camera": "faceless", "niche": "x"})
        self.refused(lambda: C.default_config(self.root, max_words=-1), "max_words must be")
        self.refused(lambda: C.default_config(self.root, jobs_dri="x"), "unknown config key 'jobs_dri'")

    def test_every_key_has_a_check(self):
        for key in C.DEFAULTS:
            with self.subTest(key=key):
                self.assertTrue(any(key in e for e in C.validate({**C.DEFAULTS, key: object()})))


class AccountStylesTest(unittest.TestCase):
    """Task 2.5: the account_styles key."""

    def test_default_is_empty_and_a_map_is_accepted(self):
        root = Path(__file__).resolve().parents[1]
        self.assertEqual(C.default_config(root)["account_styles"], {})
        got = C.default_config(root, account_styles={"ig-example": "bold"})
        self.assertEqual(got["account_styles"], {"ig-example": "bold"})

    def test_anything_but_account_to_name_is_refused(self):
        for bad in (None, "bold", ["bold"], {"ig-example": ""}, {"ig-example": None}, {" ": "bold"},
                    {"ig-example": ["bold"]}):
            with self.subTest(bad=bad), self.assertRaisesRegex(C.ConfigError, "account_styles must be"):
                C.default_config(Path("."), account_styles=bad)


if __name__ == "__main__":
    unittest.main()
