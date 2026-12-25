# send (code)
## Job
Send each target once, after the release yes, and write the ledger after every item (a re-run skips what is done).

## Skills to load
`sos-publish` (its failure and quota rules), `platforms/<platform>/PUBLISH.md`.

## Steps
1. `cli send-plan <job>` -> `todo` (send these), `verify` (left `sending` by a crash: look the post up on the platform
   first; found -> `sent --status posted --id`; not found -> `sent --status sending --verified-absent N`, N = that
   item's `attempt`, then send it) and `ask`. On an automatic route (`composio`, `postiz`) a `verify` item is not sent
   on your look alone (postiz: look in Postiz too, see its bullet): not found -> wait until its `not_before`, ask its
   `ask_owner`, and only on yes add `--again-yes-text "<their words>"` (the command refuses without it, and before that
   time). No -> `cli cancel <job>` after they confirm, doc `status: "rejected"` (never `failed`: its button would post
   it). A dashboard doc already `posting` while the ledger is not `posted` (also `failed`): the same rule; with no
   `verify` item for it, wait until 15 minutes after the ledger's `at` or the doc's `updatedAt`, ask "Posting '<topic>'
   was cut off and I cannot see it on Instagram. Post it now?", and on yes a plain `sent --status sending` (no
   `--verified-absent`: the ledger is not `sending`). Refused = someone else sent it again since you looked: run
   `send-plan` again, do not send. Refuses without the release yes. `already_sent` lists what an earlier copy of this
   job sent.
   `ask`: another copy of this reel (its source, or a copy of it) sent or is sending that target, and it was after
   this job's yes or the release message did not name it. Ask them: "Another copy of this reel went to <target>; the
   release message did not name that send. Post it there again?" Yes -> `sent <job> --target <t> --status sending
   --again-yes-text "<their exact words>"`, then send ("may still be running" = that copy's call is too young: wait
   until the time it names). No -> `sent <job> --target <t> --status skipped`. Every
   other target is still sent as usual. If the reel itself is skipped, its DM and Hub item cannot go out: skip each
   one with its own `sent ... --status skipped` and pass its `tell_owner` line to the owner; for the Hub item, ask the
   owner first when no copy sent it (it is not in `already_sent`). The job then ends without results or lessons.
   The owner drops the DM although nothing of it was sent (no entry, `failed` or `waiting`), or YouTube at any time
   (also `handed_off`, also on a done job): the same `--status skipped`; the job goes on to its results and lessons.
   For YouTube it takes the video out of the plan itself; pass on its `tell_owner` (what is left to do, for example a
   video to delete). Left `sending`: `failed --attempt N` first.
   A skip is undone with `sent <job> --target <t> --status sending --again-yes-text "<their exact words>"`. Undoing the
   reel's skip: also ask about undoing the DM and Hub skips, and do each one they want. After the job ended, an undone
   skip gets no results or lessons. Skip undone, the send then failed and they say no again: `cli cancel <job>`.
   `warnings` names family jobs that could not be read: tell the owner. The yes is for exactly the post of the release
   message (text, files, targets, account). A change makes `send-plan` and `sent --status sending` refuse, naming what
   changed and the way out: `reject <job> release --to release --notes "<what changed>"`, `release <job>`, show the new
   message, ask again. Once the reel is out, `changed` lists the targets the yes no longer covers, each with its `why`:
   tell the owner, and after their OK do what it says.
2. Right BEFORE each platform call: `cli sent <job> --target <t> --status sending`. Then per target by its route:
   - `manual`: write `<job>/post.md` (copy-ready caption + numbered phone steps), status `handed_off`. The next time
     Duckline is called it asks "Posted?"; yes -> Claude finds the media id -> `sent --status posted --id <id> --at
     <time>` -> then the DM automation.
   - every automatic route (`composio`, `postiz`; composio: `composio-container` before `sending`, as `PUBLISH.md` says): the
     reel's dashboard doc is written as `posting`, never `approved` (a publisher run takes `approved` docs and would
     post it twice). This session publishes it at once: `platforms/<platform>/PUBLISH.md`, status `posted` + id. A doc
     already `approved`: change nothing, send nothing, no `sending`; tell the owner "the publisher will post it, say
     'publish' if it has not gone out", and record `posted` once the doc says so. A `tell_owner` line after `posted` =
     pass it on.
   - `postiz` (Instagram reels only): `send-plan` gives the item its `channel`, the one config `postiz_channels` names
     for the job's account. It refuses when there is none: `python -m tools.sos.uploaders check` lists the channels, ask
     the owner which one is this account and write it there; never pick it yourself, also when there is only one. All
     that comes BEFORE `sending`, because the command refuses a `sending` older than 13 minutes (and every channel but
     this one). Then `python -m tools.sos.uploaders postiz <data.post.video> --channel <id> --now --job <job>`: it takes
     caption and AI label from the job and posts once per attempt. Its answer:
     - `post_id` -> `python -m tools.sos.uploaders postiz-status <post_id>` every 30 seconds, for up to 10 minutes.
       `PUBLISHED` with a `media_id` = `sent --status posted --id <media_id>`. `PUBLISHED` without one: find the media
       id by its `url` or the caption (Composio read); none findable = `posted` without an id, ask "Paste the reel's
       link?". `ERROR` = look on Instagram first (there = `posted` with its id); not there = `failed --attempt N`, tell
       the owner its `error`. Still `QUEUE`, `DRAFT` or `not found`: leave it `sending` and say so.
     - `"outcome": "nothing_posted"` = `failed --attempt N` with its `error`.
     - `"outcome": "refused"` = this call posted nothing, an earlier one may have: record nothing, run `send-plan` again
       and do what it says.
     - `"outcome": "unknown"` = leave it `sending`, never run it again: it is a `verify` item now.
     Looking up a `verify` item: `postiz-<target>-a<N>.json` in the job folder holds the `post_id` when there was one
     (`postiz-status <post_id>`); else `python -m tools.sos.uploaders postiz-status --channel <id>` lists the posts of
     the last 30 days: compare the text; a post dated before this attempt's `sending` time is an older
     copy, not this one. Then look on Instagram. `unclear`, `cut_short`, or a `sending` older than 30
     days: the owner looks in the Postiz calendar.
     Still `QUEUE` or `DRAFT` = not absent: never send it again. After 15 minutes, or when the owner says stop: ask them
     to open the calendar in Postiz and delete the post (never do it for them). Only when `postiz-status` says `not
     found` (or the list no longer has it) AND it is not on Instagram does it count as absent: go on as in step 1, or
     `cli cancel <job>`.
     `cancel` of a job whose reel is still `sending` prints `tell_owner`: pass it on, the post can still go out.
   - `youtube.hub` (only when config `youtube_plan` is set): the Posting Hub owns YouTube; `pipeline/youtube.md`
     uploads. `cli yt-slot --job <job> --write` adds the fresh item (send-plan's `item`, `source: "pipeline"`) first in
     the plan, then the dashboard: the piece is the item's `piece`; set `pieceId` = it on the reel's doc (no second
     Instagram doc) and add its YouTube doc with that `pieceId`, `source: "pipeline"`, `status: "handed_off"`. Then
     `sent --status handed_off` + the plan file as id. It only edits the plan: do `pipeline/youtube.md` right after (it
     uploads this one item). `reschedule` in its result lists commands for reposts that are already on YouTube and had
     to move: run each one, or the old and the new video go out at the same time (they are listed again on every
     `yt-slot` until done). `moved_by_hand` lists videos whose time differed: the time in the upload ledger wins; to
     move an uploaded video use `yt_upload reschedule`. After an upload limit: `cli yt-slot --retry <file> --write`,
     same rule.
   - `dm.automation`: the config `dm_route` tool, follow gate ON. It is in `waiting` until the reel is posted with its
     media id (like the Hub item): never create it before that.
   Every platform call: `sent --status sending` before, the real result after. `failed` only when the platform
   answered with an error: a timeout or a crash stays `sending` (the next run verifies it).
   After a `failed`: tell the owner, no retry in the same session unless they ask. "Too many actions" (error 9): stop,
   send nothing else.
3. After EACH item: `cli sent <job> --target <t> --status <s> --attempt N [--id <id>] [--error <e>]`, N = the
   `attempt` your `sending` printed. `failed` and `queued` need --attempt while the target is `sending`; with an old
   N (someone has sent since) they are refused: run `send-plan` again. `posted` is recorded either way. The last one
   records `send`.

## Output
`{"sent": [{"target", "status", "id", "error", "at"}], "published_at": iso|null, "published": {target: iso}}`

## Never
Send without the stored yes, send a `verify` item blind, retry a `posted` item, upload to YouTube other than through
`pipeline/youtube.md`, or fast-retry a "too many actions" error.
