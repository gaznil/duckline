import random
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


def positive_and_in_order(case, got):
    end = 0.0
    for w in got["words"]:
        case.assertGreaterEqual(w["start"], end, got["words"])
        case.assertGreater(w["end"], w["start"], got["words"])
        end = w["end"]


def times(got):
    return [(w["start"], w["end"]) for w in got["words"]]


def not_in_a_pause(case, got, segments):
    for line in got:
        case.assertLessEqual(line["start"], line["end"], (got, segments))
        for t in (line["start"], line["end"]):
            case.assertTrue(any(s["start"] <= t <= s["end"] for s in segments), (t, got, segments))


class ReviewFixes(unittest.TestCase):
    def test_whole_words_are_compared(self):
        got = align_words("किताब किसान किनारा", stt(("किनारा", 0, 1), ("किताब", 1, 2), ("किसान", 2, 3)), 0.85)
        self.assertLess(got["match"], 1.0)
        self.assertGreater(got["wer"], 0.0)
        for script, heard in (("3.5", "3.9"), ("e-mail", "e-book")):
            got = align_words(script, stt((heard, 0, 1)), 0.85)
            self.assertEqual((got["match"], got["wer"], got["words"][0]["matched"]), (0.0, 1.0, False), script)

    def test_empty_transcript_is_an_error_not_a_question(self):
        for heard in ([], stt(("...", 0, 1))):
            with self.assertRaisesRegex(ValueError, "transcript is empty"):
                align_words("one two", heard, 0.85)

    def test_unmatched_word_with_no_gap_shares_the_neighbour(self):
        heard = stt(("a", 0, 1), ("b", 1, 2))
        for script, want in (("um a b", [(0.0, 0.5), (0.5, 1.0), (1.0, 2.0)]),
                             ("a um b", [(0.0, 0.5), (0.5, 1.0), (1.0, 2.0)]),
                             ("a b um", [(0.0, 1.0), (1.0, 1.5), (1.5, 2.0)])):
            got = align_words(script, heard, 0.5)
            self.assertEqual(times(got), want, script)
            positive_and_in_order(self, got)

    def test_a_tiny_gap_shares_the_neighbour(self):                        # 20 ms would flash
        got = align_words("a um b", stt(("a", 0, 1), ("b", 1.02, 2)), 0.5)
        self.assertEqual(times(got), [(0.0, 0.51), (0.51, 1.02), (1.02, 2.0)])
        positive_and_in_order(self, got)

    def test_a_gap_of_the_minimum_is_used(self):
        got = align_words("a um b", stt(("a", 0, 1), ("b", 1.06, 2)), 0.5)
        self.assertEqual(times(got), [(0.0, 1.0), (1.0, 1.06), (1.06, 2.0)])

    def test_zero_length_stt_word_gets_time(self):
        got = align_words("a b c", stt(("a", 0, 1), ("b", 1, 1), ("c", 2, 3)), 0.5)
        positive_and_in_order(self, got)
        self.assertTrue(got["words"][1]["matched"])

    def test_times_never_go_backwards(self):
        got = align_words("a c", stt(("a", 2, 3), ("c", 1, 2)), 0.5)
        positive_and_in_order(self, got)
        self.assertEqual(times(got), [(2.0, 2.5), (2.5, 3.0)])

    def test_transcript_without_any_duration_is_an_error(self):
        with self.assertRaisesRegex(ValueError, "no usable times"):
            align_words("a b", stt(("a", 1, 1), ("b", 1, 1)), 0.5)

    def test_line_never_starts_in_a_pause(self):
        segs = [{"start": 0.0, "end": 5.0, "words": 8}, {"start": 10.0, "end": 15.0, "words": 7},
                {"start": 20.0, "end": 25.0, "words": 1}]
        got = spread_lines(["x" * n for n in (6, 7, 8, 6, 7, 11, 9)], segs)
        self.assertNotIn(5.0, [g["start"] for g in got])
        self.assertEqual(got[4]["start"], 10.0)

    def test_start_that_rounds_to_a_segment_end_moves_on(self):
        segs = [{"start": 0.0, "end": 1.0, "words": 1}, {"start": 5.0, "end": 6.0, "words": 1}]
        got = spread_lines(["a" * 4999, "b" * 5001], segs)
        self.assertEqual(got[1]["start"], 5.0)

    def test_start_moved_to_the_next_segment_stays_inside_it(self):        # unequal time per word
        segs = [{"start": 0, "end": 1, "words": 1}, {"start": 5, "end": 35, "words": 1}]
        self.assertEqual(spread_lines(["a" * 4999, "b" * 5001], segs)[1]["start"], 5.0)
        segs = [{"start": 0.5, "end": 1.5, "words": 1}, {"start": 3.5, "end": 103.5, "words": 3},
                {"start": 104.0, "end": 104.3, "words": 7}, {"start": 106.3, "end": 107.3, "words": 5}]
        not_in_a_pause(self, spread_lines(["x" * n for n in (32, 14, 3, 11, 16, 3, 36)], segs), segs)

    def test_random_lines_never_start_or_end_in_a_pause(self):
        rng = random.Random(1)
        for _ in range(500):
            segs, t = [], 0.0
            for _ in range(rng.randint(2, 6)):
                start = round(t + rng.uniform(0.2, 3), 3)
                t = round(start + rng.choice((rng.uniform(0.05, 0.5), rng.uniform(20, 100))), 3)
                segs.append({"start": start, "end": t, "words": rng.randint(1, 8)})
            lines = ["x" * rng.randint(1, 40) for _ in range(rng.randint(1, 12))]
            not_in_a_pause(self, spread_lines(lines, segs), segs)

    def test_a_tiny_line_still_ends_after_it_starts(self):                  # fix 13
        segs = [{"start": 0, "end": 1, "words": 1}, {"start": 5, "end": 35, "words": 1}]
        got = spread_lines(["a" * 4999, "b", "c" * 5000], segs)
        positive_and_in_order(self, {"words": got})
        not_in_a_pause(self, got, segs)

    def test_random_tiny_lines_stay_positive_in_order_and_out_of_pauses(self):   # fix 13
        rng = random.Random(2)
        for _ in range(500):
            segs, t = [], 0.0
            for _ in range(rng.randint(1, 5)):
                start = round(t + rng.uniform(0.2, 3), 3)
                t = round(start + rng.choice((rng.uniform(0.05, 0.5), rng.uniform(20, 100))), 3)
                segs.append({"start": start, "end": t, "words": rng.randint(1, 8)})
            lines = ["x" * rng.choice((1, rng.randint(1, 40), 5000)) for _ in range(rng.randint(1, 12))]
            got = spread_lines(lines, segs)
            positive_and_in_order(self, {"words": got})
            not_in_a_pause(self, got, segs)

    def test_punctuation_only_segment_counts_no_words(self):
        segs = [{"start": 0.0, "end": 1.0, "text": "..."}, {"start": 2.0, "end": 3.0, "text": "two words"}]
        self.assertEqual(spread_lines(["a"], segs), [{"text": "a", "start": 2.0, "end": 3.0}])

    def test_segment_without_words_is_skipped(self):
        segs = [{"start": 0.0, "end": 1.0, "words": 0}, {"start": 2.0, "end": 3.0, "words": 2}]
        self.assertEqual(spread_lines(["a"], segs), [{"text": "a", "start": 2.0, "end": 3.0}])

    def test_no_speech_to_spread_over_is_an_error(self):
        for segs in ([], [{"start": 0.0, "end": 1.0, "words": 0}]):
            with self.assertRaisesRegex(ValueError, "no speech segments"):
                spread_lines(["a"], segs)
        self.assertEqual(spread_lines([], []), [])


if __name__ == "__main__":
    unittest.main()
