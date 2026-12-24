"""Package (code) -> release message (the ONE yes) -> send ledger (idempotent, crash-safe).
Makers never post. Only the send step does, after the release gate holds approved_by/at/yes_text.
YouTube has ONE owner, the Posting Hub (E5): with `youtube_plan` set, the post gets a `youtube.hub` target whose
send = add the fresh item to the plan + write the hub piece (source "pipeline"). The pipeline never uploads.
The ledger is the double-post guard: `posted` is final, a handed-off target is never sent again, and a target
left `sending` is only sent again by a caller who looked on the platform and found nothing."""
import json
from datetime import datetime, timezone
from pathlib import Path

from tools.pipeline.config import parse_tz, route_for
from tools.pipeline.job import STOPPED
from tools.pipeline.yt_slot import fresh_slot

DONE = ("posted", "handed_off")
STATUSES = DONE + ("queued", "failed", "sending")
HUB = "youtube.hub"
DM = "dm.automation"
EARLIER = {"posted": "Already posted", "handed_off": "Already handed off", "queued": "Already queued",
           "sending": "Possibly posted (send not confirmed)"}       # strongest first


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


def hub_item(job):
    """The fresh-video item the Posting Hub uploads (yt-slot --add takes this shape, see yt_slot.item_errors)."""
    d, post = job["data"], job["data"]["post"]
    return {"file": post["video"], "title": post["hook"][:100], "description": post["caption"],
            "tags": [t.lstrip("#") for t in post["hashtags"]], "source": "pipeline", "job": job["id"],
            "is_ai_generated": post["ai_disclosure"]["needed"]}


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
    if not path or Path(path).is_absolute():
        return path
    found = next((Path(b) / path for b in bases if (Path(b) / path).exists()), None)
    return str((found or Path(bases[0] if bases else ".") / path).resolve())


def _uri(path, bases):
    return Path(absolute(path, bases)).resolve().as_uri() if path else "(none)"


def own_sends(job):
    """What this job may have sent: every ledger entry that is not `failed`."""
    return [{**{k: s.get(k) for k in ("target", "status", "id", "at")}, "job": job["id"]}
            for s in job["data"].get("sent") or [] if s.get("status") != "failed"]


def earlier_sends(job, open_job):
    """The job's `already_sent`, brought up to date from the jobs it was copied from (`from_job`), so a send made
    after the copy is named too. open_job(id) -> that job, or None when it is gone (what was copied then stays)."""
    entries = list(job["data"].get("already_sent") or [])
    source, seen = job["data"].get("from_job"), {job.get("id")}
    while source and source not in seen:
        seen.add(source)
        old = open_job(source)
        if old is None:
            break
        entries = [e for e in entries if e.get("job") != source] + own_sends(old)
        source = old["data"].get("from_job")
    return entries


def _earlier_lines(data):
    """One line per target an earlier job (--from-job) may already have sent: posting again can be meant, but the
    owner has to know it."""
    order = list(EARLIER)
    best = {}
    for e in data.get("already_sent") or []:
        rank = (-order.index(e["status"]), e.get("at") or "")       # the strongest status, then the latest
        if e["target"] not in best or rank > best[e["target"]][0]:
            best[e["target"]] = (rank, e)
    return [f"{EARLIER[e['status']]} in an earlier job: {target} ({(e.get('at') or 'date unknown')[:10]})"
            for target, (_, e) in best.items()]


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
             f"Video: {_uri(post.get('video'), bases)}",
             f"Cover: {_uri(post.get('cover'), bases)}",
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


def release_edit_errors(edits):
    """At release the owner changes the post itself. Anything the post was built from (hook_index...) would be
    accepted and then not be in what gets sent."""
    other = sorted(set(edits or {}) - {"post"})
    if not other:
        return []
    return [f"release approval cannot change {other}: change the text in `post` itself (--edits '{{\"post\": ...}}'), "
            "or reject to an earlier step"]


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


def _refuse_stopped(job):
    if job.get("status") in STOPPED:
        raise ValueError(f"job {job.get('id')} is {job['status']}: nothing may be sent")


def _ig_id(job):
    ig = next((s for s in job["data"].get("sent", []) if s["target"] == "instagram.reel"), {})
    return ig.get("id") if ig.get("status") == "posted" else None


def send_plan(job):
    """{"todo": targets to send now, "verify": targets left 'sending' by a crash: look the post up on the
    platform first (posted -> `sent --status posted --id`), never send them blind again (E11); each carries the
    `attempt` to give back to mark_sent when it is not there,
    "waiting": the Hub item and the DM until the IG reel is posted WITH its media id (F3): the hub piece is then
    `ig-<id>`, the same id sos-inbox would import, so the dashboard never holds the reel twice; the DM item gets
    `media_id`}.
    Platform items in `todo` carry `dashboard_status` for the posts doc: `approved` only on the composio route
    (sos-publish posts it); any other route = `handed_off`, which sos-publish never touches (F3). `verify` items
    carry none: nothing may be written for them before they are looked up."""
    targets = _targets(job)
    _require_release(job)
    _refuse_stopped(job)
    ledger = {s["target"]: s for s in job["data"].get("sent", [])}
    state = {k: s["status"] for k, s in ledger.items()}
    ai = job["data"]["post"]["ai_disclosure"]["needed"]
    names = [t["target"] for t in targets]
    ig_id = _ig_id(job)
    plan = {"todo": [], "verify": [], "waiting": []}
    for t in targets:
        if state.get(t["target"]) in DONE:
            continue
        item = {**t, "is_ai_generated": ai}
        verify = state.get(t["target"]) == "sending"
        if verify:
            item["attempt"] = _attempt(ledger[t["target"]])
        if t["target"] in (HUB, DM) and "instagram.reel" in names and not ig_id:
            plan["waiting"].append({**item, "until": "instagram.reel posted with its media id"})
            continue
        if t["target"] == HUB:
            item["item"] = hub_item(job)
            item["piece"] = f"ig-{ig_id}" if ig_id else None
        elif t["target"] == DM:
            item["media_id"] = ig_id
        elif not verify:
            item["dashboard_status"] = "approved" if t["route"] == "composio" else "handed_off"
        plan["verify" if verify else "todo"].append(item)
    return plan


def hub_open(job):
    """May this job's fresh item go into the YouTube plan? Raises unless the post has a Hub target, the owner said
    yes and the reel is posted with its media id. False when the ledger already has it done."""
    if HUB not in [t["target"] for t in _targets(job)]:
        raise ValueError(f"job {job.get('id')} has no {HUB} target: its video is not for the YouTube plan")
    if not job["data"]["post"].get("video"):
        raise ValueError(f"job {job.get('id')} has no video: nothing to put in the YouTube plan")
    plan = send_plan(job)
    if any(t["target"] == HUB for t in plan["waiting"]):
        raise ValueError(f"{HUB} waits until instagram.reel is posted with its media id")
    return any(t["target"] == HUB for t in plan["todo"] + plan["verify"])


def caption_hash(caption):
    """Stable id of a caption (whitespace and case ignored): the release yes stores it on the pipeline's posts doc,
    so a cloud run with no job files can still tell the reel came from the pipeline (G2)."""
    import hashlib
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


def mark_sent(job, target, status, ref=None, error=None, at=None, verified_absent=None):
    """Ledger write. Call with status 'sending' right BEFORE each platform call, then the real result.
    `posted` is final (a repeat may only fill in a missing id); `handed_off` can only become `posted`;
    `failed` only follows sending, queued or nothing. sending / queued / handed_off need the release yes and a job
    that is not stopped. The DM and the Hub item are not sent, handed off or posted before the IG reel has its
    media id.
    Record `failed` only when the platform answered with an error: a timeout or a crash stays `sending`.
    verified_absent=N: the caller looked up attempt N on the platform (or got an answer that proves nothing went
    out, like an upload limit) and the post is not there. Only then may `sending` become `sending` or `queued`,
    and only while the entry is still at attempt N: of two runners recovering one crash, one gets through."""
    if status not in STATUSES:
        raise ValueError(f"status must be one of {STATUSES}")
    targets = [t["target"] for t in _targets(job)]
    if target not in targets:
        raise ValueError(f"'{target}' is not a target of this post: {targets}")
    prev = next((s for s in job["data"].get("sent", []) if s["target"] == target), {})
    old = prev.get("status")
    if ((old == "posted" and status != "posted") or (old == "handed_off" and status not in DONE)
            or (old == "failed" and status == "failed")):
        raise ValueError(f"'{target}' is already {old}: it cannot become {status}")
    if old == "posted" and ref and prev.get("id") and ref != prev["id"]:
        raise ValueError(f"'{target}' is already posted with id '{prev['id']}', not '{ref}'")
    attempt = _attempt(prev)
    if status in ("sending", "queued") and verified_absent is not None:
        if type(verified_absent) is not int or verified_absent != attempt:
            raise ValueError(f"'{target}' is at attempt {attempt}, not {verified_absent!r}: it was sent again since "
                             "you looked. Run send-plan and look it up again")
    if old == "sending" and status in ("sending", "queued") and verified_absent is None:
        raise ValueError(f"'{target}' is already marked sending: look it up on the platform first. Found: record "
                         f"`posted` with its id. Not found: repeat `{status}` with verified_absent={attempt}")
    if status in ("sending", "queued", "handed_off"):
        _require_release(job)
        _refuse_stopped(job)
    if (target in (HUB, DM) and status in ("sending", "handed_off", "posted") and "instagram.reel" in targets
            and not _ig_id(job)):
        raise ValueError(f"'{target}' waits until instagram.reel is posted with its media id")
    if old == status and status in DONE:                    # a repeat keeps what it does not bring
        ref = ref or prev.get("id")
    at = prev["at"] if old == status == "posted" else at or datetime.now(timezone.utc).isoformat(timespec="seconds")
    ledger = [s for s in job["data"].get("sent", []) if s["target"] != target]
    ledger.append({"target": target, "status": status, "id": ref, "error": error, "at": at,
                   "attempt": attempt + (status == "sending")})
    job["data"]["sent"] = ledger
    if status == "posted":
        job["data"].setdefault("published", {}).setdefault(target, at)
        if target == targets[0] and not job["data"].get("published_at"):
            job["data"]["published_at"] = at
    return all(any(s["target"] == t and s["status"] in DONE for s in ledger) for t in targets)
