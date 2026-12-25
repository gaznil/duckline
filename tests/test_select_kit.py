import importlib.util, json, re, shutil, subprocess, sys, tempfile, unittest
from html import unescape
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
        self.assertEqual(stills.label(sc, 0.0), 't=0 "Ask anything"')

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
CJK = "\u8fd9\u662f\u4e00\u4e2a\u5f88\u957f\u7684\u53e5\u5b50\u3002\u6ca1\u6709\u7a7a\u683c\u3001\u7ee7\u7eed\u5199"
THAI = "\u0e40\u0e04\u0e23\u0e37\u0e48\u0e2d\u0e07\u0e21\u0e37\u0e2d\u0e2d\u0e48\u0e32\u0e19\u0e40\u0e2d\u0e01\u0e2a\u0e32\u0e23"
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
        late = {"phrases": [[{"w": "later", "s": 2.0, "e": 2.5}]]}
        self.assertEqual(stills.label(late, 0.0), 't=0 "later"')          # the first phrase waits on screen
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
        self.assertEqual(self.warned(["chat.", "GPT"], replace={"chat gpt": "ChatGPT"})[0], ["chat.", "GPT"])
        self.assertEqual(self.warned(["Note.", "Book"], glue=[["Note", "book"]])[0], ["Note.", "Book"])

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

    def test_a_box_entry_held_by_one_word(self):                             # round 2, item 1
        for dst, entry in (("Chat GPT", "Chat GPT"), ("free tools", "free tools")):
            out = words.apply_fix(ws("try", "chat", "gpt"), {"replace": {"chat gpt": dst}})
            err = io.StringIO()
            with redirect_stderr(err):
                ph = words.mark_boxes(words.phrases(out), [entry])
            self.assertEqual(([w.get("box") for p in ph for w in p], err.getvalue()), ([None, 1], ""), dst)
        self.assertEqual(self.boxed(["chatgpt"], ["Chat GPT"]), ([("chatgpt", 1)], ""))
        self.assertEqual(self.boxed(["chat-gpt,"], ["chat gpt"]), ([("chat-gpt,", 1)], ""))
        self.assertEqual(self.boxed(["free", "tools"], ["free tools"]), ([("free", 2)], ""))
        self.assertEqual(self.boxed(["Q", "&", "A"], ["Q & A"]), ([("Q", 3)], ""))
        self.assertEqual(self.boxed(["—", "free"], ["free"]), ([("free", 1)], ""))     # never starts on a dash

    def warned(self, toks, **fix):
        err = io.StringIO()
        with redirect_stderr(err):
            out = self.fixed(toks, **fix)
        return out, err.getvalue().strip().splitlines()

    def test_a_fix_stopped_by_a_sentence_end_is_named(self):                 # round 2, item 2
        for toks, fix in ((["chat.", "GPT"], {"replace": {"chat gpt": "ChatGPT"}}),
                          (["A.", "I."], {"replace": {"a i": "AI"}}),
                          (["Note.", "book"], {"glue": [["Note", "book"]]})):
            out, err = self.warned(toks, **fix)
            self.assertEqual(out, toks)
            self.assertEqual(len(err), 1, err)
            self.assertTrue(err[0].startswith("words: warning: ") and "sentence end" in err[0], err[0])

    def test_a_fix_written_with_the_dot_is_done(self):                       # round 2, item 2
        for toks, fix, want in ((["Dr.", "Smith"], {"replace": {"dr smith": "Dr. Smith"}}, ["Dr. Smith"]),
                                (["Dr.", "Smith"], {"replace": {"Dr. Smith": "Dr Smith"}}, ["Dr Smith"]),
                                (["A.", "I."], {"replace": {"a i": "A. I."}}, ["A. I."]),
                                (["A.", "I."], {"replace": {"a. i.": "AI"}}, ["AI."]),
                                (["Dr.", "Smith"], {"glue": [["Dr.", "Smith"]]}, ["Dr.Smith"])):
            self.assertEqual(self.warned(toks, **fix), (want, []), fix)

    def test_a_dropped_quoted_word_moves_only_the_mark(self):                # round 2, item 3
        self.assertEqual(self.fixed(["Listen", '"Um."'], drop=["um"]), ["Listen."])
        self.assertEqual(self.fixed(["Listen", "“Um?!”"], drop=["um"]), ["Listen?!"])
        self.assertEqual(self.fixed(["see", "(um.)"], drop=["um"]), ["see."])

    def test_the_moved_mark_goes_to_a_word_never_to_a_dash(self):            # round 2, item 4
        self.assertEqual(self.fixed(["agree", "—", "um.", "Next"], drop=["um"]), ["agree.", "Next"])
        self.assertEqual(self.fixed(["agree.", "—", "um."], drop=["um"]), ["agree.", "—"])
        self.assertEqual(self.fixed(["Q", "&", "um."], drop=["um"]), ["Q.", "&"])
        self.assertEqual(self.fixed(["—", "um.", "Next"], drop=["um"]), ["—", "Next"])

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


# ---------- Task 5.2: the look and the engine ----------
class Look(unittest.TestCase):
    FILES = ["index.html", "cover.html", "stt.py", "words.py", "stills.py", "core.test.cjs", "assets/core.js",
             "assets/select.js", "assets/select.css", "assets/probe.js", "assets/example-scenes.js"]

    def test_mit_header_in_every_file(self):
        for f in self.FILES + ["../SKILL.md"]:
            self.assertIn("MIT", (KIT / f).read_text(encoding="utf-8")[:400], f)

    def test_root_follows_hyperframes_contract(self):
        html = (KIT / "index.html").read_text(encoding="utf-8")
        for attr in ('id="root"', "data-composition-id=", 'data-start="0"', "data-duration=",
                     'data-width="1080"', 'data-height="1920"'):
            self.assertIn(attr, html)

    def test_hyperframes_lint_needs(self):                                      # note 5: lint 0.10.68 errors otherwise
        root = re.search(r'<div id="root"[^>]*>', (KIT / "index.html").read_text(encoding="utf-8")).group(0)
        self.assertIn("data-no-timeline", root)                  # the engine draws from hf-seek, no GSAP timeline
        cover = (KIT / "cover.html").read_text(encoding="utf-8")
        self.assertNotIn("data-composition-id", cover)           # a second composition root in the video folder

    def test_no_timers_or_random(self):
        for f in ("assets/core.js", "assets/select.js", "assets/probe.js"):
            src = (KIT / f).read_text(encoding="utf-8")
            self.assertIsNone(re.search(r"setTimeout|setInterval|Math\.random|requestAnimationFrame", src), f)

    def test_diverged_from_private_kit(self):
        # private kit markers, built from parts so this file does not hold them whole
        banned = ["#0a0" + "90e", "#3d7" + "cf0", "#10" + "295a", "#f2c" + "14e", "#e54" + "84d",
                  "Fig" + "tree", "Gei" + "stMono", "Noto" + "ML", "re" + "f4", "back" + ".out", "sf" + "x/"]
        for f in self.FILES + ["../SKILL.md", "assets/fonts/README.md"]:
            src = (KIT / f).read_text(encoding="utf-8")
            for b in banned:
                self.assertNotIn(b.lower(), src.lower(), f"{f}: {b}")

    def test_scenes_js_is_the_example(self):                                    # note 8
        self.assertEqual((KIT / "assets" / "scenes.js").read_bytes(),
                         (KIT / "assets" / "example-scenes.js").read_bytes())
        sc = K.parse_scenes((KIT / "assets" / "scenes.js").read_text(encoding="utf-8"))
        self.assertEqual(sc, stills.scenes(KIT))

    def test_caption_hide_rule_is_the_same_in_stills(self):                     # note 12
        core = (KIT / "assets" / "core.js").read_text(encoding="utf-8")
        self.assertEqual(float(re.search(r"holdAfterS:\s*([0-9.]+)", core).group(1)), stills.HOLD_AFTER_S)
        self.assertEqual(float(re.search(r"hideGapS:\s*([0-9.]+)", core).group(1)), stills.HIDE_GAP_S)

    def test_page_does_not_size_from_the_viewport(self):                        # note 12
        for f in ("assets/select.js", "assets/select.css", "index.html", "cover.html"):
            src = (KIT / f).read_text(encoding="utf-8")
            self.assertIsNone(re.search(r"\d(vw|vh)\b|innerWidth|innerHeight|position:\s*fixed", src), f)

    @unittest.skipIf(shutil.which("node") is None, "node not installed")
    def test_core_js_unit_tests(self):
        r = subprocess.run(["node", "--test", str(KIT / "core.test.cjs")], capture_output=True, text=True,
                           encoding="utf-8", errors="replace")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


class LongTranslatedLines(unittest.TestCase):                                   # note 4
    LINE = "Three free tools that read any long document for you and point to the exact page it used"

    def test_a_long_line_becomes_chunks_of_two_caption_lines_at_most(self):
        ph = words.phrase_mode({"lines": [{"text": self.LINE, "start": 2.0, "end": 8.0}]})
        texts = [p[0]["w"] for p in ph]
        self.assertGreater(len(texts), 1)
        self.assertEqual(" ".join(texts), self.LINE)                            # split at word boundaries only
        self.assertTrue(all(words.visible_len(t) <= words.PHRASE_CHARS for t in texts), texts)
        self.assertEqual((ph[0][0]["s"], ph[-1][0]["e"]), (2.0, 8.0))
        for a, b in zip(ph, ph[1:]):
            self.assertEqual(a[0]["e"], b[0]["s"])
        per_char = [(p[0]["e"] - p[0]["s"]) / words.visible_len(p[0]["w"]) for p in ph]
        self.assertLess(max(per_char) - min(per_char), 0.01)                    # time shared by visible length
        self.assertGreater(min(words.visible_len(t) for t in texts), 15)        # no orphan word at the end

    def test_short_line_stays_whole(self):
        ph = words.phrase_mode({"lines": [{"text": "a" * 44, "start": 0, "end": 1}]})
        self.assertEqual(ph, [[{"w": "a" * 44, "s": 0.0, "e": 1.0}]])

    def test_unspaced_text_is_cut_by_visible_characters(self):                  # review I1
        import unicodedata
        for line in (CJK * 4, THAI * 12, "W" * 90, KUTTI * 30):
            ph = words.phrase_mode({"lines": [{"text": line, "start": 0, "end": 9}]})
            parts = [p[0]["w"] for p in ph]
            self.assertEqual("".join(parts), line)
            self.assertGreater(len(parts), 1, line[:6])
            for x in parts:
                self.assertLessEqual(words.visible_len(x), words.PHRASE_CHARS, x)
                self.assertNotEqual(unicodedata.category(x[0])[0], "M", x)       # no mark torn off its letter
                self.assertNotIn(x[0], "\u3002\u3001\u0e32\u0e30", x)
                self.assertNotIn(x[-1], "\u0d4d\u0e40\u0e41\u0e42\u0e43\u0e44", x)
            self.assertEqual((ph[0][0]["s"], ph[-1][0]["e"]), (0.0, 9.0))


@unittest.skipIf(env.find_chrome({}) is None, "Chrome/Edge not installed")
class ChromeProbe(unittest.TestCase):
    """The real page in headless Chrome: probe output -> the same checks the pipeline runs (E2, E3)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name) / "video"
        shutil.copytree(KIT, self.dir, ignore=shutil.ignore_patterns("*.py", "*.cjs", "__pycache__"))
        shutil.copy(self.dir / "assets" / "example-scenes.js", self.dir / "assets" / "scenes.js")
        self.chrome = env.find_chrome({})
        spec = (ROOT / "pipeline" / "specs" / "instagram.md").read_text(encoding="utf-8")
        self.safe, self.crop = K.parse_box(spec, "SAFE BOX"), K.parse_box(spec, "3:4")

    def scenes(self, shots, phrases, duration=9):
        sc = {"duration": duration, "shots": shots, "phrases": phrases}
        (self.dir / "assets" / "scenes.js").write_text(
            "window.SCENES = " + json.dumps(sc, ensure_ascii=False) + ";", encoding="utf-8")

    CARD = {"at": 0, "y": 520, "label": "01", "title": "A card"}

    def rects(self, t):
        return K.chrome_rects(self.chrome, self.dir / "index.html", t)

    def safe_failures(self, rects, t):
        return K.check_storyboard({str(t): rects}, [0.1, 2.0, 4.0, 6.0, 8.0], 9.0, self.safe, DEFAULTS)["failures"]

    def ask(self, query, expr, before=""):
        """Load index.html?query in Chrome, run `before`, return the JSON value of the JS expression."""
        script = ('<pre id="out"></pre><script>%s;document.fonts.ready.then(function () {'
                  'document.getElementById("out").textContent = JSON.stringify(%s); });</script></body>')
        page = self.dir / "ask.html"
        html = (self.dir / "index.html").read_text(encoding="utf-8")
        page.write_text(html.replace("</body>", script % (before, expr)), encoding="utf-8")
        done = subprocess.run([self.chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars",
                               "--window-size=1080,1920", "--virtual-time-budget=5000", "--dump-dom",
                               page.as_uri() + query], capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=120)
        return json.loads(unescape(re.search(r'<pre id="out">(.*?)</pre>', done.stdout, re.S).group(1)))

    def test_caption_and_cards_inside_the_safe_box_at_1_5_s(self):
        rects = self.rects(1.5)
        caption = next(r for r in rects if r["kind"] == "caption")
        self.assertGreaterEqual(caption["y"], 1000)                            # caption top ~1060 (E3)
        self.assertLessEqual(caption["y"] + caption["h"], 1248)
        self.assertTrue(any(r["kind"] == "card" for r in rects))
        self.assertEqual(self.safe_failures(rects, 1.5), [])

    def test_cover_probe(self):
        rects = K.chrome_rects(self.chrome, self.dir / "cover.html", 0)
        self.assertEqual(sorted(r["id"] for r in rects), ["kicker", "title"])
        self.assertEqual(K.check_cover(rects, self.crop, DEFAULTS)["failures"], [])
        kicker, title = (next(r for r in rects if r["id"] == i) for i in ("kicker", "title"))
        self.assertLessEqual(kicker["y"] + kicker["h"], title["y"])

    def test_text_from_scenes_is_never_read_as_html(self):                      # note 1
        ws = ["Q&A", "<3", "a < b", "<b>x</b>"]
        card = {"at": 0, "y": 400, "label": "<i>&amp;", "title": "a < b", "rows": [["Q&A", "<3"]]}
        self.scenes([{"a": 0, "b": 9, "pan": 0, "cards": [card]}],
                    [[{"w": w, "s": 0.1 + i * .1, "e": 0.2 + i * .1} for i, w in enumerate(ws)]])
        got = self.ask("?t=1", '[[...document.querySelectorAll("#caption .w")].map(e => e.textContent),'
                               '[...document.querySelectorAll(".card div, .card span")]'
                               '.filter(e => !e.children.length).map(e => e.textContent)]')
        self.assertEqual(got, [ws, ["<i>&amp;", "a < b", "Q&A", "<3"]])

    def test_a_script_with_combining_marks(self):                               # note 2
        ws = [KUTTI, VIDEO, KUTTI]
        self.scenes([{"a": 0, "b": 9, "pan": 0, "cards": [self.CARD]}],
                    [[{"w": w, "s": 0.1 + i * .3, "e": 0.3 + i * .3, **({"box": 1} if i == 1 else {})}
                      for i, w in enumerate(ws)]])
        rects = self.rects(1.0)
        self.assertEqual([r["id"] for r in rects], ["card-0-0", "caption"])
        self.assertLessEqual(rects[1]["y"] + rects[1]["h"], 1248)
        self.assertEqual(self.safe_failures(rects, 1.0), [])
        self.assertEqual(self.ask("?t=1", 'document.getElementById("caption").textContent'), "".join(ws))

    def test_safe_box_at_the_worst_moment_of_the_camera(self):                  # note 3
        def card(y, rows):
            return {"at": 0, "y": y, "label": "01 / EDGE", "title": "A card at the edge", "rows": rows}
        self.scenes([{"a": 0, "b": 3, "pan": -40, "cards": [card(300, [["pages", "300"]])]},
                     {"a": 3, "b": 6, "pan": 40, "cards": [card(300, [["pages", "300"]])]},
                     {"a": 6, "b": 9, "pan": 40, "cards": [card(590, [["a", "1"], ["b", "2"]])]}], [])
        for t in (2.999, 5.999, 8.999):
            rects = self.rects(t)
            self.assertEqual([r["kind"] for r in rects], ["card"], t)
            self.assertEqual(self.safe_failures(rects, t), [], (t, rects))
        low = self.rects(8.999)[0]
        self.assertGreater(low["y"] + low["h"], 900)                            # really near the card floor
        self.assertLess(low["y"] + low["h"], 1000)

    CAPTION = ('(function () { var c = document.getElementById("caption"), r = c.getBoundingClientRect(),'
               ' tops = [], low = r.bottom, size = parseFloat(getComputedStyle(c).fontSize);'
               ' c.querySelectorAll(".w").forEach(function (w) { var g = document.createRange();'
               ' g.selectNodeContents(w.firstChild); [...g.getClientRects()].forEach(function (q) {'
               ' if (!tops.some(function (y) { return Math.abs(y - q.top) < size * .5; })) tops.push(q.top); }); });'
               ' c.querySelectorAll(".hl").forEach(function (h) { low = Math.max(low, h.getBoundingClientRect().bottom); });'
               ' return {lines: tops.length, top: r.top, bottom: low, over: c.scrollWidth - c.clientWidth,'
               ' opacity: +getComputedStyle(c).opacity, size: size}; })()')

    def assertCaptionFits(self, phrases, note):
        """Every phrase: at its first frames and later, at most two lines and nothing under y 1248."""
        self.scenes([{"a": 0, "b": 9, "pan": 0, "cards": [self.CARD]}], phrases)
        for p in phrases:
            for dt in (0.001, 1 / 30, 2 / 30, 0.5):
                got = self.ask(f"?t={p[0]['s'] + dt:.4f}", self.CAPTION)
                self.assertLessEqual(got["lines"], 2, (note, dt, got))
                self.assertGreaterEqual(got["lines"], 1, (note, dt, got))
                self.assertLessEqual(got["bottom"], 1248, (note, dt, got))
                self.assertGreaterEqual(got["top"], 1000, (note, dt, got))
                self.assertLessEqual(got["over"], 0, (note, dt, got))

    def test_longest_captions_stay_inside_the_safe_box(self):                   # note 4, review I1
        lines = {"spaced": LongTranslatedLines.LINE, "wwww": "WWWW MMMM " * 9, "w90": "W" * 90,
                 "marks": " ".join([KUTTI] * 24), "long word": "supercalifragilistic" * 4,
                 "capitals": "MOBILE DOWNLOAD MANAGEMENT WORKFLOW MAXIMUM!", "cjk": CJK * 4, "thai": THAI * 12}
        for note, line in lines.items():
            ph = words.phrase_mode({"lines": [{"text": line, "start": 0, "end": 8}]})
            longest = max(ph, key=lambda p: words.visible_len(p[0]["w"]))
            self.assertCaptionFits([[{"w": longest[0]["w"], "s": 1.0, "e": 3.0}]], note)

    def test_a_caption_nobody_split_is_two_lines_and_reported(self):            # review I1 + I4
        for line in ("W" * 200, THAI * 12):
            self.scenes([{"a": 0, "b": 9, "pan": 0, "cards": [self.CARD]}], [[{"w": line, "s": 0, "e": 3}]])
            self.assertEqual(self.ask("?t=1", self.CAPTION)["lines"], 2, line[:4])
            with self.assertRaisesRegex(K.ProbeError, "caption 1 .*two lines"):
                self.rects(1)

    def test_right_to_left_words_read_from_the_right(self):                     # review I2
        ws = ["\u0647\u0630\u0627", "\u0645\u0644\u0641", "\u062c\u062f\u064a\u062f"]
        card = {"at": 0, "y": 520, "label": ws[0], "title": " ".join(ws), "rows": [[ws[0], ws[1]]]}
        self.scenes([{"a": 0, "b": 9, "pan": 0, "cards": [card]}],
                    [[{"w": w, "s": .1 + i * .01, "e": .2 + i * .01, **({"box": 1} if i == 0 else {})}
                      for i, w in enumerate(ws)]])
        got = self.ask("?t=0.8", '(function () { function r(e) { var b = e.getBoundingClientRect();'
                                 ' return [b.left, b.right]; } return {w: [...document.querySelectorAll("#caption .w")].map(r),'
                                 ' hl: r(document.querySelector(".hl")), row: [...document.querySelectorAll(".row span")].map(r),'
                                 ' title: getComputedStyle(document.querySelector(".title")).direction}; })()')
        lefts = [w[0] for w in got["w"]]
        self.assertEqual(lefts, sorted(lefts, reverse=True))                    # first spoken word is rightmost
        self.assertHugs(got["hl"], got["w"][:1])
        self.assertEqual(got["title"], "rtl")
        self.assertGreater(got["row"][0][0], got["row"][1][0])                  # the row's key is on the right

    VISIBLE = ('({cards: [...document.querySelectorAll(".card")].map(e => +e.style.opacity),'
               ' caption: document.getElementById("caption").textContent,'
               ' alpha: +getComputedStyle(document.getElementById("caption")).opacity,'
               ' words: [...document.querySelectorAll("#caption .w")].map(e => e.className)})')

    def assertNeverEmpty(self, times):
        for t in times:
            got = self.ask(f"?t={t}", self.VISIBLE)
            self.assertGreaterEqual(max(got["cards"]), 0.99, (t, got))
            self.assertTrue(got["caption"], (t, got))
            self.assertGreaterEqual(got["alpha"], 0.4, (t, got))

    def test_no_empty_frame_at_the_start_and_around_every_cut(self):            # review I3
        self.assertNeverEmpty((0, 0.0333, 0.2, 2.9667, 3, 3.0333, 3.1, 5.9667, 6, 6.0333, 8.9667))
        first = self.ask("?t=0", self.VISIBLE)
        self.assertEqual((first["cards"], first["alpha"]), ([1, 0, 0], 1))
        self.assertEqual(first["words"], ["w future"] * 3)                      # dimmed until spoken
        self.assertIsNotNone(next(r for r in self.rects(0) if r["kind"] == "card"))

    def test_the_old_card_holds_until_the_late_one_is_there(self):              # review I3
        def card(at):
            return {"at": at, "y": 520, "label": "x", "title": "A card"}
        say = [[{"w": "hello", "s": 1.0, "e": 9.0}]]
        self.scenes([{"a": 0, "b": 3, "cards": [card(0.5)]}, {"a": 3, "b": 6, "cards": [card(0.4)]},
                     {"a": 6, "b": 9, "cards": []}], say)
        for t, want in ((0, [1, 0]), (3, [1, 0]), (3.3667, [1, 0]), (3.4, [0, 1]), (6.5, [0, 1])):
            got = self.ask(f"?t={t}", self.VISIBLE)
            self.assertEqual(got["cards"], want, t)
            self.assertTrue(got["caption"], t)

    def test_cards_never_reach_the_caption(self):                               # review I5
        long = "A very long card title that keeps going and going for quite a while"
        rows = [["a", "1"], ["b", "2"], ["c", "3"]]
        for y in (700, 100, 520):
            self.scenes([{"a": 0, "b": 9, "pan": 0, "cards": [{"at": 0, "y": y, "label": "01", "title": long,
                                                               "rows": rows}]}], [[{"w": "hello", "s": 0, "e": 9}]])
            rects = self.rects(8.999)
            card = next(r for r in rects if r["kind"] == "card")
            self.assertLessEqual(card["y"] + card["h"], 955, (y, card))         # 950 before the camera push
            self.assertGreaterEqual(card["y"], 269, (y, card))
            self.assertEqual(self.safe_failures(rects, 8.999), [], (y, rects))

    def test_a_tall_card_shrinks_and_a_too_tall_one_is_reported(self):          # review I5
        def tall(n):
            card = {"at": 0, "y": 300, "title": "Many rows here", "rows": [["row", "value"]] * n}
            self.scenes([{"a": 0, "b": 9, "cards": [card]}], [])
        tall(9)
        got = self.ask("?t=1", '(function (c) { return [c.offsetHeight, parseFloat(getComputedStyle('
                               'c.querySelector(".row")).fontSize)]; })(document.querySelector(".card"))')
        self.assertLessEqual(got[0], 650)
        self.assertLess(got[1], 34)
        self.assertEqual(self.rects(1)[0]["kind"], "card")
        tall(20)
        with self.assertRaisesRegex(K.ProbeError, "shot 1 card 1 is too tall"):
            self.rects(1)

    def test_scenes_defaults_need_only_a_shot_and_a_title(self):                # review I4
        self.scenes([{"a": 0, "b": 9, "cards": [{"title": "Only a title"}]}], [])
        self.assertEqual([r["kind"] for r in self.rects(0)], ["card"])
        self.scenes([{"a": 0, "b": 3, "cards": [{"title": "One"}]}, {"a": 3, "b": 9}], [])
        self.assertEqual([r["kind"] for r in self.rects(8)], ["card"])           # held through a shot with no card

    def test_problems_for_the_maker_are_all_reported_at_once(self):             # review I4
        def card(**k):
            return {"y": 520, "title": "A card", **k}
        cases = [
            ([{"a": 0.5, "b": 3, "cards": [card()]}, {"a": 3.5, "b": 6, "cards": [card(at=3.1)]},
              {"a": 5, "b": 8, "cards": [card(at=0, out=0)]}], [[]],
             ["shot 1 starts at 0.5 s", "gap between shot 1 and shot 2", "shot 2 card 1: at 3.1 s is not inside",
              "shots 2 and 3 overlap", "shot 3 card 1: out", "end at 8 s", "phrase 1 is empty"]),
            ([{"a": 0, "b": 9, "cards": []}], [[{"w": "no times"}]],
             ["first shot needs a card", "phrase 1: every word needs"]),
            ([{"a": 0, "b": 9, "cards": [card(out=2)]}], [], ["nothing on screen from 2 s to 9 s: no card and no caption"]),
        ]
        for shots, phrases, wanted in cases:
            self.scenes(shots, phrases)
            with self.assertRaises(K.ProbeError) as e:
                self.rects(1)
            for w in wanted:
                self.assertIn(w, str(e.exception))
            self.assertGreaterEqual(self.ask("?t=1", 'document.querySelectorAll(".card").length'),
                                    sum(len(x["cards"]) for x in shots))         # the page still shows what it can

    SAID = [[{"w": "hello", "s": 0.0, "e": 9.0}]]        # a caption that runs the whole video

    def says(self, shots, phrases, times=(1,)):
        """One page load: (the problem text, "" when there is none; the card opacities at each time)."""
        self.scenes(shots, phrases)
        said, seen = self.ask("?t=1&probe=1", '[document.getElementById("probe").textContent, %s.map(function (t) {'
                              ' window.__renderAt(t);'
                              ' return [...document.querySelectorAll(".card")].map(e => +e.style.opacity); })]'
                              % json.dumps(list(times)))
        probe = json.loads(said)
        return (probe["error"] if isinstance(probe, dict) else ""), seen

    def test_a_card_that_leaves_at_the_end_of_its_shot_is_held(self):           # round 2, N1a
        card = {"y": 520, "title": "A card"}
        late = {"a": 3, "b": 9, "cards": [{**card, "at": 2}]}
        cases = [([{"a": 0, "b": 3, "cards": [{**card, "out": out}]}, late], (2.9, 2.9999, 3, 4, 4.9), [1, 0])
                 for out in (3, 2.8)]
        cases.append(([{"a": 0, "b": 3, "cards": [{**card, "out": 3}]}, {"a": 3, "b": 9}], (2.9999, 3, 5, 8.9), [1]))
        for shots, times, want in cases:
            for phrases in ([], self.SAID):
                self.assertEqual(self.says(shots, phrases, times), ("", [want] * len(times)), (shots, phrases))

    def test_a_stretch_with_no_card_and_no_caption_is_a_problem(self):          # round 2, N1b
        card = {"y": 520, "title": "A card"}
        for out in (1, 2.7):                                        # gone before the end: nothing is left to hold
            for second in ({"a": 3, "b": 9, "cards": [{**card, "at": 2}]}, {"a": 3, "b": 9}):
                shots = [{"a": 0, "b": 3, "cards": [{**card, "out": out}]}, second]
                end = "5 s" if "cards" in second else "9 s"
                self.assertIn(f"nothing on screen from {out} s to {end}: no card and no caption", self.says(shots, [])[0])
                self.assertEqual(self.says(shots, self.SAID)[0], "", shots)         # a caption alone is allowed
        part = [[{"w": "hello", "s": 0.0, "e": 2.0}]]                # hidden 0.8 s after its last word
        shots = [{"a": 0, "b": 3, "cards": [{**card, "out": 1}]}, {"a": 3, "b": 9, "cards": [{**card, "at": 2}]}]
        self.assertIn("nothing on screen from 2.8 s to 5 s", self.says(shots, part)[0])
        two = [[{"w": "one", "s": 0.0, "e": 1.0}], [{"w": "two", "s": 4.0, "e": 5.0}]]
        self.assertIn("nothing on screen from 1.8 s to 4 s", self.says(shots, two)[0])
        self.assertEqual(self.says([{"a": 0, "b": 9, "cards": [{**card, "out": 8.8}]}], [])[0], "")   # 0.2 s only

    def test_wrong_types_are_problems_not_a_broken_page(self):                  # round 2, N3
        card = {"y": 520, "title": "A card"}
        first = {"a": 0, "b": 3, "cards": [card]}

        def second(**k):
            return [first, {"a": 3, "b": 9, **k}]
        cases = [(second(cards=[{**card, "rows": bad}]), [], "rows") for bad in (None, {"pages": "300"}, [None], "x")]
        cases += [(second(cards=bad), [], "cards") for bad in (None, card, "x")]
        cases += [(second(cards=[None]), [], "shot 2 card 1 is not a card"),
                  ([first, None], [], "shot 2 is not a shot"), (None, [], "shots must be a list")]
        cases += [([first, {"a": 3, "b": 9}], bad, "phrases must be a list") for bad in (None, {"a": 1}, "x")]
        cases += [([first, {"a": 3, "b": 9}], [None], "phrase 1 is empty"),
                  ([first, {"a": 3, "b": 9}], [[None]], "phrase 1: every word")]
        for shots, phrases, wanted in cases:
            said, seen = self.says(shots, phrases)
            self.assertIn(wanted, said, (shots, phrases))
            if shots:                                                # the page still renders what it can
                self.assertIn(1, seen[0], (shots, phrases))

    def test_direction_follows_most_of_the_letters(self):                       # round 2, N4
        ar = ["\u062c\u062f\u064a\u062f\u0629", "\u0627\u0644\u0645\u0644\u0641\u0627\u062a"]
        for ws, want in ((["GPT", *ar], "rtl"), ([ar[0], "read", "documents"], "ltr"), (["300", "!"], "ltr")):
            text = " ".join(ws)
            self.scenes([{"a": 0, "b": 9, "cards": [{"label": text, "title": text, "rows": [[ws[0], " ".join(ws[1:])]]}]}],
                        [[{"w": w, "s": .1, "e": .2} for w in ws]])
            got = self.ask("?t=0.8", '[...["#caption", ".label", ".title", ".row"].map(q => getComputedStyle('
                                     'document.querySelector(q)).direction),'
                                     ' [...document.querySelectorAll("#caption .w")].map(e => e.getBoundingClientRect().left)]')
            self.assertEqual(got[:4], [want] * 4, ws)
            self.assertEqual(got[4], sorted(got[4], reverse=want == "rtl"), ws)

    def test_a_held_card_keeps_its_own_camera(self):                            # round 2, N5
        card = {"y": 520, "title": "A card"}
        self.scenes([{"a": 0, "b": 3, "pan": -30, "cards": [card]},
                     {"a": 3, "b": 9, "pan": 30, "cards": [{**card, "at": 2}]}], self.SAID)
        camera = 'document.getElementById("stage").style.transform'
        for t in (3, 4.5, 4.9999):
            self.assertEqual(self.ask(f"?t={t}", camera), "translate(-30px, 0px) scale(1.05)", t)
        self.assertNotEqual(self.ask("?t=5", camera), "translate(-30px, 0px) scale(1.05)")

    def test_a_card_replaced_in_its_own_shot_is_not_held(self):                # round 3, B1
        card = {"y": 520, "title": "A card"}
        shots = [{"a": 0, "b": 3, "cards": [{**card, "out": 2.8}, {**card, "at": 2.8}]},
                 {"a": 3, "b": 9, "cards": [{**card, "at": 2}]}]
        said, seen = self.says(shots, [], (3, 4, 4.9999))
        self.assertEqual((said, seen), ("", [[0, 1, 0]] * 3))
        shots[0]["cards"][1]["at"] = 2.7                            # a short crossfade is a replacement too
        said, seen = self.says(shots, [], (3, 4, 4.9999))
        self.assertEqual((said, seen), ("", [[0, 1, 0]] * 3))

    def test_a_held_card_stays_where_a_shot_without_cards_left_it(self):
        self.scenes([{"a": 0, "b": 3, "pan": -30, "cards": [{"title": "A card"}]}, {"a": 3, "b": 6, "pan": 30},
                     {"a": 6, "b": 9, "cards": [{"title": "Next", "at": 2}]}], self.SAID)
        before, after = self.ask("?t=1", '[6 - 1e-9, 6, 7.9].map(function (t) { window.__renderAt(t);'
                                 ' return document.getElementById("stage").style.transform; })')[::2]
        self.assertEqual(before, after)
        self.assertIn("translate(30px", after)

    def test_a_shot_without_cards_keeps_its_own_camera_move(self):              # round 3, B3
        self.scenes([{"a": 0, "b": 3, "pan": -30, "cards": [{"title": "A card"}]},
                     {"a": 3, "b": 9, "pan": 30}], self.SAID)
        got = self.ask("?t=5", '[document.getElementById("stage").style.transform, (function () {'
                               ' var c = window.SELCORE.camera(5, {a: 3, b: 9, pan: 30});'
                               ' var e = document.createElement("div");'
                               ' e.style.transform = "translate(" + c.x + "px, " + c.y + "px) scale(" + c.s + ")";'
                               ' return e.style.transform; })()]')
        self.assertEqual(got[0], got[1])

    @unittest.skipUnless(env.find_tool("ffmpeg"), "ffmpeg not installed")
    def test_a_caption_alone_is_not_a_black_frame(self):                        # round 3, B2
        self.scenes([{"a": 0, "b": 9, "cards": [{"title": "A card", "out": 1}]}],
                    [[{"w": "Just", "s": 0.0, "e": 3.0}, {"w": "ask", "s": 3.0, "e": 6.0},
                      {"w": "it", "s": 6.0, "e": 9.0}]])
        still, clip = self.dir / "alone.png", self.dir / "alone.mp4"
        subprocess.run([self.chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars",
                        "--window-size=1080,1920", "--virtual-time-budget=5000", f"--screenshot={still}",
                        (self.dir / "index.html").as_uri() + "?t=4"], capture_output=True, timeout=120)
        subprocess.run([env.tool("ffmpeg"), "-v", "error", "-y", "-loop", "1", "-i", str(still), "-t", "1",
                        "-r", "30", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(clip)], check=True, timeout=120)
        self.assertEqual(K.intervals(clip, "black", DEFAULTS), [])

    def highlight_boxes(self, ws, box, start=0):
        """[highlight rect, rects of every word] once the wipe is over."""
        self.scenes([{"a": 0, "b": 9, "pan": 0, "cards": []}],
                    [[{"w": w, "s": 0.1 + i * .01, "e": 0.2 + i * .01, **({"box": box} if i == start else {})}
                      for i, w in enumerate(ws)]])
        return self.ask("?t=0.8", '(function () { function r(e) { var b = e.getBoundingClientRect();'
                                ' return [b.left, b.right, b.top]; }'
                                ' return [[...document.querySelectorAll(".hl")].map(r),'
                                ' [...document.querySelectorAll("#caption .w")].map(r)]; })()')

    def assertHugs(self, hl, spans):
        self.assertAlmostEqual(hl[0], min(s[0] for s in spans) - 14, delta=2)
        self.assertAlmostEqual(hl[1], max(s[1] for s in spans) + 14, delta=2)

    def test_highlight_sits_on_its_words(self):                                 # notes 6, 7
        for box in (1, 2):
            hls, spans = self.highlight_boxes(["3", "free", "tools"], box, start=1)
            self.assertEqual(len(hls), 1)
            self.assertHugs(hls[0], spans[1:1 + box])

    def test_highlight_over_a_line_wrap_boxes_the_first_line_only(self):        # note 6
        hls, spans = self.highlight_boxes(["wonderful", "incredible", "marvellous", "astonishing"], 4)
        first = [s for s in spans if abs(s[2] - spans[0][2]) < 20]
        self.assertTrue(0 < len(first) < 4, spans)
        self.assertHugs(hls[0], first)

    def test_seeking_backwards_gives_the_same_frame_as_a_direct_load(self):     # note 5
        state = ('[document.getElementById("stage").outerHTML,'
                 ' document.getElementById("caption").outerHTML.replace(\' style=""\', ""),'
                 ' document.getElementById("probe").textContent]')

        def seek(*times):
            return "".join('window.dispatchEvent(new CustomEvent("hf-seek", {detail: {time: %s}}));' % t
                           for t in times)
        for times in ((4, 1.5, 4), (4, 1.0, 4, 1.5)):       # end on an empty caption, and on a boxed one
            direct = self.ask(f"?t={times[-1]}&probe=1", state)
            self.assertEqual(self.ask("?t=0&probe=1", state, before=seek(*times)), direct, times)
        self.assertIn('class="hl"', self.ask("?t=1", state)[1])

    @unittest.skipIf(shutil.which("ffmpeg") is None, "needs ffmpeg")
    def test_a_long_still_shot_is_not_a_frozen_picture(self):                   # the render check's own rule
        self.scenes([{"a": 0, "b": 5, "pan": 0, "cards": [{"title": "Ok"}]}], [], duration=5)
        ffmpeg = shutil.which("ffmpeg")
        for t in range(6):
            subprocess.run([self.chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars",
                            "--window-size=1080,1920", "--virtual-time-budget=5000",
                            f"--screenshot={self.dir / f'f{t}.png'}", (self.dir / "index.html").as_uri() + f"?t={t}"],
                           capture_output=True, timeout=120)
        clip = self.dir / "shot.mp4"
        subprocess.run([ffmpeg, "-v", "error", "-y", "-framerate", "1", "-i", str(self.dir / "f%d.png"),
                        "-vf", "fps=30", "-pix_fmt", "yuv420p", str(clip)], check=True, timeout=120)
        self.assertEqual(K.intervals(clip, "freeze", {**DEFAULTS, "ffmpeg_dir": str(Path(ffmpeg).parent)}), [])

    def test_still_url_time_zero_and_label(self):                               # note 12
        got = self.ask("?t=0.0&label=t%3D0%20%22a%20%3Cb%3E%22",
                       '[document.getElementById("still-label").textContent,'
                       ' document.getElementById("caption").textContent]')
        self.assertEqual(got, ['t=0 "a <b>"', "3freetools"])                   # the first phrase is there at 0


if __name__ == "__main__":
    unittest.main()
