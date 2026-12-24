import unittest

from tools.pipeline.align import align_words, spread_lines, wer


def stt(*items):
    return [{"text": t, "start": s, "end": e} for t, s, e in items]


class AlignTest(unittest.TestCase):
    def test_exact_match_keeps_times_and_punctuation(self):
        got = align_words("Free tools. Read PDFs!", stt((" free", 0.0, 0.3), ("tools", 0.3, 0.6),
                                                          ("read", 0.9, 1.1), ("PDFs", 1.1, 1.5)), 0.85)
        self.assertEqual([w["text"] for w in got["words"]], ["Free", "tools.", "Read", "PDFs!"])
        self.assertEqual(got["words"][2]["start"], 0.9)
        self.assertEqual((got["match"], got["wer"], got["needs_yes"]), (1.0, 0.0, False))

    def test_misheard_word_is_spread_between_neighbours(self):
        got = align_words("Claude reads PDFs", stt(("cloud", 0.0, 0.4), ("reads", 0.4, 0.8), ("PDFs", 0.8, 1.2)), 0.5)
        first = got["words"][0]
        self.assertEqual((first["matched"], first["start"], first["end"]), (False, 0.0, 0.4))
        self.assertAlmostEqual(got["wer"], 0.333, places=3)

    def test_low_match_asks_the_owner(self):
        got = align_words("one two three four", stt(("five", 0, 1), ("six", 1, 2)), 0.85)
        self.assertTrue(got["needs_yes"])
        self.assertEqual(len(got["words"]), 4)

    def test_wer(self):
        self.assertEqual(wer(["a", "b", "c"], ["a", "x", "c"]), 0.333)
        self.assertEqual(wer([], []), 0.0)

    def test_translated_lines_follow_spoken_words_and_skip_pauses(self):            # E4
        segs = [{"start": 0.0, "end": 2.0, "words": 4}, {"start": 3.0, "end": 4.0, "words": 2}]
        got = spread_lines(["aaaa", "bb", "cc"], segs)
        self.assertEqual([(g["start"], g["end"]) for g in got], [(0.0, 1.5), (1.5, 3.25), (3.25, 4.0)])
        even = spread_lines(["aa", "bb"], [{"start": 0.0, "end": 1.0, "words": 2}, {"start": 3.0, "end": 4.0, "words": 2}])
        self.assertEqual([(g["start"], g["end"]) for g in even], [(0.0, 1.0), (3.0, 4.0)])   # not in the pause


if __name__ == "__main__":
    unittest.main()
