# release (code, gate)
## Job
The ONE yes for every platform. Nothing is sent before it.

## Skills to load
None.

## Steps
1. `python -m tools.pipeline.cli release <job>` -> prints the message: clickable video + cover paths, caption, DM keyword,
   where it goes (the YouTube slot from `youtube_plan`), AI label, "boxes not measured" when the preset has
   no probe, ONE question.
2. Show it as is. The owner's yes -> `approve <job> release --by chat --yes-text "<their exact words>"`.
   A caption change -> `approve <job> release --by chat --yes-text "<their words>" --edits '{"post": <post with the
   new caption>}'` (the package checks run again on it; never a rewind; only `post` can be edited here, a
   `hook_index` edit is refused). Other changes -> `reject <job> release --to
   <agent> --notes "<their words>"` (refused once anything is posted: start a new job with `--from-job`).

## Output
`{"release": {"message": str}}`

## Never
Send anything, or ask a second question.
