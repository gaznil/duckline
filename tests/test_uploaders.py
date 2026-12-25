"""The two automatic posting options against a fake service on this computer: no network, no real key."""
import contextlib
import hashlib
import io
import json
import os
import re
import ssl
import sys
import threading
import time
import unittest
import urllib.error
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_pipeline_cli_tools import run  # noqa: E402
from test_pipeline_stamp import REEL, StampBase  # noqa: E402
from tools.sos import uploaders as U  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
COMPOSIO_KEY, POSTIZ_KEY = "ck-test-0123456789", "pk-test-0123456789"
MP4 = b"\x00\x00\x00\x18ftypmp42" + bytes(range(256)) * 9000           # 2.2 MB: more than two chunks
RUN = "/tools/execute/"
CHANNELS = [{"id": "ch1", "name": "Example", "identifier": "instagram", "disabled": False},
            {"id": "ch2", "name": "Second", "identifier": "instagram-standalone", "disabled": False},
            {"id": "ch3", "name": "Off", "identifier": "instagram", "disabled": True},
            {"id": "x1", "name": "Other", "identifier": "x", "disabled": False}]


class Fake(BaseHTTPRequestHandler):
    """Answers what `server.answers[(method, path)]` says: (status, JSON or bytes) or a function of the request."""
    def _serve(self):
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length)
        path = self.path.split("?")[0]
        seen = {"method": self.command, "path": path, "query": self.path.partition("?")[2],
                "headers": {k.lower(): v for k, v in self.headers.items()}, "body": body}
        self.server.seen.append(seen)
        answer = self.server.answers.get((self.command, path), (404, {"message": "no such page"}))
        status, value, *headers = answer(seen) if callable(answer) else answer
        raw = value if isinstance(value, bytes) else json.dumps(value).encode()
        with contextlib.suppress(OSError):              # the client may have given up
            self.send_response(status)
            for name, text in headers:
                self.send_header(name, text)
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

    do_GET = do_POST = do_PUT = _serve

    def log_message(self, *args):
        pass


class UploadBase(StampBase):
    CFG = {"composio_connections": {"ig-example": "ca_1"}, "publish_route": "postiz", "postiz_channels": {"ig-example": "ch1", "ig-second": "ch2"}}

    def setUp(self):
        super().setUp()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
        self.server.daemon_threads = True
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        self.server.seen, self.server.answers = [], {
            ("GET", "/integrations"): (200, CHANNELS),
            ("POST", "/upload"): (200, {"id": "f1", "path": "https://files.example.com/f1.mp4", "name": "x"}),
            ("POST", "/posts"): (200, [{"postId": "p1", "integration": "ch1"}]),
            ("GET", "/posts"): (200, {"posts": []}),
            ("GET", "/connected_accounts"): (200, {"items": [
                {"id": "ca_1", "alias": "ex", "status": "ACTIVE", "user_id": "u1", "toolkit": {"slug": "instagram"}},
                {"id": "ca_x", "status": "ACTIVE", "user_id": "u1", "toolkit": {"slug": "x"}}]}),
            ("POST", RUN + "INSTAGRAM_GET_USER_INFO"): (200, {"successful": True, "data": {"id": "77", "username": "ex"}}),
            ("POST", RUN + "INSTAGRAM_POST_IG_USER_MEDIA"): (200, {"successful": True, "data": {"id": "c1"}}),
            ("POST", RUN + "INSTAGRAM_GET_POST_STATUS"): (200, {"successful": True, "data": {"status_code": "FINISHED"}}),
            ("POST", "/files/upload/request"): lambda r: (200, {
                "id": "r1", "key": "projects/a/reel.mp4", "new_presigned_url": self.url + "/store?sig=SECRETSIG",
                "metadata": {"storage_backend": "s3"}}),
            ("PUT", "/store"): (200, b"")}
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        for patch in (mock.patch.dict(os.environ, {"COMPOSIO_API_KEY": COMPOSIO_KEY, "POSTIZ_API_KEY": POSTIZ_KEY,
                                                   "POSTIZ_URL": self.url, "NO_PROXY": "127.0.0.1"}),
                      mock.patch.object(U, "COMPOSIO", self.url)):
            patch.start()
            self.addCleanup(patch.stop)
        self.mp4 = self.d / "my reel.mp4"
        self.mp4.write_bytes(MP4)
        self.text = self.d / "caption.txt"
        self.text.write_text("c #a #b #c", encoding="utf-8")

    def call(self, *argv, code=0):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            got = U.main([str(a) for a in argv])
        text = out.getvalue() + err.getvalue()
        for secret in (COMPOSIO_KEY, POSTIZ_KEY, "SECRETSIG"):
            self.assertNotIn(secret, text)
        self.assertEqual(got, code, text)
        return json.loads(out.getvalue())

    def answer(self, method, path, status, value=b"", *headers):
        self.server.answers[method, path] = (status, value, *headers)

    def asked(self, method=None, path=None):
        return [r for r in self.server.seen if (method or r["method"], path or r["path"]) == (r["method"], r["path"])]

    def draft(self, *extra, code=0, channel="ch1"):
        return self.call("postiz", self.mp4, "--channel", channel, "--caption-file", self.text, "--draft", *extra,
                         code=code)

    def ready(self, **kw):
        """A job with the owner's yes whose reel is marked sending on the postiz route."""
        self.yes(route="postiz", **kw)
        self.assertEqual(self.sent("sending")[0], 0)

    def now(self, *extra, code=0, video=None):
        return self.call("postiz", video or self.video, "--channel", "ch1", "--now", "--job", "j1", *extra, code=code)

    def make(self, *a, **kw):
        jid = super().make(*a, **kw)
        self.video.write_bytes(MP4)
        return jid


class ComposioTest(UploadBase):
    def test_the_file_goes_to_the_storage_and_its_key_comes_back(self):
        self.assertEqual(self.call("composio-file", self.mp4),
                         {"name": "my_reel.mp4", "mimetype": "video/mp4", "s3key": "projects/a/reel.mp4"})
        ask, put = self.server.seen
        self.assertEqual(ask["headers"]["x-api-key"], COMPOSIO_KEY)
        self.assertEqual(json.loads(ask["body"]), {
            "toolkit_slug": "instagram", "tool_slug": "INSTAGRAM_POST_IG_USER_MEDIA", "filename": "my_reel.mp4",
            "mimetype": "video/mp4", "md5": hashlib.md5(MP4).hexdigest()})
        self.assertEqual((put["method"], put["body"] == MP4, put["headers"]["content-type"]), ("PUT", True, "video/mp4"))
        self.assertNotIn(COMPOSIO_KEY, str(put["headers"]))             # the storage never sees the key

    def test_the_other_storage_needs_its_header(self):
        def azure(_):
            return 200, {"key": "k", "new_presigned_url": self.url + "/store", "metadata": {
                "storage_backend": "azure_blob_storage"}}
        self.server.answers["POST", "/files/upload/request"] = azure
        self.call("composio-file", self.mp4)
        self.assertEqual(self.server.seen[-1]["headers"]["x-ms-blob-type"], "BlockBlob")

    def test_errors_are_readable(self):
        self.answer("POST", "/files/upload/request", 401, {"error": {"message": f"bad key {COMPOSIO_KEY}", "code": 1}})
        out = self.call("composio-file", self.mp4, code=2)
        self.assertEqual(list(out), ["error"])
        self.assertIn("401: the key is wrong", out["error"])
        self.assertIn("bad key ***", out["error"])
        for value, word in (({"key": "k"}, "no place to upload"), ([], "no place to upload"),
                            ({"key": "k", "new_presigned_url": self.url, "metadata": {}}, "storage"),
                            ({"key": "k", "new_presigned_url": "http://files.example.com/x",
                              "metadata": {"storage_backend": "s3"}}, "https://"), (b"<html>", "not JSON")):
            self.answer("POST", "/files/upload/request", 200, value)
            self.assertIn(word, self.call("composio-file", self.mp4, code=2)["error"])

    def test_a_storage_error_does_not_repeat_the_address(self):
        self.answer("PUT", "/store", 403, b"<Error><StringToSign>SECRETSIG</StringToSign></Error>")
        self.assertIn("storage of Composio answered 403", self.call("composio-file", self.mp4, code=2)["error"])

    def test_the_file_must_be_an_mp4_and_stay_the_same(self):
        (self.d / "a.mp4").write_bytes(b"text")
        self.assertIn("not an MP4", self.call("composio-file", self.d / "a.mp4", code=2)["error"])
        self.assertIn("no such file", self.call("composio-file", self.d / "b.mp4", code=2)["error"])
        self.assertEqual(self.server.seen, [])
        with self.assertRaisesRegex(U.UploadError, "changed while"):
            list(U.pieces(self.mp4, len(MP4) + 1))
        with self.assertRaisesRegex(U.UploadError, "changed while"):
            list(U.pieces(self.mp4, len(MP4) - 1))

    def test_a_file_is_read_in_pieces(self):
        parts = list(U.pieces(self.mp4, len(MP4), b"head", b"tail"))
        self.assertEqual(b"".join(parts), b"head" + MP4 + b"tail")
        self.assertLessEqual(max(map(len, parts)), U.CHUNK)


class ContainerTest(UploadBase):
    def container(self, *extra, code=0, account="ig-example"):
        return self.call("composio-container", self.mp4, "--account", account, "--caption-file", self.text, *extra,
                         code=code)

    def made(self):
        return json.loads(self.asked("POST", RUN + "INSTAGRAM_POST_IG_USER_MEDIA")[-1]["body"])

    def test_it_waits_for_the_hidden_container_and_never_publishes(self):
        states = ["IN_PROGRESS", "FINISHED"]
        self.server.answers["POST", RUN + "INSTAGRAM_GET_POST_STATUS"] = lambda _: (200, {
            "successful": True, "data": {"status_code": states.pop(0)}})
        with mock.patch.object(U, "CONTAINER_POLL", 0):
            self.assertEqual(self.container("--ai"), {"creation_id": "c1", "status": "FINISHED", "username": "ex"})
        self.assertEqual(self.made(), {"connected_account_id": "ca_1", "user_id": "u1", "arguments": {
            "ig_user_id": "77", "media_type": "REELS", "caption": "c #a #b #c", "is_ai_generated": True,
            "video_file": {"name": "my_reel.mp4", "mimetype": "video/mp4", "s3key": "projects/a/reel.mp4"}}})
        self.assertFalse([r for r in self.server.seen if "PUBLISH" in r["path"].upper()])

    def test_only_the_connection_of_the_account(self):
        self.assertIn("composio_connections", self.container(account="ig-second", code=2)["error"])
        self.assertEqual(self.server.seen, [])
        self.cfg(composio_connections={"ig-example": "ca_x"})
        self.assertIn("no Instagram connection", self.container(code=2)["error"])
        self.answer("GET", "/connected_accounts", 200, {"items": [
            {"id": "ca_x", "status": "EXPIRED", "user_id": "u", "toolkit": {"slug": "instagram"}}]})
        self.assertIn("is EXPIRED", self.container(code=2)["error"])
        self.assertEqual(self.asked("POST"), [])

    def test_a_no_from_the_tool_is_an_error(self):
        self.answer("POST", RUN + "INSTAGRAM_POST_IG_USER_MEDIA", 200, {"successful": False, "error": "not allowed"})
        self.assertIn("not allowed", self.container(code=2)["error"])

    def test_a_container_that_fails_or_hangs_is_an_error(self):
        for state, word in (("ERROR", "is ERROR"), ("IN_PROGRESS", "still working")):
            self.answer("POST", RUN + "INSTAGRAM_GET_POST_STATUS", 200, {"successful": True, "data": {"status_code": state}})
            with mock.patch.object(U, "CONTAINER_WAIT", 0):
                self.assertIn(word, self.container(code=2)["error"])

    def test_a_job_gives_its_own_post(self):
        self.yes(route="composio")
        self.call("composio-container", "--job", "j1")
        post, got = self.job("j1")["data"]["post"], self.made()["arguments"]
        self.assertEqual((got["caption"], got["is_ai_generated"]),
                         (post["caption"].strip(), post["ai_disclosure"]["needed"]))
        self.assertIn("give nothing else", self.call("composio-container", self.mp4, "--job", "j1", code=2)["error"])


    def test_a_job_needs_the_yes_for_exactly_this_post(self):
        self.make(route="composio")
        self.release()
        self.call("composio-container", "--job", "j1", code=2)
        self.assertEqual(self.approve()[0], 0)
        self.video.write_bytes(MP4 + b"new")
        self.assertIn("video", self.call("composio-container", "--job", "j1", code=2)["error"])
        self.assertEqual(self.server.seen, [])


class KeyTest(UploadBase):
    def test_no_key_is_a_plain_line_not_an_error(self):
        for name in U.KEYS:
            os.environ.pop(name)
        out = self.call("check")
        for option in ("composio", "postiz"):
            self.assertEqual(out[option]["key"], "not set")
            self.assertIn("pipeline/POSTING.md", out[option]["says"])
        self.assertEqual(self.server.seen, [])
        self.assertIn("COMPOSIO_API_KEY is not set", self.call("composio-file", self.mp4, code=2)["error"])
        self.assertIn("POSTIZ_API_KEY is not set", self.draft(code=2)["error"])

    def test_check_lists_the_instagram_channels(self):
        out = self.call("check")
        self.assertTrue(out["composio"]["works"] and out["postiz"]["works"])
        self.assertEqual([(c["name"], c["id"], c["disabled"]) for c in out["postiz"]["instagram_channels"]],
                         [("Example", "ch1", False), ("Second", "ch2", False), ("Off", "ch3", True)])
        self.assertEqual(self.asked("GET", "/integrations")[0]["headers"]["authorization"], POSTIZ_KEY)
        self.assertEqual({r["method"] for r in self.server.seen}, {"GET"})

    def test_a_wrong_key_is_said(self):
        self.answer("GET", "/integrations", 401, {"msg": f"Invalid API key {POSTIZ_KEY}"})
        self.answer("GET", "/connected_accounts", 401, {})
        out = self.call("check")
        for option in ("composio", "postiz"):
            self.assertFalse(out[option]["works"])
            self.assertIn("the key is wrong", out[option]["says"])

    def test_a_broken_key_is_never_shown(self):
        for bad in ("pk-secret half", "pk-secret\nhalf", "pk-secr\u00e9t"):
            os.environ["POSTIZ_API_KEY"] = bad
            out = self.draft(code=2)
            self.assertIn("copy the key again", out["error"])
            self.assertNotIn("pk-secr", json.dumps(out))
        self.assertEqual(self.server.seen, [])

    def test_a_key_goes_only_to_a_safe_address(self):
        for bad in ("http://postiz.example.com/api", "ftp://x", "postiz.example.com", "https://a@b.example.com"):
            os.environ["POSTIZ_URL"] = bad
            self.assertIn("POSTIZ_URL must be", self.draft(code=2)["error"])
        os.environ["POSTIZ_URL"] = ""
        self.assertEqual(U.postiz_url(), "https://api.postiz.com/public/v1")
        os.environ["POSTIZ_URL"] = self.url
        self.answer("GET", "/integrations", 302, b"", ("Location", self.url + "/elsewhere"))
        self.assertIn("302", self.draft(code=2)["error"])
        self.assertEqual(self.asked(path="/elsewhere"), [])


class DraftTest(UploadBase):
    def test_a_draft(self):
        out = self.draft("--ai")
        self.assertEqual(out, {"post_id": "p1", "type": "draft", "channel": "Example",
                               "video_url": "https://files.example.com/f1.mp4"})
        self.assertEqual([(r["method"], r["path"]) for r in self.server.seen],
                         [("GET", "/integrations"), ("POST", "/upload"), ("POST", "/posts")])
        upload = self.server.seen[1]
        edge = upload["headers"]["content-type"].split("boundary=")[1]
        head, _, rest = upload["body"].partition(b"\r\n\r\n")
        self.assertEqual(head.decode(), f'--{edge}\r\nContent-Disposition: form-data; name="file"; filename='
                                        '"my_reel.mp4"\r\nContent-Type: video/mp4')
        self.assertEqual(rest, MP4 + f"\r\n--{edge}--\r\n".encode())
        body = json.loads(self.server.seen[2]["body"])
        self.assertRegex(body.pop("date"), r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.000Z$")
        self.assertEqual(body, {"type": "draft", "shortLink": False, "tags": [], "posts": [{
            "integration": {"id": "ch1"},
            "value": [{"content": "<p>c #a #b #c</p>",
                       "image": [{"id": "f1", "path": "https://files.example.com/f1.mp4"}]}],
            "settings": {"__type": "instagram", "post_type": "post", "made_with_ai": True}}]})

    def test_the_channel_says_its_own_kind(self):
        self.draft(channel="ch2")
        settings = json.loads(self.server.seen[-1]["body"])["posts"][0]["settings"]
        self.assertEqual(settings, {"__type": "instagram-standalone", "post_type": "post", "made_with_ai": False})

    def test_a_wrong_channel_uploads_nothing(self):
        for wanted, word in (("x1", "not an Instagram channel"), ("nope", "Example = ch1"), ("ch3", "switched off")):
            out = self.draft(channel=wanted, code=2)
            self.assertIn(word, out["error"])
            self.assertEqual(out["outcome"], "nothing_posted")
        self.assertEqual(self.asked("POST"), [])

    def test_the_caption_keeps_its_lines_and_characters(self):
        self.assertEqual(U.as_content("R&D: 3 < 5 > 2 \"now\"\r\n\r\nDon't <b>stop</b> &amp;\n#a"),
                         "<p>R&amp;D: 3 &lt; 5 &gt; 2 \"now\"</p><p></p>"
                         "<p>Don't &lt;b&gt;stop&lt;/b&gt; &amp;amp;</p><p>#a</p>")
        self.text.write_text("\ufeffÄ & 🎬\n\n#a\n", encoding="utf-8")
        self.draft()
        self.assertEqual(json.loads(self.server.seen[-1]["body"])["posts"][0]["value"][0]["content"],
                         "<p>Ä &amp; 🎬</p><p></p><p>#a</p>")

    def test_a_refused_upload_posts_nothing(self):
        for status, word in ((413, "too large"), (415, "not accepted"), (429, "wait an hour"), (500, "problem")):
            self.answer("POST", "/upload", status, {"message": "no"})
            out = self.draft(code=2)
            self.assertIn(f"{status}: ", out["error"])
            self.assertIn(word, out["error"])
            self.assertEqual(out["outcome"], "nothing_posted")
        self.assertEqual(self.asked("POST", "/posts"), [])

    def test_an_upload_that_is_cut_off_may_be_too_large(self):
        """A service may close the line in the middle of a file that is too large, before its answer arrives."""
        for error in (ConnectionResetError(10054, "reset"), ConnectionAbortedError(10053, "aborted"),
                      BrokenPipeError(32, "pipe"), ssl.SSLEOFError(8, "EOF")):
            with mock.patch.object(U.OPENER, "open", side_effect=urllib.error.URLError(error)):
                with self.assertRaisesRegex(U.UploadError, "the file may be too large"):
                    U._upload(self.mp4)
                with self.assertRaises(U.UploadError) as caught:            # not a file: nothing to say about its size
                    U.channels()
                self.assertNotIn("too large", str(caught.exception))
        with mock.patch.object(U.OPENER, "open", side_effect=urllib.error.URLError(ConnectionRefusedError(1, "no"))):
            with self.assertRaises(U.UploadError) as caught:
                U._upload(self.mp4)
            self.assertNotIn("too large", str(caught.exception))

    def test_an_unfinished_upload_posts_nothing(self):
        for value in ({"id": "f1"}, {"path": "https://x"}, {"id": "f1", "path": "https://x", "status": "processing"}, []):
            self.answer("POST", "/upload", 200, value)
            out = self.draft(code=2)
            self.assertIn("did not finish", out["error"])
            self.assertEqual(out["outcome"], "nothing_posted")
        self.assertEqual(self.asked("POST", "/posts"), [])

    def test_exactly_one_of_draft_and_now(self):
        base = ("postiz", self.mp4, "--channel", "ch1", "--caption-file", self.text)
        self.assertIn("required", self.call(*base, code=2)["error"])
        self.assertIn("not allowed", self.call(*base, "--draft", "--now", code=2)["error"])
        self.assertIn("--job goes with --now", self.call(*base, "--draft", "--job", "j1", code=2)["error"])
        self.assertIn("--caption-file", self.call("postiz", self.mp4, "--channel", "ch1", "--draft", code=2)["error"])
        self.assertEqual(self.server.seen, [])


class NowTest(UploadBase):
    """--now publishes: only what the ledger says is being sent, only what the yes covers, once per attempt."""
    def refuses(self, word, *extra, outcome="nothing_posted", **kw):
        posts = len(self.asked("POST", "/posts"))
        out = self.now(*extra, code=2, **kw)
        self.assertIn(word, out["error"])
        self.assertEqual(out["outcome"], outcome)
        self.assertEqual(len(self.asked("POST", "/posts")), posts)
        return out

    def test_the_approved_reel_goes_out(self):
        self.ready(ai_disclosure={"needed": True, "parts": ["voice"]})
        out = self.now("--caption-file", self.text)
        self.assertEqual((out["post_id"], out["type"]), ("p1", "now"))
        body = json.loads(self.asked("POST", "/posts")[0]["body"])
        self.assertEqual((body["type"], body["posts"][0]["settings"]["made_with_ai"]), ("now", True))   # the job says it
        self.assertEqual(body["posts"][0]["value"][0]["content"], "<p>c #a #b #c</p>")
        saved = json.loads((self.video.parent / f"postiz-{REEL}-a1.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["post_id"], "p1")
        self.assertEqual(self.sent("posted", "--id", "123", "--attempt", "1")[0], 0)
        self.refuses("is posted", outcome="refused")

    def test_only_the_channel_of_the_jobs_account(self):
        """One wrong id would put a public post on another account."""
        self.ready()

        def ask(channel):
            out = self.call("postiz", self.video, "--channel", channel, "--now", "--job", "j1", code=2)
            self.assertEqual(out["outcome"], "nothing_posted")
            for word in ("ig-example", "postiz_channels"):
                self.assertIn(word, out["error"])
        ask("ch2")
        for channels in ({}, {"ig-second": "ch1"}):
            self.cfg(postiz_channels=channels)
            ask("ch1")
        self.assertEqual(self.server.seen, [])                      # said before anything is asked or uploaded
        self.cfg()
        self.now()

    def test_a_draft_needs_no_account(self):
        self.cfg(postiz_channels={})
        self.assertEqual(self.draft(channel="ch2")["type"], "draft")

    def test_the_send_plan_names_the_channel_or_what_is_missing(self):
        self.yes(route="postiz")
        self.assertEqual(run(["send-plan", "j1"])[1]["todo"][0]["channel"], "ch1")
        self.cfg(postiz_channels={"ig-second": "ch2"})
        code, out = run(["send-plan", "j1"])
        self.assertEqual(code, 2)
        for word in ("ig-example", "postiz_channels", "uploaders check"):
            self.assertIn(word, out["error"])
        self.assertNotIn("sent", self.job("j1")["data"])            # said before `sending`
        self.cfg()
        self.sent("sending")
        self.assertEqual(run(["send-plan", "j1"])[1]["verify"][0]["channel"], "ch1")
        self.cfg(postiz_channels={})                                # a cut-off send is still looked up
        self.assertIsNone(run(["send-plan", "j1"])[1]["verify"][0]["channel"])

    def test_no_job_no_post(self):
        out = self.call("postiz", self.mp4, "--channel", "ch1", "--caption-file", self.text, "--now", code=2)
        self.assertIn("--job", out["error"])
        self.refuses("no job file", video=self.mp4, outcome="refused")
        self.assertEqual(self.server.seen, [])

    def test_only_a_job_that_is_sending(self):
        self.make(route="postiz")
        self.refuses("not approved", outcome="refused")
        self.release()
        self.approve()
        self.refuses("not sent yet", outcome="refused")
        self.sent("sending")
        self.sent("failed", "--attempt", "1")
        self.refuses("is failed, not `sending`", outcome="refused")
        self.assertEqual(self.server.seen, [])
        self.assertEqual(self.sent("sending")[0], 0)
        self.assertEqual(run(["cancel", "j1"])[0], 0)
        self.refuses("cancelled", outcome="refused")

    def test_only_on_its_own_route(self):
        for route in ("manual", "composio"):
            self.yes(route=route)
            self.sent("sending")
            self.refuses(f"goes out by {route}, not by postiz", outcome="refused")

    def test_another_video_caption_or_label_is_refused(self):
        self.ready()
        self.mp4.write_bytes(MP4 + b"x")
        self.refuses("not the video the owner said yes to", video=self.mp4)
        self.text.write_text("another caption", encoding="utf-8")
        self.refuses("not the caption", "--caption-file", self.text)
        self.refuses("AI label is off", "--ai")
        self.video.write_bytes(MP4[::-1])
        self.refuses("not an MP4")
        self.video.write_bytes(MP4 + b"x")
        self.refuses("changed since the owner's yes: the video file", outcome="refused")
        self.assertEqual(self.server.seen, [])

    def test_a_change_during_the_upload_stops_the_post(self):
        def swapped(_):
            self.video.write_bytes(MP4 + b"x")
            return 200, {"id": "f1", "path": "https://files.example.com/f1.mp4"}

        def stopped(_):
            run(["cancel", "j1"])
            return 200, {"id": "f1", "path": "https://files.example.com/f1.mp4"}
        for during, word, outcome in ((swapped, "not the video the owner said yes to", "nothing_posted"),
                                      (stopped, "cancelled", "refused")):
            self.ready()
            self.server.answers["POST", "/upload"] = during
            self.refuses(word, outcome=outcome)
            self.assertFalse(list(self.video.parent.glob("postiz-*")))

    def test_a_send_that_is_too_old_is_not_finished(self):
        """After 15 minutes another session may ask the owner and send it again."""
        for minutes, fine in ((14, False), (16, False), (12, True), (-5, False)):
            self.yes(route="postiz")
            at = datetime.now(timezone.utc) - timedelta(minutes=minutes)
            self.assertEqual(self.sent("sending", "--at", at.isoformat())[0], 0)
            if fine:
                self.now()
                (self.video.parent / f"postiz-{REEL}-a1.json").unlink()
            else:
                self.refuses("too long ago", outcome="refused")

    def test_one_call_per_attempt(self):
        self.ready()
        self.now()
        self.refuses("already asked Postiz to publish", outcome="unknown")
        self.assertEqual(len(self.asked("POST", "/posts")), 1)

    def test_an_old_attempt_that_asked_is_never_called_unsent(self):
        """A crash after the call, looked at again much later: "nothing posted" here would become a second post."""
        self.yes(route="postiz")
        at = datetime.now(timezone.utc) - timedelta(hours=1)
        self.sent("sending", "--at", at.isoformat())
        (self.video.parent / f"postiz-{REEL}-a1.json").write_text("{}", encoding="utf-8")
        self.refuses("already asked Postiz to publish", outcome="unknown")
        (self.video.parent / f"postiz-{REEL}-a1.json").unlink()
        self.assertIn("Leave the ledger as it is", self.refuses("too long ago", outcome="refused")["do"])

    def test_another_call_got_through_while_this_upload_failed(self):
        self.ready()

        def other(_):
            (self.video.parent / f"postiz-{REEL}-a1.json").write_text("{}", encoding="utf-8")
            return 429, {}
        self.server.answers["POST", "/upload"] = other
        self.refuses("too many requests", outcome="unknown")

    def test_a_timeout_after_the_post_is_unknown_and_never_repeated(self):
        self.ready()

        def slow(_):
            time.sleep(1)
            return 200, [{"postId": "p1"}]
        self.server.answers["POST", "/posts"] = slow
        with mock.patch.object(U, "ANSWER_TIMEOUT", 0.3):
            out = self.now(code=2)
        self.assertEqual(out["outcome"], "unknown")
        self.assertIn("Do not run this again", out["do"])
        self.assertEqual(len(self.asked("POST", "/posts")), 1)
        self.answer("POST", "/posts", 200, [{"postId": "p2"}])
        self.refuses("already asked Postiz to publish", outcome="unknown")

    def test_an_unclear_answer_is_unknown_and_a_plain_no_is_not(self):
        for n, (status, value, outcome) in enumerate((
                (502, b"<html>bad gateway</html>", "unknown"), (200, b"half {", "unknown"), (200, [], "unknown"),
                (400, {"message": "bad caption"}, "nothing_posted"), (429, {}, "nothing_posted"))):
            with self.subTest(status=status, n=n):
                self.ready()
                self.answer("POST", "/posts", status, value)
                self.assertEqual(self.now(code=2)["outcome"], outcome)
                (self.video.parent / f"postiz-{REEL}-a1.json").unlink()

    def test_after_a_plain_no_the_next_attempt_may_ask_again(self):
        self.ready()
        self.answer("POST", "/posts", 400, {"message": "bad"})
        self.now(code=2)
        self.assertEqual(self.sent("failed", "--attempt", "1")[0], 0)
        self.assertEqual(self.sent("sending")[1]["attempt"], 2)
        self.answer("POST", "/posts", 200, [{"postId": "p2"}])
        self.assertEqual(self.now()["post_id"], "p2")


class CancelTest(UploadBase):
    """A no while the post is on its way: what may still go out has to be said."""
    def cancelled(self, route, *status):
        self.yes(route=route)
        for args in status:
            self.assertEqual(self.sent(*args)[0], 0)
        code, out = run(["cancel", "j1"])
        self.assertEqual((code, out["status"]), (0, "cancelled"))
        return out.get("tell_owner", "")

    def test_a_post_that_waits_in_postiz(self):
        told = self.cancelled("postiz", ("sending",))
        for word in ("can still go out", "Postiz", "calendar", "delete", "Instagram"):
            self.assertIn(word, told)

    def test_a_composio_post(self):
        told = self.cancelled("composio", ("sending",))
        self.assertIn("Look on Instagram", told)
        self.assertNotIn("Postiz", told)

    def test_nothing_on_its_way_nothing_to_say(self):
        self.assertEqual(self.cancelled("postiz"), "")
        self.assertEqual(self.cancelled("postiz", ("sending",), ("failed", "--attempt", "1")), "")
        self.assertEqual(self.cancelled("manual", ("sending",)), "")

    def test_the_youtube_line_is_kept_beside_it(self):
        self.yes(REEL, "youtube.hub", route="postiz")
        self.sent("sending")
        with mock.patch("tools.pipeline.cli._stop_youtube", return_value={"tell_owner": "About YouTube."}):
            told = run(["cancel", "j1"])[1]["tell_owner"]
        self.assertIn("Postiz", told)
        self.assertIn("About YouTube.", told)


class StatusTest(UploadBase):
    POST = {"id": "p1", "content": "<p>R&amp;D</p><p>#a</p>", "state": "PUBLISHED", "releaseId": "17900000000000001",
            "releaseURL": "https://www.instagram.com/reel/x/", "error": None, "note": None,
            "publishDate": "2026-12-25T10:00:00.000Z", "integration": {"id": "ch1"}}

    def posts(self, *over):
        self.answer("GET", "/posts", 200, {"posts": [{**self.POST, **o} for o in over]})

    def test_a_published_post(self):
        self.posts({"id": "p0"}, {})
        out = self.call("postiz-status", "p1")
        self.assertEqual((out["state"], out["media_id"], out["url"]),
                         ("PUBLISHED", "17900000000000001", "https://www.instagram.com/reel/x/"))
        self.assertRegex(self.server.seen[0]["query"], r"^startDate=\d{4}-.*Z&endDate=\d{4}-.*Z$")

    def test_a_missing_id_is_never_guessed(self):
        self.posts({"releaseId": "missing"})
        self.assertIn("'missing'", self.call("postiz-status", "p1")["media_id_why"])
        self.answer("GET", "/posts", 200, {"posts": [{k: v for k, v in self.POST.items() if k != "releaseId"}]})
        out = self.call("postiz-status", "p1")
        self.assertIsNone(out["media_id"])
        self.assertIn("by the link or the caption", out["media_id_why"])

    def test_other_ends(self):
        self.posts({"state": "ERROR", "error": "rejected", "releaseId": None, "releaseURL": None})
        out = self.call("postiz-status", "p1")
        self.assertEqual((out["state"], out["error"], out["media_id"], out["url"]), ("ERROR", "rejected", None, None))
        self.assertEqual(self.call("postiz-status", "p9")["state"], "not found")
        self.answer("GET", "/posts", 200, {"nope": 1})
        self.assertIn("list of posts", self.call("postiz-status", "p1", code=2)["error"])
        self.assertIn("give a post id", self.call("postiz-status", code=2)["error"])

    def test_the_last_posts_of_a_channel(self):
        """What a send without an answer is looked up with."""
        self.posts({}, {"id": "p2", "integration": {"id": "ch2"}})
        out = self.call("postiz-status", "--channel", "ch1")
        self.assertEqual([(p["post_id"], p["text"]) for p in out["posts"]], [("p1", "R&D #a")])

    def test_it_looks_back_a_month_and_says_so(self):
        """The owner may call Duckline days after a send without an answer: the post still waits in Postiz."""
        for argv in (("--channel", "ch1"), ("p9",)):
            self.server.seen.clear()
            self.posts()
            out = self.call("postiz-status", *argv)
            start = re.search(r"startDate=(\d{4}-\d\d-\d\d)", self.server.seen[0]["query"])[1]
            days = datetime.now(timezone.utc).date() - datetime.fromisoformat(start).date()
            self.assertEqual(days.days, 30)
            self.assertIn("last 30 days", out["looked"])
            self.assertNotIn("page=", self.server.seen[0]["query"])  # without it every post is in the answer
            self.assertNotIn("cut_short", out)

    def test_a_list_that_may_be_cut_short_is_not_an_absence(self):
        self.posts(*({"id": f"q{n}"} for n in range(100)))
        out = self.call("postiz-status", "p9")
        self.assertEqual(out["state"], "unclear")
        self.assertIn("may be missing", out["cut_short"])
        self.assertIn("may be missing", self.call("postiz-status", "--channel", "ch1")["cut_short"])
        self.assertEqual(self.call("postiz-status", "q7")["state"], "PUBLISHED")


class DocsTest(unittest.TestCase):
    def test_every_command_the_texts_name_exists(self):
        subs = {name: set(p._option_string_actions) for name, p in
                U.build_parser()._subparsers._group_actions[0].choices.items()}
        found = 0
        for rel in ("pipeline/POSTING.md", "pipeline/agents/send.md", "platforms/instagram/PUBLISH.md"):
            text = " ".join((ROOT / rel).read_text(encoding="utf-8").split())
            for name, rest in re.findall(r"tools\.sos\.uploaders ([a-z-]+)([^`]*)`", text):
                found += 1
                self.assertIn(name, subs, rel)
                for flag in re.findall(r"--[a-z-]+", rest):
                    self.assertIn(flag, subs[name], f"{rel}: {name}")
        self.assertGreater(found, 5)

    def test_the_texts_have_a_way_out_and_the_order_of_a_send(self):
        def text(*rel):
            return " ".join(ROOT.joinpath(*rel).read_text(encoding="utf-8").split())
        for words in ("`QUEUE` or `DRAFT` = not absent", "delete the post", "AND it is not on Instagram", "`tell_owner`",
                      "`postiz_channels`", "last 30 days"):
            self.assertIn(words, text("pipeline", "agents", "send.md"))
        self.assertIn("delete the post yourself", text("pipeline", "POSTING.md"))
        for words in ("upload the file BEFORE the ledger says `sending`", "Right before EVERY publish call", "`not_before`"):
            self.assertIn(words, text("platforms", "instagram", "PUBLISH.md"))
        self.assertNotIn("postizChannelId", text("docs", "DATA.md") + text("pipeline", "agents", "send.md"))

    def test_the_texts_say_what_is_not_proven_and_what_it_costs(self):
        text = " ".join((ROOT / "pipeline" / "POSTING.md").read_text(encoding="utf-8").split())
        for words in ("not been tested yet", "$29 a month", "7-day free trial", "25 Dec 2026", "100,000", "24 Dec 2026",
                      "no free plan", "publishes nothing", "--draft", "COMPOSIO_API_KEY", "POSTIZ_API_KEY",
                      "environment variables", "never published", "by hand"):
            self.assertIn(words, text)


if __name__ == "__main__":
    unittest.main()
