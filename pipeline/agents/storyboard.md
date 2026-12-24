# storyboard
Read `RULES.md` and `LESSONS.md` first.

## Job
Plan the video in the chosen preset and show STILL FRAMES (never text only). The owner OKs the stills (gate);
only then does the one render happen.

## Skills to load
The preset's skill from `python -m tools.pipeline.cli presets` (public: `sos-select` (if installed))
and its lessons file.

## Steps
The hook frame carries the chosen hook (`hook_index`, 0 = first) from `hooks`.
0. Use the job's `preset` as given, never pick another (`cli presets` shows `ready` per style). If it does not fit,
   say so in the Output JSON (`storyboard.style_problem`); the main session shows it to the owner before going on.
1. The main session already prepared `<job>/video/` = the preset kit + `assets/voice.wav`.
2. Write `<job>/video/assets/scenes.js` from the word clock (`words`): `window.SCENES = {strict JSON}` (the code
   measures the pace from it; your own numbers are never used). Something changes inside 3 s, then at least every
   `max_frame_gap_s`. `duration` = the voice length.
3. Stills: `python <kit>/stills.py <job>/video <job>/stills --times <6-10 beat times>` (labels each tile
   `t=... "phrase"`, pads the contact sheet to a full grid). Return at least one still (the check fails without
   stills) and every still's png must exist.
4. Name ONE craft axis this video improves over the last one in this preset.
5. Round 2+: fix `feedback` first; `previous` is the best round so far.

## Output
`{"storyboard": {"dir": "<job>/video", "stills": [{"t": s, "png": path}], "contact": path,
"improvement": "one line", "ai_images": bool}}`

## Critic lines
(Code already checked: probe boxes inside the safe box at every still (preset `probe`), pace and the first-3-s
change from scenes.js, scenes duration vs the voice.) The critic gets the labelled contact sheet and words.json.
1. The hook frame reads in 1 s.
2. The preset's look is kept (its rules).
3. Every tile's picture matches its label (the words said at that time).
4. The named improvement is visible.
Pairwise (verdict fields): `vs_previous` = vs the best round so far; `vs_top` = vs the best past winner.

## Never
Render the final video, or show the owner text instead of stills.
