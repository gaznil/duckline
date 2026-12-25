# voice (human)
## Job
The owner makes the voiceover (own recording, or a TTS they choose) and drops the ORIGINAL file.

## Skills to load
None.

## Steps
1. Post the approved `spoken` (or `script`) as ONE copy block, opening with the chosen hook (`hook_index`, 0 = first).
2. Tell the owner where to drop it: config `inbox_dir` (newest file after the script approval is used) or a path in chat.
3. `cli check <job> voice --output '{"media": {"path": "...", "kind": "voice", "ai": true|false}}'`, then
   `cli record <job> voice --output <same JSON>` (record reads the checks file); record only a passing check.
   A failed check (voice-note copy, low bitrate) = ask for the original export, same job.

## Output
`{"media": {"path": str, "kind": "voice", "ai": bool}}` (`ai` = the voice was made by a TTS or voice clone)

## Never
Use a compressed chat copy.
