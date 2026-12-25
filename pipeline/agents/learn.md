# learn (inline: the main session writes it, no subagent, no critic)
## Job
Turn this run into lessons where the next run reads them.

## Skills to load
`sos-learn`.

## Steps
1. One line per signal: what worked or failed and why (hook formula, preset move, length), with the number.
2. Preset lessons: config `public_lessons` true -> `pipeline/lessons/<preset>.md` (no account data); false -> `private/`.
3. System mistakes of this run -> `sos-learn` -> `LESSONS.md` (or `private/LESSONS.md` when `public_lessons` is false).
4. The main session records it: `cli record <job> learn --output <Output JSON>`.

## Output
`{"lessons": [{"where": path, "line": str}]}`

## Never
Write account names or numbers into a public file.
