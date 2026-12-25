---
name: sos-select
description: Build a calm, dark, faceless explainer reel (voice + phrase captions with a soft highlight on the key word + invented UI cards) as a HyperFrames composition, then stills, then an MP4. Used by the pipeline's storyboard, cover and render steps when the preset is "select".
---
<!-- MIT License (see repo LICENSE). Public preset; its look is its own (see THIRD_PARTY.md, origin line). -->
# sos-select

**Skills first:** load `hyperframes` (render contract) and `motion-design` before changing the look; load
`sos-pipeline` (if installed) if you were sent here by a job. Read `pipeline/lessons/select.md`.

## What you get
`kit/` = `index.html` (1080x1920 composition) + `cover.html` (the reel cover) + `assets/core.js` (pure timing) +
`assets/select.js` (DOM engine, seekable) + `assets/select.css` (look) + `assets/probe.js` (the probe,
`pipeline/specs/probe.md`) + `assets/scenes.js` (the reel's content) + tools `stt.py`, `words.py`, `stills.py`.
Below, `<kit>` = `.claude/skills/sos-select/kit`; run every command from the repo root. In `cli` commands `<job>`
is the job id; in file paths it is the job's folder: the folder that holds `video/`, i.e. the parent of the `dir`
that `video-prep` prints. Use it as an absolute path.

## `assets/scenes.js`
`window.SCENES = {"duration", "shots": [{"a", "b", "pan", "cards": [{"at", "out", "y", "label", "title", "rows"}]}],
"phrases": [[{"w", "s", "e", "box"}]]};`

| Field | Meaning | Default | Limits |
|---|---|---|---|
| `duration` | voice length, seconds | required | the last shot ends here |
| `a`, `b` | shot start and end, seconds of the video | required | first `a` = 0, each `a` = the previous `b`, `b` > `a` |
| `pan` | sideways camera move over the shot, px | 0 | -40 to 40 |
| `cards` | the shot's cards | none (the old card stays) | the first shot needs one |
| `at` | card comes in, seconds FROM THE SHOT'S START (not video time) | 0 | 0 or more, less than `b - a`; the first card of the video is there from 0 |
| `out` | card leaves, seconds from the shot's start | stays to the end | after `at`; within 0.25 s of the shot's end it stays until the next card is in (unless a card of its own shot replaces it) |
| `y` | card top, px of the 1080x1920 frame | 520 | kept between 300 and 950 minus the card's height |
| `label`, `title` | small tag and headline of the card | empty | title up to two lines |
| `rows` | `[["key", "value"], ...]` under the title | none | about three; a card over 650 px shrinks, then fails |
| `phrases` | captions; each word: `w` text, `s` start, `e` end (seconds of the video) | none | no empty phrase; two lines at most |
| `box` | on one word of a phrase: highlight that many words from it | no box | one per phrase |

The first phrase is on screen from 0 (dimmed until spoken). More than 0.25 s with no card AND no caption is a
problem (a caption alone is fine). A card that is held over a cut keeps its own shot's camera (a shot without cards moves with its own).
Text direction follows most of the letters: a short Arabic word with a long Latin brand name goes left to right. `?probe=1`, and so the check, names every broken rule.


## Storyboard step
1. `python -m tools.pipeline.cli video-prep <job>` copies the kit (without the Python tools) into `<job>/video/` and
   extracts the voice to `<job>/video/assets/voice.wav`, the render's audio track. The pipeline's main session has
   normally done this already.
2. Timed words: the job's `words` file (from the `align` step). Outside a job:
   `python <kit>/stt.py --words-from-text script.txt --duration 30 > words.json`.
3. Captions: `python <kit>/words.py <words.json> --boxes boxes.json --fix fix.json > captions.json` (both options
   are optional). Translated captions are whole lines (`"mode": "phrase"`, read as such; no `--boxes` or `--fix`):
   a line longer than two caption lines is split. Paste `phrases` into `<job>/video/assets/scenes.js`.
4. `scenes.js` stays `window.SCENES = {strict JSON};`: the checks read the pace and duration from it. Set
   `duration` to the voice length. Text is shown as written (`<`, `&` are safe).
5. Cards: one shot per idea, 2-4 s each, the first change inside 3 s, the fields and limits as above. Give every
   shot a card at `at: 0`; the caption sits at ~1060 and two lines end by 1248 (the safe box in
   `pipeline/specs/instagram.md`). Invent the UI; never copy a real product's screen.
6. Stills: `python <kit>/stills.py <job>/video <job>/stills --times 0.5,2,4` (6-10 beat times) prints
   `{"contact", "stills"}`; `contact.png` tiles are labelled `t=... "phrase"` and padded to a full grid.
7. Check: `python -m tools.pipeline.cli check <job> storyboard --output <out.json>`, with `<out.json>` =
   `{"storyboard": {"dir": "<job>/video", "stills": [...], "contact": "...", "improvement": "...", "ai_images": false}}`
   (`pipeline/agents/storyboard.md`). It probes every still time and writes the root `data-duration`.

## Cover step
Edit the two texts of `<job>/video/cover.html` (kicker: a few words; title: 6 words at most) and export it. The
`--screenshot` path must be ABSOLUTE (a relative one fails on Windows with "Access is denied" and exit code 0):
`<chrome> --headless=new --hide-scrollbars --window-size=1080,1920 --screenshot=<absolute job folder>/cover.png <file URL of cover.html>`,
check the file exists, then `python -m tools.pipeline.cli check <job> cover --output <out.json>` with `<out.json>` =
`{"cover": {"png": "<job>/cover.png", "html": "<job>/video/cover.html", "ai_photo": false}}`.

## Render step (code)
Follow `pipeline/agents/render.md`: `npx hyperframes lint <job>/video`, ONE
`npx hyperframes render <job>/video --output <job>/render.mp4`, loudness mix to `<job>/final.mp4`, proof sheet, then
`cli check <job> render`. A failed check names its fix (`remix`, `rewind:storyboard` or `owner`); at most one
re-render, and only after that fix.

Expected lint warnings (0 errors): the two font files that are not committed, the two `local()` fallbacks and
Consolas, and the highlight's `z-index: -1` (the caption is its own stacking context).

## Look rules (do not drift)
- Colours and fonts live only in `select.css`; timing and camera numbers in `core.js` `LOOK`. Change them there.
- Entries ease out with no overshoot; no camera roll; pan at most 40 px; push at most 1.05.
- Captions: whole phrase visible, upcoming words dimmed, max one highlight box per phrase (a box whose words wrap
  covers the first line's words). A caption higher than two lines shrinks.
- Faceless only. No sound effects in this preset.
- No timers, no randomness: every frame is a function of time (HyperFrames seeks with `hf-seek`; the root says
  `data-no-timeline` because there is no GSAP timeline).
- Fixed 1080x1920: nothing is sized from the viewport.
- The dots rise 8 px a second (`LOOK.driftPxPerS`): without it a long quiet shot reads as frozen to the render check.

## Never
- Never add a face-cam layer, real product screenshots, or fonts without an open licence.
- Never add `data-composition-id` to `cover.html` (HyperFrames would see two compositions and refuse).
