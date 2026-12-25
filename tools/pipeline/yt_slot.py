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


def utc(dt):
    """Instants are compared in UTC: same-zone comparison in Python is wall clock only."""
    return dt.astimezone(timezone.utc)


def at(item):
    """The item's publishAt, in UTC."""
    raw, what = item.get("publishAt"), f"publishAt of {item.get('file')}"
    try:
        dt = datetime.fromisoformat(raw)
    except (TypeError, ValueError):
        raise ValueError(f"{what} is {raw!r}: expected an ISO time like 2026-01-31T12:30:00Z") from None
    return utc(aware(dt, what))


def zulu(dt):
    return utc(dt).strftime("%Y-%m-%dT%H:%M:%SZ")


def taken_fresh(plan, tz):
    return {at(p).astimezone(tz).date() for p in plan if p.get("fresh")}


def slot_base(approved_at, now):
    """The slot is counted from the later of the release yes and now (G1): a reel posted by hand hours after the
    yes never gets a publishAt in the past."""
    return max(aware(approved_at, "approved_at"), aware(now, "now"), key=utc)


def fresh_slot(approved_at, plan, tz, cutoff="16:00", slot="18:00", min_lead=timedelta(0)):
    """Never earlier than approved_at + min_lead, whatever cutoff and slot say: then the next day."""
    local = aware(approved_at, "approved_at").astimezone(tz)
    day = local.date() if local.time() < _hm(cutoff) else local.date() + timedelta(days=1)
    busy = taken_fresh(plan, tz)
    while True:
        when = datetime.combine(day, _hm(slot), tzinfo=tz)
        if day not in busy and utc(when) - utc(approved_at) >= min_lead:
            return when
        day += timedelta(days=1)


def _move(item, to):
    """Set a new publishAt and remember the old one: `moved_from` marks a move that is OURS, so YouTube still
    holding one of those times means the reschedule command has not been run yet."""
    item["moved_from"] = item.get("moved_from", []) + [item["publishAt"]]
    item["publishAt"] = to


def displace(plan, slot_dt, tz):
    """Move the repost sitting exactly at slot_dt to the first same-time slot after the plan's last item."""
    when = utc(aware(slot_dt, "slot"))
    hit = [p for p in plan if not p.get("fresh") and at(p) == when]
    if not hit:
        return []
    last = max(at(p) for p in plan).astimezone(tz)
    slot_t = slot_dt.astimezone(tz).time()
    day = last.date() if last.time() < slot_t else last.date() + timedelta(days=1)
    new = datetime.combine(day, slot_t, tzinfo=tz)
    moved = []
    for p in hit:
        moved.append({"file": p["file"], "from": p["publishAt"], "to": zulu(new)})
        _move(p, zulu(new))
        new += timedelta(days=1)
    return moved


def fresh_of(plan, job_id, file=None):
    """The fresh item already in the plan for this job, else for this file, or None."""
    fresh = [p for p in plan if p.get("fresh")]
    by_job = next((p for p in fresh if job_id and p.get("job") == job_id), None)
    return by_job or next((p for p in fresh if file and p.get("file") == file), None)


def add_fresh(plan, item, slot_dt, tz):
    """Insert the fresh item first, displacing a repost at the same time. Returns the moves.
    Idempotent per job and per file (F7): a fresh item already in the plan for either changes nothing, except
    that one file named by two different jobs is an error (the second video would silently never go out)."""
    old = fresh_of(plan, item.get("job"), item.get("file"))
    if old:
        if old.get("job") and item.get("job") and old["job"] != item["job"]:
            raise ValueError(f"'{item['file']}' is already in the plan for job '{old['job']}', so job "
                             f"'{item['job']}' was not added: give the second video its own file name")
        return []
    moved = displace(plan, slot_dt, tz)
    plan.insert(0, {**item, "publishAt": zulu(slot_dt), "fresh": True})
    return moved


ITEM_KEYS = {"file": str, "title": str, "description": str, "tags": list, "lang": str, "playlist": str,
             "source": str, "job": str, "is_ai_generated": bool, "sha256": str}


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
    (the other fresh days stay taken) and displace a repost on the new slot. Returns None when the slot was kept,
    else {"slot": datetime, "moved": displace()'s list}."""
    item = next((p for p in plan if p["file"] == file and p.get("fresh")), None)
    if item is None:
        raise ValueError(f"no fresh item '{file}' in the plan")
    if at(item) - utc(aware(now, "now")) >= min_lead:
        return None
    others = [p for p in plan if p is not item]
    new = fresh_slot(now, others, tz, cutoff, slot, min_lead)
    moved = displace(plan, new, tz)
    _move(item, zulu(new))
    return {"slot": new, "moved": moved}


def schedule(plan, item, job_id, approved_at, now, tz, cutoff="16:00", slot="18:00"):
    """The slot of one fresh video, and `item` put into the plan when one is given. A job or file that is already
    there changes nothing (F7). -> {"slot": ISO, "displaced", "already", "added"}."""
    if item is not None:
        errs = item_errors(item)
        if errs:
            raise ValueError("; ".join(errs))
    wanted = (item or {}).get("job") or job_id
    have = fresh_of(plan, wanted, (item or {}).get("file"))
    if have and not (wanted and have.get("job") and have["job"] != wanted):
        return {"slot": have["publishAt"], "displaced": [], "already": True, "added": False}
    base = slot_base(approved_at, now)                         # never a past slot (G1)
    when = fresh_slot(base, plan, tz, cutoff, slot)
    moved = add_fresh(plan, item, when, tz) if item is not None else []
    return {"slot": when.isoformat(), "displaced": moved, "already": False, "added": item is not None}


def sync_ledger(plan, ledger, now, key=str):
    """Take YouTube's time into the plan for every upload that differs for a reason that is not ours (moved by
    hand), so it is never moved back. Ours and not run yet (YouTube still at a `moved_from` time, in the future)
    stays pending. Changes `plan`; -> the items taken over: [{"file", "from", "to"}]."""
    taken = []
    for p in plan:
        done = ledger.get(key(p["file"])) if isinstance(p.get("file"), str) else None
        if not done or not done.get("id") or not done.get("publishAt"):
            continue
        there = at({"file": p["file"], "publishAt": done["publishAt"]})
        if there != at(p):
            ours = [at({"file": p["file"], "publishAt": t}) for t in p.get("moved_from", [])]
            if there in ours and there > utc(now):
                continue
            taken.append({"file": p["file"], "from": p["publishAt"], "to": zulu(there)})
            p["publishAt"] = zulu(there)
        p.pop("moved_from", None)
    return taken


def pending_reschedules(plan, ledger, now, moved=(), key=str):
    """Every upload that WE moved and YouTube still holds at a former time (`moved_from`), so a command that was never
    run is printed again. A difference of any other kind was made by hand and gets no command (see sync_ledger).
    ledger = yt_upload's, its keys passed through `key`. A time that has passed cannot be moved. An entry without a
    time can only be judged by `moved`, the files displaced just now."""
    out = []
    for p in plan:
        done = ledger.get(key(p["file"])) if isinstance(p.get("file"), str) else None
        if not done or not done.get("id"):
            continue
        when = at(p)
        if done.get("publishAt"):
            there = at({"file": p["file"], "publishAt": done["publishAt"]})
            ours = [at({"file": p["file"], "publishAt": t}) for t in p.get("moved_from", [])]
            if there == when or there <= utc(now) or there not in ours:
                continue
        elif p["file"] not in moved:
            continue
        if when > utc(now):
            out += reschedules([{"file": p["file"], "to": zulu(when)}], {p["file"]: done})
    return out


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
