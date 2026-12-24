import unicodedata
import unittest

from tools.pipeline import checks as K
from tools.pipeline.config import DEFAULTS
from tools.pipeline.text import norm, words

SENTENCE = "यह किताब बहुत अच्छी है ।"          # five words; the last mark is punctuation only
ACCENTED = "Crème brûlée, déjà vu!"


class TextTest(unittest.TestCase):
    def test_vowel_signs_do_not_cut_words(self):
        self.assertEqual(words(SENTENCE), ["यह", "किताब", "बहुत", "अच्छी", "है"])
        self.assertEqual(norm("किताब।"), "किताब")

    def test_decomposed_accents_equal_composed(self):
        nfd = unicodedata.normalize("NFD", ACCENTED)
        self.assertNotEqual(nfd, ACCENTED)
        self.assertEqual([norm(w) for w in words(nfd)], [norm(w) for w in words(ACCENTED)])
        self.assertEqual(norm("Déjà"), "déjà")

    def test_punctuation_and_joiners_are_dropped(self):
        self.assertEqual(words("e-mail - 3.5 ... ok"), ["e-mail", "3.5", "ok"])
        self.assertEqual([norm(w) for w in ("E-mail", "3.5", "a\u200db")], ["email", "35", "ab"])

    def test_checks_count_real_words(self):
        script = K.check_script({"script": SENTENCE}, dict(DEFAULTS), [], lambda t: 0, lambda t: "PASS",
                                {})
        self.assertEqual(script["facts"]["words"], 5)
        beats = K.check_beats({"beats": [{"t": 1, "onscreen": "किताब बहुत अच्छी"}]}, dict(DEFAULTS))
        self.assertEqual(beats["failures"], [])


if __name__ == "__main__":
    unittest.main()
