# Pipling

Pipling is a small crew of Claude helpers that takes a content idea all the way: script, voice, video, cover, your
yes, post, numbers, lessons. It makes short vertical videos and is set up for Instagram reels first. Nothing is
posted without your yes.

Pipling is the pipeline inside Social OS; the skills keep the `sos-` prefix. Social OS is the whole content system in
this repo, run by Claude Code for your own social accounts: it also researches, plans and measures, and holds writing
skills for Instagram, YouTube, LinkedIn and X.

## Status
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
Type these in a terminal. Or open Claude Code and say: "clone https://github.com/gaznil/pipling and run its
doctor", then reopen Claude Code in the new folder.
```
git clone https://github.com/gaznil/pipling
cd pipling
python -m tools.pipeline.cli doctor
```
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
| a reel about something | "Pipling, a reel about <topic>" |
| today's reel | "daily reel" |
| a video from your own recording, without posting it | "run the pipeline: make a video only from <path to your recording>. The script is: <your script>" |
| to carry on later | "Pipling" or `/pipling` |
| another edit style for this video | "Pipling, switch to <style name>" |

By default Claude writes the script and you OK it, you record the voice and give Claude the file, you OK still
pictures of the video, one render follows, and a last yes gives you the post to publish by hand. Reels are at most
45 seconds and 110 words unless you change that. Send the original recording (cable, cloud drive, or "send as
file"): a compressed chat copy is refused.

**Nothing runs by itself.** Pipling starts only when you say its name, type `/pipling`, or give one of the commands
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
/plugin marketplace add gaznil/pipling
/plugin install pipling@pipling
```
The plugin holds the `sos-*` skills only, not the maker and critic helpers in `.claude/agents/`. For the full
pipeline, open Claude Code inside the clone, where they load by themselves.

## Contributing and licence
See [CONTRIBUTING.md](CONTRIBUTING.md). MIT licence ([LICENSE](LICENSE)). Skills copied from other projects keep
their own MIT licences ([THIRD_PARTY.md](THIRD_PARTY.md)).
