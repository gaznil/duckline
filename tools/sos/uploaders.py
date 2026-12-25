"""The two automatic posting options, for a video that is a file on this computer: Composio and Postiz.
Every answer is JSON; every error is {"error": ...} with exit code 2. What each option costs, how to set it up and a
test that publishes nothing: pipeline/POSTING.md.

Keys come only from the environment variables COMPOSIO_API_KEY and POSTIZ_API_KEY. They are never printed, never
written and never an argument. POSTIZ_URL is only for your own Postiz server (https://<server>/api/public/v1).

Commands (python -m tools.sos.uploaders ...):
  check                       for each option: is a key set, does it work, which Instagram channels it has
  composio-file VIDEO.mp4     uploads the file and prints {"name", "mimetype", "s3key"} = `video_file` of the
                              Composio tool INSTAGRAM_POST_IG_USER_MEDIA. Publishes nothing
  composio-container --job JOB
  composio-container VIDEO.mp4 --account ID --caption-file TEXT.txt [--ai]
                              uploads the file, makes a hidden Instagram container of it and waits until it is
                              FINISHED: prints {"creation_id", "status", "username"}. Publishes nothing. The account's
                              connection = config `composio_connections`; --job takes video, caption, AI label, cover
                              and account from the job
  postiz VIDEO.mp4 --channel ID --caption-file TEXT.txt [--ai] --draft
                              a draft inside Postiz. Publishes nothing
  postiz VIDEO.mp4 --channel ID [--caption-file TEXT.txt] --now --job JOB
                              publishes, only for a job of the pipeline that is sending its reel this minute and only
                              what its release yes covers: video, caption, AI label, and the channel of the job's
                              account (config `postiz_channels`)
  postiz-status POST_ID       what became of a post ("not found" is an answer, not an error)
  postiz-status --channel ID  the posts of the last 30 days on that channel, for when no post id came back

A post is never sent twice by itself. An error of `postiz` carries "outcome": "nothing_posted" (the service said no, or it
was never asked), "refused" (the job is not being sent by this call; an earlier call may have posted) or "unknown" (no
clear answer: look it up, never repeat it).
"""
import argparse
import hashlib
import html
import http.client
import json
import os
import re
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from tools.pipeline import job as J
from tools.pipeline import post as P
from tools.pipeline.config import composio_connection, load_config, postiz_channel

ROOT = Path(__file__).resolve().parents[2]
COMPOSIO = "https://backend.composio.dev/api/v3.1"
POSTIZ = "https://api.postiz.com/public/v1"
KEYS = ("COMPOSIO_API_KEY", "POSTIZ_API_KEY")
INSTAGRAM = ("instagram", "instagram-standalone")       # Postiz' names for the two ways to connect an account
REEL = "instagram.reel"
LOOK_BACK, PAGE = 30, 100                               # days; Postiz' page size, if it ever cuts a list
CHUNK = 1024 * 1024                                     # files are read and sent in pieces, never whole
CONTAINER_WAIT, CONTAINER_POLL = 600, 5                 # seconds until a video has to be ready, and between two looks
UPLOAD_TIMEOUT, ANSWER_TIMEOUT = 120, 60                # seconds without a sign of life, not for the whole upload
WHY = {401: "the key is wrong or no longer valid", 403: "this key may not do that",
       404: "the address or the id does not exist", 413: "the file or the text is too large for this service",
       415: "this kind of file is not accepted: use an MP4 (H.264 video, AAC sound)",
       429: "too many requests: wait an hour, then try again"}


class UploadError(Exception):
    """status = the HTTP answer, None when there was none. unknown = nobody can say what the service did."""
    def __init__(self, text, status=None, unknown=False):
        super().__init__(text)
        self.status, self.unknown = status, unknown


class Asked(UploadError):
    """This attempt already asked Postiz to publish: only a look there can say what became of it."""


class Refused(UploadError):
    """The job is not being sent by this call: it posted nothing, but says nothing about any earlier call."""


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect would carry the key to another address."""
    def redirect_request(self, *args, **kw):
        return None


OPENER = urllib.request.build_opener(NoRedirect)


def _clean(text):
    """No key leaves in any text, whoever wrote the text."""
    for name in KEYS:
        value = os.environ.get(name, "").strip()
        if value:
            text = text.replace(value, "***").replace(json.dumps(value)[1:-1], "***")
    return text


def _out(obj):
    print(_clean(json.dumps(obj, ensure_ascii=False, indent=2)))


def key(name):
    value = os.environ.get(name, "").strip()
    if not value:
        raise UploadError(f"{name} is not set. How to set it: pipeline/POSTING.md")
    if not re.fullmatch(r"[\x21-\x7e]+", value):        # http.client would name the whole value in its error
        raise UploadError(f"{name} holds a space or a character no key has: copy the key again")
    return value


def _secure(url, what):
    """https, or this computer itself: a key or a video never travels in the open."""
    parts = urllib.parse.urlsplit(url)
    if parts.hostname and "@" not in parts.netloc and (
            parts.scheme == "https" or parts.scheme == "http" and parts.hostname in ("localhost", "127.0.0.1")):
        return url
    raise UploadError(f"{what} must be an address that starts with https://")


def postiz_url():
    return _secure((os.environ.get("POSTIZ_URL", "").strip() or POSTIZ).rstrip("/"), "POSTIZ_URL")


def _detail(error):
    """What the service itself says about an error, short."""
    try:
        text = error.read(4000).decode("utf-8", "replace")
    except (OSError, http.client.HTTPException):
        return ""
    try:
        said = json.loads(text)
        said = said.get("error", said) if isinstance(said, dict) else said
        said = said.get("message") or said.get("msg") or said if isinstance(said, dict) else said
        text = said if isinstance(said, str) else json.dumps(said, ensure_ascii=False)
    except ValueError:
        if "<" in text:                                 # an error page
            return ""
    return " ".join(text.split())[:300]


def request(who, method, url, headers=None, data=None, timeout=None, quiet=False):
    """One call, never repeated. -> the answer's bytes. quiet = do not repeat what the service says."""
    req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    try:
        with OPENER.open(req, timeout=timeout or ANSWER_TIMEOUT) as answer:
            return answer.read()
    except urllib.error.HTTPError as e:
        with e:
            said = "" if quiet else _detail(e)
        why = WHY.get(e.code) or ("it has a problem of its own" if e.code >= 500 else "it refused")
        # only a plain "no" proves that nothing happened; a gateway error can hide a yes
        raise UploadError(f"{who} answered {e.code}: {why}" + (f" ({said})" if said else ""), e.code,
                          unknown=not 400 <= e.code < 500 or e.code == 408) from None
    except (OSError, http.client.HTTPException) as e:   # URLError and timeouts are OSError
        reason = getattr(e, "reason", None) or e
        # a service that refuses a large file may close the line before its answer arrives
        cut = data is not None and not isinstance(data, bytes) and isinstance(
            reason, (ConnectionResetError, ConnectionAbortedError, BrokenPipeError, ssl.SSLEOFError))
        raise UploadError(f"no clear answer from {who} ({reason.__class__.__name__}: {reason})"
                          + (": the upload was cut off, the file may be too large for this service" if cut else ""),
                          unknown=True) from None


def _json(who, raw):
    try:
        return json.loads(raw)
    except ValueError:
        raise UploadError(f"{who} answered something that is not JSON", unknown=True) from None


def _body(fields):
    return json.dumps(fields, ensure_ascii=False).encode("utf-8")


# ---------- files ----------
def video(path):
    """The path and size of an MP4 that is really there."""
    path = Path(path)
    if not path.is_file():
        raise UploadError(f"no such file: {path}")
    with open(path, "rb") as f:
        if f.read(12)[4:8] != b"ftyp":
            raise UploadError(f"{path.name} is not an MP4 file")
    return path, path.stat().st_size


def pieces(path, size, head=b"", tail=b""):
    """head, the file in chunks, tail. A file that changes while it is sent stops the upload."""
    if head:
        yield head
    sent = 0
    with open(path, "rb") as f:
        while chunk := f.read(CHUNK):
            sent += len(chunk)
            if sent > size:
                break
            yield chunk
    if sent != size:
        raise UploadError(f"{path.name} changed while it was uploaded")
    if tail:
        yield tail


def _name(path):
    """A file name that is safe in a header."""
    return re.sub(r"[^A-Za-z0-9._-]", "_", path.name)


# ---------- Composio ----------
def composio_file(path):
    auth = {"x-api-key": key("COMPOSIO_API_KEY")}
    path, size = video(path)
    with open(path, "rb") as f:
        md5 = hashlib.file_digest(f, "md5").hexdigest()
    meta = {"filename": _name(path), "mimetype": "video/mp4"}
    answer = _json("Composio", request("Composio", "POST", f"{COMPOSIO}/files/upload/request",
                                       {**auth, "Content-Type": "application/json"},
                                       _body({"toolkit_slug": "instagram", "md5": md5, **meta,
                                              "tool_slug": "INSTAGRAM_POST_IG_USER_MEDIA"})))
    where, s3key = (answer.get("new_presigned_url"), answer.get("key")) if isinstance(answer, dict) else (None, None)
    if not (isinstance(where, str) and where and isinstance(s3key, str) and s3key):
        raise UploadError("Composio gave no place to upload to (`new_presigned_url` and `key` expected)")
    store = (answer.get("metadata") or {}).get("storage_backend")
    if store not in ("s3", "azure_blob_storage"):
        raise UploadError(f"Composio names a storage this tool does not know: {store!r}")
    headers = {"Content-Type": meta["mimetype"], "Content-Length": str(size),
               **({"x-ms-blob-type": "BlockBlob"} if store == "azure_blob_storage" else {})}
    # the address itself is a kind of key, and the storage repeats parts of it in its errors: neither is shown
    request("the file storage of Composio", "PUT", _secure(where, "the upload address from Composio"), headers,
            pieces(path, size), UPLOAD_TIMEOUT, quiet=True)
    return {"name": meta["filename"], "mimetype": meta["mimetype"], "s3key": s3key}


def composio_run(connection, slug, arguments):
    """One Composio tool, run with the key: file, key and connection must belong to the same project."""
    answer = _json("Composio", request("Composio", "POST", f"{COMPOSIO}/tools/execute/{slug}", {
        "x-api-key": key("COMPOSIO_API_KEY"), "Content-Type": "application/json"}, _body({
            "connected_account_id": connection["id"], "user_id": connection["user_id"], "arguments": arguments})))
    if not (isinstance(answer, dict) and answer.get("successful") is True and isinstance(answer.get("data"), dict)):
        why = answer.get("error") if isinstance(answer, dict) else None
        raise UploadError(f"{slug} failed: " + " ".join(str(why or "no reason given").split())[:300])
    return answer["data"]


def composio_connections():
    """The Instagram connections in the project of the key."""
    answer = _json("Composio", request("Composio", "GET", f"{COMPOSIO}/connected_accounts?toolkit_slugs=instagram&limit=100",
                                       {"x-api-key": key("COMPOSIO_API_KEY")}))
    rows = answer.get("items") if isinstance(answer, dict) else None
    if not isinstance(rows, list) or not all(isinstance(c, dict) for c in rows):
        raise UploadError("Composio did not answer with a list of connections")
    return [{"id": c["id"], "alias": c.get("alias"), "status": c.get("status"), "user_id": c.get("user_id")}
            for c in rows if (c.get("toolkit") or {}).get("slug") == "instagram" and c.get("id")]


def composio_container(args):
    cfg = load_config(ROOT)
    if args.job:
        if args.video or args.account or args.caption_file or args.ai:
            raise UploadError("--job takes everything from the job: give nothing else")
        folder = Path(cfg["jobs_dir"]) / J.check_id(args.job)
        job = J.load(folder / "job.json")
        P.require_approved(job, REEL, bases=[folder, ROOT])
        post, account = job["data"]["post"], job["data"].get("account")
        path, caption, ai, cover = (post["video"], post["caption"], post["ai_disclosure"]["needed"],
                                    str(post.get("cover") or ""))
    else:
        if not (args.video and args.account and args.caption_file):
            raise UploadError("give --job <job id>, or a video with --account and --caption-file")
        path, account, ai, cover = args.video, args.account, args.ai, ""
        caption = Path(args.caption_file).read_text(encoding="utf-8-sig")
    video(path)
    wanted = composio_connection(cfg, account)
    connection = next((c for c in composio_connections() if c["id"] == wanted), None)
    if not connection:
        raise UploadError(f"the project of this key has no Instagram connection '{wanted}': see pipeline/POSTING.md")
    if connection["status"] != "ACTIVE":
        raise UploadError(f"the Instagram connection '{wanted}' is {connection['status']}: connect it again")
    who = composio_run(connection, "INSTAGRAM_GET_USER_INFO", {})
    if not who.get("id"):
        raise UploadError("Instagram did not say which account this is")
    fields = {"ig_user_id": str(who["id"]), "media_type": "REELS", "caption": caption.strip(),
              "is_ai_generated": bool(ai), "video_file": composio_file(path)}
    if cover.startswith("https://"):
        fields["cover_url"] = cover
    made = composio_run(connection, "INSTAGRAM_POST_IG_USER_MEDIA", fields).get("id")
    if not made:
        raise UploadError("Instagram gave no container id: nothing was posted")
    end = time.monotonic() + CONTAINER_WAIT
    while True:
        state = composio_run(connection, "INSTAGRAM_GET_POST_STATUS", {"creation_id": str(made)})
        code = state.get("status_code")
        if code == "FINISHED":
            return {"creation_id": str(made), "status": code, "username": who.get("username")}
        if code in ("ERROR", "EXPIRED", "PUBLISHED"):
            raise UploadError(f"the container {made} is {code}: {state.get('status')}")
        if time.monotonic() >= end:
            raise UploadError(f"Instagram is still working on the container {made} (nothing is posted): look again later")
        time.sleep(CONTAINER_POLL)


# ---------- Postiz ----------
def postiz(method, path, data=None, headers=None, timeout=None):
    raw = request("Postiz", method, postiz_url() + path, {"Authorization": key("POSTIZ_API_KEY"), **(headers or {})},
                  data, timeout)
    return _json("Postiz", raw)


def channels():
    """The Instagram channels of this Postiz account."""
    answer = postiz("GET", "/integrations")
    if not isinstance(answer, list) or not all(isinstance(c, dict) for c in answer):
        raise UploadError("Postiz did not answer with a list of channels")
    return [c for c in answer if c.get("identifier") in INSTAGRAM and c.get("id")]


def channel(wanted):
    """The channel with this id, never "the only one there is"."""
    there = channels()
    found = next((c for c in there if c["id"] == wanted), None)
    if not found:
        raise UploadError(f"'{wanted}' is not an Instagram channel of this Postiz account. It has: "
                          + ("; ".join(f"{c.get('name')} = {c['id']}" for c in there) or "none"))
    if found.get("disabled"):
        raise UploadError(f"the channel {found.get('name')} is switched off in Postiz")
    return found


def as_content(caption):
    """A caption as Postiz takes it: every line in its own <p>, and no character that is read as a tag."""
    lines = caption.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    return "".join(f"<p>{html.escape(line, quote=False)}</p>" for line in lines)


def _upload(path):
    path, size = video(path)
    edge = uuid.uuid4().hex
    head = (f'--{edge}\r\nContent-Disposition: form-data; name="file"; filename="{_name(path)}"\r\n'
            "Content-Type: video/mp4\r\n\r\n").encode("ascii")
    tail = f"\r\n--{edge}--\r\n".encode("ascii")
    answer = postiz("POST", "/upload", pieces(path, size, head, tail), {
        "Content-Type": f"multipart/form-data; boundary={edge}",
        "Content-Length": str(len(head) + size + len(tail))}, UPLOAD_TIMEOUT)
    ready = isinstance(answer, dict) and answer.get("status", "ready") == "ready"
    if not (ready and isinstance(answer.get("id"), str) and isinstance(answer.get("path"), str)):
        raise UploadError("the upload to Postiz did not finish (`id` and `path` of a ready file expected)")
    return {"id": answer["id"], "path": answer["path"]}


class Release:
    """The job behind `--now`: may its reel go out right now, and only once per attempt?"""
    def __init__(self, job_id):
        try:
            self.cfg = load_config(ROOT)
            self.path = Path(self.cfg["jobs_dir"]) / J.check_id(job_id) / "job.json"
        except ValueError as e:
            raise Refused(str(e)) from None
        self.check()

    def check(self):
        try:
            job = J.load(self.path)
            entry = next((s for s in job["data"].get("sent", []) if s["target"] == REEL), {})
            if entry.get("status") == "sending" and self.mark(entry.get("attempt") or 1).exists():
                raise Asked(f"attempt {entry.get('attempt') or 1} of this job already asked Postiz to publish. Look it "
                            "up (`postiz-status`), never send it again on your own")     # first: an old one too
            self.attempt = P.require_sending(job, REEL, "postiz", bases=[self.path.parent, ROOT])
        except ValueError as e:
            raise Refused(str(e)) from None
        self.post, self.stamp = job["data"]["post"], job["history"]["release"]["stamp"]
        self.account = job["data"].get("account")

    def mark(self, attempt=None):
        """The file that says this attempt has asked Postiz to publish."""
        return self.path.parent / f"postiz-{REEL}-a{attempt or self.attempt}.json"

    def goes_to(self, wanted):
        """The yes names an account: only its own channel."""
        own = postiz_channel(self.cfg, self.account)
        if wanted != own:
            raise UploadError(f"--channel {wanted} is not the channel of this job's account '{self.account}': "
                              f"`postiz_channels` in the config file says {own}")

    def covers(self, path, caption, ai):
        with open(path, "rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != self.stamp.get("video_file"):
                raise UploadError(f"{path} is not the video the owner said yes to")
        if caption is not None and caption.strip() != self.post["caption"].strip():
            raise UploadError("the caption file is not the caption the owner said yes to")
        if ai and not self.post["ai_disclosure"]["needed"]:
            raise UploadError("--ai: the release message said the AI label is off")

    def claim(self):
        """Everything again after the upload, then the mark that lets one call through. The lock keeps `sent` and
        `cancel` out for that moment."""
        before = self.attempt
        with J.locked(self.path):
            self.check()
            if self.attempt != before:
                raise Refused("this job was sent again by someone else during the upload")
            try:
                with open(self.mark(), "x", encoding="utf-8") as f:
                    f.write("{}")
            except FileExistsError:
                raise Asked("another call for this attempt is publishing already") from None


def postiz_post(args):
    if args.now and not args.job:
        raise UploadError("--now needs --job <job id>: only a job with the owner's yes is published")
    if args.job and not args.now:
        raise UploadError("--job goes with --now only: a draft belongs to no job")
    if args.draft and not args.caption_file:
        raise UploadError("--draft needs --caption-file")
    path, _ = video(args.video)
    text = Path(args.caption_file).read_text(encoding="utf-8-sig") if args.caption_file else None
    release = args.release = Release(args.job) if args.now else None
    if release:
        release.goes_to(args.channel)
        release.covers(path, text, args.ai)
        text = release.post["caption"]
    ai = release.post["ai_disclosure"]["needed"] if release else args.ai
    where = channel(args.channel)
    file = _upload(path)
    body = _body({
        "type": "now" if release else "draft", "shortLink": False, "tags": [],
        "date": f"{datetime.now(timezone.utc):%Y-%m-%dT%H:%M:%S}.000Z",
        "posts": [{"integration": {"id": where["id"]},
                   "value": [{"content": as_content(text.strip()), "image": [file]}],
                   "settings": {"__type": where["identifier"], "post_type": "post", "made_with_ai": ai}}]})
    if release:
        release.covers(path, None, False)           # the file may have been replaced while it was uploaded
        release.claim()
    args.asked = True                               # from here on only a plain "no" means nothing happened
    answer = postiz("POST", "/posts", body, {"Content-Type": "application/json"})
    made = answer[0] if isinstance(answer, list) and len(answer) == 1 and isinstance(answer[0], dict) else {}
    if not (isinstance(made.get("postId"), str) and made["postId"]):
        raise UploadError("Postiz took the post but gave no post id", unknown=True)
    result = {"post_id": made["postId"], "type": "now" if release else "draft", "channel": where.get("name"),
              "video_url": file["path"]}
    if release:
        try:
            J.write_json(release.mark(), result)
        except OSError as e:                        # the post is out: that is what has to be said
            result["warning"] = f"the post id could not be saved in the job folder ({e.__class__.__name__}): keep it"
    return result


def _posts():
    """-> (the posts of the last LOOK_BACK days, how far this looked). Without `page` Postiz answers with every post of
    the range; exactly one page or more in full pages may be a cut list all the same, and then nothing is "not there"."""
    now = datetime.now(timezone.utc)
    span = {k: f"{t:%Y-%m-%dT%H:%M:%S}.000Z" for k, t in (("startDate", now - timedelta(days=LOOK_BACK)),
                                                          ("endDate", now + timedelta(days=1)))}
    answer = postiz("GET", "/posts?" + urllib.parse.urlencode(span))
    found = answer.get("posts") if isinstance(answer, dict) else None
    if not isinstance(found, list) or not all(isinstance(p, dict) for p in found):
        raise UploadError("Postiz did not answer with a list of posts")
    looked = {"looked": f"the posts of the last {LOOK_BACK} days"}
    if found and len(found) % PAGE == 0:
        looked["cut_short"] = (f"Postiz answered with exactly {len(found)} posts, so some may be missing: look in "
                               "its calendar")
    return found, looked


def _state(p):
    """releaseId = the id of the post on Instagram. "missing" = Postiz posted it and does not know the id."""
    ref = p.get("releaseId")
    known = isinstance(ref, str) and ref.isascii() and ref.isdigit()
    out = {"post_id": p.get("id"), "state": p.get("state"), "media_id": ref if known else None,
           "url": p.get("releaseURL") or None, "error": p.get("error"), "note": p.get("note")}
    if p.get("state") == "PUBLISHED" and not known:
        out["media_id_why"] = (f"Postiz gives no Instagram id for it (releaseId: {ref!r}): find it by the link or "
                               "the caption")
    return out


def postiz_status(args):
    if bool(args.post_id) == bool(args.channel):
        raise UploadError("give a post id, or --channel <id>")
    found, looked = _posts()
    if args.channel:
        rows = [{**_state(p), "publish_date": p.get("publishDate"),
                 "text": " ".join(html.unescape(re.sub(r"<[^>]*>", " ", p.get("content") or "")).split())[:80]}
                for p in found if (p.get("integration") or {}).get("id") == args.channel]
        return {"channel": args.channel, "posts": rows, **looked}
    mine = next((p for p in found if p.get("id") == args.post_id), None)
    return _state(mine) if mine else {
        "post_id": args.post_id, "state": "unclear" if "cut_short" in looked else "not found", **looked}


# ---------- check ----------
def check():
    def line(name, read):
        if not os.environ.get(name, "").strip():
            return {"key": "not set", "says": f"{name} is not set: this option is off. Setup: pipeline/POSTING.md"}
        try:
            return {"key": "set", "works": True, **read()}
        except UploadError as e:
            return {"key": "set", "works": False, "says": str(e)}

    def composio():
        found = [{k: c[k] for k in ("id", "alias", "status")} for c in composio_connections()]
        return {"says": "the key works" + ("" if found else ", but no Instagram is connected in its project"),
                "instagram_connections": found}

    def read_postiz():
        found = [{"name": c.get("name"), "id": c["id"], "disabled": bool(c.get("disabled"))} for c in channels()]
        return {"says": "the key works" + ("" if found else ", but no Instagram channel is connected in Postiz"),
                "instagram_channels": found}
    return {"composio": line("COMPOSIO_API_KEY", composio), "postiz": line("POSTIZ_API_KEY", read_postiz)}


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise UploadError(message)


def build_parser():
    ap = Parser(prog="python -m tools.sos.uploaders", description=__doc__,
                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True, parser_class=Parser)
    sub.add_parser("check")
    sub.add_parser("composio-file").add_argument("video")
    p = sub.add_parser("composio-container", allow_abbrev=False)
    p.add_argument("video", nargs="?")
    p.add_argument("--account")
    p.add_argument("--caption-file")
    p.add_argument("--ai", action="store_true")
    p.add_argument("--job")
    p = sub.add_parser("postiz", allow_abbrev=False)
    p.add_argument("video")
    p.add_argument("--channel", required=True)
    p.add_argument("--caption-file")
    p.add_argument("--ai", action="store_true")
    kind = p.add_mutually_exclusive_group(required=True)
    kind.add_argument("--draft", action="store_true")
    kind.add_argument("--now", action="store_true")
    p.add_argument("--job")
    p = sub.add_parser("postiz-status")
    p.add_argument("post_id", nargs="?")
    p.add_argument("--channel")
    return ap


def _failed(e, args):
    out = {"error": _clean(str(e) or e.__class__.__name__)}
    if getattr(args, "cmd", None) == "postiz":
        # before the post itself was asked for (the upload of the file too) nothing can be out, unless another call of
        # this attempt got through meanwhile
        asked, plain_no = getattr(args, "asked", False), isinstance(e, UploadError) and not e.unknown
        release = getattr(args, "release", None)
        unknown = isinstance(e, Asked) or (not plain_no if asked else bool(release and release.mark().exists()))
        out["outcome"] = "unknown" if unknown else "refused" if isinstance(e, Refused) else "nothing_posted"
        if out["outcome"] == "refused":
            out["do"] = "this call posted nothing. Leave the ledger as it is, run send-plan and do what it says"
        if unknown:
            out["do"] = ("a draft may exist in Postiz: look there. Nothing was published" if args.draft else
                         "the reel may be out. Do not run this again and leave the ledger at `sending`: look it up "
                         "(`postiz-status --channel <id>`, then Instagram)")
    print(json.dumps(out, ensure_ascii=False))
    return 2


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    args = None
    try:
        args = build_parser().parse_args(argv)
        _out(check() if args.cmd == "check" else composio_file(args.video) if args.cmd == "composio-file" else
             composio_container(args) if args.cmd == "composio-container" else
             postiz_post(args) if args.cmd == "postiz" else postiz_status(args))
        return 0
    except SystemExit as e:                         # --help
        return e.code or 0
    except Exception as e:                          # every error is JSON, never a traceback
        return _failed(e, args)


if __name__ == "__main__":
    sys.exit(main())
