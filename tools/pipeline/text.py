"""The one word rule, for every script. A word is what stands between spaces: `\\w` does not match combining marks,
so it cuts words apart in scripts with vowel signs."""
import unicodedata


def norm(word):
    """The word as compared: NFC, casefold, letters, marks and numbers only (punctuation and joiners dropped)."""
    folded = unicodedata.normalize("NFC", unicodedata.normalize("NFC", word).casefold())
    return "".join(c for c in folded if unicodedata.category(c)[0] in "LMN")


def words(text):
    """Whitespace words that hold at least one letter or number, punctuation kept."""
    return [w for w in text.split() if any(unicodedata.category(c)[0] in "LN" for c in w)]
