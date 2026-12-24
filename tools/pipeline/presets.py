"""Video presets: the public registry (pipeline/presets.json) + an optional private file named in the config
(`presets_file`; its entries win on the same name).
A preset is used by the pipeline only when `pipeline_ready` is not false: its kit (`kit`, else
`.claude/skills/<skill>/kit`) follows the kit contract (index.html with a root data-duration, scenes.js =
`window.SCENES = {JSON}`, stills.py, cover.html, the probe of pipeline/specs/probe.md or `"probe": false`)."""
import json
from pathlib import Path


def _read(path):
    """{name: {preset}} from a file; a broken one is a ValueError that names it."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except ValueError as e:                       # bad JSON, or not UTF-8
        raise ValueError(f"presets file {path} is not valid JSON: {e}") from None
    if not isinstance(data, dict) or not all(isinstance(p, dict) for p in data.values()):
        raise ValueError(f'presets file {path} must hold an object like {{"name": {{"cameras": ["faceless"]}}}}')
    return data


def load_presets(root, cfg):
    presets = _read(Path(root) / "pipeline" / "presets.json")
    extra = cfg.get("presets_file")
    if extra and Path(extra).exists():
        presets.update(_read(extra))
    return presets


def check_camera(presets, name, camera):
    if name not in presets:
        return [f"unknown preset '{name}': choose one of {sorted(presets)}"]
    if camera not in presets[name].get("cameras", []):
        return [f"preset '{name}' has no {camera} mode (it has {presets[name].get('cameras', [])})"]
    return []


def check_preset(presets, name, camera, steps):
    """Every refusal `new` / `validate` make for a video workflow (F1, F5)."""
    errs = check_camera(presets, name, camera)
    if errs:
        return errs
    p = presets[name]
    ready = p.get("pipeline_ready", True)
    if not isinstance(ready, bool):
        errs.append(f"preset '{name}': pipeline_ready must be true or false, got {ready!r}")
    elif not ready:
        errs.append(f"preset '{name}' is not pipeline-ready (pipeline_ready: false): port its kit to the kit "
                    f"contract (pipeline/README.md) and set pipeline_ready true, or use another preset")
    if "record" in steps and "facecam" not in p.get("cameras", []):
        errs.append(f"this workflow films you (record step) but preset '{name}' has no facecam mode: use "
                    f"faceless-reel, or a preset with \"facecam\" in cameras")
    if not isinstance(p.get("kit") or p.get("skill"), str):
        errs.append(f"preset '{name}' has no kit: give it \"kit\" (a folder) or \"skill\" (its kit is inside)")
    return errs


def kit_dir(root, preset):
    """The preset's own kit folder, else the kit inside its skill (F1)."""
    return Path(preset["kit"]) if preset.get("kit") else Path(root) / ".claude" / "skills" / preset["skill"] / "kit"
