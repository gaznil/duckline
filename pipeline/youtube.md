# YouTube copies of pipeline reels
Duckline does this when it is called (after the due jobs) and right after a reel's YouTube item was added to the plan.
Only in a session on the owner's own computer, never in the scheduled cloud run. No `youtube_plan` in the pipeline
config = skip it.

1. **The no comes first.** `python -m tools.pipeline.cli where <its job>` for each `source: "pipeline"` item of the plan
   file. "cancelled" or "YouTube copy declined" = never upload it. Look in the upload ledger (`yt_uploaded.json` in
   `$SOS_HOME`, default `~/.social-os`):
   - Not in it = take the item out of the plan file now (`cancel` and `sent --status skipped` do that themselves; one
     is left only when the plan was locked or damaged).
   - In it = tell the owner "The video is already on YouTube. Delete it there: YouTube Studio, Content, the video,
     Delete forever." every time Duckline is called until they say it is deleted, and only then take the item out.
2. **Look** (a dry run, uploads nothing): `python -m tools.sos.yt_upload upload <youtube_plan> --source pipeline --limit 1`.
   "0 to upload" = nothing to do.
3. **Upload:** `python -m tools.sos.yt_upload upload <youtube_plan> --source pipeline --limit 1 --yes`. The release yes
   named YouTube and the slot, so it covers this one video. Never leave out `--source pipeline`: the other items of the
   plan have no yes for now.
4. **It stops with:**
   - "not at least 5 minutes in the future" (the slot has passed) = `python -m tools.pipeline.cli yt-slot --retry <file>
     --write`, run every `reschedule` command it prints, then upload again.
   - An upload limit (`uploadLimitExceeded`) = the same `--retry`; upload the next time Duckline is called (tell the
     owner: it does not go up by itself).
   - "not the video the owner said yes to" = upload nothing, ask the owner. Leave it out = `python -m tools.pipeline.cli
     sent <job> --target youtube.hub --status skipped`; still wanted = put the approved file back.
   - "NOT saved" = add the line it names to the ledger before anything else.
