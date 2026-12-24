"""Turn timed words (stt.py or tools.pipeline.align output) into the caption JSON the engine reads.
MIT License (see repo LICENSE).

  python words.py words.json --boxes boxes.json --fix fix.json > captions.json
  python words.py lines.json --phrases > captions.json        (translated captions: {"lines":[{text,start,end}]})

fix.json  : {"replace": {"chat gpt": "ChatGPT"}, "drop": ["um"], "glue": [["Note", "book"]]}  (whole words only)
boxes.json: ["ChatGPT", "free tools"]  what gets the highlight box (max one box per phrase)
Output    : {"phrases": [[{"w", "s", "e", "box"?}, ...], ...]}   "box" = how many words the box covers, from here
A words.json of translated captions ("mode": "phrase") is read as lines without --phrases; --fix and --boxes do not
work on whole lines, and a line longer than two caption lines is split at word boundaries
(text without spaces: between characters). Bad input is one `words: ...` line on stderr and exit 2.
"""
import argparse, json, math, sys, unicodedata
from pathlib import Path

MAX_CHARS, MAX_WORDS, GAP_S = 22, 4, 0.35
PHRASE_CHARS = 44            # a whole translated line: about two caption lines in the engine
NO_LINE_END = "\u0e40\u0e41\u0e42\u0e43\u0e44\u0ec0\u0ec1\u0ec2\u0ec3\u0ec4\u200d"   # Thai, Lao vowels before their consonant
NO_LINE_START = "\u0e30\u0e32\u0e33\u0e45\u0e46\u0eb0\u0eb2\u0eb3"                      # and the ones after it
JOINERS = "\u200c\u200d"
MID_SENTENCE = ",;:-\u2013\u2014\u060c\u3001\uff0c"           # a sentence end replaces these
QUOTES = '"\''
SENTENCE_END = ".?!।॥…؟。"      # the same rule in stt.py and words.py (each file stands alone)


def ends_sentence(text):
    """Ends with . ? ! (or the mark of another script), also with closing quotes or brackets after it."""
    i = len(text)
    while i and (text[i - 1] in QUOTES or unicodedata.category(text[i - 1]) in ("Pe", "Pf", "Pi")):
        i -= 1
    return i > 0 and text[i - 1] in SENTENCE_END


def key(word):
    """The word as compared: NFC, casefold, letters, marks and numbers only. The same rule as the pipeline's
    tools/pipeline/text.py norm(); \\w is not used because it cuts vowel signs off words in many scripts."""
    folded = unicodedata.normalize("NFC", unicodedata.normalize("NFC", word).casefold())
    return "".join(c for c in folded if unicodedata.category(c)[0] in "LMN")


def split_word(token):
    """(punctuation before, word, punctuation after). The word runs from the first to the last letter, mark or
    number, with the joiners that close it."""
    at = [i for i, c in enumerate(token) if unicodedata.category(c)[0] in "LMN"]
    if not at:
        return token, "", ""
    end = at[-1] + 1
    while end < len(token) and token[end] in JOINERS:
        end += 1
    return token[:at[0]], token[at[0]:end], token[end:]


def visible_len(text):
    """The length the eye sees: vowel signs, other marks and joiners take no room of their own."""
    return sum(1 for c in text if unicodedata.category(c) != "Cf" and unicodedata.category(c)[0] != "M")


def load_words(data):
    """Accepts stt.py output (words with type) and align output (words without type)."""
    ws = data["words"] if isinstance(data, dict) else data
    return [{"w": w["text"].strip(), "s": float(w["start"]), "e": float(w["end"])}
            for w in ws if w.get("type", "word") == "word" and (w["text"] or "").strip()
            and w["start"] is not None and w["end"] is not None]           # null = nothing to time it with


def checked_fix(fix):
    def texts(v):
        return isinstance(v, list) and all(isinstance(x, str) for x in v)
    if not (isinstance(fix, dict) and texts(fix.get("drop", []))
            and isinstance(fix.get("replace", {}), dict) and texts(list(fix.get("replace", {}).values()))
            and isinstance(fix.get("glue", []), list)
            and all(texts(g) and len(g) == 2 for g in fix.get("glue", []))):
        raise ValueError('it must look like {"replace": {"a b": "c"}, "drop": ["um"], "glue": [["a", "b"]]}')
    return fix


def checked_boxes(boxes):
    if not (isinstance(boxes, list) and all(isinstance(b, str) for b in boxes)):
        raise ValueError('it must be a list of words, like ["ChatGPT", "free tools"]')
    return boxes


def drop_words(words, drop):
    """Without the dropped words. A dropped word's sentence end stays: on the last kept word with letters or
    numbers, and a dash or comma left standing after that word goes."""
    out = []
    for w in words:
        if key(w["w"]) not in drop:
            out.append(w)
            continue
        at = next((i for i in range(len(out) - 1, -1, -1) if key(out[i]["w"])), None)
        if at is None or not ends_sentence(w["w"]) or any(ends_sentence(x["w"]) for x in out[at:]):
            continue
        pre, _, post = split_word(w["w"])
        mark = post[next(i for i, c in enumerate(post) if c in SENTENCE_END):]
        if any(c in QUOTES or unicodedata.category(c) in ("Ps", "Pi", "Pf") for c in pre):
            mark = mark[:len(mark) - len(mark.lstrip(SENTENCE_END))]     # its opening quote is gone with it
        out[at] = {**out[at], "w": out[at]["w"].rstrip(MID_SENTENCE) + mark}
        out[at + 1:] = [x for x in out[at + 1:] if x["w"].strip(MID_SENTENCE)]
    return out


def wrap(pre, dst, post):
    """pre + dst + post without a symbol twice: replacing "C++" by "C++" must not give "C++++"."""
    n = next((n for n in range(min(len(pre), len(dst)), 0, -1) if dst.startswith(pre[-n:])), 0)
    pre = pre[:len(pre) - n]
    n = next((n for n in range(min(len(post), len(dst)), 0, -1) if dst.endswith(post[:n])), 0)
    return pre + dst + post[n:]


def crosses_end(seq, tokens, dst=""):
    """True when merging `seq` would swallow a sentence end that the fix entry is not written with: neither its own
    token at that place (`tokens`) nor the same word in `dst` ("Dr. Smith") carries a mark."""
    return any(ends_sentence(w["w"]) and not ends_sentence(token)
               and not any(key(d) == key(w["w"]) and ends_sentence(d) for d in dst.split())
               for w, token in zip(seq[:-1], tokens))


def warn_not_merged(what, seq):
    said = " ".join(w["w"] for w in seq)
    print(f'words: warning: {what} not done across a sentence end: "{said}"', file=sys.stderr)


def apply_fix(words, fix):
    """Nothing is merged across a sentence end, unless the fix entry is written with that mark; else a warning."""
    drop = {key(d) for d in fix.get("drop", [])} - {""}        # "" would match every bare punctuation mark
    words = drop_words(words, drop)
    for a, b in fix.get("glue", []):
        out = []
        for w in words:
            if out and key(a) and key(b) and key(out[-1]["w"]) == key(a) and key(w["w"]) == key(b):
                if not crosses_end([out[-1], w], [a]):
                    out[-1] = {"w": out[-1]["w"].rstrip() + w["w"], "s": out[-1]["s"], "e": w["e"]}
                    continue
                warn_not_merged(f'glue "{a}" + "{b}"', [out[-1], w])
            out.append(w)
        words = out
    for src, dst in fix.get("replace", {}).items():
        tokens = src.split()
        want = [key(t) for t in tokens]
        n = len(want)
        if not n or "" in want:
            continue
        out, i = [], 0
        while i < len(words):
            seq = words[i:i + n]
            if len(seq) == n and [key(w["w"]) for w in seq] == want:
                if not crosses_end(seq, tokens, dst):
                    pre, post = split_word(seq[0]["w"])[0], split_word(seq[-1]["w"])[2]
                    out.append({"w": wrap(pre, dst, post), "s": seq[0]["s"], "e": seq[-1]["e"]})
                    i += n
                    continue
                warn_not_merged(f'replace "{src}"', seq)
            out.append(words[i]); i += 1
        words = out
    return words


def phrases(words, max_chars=MAX_CHARS, max_words=MAX_WORDS, gap=GAP_S):
    out, cur = [], []
    for w in words:
        text = " ".join(x["w"] for x in cur + [w])
        if cur and (visible_len(text) > max_chars or len(cur) >= max_words or w["s"] - cur[-1]["e"] > gap
                    or ends_sentence(cur[-1]["w"])):
            out.append(cur); cur = []
        cur.append(w)
    if cur:
        out.append(cur)
    return out


def mark_boxes(phr, boxes):
    """An entry boxes the run of words of one phrase that spells it: "free tools" covers two words, or the one word
    "free-tools" ("box" = the number of words). At most one box per phrase: the first place, the longest run there.
    An entry found in no phrase is named on stderr."""
    want = {b: "".join(key(t) for t in b.split()) for b in boxes}
    found = set()
    for p in phr:
        keys, boxed = [key(w["w"]) for w in p], False
        for k, w in enumerate(p):
            if not keys[k]:                                    # a box never starts or ends on a bare mark
                continue
            joined, longest = "", 0
            for n, last in enumerate(keys[k:], 1):
                joined += last
                hits = [entry for entry, spelled in want.items() if last and spelled == joined]
                if hits:
                    found.update(hits)
                    longest = n
            if longest and not boxed:
                w["box"], boxed = longest, True
    for entry in want:
        if entry not in found:
            print(f'words: warning: no phrase holds the box entry "{entry}"', file=sys.stderr)
    return phr


def clusters(token):
    """The token in the pieces it may be cut between: a letter keeps its marks, joiners and closing punctuation."""
    out = []
    for c in token:
        cat = unicodedata.category(c)
        if out and (cat[0] == "M" or cat in ("Cf", "Pe", "Pf", "Po") or c in NO_LINE_START
                    or out[-1][-1] in NO_LINE_END or unicodedata.combining(out[-1][-1]) == 9):    # 9 = virama
            out[-1] += c
        else:
            out.append(c)
    return out


def cut(token, limit):
    """[token], or about equal pieces of at most `limit` visible characters for text written without spaces
    (Chinese, Japanese, Thai) and very long words."""
    total = visible_len(token)
    if total <= limit:
        return [token]
    target = math.ceil(total / math.ceil(total / limit))
    out = [""]
    for c in clusters(token):
        if out[-1] and visible_len(out[-1] + c) > target:
            out.append("")
        out[-1] += c
    return out


def split_line(text, limit=PHRASE_CHARS):
    """The line cut at word boundaries into pieces of at most `limit` visible characters, about equally long (no
    single word left over). A word longer than that is cut inside (cut())."""
    tokens = [(piece, i > 0) for token in text.split() for i, piece in enumerate(cut(token, limit))]

    def pack(size):
        out = []
        for piece, inside in tokens:                        # inside a word: no space when rejoined
            joined = out[-1] + ("" if inside else " ") + piece if out else piece
            if out and visible_len(joined) <= size:
                out[-1] = joined
            else:
                out.append(piece)
        return out

    count = len(pack(limit))
    while limit > 1 and len(pack(limit - 1)) == count:
        limit -= 1
    return pack(limit)


def phrase_mode(data):
    """Translated captions: whole lines shown as they are (no per-word timing exists). A line too long for two
    caption lines is split, and its time is shared by visible length."""
    out = []
    for ln in data["lines"]:
        text = ln["text"].strip()
        if not text:
            continue
        start, end = float(ln["start"]), float(ln["end"])
        parts = split_line(text) if visible_len(text) > PHRASE_CHARS else [text]
        sizes = [max(visible_len(x), 1) for x in parts]
        done = 0
        for part, size in zip(parts, sizes):
            a = start + (end - start) * done / sum(sizes)
            done += size
            b = end if done == sum(sizes) else start + (end - start) * done / sum(sizes)
            out.append([{"w": part, "s": round(a, 3), "e": round(b, 3)}])
    return out


def read_json(path, use):
    """use(the parsed file). Whatever is wrong with it is a ValueError that names the file."""
    try:
        return use(json.loads(Path(path).read_text(encoding="utf-8-sig")))
    except OSError as e:
        raise ValueError(f"cannot read {path}: {e.strerror or e}") from None
    except KeyError as e:
        raise ValueError(f"{path}: missing {e}") from None
    except (ValueError, TypeError, AttributeError) as e:
        raise ValueError(f"{path}: {e}") from None


def captions(a):
    def source(data):
        if a.phrases or (isinstance(data, dict) and data.get("mode") == "phrase"):   # align's translated words.json
            if a.fix or a.boxes:
                raise ValueError("--fix and --boxes do not work on translated captions (whole lines)")
            return None, phrase_mode(data)
        return load_words(data), None
    ws, phr = read_json(a.src, source)
    if phr is None:
        if a.fix:
            ws = read_json(a.fix, lambda fix: apply_fix(ws, checked_fix(fix)))
        phr = phrases(ws, a.max_chars)
        if a.boxes:
            phr = read_json(a.boxes, lambda boxes: mark_boxes(phr, checked_boxes(boxes)))
    return phr


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("--fix")
    ap.add_argument("--boxes")
    ap.add_argument("--phrases", action="store_true")
    ap.add_argument("--max-chars", type=int, default=MAX_CHARS)
    a = ap.parse_args(argv)
    try:
        phr = captions(a)
    except ValueError as e:
        print("words: " + " ".join(str(e).split()), file=sys.stderr)
        return 2
    print(json.dumps({"phrases": phr}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
