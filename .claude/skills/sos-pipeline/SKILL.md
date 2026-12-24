---
name: sos-pipeline
description: Run a Social OS pipeline job (daily reel, faceless reel, from-video, make-video, script-only, demo). Starts jobs, runs each agent as a fresh subagent with a separate critic, stops at the owner's gates, sends only after the release yes, and resumes waiting jobs. Use when the owner says "make a reel", "run the pipeline", "daily reel", "resume", "pipeline setup", "switch the edit style", or names a job id.
---
# sos-pipeline (orchestrator; runs in the MAIN session)

Gates are chat messages, so the loop runs where the chat is, never inside a subagent. Subagents run in the
background: wait for the result notification, never guess or invent output.
**Skills first:** each card (`pipeline/agents/<agent>.md`) names the skills its step loads and holds its rules; this
file only drives the job. Read `RULES.md` and `LESSONS.md` once per session.

**The one rule:** code decides, you carry. `cli <command>` below = `python -m tools.pipeline.cli <command>` from the
repo root (`python3` on macOS/Linux). Ask `cli next <job>`, do exactly that, save the result, ask again. Never edit
`job.json`; reading it is how you see the job: `data` = every value, `history.<agent>.rounds` = every try. The job
folder is `<jobs_dir>/<job id>/` (config `jobs_dir`, default `jobs`; `new` prints the path); use it absolute.
**Config file** = `$PIPELINE_CONFIG`, else `pipeline.config.json` (git-ignored; keys in `pipeline/CONFIG.md`).

**Exit codes:** 0 = done. `exit 1` = `new` / `validate` found problems (`errors`): say them in one line, create
nothing. `exit 2` = `{"error": ...}`: not a failed round; fix the cause and run the same step again ("job is busy" =
wait a little). `exit 3` = `{"ask": "style", "reason", "choices"}`, nothing was changed: ask ONE plain question
naming the choices, then run again with the answer (`--seed preset=<name>`, or `cli style <job> <name>`). Never
guess. When `reason` is that the account has no style of its own, also write the answer into `account_styles` and say
so. A saved change may still carry `"next": {"status": "error", ...}`: tell the owner that line.

## Modes
- **run** ("make a reel about X", "daily reel"): pick the workflow, `cli validate <workflow> --seed k=v`, then
  `cli new <workflow> --seed k=v` (same seeds), then the loop. Text with quotes or several lines: write the seeds to
  a scratch JSON file and pass `--seed-json <file>`.
  | The owner has | Workflow | Seeds |
  |---|---|---|
  | a topic (default) | config `daily_workflow` (name, or per account with `*`) | `topic`, `account` |
  | "daily reel" | the same | `topic` + `brief` = today's brief item (top idea; no brief: ask the topic), `account` |
  | a recording and its script | `from-video` | `--seed-json` with `media`, `script`, `topic`, `account` |
  | the same, video only, no post | `make-video` | `--seed-json` with `media`, `script` |
  | wants only a script | `script-only` | `topic` |
  | a trial with no accounts | `demo` | `topic` |
  `account` = the one named; else config `defaults.account`; unclear between several = ask; none = leave it out.
  Do not seed `preset` or `camera` unless the owner asked. A seeded `media` is
  `{"path", "kind": "camera|voice", "ai"}`; right after `new`, check it: `cli check <job> record --output <JSON
  {"media": ...}>`; a failure = `cli cancel <job>` and ask for the original file.
- **resume** ("resume", "where are we", a job id): `cli list` -> for each job not done, `cli where <job>` (one line
  to the owner); a row with `error` = say it. Then the loop for the job they name (or the only one).
- **tick** (from `sos-inbox`, local sessions only, never in the cloud run): `cli list --due` -> run the loop for each
  until it waits. Then `cli list`: for each job not done whose reel is `handed_off` with no id (it waits on
  `published_at`, or its DM / Hub item is still `waiting` in `send-plan`) ask "Posted?" once (see Send).
- **setup** ("pipeline setup"): `cli doctor`, fix what it shows (it prints the install lines). Then ask ONE question
  at a time and write each answer into the config file; empty or "auto" = `null`, never `""`:
  1. `timezone` (a name like `Europe/Berlin`, or `+05:30`, or `UTC`)  2. `language` (captions)
  3. `speech_language` (what you speak; `null` = detect)  4. `caption_mode`: captions in the same language
  (`spoken`) or translated  5. `stt`: `elevenlabs`, `whisper`, `auto` or `none`  6. `inbox_dir` (where phone videos
  land)  7. `publish_route`: `manual` or `composio`; YouTube only through the Posting Hub (`youtube_plan`)
  8. edit style (`cli presets`, the `ready` ones; `account_styles` or `defaults.preset`)  9. `voice_file` (optional).
  An ElevenLabs key is never typed in chat or the config file. Tell the owner: 1. Press the Windows key, type
  `environment variables`, open "Edit environment variables for your account". 2. Press New. 3. Name
  `ELEVENLABS_API_KEY`, value = the key, OK, OK. 4. Close and reopen the app Claude runs in.
  Prove it: `cli validate demo --seed topic=test` and `cli validate faceless-reel --seed topic=test`, then offer a
  demo run (the `demo` workflow: nothing is posted until a yes, and it needs no accounts).

## The loop
`cli next <job>` -> act on `status`:
- `run`, `model` is a model name -> a maker step:
  1. storyboard only: `cli video-prep <job>` first (also after a reject or a style switch).
  2. Start ONE subagent `sos-maker` (model = `model`): the card path, `inputs`, `feedback`, `previous`, the absolute
     job folder, the config file's path, "return only the Output JSON". Write it to
     `<job folder>/out-<agent>-r<round>.json`.
  3. `storyboard.style_problem` or `cover.style_problem` in it = show it to the owner and ask keep or switch first.
  4. `cli check <job> <agent> --output <file>` (code measures; never ask a model to). It exits 0 either way: read
     `checks.ok`. Show any `warnings`.
  5. `checks.ok` false, or `critic_model` is null: `cli record <job> <agent> --output <file>`.
     Passed with a `critic_model`: start ONE subagent `sos-critic` (model = `critic_model`): the card's "Critic
     lines", the output, the checks file, `previous`, `top` = the first of
     `cli winners --agent <agent> --account <account>` (no account: leave `--account` out; `[]` = null),
     and the card's critic inputs (no voice file: say none). Then
     `cli record <job> <agent> --output <file> --critic <its JSON> --tokens <maker+critic tokens, if shown>`.
- `run`, `model` `code` -> no subagent; the card's steps: `cli align <job>`, `cli package <job>`, `cli release <job>`,
  `cli log <job>`; render = `pipeline/agents/render.md` (a failed check names its `fix`); send = Send below;
  results = `sos-results`, then `cli record <job> results --output <file>` (shape in its card).
  `model` `inline` (learn): do the card yourself, then `cli record <job> learn --output <file>`.
- `waiting`, `for` `human` (record / voice): follow the card (what to film or say, and where to drop the file).
  Then `cli check <job> <agent> --output <media JSON>`; passed -> `cli record` the same. Failed -> record nothing:
  say why in plain words and ask for the original file (cable, cloud drive, or "send as File"), never a chat copy.
  For a voice file whose maker you do not know, ask "Was this voice made with an AI tool?" (`ai`).
- `waiting`, `for` `approval` -> by `reason`; send the message, stop, wait for the owner's words:
  - `gate`: the message under Gates.
  - `needs_yes` (align): show the words marked `"matched": false` in `words.json`. `data.align.engine` is `text` (no
    speech-to-text ran): none are marked, say the caption timing is estimated from the script, not measured from the
    voice. Ask "Use these captions? (yes / no)". No = `cli reject <job> align --to voice`
    (or `record`) `--notes "<why>"`; a workflow with neither: a new job with a new file.
  - `kept_best`: the step used its rounds or calls. Script, hooks, beats, stills, cover: show the best round and its
    failures, ask "Use it, or what should change?". A code step (`align`, `package`, `render`) or a media file:
    never offer "use it"; reject to the step that caused it, as its card says.
- `waiting`, `for` `data` (`key` = `published_at`): the reel is not marked posted: ask "Posted?" (see Send).
- `sleeping` -> say when it wakes (`until`) and stop; the tick picks it up.
- `done`, `failed`, `cancelled` -> one line with the result.
`record` answers `retry` (ask `next`, run the next round), `kept_best` or `wait` (ask `next`: the owner's turn),
`pass` or `done`.

**The owner's answer:**
- yes -> `cli approve <job> <agent> --by chat --yes-text "<their exact words>"`; picked another hook:
  `--edits '{"hook_index": 1}'` (0 = the first). A matching dashboard doc: set `approvedBy: "chat"` (a script doc
  also `status: "done"`, so `sos-inbox` makes no second post from it), then `cli set <job> scriptId=<id>` (or
  `postId`, `briefId`).
- change -> `cli reject <job> <agent> --notes "<their words>"`; `--to <earlier agent>` goes back further. Refused
  once something is posted and on a done job: `cli new <workflow> --from-job <id>`.
- stop -> `cli cancel <job>`.

## Gates
Every gate: first `cli where <job>` (its line opens your message and replaces the one `Pipeline:` line in the
owner's content status file, if there is one), then the content, then ONE question. Also do this at the end.
In a new session read the content from `job.json` (`data`; the release text is `data.release.message`).
- **script**: hooks 1-3, the script, goal + keyword, the ask line, the DM message when there is one.
  "Film this? (yes / what to change)" (a workflow with a `voice` step: "Record this?").
- **hooks** (own recording): hooks 1-3, goal + keyword, the DM message. "Use hook 1? (yes / what to change)"
- **storyboard** (the stills): the contact sheet's absolute path (`data.storyboard.contact`, clickable), 1 line per
  shot (its `video/assets/scenes.js`), "Edit style: <`data.preset`> (also ready: <the others from `cli presets`>)".
  "Render this? (yes / what to change)"
- **release**: exactly the `message` of `cli release <job>`, nothing added. A caption change =
  `approve <job> release --edits` with only `post` (see the card), never a rewind.

## Edit style
Say "edit style" (= preset) to the owner. A subagent never chooses it.
- "switch to X" / "use X for this one" -> `cli style <job> <X>` (this reel only; after the stills it goes back to
  them; script and voice stay). "from now on X" -> also config `account_styles["<account>"]` (no account:
  `defaults.preset`), and `cli style` if this reel should change too.
- Not clear which style they mean -> ask, naming the ready ones. Refused once something is posted: `--from-job`.

## Send (only after the release yes)
`pipeline/agents/send.md` holds the send rules (`sending` before, attempt numbers, `verify`, `ask`, DM, Hub). Follow
it; `cli send-plan <job>` gives the lists, `cli sent <job> --target <t> --status <s>` writes each step.
- With a dashboard, before any send, ONE write on the job's `posts/<postId>` doc (none: create `posts/<job id>`,
  `cli set <job> postId=<job id>`): `source: "pipeline"`, `captionHash` = `cli caption-hash <job>`, `status` = the
  reel's `dashboard_status` (`approved` = composio, `sos-publish` posts it; `handed_off` = yours, never changed to
  `approved`). This stops `sos-inbox` importing the reel twice.
- A `verify` item on the manual route: the lookup is one question, "Did you already post this one?".
- Manual route: give the file path (if the post has a video), the caption and the steps from `post.md`. "Posted?" ->
  yes: find the media id (Composio read, matched to the link they paste), `cli sent <job> --target instagram.reel
  --status posted --id <id> --at <time>`. No id findable = record `posted` without it; its DM and Hub item then wait.
- After every `posted` with an id: put `platformPostId: <id>` on that posts doc. Then `cli send-plan <job>` again if
  anything was in `waiting`. Only `waiting` items left = stop the loop and ask "Posted?".
- Hub item (`youtube.hub`): the card, using `cli yt-slot --job <job> --write` and every `reschedule` command it
  prints (part of the release yes). Dashboard: the piece is the item's `piece`: set `pieceId` = it on the reel's
  posts doc (no second Instagram doc) and add its YouTube doc with that `pieceId`, `source: "pipeline"`, `status:
  "handed_off"`. An expired YouTube token: you run `python -m tools.sos.yt_upload auth`; the owner only clicks Allow.

## Never
Post, schedule or DM before the release yes; let a maker or critic call a posting tool; grade a maker's work in its
own context; start extra subagents to "double check" (the job has a call budget, `max_subagent_calls`); upload to
YouTube from the pipeline; ask two questions at once.
