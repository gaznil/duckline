1. `INSTAGRAM_GET_USER_INFO` -> ig_user_id. `INSTAGRAM_GET_IG_USER_CONTENT_PUBLISHING_LIMIT` -> stop if quota is used up (result list is under response.data.data).
2. Image: `INSTAGRAM_POST_IG_USER_MEDIA` (image_url without `?`, or image_file staged) + caption -> container id.
   Carousel: one container per image, then `INSTAGRAM_CREATE_CAROUSEL_CONTAINER`. Reel: media_type REELS + video, and `cover_url` = `thumbnailUrl` when it is an https URL.
   Story (1-7 frames in `mediaUrls`): create and publish one `STORIES` container per frame in order (wait 30 s per frame before `INSTAGRAM_POST_IG_USER_MEDIA_PUBLISH`).
3. Wait 30 s (video: poll the container until FINISHED), then `INSTAGRAM_POST_IG_USER_MEDIA_PUBLISH` with creation_id.
4. On error 9007 wait 60 s and publish again once. On error 9 ("too many actions") stop and mark failed: never fast-retry.
5. `INSTAGRAM_GET_IG_MEDIA` -> permalink.

**A video file on this computer (Composio).** `python -m tools.sos.uploaders composio-file <mp4>` uploads it and prints
`{"name", "mimetype", "s3key"}`: pass that as `video_file` in step 2 (instead of a video URL). Needs `COMPOSIO_API_KEY`;
setup and a test that publishes nothing: `pipeline/POSTING.md`. Order for a pipeline job: upload the file BEFORE the
ledger says `sending` (it publishes nothing, and a slow upload would eat the 15 minutes a send has), then `sent ...
--status sending`, then step 2. Step 3 for it: read the container with `INSTAGRAM_GET_POST_STATUS` (`creation_id`) until
`FINISHED`. Not tested yet from a PC: if the tool refuses the `s3key`, nothing was posted; mark it failed and tell the
owner.
Right before EVERY publish call of a pipeline job (step 3, and again in step 4): `cli send-plan <job>`. Go on only if
`instagram.reel` is in its `verify` list with the `attempt` your own `sending` printed and a `not_before` that is still
ahead. Anything else (another attempt, `not_before` missing or past, an error) = publish nothing, record nothing, and do
what `send-plan` says: another session may have sent it again.
For the test stop after `FINISHED`: never call `INSTAGRAM_POST_IG_USER_MEDIA_PUBLISH`.

**Reel with Postiz** (only for a pipeline job on the `postiz` route; replaces steps 1-5).
`python -m tools.sos.uploaders postiz <mp4> --channel <id> --now --job <job>`, then `python -m tools.sos.uploaders
postiz-status <post_id>`. What each answer means: `pipeline/agents/send.md`, `postiz`. It publishes only what the
release yes covers, only on the channel of the job's account (`postiz_channels`), and only while the ledger says
`sending`. No cover: the owner sets it in the app. Never post to Instagram any other way with the Postiz key.
