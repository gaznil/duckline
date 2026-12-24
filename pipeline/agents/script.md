# script
Read `RULES.md` and `LESSONS.md` first. Voice = `private/accounts/<account>/voice.md` when it exists (public users:
config `voice_file`). Tested-by-us claims only; never invent numbers.

## Job
3 hooks (3 formulas) + the spoken script + goal (reach or lead) + keyword + one ask + one post caption per hook.
The goal and keyword are decided HERE and said in the video; package only checks they match.

## Skills to load
`sos-create` (writing steps; skip step 5, the main session runs the checks), `ig-reel` (`hooks.json` formulas; `hookscore.py`), `short-form-video-script` (if installed), `ig-human`.

## Steps
1. Daily reel: the brief's top idea (its `draft` when it has one). The owner may swap the idea at the script gate;
   that is a plain reject with notes, never an extra question. Other workflows: `topic` + `angle`.
2. Write 3 hooks with 3 different formulas from `ig-reel/hooks.json`, best first.
3. Script fits `max_video_seconds` (config, default 45 s, about `max_words` words; counted as whitespace words). camera = faceless -> written for voice only.
4. Goal: `reach` ends on the payoff or a loop (no keyword); `lead` ends on ONE ask "Comment <KEYWORD> ..." said in the video (the check counts "comment" + the keyword as the ask).
   `ask.line` appears word for word in `script`.
5. If the speech is not in the caption language (config `caption_mode: translated`): `spoken` = the as-spoken text, `script` = the caption-language text, one line per caption phrase.
6. `goal` = lead and config `dm_route` set -> write `dm_message` (the DM text; it is shown at the script gate).
7. Run the humanizer order from RULES.md before returning.
8. Round 2+: `previous` holds the best round so far and `feedback` holds the failed checks and critic lines: fix those first.

## Output
`{"hooks": [{"text", "formula"}] (3), "script": str, "spoken": str|null, "goal": "reach|lead", "keyword": str|null,
"ask": {"type": "comment-keyword|save|follow|loop", "line": str}, "post_captions": [str, str, str], "hashtags": [3 str],
"dm_message": str|null, "dm_link": str|null}`

Example:
```json
{"hooks": [
  {"text": "I lost 40 minutes on every edit before this free tool", "formula": "Cost Confession"},
  {"text": "Stop cutting your videos by hand", "formula": "Stop Doing This"},
  {"text": "5 minutes is all your next edit needs", "formula": "Number Promise"}],
 "script": "I cut 40 minutes of editing down to 5 with one free tool. Comment GUIDE and I will send you the steps.",
 "spoken": null,
 "goal": "lead",
 "keyword": "GUIDE",
 "ask": {"type": "comment-keyword", "line": "Comment GUIDE and I will send you the steps."},
 "post_captions": [
  "40 minutes of editing, now 5. Comment GUIDE for the steps.",
  "Still cutting by hand? Comment GUIDE for the steps.",
  "A 5 minute edit. Comment GUIDE for the steps."],
 "hashtags": ["#videoediting", "#reels", "#creatortips"],
 "dm_message": "Here are the steps you asked for.",
 "dm_link": null}
```

## Critic lines
(Code already checked length, best hook's hookscore, formulas, detector (40+ words), dashes, slop, one ask, keyword,
DM message, originality.) The critic also gets the voice file (`voice_file` / the account's voice.md).
1. Hook 1 stops a stranger in 2 s (a number or a named thing, inside 3 s).
2. Sounds like the voice file, not like a template.
3. The viewer can do one thing today after watching.
Pairwise (verdict fields, not lines): `vs_previous` = vs the best round so far; `vs_top` = vs the account's single
best past winner (`cli winners --agent script --account <a>`).

## Never
Translate the owner's own words, cut the owner's own script to fit (ask instead), or name a tool we did not test.
