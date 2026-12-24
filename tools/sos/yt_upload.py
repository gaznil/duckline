"""Direct YouTube Data API uploader with scheduled publish times (official API, user's own Google project).

Secrets live OUTSIDE the repo in $SOS_HOME (default ~/.social-os): client_secret.json = Desktop-type OAuth
client, token.json = created by `auth`. Nothing here is committed.

Commands:
  python -m tools.sos.yt_upload auth
  python -m tools.sos.yt_upload upload PLAN.json [--limit N] [--yes]     (no --yes = dry run, uploads nothing)
  python -m tools.sos.yt_upload reschedule VIDEO_ID 2026-12-21T12:30:00Z [--yes]   (moves a scheduled video, 50 units)

PLAN.json = list of {"file": "videos/a.mp4", "title": "...", "description": "...", "tags": ["..."],
                     "publishAt": "2026-12-12T13:30:00Z", "playlist": "<playlist title>" (optional),
                     "lang": "en" (optional, default $SOS_YT_LANG or en),
                     "is_ai_generated": false (optional; true sets status.containsSyntheticMedia)}
Pipeline items carry "source": "pipeline" and "fresh": true; upload them with --limit 1 (one fresh video a day).
Each upload is private + status.publishAt (YouTube flips it public by itself). Done files are logged in
LEDGER (same folder) so a re-run never uploads twice. Google limit: 100 uploads/day (own bucket, 1 unit each).
"""
import json
import os
import sys
from pathlib import Path

SECRETS = Path(os.environ.get("SOS_HOME") or Path.home() / ".social-os")
LANG = os.environ.get("SOS_YT_LANG", "en")
CLIENT = SECRETS / "client_secret.json"
TOKEN = SECRETS / "token.json"
LEDGER = SECRETS / "yt_uploaded.json"
SCOPES = ["https://www.googleapis.com/auth/youtube"]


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


def upload(plan_path, limit, go):
    plan = json.loads(Path(plan_path).read_text(encoding="utf-8"))
    done = json.loads(LEDGER.read_text(encoding="utf-8")) if LEDGER.exists() else {}
    todo = [p for p in plan if p["file"] not in done][:limit]
    print(f"{len(todo)} to upload ({len(done)} already done). {'LIVE' if go else 'DRY RUN, nothing sent'}")
    if not go:
        for p in todo:
            print(" -", Path(p["file"]).name, "|", p["title"], "|", p["publishAt"],
                  "| exists" if Path(p["file"]).exists() else "| FILE MISSING")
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
        LEDGER.write_text(json.dumps(done, indent=1), encoding="utf-8")
        print("uploaded", resp["id"], p["title"], "->", p["publishAt"])
        if p.get("playlist") in lists:  # optional: playlist title (made by yt_channel)
            yt.playlistItems().insert(part="snippet", body={"snippet": {
                "playlistId": lists[p["playlist"]], "resourceId": {"kind": "youtube#video", "videoId": resp["id"]}}}).execute()


READ_ONLY = ("uploadStatus", "failureReason", "rejectionReason", "madeForKids")


def reschedule_body(video_id, current_status, publish_at):
    """videos.update(part="status") REPLACES the whole status part, so re-send every current writable field
    (license, embeddable, publicStatsViewable, containsSyntheticMedia...) and drop the read-only ones."""
    if not publish_at.endswith("Z"):
        raise ValueError("publish_at must be UTC ISO ending in Z, e.g. 2026-12-21T12:30:00Z")
    status = {k: v for k, v in (current_status or {}).items() if k not in READ_ONLY}
    status.update(privacyStatus="private", publishAt=publish_at)
    status.setdefault("selfDeclaredMadeForKids", False)
    return {"id": video_id, "status": status}


def reschedule(video_id, publish_at, go):
    print(("LIVE" if go else "DRY RUN, nothing sent"), "reschedule", video_id, "->", publish_at)
    if not go:
        return
    from googleapiclient.discovery import build
    yt = build("youtube", "v3", credentials=_creds())
    items = yt.videos().list(part="status", id=video_id).execute().get("items", [])
    if not items:
        sys.exit(f"video {video_id} not found on this channel")
    yt.videos().update(part="status", body=reschedule_body(video_id, items[0]["status"], publish_at)).execute()
    done = json.loads(LEDGER.read_text(encoding="utf-8")) if LEDGER.exists() else {}
    for v in done.values():
        if v.get("id") == video_id:
            v["publishAt"] = publish_at
    LEDGER.write_text(json.dumps(done, indent=1), encoding="utf-8")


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
