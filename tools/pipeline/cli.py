"""python -m tools.pipeline.cli <command> ...   Every command prints JSON. Every error (bad arguments too)
prints {"error": "..."} on one line and exits 2. When it is not clear which edit style is meant, the command
changes nothing, prints {"ask": "style", "reason", "choices"} on one line and exits 3: ask the owner.
A change that was saved is never reported as failed: when the next step is refused, the result still prints,
with "next": {"status": "error", "error": "..."}. JSON arguments (--output, --critic, --edits, --seed-json)
take inline JSON or a file path. This CLI only tracks job state; Claude does the work.

doctor                                  what is installed / missing
validate <workflow> [--seed k=v]...     is the chain complete with these seeds?
new <workflow> [--seed k=v]... [--seed-json J] [--from-job ID]
next <job>                              what to do now
record <job> <agent> --output J [--critic J] [--tokens N]   (code checks come from `check`, never inline)
approve <job> <agent> --by chat|dashboard|cli --yes-text "owner's words" [--edits J]
reject <job> <agent> --notes s [--to <earlier agent>]
set <job> key=value...                  dashboard ids (scriptId, postId, briefId); step-owned keys refused
style <job> <preset> [--camera faceless|facecam]   switch the edit style of this one reel
fail <job> --reason s    cancel <job>    list [--due]    where <job>    presets (with "ready": true|false)

check <job> <agent> --output J          code checks of a maker output; writes only its checks file
video-prep <job>                        <job>/video/ from the preset's kit + the voice track
align <job> [--stt-json J]              word clock, recorded
package <job>    release <job>          build the post; the one message that asks for the yes
send-plan <job>                         what to send now, what to look up first
sent <job> --target T --status sending|posted|handed_off|queued|failed|skipped [--id --error --at]
     [--verified-absent N (sending)] [--attempt N (a result)] [--again-yes-text "owner's words"]
caption-hash <job>    sent-ids    dup-check --reel J --docs J          the double-post guards
yt-slot (--approved-at ISO | --job ID) [--plan F --add J --write --ledger F --now ISO] | --retry FILE
                                        edits the YouTube plan file and prints commands; never uploads
health    winners --agent A [--account X --n N]    log <job>
demo [--example DIR]                    the demo workflow with canned outputs: posts nothing, keeps nothing"""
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

from tools.pipeline import align as A
from tools.pipeline import checks as K
from tools.pipeline import doctor as D
from tools.pipeline import health as H
from tools.pipeline import job as J
from tools.pipeline import post as P
from tools.pipeline import video as V
from tools.pipeline import yt_slot as Y
from tools.pipeline.config import ConfigError, default_config, load_config, parse_tz
from tools.pipeline.presets import NoStyle, check_preset, fitting, is_ready, kit_dir, load_presets, pick_style
from tools.pipeline.workflow import load_json, load_registry, load_workflow, validate
from tools.sos import yt_upload

ROOT = Path(__file__).resolve().parents[2]


def _out(obj):
    print(json.dumps(obj, ensure_ascii=False, indent=2))


def _message(e):
    if isinstance(e, KeyError):                     # str(KeyError) wraps the key in quotes
        return f"missing key {str(e).strip(chr(39) + chr(34))}"
    return str(e) or e.__class__.__name__


def _line(obj):
    """One JSON line. Text that cannot be UTF-8 (a stray surrogate in an argument) is escaped."""
    print(json.dumps(obj, ensure_ascii=False).encode("utf-8", "backslashreplace").decode("utf-8"))


def _fail(e):
    """The one error line."""
    _line({"error": _message(e)})
    return 2


class Ask(Exception):
    """The owner has to choose: raised before anything is saved, printed by main with exit code 3."""
    def __init__(self, answer):
        super().__init__(answer["reason"])
        self.answer = answer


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

    def jobs(self, warnings=None):
        """Every job. One that cannot be read raises; with a `warnings` list it is skipped and named there."""
        jobs = []
        for path in self.job_files():
            try:
                job = J.load(path)
                if warnings is not None:
                    _check_shape(job)
            except (OSError, ValueError) as e:
                if warnings is None:
                    raise
                warnings.append(f"{path.parent.name}: {_message(e)}")
                continue
            jobs.append(job)
        return jobs


def _check_shape(job):
    """What the numbers and the originality check read from a job."""
    if not (isinstance(job.get("data"), dict) and isinstance(job.get("history"), dict)
            and isinstance(job.get("created"), str) and isinstance(job.get("workflow"), str)):
        raise ValueError("job.json is missing data, history, created or workflow")


def _carried(data, named, steps, registry):
    """What --from-job copies: (keys that count as named for the new job, keys that are only copied).
    The style counts as named only if the owner asked for it (--seed or `style`) and the new job is not for
    another account: a style that was picked for the old job is picked again. A job without video only copies it,
    so its steps can still read it. The chosen hook stays unless the new workflow writes the hooks again."""
    keep = {k: v for k, v in data.items() if k not in RUN_KEYS}
    copied = {}
    other = "account" in named and named["account"] != data.get("account")
    if "preset" in keep and (other or data.get("style_why") != "asked"):
        style = keep.pop("preset")
        if not other and not _makes_video(steps):
            copied["preset"] = style
    writes = [registry.get(a, {}).get("writes", []) for a in steps if isinstance(a, str)]
    if "hook_index" in data and not any("hooks" in w for w in writes):
        keep["hook_index"] = data["hook_index"]
    return keep, copied


def _makes_video(steps):
    return "render" in steps or "storyboard" in steps


def _seed(args, ctx, steps):
    """(the job's seed, the part of it named for this job). Config defaults are only in the first, so a default
    style is never taken for one that was asked for."""
    defaults = dict(ctx.cfg.get("defaults", {}))
    named = json_arg(args.seed_json) or {}
    for pair in args.seed or []:
        k, sep, v = pair.partition("=")
        if not sep or not k:
            raise ValueError(f"--seed needs key=value, got '{pair}'")
        named[k] = v
    bad = sorted((set(defaults) | set(named)) & set(RUN_KEYS))
    if bad:
        raise ValueError(f"cannot seed {bad}: they belong to one run (pipeline steps or `set` write them)")
    copied = {}
    if args.from_job:
        source = ctx.open(args.from_job)
        keep, copied = _carried(source["data"], named, steps, ctx.registry)
        named = {**keep, **named, "from_job": args.from_job}
        sent = P.carried(source["data"])[0] + P.own_sends(source)   # posting again is a choice
        if sent:
            named["already_sent"] = sent
    return {**defaults, **copied, **named}, named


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
    p = sub.add_parser("style")
    p.add_argument("job"); p.add_argument("preset"); p.add_argument("--camera", choices=("faceless", "facecam"))
    _tool_parsers(sub)
    p = sub.add_parser("demo", help="run the demo workflow with canned outputs (no account, no model)")
    p.add_argument("--example", default="pipeline/examples/demo-job")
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


def _mutate(ctx, jid, fn, after=None):
    """Lock the job, change it, save it atomically, print {result..., next}. after(job) runs once it is saved and adds
    to the result."""
    path = ctx.job_path(jid)
    if not path.exists():                        # locking would create an empty folder for a typo
        raise J.JobError(f"no job file at {path}")
    with J.locked(path):
        job = J.load(path)
        result = fn(job)
        J.save(job, path)
        result.update(after(job) if after else {})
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


# ---------- tool commands ----------
def _tool_parsers(sub):
    for name in ("video-prep", "package", "release", "send-plan", "caption-hash", "log"):
        sub.add_parser(name).add_argument("job")
    for name in ("sent-ids", "health"):
        sub.add_parser(name)
    p = sub.add_parser("check")
    p.add_argument("job"); p.add_argument("agent"); p.add_argument("--output", required=True)
    p = sub.add_parser("align")
    p.add_argument("job"); p.add_argument("--stt-json", help="use this speech-to-text result instead of running STT")
    p = sub.add_parser("sent")
    p.add_argument("job"); p.add_argument("--target", required=True); p.add_argument("--status", required=True)
    p.add_argument("--id"); p.add_argument("--error"); p.add_argument("--at")
    p.add_argument("--verified-absent", type=int, metavar="N",
                   help="with sending: you looked up attempt N (send-plan's `attempt`) and it is not there")
    p.add_argument("--attempt", type=int, metavar="N", help="with a result: the attempt `sending` printed")
    p.add_argument("--again-yes-text", metavar="WORDS",
                   help="the owner's yes to post again what an earlier copy already sent")
    p = sub.add_parser("yt-slot")
    p.add_argument("--approved-at"); p.add_argument("--job"); p.add_argument("--plan")
    p.add_argument("--add", help='{"file", "title", optional "description", "tags", "lang", "playlist"}')
    p.add_argument("--write", action="store_true")
    p.add_argument("--retry", metavar="FILE", help="re-slot this fresh item after uploadLimitExceeded if its slot "
                                                   "is < 1 h away")
    p.add_argument("--ledger", help="yt_upload's ledger (default $SOS_HOME/yt_uploaded.json)")
    p.add_argument("--now", help="ISO time with zone (default: now); the slot counts from max(yes, now)")
    p = sub.add_parser("dup-check")
    p.add_argument("--reel", required=True, help='{"id", "caption"} of a new IG reel')
    p.add_argument("--docs", required=True, help="the dashboard posts docs (list)")
    p = sub.add_parser("winners")
    p.add_argument("--agent", required=True); p.add_argument("--account"); p.add_argument("--n", type=int, default=1)


def _file_bases(ctx, jid):
    return [ctx.job_path(jid).parent, ctx.root]


def _family(ctx, job, warnings=None):
    """What the other copies of this reel (sources and copies alike) may have sent, as of now. A family member that
    is missing, unreadable or damaged is named in `warnings`; other jobs that cannot be read are `list`'s business."""
    sends, missing, damaged = P.family_sends(job, ctx.jobs([]))
    if warnings is not None:
        for jid in missing:
            state = "cannot be read" if (Path(ctx.cfg["jobs_dir"]) / str(jid) / "job.json").exists() else "is missing"
            warnings.append(f"job {jid} {state}: only what was copied from it is checked")
        warnings += [f"job {jid} has damaged `already_sent` entries: they are not checked" for jid in damaged]
    return sends


def _check(args, ctx):
    job = ctx.open(args.job)
    if args.agent not in ctx.registry:
        raise ValueError(f"unknown agent '{args.agent}'")
    name = ctx.registry[args.agent].get("checks")
    if not name:
        raise ValueError(f"{args.agent} has no code checks")
    output = json_arg(args.output)
    warnings = []
    res = K.run(name, output, job, ctx.cfg, ctx.root, jobs=ctx.jobs(warnings))   # a machine problem raises here
    if args.agent == "render" and not res["ok"]:
        res["fix"] = K.render_fix(res["failures"])                  # remix / rewind:storyboard / owner (E16)
    with J.locked(ctx.job_path(args.job)):                          # the number and the file belong together
        now = ctx.open(args.job)
        if now.get("rewinds", 0) != job.get("rewinds", 0):
            raise ValueError("the job was rejected while the checks ran: run check again")
        res.update(check_stamp(now, output))                        # after the checks: they may write files
        path = ctx.checks_path(args.job, args.agent, now)
        J.write_json(path, res)
    _out({"checks": res, "path": str(path), **({"warnings": warnings} if warnings else {})})
    return 0


def _kit(ctx, job):
    preset = K.job_preset(ctx.root, ctx.cfg, job)
    if not preset:
        raise ValueError(f"job {job['id']} has no known edit style (preset '{job['data'].get('preset')}'): "
                         "set one with `style`")
    return kit_dir(ctx.root, preset)


def _video_prep(args, ctx):
    ctx.open(args.job)                                              # a typo must not create a folder
    path = ctx.job_path(args.job)
    with J.locked(path):                                            # two runs would copy over each other
        job = ctx.open(args.job)
        out = V.prepare(path.parent, _kit(ctx, job), job["data"]["media"]["path"], ctx.cfg,
                        style=job["data"].get("preset"))
    _out(out)
    return 0


def _align(args, ctx):
    job = ctx.open(args.job)
    J.ensure_can_record(job, ctx.registry, "align")                 # before any measuring or paid STT call
    data = job["data"]
    media = data["media"]
    gaps = K.intervals(media["path"], "silence", ctx.cfg)           # no ffmpeg = an error, never a fail (E10)
    peak_db = K.peak(media["path"], ctx.cfg)
    duration = media.get("duration")
    if args.stt_json:
        stt = json_arg(args.stt_json)
    else:
        duration = float(duration or K.ffprobe(media["path"], ctx.cfg)["duration"] or 0)
        if duration <= 0:
            raise ValueError(f"cannot read the length of {media['path']}")
        kit = K.skill_module(ctx.root, _kit(ctx, job) / "stt.py")
        with contextlib.redirect_stdout(sys.stderr):                # whatever a kit prints, stdout stays JSON
            stt = A.transcribe(kit, media["path"], ctx.cfg, data.get("spoken") or data["script"], duration)
    res = A.word_clock(stt, data["script"], data.get("spoken"), ctx.cfg, duration)
    checks = K.check_align(res, gaps, peak_db, ctx.cfg)

    def do(now):
        J.ensure_can_record(now, ctx.registry, "align")
        if now.get("rewinds", 0) != job.get("rewinds", 0):
            raise ValueError("the job was rejected while align ran: run align again")
        words = ctx.job_path(args.job).parent / "words.json"
        J.write_json(words, res)
        output = {"words": str(words), "needs_yes": res["needs_yes"],
                  "align": {"match": res["match"], "wer": res["wer"], "engine": stt.get("engine")}}
        return {"decision": J.record(now, ctx.registry, "align", output, checks=checks), "checks": checks,
                "words": str(words)}
    return _mutate(ctx, args.job, do)


def _package(args, ctx):
    def do(job):
        J.ensure_can_record(job, ctx.registry, "package")
        post = P.absolute_files(P.build_post(job["data"], ctx.cfg, workflow=job["workflow"]),
                                _file_bases(ctx, args.job))
        error = P.account_error(post, job["data"])
        if error:
            raise ValueError(error.replace("{job}", args.job))
        checks = K.run("package", {"post": post}, job, ctx.cfg, ctx.root)
        return {"decision": J.record(job, ctx.registry, "package", {"post": post}, checks=checks),
                "checks": checks, "post": post}
    return _mutate(ctx, args.job, do)


def _release(args, ctx):
    def do(job):
        J.ensure_can_record(job, ctx.registry, "release")
        bases = _file_bases(ctx, args.job)
        now = P.stamp(job, bases)                                   # the yes will be for exactly this post
        gone = [f"{P.CHANGED[k]} is missing: {P.absolute(job['data']['post'][k[:-5]], bases)}"
                for k in ("video_file", "cover_file") if now[k] == P.MISSING]
        if gone:
            raise ValueError(f"{'; '.join(gone)}. Put it back, or `reject {args.job} release --to <the step that makes "
                             "it> --notes \"<why>\"`")
        sent = _family(ctx, job)
        job["data"].pop("already_sent", None)
        if sent:
            job["data"]["already_sent"] = sent          # exactly what the release message names
        probe = K.job_preset(ctx.root, ctx.cfg, job).get("probe", True)
        msg = P.release_message(job, ctx.cfg, probe=probe, bases=bases)
        return {"decision": J.record(job, ctx.registry, "release", {"release": {"message": msg, "stamp": now}}),
                "message": msg}
    return _mutate(ctx, args.job, do)


def _send_plan(args, ctx):
    job = ctx.open(args.job)
    warnings = []
    sent = _family(ctx, job, warnings)
    plan = P.send_plan(job, sent, bases=_file_bases(ctx, args.job), cfg=ctx.cfg)
    _out({**plan, **({"already_sent": sent} if sent else {}), **({"warnings": warnings} if warnings else {})})
    return 0


def _sent(args, ctx):
    was = None                                      # the YouTube copy before this command

    def do(job):
        nonlocal was
        was = J.hub_status(job)
        # only a send (or a declined one) needs the other copies: a result is always recordable
        family = _family(ctx, job) if args.status in ("sending", "handed_off", "skipped") else ()
        done = P.mark_sent(job, args.target, args.status, ref=args.id, error=args.error, at=args.at,
                           verified_absent=args.verified_absent, attempt=args.attempt, family=family,
                           again_yes_text=args.again_yes_text, bases=_file_bases(ctx, args.job))
        entry = next(s for s in job["data"]["sent"] if s["target"] == args.target)
        out = {"done": done, "attempt": entry["attempt"]}
        if args.status == "skipped" and args.target in P.SKIP_TELL:
            out["tell_owner"] = P.SKIP_TELL[args.target]
        post = job["data"]["post"]
        if args.status == "posted" and args.target == "instagram.reel" and P.cover_by_hand(post):
            out["tell_owner"] = f"Set the cover {P.COVER_STEPS}. File: {post['cover']}"
        # recorded once; what happened on a stopped job is still saved in the ledger
        if done and job["status"] not in J.TERMINAL and J.current_agent(job) == "send":
            out["decision"] = J.record(job, ctx.registry, "send", {
                "sent": job["data"]["sent"], "published_at": job["data"].get("published_at"),
                "published": job["data"].get("published", {})})
        return out
    no = args.status == "skipped" and args.target == P.HUB
    return _mutate(ctx, args.job, do, after=(lambda job: _stop_youtube(ctx, job, was)) if no else None)


def _plan_file(args, ctx):
    src = args.plan or ctx.cfg["youtube_plan"]
    if args.write and not src:
        raise ValueError("--write needs --plan or config youtube_plan")
    return Path(src) if src else None


def _write_plan(path, plan):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
    J.replace(tmp, path)


def _upload_ledger(path=None):
    """yt_upload's ledger {file: {"id", "publishAt"}}, keyed like yt_upload keys files. Read only."""
    path = Path(path) if path else yt_upload.LEDGER
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except ValueError as e:
        raise ValueError(f"upload ledger {path} is not valid JSON: {e}") from None
    if not isinstance(data, dict) or not all(isinstance(v, dict) for v in data.values()):
        raise ValueError(f'upload ledger {path} must hold {{"<file>": {{"id", "publishAt"}}}}')
    return {yt_upload._key(k): v for k, v in data.items()}


def _stop_youtube(ctx, job, was):
    """The owner's no (a cancel, or `skipped` for the Hub): this job's own item leaves the YouTube plan, or, already
    uploaded, stays there and the owner is told to delete the video. was = the Hub's ledger status before the no.
    Runs when the no is saved: a `yt-slot` at that moment either reads the no or still holds the plan. The no stands
    whatever is wrong with the plan or the upload ledger; the answer then names what is left to do."""
    post = job["data"].get("post") or {}
    if P.HUB not in [t.get("target") for t in post.get("targets") or []]:
        return {}                                                   # its video was never for YouTube
    try:
        ledger = _upload_ledger() if yt_upload.LEDGER.exists() else None
    except (OSError, ValueError):
        ledger = None                                               # unknown: the item goes, the owner looks
    started = was not in (None, "failed", "skipped")
    plan_file = Path(ctx.cfg["youtube_plan"]) if ctx.cfg["youtube_plan"] else None
    mine, taken, stuck = [], False, None

    def uploaded(*files):
        keys = [yt_upload._key(f) for f in files if f and isinstance(f, str)]
        return next((ledger[k] for k in keys if k in (ledger or {})), None)

    up = uploaded(post.get("video"))
    try:
        with J.locked(plan_file) if plan_file and plan_file.parent.is_dir() else contextlib.nullcontext():
            if started and not (plan_file and plan_file.exists()):
                raise ValueError("it is not there")
            plan = P.load_plan(plan_file)                           # not there and never written to = nothing to take out
            mine = [p for p in plan if p.get("source") == "pipeline" and p.get("job") == job["id"]]
            up = up or uploaded(*(p.get("file") for p in mine))
            if mine and not up:
                _write_plan(plan_file, [p for p in plan if p not in mine])
                taken = True
    except (OSError, ValueError) as e:
        stuck = _message(e)
    if up and not (mine or started) and any(s["target"] == P.HUB for s in _family(ctx, job)):
        up = None                                                   # the same file, uploaded for another copy of the reel
    if up:
        return {"tell_owner": P.HUB_UPLOADED.format(id=up.get("id"))}
    tell = (P.HUB_STUCK.format(plan=plan_file or "(no `youtube_plan` in the config)", why=stuck, job=job["id"]) if stuck
            else P.HUB_CHECK if ledger is None and (mine or started) else None)
    return {**({"youtube": "taken out of the plan"} if taken else {}), **({"tell_owner": tell} if tell else {})}


def _refuse_no(ctx, item):
    """A pipeline item gets no slot when the owner said no to it, or when nobody can tell."""
    if not (isinstance(item, dict) and item.get("source") == "pipeline"):
        return
    try:
        no = P.hub_no(ctx.open(item.get("job")))
    except (OSError, ValueError) as e:
        raise ValueError(f"'{item.get('file')}' gets no slot: its job cannot be read, so nobody can tell whether the owner "
                         f"said no to YouTube ({e})") from None
    if no:
        raise ValueError(no)


def _yt_add(args, ctx, plan, now, tz, times):
    job = ctx.open(args.job) if args.job else None
    open_for_hub = (P.hub_open(job, _family(ctx, job), _file_bases(ctx, args.job)) if job
                    else True)                                              # no yes = nothing is scheduled
    approved = args.approved_at or (job["history"]["release"]["approved_at"] if job else None)
    if not approved:
        raise ValueError("yt-slot needs --approved-at or --job (a job with an approved release)")
    item = json_arg(args.add) if args.add else (P.hub_item(job) if job and args.write else None)
    if args.add:
        _refuse_no(ctx, item)
    if not open_for_hub:
        have = Y.fresh_of(plan, args.job)
        return {"slot": have and have["publishAt"], "displaced": [], "already": True, "added": False}
    return Y.schedule(plan, item, args.job, datetime.fromisoformat(approved), now, tz, *times)


def _yt_retry(args, ctx, plan, now, tz, times):
    _refuse_no(ctx, Y.fresh_of(plan, None, args.retry))
    new = Y.retry_slot(plan, args.retry, now, tz, *times)           # None = the slot is kept (E5)
    return {"slot": new and new["slot"].isoformat(), "displaced": new["moved"] if new else [], "already": False,
            "added": bool(new)}


def _yt_slot(args, ctx):
    for a, b in (("job", "add"), ("job", "retry"), ("add", "retry")):
        if getattr(args, a) and getattr(args, b):
            raise ValueError(f"--{a} and --{b} cannot be used together")
    tz = parse_tz(ctx.cfg["timezone"])
    times = (ctx.cfg["youtube_slot"]["cutoff"], ctx.cfg["youtube_slot"]["time"])
    now = Y.aware(datetime.fromisoformat(args.now) if args.now else datetime.now(timezone.utc), "--now")
    path = _plan_file(args, ctx)
    ledger = _upload_ledger(args.ledger) if path else {}              # before the plan changes
    with J.locked(path) if args.write else contextlib.nullcontext():
        plan = P.load_plan(path)
        on_disk = [dict(p) for p in plan]
        by_hand = Y.sync_ledger(plan, ledger, now, key=yt_upload._key)    # before anything is placed around them
        res = _yt_retry(args, ctx, plan, now, tz, times) if args.retry else _yt_add(args, ctx, plan, now, tz, times)
        written = args.write and res.pop("added")
        # of the plan as it is (or is about to be) on disk: a preview hands out no command for its own moves
        moved = [m["file"] for m in res["displaced"]] if written else []
        commands = Y.pending_reschedules(plan if written else on_disk, ledger, now, moved, key=yt_upload._key)
        if args.write and plan != on_disk:
            _write_plan(path, plan)
    res.pop("added", None)
    _out({**res, "written": written, "reschedule": commands, **({"moved_by_hand": by_hand} if by_hand else {})})
    return 0


def _caption_hash(args, ctx):
    _out({"captionHash": P.caption_hash(ctx.open(args.job)["data"]["post"]["caption"])})
    return 0


def _dup_check(args, ctx):
    reel, docs = json_arg(args.reel), json_arg(args.docs)
    if not isinstance(reel, dict) or not isinstance(docs, list) or not all(isinstance(d, dict) for d in docs):
        raise ValueError('dup-check needs --reel {"id", "caption"} and --docs as a list of posts docs')
    _out(P.skip_import(reel, docs))
    return 0


def _sent_ids(args, ctx):
    _out(P.pipeline_media_ids(ctx.jobs()))                          # an unreadable job fails it: double-post guard
    return 0


def _health(args, ctx):
    warnings = []
    jobs = ctx.jobs(warnings)
    _out({"agents": H.agent_health(jobs), "jobs": H.job_costs(jobs),
          **({"warnings": warnings} if warnings else {})})
    return 0


def _winners(args, ctx):
    lines, warnings = H.read_log(ctx.cfg["results_log"])
    top = H.top_winners(lines, args.agent, account=args.account, n=args.n)
    _out({"winners": top, "warnings": warnings} if warnings else top)
    return 0


def _log(args, ctx):
    def do(job):
        J.ensure_can_record(job, ctx.registry, "log")               # BEFORE the append: no duplicate lines
        H.append_log(ctx.cfg["results_log"], H.log_line(job, datetime.now(timezone.utc).isoformat(timespec="seconds")))
        return {"decision": J.record(job, ctx.registry, "log", {"log_id": job["id"]})}
    return _mutate(ctx, args.job, do)


TOOL_COMMANDS = {"check": _check, "video-prep": _video_prep, "align": _align, "package": _package,
                 "release": _release, "send-plan": _send_plan, "sent": _sent, "yt-slot": _yt_slot,
                 "caption-hash": _caption_hash, "dup-check": _dup_check, "sent-ids": _sent_ids,
                 "health": _health, "winners": _winners, "log": _log}


def _demo(args, root):
    """Replay the canned outputs of --example through the real commands, checks and gates. Its jobs folder is a
    temporary one and its config is pure defaults: the owner's config is never read (no DM route, no Hub plan, no
    presets file) and no real job or results log is written (E20, F2). The yes texts are the example's."""
    ex = load_json(root / args.example / "steps.json")
    trail = []
    with tempfile.TemporaryDirectory(prefix="sos-demo-", ignore_cleanup_errors=True) as tmp:
        demo = Ctx(root, cfg=default_config(root, jobs_dir=tmp, results_log=str(Path(tmp) / "results.jsonl")))

        def step(*argv):
            buf = io.StringIO()
            try:
                with contextlib.redirect_stdout(buf):
                    code = run(build_parser().parse_args(argv), root, ctx=demo)
            except Exception as e:
                raise ValueError(f"demo stopped at {argv[0]}: {_message(e)}") from None
            res = json.loads(buf.getvalue())
            if code:
                raise ValueError(f"demo stopped at {argv[0]}: {res}")
            return res

        jid = step("new", "demo", *(f"--seed={k}={v}" for k, v in ex["seed"].items()))["id"]
        for agent in ("script", "beat-sheet"):
            out = json.dumps(ex["outputs"][agent])
            checks = step("check", jid, agent, "--output", out)["checks"]
            if not checks["ok"]:
                raise ValueError(f"demo stopped at {agent}: its checks failed: {'; '.join(checks['failures'])}")
            critic = ex["outputs"].get(f"critic:{agent}")
            res = step("record", jid, agent, "--output", out,
                       *(["--critic", json.dumps(critic)] if critic else []))
            if res["decision"] == "retry":
                no = [f"{x['line']}: {x['reason']}" for x in (critic or {}).get("lines", []) if not x["pass"]]
                raise ValueError(f"demo stopped at {agent}: the critic said no: {'; '.join(no)}")
            trail.append({"step": agent, "checks_ok": checks["ok"], "decision": res["decision"]})
            if agent in ex["approvals"]:
                step("approve", jid, agent, "--by", "cli", "--yes-text", ex["approvals"][agent])
                trail.append({"step": agent, "approved": True})
        for cmd in ("package", "release"):
            res = step(cmd, jid)
            trail.append({"step": cmd, "decision": res["decision"]})
        message = res["message"]
        step("approve", jid, "release", "--by", "cli", "--yes-text", ex["approvals"]["release"])
        for t in step("send-plan", jid)["todo"]:            # the manual route: handed to the owner, nothing sent
            attempt = step("sent", jid, "--target", t["target"], "--status", "sending")["attempt"]
            res = step("sent", jid, "--target", t["target"], "--status", "handed_off", "--attempt", str(attempt))
            trail.append({"step": "send", "target": t["target"], "decision": res["decision"]})
    _out({"job": jid, "trail": trail, "release_message": message, "status": res["next"]["status"]})
    return 0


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
    if args.cmd == "demo":                  # before Ctx(root), which reads the owner's config
        return _demo(args, root)
    ctx = ctx or Ctx(root)
    if args.cmd in ("validate", "new"):
        wf = ctx.workflow(args.workflow)
        steps = wf.get("steps") if isinstance(wf.get("steps"), list) else []    # validate reports a bad one
        seed, named = _seed(args, ctx, steps)
        errors = validate(wf, ctx.registry, seed_keys=seed.keys())
        try:                                           # the name becomes part of the job id
            J.check_id(f"20000101-{wf['name']}-000000")
        except J.JobError:
            errors.append(f"workflow name '{wf['name']}' cannot be part of a job id: use letters, digits, "
                          "'.', '-', '_'")
        why = "asked" if named.get("preset") is not None else None
        if _makes_video(steps):
            presets = load_presets(ctx.root, ctx.cfg)
            try:
                style = pick_style(presets, ctx.cfg, named, steps)
            except NoStyle as e:
                errors += e.errors
            else:
                if "ask" not in style:
                    seed["preset"], why = style["preset"], style["why"]
                    errors += check_preset(presets, seed["preset"], seed.get("camera"), steps)
                elif not errors:                        # a broken chain is reported before any question
                    raise Ask(style)
        if errors or args.cmd == "validate":
            _out({"ok": not errors, "errors": errors})
            return 1 if errors else 0
        jid = _new_id(ctx, wf["name"])
        job = J.new_job(wf, seed, jid, max_calls=ctx.cfg["max_subagent_calls"], registry=ctx.registry)
        if why:
            job["data"]["style_why"] = why
        J.save(job, ctx.job_path(jid))
        _out({"id": jid, "path": str(ctx.job_path(jid)), "next": _next_saved(job, ctx)})
        return 0
    elif args.cmd == "list":
        rows = [_list_row(ctx, p, args.due) for p in ctx.job_files()]
        _out([r for r in rows if r])
        return 0
    elif args.cmd == "presets":
        _out({name: {**p, "ready": is_ready(p)} for name, p in load_presets(ctx.root, ctx.cfg).items()})
        return 0
    elif args.cmd == "next":
        _out(J.next_action(ctx.open(args.job), ctx.registry))
        return 0
    elif args.cmd == "where":
        _out({"line": J.where_line(ctx.open(args.job), ctx.registry)})
        return 0
    elif args.cmd == "record":
        if args.agent == "send":                        # a recorded list would replace the ledger
            raise ValueError("`send` is recorded by `sent <job> --target ... --status ...`, never by hand")
        output = json_arg(args.output)
        return _mutate(ctx, args.job, lambda job: {"decision": J.record(
            job, ctx.registry, args.agent, output, checks=_checks_for(ctx, job, args.agent, output),
            critic=json_arg(args.critic), tokens=args.tokens)})
    elif args.cmd == "approve":
        edits = json_arg(args.edits)

        def do(job):
            bases, shown = _file_bases(ctx, args.job), None
            if args.agent == "release":
                J.ensure_waiting(job, "release")
                errors = P.release_edit_errors(edits, job["data"]["post"], bases)
                if errors:
                    raise ValueError("; ".join(errors))
                shown = P.require_unchanged(job, bases)             # before the edits: what the owner saw
            if args.agent == "release" and edits:                   # file names as `package` writes them
                edits["post"] = P.absolute_files(edits["post"], bases)
            if edits and "post" in edits:               # caption change at release: re-check, never rewind (E14)
                from tools.pipeline import checks as K  # looked up at call time: the tests swap the module
                res = K.run("package", {"post": edits["post"]}, job, ctx.cfg, ctx.root)
                if not res["ok"]:
                    raise ValueError(f"edited post fails the package checks: {res['failures']}")
            status = J.approve(job, ctx.registry, args.agent, args.by, args.yes_text, edits=edits)
            if shown:                                               # what may be sent: that post with these edits
                job["history"]["release"]["stamp"] = P.stamp(job, bases, files=shown)
            return {"status": status}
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
        def do(job):
            J.cancel(job)
            return {"status": job["status"]}

        def after(job):
            out = _stop_youtube(ctx, job, J.hub_status(job))
            tell = [t for t in (P.still_on_its_way(job), out.get("tell_owner")) if t]
            return {**out, **({"tell_owner": "\n".join(tell)} if tell else {})}
        return _mutate(ctx, args.job, do, after=after)
    elif args.cmd == "style":
        def do(job):
            J.ensure_can_switch(job)                    # a job that cannot switch is never asked about
            camera = args.camera or job["data"].get("camera")
            presets = load_presets(ctx.root, ctx.cfg)
            style = pick_style(presets, ctx.cfg, {"preset": args.preset, "camera": camera}, job["steps"])
            if "ask" in style:
                raise Ask(style)
            errors = check_preset(presets, args.preset, camera, job["steps"])
            if errors:
                raise ValueError(f"{'; '.join(errors)}. Ready styles: "
                                 f"{', '.join(fitting(presets, camera, job['steps']))}")
            J.switch_preset(job, ctx.registry, args.preset, camera=args.camera)
            return {"preset": args.preset, "status": job["status"]}
        return _mutate(ctx, args.job, do)
    elif args.cmd in TOOL_COMMANDS:
        return TOOL_COMMANDS[args.cmd](args, ctx)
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
    except Ask as e:
        _line(e.answer)
        return 3
    except Exception as e:                               # every error is JSON, never a traceback
        return _fail(e)


if __name__ == "__main__":
    sys.exit(main())
