import importlib.util, json, re, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KIT = ROOT / ".claude" / "skills" / "sos-select" / "kit"


def load(name):
    spec = importlib.util.spec_from_file_location(name, KIT / f"{name}.py")
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
    return mod


stt, words, stills = load("stt"), load("words"), load("stills")
_AUDIO_DIR = tempfile.TemporaryDirectory()
AUDIO = str(Path(_AUDIO_DIR.name) / "voice.wav")
Path(AUDIO).write_bytes(b"RIFFxxxx")
sys.path.insert(0, str(ROOT))
from tools.pipeline import checks as K          # noqa: E402  (the repo's checks read what the kit writes)
from tools.pipeline import env                  # noqa: E402
from tools.pipeline.align import spread_lines   # noqa: E402
from tools.pipeline.config import DEFAULTS      # noqa: E402


class _W:  # faster-whisper shapes
    def __init__(self, word, start, end): self.word, self.start, self.end = word, start, end


class _S:
    def __init__(self, text, start, end, ws): self.text, self.start, self.end, self.words = text, start, end, ws


class Stt(unittest.TestCase):
    def test_scribe_words_are_stripped_and_spacing_dropped(self):
        r = stt.from_scribe({"language_code": "en", "words": [
            {"type": "word", "text": " Hi", "start": 0, "end": 0.3},
            {"type": "spacing", "text": " ", "start": 0.3, "end": 0.31},
            {"type": "word", "text": "there ", "start": 0.31, "end": 0.6}]})
        self.assertEqual([w["text"] for w in r["words"]], ["Hi", "there"])
        self.assertEqual(r["engine"], "elevenlabs")

    def test_scribe_segments_come_from_pauses_and_sentence_ends(self):         # E4
        r = stt.from_scribe({"language_code": "xx", "words": [
            {"type": "word", "text": "one", "start": 0.0, "end": 0.4}, {"type": "word", "text": "two.", "start": 0.5, "end": 0.9},
            {"type": "word", "text": "three", "start": 1.0, "end": 1.3}, {"type": "word", "text": "four", "start": 2.0, "end": 2.4}]})
        self.assertEqual([(g["text"], g["start"], g["end"]) for g in r["segments"]],
                         [("one two.", 0.0, 0.9), ("three", 1.0, 1.3), ("four", 2.0, 2.4)])

    def test_translated_captions_on_a_scribe_response(self):                   # E4: caption lines timed by speech
        r = stt.from_scribe({"words": [{"type": "word", "text": w, "start": i * 0.5, "end": i * 0.5 + 0.4}
                                       for i, w in enumerate(["a", "b", "c.", "d", "e", "f"])]})
        lines = spread_lines(["First caption line", "Second line"], r["segments"])
        self.assertEqual(lines[0]["start"], 0.0)
        self.assertEqual(lines[-1]["end"], 2.9)
        self.assertLessEqual(lines[0]["end"], lines[1]["start"])

    def test_auto_falls_back_to_script_timing_with_needs_yes(self):            # E26
        import os
        from unittest import mock
        old = os.environ.pop("ELEVENLABS_API_KEY", None)
        try:
            with mock.patch.object(stt, "whisper", side_effect=stt.SttError("faster-whisper not installed")):
                r = stt.transcribe(AUDIO, "auto", script="one two three", duration=3.0)
                self.assertTrue(r["needs_yes"])
                self.assertEqual(r["words"][-1]["end"], 3.0)
                with self.assertRaises(stt.SttError):
                    stt.transcribe(AUDIO, "auto")                              # no script: no silent guess
        finally:
            if old is not None:
                os.environ["ELEVENLABS_API_KEY"] = old

    def test_whisper_words_are_stripped(self):
        r = stt.from_whisper([_S(" Hi there", 0, 1, [_W(" Hi", 0, .4), _W(" there", .4, 1)])], "en")
        self.assertEqual([w["text"] for w in r["words"]], ["Hi", "there"])
        self.assertEqual(r["segments"][0]["text"], "Hi there")

    def test_words_from_text_even_timing(self):
        r = stt.from_text("one two three four", 2.0)
        self.assertEqual(r["words"][-1]["end"], 2.0)
        self.assertEqual(r["words"][1]["start"], 0.5)
        with self.assertRaises(stt.SttError):
            stt.from_text("", 2)

    def test_elevenlabs_engine_never_falls_back(self):
        import os
        old = os.environ.pop("ELEVENLABS_API_KEY", None)
        try:
            with self.assertRaises(stt.SttError):
                stt.transcribe(AUDIO, "elevenlabs")
        finally:
            if old is not None:
                os.environ["ELEVENLABS_API_KEY"] = old

    def test_unknown_engine(self):
        with self.assertRaises(stt.SttError):
            stt.transcribe(AUDIO, "none")

    def test_cli_words_from_text(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "s.txt"; p.write_text("\ufeffa b", encoding="utf-8")
            out = subprocess.run([sys.executable, str(KIT / "stt.py"), "--words-from-text", str(p), "--duration", "1"],
                                 capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(out.returncode, 0, out.stdout)
            self.assertEqual(len(json.loads(out.stdout)["words"]), 2)


class Words(unittest.TestCase):
    def ws(self, *toks):
        return [{"w": t, "s": i * .3, "e": i * .3 + .25} for i, t in enumerate(toks)]

    def test_whole_word_replace_keeps_punctuation(self):
        out = words.apply_fix(self.ws("try", "chat", "gpt,", "chatgptx"), {"replace": {"chat gpt": "ChatGPT"}})
        self.assertEqual([w["w"] for w in out], ["try", "ChatGPT,", "chatgptx"])
        self.assertEqual(out[1]["e"], self.ws("a", "b", "c")[2]["e"])

    def test_drop_and_glue(self):
        out = words.apply_fix(self.ws("um", "Note", "book", "LM"), {"drop": ["um"], "glue": [["Note", "book"]]})
        self.assertEqual([w["w"] for w in out], ["Notebook", "LM"])

    def test_accepts_align_words_without_type(self):
        got = words.load_words({"words": [{"text": " hi ", "start": 0, "end": 1}]})
        self.assertEqual(got, [{"w": "hi", "s": 0.0, "e": 1.0}])

    def test_phrases_break_on_sentence_end_and_one_box_each(self):
        ph = words.mark_boxes(words.phrases(self.ws("free", "tools.", "free", "free")), ["free"])
        self.assertEqual([[w["w"] for w in p] for p in ph], [["free", "tools."], ["free", "free"]])
        self.assertEqual(sum("box" in w for w in ph[1]), 1)

    def test_phrase_mode_for_translated_captions(self):
        ph = words.phrase_mode({"lines": [{"text": "Three free tools", "start": 0, "end": 1.5}, {"text": " ", "start": 2, "end": 3}]})
        self.assertEqual(ph, [[{"w": "Three free tools", "s": 0.0, "e": 1.5}]])


class Stills(unittest.TestCase):
    def test_still_command_is_absolute_labelled_and_waits(self):               # E17
        cmd = stills.still_cmd("chrome", KIT / "index.html", 1.5, "o.png", 't=1.5 "that read PDFs"')
        self.assertIn("index.html?t=1.5&label=", cmd[-1])
        self.assertIn("--window-size=1080,1920", cmd)
        self.assertIn("--virtual-time-budget=5000", cmd)
        shot = next(c for c in cmd if c.startswith("--screenshot="))
        self.assertTrue(Path(shot.split("=", 1)[1]).is_absolute())

    def test_tile_label_from_scenes(self):                                    # E26: critic sees what is said
        sc = {"phrases": [[{"w": "Ask", "s": 0.2}, {"w": "anything", "s": 0.5}], [{"w": "300", "s": 3.1}]]}
        self.assertEqual(stills.label(sc, 1.5), 't=1.5 "Ask anything"')
        self.assertEqual(stills.label(sc, 0.0), "t=0")

    def test_tile_command_pads_to_a_full_grid(self):                          # E17
        cmd = stills.tile_cmd(["a.png", "b.png", "c.png", "d.png"], "c.png", 3)
        self.assertEqual(cmd.count("color=c=black:s=1080x1920:d=1"), 2)        # 4 stills + 2 black = 3 x 2
        chain = cmd[cmd.index("-filter_complex") + 1]
        self.assertIn("xstack=inputs=6:layout=0_0|360_0|720_0|0_640|360_640|720_640", chain)
        self.assertTrue(Path(cmd[-1]).is_absolute())

# ---------- the controller's notes ----------
import io, os, struct, urllib.error                                # noqa: E402
from contextlib import redirect_stderr, redirect_stdout           # noqa: E402
from unittest import mock                                         # noqa: E402

from tools.pipeline import align, text                            # noqa: E402

_ENV = mock.patch.dict(os.environ)
_NET = mock.patch("urllib.request.urlopen", side_effect=AssertionError("a test tried to use the network"))


def setUpModule():                     # no test may reach the real API (it costs credits)
    _ENV.start()
    os.environ.pop("ELEVENLABS_API_KEY", None)
    _NET.start()


def tearDownModule():
    _NET.stop()
    _ENV.stop()


FAKE_KEY = "fake-key-for-tests-0123456789"
KUTTI, VIDEO, DUNIYA = "കുട്ടി", "വീഡിയോ", "दुनिया"      # each ends in a vowel sign


def ws(*toks):
    return [{"w": t, "s": i * .3, "e": i * .3 + .25} for i, t in enumerate(toks)]


class OneWordRule(unittest.TestCase):                                        # note 1
    def test_compare_key_is_the_pipeline_norm(self):
        for w in ["Hello,", "don't", "\"Q&A\"", "C++", "50%", "—", "Straße!", "cafe\u0301.",
                  KUTTI + ",", "(" + VIDEO + ")", "അവന്\u200d", "ക\u200cഷ", DUNIYA + "।", "हिन्दी?", "१२३"]:
            self.assertEqual(words.key(w), text.norm(w), repr(w))

    def test_split_keeps_vowel_signs_and_joiners_in_the_core(self):
        self.assertEqual(words.split_word("“" + KUTTI + "”,"), ("“", KUTTI, "”,"))
        self.assertEqual(words.split_word("അവന്\u200d,"), ("", "അവന്\u200d", ","))
        self.assertEqual(words.split_word("..."), ("...", "", ""))

    def test_replace_drop_and_box_on_words_ending_in_a_vowel_sign(self):
        for word in (KUTTI, VIDEO, DUNIYA):
            out = words.apply_fix(ws("a", word + ",", "b"), {"replace": {word: "X"}})
            self.assertEqual([w["w"] for w in out], ["a", "X,", "b"], word)
            out = words.apply_fix(ws("a", word + ",", "b"), {"drop": [word]})
            self.assertEqual([w["w"] for w in out], ["a", "b"], word)
            ph = words.mark_boxes([ws("a", word + ",")], [word])
            self.assertEqual([("box" in w) for w in ph[0]], [False, True], word)
            self.assertEqual(ph[0][1]["w"], word + ",")

    def test_a_bare_consonant_does_not_match_the_word_with_its_vowel_sign(self):
        out = words.apply_fix(ws(KUTTI), {"drop": [KUTTI[:-1]]})
        self.assertEqual(len(out), 1)

    def test_punctuation_only_fix_entries_change_nothing(self):
        src = ws("a", "—", "&", "b")
        fix = {"drop": ["—"], "replace": {"": "X", "&": "and"}, "glue": [["—", "&"]]}
        self.assertEqual(words.apply_fix(src, fix), src)
        with redirect_stderr(io.StringIO()):
            self.assertFalse(any("box" in w for w in words.mark_boxes([ws("—", "a")], ["&"])[0]))


class Length(unittest.TestCase):                                             # note 2
    def test_marks_and_format_characters_are_not_counted(self):
        self.assertEqual(words.visible_len(KUTTI), sum(c in "കട" for c in KUTTI))
        self.assertEqual(words.visible_len("ab\u200dc d"), 5)
        toks = [KUTTI] * 3
        limit = words.visible_len(" ".join(toks))
        self.assertGreater(len(" ".join(toks)), limit)
        self.assertEqual(len(words.phrases(ws(*toks), max_chars=limit)), 1)
        self.assertEqual(len(words.phrases(ws(*toks), max_chars=limit - 1)), 2)


class SentenceEnd(unittest.TestCase):                                        # note 3
    ENDS = ["a.", "a?", "a!", "a।", "a॥", "a…", "a؟", "a。", 'done."', "done.'", "done?”", "done!)", "done.]»"]
    OPEN = ["a", "a,", '"', "(a)", "3.5", ""]

    def test_one_constant_in_both_files(self):
        self.assertEqual(stt.SENTENCE_END, words.SENTENCE_END)
        for mod in (stt, words):
            for t in self.ENDS:
                self.assertTrue(mod.ends_sentence(t), t)
            for t in self.OPEN:
                self.assertFalse(mod.ends_sentence(t), t)

    def test_phrases_and_segments_both_break(self):
        for end in ('done."', DUNIYA + "।"):
            self.assertEqual(len(words.phrases(ws(end, "next"))), 2, end)
            segs = stt.segments_from_words([{"text": end, "start": 0, "end": .3}, {"text": "next", "start": .4, "end": .6}])
            self.assertEqual(len(segs), 2, end)
            self.assertEqual(segs[0]["words"], 1)          # note 6: a count, not a list


class _Resp(io.BytesIO):
    pass


class Scribe(unittest.TestCase):                                             # notes 4, 5
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.audio = Path(d.name) / "Owner Name ü.wav"
        self.audio.write_bytes(b"RIFFxxxx")

    def test_the_owners_file_name_is_never_sent(self):
        body, _ = stt._multipart({"model_id": "m"}, "file", self.audio)
        self.assertIn(b'filename="audio.wav"', body)
        self.assertNotIn(b"Owner", body)

    def test_an_odd_suffix_is_dropped(self):
        for name, sent in (("x.wäv", "audio"), ("x.MP3", "audio.MP3"), ("noext", "audio")):
            p = self.audio.with_name(name)
            p.write_bytes(b"1")
            self.assertIn(f'filename="{sent}"\r\n'.encode(), stt._multipart({}, "file", p)[0])

    def test_request_fields_and_answer(self):
        answer = {"language_code": "en", "words": [{"type": "word", "text": "hi", "start": 0, "end": 1}]}
        with mock.patch("urllib.request.urlopen", return_value=_Resp(json.dumps(answer).encode())) as up:
            r = stt.scribe(self.audio, "scribe_v2", "en", key=FAKE_KEY)
        self.assertEqual(r["words"][0]["text"], "hi")
        req = up.call_args[0][0]
        for part in (b'name="model_id"\r\n\r\nscribe_v2', b'name="timestamps_granularity"\r\n\r\nword',
                     b'name="tag_audio_events"\r\n\r\nfalse', b'name="language_code"\r\n\r\nen'):
            self.assertIn(part, req.data)

    def error_for(self, exc):
        with mock.patch("urllib.request.urlopen", side_effect=exc):
            with self.assertRaises(stt.SttError) as cm:
                stt.scribe(self.audio, "scribe_v2", key=FAKE_KEY)
        return str(cm.exception)

    def test_http_error_shows_status_and_200_characters_never_the_key(self):
        body = ("quota_exceeded " + FAKE_KEY + "\n" + "z" * 500).encode()
        msg = self.error_for(urllib.error.HTTPError(stt.SCRIBE_URL, 401, "Unauthorized", {}, io.BytesIO(body)))
        self.assertIn("HTTP 401", msg)
        self.assertIn("quota_exceeded", msg)
        self.assertNotIn(FAKE_KEY, msg)
        self.assertNotIn("\n", msg)
        self.assertEqual(msg.count("z"), stt.ERROR_BODY_CHARS - len("quota_exceeded *** "))

    def test_other_errors_never_show_the_key(self):
        self.assertNotIn(FAKE_KEY, self.error_for(ValueError(f"Invalid header value {FAKE_KEY}")))

    def test_a_key_with_a_line_break_is_refused_without_showing_it(self):
        with self.assertRaises(stt.SttError) as cm:
            stt.scribe(self.audio, "m", key="secretpart\nrest")
        self.assertNotIn("secretpart", str(cm.exception))

    def test_words_without_times_are_dropped(self):
        r = stt.from_scribe({"words": [{"type": "word", "text": "a", "start": None, "end": None},
                                       {"type": "word", "text": "b", "start": 1, "end": None},
                                       {"type": "word", "text": None, "start": 1, "end": 2},
                                       {"type": "word", "text": "c"},
                                       {"type": "word", "text": "d", "start": 2, "end": 3}]})
        self.assertEqual([w["text"] for w in r["words"]], ["d"])
        self.assertEqual(words.load_words({"words": [{"text": "a", "start": None, "end": None}]}), [])


class Engines(unittest.TestCase):                                            # note 6
    def test_auto_reports_the_scribe_failure_on_stderr_and_uses_whisper(self):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.dict(os.environ, {"ELEVENLABS_API_KEY": FAKE_KEY}), \
                mock.patch.object(stt, "scribe", side_effect=stt.SttError("quota")), \
                mock.patch.object(stt, "whisper", return_value={"engine": "whisper"}), \
                redirect_stdout(out), redirect_stderr(err):
            self.assertEqual(stt.transcribe(AUDIO, "auto")["engine"], "whisper")
        self.assertEqual(out.getvalue(), "")
        self.assertIn("quota", err.getvalue())

    def test_a_broken_whisper_is_an_stt_error_so_auto_can_fall_back(self):
        fake = mock.Mock()
        fake.WhisperModel.side_effect = RuntimeError("cannot download the model")
        with mock.patch.dict(sys.modules, {"faster_whisper": fake}), redirect_stderr(io.StringIO()):
            with self.assertRaisesRegex(stt.SttError, "cannot download"):
                stt.whisper(AUDIO)
            self.assertTrue(stt.transcribe(AUDIO, "auto", script="a b", duration=1.0)["needs_yes"])

    def test_align_calls_the_kit_in_this_order(self):
        cfg = {"stt": "auto", "scribe_model": "sm", "whisper_model": "wm", "speech_language": "xx"}
        with mock.patch.object(stt, "whisper", return_value={"ok": 1}) as wh:
            self.assertEqual(align.transcribe(stt, AUDIO, cfg, "a b", 2.0), {"ok": 1})
        wh.assert_called_once_with(AUDIO, "wm", "xx")


class Label(unittest.TestCase):                                              # note 9
    SC = {"phrases": [[{"w": "one", "s": 0.0, "e": 0.5}], [{"w": "two", "s": 3.0, "e": 3.4}],
                      [{"w": "three", "s": 4.0, "e": 4.4}]]}

    def test_a_hidden_caption_is_not_claimed(self):
        self.assertEqual(stills.label(self.SC, 1.2), 't=1.2 "one"')      # held 0.8 s after its last word
        self.assertEqual(stills.label(self.SC, 1.4), "t=1.4")            # next one is far: hidden
        self.assertEqual(stills.label(self.SC, 3.9), 't=3.9 "two"')      # short gap: stays
        self.assertEqual(stills.label(self.SC, 5.3), "t=5.3")            # after the last one
        self.assertEqual(stills.label({"phrases": []}, 1), "t=1")


class Captions(unittest.TestCase):
    def test_translated_words_json_is_read_as_lines(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "words.json"
            p.write_text(json.dumps({"mode": "phrase", "lines": [{"text": "A line", "start": 0, "end": 1}],
                                     "words": [{"start": 0, "end": 1, "words": 3}]}), encoding="utf-8")
            out = io.TextIOWrapper(io.BytesIO(), encoding="utf-8")
            with redirect_stdout(out):
                self.assertEqual(words.main([str(p)]), 0)
            out.flush()
            self.assertEqual(json.loads(out.buffer.getvalue())["phrases"], [[{"w": "A line", "s": 0.0, "e": 1.0}]])


def png_header(w, h):
    return b"\x89PNG\r\n\x1a\n" + struct.pack(">I4sII", 13, b"IHDR", w, h) + b"\x08\x02\0\0\0" + b"\0" * 4


class _StillsDir(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = Path(d.name)
        self.video, self.out = self.dir / "video", self.dir / "stills"
        (self.video / "assets").mkdir(parents=True)
        (self.video / "index.html").write_text("<html></html>", encoding="utf-8")
        self.scenes('// a comment\nwindow.SCENES = {"phrases": []};\n')
        self.calls = []

    def scenes(self, js):
        (self.video / "assets" / "scenes.js").write_text(js, encoding="utf-8")

    def tool(self, size=(1080, 1920), code=0, err=b"", write=True, boom=None):
        def run(cmd, **kw):
            self.calls.append((cmd, kw))
            if boom:
                raise boom
            if err:
                kw["stderr"].write(err)
            if write:
                shot = next((c.split("=", 1)[1] for c in cmd if c.startswith("--screenshot=")), None)
                Path(shot or cmd[-1]).write_bytes(png_header(*size))
            return subprocess.CompletedProcess(cmd, code)
        return run

    def main(self, run=None, times="0.5,1"):
        out, err = io.StringIO(), io.StringIO()
        argv = [str(self.video), str(self.out), "--times", times, "--chrome", "chrome-x", "--ffmpeg", "ffmpeg-x"]
        with mock.patch.object(stills.subprocess, "run", run or self.tool()), \
                redirect_stdout(out), redirect_stderr(err):
            code = stills.main(argv)
        return code, out.getvalue(), err.getvalue()

    def assertOneLine(self, code, err, *parts):
        self.assertEqual(code, 2, err)
        self.assertEqual(len(err.strip().splitlines()), 1, err)
        for part in parts:
            self.assertIn(part, err)


class StillsRun(_StillsDir):                                                 # notes 7, 8
    def test_good_run_prints_json_and_every_call_has_a_time_limit(self):
        code, out, err = self.main()
        self.assertEqual(code, 0, err)
        res = json.loads(out)
        self.assertEqual([s["t"] for s in res["stills"]], [0.5, 1.0])
        self.assertTrue(res["contact"].endswith("contact.png"))
        self.assertEqual([kw["timeout"] for _, kw in self.calls], [120, 120, 120])

    def test_timeout(self):
        code, _, err = self.main(self.tool(boom=subprocess.TimeoutExpired("chrome-x", 120)))
        self.assertOneLine(code, err, "Chrome", "120 s")

    def test_tool_that_cannot_start(self):
        code, _, err = self.main(self.tool(boom=FileNotFoundError("no such file")))
        self.assertOneLine(code, err, "Chrome", "no such file")

    def test_failure_shows_the_last_stderr_line(self):
        code, _, err = self.main(self.tool(code=21, err=b"first\nlast words\n\n"))
        self.assertOneLine(code, err, "Chrome", "exit 21", "last words")
        self.assertNotIn("first", err)

    def test_an_old_still_and_sheet_do_not_count_as_written(self):
        self.out.mkdir()
        for name in ("still-00.png", "contact.png"):
            (self.out / name).write_bytes(png_header(1080, 1920))
        code, _, err = self.main(self.tool(write=False, err=b"gpu trouble\n"))
        self.assertOneLine(code, err, "wrote no file", "gpu trouble")
        self.assertFalse((self.out / "still-00.png").exists())
        self.assertFalse((self.out / "contact.png").exists())

    def test_a_still_of_the_wrong_size(self):
        code, _, err = self.main(self.tool(size=(1058, 1822)))
        self.assertOneLine(code, err, "1058x1822", "1080x1920")

    def test_ffmpeg_failure(self):
        good, bad = self.tool(), self.tool(code=1, err=b"Invalid argument\n", write=False)
        code, _, err = self.main(lambda cmd, **kw: (bad if cmd[0] == "ffmpeg-x" else good)(cmd, **kw))
        self.assertOneLine(code, err, "FFmpeg", "Invalid argument")

    def test_bad_times(self):
        for times in ("a", "1,,2", "", "nan", "inf", "-1,2"):
            code, _, err = self.main(times=times) if not times.startswith("-") else self.main(times=" " + times)
            self.assertOneLine(code, err, "--times")
        self.assertEqual(self.calls, [])

    def test_missing_index_html(self):
        (self.video / "index.html").unlink()
        code, _, err = self.main()
        self.assertOneLine(code, err, "index.html")

    def test_unreadable_scenes(self):
        for js in ("var x = 1;", "window.SCENES = {nope};", 'window.SCENES = {"phrases": [[{}]]};',
                   'window.SCENES = {"phrases": 5};'):
            self.scenes(js)
            code, _, err = self.main()
            self.assertOneLine(code, err, "scenes.js")
        (self.video / "assets" / "scenes.js").unlink()
        code, _, err = self.main()
        self.assertOneLine(code, err, "scenes.js")
        self.assertEqual(self.calls, [])


class Standalone(unittest.TestCase):                                         # strangers copy the kit
    def test_scripts_run_from_a_copy(self):
        with tempfile.TemporaryDirectory() as d:
            for name in ("stt.py", "words.py", "stills.py"):
                shutil.copy(KIT / name, d)
                out = subprocess.run([sys.executable, str(Path(d) / name), "--help"], capture_output=True,
                                     text=True, encoding="utf-8", cwd=d)
                self.assertEqual(out.returncode, 0, out.stderr)

    def test_stills_loads_from_a_folder_near_the_drive_root(self):
        src = (KIT / "stills.py").read_text(encoding="utf-8")
        ns = {"__name__": "shallow", "__file__": "/stills.py"}
        exec(compile(src, "stills.py", "exec"), ns)
        self.assertFalse(ns["INSIDE_REPO"])


CHROME, FFMPEG = env.find_chrome({}), shutil.which("ffmpeg")


@unittest.skipUnless(CHROME and FFMPEG, "needs Chrome and ffmpeg")
class RealChrome(unittest.TestCase):                                         # note 7
    PAGE = """<!doctype html><html><head><meta charset="utf-8"><style>
html,body{margin:0;width:1080px;height:1920px;overflow:hidden;background:#00f}
#b{position:absolute;left:0;top:1880px;width:1080px;height:40px;background:#f00}</style></head>
<body><div id="b"></div></body></html>"""

    def test_the_bottom_of_a_1920_high_page_is_in_the_still(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            video = Path(d) / "video"
            (video / "assets").mkdir(parents=True)
            (video / "index.html").write_text(self.PAGE, encoding="utf-8")
            (video / "assets" / "scenes.js").write_text('window.SCENES = {"phrases": []};', encoding="utf-8")
            out = subprocess.run([sys.executable, str(KIT / "stills.py"), str(video), str(Path(d) / "out"),
                                  "--times", "0,1", "--chrome", CHROME, "--ffmpeg", FFMPEG],
                                 capture_output=True, text=True, encoding="utf-8", timeout=600)
            self.assertEqual(out.returncode, 0, out.stderr)
            res = json.loads(out.stdout)

            def pixel(png, x, y):
                raw = subprocess.run([FFMPEG, "-loglevel", "error", "-i", png, "-vf", f"format=rgb24,crop=1:1:{x}:{y}",
                                      "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True,
                                     check=True, timeout=120).stdout
                return tuple(raw[:3])
            r, g, b = pixel(res["stills"][0]["png"], 540, 1910)
            self.assertTrue(r > 200 and b < 60, (r, g, b))
            r, g, b = pixel(res["contact"], 540, 635)                # second tile, bottom strip
            self.assertTrue(r > 200 and b < 60, (r, g, b))


# ---------- review 1 ----------
def run_words(argv):
    out, err = io.TextIOWrapper(io.BytesIO(), encoding="utf-8"), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = words.main(argv)
    out.flush()
    return code, out.buffer.getvalue().decode("utf-8"), err.getvalue()


class WordsCli(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = Path(d.name)
        self.good = self.file("w.json", {"words": [{"text": "a", "start": 0, "end": 1}]})
        self.lines = self.file("l.json", {"lines": [{"text": "A line", "start": 0, "end": 1}]})

    def file(self, name, content):
        p = self.dir / name
        p.write_text(content if isinstance(content, str) else json.dumps(content), encoding="utf-8")
        return str(p)

    def assertRefused(self, argv, *parts):
        code, out, err = run_words(argv)
        self.assertEqual((code, out), (2, ""), err)
        self.assertEqual(len(err.strip().splitlines()), 1, err)
        self.assertTrue(err.startswith("words: "), err)
        for part in parts:
            self.assertIn(part, err)

    def test_every_bad_input_is_one_line_and_exit_2(self):                   # item 1
        self.assertRefused([str(self.dir / "no.json")], "no.json")
        for bad in ("{nope", {"x": 1}, {"words": [{"start": 0, "end": 1}]}, {"words": 5}, "5"):
            self.assertRefused([self.file("bad.json", bad)], "bad.json")
        for bad in ({"lines": 5}, {"lines": [{}]}):
            self.assertRefused([self.file("bad.json", bad), "--phrases"], "bad.json")
        for flag in ("--fix", "--boxes"):
            self.assertRefused([self.good, flag, str(self.dir / "no.json")], "no.json")
            self.assertRefused([self.good, flag, self.file("bad.json", "{nope")], "bad.json")
        for bad in ([1], {"glue": [["a"]]}, {"drop": "um"}, {"replace": ["a"]}, {"replace": {"a": 1}}):
            self.assertRefused([self.good, "--fix", self.file("bad.json", bad)], "bad.json")
        for bad in ("5", {"a": 1}, '"free"', [1]):
            self.assertRefused([self.good, "--boxes", self.file("bad.json", bad)], "bad.json")

    def test_fix_and_boxes_are_refused_in_phrase_mode(self):                 # item 8
        fix, boxes = self.file("f.json", {}), self.file("b.json", [])
        translated = self.file("t.json", {"mode": "phrase", "lines": [], "words": []})
        for argv in ([self.lines, "--phrases", "--fix", fix], [self.lines, "--phrases", "--boxes", boxes],
                     [translated, "--boxes", boxes], [translated, "--fix", fix]):
            self.assertRefused(argv, "--fix", "--boxes", "translated")


class Review(unittest.TestCase):
    def fixed(self, toks, **fix):
        return [w["w"] for w in words.apply_fix(ws(*toks), fix)]

    def test_replace_never_doubles_symbols(self):                            # item 2
        for src, dst, tok, want in (("c++", "C++", "C++", "C++"), ("5", "$5", "$5.", "$5."),
                                    ("a.i", "A.I.", "A.I.", "A.I."), ("x", "(X)", "(x),", "(X),"),
                                    ("a.i", "AI", "A.I.", "AI.")):
            self.assertEqual(self.fixed([tok], replace={src: dst}), [want], (src, dst, tok))
        self.assertEqual(self.fixed(["chat", "gpt,"], replace={"chat gpt": "ChatGPT"}), ["ChatGPT,"])

    def test_a_dropped_word_leaves_its_sentence_end(self):                   # item 3
        out = words.apply_fix(ws("I", "agree", "um.", "Next"), {"drop": ["um"]})
        self.assertEqual([[w["w"] for w in p] for p in words.phrases(out)], [["I", "agree."], ["Next"]])
        self.assertEqual(self.fixed(["agree,", "um.", "Next"], drop=["um"]), ["agree.", "Next"])
        self.assertEqual(self.fixed(['"yes', 'um."'], drop=["um"]), ['"yes."'])
        self.assertEqual(self.fixed(["agree!", "um.", "Next"], drop=["um"]), ["agree!", "Next"])
        self.assertEqual(self.fixed(["agree", "um", "um?"], drop=["um"]), ["agree?"])
        self.assertEqual(self.fixed(["agree", "um,", "Next"], drop=["um"]), ["agree", "Next"])
        self.assertEqual(self.fixed(["Um.", "Next"], drop=["um"]), ["Next"])
        src = ws("agree", "um.")
        words.apply_fix(src, {"drop": ["um"]})
        self.assertEqual(src[0]["w"], "agree")                               # the input is not changed

    def test_replace_and_glue_stop_at_a_sentence_end(self):                  # item 7
        self.assertEqual(self.fixed(["chat.", "GPT"], replace={"chat gpt": "ChatGPT"}), ["chat.", "GPT"])
        self.assertEqual(self.fixed(["Note.", "Book"], glue=[["Note", "book"]]), ["Note.", "Book"])

    def boxed(self, toks, entries):
        err = io.StringIO()
        with redirect_stderr(err):
            out = words.mark_boxes(words.phrases(ws(*toks)), entries)
        return [(w["w"], w["box"]) for p in out for w in p if "box" in w], err.getvalue()

    def test_a_box_of_several_words(self):                                   # item 5
        self.assertEqual(self.boxed(["two", "free", "tools,"], ["free tools"]), ([("free", 2)], ""))
        self.assertEqual(self.boxed(["free", "tools"], ["free", "Free Tools"]), ([("free", 2)], ""))
        self.assertEqual(self.boxed(["free", "tools"], ["tools", "free"]), ([("free", 1)], ""))   # one per phrase
        got, err = self.boxed(["free.", "tools"], ["free tools"])            # two phrases: no box can hold it
        self.assertEqual(got, [])
        self.assertEqual(len(err.strip().splitlines()), 1)
        self.assertIn("free tools", err)
        got, err = self.boxed(["free", "tools"], ["free", "paid", "&"])
        self.assertEqual(got, [("free", 1)])
        self.assertEqual(len(err.strip().splitlines()), 2)
        self.assertIn("paid", err)

    def test_scenes_reads_what_the_pipeline_checks_read(self):               # item 6
        def outcome(fn):
            try:
                return ("ok", fn())
            except ValueError:
                return ("refused",)
        inputs = ['window.SCENES = {"duration": 1};',
                  '/* window.SCENES = {duration, shots} */\n// more {x}\nwindow.SCENES = {"duration": 2}\n',
                  'var a = 1;\nwindow.SCENES = {"duration": 3};',
                  'window.SCENES = {"duration": 4}; // after',
                  'window.SCENES = {nope};']
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "assets").mkdir()
            for js in inputs:
                (Path(d) / "assets" / "scenes.js").write_text(js, encoding="utf-8")
                self.assertEqual(outcome(lambda: stills.scenes(d)), outcome(lambda: K.parse_scenes(js)), js)

    def test_a_missing_or_empty_audio_file_stops_every_engine(self):         # item 9
        with tempfile.TemporaryDirectory() as d:
            empty = Path(d) / "empty.wav"
            empty.write_bytes(b"")
            for path in (str(Path(d) / "no.wav"), str(empty), d):
                for engine in ("auto", "whisper", "elevenlabs"):
                    with mock.patch.object(stt, "whisper") as wh, mock.patch.object(stt, "scribe") as sc, \
                            mock.patch.dict(os.environ, {"ELEVENLABS_API_KEY": FAKE_KEY}):
                        with self.assertRaisesRegex(stt.SttError, "missing or empty"):
                            stt.transcribe(path, engine, script="a b", duration=1.0)
                    wh.assert_not_called()
                    sc.assert_not_called()


class StillsConfig(_StillsDir):                                               # item 4
    def config(self, content):
        p = self.dir / "pipeline.json"
        p.write_text(content, encoding="utf-8")
        return mock.patch.dict(os.environ, {"PIPELINE_CONFIG": str(p)})

    def fake_tools(self):
        folder = self.dir / "bin"
        folder.mkdir()
        ext = ".exe" if os.name == "nt" else ""
        paths = [folder / f"my-chrome{ext}", folder / f"ffmpeg{ext}"]
        for p in paths:
            p.write_bytes(b"x")
            p.chmod(0o755)
        return folder, str(paths[0]), str(paths[1])

    def bare(self, *flags):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(stills.subprocess, "run", self.tool()), redirect_stdout(out), redirect_stderr(err):
            code = stills.main([str(self.video), str(self.out), "--times", "1", *flags])
        return code, err.getvalue()

    def test_config_names_both_tools_and_flags_win(self):
        folder, chrome, ffmpeg = self.fake_tools()
        with self.config(json.dumps({"chrome_bin": chrome, "ffmpeg_dir": str(folder)})):
            code, err = self.bare()
            self.assertEqual(code, 0, err)
            self.assertEqual([c[0] for c, _ in self.calls], [chrome, ffmpeg])
            self.calls.clear()
            self.assertEqual(self.bare("--chrome", "c2", "--ffmpeg", "f2")[0], 0)
            self.assertEqual([c[0] for c, _ in self.calls], ["c2", "f2"])

    def test_a_broken_config_is_one_line(self):
        for content in ("{nope", '{"no_such_key": 1}'):
            with self.config(content):
                code, err = self.bare()
            self.assertOneLine(code, err, "config")
        with mock.patch.dict(os.environ, {"PIPELINE_CONFIG": str(self.dir / "gone.json")}):
            code, err = self.bare()
        self.assertOneLine(code, err, "gone.json")

    def test_a_copied_kit_uses_path_only(self):
        ns = {"__name__": "shallow", "__file__": "/stills.py"}
        exec(compile((KIT / "stills.py").read_text(encoding="utf-8"), "stills.py", "exec"), ns)
        with self.config("{nope"), mock.patch("shutil.which", lambda name: f"/p/{name}"):
            self.assertEqual(ns["tool_paths"](None, None), ("/p/chrome", "/p/ffmpeg"))
            self.assertEqual(ns["tool_paths"]("c", None), ("c", "/p/ffmpeg"))

if __name__ == "__main__":
    unittest.main()
