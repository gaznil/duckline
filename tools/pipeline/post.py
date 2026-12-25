"""Package (code) -> release message (the ONE yes) -> send ledger (idempotent, crash-safe).
Makers never post. Only the send step does, after the release gate holds approved_by/at/yes_text.
YouTube has ONE owner, the Posting Hub (E5): with `youtube_plan` set, the post gets a `youtube.hub` target whose
send = add the fresh item to the plan + write the hub piece (source "pipeline"). The pipeline never uploads:
the YouTube step (pipeline/youtube.md) does, through yt_upload.
The ledger is the double-post guard: `posted` is final, a handed-off target is never sent again, and a target
left `sending` is only sent again by a caller who looked on the platform and found nothing. On an automatic route
(AUTO_ROUTES) that look is not enough: the send must be CUT_OFF_WAIT old and the owner must say yes again.
The yes belongs to exactly the post the release message showed (`stamp`): anything else needs a new message."""
import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from tools.pipeline.config import AUTO_ROUTES, parse_tz, postiz_channel, route_for
from tools.pipeline.job import HUB, STOPPED, hub_status, parse_dt
from tools.pipeline.yt_slot import fresh_slot

CUT_OFF_WAIT = timedelta(minutes=15)          # an automatic send younger than this may still be running
LAST_CALL = timedelta(minutes=2)               # an automatic send asks the platform at least this long before that ends
DONE = ("posted", "handed_off")
CLOSED = DONE + ("skipped",)                  # nothing more to do: `skipped` = the owner declined a second post
STATUSES = CLOSED + ("queued", "failed", "sending")
DM = "dm.automation"
EARLIER = {"posted": "Already posted", "handed_off": "Already handed off", "queued": "Already queued",
           "sending": "Possibly posted (send not confirmed)"}       # strongest first
SKIP_TELL = {HUB: "YouTube will not get this reel from this job",
             DM: "The comment DM will not be set up from this job"}     # what the owner must hear about a skip
DELETE_THERE = "YouTube Studio, Content, the video, Delete forever."
HUB_UPLOADED = f"The video is already on YouTube (id {{id}}, private until its time). Delete it there: {DELETE_THERE}"
HUB_CHECK = f"If the video is already on YouTube (the list of uploads cannot be read), delete it there: {DELETE_THERE}"
HUB_STUCK = ("The YouTube plan {plan} could not be changed ({why}). Take the item of job {job} out of that file before the next "
             f"upload. If the video is already on YouTube, delete it there: {DELETE_THERE}")


def _ai_parts(data):
    parts = []
    if (data.get("media") or {}).get("ai"):
        parts.append("voice")
    if (data.get("cover") or {}).get("ai_photo"):
        parts.append("cover photo")
    if (data.get("storyboard") or {}).get("ai_images"):
        parts.append("images")
    return parts


def build_post(data, cfg, workflow=None):
    """workflow 'demo' always gets ONE manual instagram.reel target: no Hub item, no DM, whatever the config (F2)."""
    demo = workflow == "demo"
    i = int(data.get("hook_index", 0))
    count = min(len(data["hooks"]), len(data["post_captions"]))
    if not 0 <= i < count:                  # a negative one would silently post the last hook
        raise ValueError(f"hook_index {i} does not exist: pick 0 to {count - 1}")
    hook = data["hooks"][i]["text"]
    tags = list(data.get("hashtags", []))
    caption = data["post_captions"][i].rstrip() + ("\n\n" + " ".join(tags) if tags else "")
    kw = data.get("keyword")
    dm = ({"keyword": kw, "message": data.get("dm_message"), "link": data.get("dm_link")}
          if kw and cfg.get("dm_route") and data.get("dm_message") and not demo else None)
    targets = ([{"target": "instagram.reel", "route": "manual"}] if demo else
               [{"target": t, "route": route_for(cfg, t)} for t in cfg["targets"]])
    if cfg.get("youtube_plan") and not demo:
        targets.append({"target": HUB, "route": "hub"})
    if dm:
        targets.append({"target": DM, "route": cfg["dm_route"]})
    ai = _ai_parts(data)
    return {"caption": caption, "hashtags": tags, "keyword": kw, "dm": dm, "hook": hook,
            "video": data.get("video"), "cover": (data.get("cover") or {}).get("png"), "targets": targets,
            "ai_disclosure": {"needed": bool(ai), "parts": ai}}


MISSING = "missing"
CHANGED = {"account": "the account", "caption": "the caption", "hashtags": "the hashtags", "targets": "where it goes",
           "dm": "the comment DM", "keyword": "the keyword", "hook": "the title", "video": "the video's name",
           "cover": "the cover's name", "ai_disclosure": "the AI label", "video_file": "the video file",
           "cover_file": "the cover file"}                          # part of a stamp -> what the owner calls it


def _sha(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def _file_sha(path, bases):
    """The fingerprint of a post's file, read in chunks. No file or a link: None (its name is in the post)."""
    if not path or str(path).startswith("https://"):
        return None
    path = Path(absolute(path, bases))
    if not path.is_file():
        return MISSING
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def stamp(job, bases=(), files=None):
    """The fingerprint of everything one yes covers: each part of the post, the account and the bytes of the video
    and the cover. In parts, so a mismatch can say what changed. files = take the file parts from this stamp."""
    post = job["data"]["post"]
    parts = {k: _sha(v) for k, v in post.items()}
    parts["account"] = _sha(job["data"].get("account"))
    for k in ("video", "cover"):
        parts[f"{k}_file"] = files.get(f"{k}_file") if files else _file_sha(post.get(k), bases)
    return parts


def changes(now, approved, files=True):
    """What is different between two stamps, in the owner's words. files=False leaves the bytes out (the DM needs no
    file)."""
    return [CHANGED.get(k, f"`{k}`") + (" is missing" if now.get(k) == MISSING else "")
            for k in sorted(set(now) | set(approved)) if now.get(k) != approved.get(k)
            and (files or not k.endswith("_file"))]


def _ask_again(job):
    return (f"`reject {job['id']} release --to release --notes \"<what changed>\"`, then `release {job['id']}`, look at "
            "the new message and ask again")


def require_unchanged(job, bases=()):
    """Before the yes is stored: the post must still be the one the release message showed. -> that stamp."""
    shown = (job["data"].get("release") or {}).get("stamp")
    diff = changes(stamp(job, bases), shown) if shown else ["it has no stamp"]
    if diff:
        raise ValueError(f"changed since the release message: {', '.join(diff)}. Do {_ask_again(job)}")
    return shown


def hub_item(job):
    """The fresh-video item the Posting Hub uploads (yt-slot --add takes this shape, see yt_slot.item_errors).
    sha256 = the approved video: yt_upload refuses any other file."""
    d, post = job["data"], job["data"]["post"]
    approved = ((job.get("history") or {}).get("release") or {}).get("stamp") or {}
    return {"file": post["video"], "title": post["hook"][:100], "description": post["caption"],
            "tags": [t.lstrip("#") for t in post["hashtags"]], "source": "pipeline", "job": job["id"],
            "is_ai_generated": post["ai_disclosure"]["needed"],
            **({"sha256": approved["video_file"]} if approved.get("video_file") else {})}


def load_plan(path):
    p = Path(path) if path else None
    if not (p and p.exists()):
        return []
    try:
        plan = json.loads(p.read_text(encoding="utf-8-sig"))
    except ValueError as e:
        raise ValueError(f"{p} is not valid JSON: {e}") from None
    if not isinstance(plan, list):
        raise ValueError(f"{p} must hold a JSON list of videos")
    for n, item in enumerate(plan, 1):
        if not isinstance(item, dict):
            raise ValueError(f"{p}: item {n} must be a JSON object, got {item!r}")
    return plan


def absolute(path, bases=()):
    """A file named by a job as an absolute path: a relative one is looked for under each base (the job folder,
    then the project), never just under the folder the command happens to run in."""
    if not path or str(path).startswith("https://") or Path(path).is_absolute():
        return path
    found = next((Path(b) / path for b in bases if (Path(b) / path).exists()), None)
    return str((found or Path(bases[0] if bases else ".") / path).resolve())


def _uri(path, bases):
    if not path:
        return "(none)"
    return path if str(path).startswith("https://") else Path(absolute(path, bases)).resolve().as_uri()


def own_sends(job):
    """What this job may have sent: every ledger entry that is not `failed` (or `skipped`: never sent)."""
    return [{**{k: s.get(k) for k in ("target", "status", "id", "at")}, "job": job["id"]}
            for s in job["data"].get("sent") or [] if s.get("status") not in ("failed", "skipped")]


def carried(data):
    """(the usable entries of `already_sent`, how many others there are): a hand-damaged one stops nothing."""
    raw = data.get("already_sent") or []
    raw = raw if isinstance(raw, list) else [raw]
    good = [e for e in raw if isinstance(e, dict) and e.get("target") and e.get("status") in EARLIER]
    return good, len(raw) - len(good)


def _links(job):
    """The job ids this one is tied to: the job it was copied from and the jobs whose sends it carries."""
    data = job.get("data") or {}
    ids = [data.get("from_job")] + [e.get("job") for e in carried(data)[0]]
    return {i for i in ids if i}


def family_sends(job, others):
    """(sends, missing, damaged): what the rest of this reel's family may have sent, the family's job ids that are not
    among `others` (all readable jobs) and those whose `already_sent` holds entries nobody can use. Family = `from_job` links in both directions: sources, copies, their
    copies. For a job that is gone, what a member carried of it in `already_sent` still counts.
    Two copies marking `sending` in the same instant is not covered: each job has its own lock."""
    jobs = {j.get("id"): j for j in others}
    jobs[job["id"]] = job
    near = {}
    for jid, j in jobs.items():
        for other in _links(j):
            near.setdefault(jid, set()).add(other)
            near.setdefault(other, set()).add(jid)
    family, todo = {job["id"]}, [job["id"]]
    while todo:
        new = near.get(todo.pop(), set()) - family
        family |= new
        todo += new
    present = sorted(family & set(jobs))
    sends = []
    for jid in present:
        sends += [e for e in carried(jobs[jid]["data"])[0] if e.get("job") not in jobs and e not in sends]
    for jid in present:
        if jid != job["id"]:
            sends += own_sends(jobs[jid])
    return sends, sorted(family - set(jobs)), [jid for jid in present if carried(jobs[jid]["data"])[1]]


def _earlier_lines(data):
    """One line per target another copy of the reel may already have sent: posting again can be meant, but the
    owner has to know it."""
    order = list(EARLIER)
    best = {}
    for e in carried(data)[0]:
        rank = (-order.index(e["status"]), e.get("at") or "")       # the strongest status, then the latest
        if e["target"] not in best or rank > best[e["target"]][0]:
            best[e["target"]] = (rank, e)
    return [f"{EARLIER[e['status']]} in another job: {target} ({(e.get('at') or 'date unknown')[:10]})"
            for target, (_, e) in best.items()]


def cover_by_hand(post):
    """An automatic route cannot upload a cover file: the owner sets it in the app. Composio takes a public https URL,
    Postiz takes no cover at all (only a moment of the video)."""
    cover = post.get("cover")
    route = next((t["route"] for t in post.get("targets") or [] if t["target"] == "instagram.reel"), None)
    return bool(cover) and route in AUTO_ROUTES and not (
        route == "composio" and str(cover).startswith("https://"))


COVER_STEPS = "in the app: open the reel, three dots, Edit, Cover (menu names can differ)"


def release_message(job, cfg, now=None, probe=True, bases=()):
    """One message, one question: everything the owner needs to say yes once for every platform.
    probe = the preset's `probe` (checks.job_preset(root, cfg, job).get("probe", True)): false adds the "boxes not
    measured" note (F6). bases = where a relative file name is looked for (see `absolute`)."""
    now = now or datetime.now(timezone.utc)
    d, post = job["data"], job["data"]["post"]
    tz = parse_tz(cfg["timezone"])
    where = []
    for t in post["targets"]:
        if t["target"] == HUB:
            plan = load_plan(cfg.get("youtube_plan"))
            slot = fresh_slot(now, plan, tz, cfg["youtube_slot"]["cutoff"], cfg["youtube_slot"]["time"])
            where.append(f"YouTube via the Posting Hub at {slot:%a %d %b %H:%M} ({cfg['timezone']}; yes after "
                         f"{cfg['youtube_slot']['cutoff']} moves it a day; moves if Instagram is posted after it)")
        elif t["target"] == DM:
            where.append(f"comment-to-DM on '{post['keyword']}' via {t['route']} (follow gate on)")
        else:
            where.append(f"{t['target']} now ({t['route']})")
    ai = post["ai_disclosure"]
    dm = post.get("dm") or {}
    lines = [f"Ready to post: {d.get('topic', job['id'])}",
             f"Account: {d.get('account') or 'not set'}",
             *([f"Video: {_uri(post['video'], bases)}"] if post.get("video") else []),
             *([f"Cover: {_uri(post['cover'], bases)}" + (
                 " (this route cannot upload it: Instagram shows a frame of the video until you set the cover "
                 f"{COVER_STEPS})" if cover_by_hand(post) else "")] if post.get("cover") else []),
             "Caption:", post["caption"],
             f"DM keyword: {post['keyword'] or 'none (reach post)'}",
             *([f"DM message: {dm['message']}"] if dm else []),
             *([f"DM link: {dm['link']}"] if dm.get("link") else []),
             "Goes to: " + "; ".join(where),
             "AI label: " + (f"on ({', '.join(ai['parts'])} made with AI)" if ai["needed"] else "off"),
             *([] if probe else
               ["Note: caption/card boxes not measured (preset has probe: false); pace was checked"]),
             *_earlier_lines(d),
             "Post it everywhere listed? (yes / tell me what to change)"]
    return "\n".join(lines)


POST_KEYS = ("caption", "hashtags", "keyword", "dm", "hook", "video", "cover", "targets", "ai_disclosure")


def post_errors(post):
    """What an edited `post` lacks of what build_post makes (the send steps read these keys)."""
    if not isinstance(post, dict):
        return ["`post` must be a JSON object"]
    errs = [f"edited post is missing '{k}'" for k in POST_KEYS if k not in post]
    ai, targets = post.get("ai_disclosure"), post.get("targets")
    if "ai_disclosure" in post and not (isinstance(ai, dict) and isinstance(ai.get("needed"), bool) and "parts" in ai):
        errs.append("edited post: 'ai_disclosure' must hold 'needed' and 'parts'")
    if "targets" in post and not (isinstance(targets, list)
                                  and all(isinstance(t, dict) and t.get("target") and t.get("route") for t in targets)):
        errs.append("edited post: every item of 'targets' needs 'target' and 'route'")
    return errs


def absolute_files(post, bases):
    """The post with its video and cover as absolute paths."""
    return {**post, **{k: absolute(post.get(k), bases) for k in ("video", "cover")}}


def release_edit_errors(edits, post, bases=()):
    """With the release yes only the text of the post (caption, hashtags) may change, and a target may be left out.
    Everything else was not in the message, or (hook_index...) would not be in what gets sent."""
    other = sorted(set(edits or {}) - {"post"})
    if other:
        return [f"release approval cannot change {other}: change the text in `post` itself (--edits '{{\"post\": "
                "...}'), or reject to an earlier step"]
    if not edits:
        return []
    errs = post_errors(edits["post"])
    if errs:
        return errs
    new, old = absolute_files(edits["post"], bases), absolute_files(post, bases)
    bad = [k for k in sorted(set(new) | set(old)) if k not in ("caption", "hashtags", "targets")
           and (k not in new or k not in old or new[k] != old[k])]
    left = iter(old["targets"])
    if not all(t in left for t in new["targets"]):          # the same ones in the same order, some may be gone
        bad.append("targets (one can be left out, never added or changed)")
    return [f"release approval cannot change {', '.join(bad)}: the owner's yes was not for that. Only the caption and "
            "hashtags can change here; for more, reject to an earlier step"] if bad else []


def account_error(post, data):
    """A post this session publishes itself must name its account: the owner sees it in the release message."""
    if data.get("account") or not any(t["route"] in AUTO_ROUTES for t in post["targets"]):
        return None
    return ("this post goes out by itself and the job has no account: ask the owner which one, then "
            "`set {job} account=<account id>` and run package again")


def _targets(job):
    post = job["data"].get("post")
    if not post:
        raise ValueError(f"job {job.get('id')} has no post yet: nothing to send or record")
    return post["targets"]


def _require_release(job):
    """Nothing goes out without the owner's stored yes for this job."""
    h = job["history"].get("release", {})
    if not all(h.get(k) for k in ("approved", "approved_by", "approved_at", "yes_text")):
        raise ValueError("release is not approved yet: nothing may be sent")
    if not h.get("stamp"):
        raise ValueError(f"the stored yes does not say for which post it was, so it does not count. Do {_ask_again(job)}")


def _mismatch(job, target, now):
    """None, or why the stored yes does not cover this target any more, with the way out that is still open.
    now = stamp(job) as it is."""
    diff = changes(now, job["history"]["release"]["stamp"], files=target != DM)
    if not diff:
        return None
    ledger = {s["target"]: s for s in job["data"].get("sent", [])}
    sent = {name: s["status"] for name, s in ledger.items()}
    head = f"'{target}' is not sent: changed since the owner's yes: {', '.join(diff)}. "
    if all(status == "failed" for status in sent.values()):
        return f"{head}Do {_ask_again(job)}"
    if target in (HUB, DM) and sent.get(target, "failed") in ("failed", "skipped"):
        return (f"{head}The reel may be out, so the job cannot go back. Tell the owner, and after their OK leave it out: "
                f"`sent {job['id']} --target {target} --status skipped`")
    if target in (HUB, DM) and sent.get("instagram.reel") == "posted":
        return (f"{head}The reel is out, so the job cannot go back. Look this one up. There: record it. Not there: tell the "
                f"owner, then `sent {job['id']} --target {target} --status failed --attempt {_attempt(ledger[target])}` and "
                f"`sent {job['id']} --target {target} --status skipped`")
    return (f"{head}Something may be out already, so the job cannot go back. Ask the owner, then `cancel {job['id']}` and "
            f"`new <workflow> --from-job {job['id']}`")


def _refuse_stopped(job):
    if job.get("status") in STOPPED:
        raise ValueError(f"job {job.get('id')} is {job['status']}: nothing may be sent")


def _ig_id(job):
    ig = next((s for s in job["data"].get("sent", []) if s["target"] == "instagram.reel"), {})
    return ig.get("id") if ig.get("status") == "posted" else None


def _after(at, when):
    try:
        return parse_dt(at) > when
    except (TypeError, ValueError):
        return True                                         # a time nobody can read is not proof the owner knew


def unknown_sends(job, target, family, entry=None):
    """The sends of this target elsewhere in the family (`family_sends`) that the owner did not know about: made
    after this job's release yes, or not named by the release message (`already_sent` as `release` wrote it), and
    not named in a later yes (`again`, on the ledger entry)."""
    yes = parse_dt(job["history"]["release"]["approved_at"])
    named = {(e.get("job"), e["target"]) for e in carried(job["data"])[0]}
    seen = [tuple(x) for x in ((entry or {}).get("again") or {}).get("seen", [])]
    return [e for e in family if e["target"] == target
            and (_after(e.get("at"), yes) or (e.get("job"), target) not in named)
            and (e.get("job"), e.get("at")) not in seen]


def _ask_first(target, unknown):
    sends = "; ".join(f"job {e.get('job')}: {e['status'].replace('_', ' ')} at {e.get('at') or 'an unknown time'}"
                      + (f" (id {e['id']})" if e.get("id") else "") for e in unknown)
    if any(e["status"] == "sending" for e in unknown):
        head = f"'{target}' is being sent now by another copy of this reel"
        ask = f"Another copy of this reel is being sent to {target} now"
    else:
        head = f"'{target}' was already {unknown[-1]['status'].replace('_', ' ')} by another copy of this reel"
        ask = f"Another copy of this reel went to {target}"
    return (f"{head}, and the release message did not name that send ({sends}). Ask the owner: \"{ask}; the release "
            "message did not name that send. Post it there again?\" Yes: repeat with --again-yes-text \"<their exact "
            f"words>\". No: `sent --target {target} --status skipped`")


def _auto(job, target):
    return target not in (HUB, DM) and any(t["target"] == target and t["route"] in AUTO_ROUTES for t in _targets(job))


ON_ITS_WAY = {
    "postiz": "The {name} was handed to Postiz when you stopped it, so it can still go out. Open the calendar in Postiz: "
              "if the post is there and not published yet, delete it. Then look on Instagram: if it is there and you do "
              "not want it, delete it in the app",
    "composio": "The {name} was being posted when you stopped it, so it may be out. Look on Instagram now and again in "
                "15 minutes: if it is there and you do not want it, delete it in the app"}


def still_on_its_way(job):
    """What the owner has to do after a no while an automatic send has no known end (`sending`). None = nothing."""
    routes = {t["target"]: t["route"] for t in (job["data"].get("post") or {}).get("targets") or []}
    return "\n".join(ON_ITS_WAY[routes[s["target"]]].format(name=s["target"].replace(".", " "))
                     for s in job["data"].get("sent") or []
                     if s.get("status") == "sending" and routes.get(s.get("target")) in ON_ITS_WAY) or None


def _wait_until(entry, now):
    """When a cut-off send may be looked at again. None = no readable past time: nothing to wait for."""
    try:
        at = parse_dt(entry["at"])
    except (KeyError, TypeError, ValueError):
        return None
    return at + CUT_OFF_WAIT if at <= now else None


def _resend_question(job, target, unknown):
    name = target.split(".")[0].title()
    other = (" Another copy of this reel also went there, and the release message did not name that."
             if unknown else "")
    return (f"Posting '{job['data'].get('topic', job['id'])}' was cut off and I cannot see it on {name}.{other} "
            "Post it now?")


def send_plan(job, family=(), now=None, bases=(), cfg=None):
    """{"todo": targets to send now, "verify": targets left 'sending' by a crash: look the post up on the
    platform first (posted -> `sent --status posted --id`), never send them blind again (E11); each carries the
    `attempt` to give back to mark_sent when it is not there,
    "waiting": the Hub item and the DM until the IG reel is posted WITH its media id (F3): the hub piece is then
    `ig-<id>`, the same id sos-inbox would import, so the dashboard never holds the reel twice; the DM item gets
    `media_id`,
    "ask" (only when there is one): targets another copy of this reel sent without the owner knowing (`family` =
    family_sends, see unknown_sends): the owner is asked before anything goes there,
    "changed" (only when there is one): targets the yes no longer covers, `why` = what changed and the way out}.
    A change while nothing is out yet raises instead: the job goes back to the release message.
    Platform items in `todo` carry `dashboard_status` for the posts doc: `posting` on an automatic route (this
    session publishes it at once), `handed_off` on any other. Never `approved`: a publisher run takes `approved`
    docs and would send the reel a second time (F3). `verify` items carry none and say
    `"dashboard": "do not write"`: nothing may be written for them before they are looked up. An automatic one also
    carries `ask_owner` (the question to ask when it is not found) and `not_before` (when to ask it).
    With cfg, items on the postiz route carry `channel`, the one of the job's account; to send one without a channel
    raises, so the owner hears it before anything is marked `sending`."""
    targets = _targets(job)
    _require_release(job)
    _refuse_stopped(job)
    ledger = {s["target"]: s for s in job["data"].get("sent", [])}
    state = {k: s["status"] for k, s in ledger.items()}
    ai = job["data"]["post"]["ai_disclosure"]["needed"]
    names = [t["target"] for t in targets]
    ig_id = _ig_id(job)
    is_now = stamp(job, bases)
    old = {name: _mismatch(job, name, is_now) for name in names if state.get(name) not in CLOSED}
    if any(old.values()) and all(status == "failed" for status in state.values()):
        raise ValueError(next(why for why in old.values() if why))
    plan = {"todo": [], "verify": [], "waiting": []}
    for t in targets:
        if state.get(t["target"]) in CLOSED:
            continue
        item = {**t, "is_ai_generated": ai}
        verify = state.get(t["target"]) == "sending"
        if verify:
            item["attempt"] = _attempt(ledger[t["target"]])
            item["dashboard"] = "do not write"
            if _auto(job, t["target"]):
                item["ask_owner"] = _resend_question(job, t["target"], unknown_sends(
                    job, t["target"], family, ledger[t["target"]]))
                until = _wait_until(ledger[t["target"]], now or datetime.now(timezone.utc))
                if until:
                    item["not_before"] = until.isoformat(timespec="seconds")
        if t["target"] in (HUB, DM) and "instagram.reel" in names and not ig_id:
            plan["waiting"].append({**item, "until": "instagram.reel posted with its media id"})
            continue
        if old[t["target"]] and not verify:                 # a cut-off send is still looked up
            plan.setdefault("changed", []).append({**item, "why": old[t["target"]]})
            continue
        if cfg and t["route"] == "postiz":
            account = job["data"].get("account")
            item["channel"] = cfg["postiz_channels"].get(account) if verify else postiz_channel(cfg, account)
        unknown = [] if verify else unknown_sends(job, t["target"], family, ledger.get(t["target"]))
        if unknown:
            plan.setdefault("ask", []).append({**item, "earlier": unknown})
            continue
        if t["target"] == HUB:
            item["item"] = hub_item(job)
            item["piece"] = f"ig-{ig_id}" if ig_id else None
        elif t["target"] == DM:
            item["media_id"] = ig_id
        elif not verify:
            item["dashboard_status"] = "posting" if t["route"] in AUTO_ROUTES else "handed_off"
        plan["verify" if verify else "todo"].append(item)
    return plan


def require_approved(job, target, bases=()):
    """Before anything of the reel leaves this computer: the owner's yes is there and still covers exactly this post."""
    _require_release(job)
    why = _mismatch(job, target, stamp(job, bases))
    if why:
        raise ValueError(why)


def require_sending(job, target, route, bases=(), now=None):
    """For a tool that publishes by itself: raises unless the owner said yes to exactly this post and its ledger says
    this target is being sent on this route right now. -> the attempt. A send that is almost CUT_OFF_WAIT old is
    refused too: from then on another session may ask the owner and send it again."""
    route_now = next((t["route"] for t in _targets(job) if t["target"] == target), None)
    if route_now != route:
        raise ValueError(f"'{target}' of job {job.get('id')} goes out by {route_now or 'no route'}, not by {route}")
    _require_release(job)
    _refuse_stopped(job)
    entry = next((s for s in job["data"].get("sent", []) if s["target"] == target), {})
    if entry.get("status") != "sending":
        raise ValueError(f"'{target}' is {entry.get('status') or 'not sent yet'}, not `sending`: run send-plan, then "
                         f"`sent {job['id']} --target {target} --status sending` right before this")
    now = now or datetime.now(timezone.utc)
    until = _wait_until(entry, now)
    if not until or now > until - LAST_CALL:
        raise ValueError(f"'{target}' was marked sending too long ago ({entry.get('at')}): nothing was posted by this "
                         "call. Run send-plan and do what it says")
    why = _mismatch(job, target, stamp(job, bases))
    if why:
        raise ValueError(why)
    return _attempt(entry)


def hub_no(job):
    """Why this job's video may not go to YouTube any more (the owner's no), or None."""
    left = "An item of it that is still there has to be taken out of the plan"
    if job.get("status") == "cancelled":
        return f"job {job['id']} is cancelled: its video does not go to YouTube. {left}"
    if hub_status(job) == "skipped":
        return (f"the owner said no to the YouTube copy of job {job['id']}. {left}. Wanted after all: `sent {job['id']} "
                f"--target {HUB} --status sending --again-yes-text \"<their exact words>\"` first")
    return None


def hub_open(job, family=(), bases=()):
    """May this job's fresh item go into the YouTube plan? Raises unless the post has a Hub target, the owner said
    yes to exactly this post (and no `hub_no` since) and the reel is posted with its media id. False when the ledger
    already has it done."""
    if hub_no(job):
        raise ValueError(hub_no(job))
    if HUB not in [t["target"] for t in _targets(job)]:
        raise ValueError(f"job {job.get('id')} has no {HUB} target: its video is not for the YouTube plan")
    if not job["data"]["post"].get("video"):
        raise ValueError(f"job {job.get('id')} has no video: nothing to put in the YouTube plan")
    plan = send_plan(job, family, bases=bases)
    why = next((t["why"] for t in plan.get("changed", []) if t["target"] == HUB), None)
    if not why and any(t["target"] == HUB for t in plan["verify"]):
        why = _mismatch(job, HUB, stamp(job, bases))
    if why:
        raise ValueError(why)
    for t in plan.get("ask", []):
        if t["target"] == HUB:
            raise ValueError(_ask_first(HUB, t["earlier"]).replace("repeat with", f"`sent --target {HUB} --status "
                                                                                 "sending` with"))
    if any(t["target"] == HUB for t in plan["waiting"]):
        raise ValueError(f"{HUB} waits until instagram.reel is posted with its media id")
    return any(t["target"] == HUB for t in plan["todo"] + plan["verify"])


def caption_hash(caption):
    """Stable id of a caption (whitespace and case ignored): the release yes stores it on the pipeline's posts doc,
    so a cloud run with no job files can still tell the reel came from the pipeline (G2)."""
    norm = " ".join((caption or "").split()).casefold()
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()[:16]


LIVE_DOC = ("approved", "posting", "posted", "handed_off")


def skip_import(reel, docs):
    """sos-inbox 1b3 (cloud and local): never import a new IG reel the pipeline already holds as a posts doc.
    reel = {"id", "caption"}; docs = dashboard posts docs. Skip when a source "pipeline" doc that the owner said yes
    to has the same caption hash, or its platformPostId is the reel's id (G2)."""
    caption = (reel.get("caption") or "").strip()
    h = caption_hash(caption) if caption else None          # an empty caption proves nothing
    for d in docs or []:
        if d.get("source") != "pipeline" or d.get("status") not in LIVE_DOC:
            continue
        if reel.get("id") and d.get("platformPostId") == reel["id"]:
            return {"skip": True, "doc": d.get("id"), "why": "media id"}
        if h and d.get("captionHash") == h:
            return {"skip": True, "doc": d.get("id"), "why": "caption hash"}
    return {"skip": False, "doc": None, "why": None}


def pipeline_media_ids(jobs):
    """IG media ids the pipeline posted: sos-inbox 1b3 skips importing these (`cli sent-ids`, F3)."""
    return sorted({s["id"] for j in jobs for s in (j.get("data") or {}).get("sent", [])
                   if s["target"].startswith("instagram.") and s["status"] == "posted" and s.get("id")})


def _attempt(entry):
    """How many times this target was marked sending (an entry that is `sending` counts at least once)."""
    return entry.get("attempt") or (1 if entry.get("status") == "sending" else 0)


def _check_flags(status, verified_absent, attempt, again_yes_text):
    """A flag that would do nothing is refused: the caller believes it did something."""
    if verified_absent is not None and status != "sending":
        raise ValueError("--verified-absent goes with --status sending only (`queued` and `failed` take --attempt N)")
    if attempt is not None and status == "sending":
        raise ValueError("--attempt goes with the result of a send, not with `sending` (that takes --verified-absent N)")
    if again_yes_text is not None:
        if status not in ("sending", "handed_off"):
            raise ValueError("--again-yes-text goes with --status sending or handed_off only")
        if not again_yes_text.strip():
            raise ValueError("--again-yes-text must hold the owner's exact words")


def mark_sent(job, target, status, ref=None, error=None, at=None, verified_absent=None, attempt=None, family=(),
              again_yes_text=None, now=None, bases=()):
    """Ledger write. Call with status 'sending' right BEFORE each platform call, then the real result.
    `posted` is final (a repeat may only fill in a missing id); `handed_off` can only become `posted` (the Hub item
    also `skipped`);
    `failed` only follows sending, queued or nothing. sending / queued / handed_off need the release yes and a job
    that is not stopped. The DM and the Hub item are not sent, handed off or posted before the IG reel has its
    media id. A send (and a hand-off that no `sending` came before) is refused when the post is not the approved one
    any more; a result is always recorded.
    Record `failed` only when the platform answered with an error: a timeout or a crash stays `sending`.
    attempt=N: the number `sending` printed, naming whose result this is. `failed`, and `queued` on an entry that
    is `sending`, need it and are refused when another runner has sent since (a stalled runner must not reopen the
    target). `posted` and `handed_off` are always recorded; a stale N is noted as `late_attempt`.
    family = family_sends(job): sending (or handing off) a target that another copy sent without the owner knowing
    (unknown_sends) needs again_yes_text, the owner's words for posting it again; they are stored on the entry. On an
    automatic route a copy's `sending` younger than CUT_OFF_WAIT is waited for first, whatever the owner said.
    `skipped` records that the owner said no to that, to the DM while nothing of it was sent, or to the Hub item (the
    CLI then takes it out of the YouTube plan). A skip is undone with `sending` and again_yes_text.
    verified_absent=N: the caller looked up attempt N on the platform (or got an answer that proves nothing went
    out, like an upload limit) and the post is not there. Only then may `sending` become `sending` or `queued`,
    and only while the entry is still at attempt N: of two runners recovering one crash, one gets through.
    On an automatic route that `sending` again also needs CUT_OFF_WAIT since the last one, and again_yes_text (the
    owner's yes to the cut-off question): the first send may still be running, or have gone out unseen."""
    if status not in STATUSES:
        raise ValueError(f"status must be one of {STATUSES}")
    targets = [t["target"] for t in _targets(job)]
    if target not in targets:
        raise ValueError(f"'{target}' is not a target of this post: {targets}")
    prev = next((s for s in job["data"].get("sent", []) if s["target"] == target), {})
    old = prev.get("status")
    dropped = target == HUB and old == "handed_off" and status == "skipped"     # waits in the plan, or is deleted by hand
    if ((old == "posted" and status != "posted") or (old == "handed_off" and status not in DONE and not dropped)
            or (old == "skipped" and status not in ("posted", "skipped", "sending"))
            or (old == "failed" and status == "failed")):
        raise ValueError(f"'{target}' is already {old}: it cannot become {status}"
                         + (f". Not wanted on YouTube any more: {DELETE_THERE}" if target == HUB and old == "posted" else ""))
    if old == "posted" and ref and prev.get("id") and ref != prev["id"]:
        raise ValueError(f"'{target}' is already posted with id '{prev['id']}', not '{ref}'")
    _check_flags(status, verified_absent, attempt, again_yes_text)
    number = _attempt(prev)
    if verified_absent is not None and (type(verified_absent) is not int or verified_absent != number):
        raise ValueError(f"'{target}' is at attempt {number}, not {verified_absent!r}: it was sent again since "
                         "you looked. Run send-plan and look it up again")
    stale = attempt is not None and attempt != number
    if status in ("failed", "queued"):
        if stale:
            raise ValueError(f"'{target}' is at attempt {number}, not --attempt {attempt}: it was sent again since "
                             f"yours, so `{status}` is not recorded. Run send-plan")
        if attempt is None and old == "sending":
            raise ValueError(f"'{target}' is marked sending: `{status}` needs --attempt N, the attempt that `sending` "
                             "printed for your send")
    if old == "sending" and status == "sending" and verified_absent is None:
        raise ValueError(f"'{target}' is already marked sending: look it up on the platform first. Found: record "
                         f"`posted` with its id. Not found: repeat `sending` with verified_absent={number}")
    now = now or datetime.now(timezone.utc)
    if old == "sending" and status == "sending" and _auto(job, target):
        until = _wait_until(prev, now)
        if until and now < until:
            raise ValueError(f"'{target}' may still be running in another session; look again after "
                             f"{until.astimezone():%H:%M}")
        if again_yes_text is None:
            raise ValueError(_resend_question(job, target, unknown_sends(job, target, family, prev)))
    if status in ("sending", "queued", "handed_off"):
        _require_release(job)
        _refuse_stopped(job)
    if old == "skipped" and status == "sending" and again_yes_text is None:
        raise ValueError(f"'{target}' was skipped: to send it after all, repeat with --again-yes-text "
                         "\"<the owner's exact words>\"")
    if status == "skipped" and old != "skipped":
        _require_release(job)
        if old == "queued":
            at = at or prev.get("at")
        reel_skipped = target in (HUB, DM) and any(
            s["target"] == "instagram.reel" and s["status"] == "skipped" for s in job["data"].get("sent", []))
        never_sent = target in (HUB, DM) and old in (None, "failed")
        if target in (HUB, DM) and old == "sending":
            look = "" if target == HUB else "Look it up. Not there: "
            raise ValueError(f"'{target}' cannot be skipped while it is marked sending. {look}`sent "
                             f"{job['id']} --target {target} --status failed --attempt {number}`, then `sent {job['id']} "
                             f"--target {target} --status skipped`")
        if old == "sending" or not (dropped or never_sent or reel_skipped or unknown_sends(job, target, family, prev)):
            raise ValueError(f"'{target}' cannot be skipped: `skipped` is the owner's no to posting what another "
                             "copy of this reel already sent, or to a YouTube copy or DM that never went out")
    if (target in (HUB, DM) and status in ("sending", "handed_off", "posted") and "instagram.reel" in targets
            and not _ig_id(job)):
        raise ValueError(f"'{target}' waits until instagram.reel is posted with its media id")
    if status == "sending" or (status == "handed_off" and old not in ("sending", "handed_off")):
        why = _mismatch(job, target, stamp(job, bases))
        if why:
            raise ValueError(why)
        unknown = unknown_sends(job, target, family, prev)
        busy = [(e, _wait_until(e, now)) for e in family if e["target"] == target and e["status"] == "sending"
                and _auto(job, target)]
        for other, until in busy:                           # two calls at once: not even with the owner's yes
            if until and now < until:
                raise ValueError(f"'{target}' is being sent by another copy of this reel (job {other.get('job')}) and "
                                 f"may still be running; look again after {until.astimezone():%H:%M}")
        if unknown and again_yes_text is None:
            raise ValueError(_ask_first(target, unknown))
    if old == status and status in DONE:                    # a repeat keeps what it does not bring
        ref = ref or prev.get("id")
    at = prev["at"] if old == status == "posted" else at or now.isoformat(timespec="seconds")
    ledger = [s for s in job["data"].get("sent", []) if s["target"] != target]
    entry = {"target": target, "status": status, "id": ref, "error": error, "at": at,
             "attempt": number + (status == "sending")}
    if again_yes_text is not None:
        entry["again"] = {"text": again_yes_text.strip(),
                          "seen": [[e.get("job"), e.get("at")] for e in family if e["target"] == target]}
    elif prev.get("again"):
        entry["again"] = prev["again"]
    late = attempt if stale else prev.get("late_attempt")
    if late is not None:
        entry["late_attempt"] = late
    ledger.append(entry)
    job["data"]["sent"] = ledger
    if status == "posted":
        job["data"].setdefault("published", {}).setdefault(target, at)
        if target == targets[0] and not job["data"].get("published_at"):
            job["data"]["published_at"] = at
    return all(any(s["target"] == t and s["status"] in CLOSED for s in ledger) for t in targets)
