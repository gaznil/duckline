---
name: sos-pipeline
description: Run a Social OS pipeline job (daily reel, faceless reel, from-video, make-video, script-only, demo). Starts jobs, runs each agent as a fresh subagent with a separate critic, stops at the owner's gates, sends only after the release yes, and resumes waiting jobs. Use when the owner says "make a reel", "run the pipeline", "daily reel", "resume", "pipeline setup", "switch the edit style", or names a job id.
---
# sos-pipeline (orchestrator; runs in the MAIN session)

The loop never runs inside a subagent (gates are chat messages). Subagents run in the background: wait for the result
notification, never invent output. **Skills first:** each card (`pipeline/agents/<agent>.md`) names its step's skills
and holds its rules; this file only drives the job. Read `RULES.md` and `LESSONS.md` once per session.

**The one rule:** code decides, you carry. `cli <command>` below = `python -m tools.pipeline.cli <command>` from the
repo root (`python3` on macOS/Linux). Ask `cli next <job>`, do exactly that, save the result, ask again. Never edit
`job.json`; reading it is how you see the job: `data` = every value, `history.<agent>.rounds` = every try. The job
folder is `<jobs_dir>/<job id>/` (config `jobs_dir`, default `jobs`; `new` prints the path); use it absolute. Every
JSON argument: write a file and pass its path (Windows PowerShell breaks inline JSON). **Config file** =
`$PIPELINE_CONFIG`, else `pipeline.config.json` (git-ignored; keys in `pipeline/CONFIG.md`).

**Exit codes:** 0 = done. `exit 1` = `new` / `validate` found problems (`errors`): say them in one line, create
nothing. `exit 2` = `{"error": ...}`: not a failed round; fix the cause and run the same step again ("job is busy" =
wait a little). `exit 3` = `{"ask": "style", "reason", "choices"}`, nothing was changed: ask ONE plain question naming
the choices, then run again with the answer (`--seed preset=<name>`, or `cli style <job> <name>`). Never guess.
`reason` = the account has no style of its own: also write the answer into `account_styles`, say so. A saved change
with `"next": {"status": "error", ...}`: tell the owner that line.

## Modes
- **run** ("make a reel about X", "daily reel"): pick the workflow, `cli validate <workflow> --seed k=v`, then `cli new
  <workflow> --seed k=v` (same seeds), then the loop. Text with quotes or several lines: `--seed-json`.
  | The owner has | Workflow | Seeds |
  |---|---|---|
  | a topic (default) | config `daily_workflow` (name, or per account with `*`) | `topic`, `account` |
  | "daily reel" | the same | `topic` + `brief` = today's brief item (top idea; no brief: ask the topic), `account` |
  | a recording and its script | `from-video` | `--seed-json` with `media`, `script`, `topic`, `account` |
  | the same, video only, no post | `make-video` | `--seed-json` with `media`, `script` |
  | wants only a script | `script-only` | `topic` |
  | a trial with no accounts | `demo` | `topic` |
  `account` = named, else config `defaults.account`; unclear between several = ask by label, not id; none = leave it
  out. Accounts = folders in `private/accounts/` (not `_template`), else `account_styles` keys. The brief = dashboard
  `briefs/{today}` `top[0]` and its `ref` doc (docs/DATA.md). Seed `preset` / `camera` only if asked. `from-video` in
  an edit style without `facecam` (`cli presets`): before `new` ask "Only your voice is used, your picture will not
  appear. Go ahead?". Right after `new`, check a seeded `media` (`{"path", "kind": "camera|voice", "ai"}`): `cli check
  <job> record --output <file with {"media": ...}>`; a failure = `cli cancel <job>`, ask for the original.
- **resume** ("where are we", a job id): `cli list`, `cli where <job>` per open job, loop the one named. A row with
  `error` = say it, skip that job.
- **tick** (from `sos-inbox`, local only, never the cloud run): `cli list --due` -> loop each until it waits. Then `cli
  list`; each open job whose reel has no id (`data.sent`: `handed_off`, or `posted` without one) needs "Posted?" or its
  link (see Send). Ask one job's question only; other waiting jobs get one line each. Each names the reel's topic; a
  "yes" belongs to the question just asked. Error rows: as in resume. Nothing waits = say nothing.
- **setup** ("pipeline setup"): `cli doctor`, fix what it shows (it prints the install lines). Then ask ONE question at
  a time and write each answer into the config file. Never write "". "Detect" or no answer: null for `speech_language`,
  `inbox_dir` and `voice_file` only; any other key: leave it out (`auto` is a real value of `stt`). In order:
  `timezone` (like `Europe/Berlin`, `+05:30` or `UTC`), `language` (captions), `speech_language` (what you speak),
  `caption_mode` (captions in that language = `spoken`, or translated), `stt` (`elevenlabs`, `whisper`, `auto`,
  `none`), `inbox_dir` (where phone videos land), `publish_route` (`manual` or `composio`; YouTube only through the
  Posting Hub, `youtube_plan`), edit style (`cli presets`, the `ready` ones; `account_styles` or `defaults.preset`),
  `voice_file` (optional). An ElevenLabs key is never typed in chat or the config file; tell the owner: 1. Press the
  Windows key, type `environment variables`, open "Edit environment variables for your account". 2. Press New. 3. Name
  `ELEVENLABS_API_KEY`, value = the key, OK, OK. 4. Close and reopen the app Claude runs in. (macOS / Linux: `export
  ELEVENLABS_API_KEY=...` in their shell profile.) Then `cli validate demo --seed topic=test` and `cli validate
  faceless-reel --seed topic=test`, and offer a demo run (nothing is posted without a yes).

## The loop
`cli next <job>` -> act on `status`:
- `run`, `model` is a model name -> a maker step:
  1. storyboard only: `cli video-prep <job>` first (also after a reject or a style switch).
  2. Start ONE subagent `sos-maker` (its `model`): card path, `inputs`, `feedback`, `previous`, job folder and config
     file (absolute), "return only the Output JSON". Save to `<job folder>/out-<agent>-r<round>.json`.
  3. The reply is not the Output JSON, or says a tool is missing or blocked: record nothing. Run `cli doctor`, tell the
     owner in one plain line what is missing (install only after their yes; numbered steps if it is theirs to do); the
     job waits and the same step starts again. No `sos-maker` / `sos-critic` agent here = say "open a new session".
  4. `storyboard.style_problem` or `cover.style_problem` in it = show it to the owner and ask keep or switch first.
  5. `cli check <job> <agent> --output <file>` (code measures; never ask a model to). It exits 0 either way: read
     `checks.ok`. Show any `warnings`.
  6. `checks.ok` false, or `critic_model` is null: `cli record <job> <agent> --output <file>`. Passed with a
     `critic_model`: start ONE subagent `sos-critic` (model = `critic_model`): the card's "Critic lines", the output,
     the checks file, `previous`, `top` = the first of `cli winners --agent <agent> --account <account>` (no account:
     leave `--account` out; `[]` = null), and the card's critic inputs (no voice file: say none). Then `cli record
     <job> <agent> --output <file> --critic <its JSON> --tokens <maker+critic tokens, if shown>`.
- `run`, `model` `code` -> no subagent; the card's steps: `cli align <job>`, `cli package <job>`, `cli release <job>`,
  `cli log <job>`; render = `pipeline/agents/render.md` (a failed check names its `fix`); send = Send below; results =
  `sos-results`, then `cli record <job> results --output <file>` (shape in its card). `model` `inline` (learn): do the
  card yourself, then `cli record <job> learn --output <file>`.
- `waiting`, `for` `human` (record / voice): follow the card (what to film or say, and where to drop the file). Then
  `cli check <job> <agent> --output <media file>`; passed -> `cli record` the same. Failed -> record nothing: say why
  in plain words and ask for the original file (cable, cloud drive, or "send as File"), never a chat copy. For a voice
  file whose maker you do not know, ask "Was this voice made with an AI tool?" (`ai`).
- `waiting`, `for` `approval` -> by `reason`; send the message, stop, wait for the owner's words:
  - `gate`: the message under Gates.
  - `needs_yes` (align): show the words marked `"matched": false` in `words.json`. `data.align.engine` is `text` (no
    speech-to-text ran): none are marked, say the caption timing is estimated from the script, not measured from the
    voice. Ask "Use these captions? (yes / no)". No = `cli reject <job> align --to voice` (or `record`) `--notes
    "<why>"`; a workflow with neither: a new job with a new file.
  - `kept_best`: the step used its rounds or calls. Script, hooks, beats, stills, cover: show the best round and its
    failures, ask "Use it, or what should change?". A code step (`align`, `package`, `render`) or a media file: never
    offer "use it"; reject to the step that caused it, as its card says.
- `waiting`, `for` `data` (`key` = `published_at`): ask "Posted?" (see Send). `sleeping`: say until when (`until`).
- `done`, `failed`, `cancelled` -> one line with the result.
`record` says `retry` (ask `next`), `kept_best`/`wait` (owner's turn), `pass` or `done`.

**The owner's answer:**
- yes -> `cli approve <job> <agent> --by chat --yes-text "<their exact words>"`; picked another hook: `--edits <file>`
  = `{"hook_index": 1}` (0 = the first). A matching dashboard doc: set `approvedBy: "chat"` (a script doc also `status:
  "done"`, so `sos-inbox` makes no second post from it), then `cli set <job> scriptId=<id>` (or `postId`, `briefId`).
- stop -> `cli cancel <job>`. change -> `cli reject <job> <agent> --notes "<their words>"`; `--to <earlier agent>` goes
  back further. Refused once something is posted and on a done job: `cli new <workflow> --from-job <id>`.

## Gates
Every gate: run `cli where <job>`. Your message opens in plain words, "<topic>: <what is waiting for you>", then that
line (it also replaces the one `Pipeline:` line in the owner's content status file, if there is one), then the content,
then ONE question. Same at the end. New session: read `job.json` (release text = `data.release.message`).
- **script**: hooks 1-3, the script, goal + keyword, the ask line, the DM message when there is one. "Film this? (yes /
  what to change)" (a workflow with a `voice` step: "Record this?").
- **hooks** (own recording): hooks 1-3, goal + keyword, DM message. "Use hook 1? (yes / what to change)"
- **storyboard** (the stills): the contact sheet's absolute path (`data.storyboard.contact`, clickable), 1 line per
  shot (its `video/assets/scenes.js`), "Edit style: <`data.preset`> (other ready styles: <from `cli presets`>)".
  "Render this? (yes / what to change)"
- **release**: exactly the `message` of `cli release <job>`, nothing added. A caption change (never a rewind): write
  the new caption and show the whole caption back, "Post it with this caption? (yes / what to change)". Only after that
  yes: `cli approve <job> release` with `--edits <file>` = `{"post": <data.post with the new caption>}` (keep 3
  hashtags and the keyword). The owner dictated the exact new text = that message is the yes.

## Edit style
Say "edit style" (= preset) to the owner. A subagent never chooses it.
- "switch to X" / "use X for this one" -> `cli style <job> <X>` (this reel only; after the stills: back to them, script
  and voice stay). "from now on X" (only once X is `ready`) -> also config `account_styles["<account>"]` (no account on
  the job: `defaults.account` if set, else `defaults.preset`), and `cli style` for this reel.
- Not clear which style they mean -> ask, naming the ready ones. Refused once something is posted: `--from-job`.

## Send (only after the release yes)
`pipeline/agents/send.md` holds the send rules (`sending` before, attempt numbers, `verify`, `ask`, DM, Hub). Follow
it; `cli send-plan <job>` gives the lists, `cli sent <job> --target <t> --status <s>` writes each step. `todo` and
`verify` both empty, or nothing may be done yet (publisher's, or before `not_before`) = stop the loop.

**The reel's dashboard doc** (never for `demo`; no dashboard: skip) = the job's `posts/<postId>` (none: `posts/<job
id>`, then `cli set <job> postId=<job id>`). It stops `sos-inbox` importing the reel twice.
- Only when `send-plan` lists `instagram.reel` in `todo` (never for a `verify` item). Read the doc first. Already
  `approved`, `posting` or `posted`: change nothing and send nothing, and no `sending` is written (the ledger stays
  empty or `failed`). `approved` = tell the owner "the publisher will post it"; once the doc says `posted`, record it
  (`cli sent ... --status posted --id <platformPostId>`). `posted`: record it too. `posting`: Cut off.
- Then `cli sent ... --status sending`, then ONE write: `accountId` (`data.account`; none: ask), `platform:
  "instagram"`, `format: "reel"`, `title: ""`, `caption` (`data.post.caption`), `source: "pipeline"`, `captionHash` =
  `cli caption-hash <job>`, `status` = the item's `dashboard_status`. Composio also `mediaUrls` (the video staged as
  `platforms/instagram/PUBLISH.md` says), `plannedAt` = now, `approvedAt` = now, `approvedBy: "chat"`, and
  `thumbnailUrl` = `data.post.cover` when that is an https URL. Every write sets `updatedAt`.
- Composio: that status is `posting`, never `approved`, so no publisher run (they take `approved` only) sends it too.
  Publish it now in this session: `platforms/instagram/PUBLISH.md` (steps 3, 4 and 7 of `sos-publish`, this doc only).
  An error answer = `cli sent ... --status failed --attempt N` + `status: "failed"`.
- **Cut off** (composio: a `verify` item, or a doc already `posting` while the ledger says anything but `posted`): look
  it up on the platform. Found = record it (`--status posted --id`). Not found = wait until `not_before` (none: 15
  minutes after the ledger's `at` or the doc's `updatedAt`), then ask its `ask_owner` (none: "Posting '<topic>' was cut
  off and I cannot see it on Instagram. Post it now?") and send only on yes: `--status sending --verified-absent N
  --again-yes-text "<their words>"` (ledger not `sending`: plain `--status sending`).
- After every `posted`: the same doc (missing: create it with the fields above) gets `status: "posted"`, `postedAt` and
  `platformPostId` when known. `cli sent` printed `tell_owner` (the cover to set by hand) = pass it on.

**Manual route.** Give the video's path (if any), the caption and the `post.md` steps. A `verify` item: the lookup is
one question, "Did you already post this one?". Later: "Posted '<topic>'? Paste the link if yes."
- Not yet = record nothing, stop. Will not post = `cli cancel <job>` after they confirm, doc `status: "rejected"`.
- Yes: find the media id (Composio read, matched to the link, else to the caption), then `cli sent <job> --target
  instagram.reel --status posted --id <id> --at <time with zone>`.
- No id findable: record `posted` without it, say results (and DM / YouTube copy) wait for the link; ask "Paste the
  reel's link?", later repeat with `--id`.
- Reel `posted`, items still `waiting` = ask for the link (never "Posted?" again), then `cli send-plan <job>` again.
- Hub item (`youtube.hub`): the card, using `cli yt-slot --job <job> --write` and every `reschedule` command it prints
  (part of the release yes). Dashboard: the piece is the item's `piece`: set `pieceId` = it on the reel's doc (no
  second Instagram doc) and add its YouTube doc with that `pieceId`, `source: "pipeline"`, `status: "handed_off"`. An
  expired YouTube token: you run `python -m tools.sos.yt_upload auth`; the owner only clicks Allow.

## Never
Post, schedule or DM before the release yes; let a subagent post; grade a maker's work in its own context; start extra
subagents to "double check" (`max_subagent_calls`); upload to YouTube from the pipeline; ask two questions at once.
