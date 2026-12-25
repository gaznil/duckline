"""Video folder of a job (E16): copy the preset kit, extract the voice, keep the root duration static.
`python -m tools.pipeline.cli video-prep <job>` runs prepare() before the storyboard maker starts."""
import re
import shutil
import subprocess
from pathlib import Path

from tools.pipeline import env

ROOT_DURATION = re.compile(r'(<div id="root"[^>]*?data-duration=")([^"]*)(")', re.S)


def set_duration(html, seconds):
    """Write SCENES.duration into the root's static data-duration (HyperFrames reads it before any script runs)."""
    if not ROOT_DURATION.search(html):
        raise ValueError('index.html has no <div id="root" ... data-duration="..."> to set')
    return ROOT_DURATION.sub(lambda m: f"{m.group(1)}{round(float(seconds), 3):g}{m.group(3)}", html, count=1)


def extract_voice_cmd(ffmpeg, src, dst):
    """Stereo 48 kHz WAV of the voice/clip audio: the render's audio track."""
    return [ffmpeg, "-v", "error", "-y", "-i", str(src), "-vn", "-ac", "2", "-ar", "48000", str(dst)]


def _copy_kit(kit_dir, video, style):
    """Copy next to video/ and swap in, so a failed copy (full disk) never leaves a half kit that looks finished."""
    new, old = video.with_name("video.new"), video.with_name("video.old")
    for leftover in (new, old):
        if leftover.exists():
            shutil.rmtree(leftover)
    try:
        shutil.copytree(kit_dir, new, ignore=shutil.ignore_patterns("*.py", "*.cjs", "__pycache__"))
        (new / ".style").write_text(style, encoding="utf-8")
        if video.exists():
            video.rename(old)
        try:
            new.rename(video)
        except OSError:
            if old.exists():
                old.rename(video)
            raise
    finally:
        if new.exists():
            shutil.rmtree(new, ignore_errors=True)
    if old.exists():
        shutil.rmtree(old)


def prepare(job_dir, kit_dir, media_path, cfg, run=subprocess.run, style=""):
    """<job>/video/ = a copy of the kit + assets/voice.wav from the media. The folder is kept (with the maker's
    work) while the style is the same; another style replaces it. `video/.style` holds the style it was copied for."""
    ffmpeg = env.tool("ffmpeg", cfg)                     # missing tool: stop before any folder changes
    video = Path(job_dir) / "video"
    old = video.with_name("video.old")
    if not video.exists() and old.exists():              # a crash between the two renames: give the work back
        old.rename(video)
    mark = video / ".style"
    held = mark.read_text(encoding="utf-8-sig") if mark.exists() else None
    if not video.exists() or (style and held != style):
        _copy_kit(kit_dir, video, style)
    (video / "assets").mkdir(exist_ok=True)
    wav = video / "assets" / "voice.wav"
    run(extract_voice_cmd(ffmpeg, media_path, wav), check=True)
    return {"dir": str(video), "voice": str(wav)}
