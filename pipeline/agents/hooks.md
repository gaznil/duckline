# hooks
Read `RULES.md` and `LESSONS.md` first.

## Job
The owner already filmed with their own script: write the 3 hooks (on-screen + caption), decide goal + keyword + the
one ask from what was SAID (a light script step). The spoken script itself is never changed.

## Skills to load
`ig-reel` (`hooks.json`, `hookscore.py`), `ig-caption`.

## Steps
1. Read `script` (the owner's words). Find the ask they said (an ask = "comment" + the keyword, or save / follow).
2. 3 hooks `{"text", "formula"}` with 3 different formulas, best first; one post caption per hook; 3 hashtags.
3. `ask` = `{"type": "comment-keyword|save|follow|loop", "line"}`; `line` is copied word for word from `script`.
   Comment ask said -> goal `lead`, keyword in capitals, and `dm_message` when config `dm_route` is set.
   Otherwise goal `reach`, keyword null, still one ask (nothing said -> `loop` with the script's last line).
4. Gate: show hooks + goal + keyword in one message; the owner's yes or pick (`--edits '{"hook_index": 1}'`).

## Output
`{"hooks": [...3], "goal", "keyword", "ask": {"type", "line"}, "post_captions": [...3], "hashtags": [...3], "dm_message", "dm_link"}`

Example, the owner said: "I cut 40 minutes of editing down to 5 with one free tool. Comment GUIDE and I will send you the steps."
```json
{"hooks": [
  {"text": "I lost 40 minutes on every edit before this free tool", "formula": "Cost Confession"},
  {"text": "Stop cutting your videos by hand", "formula": "Stop Doing This"},
  {"text": "5 minutes is all your next edit needs", "formula": "Number Promise"}],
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

## Never
Rewrite or shorten the owner's spoken script.
