"""python -m tools.pipeline.cli <command> ...   Every command prints JSON. Every error (bad arguments too)
prints {"error": "..."} on one line and exits 2. A change that was saved is never reported as failed: when the
next step is refused, the result still prints, with "next": {"status": "error", "error": "..."}. JSON arguments (--output, --critic, --edits, --seed-json) take inline JSON
or a file path. This CLI only tracks job state; Claude does the work.

doctor                                  what is installed / missing
validate <workflow> [--seed k=v]...     is the chain complete with these seeds?
new <workflow> [--seed k=v]... [--seed-json J] [--from-job ID]
next <job>                              what to do now
record <job> <agent> --output J [--critic J] [--tokens N]   (code checks come from `check`, never inline)
approve <job> <agent> --by chat|dashboard|cli --yes-text "owner's words" [--edits J]
reject <job> <agent> --notes s [--to <earlier agent>]
set <job> key=value...                  dashboard ids (scriptId, postId, briefId); step-owned keys refused
fail <job> --reason s    cancel <job>    list [--due]    where <job>    presets
Added by later tasks: check, video-prep, align, package, release, send-plan, sent, log, yt-slot, health,
winners (Phase 3) and demo (Phase 7)."""
import argparse
import contextlib
import hashlib
import io
import json
import os
import secrets
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from tools.pipeline import doctor as D
from tools.pipeline import job as J
from tools.pipeline.config import ConfigError, default_config, load_config
from tools.pipeline.presets import check_preset, kit_dir, load_presets
from tools.pipeline.workflow import load_json, load_registry, load_workflow, validate

ROOT = Path(__file__).resolve().parents[2]


def _out(obj):
    print(json.dumps(obj, ensure_ascii=False, indent=2))


def _message(e):
    if isinstance(e, KeyError):                     # str(KeyError) wraps the key in quotes
        return f"missing key {str(e).strip(chr(39) + chr(34))}"
    return str(e) or e.__class__.__name__


def _fail(e):
    """The one error line. Text that cannot be UTF-8 (a stray surrogate in an argument) is escaped."""
    text = _message(e).encode("utf-8", "backslashreplace").decode("utf-8")
    print(json.dumps({"error": text}, ensure_ascii=False))
    return 2


def _read_json(path, loader):
    """loader(path), with a broken file reported by its name. These files all hold a JSON object."""
    try:
        data = loader(path)
    except (ValueError, AttributeError) as e:       # bad JSON or encoding; load_workflow on a non-object
        raise ValueError(f"{path.name} is not a valid JSON object: {e}") from None
    if not isinstance(data, dict):
        raise ValueError(f"{path.name} must hold a JSON object")
    return data


def json_arg(value):
    """Inline JSON (starts with { or [) or a path to a JSON file."""
    if value is None:
        return None
    text = value.strip()
    if text[:1] in "{[":
        try:
            return json.loads(text)
        except json.JSONDecodeError as e:
            raise ValueError(f"inline JSON is not valid: {e}") from None
    path = Path(value)
    if not path.exists():
        raise ValueError(f"no such file: {value}")
    try:
        return load_json(path)
    except json.JSONDecodeError as e:
        raise ValueError(f"{path.name} is not valid JSON: {e}") from None


RUN_KEYS = J.RUN_KEYS                          # never seeded, never copied by --from-job
FILE_KEYS = ("path", "file", "dir", "video", "png", "html", "sheet", "contact", "words")   # output keys naming files


def output_sha(output):
    """Fingerprint of a maker output: `check` stores it, `record` refuses a different output (E7)."""
    return hashlib.sha256(json.dumps(output, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:16]


def _stamp(path):
    """[size, mtime_ns] of a file, {name: stamp} of every file in a folder, None when it is not there."""
    if os.path.isdir(path):
        return {f.relative_to(path).as_posix(): _stamp(f) for f in sorted(Path(path).rglob("*"))
                if f.is_file() and "__pycache__" not in f.parts}
    if not os.path.isfile(path):
        return None
    s = os.stat(path)
    return [s.st_size, s.st_mtime_ns]


def file_stamps(value, key=None, found=None):
    """Every local file or folder a maker output names: the strings under FILE_KEYS, plus any other string that
    is an existing file. A named one that is missing stamps as None."""
    found = {} if found is None else found
    if isinstance(value, dict):
        for k, v in value.items():
            file_stamps(v, k, found)
    elif isinstance(value, list):
        for v in value:
            file_stamps(v, key, found)
    elif isinstance(value, str):
        if key in FILE_KEYS:
            found[value] = _stamp(value) if value.strip() else None
        elif os.path.isfile(value):
            found[value] = _stamp(value)
    return found


def check_stamp(job, output):
    """What `check` adds to its result (after the checks ran, they may write files) and `record` compares: the
    output, the files it names and how often the job was rejected."""
    return {"output_sha": output_sha(output), "files": file_stamps(output), "rewinds": job.get("rewinds", 0)}


class Ctx:
    def __init__(self, root, cfg=None):
        self.root = Path(root)
        self.cfg = cfg or load_config(self.root)
        self.registry = _read_json(self.root / "pipeline" / "agents.json", load_registry)

    def workflow(self, name):
        for folder in (Path(self.cfg["jobs_dir"]) / "workflows", self.root / "pipeline" / "workflows"):
            if (folder / f"{name}.json").exists():
                return _read_json(folder / f"{name}.json", load_workflow)
        raise ValueError(f"no workflow '{name}' in {self.cfg['jobs_dir']}/workflows or pipeline/workflows")

    def job_path(self, jid):
        return Path(self.cfg["jobs_dir"]) / J.check_id(jid) / "job.json"      # every typed id passes here

    def open(self, jid):
        return J.load(self.job_path(jid))

    def checks_path(self, jid, agent, job):
        return self.job_path(jid).parent / f"checks-{agent}-r{J.check_number(job, agent)}.json"

    def job_files(self):
        return sorted(Path(self.cfg["jobs_dir"]).glob("*/job.json"))

    def jobs(self):
        return [J.load(p) for p in self.job_files()]


def _seed(args, ctx):
    seed = dict(ctx.cfg.get("defaults", {}))
    if args.from_job:
        seed.update({k: v for k, v in ctx.open(args.from_job)["data"].items() if k not in RUN_KEYS})
    seed.update(json_arg(args.seed_json) or {})
    for pair in args.seed or []:
        k, sep, v = pair.partition("=")
        if not sep or not k:
            raise ValueError(f"--seed needs key=value, got '{pair}'")
        seed[k] = v
    bad = sorted(set(seed) & set(RUN_KEYS))
    if bad:
        raise ValueError(f"cannot seed {bad}: they belong to one run (pipeline steps or `set` write them)")
    return seed


def _new_id(ctx, name):
    while True:
        jid = f"{datetime.now(timezone.utc):%Y%m%d}-{name}-{secrets.token_hex(3)}"
        if not ctx.job_path(jid).exists():
            return jid


class Parser(argparse.ArgumentParser):
    """Argument errors become ValueError, so main() prints them as JSON like every other error."""
    def error(self, message):
        raise ValueError(f"{self.prog}: {message}")


def build_parser():
    ap = Parser(prog="python -m tools.pipeline.cli")
    sub = ap.add_subparsers(dest="cmd", required=True, parser_class=Parser)
    sub.add_parser("doctor")
    for name in ("validate", "new"):
        p = sub.add_parser(name)
        p.add_argument("workflow")
        p.add_argument("--seed", action="append")
        p.add_argument("--seed-json")
        p.add_argument("--from-job")
    sub.add_parser("next").add_argument("job")
    p = sub.add_parser("record")
    p.add_argument("job"); p.add_argument("agent"); p.add_argument("--output", required=True)
    p.add_argument("--critic"); p.add_argument("--tokens", type=int)
    p = sub.add_parser("approve")
    p.add_argument("job"); p.add_argument("agent"); p.add_argument("--by", required=True)
    p.add_argument("--yes-text", required=True); p.add_argument("--edits")
    p = sub.add_parser("reject")
    p.add_argument("job"); p.add_argument("agent"); p.add_argument("--notes", required=True); p.add_argument("--to")
    p = sub.add_parser("fail")
    p.add_argument("job"); p.add_argument("--reason", required=True)
    sub.add_parser("cancel").add_argument("job")
    sub.add_parser("list").add_argument("--due", action="store_true")
    sub.add_parser("where").add_argument("job")
    p = sub.add_parser("set")
    p.add_argument("job"); p.add_argument("pairs", nargs="+", metavar="key=value")
    sub.add_parser("presets")
    # PARSERS-END (Phase 3 tasks add their parsers above this line)
    return ap


def _next_saved(job, ctx):
    """next_action for a job that was just saved: a refusal is shown, never raised (the change stands)."""
    try:
        return J.next_action(job, ctx.registry)
    except Exception as e:
        return {"status": "error", "error": _message(e)}


def _list_row(ctx, path, due):
    """One `list` line; a job that cannot be read or continued shows its error (also under --due)."""
    row = {"id": path.parent.name}
    try:
        job = J.load(path)
        row.update(id=job["id"], workflow=job["workflow"], status=job["status"])
        row["next"] = J.next_action(job, ctx.registry)
    except Exception as e:                       # half-written, unreadable, over budget...: the others still list
        row["error"] = _message(e)
        return row
    return None if due and row["next"]["status"] != "run" else row


def _mutate(ctx, jid, fn):
    """Lock the job, change it, save it atomically, print {result..., next}."""
    path = ctx.job_path(jid)
    if not path.exists():                        # locking would create an empty folder for a typo
        raise J.JobError(f"no job file at {path}")
    with J.locked(path):
        job = J.load(path)
        result = fn(job)
        J.save(job, path)
    result["next"] = _next_saved(job, ctx)
    _out(result)
    return 0


def _checks_for(ctx, job, agent, output):
    """The checks file `check` wrote for this round; refuses a missing one, a changed output, a changed or
    missing file and a check made before a reject (E7)."""
    J.ensure_can_record(job, ctx.registry, agent)          # a wrong step or state is said first
    if not ctx.registry[agent].get("checks") or not isinstance(output, dict):
        return None                                        # J.record refuses a non-object itself
    path = ctx.checks_path(job["id"], agent, job)
    if not path.exists():
        raise ValueError(f"{agent} needs its code checks first: run `check {job['id']} {agent} --output <file>`")
    res = load_json(path)
    if res.get("output_sha") != output_sha(output):
        raise ValueError(f"the output changed after `check` ({path.name}): run check again on this output")
    if res.get("rewinds", 0) != job.get("rewinds", 0):
        raise ValueError(f"{path.name} is from before a reject: run check again")
    files = file_stamps(output)
    gone = sorted(name for name, stamp in files.items() if stamp is None)
    if gone:
        raise ValueError(f"{agent} output names a file that does not exist: {gone}. Make it, then run check again")
    if res.get("files", {}) != files:
        raise ValueError(f"a file named in the output changed after `check` ({path.name}): run check again")
    return res


def _pairs(pairs):
    out = {}
    for pair in pairs:
        k, sep, v = pair.partition("=")
        if not sep or not k:
            raise ValueError(f"set needs key=value, got '{pair}'")
        out[k] = v
    return out


def run(args, root, ctx=None):
    if args.cmd == "doctor":
        cfg, err = None, None
        try:
            cfg = load_config(root)
        except ConfigError as e:
            err = str(e)
        table = D.rows(cfg_error=err, cfg=cfg)
        _out({"ok_for_pipeline": D.ok_for_pipeline(table), "checks": table})
        return 0
    ctx = ctx or Ctx(root)
    if args.cmd in ("validate", "new"):
        wf = ctx.workflow(args.workflow)
        seed = _seed(args, ctx)
        errors = validate(wf, ctx.registry, seed_keys=seed.keys())
        try:                                           # the name becomes part of the job id
            J.check_id(f"20000101-{wf['name']}-000000")
        except J.JobError:
            errors.append(f"workflow name '{wf['name']}' cannot be part of a job id: use letters, digits, "
                          "'.', '-', '_'")
        steps = wf.get("steps") if isinstance(wf.get("steps"), list) else []    # validate reported a bad one
        if "render" in steps or "storyboard" in steps:
            errors += check_preset(load_presets(ctx.root, ctx.cfg), seed.get("preset"), seed.get("camera"), steps)
        if errors or args.cmd == "validate":
            _out({"ok": not errors, "errors": errors})
            return 1 if errors else 0
        jid = _new_id(ctx, wf["name"])
        job = J.new_job(wf, seed, jid, max_calls=ctx.cfg["max_subagent_calls"], registry=ctx.registry)
        J.save(job, ctx.job_path(jid))
        _out({"id": jid, "path": str(ctx.job_path(jid)), "next": _next_saved(job, ctx)})
        return 0
    elif args.cmd == "list":
        rows = [_list_row(ctx, p, args.due) for p in ctx.job_files()]
        _out([r for r in rows if r])
        return 0
    elif args.cmd == "presets":
        _out(load_presets(ctx.root, ctx.cfg))
        return 0
    elif args.cmd == "next":
        _out(J.next_action(ctx.open(args.job), ctx.registry))
        return 0
    elif args.cmd == "where":
        _out({"line": J.where_line(ctx.open(args.job), ctx.registry)})
        return 0
    elif args.cmd == "record":
        output = json_arg(args.output)
        return _mutate(ctx, args.job, lambda job: {"decision": J.record(
            job, ctx.registry, args.agent, output, checks=_checks_for(ctx, job, args.agent, output),
            critic=json_arg(args.critic), tokens=args.tokens)})
    elif args.cmd == "approve":
        edits = json_arg(args.edits)

        def do(job):
            if edits and "post" in edits:               # caption change at release: re-check, never rewind (E14)
                from tools.pipeline import checks as K
                res = K.run("package", {"post": edits["post"]}, job, ctx.cfg, ctx.root)
                if not res["ok"]:
                    raise ValueError(f"edited post fails the package checks: {res['failures']}")
            return {"status": J.approve(job, ctx.registry, args.agent, args.by, args.yes_text, edits=edits)}
        return _mutate(ctx, args.job, do)
    elif args.cmd == "set":
        updates = _pairs(args.pairs)
        return _mutate(ctx, args.job, lambda job: (J.set_data(job, ctx.registry, updates), {"set": updates})[1])
    elif args.cmd == "reject":
        def do(job):
            J.reject(job, ctx.registry, args.agent, args.notes, to=args.to)
            return {"status": job["status"]}
        return _mutate(ctx, args.job, do)
    elif args.cmd == "fail":
        return _mutate(ctx, args.job, lambda job: (J.fail(job, args.reason), {"status": job["status"]})[1])
    elif args.cmd == "cancel":
        return _mutate(ctx, args.job, lambda job: (J.cancel(job), {"status": job["status"]})[1])
    # COMMANDS-END (Phase 3 tasks add their elif branches above this line)
    else:
        raise ValueError(f"unknown command {args.cmd}")


def main(argv=None, root=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        args = build_parser().parse_args(argv)
        return run(args, Path(root or ROOT))
    except SystemExit as e:                              # --help: argparse already printed the text
        return e.code or 0
    except Exception as e:                               # every error is JSON, never a traceback
        return _fail(e)


if __name__ == "__main__":
    sys.exit(main())
