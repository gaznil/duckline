import unittest

from tools.pipeline import env


class Env(unittest.TestCase):
    def test_chrome_config_then_path_then_install_folders(self):
        self.assertEqual(env.find_chrome({"chrome_bin": "/opt/c"}, exists=lambda p: True), "/opt/c")
        self.assertIsNone(env.find_chrome({"chrome_bin": "/opt/c"}, exists=lambda p: False))
        self.assertEqual(env.find_chrome({}, which=lambda n: "/usr/bin/chromium" if n == "chromium" else None),
                         "/usr/bin/chromium")
        pf = {"PROGRAMFILES": "/pf"}
        got = env.find_chrome({}, which=lambda n: None, exists=lambda p: p.endswith("msedge.exe"), env=pf)
        self.assertTrue(got.endswith("msedge.exe"))
        mac = env.find_chrome({}, which=lambda n: None, exists=lambda p: p.startswith("/Applications/Google"), env={})
        self.assertIn("Google Chrome.app", mac)

    def test_missing_tools_raise_and_name_the_tool(self):
        with self.assertRaises(env.ToolMissing) as e:
            env.chrome({}, which=lambda n: None, exists=lambda p: False, env={})
        self.assertIn("chrome not found", str(e.exception))
        self.assertIsInstance(e.exception, OSError)
        with self.assertRaises(env.ToolMissing) as e:
            env.tool("ffprobe", {"ffmpeg_dir": "/x"}, exists=lambda p: False)
        self.assertIn("ffprobe not found", str(e.exception))

    def test_ffmpeg_dir_wins_over_path(self):
        got = env.find_tool("ffmpeg", {"ffmpeg_dir": "/ff/bin"}, which=lambda n: "/stale/ffmpeg",
                            exists=lambda p: p.replace("\\", "/") == "/ff/bin/ffmpeg.exe")
        self.assertEqual(got.replace("\\", "/"), "/ff/bin/ffmpeg.exe")
        self.assertEqual(env.find_tool("ffmpeg", {}, which=lambda n: "/usr/bin/ffmpeg"), "/usr/bin/ffmpeg")

    def test_npx_full_path(self):
        self.assertEqual(env.npx(which=lambda n: "/node/npx.CMD"), "/node/npx.CMD")
        with self.assertRaises(env.ToolMissing):
            env.npx(which=lambda n: None)


if __name__ == "__main__":
    unittest.main()
