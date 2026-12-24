"""Word clock without a human check: speech-to-text words are matched to the APPROVED script with difflib.
spoken mode: every script word gets the time of its matched spoken word (unmatched words are spread between
neighbours). translated mode (speech in one language, captions in another): each script line gets the time of
the speech segments, spread by length. The owner is asked only when the match is under align_min_match.
A transcript or segment list that cannot time anything is a ValueError: a machine problem, never a question."""
import difflib

from tools.pipeline.text import norm, words

MIN_WORD_MS = 60        # an unmatched word given less than this would only flash on screen


def tokens(text):
    return [norm(w) for w in words(text)]


def wer(ref, hyp):
    """Word error rate of hyp against ref (token lists), Levenshtein on words."""
    if not ref:
        return 0.0 if not hyp else 1.0
    prev = list(range(len(hyp) + 1))
    for i, r in enumerate(ref, 1):
        cur = [i]
        for j, h in enumerate(hyp, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (r != h)))
        prev = cur
    return round(prev[-1] / len(ref), 3)


def _monotonic_ms(spoken):
    """STT times as whole milliseconds that never go backwards or overlap."""
    out, last = [], 0
    for w in spoken:
        start = max(round(w["start"] * 1000), last)
        last = max(round(w["end"] * 1000), start)
        out.append((start, last))
    return out


def _fill(spans, first, last):
    """Give every None span (unmatched, or matched to a zero-length STT word) a time, in place. A run is spread
    over the gap between its timed neighbours; while the gap gives each word under MIN_WORD_MS it takes in a
    neighbouring word (the one before, else the one after) and they share that time evenly."""
    i, n = 0, len(spans)
    while i < n:
        if spans[i] is not None:
            i += 1
            continue
        left, right = i, i + 1
        while right < n and spans[right] is None:
            right += 1
        lo = spans[left - 1][1] if left else first
        hi = spans[right][0] if right < n else last
        while hi - lo < (right - left) * MIN_WORD_MS:
            if left:
                left -= 1
                lo = spans[left][0]
            elif right < n:
                if spans[right] is not None:
                    hi = spans[right][1]
                right += 1
                if right == n:
                    hi = max(hi, last)
            elif hi - lo >= right - left:                   # a very short clip: nothing more to share
                break
            else:
                raise ValueError("speech-to-text gave no usable times: the words have no duration")
        count = right - left
        for k in range(count):
            spans[left + k] = (lo + (hi - lo) * k // count, lo + (hi - lo) * (k + 1) // count)
        i = right


def align_words(script_text, stt_words, min_match):
    """stt_words = [{"text","start","end"}] (word level). Script words keep their punctuation (captions break on it).
    Returns {words: [{text,start,end,matched}], match, wer, needs_yes}."""
    script_raw = words(script_text)
    ref = [norm(w) for w in script_raw]
    spoken = [w for w in stt_words if words(w["text"])]
    if not spoken:
        raise ValueError("speech-to-text returned no words: the transcript is empty")
    hyp = [norm(w["text"]) for w in spoken]
    stt_ms = _monotonic_ms(spoken)
    sm = difflib.SequenceMatcher(None, ref, hyp, autojunk=False)
    spans, matched = [None] * len(ref), [False] * len(ref)
    for a, b, n in sm.get_matching_blocks():
        for k in range(n):
            matched[a + k] = True
            start, end = stt_ms[b + k]
            spans[a + k] = (start, end) if end > start else None
    _fill(spans, stt_ms[0][0], stt_ms[-1][1])
    out = [{"text": word, "start": s / 1000, "end": e / 1000, "matched": m}
           for word, (s, e), m in zip(script_raw, spans, matched)]
    match = round(sm.ratio(), 3) if ref else 0.0
    return {"words": out, "match": match, "wer": wer(ref, hyp), "needs_yes": match < min_match}


def _seg_words(seg):
    """The segment's word count; without one, the words in its text (none for punctuation only)."""
    if isinstance(seg.get("words"), int):
        return seg["words"]
    return len(words(seg["text"])) if "text" in seg else 1


def _time_at(chars, total_chars, total_words, segments, start_of_line):
    """Time of the spoken-word position total_words * chars / total_chars, compared in whole numbers so that an
    edge is hit exactly. A line START on (or rounding to) a segment's end goes to the next segment's start (never
    inside a pause); a line END stays at the end of its segment."""
    pos, acc = total_words * chars, 0                      # pos and acc * total_chars share one unit
    for seg in segments:
        n = _seg_words(seg)
        edge = (acc + n) * total_chars
        if pos < edge or (pos == edge and not start_of_line):
            into = max(pos - acc * total_chars, 0)         # under 0: moved on from the previous segment's end
            t = round(seg["start"] + (seg["end"] - seg["start"]) * into / (n * total_chars), 3)
            if not start_of_line or t < round(seg["end"], 3):
                return t
        acc += n
    return round(segments[-1]["end"], 3)


def spread_lines(lines, segments):
    """translated mode (E4): caption lines (caption language) over the speech segments [{"start","end","words"}].
    Each line gets a share of the SPOKEN words equal to its share of the caption text, so lines follow the speech:
    a line may span a pause but never starts or ends inside one."""
    if not lines:
        return []
    segments = [s for s in segments if _seg_words(s) > 0]
    if not segments:
        raise ValueError("no speech segments with words to time the caption lines over")
    total_words = sum(_seg_words(s) for s in segments)
    total_chars = sum(max(len(ln), 1) for ln in lines)
    out, chars = [], 0
    for ln in lines:
        start = _time_at(chars, total_chars, total_words, segments, True)
        chars += max(len(ln), 1)
        out.append({"text": ln, "start": start,
                    "end": _time_at(chars, total_chars, total_words, segments, False)})
    return out
