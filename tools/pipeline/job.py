"""One pipeline job = one JSON dict. Code (not the model) decides retry / pass / keep-best / wait / sleep / rewind.

Round decision (per agent with checks and/or a critic):
  passed  = checks ok AND (no critic OR every critic line PASS and vs_top != "worse")
  critic  = skipped (None) when the checks failed; that round costs only the maker call (E1)
  score   = 0 when checks fail, else 10 * passed lines / lines (10 when there is no critic)
  best    = the new round replaces the best-so-far when its score is higher, or equal and the critic did not
            call it "worse" than the best-so-far (ties go to the newer round)
  not passed + rounds left + budget left -> "retry"; else -> "kept_best" (job waits for the owner).
  budget left = calls + one more round + the first-pass calls of every later step <= max_calls (E6); an owner
  reject raises max_calls by the cost of the steps that ran and will run again.
done, failed and cancelled are terminal: nothing changes such a job."""
import json
import os
import re
import time
import uuid
from contextlib import contextmanager, suppress
from datetime import datetime, timedelta, timezone
from pathlib import Path

from tools.pipeline.workflow import calls_per_round, first_pass_calls, maker_calls, optional, required

if os.name == "nt":
    import msvcrt
else:
    import fcntl

VERDICTS = ("better", "same", "worse", None)
APPROVERS = ("chat", "dashboard", "cli")
TERMINAL = ("done", "failed", "cancelled")
STOPPED = ("failed", "cancelled")       # a done job still takes owner ids (set_data)
HUB = "youtube.hub"                     # the target that is this job's YouTube copy
OWNER_IDS = ("scriptId", "postId", "briefId")      # dashboard docs of one job; only `set` writes them
RUN_KEYS = ("sent", "published_at", "published", "post", "release", "metrics", "log_id", "hook_index",
            "style_why", "already_sent", "from_job", *OWNER_IDS)     # belong to one run: never seeded or `set`; --from-job: see cli._carried
LOCK_STALE_S = 600
LOCK_WAIT_S = 2.0       # how long to retry a lock that is changing hands (not one that is simply held)
DEVICE_NAMES = {"CON", "PRN", "AUX", "NUL", *(f"{p}{n}" for p in ("COM", "LPT") for n in range(1, 10))}


class JobError(ValueError):
    pass


def _iso(dt):
    return dt.isoformat(timespec="seconds")


def _now(now):
    return now or datetime.now(timezone.utc)


def parse_dt(value):
    """ISO string -> aware datetime; a naive time is read as UTC."""
    dt = datetime.fromisoformat(value)
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def check_id(job_id):
    """A job id is also a folder name. Call this before building any path from an id the user typed.
    Refused too: names Windows rewrites (a trailing dot) or treats as a device (con, nul.json, lpt1...)."""
    if (not isinstance(job_id, str) or not re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9._-]*", job_id)
            or ".." in job_id or job_id.endswith(".") or job_id.split(".")[0].upper() in DEVICE_NAMES):
        raise JobError(f"bad job id {job_id!r}: use letters, digits, '.', '-', '_', with no '..', no leading or "
                       "trailing dot, and not a Windows device name (CON, NUL, COM1...)")
    return job_id


def new_job(workflow, seed, job_id, max_calls=8, now=None, registry=None):
    """Pass the registry to refuse a workflow whose first pass alone costs more than max_calls."""
    check_id(job_id)
    if registry is not None:
        cost = first_pass_calls(workflow, registry)
        if cost > max_calls:
            raise JobError(f"workflow '{workflow['name']}' needs {cost} subagent calls on its first pass, "
                           f"over the cap of {max_calls} (max_subagent_calls)")
    return {"id": job_id, "workflow": workflow["name"], "steps": list(workflow["steps"]), "seed": sorted(seed),
            "status": "running", "step": 0, "created": _iso(_now(now)), "data": dict(seed), "history": {},
            "calls": 0, "max_calls": max_calls}


# ---------- files ----------
def load(path):
    try:
        job = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        raise JobError(f"no job file at {path}") from None
    except json.JSONDecodeError as e:
        raise JobError(f"{path} is not valid JSON: {e}") from None
    check_id(job.get("id") if isinstance(job, dict) else None)
    folder = Path(path).parent.name
    if Path(path).name == "job.json" and folder != job["id"]:
        raise JobError(f"{path}: the folder '{folder}' does not match the stored id '{job['id']}' (a copied or "
                       "renamed job folder). Rename the folder to the id, or remove the copy")
    return job


def write_json(path, obj):
    """Whole or not at all: a temp file beside it, then a replace."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
    replace(tmp, path)


def save(job, path):
    write_json(path, job)


def replace(src, dst, tries=10, wait_s=0.05):
    """os.replace that retries while Windows (antivirus, an open editor) briefly holds the file (E11)."""
    for i in range(tries):
        try:
            return os.replace(src, dst)
        except PermissionError:
            if i == tries - 1:
                raise
            time.sleep(wait_s)


# ---------- lock ----------
@contextmanager
def _guard(lock):
    """An OS lock held only while the lock file is checked, taken or released, so those steps cannot interleave.
    The OS drops it when a process dies; the .guard file itself stays."""
    fd = os.open(f"{lock}.guard", os.O_CREAT | os.O_RDWR)
    try:
        end = time.monotonic() + LOCK_WAIT_S
        while True:
            try:
                if os.name == "nt":
                    msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                else:
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.monotonic() > end:
                    raise JobError(f"job is busy: another command is taking or freeing {lock}") from None
                time.sleep(0.01)
        try:
            yield
        finally:
            if os.name == "nt":                 # closing alone frees it late on Windows (flock: close is enough)
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
    finally:
        os.close(fd)


def _take(lock, token):
    """Create the lock file holding our token. A held lock raises; a stale one is renamed away first."""
    end = time.monotonic() + LOCK_WAIT_S
    while True:
        try:
            with _guard(lock):
                try:
                    fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                except FileExistsError:
                    age = int(time.time() - lock.stat().st_mtime)
                    if age <= LOCK_STALE_S:
                        raise JobError(f"job is busy: {lock} is held by another command (for {age} s). It is freed "
                                       f"when that command ends, or taken over as stale after "
                                       f"{LOCK_STALE_S - age} more s") from None
                    stale = lock.with_name(f"{lock.name}.{token}")
                    os.replace(lock, stale)     # frees the name at once, even if Windows deletes the file late
                    with suppress(OSError):
                        stale.unlink()
                    continue
                try:
                    os.write(fd, token.encode())
                finally:
                    os.close(fd)
                return
        except (PermissionError, FileNotFoundError) as e:   # the file is being deleted right now: try again
            if time.monotonic() > end:
                raise JobError(f"job is busy: cannot create {lock}: {e}") from None
            time.sleep(0.02)


def _release(lock, token):
    """Delete the lock only if it still holds our token (after a stale takeover it is someone else's). If it
    cannot be deleted it is left to go stale: the command's work is already saved."""
    for _ in range(20):
        try:
            with _guard(lock):
                if lock.read_text(encoding="utf-8") == token:
                    lock.unlink()
            return
        except FileNotFoundError:
            return
        except (PermissionError, JobError):
            time.sleep(0.05)


@contextmanager
def locked(path):
    """A .lock file next to job.json while a command changes it. A lock older than 10 min is stale and taken over."""
    lock = Path(path).with_suffix(".lock")
    lock.parent.mkdir(parents=True, exist_ok=True)
    token = f"{os.getpid()}-{uuid.uuid4().hex}"
    _take(lock, token)
    try:
        yield
    finally:
        _release(lock, token)


# ---------- reading state ----------
def current_agent(job):
    return job["steps"][job["step"]] if job["step"] < len(job["steps"]) else None


def check_number(job, agent):
    """The number of the next checks file of an agent. Rejected rounds count, so a number with a recorded
    round is never used again."""
    h = job["history"].get(agent, {})
    return len(h.get("rounds", [])) + len(h.get("rejected", [])) + 1


def _inputs(card, data):
    keys = required(card) + [k for k in optional(card) if k in data]
    return {k: data[k] for k in keys}


def _feedback(h):
    """The owner's reject notes (kept until the step passes) plus what failed in the last round."""
    notes = [h["feedback"]] if h.get("feedback") else []
    if h.get("rounds"):
        last = h["rounds"][-1]
        notes += (last.get("checks") or {}).get("failures", [])
        notes += [f"{ln.get('line')}: {ln.get('reason')}"
                  for ln in (last.get("critic") or {}).get("lines", []) if not ln.get("pass")]
    return "; ".join(notes) or None


def _check_cap(job, agent, card):
    """Second net behind new_job: no LLM round is handed out if it would pass the call cap."""
    cost, used, cap = calls_per_round(card), job.get("calls", 0), job.get("max_calls", 8)
    if cost and used + cost > cap:
        raise JobError(f"{agent} would pass the call cap: {used} subagent calls used + {cost} for this round > "
                       f"{cap} (workflow '{job['workflow']}'). Cancel this job and use a shorter workflow or a "
                       "higher max_subagent_calls")


def next_action(job, registry, now=None):
    if job["status"] in TERMINAL:
        return {"status": job["status"], **({"reason": job["reason"]} if job.get("reason") else {})}
    agent = current_agent(job)
    if agent is None:
        return {"status": "done"}
    card = registry[agent]
    h = job["history"].get(agent, {})
    if h.get("awaiting_approval"):
        return {"status": "waiting", "agent": agent, "for": "approval", "reason": h.get("waiting_reason", "gate")}
    if card.get("wait_hours"):
        key = card["wait_from"]
        if job["data"].get(key) is None:
            return {"status": "waiting", "agent": agent, "for": "data", "key": key}
        until = parse_dt(job["data"][key]) + timedelta(hours=card["wait_hours"])
        if _now(now) < until:
            return {"status": "sleeping", "agent": agent, "until": _iso(until)}
    _check_cap(job, agent, card)
    rounds = h.get("rounds", [])
    action = {"status": "run", "agent": agent, "round": len(rounds) + 1, "inputs": _inputs(card, job["data"]),
              "card": f"pipeline/agents/{agent}.md", "model": card.get("model"),
              "critic_model": card.get("critic_model"), "checks": card.get("checks"), "feedback": _feedback(h),
              "previous": rounds[h["best"]]["output"] if rounds and "best" in h else None}
    if card.get("model") == "human":
        action.update(status="waiting", **{"for": "human"})
    return action


# ---------- changing state ----------
def _refuse(job, statuses=TERMINAL):
    """The one guard for finished jobs: raise if the job is in any of these states."""
    if job["status"] in statuses:
        raise JobError(f"job {job['id']} is {job['status']} and cannot change; start a new one with "
                       "`new <workflow> --from-job <id>`")


def _advance(job):
    _refuse(job)
    job["step"] += 1
    job["status"] = "done" if job["step"] >= len(job["steps"]) else "running"
    return job["status"]


def _reel_skipped(job):
    """The owner declined to post the reel (the post's first target) again."""
    targets = (job["data"].get("post") or {}).get("targets") or []
    return bool(targets) and any(s.get("target") == targets[0]["target"] and s.get("status") == "skipped"
                                 for s in job["data"].get("sent") or [])


def hub_status(job):
    """Where the YouTube copy stands in the send ledger, or None. `skipped` = the owner said no to it."""
    return next((s.get("status") for s in job["data"].get("sent") or [] if s.get("target") == HUB), None)


def _skip_unmeasured(job, registry):
    """After `send`: a reel the owner declined to post again has no post of this job's own to measure, so the steps
    that would wait for one (results, then learn) are marked not needed. -> the job's status."""
    if _reel_skipped(job):
        while (agent := current_agent(job)) and (registry[agent].get("wait_from") == "published_at"
                                                  or agent == "learn"):
            job.setdefault("not_needed", {})[agent] = "posted by another copy"
            _advance(job)
    return job["status"]


def _drop_writes(job, registry, agent):
    for key in registry[agent].get("writes", []):
        if key not in job.get("seed", []):
            job["data"].pop(key, None)


def _wait(job, h, reason):
    h["awaiting_approval"] = True
    h["waiting_reason"] = reason
    job["status"] = "waiting"


def _check_record_allowed(job, registry, agent, now):
    act = next_action(job, registry, now)
    ok = act.get("agent") == agent and (act["status"] == "run" or (act["status"] == "waiting" and act["for"] == "human"))
    if not ok:
        raise JobError(f"cannot record '{agent}' now: next action is {act['status']}"
                       f"{' for ' + act['for'] if act.get('for') else ''} on '{act.get('agent')}'")


def ensure_can_record(job, registry, agent, now=None):
    """Raise unless a round of this agent may be recorded now (job state first, then the step)."""
    _refuse(job, STOPPED)
    _check_record_allowed(job, registry, agent, now)


def _checked(job, card, agent, checks):
    """The code checks in a strict shape; the default only for an agent that has no checks."""
    if checks is None:
        if card.get("checks"):
            raise JobError(f"{agent} needs its code checks first: run `check {job['id']} {agent} --output <file>`")
        return {"ok": True, "failures": []}
    if not isinstance(checks, dict) or not isinstance(checks.get("ok"), bool):
        raise JobError(f'{agent} checks must be an object with "ok": true or false')
    failures = checks.get("failures", [])
    if not isinstance(failures, list) or not all(isinstance(f, str) for f in failures):
        raise JobError(f'{agent} checks "failures" must be a list of sentences')
    return {**checks, "failures": list(failures)}


def _critic_lines(critic):
    """The verdict lines of a well-formed critic answer; anything loose is an error, never a pass."""
    lines = critic.get("lines") if isinstance(critic, dict) else None
    if not isinstance(lines, list) or not lines:
        raise JobError('critic verdict needs at least one line in "lines"')
    if not all(isinstance(ln, dict) and isinstance(ln.get("pass"), bool) for ln in lines):
        raise JobError('every critic line must be an object with "pass": true or false')
    for k in ("vs_previous", "vs_top"):
        if critic.get(k) not in VERDICTS:
            raise JobError(f"critic {k} must be one of {VERDICTS[:3]} or null")
    return lines


def record(job, registry, agent, output, checks=None, critic=None, tokens=None, now=None):
    ensure_can_record(job, registry, agent, now)
    card = registry[agent]
    if not isinstance(output, dict):
        raise JobError(f"{agent} output must be a JSON object, got {type(output).__name__}")
    missing = [k for k in card.get("writes", []) if k not in output]
    if missing:
        raise JobError(f"{agent} output is missing {missing}")
    checks = _checked(job, card, agent, checks)
    if card.get("critic_model") and critic is None and checks["ok"]:
        raise JobError(f"{agent} passed its checks and needs a critic verdict (--critic)")
    lines = [] if critic is None else _critic_lines(critic)
    passed_lines = sum(1 for ln in lines if ln["pass"])
    score = 0.0 if not checks["ok"] else (round(10 * passed_lines / len(lines), 1) if lines else 10.0)
    passed = checks["ok"] and (critic is None or (passed_lines == len(lines) and critic.get("vs_top") != "worse"))

    h = job["history"].setdefault(agent, {"rounds": []})
    h["rounds"].append({"output": output, "checks": checks, "critic": critic, "score": score, "passed": passed,
                        "tokens": tokens, "at": _iso(_now(now))})
    skipped = card.get("critic_model") and critic is None
    job["calls"] = job.get("calls", 0) + (maker_calls(card) if skipped else calls_per_round(card))
    i = len(h["rounds"]) - 1
    if "best" not in h:
        h["best"] = i
    else:
        best = h["rounds"][h["best"]]
        worse = (critic or {}).get("vs_previous") == "worse"
        if score > best["score"] or (score == best["score"] and not worse):
            h["best"] = i

    if passed:
        h["result"], out = "pass", output
        h.pop("feedback", None)
    else:
        budget = job.get("calls", 0) + calls_per_round(card) + later_calls(job, registry) <= job.get("max_calls", 8)
        if len(h["rounds"]) < card.get("max_rounds", 1) and budget:
            return "retry"
        h["result"], out = "kept_best", h["rounds"][h["best"]]["output"]
        if not budget and len(h["rounds"]) < card.get("max_rounds", 1):
            h["budget_hit"] = True
    job["data"].update({k: out[k] for k in card.get("writes", [])})
    if h["result"] == "kept_best":
        _wait(job, h, "kept_best")
        return "kept_best"
    if card.get("gate") or out.get("needs_yes"):
        _wait(job, h, "gate" if card.get("gate") else "needs_yes")
        return "wait"
    status = _advance(job)
    if agent == "send":
        status = _skip_unmeasured(job, registry)
    return "done" if status == "done" else "pass"


def later_calls(job, registry):
    """First-pass calls still needed by the steps after the current one (they must stay affordable)."""
    return sum(calls_per_round(registry[a]) for a in job["steps"][job["step"] + 1:])


def editable(card):
    """Keys an approval may change: the card's writes, its extra `edits` (release -> post) and hook_index."""
    writes = [] if card.get("checks") == "align" else card.get("writes", [])     # measured: no word editing
    return set(writes) | set(card.get("edits", [])) | {"hook_index"}


# a word in a failed check -> the key whose writer most likely caused it
CAUSES = (("caption", "post_captions"), ("hashtag", "hashtags"), ("keyword", "keyword"), ("dm spec", "dm_message"),
          ("cover", "cover"), ("media", "storyboard"), ("video", "storyboard"))


def _refuse_failed_checks(job, registry, agent, h):
    """A kept-best media or code step whose checks failed has nothing usable: a yes cannot repair it."""
    card = registry[agent]
    checks = h["rounds"][h["best"]]["checks"] if h.get("waiting_reason") == "kept_best" else {"ok": True}
    if checks["ok"] or card.get("model") not in ("human", "code"):
        return
    why = "; ".join(map(str, checks.get("failures") or [])) or "checks failed"
    if card.get("model") == "human":
        fix = f"Use `reject {job['id']} {agent}` with notes and send the original file."
    else:
        back = [s for s in reversed(job["steps"][:job["step"]]) if registry[s].get("model") != "code"
                and set(registry[s].get("writes", [])) & {k.lstrip("?") for k in card.get("reads", [])}]
        named = {key for word, key in CAUSES if word in why.lower()}
        back.sort(key=lambda s: not named & set(registry[s].get("writes", [])))      # stable: else nearest first
        again = f"`reject {job['id']} {agent}` with notes runs {agent} again"
        fix = (f"Go back with `reject {job['id']} {agent} --to {back[0]}`"
               + "".join(f" (or `--to {s}`)" for s in back[1:]) + f" and notes; a plain {again}." if back else
               f"A plain {again}. If its input is wrong, no step of this job can change it: cancel it and start a "
               "new job with a new file.")
    raise JobError(f"{agent} failed its checks and cannot be approved: {why}. {fix}")


def ensure_waiting(job, agent):
    """Raise unless this agent waits for the owner's yes now. -> its history."""
    _refuse(job, STOPPED)
    h = job["history"].get(agent, {})
    if current_agent(job) != agent or not h.get("awaiting_approval"):
        raise JobError(f"'{agent}' is not waiting for approval")
    return h


def approve(job, registry, agent, by, yes_text, edits=None, now=None):
    h = ensure_waiting(job, agent)
    if by not in APPROVERS:
        raise JobError(f"--by must be one of {APPROVERS}")
    if not (yes_text or "").strip():
        raise JobError("--yes-text must hold the owner's exact words")
    _refuse_failed_checks(job, registry, agent, h)
    if edits:
        bad = sorted(set(edits) - editable(registry[agent]))
        if bad:
            hint = (" A wrong word: reject back to voice or record."
                    if registry[agent].get("checks") == "align" else "")
            raise JobError(f"{agent} approval cannot change {bad}; allowed: {sorted(editable(registry[agent]))}.{hint}")
        job["data"].update(edits)
    h.update(awaiting_approval=False, approved=True, approved_by=by, approved_at=_iso(_now(now)),
             yes_text=yes_text.strip())
    h.pop("waiting_reason", None)
    h.pop("feedback", None)
    return _advance(job)


def _refuse_sent(job, target):
    """No rewind to `target` once something may be posted. Only a "failed" send is known to have posted nothing:
    any other ledger entry would be sent a second time."""
    live = [s.get("target") for s in job["data"].get("sent", []) if s.get("status") != "failed"]
    if live and "send" in job["steps"] and job["steps"].index(target) <= job["steps"].index("send"):
        raise JobError(f"cannot go back to '{target}': already sent, handed off or queued for {live}. "
                       "Start a new job with --from-job instead")


def reject(job, registry, agent, notes, to=None, count=True):
    """Plain reject: the current agent runs again with the notes. With to=<agent>: rewind to that earlier agent;
    it and every later agent lose their rounds (kept under 'rejected') and their writes.
    count=False: the rewind is not the owner finding fault, so `rejects` and `overruled` stay as they were, and
    the dropped rounds are marked "switched" (no chance to overrule the critic).
    A dropped `result` is kept in `past_runs` / `past_kept`: the work was done, the health numbers count it."""
    _refuse(job)
    cur = current_agent(job)
    target = to or agent
    if to is None and agent != cur:
        raise JobError(f"job is on '{cur}', not '{agent}': use --to {agent} to go back to it")
    if target not in job["steps"] or (cur is not None and job["steps"].index(target) > job["step"]):
        raise JobError(f"cannot rewind to '{target}': it is not at or before the current step")
    idx = job["steps"].index(target)
    if target in job.get("not_needed", {}):
        raise JobError(f"cannot rewind to '{target}': it was marked not needed ({job['not_needed'][target]})")
    _refuse_sent(job, target)
    end = job["step"] if cur is not None else len(job["steps"]) - 1
    job["max_calls"] = job.get("max_calls", 8) + sum(calls_per_round(registry[a]) for a in job["steps"][idx:end + 1]
                                                    if job["history"].get(a, {}).get("rounds"))
    for name in job["steps"][idx:]:
        h = job["history"].get(name)
        if not h:
            continue
        last = h["rounds"][h["best"]] if h.get("rounds") and "best" in h else None
        if not count:
            for r in h.get("rounds", []):
                r["switched"] = True
        kept = {"rejected": h.get("rejected", []) + h.get("rounds", []),
                "rejects": h.get("rejects", 0) + (1 if count and name == target else 0),
                "overruled": h.get("overruled", 0) + (1 if count and name == target and last and last["passed"]
                                                      and last.get("critic") is not None else 0)}
        kept["past_runs"] = h.get("past_runs", 0) + ("result" in h)
        kept["past_kept"] = h.get("past_kept", 0) + (h.get("result") == "kept_best")
        job["history"][name] = {"rounds": [], **kept}
        _drop_writes(job, registry, name)
    job["history"].setdefault(target, {"rounds": []})["feedback"] = notes
    job["step"] = idx
    job["status"] = "running"
    job["rewinds"] = job.get("rewinds", 0) + 1       # voids every check made before this reject


def ensure_can_switch(job):
    """Raise unless the edit style of this job may still change."""
    _refuse(job)
    if "storyboard" not in job["steps"]:
        raise JobError("this workflow makes no video")
    if job["step"] >= job["steps"].index("storyboard"):
        _refuse_sent(job, "storyboard")


def switch_preset(job, registry, name, camera=None):
    """Change the edit style (= preset) of this one job. From the stills on it rewinds like an owner reject back to
    `storyboard` (not counted as one in the health numbers): script, voice and words stay. The caller checks
    first that the preset is usable."""
    ensure_can_switch(job)
    old, old_camera = job["data"].get("preset"), job["data"].get("camera")
    camera = camera or old_camera
    if (name, camera) == (old, old_camera):
        raise JobError(f"job {job['id']} already uses style '{name}' ({camera}): nothing changed")
    if job["step"] >= job["steps"].index("storyboard"):
        notes = (f"camera switched from {old_camera} to {camera}: plan new stills for the new camera"
                 if name == old else f"edit style switched from {old} to {name}: plan new stills in the new style")
        reject(job, registry, "storyboard", notes, to="storyboard", count=False)
    job["data"].update(preset=name, style_why="asked")
    if camera:
        job["data"]["camera"] = camera


def set_data(job, registry, updates):
    """Owner/dashboard keys (scriptId, postId, briefId...) set from outside a round (E13). Keys any step of
    the job writes or edits (done or still to come), run keys and the seed are refused. `account` can be set until
    the release message names it (also when the seed had none)."""
    _refuse(job, STOPPED)
    if "account" in updates and job["data"].get("release"):
        if "account" in job.get("seed", []) and job["data"].get("account"):     # a seed never changes in its job
            raise JobError(f"cannot set account: this job was made for the one the release message named. `cancel {job['id']}`, "
                           f"then `new {job['workflow']} --from-job {job['id']} --seed account=<the right one>`")
        raise JobError(f"cannot set account: the release message named it. `reject {job['id']} release --to release "
                       "--notes \"<why>\"` first, set it, then ask again with a new message")
    owned = set(RUN_KEYS) - set(OWNER_IDS)
    for name in job["steps"]:
        owned |= set(registry[name].get("writes", [])) | set(registry[name].get("edits", []))
    seeded = {k for k in job.get("seed", []) if k != "account" or job["data"].get(k)}
    bad = sorted(k for k in updates if k in owned or k in seeded)
    if bad:
        raise JobError(f"cannot set {bad}: they belong to pipeline steps or the seed")
    job["data"].update(updates)


def fail(job, reason):
    _refuse(job)
    job["status"], job["reason"] = "failed", reason


def cancel(job, reason="cancelled by the owner"):
    _refuse(job)
    job["status"], job["reason"] = "cancelled", reason


def where_line(job, registry, now=None):
    try:
        act = next_action(job, registry, now)
    except JobError as e:
        act = {"status": f"stopped: {e}"}
    n = len(job["steps"])
    pos = f"step {min(job['step'] + 1, n)}/{n}"
    if act["status"] == "run":
        what = f"running {act['agent']} (round {act['round']})"
    elif act["status"] == "waiting":
        what = {"approval": f"waiting for your yes on {act['agent']}",
                "human": f"waiting for you: {act['agent']}",
                "data": f"{act['agent']} waits for '{act.get('key')}'"}[act["for"]]
    elif act["status"] == "sleeping":
        what = f"{act['agent']} sleeps until {act['until']}"
    else:
        what = act["status"]
    if job.get("not_needed") and _reel_skipped(job):    # an undone skip: no longer true
        what += f"; {', '.join(job['not_needed'])} not needed: {next(iter(job['not_needed'].values()))}"
    if hub_status(job) == "skipped":
        what += "; YouTube copy declined"
    return f"{job['id']} ({job['workflow']}): {pos}, {what}"
