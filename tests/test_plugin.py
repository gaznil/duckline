import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class PluginManifestTest(unittest.TestCase):
    def test_every_sos_skill_is_in_the_plugin(self):
        manifest = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
        listed = {Path(p).name for p in manifest["skills"]}
        on_disk = {p.name for p in (ROOT / ".claude" / "skills").glob("sos-*") if (p / "SKILL.md").exists()}
        self.assertEqual(listed, on_disk)

    def test_listed_paths_exist(self):
        manifest = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
        for p in manifest["skills"]:
            self.assertTrue((ROOT / p / "SKILL.md").exists(), p)

    def test_the_name_is_the_same_everywhere(self):
        plugin = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
        market = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
        entry = market["plugins"][0]
        self.assertEqual({plugin["name"], market["name"], entry["name"]}, {"duckline"})
        self.assertEqual({plugin["version"], entry["version"]}, {"0.3.0"})
        self.assertTrue(plugin["repository"].endswith("/duckline"))
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertTrue(readme.startswith("# Duckline\n"))
        self.assertIn("/plugin install duckline@duckline", readme)
        self.assertIn("Duckline is the pipeline inside Social OS; the skills keep the `sos-` prefix.", readme)
        self.assertNotIn("nil/social-os", readme)

    def test_the_command_loads_the_pipeline_skill(self):
        text = (ROOT / ".claude" / "commands" / "duckline.md").read_text(encoding="utf-8")
        self.assertIn("\ndisable-model-invocation: true\n", text.split("---")[1])     # only the owner starts it
        skill = (ROOT / ".claude" / "skills" / "sos-pipeline" / "SKILL.md").read_text(encoding="utf-8")
        self.assertNotIn("disable-model-invocation", skill)                 # a spoken "Duckline" still works
        for words in ("`sos-pipeline`", "$ARGUMENTS", "resume"):
            self.assertIn(words, text)


if __name__ == "__main__":
    unittest.main()
