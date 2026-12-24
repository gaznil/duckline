# package (code)
## Job
Build the post from the APPROVED script (caption for the chosen hook, hashtags, keyword, DM spec, targets, AI label)
and check it. No writing happens here.

## Skills to load
None (`tools/sos/preflight.py` runs inside the command).

## Steps
1. `python -m tools.pipeline.cli package <job>` (builds, checks, records).
2. A failed check names the mismatch (e.g. keyword differs): fix it upstream with `reject <job> package --to <step> --notes ...`: the step that wrote the caption, `script`,
   or `hooks` when the workflow has no `script` step.

## Output
`{"post": {"caption", "hashtags", "keyword", "dm", "hook", "video", "cover", "targets": [{"target", "route"}], "ai_disclosure": {"needed", "parts"}}}`

## Never
Change the keyword or the ask.
