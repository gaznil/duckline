import subprocess
import sys
import tempfile
import unittest
from types import SimpleNamespace

from tools.pipeline import doctor


def fake_run(outputs):
    def run(cmd, **kw):
        text = outputs.get(cmd[0].replace("\\", "/").split("/")[-1])
        return SimpleNamespace(returncode=0 if text else 1, stdout=text or "", stderr="")
    return run


class DoctorTest(unittest.TestCase):
    def test_bare_machine_still_ok_for_pipeline(self):
        table = doctor.rows(which=lambda n: "/usr/bin/git" if n == "git" else None,
                            run=fake_run({}), find_spec=lambda n: None, version=(3, 11, 4), exists=lambda p: False,
                            environ={})
        by = {r["name"]: r for r in table}
        self.assertEqual(by["python"]["status"], "OK")
        self.assertEqual(by["ffmpeg"]["status"], "MISSING")
        self.assertIn("ffmpeg", by["ffmpeg"]["install"])
        self.assertEqual(by["ffmpeg"]["need"], "video")
        self.assertTrue(doctor.ok_for_pipeline(table))
        self.assertEqual(by["stt"]["status"], "MISSING")                  # E26: auto, no key, no whisper
        self.assertEqual(by["stt"]["need"], "optional")

    def test_the_posting_keys_are_optional_and_never_shown(self):
        for environ, said in (({}, "key not set"), ({"COMPOSIO_API_KEY": "s3cret", "POSTIZ_API_KEY": "s3cret"}, "key set"),
                              ({"COMPOSIO_API_KEY": " ", "POSTIZ_API_KEY": ""}, "key not set")):
            table = doctor.rows(which=lambda n: "/x/" + n, run=fake_run({}), find_spec=lambda n: None,
                                version=(3, 12, 0), exists=lambda p: False, environ=environ)
            by = {r["name"]: r for r in table}
            for name in ("composio_key", "postiz_key"):
                self.assertEqual((by[name]["need"], by[name]["detail"]), ("posting", said))
                self.assertEqual(by[name]["install"] is None, said == "key set")
            self.assertTrue(doctor.ok_for_pipeline(table))
            self.assertNotIn("s3cret", str(table))

    def test_ffmpeg_dir_and_chrome_bin_from_config(self):                 # E10
        table = doctor.rows(cfg={"ffmpeg_dir": "/ff", "chrome_bin": "/c/chrome"}, which=lambda n: None,
                            run=fake_run({}), find_spec=lambda n: None, version=(3, 13, 0),
                            exists=lambda p: True, environ={})
        by = {r["name"]: r for r in table}
        self.assertEqual((by["ffmpeg"]["status"], by["chrome"]["detail"]), ("OK", "/c/chrome"))

    def test_old_python_and_old_node_fail(self):
        table = doctor.rows(which=lambda n: "/x/" + n, run=fake_run({"node": "v20.11.0", "npx": "0.5.1"}),
                            find_spec=lambda n: object(), version=(3, 10, 9))
        by = {r["name"]: r for r in table}
        self.assertEqual(by["python"]["status"], "MISSING")
        self.assertEqual(by["node"]["status"], "MISSING")
        self.assertEqual(by["hyperframes"]["status"], "OK")
        self.assertFalse(doctor.ok_for_pipeline(table))

    def test_config_error_is_reported(self):
        table = doctor.rows(cfg_error="unknown config key 'x'", which=lambda n: None, run=fake_run({}),
                            find_spec=lambda n: None, version=(3, 13, 0))
        self.assertEqual(table[-1]["detail"], "unknown config key 'x'")
        self.assertFalse(doctor.ok_for_pipeline(table))

    def test_node_runs_by_the_path_which_found(self):
        seen = []

        def run(cmd, **kw):
            seen.append(cmd[0])
            return SimpleNamespace(returncode=0, stdout="v22.0.0", stderr="")
        doctor.rows(which=lambda n: "/x/" + n, run=run, find_spec=lambda n: None, exists=lambda p: False, environ={})
        self.assertEqual(seen, ["/x/node", "/x/npx"])

    def test_undecodable_output_is_still_read(self):
        code = "import sys; sys.stdout.buffer.write(bytes([0x81, 0x8d, 0xff]) + b' v1')"
        self.assertIn("v1", doctor._version(subprocess.run, [sys.executable, "-X", "utf8", "-c", code]) or "")

    def test_a_folder_is_not_an_installed_tool(self):
        with tempfile.TemporaryDirectory() as d:
            table = doctor.rows(cfg={"chrome_bin": d}, which=lambda n: None, run=fake_run({}),
                                find_spec=lambda n: None, environ={})
        self.assertEqual({r["name"]: r["status"] for r in table}["chrome"], "MISSING")

    def test_node_major(self):
        self.assertEqual(doctor.node_major("v22.3.0"), 22)
        self.assertIsNone(doctor.node_major(None))


if __name__ == "__main__":
    unittest.main()
