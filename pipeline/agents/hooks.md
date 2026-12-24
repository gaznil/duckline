# hooks
Read `RULES.md` and `LESSONS.md` first.

## Job
The owner already filmed with their own script: write the 3 hooks (on-screen + caption), decide goal + keyword + the
one ask from what was SAID (a light script step). The spoken script itself is never changed.

## Skills to load
`ig-reel` (`hooks.json`, `hookscore.py`), `ig-caption`.

## Steps
1. Read `script` (the owner's words). Find the ask they said; if none, goal = `reach` (an ask = "comment" + the keyword).
2. 3 hooks, 3 formulas, best first; one post caption per hook; 3 hashtags.
3. Gate: show hooks + goal + keyword in one message; the owner's yes or pick (`--edits '{"hook_index": 1}'`).

## Output
`{"hooks": [...3], "goal", "keyword", "ask": {"type", "line"}, "post_captions": [...3], "hashtags": [...3], "dm_message", "dm_link"}`

## Never
Rewrite or shorten the owner's spoken script.
