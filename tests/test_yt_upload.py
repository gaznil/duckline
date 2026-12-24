import os
import unittest
from tools.sos import yt_upload as Y


class Reschedule(unittest.TestCase):
    def test_body_moves_publish_time_and_stays_private(self):
        self.assertEqual(Y.reschedule_body("abc", None, "2026-12-21T12:30:00Z"),
                         {"id": "abc", "status": {"privacyStatus": "private", "publishAt": "2026-12-21T12:30:00Z",
                                                  "selfDeclaredMadeForKids": False}})

    def test_body_resends_current_status_without_read_only_keys(self):          # E26
        cur = {"uploadStatus": "processed", "privacyStatus": "private", "publishAt": "2026-12-20T12:30:00Z",
               "license": "youtube", "embeddable": True, "publicStatsViewable": True, "madeForKids": False,
               "selfDeclaredMadeForKids": False, "containsSyntheticMedia": True, "failureReason": None}
        st = Y.reschedule_body("abc", cur, "2026-12-21T12:30:00Z")["status"]
        self.assertEqual(st["publishAt"], "2026-12-21T12:30:00Z")
        self.assertTrue(st["containsSyntheticMedia"] and st["embeddable"])
        for k in Y.READ_ONLY:
            self.assertNotIn(k, st)

    def test_refuses_non_utc_time(self):
        with self.assertRaises(ValueError):
            Y.reschedule_body("abc", None, "2026-12-21T18:00:00+05:30")

    def test_secrets_folder_follows_sos_home(self):
        import subprocess, sys, tempfile
        d = tempfile.mkdtemp()
        out = subprocess.run([sys.executable, "-c", "from tools.sos import yt_upload as Y; print(Y.SECRETS)"],
                             env={**os.environ, "SOS_HOME": d}, capture_output=True, text=True, check=True)
        self.assertEqual(out.stdout.strip(), d)


if __name__ == "__main__":
    unittest.main()
