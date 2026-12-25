import json
import subprocess
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from tools.pipeline import checks as K
from tools.pipeline import env
from tools.pipeline.config import DEFAULTS

ROOT = Path(__file__).resolve().parent.parent
CFG = dict(DEFAULTS)
LEX = {"words": [{"find": "delve"}], "phrases": [{"find": "let's face it"}], "structures": []}
LONG = ("I tested 9 free PDF readers on one 300-page report. Seven froze. One didn't. It read all 300 pages in 58 "
        "seconds, pulled out 12 key numbers, and showed the page each one came from. I'd pay for that. It's free up "
        "to 50 files a month. Here's the catch: it won't open scanned pages, so run those through a free OCR first. "
        "I've put all 9, ranked, with the one I'd skip, in a list. Comment PDF and I'll send it.")
SPEC = "SAFE BOX = x 65-1015, y 269-1248 (950 x 979)\nvisible part is the centre 3:4 = x 0-1080, y 240-1680"


def script(**over):
    out = {"hooks": [{"text": "I tested 9 free PDF readers", "formula": "number"},
                     {"text": "Stop paying for PDF summaries", "formula": "command"},
                     {"text": "This free tool reads 300 pages", "formula": "proof"}],
           "script": "I tested 9 free PDF readers. One read 300 pages in a minute. Comment PDF and I send the list.",
           "goal": "lead", "keyword": "PDF",
           "ask": {"type": "comment-keyword", "line": "Comment PDF and I send the list."},
           "post_captions": ["a", "b", "c"], "hashtags": ["#pdf", "#ai", "#tools"]}
    out.update(over)
    return out


def run_script(out, corpus=(), score=70, human="PASS", light=False):
    return K.check_script(out, CFG, list(corpus), lambda t: score, lambda t: human, LEX, light=light)


class ScriptChecks(unittest.TestCase):
    def test_good_lead_script_passes(self):
        res = run_script(script())
        self.assertEqual(res["failures"], [])
        self.assertEqual(res["facts"]["hookscores"], [70, 70, 70])

    def test_word_limit_hookscore_and_detector(self):
        long = script(script=" ".join(["word"] * 120) + " Comment PDF and I send the list.")
        fails = " | ".join(run_script(long, score=40, human="REVIEW")["failures"])
        for bit in ("words (max 110", "hookscore 40", "detect.py says REVIEW"):
            self.assertIn(bit, fails)

    def test_formulas_dashes_slop(self):
        out = script(hooks=[{"text": "a \u2014 b", "formula": "x"}] * 3, post_captions=["let's face it", "b", "c"])
        fails = " | ".join(run_script(out)["failures"])
        self.assertIn("3 different formulas", fails)
        self.assertIn("dash", fails)
        self.assertIn("let's face it", fails)

    def test_goal_keyword_rules(self):
        fails = run_script(script(keyword="pdf"))["failures"]
        self.assertIn("one word, capitals", fails[0])
        reach = script(goal="reach", keyword=None, ask={"type": "loop", "line": "Comment PDF and I send the list."})
        self.assertEqual(run_script(reach)["failures"], [])
        bad_reach = script(goal="reach")
        self.assertIn("reach post: no keyword ask", run_script(bad_reach)["failures"][0])

    def test_two_asks_fail(self):
        out = script(script="Follow me for more. Comment PDF and I send the list.")
        self.assertIn("2 asks", " ".join(run_script(out)["failures"]))

    def test_originality(self):
        res = run_script(script(), corpus=[script()["script"]])
        self.assertIn("too close to an old post", res["failures"][0])

    def test_light_mode_skips_owner_text_checks(self):
        long = script(script=" ".join(["word"] * 200) + " Comment PDF and I send the list.")
        self.assertEqual(run_script(long, human="FLAGGED", light=True)["failures"], [])

    def test_glue_uses_the_real_hookscore_and_detector(self):
        out = script(script=LONG, ask={"type": "comment-keyword", "line": "Comment PDF and I'll send it."})
        job = {"id": "j", "created": "2026-12-20T10:00:00+00:00", "data": {}}
        res = K.run("script", out, job, CFG, ROOT, now=datetime(2026, 12, 20, tzinfo=timezone.utc))
        self.assertEqual(len(res["facts"]["hookscores"]), 3)
        self.assertEqual(res["facts"]["human"], "PASS")                    # 82 words: the detector runs

    def test_detector_skipped_below_40_words(self):                           # E26
        self.assertIsNone(run_script(script(), human="REVIEW")["facts"]["human"])
        self.assertEqual(run_script(script(), human="REVIEW")["failures"], [])

    def test_lead_with_dm_tool_needs_dm_message(self):                        # E15
        cfg = dict(CFG, dm_route="dm-tool")
        fails = K.check_script(script(), cfg, [], lambda t: 70, lambda t: "PASS", LEX)["failures"]
        self.assertIn("needs dm_message", fails[0])
        ok = K.check_script(script(dm_message="Here is the list"), cfg, [], lambda t: 70, lambda t: "PASS", LEX)
        self.assertTrue(ok["ok"])

    def test_hooks_step_merges_the_job_script(self):                          # E25
        job = {"id": "j", "created": "2026-12-20T10:00:00+00:00", "data": {"script": script()["script"]}}
        out = {k: v for k, v in script().items() if k != "script"}
        res = K.run("script-light", out, job, CFG, ROOT, now=datetime(2026, 12, 20, tzinfo=timezone.utc))
        self.assertNotIn("the ask line is not in the script", res["failures"])


class ReviewFixes(unittest.TestCase):
    def job(self, **data):
        return {"id": "j", "workflow": "faceless-reel", "data": {"preset": "select", **data}}

    def test_storyboard_without_stills_fails_unmeasured(self):
        for stills in ([], None, "missing"):
            sb = {"dir": "video"} if stills == "missing" else {"dir": "video", "stills": stills}
            for probe in (True, False):
                with mock.patch.object(K, "job_preset", return_value={"probe": probe}), \
                        mock.patch.object(K.env, "chrome", return_value="chrome"), \
                        mock.patch.object(K, "storyboard_inputs", return_value=({"duration": 3}, 3)):
                    res = K.run("storyboard", {"storyboard": sb}, self.job(), CFG, ROOT)
                self.assertIn("no stills to check", res["failures"])
                self.assertFalse(res["ok"])
                self.assertFalse(res["facts"]["boxes_measured"])

    def test_render_without_approved_stills_is_an_error(self):
        for data in ({}, {"storyboard": None}, {"storyboard": {}}, {"storyboard": {"stills": []}},
                     {"storyboard": {"stills": None}}):
            with self.assertRaisesRegex(ValueError, "storyboard step"):
                K.run("render", {"video": "r.mp4"}, self.job(**data), CFG, ROOT)
        for still in ({"t": 1.0, "png": "gone-still.png"}, {"t": 1.0}):
            with self.assertRaisesRegex(ValueError, "gone-still.png" if "png" in still else "storyboard step"):
                K.run("render", {"video": "r.mp4"}, self.job(storyboard={"stills": [still]}), CFG, ROOT)

    def test_a_hold_at_the_limit_does_not_fail_the_render(self):
        facts = {"width": 1080, "height": 1920, "fps": 30.0, "duration": 20.0}
        loud = {"I": -14.0, "TP": -1.5}
        def fails(freezes):
            return K.check_render(facts, loud, {}, freezes, [], CFG, 30)["failures"]
        self.assertEqual(fails([(3.0, 7.0), (16.0, None)]), [])
        self.assertEqual(fails([(3.0, 7.3)]), ["frozen picture from 3.0 s"])
        self.assertEqual(fails([(15.7, None)]), ["frozen picture from 15.7 s"])

    def test_chrome_probe_text_is_fully_unescaped(self):
        item = {"id": "a<b>&'c", "kind": "text", "x": 0, "y": 0, "w": 1, "h": 1, "font_px": 1}
        dom = '<pre id="probe">' + json.dumps([item]).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;") + "</pre>"
        with mock.patch.object(K.subprocess, "run", return_value=mock.Mock(stdout=dom, returncode=0)):
            self.assertEqual(K.chrome_rects("chrome", "index.html", 0), [item])

    def test_a_crashed_or_hung_chrome_is_an_error_that_says_so(self):
        dom = '<pre id="probe">[]</pre>'                        # even with a probe list on the way out
        crash = mock.Mock(returncode=21, stdout=dom, stderr="GPU process died\n")
        with mock.patch.object(K.subprocess, "run", return_value=crash):
            with self.assertRaisesRegex(OSError, "chrome failed .exit 21.: GPU process died"):
                K.chrome_rects("chrome", "index.html", 0)
        with mock.patch.object(K.subprocess, "run", side_effect=K.subprocess.TimeoutExpired("chrome", 120)):
            with self.assertRaisesRegex(OSError, "chrome timed out"):
                K.chrome_rects("chrome", "index.html", 0)

    def test_a_page_that_reports_problems_is_a_failed_check_not_a_broken_machine(self):
        said = "shots 1 and 2 overlap. phrase 3 is empty."
        dom = '<pre id="probe">' + json.dumps({"error": said}) + "</pre>"
        done = mock.Mock(stdout=dom, returncode=0)
        with mock.patch.object(K.subprocess, "run", return_value=done):
            with self.assertRaisesRegex(K.ProbeError, "overlap"):
                K.chrome_rects("chrome", "index.html", 0)
        cfg = {**CFG, "specs_file": str(ROOT / "pipeline" / "specs" / "instagram.md")}
        job = {"id": "j", "data": {"preset": "select"}}
        with mock.patch.object(K.env, "chrome", return_value="chrome"), \
                mock.patch.object(K.subprocess, "run", return_value=done), \
                mock.patch.object(K, "storyboard_inputs", return_value=({}, 9.0)):
            for name, output in (("storyboard", {"storyboard": {"dir": ".", "stills": [{"t": 1}]}}),
                                 ("cover", {"cover": {"html": "cover.html"}})):
                res = K.run(name, output, job, cfg, ROOT)
                self.assertEqual((res["ok"], res["failures"]), (False, [said]), name)

    def test_scenes_without_a_duration_is_a_failed_check(self):
        for body in ('{"shots": []}', '{"duration": null, "shots": []}', '{"duration": "9", "shots": []}'):
            with tempfile.TemporaryDirectory() as d:
                (Path(d) / "assets").mkdir()
                (Path(d) / "assets" / "scenes.js").write_text(f"window.SCENES = {body};", encoding="utf-8")
                (Path(d) / "index.html").write_text('<div id="root" data-duration="1"></div>', encoding="utf-8")
                cfg = {**CFG, "specs_file": str(ROOT / "pipeline" / "specs" / "instagram.md")}
                with mock.patch.object(K, "job_preset", return_value={"probe": False}):
                    res = K.run("storyboard", {"storyboard": {"dir": d, "stills": [{"t": 1}]}},
                                {"id": "j", "data": {}}, cfg, ROOT)
                self.assertFalse(res["ok"], body)
                self.assertRegex(res["failures"][0], "scenes.js: duration .* missing", body)

    def test_a_failed_ffprobe_run_carries_its_last_line(self):
        done = mock.Mock(returncode=1, stdout="", stderr="banner\nx.mp4: Invalid data found\n")
        with mock.patch.object(K.env, "tool", return_value="ffprobe"), \
                mock.patch.object(K.subprocess, "run", return_value=done):
            with self.assertRaisesRegex(OSError, "Invalid data found"):
                K.ffprobe("x.mp4")

    def test_bitrate_falls_back_to_the_container_then_skips_the_rule(self):
        video = {"codec_type": "video", "width": 1080, "height": 1920, "avg_frame_rate": "30/1"}
        def facts(**fmt):
            return K.parse_ffprobe({"streams": [video, {"codec_type": "audio"}],
                                    "format": {"tags": {"creation_time": "2026-12-20T09:00:00Z"}, **fmt}})
        self.assertEqual(facts(bit_rate="16000000")["video_kbps"], 16000)
        sized = facts(size="20000000", duration="10")
        self.assertEqual((sized["video_kbps"], sized["audio_kbps"]), (16000, None))
        self.assertIn("recompressed", K.check_media(facts(size="1000000", duration="10"), "camera", CFG)["failures"][0])
        for kind in ("camera", "voice"):
            res = K.check_media(facts(), kind, CFG)
            self.assertEqual(res["failures"], [], kind)
            self.assertIsNone(res["facts"]["bitrate"])
        self.assertEqual(K.check_media(sized, "camera", CFG)["facts"]["bitrate"], 16000)

    def test_scenes_may_start_with_line_comments(self):
        js = '// made by hand\r\n/* block */\n// second\nwindow.SCENES = {"duration": 2, "note": "// kept"};\n'
        self.assertEqual(K.parse_scenes(js), {"duration": 2, "note": "// kept"})

    def test_only_an_instruction_to_comment_is_an_ask(self):
        def asks(text):
            out = script(script=text, ask={"type": "comment-keyword", "line": text})
            return [f for f in run_script(out)["failures"] if "asks in the script" in f]
        self.assertEqual(asks("I read every comment. Comment PDF and I'll send it."), [])
        self.assertEqual(asks("The comment section was wild. Comment PDF and I'll send it."), [])
        for second in ('Comment "pdf" now.', "Comment 'pdf' now.", "Comment below.", "Comment down there.",
                       "Comment the word pdf.", "comment your pick.", "Comment: PDF."):
            self.assertEqual(len(asks("Comment PDF and I'll send it. " + second)), 1, second)

    def test_keyword_must_be_a_whole_word(self):
        out = script(keyword="AI", script="I said it saves a day. Comment below and I send the list.",
                     ask={"type": "comment-keyword", "line": "Comment below and I send the list."})
        self.assertIn("keyword AI must be the ask and be said in the video", run_script(out)["failures"])
        ok = script(keyword="AI", script="This ai tool saves a day. Comment AI and I send the list.",
                    ask={"type": "comment-keyword", "line": "Comment AI and I send the list."})
        self.assertEqual(run_script(ok)["failures"], [])

    def test_the_posts_own_keyword_is_an_ask_in_any_case(self):
        for second in ("comment pdf.", "Comment Pdf now."):
            out = script(script="Comment PDF and I'll send it. " + second,
                         ask={"type": "comment-keyword", "line": "Comment PDF and I'll send it."})
            self.assertIn("2 asks in the script (one ask per post)", run_script(out)["failures"], second)
        self.assertEqual(run_script(script(script="I comment pdfs all day. Comment PDF and I send the list."))
                         ["failures"], [])

    def test_caption_must_hold_the_keyword_as_a_whole_word(self):
        post = {"keyword": "AI", "hashtags": ["#a", "#b", "#c"], "targets": [{"target": "instagram.reel"}]}
        out = {"goal": "lead", "keyword": "AI"}
        fails = K.check_package(dict(post, caption="I said wait"), out, [], CFG)["failures"]
        self.assertEqual(fails, ["caption does not ask for AI"])
        self.assertTrue(K.check_package(dict(post, caption="Comment ai for it"), out, [], CFG)["ok"])

    def test_only_an_audio_file_borrows_the_container_rate(self):
        fmt = {"bit_rate": "128000"}
        audio = {"codec_type": "audio"}
        cover = {"codec_type": "video", "disposition": {"attached_pic": 1}}
        for streams in ([audio], [audio, cover]):
            self.assertEqual(K.parse_ffprobe({"streams": streams, "format": fmt})["audio_kbps"], 128)
        video = K.parse_ffprobe({"streams": [{"codec_type": "video"}, audio], "format": fmt})
        self.assertIsNone(video["audio_kbps"])
        res = K.check_media(video, "voice", CFG)
        self.assertEqual((res["failures"], res["facts"]["bitrate"]), ([], None))


class OtherChecks(unittest.TestCase):
    def test_parse_boxes_from_specs(self):
        self.assertEqual(K.parse_box(SPEC, "SAFE BOX"), {"x0": 65, "x1": 1015, "y0": 269, "y1": 1248})
        self.assertEqual(K.parse_box(SPEC, "3:4")["y1"], 1680)
        with self.assertRaises(ValueError):
            K.parse_box("nothing", "SAFE BOX")

    def test_public_specs_file_parses(self):
        text = (ROOT / "pipeline" / "specs" / "instagram.md").read_text(encoding="utf-8")
        self.assertEqual(K.parse_box(text, "SAFE BOX")["y0"], 269)
        self.assertEqual(K.parse_box(text, "3:4")["y0"], 240)

    def test_beats(self):
        ok = {"beats": [{"t": 0, "onscreen": "9 free readers"}, {"t": 1.5, "onscreen": "300 pages"},
                        {"t": 4.5, "onscreen": "free"}]}
        self.assertTrue(K.check_beats(ok, CFG)["ok"])
        slow = {"beats": [{"t": 0, "onscreen": "a"}, {"t": 5, "onscreen": "one two three four five six seven"}]}
        fails = " | ".join(K.check_beats(slow, CFG)["failures"])
        self.assertIn("first 3 s", fails)
        self.assertIn("holds 5", fails)
        self.assertIn("over 6 words", fails)

    def test_media_original_vs_chat_copy(self):
        probe = {"streams": [{"codec_type": "video", "width": 1080, "height": 1920, "bit_rate": "16000000",
                              "avg_frame_rate": "30/1"}, {"codec_type": "audio", "bit_rate": "192000"}],
                 "format": {"duration": "31.2", "tags": {"creation_time": "2026-12-20T09:00:00Z"}}}
        facts = K.parse_ffprobe(probe)
        self.assertEqual((facts["fps"], facts["video_kbps"], facts["audio_kbps"]), (30.0, 16000, 192))
        self.assertTrue(K.check_media(facts, "camera", CFG)["ok"])
        copy = dict(facts, width=480, height=848, video_kbps=900, creation_time=None)
        self.assertEqual(len(K.check_media(copy, "camera", CFG)["failures"]), 3)
        voice_note = {"has_audio": True, "audio_kbps": 32}
        self.assertIn("voice-note copy", K.check_media(voice_note, "voice", CFG)["failures"][0])

    def test_ffmpeg_output_parsers(self):
        loud = 'x\n{\n\t"input_i" : "-14.3",\n\t"input_tp" : "-1.6",\n\t"input_lra" : "5"\n}\n'
        self.assertEqual(K.parse_loudnorm(loud), {"I": -14.3, "TP": -1.6})
        self.assertEqual(K.parse_ssim("[Parsed_ssim_1] SSIM Y:0.95 All:0.931 (11.6)"), 0.931)
        sil = "silence_start: 1.2\nsilence_end: 1.9 | silence_duration: 0.7\nsilence_start: 30.0"
        self.assertEqual(K.parse_intervals(sil, "silence"), [(1.2, 1.9), (30.0, None)])
        self.assertEqual(K.parse_peak("max_volume: -0.4 dB"), -0.4)

    def test_align_lists_silences_and_fails_on_clipping(self):
        res = K.check_align({"words": [{"text": "a"}], "match": 0.9, "wer": 0.1}, [(1.0, 1.6), (2.0, 2.1)], 0.0, CFG)
        self.assertEqual(res["facts"]["silences"], [(1.0, 1.6)])
        self.assertIn("clips", res["failures"][0])

    def test_storyboard_safe_box_and_pace(self):
        safe = K.parse_box(SPEC, "SAFE BOX")
        rects = {"0.5": [{"id": "cap", "kind": "caption", "x": 100, "y": 300, "w": 800, "h": 120}],
                 "6.0": [{"id": "cap", "kind": "caption", "x": 100, "y": 1200, "w": 800, "h": 120},
                         {"id": "bg", "kind": "shape", "x": 0, "y": 0, "w": 1080, "h": 1920}]}
        res = K.check_storyboard(rects, [1.0, 2.5, 4.0, 9.0], 12.0, safe, CFG)
        self.assertEqual(res["failures"], ["cap leaves the safe box at 6.00 s", "the frame holds 5.0 s without a change (max 4.0)"])

    def test_render(self):
        facts = {"width": 1080, "height": 1920, "fps": 30.0, "duration": 38.0}
        good = K.check_render(facts, {"I": -14.2, "TP": -1.5}, {1.0: 0.97}, [], [], CFG, 30)
        self.assertTrue(good["ok"])
        bad = K.check_render(dict(facts, duration=50.0, fps=60.0), {"I": -9.0, "TP": 0.2}, {1.0: 0.5},
                             [(3.0, 8.0)], [(0.0, 0.8)], CFG, 30)
        self.assertEqual(len(bad["failures"]), 7)
        mute = K.check_render(facts, None, {}, [], [], CFG, 30)                # E16: a failure, not a crash
        self.assertEqual(mute["failures"], ["no audio track in the render"])
        self.assertEqual(K.render_fix(mute["failures"]), "remix")
        self.assertEqual(K.render_fix(bad["failures"]), "rewind:storyboard")
        self.assertIsNone(K.render_fix([]))
        self.assertEqual(K.render_fix(["something odd"]), "owner")

    def test_storyboard_without_probe_and_duration_mismatch(self):           # E2 / E8
        safe = K.parse_box(SPEC, "SAFE BOX")
        res = K.check_storyboard(None, [0.5, 2.0, 4.0, 7.0], 9.0, safe, CFG, scenes_duration=12.0)
        self.assertFalse(res["facts"]["boxes_measured"])
        self.assertEqual(res["failures"], ["scenes duration 12.0 s differs from the voice 9.00 s"])

    def test_pace_and_duration_come_from_files(self):                          # E8 / E16
        scenes_js = ('/* example */\nwindow.SCENES = {"duration": 9, "shots": [{"a": 0, "b": 3, "cards": [{"at": 0.1}]},'
                     ' {"a": 3, "b": 9, "cards": [{"at": 0.2, "out": 2}]}], "phrases": [[{"w": "Hi", "s": 0.5}]]};\n')
        with tempfile.TemporaryDirectory() as d:
            sb = Path(d) / "video"
            (sb / "assets").mkdir(parents=True)
            (sb / "assets" / "scenes.js").write_text(scenes_js, encoding="utf-8")
            (sb / "index.html").write_text('<div id="root" data-start="0" data-duration="1"></div>', encoding="utf-8")
            words = Path(d) / "words.json"
            words.write_text(json.dumps({"mode": "phrase", "lines": [{"text": "a", "start": 0, "end": 8.8}]}))
            scenes, dur = K.storyboard_inputs(sb, {"words": str(words)}, CFG)
            self.assertEqual((scenes["duration"], dur), (9, 8.8))
            self.assertEqual(K.scene_changes(scenes), [0, 0.1, 0.5, 3, 3.2, 5])
            self.assertIn('data-duration="9"', (sb / "index.html").read_text(encoding="utf-8"))
        with self.assertRaises(ValueError):
            K.parse_scenes("window.SCENES = {shots: []};")                    # not JSON: refused

    def test_chrome_probe_output_feeds_the_storyboard_check(self):            # E2: one probe schema
        items = [{"id": "caption", "kind": "caption", "x": 90, "y": 1060, "w": 900, "h": 180, "font_px": 64},
                 {"id": "card-1", "kind": "card", "x": 90, "y": 380, "w": 900, "h": 420, "font_px": 44}]
        dom = '<html><pre id="probe">' + json.dumps(items).replace('"', "&quot;") + "</pre></html>"
        with mock.patch.object(K.subprocess, "run", return_value=mock.Mock(stdout=dom, returncode=0)):
            rects = K.chrome_rects("chrome", "index.html", 1.5)
        res = K.check_storyboard({"1.5": rects}, [0.1, 2.0, 4.0, 6.0], 8.0, K.parse_box(SPEC, "SAFE BOX"), CFG)
        self.assertEqual(res["failures"], [])
        with self.assertRaises(ValueError):
            K.parse_probe([{"id": "x", "kind": "shape", "x": 0, "y": 0, "w": 1, "h": 1, "font_px": 1}])

    def test_cover_crop_and_size(self):
        crop = K.parse_box(SPEC, "3:4")
        rects = [{"id": "title", "kind": "text", "x": 80, "y": 300, "w": 900, "h": 200, "font_px": 120},
                 {"id": "tag", "kind": "text", "x": 80, "y": 1700, "w": 300, "h": 40, "font_px": 24}]
        fails = K.check_cover(rects, crop, CFG)["failures"]
        self.assertEqual(fails, ["tag is cut by the 3:4 grid crop", "tag is 8 px in the grid (min 12): make it bigger"])

    def test_package_matches_script(self):
        post = {"caption": "Comment PDF for the list", "keyword": "PDF", "hashtags": ["#a", "#b", "#c"],
                "dm": {"keyword": "PDF"}, "targets": [{"target": "instagram.reel"}]}
        self.assertTrue(K.check_package(post, {"goal": "lead", "keyword": "PDF"}, [], dict(CFG, dm_route="x"))["ok"])
        fails = K.check_package(dict(post, keyword="LIST", dm=None), {"goal": "lead", "keyword": "PDF"}, [],
                                dict(CFG, dm_route="x"))["failures"]
        self.assertEqual(len(fails), 2)
        demo = dict(post, dm=None)                                         # G3: a demo never has a DM
        self.assertTrue(K.check_package(demo, {"goal": "lead", "keyword": "PDF"}, [], dict(CFG, dm_route="x"),
                                        workflow="demo")["ok"])
        self.assertFalse(K.check_package(demo, {"goal": "lead", "keyword": "PDF"}, [], dict(CFG, dm_route="x"))["ok"])

    @unittest.skipUnless(env.find_tool("ffmpeg") and env.find_tool("ffprobe"), "ffmpeg not installed")
    def test_ffprobe_and_loudness_on_a_generated_clip(self):
        with tempfile.TemporaryDirectory() as d:
            clip = Path(d) / "c.mp4"
            subprocess.run([env.tool("ffmpeg"), "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=size=1080x1920:rate=30:d=2",
                            "-f", "lavfi", "-i", "sine=frequency=440:duration=2", "-shortest", str(clip)], check=True)
            facts = K.ffprobe(clip)
            self.assertEqual((facts["width"], facts["height"], facts["fps"]), (1080, 1920, 30.0))
            self.assertIn("I", K.loudness(clip))

    @unittest.skipUnless(env.find_tool("ffmpeg"), "ffmpeg not installed")
    def test_detect_ssim_and_peak_wrappers_on_a_generated_clip(self):
        with tempfile.TemporaryDirectory() as d:
            clip, still = Path(d) / "c.mp4", Path(d) / "s.png"
            ffmpeg = [env.tool("ffmpeg"), "-v", "error", "-y"]
            subprocess.run(ffmpeg + ["-f", "lavfi", "-i", "color=c=black:size=108x192:rate=10:d=6",
                                     "-f", "lavfi", "-i", "anullsrc=d=6", "-shortest", str(clip)], check=True)
            subprocess.run(ffmpeg + ["-i", str(clip), "-frames:v", "1", str(still)], check=True)
            for kind in ("black", "freeze", "silence"):
                self.assertEqual(K.intervals(clip, kind, CFG)[0][0], 0.0, kind)
            self.assertGreater(K.ssim_at(clip, 1.0, still), 0.99)
            self.assertLess(K.peak(clip), -60)

    @unittest.skipUnless(env.find_tool("ffmpeg"), "ffmpeg not installed")
    def test_the_dark_background_is_not_black_but_black_is(self):               # sos-select round 3, B2
        with tempfile.TemporaryDirectory() as d:
            for name, colour, black in (("dark", "0x0f1115", False), ("black", "black", True)):
                clip = Path(d) / f"{name}.mp4"
                # a small white box stands for a short caption (under 2% of the picture); video-range H.264
                vf = "drawbox=x=40:y=130:w=20:h=3:color=white:t=fill" if not black else "null"
                subprocess.run([env.tool("ffmpeg"), "-v", "error", "-y", "-f", "lavfi", "-i",
                                f"color=c={colour}:size=108x192:rate=30:d=1", "-vf", vf, "-c:v", "libx264",
                                "-pix_fmt", "yuv420p", str(clip)], check=True, timeout=120)
                self.assertEqual(bool(K.intervals(clip, "black", CFG)), black, name)

    @unittest.skipUnless(env.find_tool("ffmpeg"), "ffmpeg not installed")
    def test_a_failed_ffmpeg_run_is_an_error_never_a_pass(self):
        for call in (lambda p: K.intervals(p, "black", CFG), K.peak, K.loudness):
            with self.assertRaises(OSError):
                call("no-such-file.mp4")

    def test_missing_tool_is_a_machine_error_not_a_failed_check(self):        # E10
        with tempfile.TemporaryDirectory() as d:
            cfg = dict(CFG, ffmpeg_dir=d)
            with self.assertRaises(env.ToolMissing):
                K.run("media", {"media": {"path": "a.mov", "kind": "camera"}}, {"id": "j", "data": {}}, cfg, ROOT)

    def test_no_voice_length_is_a_clear_error(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "assets").mkdir()
            (Path(d) / "assets" / "scenes.js").write_text('window.SCENES = {"duration": 9};', encoding="utf-8")
            (Path(d) / "index.html").write_text('<div id="root" data-duration="1"></div>', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "voice length"):
                K.storyboard_inputs(d, {}, CFG)


if __name__ == "__main__":
    unittest.main()
