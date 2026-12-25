"""`python -m tools.pipeline.cli doctor`: what is installed, what is missing, and the one line that installs it.
Only Python 3.11+ and git are needed for the pipeline itself; the rest is needed only for video steps."""
import importlib.util
import os
import shutil
import subprocess
import sys

from tools.pipeline import env

INSTALL = {
    "python": "install Python 3.11 or newer from python.org",
    "git": "install git from git-scm.com",
    "ffmpeg": env.INSTALL["ffmpeg"],
    "ffprobe": env.INSTALL["ffprobe"],
    "node": "install Node.js 22 or newer from nodejs.org",
    "hyperframes": "npm install -g hyperframes   (or run once: npx hyperframes doctor)",
    "faster_whisper": "pip install faster-whisper   (optional: free local speech-to-text)",
    "tzdata": "pip install tzdata   (only for IANA timezone names on Windows)",
    "chrome": env.INSTALL["chrome"],
    "stt": "speech-to-text: set the environment variable ELEVENLABS_API_KEY or pip install faster-whisper (else captions are timed from "
           "the script and you are asked to check them)",
    "composio_key": "only to post by itself through Composio: see pipeline/POSTING.md",
    "postiz_key": "only to post by itself through Postiz (costs money): see pipeline/POSTING.md",
    "config": "fix pipeline.config.json (see pipeline/CONFIG.md)",
}
VIDEO_ONLY = {"ffmpeg", "ffprobe", "node", "hyperframes", "chrome"}
OPTIONAL = {"faster_whisper", "tzdata", "stt"}
POSTING = {"composio_key": "COMPOSIO_API_KEY", "postiz_key": "POSTIZ_API_KEY"}      # optional: posting by hand needs none


def _version(run, cmd):
    try:
        out = run(cmd, capture_output=True, text=True, errors="replace", timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    return (out.stdout or out.stderr).strip() if out.returncode == 0 else None


def node_major(text):
    try:
        return int(text.lstrip("v").split(".")[0])
    except (ValueError, AttributeError):
        return None


def rows(cfg_error=None, cfg=None, which=shutil.which, run=subprocess.run,
         find_spec=importlib.util.find_spec, version=sys.version_info, exists=env.runnable, environ=os.environ):
    """One row per tool: {name, status OK|MISSING, need required|video|posting|optional, detail, install}.
    cfg = the loaded config (or None when it failed to load): chrome_bin, ffmpeg_dir and stt are read from it."""
    cfg = cfg or {}
    out = []

    def add(name, ok, detail):
        need = ("optional" if name in OPTIONAL else "video" if name in VIDEO_ONLY else "posting" if name in POSTING else
                "required")
        out.append({"name": name, "status": "OK" if ok else "MISSING", "need": need, "detail": detail,
                    "install": None if ok else INSTALL[name]})

    add("python", version >= (3, 11), ".".join(map(str, version[:3])))
    add("git", bool(which("git")), which("git") or "")
    for tool in ("ffmpeg", "ffprobe"):
        found = env.find_tool(tool, cfg, which=which, exists=exists)
        add(tool, bool(found), found or "")
    node = _version(run, [which("node"), "--version"]) if which("node") else None
    add("node", node_major(node) is not None and node_major(node) >= 22, node or "")
    hf = _version(run, [which("npx"), "--no-install", "hyperframes", "--version"]) if which("npx") else None
    add("hyperframes", hf is not None, hf or "")
    chrome = env.find_chrome(cfg, which=which, exists=exists, env=environ)
    add("chrome", bool(chrome), chrome or "")
    whisper = find_spec("faster_whisper") is not None
    add("faster_whisper", whisper, "")
    key = bool(environ.get("ELEVENLABS_API_KEY"))
    stt = cfg.get("stt", "auto")
    add("stt", stt == "none" or (stt == "elevenlabs" and key) or (stt == "whisper" and whisper)
        or (stt == "auto" and (key or whisper)), f"stt={stt}")
    for name, variable in POSTING.items():
        there = bool(environ.get(variable, "").strip())
        add(name, there, "key set" if there else "key not set")
    add("tzdata", sys.platform != "win32" or find_spec("tzdata") is not None, "")
    add("config", cfg_error is None, cfg_error or "valid")
    return out


def ok_for_pipeline(table):
    return all(r["status"] == "OK" for r in table if r["need"] == "required")
