"""Word-level speech-to-text for the sos-select kit. MIT License (see repo LICENSE).

  python stt.py VOICE.wav --engine auto|elevenlabs|whisper [--model scribe_v2] [--language en] > stt.json
  python stt.py --words-from-text script.txt --duration 30 > stt.json     (no audio engine needed)

Output: {"engine", "language", "words": [{"type": "word", "text", "start", "end"}], "segments": [...]}
Rules: engine "elevenlabs" never falls back (a failure stops the run); "auto" tries ElevenLabs when
ELEVENLABS_API_KEY is set, else faster-whisper, else words timed from the script with needs_yes (the owner checks).
--language is the SPOKEN language (config speech_language; none = auto-detect). Words are always stripped.
"""
import argparse, json, os, re, sys, unicodedata, uuid, urllib.error, urllib.request
from pathlib import Path

SCRIBE_URL = "https://api.elevenlabs.io/v1/speech-to-text"


class SttError(ValueError):
    pass


SEGMENT_GAP_S = 0.5
ERROR_BODY_CHARS = 200
SENTENCE_END = ".?!।॥…؟。"      # the same rule in stt.py and words.py (each file stands alone)


def ends_sentence(text):
    """Ends with . ? ! (or the mark of another script), also with closing quotes or brackets after it."""
    i = len(text)
    while i and (text[i - 1] in "\"'" or unicodedata.category(text[i - 1]) in ("Pe", "Pf", "Pi")):
        i -= 1
    return i > 0 and text[i - 1] in SENTENCE_END


def segments_from_words(words, gap=SEGMENT_GAP_S):
    """Scribe returns words only: a segment ends at a pause >= gap or at a sentence end (translated captions need them).
    "words" is the COUNT of words (tools.pipeline.align reads it)."""
    segs, cur = [], []
    for w in words:
        if cur and (w["start"] - cur[-1]["end"] >= gap or ends_sentence(cur[-1]["text"])):
            segs.append(cur); cur = []
        cur.append(w)
    if cur:
        segs.append(cur)
    return [{"text": " ".join(w["text"] for w in s), "start": s[0]["start"], "end": s[-1]["end"],
             "words": len(s)} for s in segs]


def from_scribe(resp):
    words = [{"type": "word", "text": w["text"].strip(), "start": float(w["start"]), "end": float(w["end"])}
             for w in resp.get("words", []) if w.get("type", "word") == "word" and (w.get("text") or "").strip()
             and w.get("start") is not None and w.get("end") is not None]      # a word without times times nothing
    return {"engine": "elevenlabs", "language": resp.get("language_code"), "words": words,
            "segments": segments_from_words(words)}


def from_whisper(segments, language):
    words, segs = [], []
    for s in segments:
        segs.append({"text": s.text.strip(), "start": float(s.start), "end": float(s.end),
                     "words": len([w for w in (s.words or []) if w.word.strip()])})
        for w in (s.words or []):
            if w.word.strip():
                words.append({"type": "word", "text": w.word.strip(), "start": float(w.start), "end": float(w.end)})
    return {"engine": "whisper", "language": language, "words": words, "segments": segs}


def from_text(text, duration):
    """Evenly timed words for a voice-less dry run (demo, tests, storyboards before recording)."""
    toks = text.split()
    if not toks or duration <= 0:
        raise SttError("words-from-text needs text and a positive --duration")
    step = duration / len(toks)
    words = [{"type": "word", "text": t, "start": round(i * step, 3), "end": round((i + 1) * step, 3)}
             for i, t in enumerate(toks)]
    return {"engine": "text", "language": None, "words": words, "segments": []}


def _multipart(fields, file_field, path):
    """The file goes as "audio" + its suffix: the owner's file name is private and could break the header."""
    b = uuid.uuid4().hex
    suffix = Path(path).suffix
    name = "audio" + (suffix if re.fullmatch(r"\.[A-Za-z0-9]{1,8}", suffix) else "")
    out = []
    for k, v in fields.items():
        out.append(f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
    out.append(f'--{b}\r\nContent-Disposition: form-data; name="{file_field}"; filename="{name}"\r\n'
               f'Content-Type: application/octet-stream\r\n\r\n'.encode() + Path(path).read_bytes() + b"\r\n")
    out.append(f"--{b}--\r\n".encode())
    return b"".join(out), b


def _safe(message, key):
    """One line, without the key."""
    return " ".join(message.replace(key, "***").split())


def scribe(path, model, language=None, key=None):
    key = (key or os.environ.get("ELEVENLABS_API_KEY") or "").strip()
    if not key:
        raise SttError("ELEVENLABS_API_KEY is not set")
    if not (key.isascii() and key.isprintable()) or " " in key:       # urllib would quote it in its own error
        raise SttError("ELEVENLABS_API_KEY is not a valid key (spaces, line breaks or non-ASCII characters)")
    fields = {"model_id": model, "timestamps_granularity": "word", "tag_audio_events": "false"}
    if language:
        fields["language_code"] = language
    body, b = _multipart(fields, "file", path)
    req = urllib.request.Request(SCRIBE_URL, data=body, method="POST", headers={
        "xi-api-key": key, "Content-Type": f"multipart/form-data; boundary={b}"})
    try:
        with urllib.request.urlopen(req, timeout=600) as r:
            return from_scribe(json.loads(r.read().decode("utf-8")))
    except urllib.error.HTTPError as e:                 # quota, bad key: the body says which
        try:
            answer = e.read().decode("utf-8", "replace")
            e.close()
        except Exception:
            answer = ""
        raise SttError(f"ElevenLabs Scribe failed: HTTP {e.code}: {_safe(answer, key)[:ERROR_BODY_CHARS]}") from None
    except Exception as e:  # network, JSON
        raise SttError(f"ElevenLabs Scribe failed: {_safe(str(e), key)}") from None


def whisper(path, model="small", language=None):
    try:
        from faster_whisper import WhisperModel
    except ImportError as e:
        raise SttError("faster-whisper is not installed (pip install faster-whisper)") from e
    try:
        segs, info = WhisperModel(model, compute_type="int8").transcribe(str(path), word_timestamps=True,
                                                                        language=language)
        return from_whisper(list(segs), info.language)          # the work happens while segs is read
    except Exception as e:  # model download, unreadable audio
        raise SttError(f"faster-whisper failed: {e}") from e


def transcribe(path, engine, model="scribe_v2", whisper_model="small", language=None, script=None, duration=None):
    """language = the spoken language (None = auto-detect). script + duration let `auto` fall back to
    script-timed words (needs_yes) on a machine with no key and no faster-whisper. No audio is never a fallback."""
    if not (Path(path).is_file() and Path(path).stat().st_size):
        raise SttError(f"audio file is missing or empty: {path}")
    if engine == "elevenlabs":
        return scribe(path, model, language)          # no fallback, by design
    if engine == "whisper":
        return whisper(path, whisper_model, language)
    if engine == "auto":
        if os.environ.get("ELEVENLABS_API_KEY"):
            try:
                return scribe(path, model, language)
            except SttError as e:
                print(f"stt: {e}; falling back to whisper (engine auto)", file=sys.stderr)
        try:
            return whisper(path, whisper_model, language)
        except SttError as e:
            if not (script and duration):
                raise
            print(f"stt: {e}; timing words from the script instead (you will be asked to check)", file=sys.stderr)
            return {**from_text(script, duration), "needs_yes": True}
    raise SttError(f"unknown engine {engine!r} (auto|elevenlabs|whisper; use --words-from-text for none)")


def main(argv=None):
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("audio", nargs="?")
    ap.add_argument("--engine", default="auto")
    ap.add_argument("--model", default="scribe_v2")
    ap.add_argument("--whisper-model", default="small")
    ap.add_argument("--language")
    ap.add_argument("--words-from-text")
    ap.add_argument("--duration", type=float, default=0)
    a = ap.parse_args(argv)
    try:
        if a.words_from_text:
            res = from_text(Path(a.words_from_text).read_text(encoding="utf-8-sig"), a.duration)
        elif a.audio:
            res = transcribe(a.audio, a.engine, a.model, a.whisper_model, a.language)
        else:
            raise SttError("give an audio file or --words-from-text")
    except (ValueError, OSError) as e:       # SttError is a ValueError
        print(json.dumps({"error": str(e)}))
        return 2
    print(json.dumps(res, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
