"""Pipeline config: env PIPELINE_CONFIG, then <root>/pipeline.config.json, then DEFAULTS.
A fresh clone runs with no config file. Unknown keys and bad enum values are errors (see pipeline/CONFIG.md)."""
import json
import os
from datetime import timedelta, timezone
from pathlib import Path

ROUTES = ("manual", "composio")          # YouTube goes through the Posting Hub (E5), never a route here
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
}


class ConfigError(ValueError):
    pass


def parse_tz(name):
    """'UTC', a fixed offset like '+05:30', or an IANA name (needs the tz database: on Windows `pip install tzdata`)."""
    if name in ("UTC", "Z"):
        return timezone.utc
    if name[:1] in "+-" and ":" in name:
        h, m = name[1:].split(":")
        sign = 1 if name[0] == "+" else -1
        return timezone(sign * timedelta(hours=int(h), minutes=int(m)))
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo(name)
    except Exception as e:
        raise ConfigError(f"timezone '{name}' not found ({e.__class__.__name__}): "
                          f"run `pip install tzdata` or use an offset like +05:30") from None


def _route_errors(route):
    if isinstance(route, str):
        return [] if route in ROUTES else [f"publish_route '{route}' must be one of {ROUTES}"]
    if not isinstance(route, dict):
        return ["publish_route must be a string or an object like {\"instagram.reel\": \"composio\", \"*\": \"manual\"}"]
    return [f"publish_route['{key}'] = '{val}' must be one of {ROUTES}" for key, val in route.items()
            if val not in ROUTES]


def _hm_ok(text):
    try:
        h, m = str(text).split(":")
        return 0 <= int(h) < 24 and 0 <= int(m) < 60 and len(m) == 2
    except ValueError:
        return False


def validate(cfg):
    errs = [f"unknown config key '{k}' (see pipeline/CONFIG.md)" for k in cfg if k not in DEFAULTS]
    if cfg.get("stt") not in STT:
        errs.append(f"stt '{cfg.get('stt')}' must be one of {STT}")
    if cfg.get("caption_mode") not in CAPTION_MODES:
        errs.append(f"caption_mode '{cfg.get('caption_mode')}' must be one of {CAPTION_MODES}")
    errs += _route_errors(cfg.get("publish_route"))
    for k, v in DEFAULTS.items():
        if isinstance(v, (int, float)) and not isinstance(v, bool) and not isinstance(cfg.get(k), (int, float)):
            errs.append(f"{k} must be a number")
    if not isinstance(cfg.get("public_lessons"), bool):
        errs.append("public_lessons must be true or false")
    if not isinstance(cfg.get("targets"), (list, dict)) or not cfg.get("targets"):
        errs.append("targets must be a non-empty list like [\"instagram.reel\"]")
    elif any(str(t).startswith("youtube") for t in cfg["targets"]):
        errs.append("YouTube is not a pipeline target: the Posting Hub owns it. Set youtube_plan instead")
    plan = cfg.get("youtube_plan")
    if plan is not None and not (isinstance(plan, str) and plan.upper().endswith("PLAN.JSON")):
        errs.append(f"youtube_plan {plan!r} must be a file whose name ends in PLAN.json (the maker guard protects "
                    f"files with that ending)")
    if not isinstance(cfg.get("daily_workflow"), (str, dict)):
        errs.append("daily_workflow must be a workflow name or {\"<account>\": \"<workflow>\", \"*\": ...}")
    slot = cfg.get("youtube_slot") or {}
    for k in ("cutoff", "time"):
        if not _hm_ok(slot.get(k)):
            errs.append(f"youtube_slot.{k} must be HH:MM (24 h), got {slot.get(k)!r}")
    if all(isinstance(cfg.get(k), (int, float)) for k in ("max_freeze_s", "max_frame_gap_s")) \
            and cfg["max_freeze_s"] < cfg["max_frame_gap_s"]:
        errs.append("max_freeze_s must be >= max_frame_gap_s (a planned still shot would fail as a freeze)")
    if not isinstance(cfg.get("timezone"), str):
        errs.append("timezone must be text like \"UTC\", \"+05:30\" or an IANA name")
    else:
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
    path = Path(path or os.environ.get("PIPELINE_CONFIG") or root / "pipeline.config.json")
    cfg = json.loads(json.dumps(DEFAULTS))
    if path.exists():
        try:
            user = json.loads(path.read_text(encoding="utf-8-sig"))
        except json.JSONDecodeError as e:
            raise ConfigError(f"{path.name} is not valid JSON: {e}") from None
        for key in OBJECT_KEYS:
            if isinstance(user.get(key), dict):
                user[key] = {**cfg[key], **user[key]}
        cfg.update(user)
    errs = validate(cfg)
    if errs:
        raise ConfigError("; ".join(errs))
    return _resolve(cfg, root)


def default_config(root, **override):
    """Pure DEFAULTS (no owner file read) with a few overrides, paths resolved: the demo uses it (F2)."""
    cfg = json.loads(json.dumps(DEFAULTS))
    cfg.update(override)
    return _resolve(cfg, Path(root))


def _resolve(cfg, root):
    for key in PATH_KEYS:
        if cfg[key]:
            text = os.path.expandvars(cfg[key])          # "$SOS_MEDIA_DIR/jobs" keeps media out of git (E19)
            if "$" in text:
                raise ConfigError(f"{key} = {cfg[key]!r}: environment variable not set")
            p = Path(text).expanduser()
            cfg[key] = str(p if p.is_absolute() else root / p)
    return cfg
