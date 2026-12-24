"""Word clock without a human check: speech-to-text words are matched to the APPROVED script with difflib.
spoken mode: every script word gets the time of its matched spoken word (unmatched words are spread between
neighbours). translated mode (speech in one language, captions in another): each script line gets the time of
the speech segments, spread by length. The owner is asked only when the match is under align_min_match."""
import difflib
import re

TOKEN = re.compile(r"[\w'’]+", re.U)


def tokens(text):
    return [t.lower().strip("'’") for t in TOKEN.findall(text)]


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


def align_words(script_text, stt_words, min_match):
    """stt_words = [{"text","start","end"}] (word level). Script words keep their punctuation (captions break on it).
    Returns {words: [{text,start,end,matched}], match, wer, needs_yes}."""
    script_raw = [w for w in script_text.split() if tokens(w)]
    ref = [tokens(w)[0] for w in script_raw]
    spoken = [w for w in stt_words if tokens(w["text"])]
    hyp = [tokens(w["text"])[0] for w in spoken]
    sm = difflib.SequenceMatcher(None, ref, hyp, autojunk=False)
    times = [None] * len(ref)
    for a, b, n in sm.get_matching_blocks():
        for k in range(n):
            times[a + k] = (spoken[b + k]["start"], spoken[b + k]["end"])
    out = []
    for i, word in enumerate(script_raw):
        if times[i] is not None:
            out.append({"text": word, "start": round(times[i][0], 3), "end": round(times[i][1], 3), "matched": True})
            continue
        run_start = i
        while run_start > 0 and times[run_start - 1] is None:
            run_start -= 1
        run_end = next((j for j in range(i + 1, len(ref)) if times[j]), len(ref))
        before = times[run_start - 1][1] if run_start > 0 else (spoken[0]["start"] if spoken else 0.0)
        after = times[run_end][0] if run_end < len(ref) else (spoken[-1]["end"] if spoken else before)
        span = max(after - before, 0.0) / (run_end - run_start)
        s = before + span * (i - run_start)
        out.append({"text": word, "start": round(s, 3), "end": round(s + span, 3), "matched": False})
    match = round(sm.ratio(), 3) if ref else 0.0
    return {"words": out, "match": match, "wer": wer(ref, hyp), "needs_yes": match < min_match}


def _seg_words(seg):
    return seg.get("words") if isinstance(seg.get("words"), int) else max(len(seg.get("text", "").split()), 1)


def _time_at(pos, segments, start_of_line):
    """Time of spoken-word position pos. A line START that falls on a segment edge goes to the next segment's
    start (never inside a pause); a line END stays at the end of its segment."""
    acc = 0
    for seg in segments:
        n = _seg_words(seg)
        inside = pos < acc + n if start_of_line else pos <= acc + n
        if inside:
            return seg["start"] + (seg["end"] - seg["start"]) * (pos - acc) / n
        acc += n
    return segments[-1]["end"]


def spread_lines(lines, segments):
    """translated mode (E4): caption lines (caption language) over the speech segments [{"start","end","words"}].
    Each line gets a share of the SPOKEN words equal to its share of the caption text, so lines follow the speech
    and skip the pauses."""
    if not lines or not segments:
        return []
    total_words = sum(_seg_words(s) for s in segments)
    total_chars = sum(max(len(ln), 1) for ln in lines)
    out, pos = [], 0.0
    for ln in lines:
        share = total_words * max(len(ln), 1) / total_chars
        out.append({"text": ln, "start": round(_time_at(pos, segments, True), 3),
                    "end": round(_time_at(pos + share, segments, False), 3)})
        pos += share
    return out
