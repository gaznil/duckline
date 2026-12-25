"""Small leftovers from the reviews: a failed media or code step cannot be approved, no word editing at align, a
step marked not needed stays so, and the wording around them."""
import unittest
from pathlib import Path

from tools.pipeline import doctor, job as J, post as P
from tools.pipeline.workflow import load_registry

ROOT = Path(__file__).resolve().parent.parent
REG = load_registry(ROOT / "pipeline" / "agents.json")


def read(*parts):
    return " ".join(ROOT.joinpath(*parts).read_text(encoding="utf-8").split())


def job_at(steps, data=None, step=0):
    seed = {k: "x" for k in ("topic", "script", "hooks", "post_captions", "hashtags", "goal", "keyword", "media",
                             "words", "preset", "camera", "storyboard")}
    job = J.new_job({"name": "w", "steps": steps}, {**seed, **(data or {})}, "j1")
    job["step"] = step
    return job


def kept(job, agent, output, failure):
    """Record failing rounds until the step keeps its best one."""
    for _ in range(9):
        if J.record(job, REG, agent, output, checks={"ok": False, "failures": [failure]}) == "kept_best":
            return
    raise AssertionError("never kept_best")


class ApproveKeptBestTest(unittest.TestCase):
    def refused(self, job, agent, *words):
        with self.assertRaises(J.JobError) as caught:
            J.approve(job, REG, agent, "chat", "use it")
        for word in words:
            self.assertIn(word, str(caught.exception))
        self.assertEqual(job["status"], "waiting")

    def test_a_voice_note_copy_cannot_be_used(self):
        for agent in ("voice", "record"):
            job = job_at([agent, "align"])
            kept(job, agent, {"media": {"path": "x"}}, "a voice-note copy")
            self.refused(job, agent, "a voice-note copy", f"reject j1 {agent}", "original file")

    def test_a_failed_code_step_names_the_reject_to_use(self):
        for steps, agent, output, hint in [
                (["voice", "align"], "align", {"words": "w", "align": {}, "needs_yes": False}, "--to voice"),
                (["align"], "align", {"words": "w", "align": {}, "needs_yes": False}, "new job"),
                (["script", "package"], "package", {"post": {}}, "--to script"),
                (["hooks", "package"], "package", {"post": {}}, "--to hooks"),
                (["storyboard", "render"], "render", {"video": "v", "proof": {}}, "--to storyboard")]:
            job = job_at(steps, step=steps.index(agent))
            kept(job, agent, output, "it is wrong")
            self.refused(job, agent, "it is wrong", hint, f"`reject j1 {agent}`")

    def test_the_likely_cause_is_named_first(self):
        steps = ["script", "storyboard", "cover", "package"]
        for failure, first in (("exactly 3 hashtags", "script"), ("cover is missing", "cover"),
                               ("Media link has '?' in it", "storyboard"), ("no targets", "cover")):
            job = job_at(steps, step=3)
            kept(job, "package", {"post": {}}, failure)
            self.refused(job, "package", f"`reject j1 package --to {first}`")

    def test_needs_yes_stays_approvable(self):
        job = job_at(["align", "storyboard"])
        J.record(job, REG, "align", {"words": "w", "align": {}, "needs_yes": True}, checks={"ok": True, "failures": []})
        self.assertEqual(J.approve(job, REG, "align", "chat", "use them"), "running")

    def test_a_maker_step_that_kept_its_best_stays_approvable(self):
        job = job_at(["beat-sheet", "package"])
        kept(job, "beat-sheet", {"beats": []}, "a gap")
        self.assertEqual(J.approve(job, REG, "beat-sheet", "chat", "use it"), "running")

    def test_align_words_cannot_be_edited(self):
        job = job_at(["voice", "align", "storyboard"], step=1)
        J.record(job, REG, "align", {"words": "w", "align": {}, "needs_yes": True}, checks={"ok": True, "failures": []})
        for edits in ({"words": "other"}, {"align": {}}):
            with self.assertRaises(J.JobError) as caught:
                J.approve(job, REG, "align", "chat", "yes", edits=edits)
            self.assertIn("reject", str(caught.exception))
        self.assertEqual(J.approve(job, REG, "align", "chat", "yes"), "running")


class SkippedReelTest(unittest.TestCase):
    STEPS = ["send", "results", "learn", "log"]

    def job(self, status="skipped"):
        job = job_at(self.STEPS, step=3)
        job["data"] = {"post": {"targets": [{"target": "instagram.reel", "route": "manual"}]},
                       "sent": [{"target": "instagram.reel", "status": status}]}
        job["not_needed"] = {"results": "posted by another copy", "learn": "posted by another copy"}
        return job

    def test_where_says_it_only_while_the_reel_is_skipped(self):
        self.assertIn("posted by another copy", J.where_line(self.job(), REG))
        for status in ("sending", "posted", "failed"):
            self.assertNotIn("another copy", J.where_line(self.job(status), REG), status)

    def test_no_rewind_to_a_step_that_is_not_needed(self):
        job = self.job()
        job["data"]["sent"] = []
        with self.assertRaises(J.JobError) as caught:
            J.reject(job, REG, "log", "again", to="results")
        self.assertIn("not needed", str(caught.exception))
        self.assertEqual(job["step"], 3)


class TextTest(unittest.TestCase):
    def test_release_message_without_files_has_no_file_lines(self):
        data = {"topic": "t", "post": {"caption": "c", "keyword": None, "video": None, "cover": None, "targets": [],
                                       "ai_disclosure": {"needed": False, "parts": []}}}
        msg = P.release_message({"id": "j1", "data": data}, {"timezone": "UTC"})
        self.assertNotIn("Video:", msg)
        self.assertNotIn("Cover:", msg)
        data["post"].update(video="v.mp4", cover="c.png")
        msg = P.release_message({"id": "j1", "data": data}, {"timezone": "UTC"})
        self.assertIn("Video: file:", msg)
        self.assertIn("Cover: file:", msg)

    def test_the_skip_rules(self):
        send = read("pipeline", "agents", "send.md")
        for words in ("also ask about undoing the DM and Hub skips", "no results or lessons", "`cli cancel <job>`"):
            self.assertIn(words, send)

    def test_the_media_cards_record_only_a_passing_check(self):
        for card in ("record", "voice"):
            self.assertIn("record only a passing check", read("pipeline", "agents", f"{card}.md"), card)

    def test_align_has_no_word_editing(self):
        card = read("pipeline", "agents", "align.md")
        self.assertIn("no word editing", card)
        self.assertNotIn("their fix goes in `--edits`", card)

    def test_the_key_is_an_environment_variable(self):
        self.assertIn("environment variable", doctor.INSTALL["stt"])
        self.assertIn("environment variable", read("pipeline", "CONFIG.md"))


if __name__ == "__main__":
    unittest.main()
