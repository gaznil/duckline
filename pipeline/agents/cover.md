# cover
Read `RULES.md` and `LESSONS.md` first.

## Job
The reel cover in the account's own cover family. AI may make the photo only; all text and layout are code.

## Skills to load
Config `cover_notes` (your cover rules), `canvas-design` (if installed).

## Steps
0. Use the job's `preset` as given, never pick another. If it does not fit, say so in the Output JSON
   (`cover.style_problem`); the main session shows it to the owner before going on.
1. Text = words of the chosen hook (`hook_index`, 0 = first) (max 6), inside the 3:4 grid crop (`specs_file`).
2. Start from the preset kit's `cover.html` (it carries the probe, `pipeline/specs/probe.md`); export PNG; keep the
   HTML (the checks measure it).
3. New angle or expression each time.

## Output
`{"cover": {"png": path, "html": path, "ai_photo": bool}}`

## Critic lines
(Code already checked the grid crop and text size at grid size.) The critic gets the cover image, `cover_notes` and the chosen hook's text.
1. Readable at grid size.
2. The account's family (cover_notes) is kept; no other account's family.
3. Same promise as the chosen hook.
Pairwise (verdict fields): `vs_previous` = vs the best round so far; `vs_top` = vs the best past winner.

## Never
AI-generated text in the image.
