"""Video presets: the public registry (pipeline/presets.json) + an optional private file named in the config
(`presets_file`; its entries win on the same name).
A preset is used by the pipeline only when `pipeline_ready` is not false: its kit (`kit`, else
`.claude/skills/<skill>/kit`) follows the kit contract (index.html with a root data-duration, scenes.js =
`window.SCENES = {JSON}`, stt.py, stills.py, cover.html, the probe of pipeline/specs/probe.md or `"probe": false`).
An edit style is a preset. `pick_style` chooses one or asks the owner: an agent never guesses a style."""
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


def _flag_errors(name, p):
    ready = p.get("pipeline_ready", True)
    if not isinstance(ready, bool):
        return [f"preset '{name}': pipeline_ready must be true or false, got {ready!r}"]
    if not ready:
        return [f"preset '{name}' is not pipeline-ready (pipeline_ready: false): port its kit to the kit "
                f"contract (pipeline/README.md) and set pipeline_ready true, or use another preset"]
    return []


def _kit_errors(name, p):
    if isinstance(p.get("kit") or p.get("skill"), str):
        return []
    return [f"preset '{name}' has no kit: give it \"kit\" (a folder) or \"skill\" (its kit is inside)"]


def is_ready(p):
    """Usable by the pipeline at all, whatever the camera and workflow."""
    return not _flag_errors("", p) + _kit_errors("", p)


def check_preset(presets, name, camera, steps):
    """Every refusal `new` / `validate` make for a video workflow (F1, F5)."""
    errs = check_camera(presets, name, camera)
    if errs:
        return errs
    p = presets[name]
    errs += _flag_errors(name, p)
    if "record" in steps and "facecam" not in p.get("cameras", []):
        errs.append(f"this workflow films you (record step) but preset '{name}' has no facecam mode: use "
                    f"faceless-reel, or a preset with \"facecam\" in cameras")
    return errs + _kit_errors(name, p)


class NoStyle(ValueError):
    """No ready style fits, so there is nothing to ask. `errors` lists why."""
    def __init__(self, errors):
        super().__init__("; ".join(errors))
        self.errors = errors


def fitting(presets, camera, steps):
    """The styles that are ready and fit this camera and workflow."""
    return [n for n in sorted(presets) if not check_preset(presets, n, camera, steps)]


def pick_style(presets, cfg, seed, steps):
    """{"preset": name, "why": "asked"|"account"|"only_one"|"default"}, or {"ask": "style", "reason", "choices"}
    when it is not clear which style is meant. `seed` holds only what was named for this job, never the config
    defaults: camera and account fall back to them here, the style does not.
    A named style that exists and is ready is returned even if the camera or workflow does not fit it:
    check_preset then says why. Raises NoStyle when a question would have no answer."""
    defaults = cfg.get("defaults", {})
    camera = seed.get("camera", defaults.get("camera"))
    account = seed.get("account", defaults.get("account"))
    fit = fitting(presets, camera, steps)

    def doubt(reason, problems=()):
        if not fit:
            raise NoStyle([*problems, f"no ready style fits this workflow with camera '{camera}' "
                                      "(see `presets`)"])
        return {"ask": "style", "reason": "; ".join([reason, *problems]),
                "choices": [{"name": n, "description": presets[n].get("description", "")} for n in fit]}

    named = seed.get("preset")
    if named is not None:
        known = isinstance(named, str) and named in presets
        if known and is_ready(presets[named]):
            return {"preset": named, "why": "asked"}
        return doubt("the style that was asked for cannot be used", check_preset(presets, named, camera, steps)
                     if known else [f"unknown preset '{named}'"])
    own = cfg.get("account_styles", {}).get(account) if isinstance(account, str) else None
    if own:
        problems = check_preset(presets, own, camera, steps)
        if problems:
            return doubt(f"the style of account '{account}' cannot be used here", problems)
        return {"preset": own, "why": "account"}
    if len(fit) == 1:
        return {"preset": fit[0], "why": "only_one"}
    if not account:
        name = defaults.get("preset")
        problems = check_preset(presets, name, camera, steps) if isinstance(name, str) else ["no default style"]
        return doubt("the default style cannot be used", problems) if problems else {"preset": name, "why": "default"}
    return doubt(f"account '{account}' has no style of its own (config account_styles)")


def kit_dir(root, preset):
    """The preset's own kit folder, else the kit inside its skill (F1)."""
    return Path(preset["kit"]) if preset.get("kit") else Path(root) / ".claude" / "skills" / preset["skill"] / "kit"
