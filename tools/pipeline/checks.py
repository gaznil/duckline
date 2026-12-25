"""Measured checks. Code decides pass/fail; the LLM critic never scores these.
Pure functions (parse_*, check_*) take parsed inputs and are unit-tested. The thin wrappers at the bottom call
ffprobe / ffmpeg / headless Chrome (found by tools.pipeline.env) and are skipped in tests when the tool is missing.
A missing tool raises env.ToolMissing: that is a machine problem, never a failed round (E10).
Every check_* returns {"ok": bool, "failures": [plain sentences], "facts": {...}}."""
import difflib
import importlib.util
import json
import re
import subprocess
from html import unescape
from pathlib import Path

from tools.pipeline import env
from tools.pipeline.text import words as split_words

# "comment" asks only as an instruction: "I read every comment" is not one
COMMENT_ASK = r"comment(?=[\s:]+(?:[\"'“‘]|(?:below|down|the word|your)\b|(?-i:[A-Z0-9]{2,20})\b))"
CTA = (r"follow (?:me|us|for)|save this|subscribe|link in (?:bio|description)|"
       r"dm me|share this|tag (?:a|your|someone)")
ASK_TYPES = ("comment-keyword", "save", "follow", "loop")
KEYWORD = re.compile(r"^[A-Z0-9]{2,20}$")
DETECT_MIN_WORDS = 40          # detect.py says "too short to judge" below this: skipped, not failed
PROBE_KINDS = ("caption", "text", "card")
PROBE_KEYS = ("id", "kind", "x", "y", "w", "h", "font_px")


def result(failures, **facts):
    return {"ok": not failures, "failures": failures, "facts": facts}


# ---------- parsers (pure) ----------
def parse_box(spec_text, label):
    """Read 'LABEL = x A-B, y C-D' from a specs markdown (the one source; never retyped in code)."""
    m = re.search(re.escape(label) + r"\s*=\s*x\s*(\d+)\s*-\s*(\d+),\s*y\s*(\d+)\s*-\s*(\d+)", spec_text)
    if not m:
        raise ValueError(f"specs file has no line '{label} = x A-B, y C-D'")
    x0, x1, y0, y1 = map(int, m.groups())
    return {"x0": x0, "x1": x1, "y0": y0, "y1": y1}


class ProbeError(ValueError):
    """The page itself says what is wrong with the maker's scenes: a failed check, not a broken machine."""


def parse_probe(items):
    """The one probe schema (pipeline/specs/probe.md): a list of {id, kind, x, y, w, h, font_px}."""
    if isinstance(items, dict) and isinstance(items.get("error"), str):
        raise ProbeError(items["error"])
    if not isinstance(items, list):
        raise ValueError("probe output must be a list (pipeline/specs/probe.md)")
    for it in items:
        missing = [k for k in PROBE_KEYS if k not in it]
        if missing or it["kind"] not in PROBE_KINDS:
            raise ValueError(f"probe item {it.get('id')!r} breaks pipeline/specs/probe.md (missing {missing}, "
                             f"kind {it.get('kind')!r})")
    return items


def parse_scenes(js_text):
    """scenes.js = `window.SCENES = <JSON>;` (JSON on purpose, so code can measure it, E8)."""
    body = js_text.strip()
    body = re.sub(r"^(?:(?:/\*.*?\*/|//[^\n]*\n)\s*)*", "", body, flags=re.S)
    m = re.match(r"window\.SCENES\s*=\s*(\{.*\})\s*;?\s*$", body, re.S)
    if not m:
        raise ValueError("scenes.js must be `window.SCENES = {...JSON...};`")
    return json.loads(m.group(1))


def scene_changes(scenes):
    """Every time something new appears: shot starts, card ins/outs, caption phrase starts."""
    times = set()
    for shot in scenes.get("shots", []):
        times.add(shot["a"])
        for c in shot.get("cards", []):
            times.add(shot["a"] + c.get("at", 0))
            if c.get("out") is not None:
                times.add(shot["a"] + c["out"])
    for ph in scenes.get("phrases", []):
        if ph:
            times.add(ph[0]["s"])
    return sorted(round(t, 3) for t in times)


def words_duration(words_res):
    items = words_res.get("words") or words_res.get("lines") or []
    return max((float(w["end"]) for w in items), default=None)


def parse_ffprobe(obj):
    streams = obj.get("streams", [])
    v = next((s for s in streams if s.get("codec_type") == "video"), None)
    a = next((s for s in streams if s.get("codec_type") == "audio"), None)
    # cover art is a "video" stream too: such a file is still audio only
    moving = any(s.get("codec_type") == "video" and not (s.get("disposition") or {}).get("attached_pic")
                 for s in streams)
    fmt = obj.get("format", {})

    def kbps(s):
        return round(int(s["bit_rate"]) / 1000) if s and s.get("bit_rate") else None

    container = kbps(fmt)                   # webm / mkv store no per-stream rate
    if container is None and fmt.get("size") and float(fmt.get("duration") or 0) > 0:
        container = round(int(fmt["size"]) * 8 / float(fmt["duration"]) / 1000)

    fps = None
    if v and v.get("avg_frame_rate", "0/0") != "0/0":
        n, d = v["avg_frame_rate"].split("/")
        fps = round(int(n) / int(d), 2)
    tags = {**(fmt.get("tags") or {}), **((v or {}).get("tags") or {})}
    return {"width": v and v.get("width"), "height": v and v.get("height"), "fps": fps,
            "duration": float(fmt["duration"]) if fmt.get("duration") else None,
            "video_kbps": v and (kbps(v) or container),
            # a video's container rate includes the picture: never the audio's rate
            "audio_kbps": a and (kbps(a) or (None if moving else container)),
            "creation_time": tags.get("creation_time"), "has_video": v is not None, "has_audio": a is not None}


def parse_loudnorm(stderr):
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", stderr, re.S)
    if not m:
        raise ValueError("no loudnorm JSON in ffmpeg output")
    d = json.loads(m.group(0))
    return {"I": float(d["input_i"]), "TP": float(d["input_tp"])}


def parse_ssim(stderr):
    m = re.search(r"All:([0-9.]+)", stderr)
    if not m:
        raise ValueError("no SSIM in ffmpeg output")
    return float(m.group(1))


def parse_intervals(stderr, kind):
    """kind = black | freeze | silence -> [(start, end)] from ffmpeg *detect filter lines."""
    starts = [float(x) for x in re.findall(rf"{kind}_start:\s*(-?[0-9.]+)", stderr)]
    ends = [float(x) for x in re.findall(rf"{kind}_end:\s*([0-9.]+)", stderr)]
    return [(s, ends[i] if i < len(ends) else None) for i, s in enumerate(starts)]


def parse_peak(stderr):
    m = re.search(r"max_volume:\s*(-?[0-9.]+) dB", stderr)
    return float(m.group(1)) if m else None


# ---------- checks (pure) ----------
def _whole_word(word):
    return r"(?<!\w)" + re.escape(word) + r"(?!\w)"


def _says(word, text):
    return re.search(_whole_word(word), text, re.I) is not None


def _asks(script, keyword):
    """Asks in the script. "comment <the post's keyword>" is one in any case, with or without quotes."""
    comment = COMMENT_ASK
    if keyword:
        comment += r"|comment(?=[\s:]+" + _whole_word(keyword) + ")"
    return len(re.findall(rf"\b(?:{comment}|{CTA})\b", script, re.I))


def _slop_hits(text, lex):
    hits = []
    low = text.lower()
    for item in lex.get("words", []) + lex.get("phrases", []):
        if re.search(r"(?<![\w])" + re.escape(item["find"].lower()) + r"(?![\w])", low):
            hits.append(item["find"])
    for item in lex.get("structures", []):
        if re.search(item["regex"], text, re.M):
            hits.append(item["name"])
    return hits


def check_script(out, cfg, corpus, hook_score, human_verdict, lex, light=False):
    """light=True is the from-video hooks step: the spoken script is the owner's, so no length/human/originality."""
    f = []
    hooks = out.get("hooks", [])
    script = out.get("script", "")
    words = len(split_words(script))
    scores = [round(hook_score(h["text"]), 1) for h in hooks]
    if not light and words > cfg["max_words"]:
        f.append(f"script has {words} words (max {cfg['max_words']} for {cfg['max_video_seconds']} s)")
    if len(hooks) != 3 or len({h.get("formula") for h in hooks}) != 3:
        f.append("need 3 hooks with 3 different formulas")
    if not scores or max(scores) < cfg["hookscore_min"]:
        f.append(f"best hookscore {max(scores or [0])} is under {cfg['hookscore_min']}: write 3 more hooks")
    verdict = None if light or words < DETECT_MIN_WORDS else human_verdict(script)
    if verdict is not None and verdict != "PASS":
        f.append(f"detect.py says {verdict}: rewrite the flagged lines (RULES.md humanizer order)")
    texts = [script] + [h["text"] for h in hooks] + list(out.get("post_captions", []))
    if any("\u2014" in t or " \u2013 " in t for t in texts):
        f.append("em or en dash found (RULES.md rule 5)")
    slop = sorted({hit for t in texts for hit in _slop_hits(t, lex)})
    if slop:
        f.append(f"slop words: {', '.join(slop)}")
    ask = out.get("ask") or {}
    if ask.get("type") not in ASK_TYPES or not ask.get("line"):
        f.append(f"exactly one ask needed: ask = {{type: {'|'.join(ASK_TYPES)}, line}}")
    elif ask["line"].strip().lower() not in script.lower():
        f.append("the ask line is not in the script")
    goal, kw = out.get("goal"), out.get("keyword")
    asks = _asks(script, kw)
    if asks > 1:
        f.append(f"{asks} asks in the script (one ask per post)")
    if goal == "lead":
        if not kw or not KEYWORD.match(kw):
            f.append("lead post needs a keyword: one word, capitals")
        elif ask.get("type") != "comment-keyword" or not _says(kw, script):
            f.append(f"keyword {kw} must be the ask and be said in the video")
        if cfg.get("dm_route") and not (out.get("dm_message") or "").strip():
            f.append("lead post with a DM tool needs dm_message (it is shown at the script gate)")
    elif goal == "reach":
        if kw or ask.get("type") == "comment-keyword":
            f.append("reach post: no keyword ask (end on the payoff or the loop)")
    else:
        f.append("goal must be reach or lead")
    if len(out.get("post_captions", [])) != len(hooks):
        f.append("one post caption per hook")
    if len(out.get("hashtags", [])) != 3:
        f.append("exactly 3 hashtags (RULES.md Instagram caption)")
    ratio = max((difflib.SequenceMatcher(None, script.lower(), c.lower()).ratio() for c in corpus), default=0.0)
    if not light and ratio >= cfg["originality_max_ratio"]:
        f.append(f"too close to an old post (similarity {ratio:.2f}, max {cfg['originality_max_ratio']})")
    return result(f, words=words, hookscores=scores, human=verdict, similarity=round(ratio, 2))


def check_beats(out, cfg, hook_window=3.0, onscreen_max_words=6):
    f = []
    beats = sorted(out.get("beats", []), key=lambda b: b["t"])
    times = [b["t"] for b in beats]
    if not any(0 < t <= hook_window for t in times):
        f.append(f"nothing changes in the first {hook_window:.0f} s")
    gaps = [round(b - a, 2) for a, b in zip(times, times[1:])]
    if gaps and max(gaps) > cfg["max_frame_gap_s"]:
        f.append(f"a beat holds {max(gaps)} s (max {cfg['max_frame_gap_s']})")
    long = [b["onscreen"] for b in beats if len(split_words(b.get("onscreen", ""))) > onscreen_max_words]
    if long:
        f.append(f"on-screen text over {onscreen_max_words} words: {long[0]!r}")
    return result(f, beats=len(beats), max_gap=max(gaps) if gaps else None)


def check_media(facts, kind, cfg):
    """Original phone files only: recompressed chat-app copies lose bitrate, size and the creation time."""
    f, rate = [], None                      # rate None = not known: that one rule is skipped
    if kind == "camera":
        short = min(facts.get("width") or 0, facts.get("height") or 0)
        if short < 1080:
            f.append(f"video is {facts.get('width')}x{facts.get('height')}: send the original file (1080p or more)")
        rate = facts.get("video_kbps")
        if rate is not None and rate < cfg["min_video_kbps"]:
            f.append(f"video bitrate {rate} kbps is a recompressed copy: send the original file")
        if not facts.get("creation_time"):
            f.append("no creation time in the file: looks like a forwarded copy, send the original")
    elif kind == "voice":
        rate = facts.get("audio_kbps")
        if not facts.get("has_audio"):
            f.append("no audio stream")
        elif rate is not None and rate < cfg["min_audio_kbps"]:
            f.append(f"audio {rate} kbps is a voice-note copy: export the original file")
    else:
        f.append(f"media kind must be camera or voice, got {kind!r}")
    return result(f, **facts, bitrate=rate)


def check_align(res, gaps, peak_db, cfg):
    f = []
    if not res.get("words"):
        f.append("no word times came out of speech-to-text")
    long_gaps = [g for g in gaps if g[1] is not None and g[1] - g[0] >= cfg["silence_min_s"]]
    if peak_db is not None and peak_db >= 0.0:
        f.append(f"audio clips (peak {peak_db} dB): re-export the voice lower")
    return result(f, match=res.get("match"), wer=res.get("wer"), silences=long_gaps, peak_db=peak_db)


def check_storyboard(rects_by_t, changes, duration, safe, cfg, hook_window=3.0, scenes_duration=None):
    """rects_by_t = {t: probe list} measured in Chrome, or None when the preset has no probe (pace only).
    changes come from scenes.js and duration from words.json / ffprobe: never from the maker's own numbers (E8)."""
    f = []
    if scenes_duration is not None and duration is not None and abs(scenes_duration - duration) > 0.5:
        f.append(f"scenes duration {scenes_duration} s differs from the voice {duration:.2f} s")
    for t, rects in sorted((rects_by_t or {}).items(), key=lambda kv: float(kv[0])):
        for r in rects:
            if r["kind"] not in ("caption", "text", "card"):
                continue
            if r["x"] < safe["x0"] or r["x"] + r["w"] > safe["x1"] or r["y"] < safe["y0"] or r["y"] + r["h"] > safe["y1"]:
                f.append(f"{r['id']} leaves the safe box at {float(t):.2f} s")
    times = sorted(set([0.0] + [c for c in changes if 0 <= c <= duration] + [duration]))
    gaps = [round(b - a, 2) for a, b in zip(times, times[1:])]
    if not any(0 < c <= hook_window for c in changes):
        f.append(f"nothing changes in the first {hook_window:.0f} s")
    if gaps and max(gaps) > cfg["max_frame_gap_s"]:
        f.append(f"the frame holds {max(gaps)} s without a change (max {cfg['max_frame_gap_s']})")
    return result(f, probes=len(rects_by_t or {}), boxes_measured=bool(rects_by_t),
                  max_gap=max(gaps) if gaps else None)


def check_render(facts, loud, ssims, freezes, blacks, cfg, fps):
    f = []
    if (facts.get("width"), facts.get("height")) != (1080, 1920):
        f.append(f"video is {facts.get('width')}x{facts.get('height')}, not 1080x1920")
    if facts.get("fps") is None or abs(facts["fps"] - fps) > 0.1:
        f.append(f"video is {facts.get('fps')} fps, the preset says {fps}")
    if facts.get("duration") is None or facts["duration"] > cfg["max_video_seconds"]:
        f.append(f"video is {facts.get('duration')} s (max {cfg['max_video_seconds']})")
    if loud is None:
        f.append("no audio track in the render")
    else:
        if abs(loud["I"] - cfg["lufs_target"]) > cfg["lufs_tolerance"]:
            f.append(f"loudness {loud['I']} LUFS (target {cfg['lufs_target']} +-{cfg['lufs_tolerance']})")
        if loud["TP"] > cfg["true_peak_max"]:
            f.append(f"true peak {loud['TP']} dBTP (max {cfg['true_peak_max']})")
    low = {t: s for t, s in ssims.items() if s < cfg["min_ssim"]}
    if low:
        f.append(f"frames differ from the approved stills at {sorted(low)} s (SSIM under {cfg['min_ssim']})")
    for s, e in freezes:
        e = facts.get("duration") if e is None else e          # no end = frozen to the last frame
        # 0.1 s of grace: a hold planned at exactly the limit passed the storyboard
        if e is None or e - s > cfg["max_freeze_s"] + 0.1:
            f.append(f"frozen picture from {s} s")
    for s, e in blacks:
        f.append(f"black frames from {s} s")
    return result(f, **facts, lufs=loud and loud["I"], true_peak=loud and loud["TP"], ssim=ssims)


def render_fix(failures):
    """What may run before the one automatic re-render (E16). Only a fix matched to the failure re-renders:
    loudness/peak/no audio -> re-mix the voice; duration/size/fps/stills mismatch -> back to the storyboard;
    anything else -> stop and show the owner."""
    text = " ".join(failures)
    if not failures:
        return None
    if any(k in text for k in ("not 1080x1920", "fps", " s (max", "approved stills", "frozen", "black frames")):
        return "rewind:storyboard"
    if any(k in text for k in ("loudness", "true peak", "no audio")):
        return "remix"
    return "owner"


def check_cover(rects, crop, cfg, canvas_w=1080):
    """rects = the cover page's probe list, or None when the preset has no probe (nothing measured)."""
    if rects is None:
        return result([], boxes_measured=False)
    f = []
    scale = cfg["grid_tile_px"] / canvas_w
    for r in rects:
        if r["kind"] != "text":
            continue
        if r["y"] < crop["y0"] or r["y"] + r["h"] > crop["y1"] or r["x"] < crop["x0"] or r["x"] + r["w"] > crop["x1"]:
            f.append(f"{r['id']} is cut by the 3:4 grid crop")
        if r.get("font_px", 0) * scale < cfg["cover_min_text_px_grid"]:
            f.append(f"{r['id']} is {r.get('font_px', 0) * scale:.0f} px in the grid "
                     f"(min {cfg['cover_min_text_px_grid']}): make it bigger")
    return result(f, texts=sum(1 for r in rects if r["kind"] == "text"), boxes_measured=True)


def check_package(post, script_out, preflight_problems, cfg, workflow=None):
    """workflow 'demo' never has a DM (post.build_post), so the DM-spec rule is skipped there (G3)."""
    f = list(preflight_problems)
    goal, kw = script_out.get("goal"), script_out.get("keyword")
    caption = post.get("caption", "")
    if post.get("keyword") != kw:
        f.append("package keyword differs from the approved script keyword")
    if goal == "lead":
        if kw and not _says(kw, caption):
            f.append(f"caption does not ask for {kw}")
        if cfg.get("dm_route") and not post.get("dm") and workflow != "demo":
            f.append("lead post needs a DM spec for the comment-to-DM tool")
    if len(post.get("hashtags", [])) != 3:
        f.append("exactly 3 hashtags")
    if not post.get("targets"):
        f.append("no targets")
    return result(f, targets=[t["target"] for t in post.get("targets", [])])


# ---------- thin wrappers (tools via tools.pipeline.env; tests skip them when missing) ----------
def have(tool, cfg=None):
    return env.find_tool(tool, cfg) is not None


def ffprobe(path, cfg=None):
    out = subprocess.run([env.tool("ffprobe", cfg), "-v", "error", "-print_format", "json", "-show_format",
                          "-show_streams", str(path)], capture_output=True, text=True, encoding="utf-8",
                         errors="replace")
    _check_exit("ffprobe", out)
    return parse_ffprobe(json.loads(out.stdout))


def _check_exit(tool, done):
    if done.returncode != 0:
        last = (done.stderr.strip().splitlines() or ["no output"])[-1]
        raise OSError(f"{tool} failed (exit {done.returncode}): {last}")


def _ffmpeg_stderr(args, cfg=None):
    """A failed run is an error: its empty output would read as "no freeze, no black, no silence"."""
    done = subprocess.run([env.tool("ffmpeg", cfg), "-hide_banner", "-nostats"] + args,
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    _check_exit("ffmpeg", done)
    return done.stderr


def loudness(path, cfg=None):
    return parse_loudnorm(_ffmpeg_stderr(["-i", str(path), "-af", "loudnorm=print_format=json", "-f", "null", "-"], cfg))


def intervals(path, kind, cfg):
    # pix_th 0.05: real black is still caught, a dark flat background (#0f1115) with a short caption is not
    filt = {"black": "blackdetect=d=0.5:pix_th=0.05", "freeze": f"freezedetect=d={cfg['max_freeze_s']}",
            "silence": f"silencedetect=n=-35dB:d={cfg['silence_min_s']}"}[kind]
    flag = "-af" if kind == "silence" else "-vf"
    return parse_intervals(_ffmpeg_stderr(["-i", str(path), flag, filt, "-f", "null", "-"], cfg), kind)


def peak(path, cfg=None):
    return parse_peak(_ffmpeg_stderr(["-i", str(path), "-af", "volumedetect", "-f", "null", "-"], cfg))


def ssim_at(video, t, still, cfg=None):
    return parse_ssim(_ffmpeg_stderr(["-ss", str(t), "-i", str(video), "-i", str(still), "-frames:v", "1",
                                      "-lavfi", "[0:v][1:v]scale2ref[a][b];[a][b]ssim", "-f", "null", "-"], cfg))


def chrome_rects(chrome, html, t):
    """Load html?t=<t>&probe=1 headless; the page writes its probe list (pipeline/specs/probe.md) into
    <pre id="probe">."""
    url = Path(html).resolve().as_uri() + f"?t={t}&probe=1"
    try:
        done = subprocess.run([chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars",
                               "--window-size=1080,1920", "--virtual-time-budget=5000", "--dump-dom", url],
                              capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    except subprocess.TimeoutExpired:
        raise OSError(f"chrome timed out after 120 s on {html} at t={t}") from None
    _check_exit("chrome", done)
    m = re.search(r'<pre id="probe">(.*?)</pre>', done.stdout or "", re.S)
    if not m:
        raise ValueError(f"no probe output from {html} at t={t}: does the page support ?probe=1?")
    return parse_probe(json.loads(unescape(m.group(1))))


def skill_module(root, rel):
    spec = importlib.util.spec_from_file_location(Path(rel).stem, Path(root) / rel)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ---------- glue: gather the inputs for one agent's checks ----------
HOOKSCORE = ".claude/skills/ig-reel/hookscore.py"
DETECT = ".claude/skills/ig-human/detect.py"
SLOP = ".claude/skills/ig-human/slop.json"


def corpus(cfg, jobs, exclude_id, now, days=30):
    texts = json.loads(Path(cfg["originality_corpus"]).read_text(encoding="utf-8-sig")) if cfg.get("originality_corpus") else []
    from tools.pipeline.job import parse_dt
    for j in jobs:
        if j["id"] != exclude_id and j.get("workflow") != "demo" and j["data"].get("script") \
                and (now - parse_dt(j["created"])).days <= days:
            texts.append(j["data"]["script"])
    return texts


def job_preset(root, cfg, job):
    """The job's preset entry ({} when unknown). Its `probe` (missing = true): false = pace only (E2, F6)."""
    from tools.pipeline.presets import load_presets
    return load_presets(root, cfg).get(job["data"].get("preset"), {})


def storyboard_inputs(sb_dir, data, cfg):
    """Pace + duration from the files, never from the maker (E8). Also writes the root data-duration (E16)."""
    from tools.pipeline.video import set_duration
    sb_dir = Path(sb_dir)
    scenes = parse_scenes((sb_dir / "assets" / "scenes.js").read_text(encoding="utf-8-sig"))
    length = scenes.get("duration")
    if not isinstance(length, (int, float)) or isinstance(length, bool):
        raise ProbeError("assets/scenes.js: duration (the voice length in seconds) is missing.")
    html = sb_dir / "index.html"
    html.write_text(set_duration(html.read_text(encoding="utf-8-sig"), scenes["duration"]), encoding="utf-8")
    words = json.loads(Path(data["words"]).read_text(encoding="utf-8-sig")) if data.get("words") else {}
    media = (data.get("media") or {}).get("path")
    duration = ffprobe(media, cfg)["duration"] if media else words_duration(words)
    if duration is None:
        raise ValueError("no voice length: the job needs media or a words.json with word end times")
    return scenes, duration


def approved_stills(job):
    """The stills the render is compared with. Without them nothing is compared, so that is an error in the job's
    data (ValueError), never a passed or failed render."""
    stills = (job["data"].get("storyboard") or {}).get("stills")
    if not stills:
        raise ValueError("no approved stills to compare the render with: run the storyboard step again")
    for s in stills:
        if not s.get("png") or not Path(s["png"]).is_file():
            raise ValueError(f"approved still {s.get('png') or 'without a png'} is missing: run the storyboard step again")
    return stills


def run(name, output, job, cfg, root, jobs=(), now=None):
    from datetime import datetime, timezone
    now = now or datetime.now(timezone.utc)
    root = Path(root)
    if name in ("script", "script-light"):
        hs, dt = skill_module(root, HOOKSCORE), skill_module(root, DETECT)
        lex = json.loads((root / SLOP).read_text(encoding="utf-8-sig"))
        out = {**output, "script": job["data"].get("script", "")} if name == "script-light" else output   # E25
        return check_script(out, cfg, corpus(cfg, jobs, job["id"], now), lambda t: hs.run(t)[1],
                            lambda t: dt.run(t, lex)[2], lex, light=name == "script-light")
    if name == "beats":
        return check_beats(output, cfg)
    if name == "media":
        media = output["media"]
        return check_media(ffprobe(media["path"], cfg), media.get("kind"), cfg)
    if name in ("storyboard", "cover"):
        probe = job_preset(root, cfg, job).get("probe", True)
        chrome = env.chrome(cfg) if probe else None
        spec = Path(cfg["specs_file"]).read_text(encoding="utf-8-sig")
        if name == "storyboard":
            sb = output["storyboard"]
            stills = sb.get("stills") or []
            try:
                scenes, duration = storyboard_inputs(sb["dir"], job["data"], cfg)
                html = Path(sb["dir"]) / "index.html"
                rects = {str(s["t"]): chrome_rects(chrome, html, s["t"]) for s in stills} if probe else None
            except ProbeError as e:
                return result([str(e)], boxes_measured=False)
            res = check_storyboard(rects, scene_changes(scenes), duration, parse_box(spec, "SAFE BOX"), cfg,
                                   scenes_duration=scenes["duration"])
            return res if stills else result(res["failures"] + ["no stills to check"], **res["facts"])
        cover = output["cover"]
        try:
            rects = chrome_rects(chrome, cover["html"], 0) if probe else None
        except ProbeError as e:
            return result([str(e)], boxes_measured=False)
        return check_cover(rects, parse_box(spec, "3:4"), cfg)
    if name == "render":
        video = output["video"]
        fps = job_preset(root, cfg, job).get("fps", 30)
        stills = approved_stills(job)
        facts = ffprobe(video, cfg)
        loud = loudness(video, cfg) if facts["has_audio"] else None
        ssims = {s["t"]: ssim_at(video, s["t"], s["png"], cfg) for s in stills}
        return check_render(facts, loud, ssims, intervals(video, "freeze", cfg), intervals(video, "black", cfg),
                            cfg, fps)
    if name == "package":
        from tools.sos.preflight import check as preflight
        post = output["post"]
        problems = preflight({"platform": "instagram", "format": "reel", "caption": post.get("caption", ""),
                              "mediaUrls": [post.get("video") or "pending.mp4"]})
        return check_package(post, job["data"], problems, cfg, workflow=job.get("workflow"))
    raise ValueError(f"unknown checks set '{name}'")
