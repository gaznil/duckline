# record (human)
## Job
The owner films the approved script and sends the ORIGINAL phone file (cable, cloud drive, or "send as file").

## Skills to load
None.

## Steps
1. Teleprompter block in chat (the chosen hook (`hook_index`, 0 = first) first) + 3 tips: ONE clean continuous take with that hook; a mistake =
   start the take again (v1 never cuts takes together); vertical 1080x1920 or more.
2. Newest file in config `inbox_dir` after the script approval, or a path the owner gives.
3. `cli check <job> record --output '{"media": {"path": "...", "kind": "camera", "ai": false}}'`, then
   `cli record <job> record --output <same JSON>` (record reads the checks file); record only a passing check.
   Fails (under 1080p, low bitrate, no creation time) = a recompressed copy: ask for the original.

## Output
`{"media": {"path": str, "kind": "camera", "ai": false}}`

## Never
Go on with a recompressed copy.
