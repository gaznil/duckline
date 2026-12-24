"""Turn timed words (stt.py or tools.pipeline.align output) into the caption JSON the engine reads.
MIT License (see repo LICENSE).

  python words.py words.json --boxes boxes.json --fix fix.json > captions.json
  python words.py lines.json --phrases > captions.json        (translated captions: {"lines":[{text,start,end}]})

fix.json  : {"replace": {"chat gpt": "ChatGPT"}, "drop": ["um"], "glue": [["Note", "book"]]}  (whole words only)
boxes.json: ["ChatGPT", "free"]  words that get the highlight box (max one box per phrase)
Output    : {"phrases": [[{"w", "s", "e", "box"?}, ...], ...]}
A words.json of translated captions ("mode": "phrase") is read as lines without --phrases.
"""
import argparse, json, sys, unicodedata
from pathlib import Path

MAX_CHARS, MAX_WORDS, GAP_S = 22, 4, 0.35
JOINERS = "\u200c\u200d"
SENTENCE_END = ".?!।॥…؟。"      # the same rule in stt.py and words.py (each file stands alone)


def ends_sentence(text):
    """Ends with . ? ! (or the mark of another script), also with closing quotes or brackets after it."""
    i = len(text)
    while i and (text[i - 1] in "\"'" or unicodedata.category(text[i - 1]) in ("Pe", "Pf", "Pi")):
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
            for w in ws if w.get("type", "word") == "word" and (w.get("text") or "").strip()
            and w.get("start") is not None and w.get("end") is not None]


def apply_fix(words, fix):
    drop = {key(d) for d in fix.get("drop", [])} - {""}        # "" would match every bare punctuation mark
    words = [w for w in words if key(w["w"]) not in drop]
    for a, b in fix.get("glue", []):
        out = []
        for w in words:
            if out and key(a) and key(b) and key(out[-1]["w"]) == key(a) and key(w["w"]) == key(b):
                out[-1] = {"w": out[-1]["w"].rstrip() + w["w"], "s": out[-1]["s"], "e": w["e"]}
            else:
                out.append(w)
        words = out
    for src, dst in fix.get("replace", {}).items():
        want = [key(s) for s in src.split()]
        n = len(want)
        if not n or "" in want:
            continue
        out, i = [], 0
        while i < len(words):
            seq = words[i:i + n]
            if len(seq) == n and [key(w["w"]) for w in seq] == want:
                pre, post = split_word(seq[0]["w"])[0], split_word(seq[-1]["w"])[2]
                out.append({"w": pre + dst + post, "s": seq[0]["s"], "e": seq[-1]["e"]})
                i += n
            else:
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
    want = {key(b) for b in boxes} - {""}
    for p in phr:
        for k, w in enumerate(p):
            if key(w["w"]) in want:
                w["box"] = 1
                break                      # max one box per phrase
    return phr


def phrase_mode(data):
    """Translated captions: one caption per line, shown whole (no per-word timing exists)."""
    return [[{"w": ln["text"].strip(), "s": float(ln["start"]), "e": float(ln["end"])}]
            for ln in data["lines"] if ln["text"].strip()]


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("--fix")
    ap.add_argument("--boxes")
    ap.add_argument("--phrases", action="store_true")
    ap.add_argument("--max-chars", type=int, default=MAX_CHARS)
    a = ap.parse_args(argv)
    data = json.loads(Path(a.src).read_text(encoding="utf-8-sig"))
    if a.phrases or (isinstance(data, dict) and data.get("mode") == "phrase"):     # align's translated words.json
        phr = phrase_mode(data)
    else:
        ws = load_words(data)
        if a.fix:
            ws = apply_fix(ws, json.loads(Path(a.fix).read_text(encoding="utf-8-sig")))
        phr = phrases(ws, a.max_chars)
        if a.boxes:
            phr = mark_boxes(phr, json.loads(Path(a.boxes).read_text(encoding="utf-8-sig")))
    print(json.dumps({"phrases": phr}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
