import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools.pipeline import env


class Runnable(unittest.TestCase):
    """The real file checks, on real temp files: what the machine cannot run is not "found"."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def file(self, name):
        path = self.dir / name
        path.write_text("#!/bin/sh\n")
        path.chmod(0o755)
        return str(path)

    def find(self):
        return env.find_tool("ffmpeg", {"ffmpeg_dir": str(self.dir)}, which=lambda n: None)

    def chrome(self, path):
        return env.find_chrome({"chrome_bin": path}, which=lambda n: None, env={})

    def test_folders_are_not_tools(self):
        (self.dir / "ffmpeg").mkdir()
        (self.dir / "ffmpeg.exe").mkdir()
        self.assertIsNone(self.find())
        self.assertIsNone(self.chrome(str(self.dir)))

    def test_windows_wants_an_exe_not_a_shell_shim(self):
        with mock.patch.object(env, "WINDOWS", True):
            shim = self.file("ffmpeg")
            self.assertIsNone(self.find())
            self.assertIsNone(self.chrome(shim))
            exe = self.file("ffmpeg.exe")
            self.assertEqual((self.find(), self.chrome(exe)), (exe, exe))

    def test_elsewhere_needs_the_executable_bit(self):
        path = self.file("ffmpeg")
        with mock.patch.object(env, "WINDOWS", False):
            with mock.patch("os.access", return_value=False):
                self.assertIsNone(self.find())
                self.assertIsNone(self.chrome(path))
            with mock.patch("os.access", return_value=True):
                self.assertEqual((self.find(), self.chrome(path)), (path, path))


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
