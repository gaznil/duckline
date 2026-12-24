# send (code)
## Job
Send each target once, after the release yes, and write the ledger after every item (a re-run skips what is done).

## Skills to load
`sos-publish` (owner route), `platforms/<platform>/PUBLISH.md`.

## Steps
1. `cli send-plan <job>` -> `todo` (send these) and `verify` (left `sending` by a crash: look the post up on the
   platform first; found -> `sent --status posted --id`; not found -> `sent --status sending --verified-absent N`, N =
   that item's `attempt`, then send it). Refused = someone else sent it again since you looked: run `send-plan` again,
   do not send. Refuses without the release yes. `already_sent` lists what an earlier copy of this job sent: a target
   there that the release message did not name -> ask the owner before sending it.
2. Right BEFORE each platform call: `cli sent <job> --target <t> --status sending`. Then per target by its route:
   - `manual`: write `<job>/post.md` (copy-ready caption + numbered phone steps), status `handed_off`. The next tick
     asks "Posted?"; yes -> Claude finds the media id -> `sent --status posted --id <id> --at <time>` -> then the DM automation.
   - `composio`: follow `platforms/<platform>/PUBLISH.md` (owner: hand off to `sos-publish`, which sets `posting` first), status `posted` + id.
   - `youtube.hub` (only when config `youtube_plan` is set): the Posting Hub owns YouTube; the pipeline never uploads.
     `cli yt-slot --job <job> --write` adds the fresh item (send-plan's `item`, `source: "pipeline"`) first in the plan,
     then write the hub piece in the dashboard (`source: "pipeline"`), status `handed_off` + the plan file as id.
     It only edits the plan. `reschedule` in its result lists commands for reposts that are already on YouTube and had
     to move: run each one, or the old and the new video go out at the same time. After an upload limit:
     `cli yt-slot --retry <file> --write`, same rule.
   - `dm.automation`: the config `dm_route` tool, follow gate ON. It is in `waiting` until the reel is posted with its
     media id (like the Hub item): never create it before that.
   Every platform call: `sent --status sending` before, the real result after. `failed` only when the platform
   answered with an error: a timeout or a crash stays `sending` (the next run verifies it).
3. After EACH item: `cli sent <job> --target <t> --status <s> [--id <id>] [--error <e>]`. The last one records `send`.

## Output
`{"sent": [{"target", "status", "id", "error", "at"}], "published_at": iso|null, "published": {target: iso}}`

## Never
Send without the stored yes, send a `verify` item blind, retry a `posted` item, upload to YouTube, or fast-retry a
"too many actions" error.
