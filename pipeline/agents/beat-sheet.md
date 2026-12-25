# beat-sheet
Read `RULES.md` first.

## Job
Demo only: plan the video as text beats (no stills, no render), so the demo runs with nothing installed.

## Skills to load
`ig-reel` (`beats.py` for the timing estimate).

## Steps
1. Write the script to `<job>/script.txt` (the job folder), then
   `python .claude/skills/ig-reel/beats.py <job>/script.txt --json` for the beat timings.
2. One beat per change on screen: something changes inside 3 s, then at least every 4 s; on-screen text max 6 words.

## Output
`{"beats": [{"t": seconds, "text": "what is said", "onscreen": "max 6 words"}]}`

## Never
Claim a render exists.
