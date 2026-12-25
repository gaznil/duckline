# Duckline

<p align="center"><img src="docs/assets/duckline-walk.webp" width="100%" alt="Seven fluffy ducklings walk in line along a film strip at sunset, each carrying the tool for its job"></p>

**Seven ducklings turn your idea into a finished reel: script, captions, video, cover, post, numbers. Nothing goes out
until you say yes.**

Duckline is a content pipeline that runs in [Claude Code](https://claude.com/claude-code). You give it a topic and your
voice; it does the rest, one step at a time, and stops where your eye matters. Free and open source (MIT).

See it work in a few seconds, with no account and no key (Python 3.11 or newer):
```
git clone https://github.com/gaznil/duckline
cd duckline
python -m tools.pipeline.cli demo
```

## Meet the crew
| | Who | What it does |
|---|---|---|
| <img src="docs/assets/quill.webp" width="96" alt="Quill the duckling"> | **Quill** writes the script | A hook and a script of 110 words or less. A second helper marks it before you see it. |
| <img src="docs/assets/echo.webp" width="96" alt="Echo the duckling"> | **Echo** listens to your voice | You record it, Echo times the captions to your words. |
| <img src="docs/assets/clap.webp" width="96" alt="Clap the duckling"> | **Clap** makes the video | Still pictures first, for your OK. Then one render. |
| <img src="docs/assets/dab.webp" width="96" alt="Dab the duckling"> | **Dab** paints the cover | One cover in the same edit style. |
| <img src="docs/assets/lolli.webp" width="96" alt="Lolli the duckling"> | **Lolli** stops the line | Shows you the exact post and waits. No yes, no post. |
| <img src="docs/assets/zip.webp" width="96" alt="Zip the duckling"> | **Zip** delivers | Hands you the video and caption to post yourself, or posts them through Composio or Postiz. |
| <img src="docs/assets/tally.webp" width="96" alt="Tally the duckling"> | **Tally** counts | Reads views and saves a day later, and writes down what to do better. |

Then open Claude Code in the folder and say **"Duckline, a reel about <topic>"**.

## Why a line of ducklings
- **You stay the boss.** Three stops: the script, the pictures, the post. Your yes belongs to that exact video and caption;
  change either one and Duckline asks again.
- **It does not post twice.** Every attempt is written down first. If the connection breaks, it looks the post up and asks you.
- **Checked, not guessed.** Code measures what can be measured (length, text size, safe areas, loudness), and a second
  Claude helper judges the rest.
- **Your look.** Each account can have its own edit style, and you can switch it for one video.
- **It waits for you.** Duckline starts only when you call it by name. Close it and pick the job up another day.

Duckline is the pipeline inside Social OS; the skills keep the `sos-` prefix. Social OS is the whole content system in
this repo, run by Claude Code for your own social accounts: it also researches, plans and measures, and holds writing
skills for Instagram, YouTube, LinkedIn and X.

## Status: new, and honest about it
- The pipeline has automated tests and a demo. It has not yet had a live end-to-end run with Claude's maker and
  critic helpers (the subagents that do the work and judge it).
- You post by hand (the default). Two services can post for you after your yes: Composio (free plan) or Postiz (paid).
  Uploading a video to them from a PC is not tested yet, and neither takes a cover file.
  See [the three ways to post](pipeline/POSTING.md).
- The one public edit style (video look) is plain and faceless: it uses your voice, not your picture.

## Requirements
- [Claude Code](https://claude.com/claude-code) with a Claude subscription. Nothing here needs a paid API.
- Git, and Python 3.11 or newer. No Python packages are needed for the text steps. On Windows, a time zone
  written as a name (like `Europe/Berlin`) also needs `pip install tzdata`.
- On macOS and Linux, type `python3` wherever this page says `python`. A command named `python` must also exist,
  or Claude's maker helper cannot run its commands (Ubuntu: `sudo apt install python-is-python3`; on macOS or
  another Linux, check that `python --version` works before you start).
- For video only: Node.js 22 or newer, FFmpeg, Chrome or Edge, and HyperFrames (`npm install -g hyperframes`),
  the tool that turns a web page into an MP4.
- Optional: speech-to-text to time captions to your voice, either an ElevenLabs key or the free local
  `pip install faster-whisper`. Without it the timing is estimated from the script and you are asked to check it.
- Optional: a Composio account (a service that connects Claude to your social accounts) for automatic posting and
  for reading your numbers back (that also needs the dashboard). Or Postiz for posting only; it costs money.

## Install
Clone it as shown at the top, then check your computer:
```
python -m tools.pipeline.cli doctor
```
Or open Claude Code and say: "clone https://github.com/gaznil/duckline and run its doctor", then reopen Claude Code in
the new folder.

`doctor` lists what is installed and gives the install line for anything missing. `"ok_for_pipeline": true` means
the text steps will work; lines marked `"need": "video"` matter only for video,
and `"need": "posting"` only if a service should post for you. Then open Claude Code in this folder.

You talk to Claude. Claude does the work (writing, video, posting); the Python CLI (command-line tool) only tracks
job state: which step, what you approved, what was sent. So a job can stop and resume. Words like stage, skill,
agent, workflow, preset and job are explained in the [glossary](pipeline/README.md#glossary).

## Try it with no accounts
```
python -m tools.pipeline.cli demo
```
This replays the `demo` workflow on a canned example: script (with its checks and critic) -> beat sheet (the
script cut into timed beats) -> package -> yes -> a copy-ready post. The answers are canned too, so it takes seconds,
needs no model and no video tools, and saves and sends nothing. It prints each step and the final release message
(the one message that asks for your yes).

To run it live, with Claude writing the script, say in Claude Code:
**"run the pipeline demo about <a topic>"**

## Set it up for your account
Say: **"pipeline setup"**

Claude checks your tools, then asks 9 short questions, one at a time: time zone, caption language, spoken
language, captions as spoken or translated, speech-to-text, where your phone videos land, how you post, edit style,
voice file (optional, notes on how you write). The answers go into `pipeline.config.json`, which git ignores.
All settings: [pipeline/CONFIG.md](pipeline/CONFIG.md).

An ElevenLabs key goes in the environment variable `ELEVENLABS_API_KEY` only. Never type it in the chat or put it
in a file in this repo. The same goes for the keys of [the posting services](pipeline/POSTING.md).

## Everyday use
| You want | Say |
|---|---|
| a reel about something | "Duckline, a reel about <topic>" |
| today's reel | "daily reel" |
| a video from your own recording, without posting it | "run the pipeline: make a video only from <path to your recording>. The script is: <your script>" |
| to carry on later | "Duckline" or `/duckline` |
| another edit style for this video | "Duckline, switch to <style name>" |

By default Claude writes the script and you OK it, you record the voice and give Claude the file, you OK still
pictures of the video, one render follows, and a last yes gives you the post to publish by hand. Reels are at most
45 seconds and 110 words unless you change that. Send the original recording (cable, cloud drive, or "send as
file"): a compressed chat copy is refused.

**Nothing runs by itself.** Duckline starts only when you say its name, type `/duckline`, or give one of the commands
above. "Make a reel about X" without the name does not start it. When you call it, it first does what is due, then what
you asked. So the numbers of a reel are read the next time you call it, 24 hours or more after the post.

No dashboard is needed: without one, a session start only reads `LESSONS.md`.

## Where things are
| Path | What |
|---|---|
| [pipeline/](pipeline/README.md) | agents, workflows, edit styles, specs, glossary |
| `tools/pipeline/` | the job runner and code checks (Python standard library) |
| `.claude/skills/sos-*` | Social OS skills (`sos-pipeline` runs jobs, `sos-select` is the public edit style) |
| [SYSTEM.md](SYSTEM.md) | how the whole loop fits together |
| [platforms/](platforms/), [engine/](engine/) | notes per platform and per stage |
| [RULES.md](RULES.md), [LESSONS.md](LESSONS.md), [SKILLS.md](SKILLS.md) | rulebook, lessons learned, why each skill was picked |
| [dashboard/](dashboard/) | the optional dashboard page; skills that use its data need it |

Your accounts, voices and drafts belong in `private/` (git ignores it; keep it as its own private repo if you
want a backup). Lessons Claude learns are written to files that git tracks. `"public_lessons": false` in your config
moves the lessons from a pipeline run into `private/`; lessons from your corrections in chat (the `sos-learn` skill)
still go to tracked files, so read them before you push anywhere public.

## Install as a Claude Code plugin (advanced)
You do not need this if you open Claude Code inside the clone: the skills load by themselves. The skills need this
repo's files. In Claude Code:
```
/plugin marketplace add gaznil/duckline
/plugin install duckline@duckline
```
The plugin holds the `sos-*` skills only, not the maker and critic helpers in `.claude/agents/`. For the full
pipeline, open Claude Code inside the clone, where they load by themselves.

## Contributing and licence
See [CONTRIBUTING.md](CONTRIBUTING.md). MIT licence ([LICENSE](LICENSE)). Skills copied from other projects keep
their own MIT licences ([THIRD_PARTY.md](THIRD_PARTY.md)).
