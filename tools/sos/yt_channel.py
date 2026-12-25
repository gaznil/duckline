"""Set a YouTube channel's About text, keywords, banner and playlists (official Data API, same login as yt_upload).

  python -m tools.sos.yt_channel apply CHANNEL.json          (dry run: shows what would change)
  python -m tools.sos.yt_channel apply CHANNEL.json --yes    (applies; needs the user's yes)

CHANNEL.json (keep it in private/): {"description": "...", "keywords": ["AI tools", ...],
  "banner": "images/banner.png", "playlists": [{"title": "...", "description": "..."}]}
Playlists that already exist (same title) are skipped. Created playlist ids are printed and saved next to
CHANNEL.json as playlists.json so the upload plan can use them. Not settable by API: avatar, links, handle.
"""
import json
import sys
from pathlib import Path

from tools.sos.yt_upload import _creds


def _kw(words):
    return " ".join(f'"{w}"' if " " in w else w for w in words)


def apply(cfg_path, go):
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload
    cfg = json.loads(Path(cfg_path).read_text(encoding="utf-8"))
    yt = build("youtube", "v3", credentials=_creds())
    ch = yt.channels().list(part="brandingSettings", mine=True).execute()["items"][0]
    b = ch["brandingSettings"]
    b.setdefault("channel", {})
    old = dict(b["channel"])
    if "description" in cfg:
        b["channel"]["description"] = cfg["description"]
    if "keywords" in cfg:
        b["channel"]["keywords"] = _kw(cfg["keywords"])
    have = {p["snippet"]["title"]: p["id"] for p in
            yt.playlists().list(part="snippet", mine=True, maxResults=50).execute().get("items", [])}
    new_pl = [p for p in cfg.get("playlists", []) if p["title"] not in have]
    print("About (old):", repr(old.get("description", ""))[:200])
    print("About (new):", repr(b["channel"].get("description", ""))[:200])
    print("Keywords:", b["channel"].get("keywords"))
    print("Banner:", cfg.get("banner") or "-")
    print("New playlists:", [p["title"] for p in new_pl], "| existing:", list(have))
    if not go:
        print("\nDRY RUN. Nothing changed. Add --yes after the user's yes.")
        return
    if cfg.get("banner"):
        r = yt.channelBanners().insert(media_body=MediaFileUpload(cfg["banner"], mimetype="image/png")).execute()
        b.setdefault("image", {})["bannerExternalUrl"] = r["url"]
    yt.channels().update(part="brandingSettings", body={"id": ch["id"], "brandingSettings": b}).execute()
    print("Channel updated.")
    for p in new_pl:
        r = yt.playlists().insert(part="snippet,status", body={
            "snippet": {"title": p["title"], "description": p.get("description", "")},
            "status": {"privacyStatus": "public"}}).execute()
        have[p["title"]] = r["id"]
        print("playlist", r["id"], p["title"])
    out = Path(cfg_path).with_name("playlists.json")
    out.write_text(json.dumps(have, indent=1, ensure_ascii=False), encoding="utf-8")
    print("Saved", out)


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) >= 2 and a[0] == "apply":
        apply(a[1], "--yes" in a)
    else:
        sys.exit(__doc__)
