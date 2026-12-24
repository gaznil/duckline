"""Direct YouTube Data API uploader with scheduled publish times (official API, user's own Google project).

Secrets live OUTSIDE the repo in $SOS_HOME (default ~/.social-os): client_secret.json = Desktop-type OAuth
client, token.json = created by `auth`. Nothing here is committed.
The upload ledger lives there too: pointing SOS_HOME at a folder without yt_uploaded.json forgets what was
already uploaded.

Commands:
  python -m tools.sos.yt_upload auth
  python -m tools.sos.yt_upload upload PLAN.json [--limit N] [--yes]     (no --yes = dry run, uploads nothing)
  python -m tools.sos.yt_upload reschedule VIDEO_ID 2026-12-21T12:30:00Z [--yes]   (moves a scheduled video, 50 units)

PLAN.json = list of {"file": "videos/a.mp4", "title": "...", "description": "...", "tags": ["..."],
                     "publishAt": "2026-12-12T13:30:00Z", "playlist": "<playlist title>" (optional),
                     "lang": "en" (optional, default $SOS_YT_LANG or en),
                     "is_ai_generated": false (optional; true sets status.containsSyntheticMedia)}
Pipeline items carry "source": "pipeline" and "fresh": true; upload them with --limit 1 (one fresh video a day).
publishAt must be UTC (ends in Z) and at least 5 minutes ahead: YouTube publishes a past one at once.
Every item of a run needs that publishAt, a title and a file on disk; one bad item stops the run before the
first upload (dry run too). Items already uploaded or beyond --limit are not checked.
Each upload is private + status.publishAt (YouTube flips it public by itself). Done files are logged in
LEDGER (same folder) so a re-run never uploads twice. Google limit: 100 uploads/day (own bucket, 1 unit each).
"""
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

SECRETS = Path(os.environ.get("SOS_HOME") or Path.home() / ".social-os")
LANG = os.environ.get("SOS_YT_LANG", "en")
CLIENT = SECRETS / "client_secret.json"
TOKEN = SECRETS / "token.json"
LEDGER = SECRETS / "yt_uploaded.json"
SCOPES = ["https://www.googleapis.com/auth/youtube"]
MIN_LEAD = timedelta(minutes=5)
UTC_ISO = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d(:\d\d(\.\d+)?)?Z", re.ASCII)


def _utc(text):
    """Strict UTC ISO ending in Z -> datetime; anything else raises ValueError."""
    if not isinstance(text, str) or not UTC_ISO.fullmatch(text):
        raise ValueError(f"'{text}' is not UTC ISO ending in Z, e.g. 2026-12-21T12:30:00Z")
    return datetime.fromisoformat(text)     # also refuses month 13 and the like


def _check_future(text, now, what):
    """Stop the run unless text is a UTC time at least MIN_LEAD ahead: a past publishAt publishes at once."""
    try:
        at = _utc(text)
    except ValueError as e:
        sys.exit(f"{what}: publishAt '{text}' refused: {e}")
    if at - (now or datetime.now(timezone.utc)) < MIN_LEAD:
        sys.exit(f"{what}: publishAt '{text}' is not at least 5 minutes in the future; "
                 "YouTube would publish the video at once")


def _key(path):
    """One key per file: a/b, a\\b and the absolute path are the same video."""
    return os.path.normcase(os.path.abspath(path.replace("\\", "/")))


def _check_item(p, now):
    """Everything the live loop needs from one plan item; stops the run naming the file."""
    file = p.get("file")
    if not isinstance(file, str) or not os.path.isfile(file):
        sys.exit(f"{file or p.get('title')}: 'file' is missing or not a file on disk")
    if not isinstance(p.get("title"), str) or not p["title"].strip():
        sys.exit(f"{file}: no title")
    if p.get("publishAt") in (None, ""):
        sys.exit(f"{file}: no publishAt")
    _check_future(p["publishAt"], now, file)


def _save_ledger(done):
    """Temp file + replace: a crash mid-write never leaves a half ledger (which would upload again)."""
    tmp = LEDGER.with_name(LEDGER.name + ".tmp")
    tmp.write_text(json.dumps(done, indent=1), encoding="utf-8")
    os.replace(tmp, LEDGER)


def _creds():
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    c = Credentials.from_authorized_user_file(str(TOKEN), SCOPES)
    if not c.valid:
        c.refresh(Request())
        TOKEN.write_text(c.to_json(), encoding="utf-8")
    return c


def auth():
    from google_auth_oauthlib.flow import InstalledAppFlow
    SECRETS.mkdir(exist_ok=True)
    if not CLIENT.exists():
        sys.exit(f"Missing {CLIENT}. Save the Desktop-app OAuth client JSON there first.")
    c = InstalledAppFlow.from_client_secrets_file(str(CLIENT), SCOPES).run_local_server(port=0)
    TOKEN.write_text(c.to_json(), encoding="utf-8")
    print("Saved token:", TOKEN)


def upload(plan_path, limit, go, now=None):
    plan = json.loads(Path(plan_path).read_text(encoding="utf-8"))
    done = json.loads(LEDGER.read_text(encoding="utf-8")) if LEDGER.exists() else {}
    seen, todo = {_key(k) for k in done}, []
    for p in plan:
        key = _key(p["file"]) if isinstance(p.get("file"), str) else None     # no file: refused below
        if key is None or key not in seen:
            seen.add(key)
            todo.append(p)
    todo = todo[:limit]
    for p in todo:      # exactly this run's set, all checked before anything is sent
        _check_item(p, now)
    print(f"{len(todo)} to upload ({len(done)} already done). {'LIVE' if go else 'DRY RUN, nothing sent'}")
    if not go:
        for p in todo:
            print(" -", Path(p["file"]).name, "|", p["title"], "|", p["publishAt"], "| exists")
        return
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload
    yt = build("youtube", "v3", credentials=_creds())
    lists = {i["snippet"]["title"]: i["id"] for i in
             yt.playlists().list(part="snippet", mine=True, maxResults=50).execute().get("items", [])}
    for p in todo:
        body = {
            "snippet": {"title": p["title"][:100], "description": p.get("description", ""),
                        "tags": p.get("tags", []), "categoryId": p.get("categoryId", "28"),
                        "defaultLanguage": p.get("lang", LANG), "defaultAudioLanguage": p.get("lang", LANG)},
            "status": {"privacyStatus": "private", "publishAt": p["publishAt"],
                       "selfDeclaredMadeForKids": False,
                       "containsSyntheticMedia": bool(p.get("is_ai_generated"))},
        }
        media = MediaFileUpload(p["file"], mimetype="video/*", resumable=True, chunksize=8 * 1024 * 1024)
        req = yt.videos().insert(part="snippet,status", body=body, media_body=media, notifySubscribers=False)
        resp = None
        while resp is None:
            _, resp = req.next_chunk()
        done[p["file"]] = {"id": resp["id"], "publishAt": p["publishAt"]}
        _save_ledger(done)
        print("uploaded", resp["id"], p["title"], "->", p["publishAt"])
        if p.get("playlist") in lists:  # optional: playlist title (made by yt_channel)
            yt.playlistItems().insert(part="snippet", body={"snippet": {
                "playlistId": lists[p["playlist"]], "resourceId": {"kind": "youtube#video", "videoId": resp["id"]}}}).execute()


READ_ONLY = ("uploadStatus", "failureReason", "rejectionReason", "madeForKids")


def reschedule_body(video_id, current_status, publish_at):
    """videos.update(part="status") REPLACES the whole status part, so re-send every current writable field
    (license, embeddable, publicStatsViewable, containsSyntheticMedia...) and drop the read-only ones."""
    _utc(publish_at)        # format only; reschedule() also requires a future time
    status = {k: v for k, v in (current_status or {}).items() if k not in READ_ONLY}
    status.update(privacyStatus="private", publishAt=publish_at)
    if current_status is None:      # no status to re-send; a real one is never given a value it did not have
        status["selfDeclaredMadeForKids"] = False
    return {"id": video_id, "status": status}


def reschedule(video_id, publish_at, go, now=None):
    _check_future(publish_at, now, f"video {video_id}")
    print(("LIVE" if go else "DRY RUN, nothing sent"), "reschedule", video_id, "->", publish_at)
    if not go:
        return
    from googleapiclient.discovery import build
    yt = build("youtube", "v3", credentials=_creds())
    items = yt.videos().list(part="status", id=video_id).execute().get("items", [])
    if not items:
        sys.exit(f"video {video_id} not found on this channel")
    privacy = items[0]["status"].get("privacyStatus")
    if privacy != "private":
        sys.exit(f"video {video_id} is {privacy or 'of unknown privacy'}, not private: only a waiting video can move")
    yt.videos().update(part="status", body=reschedule_body(video_id, items[0]["status"], publish_at)).execute()
    done = json.loads(LEDGER.read_text(encoding="utf-8")) if LEDGER.exists() else {}
    for v in done.values():
        if v.get("id") == video_id:
            v["publishAt"] = publish_at
    _save_ledger(done)


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["auth"]:
        auth()
    elif a[:1] == ["upload"] and len(a) >= 2:
        lim = int(a[a.index("--limit") + 1]) if "--limit" in a else 100
        upload(a[1], lim, "--yes" in a)
    elif a[:1] == ["reschedule"] and len(a) >= 3:
        reschedule(a[1], a[2], "--yes" in a)
    else:
        print(__doc__)
