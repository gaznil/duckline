import json
import tempfile
import unittest
from pathlib import Path

from tools.pipeline.presets import check_camera, check_preset, kit_dir, load_presets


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


if __name__ == "__main__":
    unittest.main()
