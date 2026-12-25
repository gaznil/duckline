# Pipeline config

Copy `pipeline.config.example.json` to `pipeline.config.json` (git-ignored) and change only what you need.
No file = every default below. Another place: set the env `PIPELINE_CONFIG=/path/to/file.json` (that file must
exist). The file is one JSON object saved as UTF-8.
Unknown keys and bad values stop the CLI with `{"error": ...}`. `null` is allowed only where listed, text must
not be empty, and `true`/`false` is not a number. Relative paths are read from the repo root; paths may use `~`
and environment variables as `$NAME`, `${NAME}` or `%NAME%` (`$SOS_MEDIA_DIR/jobs` keeps videos out of git);
a variable that is unset or empty is an error.

| Key | Values | Default | Needs |
|---|---|---|---|
| `jobs_dir` | folder | `jobs` | nothing |
| `results_log` | file | `jobs/results.jsonl` | nothing |
| `presets_file` | JSON file or null | null | your own presets (merged over `pipeline/presets.json`) |
| `specs_file` | markdown file | `pipeline/specs/instagram.md` | must hold the `SAFE BOX = ...` and `3:4 = ...` lines |
| `timezone` | `UTC`, `+05:30` (`+HH:MM` / `-HH:MM`), or IANA name | `UTC` | IANA names on Windows need `pip install tzdata` |
| `language` | ISO code | `en` | the CAPTION language |
| `speech_language` | ISO code or null | null | the spoken language sent to STT; null = auto-detect |
| `caption_mode` | `spoken` / `translated` | `spoken` | `translated` = speech in one language, captions in another |
| `stt` | `auto` / `elevenlabs` / `whisper` / `none` | `auto` | elevenlabs: `ELEVENLABS_API_KEY` as an environment variable only (no `.env` file is read); whisper: `pip install faster-whisper` |
| `scribe_model` | ElevenLabs model id | `scribe_v2` | checked in Phase 0 |
| `whisper_model` | faster-whisper size | `small` | faster-whisper |
| `inbox_dir` | folder or null | null | where you drop recordings (newest file is used) |
| `voice_file` | file or null | null | your account voice notes |
| `cover_notes` | file or null | null | your cover rules |
| `publish_route` | `manual` / `composio` / `postiz`, or an object keyed by `platform.format`, `platform` or `"*"` (most exact wins, else `manual`) | `manual` | composio, postiz: an account and a key, see [POSTING.md](POSTING.md); postiz posts only `instagram.reel`. YouTube is never a route: see `youtube_plan` |
| `composio_connections` | object `{"<account id>": "<connection id>"}` | `{}` | only for the `composio` route: which Instagram connection in the project of your Composio key belongs to which account (`python -m tools.sos.uploaders check` lists them). An account that is not in it does not post |
| `postiz_channels` | object `{"<account id>": "<channel id>"}` | `{}` | only for the `postiz` route: which Postiz channel belongs to which account (`python -m tools.sos.uploaders check` lists them). An account that is not in it does not post |
| `targets` | list of `platform.format` | `["instagram.reel"]` | a route for each |
| `youtube_plan` | JSON plan file whose name ends in `PLAN.json` (e.g. `REPOST-PLAN.json`; the maker guard protects that ending, checked), or null | null | the Posting Hub's YouTube queue; set = each finished reel gets a fresh YouTube slot (`yt_slot`) |
| `daily_workflow` | workflow name, or `{"<account>": name, "*": name}` | `faceless-reel` | voice only = `faceless-reel`; filmed = `daily-reel` (needs a preset with `facecam`) |
| `dm_route` | name of your comment-to-DM tool, or null | null | that tool's own setup |
| `public_lessons` | true / false | true | false = lessons of a pipeline run go to `private/`; lessons from corrections in chat (`sos-learn`) still go to tracked files |
| `max_video_seconds` | number above 0 | 45 | nothing |
| `max_words` | number above 0 | 110 | nothing |
| `hookscore_min` | number, 0 or more | 50 | nothing |
| `originality_max_ratio` | 0-1 | 0.6 | nothing |
| `originality_corpus` | JSON list of past captions/scripts, or null | null | nothing (past jobs are always used) |
| `align_min_match` | 0-1 | 0.85 | below it the owner is asked once |
| `min_video_kbps` | number above 0 | 5000 | starting value: recompressed chat copies fall below it |
| `min_audio_kbps` | number above 0 | 96 | starting value |
| `max_frame_gap_s` | seconds, above 0 | 4.0 | RULES.md: frame change every beat, max 4 s |
| `silence_min_s` | seconds, above 0 | 0.4 | nothing |
| `lufs_target` | LUFS | -14.0 | ffmpeg |
| `lufs_tolerance` | LU, above 0 | 1.0 | ffmpeg |
| `true_peak_max` | dBTP | -1.0 | ffmpeg |
| `min_ssim` | 0-1 | 0.90 | starting value, tuned from health |
| `max_freeze_s` | seconds, above 0 | 4.0 | must be >= `max_frame_gap_s` |
| `cover_min_text_px_grid` | px, above 0 | 12 | starting value |
| `grid_tile_px` | px, above 0 | 360 | starting value |
| `chrome_bin` | path or null | null | Chrome/Chromium/Edge; null = PATH, then the usual install folders |
| `ffmpeg_dir` | folder or null | null | the folder holding `ffmpeg` + `ffprobe`; null = PATH |
| `max_subagent_calls` | whole number, 1 or more | 8 | the budget per job |
| `youtube_slot` | `{"cutoff","time"}` (HH:MM local) | `{"cutoff":"16:00","time":"18:00"}` | only with `youtube_plan`; merged key by key |
| `defaults` | object merged into every new job's seed (your keys are added to these, not replacing them) | `{"preset":"select","camera":"faceless"}` | nothing |
| `account_styles` | `{"<account id>": "<preset>"}`: the edit style of each account | `{}` | preset names from `presets` |

## Edit style
A style is a preset. A new video job takes, in this order: the preset named for it (`--seed preset=...`, or one
that was asked for in the `--from-job` job, for the same account); the account's style in `account_styles`; the only
ready style that fits; `defaults.preset` for a job with no account. Otherwise `new` / `validate` create nothing, print
`{"ask": "style", "reason", "choices"}` and exit 3. A style that is unknown or not ready is asked about too,
never replaced silently. `style <job> <preset>` switches one reel until something is sent: the script and voice
stay, the stills, render, cover and release yes are made again. It never changes `account_styles`.
