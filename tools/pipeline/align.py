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


def transcribe(kit, media_path, cfg, text, duration):
    """Speech-to-text through the preset kit's stt.py. `kit` = that module; a failure of the chosen engine raises.
    `stt: none` = evenly timed script words, which the owner has to check."""
    if cfg["stt"] == "none":
        return {**kit.from_text(text, duration), "needs_yes": True}
    return kit.transcribe(media_path, cfg["stt"], cfg["scribe_model"], cfg["whisper_model"],
                          cfg["speech_language"], script=text, duration=duration)


def word_clock(stt, script, spoken, cfg, duration=None):
    """The words.json content. spoken mode: the words said (`spoken`, else the script) with their times.
    translated mode (E4): the script's lines, in the caption language, over the speech segments. Script-timed
    words (no engine) have no segments: the lines then share the whole clip, and the owner is asked."""
    if cfg["caption_mode"] != "translated":
        res = {"mode": "word", **align_words(spoken or script, stt["words"], cfg["align_min_match"])}
    else:
        lines = [ln for ln in script.splitlines() if ln.strip()]
        segments = stt.get("segments") or []
        if not segments and stt.get("needs_yes") and duration:
            segments = [{"start": 0.0, "end": float(duration), "words": len(words(spoken or script))}]
        timed = spread_lines(lines, segments)
        if not timed:
            raise ValueError("the script has no caption lines to time")
        res = {"mode": "phrase", "lines": timed, "match": None, "wer": None, "words": segments, "needs_yes": False}
    res["needs_yes"] = bool(res["needs_yes"] or stt.get("needs_yes"))
    return res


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


def _lengthen(out, segments):
    """Give every line a length when one got none (a tiny share of the text next to a pause). The work is done in
    speech time (the pauses cut out, whole ms), so no line can start or end in a pause; neighbours make room."""
    spans, total = [], 0                                    # (start in speech time, segment start, length)
    for seg in segments:
        a, b = round(seg["start"] * 1000), round(seg["end"] * 1000)
        if b > a:
            spans.append((total, a, b - a))
            total += b - a
    if total < len(out):
        raise ValueError(f"the speech is too short to time {len(out)} caption lines")
    least = min(MIN_WORD_MS, total // len(out))

    def to_speech(t):
        ms = round(t * 1000)
        for off, a, length in spans:
            if ms <= a + length:
                return off + max(ms - a, 0)
        return total

    times, prev = [], 0
    for ln in out:
        s = max(to_speech(ln["start"]), prev)
        prev = max(to_speech(ln["end"]), s + least)
        times.append([s, prev])
    limit = total
    for t in reversed(times):                               # what ran past the end moves back
        t[1] = min(t[1], limit)
        limit = t[0] = min(t[0], t[1] - least)
    for ln, (s, e) in zip(out, times):                      # a shared edge: starts go right, ends stay left
        ln["start"] = next((a + s - off) / 1000 for off, a, length in spans if s < off + length)
        ln["end"] = next((a + e - off) / 1000 for off, a, length in spans if e <= off + length)


def spread_lines(lines, segments):
    """translated mode (E4): caption lines (caption language) over the speech segments [{"start","end","words"}].
    Each line gets a share of the SPOKEN words equal to its share of the caption text, so lines follow the speech:
    a line may span a pause but never starts or ends inside one, and always ends after it starts."""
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
    if any(ln["end"] <= ln["start"] for ln in out):
        _lengthen(out, segments)
    return out
