"""YouTube slot for a FRESH video (the owner's rule, kept generic through config `youtube_slot` + `timezone`):
approved before `cutoff` (local) -> `time` the same day, else the next day; max ONE fresh video a day.
A repost already at that day's `time` moves to the END of the plan (after its last item; no cascade);
reposts at other times (e.g. 12:30) stay. The fresh item goes FIRST in the plan, so it uploads before that
day's repost batch. Plan = list of {"file","title","publishAt": "...Z", ...}; fresh items carry "fresh": true."""
from datetime import datetime, time, timedelta, timezone


def _hm(text):
    h, m = text.split(":")
    return time(int(h), int(m))


def aware(dt, what):
    if dt.tzinfo is None:
        raise ValueError(f"{what} has no timezone: pass an ISO time with Z or +hh:mm")
    return dt


def at(item):
    return aware(datetime.fromisoformat(item["publishAt"]), f"publishAt of {item.get('file')}")


def zulu(dt):
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def taken_fresh(plan, tz):
    return {at(p).astimezone(tz).date() for p in plan if p.get("fresh")}


def slot_base(approved_at, now):
    """The slot is counted from the later of the release yes and now (G1): a reel posted by hand hours after the
    yes never gets a publishAt in the past."""
    return max(aware(approved_at, "approved_at"), aware(now, "now"))


def fresh_slot(approved_at, plan, tz, cutoff="16:00", slot="18:00"):
    local = aware(approved_at, "approved_at").astimezone(tz)
    day = local.date() if local.time() < _hm(cutoff) else local.date() + timedelta(days=1)
    busy = taken_fresh(plan, tz)
    while day in busy:
        day += timedelta(days=1)
    return datetime.combine(day, _hm(slot), tzinfo=tz)


def displace(plan, slot_dt, tz):
    """Move the repost sitting exactly at slot_dt to the first same-time slot after the plan's last item."""
    hit = [p for p in plan if not p.get("fresh") and at(p) == slot_dt]
    if not hit:
        return []
    last = max(at(p) for p in plan).astimezone(tz)
    slot_t = slot_dt.astimezone(tz).time()
    day = last.date() if last.time() < slot_t else last.date() + timedelta(days=1)
    new = datetime.combine(day, slot_t, tzinfo=tz)
    moved = []
    for p in hit:
        moved.append({"file": p["file"], "from": p["publishAt"], "to": zulu(new)})
        p["publishAt"] = zulu(new)
        new += timedelta(days=1)
    return moved


def fresh_of(plan, job_id):
    """The fresh item a job already put in the plan, or None."""
    return next((p for p in plan if job_id and p.get("fresh") and p.get("job") == job_id), None)


def add_fresh(plan, item, slot_dt, tz):
    """Insert the fresh item first, displacing a repost at the same time. Returns the moves.
    Idempotent per job (F7): a job that already has its fresh item in the plan changes nothing."""
    if fresh_of(plan, item.get("job")):
        return []
    moved = displace(plan, slot_dt, tz)
    plan.insert(0, {**item, "publishAt": zulu(slot_dt), "fresh": True})
    return moved


ITEM_KEYS = {"file": str, "title": str, "description": str, "tags": list, "lang": str, "playlist": str,
             "source": str, "job": str, "is_ai_generated": bool}


def item_errors(item):
    """Shape of a `yt-slot --add` item: file + title required (title <= 100 chars), the rest optional.
    publishAt and fresh are set here, never by the caller."""
    if not isinstance(item, dict):
        return ["--add must be a JSON object"]
    errs = [f"--add needs '{k}'" for k in ("file", "title") if not item.get(k)]
    errs += [f"--add '{k}' is set by yt-slot, not by you" for k in ("publishAt", "fresh") if k in item]
    errs += [f"--add has unknown key '{k}'" for k in item if k not in ITEM_KEYS and k not in ("publishAt", "fresh")]
    errs += [f"--add '{k}' must be {t.__name__}" for k, t in ITEM_KEYS.items() if k in item and not isinstance(item[k], t)]
    if isinstance(item.get("title"), str) and len(item["title"]) > 100:
        errs.append("--add title is over 100 characters (YouTube limit)")
    return errs


def retry_slot(plan, file, now, tz, cutoff="16:00", slot="18:00", min_lead=timedelta(hours=1)):
    """After uploadLimitExceeded: keep the fresh item's slot if it is >= 1 h away, else re-slot it from now
    (the other fresh days stay taken). Returns the new datetime, or None when the slot was kept."""
    item = next((p for p in plan if p["file"] == file and p.get("fresh")), None)
    if item is None:
        raise ValueError(f"no fresh item '{file}' in the plan")
    if at(item) - aware(now, "now") >= min_lead:
        return None
    others = [p for p in plan if p is not item]
    new = fresh_slot(now, others, tz, cutoff, slot)
    item["publishAt"] = zulu(new)
    return new


def reschedules(moved, ledger):
    """Displaced reposts that are ALREADY on YouTube (in yt_upload's ledger {file: {"id", "publishAt"}}) must be
    moved there too: one `yt_upload reschedule` each (F8). Not-yet-uploaded ones just upload at the new time."""
    out = []
    for m in moved:
        vid = (ledger.get(m["file"]) or {}).get("id")
        if vid:
            out.append({"file": m["file"], "video_id": vid, "to": m["to"],
                        "cmd": f"python -m tools.sos.yt_upload reschedule {vid} {m['to']} --yes"})
    return out
