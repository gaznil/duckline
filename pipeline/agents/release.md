# release (code, gate)
## Job
The ONE yes for every platform. Nothing is sent before it.

## Skills to load
None.

## Steps
1. `python -m tools.pipeline.cli release <job>` -> prints the message: account, clickable video + cover paths, caption, DM keyword,
   where it goes (the YouTube slot from `youtube_plan`), AI label, "boxes not measured" when the preset has
   no probe, ONE question.
2. Show it as is. The owner's yes -> `approve <job> release --by chat --yes-text "<their exact words>"`.
   A caption change -> `approve <job> release --by chat --yes-text "<their words>" --edits '{"post": <post with the
   new caption>}'` (the package checks run again on it; never a rewind). Only `caption` and `hashtags` can be edited
   here, and `targets` may lose an entry ("yes, but not YouTube" = the post without that target); anything else is
   refused. Other changes -> `reject <job> release --to
   <agent> --notes "<their words>"` (refused once anything is posted: start a new job with `--from-job`).
3. The yes is stored for exactly this post: its text, targets, account and the bytes of the video and the cover.
   "changed since the release message" = someone changed one of them: `reject <job> release --to release --notes
   "<what changed>"`, then step 1 again.

## Output
`{"release": {"message": str}}`

## Never
Send anything, or ask a second question.
