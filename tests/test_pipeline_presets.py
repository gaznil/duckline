import json
import tempfile
import unittest
from pathlib import Path

from tools.pipeline.presets import NoStyle, check_camera, check_preset, kit_dir, load_presets, pick_style


class PresetsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "pipeline").mkdir()
        (self.root / "pipeline" / "presets.json").write_text(json.dumps(
            {"select": {"skill": "sos-select", "notes": None, "cameras": ["faceless"], "description": "d"}}))

    def tearDown(self):
        self.tmp.cleanup()

    def test_public_only(self):
        self.assertEqual(list(load_presets(self.root, {})), ["select"])

    def test_private_merged_and_wins(self):
        extra = self.root / "mine.json"
        extra.write_text(json.dumps({"mine": {"skill": None, "notes": "x.md", "cameras": ["facecam"], "description": "p"},
                                     "select": {"skill": None, "notes": "my.md", "cameras": ["faceless", "facecam"],
                                                "description": "mine"}}))
        got = load_presets(self.root, {"presets_file": str(extra)})
        self.assertEqual(sorted(got), ["mine", "select"])
        self.assertEqual(got["select"]["notes"], "my.md")

    def test_missing_private_file_is_ignored(self):
        self.assertEqual(list(load_presets(self.root, {"presets_file": str(self.root / "nope.json")})), ["select"])

    def test_camera_check(self):
        p = load_presets(self.root, {})
        self.assertEqual(check_camera(p, "select", "faceless"), [])
        self.assertIn("unknown preset", check_camera(p, "nope", "faceless")[0])
        self.assertIn("has no facecam mode", check_camera(p, "select", "facecam")[0])

    def test_preset_gate(self):                                            # F1, F5
        p = {"ok": {"skill": "s", "cameras": ["faceless"]},
             "old": {"skill": "s", "cameras": ["faceless", "facecam"], "pipeline_ready": False}}
        self.assertEqual(check_preset(p, "ok", "faceless", ["voice", "render"]), [])
        self.assertIn("not pipeline-ready", check_preset(p, "old", "faceless", ["render"])[0])
        self.assertIn("films you", check_preset(p, "ok", "faceless", ["record", "render"])[0])
        self.assertEqual(kit_dir("R", {"skill": "s"}), Path("R") / ".claude" / "skills" / "s" / "kit")
        self.assertEqual(kit_dir("R", {"skill": "s", "kit": "K"}), Path("K"))

    def test_broken_presets_file_is_named(self):
        bad = self.root / "mine.json"
        for text in ("{bad", "[1]", '{"x": 1}'):
            bad.write_text(text, encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "mine.json"):
                load_presets(self.root, {"presets_file": str(bad)})


class PickStyleTest(unittest.TestCase):
    """Task 2.5: one test per rule of pick_style, then one per kind of doubt."""
    STEPS = ["voice", "storyboard", "render"]
    PRESETS = {"calm": {"skill": "s", "cameras": ["faceless"], "description": "slow"},
               "bold": {"skill": "s", "cameras": ["faceless"], "description": "loud"},
               "face": {"skill": "s", "cameras": ["facecam"], "description": "talking head"},
               "old": {"skill": "s", "cameras": ["faceless"], "pipeline_ready": False}}

    def pick(self, seed, presets=None, account_styles=None, **defaults):
        cfg = {"defaults": {"preset": "calm", "camera": "faceless", **defaults},
               "account_styles": account_styles or {}}
        return pick_style(presets or self.PRESETS, cfg, seed, self.STEPS)

    def asked(self, got, words):
        self.assertEqual(sorted(got), ["ask", "choices", "reason"])
        self.assertEqual(got["ask"], "style")
        self.assertIn(words, got["reason"])
        self.assertEqual(got["choices"], [{"name": "bold", "description": "loud"},
                                          {"name": "calm", "description": "slow"}])

    def test_rule_1_the_named_style_wins(self):
        got = self.pick({"preset": "bold", "account": "ig-example"}, account_styles={"ig-example": "calm"})
        self.assertEqual(got, {"preset": "bold", "why": "asked"})

    def test_rule_2_the_account_style(self):
        for seed, defaults in (({"account": "ig-example"}, {}), ({}, {"account": "ig-example"})):
            got = self.pick(seed, account_styles={"ig-example": "bold"}, **defaults)
            self.assertEqual(got, {"preset": "bold", "why": "account"})

    def test_rule_3_only_one_ready_style_fits(self):
        got = self.pick({"account": "ig-example", "camera": "facecam"})
        self.assertEqual(got, {"preset": "face", "why": "only_one"})

    def test_rule_4_no_account_takes_the_default(self):
        self.assertEqual(self.pick({}), {"preset": "calm", "why": "default"})

    def test_rule_5_an_account_without_a_style_is_asked(self):
        self.asked(self.pick({"account": "ig-example"}), "ig-example")

    def test_doubt_named_style_does_not_exist(self):
        self.asked(self.pick({"preset": "nope"}), "unknown preset 'nope'")
        self.asked(self.pick({"preset": ""}), "unknown preset")

    def test_doubt_named_style_is_not_ready(self):
        self.asked(self.pick({"preset": "old"}), "'old' is not pipeline-ready")

    def test_doubt_account_style_is_not_ready_or_gone(self):
        for style, words in (("old", "'old' is not pipeline-ready"), ("gone", "unknown preset 'gone'")):
            self.asked(self.pick({"account": "ig-example"}, account_styles={"ig-example": style}), words)

    def test_doubt_account_style_does_not_fit_the_camera(self):
        self.asked(self.pick({"account": "ig-example"}, account_styles={"ig-example": "face"}), "no faceless mode")

    def test_doubt_the_default_cannot_be_used(self):
        self.asked(self.pick({}, preset="old"), "'old' is not pipeline-ready")

    def test_named_style_with_the_wrong_camera_is_not_a_doubt(self):    # check_preset refuses it
        self.assertEqual(self.pick({"preset": "face"}), {"preset": "face", "why": "asked"})

    def test_no_ready_style_is_an_error_not_a_question(self):
        only_old = {"old": self.PRESETS["old"]}
        for seed in ({}, {"preset": "old"}, {"preset": "nope"}, {"account": "ig-example"}):
            with self.subTest(seed=seed), self.assertRaisesRegex(NoStyle, "no ready style"):
                self.pick(seed, presets=only_old)


if __name__ == "__main__":
    unittest.main()
