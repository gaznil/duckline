"""Where the outside tools are. One place for every wrapper, the doctor and the kit's stills (E10).
A missing tool raises ToolMissing (an OSError): the CLI prints {"error"} and the job does NOT advance, so a
machine problem is never counted as a quality fail of the maker's work."""
import os
import shutil
from pathlib import Path

WINDOWS = os.name == "nt"
CHROMES = ("chrome", "google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "msedge")
INSTALL = {
    "ffmpeg": "install FFmpeg (winget install Gyan.FFmpeg / brew install ffmpeg / apt install ffmpeg) "
              "or set ffmpeg_dir in pipeline.config.json",
    "ffprobe": "comes with FFmpeg; or set ffmpeg_dir in pipeline.config.json",
    "chrome": "install Chrome, Chromium or Edge, or set chrome_bin in pipeline.config.json",
    "npx": "install Node.js 22 or newer from nodejs.org (npx comes with it)",
}


class ToolMissing(OSError):
    def __init__(self, name, detail=""):
        super().__init__(f"{name} not found{': ' + detail if detail else ''}. Fix: {INSTALL.get(name, 'install ' + name)}")
        self.tool = name


def runnable(path):
    """A file this machine can run. Not a folder; on Windows not an extensionless shell shim."""
    if not os.path.isfile(path):
        return False
    if WINDOWS:
        return str(path).lower().endswith((".exe", ".cmd", ".bat", ".com"))
    return os.access(path, os.X_OK)


def chrome_paths(env=os.environ):
    """The usual install folders, after PATH: Windows Program Files, macOS /Applications."""
    out = []
    for var in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
        base = env.get(var)
        if base:
            out += [str(Path(base) / "Google" / "Chrome" / "Application" / "chrome.exe"),
                    str(Path(base) / "Microsoft" / "Edge" / "Application" / "msedge.exe")]
    out += ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
            "/Applications/Chromium.app/Contents/MacOS/Chromium"]
    return out


def find_chrome(cfg=None, which=shutil.which, exists=runnable, env=os.environ):
    """config chrome_bin, then PATH, then the usual install folders. None when nothing is found."""
    given = (cfg or {}).get("chrome_bin")
    if given:
        return given if exists(given) else None
    for name in CHROMES:
        if which(name):
            return which(name)
    return next((p for p in chrome_paths(env) if exists(p)), None)


def chrome(cfg=None, **kw):
    found = find_chrome(cfg, **kw)
    if not found:
        raise ToolMissing("chrome", f"chrome_bin={(cfg or {}).get('chrome_bin')!r}, not on PATH or in the usual folders")
    return found


def find_tool(name, cfg=None, which=shutil.which, exists=runnable):
    """ffmpeg / ffprobe: config ffmpeg_dir first (owner PCs where PATH holds a stale folder), then PATH."""
    folder = (cfg or {}).get("ffmpeg_dir")
    if folder:
        for file in (f"{name}.exe",) if WINDOWS else (name, f"{name}.exe"):
            cand = Path(folder) / file
            if exists(str(cand)):
                return str(cand)
        return None
    return which(name)


def tool(name, cfg=None, **kw):
    found = find_tool(name, cfg, **kw)
    if not found:
        raise ToolMissing(name, f"ffmpeg_dir={(cfg or {}).get('ffmpeg_dir')!r}" if (cfg or {}).get("ffmpeg_dir") else "not on PATH")
    return found


def npx(which=shutil.which):
    """Full path (npx.CMD on Windows), because subprocess cannot run a bare 'npx' there."""
    found = which("npx")
    if not found:
        raise ToolMissing("npx")
    return found
