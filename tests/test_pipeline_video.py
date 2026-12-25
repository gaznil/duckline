import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tools.pipeline import env
from tools.pipeline import video as V


def fake_kit(d, name="kit", scenes="kit", assets=True):
    """A tiny stand-in for a preset kit."""
    kit = Path(d) / name
    kit.mkdir()
    (kit / "index.html").write_text(f"<div>{name}</div>", encoding="utf-8")
    (kit / "scenes.js").write_text(scenes, encoding="utf-8")
    (kit / "stt.py").write_text("", encoding="utf-8")
    (kit / "render.cjs").write_text("", encoding="utf-8")
    if assets:
        (kit / "assets").mkdir()
    return kit


def fake_ffmpeg(d):
    """An ffmpeg found through ffmpeg_dir; never run (run is faked)."""
    folder = Path(d) / "bin"
    folder.mkdir()
    exe = folder / ("ffmpeg.exe" if env.WINDOWS else "ffmpeg")
    exe.write_text("")
    exe.chmod(0o755)
    return {"ffmpeg_dir": str(folder)}


def no_run(cmd, check):
    pass


class Video(unittest.TestCase):
    def test_root_duration_is_written_statically(self):
        html = '<div id="root" data-composition-id="x" data-start="0" data-duration="20" data-width="1080">'
        self.assertIn('data-duration="31.5"', V.set_duration(html, 31.5))
        with self.assertRaises(ValueError):
            V.set_duration("<div id='stage'>", 3)

    def test_voice_is_stereo_48k(self):
        cmd = V.extract_voice_cmd("ffmpeg", "in.mov", "out.wav")
        self.assertEqual(cmd[cmd.index("-ac") + 1], "2")
        self.assertEqual(cmd[cmd.index("-ar") + 1], "48000")
        self.assertIn("-vn", cmd)

    def test_prepare_copies_kit_without_tools_and_extracts(self):
        calls = []
        with tempfile.TemporaryDirectory() as d:
            out = V.prepare(d, fake_kit(d, assets=False), "voice.m4a", fake_ffmpeg(d),
                            run=lambda c, check: calls.append((c, check)))
            video = Path(out["dir"])
            self.assertTrue((video / "index.html").exists())
            self.assertFalse((video / "stt.py").exists())
            self.assertFalse((video / "render.cjs").exists())
            self.assertTrue((video / "assets").is_dir())              # the kit had none
            cmd, check = calls[0]
            self.assertTrue(check)
            self.assertEqual(Path(cmd[0]).stem, "ffmpeg")
            self.assertEqual(cmd[-1], str(video / "assets" / "voice.wav"))

    def test_same_style_keeps_the_makers_work_and_extracts_again(self):
        calls = []
        with tempfile.TemporaryDirectory() as d:
            kit, cfg = fake_kit(d), fake_ffmpeg(d)
            run = lambda c, check: calls.append(c)
            V.prepare(d, kit, "voice.m4a", cfg, run=run, style="calm")
            scenes = Path(d) / "video" / "scenes.js"
            scenes.write_text("edited", encoding="utf-8")
            V.prepare(d, kit, "voice.m4a", cfg, run=run, style="calm")
            self.assertEqual(scenes.read_text(encoding="utf-8"), "edited")
            self.assertEqual((Path(d) / "video" / ".style").read_text(encoding="utf-8"), "calm")
            self.assertEqual(len(calls), 2)

    def test_another_style_replaces_the_folder(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = fake_ffmpeg(d)
            V.prepare(d, fake_kit(d), "voice.m4a", cfg, run=no_run)              # no style recorded yet
            video = Path(d) / "video"
            (video / "made.txt").write_text("x", encoding="utf-8")
            for name in ("calm", "loud"):                                        # missing mark, then another name
                V.prepare(d, fake_kit(d, name, scenes=name), "voice.m4a", cfg, run=no_run, style=name)
                self.assertEqual((video / "scenes.js").read_text(encoding="utf-8"), name)
                self.assertEqual((video / ".style").read_text(encoding="utf-8"), name)
                self.assertFalse((video / "made.txt").exists())
            self.assertEqual(sorted(p.name for p in Path(d).iterdir()), ["bin", "calm", "kit", "loud", "video"])

    def test_a_failed_copy_leaves_the_old_folder_intact(self):
        def half_copy(src, dst, **kw):
            Path(dst).mkdir()
            (Path(dst) / "index.html").write_text("half", encoding="utf-8")
            raise OSError("no space left on device")

        with tempfile.TemporaryDirectory() as d:
            kit, cfg = fake_kit(d), fake_ffmpeg(d)
            V.prepare(d, kit, "voice.m4a", cfg, run=no_run, style="calm")
            scenes = Path(d) / "video" / "scenes.js"
            scenes.write_text("edited", encoding="utf-8")
            with mock.patch.object(shutil, "copytree", half_copy), self.assertRaises(OSError):
                V.prepare(d, kit, "voice.m4a", cfg, run=no_run, style="loud")
            self.assertEqual(scenes.read_text(encoding="utf-8"), "edited")
            self.assertEqual((Path(d) / "video" / ".style").read_text(encoding="utf-8"), "calm")
            self.assertEqual(sorted(p.name for p in Path(d).iterdir()), ["bin", "kit", "video"])

    def test_a_crash_between_the_renames_gives_the_work_back(self):
        with tempfile.TemporaryDirectory() as d:
            kit, cfg = fake_kit(d), fake_ffmpeg(d)
            V.prepare(d, kit, "voice.m4a", cfg, run=no_run, style="calm")
            video = Path(d) / "video"
            (video / "scenes.js").write_text("edited", encoding="utf-8")
            video.rename(Path(d) / "video.old")                  # died before video.new was renamed in
            V.prepare(d, kit, "voice.m4a", cfg, run=no_run, style="calm")
            self.assertEqual((video / "scenes.js").read_text(encoding="utf-8"), "edited")
            self.assertEqual(sorted(p.name for p in Path(d).iterdir()), ["bin", "kit", "video"])

    def test_missing_ffmpeg_is_a_machine_error_and_touches_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(env.ToolMissing):
                V.prepare(d, fake_kit(d), "voice.m4a", {"ffmpeg_dir": str(Path(d) / "none")}, run=no_run)
            self.assertFalse((Path(d) / "video").exists())


if __name__ == "__main__":
    unittest.main()
