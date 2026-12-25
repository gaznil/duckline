"""Pipeline config: env PIPELINE_CONFIG, then <root>/pipeline.config.json, then DEFAULTS.
A fresh clone runs with no config file. Unknown keys and bad values are ConfigError, naming the key and the fix (see pipeline/CONFIG.md)."""
import json
import math
import os
import re
from datetime import timedelta, timezone
from pathlib import Path

AUTO_ROUTES = ("composio", "postiz")     # the session posts it itself: every guard of a send holds for all of them
ROUTES = ("manual",) + AUTO_ROUTES       # YouTube goes through the Posting Hub (E5), never a route here
POSTIZ_TARGETS = ("instagram.reel",)     # what tools/sos/uploaders.py can post
STT = ("auto", "elevenlabs", "whisper", "none")
CAPTION_MODES = ("spoken", "translated")
PATH_KEYS = ("jobs_dir", "results_log", "presets_file", "specs_file", "inbox_dir", "voice_file",
             "cover_notes", "originality_corpus", "youtube_plan", "ffmpeg_dir", "chrome_bin")
OBJECT_KEYS = ("youtube_slot", "defaults")      # merged key by key with DEFAULTS, never replaced

DEFAULTS = {
    "jobs_dir": "jobs",
    "results_log": "jobs/results.jsonl",
    "presets_file": None,
    "specs_file": "pipeline/specs/instagram.md",
    "timezone": "UTC",
    "language": "en",
    "speech_language": None,
    "caption_mode": "spoken",
    "stt": "auto",
    "scribe_model": "scribe_v2",
    "whisper_model": "small",
    "inbox_dir": None,
    "voice_file": None,
    "cover_notes": None,
    "publish_route": "manual",
    "composio_connections": {},
    "postiz_channels": {},
    "targets": ["instagram.reel"],
    "youtube_plan": None,
    "daily_workflow": "faceless-reel",
    "dm_route": None,
    "public_lessons": True,
    "max_video_seconds": 45,
    "max_words": 110,
    "hookscore_min": 50,
    "originality_max_ratio": 0.6,
    "originality_corpus": None,
    "align_min_match": 0.85,
    "min_video_kbps": 5000,
    "min_audio_kbps": 96,
    "max_frame_gap_s": 4.0,
    "silence_min_s": 0.4,
    "lufs_target": -14.0,
    "lufs_tolerance": 1.0,
    "true_peak_max": -1.0,
    "min_ssim": 0.90,
    "max_freeze_s": 4.0,
    "cover_min_text_px_grid": 12,
    "grid_tile_px": 360,
    "chrome_bin": None,
    "ffmpeg_dir": None,
    "max_subagent_calls": 8,
    "youtube_slot": {"cutoff": "16:00", "time": "18:00"},
    "defaults": {"preset": "select", "camera": "faceless"},
    "account_styles": {},
}


class ConfigError(ValueError):
    pass


def parse_tz(name):
    """'UTC', a fixed offset like '+05:30', or an IANA name (needs the tz database: on Windows `pip install tzdata`)."""
    if name in ("UTC", "Z"):
        return timezone.utc
    if name[:1] in ("+", "-"):
        m = re.fullmatch(r"[+-](\d\d):(\d\d)", name, re.ASCII)
        hours, minutes = (int(m[1]), int(m[2])) if m else (99, 99)
        if hours > 14 or minutes > 59:
            raise ConfigError(f"timezone '{name}' is not a valid offset: write it like +05:30 (-14:59 to +14:59)")
        return timezone((1 if name[0] == "+" else -1) * timedelta(hours=hours, minutes=minutes))
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo(name)
    except Exception as e:
        raise ConfigError(f"timezone '{name}' not found ({e.__class__.__name__}): "
                          f"run `pip install tzdata` or use an offset like +05:30") from None


def _text(v):
    return isinstance(v, str) and bool(v.strip())


def _number(v):
    # bool is an int in Python; NaN and Infinity are accepted by the JSON reader
    return isinstance(v, int) and not isinstance(v, bool) or isinstance(v, float) and math.isfinite(v)


# (test, "what the value must be"): every key except stt, caption_mode and publish_route, which list their choices
_TEXT = (_text, "non-empty text")
_OPTIONAL = (lambda v: v is None or _text(v), "non-empty text or null")
_POSITIVE = (lambda v: _number(v) and v > 0, "a number above 0")
_NOT_NEGATIVE = (lambda v: _number(v) and v >= 0, "a number, 0 or more")
_RATIO = (lambda v: _number(v) and 0 <= v <= 1, "a number from 0 to 1")
_NUMBER = (_number, "a number")

CHECKS = {
    "jobs_dir": _TEXT, "results_log": _TEXT, "specs_file": _TEXT, "language": _TEXT, "scribe_model": _TEXT,
    "whisper_model": _TEXT,
    "presets_file": _OPTIONAL, "speech_language": _OPTIONAL, "inbox_dir": _OPTIONAL, "voice_file": _OPTIONAL,
    "cover_notes": _OPTIONAL, "originality_corpus": _OPTIONAL, "dm_route": _OPTIONAL, "chrome_bin": _OPTIONAL,
    "ffmpeg_dir": _OPTIONAL,
    "max_video_seconds": _POSITIVE, "max_words": _POSITIVE, "min_video_kbps": _POSITIVE,
    "min_audio_kbps": _POSITIVE, "max_frame_gap_s": _POSITIVE, "silence_min_s": _POSITIVE,
    "max_freeze_s": _POSITIVE, "cover_min_text_px_grid": _POSITIVE, "grid_tile_px": _POSITIVE,
    "lufs_tolerance": _POSITIVE, "hookscore_min": _NOT_NEGATIVE,
    "originality_max_ratio": _RATIO, "align_min_match": _RATIO, "min_ssim": _RATIO,
    "lufs_target": _NUMBER, "true_peak_max": _NUMBER,
    "max_subagent_calls": (lambda v: type(v) is int and v >= 1, "a whole number, 1 or more"),
    "public_lessons": (lambda v: isinstance(v, bool), "true or false"),
    "timezone": (_text, 'text like "UTC", "+05:30" or an IANA name'),
    "targets": (lambda v: isinstance(v, list) and bool(v) and all(map(_text, v)),
                'a non-empty list like ["instagram.reel"]'),
    "youtube_plan": (lambda v: v is None or isinstance(v, str) and v.upper().endswith("PLAN.JSON"),
                     "null or a file whose name ends in PLAN.json (the maker guard protects files with that ending)"),
    "daily_workflow": (lambda v: _text(v) or isinstance(v, dict) and bool(v) and all(map(_text, v.values())),
                       'a workflow name or {"<account>": "<workflow>", "*": ...}'),
    "youtube_slot": (lambda v: isinstance(v, dict), 'an object like {"cutoff": "16:00", "time": "18:00"}'),
    "defaults": (lambda v: isinstance(v, dict), 'an object like {"preset": "select"}'),
    "account_styles": (lambda v: isinstance(v, dict) and all(map(_text, v)) and all(map(_text, v.values())),
                       'an object like {"<account id>": "<preset>"}'),
    "composio_connections": (lambda v: isinstance(v, dict) and all(map(_text, v)) and all(map(_text, v.values())),
                             'an object like {"<account id>": "<connection id, ca_...>"}'),
    "postiz_channels": (lambda v: isinstance(v, dict) and all(map(_text, v)) and all(map(_text, v.values())),
                        'an object like {"<account id>": "<channel id>"}'),
}


def _route_errors(route):
    if isinstance(route, str):
        return [] if route in ROUTES else [f"publish_route '{route}' must be one of {ROUTES}"]
    if not isinstance(route, dict) or not route:
        return ["publish_route must be a string or an object like {\"instagram.reel\": \"composio\", \"*\": \"manual\"}"]
    return [f"publish_route['{key}'] = '{val}' must be one of {ROUTES}" for key, val in route.items()
            if val not in ROUTES]


def _is_youtube(target):
    return "".join(str(target).split()).lower().startswith("youtube")


def validate(cfg):
    if not isinstance(cfg, dict):
        return ["the config must be a JSON object like {\"timezone\": \"UTC\"}"]
    errs = [f"unknown config key '{k}' (see pipeline/CONFIG.md)" for k in cfg if k not in DEFAULTS]
    if cfg.get("stt") not in STT:
        errs.append(f"stt '{cfg.get('stt')}' must be one of {STT}")
    if cfg.get("caption_mode") not in CAPTION_MODES:
        errs.append(f"caption_mode '{cfg.get('caption_mode')}' must be one of {CAPTION_MODES}")
    errs += _route_errors(cfg.get("publish_route"))
    bad = {k for k, (ok, _) in CHECKS.items() if not ok(cfg.get(k))}
    errs += [f"{k} must be {want}, got {cfg.get(k)!r}" for k, (_, want) in CHECKS.items() if k in bad]

    used = []
    for key in ("targets", "publish_route"):
        if isinstance(cfg.get(key), (list, dict)):
            used += list(cfg[key])
    if any(map(_is_youtube, used)):
        errs.append("YouTube is not a pipeline target or route: the Posting Hub owns it. Set youtube_plan instead")
    if "targets" not in bad and not _route_errors(cfg["publish_route"]):
        errs += [f"publish_route: postiz posts only {', '.join(POSTIZ_TARGETS)} for now, so give '{t}' another route"
                 for t in cfg["targets"] if route_for(cfg, t) == "postiz" and t not in POSTIZ_TARGETS]
    if "youtube_slot" not in bad:
        slot = cfg["youtube_slot"]
        errs += [f"unknown config key 'youtube_slot.{k}' (only cutoff and time)" for k in slot
                 if k not in DEFAULTS["youtube_slot"]]
        for k in DEFAULTS["youtube_slot"]:
            if not re.fullmatch(r"([01]?\d|2[0-3]):[0-5]\d", str(slot.get(k)), re.ASCII):
                errs.append(f"youtube_slot.{k} must be HH:MM (24 h), got {slot.get(k)!r}")
    if not {"max_freeze_s", "max_frame_gap_s"} & bad and cfg["max_freeze_s"] < cfg["max_frame_gap_s"]:
        errs.append("max_freeze_s must be >= max_frame_gap_s (a planned still shot would fail as a freeze)")
    if "timezone" not in bad:
        try:
            parse_tz(cfg["timezone"])
        except ConfigError as e:
            errs.append(str(e))
    return errs


def workflow_for(cfg, account=None):
    """The daily workflow of an account: config daily_workflow as a name, or per account with a '*' fallback."""
    wf = cfg["daily_workflow"]
    if isinstance(wf, str):
        return wf
    return wf.get(account) or wf.get("*") or "faceless-reel"


def route_for(cfg, target):
    """target = 'platform.format' (e.g. 'instagram.reel'). Lookup: exact, then platform, then '*', then manual."""
    route = cfg["publish_route"]
    if isinstance(route, str):
        return route
    platform = target.split(".")[0]
    return route.get(target) or route.get(platform) or route.get("*") or "manual"


def load_config(root, path=None):
    root = Path(root)
    named = path or os.environ.get("PIPELINE_CONFIG")      # a file the owner named has to exist
    path = Path(named or root / "pipeline.config.json")
    try:
        user = json.loads(path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        if named:
            raise ConfigError(f"config file {path} not found: fix the path, or unset PIPELINE_CONFIG") from None
        user = {}                                          # fresh clone: no config file needed
    except (OSError, UnicodeDecodeError) as e:
        raise ConfigError(f"cannot read {path.name} ({e.__class__.__name__}): save it as UTF-8 text") from None
    except ValueError as e:
        raise ConfigError(f"{path.name} is not valid JSON: {e}") from None
    if not isinstance(user, dict):
        raise ConfigError(f"{path.name} must hold a JSON object like {{\"timezone\": \"UTC\"}}")
    return _finish(user, root)


def default_config(root, **override):
    """Pure DEFAULTS (no owner file read) with a few overrides, paths resolved: the demo uses it (F2)."""
    return _finish(override, Path(root))


def _finish(user, root):
    """DEFAULTS + user values (OBJECT_KEYS merged key by key), validated, paths resolved."""
    cfg = json.loads(json.dumps(DEFAULTS))
    for key, value in user.items():
        merge = key in OBJECT_KEYS and isinstance(value, dict)
        cfg[key] = {**cfg[key], **value} if merge else value
    errs = validate(cfg)
    if errs:
        raise ConfigError("; ".join(errs))
    for key in PATH_KEYS:
        if cfg[key]:
            cfg[key] = _resolve(key, cfg[key], root)
    return cfg


def _resolve(key, text, root):
    def value(ref):
        name = next(g for g in ref.groups() if g is not None)
        if not os.environ.get(name):                        # an empty one would turn $X/jobs into /jobs
            raise ConfigError(f"{key} = {text!r}: environment variable {name} is not set or empty")
        return os.environ[name]

    # "$SOS_MEDIA_DIR/jobs" keeps media out of git (E19); all three styles work on every system
    expanded = re.sub(r"\$\{([^}]*)\}|\$([A-Za-z_]\w*)|%([^%/\\]+)%", value, text)
    try:
        p = Path(expanded).expanduser()
    except RuntimeError:
        raise ConfigError(f"{key} = {text!r}: no home folder for '~', write the full path") from None
    return str(p if p.is_absolute() else root / p)


def composio_connection(cfg, account):
    """The one Instagram connection, in the project of the Composio key, this account posts through. Never guessed."""
    found = cfg["composio_connections"].get(account)
    if not found:
        raise ConfigError(f"account '{account}' has no Composio connection: `python -m tools.sos.uploaders check` lists "
                          "them. Ask the owner which one is this account, then add it to `composio_connections` in the "
                          'config file: {"<account id>": "<connection id>"}')
    return found


def postiz_channel(cfg, account):
    """The one Postiz channel this account posts to. Never guessed: a wrong one is a public post on another account."""
    found = cfg["postiz_channels"].get(account)
    if not found:
        raise ConfigError(f"account '{account}' has no Postiz channel: `python -m tools.sos.uploaders check` lists them. "
                          "Ask the owner which one is this account, then add it to `postiz_channels` in the config file: "
                          '{"<account id>": "<channel id>"}')
    return found
