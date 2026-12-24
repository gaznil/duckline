"""Stills + contact sheet for the stills gate. MIT License (see repo LICENSE).

  python stills.py VIDEO_DIR OUT_DIR --times 0.5,3.2,6.4 [--chrome PATH] [--ffmpeg PATH]

Headless Chrome --screenshot of index.html?t=T&label=... for each time (HyperFrames' own snapshot skips VP9-alpha
overlays, so this route is used for stills). Each tile is labelled "t=1.5 'the phrase on screen'" for the critic.
Then ffmpeg tiles them into contact.png (padded with black tiles to a full grid).
Any failure is one line on stderr and exit 2.
Chrome and FFmpeg: --chrome / --ffmpeg win. Inside the repo they come from the pipeline config (chrome_bin,
ffmpeg_dir; PIPELINE_CONFIG honoured), then PATH and the usual folders; a copied kit looks on PATH only.

Viewport (checked with Chrome 159 on Windows): a script that runs while the page loads can see a viewport smaller
than --window-size (1058x1822), while the screenshot is 1080x1920. Give the page a root of fixed 1080x1920 px; do
not lay it out from innerWidth/innerHeight or vw/vh.
"""
import argparse
import json
import math
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import quote

TIMEOUT_S = 120
HOLD_AFTER_S, HIDE_GAP_S = 0.8, 1.2                    # the engine's caption rule (assets/core.js activePhrase)

PARENTS = Path(__file__).resolve().parents
REPO = PARENTS[4] if len(PARENTS) > 4 else None        # a copied kit can sit close to the drive root
INSIDE_REPO = bool(REPO and (REPO / "tools" / "pipeline" / "env.py").exists())
if INSIDE_REPO:                                        # one config, one finder (E10)
    if str(REPO) not in sys.path:
        sys.path.insert(0, str(REPO))
    from tools.pipeline import env
    from tools.pipeline.config import load_config


def tool_paths(chrome=None, ffmpeg=None):
    """(Chrome, FFmpeg), None for one that is not found. A given path wins."""
    if chrome and ffmpeg:
        return chrome, ffmpeg
    if INSIDE_REPO:
        cfg = load_config(REPO)
        return chrome or env.find_chrome(cfg), ffmpeg or env.find_tool("ffmpeg", cfg)
    names = ("chrome", "google-chrome", "chromium", "chromium-browser", "msedge")
    return (chrome or next((shutil.which(n) for n in names if shutil.which(n)), None),
            ffmpeg or shutil.which("ffmpeg"))


class StillsError(ValueError):
    pass


def scenes(video_dir):
    """The same rule as tools/pipeline/checks.py parse_scenes, so a file both read is read alike."""
    body = (Path(video_dir) / "assets" / "scenes.js").read_text(encoding="utf-8-sig").strip()
    body = re.sub(r"^(?:(?:/\*.*?\*/|//[^\n]*\n)\s*)*", "", body, flags=re.S)
    m = re.match(r"window\.SCENES\s*=\s*(\{.*\})\s*;?\s*$", body, re.S)
    if not m:
        raise StillsError("it must be `window.SCENES = {...JSON...};`")
    return json.loads(m.group(1))


def on_screen(phrases, t):
    """The phrase the engine shows at t, or None: the last one that has started (the first one before any has),
    hidden again HOLD_AFTER_S after its last word when the next one is more than HIDE_GAP_S away."""
    phrases = [p for p in phrases if p]
    started = [i for i, p in enumerate(phrases) if p[0]["s"] <= t]
    if not phrases:
        return None
    i = started[-1] if started else 0
    end = phrases[i][-1].get("e")                      # no end time: the engine keeps it on screen
    following = phrases[i + 1][0]["s"] if i + 1 < len(phrases) else math.inf
    if end is not None and following - end > HIDE_GAP_S and t > end + HOLD_AFTER_S:
        return None
    return phrases[i]


def label(sc, t):
    """'t=1.5 "that read PDFs"': the phrase on screen at t (or none)."""
    words = " ".join(w["w"] for w in on_screen(sc.get("phrases", []), t) or [])
    return f't={t:g} "{words}"' if words else f"t={t:g}"


def still_cmd(chrome, html, t, out, text=""):
    url = Path(html).resolve().as_uri() + f"?t={t}" + (f"&label={quote(text)}" if text else "")
    return [chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--window-size=1080,1920",
            "--virtual-time-budget=5000", f"--screenshot={Path(out).resolve()}", url]


def tile_cmd(pngs, out, cols=3, ffmpeg="ffmpeg"):
    """Grid of 360 px tiles; missing cells are black tiles so xstack always gets cols x rows inputs."""
    rows = -(-len(pngs) // cols)
    cells = cols * rows
    cmd = [ffmpeg, "-y", "-loglevel", "error"]
    for p in pngs:
        cmd += ["-i", str(p)]
    for _ in range(cells - len(pngs)):
        cmd += ["-f", "lavfi", "-i", "color=c=black:s=1080x1920:d=1"]
    chain = "".join(f"[{i}:v]scale=360:640,setsar=1[s{i}];" for i in range(cells))
    if cells == 1:
        chain += "[s0]null"
    else:
        layout = "|".join(f"{(i % cols) * 360}_{(i // cols) * 640}" for i in range(cells))
        chain += "".join(f"[s{i}]" for i in range(cells)) + f"xstack=inputs={cells}:layout={layout}"
    return cmd + ["-filter_complex", chain, "-frames:v", "1", str(Path(out).resolve())]


def run_tool(cmd, tool):
    """Run Chrome or FFmpeg with a time limit; returns the last line it wrote to stderr. stderr goes to a file,
    not a pipe: a browser's child processes can hold a pipe open past the time limit."""
    with tempfile.TemporaryFile() as err:
        try:
            done = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=err, timeout=TIMEOUT_S)
        except subprocess.TimeoutExpired:
            raise StillsError(f"{tool} timed out after {TIMEOUT_S} s") from None
        except OSError as e:
            raise StillsError(f"{tool} could not start: {e}") from None
        err.seek(0)
        lines = [ln.strip() for ln in err.read().decode("utf-8", "replace").splitlines() if ln.strip()]
    last = lines[-1] if lines else "no message"
    if done.returncode:
        raise StillsError(f"{tool} failed (exit {done.returncode}): {last}")
    return last


def png_size(path):
    """(width, height) from the IHDR chunk; None when the file is not a PNG."""
    with open(path, "rb") as f:
        head = f.read(24)
    if len(head) < 24 or head[:8] != b"\x89PNG\r\n\x1a\n" or head[12:16] != b"IHDR":
        return None
    return struct.unpack(">II", head[16:24])


def parse_times(value):
    try:
        times = [float(x) for x in value.split(",")]
    except ValueError:
        times = []
    if not times or not all(math.isfinite(t) and t >= 0 for t in times):
        raise StillsError(f"--times must be seconds separated by commas (0.5,3.2), not {value!r}")
    return times


def make(video_dir, out, times, chrome, ffmpeg):
    """Take the stills and the contact sheet; returns what main prints."""
    html = Path(video_dir) / "index.html"
    if not html.is_file():
        raise StillsError(f"no index.html in {video_dir}")
    try:
        sc = scenes(video_dir)
        labels = [label(sc, t) for t in times]         # read all of it before Chrome starts
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        raise StillsError(f"cannot read assets/scenes.js: {type(e).__name__}: {e}") from None
    out = Path(out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    sheet = out / "contact.png"
    sheet.unlink(missing_ok=True)                      # so that a file that exists was written by this run
    pngs = []
    for i, (t, text) in enumerate(zip(times, labels)):
        p = out / f"still-{i:02d}.png"
        p.unlink(missing_ok=True)
        said = run_tool(still_cmd(chrome, html, t, p, text), "Chrome")
        if not p.is_file():
            raise StillsError(f"Chrome wrote no file for t={t:g} ({p}): {said}")
        size = png_size(p)
        if size != (1080, 1920):
            got = "not a PNG" if size is None else f"{size[0]}x{size[1]}"
            raise StillsError(f"the still for t={t:g} is {got}, not 1080x1920 ({p})")
        pngs.append(p)
    said = run_tool(tile_cmd(pngs, sheet, min(3, len(pngs)), ffmpeg), "FFmpeg")
    if not sheet.is_file():
        raise StillsError(f"FFmpeg wrote no contact sheet ({sheet}): {said}")
    return {"contact": str(sheet), "stills": [{"t": t, "png": str(p)} for t, p in zip(times, pngs)]}


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):            # paths and errors can hold any script
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("video_dir"); ap.add_argument("out"); ap.add_argument("--times", required=True)
    ap.add_argument("--chrome"); ap.add_argument("--ffmpeg")
    a = ap.parse_args(argv)
    try:
        chrome, ffmpeg = tool_paths(a.chrome, a.ffmpeg)
    except (ValueError, OSError) as e:                 # a ConfigError is a ValueError
        print("stills: config: " + " ".join(str(e).split()), file=sys.stderr)
        return 2
    if not chrome or not ffmpeg:
        print(f"stills: missing {'Chrome (or --chrome)' if not chrome else ''} {'ffmpeg (or --ffmpeg)' if not ffmpeg else ''}"
              + (": or set chrome_bin / ffmpeg_dir in pipeline.config.json" if INSIDE_REPO else ""),
              file=sys.stderr)
        return 2
    try:
        result = make(a.video_dir, a.out, parse_times(a.times), chrome, ffmpeg)
    except (StillsError, OSError) as e:
        print("stills: " + " ".join(str(e).split()), file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
