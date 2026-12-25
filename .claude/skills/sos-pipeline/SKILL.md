---
name: sos-pipeline
description: Pipling, the content pipeline of Social OS. Runs a job (daily reel, faceless reel, from-video, make-video, script-only, demo) from idea to post, stops at the owner's gates and sends only after the release yes. Use ONLY when the owner says "Pipling", types /pipling, gives a direct pipeline command ("run the pipeline", "daily reel", "pipeline setup"), names a job id, or answers a question Pipling asked in this session. NOT for a plain "make a reel about X", never at a session start, in a scheduled run or from another skill.
---
# sos-pipeline = Pipling (orchestrator; runs in the MAIN session)
**Runs only when called:** "Pipling", /pipling, a direct command ("run the pipeline", "daily reel", "pipeline setup") or
a job id. An answer to its question in this session, or a change to its job, continues it. A plain "make a reel about X"
is not a call; a question about Pipling is only answered. No session start, scheduled run or other skill starts it.
**Every call does first what is due (mode due), then what was asked.** An answer to its question skips the due part. The
loop never runs inside a subagent. Subagents work in the background: wait, never invent a result. **Skills first:** each
card (`pipeline/agents/<agent>.md`) names its skills. Read `RULES.md`, `LESSONS.md` once a session.

**The one rule:** code decides, you carry. `cli <command>` below = `python -m tools.pipeline.cli <command>` from the
repo root (`python3` on macOS/Linux). Ask `cli next <job>`, do exactly that, save the result, ask again. Never edit
`job.json`; read it: `data` = every value, `history.<agent>.rounds` = every try. The job folder is `<jobs_dir>/<job
id>/` (`new` prints the path); use it absolute. Every JSON argument: write a file and pass its path. **Config file** =
`$PIPELINE_CONFIG`, else `pipeline.config.json` (`pipeline/CONFIG.md`).

**Exit codes:** 0 = done. `exit 1` = `new` / `validate` found problems: say them in one line, create nothing. `exit 2` =
`{"error": ...}`: not a failed round; fix the cause, run the step again ("job is busy" = wait). `exit 3` = `{"ask":
"style", "reason", "choices"}`, nothing was changed: ask ONE question naming the choices, run again with the answer
(`--seed preset=<name>`, or `cli style <job> <name>`), never guess. `reason` = the account has no style: also write it
into `account_styles`, say so. A saved change with `"next": {"status": "error", ...}`: tell the owner that line.

## Modes
- **run** ("Pipling, a reel about X", "daily reel"): pick the workflow, `cli validate <workflow> --seed k=v`, then `cli
  new <workflow> --seed k=v` (same seeds), then the loop. Text with quotes or several lines: `--seed-json`.
  | The owner has | Workflow | Seeds |
  |---|---|---|
  | a topic (default) | config `daily_workflow` (name, or per account with `*`) | `topic`, `account` |
  | "daily reel" | the same | `topic` + `brief` = today's brief item (top idea; no brief: ask the topic), `account` |
  | a recording and its script | `from-video` | `--seed-json` with `media`, `script`, `topic`, `account` |
  | the same, video only, no post | `make-video` | `--seed-json` with `media`, `script` |
  | wants only a script; a trial with no accounts | `script-only`; `demo` | `topic` |
  `account` = named, else config `defaults.account`; unclear between several = ask by label, not id; none = leave it
  out. Accounts = folders in `private/accounts/` (not `_template`), else `account_styles` keys. The brief = dashboard
  `briefs/{today}` `top[0]` and its `ref` doc (docs/DATA.md). Seed `preset` / `camera` only if asked. `from-video` in an
  edit style without `facecam` (`cli presets`): before `new` ask "Only your voice is used, your picture will not appear.
  Go ahead?". Right after `new`, check a seeded `media` (`{"path", "kind": "camera|voice", "ai"}`): `cli check <job>
  record --output <file with {"media": ...}>`; a failure = `cli cancel <job>`, ask for the original.
- **resume** (only the name, "where are we", a job id): `cli list`, `cli where <job>` per open job, loop the named one.
  `error` = say it, skip that job.
- **due** (first in every call; local only, never the cloud run): `cli list --due` -> loop each until it waits. Then
  `cli list`; each open job whose reel has no id (`data.sent`: `handed_off`, or `posted` without one) needs "Posted?" or
  its link (see Send). Then, with `youtube_plan` set, `pipeline/youtube.md`. Ask one job's question only (the call asks
  for something else: that comes first); other waiting jobs get one line each. Each names the reel's topic; a "yes"
  belongs to the question just asked. Error rows: as in resume. Nothing waits = say nothing.
- **setup** ("pipeline setup"): `cli doctor`, fix what it shows. Then ONE question at a time, each answer into the
  config file. Never write "". "Detect" or no answer: null for `speech_language`, `inbox_dir` and `voice_file` only; any
  other key: leave it out (`auto` is a real value of `stt`). In order: `timezone` (like `Europe/Berlin`, `+05:30` or
  `UTC`), `language` (captions), `speech_language` (what you speak), `caption_mode` (captions in that language =
  `spoken`, or translated), `stt` (`elevenlabs`, `whisper`, `auto`, `none`), `inbox_dir` (where phone videos land),
  `publish_route` (`manual`, `composio` or `postiz`: `pipeline/POSTING.md`; YouTube only by `youtube_plan`), edit style
  (`cli presets`, the `ready` ones; `account_styles` or `defaults.preset`), `voice_file` (optional). A key is never
  typed in chat or the config file; tell the owner: 1. Press the Windows key, type `environment variables`, open "Edit
  environment variables for your account". 2. Press New. 3. Name `ELEVENLABS_API_KEY` (posting: `COMPOSIO_API_KEY` or
  `POSTIZ_API_KEY`), value = the key, OK, OK. 4. Reopen the app. (macOS / Linux: `export` it in their shell profile.)
  Then `cli validate <workflow> --seed topic=test` for `demo` and `faceless-reel`; offer a demo run.

## The loop
`cli next <job>` -> act on `status`:
- `run`, `model` is a model name -> a maker step:
  1. storyboard only: `cli video-prep <job>` first (also after a reject or a style switch).
  2. Start ONE subagent `sos-maker` (its `model`): card path, `inputs`, `feedback`, `previous`, job folder and config
     file (absolute), "return only the Output JSON". Save to `<job folder>/out-<agent>-r<round>.json`.
  3. The reply is not the Output JSON, or says a tool is missing or blocked: record nothing. Run `cli doctor`, tell the
     owner in one line what is missing (install only after their yes); the step starts again. No `sos-maker` /
     `sos-critic` here = say "open a new session".
  4. `storyboard.style_problem` or `cover.style_problem` in it = show it to the owner and ask keep or switch first.
  5. `cli check <job> <agent> --output <file>` (never by a model). Exit 0 either way: read `checks.ok`, show `warnings`.
  6. `checks.ok` false, or `critic_model` is null: `cli record <job> <agent> --output <file>`. Passed with a
     `critic_model`: start ONE subagent `sos-critic` (model = `critic_model`): the card's "Critic lines", the output,
     the checks file, `previous`, `top` = the first of `cli winners --agent <agent> --account <account>` (no account:
     leave `--account` out; `[]` = null), and the card's critic inputs (no voice file: say none). Then `cli record <job>
     <agent> --output <file> --critic <its JSON> --tokens <maker+critic tokens, if shown>`.
- `run`, `model` `code` -> no subagent; the card's steps: `cli align <job>`, `cli package <job>`, `cli release <job>`,
  `cli log <job>`; render = `pipeline/agents/render.md` (a failed check names its `fix`); send = Send below; results =
  `sos-results`, then `cli record <job> results --output <file>` (shape in its card). `model` `inline` (learn): do the
  card yourself, then `cli record <job> learn --output <file>`.
- `waiting`, `for` `human` (record / voice): follow the card (what to film or say, and where to drop the file). Then
  `cli check <job> <agent> --output <media file>`; passed -> `cli record` the same. Failed -> record nothing: say why
  and ask for the original file (cable, cloud drive, or "send as File"), never a chat copy. A voice file whose maker you
  do not know: ask "Was this voice made with an AI tool?" (`ai`).
- `waiting`, `for` `approval` -> by `reason`; send the message, stop, wait for the owner's words:
  - `gate`: the message under Gates.
  - `needs_yes` (align): show the words marked `"matched": false` in `words.json`. `data.align.engine` is `text` (no
    speech-to-text): none are marked, say the timing is estimated, not measured. Ask "Use these captions? (yes / no)".
    No = `cli reject <job> align --to voice` (or `record`) `--notes "<why>"`; neither there: a new job and file.
  - `kept_best`: the step used its rounds or calls. Script, hooks, beats, stills, cover: show the best round and its
    failures, ask "Use it, or what should change?". A code step or a media file: never "use it"; reject to its cause.
- `waiting`, `for` `data` (`key` = `published_at`): ask "Posted?" (see Send). `sleeping`: "I read the numbers when you
  next call Pipling, from <`until`> on".
- `done`, `failed`, `cancelled` -> one line with the result.
- `record` says `retry` (ask `next`), `kept_best`/`wait` (owner's turn), `pass` or `done`.
- The owner says yes -> `cli approve <job> <agent> --by chat --yes-text "<their exact words>"`; picked another hook:
  `--edits <file>` = `{"hook_index": 1}` (0 = the first). A matching dashboard doc: set `approvedBy: "chat"` (a script
  doc also `status: "done"`: no second post from it), then `cli set <job> scriptId=<id>` (or `postId`, `briefId`).
- Stop -> `cli cancel <job>` (pass on its `tell_owner`; still wants the YouTube copy = do not cancel). A change -> `cli
  reject <job> <agent> --notes "<their words>"`; `--to <agent>` = further back. Refused once posted or done: `cli new
  <workflow> --from-job <id>`.

## Gates
Every gate: `cli where <job>`. Your message opens in plain words, "<topic>: <what is waiting for you>", then that line
(it also replaces the `Pipeline:` line in the owner's content status file, if any), the content, ONE question. Same at
the end. New session: read `job.json` (release text = `data.release.message`).
- **script**: hooks 1-3, the script, goal + keyword, the ask line, the DM message when there is one. "Film this? (yes /
  what to change)" (a workflow with a `voice` step: "Record this?").
- **hooks** (own recording): hooks 1-3, goal + keyword, DM message. "Use hook 1? (yes / what to change)"
- **storyboard** (the stills): the contact sheet's absolute path (`data.storyboard.contact`, clickable), 1 line per shot
  (its `video/assets/scenes.js`), "Edit style: <`data.preset`> (other ready styles: <from `cli presets`>)". "Render
  this? (yes / what to change)"
- **release**: no `data.account` but a dashboard = first ask which account, `cli set <job> account=<id>` (refused
  later). Then exactly the `message` of `cli release <job>`, nothing added. A caption change (never a rewind): write the
  new caption and show the whole caption back, "Post it with this caption? (yes / what to change)". Only after that yes:
  `cli approve <job> release` with `--edits <file>` = `{"post": <data.post with the new caption>}` (keep 3 hashtags and
  the keyword). The owner dictated the exact new text = that message is the yes. "Yes, but not YouTube" = the same with
  that target left out of `targets`. Any other change = `cli reject`. The yes is for exactly this post: "changed since
  ..." (at `approve`, `send-plan` or `sent`) = say what changed, then do the way out it names.

## Edit style and posting route
Say "edit style" (= preset) to the owner. A subagent never chooses it. Unclear which: ask, naming the ready ones.
- "switch to X" / "use X for this one" -> `cli style <job> <X>` (this reel only, back to the stills; refused once
  posted: `--from-job`). "from now on X" (X must be `ready`) -> also config `account_styles["<account>"]` (no account on
  the job: `defaults.account` if set, else `defaults.preset`), and `cli style` if this reel should change too.
- "post with postiz / composio / by hand" -> config `publish_route`: an object, `instagram.reel` = that route, other
  entries kept (a plain value becomes `"*"`). Say it holds from now on. Packaged job: `cli reject <job> release --to
  package --notes "<their words>"`; the new release message needs its own yes. Refused = already sent: it stays. Check
  the keys, or test without posting: `pipeline/POSTING.md`.

## Send (only after the release yes)
`pipeline/agents/send.md` holds the send rules (attempt numbers, `verify`, `ask`, DM, Hub): follow it. `cli send-plan
<job>` = the lists, `cli sent <job> --target <t> --status <s>` = each step. `changed` = not the approved post now: tell
the owner its `why`. `todo` and `verify` empty, or nothing to do yet (publisher's, before `not_before`) = stop the loop.
`failed` = tell the owner; no retry in this session unless they ask. "Too many actions" (error 9) = stop.

**The reel's dashboard doc** (never for `demo`; no dashboard: skip) = the job's `posts/<postId>` (none: `posts/<job
id>`, then `cli set <job> postId=<job id>`). It stops a second import.
- Only when `send-plan` lists `instagram.reel` in `todo` (never for a `verify` item). Read the doc first. Already
  `approved`, `posting` or `posted`: change nothing and send nothing, no `sending` is written. `approved` = tell the
  owner "the publisher will post it, say 'publish' if it has not gone out". `posted`, now or later: `cli sent ...
  --status posted --id <platformPostId>`. `posting`: Cut off.
- Then `cli sent ... --status sending`, then ONE write: `accountId` (`data.account`), `platform: "instagram"`, `format:
  "reel"`, `title: ""`, `caption` (`data.post.caption`), `source: "pipeline"`, `captionHash` = `cli caption-hash <job>`,
  `status` = its `dashboard_status`. Automatic (`composio`, `postiz`): `plannedAt` and `approvedAt` = now, `approvedBy:
  "chat"`, composio `mediaUrls` (staged video), `thumbnailUrl` = an https `data.post.cover`. Always set `updatedAt`.
- Automatic routes: that status is `posting`, never `approved` (a publisher run would send it too). Publish it now in
  this session: `platforms/instagram/PUBLISH.md` (steps 3, 4 and 7 of `sos-publish`, this doc only; postiz: its own part
  there). An error answer (postiz: `nothing_posted`) = `cli sent ... --status failed --attempt N` + `status: "failed"`.
- **Cut off** (automatic routes: a `verify` item, postiz `unknown`, or a doc already `posting` while the ledger says
  anything but `posted`): the card's rule. Look it up. Found = `--status posted --id`. Not found = wait until
  `not_before`, ask its `ask_owner`, send only on yes. No = `cli cancel <job>` after they confirm, doc `status:
  "rejected"` (never `failed`).
- After every `posted`: the same doc (missing: create it with the fields above) gets `status: "posted"`, `postedAt` and
  `platformPostId` when known. `cli sent` printed `tell_owner` (the cover to set by hand) = pass it on.

**Manual route.** Give the video's path (if any), the caption and the `post.md` steps. A `verify` item: the lookup is
one question, "Did you already post this one?". Later: "Posted '<topic>'? Paste the link if yes."
- Not yet = record nothing, stop. Will not post = `cli cancel <job>` after they confirm, doc `status: "rejected"`.
- The owner drops YouTube (any time, also on a done job) or an unsent DM: `cli sent <job> --target <t> --status
  skipped`, pass on its `tell_owner`.
- Yes: find the media id (Composio read, matched to the link, else to the caption), then `cli sent <job> --target
  instagram.reel --status posted --id <id> --at <time with zone>`.
- No id findable: record `posted` without it; results, DM and YouTube wait. Ask "Paste the reel's link?" (never
  "Posted?" again), later repeat with `--id`, then `cli send-plan <job>` again.
- Hub item (`youtube.hub`): the card, with `cli yt-slot --job <job> --write`; then do `pipeline/youtube.md` now (it
  uploads this item). Expired YouTube token: you run `python -m tools.sos.yt_upload auth`; the owner only clicks Allow.

## Never
Post, schedule or DM before the release yes; let a subagent post; grade a maker's work in its own context; start extra
subagents (`max_subagent_calls`); upload to YouTube other than through `pipeline/youtube.md`; ask two questions at once.
